import FreeCAD
from printcad_drawer import *
cache={}
for mode in range(4):
    p=Plan(350,450,80,(180,180),mode)
    assert (p.n,p.m,p.units)==(8,10,10)
    if not mode: assert p.plates==6
    p.add(Bin(3,3,2,2,"工具",0,10,2,2))
    print(p.summary())
    built=list(models(p,cache))
    for i,(piece,s) in enumerate(built):
        bb=s.optimalBoundingBox()
        assert bb.XLength<=180.001 and bb.YLength<=180.001
        assert bb.XMin>=.499 and bb.YMin>=.499 and bb.ZMax<80
        assert bb.XMax<350 and bb.YMax<450
        if piece.kind=="ケース":
            for _,plate in built[:p.plates]:
                if plate.BoundBox.intersect(bb):
                    assert s.common(plate).Volume<1e-5
    try: p.add(Bin(4,4,1,1,"重複",1,4))
    except ValueError: pass
    else: raise AssertionError()
print("DRAWER PASS")
