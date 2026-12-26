"""Test PDF paging, image opacity and cancellation on a disposable profile."""
from pathlib import Path
from unittest.mock import patch
exec(Path("check_holes.py").read_text("utf8").split("a=u.M.make")[0])
import printcad_paint as P
import printcad_paint_model as M
from printcad_reference import Settings
ed=P.Editor(w,M.Project([]))
ed.show()
wait_ms(250)
ux=ed.aids
assert ux.toggle.isChecked()
pdf=Path('qa/underlay/参考図.pdf').resolve()
assert pdf.exists()
def ready(s):
    for _ in range(300):
        wait_ms(50)
        if not s.busy: break
    assert s.ok.isEnabled(),(s.note.text(),s.process.errorString())
s=Settings(ux,pdf=str(pdf))
s.show()
ready(s)
assert s.page.maximum()==2 and ux.picture_width==120
one=ux.image.copy()
s.page.setValue(2)
ready(s)
assert one!=ux.image and abs(ux.extent().imag-40)<.1
s.slider.setValue(45)
assert ux.opacity==.45
s.grab().save(str(folder/"pdf-settings.png"))
s.ok.click()
assert not ux.image.isNull()
ed.paint(M.rect(-10-5j,10+5j))
ed.render()
wait_ms(250)
ed.grab().save(str(folder/"pdf-canvas.png"))
prev=ux.image.copy()
s=Settings(ux)
assert s.page.value()==2 and s.page.maximum()==2
s.fields[0].setValue(80)
s.fields[1].setValue(12)
s.slider.setValue(20)
assert ux.picture_center.real==12 and ux.opacity==.2
s.reject()
assert ux.picture_width==120 and ux.opacity==.45 and ux.picture_center==0j
bad=Path(A.getUserAppDataDir())/"bad.pdf"
bad.write_bytes(b"not a PDF")
s=Settings(ux,pdf=str(bad))
s.show()
for _ in range(200):
    wait_ms(50)
    if not s.busy:break
assert not s.busy and not s.ok.isEnabled()
s.reject()
assert ux.image==prev
obj=ed.project.save(d,ed.result)
assert abs(obj.Shape.Volume-400)<.001 and "pdf" not in obj.PaintData.lower()
ux.clear.click()
assert ux.image.isNull()
print("PDF pages, opacity, scale, cancel, invalid input, model isolation PASS",flush=True)
ed.reject()
ed.deleteLater()
pump()
G.activateWorkbench("PartWorkbench")
A.closeDocument(d.Name)
w.close()
wait_ms(500)
