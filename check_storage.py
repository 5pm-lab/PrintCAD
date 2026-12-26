"""Use two independent processes in the same disposable FreeCAD home."""
from pathlib import Path
import FreeCAD as App
import FreeCADGui as Gui
import Part,sys,os
base=Path(App.getUserAppDataDir())
assert base.name.startswith("PrintCAD-storage-") and base==Path(os.environ["FREECAD_USER_HOME"])
Gui.showMainWindow()
main=Gui.getMainWindow()
main.setWindowOpacity(0)
Gui.activateWorkbench("PrintCADWorkbench")
import printcad_library as lib
import printcad_fit as fit
assert Path(lib.__file__).parent==base/"Mod"/"PrintCAD"
if sys.argv[1]=="seed":
    lib.store("仕切り 12",Part.makeBox(10,2,12))
    dlg=fit.Fit(main,[])
    dlg.mode.setCurrentIndex(2)
    dlg.material.setCurrentIndex(2)
    dlg.gap.setValue(.3)
    try:
        dlg.commit(None)
    except InterruptedError:
        pass
    dlg.timer.stop()
    dlg.deleteLater()
    if hasattr(App,"saveParameter"):
        App.saveParameter()
    print("saved",fit.default_gap(),flush=True)
else:
    items=list(lib.entries())
    assert len(items)==1 and items[0][0]=="仕切り 12" and abs(items[0][1].Volume-240)<.001
    print("favorite after restart PASS",flush=True)
    assert abs(fit.default_gap()-.3)<1e-5,fit.default_gap()
    print("material after restart PASS",flush=True)
Gui.activateWorkbench("PartWorkbench")
Gui.updateGui()
main.close()
