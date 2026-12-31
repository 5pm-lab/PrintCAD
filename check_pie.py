from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_paint as P, printcad_paint_model as M
from unittest.mock import patch
folder=Path("qa")/("pie"+"".join(A.Version()[:2]))
folder.mkdir(parents=True,exist_ok=True)
a=u.M.make(d,"Part::Box",[60,40,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
G.Selection.clearSelection()
G.Selection.addSelection(a,"Face6")
pump()
area=p.editor.area
ctl=p.pie
def aim(cv):
    Q.QApplication.setActiveWindow(cv.window())
    cv.setFocus()
    QtGui.QCursor.setPos(cv.mapToGlobal(cv.rect().center()))
    wait_ms(180)
    print('focus',Q.QApplication.focusWidget(),ctl.target(),flush=True)
aim(area)
def press(cv):
    QTest.keyPress(cv,C.Qt.Key_Q)
    wait_ms(110)
    assert ctl.wheel
    return ctl.wheel
def tap(cv):
    wheel=press(cv)
    QTest.keyRelease(cv,C.Qt.Key_Q)
    assert ctl.wheel is wheel and not wheel.held
    return wheel
with patch.object(p,"run") as run:
    wheel=tap(area)
    pt=wheel.center+C.QPoint(-72,-72)
    def move(wheel,pt):
        evt=QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(pt),C.QPointF(wheel.mapToGlobal(pt)),C.Qt.NoButton,C.Qt.NoButton,C.Qt.NoModifier)
        Q.QApplication.sendEvent(wheel,evt)
    move(wheel,pt)
    wait_ms(80)
    print(wheel.names,wheel.hot,flush=True)
    print("active",ctl.wheel is wheel,wheel.sector(pt),p.buttons["貫通穴"].isEnabled())
    wheel.grab(C.QRect(wheel.center-C.QPoint(162,162),C.QSize(324,324))).save(str(folder/"face.png"))
    QTest.mouseClick(wheel,C.Qt.LeftButton,C.Qt.NoModifier,pt)
    wait_ms(140)
    print('after click',ctl.wheel,run.call_args)
    run.assert_called_once_with("貫通穴")
    wheel=press(area)
    move(wheel,wheel.center+C.QPoint(0,-95))
    wait_ms(260)
    QTest.keyRelease(area,C.Qt.Key_Q)
    wait_ms(140)
    assert run.call_count==2 and run.call_args[0]==("面を伸縮",)
    wheel=tap(area)
    QTest.keyClick(area,C.Qt.Key_Escape)
    wait_ms(160)
    assert not ctl.wheel and run.call_count==2
    wheel=press(area)
    wait_ms(220)
    QTest.keyRelease(area,C.Qt.Key_Q)
    wait_ms(120)
    assert not ctl.wheel and run.call_count==2
    QtGui.QCursor.setPos(area.mapToGlobal(C.QPoint(8,10)))
    wheel=tap(area)
    assert min(wheel.center.x(),wheel.center.y())>=wheel.radius
    QTest.mouseClick(wheel,C.Qt.LeftButton,C.Qt.NoModifier,wheel.center)
    wait_ms(140)
    assert not ctl.wheel and run.call_count==2
    p.search.setFocus()
    QTest.keyClick(p.search,C.Qt.Key_Q)
    assert not ctl.wheel and p.search.text().lower()=="q"
    p.search.clear()
ed=P.Editor(w,M.Project([]))
ed.setModal(True)
ed.show()
wait_ms(260)
cv=ed.canvas
aim(cv)
wheel=tap(cv)
cv.grab().save(str(folder/"paint.png"))
QTest.mouseClick(wheel,C.Qt.LeftButton,C.Qt.NoModifier,wheel.center+C.QPoint(95,0))
wait_ms(180)
assert ed.tool=="四角"
ed.select("輪郭")
QTest.mouseClick(cv,C.Qt.LeftButton,C.Qt.NoModifier,cv.rect().center())
assert cv.vertices
wheel=tap(cv)
assert wheel.names==("直線","円弧")
QTest.mouseClick(wheel,C.Qt.LeftButton,C.Qt.NoModifier,wheel.center+C.QPoint(0,90))
assert ed.arc_next.isChecked() and cv.vertices
cv.clear_path()
ed.reject()
wait_ms(150)
def settings(key):
    def change():
        dlg=Q.QApplication.activeModalWidget()
        dlg.findChild(Q.QComboBox).setCurrentText(key)
        for spin in dlg.findChildren(Q.QSpinBox):
            spin.setValue(320 if spin.maximum()>100 else 65)
        dlg.accept()
    C.QTimer.singleShot(140,change)
    ctl.settings()
    assert ctl.key==key and ctl.size==320 and ctl.opacity==65
settings("R")
aim(area)
QTest.keyClick(area,C.Qt.Key_R)
assert ctl.wheel and ctl.wheel.radius==160
QTest.keyClick(area,C.Qt.Key_Escape)
settings("オフ")
assert not ctl.code
A.closeDocument(d.Name)
w.close()
wait_ms(300)
print("PIE PASS",flush=True)
