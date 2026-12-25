"""Reopen the smoke test output without PrintCAD. Run only against a disposable test copy."""
import os,sys
import FreeCAD as App, FreeCADGui as Gui
Gui.showMainWindow()
Gui.getMainWindow().setWindowOpacity(0)
assert "PrintCADWorkbench" not in Gui.listWorkbenches()
Gui.activateWorkbench("PartWorkbench")
import Draft
d=App.openDocument(os.path.abspath(sys.argv[1]))
d.recompute()
assert not any(k.startswith("printcad_") for k in sys.modules)
def valid():
    for obj in d.Objects:
        assert obj.isValid(),(obj.Name,obj.State)
        if hasattr(obj,"Shape"):
            assert not obj.Shape.isNull() and obj.Shape.isValid(),obj.Name
valid()
params=[o for o in d.Objects if o.TypeId=="App::VarSet"][-1]
case,lid=[o for o in d.Objects if o.TypeId in ("Part::Cut","Part::Fuse")][-3::2]
params.OuterX=94
params.Wall=3
params.Clearance=0.5
d.recompute()
assert case.Shape.BoundBox.XLength==94 and lid.Shape.BoundBox.XLength==94
assert case.Tool.Length.Value==88 and lid.Tool.Base.Length.Value==87
assert lid.Shape.BoundBox.ZLength==6
d.Pocket.Radius=4
d.Pocket.Height=3.01
d.Cavity.Length=38
d.Drill.Radius=3
d.Letters.Base.String="AB"
d.Letters.LengthFwd=1.2
d.recompute()
valid()
assert abs(d.Letters.Shape.BoundBox.ZLength-1.2)<0.001
d.save()
App.closeDocument(d.Name)
d=App.openDocument(os.path.abspath(sys.argv[1]))
d.recompute()
valid()
assert d.Letters.Base.String=="AB" and d.Pocket.Radius.Value==4
print("PASS without PrintCAD: reopen, resize linked case + lid, edit hole, hollow, text, save and reopen",flush=True)
App.closeDocument(d.Name)
os._exit(0)
