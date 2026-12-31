import sys,os
import FreeCAD as A, Part, MeshPart, Mesh
sys.path.insert(0,os.path.abspath("PrintCAD"))
import printcad_remake as R
V=A.Vector

def check(name,solid,count):
    mesh=MeshPart.meshFromShape(Shape=solid,LinearDeflection=.03,AngularDeflection=.18,Relative=False)
    project,axis,circles=R.reconstruct(mesh)
    result=R.M.transformed(R.M.build(None,project.layers),project.frame)
    print(name,axis,len(project.layers),circles,result.Volume,solid.Volume)
    assert len(project.layers)==count
    assert abs(result.Volume-solid.Volume)<.01
    assert abs(result.common(solid).Volume-solid.Volume)<.01
    return project

block=Part.makeBox(40,24,10)
check("pocket",block.cut(Part.makeCylinder(4,6,V(10,10,4))),2)
check("tray",block.cut(Part.makeBox(36,20,8,V(2,2,2))),2)
check("ribs",block.fuse([Part.makeBox(3,20,6,V(x,2,10)) for x in (3,32)]),2)
check("counterbore",block.cut(Part.makeCylinder(2,10,V(10,10,0))).cut(Part.makeCylinder(5,4,V(10,10,6))),2)
check("boss",block.fuse(Part.makeCylinder(8,3,V(10,10,10))).cut(Part.makeCylinder(3,8,V(10,10,5))),3)
check("side",block.cut(Part.makeCylinder(3,10,V(12,14,5),V(0,1,0))),2)
for axis in (V(0,0,1),V(1,0,0)):
    boss=block.fuse(Part.makeBox(34,4,6,V(3,10,10))).fuse(Part.makeCylinder(8,14,V(20,12,10))).removeSplitter()
    boss.rotate(V(),axis,90)
    check("joined",boss,3)
for s in [Part.makeCone(12,11.99,10),Part.makeSphere(6)]:
    try:
        R.reconstruct(MeshPart.meshFromShape(Shape=s,LinearDeflection=.02,AngularDeflection=.16,Relative=False))
    except ValueError:
        continue
    raise AssertionError("non-cylindrical surface accepted")
print("taper and sphere rejected")
