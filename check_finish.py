"""Exercise native finish replay, individual editing, rollback and print review."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_paint_model as M
import printcad_finish as F
from types import SimpleNamespace
import Part
def plate(width,height):
    project.layers=[M.Layer("板",height,shape=M.rect(-width/2-20j,width/2+20j))]
    return project.save(d,M.build(None,project.layers))
project=M.Project([])
root=plate(100,6)
project.target=root
top=max(root.Shape.Faces,key=lambda f:f.CenterOfMass.z)
hole=u.M.hole(root,top,4,45,15)
d.recompute()
idx=next(i for i,e in enumerate(hole.Shape.Edges,1) if e.BoundBox.ZLength>5.9 and e.BoundBox.XMin<41)
finish=d.addObject("Part::Chamfer","Chamfer")
finish.Base=hole
finish.Edges=[(idx,1.,1.)]
hole.Visibility=False
d.recompute()
assert finish.isValid()
def resize(width,height):
    r,steps=F.chain(finish)
    saved=F.snapshot(steps)
    plate(width,height)
    F.replay(d,saved)
resize(120,9)
assert abs(hole.Tool.Placement.Base.x-145)<.001 and abs(hole.Tool.Height.Value-11)<.001
assert abs(finish.Shape.Volume-(120*40-math.pi*4-.5)*9)<.001
print('100 to 120 / 5mm clearance / chamfer PASS',flush=True)
def change(index,action,values):
    args=iter((index,action))
    panel=SimpleNamespace(choose=lambda *a:next(args),ask=lambda *a:values)
    d.openTransaction("change")
    try:
        from unittest.mock import patch
        with patch.object(F,"choose_step",return_value=(index,action)):
            result=F.history(panel,d,finish)
        d.recompute()
        assert result.isValid()
        d.commitTransaction()
        return result
    except:
        d.abortTransaction()
        d.recompute()
        raise
change(0,0,[5,-2,0])
assert hole.Tool.Radius.Value==2.5
change(1,0,[1.5])
assert finish.Edges[0][1]==1.5
def choose_history():
    dlg=Q.QApplication.activeModalWidget()
    dlg.grab().save(str(folder/"history.png"))
    dlg.accept()
C.QTimer.singleShot(150,choose_history)
assert F.choose_step(p,[hole,finish])==(1,False)
before=finish.Shape.Volume
try:
    change(0,0,[5,100,0])
    raise AssertionError('expected error')
except ValueError:
    assert abs(finish.Shape.Volume-before)<.001
assert change(0,1,[])==finish and finish.Base==root
assert abs(finish.Shape.Volume-(120*40-1.125)*9)<.001
assert '1.2 mm' in u.Print.preflight(finish.Shape)
assert '180 mm' in u.Print.preflight(Part.makeBox(190,10,1))
print('edit / delete / rollback / print PASS',flush=True)
G.Selection.clearSelection()
G.Selection.addSelection(finish)
p.refresh()
assert {"スケッチ再編集","加工履歴","印刷チェック"}<=set(p.context_ops)
def preview():
    dlg=Q.QApplication.activeModalWidget()
    size=dlg.findChild(Q.QDoubleSpinBox)
    size.setValue(999)
    retry=dlg.findChild(Q.QPushButton,"fitRetry")
    assert retry.isVisible()
    retry.click()
    assert 0<size.value()<999 and F.edge_fits(root.Shape,[1],size.value(),True)
    size.setValue(.6)
    dlg.findChild(Q.QCheckBox).click()
    dlg.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok).click()
d.openTransaction("preview")
C.QTimer.singleShot(200,preview)
feat=F.finish_edges(p,d,root,["Edge1"],"角丸")
assert feat.Shape.isValid() and feat.Edges[0][1]==.6
d.abortTransaction()
d.recompute()
print("edge preview PASS",flush=True)
import printcad_paint as P
from printcad_holes import Pattern,apply_pattern
project=M.Project([])
a=plate(100,6)
cs=[(1.5,8,A.Vector(90+x,90+y,-1),A.Vector(0,0,1)) for x in (-45,45) for y in (-15,15)]
batch=apply_pattern(a,None,None,Pattern([],cs))
d.recompute()
G.Selection.clearSelection()
G.Selection.addSelection(batch)
p.refresh()
def resize_drawing():
    dlg=Q.QApplication.activeModalWidget()
    if isinstance(dlg,P.Editor):
        dlg.paint(M.rect(-60-20j,60+20j))
        dlg.heightbox.setValue(8)
        dlg.finish()
C.QTimer.singleShot(240,resize_drawing)
Q.QMessageBox.warning=lambda owner,title,text:print(text,flush=True)
p.run("スケッチ再編集")
assert all(abs(abs(t.Placement.Base.x-90)-55)<.001 for t in batch.Tool.Links)
assert abs(batch.Shape.Volume-(120*40-4*math.pi*1.5**2)*8)<.001
assert batch.Visibility and not a.Visibility
print("panel / four holes / sketch edit PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
