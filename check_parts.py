"""FreeCAD 1.x isolated desktop tests for fit, calibrated cases, library and bore guides."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import Part,Mesh
from unittest.mock import patch
import printcad_fit as F
import printcad_library as L
V=A.Vector
assert "PrintCAD-" in str(L.folder())
def fail(*args):
    raise AssertionError(args[-1])
Q.QMessageBox.warning=fail
def choose(*objects):
    G.Selection.clearSelection()
    for o in objects:
        if type(o)==tuple:
            G.Selection.addSelection(*o)
        else:
            G.Selection.addSelection(o)
    p.refresh()
def run(name,action,shot=""):
    errors=[]
    called=[]
    def act():
        dlg=Q.QApplication.activeModalWidget()
        try:
            assert dlg
            called.append(1)
            wait_ms(180)
            action(dlg)
            wait_ms(180)
            if shot:
                dlg.grab().save(str(folder/(shot+".png")))
            assert dlg.ok.isEnabled(),dlg.status.text()
            dlg.ok.click()
        except Exception:
            errors.append(traceback.format_exc())
            dlg.reject()
    C.QTimer.singleShot(200,act)
    p.run(name)
    assert called and not errors,errors
    assert not d.HasPendingTransaction
    pump()
    if p.selection():
        return p.selection()[0].Object
def gauge(ui):
    assert ui.mode.currentIndex()==1 and len(ui.sample.Solids)==2
    assert all(any(isinstance(f.Surface,Part.Cylinder) and abs(f.Surface.Radius-4-gap)<1e-6 for f in ui.sample.Faces) for gap in F.GAPS)
def save(ui):
    ui.mode.setCurrentIndex(2)
    ui.material.setCurrentIndex(1)
    ui.gap.setValue(.35)
def change_lid(ui):
    assert ui.params and ui.mode.currentIndex()==0
    ui.preset.setCurrentIndex(1)
    ui.preview_now()
    assert ui.ok.isEnabled()
def cut(ui):
    assert not ui.ok.isEnabled()
    ui.align.setChecked(True)
    ui.preset.setCurrentIndex(2)
    ui.preview_now()
    assert ui.ok.isEnabled(),ui.status.text()
fit="はめ合い調整"
library="部品ライブラリ"
choose()
obj=run(fit,gauge,"gauge")
assert obj.Name.startswith("FitGauge")
stl=str(Path(A.getUserAppDataDir())/"test-fit.stl")
Mesh.export([obj],stl)
assert Mesh.Mesh(stl).isSolid()
choose()
run(fit,save)
assert abs(F.default_gap()-.35)<1e-5
with patch.object(p,"ask",side_effect=lambda k,fields:[x[1] for x in fields]):
    p.run("ケースと蓋")
pair=[s.Object for s in p.selection()]
assert len(pair)==2
params=F.case_parameters(pair)
assert params and abs(params.Clearance.Value-.35)<1e-5,params
run(fit,change_lid,"lid")
assert abs(params.Clearance.Value-.1)<1e-5
assert abs(pair[1].Shape.Volume-F.lid_preview(params,.1).Volume)<1e-4
d.undo()
d.recompute()
assert abs(params.Clearance.Value-.35)<1e-5
print("gauge mesh, material preference, case pair update + undo PASS",flush=True)
a=u.M.make(d,"Part::Box",[40,30,12])
b=u.M.make(d,"Part::Cylinder",[8,30])
u.M.shift(b,V(80,0,0))
d.recompute()
choose(a,b)
try:
    F.offset(a.Shape,Part.makeCylinder(1,2),.2,True)
except ValueError:
    pass
else:
    raise AssertionError("closed cavity")
cutobj=run(fit,cut,"fit")
radius=b.Radius.Value+.2
assert abs(cutobj.Shape.Volume-(40*30*12-math.pi*radius**2*12))<.001
assert b.Visibility and not a.Visibility
d.undo()
d.recompute()
assert a.Visibility and b.Visibility
print("socket radial clearance, alignment, enclosed tool rejection PASS",flush=True)
def catalog(ui):
    assert ui.items.count()==len(L.PARTS)
    for i in range(ui.items.count()):
        ui.items.setCurrentRow(i)
        assert ui.shape and ui.shape.isValid() and not ui.items.item(i).icon().isNull()
    ui.query.setText("608")
    assert ui.record[0].startswith("608")
    ui.query.clear()
    ui.items.setCurrentRow(0)
    ui.fields[1][1].setValue(22)
    assert abs(ui.shape.BoundBox.ZLength-25)<.01
    QTest.mouseClick(ui.board,C.Qt.LeftButton,C.Qt.NoModifier,ui.board.rect().center()+C.QPoint(10,-5))
    assert ui.pos[0].value()>90 and ui.pos[1].value()>90
    class Drop(QtGui.QDropEvent):
        def source(self):
            return ui.items
    mime=C.QMimeData()
    mime.setText("M3")
    event=Drop(C.QPointF(ui.board.rect().center()-C.QPoint(20,10)),C.Qt.CopyAction,mime,C.Qt.LeftButton,C.Qt.NoModifier)
    ui.board.dropEvent(event)
    assert event.isAccepted() and ui.pos[0].value()<90 and ui.pos[1].value()>90
    ui.pos[0].setValue(112)
    ui.pos[2].setValue(7)
def fav(ui):
    with patch.object(Q.QInputDialog,"getText",return_value=("テスト部品",True)):
        ui.add.click()
    assert ui.tabs.currentIndex()==1 and ui.record[0]=="テスト部品",ui.status.text()
    ui.fields[0][1].setValue(20)
    assert abs(ui.shape.Volume-40*30*12/8)<.001,ui.shape.Volume
    ui.lock.setChecked(False)
    ui.fields[1][1].setValue(12)
    assert abs(ui.shape.Volume-20*12*6)<.001
def reuse(ui):
    ui.tabs.setCurrentIndex(1)
    assert ui.records and ui.record[0]=="テスト部品"
    with patch.object(Q.QMessageBox,"question",return_value=Q.QMessageBox.Yes):
        ui.remove.click()
    assert not list(L.entries())
    ui.tabs.setCurrentIndex(2)
    assert any("過去" in r[0] for r in ui.records)
    ui.query.setText("過去")
    assert abs(ui.shape.Volume-1000)<.01
choose()
part=run(library,catalog,"catalog")
assert abs(part.Shape.BoundBox.Center.x-112)<.01 and abs(part.Shape.BoundBox.ZMin-7)<.01
choose(a)
obj=run(library,fav,"favorites")
assert abs(obj.Shape.Volume-20*12*6)<.01
prev=A.newDocument()
old=u.M.make(prev,"Part::Box",[10,10,10])
old.Label="過去の設計"
prev.recompute()
A.setActiveDocument(d.Name)
G.activeDocument().activeView().fitAll()
pump()
choose()
other=run(library,reuse,"reuse")
assert abs(other.Shape.Volume-1000)<.01
A.closeDocument(prev.Name)
print("catalog, position, favorite, scale, previous document PASS",flush=True)
choose()
drilled=u.M.hole(a,a.Shape.Faces[-1],4,-10,0)
d.recompute()
top=max(enumerate(drilled.Shape.Faces),key=lambda item:item[1].CenterOfMass.z)
choose((drilled,"Face"+str(top[0]+1)))
v.viewTop()
v.fitAll()
pump()
def align(ui):
    g=ui.guides
    assert len(g.neighbors)==1
    ui.surface.grab_delta=(0,0)
    pt=g.pick(8+.01j)
    assert abs(pt.imag)<.001 and g.hit
    ui.boxes[-2].setValue(8)
    ui.render_cut()
    ui.surface.grab().save(str(folder/"distances.png"))
    ui.surface.grab_delta=None
second=run("貫通穴",align)
assert second.Shape.Volume<drilled.Shape.Volume
print("hole alignment + distances PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(450)
