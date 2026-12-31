from pathlib import Path
from unittest.mock import patch
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
import printcad_stamp as S
import Part
layer=M.Layer("demo",shape=M.rect(1+2j,11+7j))
ed.project.layers[0]=layer
ed.refresh()
ed.select("範囲")
ed.canvas.pick_figure(0)
def accept():
    dlg=Q.QApplication.activeModalWidget()
    fields=dlg.findChildren(S.Measure)
    fields[0].setValue(20)
    dlg.accept()
C.QTimer.singleShot(100,accept)
ed.size_btn.click()
b=ed.current().shape.optimalBoundingBox(False)
assert abs(b.XLength-20)<1e-5 and abs(b.YLength-5)<1e-5 and abs(b.Center.x-6)<1e-5,b
layer=M.Layer("test",figures=((M.rect(-10-10j,10+10j),False),(M.circle(1j,1j+2),True)))
edited=layer.edited(1,size=(6,6))
assert abs(edited.shape.Area-400+9*math.pi)<.001
print("size OK")
data=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect width="40" height="50"/><circle cx="20" cy="25" r="10" fill="white"/><rect x="90" width="10" height="10"/></svg>'
path=folder/"stamp-test.svg"
path.write_bytes(data)
with patch.object(Q.QFileDialog,"getOpenFileName",return_value=(str(path),"")):
    def choose():
        dlg=Q.QApplication.activeModalWidget()
        dlg.findChild(Q.QComboBox).setCurrentIndex(mode)
        dlg.accept()
    for mode in (0,3,1,2):
        C.QTimer.singleShot(100,choose)
        stamp,extra=S.run(w,d)
        d.recompute()
        assert len(extra)=={0:3,3:1}.get(mode,0)
        if mode==0:
            handle=extra[0]
            assert stamp.Shape.BoundBox.XMax<handle.Shape.BoundBox.XMin
            for obj in (stamp,*extra):
                u.M.export([obj],str(folder/(obj.Name+".stl")))
            body=handle.Shape
            for y in (-10.5,10.5):
                for x in ((-14.5,14.5) if y<0 else (-15.5,15.5)):
                    rod=Part.makeCylinder(2.9,25,body.BoundBox.Center+A.Vector(x,y,-12))
                    assert body.common(rod).Volume<1e-6
        if mode!=2:
            assert abs(stamp.Shape.BoundBox.XLength-40)<.001
d.recompute()
s=stamp.Shape
assert s.isValid() and len(s.Solids)==1 and abs(s.BoundBox.XLength-34)<.01
def solid(x,y):
    return s.isInside(S.bed_center()+A.Vector(x,y,6),1e-6,False)
assert solid(5,0) and not solid(9,0) and solid(-14,6) and not solid(-14,-6)
print("mirror, void, islands OK")
ed.reject()
G.activateWorkbench("PartWorkbench")
A.closeDocument(d.Name)
w.close()
wait_ms(500)
