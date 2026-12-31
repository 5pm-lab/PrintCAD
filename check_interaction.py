from pathlib import Path
exec(Path("check_direct.py").read_text("utf8").split('a=u.M.make(d,"Part::Box"')[0])
a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
pump()
choose(a)
t=e.controls
assert t.tools.isVisible()
import printcad_edit as E
pt=E.project(v,e.area,a.Placement.multVec(V(20,15,20)))
print('hits',t.hits(pt,1),t.hits(pt,2),flush=True)
assert t.hits(pt,1)==[(a,"")]
assert t.hits(pt,2)[0]==(a,"Face6")
for idx,xyz in [(3,V(20,0,20)),(4,V(40,0,20))]:
    q=E.project(v,e.area,a.Placement.multVec(xyz))
    print(idx,t.hits(q,idx),flush=True)
    assert t.hits(q,idx)
choose(None)
p.highlighting.update(v,[],(a,"Face6"))
assert p.highlighting.group is not None
p.highlighting.clear()
t.mode.setCurrentIndex(1)
QTest.mouseClick(e.area,C.Qt.LeftButton,C.Qt.NoModifier,pt)
wait_ms(200)
assert e.obj==a and not e.signature[2],e.signature
t.mode.setCurrentIndex(2)
QTest.mouseClick(e.area,C.Qt.LeftButton,C.Qt.NoModifier,pt)
wait_ms(200)
assert e.signature[2]==("Face6",),e.signature
QTest.mouseClick(e.area,C.Qt.LeftButton,C.Qt.AltModifier,pt)
wait_ms(200)
assert e.signature[2]!=("Face6",),e.signature
t.mode.setCurrentIndex(0)
choose(a)
t.ghost(a.Shape)
assert t.layer
t.clear()
p.fold()
wait_ms(300)
print("rail",p.width(),flush=True)
assert p.width()<80
p.rail.findChildren(Q.QToolButton)[2].click()
wait_ms(300)
assert p.tab=="加工" and p.width()>=316
assert p.moreTools.isVisible()
assert p.buttons["角丸"].isHidden()
p.moreTools.click()
assert not p.buttons["角丸"].isHidden()
p.moreTools.click()
p.gridBox.setCurrentIndex(p.gridBox.findData(1))
v.viewTop()
v.fitAll()
wait_ms(350)
v.zoomOut()
wait_ms(250)
p.gridBox.setCurrentIndex(p.gridBox.findData(20))
v.viewAxonometric()
v.fitAll()
t.toast.hide()
t.Frame.setChecked(True)
choose(a)
wait_ms(300)
print("frame",[b.isVisible() for b in e.frame.buttons],flush=True)
w.grab().save(str(folder/"interaction.png"))
grid=p.gridBox
orig=Q.QApplication.palette()
for theme,color in [("light","#fafafa"),("dark","#192531")]:
    pal=QtGui.QPalette(orig)
    pal.setColor(QtGui.QPalette.Window,QtGui.QColor(color))
    Q.QApplication.setPalette(pal)
    wait_ms(150)
    assert grid.width()>=max(grid.fontMetrics().horizontalAdvance(grid.itemText(i)) for i in range(grid.count()))+59
    grid.grab().save(str(folder/("grid-"+theme+".png")))
    grid.showPopup()
    wait_ms(120)
    grid.view().grab().save(str(folder/("grid-options-"+theme+".png")))
    grid.hidePopup()
Q.QApplication.setPalette(orig)
wait_ms(200)
assert all(b.isVisible() for b in e.frame.buttons)
drag(e.frame.buttons[0],-30,0)
assert a.Length.Value!=40
assert not t.layer
assert abs(a.Placement.multVec(V(a.Length.Value,a.Width.Value,0)).x-110)<.001
assert E.movement(4.99,(0,1,2),[(6,"等間隔")],0,.1)==(5,"等間隔")
drag(e.frame.buttons[4],30,cancel=True)
assert not t.layer
assert abs(a.Placement.multVec(V(a.Length.Value,a.Width.Value,0)).x-110)<.001
drag(e.frame.buttons[-2],40,0)
drag(e.frame.buttons[-1],60,0)
assert a.Placement.Rotation.Angle>.1
assert t.toast.isVisible() and t.back.isVisible()
t.back.click()
wait_ms(250)
assert a.Placement.Rotation.Angle<.001
A.closeDocument(d.Name)
w.close()
wait_ms(400)
