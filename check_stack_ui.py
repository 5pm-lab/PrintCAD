import FreeCAD as App, FreeCADGui as Gui, os
Gui.showMainWindow()
w=Gui.getMainWindow()
w.setWindowOpacity(0)
Gui.activateWorkbench("PrintCADWorkbench")
import printcad_ui as ui
from printcad_stack_ui import Settings
d=App.newDocument()
def drive():
    dlg=ui.Q.QApplication.activeModalWidget()
    if isinstance(dlg,Settings):
        dlg.mod.setChecked(True)
        dlg.small.setChecked(True)
        dlg.split.setChecked(True)
        dlg.timer.stop()
        dlg.refresh()
        dlg.grab().save("qa/stack-preview.png")
        print(dlg.info.text(),flush=True)
        dlg.accept() if dlg.ok.isEnabled() else dlg.reject()
    elif dlg and dlg.windowTitle()=="ケースと蓋":
        next(b for b in dlg.findChildren(ui.Q.QCheckBox) if "積み重ね" in b.text()).setChecked(True)
        ui.C.QTimer.singleShot(200,drive)
        dlg.accept()
    elif dlg:
        print(dlg.windowTitle(),flush=True)
        dlg.reject()
    else:
        ui.C.QTimer.singleShot(100,drive)
ui.C.QTimer.singleShot(200,drive)
ui.C.QTimer.singleShot(6000,drive)
ui.panel.run("ケースと蓋")
print([o.Label for o in d.Objects],flush=True)
assert len(d.Objects)==2 and all(o.Shape.isValid() for o in d.Objects)
print("stack ui PASS",flush=True)
os._exit(0)
