import os,sys,tempfile,faulthandler
from pathlib import Path
faulthandler.dump_traceback_later(220,exit=True)
import FreeCAD as A,FreeCADGui as G,Part
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as U
from PIL import Image,ImageDraw
p=U.panel
q=U.Q
g=p.guide
d=A.newDocument()
G.updateGui()
def fail(*a): raise AssertionError(a[-1])
q.QMessageBox.warning=fail
q.QMessageBox.information=lambda *a:None
p.choose=lambda *a:1
p.ask=lambda k,f:[v for _,v,_ in f]
def run(k):
    p.refresh()
    assert p.buttons[k].isEnabled(),k
    p.run(k)
    p.refresh()
    return p.selection()[0].Object
def select(o,key=""):
    G.Selection.clearSelection()
    G.Selection.addSelection(o,key)
for key in U.Templates.TEMPLATES:
    obj=run(key)
    assert len(obj.Shape.Solids)==1 and obj.Shape.Volume>0
    print(key,"PASS",flush=True)
assert p.measurements.node.getNumChildren()>=10
assert U.Review.history(d)[0]=="電池トレー"
G.Selection.clearSelection()
U.Review.restore(d,2)
assert U.Review.history(d)[0]=="パイプ固定具"
print("history PASS")
a=run("四角柱")
b=run("四角柱")
select(a,"Vertex1")
G.Selection.addSelection(b,"Vertex2")
U.ViewTools.snap(p.selection(),0)
d.recompute()
assert (a.Shape.Vertexes[0].Point-b.Shape.Vertexes[1].Point).Length<1e-5
select(a,"Face6")
G.Selection.addSelection(b,"Face2")
run("面を合わせる")
assert (a.Shape.Faces[5].CenterOfMass-b.Shape.Faces[1].CenterOfMass).Length<1e-5
assert a.Shape.common(b.Shape).Volume<.001
print("snap PASS")
plate=U.Print.block(d,(0,0,0),(300,36,10),"test")
d.recompute()
select(plate)
run("自動分割")
parts=[s.Object for s in p.selection()]
assert len(parts)==4
assert all(o.Shape.BoundBox.XLength<=175 for o in parts)
assert parts[0].Shape.common(parts[2].Shape).Volume<.001
for style in (0,2,3):
    obj=U.Print.block(d,(0,0,0),(36,300,14),"test")
    d.recompute()
    chunks,pins=U.Print.split(obj,175,style)
    assert len(chunks)==2 and len(pins)==(2 if style==2 else 0)
t=U.Print.block(d,(0,0,0),(30,20,.6),"thin")
d.recompute()
select(t)
run("肉厚チェック")
assert len(p.selection()[0].SubElementNames)==2
assert not U.Print.inspect_walls(Part.makeBox(10,20,4),1)[1]
print("print PASS")
with tempfile.TemporaryDirectory() as temp:
    path=os.path.join(temp,"test.png")
    im=Image.new("L",(100,80),255)
    dr=ImageDraw.Draw(im)
    dr.rectangle((10,10,89,69),fill=0)
    dr.rectangle((30,20,69,59),fill=255)
    im.save(path)
    loops=U.ImageTools.trace(path,80)
    assert len(loops)==2
    obj=U.ImageTools.extrude(d,loops,3)
    assert abs(obj.Shape.Volume-9600)<.01
    assert obj.Base.GeometryCount==8
    from unittest.mock import patch
    def confirm_image():
        dlg=q.QApplication.activeModalWidget()
        if dlg is None:
            U.C.QTimer.singleShot(100,confirm_image)
            return
        dlg.accept()
    with patch.object(q.QFileDialog,"getOpenFileName",return_value=(path,"")):
        U.C.QTimer.singleShot(100,confirm_image)
        built=run("輪郭を立体化")
        assert abs(built.Shape.BoundBox.XLength-70)<0.01
    with patch.object(q.QFileDialog,"getExistingDirectory",return_value=temp):
        G.Selection.clearSelection()
        for part in parts:
            G.Selection.addSelection(part)
        run("分割STL出力")
        import Mesh
        files=list(Path(temp).rglob("*.stl"))
        assert len(files)==4 and all(Mesh.Mesh(str(f)).isSolid() for f in files)
    im.resize((12,10)).save(path)
    photo=U.ImageTools.relief(d,path,50,1,2)
    assert photo.Shape.isValid() and abs(photo.Shape.BoundBox.XLength-50)<.001
    print("image PASS",flush=True)
    d.saveCopy(os.path.join(temp,"test.FCStd"))
    assert os.path.isfile(os.path.join(temp,"test.FCStd"))
case=run("ケースと蓋")
select(case)
p.refresh()
assert "設計肉厚" in U.Review.analyze(case)
g.share.setChecked(True)
assert "設計肉厚" in g.question()
g.failure("四角柱","不正")
g.repair.click()
assert "不正" in g.input.toPlainText()
g.suggest()
assert g.mode.currentIndex()==0
def choose():
    dlg=q.QApplication.activeModalWidget()
    dlg.findChild(q.QLineEdit).setText("台座")
    dlg.accept()
U.C.QTimer.singleShot(200,choose)
U.Review.library(g)
assert "台座" in g.input.toPlainText()
print("review PASS",flush=True)
d.saveAs(os.path.join(A.getUserAppDataDir(),"Verified09.FCStd"))
G.activateWorkbench("PartWorkbench")
print("PASS",flush=True)
os._exit(0)
