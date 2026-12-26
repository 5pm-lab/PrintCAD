"""Printing tools. Run only on an installed, disposable FreeCAD profile."""
import math
import os
from pathlib import Path
import time
import traceback
import faulthandler
import FreeCAD as A,FreeCADGui as G
assert "PrintCAD-" in A.getUserAppDataDir()
faulthandler.dump_traceback_later(150,exit=True)
G.showMainWindow()
w=G.getMainWindow()
w.setWindowOpacity(0)
w.showNormal()
w.resize(1366,840)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as u
import printcad_machining as m
from printcad_design import Q,C
import Part,Mesh
try:
    from PySide6.QtTest import QTest
except ImportError:
    from PySide2.QtTest import QTest
folder=Path("qa")/("machining"+"".join(A.Version()[:2]))
folder.mkdir(parents=True,exist_ok=True)
p=u.panel
d=A.newDocument()
a=u.M.make(d,"Part::Box",[60,40,12])
d.recompute()
v=G.activeDocument().activeView()
v.viewAxonometric()
v.fitAll()
def pump(ms=120):
    until=time.monotonic()+ms/1000
    while time.monotonic()<until:
        Q.QApplication.processEvents()
        time.sleep(.01)
pump(350)
def fail(*args):
    raise AssertionError(args[-1])
Q.QMessageBox.warning=fail
assert "専用加工" in p.buttons
surface=m.Surface(a,a.Shape.Faces[-1])
def vol(kind,values=None):
    op=surface.run(kind,values or m.defaults(kind))
    return abs(op.shape.Volume-a.Shape.Volume)
expected={
    m.RIB:14*10*2/2,
    m.SNAP:6*(1.5*14+1.2*3/2),
    m.INSERT:math.pi*(2.1**2*4.9+.6/3*(2.1**2+2.4**2+2.1*2.4)),
    m.NUT:5.8**2*math.sqrt(3)/2*2.6+math.pi*1.7**2*(12-2.6),
    m.SINK:math.pi*(1.7**2*(12-1.6)+1.6/3*(1.7**2+3.3**2+1.7*3.3)),
    m.BORE:math.pi*(3.1**2*3.2+1.7**2*8.8),
    m.COMB:5**2*math.sqrt(3)/2*15*12,
    m.SLIDE:30*6*3, m.RAIL:30*2.8*(4.6+2.8/3)}
for kind,volume in expected.items():
    actual=vol(kind)
    assert abs(actual-volume)<.001,(kind,actual,volume)
for kind,field,value in [(m.CABLE,"開口幅",0),(m.NUT,"通し穴の直径",0)]:
    vals=m.defaults(kind)
    vals[field]=value
    assert abs(vol(kind,vals)-(math.pi*4**2*12 if kind==m.CABLE else 5.8**2*math.sqrt(3)/2*2.6))<.001
for kind,field,value in [(m.COMB,"横の個数",100),(m.SINK,"頭の直径",2),(m.SNAP,"全高",2),(m.FOOT,"面取り幅",20),(m.BORE,"座ぐり深さ",13)]:
    vals=m.defaults(kind)
    vals[field]=value
    try:
        vol(kind,vals)
    except ValueError:
        pass
    else:
        raise AssertionError((kind,field,value))
print("analytic volumes + validation PASS",flush=True)

def exercise(kind,sub="Face6",cancel=False):
    G.Selection.clearSelection()
    G.Selection.addSelection(a,sub)
    p.refresh()
    assert "専用加工" in p.context_ops
    before=len(d.Objects)
    initial=a.Shape.Volume
    errors=[]
    volumes=[]
    def action():
        dlg=Q.QApplication.activeModalWidget()
        try:
            assert isinstance(dlg,m.Studio),type(dlg)
            if kind==m.RAIL:
                assert dlg.kind==m.SLIDE and dlg.partner.isVisible()
                dlg.fields["入口の幅"].setValue(5.4)
                dlg.partner.click()
                assert dlg.kind==m.RAIL and dlg.fields["入口の幅"].value()==5.4
                dlg.grab().save(str(folder/"rail.png"))
            dlg.menu.setCurrentText(kind)
            if kind==m.INSERT:
                dlg.fields["入口の直径"].setValue(1.3)
                dlg.render()
                assert not dlg.ok.isEnabled() and dlg.op is None
                dlg.fields["入口の直径"].setValue(4.8)
                QTest.mouseClick(dlg.plan,C.Qt.LeftButton,C.Qt.NoModifier,
                                 dlg.plan.rect().center()+C.QPoint(12,9))
                assert dlg.x.value()>0 and dlg.y.value()<0
            if kind in m.ROTATABLE and kind!=m.COMB:
                dlg.degrees.setValue(25)
            pump(315)
            assert dlg.op is not None,(kind,dlg.status.text())
            assert dlg.ok.isEnabled() and dlg.preview.tris
            assert a.Visibility and len(d.Objects)==before and abs(a.Shape.Volume-initial)<.001
            assert dlg.ok.isVisibleTo(dlg)
            volumes.append(dlg.op.shape.Volume)
            if kind in (m.SNAP,m.COMB,m.BORE,m.FOOT):
                dlg.grab().save(str(folder/(kind+".png")))
            if cancel:
                QTest.keyClick(dlg,C.Qt.Key_Escape)
            else:
                dlg.ok.click()
        except Exception:
            errors.append(traceback.format_exc())
            dlg.reject()
    C.QTimer.singleShot(150,action)
    p.run("溝・レール" if kind==m.RAIL else "固定・補強" if kind in m.JIG_ONLY else "専用加工")
    assert not errors,errors
    assert volumes and not d.HasPendingTransaction
    if not cancel:
        obj=p.selection()[0].Object
        assert not a.Visibility and obj.Visibility and obj.Shape.isValid()
        assert abs(obj.Shape.Volume-volumes[0])<.001
        assert obj.TypeId==("Part::Chamfer" if kind==m.FOOT else "Part::Fuse" if kind in m.ADDITIVE else "Part::Cut")
        if kind in (m.COMB,m.SNAP,m.SINK):
            stl=str(Path(os.environ["FREECAD_USER_HOME"])/"machining.stl")
            Mesh.export([obj],stl)
            assert Mesh.Mesh(stl).isSolid()
        G.Selection.clearSelection()
        d.undo()
        d.recompute()
    assert a.Visibility and len(d.Objects)==before
    print(kind,sub,"cancel" if cancel else "commit+undo","PASS",flush=True)
exercise(m.INSERT,cancel=True)
for kind in m.RECIPES:
    exercise(kind,"Face5" if kind==m.FOOT else "Face6")
exercise(m.BORE,"Face2")
a.Placement=A.Placement(A.Vector(0,0,0),A.Rotation(A.Vector(1,0,0),30))
d.recompute()
exercise(m.RIB)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
pump(350)
