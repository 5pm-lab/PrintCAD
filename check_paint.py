"""FreeCAD dialog gestures, geometry, export and persistence."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_paint as P
import printcad_paint_model as M
import Mesh
def fail(*args):
    raise AssertionError(args[-1])
Q.QMessageBox.warning=fail
errors=[]
calls=[]
def exercise(mode):
    def action():
        ed=Q.QApplication.activeModalWidget()
        try:
            assert isinstance(ed,P.Editor),type(ed)
            calls.append(mode)
            cv=ed.canvas
            wait_ms(240)
            buttons=list(ed.buttons.values())
            assert all(l.geometry().bottom()<r.geometry().top() and l.x()==r.x() for l,r in zip(buttons,buttons[1:]))
            def drag(tool,a,b,right=False):
                ed.buttons[tool].click()
                def pt(z):
                    q=cv.origin()+cv.scale*z.conjugate()
                    return C.QPoint(round(q.real),round(q.imag))
                button=C.Qt.RightButton if right else C.Qt.LeftButton
                QTest.mousePress(cv,button,C.Qt.NoModifier,pt(a))
                if tool=="四角" and not right and mode=="new":
                    cv.track(b)
                    wait_ms(225)
                    assert ed.preview.tris and ed.current().shape is None
                QTest.mouseRelease(cv,button,C.Qt.NoModifier,pt(b))
                if ed.status.styleSheet().endswith("ab491a"):
                    print(ed.status.text(),flush=True)
            if mode=="new":
                ed.snap.setChecked(False)
                drag("ペン",.2+.2j,5.2+.2j)
                assert ed.current().shape.Area==6 or abs(ed.current().shape.Area-6)<.01
                drag("消しゴム",.2+.2j,1.2+.2j)
                assert abs(ed.current().shape.Area-4)<.01
                ed.restore(False)
                ed.restore(False)
                drag("四角",-20-15j,20+15j)
                drag("四角",-10-5j,10+5j,True)
                assert abs(ed.current().shape.Area-1000)<.01
                drag("塗りつぶし",0j,0j)
                assert abs(ed.current().shape.Area-1200)<.01
                ed.add_layer()
                ed.heightbox.setValue(12)
                ed.select("直線")
                ed.center_snap.setChecked(False)
                ed.widthbox.setValue(2)
                drag("直線",-19-14j,19-14j)
                drag("直線",19-14j,19+14j)
                drag("直線",19+14j,-19+14j)
                drag("直線",-19+14j,-19-14j)
                assert abs(ed.current().shape.Area-(1200-36*26))<.001,ed.current().shape.Area
                drag("直線",-7-13j,-7+13j)
                drag("範囲",-9-12j,-5+12j)
                ed.duplicate.setChecked(True)
                # Drag the selected stripe directly without resetting the tool.
                def move(delta):
                    q=cv.origin()+cv.scale*(-7)
                    start=C.QPoint(round(q.real),round(q.imag))
                    QTest.mousePress(cv,C.Qt.LeftButton,C.Qt.NoModifier,start)
                    QTest.mouseRelease(cv,C.Qt.LeftButton,C.Qt.NoModifier,start+C.QPoint(round(delta*cv.scale),0))
                move(14)
                assert abs(ed.current().shape.Area-364)<.01,ed.current().shape.Area
                ed.restore(False)
                ed.duplicate.setChecked(False)
                drag("範囲",-9-12j,-5+12j)
                move(14)
                assert abs(ed.current().shape.Area-316)<.01
                ed.delete_region()
                assert abs(ed.current().shape.Area-268)<.01
                ed.restore(False)
                ed.restore(False)
                drag("直線",7-13j,7+13j)
                ed.offset.setChecked(True)
                assert cv.contour is not None
                drag("補助線",-15+0j,15+0j)
                ed.snap.setChecked(True)
                assert cv.snap(.01j)==0j
                ed.add_layer()
                ed.kind.setCurrentIndex(1)
                ed.heightbox.setValue(6)
                drag("円",0-14j,4-14j)
                ed.render()
                wait_ms(200)
                assert ed.ok.isEnabled(),ed.status.text()
                assert len(ed.result.Solids)==1
                assert ed.result.Volume<2400+368*12
                ed.grab().save(str(folder/"paint.png"))
                print("new",ed.result.Volume,ed.size(),flush=True)
            elif mode=="edit":
                assert len(ed.project.layers)==3
                ed.heightbox.setValue(5)
            elif mode=="side":
                assert ed.project.face
                drag("四角",-4-4j,4+4j)
                ed.heightbox.setValue(3)
            elif mode=="cancel":
                ed.reject()
                return
            ed.finish()
            if ed.isVisible():
                raise AssertionError(ed.status.text())
        except Exception:
            errors.append(traceback.format_exc())
            ed.reject()
    C.QTimer.singleShot(300,action)
    p.run("ペイントスケッチ")
    assert not errors,errors
    assert calls[-1]==mode
    pump()
assert "ペイントスケッチ" in p.buttons
from printcad_design import SYMBOLS,icon
assert all(name in SYMBOLS and not icon(name).pixmap(18,18).isNull() for name in p.buttons),set(p.buttons)-set(SYMBOLS)
assert not QtGui.QIcon(G.activeWorkbench().Icon).pixmap(24,24).isNull()
p.grab().save(str(folder/"workbench.png"))
exercise("new")
obj=p.selection()[0].Object
assert obj.PaintData and obj.Shape.isValid()
assert abs(obj.Shape.BoundBox.Center.x-90)<.01
old=obj.Shape.Volume
filename=str(Path(os.environ["FREECAD_USER_HOME"])/"Paint.FCStd")
d.saveAs(filename)
A.closeDocument(d.Name)
d=A.openDocument(filename)
pump()
obj=d.getObject("PaintSketch")
G.Selection.clearSelection()
G.Selection.addSelection(obj,"Face1")
p.choose=lambda *args:0
exercise("edit")
assert obj.Shape.Volume>old
print("reopen and edit PASS",flush=True)
stl=filename+".stl"
Mesh.export([obj],stl)
assert Mesh.Mesh(stl).isSolid()
exercise("cancel")
G.Selection.clearSelection()
a=u.M.make(d,"Part::Box",[60,40,20])
d.recompute()
G.Selection.addSelection(a,"Face2")
exercise("side")
result=p.selection()[0].Object
assert abs(result.Shape.Volume-48192)<.01,result.Shape.Volume
assert abs(result.Shape.BoundBox.XMax-a.Shape.BoundBox.XMax-3)<.001
assert not a.Visibility
d.undo()
d.recompute()
assert a.Visibility
print("side / cancel / undo / STL PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
