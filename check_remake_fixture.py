from pathlib import Path
from unittest.mock import patch
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import Mesh,MeshPart,Part
import printcad_remake as R
V=A.Vector
out=Path("qa/remake-fixture")
out.mkdir(exist_ok=True)
base=Part.makeBox(80,52,8)
for x in (9,71):
    for y in (9,43):
        base=base.cut(Part.makeCylinder(2.5,10,V(x,y,-1))).cut(Part.makeCylinder(5,4,V(x,y,5)))
for y in (4,40):
    base=base.cut(Part.makeBox(36,8,6,V(22,y,3)))
base=base.fuse(Part.makeBox(68,5,6,V(6,23.5,8))).fuse(Part.makeCylinder(12,14,V(40,26,8))).removeSplitter()
def model(radius):
    return base.cut(Part.makeCylinder(radius,7,V(40,26,16)))
original=model(4)
src=out/"Bracket.stl"
if not src.exists():
    MeshPart.meshFromShape(Shape=original,LinearDeflection=.02,AngularDeflection=.16,Relative=False).write(str(src))
m=Mesh.Mesh(str(src))
print("STL",m.CountFacets,m.isSolid(),m.Volume)
project,axis,circles=R.reconstruct(m)
assert len([e for e in project.layers[3].shape.Edges if abs(getattr(e.Curve,"Radius",0)-12)<.0001])==2
print(axis,circles,[(round(l.z,3),round(l.height,3),len(l.items())) for l in project.layers])
def compare(shape,ref):
    shape.check(True)
    delta=shape.Volume+ref.Volume-2*shape.common(ref).Volume
    print("volume",shape.Volume,ref.Volume,"xor",delta,"bounds",shape.BoundBox)
    assert abs(delta)<.05 and len(shape.Solids)==1
compare(R.M.transformed(R.M.build(None,project.layers),project.frame),original)
errors=[]
def approve():
    ed=Q.QApplication.activeModalWidget()
    try:
        assert len(ed.project.layers)==6 and len(ed.current().items())==2
        ed.canvas.pick_figure(1)
        ed.transform_figure(size=(10,10))
        ed.render()
        assert ed.ok.isEnabled()
        ed.grab().save(str(out/"Connected-edit.png"))
        ed.ok.click()
    except Exception:
        errors.append(traceback.format_exc())
        ed.reject()
with patch.object(Q.QFileDialog,"getOpenFileName",return_value=(str(src),"")),patch.object(Q.QMessageBox,"warning",lambda *args:errors.append(str(args[-1]))):
    C.QTimer.singleShot(500,approve)
    p.run("STLを再作成")
assert not errors,errors
obj=G.Selection.getSelection()[0]
compare(obj.Shape,model(5))
G.Selection.clearSelection()
obj.ViewObject.ShapeColor=(.13,.63,.68)
v.viewAxonometric()
v.fitAll()
pump()
v.saveImage(str((out/"Connected.png").resolve()),900,560,"White")
d.saveAs(str((out/"Connected-D10.FCStd").resolve()))
print("OK")
G.activateWorkbench("PartWorkbench")
A.closeDocument(d.Name)
w.close()
wait_ms(300)
