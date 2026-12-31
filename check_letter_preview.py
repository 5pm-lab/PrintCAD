import os,traceback
import FreeCAD as A, FreeCADGui as G, Part
assert "PrintCAD-" in A.getUserAppDataDir()
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as ui
from printcad_design import Q,C
from printcad_lettering import LetterDialog
try:
    from PySide6.QtTest import QTest
except ImportError:
    from PySide2.QtTest import QTest
d=A.newDocument()
a=d.addObject("Part::Feature","Plate")
a.Shape=Part.makeBox(80,40,5,A.Vector(50,70,0)).cut(Part.makeCylinder(8,6,A.Vector(90,90,0)))
d.recompute()
idx=next(i+1 for i,f in enumerate(a.Shape.Faces) if f.BoundBox.ZMin>4.99)
def drive():
    try:
        dlg=Q.QApplication.activeModalWidget()
        assert isinstance(dlg,LetterDialog),dlg
        dlg.text.setText("工具")
        dlg.refresh()
        print(dlg.status.text(),flush=True)
        assert dlg.invalid and not dlg.ok.isEnabled() and not dlg.path.isEmpty()
        view=dlg.view
        start=view.rect().center()
        end=start+C.QPoint(round(21*view.scale()),0)
        QTest.mousePress(view,C.Qt.LeftButton,C.Qt.NoModifier,start)
        QTest.mouseMove(view,end)
        QTest.mouseRelease(view,C.Qt.LeftButton,C.Qt.NoModifier,end)
        assert dlg.ok.isEnabled() and abs(dlg.xval.value()-21)<.2,dlg.status.text()
        dlg.size.setValue(7)
        dlg.refresh()
        assert dlg.ok.isEnabled()
        dlg.xval.setValue(39)
        assert not dlg.ok.isEnabled()
        dlg.xval.setValue(21)
        dlg.mode.setCurrentIndex(int(mode==1))
        print(dlg.status.text(),flush=True)
        if mode==0:
            dlg.grab().save("qa/letter-preview.png")
        dlg.reject() if mode==2 else dlg.accept()
    except Exception:
        traceback.print_exc()
        os._exit(2)
def fail(*args):
    print(args[-1],flush=True)
    os._exit(3)
Q.QMessageBox.warning=fail
for mode in (2,0,1):
    G.Selection.clearSelection()
    G.Selection.addSelection(a,"Face"+str(idx))
    ui.panel.refresh()
    C.QTimer.singleShot(250,drive)
    ui.panel.run("文字入れ")
    if mode==2:
        assert len(d.Objects)==1,len(d.Objects)
    else:
        result=G.Selection.getSelection()[0]
        assert result.Shape.isValid()
        assert (result.Shape.Volume-a.Shape.Volume)*(-1 if mode else 1)>0
        assert abs(result.Tool.Shape.BoundBox.Center.x-111)<.01
        d.undo()
        d.recompute()
print("LETTER PASS",flush=True)
G.activateWorkbench("PartWorkbench")
A.closeDocument(d.Name)
G.getMainWindow().close()
QTest.qWait(300)
