from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_align as L
boxes=[]
for i in range(3):
    obj=d.addObject("Part::Box","Box")
    obj.Length=10+i
    obj.Height=6+2*i
    obj.Placement=A.Placement(A.Vector(i*23,i*6,i*2),A.Rotation())
    boxes.append(obj)
d.recompute()
G.Selection.clearSelection()
p.refresh()
assert p.buttons["位置合わせ"].isEnabled()
p.switch("配置")
p.refresh()
assert "位置合わせ" in p.context_ops
G.Selection.addSelection(boxes[0])
G.Selection.addSelection(boxes[1],"Face2")
pump()
errors=[]
def check(mode):
    dlg=Q.QApplication.activeModalWidget()
    try:
        assert isinstance(dlg,L.Align)
        assert dlg.chosen==[0,1]
        assert dlg.apply_btn.width()>80 and dlg.pick.width()>80
        dlg.scene.repaint()
        a,b,c,*_=next(t for t in dlg.scene.screen if t[3]==2)
        point=((a+b+c)/3+C.QPointF(dlg.scene.width()/2,dlg.scene.height()/2)).toPoint()
        QTest.mouseClick(dlg.scene,C.Qt.LeftButton,C.Qt.NoModifier,point)
        assert dlg.chosen==[0,1,2],dlg.chosen
        dlg.buttons[2,1].click()
        dlg.buttons[0,5].click()
        assert dlg.modes==[5,0,1]
        assert boxes[1].Placement.Base.x==23
        dlg.grab().save(str(folder/"align.png"))
        if mode=="cancel":dlg.reject()
        elif mode=="pick":dlg.pick.click()
        else:dlg.apply_btn.click()
    except Exception:
        errors.append(traceback.format_exc())
        dlg.reject()
for mode in ("cancel","align","pick"):
    C.QTimer.singleShot(200,lambda m=mode:check(m))
    L.run(p,d,boxes[:2]) if mode=="pick" else p.run("位置合わせ")
    assert not errors,errors
    if mode=="cancel":
        assert G.Selection.getSelectionEx()[1].SubElementNames
        continue
    assert len(p.selection())==3 and all(not s.SubElementNames for s in p.selection())
    if mode=="align":
        assert boxes[2].Placement.Base.x==21 and boxes[2].Placement.Base.z==0
        d.undo()
        d.recompute()
    assert boxes[1].Placement.Base.x==23
print("align selection, mixed picks, preview, cancel, apply and undo OK")
G.Selection.clearSelection()
G.activateWorkbench("PartWorkbench")
A.closeDocument(d.Name)
w.close()
wait_ms(300)
