import FreeCAD
import printcad_hanger as H
for kind in range(6):
    for i,(name,w,t,r,l) in enumerate(H.PRESETS):
        for rib in (False,True):
            print(kind,i,rib)
            try:
                b,s=H.build(kind,25,35,.6,t,w,40,r,55,i,l,rib,True,3,18,4.5)
            except ValueError:
                raise
            b=b.removeSplitter()
            assert b.isValid() and len(b.Solids)==1
            b.check(True)
            assert b.common(s).Volume<1e-6
print("PASS")
