"""Movement arrows and drag direction in standard views."""
from pathlib import Path
exec(Path('check_edit.py').read_text('utf8').split('b=u.M.make')[0])
d.recompute()
choose(a)
e.snap.setChecked(False)
e.magnet.setChecked(False)
e.handles.setChecked(True)
for view in ('viewAxonometric','viewTop','viewFront','viewRight','viewBottom','viewRear','viewLeft'):
    getattr(v,view)()
    v.fitAll()
    pump()
    p.refresh()
    e.layout()
    grips=e.grips[3:6]
    for i,g in enumerate(grips):
        assert g.isVisible() and not g.icon().isNull(),(view,i)
        dx,dy=g.direction
        assert g.arrow_state[0]==round(math.degrees(math.atan2(dy,dx)))%180
    z=grips[-1]
    assert z.arrow_state[0]==90 and z.direction[1]<0,(view,z.direction)
    if view=='viewAxonometric':
        area=C.QRect(e.area.mapTo(w,C.QPoint()),e.area.size())
        w.grab(area).save(str(folder/'axes.png'))
    orig=V(a.Placement.Base)
    start=C.QPoint(300,300)
    e.begin(z,start)
    e.drag(start+C.QPoint(0,-50),C.Qt.NoModifier)
    assert a.Placement.Base.z>orig.z and a.Placement.Base.x==orig.x and a.Placement.Base.y==orig.y
    e.finish(False)
    assert (a.Placement.Base-orig).Length<.001
    print(view,[g.arrow_state for g in grips],flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
