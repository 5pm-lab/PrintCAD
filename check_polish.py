from pathlib import Path
exec(Path("check_direct.py").read_text("utf8").split('a=u.M.make(d,"Part::Box"')[0])
import printcad_edit as E
from printcad_design import Measure
field=Measure()
field.setDecimals(3)
field.setRange(-1000,1000)
field.setSuffix(" mm")
for expr,expected in (("100/3",33.333),("25+0.3",25.3),("180-2*3",174),("2.5cm",25),("1/0",25),("2**8",25)):
    field.lineEdit().setText(expr+" mm")
    field.interpretText()
    assert abs(field.value()-expected)<.001,(expr,field.value())
field.selectAll()
QTest.keyClicks(field,"100/3")
QTest.keyClick(field,C.Qt.Key_Return)
assert abs(field.value()-33.333)<.001,field.value()
print("formula pass")
a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
pump()
choose(a,"Face6")
t=e.controls
print(t.face_info.text())
assert "1200" in t.face_info.text()
t.dim.setChecked(True)
assert t.layers
t.face_view()
pump()
assert v.getViewDirection().z<-.99
choose(a)
assert not t.layers
QTest.keyClick(e.area,C.Qt.Key_Space,C.Qt.ShiftModifier)
wait_ms(350)
assert t.focused and p.isHidden() and not p.node and t.exit_button.isVisible()
QTest.keyClick(e.area,C.Qt.Key_Escape)
wait_ms(300)
assert not t.focused and p.isVisible()
e.snap.setChecked(False)
e.magnet.setChecked(False)
b=e.grips[3]
QTest.mousePress(b,C.Qt.LeftButton,C.Qt.AltModifier)
assert sum(g.isVisible() for g in e.grips)==1
e.drag(b.origin+C.QPoint(85,0),C.Qt.AltModifier)
for _ in range(2):
    wheel=QtGui.QWheelEvent(C.QPointF(),C.QPointF(b.origin),C.QPoint(),C.QPoint(0,120),C.Qt.LeftButton,C.Qt.AltModifier,C.Qt.NoScrollPhase,False)
    Q.QApplication.sendEvent(b,wheel)
assert e.quantity==3
QTest.mouseRelease(b,C.Qt.LeftButton)
wait_ms(300)
assert len(d.Objects)==4,(len(d.Objects),t.info.text())
QTest.keyClick(e.area,C.Qt.Key_D,C.Qt.ControlModifier)
wait_ms(250)
assert len(d.Objects)==5,len(d.Objects)
print([(o.Name,o.Placement.Base) for o in d.Objects],t.repeat,e.obj.Name)
for i,obj in enumerate(d.Objects):
    assert (obj.Placement.Base-a.Placement.Base-t.repeat[1]*i).Length<.001
d.undo()
pump()
assert len(d.Objects)==4
choose(None)
for o in d.Objects:
    o.Visibility=False
c=d.addObject("Part::Feature","Plate")
pts=[V(30*math.cos(i*math.pi/240),30*math.sin(i*math.pi/240),0) for i in range(480)]
c.Shape=Part.Face(Part.makePolygon(pts+pts[:1])).extrude(V(0,0,4))
d.recompute()
v.viewTop()
v.fitAll()
pump()
t.mode.setCurrentIndex(3)
q=E.project(v,e.area,V(0,30,4))+C.QPoint(0,6)
assert t.edges.nearest(q)
for cold in (True,False):
    start=time.perf_counter()
    for i in range(80):
        if cold:
            t.edges.projected={}
        assert t.edges.nearest(q)
    print("480 edges cold" if cold else "480 edges warm",(time.perf_counter()-start)*1000/80,"ms")
v.viewFront()
pump()
t.edges.nearest(E.project(v,e.area,V(0,-30,4)))
for _ in range(8):
    t.focus(True)
    t.focus(False)
assert p.isVisible() and not t.focused
wait_ms(5200)
assert p.timer.interval()==900,p.timer.interval()
p.wake()
assert p.timer.interval()==250
print("polish PASS")
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(400)
