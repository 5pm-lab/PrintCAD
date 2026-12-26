from pathlib import Path
from types import SimpleNamespace
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
def back():
    QTest.mouseClick(cv,C.Qt.RightButton,C.Qt.NoModifier,pt(0j))
def undo():
    ed.restore(False)
    assert ed.current().shape is None
ed.buttons["円弧"].click()
assert ed.widthbox.isVisible()
ed.widthbox.setValue(2)
click(-10+0j)
click(10+0j)
click(0j)
assert cv.arc_end is not None and ed.current().shape is None
back()
assert cv.arc_end is None and len(cv.vertices)==1
click(10+0j)
cv.track(10j)
assert "31.42" in cv.measure_text(),cv.measure_text()
wait_ms(200)
assert ed.preview.tris
ed.grab().save(str(folder/"arc.png"))
click(10j)
ed.render()
assert abs(ed.current().shape.Area-20*math.pi)<1e-5
assert ed.result.isValid()
undo()
click(-10+0j)
click(10+0j)
QTest.keyClick(cv,C.Qt.Key_Escape)
assert not cv.vertices and cv.arc_end is None
ed.select("輪郭")
click(-10+0j)
click(10+0j)
ed.arc_next.click()
click(-10+0j)
click(10j)
ed.render()
assert abs(ed.result.Volume-100*math.pi)<1e-5
assert any(isinstance(e.Curve,Part.Circle) for e in ed.current().shape.Edges)
undo()
click(-10-6j)
click(10-6j)
click(10+0j)
ed.buttons["円弧"].click()
click(-10+0j)
click(10j)
assert not ed.arc_next.isChecked()
back()
assert cv.arc_end==-10+0j
click(10j)
click(-10-6j)
ed.render()
assert abs(ed.result.Volume-(240+100*math.pi))<1e-5
ed.grab().save(str(folder/"profile-arc.png"))
obj=ed.project.save(d,ed.result)
project=M.Project([SimpleNamespace(Object=obj,SubElementNames=[])])
assert abs(M.build(None,project.layers).Volume-ed.result.Volume)<1e-5
undo()
ed.turn_btn.click()
ed.select("輪郭")
click(0j)
ed.arc_next.click()
click(20j)
click(10+10j)
QTest.keyClick(cv,C.Qt.Key_Return)
ed.render()
assert ed.result and abs(ed.result.Volume-4*math.pi*1000/3)<.001,ed.status.text()
print("arc preview / area / back / mixed profile / reopen / sphere PASS")
os._exit(0)
