import sys,os
import FreeCAD as A,FreeCADGui as G
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
assert "PrintCADWorkbench" not in G.listWorkbenches()
G.activateWorkbench("PartWorkbench")
d=A.openDocument(sys.argv[1])
d.recompute()
print("native objects",len(d.Objects),flush=True)
assert d.ImageOutline.GeometryCount==8 and d.OutlinePad.Shape.Volume>0
assert d.PhotoRelief.Shape.isValid()
assert any(o.Name.startswith("Segment") for o in d.Objects)
d.OutlinePad.LengthFwd=6
d.recompute()
assert abs(d.OutlinePad.Shape.Volume-19200)<.1
for o in d.Objects:
    assert o.isValid(),o.Name
d.saveAs(os.path.join(A.getUserAppDataDir(),"Edited09.FCStd"))
A.closeDocument(d.Name)
d=A.openDocument(os.path.join(A.getUserAppDataDir(),"Edited09.FCStd"))
assert abs(d.OutlinePad.LengthFwd.Value-6)<.001
print("native edit and reopen PASS",flush=True)
os._exit(0)
