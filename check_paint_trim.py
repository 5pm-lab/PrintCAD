from pathlib import Path
from types import SimpleNamespace
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
ed.select("四角")
drag(-20-15j,20+15j)
ed.margin.setValue(3)
ed.offset.setChecked(True)
ed.trim.click()
assert ed.tool=="内側を削除"
cv.track(0j)
assert cv.region_paths
cv.grab()
click(0j)
assert abs(ed.current().shape.Area-(1200-34*24))<1e-5
assert cv.contour is not None
ed.restore(False)
assert abs(ed.current().shape.Area-1200)<1e-5
ed.restore(True)
assert abs(ed.current().shape.Area-384)<1e-5
ed.restore(False)
ed.offset.setChecked(False)
ed.select("補助線")
pts=[-10-5j,10-5j,10+5j,-10+5j,-10-5j]
for a,b in zip(pts,pts[1:]):
    drag(a,b)
drag(-8j,8j)
assert len(cv.segments)==5,cv.segments
ed.trim.click()
click(15+0j)
assert abs(ed.current().shape.Area-1200)<1e-5
click(-5+0j)
assert abs(ed.current().shape.Area-1100)<1e-5,ed.status.text()
ed.render()
obj=ed.project.save(d,ed.result)
reopen=M.Project([SimpleNamespace(Object=obj,SubElementNames=[])])
assert abs(reopen.layers[0].shape.Area-1100)<1e-5
assert reopen.layers[0].items()[-1][1]
assert len(cv.segments)==5
QTest.keyClick(cv,C.Qt.Key_Escape)
assert ed.tool=="補助線" and ed.isVisible()
assert not M.guide_regions([(0j,1+2j)],None)
circle=M.circle(0j,10+0j)
regions=M.guide_regions([],P.inset(circle.OuterWire,2))
assert abs(regions[0].Area-64*math.pi)<1e-4
print("trim / inset / split / undo redo / reopen / circle PASS")
os._exit(0)
