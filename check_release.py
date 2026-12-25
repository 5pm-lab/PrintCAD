"""Regression checks using a disposable FreeCAD home and a local fake AI process."""
import time,os,sys,tempfile,faulthandler
from unittest.mock import patch
from pathlib import Path
import FreeCAD as A, FreeCADGui as G
faulthandler.dump_traceback_later(160,exit=True)
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
G.activateWorkbench("PrintCADWorkbench")
import printcad_ui as U
import printcad_chat as chat
from printcad_core import collisions,shift,export
from printcad_tools import case_pair
from printcad_plan import change
from FreeCAD import Vector
import Mesh
p=U.panel
g=p.guide
d=A.newDocument()
G.updateGui()
p.refresh()
p.switch("配置")
for level,flags in enumerate(((False,False),(True,False),(True,True))):
    p.level.setCurrentIndex(level)
    assert tuple(not p.buttons[k].isHidden() for k in ["等間隔複製","スナップ"])==flags
p.level.setCurrentIndex(0)
p.search.setText("吸着")
assert not p.buttons["スナップ"].isHidden()
p.search.clear()
print("levels and cross-level search PASS")
a,b=case_pair(d,80,55,25,2,.25)
for length in [55,70,80,105,60]:
    change(a,"奥行変更",length)
    d.recompute()
    assert not collisions([a,b])
    assert abs(a.Shape.distToShape(b.Shape)[0]-4)<1e-6
    assert abs(a.Shape.BoundBox.YLength-length)<1e-5
    assert abs(b.Shape.BoundBox.YLength-length)<1e-5
a2,b2=case_pair(d,50,70,20,1.5,.1)
change(a2,"幅変更",72)
d.recompute()
assert not collisions([a2,b2]) and a.Shape.BoundBox.XLength==80
print("linked dimensions, independent sets PASS")
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"pair.stl"
    export([a,b],str(path))
    assert Mesh.Mesh(str(path)).isSolid()
    saved=path.read_bytes()
    shift(b,Vector(0,-4,0))
    d.recompute()
    assert not collisions([a,b])
    shift(b,Vector(0,-4,0))
    d.recompute()
    assert collisions([a,b])
    try: export([a,b],str(path))
    except ValueError: pass
    else: raise AssertionError("collision missed")
    assert path.read_bytes()==saved
    G.Selection.clearSelection()
    G.Selection.addSelection(a)
    G.Selection.addSelection(b)
    p.refresh()
    assert p.buttons["2部品を再配置"].isEnabled()
    p.run("2部品を再配置")
    assert abs(a.Shape.distToShape(b.Shape)[0]-4)<1e-5
    assert not collisions([a,b])
    G.Selection.clearSelection()
    print("touch, collision, protected existing STL PASS")
    G.Selection.addSelection(a)
    p.refresh()
    g.mode.setCurrentIndex(0)
    g.share.setChecked(True)
    g.input.setPlainText("DOC_ALPHA")
    g.history=["HISTORY_ALPHA"]
    g.original=[("unchanged",)]
    def dismiss():
        dlg=U.Q.QApplication.activeModalWidget()
        if not dlg:
            U.C.QTimer.singleShot(60,dismiss)
            return
        dismiss.content=dlg.findChild(U.Q.QPlainTextEdit).toPlainText()
        dlg.reject()
    U.C.QTimer.singleShot(180,dismiss)
    with patch.object(chat,"find_cli",return_value=sys.executable):
        g.submit()
    assert not g.job and "HISTORY_ALPHA" in dismiss.content and "モデル分析" in dismiss.content
    assert g.original==[("unchanged",)]
    print("send preview and cancel PASS")
    def simulate(python,output):
        return ["-c","import time,sys;sys.stdin.buffer.read();time.sleep(3);open(sys.argv[1],'w').write('LATE_ALPHA')",output]
    with patch.object(g,"confirm_send",return_value=True),patch.object(chat,"arguments",side_effect=simulate),patch.object(chat,"find_cli",return_value=sys.executable):
        g.submit()
        assert g.job and not g.share.isChecked()
        g.job.waitForStarted(2500)
        g.failure("OP_ALPHA","ERROR_ALPHA")
        other=A.newDocument()
        G.updateGui()
        p.refresh()
        assert not g.job and not g.history and not g.problem and not g.share.isChecked() and not g.log.toPlainText()
        g.input.setPlainText("DOC_BETA")
        with patch.object(g,"confirm_send",return_value=False) as confirm:
            g.submit()
            assert "ALPHA" not in confirm.call_args[0][0]
        print("in-flight document change, next prompt PASS")
print("release PASS")
os._exit(0)
