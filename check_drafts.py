from pathlib import Path
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
import printcad_drafts as R,json,traceback
try:
    ed.select("四角")
    drag(-10-5j,10+5j)
    ed.select("輪郭")
    click(-5+0j)
    ed.arc_next.click()
    click(5+0j)
    ed.draft.save()
    assert R.drafts()[0]==ed.draft.path and len(R.drafts())<=8
    blob=ed.draft.path.read_text("utf8")
    snapshot=json.loads(blob)
    ed2=P.Editor(w,R.decode(snapshot))
    R.restore(ed2,snapshot)
    assert ed2.project.target is None and ed2.canvas.arc_end==5+0j
    assert abs(ed2.current().shape.Area-200)<.001
    ed2.canvas.cursor=5j
    ed2.canvas.path_click()
    ed2.canvas.close_path()
    assert ed2.current().shape.isValid()
    cv.back_vertex()
    with patch.object(R.os,"replace",side_effect=OSError("disk full")):
        ed.draft.save()
    assert ed.draft.path.read_text("utf8")==blob
    ed.draft.field.setCurrentIndex(ed.draft.field.findData(0))
    ed.draft.save()
    assert not ed.draft.timer.isActive() and ed.draft.path.read_text("utf8")==blob
    print("draft layer / unfinished arc / atomic write / disabled PASS",flush=True)
except BaseException:
    traceback.print_exc()
    os._exit(1)
os._exit(0)
