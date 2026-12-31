from pathlib import Path
exec(Path("check_direct.py").read_text("utf8").split('a=u.M.make(d,"Part::Box"')[0])
import printcad_finish as F
import printcad_edit as E
t=e.controls
a=u.M.make(d,"Part::Box",[100,30,10])
d.recompute()
v.viewAxonometric()
v.fitAll()
pump()
for mode in range(3):
    edge=next(f"Edge{i}" for i,b in enumerate(a.Shape.Edges,1) if abs(b.Length-100)<.001)
    choose(a,edge)
    assert t.batch.isVisible()
    t.expand_edges(mode)
    pump()
    assert len(e.signature[2])==4,e.signature
    t.edges.select((a,edge))
    pump()
    assert len(e.signature[2])==3,e.signature
t.mode.setCurrentIndex(3)
QTest.keyClick(e.area,C.Qt.Key_Escape)
pump()
assert not e.obj and t.mode.currentIndex()==3
QTest.keyClick(e.area,C.Qt.Key_Escape)
assert not t.mode.currentIndex()
choose(a,"Face6")
direction=v.getViewDirection()
t.face_view()
pump()
t.restore_camera()
pump()
assert (v.getViewDirection()-direction).Length<.001
choose(a)
t.pin.click()
assert a.PrintCADFixed and not e.grips[3].isVisible()
old=a.Placement.Base
assert not e.apply({"X":20}) and (a.Placement.Base-old).Length<1e-6
t.pin.click()
assert not a.PrintCADFixed
print("selection, Esc, camera, pin PASS")
choose(None)
v.viewTop()
v.fitAll()
pump()
t.edges.pos=E.project(v,e.area,a.Placement.multVec(V(50,0,10)))+C.QPoint(0,-5)
t.edges.preview()
assert t.edges.measure.isVisible() and "100.000" in t.edges.measure.text(),t.edges.measure.text()
t.edges.clear()
cylinders=[(2,12,V(a.Placement.Base.x+x,90,-1),V(0,0,1)) for x in (5,35,65,95)]
hole=u.Holes.apply_pattern(a,a.Shape.Faces[5],u.M.hole,u.Holes.Pattern([],cylinders))
d.recompute()
choose(hole)
assert e.apply({"Length":130,"Height":15}),e.error.text()
xs=[round(o.Placement.Base.x-a.Placement.Base.x,4) for o in F.drills(hole)]
assert xs==[5,45,85,125],xs
assert all(abs(o.Height.Value-17)<.001 for o in F.drills(hole))
print("linked pattern PASS",xs)
t.timeline.setChecked(True)
p.refresh()
pump()
assert t.history.count()==1
t.hover_step(t.history.item(0))
assert t.layer
t.pause(0)
pump()
assert e.obj.PrintCADOriginal==hole and not hole.Visibility and t.resume.isVisible()
assert abs(e.obj.Shape.Volume-a.Shape.Volume)<1e-4
t.resume.click()
pump()
assert hole.Visibility and e.obj==hole
print("pause, resume PASS")
choose(hole,"Edge1")
t.operation=("角丸",1.25)
p.refresh()
assert t.again.isVisible()
def cancel():
    dlg=Q.QApplication.activeModalWidget()
    if dlg:
        field=dlg.findChild(Q.QDoubleSpinBox)
        if field:
            values.append(field.value())
        dlg.reject()
values=[]
C.QTimer.singleShot(350,cancel)
t.again.click()
assert values==[1.25],values
print("repeat PASS")
choose(hole)
ask=p.ask
p.ask=lambda *args:[160,30,20]
p.run("寸法変更")
p.ask=ask
assert a.Length.Value==160
assert [round(o.Placement.Base.x-a.Placement.Base.x,4) for o in F.drills(hole)]==[5,55,105,155]
d.undo()
pump()
assert a.Length.Value==130
base=u.M.make(d,"Part::Box",[40,30,10])
d.recompute()
center=u.M.hole(base,base.Shape.Faces[5],4,0,0)
d.recompute()
choose(center)
assert e.apply({"Length":65,"Width":38})
assert abs(base.Shape.BoundBox.Center.x-center.Tool.Placement.Base.x)<.001
assert abs(base.Shape.BoundBox.Center.y-center.Tool.Placement.Base.y)<.001
def pause_dialog():
    dlg=Q.QApplication.activeModalWidget()
    if dlg:
        for btn in dlg.findChildren(Q.QPushButton):
            if "一時停止" in btn.text():
                btn.click()
                return
        dlg.reject()
C.QTimer.singleShot(500,pause_dialog)
p.run("加工履歴")
pump()
assert e.obj.PrintCADOriginal==center
t.resume.click()
pump()
assert e.obj==center
print("resize, undo, center, history dialog PASS")
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(400)
