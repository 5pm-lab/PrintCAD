from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("def exercise(")[0])
import printcad_paint as P
import printcad_paint_model as M
import printcad_finish as F
import json
from dataclasses import replace

choose("Face6")
editor=p.editor
editor.open_properties()
pump()
p.refresh()
assert not editor.mass_panel.isVisible()
editor.mass_toggle.click()
editor.show_center.setChecked(True)
assert editor.marker.isVisible()
editor.mass_toggle.click()
assert not editor.marker.isVisible()
editor.mass_toggle.click()
assert editor.marker.isVisible()
volume,mass,center=editor.mass_data
assert abs(volume-48)<.001 and abs(mass-59.52)<.001
assert (center-a.Shape.CenterOfMass).Length<1e-6
editor.material.setCurrentIndex(4)
editor.density.setValue(1.5)
assert abs(editor.mass_data[1]-72)<1e-6
editor.props.hide()
assert not editor.marker.isVisible()
print("mass, custom density and marker PASS")
base=M.rect(-20-20j,20+20j)
hole=M.circle(0j,2+0j)
sketch=M.Project([])
sketch.layers=[M.Layer("a",shape=base.cut(hole),figures=((base,False),(hole,True)))]
ed=P.Editor(p,sketch)
ed.show()
ed.select("範囲")
ed.canvas.pick_figure(1)
def locate():
    dlg=Q.QApplication.activeModalWidget()
    combos=dlg.findChildren(Q.QComboBox)
    combos[0].setCurrentIndex(1)
    combos[1].setCurrentIndex(1)
    fields=dlg.findChildren(Q.QDoubleSpinBox)
    fields[-2].setValue(5)
    fields[-1].setValue(7)
    wait_ms(220)
    assert ed.canvas.variant is not None
    dlg.grab().save(str(folder/"dim_review.png"))
    dlg.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok).click()
C.QTimer.singleShot(160,locate)
ed.resize_figure()
assert ed.current().anchors
ed.canvas.fit()
wait_ms(300)
ed.grab().save(str(folder/"dimensions.png"))
def badge(key):
    return next(hit[0].center().toPoint() for hit in ed.canvas.dim_hits if hit[1]==key)
def change_diameter():
    dlg=Q.QApplication.activeModalWidget()
    dlg.setDoubleValue(6)
    dlg.accept()
C.QTimer.singleShot(160,change_diameter)
QTest.mouseDClick(ed.canvas,C.Qt.LeftButton,C.Qt.NoModifier,badge("d"))
wait_ms(220)
assert abs(ed.current().figures[1][0].BoundBox.XLength-6)<.001
pt=badge("x")
QTest.mousePress(ed.canvas,C.Qt.LeftButton,C.Qt.NoModifier,pt)
QTest.mouseMove(ed.canvas,pt+C.QPoint(16,0))
QTest.keyClick(ed.canvas,C.Qt.Key_Escape)
QTest.mouseRelease(ed.canvas,C.Qt.LeftButton,C.Qt.NoModifier,pt+C.QPoint(16,0))
assert not ed.canvas.dim_drag and ed.current().anchors[0][3]==5
QTest.mousePress(ed.canvas,C.Qt.LeftButton,C.Qt.NoModifier,pt)
QTest.mouseMove(ed.canvas,pt+C.QPoint(16,0))
wait_ms(180)
QTest.mouseRelease(ed.canvas,C.Qt.LeftButton,C.Qt.NoModifier,pt+C.QPoint(16,0))
assert ed.current().anchors[0][3]==7,ed.current().anchors
ed.restore(False)
ed.show_dims.click()
wait_ms(90)
assert not ed.canvas.dim_hits
copy=M.Project([])
copy.read_data(json.loads(json.dumps(sketch.data())))
layer=copy.layers[0].edited(0,size=(60,50))
pos=layer.figures[1][0].CenterOfMass
assert abs(pos.x-25)<1e-5 and abs(pos.y+18)<1e-5,pos
assert not layer.edited(1,delete=True).anchors
bar=M.rect(-4-1j,4+1j)
turned=M.Layer("bar",shape=bar).edited(0,parallel=32)
assert abs(M.straight_directions(turned.shape)[0]-32)<1e-6
assert "Std_MassProperties" in G.listCommands()
print("dimension dialog, resize and persistence PASS")
ed.reject()
cache=M.PreviewCache()
second=M.Layer("b",z=2,shape=M.circle(0j,4+0j))
first=cache.build(None,[layer,second])
assert cache.build(None,[layer,second]) is first
changed=replace(second,height=4)
after=cache.build(None,[layer,changed])
assert cache.hits==3 and abs(after.Volume-M.build(None,[layer,changed]).Volume)<1e-6
assert after.Volume>first.Volume
print("cache and invalidation PASS")
loft=[M.Layer("top",z=i*15,shape=M.circle(0j,complex(r,0)),loft=M.Loft(1,hollow=True))
      for i,r in enumerate((15,17,13))]
top=M.Layer("foot",z=-1,height=1,shape=base)
cache.build(None,loft+[top])
change=loft+[replace(top,z=-2,height=2)]
begin=time.perf_counter()
cached=cache.build(None,change)
fast=time.perf_counter()-begin
begin=time.perf_counter()
fresh=M.build(None,change)
slow=time.perf_counter()-begin
assert abs(cached.Volume-fresh.Volume)<.001
print("loft + base seconds",fast,slow)
cut=u.M.hole(a,a.Shape.Faces[5],4,0,0)
d.recompute()
for key in ("Edge","Face"):
    name=F.mapped_name(cut.Shape,key+"1")
    assert name and F.resolve_name(cut.Shape,name,key)==1
print("mapped names PASS")
A.closeDocument(d.Name)
w.close()
