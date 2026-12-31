from pathlib import Path
exec(Path("check_direct.py").read_text("utf8").split('a=u.M.make(d,"Part::Box"')[0])
import printcad_align as L
import printcad_finish as F
a=u.M.make(d,"Part::Box",[20,20,12])
b=u.M.make(d,"Part::Box",[20,20,12])
b.Placement=A.Placement(a.Placement.Base+V(44,0,0),A.Rotation())
d.recompute()
v.fitAll()
pump()
choose(a)
dlg=L.Align(p,d,[a,b])
dlg.show()
wait_ms(300)
dlg.gap.setValue(2)
dlg.buttons[0,5].click()
wait_ms(200)
assert abs(dlg.offsets[1].x+22)<.001
dlg.reset()
sc=dlg.scene
sc.grab()
assert sc.screen
def point(i):
    a1,b1,c1=next(x[:3] for x in sc.screen if x[3]==i)
    return ((a1+b1+c1)/3).toPoint()+C.QPoint(sc.width()//2,sc.height()//2)
assert sc.surface(point(0))[0]==0
QTest.mouseClick(sc,C.Qt.LeftButton,C.Qt.ControlModifier,point(1))
assert dlg.chosen[0]==1
wait_ms(150)
sc.grab()
def top_hit(index,sign):
    for row in sc.screen:
        if row[3]!=index:
            continue
        pos=((row[0]+row[1]+row[2])/3).toPoint()+C.QPoint(sc.width()//2,sc.height()//2)
        hit=sc.surface(pos)
        if hit and hit[1].z*sign>.999:
            return pos
    raise AssertionError("no face")
start=top_hit(1,1)
QTest.mousePress(sc,C.Qt.LeftButton,C.Qt.ShiftModifier,start)
assert sc.mating
end=top_hit(0,-1)
QTest.mouseRelease(sc,C.Qt.LeftButton,C.Qt.ShiftModifier,end)
assert dlg.contact and abs(dlg.offsets[1].z+14)<.001
dlg.mate((1,V(-1,0,0),b.Placement.Base),(0,V(1,0,0),a.Placement.Base+V(20,0,0)))
assert abs(dlg.offsets[1].x+22)<.001
dlg.grab().save(str(folder/"align-stage.png"))
dlg.reject()
wait_ms(100)
assert F.safe_limit(a.Shape,[1],True,30)>0
def inspect():
    win=Q.QApplication.activeModalWidget()
    field=win.findChild(Q.QDoubleSpinBox)
    field.setValue(15)
    assert not win.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok).isEnabled()
    field.setValue(1)
    win.accept()
C.QTimer.singleShot(300,inspect)
assert p.ask("空洞化",[("壁・底厚",2,.1)])==[1]
import printcad_drafts as R
def draft_ui():
    win=Q.QDialog()
    field=Q.QDoubleSpinBox(win)
    buttons=Q.QDialogButtonBox(win)
    params=R.OperationDraft(win,buttons,"test",lambda:[field])
    return win,field,params
win,f,params=draft_ui()
f.setValue(4.5)
params.finish(0)
assert params.path.is_file()
win2,f2,params2=draft_ui()
params2.btn.click()
assert f2.value()==4.5
print("alignment, clearance, limit and cavity PASS",flush=True)
A.closeDocument(d.Name)
w.close()
wait_ms(400)
