"""Generate a small print test from the installed RC, independently of the user's files."""
from pathlib import Path
import os,sys,zipfile
import FreeCAD as App
import Mesh,MeshPart
assert "PrintCAD-092-dist-" in App.getUserAppDataDir()
root=Path(App.getUserAppDataDir())/"Mod"/"PrintCAD"
sys.path.insert(0,str(root))
import printcad_rack as rack
base=Path.cwd()
plate=rack.grid(1,1,True,False,False)
case=rack.container(41.5,41.5,14,2,4.75,1,1,True,False,False).fuse(
    rack.grid(1,1,False,False,False)).removeSplitter()
placed=case.copy()
placed.translate(App.Vector(0,0,1.2))
assert placed.common(plate).Volume<1e-6
placed.translate(App.Vector(0,0,12.8))
assert placed.common(case).Volume<1e-6
with zipfile.ZipFile(base/"PrintCAD-RC28-fit-check.zip","w",zipfile.ZIP_DEFLATED) as z:
    z.write(root/"LICENSE","LICENSE")
    z.write(root/"THIRD_PARTY_NOTICES.md","THIRD_PARTY_NOTICES.md")
    z.write(base/"FIT_CHECK.md","FIT_CHECK.md")
    for name,s in (("plate-1x1",plate),("bin-1x1-2U",case)):
        assert len(s.Solids)==1 and s.isValid()
        mesh=MeshPart.meshFromShape(Shape=s,LinearDeflection=.03,AngularDeflection=.15,Relative=False)
        path=root.parent.parent/(name+".stl")
        mesh.write(str(path))
        read=Mesh.Mesh(str(path))
        assert read.isSolid()
        print(name,read.BoundBox,read.CountFacets)
        z.write(path,path.name)
