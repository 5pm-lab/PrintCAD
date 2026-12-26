"""Jig workspace, generated solids, transfer, STL coupon and calibration."""
from pathlib import Path
import math,os
from unittest.mock import patch
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_jig as J
import printcad_machining as H
import printcad_paint as P
import printcad_paint_model as M
import Part,Mesh
p.switch("治具")
p.refresh()
pump()
assert p.buttons[J.TRAY].isVisible() and not p.buttons["四角柱"].isVisible()
p.grab().save(str(folder/"jig-nav.png"))
dlg=J.Jig(p,J.TRAY)
dlg.show()
wait_ms(200)
for kind in (J.TRAY,J.ANGLE,J.VEE,J.WEDGE,J.GUIDE):
    dlg.templates[kind].click()
    wait_ms(180)
    assert dlg.kind==kind
    assert dlg.shape and dlg.shape.isValid() and len(dlg.shape.Solids)==1,(kind,dlg.note.text())
    if kind==J.TRAY:
        dlg.grab().save(str(folder/"jig.png"))
        obj=dlg.commit(d)
        assert abs(obj.Shape.BoundBox.Center.x-90)<.001
        edit=J.Jig(p,kind,obj)
        edit.inputs["材料の幅"].setValue(80)
        edit.render()
        edit.commit(d)
        assert abs(obj.Shape.BoundBox.XLength-88.5)<.001
        edit.deleteLater()
    print(kind,"PASS",flush=True)
dlg.inputs["穴の個数"].setValue(6)
dlg.templates[J.TRAY].click()
dlg.templates[J.GUIDE].click()
assert dlg.inputs["穴の個数"].value()==6
dlg.views[1].click()
assert dlg.preview.pitch==0
dlg.inputs["中心間隔"].setValue(1)
wait_ms(300)
assert not dlg.buttons.button(Q.QDialogButtonBox.Ok).isEnabled()
dlg.change(J.GUIDE,True)
assert dlg.inputs["穴の個数"].value()==4 and dlg.shape
dlg.reject()
dlg.deleteLater()
a=u.M.make(d,"Part::Box",[60,40,8])
d.recompute()
s=a.Shape
b=s.BoundBox
for x in (-15,15):
    s=s.cut(Part.makeCylinder(2,10,b.Center+A.Vector(x,0,-5)))
source=u.T.solid(d,"source",s)
d.recompute()
face=max(s.Faces,key=lambda f:f.CenterOfMass.z)
points=J.holes(H.Surface(source,face).local)
assert len(points)==2 and abs(abs(points[0][0]-points[1][0])-30)<.001
trace=J.Jig(p,J.TRACE,points=points)
assert trace.shape and len(trace.shape.Solids)==1,trace.note.text()
trace.flip.setChecked(True)
trace.render()
assert trace.shape and trace.shape.isValid()
trace.deleteLater()
G.Selection.clearSelection()
G.Selection.addSelection(source,"Face"+str(next(i for i,f in enumerate(source.Shape.Faces,1) if f.CenterOfMass.z>b.ZMax-.001)))
p.refresh()
assert p.buttons[J.TRACE].isEnabled()
C.QTimer.singleShot(250,lambda:Q.QApplication.activeModalWidget().accept())
p.run(J.TRACE)
plate=p.selection()[0].Object
assert plate.JigData and not plate.Shape.BoundBox.intersect(source.Shape.BoundBox)
assert source.Visibility
G.Selection.clearSelection()
d.undo()
d.recompute()
print("panel transfer and undo PASS",flush=True)
def close_overlap():
    dlg=Q.QApplication.activeModalWidget()
    dlg.grab().save(str(folder/"jig-hit.png"))
    dlg.accept()
C.QTimer.singleShot(200,close_overlap)
J.overlap(p,[source,a])
import printcad_fit
marked=printcad_fit.gauge(True)
assert len(marked.Solids)==2 and marked.isValid() and marked.Volume<printcad_fit.gauge().Volume
J.export_coupon(marked,str(Path(os.environ["FREECAD_USER_HOME"])/"sample.stl"))
print("engraved fit strip, overlap and mirror PASS",flush=True)
trial=J.Jig(p,J.TEST,source=s,center=b.Center)
path=str(Path(os.environ["FREECAD_USER_HOME"])/"test.stl")
J.export_coupon(trial.shape,path)
assert Mesh.Mesh(path).isSolid()
trial.deleteLater()
print("transfer and partial STL PASS",flush=True)
ed=P.Editor(w,M.Project([]))
ed.show()
ux=ed.aids
assert ux.toggle.isChecked()
ux.image=QtGui.QImage(300,200,QtGui.QImage.Format_RGB32)
ux.image.fill(C.Qt.white)
ux.picture_width=60
ux.calibrate.show()
wait_ms(180)
cv=ed.canvas
cv.fit()
ux.calibrate.click()
with patch.object(Q.QInputDialog,"getDouble",return_value=(40,True)):
    for x in (-10,10):
        pt=cv.origin()+cv.scale*x
        QTest.mouseClick(cv,C.Qt.LeftButton,C.Qt.NoModifier,C.QPoint(round(pt.real),round(pt.imag)))
assert abs(ux.picture_width-120)<1 and ed.current().shape is None,ux.picture_width
print("2 point scale PASS",flush=True)
ed.reject()
ed.deleteLater()
pump()
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
