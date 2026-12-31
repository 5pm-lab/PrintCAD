import os,sys
sys.path.insert(0,os.path.join(os.path.dirname(__file__),"PrintCAD"))
from printcad_stack import Stack,moved
for mode in range(4):
    for pitch,r in [(0,0),(50,5)]:
        print(mode,pitch,flush=True)
        args=([80,55,25,2,.3],mode,2,1.6,r,True,pitch)
        s=Stack(*args,2,1)
        unit=Stack(*args) if pitch else None
        shape=s.preview(2,unit=unit)
        assert abs(shape.BoundBox.ZLength-s.total-s.step)<.001
        for x,y in s.cells:
            assert s.receiver.common(moved((unit or s).body,x,y,s.step)).Volume<1e-5
        for sample in (True,False):
            for part in s.printing(sample):
                assert abs(part.BoundBox.ZMin)<.001 and part.isValid()
print("stack PASS",flush=True)
