"""Local model inspection and reusable Japanese design prompts."""
import json
import FreeCAD as App
try:
    from PySide6 import QtWidgets as Q
except ImportError:
    from PySide2 import QtWidgets as Q

NAMES = {"Box":"直方体","Cylinder":"円柱","Sphere":"球","Cut":"切り抜き","Fuse":"合体",
         "Common":"共通部分","Fillet":"角丸","Chamfer":"面取り","Extrusion":"押し出し",
         "SketchObject":"スケッチ","VarSet":"寸法設定","Feature":"立体","MultiFuse":"一括合体",
         "Pocket":"ポケット","Pad":"パッド","Body":"ボディ","Cone":"円錐"}
def name(o):
    key=o.TypeId.split("::")[-1]
    return NAMES.get(key,key)

def analyze(o):
    b=o.Shape.BoundBox
    tree=[o]+list(o.OutListRecursive)
    case=next((p for p in tree if p.TypeId=="App::VarSet" and hasattr(p,"OuterX")),None)
    holes=[p.Tool for p in tree if p.TypeId=="Part::Cut" and p.Tool.TypeId=="Part::Cylinder"]
    info=[f"{name(o)}　外寸 XYZ {b.XLength:g} × {b.YLength:g} × {b.ZLength:g} mm",
          f"体積 {o.Shape.Volume/1000:.2f} cm³　立体 {len(o.Shape.Solids)}　面 {len(o.Shape.Faces)}"]
    if case:
        info.append(f"ケース系　設計肉厚 {case.Wall.Value:g} mm　片側すき間 {case.Clearance.Value:g} mm")
    if holes:
        info.append(f"円柱での切削 {len(holes)} 回　工具径 mm "+", ".join(f"{h.Radius.Value*2:g}" for h in holes[:16]))
    if max(b.XLength,b.YLength,b.ZLength)>180:
        info.append("180 mm超。分割を検討")
    info.append("構成（結果から元形状へ） "+" / ".join(name(p) for p in tree[:30]))
    return "\n".join(info)

def history(doc):
    return [str(s).replace("PrintCAD AI 設計","AIによる加工").replace("Add object","部品を追加")
            for s in doc.UndoNames]

def restore(doc,count):
    if not 1<=count<=doc.UndoCount or doc.HasPendingTransaction:
        raise ValueError("作業中の編集を終了してください。")
    for _ in range(count):
        doc.undo()
    doc.recompute()

def timeline(owner,doc):
    items=history(doc)
    if not items:
        Q.QMessageBox.information(owner,"履歴","この文書に戻せる操作はありません。")
        return
    options=[f"{i} 手戻す ｜ {s} の直前" for i,s in enumerate(items,1)]
    n=owner.choose("操作履歴（新しい順）",options)+1
    if Q.QMessageBox.question(owner,"履歴から戻す",f"{n} 手を取り消します。続けますか？",
            Q.QMessageBox.Yes|Q.QMessageBox.No,Q.QMessageBox.No)==Q.QMessageBox.Yes:
        restore(doc,n)

LIBRARY=[
 ("収納","内寸指定のケース","内寸{内幅}×{内奥行}×{内高さ} mm、肉厚{厚み} mmのケースと蓋を作って。片側すき間0.25 mm。",[60,40,20,2]),
 ("収納","蓋の調整","選択したケースの片側すき間を{すき間} mmに変更して。",[0.35]),
 ("DIY","四隅固定プレート","幅{幅}、奥行{奥行}、厚さ{厚さ} mmの板を作り、各端から{距離} mmに直径{穴径} mmの四隅穴をあけて。",[80,50,5,8,3.4]),
 ("DIY","スケッチから板","長方形のスケッチを幅{幅}×奥行{奥行} mmで作り、{高さ} mm押し出して。",[50,30,5]),
 ("固定部品","筒型スペーサー","直径{外径} mm、高さ{高さ} mmの円柱の中央に直径{内径} mmの貫通穴を作って。",[10,8,3.4]),
 ("固定部品","磁石の埋め込み","選択した立体の上面中央に径{穴径} mm、深さ{深さ} mmの磁石穴を作って。",[6.2,2.1]),
 ("機械部品","円形配置","選択した部品を半径{半径} mmで合計{総数}個に円形複製して。",[25,6]),
 ("スマホ用品","スタンドの台座","横{幅}×奥行{奥行}×高さ{高さ} mmのスタンド用台座を作り、四隅を半径3mmで丸めて。",[85,65,8]),
 ("印刷","印刷前の相談","A1 mini、PLA向けに選択したモデルの印刷方向、肉厚、分割の注意点を教えて。",[]),
 ("印刷","改善案の比較","選択した部品の使い勝手と印刷しやすさを改善する案を3つ比較して。",[])]

def library(guide):
    import re
    dlg=Q.QDialog(guide)
    dlg.setWindowTitle("プロンプト集")
    layout=Q.QVBoxLayout(dlg)
    prefs=guide.prefs
    stars=set(prefs.GetString("PromptStars","").split("|"))
    cat=Q.QComboBox()
    cat.addItems(["すべて","★ お気に入り"]+list(dict.fromkeys(r[0] for r in LIBRARY)))
    search=Q.QLineEdit()
    search.setPlaceholderText("用途・加工名を検索")
    names=Q.QComboBox()
    fav=Q.QCheckBox("★ お気に入りに登録")
    for w in (cat,search,names,fav):
        layout.addWidget(w)
    form=Q.QFormLayout()
    layout.addLayout(form)
    preview=Q.QPlainTextEdit()
    preview.setReadOnly(True)
    layout.addWidget(preview)
    use=Q.QPushButton("入力欄へ送る（未送信）")
    layout.addWidget(use)
    boxes={}
    def update(*_):
        if names.currentIndex()>=0:
            preview.setPlainText(LIBRARY[names.currentData()][2].format(**{k:f"{v.value():g}" for k,v in boxes.items()}))
    def pick(*_):
        while form.rowCount():
            form.removeRow(0)
        boxes.clear()
        preview.clear()
        use.setEnabled(names.currentIndex()>=0)
        fav.setEnabled(use.isEnabled())
        if not use.isEnabled():
            return
        _,title,fmt,values=LIBRARY[names.currentData()]
        fav.setChecked(title in stars)
        for k,value in zip(re.findall(r"{([^}]+)}",fmt),values):
            box=Q.QSpinBox() if k=="総数" else Q.QDoubleSpinBox()
            box.setRange(2,20) if k=="総数" else box.setRange(0.01,1000)
            box.setValue(value)
            box.valueChanged.connect(update)
            boxes[k]=box
            form.addRow(k+("" if k=="総数" else " mm"),box)
        update()
    def populate(*_):
        names.blockSignals(True)
        names.clear()
        for i,(c,title,fmt,_) in enumerate(LIBRARY):
            if (cat.currentIndex()==0 or cat.currentText()==c or
                    cat.currentIndex()==1 and title in stars) and search.text().lower() in (c+title+fmt).lower():
                names.addItem(title,i)
        names.blockSignals(False)
        pick()
    def toggle(yes):
        (stars.add if yes else stars.discard)(names.currentText())
        prefs.SetString("PromptStars","|".join(sorted(stars)))
    fav.clicked.connect(toggle)
    names.currentIndexChanged.connect(pick)
    search.textChanged.connect(populate)
    cat.currentIndexChanged.connect(populate)
    use.clicked.connect(dlg.accept)
    populate()
    if dlg.exec_():
        guide.mode.setCurrentIndex(0 if LIBRARY[names.currentData()][0]=="印刷" else 1)
        guide.input.setPlainText(preview.toPlainText())
        guide.show()
        guide.raise_()
