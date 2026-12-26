"""Interaction checks. Run with an isolated profile installed by verify_package.ps1."""
import os,time,math,faulthandler
from pathlib import Path
from unittest.mock import patch
import FreeCAD as A,FreeCADGui as G
faulthandler.dump_traceback_later(120,exit=True)
assert "PrintCAD-" in A.getUserAppDataDir()
G.showMainWindow()
w=G.getMainWindow()
w.setWindowOpacity(0)
w.showNormal()
w.resize(1440,900)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as u
from printcad_edit import C,Q,V
p=u.panel
e=p.editor
d=A.newDocument()
v=G.activeDocument().activeView()
ver="".join(A.Version()[:2])
folder=Path("qa")/ver
folder.mkdir(parents=True,exist_ok=True)
def activate(doc):
    mdi=w.findChild(Q.QMdiArea)
    for sub in mdi.subWindowList():
        if sub.widget().inherits("Gui::View3DInventor"):
            mdi.setActiveSubWindow(sub)
            break

def pump(n=5):
    for i in range(n):
        G.updateGui()
        time.sleep(.04)
def shot(name):
    pump()
    assert w.grab().save(str(folder/(name+".png")))
def choose(a,sub=""):
    G.Selection.clearSelection()
    if a:
        G.Selection.addSelection(a,sub) if sub else G.Selection.addSelection(a)
    p.refresh()
def fail(*args):
    raise AssertionError(args[-1])
Q.QMessageBox.warning=fail
pump()
activate(d)
pump()
a=u.M.make(d,"Part::Box",[40,30,20])
b=u.M.make(d,"Part::Box",[12,10,10])
u.M.shift(b,V(45,0,0))
d.recompute()
v.viewAxonometric()
v.fitAll()
choose(a,"Face6")
pump()
print("Area",e.area.metaObject().className(),e.area.size(),v.getSize(),e.bar.size(),[b.width() for b in (e.snap,e.magnet,e.handles)],flush=True)
assert "上面" in p.selectionTitle.text() and "文字入れ" in p.context_ops
assert "磁石穴" in p.context_ops and "貫通穴" in p.context_ops
assert all(k in u.context_ids for k in p.context_ops)
assert p.allOps.isVisible() and sum(not b.isHidden() for b in p.quick)==4
p.allOps.click()
assert {btn.text() for btn in p.quick if not btn.isHidden()}==set(p.context_ops)
p.allOps.click()
assert sum(not b.isHidden() for b in p.quick)==4
pump()
p.grab().save(str(folder/"compact-actions.png"))
assert e.grips[0].isVisible()
shot("top")
choose(a,"Face5")
assert "底面" in p.selectionTitle.text() and "貫通穴" in p.context_ops and "文字入れ" not in p.context_ops
choose(a,"Face2")
assert "面積" in u.T.measure(p.selection())
assert "側面" in p.selectionTitle.text() and {"面に穴","面を伸縮"}<=set(p.context_ops) and "貫通穴" not in p.context_ops
e.open_properties()
shot("side")
assert e.props.isVisible() and e.fields["Length"][1].isVisible()
assert e.bar.width()>=300 and e.snap.width()>=45
assert len([g for g in e.grips if g.isVisible()])==7
assert all(not g.geometry().intersects(h.geometry()) for i,g in enumerate(e.grips) for h in e.grips[:i])
assert "面に穴" in [u.context_ids[k] and k for k in p.context_ops]
calls=[]
class Menu:
    ui=u
    def appendContextMenu(self,title,items):
        calls.append((title,items))
active=G.activeWorkbench()
active.__class__.ContextMenu(Menu(),"View")
assert calls==[("PrintCAD",[u.context_ids[k] for k in p.context_ops+["プロパティ"]])]
assert all(g.geometry().intersects(e.area.geometry().translated(e.area.parentWidget().mapTo(w,C.QPoint()))) for g in e.grips)
with patch.object(p,"ask",return_value=[4,6,0,0]):
    G.runCommand(u.context_ids["面に穴"])
cut=p.selection()[0].Object
assert abs(cut.Shape.Volume-(a.Shape.Volume-math.pi*24))<1e-5
G.Selection.clearSelection()
d.undo()
d.recompute()
choose(a,"Edge1")
assert p.context_ops[:2]==["角丸","面取り"]
choose(a,"Vertex1")
assert "頂点 XYZ" in u.T.measure(p.selection())
assert "定規" in p.context_ops and "面取り" not in p.context_ops
choose(a,"Face1")
G.Selection.addSelection(b,"Face2")
p.refresh()
assert "面を合わせる" in p.context_ops
choose(a,"Edge1")
G.Selection.addSelection(a,"Edge2")
G.Selection.addSelection(a,"Edge3")
p.refresh()
assert "定規" not in p.context_ops
print("top bottom side edge vertex pair + context drill + undo PASS")
choose(a)
e.fields["Length"][1].setValue(45)
e.fields["X"][1].setValue(-5)
e.apply_btn.click()
assert a.Length.Value==45 and a.Placement.Base.x==-5
d.undo()
d.recompute()
assert a.Length.Value==40 and a.Placement.Base.x==70
p.refresh()
def drag(g,mm,cancel=False,mods=C.Qt.NoModifier):
    e.layout()
    origin=C.QPoint(300,300)
    e.begin(g,origin)
    dx,dy=g.direction
    end=origin+C.QPoint(round(mm*dx),round(mm*dy))
    e.drag(end,mods)
    assert e.live.isVisible() and "mm" in e.live.text(),e.live.text()
    e.finish(not cancel)
    assert not d.HasPendingTransaction
    p.refresh()
e.snap.setChecked(True)
p.gridBox.setCurrentIndex(p.gridBox.findData(5))
e.magnet.setChecked(False)
origin=C.QPoint(400,400)
e.begin(e.corner,origin)
(ax,ay),(bx,by)=e.direction
e.drag(origin+C.QPoint(round(10*ax+5*bx),round(10*ay+5*by)),C.Qt.NoModifier)
assert a.Length.Value==50 and a.Width.Value==35
e.finish(False)
assert a.Length.Value==40 and a.Width.Value==30
drag(e.grips[0],7)
assert a.Length.Value==45,a.Length
drag(e.grips[1],11,True)
assert a.Width.Value==30
drag(e.grips[3],8)
assert a.Placement.Base.x==80,a.Placement
e.snap.setChecked(False)
e.magnet.setChecked(True)
drag(e.grips[3],4)
assert abs(a.Shape.BoundBox.XMax-b.Shape.BoundBox.XMin)<1e-6,(a.Shape.BoundBox,b.Shape.BoundBox)
assert "端" in e.live.text()
drag(e.grips[4],5)
assert abs(a.Shape.BoundBox.Center.y-b.Shape.BoundBox.YMax)<1e-6
with patch.object(Q.QInputDialog,"getDouble",return_value=(35.125,True)):
    class DoubleClick:
        def button(self):
            return C.Qt.LeftButton
    e.grips[1].mouseDoubleClickEvent(DoubleClick())
assert a.Width.Value==35.125
print("properties + undo / grid / drag / cancel / snap / direct entry PASS")
a.ViewObject.Transparency=12
e.glass.click()
assert a.ViewObject.Transparency==65
e.glass.click()
assert a.ViewObject.Transparency==12
before=a.Shape.Volume
count=e.root.getNumChildren()
v.saveImage(str((folder/"before.png").resolve()),640,480,"Current")
e.section.click()
for axis in range(3):
    e.cut_axis.setCurrentIndex(axis)
    e.slider.setValue(35+axis)
    assert e.root.findChild(e.plane)>=0 and e.root.getNumChildren()==count+1
    assert e.plane.plane.getValue().getNormal()[axis]==-1
    e.reverse.click()
    assert e.plane.plane.getValue().getNormal()[axis]==1
    e.reverse.click()
shot("section")
v.saveImage(str((folder/"cut.png").resolve()),640,480,"Current")
assert (folder/"cut.png").read_bytes()!=(folder/"before.png").read_bytes()
e.glass.click()
choose(b)
assert a.ViewObject.Transparency==12 and e.plane is None and a.Shape.Volume==before
directions={"上面":V(0,0,-1),"底面":V(0,0,1),"正面":V(0,1,0),"背面":V(0,-1,0),"右側":V(-1,0,0),"左側":V(1,0,0)}
for idx in range(1,e.views.count()):
    name=e.views.itemText(idx)
    e.views.activated.emit(idx)
    pump(12)
    if name in directions:
        assert (v.getViewDirection()-directions[name]).Length<1e-4,(name,v.getViewDirection())
    elif name=="斜め":
        assert all(abs(i)>.3 for i in v.getViewDirection())
print("transparency, 3 section axes, flip, restore, views PASS")
c=u.M.make(d,"Part::Cylinder",[20,55])
d.recompute()
choose(c,"Face1")
assert "曲面" in p.selectionTitle.text() and not set(p.context_ops)&{"貫通穴","面に穴","面を伸縮"}
assert e.apply({"Radius":14}) and c.Radius.Value==7
s=u.M.make(d,"Part::Sphere",[15])
d.recompute()
choose(s,"Face1")
assert "曲面" in p.selectionTitle.text()
assert e.apply({"Radius":50}) and s.Radius.Value==25
a.Placement=A.Placement(V(),A.Rotation(V(0,1,0),35))
d.recompute()
choose(a,"Face6")
assert "傾斜面" in p.selectionTitle.text() and "面に穴" in p.context_ops
d.openTransaction("斜面")
drilled=u.T.face_hole(a,a.Shape.Faces[5],6,4,0,0)
d.recompute()
assert abs(a.Shape.Volume-drilled.Shape.Volume-36*math.pi)<1e-4
d.abortTransaction()
d.recompute()
case,lid=u.T.case_pair(d,90,50,20,2,.25)
choose(case)
refs=u.Edit.targets(b,0)
assert any("ケース 面" in label and abs(x-case.Shape.BoundBox.XMin-2)<1e-5 for x,label in refs),refs
move,label=u.Edit.movement(-.1,[case.Shape.BoundBox.XMin+2],refs,10,.5)
assert "ケース 面" in label and abs(move)<1e-6,(label,move,refs)
move,label=u.Edit.movement(.2,[case.Shape.BoundBox.XMin+2],refs,10,.5)
assert abs(move-.25)<1e-6,(label,move,refs)
move,label=u.Edit.movement(.2,[case.Shape.BoundBox.Center.x],refs,0,.5)
assert "中心" in label and abs(move)<1e-6
print("snap to recessed planar face and center PASS")
assert e.apply({"OuterX":102}) and lid.Shape.BoundBox.XLength==102
assert e.apply({"Wall":35}) is False and case.Shape.isValid() and not d.HasPendingTransaction
print("curved and sloped faces, case linked, rollback PASS")
e.section.click()
e.glass.click()
assert e.plane is not None and case.ViewObject.Transparency==65
mdi=w.findChild(Q.QMdiArea)
existing=mdi.subWindowList()
d2=A.newDocument()
pump()
second=next(s for s in mdi.subWindowList() if s not in existing and s.widget().inherits("Gui::View3DInventor"))
mdi.setActiveSubWindow(second)
pump(10)
print("document change",A.ActiveDocument.Name,d2.Name,case.ViewObject.Transparency,e.plane,flush=True)
assert A.ActiveDocument==d2
p.refresh()
assert e.plane is None and case.ViewObject.Transparency==0
G.activateWorkbench("PartWorkbench")
pump()
assert u.panel is None
print("document and workbench switch PASS",flush=True)
G.activateWorkbench('PartWorkbench')
pump()
for name in list(A.listDocuments()):
    A.closeDocument(name)
pump()
w.close()
