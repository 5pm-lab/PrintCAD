import FreeCAD as App,FreeCADGui as Gui,os,traceback
Gui.showMainWindow()
Gui.getMainWindow().setWindowOpacity(0)
Gui.activateWorkbench("PrintCADWorkbench")
import printcad_ui as ui
from printcad_storage_ui import Storage
from printcad_storage import plans,build
d=App.newDocument()
obj=d.addObject("Part::Box","StorageInput")
obj.Length,obj.Width,obj.Height=40,25,15
d.recompute()
Gui.Selection.addSelection(obj)
from unittest.mock import patch
import Mesh
path=os.path.join(App.getUserAppDataDir(),"item.stl")
Mesh.export([obj],path)
def test():
    box=ui.Q.QApplication.activeModalWidget()
    try:
        assert isinstance(box,Storage),box
        box.source.setCurrentIndex(1)
        assert box.dims==(80,55,25,2,box.gap.value())
        box.source.setCurrentIndex(2)
        box.x.setValue(5)
        box.read_size(False)
        assert box.x.value()==40
        box.x.setValue(6)
        with patch.object(ui.Q.QFileDialog,"getOpenFileName",return_value=(path,"")):
            box.read_size(True)
        assert box.x.value()==40
        box.timer.stop()
        box.render()
        print(box.info.text(),flush=True)
        assert box.ok.isEnabled()
        box.grab().save("qa/storage.png")
        box.accept()
    except Exception:
        traceback.print_exc()
        os._exit(2)
ui.C.QTimer.singleShot(300,test)
ui.C.QTimer.singleShot(20000,lambda:os._exit(3))
ui.panel.run("ケースと蓋")
assert len(d.Objects)==3
for mode in range(-1,4):
    for k in range(3):
        b=[25,40,40*3**.5/2][k]
        p=plans((40,b,15),6,2,.5,1,2,not k,1,mode,(180,180))[0]
        body,lid,items=build(p,2,.25,.5,2,mode,k,.5,mode<0)
        assert len(items.Solids)==6
        assert items.common(body).Volume<1e-6 and items.common(lid).Volume<1e-6
        assert body.common(lid).Volume<1e-6
p=plans((40,25,15),20,2,.5,1,2,True,1,-1,(100,80))[0]
assert p.boxes>1 and p.fits and p.boxes*p.count>=20
print("storage PASS",flush=True)
os._exit(0)
