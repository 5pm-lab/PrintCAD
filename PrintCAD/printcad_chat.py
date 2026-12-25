"""Opt-in, non-blocking assistant and offline help."""
import os
import sys
import tempfile
from pathlib import Path
import FreeCAD as App
import FreeCADGui as Gui
import printcad_plan as Plan
import printcad_review as Review
import printcad_design as D
import html
import re
try:
    from PySide6 import QtCore as C, QtWidgets as Q
except ImportError:
    from PySide2 import QtCore as C, QtWidgets as Q
from printcad_bridge import find_cli, arguments
from printcad_mcp import GUIDE


class Conversation(Q.QTextBrowser):
    def __init__(self):
        super().__init__()
        self.setObjectName("conversation")
        self.setOpenLinks(False)
        self.setMinimumHeight(88)
        self.setSizePolicy(Q.QSizePolicy.Expanding,Q.QSizePolicy.Expanding)

    def appendPlainText(self,text):
        # Only local formatting is allowed in model replies.
        first,_,rest=text.strip().partition("\n")
        person=first in ("あなた","AI")
        title=first if person else ("確認してください" if "中止" in first or "できません" in first else "PrintCAD")
        body=rest if person else text.strip()
        color="#00776d" if title=="AI" else "#526883" if title=="あなた" else "#8d5524"
        body=html.escape(body)
        body=re.sub(r"\*\*([^*\n]+)\*\*",r"<b>\1</b>",body)
        body=re.sub(r"(?m)^#{1,4} (.+)$",r"<b>\1</b>",body).replace("\n","<br>")
        if first.startswith("操作案"):
            title="操作案"
            color="#08776d"
            lines=[]
            for line in rest.splitlines():
                task,_,values=line.partition("　")
                line_html="<b>"+html.escape(task)+"</b>"
                if values:
                    line_html+='<br><span style="color:#526883">'+html.escape(values.replace("  ","　"))+'</span>'
                lines.append(line_html)
            body=html.escape(first.split("  ",1)[-1])+"<br><br>"+"<br><br>".join(lines)
        self.append(f'<p style="margin-top:10px;color:{color}"><b>{title}</b></p><p style="margin:3px 0 10px;color:#21374a">{body}</p>')
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())


class Assistant(Q.QDockWidget):
    def __init__(self, main, owner):
        super().__init__("PrintCAD  /  設計ガイド",main)
        self.setObjectName("PrintCADGuide")
        self.owner = owner
        self.history = []
        self.session_doc = App.ActiveDocument
        self.cancelled = False
        self.context = None
        self.job = None
        self.steps = []
        self.prefs = App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD")
        self.setMinimumWidth(316)
        self.setStyleSheet(D.STYLE.replace("QPlainTextEdit#conversation","QTextBrowser#conversation"))
        D.title(self,True)
        page,layout=D.frame("surface",pad=0)
        self.setWidget(page)
        layout.setSpacing(0)
        top,tools=D.frame("surface",pad=12)
        layout.addWidget(top)
        self.mode=Q.QComboBox()
        self.mode.addItems(["相談　｜　操作方法を聞く","アシスト　｜　形を見て確定","自動設計　｜　まとめて加工"])
        self.mode.setCurrentIndex(1)
        tools.addWidget(self.mode)
        self.mode_hint=D.label("提案を受け取ったら、形を確認して確定します。")
        self.mode_hint.setWordWrap(True)
        tools.addWidget(self.mode_hint)
        quick=Q.QHBoxLayout()
        tools.addLayout(quick)
        self.repair=D.button("修正","","undo")
        self.repair.setEnabled(False)
        self.problem=""
        for button,callback in [(D.button("例文集","","book"),lambda:Review.library(self)),
                                (D.button("次の加工"),self.suggest),(self.repair,self.fix)]:
            button.clicked.connect(callback)
            quick.addWidget(button)
        self.repair.setToolTip("加工に失敗したら、修正を依頼できます。")
        self.examples,examples=D.frame("surface",pad=0)
        self.head=D.label("指示の例","subtitle")
        self.hint=D.label("")
        self.action=D.button("")
        self.action.hide()
        self.action.setParent(self.examples)
        self.action.clicked.connect(lambda:self.owner.run(self.command))
        examples.addWidget(self.head)
        self.cards=[]
        for i in range(2):
            btn=D.button("","card","plus")
            btn.clicked.connect(lambda checked=False,b=btn:self.fill(b.toolTip()))
            examples.addWidget(btn)
            self.cards.append(btn)
        tools.addWidget(self.examples)
        center,middle=D.frame("surface",pad=0)
        middle.setContentsMargins(12,0,12,10)
        layout.addWidget(center,1)
        self.log=Conversation()
        self.log.setPlaceholderText("ここに提案と手順が表示されます。")
        middle.addWidget(self.log,1)
        self.planbar,bar=D.frame("hint",pad=8)
        bar.addWidget(D.label("操作案  ·  まだ実行していません","status"))
        planrow=Q.QHBoxLayout()
        self.preview=D.button("プレビュー","primary","fit")
        self.apply_all=D.button("一括実行")
        self.preview.clicked.connect(lambda:self.apply_plan(True))
        self.apply_all.clicked.connect(lambda:self.apply_plan(False))
        planrow.addWidget(self.preview)
        planrow.addWidget(self.apply_all)
        bar.addLayout(planrow)
        self.planbar.hide()
        middle.addWidget(self.planbar)
        editor,compose=D.frame("bottom",pad=12)
        layout.addWidget(editor)
        self.input=Q.QPlainTextEdit()
        self.input.setPlaceholderText("作りたい形や寸法を入力…")
        self.input.setFixedHeight(72)
        compose.addWidget(self.input)
        self.share=Q.QCheckBox("選んだ部品の寸法と加工履歴を添える")
        compose.addWidget(self.share)
        self.note=D.label("送信前に内容を確認できます。文書を切り替えると会話は消去されます。")
        self.note.setWordWrap(True)
        compose.addWidget(self.note)
        row=Q.QHBoxLayout()
        compose.addLayout(row)
        self.send=D.button("AIに送信","primary","send")
        self.send.clicked.connect(self.submit)
        self.copy=D.button("コピー")
        self.copy.setToolTip("送信する内容をコピー")
        self.copy.clicked.connect(lambda:Q.QApplication.clipboard().setText(self.question()))
        self.clear=D.button("履歴消去")
        self.clear.clicked.connect(self.reset)
        row.addWidget(self.clear,3)
        row.addWidget(self.copy,3)
        row.addWidget(self.send,5)
        self.input.textChanged.connect(self.ready)
        self.ready()
        self.log.textChanged.connect(lambda:self.examples.setVisible(not self.log.toPlainText().strip()))
        self.timeout = C.QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.cancel)
        self.mode.currentIndexChanged.connect(self.switch_mode)
        self.update_selection([])

    def ready(self):
        self.send.setEnabled(bool(self.job or self.input.toPlainText().strip()))

    def fill(self,text):
        if not self.job:
            self.input.setPlainText(text)
            self.input.setFocus()

    def failure(self,action,reason):
        self.problem="加工内容："+action+"\nエラー："+reason[:500]
        self.repair.setEnabled(True)
        self.repair.setToolTip("修正依頼を入力欄に用意します。送信前に確認してください。")

    def fix(self):
        if self.problem and not self.job:
            self.mode.setCurrentIndex(1)
            self.discard()
            self.input.setPlainText("次の加工は失敗し、元に戻りました。原因を説明し、元の目的を保って実行可能な計画に修正して。\n"+self.problem)
            self.input.setFocus()

    def suggest(self):
        if not self.job:
            self.mode.setCurrentIndex(0)
            self.show()
            self.raise_()
            self.input.setPlainText("現在のモデルをもとに、次におすすめの加工を理由と具体的な指示例つきで3つ教えて。モデル情報がなければ必要な寸法を聞いて。")
            self.log.appendPlainText("モデルの特徴を伝えるには下の共有欄を選びます。共有内容は「モデル分析」で確認できます。")

    def discard(self):
        self.steps = []
        self.planbar.hide()

    def switch_mode(self,*args):
        self.mode_hint.setText(["操作や設計を相談します。モデルは変わりません。",
            "提案を受け取ったら、形を確認して確定します。",
            "提案の内容を確認し、一括実行またはプレビューを選べます。"][self.mode.currentIndex()])
        self.input.setPlaceholderText("聞きたいことを入力…" if not self.mode.currentIndex() else "作りたい形や寸法を入力…")
        self.discard()
        self.context = None
        self.update_selection(self.owner.selection())

    def propose(self,response):
        try:
            steps,summary = Plan.parse(response)
        except (ValueError,TypeError,RecursionError):
            self.log.appendPlainText("実行できる形式の計画を受け取れませんでした。指示を短くして再送してください。")
            return
        if not steps:
            self.log.appendPlainText("AI\n"+summary)
            return
        self.steps = steps
        self.summary_text = summary
        target = "新規作成" if steps[0][0] in Plan.NEW else "選択した立体"
        if steps[0][0] not in Plan.NEW and self.original and self.document is App.ActiveDocument:
            target = " → ".join(obj.Label for obj,*_ in self.original if obj in self.document.Objects)
        self.log.appendPlainText("操作案（未実行）  "+target+"  ·  mm / 度\n"+summary)
        self.apply_all.setVisible(self.mode.currentIndex()==2)
        self.planbar.show()

    def apply_plan(self,preview):
        if not self.steps or (not preview and self.mode.currentIndex()!=2):
            return
        doc = App.ActiveDocument
        sel = self.owner.selection()
        if doc is None or doc is not self.document or (self.steps[0][0] not in Plan.NEW and
                (not self.original or self.original!=Plan.snapshot(sel))):
            self.log.appendPlainText("文書または選択が変わりました。対象を選び直して再送してください。")
            self.discard()
            return
        gui = Gui.activeDocument()
        if gui.getInEdit() or not doc.UndoMode:
            self.log.appendPlainText("編集中の操作を終了し、元に戻す機能を有効にしてください。")
            return
        view = gui.activeView()
        camera = view.getCamera()
        opened = False
        saved = [(s.Object,list(s.SubElementNames)) for s in sel]
        try:
            doc.openTransaction("PrintCAD AI 設計")
            opened = True
            output = Plan.execute(doc,sel,self.steps)
            Gui.Selection.clearSelection()
            view.viewAxonometric()
            view.fitAll()
            warning = "" if all(Plan.M.inside(o.Shape) for o in output) else "\n⚠ 180 mmの造形範囲外です。"
            if preview or warning:
                dialog = Q.QDialog(self)
                dialog.setWindowTitle("形状を確認  ·  未確定")
                dialog.setStyleSheet(D.STYLE)
                layout = Q.QVBoxLayout(dialog)
                layout.addWidget(D.label("プレビュー中","heading"))
                layout.addWidget(D.label("キャンセルで元の形状に戻ります。"))
                details = Q.QPlainTextEdit(self.summary_text+warning)
                details.setReadOnly(True)
                layout.addWidget(details)
                buttons = Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
                D.actions(buttons)
                buttons.accepted.connect(dialog.accept)
                buttons.rejected.connect(dialog.reject)
                layout.addWidget(buttons)
                dialog.move(self.mapToGlobal(C.QPoint(0,60)))
                accepted = dialog.exec() if hasattr(dialog,"exec") else dialog.exec_()
                dialog.deleteLater()
                if not accepted:
                    self.log.appendPlainText("確定せず元に戻しました。")
                    return
            doc.commitTransaction()
            opened = False
            is_case = self.steps[0][0]=="ケースと蓋"
            for obj in (output[:1] if is_case else output):
                Gui.Selection.addSelection(obj)
            if is_case:
                self.log.appendPlainText("続けて加工できるように、ケース本体を選択しました。")
            self.log.appendPlainText("実行しました。Ctrl+Z でまとめて取り消せます。"+warning)
            self.history.append("確定済み："+self.summary_text)
            self.discard()
        except Exception as exc:
            self.log.appendPlainText("加工を中止しました。"+str(exc))
            self.failure(self.summary_text,str(exc))
            self.log.appendPlainText("AI相談の「修正」から修正案を依頼できます。")
            self.discard()
        finally:
            if opened:
                doc.abortTransaction()
                doc.recompute()
                view.setCamera(camera)
                Gui.Selection.clearSelection()
                for obj,keys in saved:
                    for key in keys or [""]:
                        Gui.Selection.addSelection(obj,key)
                self.original = Plan.snapshot(self.owner.selection())

    def update_selection(self,sel):
        self.check_document()
        sub = sel[0].SubElementNames if len(sel)==1 else []
        context = ("pair" if len(sel)==2 else "many" if len(sel)>2 else
                   "start" if not sel else "edge" if sub and all(k.startswith("Edge") for k in sub)
                   else "face" if len(sub)==1 and sub[0].startswith("Face") else "solid")
        self.summary = []
        for item in sel[:6]:
            box = item.Object.Shape.BoundBox
            self.summary.append("%s %.2f × %.2f × %.2f mm" % (item.Object.TypeId,box.XLength,box.YLength,box.ZLength))
        self.share.setEnabled(bool(sel))
        self.share.setToolTip("「モデル分析」で共有内容を確認できます。\n"+"\n".join(self.summary))
        if context==self.context:
            return
        self.context = context
        heading,topic,self.command,title,question = {
            "start":("01   はじめてのケース","ケースと蓋","ケースと蓋","内寸から外寸を決めたい","内寸60×40×20 mm、肉厚2 mmのケースを作る入力例を教えて。"),
            "edge":("辺を仕上げる","仕上げ","角丸","角丸の失敗を防ぎたい","角丸が失敗したら、半径や辺の選び方をどう直せばいい？"),
            "face":("面を加工する","穴","貫通穴","穴の位置を決めたい","水平面の左端から10 mmに穴をあけるには中心からのXをどう計算する？"),
            "solid":("立体を選択中","配置","移動","寸法をあとから変えたい","FreeCAD標準機能で加工前の寸法を編集する手順を教えて。"),
            "pair":("2つの部品を選択中","配置","位置合わせ","ケースと蓋を調整したい","蓋がきついときケース寸法のどの値をどう変えればいい？"),
            "many":("まとめて書き出す","印刷","STL出力","配置を確認したい","複数部品をまとめて印刷する前の確認手順を教えて。")
        }[context]
        self.head.setText("指示の例　·　クリックで入力" if self.mode.currentIndex() else "質問の例　·　クリックで入力")
        self.hint.setText(GUIDE[topic])
        self.action.setText(self.command+" を開く")
        self.cards[0].setText(title)
        self.cards[0].setToolTip(question)
        self.cards[1].setText("印刷前に何を確認する？")
        self.cards[1].setToolTip("A1 mini、PLAで初めて印刷します。PrintCADからBambu Studioまでの確認手順を短く教えて。")
        if self.mode.currentIndex():
            examples = {
                "start":("蓋付きケースを作る","外寸100×60×30 mm、肉厚2 mm、片側すき間0.25 mmのケースと蓋を作って。"),
                "edge":("選択辺を丸める","選択中の辺を半径1 mmで丸めて。"),
                "face":("中央に穴をあける","選択した立体の中央に直径5 mmのZ方向の貫通穴をあけて。"),
                "solid":("右に複製する","選択した立体をX方向に45 mmずらして1個複製して。"),
                "pair":("中央を揃える","2つの立体のXYの中央を揃えて。")}
            example = examples.get(context,examples["start"])
            self.cards[0].setText(example[0])
            self.cards[0].setToolTip(example[1])
            self.cards[1].setText("四隅に穴のあるプレートを作る")
            self.cards[1].setToolTip("幅80、奥行50、高さ5 mmの四角柱を作り、四隅を半径3 mmで丸め、各端から8 mmに直径3.4 mmの貫通穴を4つあけて。")

    def check_document(self):
        if self.session_doc is App.ActiveDocument:
            return True
        self.session_doc=App.ActiveDocument
        self.cancel()
        self.reset()
        self.mode_hint.setText("文書が変わったので、前の会話と共有設定を消去しました。")
        return False

    def question(self):
        if not self.check_document():
            return ""
        text = self.input.toPlainText().strip()
        if self.share.isChecked() and self.summary:
            text += "\n選択中のモデル分析（最大6個）\n"+"\n".join(Review.analyze(s.Object) for s in self.owner.selection()[:6])
        return text

    def reset(self):
        self.discard()
        self.history.clear()
        self.problem=""
        self.repair.setEnabled(False)
        self.log.clear()
        self.input.clear()
        self.share.setChecked(False)
        self.original=[]
        self.pending=""
        self.summary_text=""

    def confirm_send(self,prompt):
        dlg=Q.QDialog(self)
        dlg.setWindowTitle("Codex へ送信する内容")
        dlg.setStyleSheet(D.STYLE)
        dlg.resize(510,470)
        layout=Q.QVBoxLayout(dlg)
        layout.addWidget(D.label("送信前の確認","heading"))
        note=D.label("今回の入力、直近の履歴、操作用指示を含みます。過去の寸法やエラーのパスもご確認ください。Codexの利用枠を消費します。")
        note.setWordWrap(True)
        layout.addWidget(note)
        body=Q.QPlainTextEdit(prompt)
        body.setReadOnly(True)
        layout.addWidget(body)
        cursor=body.textCursor()
        cursor.setPosition(len(body.toPlainText().encode("utf-16-le"))//2)
        body.setTextCursor(cursor)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"この内容で送信")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        buttons.button(Q.QDialogButtonBox.Cancel).setDefault(True)
        layout.addWidget(buttons)
        confirmed=dlg.exec_()
        dlg.deleteLater()
        return confirmed

    def submit(self):
        if self.job:
            self.cancel()
            return
        if not self.check_document() or not self.input.toPlainText().strip():
            self.input.setFocus()
            return
        exe = self.prefs.GetString("CodexPath","")
        if not os.path.isfile(exe):
            exe = find_cli()
        if not exe:
            exe = Q.QFileDialog.getOpenFileName(self,"ログイン済みのCodex CLIを選択","","Codex (codex.exe codex)")[0]
            if not exe:
                self.log.appendPlainText("Codex CLIがなければ「質問をコピー」でお使いのAIに貼り付けられます。")
                return
            self.prefs.SetString("CodexPath",exe)
        if not self.check_document():
            return
        target_doc = App.ActiveDocument
        sel = self.owner.selection() if target_doc else []
        self.update_selection(sel)
        snapshot = Plan.snapshot(sel)
        self.pending = self.question()
        prompt = ("あなたはFreeCADのPrintCAD v0.9.2初心者向け相談役。日本語で短く、操作名と数値例を説明。"
                  "printcad_guide MCPで操作名を確認し、それ以外のツールは使用しない。モデルの変更やコマンド実行はせず、"
                  "行っていない操作を行ったと言わない。\n"+"\n".join(self.history[-3:])+"\n質問："+self.pending)
        if self.mode.currentIndex():
            prompt = Plan.PROMPT+"\n"+"\n".join(self.history[-3:])+"\n今回の指示："+self.pending
        if not self.confirm_send(prompt) or target_doc is not App.ActiveDocument:
            self.pending=""
            return
        self.document = target_doc
        self.original = snapshot
        if self.mode.currentIndex() and not App.ActiveDocument:
            self.document=App.newDocument()
            self.session_doc=self.document
        self.discard()
        self.share.setChecked(False)
        self.cancelled=False
        self.mode.setEnabled(False)
        self.temp = tempfile.TemporaryDirectory(prefix="PrintCAD-chat-")
        self.output = Path(self.temp.name)/"reply.txt"
        python = os.path.join(App.getHomePath(),"bin","python.exe") if os.name=="nt" else "python3"
        self.job = C.QProcess(self)
        self.job.setWorkingDirectory(self.temp.name)
        self.job.finished.connect(self.finish)
        self.job.errorOccurred.connect(self.failed)
        self.send.setText("中止")
        self.send.setIcon(D.icon("close","#ffffff"))
        self.mode_hint.setText("回答を作成しています…")
        self.clear.setEnabled(False)
        self.input.setReadOnly(True)
        self.log.appendPlainText("あなた\n"+self.pending+"\n")
        self.timeout.start(120000)
        self.job.start(exe,arguments(python,str(self.output)))
        if self.job:
            self.job.write(prompt.encode("utf8"))
            self.job.closeWriteChannel()

    def failed(self,error):
        if error==C.QProcess.FailedToStart:
            self.prefs.RemString("CodexPath")
            self.finish(-1)

    def cancel(self):
        if self.job:
            self.cancelled=True
            self.job.kill()
            self.job.waitForFinished(1500)

    def finish(self,code,*args):
        if not self.job:
            return
        self.timeout.stop()
        response = ""
        ignored = self.cancelled or self.document is not App.ActiveDocument
        if not ignored and code==0 and self.output.is_file():
            response = self.output.read_text(encoding="utf8",errors="replace").strip()
        if ignored:
            if self.document is App.ActiveDocument:
                self.log.appendPlainText("送信処理を中止しました。")
        elif response:
            if self.mode.currentIndex():
                self.propose(response)
            else:
                self.log.appendPlainText("AI\n"+response+"\n")
            self.history = (self.history+["質問："+self.pending+"\n回答："+response])[-3:]
            self.input.clear()
        else:
            self.log.appendPlainText("回答を取得できませんでした。中止していない場合は、Codex CLIのログイン・通信・利用枠を確認してください。")
        self.job.deleteLater()
        self.mode.setEnabled(True)
        self.job = None
        self.send.setText("AIに送信")
        self.send.setIcon(D.icon("send","#ffffff"))
        self.mode_hint.setText("操作案を確認してください。" if self.steps else "続けて質問や変更の指示を入力できます。")
        self.ready()
        self.clear.setEnabled(True)
        self.input.setReadOnly(False)
        try:
            self.temp.cleanup()
        except OSError:
            pass

