from pathlib import Path
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
ed.select("直線")
assert ed.center_snap.isChecked() and ed.widthbox.isVisible()
def verify(a,b):
    ed.render()
    stroke=ux.latest
    assert abs(stroke.a-a)<1e-6 and abs(stroke.b-b)<1e-6,(stroke.a,stroke.b)
    shape=ed.current().shape
    assert len(shape.Edges)==4 and shape.isValid()
    assert abs(shape.Area-(abs(a-b)+stroke.width)*stroke.width)<1e-5
    assert ed.result.isValid() and len(ed.result.Solids)==1
drag(.15+.2j,5.7+.8j)
verify(.5+.5j,5.5+.5j)
b=ed.current().shape.BoundBox
assert (b.XMin,b.YMin,b.XMax,b.YMax)==(0,0,6,1),b
QTest.mousePress(cv,C.Qt.RightButton,C.Qt.NoModifier,pt(4.5+.5j))
QTest.mouseRelease(cv,C.Qt.RightButton,C.Qt.NoModifier,pt(5.5+.5j))
ed.render()
assert abs(ed.current().shape.Area-4)<1e-5
ed.restore(False)
ed.restore(False)
drag(-2.8-2.2j,-2.3+1.8j)
verify(-2.5-2.5j,-2.5+1.5j)
ed.restore(False)
drag(-12.2-6.7j,11.6+8.1j)
verify(-12.5-6.5j,11.5+8.5j)
ed.grab().save(str(folder/"center-line.png"))
ed.restore(False)
ux.chain.setChecked(True)
for z in [.5+.5j,5.5+.5j,5.5+5.5j]:
    click(z)
ed.render()
assert ed.result.isValid() and len(ed.result.Solids)==1
assert ux.latest.points()==(.5+.5j,5.5+.5j,5.5+5.5j)
ux.chain.setChecked(False)
ed.restore(False)
ed.restore(False)
for i in [0,1,2,3,4]:
    ed.grid.setCurrentIndex(i)
    step=ed.step()
    assert abs(cv.cell_center((.3-.8j)*step)-(.5-.5j)*step)<1e-7
    assert ed.widthbox.value()==step
print("cell centres, smooth slope, erasing, undo, joins and grid sizes PASS")
os._exit(0)
