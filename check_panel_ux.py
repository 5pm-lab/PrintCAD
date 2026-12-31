"""Capture the real PrintCAD dock in isolated FreeCAD profiles."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
folder=Path("qa")/("panel"+"".join(A.Version()[:2]))/sys.argv[1]
folder.mkdir(exist_ok=True,parents=True)
overview=Q.QWidget()
cards=Q.QGridLayout(overview)
cards.setContentsMargins(0,0,0,0)
def show(name):
    p.refresh()
    wait_ms(140)
    assert p.grab().save(str(folder/(name+".png")))
    if name in ("start","face","edge","multi"):
        i=("start","face","edge","multi").index(name)
        card=Q.QLabel()
        card.setPixmap(p.grab(C.QRect(0,0,p.width(),p.search.mapTo(p,C.QPoint(0,0)).y()-1)))
        cards.addWidget(card,i//2,i%2,C.Qt.AlignTop)
    print(name,p.selectionTitle.text(),flush=True)
show("start")
assert p.quick[0].text()=="練習を始める"
a=u.M.make(d,"Part::Box",[60,40,20])
d.recompute()
for key,sub in (("face","Face6"),("side","Face1"),("edge","Edge1"),("part","")):
    G.Selection.clearSelection()
    if sub: G.Selection.addSelection(a,sub)
    else: G.Selection.addSelection(a)
    show(key)
    assert ("面積" if key in ("face","side") else "長さ" if key=="edge" else "外寸") in p.tip.text()
a.Label="引き出しの奥に入れる充電器用ケース（仕切り付き）"
show("long")
assert p.selected_name.toolTip()==a.Label
p.switch("印刷")
assert p.quick[0].text()=="印刷チェック"
second=u.M.make(d,"Part::Box",[20,20,10])
d.recompute()
G.Selection.clearSelection()
G.Selection.addSelection(a)
G.Selection.addSelection(second)
show("multi")
overview.adjustSize()
assert overview.grab().save(str(folder/"overview.png"))
assert p.quick[0].text()=="分割STL出力"
p.switch("収納")
G.Selection.clearSelection()
show("rack")
p.search.setText("穴")
show("search")
assert "検索結果" in p.selectionTitle.text()
p.search.clear()
p.switch("作成")
fresh=A.newDocument()
p.refresh()
p.quick[0].click()
assert p.lesson==0
p.quick[1].click()
assert p.lesson is None
A.closeDocument(A.ActiveDocument.Name)
A.closeDocument(fresh.Name)
A.closeDocument(d.Name)
w.close()
wait_ms(300)
