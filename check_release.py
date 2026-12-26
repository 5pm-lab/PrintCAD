"""Regression checks using a disposable FreeCAD home."""
import time,os,sys,tempfile,faulthandler
from unittest.mock import patch
from pathlib import Path
import FreeCAD as A, FreeCADGui as G
faulthandler.dump_traceback_later(160,exit=True)
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as U
from printcad_core import collisions,shift,export
from printcad_tools import case_pair
from FreeCAD import Vector
import Mesh
p=U.panel
assert not hasattr(p,"guide") and not hasattr(p,"toggle")
assert not {"プロンプト集","次の加工"}.intersection(p.buttons)
assert not {"printcad_chat","printcad_plan","printcad_bridge","printcad_mcp"}.intersection(sys.modules)
d=A.newDocument()
G.updateGui()
p.refresh()
p.switch("配置")
for level,flags in enumerate(((False,False),(True,False),(True,True))):
    p.level.setCurrentIndex(level)
    assert tuple(not p.buttons[k].isHidden() for k in ["等間隔複製","スナップ"])==flags
p.level.setCurrentIndex(0)
p.search.setText("吸着")
assert not p.buttons["スナップ"].isHidden()
p.search.clear()
print("levels and cross-level search PASS")
a,b=case_pair(d,80,55,25,2,.25)
for length in [55,70,80,105,60]:
    d.CaseDimensions.OuterY=length
    d.recompute()
    assert not collisions([a,b])
    assert abs(a.Shape.distToShape(b.Shape)[0]-4)<1e-6
    assert abs(a.Shape.BoundBox.YLength-length)<1e-5
    assert abs(b.Shape.BoundBox.YLength-length)<1e-5
a2,b2=case_pair(d,50,70,20,1.5,.1)
next(o for o in a2.OutListRecursive if hasattr(o,"OuterX")).OuterX=72
d.recompute()
assert not collisions([a2,b2]) and a.Shape.BoundBox.XLength==80
print("linked dimensions, independent sets PASS")
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"pair.stl"
    export([a,b],str(path))
    assert Mesh.Mesh(str(path)).isSolid()
    saved=path.read_bytes()
    shift(b,Vector(0,-4,0))
    d.recompute()
    assert not collisions([a,b])
    shift(b,Vector(0,-4,0))
    d.recompute()
    assert collisions([a,b])
    try: export([a,b],str(path))
    except ValueError: pass
    else: raise AssertionError("collision missed")
    assert path.read_bytes()==saved
    G.Selection.clearSelection()
    G.Selection.addSelection(a)
    G.Selection.addSelection(b)
    p.refresh()
    assert p.buttons["2部品を再配置"].isEnabled()
    p.run("2部品を再配置")
    assert abs(a.Shape.distToShape(b.Shape)[0]-4)<1e-5
    assert not collisions([a,b])
    G.Selection.clearSelection()
    print("touch, collision, protected existing STL PASS")
    G.Selection.addSelection(a)
    p.refresh()
print("release PASS")
os._exit(0)
