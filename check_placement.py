"""Common placement gestures on an isolated profile."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("bars={")[0])
import printcad_machining as m
from printcad_lettering import LetterDialog

def drag(view,start,end):
    mods=C.Qt.ControlModifier|C.Qt.ShiftModifier
    QTest.mousePress(view,C.Qt.LeftButton,mods,start)
    event=QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(end),C.QPointF(view.mapToGlobal(end)),
                            C.Qt.NoButton,C.Qt.LeftButton,mods)
    Q.QApplication.sendEvent(view,event)
    QTest.mouseRelease(view,C.Qt.LeftButton,mods,end)
    wait_ms(210)

surface=m.Surface(a,a.Shape.Faces[5])
dlg=m.Studio(p,surface)
dlg.show()
for kind in m.RECIPES:
    if kind==m.FOOT:
        continue
    if kind in m.JIG_ONLY and dlg.menu.findText(kind)<0:
        dlg.close()
        dlg=m.Studio(p,surface,True)
        dlg.show()
    dlg.menu.setCurrentText(kind)
    dlg.plan.guide()
    dlg.overlay.follow()
    dlg.grab()
    dlg.overlay.hide()
    if kind==m.RIB:
        wait_ms(200)
        def wheel(mod):
            pos=dlg.plan.rect().center()
            ev=QtGui.QWheelEvent(C.QPointF(pos),C.QPointF(dlg.plan.mapToGlobal(pos)),
                                C.QPoint(),C.QPoint(0,120),C.Qt.NoButton,mod,C.Qt.NoScrollPhase,False)
            Q.QApplication.sendEvent(dlg.plan,ev)
        wheel(C.Qt.NoModifier)
        assert dlg.degrees.value()==15
        wheel(C.Qt.AltModifier)
        assert dlg.degrees.value()==16
        QTest.mouseDClick(dlg.plan,C.Qt.LeftButton)
        assert dlg.x.findChild(Q.QLineEdit).hasSelectedText()
        print("wheel and double click PASS",flush=True)
dlg.close()
for kind in (m.BORE,m.PIN):
    dlg=m.Studio(p,surface,kind==m.PIN)
    dlg.menu.setCurrentText(kind)
    dlg.show()
    wait_ms(300)
    plan=dlg.plan
    mid=plan.rect().center()
    drag(plan,mid,mid+C.QPoint(76,8))
    assert len(dlg.copies)==1 and dlg.y.value()==0 and dlg.op,dlg.status.text()
    assert len(dlg.op.tool.Solids)==2
    t=dlg.x.value()
    QTest.keyClick(plan,C.Qt.Key_Right)
    QTest.keyClick(plan,C.Qt.Key_Up,C.Qt.ShiftModifier)
    assert abs(dlg.x.value()-t-1)<.001 and dlg.y.value()==.1
    dlg.render()
    d.openTransaction("test")
    result=surface.commit(d,kind,dlg.op)
    assert result.Shape.isValid()
    d.abortTransaction()
    QTest.keyClick(plan,C.Qt.Key_Backspace)
    assert not dlg.copies
    dlg.close()
    print(kind,"copy + keys PASS",flush=True)

def drive():
    try:
        box=Q.QApplication.activeModalWidget()
        if isinstance(box,LetterDialog):
            box.text.setText("A")
            box.angle.setValue(30)
            box.refresh()
            plan=box.view
            drag(plan,plan.rect().center(),plan.rect().center()+C.QPoint(125,9))
            assert len(box.copies)==1 and box.ok.isEnabled(),box.status.text()
        else:
            plan=box.surface
            drag(plan,plan.screen(box.origin),plan.screen(box.origin+box.right*14+box.up*2))
            assert len(box.copies)==1 and box.valid and len(box.cylinders)==2,box.note.text()
        box.accept()
    except Exception:
        traceback.print_exc()
        os._exit(1)

for title in ("貫通穴","文字入れ"):
    choose("Face6")
    C.QTimer.singleShot(300,drive)
    p.run(title)
    result=G.Selection.getSelection()[0]
    assert result!=a and result.Shape.isValid()
    if title=="貫通穴":
        assert len(result.Tool.Links)==2
    else:
        assert result.Base.TypeId=="Part::Fuse"
    d.undo()
    d.recompute()
    print(title,"copy PASS",flush=True)
os._exit(0)
