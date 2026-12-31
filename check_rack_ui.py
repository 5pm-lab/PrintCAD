from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_rack_ui as UI
p.switch("収納")
pump()
assert all(p.buttons[k].isEnabled() and p.buttons[k].isVisible() for k in UI.R.TOOLS)
folder=Path("qa")/("rack"+"".join(A.Version()[:2]))
folder.mkdir(exist_ok=True,parents=True)
p.grab().save(str(folder/"panel.png"))
for i,k in enumerate(UI.R.TOOLS):
    def accept():
        dialog=Q.QApplication.activeModalWidget()
        print(k,type(dialog),flush=True)
        if not isinstance(dialog,UI.Rack):
            if dialog: dialog.reject()
            return
        try:
            if i==0:
                dialog.fields["auto"].click()
                dialog.render()
            if i==2:
                dialog.fields["kind"].setCurrentIndex(3)
                dialog.fields["rib"].click()
                dialog.render()
            if i==3:
                cv=dialog.preview
                QTest.mousePress(cv,C.Qt.LeftButton,C.Qt.NoModifier,C.QPoint(120,100))
                cv.grab()
                QTest.mouseRelease(cv,C.Qt.LeftButton,C.Qt.NoModifier,C.QPoint(120,100))
            print(dialog.info.text(),flush=True)
            dialog.grab().save(str(folder/f"{i}.png"))
            assert dialog.ok.isEnabled()
            dialog.ok.click()
        except:
            traceback.print_exc()
            dialog.reject()
    C.QTimer.singleShot(350,accept)
    p.buttons[k].click()
    pump()
    assert len(d.Objects)==i+1 and len(d.Objects[-1].Shape.Solids)==1
print("RACK UI PASS",flush=True)
A.closeDocument(d.Name)
w.close()
wait_ms(300)
