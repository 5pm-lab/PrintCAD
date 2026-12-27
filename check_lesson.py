from pathlib import Path
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
from unittest.mock import patch
import traceback
try:
    original=d
    p.begin_lesson()
    pump()
    d=A.ActiveDocument
    assert d.Name!=original.Name
    def go(name):
        p.refresh()
        assert p.quick[0].text()==name and p.quick[0].isEnabled(),(name,p.quick[0].text(),p.tip.text(),p.context_ops)
        p.quick[0].click()
        pump()
        print(name,p.lesson,flush=True)
    def values(title,fields):
        return {"四角柱":[40,40,20],"寸法変更":[60,40,20],"貫通穴":[5,0,0]}[title]
    def fail(*a):
        raise AssertionError(a[-1])
    Q.QMessageBox.warning=fail
    p.ask=values
    go("四角柱")
    go("寸法変更")
    assert p.lesson==2
    obj=p.selection()[0].Object
    assert abs(obj.Shape.BoundBox.XLength-60)<.01
    G.Selection.clearSelection()
    G.Selection.addSelection(obj,"Face6")
    go("貫通穴")
    obj=p.selection()[0].Object
    G.Selection.clearSelection()
    G.Selection.addSelection(obj,"Edge1")
    def accept():
        dlg=Q.QApplication.activeModalWidget()
        if dlg:
            dlg.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok).click()
    C.QTimer.singleShot(350,accept)
    go("角丸")
    assert p.lesson==4
    target=Path(A.getUserAppDataDir())/"practice.stl"
    with patch.object(Q.QFileDialog,"getSaveFileName",return_value=(str(target),"")),patch.object(Q.QMessageBox,"information"):
        go("STL出力")
    assert p.lesson is None and target.stat().st_size>100
    assert not original.Objects
    print("guided practice PASS",flush=True)
except BaseException:
    traceback.print_exc()
    os._exit(1)
os._exit(0)
