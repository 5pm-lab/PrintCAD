"""Guide placement and export regression in an isolated FreeCAD profile."""
from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("def exercise(")[0])
import Mesh
p.choose=lambda *args:2
def exercise(name,sub,mode,cancel=False):
    mdi.setActiveSubWindow(next(s for s in mdi.subWindowList() if s.widget().inherits("Gui::View3DInventor")))
    pump()
    choose(sub)
    initial=len(d.Objects)
    errors=[]
    volumes=[]
    deadline=time.monotonic()+8
    def action():
        dlg=Q.QApplication.activeModalWidget()
        if dlg is None and time.monotonic()<deadline:
            C.QTimer.singleShot(100,action)
            return
        try:
            assert isinstance(dlg,u.Holes.Drill)
            dlg.align()
            wait_ms(300)
            g=dlg.guides
            print("face",g.rect,flush=True)
            assert g.rect
            def click(pt):
                QTest.mouseClick(dlg.surface,C.Qt.LeftButton,C.Qt.NoModifier,dlg.surface.screen(g.world(pt)))
            g.mode.setCurrentIndex(1)
            click(-10-4j)
            click(8+2j)
            assert len(g.points)==3 and g.pick(g.points[1]+.02)==g.points[1],(g.points,g.hit)
            g.pitch.setValue(7)
            assert abs(abs(g.points[1]-g.points[0])-7)<1e-6
            g.snap.setChecked(False)
            assert g.pick(2+.01j)==2+.01j
            g.snap.setChecked(True)
            g.mode.setCurrentIndex(2)
            click(-10-4j)
            click(10+4j)
            assert len(g.points)==6
            g.choices.button(4).click()
            assert g.angle.isHidden()
            g.arc_details.click()
            assert not g.angle.isHidden()
            g.count.setValue(4)
            g.span.setValue(180)
            assert abs(g.points[-1]+10)<1e-5
            g.span.setValue(360)
            g.arc_details.click()
            assert abs(g.points[1]-10j)<1e-5
            g.method.setCurrentIndex(1)
            assert len(g.points)==8
            g.batch.setChecked(True)
            click(2+2j)
            assert abs(g.start-(2+2j))<.2
            g.method.setCurrentIndex(0)
            g.mode.setCurrentIndex(6)
            click(-10+2j)
            click(10+2j)
            assert g.batch.isChecked() and len(g.points)==2
            dlg.render_cut()
            assert dlg.ok.isEnabled(),dlg.note.text()
            click(10+2j)
            assert len(g.points)==1
            g.mode.setCurrentIndex(3)
            g.uniform.setChecked(True)
            g.spacing.setValue(19)
            perimeter=2*(g.rect[1]+g.rect[2]-4*g.margin.value())
            assert len(g.points)==math.ceil(perimeter/19),(g.message,g.points)
            g.spacing.setValue(0)
            g.uniform.setChecked(False)
            g.mode.setCurrentIndex(mode)
            g.radius.setValue(6)
            g.count.setValue(3)
            g.vertical.setValue(3)
            if mode==3:
                assert set(g.points)=={complex(x,y) for x in (-25,0,25) for y in (-15,0,15) if x or y}
                click(24.95+14.98j)
                assert [b.value() for b in dlg.boxes[-2:]]==[25,15]
                assert g.hit
            g.batch.setChecked(True)
            g.count.setValue(48)
            dlg.render_cut()
            assert not dlg.ok.isEnabled()
            g.count.setValue(3)
            dlg.boxes[0].setValue(3)
            dlg.render_cut()
            wait_ms(200)
            assert dlg.ok.isEnabled(),dlg.note.text()
            assert dlg.card.width()<=dlg.scroll.viewport().width()+1,(dlg.card.width(),dlg.scroll.viewport().width())
            print("card",dlg.card.size(),dlg.scroll.size(),flush=True)
            dlg.card.grab().save(str(folder/f"guide{mode}.png"))
            dlg.surface.grab().save(str(folder/f"overlay{mode}.png"))
            volumes.append(dlg.preview.Shape.Volume)
            shot(f"preview{mode}")
            if cancel:
                dlg.reject()
            else:
                dlg.ok.click()
        except Exception:
            errors.append(traceback.format_exc())
            if dlg is not None:
                dlg.reject()
    C.QTimer.singleShot(250,action)
    p.run(name)
    assert not errors,errors
    assert volumes
    if not cancel:
        cut=p.selection()[0].Object
        assert abs(cut.Shape.Volume-volumes[0])<.001
        assert [o.Name for o in d.Objects if o.Visibility and hasattr(o,'Shape')]==[cut.Name]
        stl=str(Path(os.environ["FREECAD_USER_HOME"])/"guide.stl")
        Mesh.export([cut],stl)
        mesh=Mesh.Mesh(stl)
        assert mesh.isSolid() and abs(mesh.Volume-cut.Shape.Volume)<cut.Shape.Volume*.003
        G.Selection.clearSelection()
        d.undo()
        d.recompute()
    assert a.Visibility and len(d.Objects)==initial
    print(name,mode,"PASS",flush=True)
exercise("貫通穴","Face6",3)
exercise("磁石穴","Face6",5)
exercise("面に穴","Face2",4)
exercise("ネジ通し穴","Face5",3,True)
a.Visibility=False
a=d.addObject("Part::Cylinder","Disc")
a.Radius=20
a.Height=10
d.recompute()
a.Visibility=True
v.fitAll()
pump()
choose("Face3")
dlg=u.Holes.Drill(p,"貫通穴",[("直径",3,.01),("X",0,-100),("Y",0,-100)],p.selection()[0])
dlg.guides.mode.setCurrentIndex(3)
assert all(abs(abs(pt)-15)<.001 for pt in dlg.guides.points) and len(dlg.guides.points)==3
dlg.timer.stop()
dlg.deleteLater()
print("circle inset PASS")
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)

