import FreeCAD
import printcad_hanger as H
for d,g,t,w,l,x in [(25,.6,9,36,14,0),(18,.5,6,16,8,20),(3,.1,15,6,2,0),(150,5,2,180,60,150)]:
    for rounded in (False,True):
        body,rail=H.vertical_s(d,g,t,w,l,x,rounded)
        body.check(True)
        assert len(body.Solids)==1 and body.isValid()
        assert body.common(rail).Volume<1e-6
        center=body.CenterOfMass
        assert abs(center.z-body.BoundBox.Center.z)<.01
        print(d,rounded,center,len(body.Faces))
print("PASS")
