"""Exercise actual PrintCAD dialogs with Qt pointer events, in disposable profiles."""
import os,time,math,traceback,faulthandler,sys
from pathlib import Path
import FreeCAD as A,FreeCADGui as G
assert "PrintCAD-" in A.getUserAppDataDir()
faulthandler.enable()
faulthandler.dump_traceback_later(120,exit=True)
if hasattr(G,"showMainWindow"):
    G.showMainWindow()
w=G.getMainWindow()
w.setWindowOpacity(0)
w.showNormal()
w.resize(1440,900)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as u
from printcad_design import C,Q,G as QtGui
try:
    from PySide6.QtTest import QTest
except ImportError:
    from PySide2.QtTest import QTest
folder=Path("qa")/("drill"+"".join(A.Version()[:2]))
folder.mkdir(parents=True,exist_ok=True)
p=u.panel
d=A.newDocument()
v=G.activeDocument().activeView()
def wait_ms(ms):
    until=time.monotonic()+ms/1000
    while time.monotonic()<until:
        Q.QApplication.processEvents()
        time.sleep(.01)

def pump():
    for i in range(8):
        G.updateGui()
        time.sleep(.04)
pump()
mdi=w.findChild(Q.QMdiArea)
mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
a=u.M.make(d,"Part::Box",[60,40,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
pump()
def choose(sub):
    # Another test window may have taken focus while the previous dialog closed.
    if not mdi.activeSubWindow() or not mdi.activeSubWindow().widget().inherits("Gui::View3DInventor"):
        mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
        pump()
    G.Selection.clearSelection()
    G.Selection.addSelection(a,sub)
    p.refresh()
def shot(name):
    v.saveImage(str((folder/(name+".png")).resolve()),640,480,"Current")
def fail(*args):
    raise AssertionError(args[-1])
Q.QMessageBox.warning=fail
pump()
pump()
pump()
bars={bar.objectName():[act.objectName() for act in bar.actions()] for bar in w.findChildren(Q.QToolBar) if bar.isVisible()}
print(bars,flush=True)
for name in ("Edge1","Vertex1","Face6"):
    choose(name)
    assert p.highlighting.group is not None
    shot(name)
pump()
w.grab().save(str(folder/"screen.png"))
assert {"File","Edit","View","Workbench"}<=bars.keys()
assert not {"Structure","Help"}.intersection(bars)
assert {"Std_ViewFitAll","Std_ViewFitSelection"}<=set(bars["View"])
assert {"Std_New","Std_Open","Std_Save"}<=set(bars["File"])
def exercise(name,sub,cancel=False):
    mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
    pump()
    mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
    choose(sub)
    if p.editor.area is None:
        print([(s.widget().metaObject().className(),s.widget().isVisible(),s==mdi.activeSubWindow()) for s in mdi.subWindowList()])
    initial=len(d.Objects)
    initialVolume=a.Shape.Volume
    initialCamera=v.getCameraOrientation()
    errors=[]
    ran=[]
    def action():
        dlg=Q.QApplication.activeModalWidget()
        if dlg is None:
            C.QTimer.singleShot(100,action)
            return
        try:
            assert isinstance(dlg,u.Holes.Drill),type(dlg)
            ran.append(1)
            print(name,"start",dlg.note.text(),dlg.surface.size(),flush=True)
            assert dlg.valid and dlg.preview.Shape.Volume<initialVolume
            assert not a.Visibility
            dlg.card.grab().save(str(folder/(name+".png")))
            shot(name+"before")
            dlg.boxes[0].setValue(8)
            if len(dlg.boxes)==4:
                dlg.boxes[1].setValue(4)
            wait_ms(110)
            assert dlg.valid
            start=dlg.surface.screen(dlg.origin)
            target=dlg.origin+dlg.right*8+dlg.up*3
            end=dlg.surface.screen(target)
            QTest.mousePress(dlg.surface,C.Qt.LeftButton,C.Qt.NoModifier,start)
            move=QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(end),C.QPointF(dlg.surface.mapToGlobal(end)),C.Qt.NoButton,C.Qt.LeftButton,C.Qt.NoModifier)
            Q.QApplication.sendEvent(dlg.surface,move)
            wait_ms(120)
            assert (dlg.center-target).Length<.45,(dlg.center,target)
            QTest.mouseRelease(dlg.surface,C.Qt.LeftButton,C.Qt.NoModifier,end)
            print("drag", [b.value() for b in dlg.boxes],flush=True)
            assert dlg.valid and dlg.preview.Shape.isValid()
            expected=math.pi*16*(20 if dlg.through else 4)
            assert abs(initialVolume-dlg.preview.Shape.Volume-expected)<.001
            shot(name+"after")
            dlg.boxes[-1].setValue(500)
            wait_ms(75)
            assert not dlg.ok.isEnabled() and a.Visibility
            dlg.reset()
            wait_ms(75)
            assert dlg.valid
            dlg.align()
            wait_ms(500)
            assert dlg.surface.width()>200
            QTest.mouseClick(dlg.surface,C.Qt.LeftButton,C.Qt.NoModifier,dlg.surface.screen(target))
            assert (dlg.center-target).Length<.45,(dlg.center,target)
            if cancel:
                QTest.keyClick(dlg,C.Qt.Key_Escape)
            else:
                dlg.ok.click()
        except Exception:
            errors.append(traceback.format_exc())
            dlg.reject()
    C.QTimer.singleShot(240,action)
    p.run(name)
    assert not errors,errors
    assert ran and not d.HasPendingTransaction
    assert not any(x.Name.startswith("HolePreview") for x in d.Objects)
    assert v.getCameraOrientation().isSame(initialCamera,.0001)
    if cancel:
        assert a.Visibility and len(d.Objects)==initial
    else:
        cut=p.selection()[0].Object
        assert cut.TypeId=="Part::Cut"
        assert abs(initialVolume-cut.Shape.Volume-math.pi*16*(20 if name in u.Holes.HOLES[:2] else 4))<.001
        G.Selection.clearSelection()
        d.undo()
        d.recompute()
        assert a.Visibility and len(d.Objects)==initial
    print(name,"cancel" if cancel else "commit+undo","PASS",flush=True)
p.choose=lambda *args:2
exercise("貫通穴","Face6",True)
exercise("貫通穴","Face6")
exercise("磁石穴","Face6")
exercise("ネジ通し穴","Face5")
exercise("面に穴","Face2")
a.Placement=A.Placement(A.Vector(0,0,0),A.Rotation(A.Vector(1,0,0),25))
d.recompute()
v.fitAll()
exercise("面に穴","Face6")
v.setCameraType("Perspective")
v.fitAll()
pump()
exercise("面に穴","Face6",True)
G.Selection.clearSelection()
pump()
assert p.highlighting.group is None
G.activateWorkbench("PartWorkbench")
pump()
assert u.panel is None
A.closeDocument(d.Name)
pump()
print("ALL HOLE TESTS PASS",flush=True)
w.close()
wait_ms(500)
