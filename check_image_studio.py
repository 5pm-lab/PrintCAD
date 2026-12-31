import os,traceback
import FreeCAD as A,FreeCADGui as Gui,Part
assert "PrintCAD-" in A.getUserAppDataDir()
Gui.showMainWindow()
Gui.getMainWindow().setWindowOpacity(0)
Gui.activateWorkbench("PrintCADWorkbench")
import printcad_ui as ui
import printcad_image_ui as S
from printcad_design import Q,C
from PIL import Image,ImageDraw
from unittest.mock import patch
from types import SimpleNamespace
d=A.newDocument()
obj=d.addObject("Part::Feature","Board")
obj.Shape=Part.makeBox(120,92,6)
d.recompute()
selection=[SimpleNamespace(Object=obj,SubObjects=[obj.Shape.Faces[5]],SubElementNames=["Face6"])]
im=Image.new("RGB",(100,80),"white")
draw=ImageDraw.Draw(im)
draw.rectangle((10,10,89,69),fill="black")
draw.rectangle((30,20,69,59),fill="white")
win=S.Studio(ui.panel,selection,0)
win.show()
win.example()
win.render()
assert win.ok.isEnabled() and len(win.loops)==4,win.info.text()
win.grab().save("qa/image-tag.png")
tag=S.I.extrude(d,win.vectors,2)
assert abs(tag.Shape.Volume-win.solid.Volume)<.01
with patch.object(Q.QApplication,"clipboard",return_value=SimpleNamespace(image=lambda:S.qimage(im))):
    win.paste()
    assert win.image.size==im.size
try:
    from PySide6.QtTest import QTest
except ImportError:
    from PySide2.QtTest import QTest
win.crop.click()
r=win.picture.frame()
QTest.mousePress(win.picture,C.Qt.LeftButton,C.Qt.NoModifier,r.center().toPoint())
QTest.mouseRelease(win.picture,C.Qt.LeftButton,C.Qt.NoModifier,r.bottomRight().toPoint())
assert win.image.size==(50,40),win.image.size
win.reset()
assert win.image.size==im.size
win.set_image(im)
win.width_mm.setValue(80)
win.auto.setChecked(True)
win.render()
print(win.info.text(),flush=True)
assert win.ok.isEnabled() and len(win.loops)==2
assert abs(win.solid.Volume-6400)<.001,win.solid.Volume
win.grab().save("qa/image-studio.png")
win.remove_at(C.QPointF(50,-40))
win.render()
assert abs(win.solid.Volume-9600)<.001
win.restore()
for i,delta in [(1,6400),(2,-6400)]:
    win.output.setCurrentIndex(i)
    win.render()
    assert win.ok.isEnabled() and abs(win.solid.Volume-obj.Shape.Volume-delta)<.001,win.info.text()
win.mode.setCurrentIndex(1)
win.render()
assert win.ok.isEnabled() and win.preview.tris,win.info.text()
win.grab().save("qa/image-relief.png")
win.mode.setCurrentIndex(3)
with patch.object(Q.QInputDialog,'getDouble',return_value=(40.,True)):
    win.mark(.1+.3j)
    win.mark(.9+.3j)
win.render()
assert win.ok.isEnabled() and abs(win.full_width-50)<1e-6,win.info.text()
win.close()
print("trace, cut, relief preview, calibration PASS",flush=True)
def next_step():
    try:
        dlg=Q.QApplication.activeModalWidget()
        if isinstance(dlg,S.Studio):
            dlg.set_image(im)
            dlg.width_mm.setValue(80)
            dlg.render()
            C.QTimer.singleShot(500,next_step)
            dlg.to_paint()
        else:
            assert not dlg.aids.image.isNull() and abs(dlg.aids.picture_width-100)<.001
            assert dlg.tool=="範囲"
            dlg.grab().save("qa/image-paint.png")
            dlg.finish()
    except Exception:
        traceback.print_exc()
        os._exit(1)
C.QTimer.singleShot(200,next_step)
result=S.run(ui.panel,d,[],0)
assert result.Shape.isValid() and abs(result.Shape.Volume-6400)<.001
print("handoff PASS",flush=True)
from pathlib import Path
from printcad_reference import Settings
def drive():
    try:
        dlg=Q.QApplication.activeModalWidget()
        if isinstance(dlg,S.Studio):
            if action=="pdf":
                C.QTimer.singleShot(250,drive)
                with patch.object(Q.QFileDialog,"getOpenFileName",return_value=(str(pdf),"")):
                    dlg.open_pdf()
                return
            dlg.set_image(im)
            if action=="cut":
                dlg.output.setCurrentIndex(2)
                dlg.width_mm.setValue(80)
            else:
                C.QTimer.singleShot(400,drive)
            dlg.accept()
        elif isinstance(dlg,Settings):
            if dlg.busy:
                C.QTimer.singleShot(150,drive)
                return
            assert dlg.ok.isEnabled(),dlg.note.text()
            C.QTimer.singleShot(400,drive)
            dlg.accept()
        else:
            assert not dlg.aids.image.isNull()
            if action=="pdf":
                assert dlg.aids.picture_width==120
            else:
                assert dlg.tool=="輪郭"
            dlg.reject()
    except Exception:
        traceback.print_exc()
        os._exit(2)
pdf=Path("qa/underlay/参考図.pdf").resolve()
for action in (["manual","cut","pdf"] if pdf.exists() else ["manual","cut"]):
    C.QTimer.singleShot(150,drive)
    try:
        model=S.run(ui.panel,d,selection if action=="cut" else [],0 if action=="cut" else 2)
        assert action=="cut" and abs(model.Shape.Volume-obj.Shape.Volume+6400)<.01 and not obj.Visibility
    except InterruptedError:
        assert action!="cut"
    print(action,"PASS",flush=True)
os._exit(0)
