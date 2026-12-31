from pathlib import Path
from types import SimpleNamespace
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
assert ed.flat_btn.isChecked()
ed.turn_btn.click()
wait_ms(180)
assert ed.turn_btn.isChecked() and ed.kind.currentIndex()==2 and ed.tool=="四角"
assert ed.example.isVisible() and not ed.heightbox.isVisible()
folder=Path("qa")/("axis"+"".join(A.Version()[:2]))
folder.mkdir(exist_ok=True,parents=True)
ed.grab().save(str(folder/"empty.png"))
ed.example.click()
wait_ms(160)
assert abs(ed.result.Volume-2000*math.pi)<1e-4
assert not ed.example.isVisible()
ed.grab().save(str(folder/"example.png"))
ed.restore(False)
assert ed.current().shape is None and ed.current().revolve
ed.flat_btn.click()
assert ed.kind.currentIndex()==0 and ed.flat_btn.isChecked()
print("view mode / example PASS")
ed.turn_btn.click()
ed.turn_mode.setCurrentIndex(1)
ed.example.click()
ed.bore.setValue(8)
ed.render()
assert abs(ed.result.Volume-(6*100*math.tan(math.pi/6)-16*math.pi)*20)<.0001
ed.result.check(True)
wait_ms(160)
ed.grab().save(str(folder/"hex.png"))
assert ed.basis_group.checkedId()==0 and all(not b.icon().isNull() for b in ed.basis_group.buttons())
assert "辺から辺 20.00" in ed.info.text() and "角から角 23.09" in ed.info.text()
ed.basis_group.button(1).click()
assert "辺から辺 17.32" in ed.info.text() and "角から角 20.00" in ed.info.text()
ed.sides.setValue(8)
ed.start_angle.setValue(30)
ed.sweep.setValue(180)
ed.render()
assert abs(ed.result.Volume-(400*math.sin(math.pi/4)-16*math.pi)*10)<.001
saved=M.Project([])
saved.read_data(ed.project.data())
assert saved.layers[0].start_angle==30 and not saved.layers[0].across_flats
assert abs(M.build(None,saved.layers).Volume-ed.result.Volume)<.0001
ed.restore(False)
assert ed.sweep.value()==360
ed.reject()
ed=P.Editor(w,M.Project([]))
ed.resize(1030,680)
ed.show()
wait_ms(200)
cv=ed.canvas
print("polygon, bore, partial sweep, undo, reload PASS")
ed.buttons["輪郭"].click()
for z in [0j,10+0j,10+8j,9+10j]:
    click(z)
QTest.mouseClick(cv,C.Qt.RightButton,C.Qt.NoModifier,pt(0j))
assert len(cv.vertices)==3,cv.vertices
cv.track(8j)
assert "10.00" in cv.measure_text(),cv.measure_text()
cv.grab()
click(8j)
cv.track(.12+.08j)
assert cv.hit=="閉じる" and cv.cursor==0j
cv.grab().save(str(folder/"snap-start.png"))
click(.12+.08j)
ed.render()
assert not cv.vertices and abs(ed.result.Volume-160)<.0001
ed.restore(False)
assert ed.current().shape is None
ed.restore(True)
ed.kind.setCurrentIndex(2)
ed.render()
assert abs(ed.result.Volume-800*math.pi)<.0001
assert ed.heightbox.isHidden()
ed.z.setValue(3)
ed.render()
assert abs(ed.result.BoundBox.ZMin-3)<.0001
obj=ed.project.save(d,ed.result)
restored=M.Project([SimpleNamespace(Object=obj,SubElementNames=[])])
assert restored.layers[0].revolve
assert abs(M.build(None,restored.layers).Volume-ed.result.Volume)<1e-5
print("closed outline / undo / XZ revolve / reload PASS")
ed.add_layer()
assert not ed.current().revolve and not cv.layers[0]
click(0j)
click(10+0j)
click(10+10j)
QTest.keyClick(cv,C.Qt.Key_Return)
assert not cv.vertices and abs(ed.current().shape.Area-50)<1e-5
ed.render()
assert ed.result is not None and ed.result.isValid()
click(0j)
QTest.keyClick(cv,C.Qt.Key_Escape)
assert not cv.vertices and ed.isVisible()
for name in ("直線","四角","円","補助線"):
    ed.select(name)
    QTest.mousePress(cv,C.Qt.LeftButton,C.Qt.NoModifier,pt(0j))
    cv.track(3+4j)
    print(name,cv.measure_text())
    assert "mm" in cv.measure_text()
    cv.grab()
    cv.start=None
    QTest.mouseRelease(cv,C.Qt.LeftButton,C.Qt.NoModifier,pt(3+4j))
try:
    M.revolve_profile(M.rect(-5-3j,5+3j))
    raise AssertionError()
except ValueError:
    pass
print("Enter / Esc / cursor dimensions / axis guard PASS")
os._exit(0)
