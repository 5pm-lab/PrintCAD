"""Qt events in a disposable PrintCAD window. No system-wide clicks or keystrokes."""
import os,faulthandler,time
import FreeCAD as A,FreeCADGui as G
assert "PrintCAD-" in A.getUserAppDataDir()
faulthandler.dump_traceback_later(85,exit=True)
G.showMainWindow()
try:
    from PySide6.QtTest import QTest
    from PySide6 import QtGui
except ImportError:
    from PySide2.QtTest import QTest
    from PySide2 import QtGui
w=G.getMainWindow()
w.setWindowOpacity(0)
w.showNormal()
w.resize(1440,900)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as u
from printcad_edit import C,Q
p=u.panel
e=p.editor
d=A.newDocument()
v=G.activeDocument().activeView()
def pump():
    for i in range(10):
        G.updateGui()
        time.sleep(.04)
pump()
mdi=w.findChild(Q.QMdiArea)
mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
G.Selection.addSelection(a,"Face6")
pump()
p.refresh()
grip=e.grips[0]
assert grip.isVisible() and "横幅" in grip.text()
def fill():
    dialog=Q.QApplication.activeModalWidget()
    if isinstance(dialog,Q.QInputDialog):
        dialog.setDoubleValue(46.25)
        dialog.accept()
C.QTimer.singleShot(250,fill)
QTest.mouseDClick(grip,C.Qt.LeftButton)
assert a.Length.Value==46.25,a.Length
pump()
print("Qt double click + input PASS")
grip=e.grips[3]
e.magnet.setChecked(False)
e.snap.setChecked(False)
original=a.Placement.Base.x
def move_drag(modifier):
    QTest.mousePress(grip,C.Qt.LeftButton)
    assert e.dragging==grip
    pos=grip.rect().center()+C.QPoint(48,0)
    event=QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(pos),C.QPointF(grip.mapToGlobal(pos)),C.Qt.NoButton,C.Qt.LeftButton,modifier)
    Q.QApplication.sendEvent(grip,event)
    assert e.live.isVisible() and a.Placement.Base.x!=original
move_drag(C.Qt.NoModifier)
delta=a.Placement.Base.x-original
QTest.keyClick(grip,C.Qt.Key_Escape)
QTest.mouseRelease(grip,C.Qt.LeftButton)
assert a.Placement.Base.x==original and not d.HasPendingTransaction
pump()
move_drag(C.Qt.ShiftModifier)
QTest.mouseRelease(grip,C.Qt.LeftButton)
print("delta, fine",delta,a.Placement.Base.x-original,grip.direction,flush=True)
assert abs(a.Placement.Base.x-original-delta*.1)<.001
d.undo()
d.recompute()
assert a.Placement.Base.x==original
print("Qt press drag fine release Esc undo PASS")
pump()
G.Selection.clearSelection()
G.Selection.addSelection(a,"Face2")
pump()
popup=[]
def close_menu():
    menu=Q.QApplication.activePopupWidget()
    if isinstance(menu,Q.QMenu):
        for action in menu.actions():
            if "PrintCAD" in action.text() and action.menu():
                popup.extend(k.text() for k in action.menu().actions())
        menu.close()
area=e.area
target=area.childAt(area.rect().center()) or area
print("menu target",target.metaObject().className(),flush=True)
timer=C.QTimer()
timer.timeout.connect(close_menu)
timer.start(150)
QTest.mouseClick(target,C.Qt.RightButton)
pump()
if not popup:
    pos=target.rect().center()
    Q.QApplication.sendEvent(target,QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse,pos,target.mapToGlobal(pos)))
    pump()
timer.stop()
print("right click",popup,flush=True)
assert "面に穴" in popup and "貫通穴" not in popup
print("Qt context menu PASS",flush=True)
os._exit(0)
