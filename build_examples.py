"""Generate native, editable PrintCAD exercises in a disposable FreeCAD profile."""
import FreeCAD as A, FreeCADGui as G
from pathlib import Path
import math,os,traceback,sys
assert "PrintCAD-" in A.getUserAppDataDir()
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
G.activateWorkbench("PrintCADWorkbench")
import printcad_paint_model as M
import Mesh
root=Path("qa/examples")
root.mkdir(parents=True,exist_ok=True)
box=M.rect
def disc(r,c=0j):
    return M.circle(c,c+r)
def layer(name,shape,h,z=0,cut=False):
    return M.Layer(name,h,z,cut,shape)
def exercise(name,layers,expected=1):
    doc=A.newDocument("Exercise")
    doc.License="MIT License"
    doc.LicenseURL="https://opensource.org/license/mit/"
    doc.CreatedBy="5PM Lab"
    doc.LastModifiedBy="5PM Lab"
    proj=M.Project([])
    proj.layers=layers
    result=M.build(None,layers)
    assert result.isValid() and len(result.Solids)==expected,(name,len(result.Solids))
    obj=proj.save(doc,result)
    obj.Label=name
    G.activeDocument().activeView().viewAxonometric()
    G.activeDocument().activeView().fitAll()
    filename=str((root/(name+".FCStd")).resolve())
    doc.saveAs(filename)
    A.closeDocument(doc.Name)
    doc=A.openDocument(filename)
    obj=doc.PaintSketch
    assert obj.Shape.isValid()
    import json
    proj=M.Project([])
    proj.read_data(json.loads(obj.PaintData))
    assert abs(M.build(None,proj.layers).Volume-result.Volume)<.001
    A.closeDocument(doc.Name)
    print(name,round(result.Volume,2),flush=True)
try:
    clip=disc(7).cut(disc(4.5)).cut(box(-3+2j,3+9j))
    exercise("01-CableClip",[layer("コード用 C 字リング",clip,8)])
    exercise("02-Nameplate",[layer("名札の台紙",box(-30-10j,30+10j),2),layer("ストラップ穴",disc(2,-25),2,2,True)])
    hexagon=M.polygon([6*complex(math.cos(i*math.pi/3),math.sin(i*math.pi/3)) for i in range(6)])
    exercise("03-HexSpacer",[layer("六角柱",hexagon,8),layer("通し穴",disc(1.7),8,8,True)])
    base=box(-40-25j,40+25j)
    walls=base.cut(box(-38-23j,38+23j))
    exercise("04-Tray",[layer("底",base,2),layer("外壁",walls,12,2),layer("仕切り",box(-1-23j,1+23j),12,2)])
    seats=M.merge([disc(3.1,-34),disc(3.1,34)])
    exercise("05-MagnetCase",[layer("底板",base,2),layer("厚い側壁",base.cut(box(-28-22j,28+22j)),16,2),
        layer("磁石の座",seats,2.1,18,True),layer("ふた",M.moved(base,60j),4),layer("ふたの座",M.moved(seats,60j),2.1,4,True)],2)
    holes=M.merge([disc(2,x) for x in (-30,-10,10,30)])
    exercise("06-DrillGuide",[layer("定規",box(-40-10j,40+10j),5),layer("ガイド",M.merge([disc(4,x) for x in (-30,-10,10,30)]),4,5),layer("穴",holes,9,9,True)])
    rails=walls.cut(box(-38-26j,38-22j))
    exercise("07-SlideLid",[layer("底板",base,2),layer("側壁",walls,12,2),layer("レール",rails,2.6,14),
        layer("押さえ",base.cut(box(-36-26j,36+23j)),2,16),layer("引きふた",box(-37.7+35j,37.7+82j),2)],2)
    exercise("08-Adapter",[M.Layer("段付き筒の断面",shape=M.polygon([8,11,11+10j,14+10j,14+22j,11+22j,11+13j,8+13j]),revolve=True)])
except BaseException:
    traceback.print_exc()
    os._exit(1)
os._exit(0)
