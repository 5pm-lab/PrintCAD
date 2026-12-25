import os,sys,time,json
import FreeCAD as App,FreeCADGui as Gui
Gui.showMainWindow()
Gui.getMainWindow().setWindowOpacity(0)
Gui.activateWorkbench("PrintCADWorkbench")
import printcad_ui as ui
import printcad_plan as P
d=App.newDocument()
Gui.updateGui()
p=ui.panel
g=p.guide
assert g.mode.currentIndex()==1
def propose(rows):
    g.document=d
    g.original=P.snapshot(p.selection())
    g.propose(json.dumps({"steps":rows}))
    assert g.steps
def modal(accept):
    def click():
        dlg=ui.Q.QApplication.activeModalWidget()
        if not dlg:
            ui.C.QTimer.singleShot(80,click)
            return
        if accept: dlg.accept()
        else: dlg.reject()
    ui.C.QTimer.singleShot(250,click)
    g.preview.click()

if "--live" in sys.argv:
    g.cards[1].click()
    g.send.click()
    deadline=time.time()+125
    while g.job and time.time()<deadline:
        ui.Q.QApplication.processEvents()
        time.sleep(.05)
    print(g.log.toPlainText(),flush=True)
else:
    propose([["四角柱",80,50,5],["四隅角丸",3],["四隅穴",3.4,8,8]])
assert g.steps and not d.Objects
modal(False)
assert not d.Objects and g.steps,g.log.toPlainText()
modal(True)
print(g.log.toPlainText(),flush=True)
assert len(p.selection())==1
plate=p.selection()[0].Object
assert 19700<plate.Shape.Volume<19800,plate.Shape.Volume
assert len([o for o in d.Objects if o.TypeId=="Part::Cylinder"])==4
d.saveAs(os.path.join(App.getUserAppDataDir(),"Plate.FCStd"))
d.undo()
d.recompute()
assert not d.Objects
print("preview, cancel, commit, single undo PASS",flush=True)
g.mode.setCurrentIndex(2)
propose([["ケースと蓋",100,60,30,2,0.25]])
g.apply_all.click()
assert len(p.selection())==1,g.log.toPlainText()
propose([["四隅角丸",3],["四隅穴",3.4,8,8]])
g.apply_all.click()
assert not g.steps and p.selection()[0].Object.TypeId=="Part::Cut"
assert len([o for o in d.Objects if o.TypeId=="Part::Cylinder"])==4
case=p.selection()[0].Object
Gui.Selection.clearSelection()
Gui.Selection.addSelection(case)
propose([["幅変更",105]])
g.apply_all.click()
assert d.CaseDimensions.OuterX.Value==105,g.log.toPlainText()
print("batch, case dimensions PASS",flush=True)
propose([["移動",5,0,0]])
Gui.Selection.clearSelection()
g.apply_all.click()
assert not g.steps
before=len(d.Objects)
propose([["四角柱",12,12,1],["貫通穴",30,0,0]])
g.apply_all.click()
assert len(d.Objects)==before
for bad in ['{"steps":[["exec",1]]}','{"steps":[["球",NaN]]}','{"steps":[["球",true]]}','{"steps":[["球",0]]}']:
    try: P.parse(bad)
    except ValueError: continue
    raise AssertionError(bad)
print("stale selection, rollback and invalid plan PASS",flush=True)
for rows in [
    [["長方形スケッチ押出",40,20,4]],
    [["円スケッチ押出",22,4]],
    [["四角柱",30,20,5],["磁石穴",6,2,0,0]],
    [["四角柱",40,30,20],["空洞化",2]],
    [["円柱",6,5],["直径変更",8],["高さ変更",8],["等間隔複製",3,10,0,0]],
    [["球",10],["移動",5,3,1],["回転",0,0,90],["底面配置"],["円形複製",4,20]]
]:
    n=len(d.Objects)
    propose(rows)
    g.apply_all.click()
    assert len(d.Objects)>n,g.log.toPlainText()
    if "スケッチ" in rows[0][0]:
        a=p.selection()[0].Object
        assert a.Base.FullyConstrained
        assert abs(a.Shape.BoundBox.ZLength-4)<0.001
print("sketch, pocket, hollow, array PASS",flush=True)
g.mode.setCurrentIndex(1)
propose([["四角柱",30,20,8]])
modal(True)
a=p.selection()[0].Object
propose([["幅変更",36]])
modal(False)
assert a.Length.Value==30 and p.selection()[0].Object==a
modal(True)
assert a.Length.Value==36
print("edit preview rollback PASS",flush=True)
os._exit(0)
