"""Exercise direct multi-edge finishes in a disposable GUI profile."""
from pathlib import Path
exec(Path("check_direct.py").read_text("utf8").split('a=u.M.make(d,"Part::Box"')[0])
a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
pump()
names=tuple(f"Edge{i}" for i,b in enumerate(a.Shape.Edges,1) if b.BoundBox.ZLength>19)
assert len(names)==4
def select_edges():
    G.Selection.clearSelection()
    for name in names:
        G.Selection.addSelection(a,name)
    p.refresh()
    wait_ms(140)
    assert set(e.signature[2])==set(names)
    assert "4本" in grip("round").text() and "4本" in grip("chamfer").text()

def unchanged():
    assert len(d.Objects)==1 and a.Visibility and not d.HasPendingTransaction
    assert set(p.selection()[0].SubElementNames)==set(names)

choose(a,names[0])
assert e.direct.parallel.isVisible()
w.grab().save(str(folder/"edge-single.png"))
e.direct.parallel.click()
wait_ms(150)
assert set(p.selection()[0].SubElementNames)==set(names)
assert not e.direct.parallel.isVisible() and not any(g.isVisible() for g in e.grips)
e.snap.setChecked(True)
e.snap_interval=0.
w.grab().save(str(folder/"edge-selection.png"))
handle=grip("round")
QTest.mousePress(handle,C.Qt.LeftButton)
start=handle.origin
e.drag(start+C.QPoint(41,0),C.Qt.NoModifier)
assert "0.1 mm" in e.live.text()
e.drag(start+C.QPoint(43,0),C.Qt.ShiftModifier)
e.drag(start+C.QPoint(51,0),C.Qt.ShiftModifier)
e.finish(True)
QTest.mouseRelease(handle,C.Qt.LeftButton)
assert all(abs(radius-42/max(20.,e.direct.scale))<.001 for _,radius,_ in p.selection()[0].Object.Edges)
d.undo()
d.recompute()
select_edges()
e.snap.setChecked(False)
for action,kind in (("round","Part::Fillet"),("chamfer","Part::Chamfer")):
    drag(grip(action),40,cancel=True)
    unchanged()
    drag(grip(action),10000)
    unchanged()
    drag(grip(action),40)
    result=p.selection()[0].Object
    assert result.TypeId==kind and len(result.Edges)==4 and result.Shape.isValid()
    assert len(set(r for _,r,t in result.Edges))==1
    assert all(r==t and r>0 for _,r,t in result.Edges)
    d.undo()
    d.recompute()
    assert a.Visibility and len(d.Objects)==1
    select_edges()
    drag(grip(action),30,tab=1.25)
    result=p.selection()[0].Object
    assert result.TypeId==kind and len(result.Edges)==4
    assert all(r==t==1.25 for _,r,t in result.Edges)
    d.undo()
    d.recompute()
    select_edges()
    print(action,"4 edges, cancel, oversize, drag, undo, Tab PASS")
G.Selection.addSelection(a,"Face1")
p.refresh()
assert not any(b.isVisible() for b in e.direct.buttons)
A.closeDocument(d.Name)
w.close()
