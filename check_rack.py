import FreeCAD as A
import printcad_rack as R
def model(mode,kind=0,grid=True,holes=False):
    body,rail=R.build(mode,grid,2,1,5,80,50,60,2,2,1,True,holes,holes,True,True,
                      kind,25,30,.6,5,22,25,24,2,55)
    body.check(True)
    if rail:
        assert body.common(rail).Volume<1e-6
    print(mode,kind,grid,holes,body.Volume)
    return body

for holes in (False,True):
    case=model(0,holes=holes)
    plate=model(1,holes=holes)
    top=case.copy()
    top.translate(A.Vector(0,0,35))
    assert case.common(top).Volume<1e-6
    case.translate(A.Vector(0,0,2.8 if holes else 1.2))
    assert plate.common(case).Volume<1e-6
for kind in range(3):
    model(2,kind)
    model(3,kind)
    model(3,kind,False)
print('rack PASS')
