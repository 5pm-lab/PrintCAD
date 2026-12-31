"""Send real Qt pointer events on an isolated profile and count solid calculations."""
from pathlib import Path
exec(Path("check_machining.py").read_text("utf8").split("def fail(")[0])
from printcad_design import G as QtGui
from unittest.mock import patch
for kind in (m.SLIDE,m.RAIL):
    surface=m.Surface(a,a.Shape.Faces[5])
    dlg=m.Studio(p,surface,kind==m.RAIL)
    dlg.menu.setCurrentText(kind)
    dlg.show()
    pump(400)
    assert dlg.op,dlg.status.text()
    plan=dlg.plan
    x,y,s=plan.mapping()
    def point(u,v):
        return C.QPoint(round(x+s*u),round(y-s*v))
    def move(pt,mod=C.Qt.NoModifier):
        event=QtGui.QMouseEvent(C.QEvent.MouseMove,C.QPointF(pt),C.QPointF(plan.mapToGlobal(pt)),
                              C.Qt.NoButton,C.Qt.LeftButton,mod)
        Q.QApplication.sendEvent(plan,event)
        Q.QApplication.processEvents()
    with patch.object(surface,"run",wraps=surface.run) as run:
        QTest.mousePress(plan,C.Qt.LeftButton,C.Qt.ShiftModifier,point(0,0))
        for i in range(40):
            move(point(15*i/39,3*i/39),C.Qt.ShiftModifier)
        assert dlg.x.value()==15 and dlg.y.value()==0,(dlg.x.value(),dlg.y.value())
        assert run.call_count==0 and not dlg.ok.isEnabled() and dlg.overlay.isVisible()
        assert plan.guides and plan.axis=="X"
        dlg.grab().save(str(folder/"drag.png"))
        QTest.mouseRelease(plan,C.Qt.LeftButton,C.Qt.ShiftModifier,point(15,3))
        pump(180)
        assert run.call_count==1 and dlg.op and dlg.overlay.isHidden(),dlg.status.text()
        assert abs(dlg.op.tool.BoundBox.Center.x-surface.frame.Base.x-15)<.01
    QTest.mousePress(plan,C.Qt.LeftButton,C.Qt.ShiftModifier,point(15,0))
    move(point(12,10),C.Qt.ShiftModifier)
    assert dlg.x.value()==15 and plan.axis=="Y"
    QTest.mouseRelease(plan,C.Qt.LeftButton,C.Qt.ShiftModifier,point(12,10))
    QTest.mouseClick(plan,C.Qt.LeftButton,C.Qt.NoModifier,point(1,1))
    assert dlg.x.value()==dlg.y.value()==0
    QTest.mouseClick(plan,C.Qt.LeftButton,C.Qt.AltModifier,point(1,1))
    assert dlg.x.value()!=0
    dlg.snap.setChecked(False)
    QTest.mouseClick(plan,C.Qt.LeftButton,C.Qt.NoModifier,point(-1,-1))
    assert dlg.x.value()!=0
    dlg.snap.setChecked(True)
    dlg.degrees.setValue(90)
    QTest.mouseClick(plan,C.Qt.LeftButton,C.Qt.NoModifier,point(0,5))
    assert dlg.y.value()==5
    dlg.render()
    assert dlg.op and dlg.ok.isEnabled()
    dlg.close()
    print(kind,"PASS",flush=True)
os._exit(0)
