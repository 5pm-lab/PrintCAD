from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_drawer_ui as UI
p.switch("収納")
pump()
folder=Path("qa")/("drawer"+"".join(A.Version()[:2]))
folder.mkdir(exist_ok=True,parents=True)
assert p.buttons["引き出し配置"].isVisible()
def accept():
    dlg=Q.QApplication.activeModalWidget()
    print(type(dlg))
    try:
        assert isinstance(dlg,UI.Drawer)
        b=dlg.board
        def pt(x,y):
            return b.frame_rect(dlg.plan.x+x*42,dlg.plan.y+y*42,42,42).center().toPoint()
        def drag(x,y,a,c):
            QTest.mousePress(b,C.Qt.LeftButton,C.Qt.NoModifier,pt(x,y))
            QTest.mouseRelease(b,C.Qt.LeftButton,C.Qt.NoModifier,pt(a,c))
        assert dlg.plan.plates==6
        for x,y,a,c,name in [(0,0,3,2,"文房具"),(4,0,7,2,"工具"),(0,3,1,6,"ペン"),(2,4,5,6,"充電器"),(6,3,7,6,"小物")]:
            drag(x,y,a,c)
            dlg.name.setText(name)
            dlg.edit()
        assert len(dlg.items)==5
        drag(2,4,2,3)
        assert dlg.items[3].y==3
        drag(2,3,1,3)
        assert dlg.items[3].x==2
        dlg.fields["cols"].setValue(2)
        dlg.fields["h"].setValue(65)
        assert not dlg.ok.isEnabled()
        dlg.fields["h"].setValue(80)
        dlg.fields["units"].setValue(7)
        dlg.fields["mode"].setCurrentIndex(3)
        dlg.fields["ax"].setCurrentIndex(0)
        dlg.fields["ay"].setCurrentIndex(0)
        assert dlg.ok.isEnabled(),dlg.message.text()
        dlg.grab().save(str(folder/"layout.png"))
        dlg.tabs.setCurrentIndex(1)
        wait_ms(150)
        dlg.grab().save(str(folder/"preview.png"))
        print(dlg.listing.toPlainText(),flush=True)
        dlg.ok.click()
    except:
        traceback.print_exc()
        if dlg: dlg.reject()
C.QTimer.singleShot(600,accept)
def report():
    box=Q.QApplication.activeModalWidget()
    if isinstance(box,Q.QMessageBox):
        print("Unexpected dialog",box.text(),flush=True)
        box.reject()
watch=C.QTimer()
watch.timeout.connect(report)
watch.start(500)
p.buttons["引き出し配置"].click()
print("return from run",flush=True)
pump()
print(len(d.Objects))
assert len(d.Objects)==16
assert all(o.Shape.isValid() for o in d.Objects)
assert not G.Selection.getSelection()
print("DRAWER UI PASS",flush=True)
A.closeDocument(d.Name)
w.close()
wait_ms(300)
