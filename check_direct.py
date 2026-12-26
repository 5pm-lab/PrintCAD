"""Test visible FreeCAD handles, native geometry and undo. Disposable profiles only."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import Part
from printcad_edit import V
e=p.editor
def choose(obj,name=""):
    G.Selection.clearSelection()
    if obj:
        if name:
            G.Selection.addSelection(obj,name)
        else:
            G.Selection.addSelection(obj)
    p.refresh()
    wait_ms(100)
def grip(action):
    buttons=e.direct.buttons
    assert any(b.isVisible() and b.action==action for b in buttons),(action,[(b.isVisible(),b.text()) for b in buttons])
    return next(b for b in buttons if b.isVisible() and b.action==action)
def drag(button,dx,dy=0,mods=C.Qt.NoModifier,cancel=False,tab=None):
    QTest.mousePress(button,C.Qt.LeftButton,mods)
    assert e.dragging==button
    pos=button.rect().center()+C.QPoint(round(dx),round(dy))
    event=QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(pos),C.QPointF(button.mapToGlobal(pos)),C.Qt.NoButton,C.Qt.LeftButton,mods)
    Q.QApplication.sendEvent(button,event)
    wait_ms(100)
    assert e.live.isVisible(),e.live.text()
    print(button.text(),e.live.text(),flush=True)
    if tab is not None:
        def accept():
            dlg=Q.QApplication.activeModalWidget()
            if isinstance(dlg,Q.QInputDialog):
                dlg.setDoubleValue(tab)
                dlg.accept()
        C.QTimer.singleShot(180,accept)
        QTest.keyClick(button,C.Qt.Key_Tab)
    if cancel:
        QTest.keyClick(button,C.Qt.Key_Escape)
    QTest.mouseRelease(button,C.Qt.LeftButton)
    wait_ms(200)
    assert not d.HasPendingTransaction
    assert p.timer.isActive()

a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
pump()
e.snap.setChecked(False)
e.magnet.setChecked(False)
choose(a,"Face6")
drag(grip("face"),0,-45)
assert a.Height.Value>20,a.Height
d.undo()
d.recompute()
choose(a,"Face1")
drag(grip("face"),30,0,tab=-3.)
assert abs(a.Length.Value-37)<1e-6 and abs(a.Shape.BoundBox.XMin-73)<1e-6,(a.Length,a.Shape.BoundBox)
d.undo()
d.recompute()
choose(a,"Edge1")
drag(grip("round"),24,tab=2)
fillet=p.selection()[0].Object
assert fillet.TypeId=="Part::Fillet" and fillet.Edges[0][1]==2,fillet
f=next(f for f in fillet.Shape.Faces if isinstance(f.Surface,Part.Cylinder))
edge=next(i for i,edge in enumerate(fillet.Shape.Edges) if any(e.isSame(edge) for e in f.Edges))
choose(fillet,"Edge"+str(edge+1))
drag(grip("round"),25)
assert fillet.Edges[0][1]>2
choose(fillet,"Edge"+str(edge+1))
r=fillet.Edges[0][1]
drag(grip("round"),30,cancel=True)
assert fillet.Edges[0][1]==r
print("plane, fillet, Tab, cancel PASS",flush=True)
top=max(enumerate(fillet.Shape.Faces),key=lambda t:t[1].CenterOfMass.z)
choose(fillet,"Face"+str(top[0]+1))
drag(grip("face"),0,-50,tab=5.)
extruded=p.selection()[0].Object
assert extruded.TypeId=="Part::Fuse" and abs(extruded.Shape.BoundBox.ZLength-25)<.001,extruded
top=max(enumerate(extruded.Shape.Faces),key=lambda t:t[1].CenterOfMass.z)
choose(extruded,"Face"+str(top[0]+1))
drag(grip("face"),0,40,tab=-2.)
cut=p.selection()[0].Object
assert cut.TypeId=="Part::Cut" and abs(cut.Shape.BoundBox.ZLength-23)<.001
print("generic extrusion PASS",flush=True)
G.Selection.clearSelection()
drilled=u.M.hole(cut,max(cut.Shape.Faces,key=lambda f:f.CenterOfMass.z),6,0,0)
d.recompute()
v.viewTop()
v.fitAll()
def hole(obj):
    i=next(i for i,f in enumerate(obj.Shape.Faces) if isinstance(f.Surface,Part.Cylinder) and abs(f.Surface.Center.x-obj.Tool.Placement.Base.x)<.0001)
    choose(obj,"Face"+str(i+1))
hole(drilled)
old=drilled.Tool.Placement.Base
drag(grip("center"),50,-30)
assert drilled.Tool.Placement.Base.x>old.x and drilled.Tool.Placement.Base.y>old.y
hole(drilled)
drag(grip("diameter"),22,tab=8)
assert drilled.Tool.Radius.Value==4
hole(drilled)
r=drilled.Tool.Placement.Base
drag(grip("center"),9999,0)
assert drilled.Tool.Placement.Base==r
print("hole center and diameter, outside rollback PASS",flush=True)
choose(drilled)
count=len(d.Objects)
x=drilled.Placement.Base.x
drag(e.grips[3],95,mods=C.Qt.AltModifier)
clone=p.selection()[0].Object
assert len(d.Objects)>count and clone!=drilled and clone.Placement.Base.x>x and drilled.Placement.Base.x==x
choose(None)
d.undo()
d.recompute()
assert len(d.Objects)==count
choose(drilled)
drag(e.grips[3],45,mods=C.Qt.AltModifier,cancel=True)
assert len(d.Objects)==count
drag(e.grips[3],45,mods=C.Qt.AltModifier,tab=50)
assert p.selection()[0].Object.Placement.Base.x==50
choose(drilled)
drag(e.grips[3],30,tab=3)
assert drilled.Placement.Base.x==3
print("Alt copy+undo, Tab move PASS",flush=True)
choose(None)
e.direct.setPreselection(d.Name,drilled.Name,"Face1")
wait_ms(380)
assert e.direct.hover and any(b.isVisible() for b in e.direct.buttons)
e.direct.removePreselection()
wait_ms(500)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
print("direct PASS",flush=True)
