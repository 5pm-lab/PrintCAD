"""Native Qt input and geometric checks for plane-based sketch layers."""
from pathlib import Path
from types import SimpleNamespace
import math
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
ed.select("四角")
ed.hollow.click()
drag(-15-10j,15+10j)
assert abs(ed.current().shape.Area-(600-26*16))<.001
adjust(2,3)
assert abs(ed.current().shape.Area-(600-24*14))<.001
ed.restore(False)
ed.restore(False)
ed.hollow.click()
drag(-15-10j,15+10j)
ed.erase.click()
ed.select("円")
drag(0j,3)
assert abs(ed.current().shape.Area-(600-math.pi*9))<.001
ed.select("四角")
drag(-12-4j,-8+4j)
assert abs(ed.current().shape.Area-(568-math.pi*9))<.001
ed.restore(False)
ed.restore(False)
ed.erase.setChecked(False)
ed.heightbox.setValue(10)
ed.render()
wait_ms(180)
pv=ed.preview
def choose(top):
    for a,b,c,face,*z in pv.screen:
        if not isinstance(face.Surface,P.Part.Plane) or (face.normalAt(0,0).z>.99)!=top:
            continue
        pos=((a+b+c)/3+C.QPointF(pv.width()/2,pv.height()/2)).toPoint()
        if pv.pick(pos) is face:
            QTest.mouseClick(pv,C.Qt.LeftButton,C.Qt.NoModifier,pos)
            wait_ms(200)
            assert ed.current().plane is face
            return
    raise AssertionError("missing plane")
choose(True)
ed.select("円")
ed.hollow.click()
ed.widthbox.setValue(2)
drag(0j,6)
assert abs(ed.current().shape.Area-math.pi*20)<.001
ed.kind.setCurrentIndex(1)
ed.heightbox.setValue(4)
adjust(0,14)
wait_ms(220)
assert abs(ed.result.Volume-(6000-math.pi*24*4))<.001,ed.status.text()
print("outline, inset cuts and depth PASS",flush=True)
choose(False)
ed.select("四角")
ed.kind.setCurrentIndex(0)
ed.heightbox.setValue(3)
drag(-5-3j,5+3j)
wait_ms(220)
vol=6000-math.pi*24*4+3*(60-12)
assert abs(ed.result.Volume-vol)<.001,(ed.status.text(),ed.result.Volume,vol)
ed.grab().save(str(folder/"faces.png"))
obj=ed.project.save(d,ed.result)
import os
filename=str(Path(os.environ["FREECAD_USER_HOME"])/"Planes.FCStd")
d.saveAs(filename)
A.closeDocument(d.Name)
d=A.openDocument(filename)
obj=d.getObject("PaintSketch")
proj=M.Project([SimpleNamespace(Object=obj,SubElementNames=[])])
assert abs(M.build(proj.base,proj.layers).Volume-vol)<.001
ed.switch(0)
assert ed.local_face() is None
ed.switch(2)
assert abs(ed.local_face().normalAt(0,0).z-1)<.001
print("side plane and reopen PASS",flush=True)
ed.reject()
ed.deleteLater()
pump()
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)

