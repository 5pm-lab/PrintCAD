from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_paint as P
import Part
import printcad_paint_model as M
from dataclasses import replace
V=A.Vector
def ring(r,h):
    return M.circle(0j,complex(r,0)).cut(M.circle(0j,complex(h,0)))
def solid(bottom,top,opt):
    return M.build(None,[M.Layer("a",shape=bottom,z=0,loft=opt),
                         M.Layer("b",shape=top,z=30,loft=opt)])
opt=M.Loft(1,smooth=False)
shape=solid(ring(20,4),ring(14,2),opt)
assert abs(shape.Volume-10*math.pi*(400+280+196-16-8-4))<.01
assert not shape.isInside(V(0,0,15),1e-6,True)
rect=M.rect(-20-20j,20+20j)
disk=M.circle(0j,14+0j)
assert solid(rect,disk,opt).isValid()
assert solid(rect,disk,replace(opt,smooth=True)).isValid()
profile=M.Layer("turn",shape=M.rect(0j,10+20j),revolve=True)
assert abs(M.build(None,[profile]).Volume-2000*math.pi)<.01
for a,b,opts in [(ring(20,3),disk,opt),(rect,rect,replace(opt,hollow=True,wall=22))]:
    try:
        solid(a,b,opts)
    except ValueError:
        continue
    raise AssertionError("Invalid loft accepted")
for top in (False,True):
    for bottom in (False,True):
        shape=solid(rect,rect,replace(opt,hollow=True,top_open=top,bottom_open=bottom,floor=3))
        depth=30-(0 if bottom else 3)-(0 if top else 2)
        assert abs(shape.Volume-(48000-36*36*depth))<.01,shape.Volume
print("tapered bore, openings, thickness PASS")
project=M.Project([])
ed=P.Editor(p,project)
ed.show()
wait_ms(250)
ed.paint(rect)
ed.heightbox.setValue(30)
ed.loft_button.click()
assert ed.index==1 and ed.current().loft
ed.loft.cut.click()
assert ed.current().z==0 and project.layers[0].z==-30
block=Part.makeBox(50,50,40,V(-25,-25,-40))
assert abs(M.build(block,project.layers).Volume-52000)<.01
ed.loft.cut.click()
assert ed.current().z==30
def scale():
    dlg=Q.QApplication.activeModalWidget()
    dlg.findChild(Q.QDoubleSpinBox).setValue(70)
    dlg.accept()
C.QTimer.singleShot(150,scale)
ed.loft.change.click()
assert abs(ed.current().shape.Area-784)<.01
ed.loft.insert.click()
assert ed.index==1 and ed.current().z==15
ed.paint(M.rect(-21-21j,21+21j))
ed.render()
assert ed.result and ed.result.isValid(),ed.status.text()
smooth=ed.result.Volume
ed.loft.stylebox.setCurrentIndex(0)
ed.render()
assert ed.result and abs(smooth-ed.result.Volume)>1
ed.loft.stylebox.setCurrentIndex(1)
ed.loft.hollow.click()
ed.render()
assert ed.result and ed.result.Volume<smooth and ed.ok.isEnabled(),ed.status.text()
ed.loft.view.setCurrentIndex(1)
assert ed.preview.mode==1
ed.loft.view.setCurrentIndex(2)
assert ed.preview.mode==2 and ed.preview.tris
ed.canvas.fit()
wait_ms(200)
ed.grab().save(str(folder/"loft.png"))
print("UI",ed.size(),ed.preview.size())
data=project.data()
copy=M.Project([])
copy.read_data(data)
assert copy.layers[1].loft==project.layers[1].loft
assert abs(M.build(None,copy.layers).Volume-ed.result.Volume)<.01
obj=project.save(d,ed.result)
name=obj.Name
file=str(Path(os.environ["FREECAD_USER_HOME"])/"Loft.FCStd")
d.saveAs(file)
A.closeDocument(d.Name)
d=A.openDocument(file)
obj=d.getObject(name)
G.Selection.clearSelection()
G.Selection.addSelection(obj)
restored=M.Project(G.Selection.getSelectionEx(),True)
assert restored.layers[1].loft.wall==2 and restored.layers[1].z==15
assert abs(M.build(None,restored.layers).Volume-obj.Shape.Volume)<.01
ed.drop_layer()
assert len(project.layers)==2
ed.restore(False)
assert len(project.layers)==3
ed.reject()
print("preview, layer editing, reload PASS")
A.closeDocument(d.Name)
w.close()
