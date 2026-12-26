"""Board and STL scene isolation, editable dimensions and live snapping."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
from unittest.mock import patch
import printcad_jig as J
import Part
Q.QMessageBox.warning=lambda parent,title,message:print(title,message,flush=True)
dlg=J.Jig(p,J.TRAY)
dlg.show()
wait_ms(300)
vol=dlg.shape.Volume
dlg.show_board.click()
dlg.board_fields[2][1].setValue(16)
wait_ms(410)
assert dlg.preview.material_start is not None and dlg.shape.Volume==vol
dlg.grab().save(str(folder/"mounted.png"))
assert dlg.material.rect().contains(dlg.load_stl.geometry())
dlg.lift.click()
wait_ms(390)
assert dlg.preview.material_start is not None
dlg.grab().save(str(folder/"lifted.png"))
dlg.lift.click()
path=str(Path(os.environ["FREECAD_USER_HOME"])/"material.stl")
J.export_coupon(Part.makeBox(54,25,18),path)
with patch.object(Q.QFileDialog,"getOpenFileName",return_value=(path,"STL")):
    dlg.load_stl.click()
wait_ms(410)
assert dlg.mesh and dlg.shape.Volume==vol
obj=dlg.commit(d)
assert abs(obj.Shape.Volume-vol)<.0001 and path not in obj.JigData and len(obj.Shape.Solids)==1
dlg.load_stl.click()
dlg.templates[J.GUIDE].click()
wait_ms(280)
assert dlg.shape and dlg.preview.material_start is not None
dlg.reject()
dlg.deleteLater()
obj.Visibility=False
print("board / STL / lift / preview isolation PASS",flush=True)
a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewAxonometric()
pump()
v.fitAll()
G.Selection.clearSelection()
G.Selection.addSelection(a)
p.show_sizes.setChecked(True)
p.refresh()
pump()
e=p.editor
e.handles.setChecked(True)
for i,tag in enumerate(p.measurements.labels):
    assert tag.isVisible(),(i,tag.geometry(),tag.text())
    with patch.object(Q.QInputDialog,"getDouble",return_value=(41+i,True)):
        QTest.mouseDClick(tag,C.Qt.LeftButton)
    wait_ms(120)
    assert abs(getattr(a,("Length","Width","Height")[i]).Value-41-i)<.001
print("dimension double click XYZ PASS",flush=True)
g=e.grips[0]
e.snap.setChecked(False)
e.snap_interval=5
start=C.QPoint(300,300)
e.begin(g,start)
dx,dy=g.direction
e.drag(start+C.QPoint(round(dx*6),round(dy*6)),C.Qt.NoModifier)
free=a.Length.Value
assert abs(free-47)<.5
QTest.keyClick(g,C.Qt.Key_S)
assert e.snap.isChecked() and abs(a.Length.Value-45)<.01,(e.snap.isChecked(),a.Length.Value)
QTest.keyClick(g,C.Qt.Key_S)
assert abs(a.Length.Value-free)<.001
e.finish(False)
assert abs(a.Length.Value-41)<.001
print("S toggle during drag / cancel PASS",flush=True)
import printcad_paint_model as M
from types import SimpleNamespace
proj=M.Project([])
base=M.rect(-15-10j,15+10j)
cut=M.circle(0j,3)
proj.layers=[M.Layer("plate",shape=M.combine(base,cut,True),figures=((base,False),(cut,True)))]
plate=proj.save(d,M.build(None,proj.layers))
for part,size in ((obj,85),(plate,50)):
    part.Visibility=True
    G.Selection.clearSelection()
    G.Selection.addSelection(part)
    p.refresh()
    pump()
    tag=p.measurements.labels[0]
    assert tag.isVisible()
    with patch.object(Q.QInputDialog,"getDouble",return_value=(size,True)):
        QTest.mouseDClick(tag,C.Qt.LeftButton)
    wait_ms(220)
    assert abs(part.Shape.BoundBox.XLength-size)<.001,(w.statusBar().currentMessage(),part.Shape.BoundBox.XLength)
again=M.Project([SimpleNamespace(Object=plate)],True)
assert abs(M.build(None,again.layers).BoundBox.XLength-50)<.001
assert len(again.layers[0].figures)==2
print("jig / paint edit and rebuild PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
