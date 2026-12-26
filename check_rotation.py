"""Check the grid at fixed camera angles, in a disposable FreeCAD profile."""
import os,time,sys
from pathlib import Path
import FreeCAD as App, FreeCADGui as Gui
assert "PrintCAD-" in App.getUserAppDataDir()
Gui.showMainWindow()
main=Gui.getMainWindow()
main.setWindowOpacity(0)
main.showNormal()
main.resize(1300,840)
Gui.activateWorkbench("PrintCADWorkbench")
import printcad_ui as ui
panel=ui.panel
doc=App.newDocument()
v=Gui.activeDocument().activeView()
def pump():
    for i in range(6):
        Gui.updateGui()
        time.sleep(.04)
pump()
area=main.findChild(ui.Q.QMdiArea)
area.setActiveSubWindow(next(s for s in area.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
a=ui.M.make(doc,"Part::Box",[60,40,25])
doc.recompute()
v.viewAxonometric()
v.fitAll()
pump()
out=Path("qa")/(sys.argv[1] if len(sys.argv)>1 else "rotation")
out.mkdir(parents=True,exist_ok=True)
def capture(name):
    v.saveImage(str((out/(name+".png")).resolve()),480,360,"Current")
from printcad_design import G
def corners(name):
    im=G.QImage(str(out/(name+".png")))
    assert not im.isNull()
    return sum(im.pixelColor(x,y).blue()-im.pixelColor(x,y).red()>8
               for y in range(44) for x in range(480))

for tilt in (0,45,80,85,89,90,95,115,180):
    v.setCameraOrientation(App.Rotation(App.Vector(0,0,1),35).multiply(App.Rotation(App.Vector(1,0,0),tilt)))
    v.fitAll()
    pump()
    capture(str(tilt))
    info=v.getObjectInfo(tuple(int(i/2) for i in v.getSize()))
    assert info and info["Object"]==a.Name,info
assert corners("45")>50 and corners("115")>50
assert corners("90")==0
for mode in ("Perspective","Orthographic"):
    v.setCameraType(mode)
    panel.refresh()
    v.viewAxonometric()
    v.fitAll()
    pump()
    capture(mode)
    assert panel.node.getChild(0).getTypeId()==v.getCameraNode().getTypeId()
    assert panel.node.getChild(0).orientation.getValue()==v.getCameraNode().orientation.getValue()
    print(mode,"PASS")
print("grid rotations and picking PASS",flush=True)
Gui.activateWorkbench('PartWorkbench')
pump()
for name in list(App.listDocuments()):
    App.closeDocument(name)
pump()
main.close()
