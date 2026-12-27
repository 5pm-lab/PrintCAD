from pathlib import Path
import FreeCAD as A,FreeCADGui as G,traceback,json,os,sys
assert "PrintCAD-" in A.getUserAppDataDir()
G.showMainWindow()
G.getMainWindow().setWindowOpacity(0)
G.activateWorkbench("PrintCADWorkbench")
import printcad_paint_model as M
try:
    files=sorted(Path("examples").glob("*.FCStd"))
    assert len(files)==8
    for path in files+[Path("PaintSketch-Tray-0.12.0.FCStd")]:
        doc=A.openDocument(str(path.resolve()))
        obj=doc.PaintSketch
        project=M.Project([])
        project.read_data(json.loads(obj.PaintData))
        result=M.build(project.base,project.layers)
        assert result.isValid() and abs(result.Volume-obj.Shape.Volume)<.001
        A.closeDocument(doc.Name)
        print(path.name,"PASS",flush=True)
except BaseException:
    traceback.print_exc()
    os._exit(1)
os._exit(0)
