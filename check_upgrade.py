from pathlib import Path
exec(Path("check_finish.py").read_text("utf8").split("def resize(width")[0])
import printcad_paint as P
import printcad_paint_assist as H
ed=P.Editor(w,M.Project([]))
ed.show()
wait_ms(150)
cv=ed.canvas
ed.select("トリム")
cv.segments=[(0j,12+0j),(3-1j,3+1j),(8-1j,8+1j)]
H.guide_edit(cv,6+0j)
assert len(cv.segments)==4 and abs(cv.segments[0][1]-3)<1e-6 and abs(cv.segments[1][0]-8)<1e-6,cv.segments
cv.segments=[(1+1j,5+1j),(5+1j,5+4j),(5+4j,1+4j),(1+4j,1+1j)]
cv.guide()
ed.select("領域追加")
H.guide_edit(cv,2+2j)
assert abs(ed.current().shape.Area-12)<.001
cv.segments=[(0j,10j)]
ed.select("軸コピー")
H.guide_edit(cv,3j)
assert abs(ed.current().shape.Area-24)<.001
ed.select("円")
cv.start=0j
ed.aids.circles=[(20j,5,None)]
assert abs(H.infer(ed.aids,5+0j,5+0j,False))==5 and ed.aids.note=="同じ半径"
cv.start=None
ed.draft.close()
ed.close()
print("trim, region, mirror, radius PASS",flush=True)
G.Selection.clearSelection()
G.Selection.addSelection(finish)
p.refresh()
p.editor.controls.timeline.setChecked(True)
p.refresh()
wait_ms(220)
ribbon=p.editor.controls.history
assert ribbon.isVisible() and ribbon.count()==2,(ribbon.count(),p.context_ops)
p.editor.controls.hover_step(ribbon.item(1))
w.grab().save(str(folder/"upgrade-timeline.png"))
p.editor.controls.timeline.setChecked(False)
p.refresh()
errors=[]
def inspect():
    dlg=Q.QApplication.activeModalWidget()
    try:
        if dlg.windowTitle()=="印刷チェック":
            txt=dlg.findChild(Q.QTextBrowser).toPlainText()
            assert "肉厚" in txt and "最短" in txt and "離れた立体　1 個" in txt,txt
            dlg.grab().save(str(folder/"upgrade-print.png"))
        else:
            dlg.findChild(Q.QCheckBox).click()
            assert len(dlg.findChildren(P.Preview))==2
            dlg.grab().save(str(folder/"upgrade-history.png"))
    except Exception as ex:
        errors.append(str(ex))
    finally:
        dlg.reject()
floating=d.addObject("Part::Box","Floating")
floating.Length=20
floating.Width=12
floating.Height=3
floating.Placement=A.Placement(A.Vector(150,95,10),A.Rotation())
d.recompute()
C.QTimer.singleShot(500,inspect)
u.Print.check_dialog(p,[finish,floating])
C.QTimer.singleShot(500,inspect)
try:
    F.choose_step(p,F.chain(finish)[1])
except InterruptedError:
    pass
assert not errors,errors
print("print and history PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(400)
