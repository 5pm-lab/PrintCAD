"""Run with FreeCAD's Python interpreter."""
import os
import sys
import FreeCAD as App
import Part
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"PrintCAD"))
import printcad_finish as finish

def run():
    doc=App.newDocument()
    try:
        base=doc.addObject("Part::Feature","Base")
        base.Shape=Part.makeBox(5,5,10)
        doc.recompute()
        for kind in finish.EDGES:
            node=doc.addObject(kind,"Finish")
            node.Base=base
            for requested,expected in [(2,2),(5,4.99),(5.03,4.99),(5.06,None)]:
                try:
                    value=finish.apply_finish(node,[(1,requested,requested)],requested)
                except ValueError:
                    if expected is not None:
                        raise
                    continue
                assert value==expected and node.Edges[0][1]==expected,(kind,requested,value)
                node.Shape.check(True)
            print(kind,"OK")
    finally:
        App.closeDocument(doc.Name)

if __name__=="__main__":
    run()
