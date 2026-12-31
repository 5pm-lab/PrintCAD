"""Create a clean distributable tutorial model in a dedicated test profile."""
import os,sys
from pathlib import Path
import FreeCAD as A,FreeCADGui as G
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
sys.path.insert(0,str(Path(__file__).resolve().parent/"PrintCAD"))
from printcad_tools import case_pair
d=A.newDocument("CaseTrainer")
G.updateGui()
a,b=case_pair(d,80,55,25,2,.25)
d.recompute()
d.CreatedBy="PrintCAD"
d.License="MIT License"
d.LicenseURL="https://opensource.org/license/mit/"
d.LastModifiedBy="PrintCAD"
G.activeDocument().activeView().viewAxonometric()
G.activeDocument().activeView().fitAll()
out=Path(sys.argv[1]).resolve()
assert not out.exists()
d.saveAs(str(out))
print("saved",out,flush=True)
os._exit(0)
