"""Figure selection and transformations, including subtractive shapes."""
from pathlib import Path
from types import SimpleNamespace
import math,os
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
ed.select("四角")
drag(-18-11j,18+11j)
ed.select("円")
ed.erase.setChecked(True)
drag(0j,3)
ed.erase.setChecked(False)
ed.select("四角")
drag(12-2j,22+2j)
assert len(ed.current().items())==3
assert next(iter(ed.buttons))=="輪郭" and "選択" not in ed.buttons
assert all(not ed.buttons[k].icon().isNull() for k in ("輪郭","円弧"))
ed.buttons["範囲"].click()
drag(-16-3j,-11+4j)
assert cv.selection and cv.picked is None and ed.remove.isVisible()
QTest.keyClick(cv,C.Qt.Key_Escape)
assert cv.selection is None
click(0j)
assert cv.picked==1,cv.picked
drag(0j,-9+2j)
s=ed.current().shape
assert s.Faces[0].isInside(M.vec(0j),1e-6,True)
assert not s.Faces[0].isInside(M.vec(-9+2j),1e-6,True)
click(15)
assert cv.picked==2
click(15)
assert cv.picked==0
click(15)
assert cv.picked==2
ed.rotate90.click()
assert abs(ed.current().items()[2][0].BoundBox.XLength-4)<.001
with patch.object(Q.QInputDialog,"getDouble",return_value=(30,True)):
    ed.rotate.click()
ed.render()
wait_ms(200)
assert ed.result.isValid()
ed.grab().save(str(folder/"selection.png"))
QTest.keyClick(cv,C.Qt.Key_Delete)
assert len(ed.current().items())==2
ed.restore(False)
assert len(ed.current().items())==3
ed.render()
obj=ed.project.save(d,ed.result)
filename=str(Path(os.environ["FREECAD_USER_HOME"])/"Objects.FCStd")
d.saveAs(filename)
A.closeDocument(d.Name)
d=A.openDocument(filename)
proj=M.Project([SimpleNamespace(Object=d.getObject('PaintSketch'),SubElementNames=[])])
layer=proj.layers[0]
assert len(layer.items())==3
assert abs(layer.edited(1,delete=True).shape.Area-layer.shape.Area-9*math.pi)<.001
print("move / overlap / cut / rotate / delete / undo / reopen PASS",flush=True)
ed.reject()
ed.deleteLater()
pump()
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
