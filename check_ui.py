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
    print(name,w.size(),p.size(),p.minimumSizeHint(),p.minimumWidth(),flush=True)
    if name=="start": print([(x.objectName(),x.windowTitle()) for x in w.findChildren(ui.Q.QDockWidget) if x.isVisible()],flush=True)
    assert w.grab().save("qa/"+name+".png")
os.makedirs("qa",exist_ok=True)
pump()
mdi=w.findChild(ui.Q.QMdiArea)
mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
shot("start")
def check_center():
    view=Gui.activeDocument().activeView()
    cam=view.getCameraNode()
    target=App.Vector(*cam.position.getValue().getValue())+view.getViewDirection()*cam.focalDistance.getValue()
    print("target",target,flush=True)
    assert (target-ui.M.bed_center()).Length<.001
check_center()
sections={h.text():(h,body) for h,body,_ in p.sections}
assert sections["基本の形"][1].layout().itemAtPosition(0,0).widget()==p.buttons["ペイントスケッチ"]
head,body=sections["画像から作る"]
assert not head.isChecked() and body.isHidden()
p.search.setText("写真の浮き彫り")
assert not body.isHidden()
p.search.clear()
assert body.isHidden()
head.click()
assert not body.isHidden()
head.click()
camera=Gui.activeDocument().activeView().getCameraNode()
camera.position.setValue(20,10,300)
pump()
assert camera.position.getValue()[0]==20
p.frame_empty_bed(Gui.activeDocument().activeView(),True)
check_center()
pump()
assert p.width()<=352 and p.height()>650
assert p.grab().save("qa/tools.png")
p.search.setText("コピー")
assert not p.buttons["複製"].isHidden()
p.search.clear()
a,b=ui.T.case_pair(d,80,55,25,2,.25)
d.recompute()
view=Gui.activeDocument().activeView()
view.viewAxonometric()
view.fitAll()
assert p.gridBox.isVisible()
def grid_height():
    view.fitAll()
    return view.getCamera()
p.check.setChecked(False)
assert p.root is None
original=grid_height()
for mm in ui.GRID_STEPS:
    p.gridBox.setCurrentIndex(p.gridBox.findData(mm))
    assert p.root and p.check.isChecked() and p.gridStep==mm
    assert grid_height()==original, (mm,original,view.getCamera())
p.gridBox.setCurrentIndex(p.gridBox.findData(10))
p.highlight.setChecked(False)
assert ui.prefs.GetBool("GridHighlight",True)==False
p.highlight.setChecked(True)
assert ui.prefs.GetInt("GridStep")==10
print("grid spacing, visibility, highlight and fit PASS",flush=True)
from unittest.mock import patch
import tempfile
large=d.addObject("Part::Box","LargeGridTest")
large.Length=310
large.Placement=App.Placement(App.Vector(-75,220,0),App.Rotation())
d.recompute()
Gui.Selection.addSelection(large)
p.refresh()
assert "範囲外" not in p.selectionTitle.toolTip()
with tempfile.TemporaryDirectory() as folder:
    dest=os.path.join(folder,"large.stl")
    with patch.object(ui.Q.QFileDialog,"getSaveFileName",return_value=(dest,"")), \
            patch.object(ui.Q.QMessageBox,"question") as warning:
        p.run("STL出力")
        assert not warning.called and os.path.getsize(dest)>80
Gui.Selection.clearSelection()
d.removeObject(large.Name)
d.recompute()
p.refresh()
view.fitAll()
print("oversize STL outside reference area PASS",flush=True)
Gui.Selection.addSelection(a,"Face1")
shot("face")
p.switch("加工")
w.resize(1120,700)
shot("small")
assert p.height()>510 and p.width()<360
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
    controls=[b for b in dlg.findChildren(ui.Q.QDoubleSpinBox) if b.isVisible()]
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
