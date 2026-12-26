"""Native geometry and GUI checks. Use a disposable FreeCAD profile."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("def exercise(")[0])
import Part,Mesh
V=A.Vector
import sys

from printcad_guides import inset,stations,along
box=Part.makeBox(60,40,10)
vertical=[e for e in box.Edges if e.BoundBox.ZLength>9]
rounded=box.makeFillet(10,vertical)
chamfer=box.makeChamfer(6,vertical)
def top(s):
    return max(s.Faces,key=lambda f:f.CenterOfMass.z)
hexagon=[V(25*math.cos(i*math.pi/3),25*math.sin(i*math.pi/3),0) for i in range(6)]
hexwire=Part.makePolygon(hexagon+[hexagon[0]])
oval=Part.Wire([Part.Ellipse(V(0,0,0),30,20).toShape()])

for outer in (top(rounded).OuterWire,top(chamfer).OuterWire,hexwire,oval):
    wire=inset(outer,5)
    pts=list(stations(wire,12,-3))
    assert len(pts)==12 and all(abs(outer.distToShape(Part.Vertex(pt))[0]-5)<.005 for pt in pts)
    assert all((along(e,e.Length)-along(f,0)).Length<1e-5 for e,f in zip(wire.OrderedEdges,wire.OrderedEdges[1:]+wire.OrderedEdges[:1]))
    print("contour PASS",wire.Length,flush=True)
a.Visibility=False
a=d.addObject("Part::Feature","Rounded")
a.Shape=rounded
d.recompute()
v.fitAll()
pump()
choose("Face"+str(1+next(i for i,f in enumerate(a.Shape.Faces) if f.CenterOfMass.z>9.99)))
errors=[]
vol=[]
def action():
    dlg=Q.QApplication.activeModalWidget()
    try:
        dlg.align()
        wait_ms(250)
        g=dlg.guides
        g.mode.setCurrentIndex(3)
        g.count.setValue(8)
        assert g.wire and len(g.points)==8,g.message
        radii=[e.Curve.Radius for e in g.wire.Edges if isinstance(e.Curve,Part.Circle)]
        assert len(radii)==4 and all(abs(r-5)<1e-6 for r in radii)
        assert abs(g.wire.Length-(120+10*math.pi))<1e-5
        assert abs(g.pick(20.02+10j)-(20+10j))<1e-5 and "中心" in g.hit[1]
        assert abs(g.pick(7.02+15.01j)-(7.02+15j))<.001
        g.batch.setChecked(True)
        g.margin.setValue(23)
        assert not dlg.ok.isEnabled() and not g.points
        g.margin.setValue(2)
        dlg.render_cut()
        assert "注意" in dlg.note.text(),dlg.note.text()
        g.margin.setValue(5)
        g.shift.setValue(3)
        dlg.render_cut()
        wait_ms(200)
        assert dlg.ok.isEnabled() and "2.50" in dlg.note.text(),dlg.note.text()
        vol.append(dlg.preview.Shape.Volume)
        dlg.card.grab().save(str(folder/"rounded-card.png"))
        dlg.surface.grab().save(str(folder/"rounded-overlay.png"))
        shot("rounded-cut")
        dlg.ok.click()
    except Exception:
        errors.append(traceback.format_exc())
        dlg.reject()
C.QTimer.singleShot(250,action)
p.run("貫通穴")
assert not errors,errors
cut=p.selection()[0].Object
assert abs(cut.Shape.Volume-vol[0])<.001
assert abs(rounded.Volume-cut.Shape.Volume-8*math.pi*2.5**2*10)<.001
stl=str(Path(os.environ["FREECAD_USER_HOME"])/"rounded.stl")
Mesh.export([cut],stl)
mesh=Mesh.Mesh(stl)
assert mesh.isSolid() and abs(mesh.Volume-cut.Shape.Volume)<cut.Shape.Volume*.003
G.Selection.clearSelection()
d.undo()
d.recompute()
assert a.Visibility
print("R10 -> R5 / snap / invalid inset / warning / eight holes / STL / undo PASS",flush=True)
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
