from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import Mesh,MeshPart,Part
import printcad_remake as R
def mesh(s):
    return MeshPart.meshFromShape(Shape=s,LinearDeflection=.03,AngularDeflection=.18,Relative=False)
plate=Part.makeBox(40,24,6).cut(Part.makeCylinder(3,4,A.Vector(10,12,2)))
file=folder/"plate.stl"
mesh(plate).write(str(file))
for shape in (Part.makeCone(6,3,10),Part.makeSphere(6)):
    try:R.reconstruct(mesh(shape))
    except ValueError:pass
    else:raise AssertionError("complex accepted")
for axis in [A.Vector(1,0,0),A.Vector(0,1,0),A.Vector(0,0,1)]:
    s=Part.makeCylinder(6,25,A.Vector(4,5,6),axis)
    project,_,circles=R.reconstruct(mesh(s))
    rebuilt=R.M.transformed(R.M.build(None,project.layers),project.frame)
    assert circles==1 and (rebuilt.BoundBox.Center-s.BoundBox.Center).Length<.01
print("axes and rejection OK")
errors=[]
def act():
    ed=Q.QApplication.activeModalWidget()
    try:
        assert hasattr(ed,"canvas"),ed.windowTitle()
        assert ed.index==1 and len(ed.project.layers)==2
        assert len(ed.current().items())==2
        if cancel:
            ed.reject()
            return
        ed.canvas.pick_figure(1)
        ed.transform_figure(size=(8,8))
        ed.render()
        assert ed.ok.isEnabled()
        ed.grab().save(str(folder/"remake.png"))
        ed.ok.click()
    except Exception:
        errors.append(traceback.format_exc())
        ed.reject()
def warning(*args):
    errors.append(str(args[-1]))
for existing,cancel in [(False,True),(False,False),(True,True),(True,False)]:
    if existing:
        G.Selection.clearSelection()
        src.Visibility=True
        G.Selection.addSelection(src)
        p.refresh()
        assert "STLを再作成" in p.context_ops
    n=len(d.Objects)
    with patch.object(Q.QFileDialog,"getOpenFileName",return_value=(str(file),"")),patch.object(Q.QMessageBox,"warning",warning):
        C.QTimer.singleShot(500,act)
        p.run("STLを再作成")
    assert not errors,errors
    if cancel:
        assert len(d.Objects)==n and (not existing or src.Visibility)
        continue
    src=next(o for o in d.Objects if o.isDerivedFrom("Mesh::Feature"))
    assert not src.Visibility
    obj=G.Selection.getSelection()[0]
    assert abs(obj.Shape.Volume-(40*24*6-16*math.pi*4))<.01,obj.Shape.Volume
    proj=R.M.Project([SimpleNamespace(Object=obj,SubElementNames=[])])
    assert len(proj.layers[0].items())==1
    assert abs(proj.layers[1].items()[1][0].BoundBox.XLength-8)<.001
    print("rebuild, resize, approve, reopen OK",existing)
G.Selection.clearSelection()
G.activateWorkbench("PartWorkbench")
A.closeDocument(d.Name)
w.close()
wait_ms(300)
