"""Exercise the optional paint aids with native viewport and Qt events."""
from pathlib import Path
from unittest.mock import patch
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_paint as P
import printcad_paint_model as M

ed=P.Editor(w,M.Project([]))
ed.resize(1030,680)
ed.show()
wait_ms(200)
cv=ed.canvas
ux=ed.aids

def pt(z):
    q=cv.origin()+cv.scale*z.conjugate()
    return C.QPoint(round(q.real),round(q.imag))

def drag(a,b):
    QTest.mousePress(cv,C.Qt.LeftButton,C.Qt.NoModifier,pt(a))
    QTest.mouseRelease(cv,C.Qt.LeftButton,C.Qt.NoModifier,pt(b))

def click(z):
    QTest.mouseClick(cv,C.Qt.LeftButton,C.Qt.NoModifier,pt(z))

def adjust(i,value):
    def accept():
        dlg=Q.QApplication.activeModalWidget()
        assert isinstance(dlg,Q.QInputDialog)
        dlg.setDoubleValue(value)
        dlg.accept()
    C.QTimer.singleShot(100,accept)
    ux.dims[i].click()

# Test the default view and the collapsed indicator.
assert ux.panel.isVisible() and ux.toggle.isChecked()
assert ux.eye.isVisible() and ux.open_image.isVisible() and ux.align.isVisible()
ed.grab().save(str(folder/"aids-default.png"))
ux.mirror.setCurrentIndex(1)
ux.toggle.click()
wait_ms(30)
assert "左右ミラー" in ux.toggle.text()
assert not ux.panel.isVisible()
ux.toggle.click()
wait_ms(25)
assert ux.panel.isVisible()
ux.mirror.setCurrentIndex(0)
cv.fit()
ed.select("四角")
ux.mirror.setCurrentIndex(3)
drag(5+3j,10+7j)
assert abs(ed.current().shape.Area-80)<.001
assert len(ed.current().shape.Faces)==4
adjust(0,7.25)
adjust(1,3.75)
assert abs(ed.current().shape.Area-4*7.25*3.75)<.01
ed.select("円")
drag(5+12j,6+12j)
adjust(0,3)
assert abs(ed.current().shape.Area-4*(7.25*3.75+math.pi*2.25))<.01
print("mirror and dimension editing PASS",flush=True)
while ed.history:
    ed.restore(False)
ux.mirror.setCurrentIndex(0)
ed.select("直線")
ed.center_snap.setChecked(False)
assert ed.widthbox.value()==ed.step()==1
for i in (0,1,3,4,2):
    ed.grid.setCurrentIndex(i)
    assert ed.widthbox.value()==ed.step()
ed.widthbox.setValue(2)
ed.grid.setCurrentIndex(1)
assert ed.widthbox.value()==2
ed.grid.setCurrentIndex(2)
cv.fit()
ux.chain.setChecked(True)
ux.rounded.setChecked(True)
ux.round_join.setChecked(True)
ed.heightbox.setValue(10)
for z in (-15-10j,15-10j,15+10j,-15+10j,-15-10j+.18):
    click(z)
assert ux.last is None
area=(32*22-(4-math.pi))-28*18
assert abs(ed.current().shape.Area-area)<.01,(ed.current().shape.Area,area)
ed.render()
assert ed.ok.isEnabled(),ed.status.text()
assert abs(ed.result.Volume-10*area)<.001
print("click chain + auto-close + round corners PASS",flush=True)
ed.add_layer()
ed.widthbox.setValue(4)
ux.eye.click()
click(1+10j)
assert ed.widthbox.value()==2 and ed.heightbox.value()==10,(ed.widthbox.value(),ed.heightbox.value(),ed.status.text())
ux.chain.setChecked(False)
drag(-15+0j,15+0j)
assert abs(ux.latest.b-15)<1e-6 and abs(ux.latest.a+15)<1e-6
adjust(0,25)
adjust(1,3.5)
assert abs(ed.current().shape.Area-(25*3.5+math.pi*1.75**2))<.001
assert abs(ux.aligned(.03+1.05j,.1+1j).real)<.001
assert "均等" in ux.distances(0j)
print("eyedropper / straight dimensions / center align PASS",flush=True)
underlay=QtGui.QImage(100,50,QtGui.QImage.Format_RGB32)
underlay.fill(QtGui.QColor("#eeab3a"))
path=str(Path(os.environ["FREECAD_USER_HOME"])/"sample.png")
assert underlay.save(path)
def accept():
    dialog=Q.QApplication.activeModalWidget()
    fields=dialog.findChildren(Q.QDoubleSpinBox)
    fields[0].setValue(50)
    fields[-1].setValue(40)
    dialog.accept()
C.QTimer.singleShot(100,accept)
with patch.object(Q.QFileDialog,"getOpenFileName",return_value=(path,"")):
    ux.open_image.click()
assert not ux.image.isNull() and ux.extent()==25+12.5j
ed.render()
wait_ms(200)
assert ed.ok.isEnabled(),ed.status.text()
ed.grab().save(str(folder/"paint-aids.png"))
obj=ed.project.save(d,ed.result)
assert "sample.png" not in obj.PaintData and len(obj.Shape.Solids)==1
assert all(ed.rect().contains(w.mapTo(ed,C.QPoint(w.width()-1,w.height()-1))) for w in ed.findChildren(Q.QPushButton) if w.isVisible())
ux.clear.click()
assert ux.image.isNull()
print("reference image / layout / save PASS",flush=True)
ed.reject()
ed.deleteLater()
pump()
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
