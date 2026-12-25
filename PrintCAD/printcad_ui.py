import os
import subprocess
import tempfile
import FreeCAD as App
import FreeCADGui as Gui
try:
    from PySide6 import QtCore as C, QtWidgets as Q
except ImportError:
    from PySide2 import QtCore as C, QtWidgets as Q
import printcad_tools as T
import printcad_review as Review
import printcad_design as D
import printcad_print as Print
import printcad_image as ImageTools
import printcad_view as ViewTools
import printcad_templates as Templates
from printcad_plan import valid
from printcad_chat import Assistant
from pivy import coin
import printcad_core as M

panel = None
V = App.Vector
labels = {"Length":"横幅","Width":"奥行","Height":"高さ","Radius":"直径"}

def bed():
    root = coin.SoSeparator()
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(pick)
    color = coin.SoBaseColor()
    color.rgb = (0.54,0.68,0.72)
    root.addChild(color)
    points = coin.SoCoordinate3()
    coords = []
    for i in range(0,181,20):
        coords.extend([(i,0,-0.05),(i,180,-0.05),(0,i,-0.05),(180,i,-0.05)])
    points.point.setValues(0,len(coords),coords)
    root.addChild(points)
    lines = coin.SoLineSet()
    lines.numVertices.setValues(0,20,[2]*20)
    root.addChild(lines)
    return root


prefs = App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD")
types = {"四角柱":"Part::Box","円柱":"Part::Cylinder","球":"Part::Sphere"}
groups = [
    ("基本の形","作成",["四角柱","円柱","球","ケースと蓋"]),
    ("画像から作る","作成",["輪郭を立体化","写真の浮き彫り"]),
    ("収納・整理","作成",["仕切りトレー","積み重ね箱","工具スタンド","電池トレー"]),
    ("規格部品・DIY","作成",[k for k in Templates.TEMPLATES if k not in ("仕切りトレー","積み重ね箱","工具スタンド","電池トレー")]),
    ("形を変える","加工",["寸法変更","面を伸縮","角丸","面取り","空洞化","文字入れ"]),
    ("穴をあける","加工",["貫通穴","ネジ通し穴","磁石穴"]),
    ("組み合わせる","加工",["合体","くり抜き"]),
    ("動かす","配置",["移動","回転","マウスで移動","ベッドに置く"]),
    ("位置を合わせる","配置",["位置合わせ","中心を揃える","面を合わせる","スナップ"]),
    ("複製する","配置",["複製","等間隔複製","円形複製"]),
    ("印刷前の確認","印刷",["モデル分析","肉厚チェック","干渉チェック","2部品を再配置","自動分割","定規"]),
    ("書き出す","印刷",["STL出力","Bambu Studio","分割STL出力"]),
    ("設計と保存","便利",["全体表示","操作履歴","別版を保存","次の加工","プロンプト集"])
]
HELP={
    "干渉チェック":"Ctrlで選んだ部品どうしが重なっていないか調べます。",
    "2部品を再配置":"Ctrlで独立した2つの部品を選び、4 mm離して底面に並べます。",
    "四角柱":"横幅・奥行・高さを指定して、箱のもとになる立体を作ります。",
    "円柱":"直径と高さを指定します。穴をあける工具にも使えます。",
    "ケースと蓋":"外寸を入力すると、箱と蓋を印刷用に並べます。すき間は片側の値です。",
    "寸法変更":"四角柱・円柱・球を1つ選びます。",
    "面を伸縮":"四角柱の面を選択。負の値で縮めます。",
    "角丸":"丸くする辺を選びます。Ctrlを押すと複数の辺を選べます。",
    "面取り":"選んだ辺を斜めに削ります。",
    "空洞化":"四角柱の上側を開き、底と側面を残します。",
    "貫通穴":"水平な面を選びます。位置は立体の中心からの距離です。",
    "ネジ通し穴":"水平な面を選びます。ねじ山のない通し穴を開けます。",
    "文字入れ":"水平な上面に文字を付けます。高さを負にすると彫り込みます。",
    "磁石穴":"水平な上面の中心を基準に、磁石を埋める穴を作ります。",
    "くり抜き":"残す立体を先に選び、Ctrlで引く立体を追加します。",
    "合体":"重なる立体をCtrlで2つ選びます。",
    "スナップ":"固定側を先に選び、Ctrlで移動側の頂点・辺・面を選びます。",
    "面を合わせる":"固定側の平面、移動側の平面の順にCtrlで選びます。",
    "移動":"現在の位置から動かす距離を入力します。逆方向は負の値です。",
    "複製":"元の部品からどれだけ離して置くかを入力します。",
    "輪郭を立体化":"白背景に黒い図形の画像から、スケッチと立体を作ります。",
    "写真の浮き彫り":"写真の明暗を高さに変換します。",
    "自動分割":"大きな部品を選び、1個あたりの最大寸法を指定します。",
    "肉厚チェック":"薄い箇所を部分測定します。印刷前にスライサーでも確認してください。",
    "STL出力":"印刷用の立体を選択します。編集用にはFCStdも保存してください。",
}
ALIASES={"角丸":"フィレット 角を丸める","四角柱":"箱 直方体 ブロック","ケースと蓋":"箱 ふた フタ 容器",
         "寸法変更":"サイズ 大きさ","空洞化":"箱 シェル","定規":"測定 計測 長さ 距離","面取り":"角削り",
         "輪郭を立体化":"画像 イラスト ロゴ","自動分割":"ダボ 接合","スナップ":"吸着 整列","複製":"コピー",
         "操作履歴":"取り消し 戻す","文字入れ":"彫刻 文字 テキスト","移動":"動かす","円柱":"丸 棒"}

class Handle(Q.QPushButton):
    """Click for exact size or drag horizontally in one undo step."""
    def __init__(self, owner, index):
        super().__init__()
        self.owner = owner
        self.index = index
        self.origin = None
        self.setCursor(C.Qt.SizeHorCursor)
        self.setToolTip("クリックで数値入力 ｜ 左右ドラッグで伸縮（Shiftで微調整）")
        self.setStyleSheet("QPushButton{background:#125858;color:white;padding:7px;border-radius:5px;} QPushButton:hover{background:#147c76;}")

    def mousePressEvent(self,event):
        if event.button()==C.Qt.LeftButton:
            sel = self.owner.selection()
            if len(sel)!=1 or self.index>=len(M.dims.get(sel[0].Object.TypeId,())):
                return
            self.obj = sel[0].Object
            self.key = M.dims[self.obj.TypeId][self.index]
            self.factor = 2 if self.key=="Radius" else 1
            self.base = getattr(self.obj,self.key).Value*self.factor
            self.origin = event.globalPos().x()
            self.dragging = False

    def mouseMoveEvent(self,event):
        if self.origin is None:
            return
        delta = event.globalPos().x()-self.origin
        if not self.dragging:
            if abs(delta)<3:
                return
            self.obj.Document.openTransaction("ドラッグで伸縮")
            self.dragging = True
        scale = 0.01 if event.modifiers() & C.Qt.ShiftModifier else 0.2
        value = max(0.1,self.base+delta*scale)
        setattr(self.obj,self.key,value/self.factor)
        self.obj.Document.recompute()
        self.setText("%s  %.2f" % (labels[self.key],value))

    def mouseReleaseEvent(self,event):
        if self.origin is None:
            return
        self.origin = None
        if self.dragging:
            self.obj.Document.commitTransaction()
        else:
            self.owner.run("寸法変更")


class Panel(Q.QDockWidget):
    def __init__(self, main):
        super().__init__("PrintCAD",main)
        self.setObjectName("PrintCADPanel")
        self.setFeatures(Q.QDockWidget.NoDockWidgetFeatures)
        self.setStyleSheet(D.STYLE)
        self.setMinimumWidth(316)
        D.title(self)
        base,outer=D.frame("surface",pad=0)
        self.setWidget(base)
        outer.setSpacing(0)
        top,tools=D.frame("surface",pad=12)
        outer.addWidget(top)
        self.guide = Assistant(main,self)
        self.compact=main.width()<1280
        info,card=D.frame("hint",pad=10)
        self.selectionTitle=D.label("","status")
        self.selectionTitle.setSizePolicy(Q.QSizePolicy.Ignored,Q.QSizePolicy.Preferred)
        card.addWidget(self.selectionTitle)
        self.tip=D.label("")
        self.tip.setWordWrap(True)
        card.addWidget(self.tip)
        self.nextrow=Q.QHBoxLayout()
        self.quick=[]
        for i in range(2):
            btn=D.button("","primary" if i==0 else "")
            btn.clicked.connect(lambda checked=False,b=btn:self.recommended(b.property("command")))
            self.quick.append(btn)
            self.nextrow.addWidget(btn)
        card.addLayout(self.nextrow)
        tools.addWidget(info)
        self.search=Q.QLineEdit()
        self.search.addAction(D.icon("search"),Q.QLineEdit.LeadingPosition)
        self.search.setPlaceholderText("操作を検索　例：穴、箱、コピー")
        self.search.setClearButtonEnabled(True)
        tools.addWidget(self.search)
        self.search.installEventFilter(self)
        self.tab="作成"
        self.nav={}
        nav=Q.QHBoxLayout()
        nav.setSpacing(2)
        for name in ("作成","加工","配置","印刷","便利"):
            b=D.button(name,"nav")
            b.setCheckable(True)
            b.setChecked(name==self.tab)
            b.clicked.connect(lambda checked=False,k=name:self.switch(k))
            self.nav[name]=b
            nav.addWidget(b)
        tools.addLayout(nav)
        self.scroll=scroll=Q.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(Q.QFrame.NoFrame)
        outer.addWidget(scroll,1)
        w=Q.QWidget()
        w.setObjectName("canvas")
        scroll.setWidget(w)
        layout=Q.QVBoxLayout(w)
        layout.setContentsMargins(12,0,12,12)
        layout.setSpacing(6)
        self.empty=D.label("見つかりませんでした。短い言葉で検索するか、上の分類を選んでください。")
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        self.selectionHelp=D.label("")
        self.selectionHelp.setWordWrap(True)
        layout.addWidget(self.selectionHelp)
        self.buttons = {}
        self.favs = {}
        self.sections = []
        self.stars = set(prefs.GetString("Stars","四角柱|移動|貫通穴|STL出力").split("|"))
        self.categories=[]
        for heading,category,names in [("お気に入り","便利",[])]+groups:
            self.categories.append(category)
            header=D.button(heading,"section")
            header.setCheckable(True)
            header.setChecked(heading not in ("収納・整理","規格部品・DIY"))
            layout.addWidget(header)
            body = Q.QWidget()
            grid = Q.QGridLayout(body)
            grid.setContentsMargins(0,0,0,0)
            grid.setColumnStretch(0,1)
            grid.setColumnStretch(1,1)
            grid.setSpacing(6)
            layout.addWidget(body)
            header.toggled.connect(self.filter)
            self.sections.append((header,body,names))
            for i,name in enumerate(names):
                for target in (self.buttons,self.favs):
                    btn=D.button(name,"tool",name)
                    btn.setAttribute(C.Qt.WA_Hover,True)
                    btn.installEventFilter(self)
                    btn.setAccessibleName(name)
                    btn.clicked.connect(lambda checked=False,k=name:self.run(k))
                    btn.setContextMenuPolicy(C.Qt.CustomContextMenu)
                    btn.customContextMenuRequested.connect(lambda pos,k=name:self.star(k))
                    btn.setToolTip(HELP.get(name,name)+"\n右クリックでお気に入りを切り替え")
                    target[name] = btn
                grid.addWidget(self.buttons[name],i//2,i%2)
        self.search.textChanged.connect(self.filter)
        self.check = Q.QCheckBox("印刷ベッドを表示（20 mm 方眼）")
        self.check.setChecked(True)
        self.measurements=ViewTools.Overlay()
        self.show_sizes=Q.QCheckBox("立体の寸法線を表示")
        self.show_sizes.setChecked(True)
        self.options=D.label("表示設定　·　検索では全機能が使えます","subtitle")
        self.level=Q.QComboBox()
        self.level.addItems(["初級　基本操作を中心に表示","標準　分割・接合や配置を追加","上級　すべての機能を表示"])
        self.level.setCurrentIndex(max(0,min(2,prefs.GetInt("Level",0))))
        self.level.currentIndexChanged.connect(self.change_level)
        for widget in (self.options,self.level,self.check,self.show_sizes):
            layout.addWidget(widget)
        self.explain=D.label("よく使う操作は右クリックでお気に入りに登録できます。")
        self.explain.setWordWrap(True)
        layout.addWidget(self.explain)
        layout.addStretch()
        foot,footer=D.frame("bottom",Q.QHBoxLayout,pad=10)
        self.toggle=D.button("AI 相談","", "ai")
        self.toggle.setCheckable(True)
        self.toggle.clicked.connect(lambda checked=False:self.guide.setVisible(self.toggle.isChecked()))
        self.guide.visibilityChanged.connect(self.toggle.setChecked)
        self.undo=D.button("戻す","","undo")
        self.undo.setToolTip("直前の操作を取り消す（Ctrl+Z）")
        self.undo.clicked.connect(self.undo_last)
        standard=D.button("標準編集")
        standard.setToolTip("FreeCAD 標準の Part で編集")
        standard.clicked.connect(self.standard)
        for btn in (self.undo,standard,self.toggle):
            footer.addWidget(btn)
        outer.addWidget(foot)
        self.update_stars()
        self.overlay = Q.QFrame(main)
        row = Q.QHBoxLayout(self.overlay)
        self.handles = [Handle(self,i) for i in range(3)]
        for h in self.handles:
            row.addWidget(h)
        self.overlay.hide()
        self.root = None
        self.node = bed()
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        self.refresh()

    def eventFilter(self,obj,event):
        if obj is self.search and event.type()==C.QEvent.KeyPress and event.key()==C.Qt.Key_Escape:
            self.search.clear()
            return True
        if event.type()==C.QEvent.HoverEnter and isinstance(obj,Q.QPushButton):
            k=obj.text()
            if k in HELP or not obj.isEnabled():
                Gui.getMainWindow().statusBar().showMessage(HELP.get(k,"操作する立体を選択してください。"),4500)
        return super().eventFilter(obj,event)

    def recommended(self,command):
        if command!="使い方":
            self.run(command)
            return
        dlg=Q.QDialog(self)
        dlg.setWindowTitle("はじめての PrintCAD")
        form=D.dialog(dlg,"小物ケースを作ってみよう")
        for step,body in [
                ("1   形を作る","「ケースと蓋」を開きます。最初はそのままの寸法で「作成」を押してください。"),
                ("2   部品を選ぶ","背景をクリックして選択を解除し、箱の辺をクリックします。左上の「角丸」で半径 1 mm を試せます。"),
                ("3   保存する","Ctrl+S で編集用に保存します。印刷する部品を選び、「印刷」から STL を出力します。")]:
            form.addRow(D.label(step,"status"))
            line=D.label(body)
            line.setWordWrap(True)
            form.addRow(line)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"ケースと蓋を開く")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec_():
            self.run("ケースと蓋")

    def undo_last(self):
        if App.ActiveDocument and App.ActiveDocument.UndoCount and not App.ActiveDocument.HasPendingTransaction:
            Review.restore(App.ActiveDocument,1)
            self.refresh()

    def switch(self,tab):
        self.tab=tab
        self.search.clear()
        self.filter()
        self.scroll.verticalScrollBar().setValue(0)

    def standard(self):
        selected = self.selection()
        queue = [s.Object for s in selected]
        visited = set()
        target = None
        while queue:
            obj = queue.pop(0)
            if obj.Name in visited:
                continue
            visited.add(obj.Name)
            if obj.TypeId=="App::VarSet" and hasattr(obj,"OuterX"):
                target = obj
                break
            if target is None and obj.TypeId in M.dims:
                target = obj
            queue.extend(obj.OutList)
        Gui.activateWorkbench("PartWorkbench")
        for widget in Gui.getMainWindow().findChildren(Q.QDockWidget):
            if widget.objectName() in ("Combo View","Tree view","Property view","Model"):
                widget.show()
        if target:
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(target)

    def star(self,k):
        self.stars.symmetric_difference_update([k])
        prefs.SetString("Stars","|".join(sorted(self.stars)))
        self.update_stars()
        Gui.getMainWindow().statusBar().showMessage(k+(" を「便利」のお気に入りに追加しました。" if k in self.stars else " をお気に入りから外しました。"),4500)

    def update_stars(self):
        grid = self.sections[0][1].layout()
        names = self.sections[0][2]
        names.clear()
        for k,btn in self.favs.items():
            grid.removeWidget(btn)
            btn.hide()
            if k in self.stars:
                i = len(names)
                grid.addWidget(btn,i//2,i%2)
                names.append(k)
        self.filter()

    def change_level(self,index):
        prefs.SetInt("Level",index)
        self.filter()

    def filter(self,*args):
        query=self.search.text().strip().lower()
        limited=set()
        if self.level.currentIndex()<2:
            limited.update(("面を合わせる","円形複製","スナップ"))
        if self.level.currentIndex()==0:
            limited.update(("自動分割","分割STL出力","等間隔複製","マウスで移動","磁石穴","ベアリングホルダー","パイプ固定具","基板用ボス"))
        found=False
        for tab,button in self.nav.items():
            button.setChecked(not query and self.tab==tab)
        for i,(header,body,names) in enumerate(self.sections):
            opened=bool(query) or header.isChecked()
            header.setIcon(D.icon("down" if opened else "right"))
            show=False
            grid=body.layout()
            pos=0
            for k in names:
                btn=(self.buttons if i else self.favs)[k]
                match=(query in (k+" "+ALIASES.get(k,"")+" "+header.text()).lower() if query else not i or k not in limited)
                btn.setVisible(match)
                if match:
                    grid.addWidget(btn,pos//2,pos%2)
                    pos+=1
                    show=True
            show=show and (bool(i) if query else self.categories[i]==self.tab)
            found |= show
            header.setVisible(show)
            body.setVisible(show and opened)
        self.empty.setVisible(not found)
        self.scroll.verticalScrollBar().setValue(0)
        for widget in (self.options,self.level,self.show_sizes,self.check,self.explain):
            widget.setVisible(not query and self.tab=="便利")

    def dimensions(self,a):
        main = Gui.getMainWindow()
        mdi = main.findChild(Q.QMdiArea)
        if not a or a.TypeId not in M.dims:
            self.overlay.hide()
            return
        keys = M.dims[a.TypeId]
        for i,h in enumerate(self.handles):
            h.setVisible(i<len(keys))
            if i<len(keys) and h.origin is None:
                key = keys[i]
                val = getattr(a,key).Value*(2 if key=="Radius" else 1)
                h.setText("%s  %g mm" % (labels[key],val))
        self.overlay.adjustSize()
        area = mdi or main.centralWidget()
        if not area or Q.QApplication.activeModalWidget():
            self.overlay.hide()
            return
        pos = area.mapTo(main,C.QPoint(8,8))
        self.overlay.move(pos)
        self.overlay.show()
        self.overlay.raise_()

    def detach(self):
        if self.root is not None:
            self.root.removeChild(self.node)
            self.root = None

    def selection(self):
        return [s for s in Gui.Selection.getSelectionEx() if hasattr(s.Object,"Shape")
                and not s.Object.Shape.isNull() and s.Object.Shape.Solids]

    def refresh(self):
        compact=Gui.getMainWindow().width()<1280
        if compact!=self.compact:
            self.compact=compact
            if not self.guide.job and not self.guide.steps and not self.guide.input.toPlainText():
                self.guide.setVisible(not compact)
        doc = Gui.activeDocument()
        view = doc.activeView() if doc else None
        root = view.getSceneGraph() if self.check.isChecked() and hasattr(view,"getSceneGraph") else None
        if root != self.root:
            self.detach()
            self.root = root
            if root is not None:
                root.addChild(self.node)
        sel = self.selection() if doc else []
        n = len(sel)
        a = sel[0].Object if n else None
        sub = sel[0].SubElementNames if n else []
        face = n==1 and len(sub)==1 and sub[0].startswith("Face")
        active = {"四角柱","円柱","球","全体表示"}
        if n:
            active.add("STL出力")
        if n==1:
            active.update(["移動","回転","複製","ベッドに置く","マウスで移動"])
            if a.TypeId in M.dims:
                active.add("寸法変更")
            if face:
                active.add("貫通穴")
                if a.TypeId=="Part::Box":
                    active.add("面を伸縮")
            if sub and all(k.startswith("Edge") for k in sub):
                active.add("角丸")
        if n==2:
            active.update(["合体","くり抜き","中心を揃える"])
        active.add("ケースと蓋")
        if n:
            active.update(["定規","Bambu Studio","干渉チェック"])
        if n==1:
            active.update(["円形複製","等間隔複製"])
            if a.TypeId=="Part::Box":
                active.add("空洞化")
            if face:
                active.update(["ネジ通し穴","磁石穴","文字入れ"])
            if "角丸" in active:
                active.add("面取り")
        if n==2:
            active.add("位置合わせ")
        active.update(Templates.TEMPLATES)
        active.update(["プロンプト集","輪郭を立体化","写真の浮き彫り"])
        if doc:
            active.update(["操作履歴","別版を保存"])
        if n:
            active.update(["モデル分析","次の加工","分割STL出力"])
        if n==1:
            active.update(["自動分割","肉厚チェック"])
        if n==2:
            active.update(["面を合わせる","スナップ","2部品を再配置"])
        self.measurements.update(view,a if n==1 and self.show_sizes.isChecked() else None)
        self.dimensions(a if n==1 else None)
        self.guide.update_selection(sel)
        horizontal=False
        if face:
            f=sel[0].SubObjects[0]
            horizontal=isinstance(f.Surface,T.Part.Plane) and abs(f.normalAt(0,0).z)>.999999
            if not horizontal:
                active.difference_update(["貫通穴","ネジ通し穴"])
            if not horizontal or f.normalAt(0,0).z<0:
                active.difference_update(["文字入れ","磁石穴"])
        if n!=2 or not all(len(s.SubObjects)==1 and s.SubObjects[0].ShapeType=="Face" and isinstance(s.SubObjects[0].Surface,T.Part.Plane) for s in sel):
            active.discard("面を合わせる")
        self.undo.setEnabled(bool(App.ActiveDocument and App.ActiveDocument.UndoCount and not App.ActiveDocument.HasPendingTransaction))
        title="初めての方へ"
        hint="寸法を入れるだけで、蓋付きの箱を作れます。"
        choices=["ケースと蓋","使い方"]
        if not n and App.ActiveDocument and App.ActiveDocument.Objects:
            title="部品を選んでください"
            hint="面や辺をクリックすると、ここに使える操作が表示されます。"
            choices=["全体表示","使い方"]
        if n:
            title=a.Label if n==1 else f"{n} 個を選択中"
            if n==1:
                b=a.Shape.BoundBox
                size=" × ".join(f"{x:.2f}".rstrip("0").rstrip(".") for x in (b.XLength,b.YLength,b.ZLength))
                title+="   "+size+" mm"
            if n==2:
                hint="最初の部品を基準に位置を合わせます。"
                choices=["位置合わせ","合体"]
            elif n>2:
                hint="選択した部品をまとめて書き出せます。"
                choices=["STL出力","分割STL出力"]
            elif face:
                if horizontal:
                    hint="水平面を選択中。穴は上下に貫通します。"
                    choices=["貫通穴","文字入れ" if f.normalAt(0,0).z>0 else "定規"]
                else:
                    hint="穴あけは水平な面を選んでください。"
                    choices=["面を伸縮" if "面を伸縮" in active else "移動","モデル分析"]
            elif "角丸" in active:
                hint=f"辺を {len(sub)} 本選択中。Ctrlで辺を追加できます。"
                choices=["角丸","面取り"]
            else:
                hint="面を選ぶと穴あけ、辺を選ぶと角丸が使えます。"
                choices=["寸法変更" if "寸法変更" in active else "移動","複製"]
            if not all(M.inside(s.Object.Shape) for s in sel):
                title="範囲外  ·  "+title
                if n==1 and max(b.XLength,b.YLength,b.ZLength)>180:
                    hint="180 mm を超えています。分割を検討してください。"
                    choices=["自動分割","モデル分析"]
        if self.selectionTitle.toolTip()!=title:
            self.selectionTitle.setStyleSheet("color:#a34215;" if title.startswith("範囲外") else "")
        self.selectionTitle.setToolTip(title)
        self.selectionTitle.setText(self.selectionTitle.fontMetrics().elidedText(title,C.Qt.ElideRight,max(220,self.width()-54)))
        self.tip.setText(hint)
        help_text=""
        if self.search.text().strip():
            matches=[k for k,btn in self.buttons.items() if not btn.isHidden()]
            if matches and not any(k in active for k in matches):
                help_text=HELP.get(matches[0],"先に加工したい部品を選んでください。")
        elif self.tab=="加工":
            help_text="辺を選ぶと角丸、水平な面を選ぶと穴あけが使えます。"
        elif self.tab=="配置":
            help_text="位置合わせは、固定側を選んでから Ctrl を押して移動側を選びます。"
        elif self.tab=="印刷":
            help_text="印刷する部品を選んでください。編集用には Ctrl+S で保存します。"
        if not self.search.text() and self.level.currentIndex()<2 and self.tab!="便利":
            help_text+=(" " if help_text else "")+"「便利」で表示レベルを変更できます。"
        self.selectionHelp.setText(help_text)
        self.selectionHelp.setVisible(bool(help_text))
        for btn,k in zip(self.quick,choices):
            if btn.property("command")!=k:
                btn.setProperty("command",k)
                btn.setText(k)
                btn.setToolTip(HELP.get(k,k))
                btn.setIcon(D.icon("book" if k=="使い方" else k,"#ffffff" if btn==self.quick[0] else "#117a70"))
        for key,btn in self.buttons.items():
            btn.setEnabled(key in active)
            self.favs[key].setEnabled(key in active)

    def ask(self,title,fields):
        dlg = Q.QDialog(self)
        dlg.setWindowTitle(title)
        form = D.dialog(dlg,title,HELP.get(title,"入力した寸法で形を作成します。" if title in Templates.TEMPLATES else ""))
        boxes = []
        for key,value,minimum in fields:
            if key in Templates.COUNTS:
                box=Q.QSpinBox()
                box.setRange(1,24)
            elif key=="総数":
                box = Q.QSpinBox()
                box.setRange(2,100)
            else:
                box = D.Measure()
                box.setRange(minimum,10000)
                box.setDecimals(3)
                box.setSingleStep(.1 if value<5 and title!="回転" else 1)
                box.setAlignment(C.Qt.AlignRight)
                box.setKeyboardTracking(False)
                box.setSuffix(" °" if title=="回転" else " mm")
            box.setValue(value)
            form.addRow(key,box)
            boxes.append(box)
        if title in types or title=="寸法変更":
            doc = App.ActiveDocument
            if title in types:
                preview = M.make(doc,types[title],[b.value() for b in boxes])
                doc.recompute()
                view = Gui.activeDocument().activeView()
                view.viewAxonometric()
                view.fitAll()
            else:
                preview = self.selection()[0].Object
            def update(*args):
                M.resize(preview,[b.value() for b in boxes])
                doc.recompute()
                if title in types:
                    c = M.center(preview)
                    M.shift(preview,V(90-c.x,90-c.y,-preview.Shape.BoundBox.ZMin))
                    doc.recompute()
            for box in boxes:
                box.valueChanged.connect(update)
            form.addRow(D.label("プレビュー中  ·  キャンセルで元に戻ります","status"))
        buttons = Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"作成" if title in types or title in Templates.TEMPLATES or title=="ケースと蓋" else "確定")
        if title=="ケースと蓋":
            note=D.label("","status")
            note.setWordWrap(True)
            form.addRow(note)
            def check_case(*args):
                x,y,z,t,g=[b.value() for b in boxes]
                ok=min(x,y)>4*t+2*g and z>2*t
                buttons.button(Q.QDialogButtonBox.Ok).setEnabled(ok)
                note.setStyleSheet("color:#09685f;" if ok else "color:#ac4316;")
                note.setText(f"箱の内寸（蓋を除く）\n{x-2*t:g} × {y-2*t:g} × {z-t:g} mm" if ok else
                             "肉厚かすき間を小さくするか、箱を大きくしてください。")
            for b in boxes:
                b.valueChanged.connect(check_case)
            check_case()
        buttons.accepted.connect(dlg.accept)
        boxes[0].setFocus()
        boxes[0].selectAll()
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        dlg.move(self.mapToGlobal(C.QPoint(6,90)))
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            raise InterruptedError()
        if title in types:
            doc.removeObject(preview.Name)
        return [b.value() for b in boxes]

    def choose(self,title,items):
        item,ok = Q.QInputDialog.getItem(self,title,title,items,0,False)
        if not ok:
            raise InterruptedError()
        return items.index(item)

    def bambu(self,objs):
        exe = prefs.GetString("BambuExe",r"C:\Program Files\Bambu Studio\bambu-studio.exe")
        if not os.path.isfile(exe):
            exe = Q.QFileDialog.getOpenFileName(self,"Bambu Studio を選択","","Bambu Studio (bambu-studio.exe)")[0]
            if not exe:
                return
            prefs.SetString("BambuExe",exe)
        path = os.path.join(tempfile.mkdtemp(prefix="PrintCAD-"),"PrintCAD.stl")
        M.export(objs,path)
        subprocess.Popen([exe,path])

    def run(self,k):
        transaction = False
        try:
            if k=="プロンプト集":
                Review.library(self.guide)
                return
            d = App.ActiveDocument or App.newDocument()
            view = Gui.getDocument(d.Name).activeView()
            sel = self.selection()
            objs = [s.Object for s in sel]
            a = objs[0] if objs else None
            if k=="操作履歴":
                Review.timeline(self,d)
                return
            if k=="別版を保存":
                path=Q.QFileDialog.getSaveFileName(self,k,"Design-v2.FCStd","FreeCAD (*.FCStd)")[0]
                if path:
                    path=path if path.lower().endswith(".fcstd") else path+".FCStd"
                    if os.path.exists(path):
                        raise ValueError("別版用に新しい名前を指定してください。")
                    d.saveCopy(path)
                return
            if k=="モデル分析":
                Q.QMessageBox.information(self,k,"\n\n".join(Review.analyze(o) for o in objs[:6]))
                return
            if k=="干渉チェック":
                hits=M.collisions(objs)
                report="\n".join(f"{left} と {right}　{v:.6g} mm³" for left,right,v in hits)
                Q.QMessageBox.information(self,k,"重なりを検出（最大8組）\n"+report if hits else
                    f"選択した {len(objs)} 部品内で、体積を持つ重なりは見つかりませんでした。")
                return
            if k=="次の加工":
                self.guide.suggest()
                return
            if k=="分割STL出力":
                folder=Q.QFileDialog.getExistingDirectory(self,"出力先を選択")
                if folder:
                    out=tempfile.mkdtemp(prefix="PrintCAD-",dir=folder)
                    for i,obj in enumerate(objs,1):
                        M.export([obj],os.path.join(out,f"{i:02}-{obj.Name}.stl"))
                    Q.QMessageBox.information(self,k,f"{len(objs)}個を個別に保存しました。\n"+out)
                return
            if k=="肉厚チェック":
                threshold=self.ask(k,[("警告する厚さ未満",1.2,.01)])[0]
                count,issues=Print.inspect_walls(a.Shape,threshold)
                if issues:
                    Gui.Selection.clearSelection()
                    for index,_ in issues:
                        Gui.Selection.addSelection(a,"Face"+str(index))
                report="\n".join(f"面 {i}　{v:.3f} mm" for i,v in issues[:12])
                Q.QMessageBox.information(self,k,f"{count} 点で測定。薄い候補 {len(issues)} 面を選択。\n部分測定のため見落としがあります。\n"+report)
                return
            if k=="全体表示":
                view.fitAll()
                return
            if k=="マウスで移動":
                for dock in self.hiddenItems:
                    if dock.objectName() in ("Tasks","Task panel","Combo View"):
                        dock.show()
                Gui.activeDocument().setEdit(a.Name,1)
                return
            if k=="定規":
                Q.QMessageBox.information(self,k,T.measure(sel))
                return
            if k in ("STL出力","Bambu Studio"):
                if any(not M.inside(o.Shape) for o in objs):
                    if Q.QMessageBox.question(self,k,"造形範囲外です。出力しますか？",
                            Q.QMessageBox.Yes|Q.QMessageBox.No,Q.QMessageBox.No)!=Q.QMessageBox.Yes:
                        return
                if k=="Bambu Studio":
                    self.bambu(objs)
                    return
                path = Q.QFileDialog.getSaveFileName(self,k,"PrintCAD.stl","STL (*.stl)")[0]
                if path:
                    M.export(objs,path if path.lower().endswith(".stl") else path+".stl")
                return
            d.openTransaction(k)
            transaction = True
            result = a
            more = []
            offset = [("中心から X",0,-10000),("中心から Y",0,-10000)]
            if k=="2部品を再配置":
                T.arrange_pair(*objs)
                M.check_export(objs)
                more=[objs[1]]
            elif k in Templates.TEMPLATES:
                size="M3"
                if k in ("規格スペーサー","平座金"):
                    options=list(Templates.SIZES)
                    size=options[self.choose("通し穴の呼び径",options)]
                fields=[(key,value,0 if key in ("穴径補正","片側すき間","すき間") else .01)
                        for key,value in Templates.TEMPLATES[k]]
                if k in ("規格スペーサー","平座金"):
                    fields[0]=("外径",max(fields[0][1],Templates.SIZES[size]+4),.01)
                result=Templates.build(d,k,self.ask(k,fields),size)
            elif k in ("輪郭を立体化","写真の浮き彫り"):
                result=ImageTools.dialog(self,d,k=="写真の浮き彫り")
            elif k=="自動分割":
                style=self.choose("接合方法",["分割のみ","丸ダボと穴","角ダボと穴","磁石穴のみ"])
                fields=[("各軸の上限",175,10)]
                if style:
                    fields.extend([("直径・角幅",4,1),("片側深さ",5,1),("片側すき間",.2,0)])
                limit,*args=self.ask(k,fields)
                pieces,pins=Print.split(a,limit,style,*args)
                result=pieces[0]
                more=pieces[1:]+pins
            elif k in ("面を合わせる","スナップ"):
                mode=4 if k=="面を合わせる" else self.choose("固定側 → 移動側",["頂点・辺の中点・面の中心","立体の中心","外接箱の最小点","外接箱の最大点"])
                result=ViewTools.snap(sel,mode)
            elif k=="ケースと蓋":
                fields = [("外幅",80,1),("外奥行",55,1),("本体高さ",25,1),("肉厚・蓋厚",2,0.1),("片側すき間",0.25,0)]
                result,lid = T.case_pair(d,*self.ask(k,fields))
                more.append(lid)
            elif k=="空洞化":
                result = T.hollow(a,self.ask(k,[("壁・底厚",2,0.1)])[0])
            elif k=="磁石穴":
                result = T.pocket(a,sel[0].SubObjects[0],*self.ask(k,[("直径",6.2,0.1),("深さ",2.1,0.1)]+offset))
            elif k=="ネジ通し穴":
                sizes = [2,2.5,3,4,5,6,8,10]
                size = sizes[self.choose(k,["M%g" % v for v in sizes])]
                result = M.hole(a,sel[0].SubObjects[0],*self.ask(k,[("穴径（実測で調整）",size+0.4,0.1)]+offset))
            elif k=="文字入れ":
                text,ok = Q.QInputDialog.getText(self,k,"文字（水平な上面）")
                if not ok:
                    raise InterruptedError()
                font = os.path.join(os.environ.get("WINDIR",r"C:\Windows"),"Fonts","meiryo.ttc")
                if not os.path.isfile(font):
                    font = Q.QFileDialog.getOpenFileName(self,k,"","Font (*.ttf *.ttc *.otf)")[0]
                result = T.lettering(a,sel[0].SubObjects[0],text,font,*self.ask(k,[("文字サイズ",6,0.1),("高さ（負で彫刻）",0.8,-100)]+offset))
            elif k=="位置合わせ":
                mode = self.choose(k,["中心を一致","右に接触 +X","左に接触 −X","奥に接触 +Y","手前に接触 −Y","上に接触 +Z","下に接触 −Z"])
                T.align(a,objs[1],mode)
                result = objs[1]
            elif k in ("等間隔複製","円形複製"):
                circular = k=="円形複製"
                fields = [("半径（中心は左側）",25,0.01)] if circular else [("間隔 "+axis,45 if axis=="X" else 0,-10000) for axis in "XYZ"]
                values = self.ask(k,[("総数",4,2)]+fields)
                if not any(values[1:]):
                    raise ValueError("間隔を指定してください")
                more = T.pattern(a,circular,*values)
            elif k=="面取り":
                r = self.ask(k,[("幅",1,0.01)])[0]
                result = d.addObject("Part::Chamfer","Chamfer")
                result.Base = a
                result.Edges = [(int(key[4:]),r,r) for key in sel[0].SubElementNames]
                a.Visibility = False
            elif k in types or k=="寸法変更":
                kind = types[k] if k in types else a.TypeId
                fields = []
                for key in M.dims[kind]:
                    val = 20 if key=="Height" else 40
                    if k=="寸法変更":
                        val = getattr(a,key).Value*(2 if key=="Radius" else 1)
                    fields.append((labels[key],val,0.01))
                values = self.ask(k,fields)
                if k in types:
                    result = M.make(d,kind,values)
                    result.Label = k
                else:
                    M.resize(a,values)
            elif k in ("移動","回転","複製"):
                xyz = self.ask(k,[(axis+" 方向" if k!="回転" else axis+" 軸",0,-10000) for axis in "XYZ"])
                if k=="回転":
                    for axis,angle in zip([V(1,0,0),V(0,1,0),V(0,0,1)],xyz):
                        M.rotate(a,axis,angle)
                else:
                    if k=="複製":
                        result = d.copyObject(a,True)
                    M.shift(result,V(*xyz))
            elif k=="ベッドに置く":
                M.shift(a,V(0,0,-a.Shape.BoundBox.ZMin))
            elif k=="中心を揃える":
                delta = M.center(a)-M.center(objs[1])
                M.shift(objs[1],V(delta.x,delta.y,0))
            elif k in ("合体","くり抜き"):
                result = M.combine(a,objs[1],k=="くり抜き")
            elif k=="面を伸縮":
                M.stretch(a,sel[0].SubObjects[0],self.ask(k,[("外向き（負で縮小）",5,-10000)])[0])
            elif k=="貫通穴":
                values = self.ask(k,[("直径",5,0.01),("立体中心から X",0,-10000),("立体中心から Y",0,-10000)])
                result = M.hole(a,sel[0].SubObjects[0],*values)
            elif k=="角丸":
                r = self.ask(k,[("半径",2,0.01)])[0]
                result = d.addObject("Part::Fillet","Round")
                result.Base = a
                result.Edges = [(int(key[4:]),r,r) for key in sel[0].SubElementNames]
                a.Visibility = False
            d.recompute()
            if not result.isValid() or result.Shape.isNull() or not result.Shape.Solids or not result.Shape.isValid():
                raise ValueError("形状を作成できません。寸法や選択を確認してください。")
            for item in more:
                valid(item)
            d.commitTransaction()
            transaction = False
            Gui.getMainWindow().statusBar().showMessage(k+" が完了しました。Ctrl+Z で取り消せます。",4500)
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(result)
            for obj in more:
                Gui.Selection.addSelection(obj)
            if k in types or more or k in Templates.TEMPLATES or k in ("輪郭を立体化","写真の浮き彫り"):
                self.refresh()
                view.viewAxonometric()
                view.fitAll()
            if k=="自動分割":
                Q.QMessageBox.information(self,k,f"部品 {len(pieces)} 個・別体ダボ {len(pins)} 個。組み立て位置に表示しています。選択したまま「分割STL出力」で個別に保存できます。")
        except Exception as err:
            if transaction:
                d.abortTransaction()
                d.recompute()
            if not isinstance(err,InterruptedError):
                self.guide.failure(k,str(err))
                Q.QMessageBox.warning(self,"PrintCAD",str(err))

def start():
    global panel
    if panel:
        return
    main = Gui.getMainWindow()
    panel = Panel(main)
    panel.hiddenItems = []
    for w in main.findChildren(Q.QToolBar)+main.findChildren(Q.QDockWidget):
        if w.parent()!=main or not w.isVisible() or w==panel:
            continue
        if isinstance(w,Q.QToolBar) and not w.findChildren(Q.QComboBox):
            panel.hiddenItems.append(w)
            w.hide()
        elif w.objectName() in ("Combo View","Tree view","Property view"):
            panel.hiddenItems.append(w)
            w.hide()
    main.addDockWidget(C.Qt.LeftDockWidgetArea,panel)
    main.addDockWidget(C.Qt.RightDockWidgetArea,panel.guide)
    panel.show()
    panel.guide.setVisible(not panel.compact)
    def settle():
        if panel is None:
            return
        for dock in main.findChildren(Q.QDockWidget):
            if dock is not panel and dock is not panel.guide and dock.isVisible() and main.dockWidgetArea(dock)==C.Qt.LeftDockWidgetArea and dock.objectName() in ("Combo View","Tree view","Property view","Tasks","Task panel","Model"):
                if dock not in panel.hiddenItems:
                    panel.hiddenItems.append(dock)
                dock.hide()
        main.resizeDocks([panel,panel.guide],[332,342],C.Qt.Horizontal)
    C.QTimer.singleShot(100,settle)

def stop():
    global panel
    if panel:
        panel.timer.stop()
        panel.guide.cancel()
        Gui.getMainWindow().removeDockWidget(panel.guide)
        panel.guide.deleteLater()
        panel.overlay.hide()
        panel.overlay.deleteLater()
        panel.detach()
        panel.measurements.update(None,None)
        for w in panel.hiddenItems:
            try:
                w.show()
            except RuntimeError:
                pass
        Gui.getMainWindow().removeDockWidget(panel)
        panel.deleteLater()
        panel = None


