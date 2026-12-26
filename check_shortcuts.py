"""Shortcut guide in the 3D toolbar, including live drag state and folding."""
from pathlib import Path
exec(Path('check_edit.py').read_text('utf8').split('b=u.M.make')[0])
d.recompute()
v.viewAxonometric()
v.fitAll()
choose(None)
pump()
def verify(name,expected):
    pump(2)
    tags=[c.text() for c,t in e.key_pairs if c.isVisible()]
    assert tags==expected,(tags,name)
    for cap,action in e.key_pairs:
        if cap.isVisible():
            for f in (cap,action):
                assert e.keys.rect().contains(f.geometry()),(name,f.geometry(),e.keys.rect())
                assert f.width()>=f.fontMetrics().horizontalAdvance(f.text()),(name,f.text(),f.width())
    assert e.bar.grab().save(str(folder/(name+".png")))
verify("keys-empty",["Ctrl+Z","Ctrl+S","Ctrl"])
choose(a)
pump()
verify("keys-selected",["Ctrl+Z","Ctrl","Alt"])
e.key_toggle.click()
assert e.keys.isHidden() and e.bar.height()==44 and not e.prefs.GetBool("ShowKeyGuide",True)
e.key_toggle.click()
assert e.prefs.GetBool("ShowKeyGuide",False)
grip=e.grips[0]
start=C.QPoint(300,300)
e.begin(grip,start)
dx,dy=grip.direction
e.drag(start+C.QPoint(round(6*dx),round(6*dy)),C.Qt.NoModifier)
verify("keys-drag",["S","Shift","Tab","Esc"])
assert e.live.y()>e.bar.geometry().bottom()
e.finish(False)
verify("keys-restored",["Ctrl+Z","Ctrl","Alt"])
p.timer.stop()
p.selectionTimer.stop()
real=e.area
small=Q.QWidget()
small.resize(320,560)
e.area=small
e.update_keys()
Q.QApplication.processEvents()
assert e.bar.width()<small.width()
for cap,action in e.key_pairs:
    if cap.isVisible():
        assert action.width()>=action.fontMetrics().horizontalAdvance(action.text()),(action.text(),action.width())
e.bar.grab().save(str(folder/"keys-small.png"))
e.area=real
e.update_keys()
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
print("shortcut guide PASS",flush=True)
