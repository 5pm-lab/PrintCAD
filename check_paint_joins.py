"""Exercise miter, bevel, round and closed joins with native FreeCAD faces."""
from pathlib import Path
import math
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
for sign in (1,-1):
    for slope in (1,2,5):
        end=10+sign*slope*1j
        s=M.joined_wall((-12,0j,end),2,0,False)
        assert s.isValid() and len(s.Edges)==6,(len(s.Edges),s.Area)
        assert abs(s.Area-2*(12+abs(end)+2))<.0001
    for side in (1,-1):
        for rounded in (True,False):
            s=M.joined_wall((-12,0j,10+sign*7j),2,side,rounded)
            assert s.isValid() and len(s.Faces)==1
    s=M.joined_wall((-12,0j,-10+sign*2j),2,0,False)
    assert s.isValid() and s.BoundBox.XMax<1.01
print("miter / bevel / side PASS",flush=True)
ed.select("直線")
ed.center_snap.setChecked(False)
ed.widthbox.setValue(2)
drag(-12,0j)
drag(0j,10+5j)
assert len(ed.current().shape.Edges)==6
ed.restore(False)
ed.restore(False)
ux.chain.setChecked(True)
for z in (-15-9j,10-9j,16+3j,6+11j,-10+11j,-15-9j):
    click(z)
ed.render()
wait_ms(150)
s=ed.current().shape
assert ux.last is None and len(s.Wires)==2 and len(s.Edges)==10,len(s.Edges)
assert ed.result.isValid() and len(ed.result.Solids)==1
ed.grab().save(str(folder/"joins.png"))
ed.restore(False)
assert ux.count==4
click(-15-9j)
assert abs(ed.current().shape.Area-s.Area)<.001
ed.restore(False)
ed.restore(True)
assert len(ed.current().shape.Edges)==10
print("drag / closed polygon PASS",flush=True)
while ed.history:
    ed.restore(False)
ux.chain.setChecked(False)
for caps in (False,True):
    for corners in (False,True):
        ux.rounded.setChecked(caps)
        ux.round_join.setChecked(corners)
        drag(-12-6j,8-6j)
        drag(8-6j,8+9j)
        ed.render()
        wait_ms(120)
        expected=74-(4-math.pi)*caps-(1-math.pi/4)*corners
        assert abs(ed.current().shape.Area-expected)<.001,(ed.current().shape.Area,expected)
        assert abs(ed.result.Volume-2*expected)<.001
        if caps and corners:
            ed.grab().save(str(folder/"line-round.png"))
        ed.restore(False)
        ed.restore(False)
print("independent caps and corners PASS",flush=True)
ed.reject()
ed.deleteLater()
pump()
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)

