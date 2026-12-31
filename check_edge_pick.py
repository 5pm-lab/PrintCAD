from pathlib import Path
exec(Path("check_direct.py").read_text("utf8").split('a=u.M.make(d,"Part::Box"')[0])
import printcad_edit as E
a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewTop()
v.fitAll()
pump()
choose(None)
t=e.controls
pick=t.edges
def pos(x,y):
    return E.project(v,e.area,a.Placement.multVec(V(x,y,20)))
q=pos(15,0)
r=pos(15,30)
for i,n in enumerate((4,8,12)):
    e.prefs.SetInt("EdgePickWidth",i)
    for side in (1,-1):
        near=q+C.QPoint(0,side*(n-1))
        far=q+C.QPoint(0,side*(n+2))
        print(n,side,pick.nearest(near),pick.nearest(far),flush=True)
        assert pick.nearest(near) and not pick.nearest(far)
e.prefs.SetInt("EdgePickWidth",1)
t.mode.setCurrentIndex(3)
def click(pt):
    QTest.mouseClick(e.area,C.Qt.LeftButton,C.Qt.NoModifier,pt)
    wait_ms(150)
q-=C.QPoint(0,6)
r+=C.QPoint(0,6)
click(q)
assert len(e.signature[2])==1,e.signature
click(r)
assert len(e.signature[2])==2,e.signature
pick.pos=pos(40,15)-C.QPoint(5,0)
Q.QApplication.sendEvent(e.area,QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(pick.pos),C.QPointF(e.area.mapToGlobal(pick.pos)),C.Qt.NoButton,C.Qt.NoButton,C.Qt.NoModifier))
wait_ms(160)
assert pick.mark.group is not None
w.grab().save(str(folder/"edge-pick.png"))
QTest.mousePress(e.area,C.Qt.LeftButton,C.Qt.NoModifier,q)
dragpt=q+C.QPoint(28,0)
Q.QApplication.sendEvent(e.area,QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(dragpt),C.QPointF(e.area.mapToGlobal(dragpt)),C.Qt.NoButton,C.Qt.LeftButton,C.Qt.NoModifier))
wait_ms(100)
assert e.dragging and e.direct.active
QTest.keyClick(e.area,C.Qt.Key_Escape)
QTest.mouseRelease(e.area,C.Qt.LeftButton,C.Qt.NoModifier,dragpt)
wait_ms(250)
assert not d.HasPendingTransaction and len(e.signature[2])==2
click(r)
assert len(e.signature[2])==1,e.signature
click(C.QPoint(10,e.area.height()-90))
assert not p.selection()
t.mode.setCurrentIndex(0)
a.Width=.65
d.recompute()
wait_ms(150)
assert not pick.nearest(pos(15,.325)),pick.nearest(pos(15,.325))
print("thin face PASS",flush=True)
t.mode.setCurrentIndex(3)
pick.pos=pos(15,.325)
pick.preview()
assert len(pick.options)==2,pick.options
second=pick.options[1]
QTest.keyClick(e.area,C.Qt.Key_Tab)
assert pick.cycle==second
click(pick.pos)
assert e.signature[2]==(second[1],),e.signature
choose(None)
print("Tab PASS",flush=True)
a.Width=30
d.recompute()
b=d.addObject("Part::Feature","Rounded")
b.Shape=a.Shape.makeFillet(4,[edge for edge in a.Shape.Edges if edge.BoundBox.ZLength>19])
a.Visibility=False
d.recompute()
pump()
t.mode.setCurrentIndex(3)
hit=pick.nearest(q)
assert hit and hit[0]==b,hit
QTest.mouseDClick(e.area,C.Qt.LeftButton,C.Qt.NoModifier,q)
wait_ms(250)
assert len(e.signature[2])==8,e.signature
print("tangent chain PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(400)
