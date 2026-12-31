"""FreeCAD Python regression test for slide and ejector clearances."""
import os,sys
import FreeCAD as A,Part
sys.path.insert(0,os.path.abspath("PrintCAD"))
import printcad_stamp as S

def verify(body,cap,key,x,y,base,grip,hole,gap):
    h=y+2*gap+5
    for p in (body,cap,key):
        p.translate(-S.bed_center())
    stroke=base+2
    key.translate(A.Vector(-stroke/2,0,-h/2-5))
    key.rotate(A.Vector(),A.Vector(0,1,0),90)
    key.rotate(A.Vector(),A.Vector(0,0,1),-90)
    body.translate(A.Vector(0,0,6+stroke))
    key.translate(A.Vector(0,0,6))
    assert abs(key.BoundBox.YMax-h/2-5)<.001
    for sign in (-1,1):
        assert key.isInside(A.Vector(sign*3.4,0,3.5),1e-6,False)
        assert cap.isInside(A.Vector(sign*3.4,0,5.9),1e-6,False)
    lifted=cap.copy()
    lifted.translate(A.Vector(0,0,-1))
    assert lifted.common(key).Volume>0
    mid=6+stroke+(grip-base+1)/2
    for sign in (-1,1):
        assert not body.isInside(A.Vector(sign*(x/2+gap+2.2),0,mid),1e-6,False)
        assert body.isInside(A.Vector(3,sign*(h/2-.3),mid),1e-6,False)
    inverted=key.copy()
    inverted.rotate(A.Vector(0,0,6+stroke/2),A.Vector(0,1,0),180)
    assert inverted.common(cap).Volume>1, "inverted spacer must not fit"
    for shift in (0,.5,1.1+.24*(hole-1)/2,3,5,h/2,h):
        test=key.copy()
        test.translate(A.Vector(0,shift,0))
        for p in (body,cap):
            assert test.common(p).Volume<1e-6,(shift,test.common(p).Volume)
    for travel in (0,stroke/2,stroke):
        button=cap.copy()
        button.translate(A.Vector(0,0,travel))
        assert button.common(body).Volume<1e-6,travel
        tip=button.optimalBoundingBox(False).ZMax
        rim=body.optimalBoundingBox(False).ZMax
        assert abs(tip-(rim-(base-1)-1.5+travel))<1e-5
        if travel==stroke:
            assert abs(tip-rim-1.5)<1e-5
    print("slide and stroke OK",x,y)

if __name__=="__main__":
    for args in [(40,40,4,24,6,.2),(40,30,4,24,6,.2),(24,24,2,12,3,.1),(50,36,6,30,5,.25)]:
        verify(*S.mechanism(*args),*args)
