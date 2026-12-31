"""Only run in an isolated, disposable FREECAD_USER_HOME."""
import os,sys,runpy
from pathlib import Path
import FreeCAD as App,FreeCADGui as Gui
Gui.showMainWindow()
Gui.getMainWindow().setWindowOpacity(0)
try:
    from PySide6 import QtWidgets as Q
except ImportError:
    from PySide2 import QtWidgets as Q
from unittest.mock import patch
root=Path(os.environ["FREECAD_USER_HOME"]).resolve()
assert root==Path(App.getUserAppDataDir()).resolve() and root.name.startswith("PrintCAD-092-dist-")
src=Path(sys.argv[1])
d=App.openDocument(str(src/"Case-Trainer.FCStd"))
d.CaseDimensions.OuterX=90
d.CaseDimensions.OuterY=70
d.recompute()
assert d.Result.Shape.BoundBox.XLength==90 and d.Result002.Shape.BoundBox.XLength==90
assert abs(d.Result.Shape.distToShape(d.Result002.Shape)[0]-4)<1e-6
App.closeDocument(d.Name)
print("sample native edit PASS",flush=True)
import json
d=App.openDocument(str(src/"PaintSketch-Tray.FCStd"))
assert d.PaintSketch.Shape.isValid() and len(json.loads(d.PaintSketch.PaintData)["layers"])==3
assert d.License=="MIT License"
App.closeDocument(d.Name)
print("paint sample PASS",flush=True)
for path in sorted((src/"examples").glob("*.FCStd")):
    d=App.openDocument(str(path))
    assert d.PaintSketch.Shape.isValid() and d.License=="MIT License"
    App.closeDocument(d.Name)
assert len(list((src/"examples").glob("*.FCStd")))==8
print("exercise files PASS",flush=True)
Q.QMessageBox.question=lambda *a: Q.QMessageBox.Yes
Q.QMessageBox.information=lambda *a: None
def fail(*args):
    raise RuntimeError(args[-1])
Q.QMessageBox.warning=fail
for _ in range(2):
    runpy.run_path(str(src/"Install-PrintCAD.FCMacro"))
    for py in (src/"PrintCAD").glob("*.py"):
        assert (root/"Mod"/"PrintCAD"/py.name).read_bytes()==py.read_bytes()
assert list(root.glob("PrintCAD-backup-*/InitGui.py"))
print("installer + backup PASS",flush=True)
dest=root/"Mod"/"PrintCAD"
for asset in ("LICENSE","package.xml","THIRD_PARTY_NOTICES.md","SAFETY.md"):
    assert (dest/asset).read_bytes()==(src/"PrintCAD"/asset).read_bytes()
assert (dest/"PrintCAD.svg").read_bytes()==(src/"PrintCAD"/"PrintCAD.svg").read_bytes()
marker=dest/"old-build.txt"
marker.write_text("rollback")
rename=Path.rename
def simulate_failure(path,target):
    if path.parent.name.startswith("PrintCAD-stage-"):
        raise OSError("simulated install failure")
    return rename(path,target)
with patch.object(Path,"rename",simulate_failure):
    try:
        runpy.run_path(str(src/"Install-PrintCAD.FCMacro"))
    except RuntimeError as err:
        assert "simulated install failure" in str(err)
    else:
        raise AssertionError("rollback not triggered")
assert marker.read_text()=="rollback" and (dest/"InitGui.py").exists()
runpy.run_path(str(src/"Install-PrintCAD.FCMacro"))
assert not marker.exists()
print("installer rollback + recovery PASS",flush=True)
os._exit(0)



