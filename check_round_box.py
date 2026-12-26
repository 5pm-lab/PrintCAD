from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_finish as F
pump()
a=u.M.make(d,"Part::Box",[1.2,20,10])
d.recompute()
assert F.initial_radius(a.Shape,[1])==1.19
assert F.initial_radius(a.Shape,[1,3,5,7])==.59
def accept():
    dlg=Q.QApplication.activeModalWidget()
    if not dlg:
        C.QTimer.singleShot(100,accept)
        return
    dlg.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok).click()
d.openTransaction("round")
C.QTimer.singleShot(200,accept)
f=F.finish_edges(p,d,a,["Edge1"],"角丸")
assert f.Edges[0][1]==1.19
d.commitTransaction()
print("thin radius PASS")
for radius,t in [(2,2),(1,2),(3,1)]:
    a=u.M.make(d,"Part::Box",[30,20,12])
    d.recompute()
    assert F.initial_radius(a.Shape,[1])==2
    f=d.addObject("Part::Fillet","Round")
    f.Base=a
    f.Edges=[(i,radius,radius) for i in (1,3,5,7)]
    d.recompute()
    G.Selection.clearSelection()
    G.Selection.addSelection(f)
    p.refresh()
    assert p.buttons["空洞化"].isEnabled()
    p.ask=lambda *args:[t]
    p.run("空洞化")
    h=p.selection()[0].Object
    cavity=((30-2*t)*(20-2*t)-(4-math.pi)*max(0,radius-t)**2)*(12-t)
    assert abs(f.Shape.Volume-h.Shape.Volume-cavity)<.001,(h.Shape.Volume,cavity)
    assert h.Shape.isValid()
    print("shell PASS",radius,t)
    G.Selection.clearSelection()
    d.undo()
    d.recompute()
    assert f.Visibility
a=u.M.make(d,"Part::Box",[.6,15,6])
d.recompute()
assert F.initial_radius(a.Shape,[1],False)==.59
C.QTimer.singleShot(200,accept)
feat=F.finish_edges(p,d,a,["Edge1"],"面取り")
assert abs(feat.Edges[0][1]-.59)<1e-6
a=u.M.make(d,"Part::Cylinder",[20,12])
u.M.rotate(a,A.Vector(1,0,0),90)
d.recompute()
G.Selection.clearSelection()
G.Selection.addSelection(a)
p.refresh()
assert p.buttons["空洞化"].isEnabled()
p.ask=lambda *args:[2]
p.run("空洞化")
h=p.selection()[0].Object
assert abs(h.Shape.Volume-math.pi*(1200-640))<1e-4
del p.ask
print("chamfer cylinder PASS")
for name in ("正多角柱","長円柱"):
    p.refresh()
    assert p.buttons[name].isEnabled()
    C.QTimer.singleShot(180,accept)
    p.run(name)
    o=p.selection()[0].Object
    assert u.M.profile_name(o)==name
    assert o.Shape.isValid()
    p.refresh()
    assert p.buttons["寸法変更"].isEnabled()
    def edit():
        dlg=Q.QApplication.activeModalWidget()
        controls=dlg.findChildren(Q.QDoubleSpinBox)
        if name=="長円柱":
            controls[0].setValue(10)
            assert not dlg.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok).isEnabled()
            controls[0].setValue(50)
        else:
            dlg.findChild(Q.QSpinBox).setValue(8)
        controls[-1].setValue(15)
        accept()
    C.QTimer.singleShot(180,edit)
    p.run("寸法変更")
    assert abs(o.Shape.BoundBox.ZLength-15)<1e-5
    if name=="長円柱":
        assert abs(o.Shape.Volume-15*(600+100*math.pi))<1e-4
    else:
        assert o.Polygon==8
    print(name,"PASS")
print("PASS")
os._exit(0)
