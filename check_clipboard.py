"""Exercise paste without accessing the user's clipboard."""
from pathlib import Path
from unittest.mock import patch
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_paint as P
import printcad_paint_model as M
from printcad_reference import Settings

ed=P.Editor(w,M.Project([]))
ed.resize(1030,680)
ed.setModal(True)
ed.show()
wait_ms(220)
ux=ed.aids
cv=ed.canvas
cv.setFocus()
def finish():
    dlg=Q.QApplication.activeModalWidget()
    if isinstance(dlg,Settings):
        dlg.fields[0].setValue(44)
        dlg.accept()

with patch.object(Q.QApplication,'clipboard') as clip:
    im=QtGui.QImage(4000,2000,QtGui.QImage.Format_RGB32)
    im.fill(C.Qt.blue)
    clip.return_value.image.return_value=im
    C.QTimer.singleShot(120,finish)
    QTest.keyClick(cv,C.Qt.Key_V,C.Qt.ControlModifier)
    assert ux.image.width()==3000 and ux.image.height()==1500 and ux.picture_width==44
    assert ux.clear.isVisible() and ux.toggle.isChecked()
    original=ux.image.cacheKey()
    clip.return_value.image.return_value=im.scaled(100,100)
    C.QTimer.singleShot(120,lambda:Q.QApplication.activeModalWidget().reject())
    ux.paste_button.click()
    assert ux.image.cacheKey()==original
    clip.return_value.image.return_value=QtGui.QImage()
    ux.paste_button.click()
    assert ux.image.cacheKey()==original and clip.call_count==3
    field=next(f for f in ed.findChildren(Q.QAbstractSpinBox) if f.isVisible())
    field.setFocus()
    pump()
    assert not ed.canvas_paste(QtGui.QKeyEvent(C.QEvent.KeyPress,C.Qt.Key_V,C.Qt.ControlModifier))
    ux.clear.click()
    assert ux.image.isNull()
print('clipboard PASS',flush=True)
ed.reject()
ed.deleteLater()
pump()
G.activateWorkbench("PartWorkbench")
pump()
A.closeDocument(d.Name)
w.close()
wait_ms(500)
