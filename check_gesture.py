from pathlib import Path
exec(Path("check_direct.py").read_text("utf8").split('a=u.M.make(d,"Part::Box"')[0])
import printcad_edit as E,printcad_paint as P,printcad_paint_model as M
a=u.M.make(d,"Part::Box",[40,30,20])
d.recompute()
v.viewAxonometric()
v.fitAll()
pump()
choose(a,"Face6")
t=e.controls
pos=E.project(v,e.area,a.Placement.multVec(V(12,13,20)))
QTest.mousePress(e.area,C.Qt.LeftButton,C.Qt.NoModifier,pos)
assert e.dragging, t.hits(pos,0)
pt=pos+C.QPoint(0,-45)
Q.QApplication.sendEvent(e.area,QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(pt),C.QPointF(e.area.mapToGlobal(pt)),C.Qt.NoButton,C.Qt.LeftButton,C.Qt.NoModifier))
QTest.mouseRelease(e.area,C.Qt.LeftButton,C.Qt.NoModifier,pt)
wait_ms(350)
assert a.Height.Value>20 and not d.HasPendingTransaction,a.Height
old=a.Height.Value
choose(a,"Face6")
button=grip("face")
QTest.mousePress(button,C.Qt.LeftButton)
assert e.dragging==button
def confirm():
    win=Q.QApplication.activeModalWidget()
    if win:
        print("numeric",win.findChild(Q.QLineEdit).text(),flush=True)
        win.accept()
C.QTimer.singleShot(240,confirm)
QTest.keyClick(button,C.Qt.Key_3)
QTest.mouseRelease(button,C.Qt.LeftButton)
wait_ms(250)
assert abs(a.Height.Value-old-3)<.001,(a.Height,old)
print("surface drag PASS",flush=True)
t.navigate("rotate",C.QPoint(8,2))
t.navigate("pan",C.QPoint(4,-5))
def configure():
    win=Q.QApplication.activeModalWidget()
    for combo in win.findChildren(Q.QComboBox):
        if combo.findText("ダーク")>=0:
            combo.setCurrentText("ダーク")
    win.accept()
C.QTimer.singleShot(200,configure)
p.preferences.click()
wait_ms(300)
assert t.dark
w.grab().save(str(folder/"upgrade-dark.png"))
ed=P.Editor(p,M.Project([]))
ed.show()
wait_ms(300)
ed.grab().save(str(folder/"upgrade-sketch-dark.png"))
ed.close()
e.prefs.SetInt("Theme",1)
t.apply_theme()
assert not t.dark
print("navigation and theme PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(400)
