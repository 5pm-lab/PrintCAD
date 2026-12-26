import sys,os,tempfile
if "--installed" not in sys.argv: sys.path.insert(0,os.path.abspath("PrintCAD"))
import FreeCAD as App, FreeCADGui as Gui
print(App.Version()[:3], App.getUserAppDataDir(),flush=True)
import faulthandler
faulthandler.dump_traceback_later(150,exit=True)
Gui.showMainWindow()
print("GUI ready",flush=True)
Gui.getMainWindow().setWindowOpacity(0)
Gui.getMainWindow().showNormal()
Gui.getMainWindow().resize(1440,900)
if "--installed" not in sys.argv:
    sys.path.insert(0,os.path.abspath("PrintCAD"))
import printcad_ui as ui
import Mesh
Q = ui.Q
def error(*args):
    raise AssertionError(args[-1])
Q.QMessageBox.warning = error
d = App.newDocument()
Gui.updateGui()
previous = Gui.activeWorkbench().name()
if "--installed" not in sys.argv:
    if "PrintCADWorkbench" in Gui.listWorkbenches():
        Gui.removeWorkbench("PrintCADWorkbench")
    exec(open("PrintCAD/InitGui.py",encoding="utf8").read())
if "PrintCADWorkbench" not in Gui.listWorkbenches():
    assert "--installed" not in sys.argv
    exec(open("PrintCAD/InitGui.py",encoding="utf8").read())
Gui.activateWorkbench("PrintCADWorkbench")
Gui.updateGui()
p = ui.panel
print(ui.__file__,flush=True)
assert p is not None and hasattr(p,"handles")
print("python",App.getHomePath(),flush=True)
def run(k,*values):
    p.refresh()
    assert p.buttons[k].isEnabled(),k
    p.ask = lambda *args:list(values)
    if k in ("角丸","面取り"):
        def confirm_edge():
            dlg=Q.QApplication.activeModalWidget()
            dlg.findChild(Q.QDoubleSpinBox).setValue(values[0])
            ok=dlg.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok)
            if ok.isEnabled():
                ok.click()
            else:
                dlg.reject()
        ui.C.QTimer.singleShot(150,confirm_edge)
    p.run(k)
    if k in ("角丸","面取り"):
        result=Gui.Selection.getSelection()[0]
        assert result.isValid() and result.Edges[0][1]==values[0],k
    print(k,flush=True)
    return Gui.Selection.getSelection()[0]
def select(o,sub=""):
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(o,sub)
a=run("四角柱",40,30,10)
if "--bed" in sys.argv:
    del p.ask
    for term,widget in (("ベッド",p.bed_button),("使い方",p.help_button),("初級",p.level)):
        p.search.setText(term)
        assert not widget.isHidden() and p.empty.isHidden(),term
    p.search.clear()
    assert p.help_button.isHidden()
    p.switch("便利")
    assert not p.help_button.isHidden() and not p.bed_button.isHidden()
    ui.C.QTimer.singleShot(150,lambda:Q.QApplication.activeModalWidget().reject())
    p.help_button.click()
    assert len(d.Objects)==1
    def set_dimensions():
        dlg=Q.QApplication.activeModalWidget()
        x,y=dlg.findChildren(Q.QDoubleSpinBox)
        x.setValue(250.5)
        y.setValue(120)
        dlg.accept()
    ui.C.QTimer.singleShot(100,set_dimensions)
    p.bed_button.click()
    assert ui.M.bed_size()==(250.5,120)
    assert a.Shape.BoundBox.Center.x==90
    b=run("四角柱",250.5,120,300)
    assert ui.M.inside(b.Shape)
    assert b.Shape.BoundBox.Center.y==60
    assert not ui.M.inside(ui.T.Part.makeBox(100,121,1))
    assert "Bambu Studio" not in p.buttons
    with tempfile.TemporaryDirectory() as t:
        path=os.path.join(t,"sample.stl")
        ui.M.export([b],path)
        assert Mesh.Mesh(path).isSolid()
    print("bed + STL PASS",flush=True)
    os._exit(0)
select(a,"Face1")
run("面を伸縮",5)
assert a.Length.Value==45
select(a,"Face6")
b=run("貫通穴",5,0,0)
assert 13000<b.Shape.Volume<13500
select(b,"Edge1")
c=run("角丸",1)
run("移動",2,2,2)
run("回転",0,0,90)
run("ベッドに置く")
assert ui.M.inside(c.Shape)
with tempfile.TemporaryDirectory() as t:
    path=os.path.join(t,"sample.stl")
    ui.M.export([c],path)
    assert Mesh.Mesh(path).isSolid()
e=run("円柱",10,20)
f=run("複製",5,0,0)
Gui.Selection.addSelection(e)
g=run("合体")
assert g.Shape.Volume>e.Shape.Volume
a=run("四角柱",45,35,12)
select(a,"Edge1")
run("面取り",1)
a=run("四角柱",45,35,12)
h=run("空洞化",2)
assert abs(h.Shape.Volume-(45*35*12-41*31*10))<0.01
a=run("四角柱",45,35,12)
select(a,"Face6")
m=run("磁石穴",6,2,0,0)
assert 56<a.Shape.Volume-m.Shape.Volume<57
a=run("四角柱",45,35,12)
select(a,"Face6")
p.choose=lambda *args:2
run("ネジ通し穴",3.4,0,0)
a=run("四角柱",45,35,12)
select(a,"Face6")
Q.QInputDialog.getText=lambda *args:("日A",True)
t=run("文字入れ",5,1,0,0)
assert t.Shape.Volume>a.Shape.Volume
a=run("ケースと蓋",80,55,25,2,0.25)
assert len(p.selection())==2 and "4.000" in ui.T.measure(p.selection())
run("位置合わせ")
a=run("円柱",8,10)
run("等間隔複製",3,12,0,0)
assert len(p.selection())==3
select(a)
run("円形複製",4,20)
assert len(p.selection())==4
select(a)
p.refresh()
mdi=Gui.getMainWindow().findChild(Q.QMdiArea)
mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
Gui.updateGui()
p.refresh()
assert "直径" in p.handles[0].text()
class Drag:
    def button(self): return ui.C.Qt.LeftButton
    def globalPos(self): return ui.C.QPoint(self.x,self.y)
    def modifiers(self): return ui.C.Qt.NoModifier
event=Drag()
event.x,event.y=20,0
handle=p.handles[0]
handle.mousePressEvent(event)
p.editor.snap.setChecked(True)
p.gridBox.setCurrentIndex(p.gridBox.findData(2))
event.x+=round(handle.direction[0])
event.y+=round(handle.direction[1])
handle.mouseMoveEvent(event)
handle.mouseReleaseEvent(event)
assert a.Radius.Value==5,a.Radius.Value
from unittest.mock import patch
with tempfile.TemporaryDirectory() as tmp:
    path=os.path.join(tmp,"test.stl")
    ui.M.export([a],path)
    assert Mesh.Mesh(path).isSolid()
    with patch.object(p,"ask",return_value=[250.5,120]):
        p.configure_bed()
    assert ui.M.bed_center()==ui.V(125.25,60,0)
    assert ui.M.inside(ui.T.Part.makeBox(250.5,120,300))
    assert not ui.M.inside(ui.T.Part.makeBox(100,121,1))
    with patch.object(p,"ask",return_value=[180,180]):
        p.configure_bed()
print("drag and export PASS",flush=True)
p.search.setText("磁石")
assert not p.buttons["磁石穴"].isHidden()
p.search.clear()
del p.ask
def confirm():
    dlg=Q.QApplication.activeModalWidget()
    if not dlg or not dlg.findChildren(Q.QDoubleSpinBox):
        ui.C.QTimer.singleShot(100,confirm)
        return
    dlg.findChildren(Q.QDoubleSpinBox)[0].setValue(32)
    dlg.accept()
ui.C.QTimer.singleShot(300,confirm)
p.run("球")
assert Gui.Selection.getSelection()[0].Radius.Value==16
print("preview PASS",flush=True)
case=run("ケースと蓋",80,55,25,2,0.25)
select(case)
p.refresh()
assert not hasattr(p,"guide") and "次の加工" not in p.buttons
p.standard()
Gui.updateGui()
assert Gui.Selection.getSelection()[0].TypeId=="App::VarSet"
assert Gui.activeWorkbench().name()=="PartWorkbench"
print("standard PASS",flush=True)
if "--save" in sys.argv:
    d.saveAs(os.path.abspath(sys.argv[sys.argv.index("--save")+1]))
Gui.activateWorkbench(previous)
Gui.updateGui()
assert ui.panel is None
App.closeDocument(d.Name)
print("PASS",flush=True)
os._exit(0)




