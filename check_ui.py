"""Render only PrintCAD test windows with a disposable FreeCAD profile."""
import os,time,sys
import FreeCAD as App,FreeCADGui as Gui
Gui.showMainWindow()
w=Gui.getMainWindow()
w.setWindowOpacity(0)
w.showNormal()
w.resize(1440,900)
Gui.activateWorkbench("PrintCADWorkbench")
import printcad_ui as ui
d=App.newDocument()
p=ui.panel
def pump():
    for _ in range(9):
        Gui.updateGui()
        time.sleep(.05)
def shot(name):
    pump()
    print(name,w.size(),p.size(),p.minimumSizeHint(),p.minimumWidth(),p.guide.isVisible(),flush=True)
    if name=="start": print([(x.objectName(),x.windowTitle()) for x in w.findChildren(ui.Q.QDockWidget) if x.isVisible()],flush=True)
    assert w.grab().save("qa/"+name+".png")
os.makedirs("qa",exist_ok=True)
pump()
shot("start")
assert p.width()<=352 and p.height()>650 and p.guide.isVisible()
assert p.grab().save("qa/tools.png")
p.search.setText("コピー")
assert not p.buttons["複製"].isHidden()
p.search.clear()
a,b=ui.T.case_pair(d,80,55,25,2,.25)
d.recompute()
view=Gui.activeDocument().activeView()
view.viewAxonometric()
view.fitAll()
Gui.Selection.addSelection(a,"Face1")
shot("face")
p.switch("加工")
p.guide.propose('{"steps":[["四角柱",80,50,5],["四隅角丸",3],["四隅穴",3.4,8,8]]}')
shot("plan")
assert p.guide.grab().save("qa/guide.png")
p.guide.reset()
w.resize(1120,700)
shot("small")
assert not p.guide.isVisible() and p.height()>510 and p.width()<360
p.toggle.click()
pump()
assert p.guide.isVisible()
p.toggle.click()
Gui.Selection.clearSelection()
p.search.setText("穴")
shot("query")
assert p.selectionHelp.isVisible()
assert "水平" in p.selectionHelp.text()
def snap():
    dlg=ui.Q.QApplication.activeModalWidget()
    if not dlg:
        ui.C.QTimer.singleShot(200,snap)
        return
    dlg.grab().save("qa/input.png")
    controls=dlg.findChildren(ui.Q.QDoubleSpinBox)
    ok=dlg.findChild(ui.Q.QDialogButtonBox).button(ui.Q.QDialogButtonBox.Ok)
    controls[3].setValue(50)
    invalid=not ok.isEnabled()
    controls[3].setValue(2)
    snap.valid=invalid and ok.isEnabled()
    dlg.reject()
ui.C.QTimer.singleShot(300,snap)
p.run("ケースと蓋")
assert snap.valid
print("UI PASS",flush=True)
view.saveImage(os.path.abspath("qa/model.png"),640,480,"Current")
os._exit(0)


