"""Transient dimensions and exact selection-based placement."""
from pivy import coin
import FreeCAD as App
import Part
from printcad_core import V,shift


def dimensions(b):
    group=coin.SoSeparator()
    pick=coin.SoPickStyle()
    pick.style=coin.SoPickStyle.UNPICKABLE
    group.addChild(pick)
    colour=coin.SoBaseColor()
    colour.rgb=(1.0,0.69,0.18)
    group.addChild(colour)
    style=coin.SoDrawStyle()
    style.lineWidth=2
    group.addChild(style)
    font=coin.SoFont()
    font.size=15
    group.addChild(font)
    x,y,z=b.XMin,b.YMin,b.ZMin
    space=max(3,b.DiagonalLength*.07)
    p=V(x,y,z)
    for label,start,delta,offset in [
            ("X",p,V(b.XLength,0,0),V(0,-space,0)),
            ("Y",p,V(0,b.YLength,0),V(-space,0,0)),
            ("Z",V(b.XMax,y,z),V(0,0,b.ZLength),V(space,0,0))]:
        end=start+delta
        u=start+offset
        v=end+offset
        coords=coin.SoCoordinate3()
        coords.point.setValues(0,4,[tuple(k) for k in (start,u,v,end)])
        group.addChild(coords)
        line=coin.SoLineSet()
        line.numVertices.setValue(4)
        group.addChild(line)
        tag=coin.SoSeparator()
        loc=coin.SoTranslation()
        loc.translation.setValue(*tuple((u+v)*.5+offset*.22))
        text=coin.SoText2()
        text.justification=coin.SoText2.CENTER
        text.string.setValue(f"{label}  {delta.Length:.2f} mm")
        tag.addChild(loc)
        tag.addChild(text)
        group.addChild(tag)
    return group


class Overlay:
    def __init__(self):
        self.root=self.node=self.key=None

    def update(self,view,obj):
        root=view.getSceneGraph() if obj and hasattr(view,"getSceneGraph") else None
        key=(obj.Name,obj.Shape.hashCode()) if root is not None else None
        if self.root==root and key==self.key:
            return
        if self.root is not None:
            self.root.removeChild(self.node)
        self.root,self.key=root,key
        if root is not None:
            self.node=dimensions(obj.Shape.BoundBox)
            root.addChild(self.node)


def anchor(s,mode):
    shape=s.SubObjects[0] if len(s.SubObjects)==1 else s.Object.Shape
    if mode==0:
        if shape.ShapeType=="Vertex":
            return shape.Point
        if shape.ShapeType=="Edge":
            return shape.valueAt(shape.getParameterByLength(shape.Length/2))
        return shape.BoundBox.Center
    b=s.Object.Shape.BoundBox
    return [b.Center,V(b.XMin,b.YMin,b.ZMin),V(b.XMax,b.YMax,b.ZMax)][mode-1]


def snap(sel,mode):
    if len(sel)!=2:
        raise ValueError("固定側の次に、Ctrlで移動側を選択します。")
    a,b=sel
    obj=b.Object
    if mode==4:
        if not all(len(s.SubObjects)==1 and s.SubObjects[0].ShapeType=="Face"
                   and isinstance(s.SubObjects[0].Surface,Part.Plane) for s in sel):
            raise ValueError("別々の立体の平面を1枚ずつ選択してください。")
        f,g=a.SubObjects[0],b.SubObjects[0]
        r=App.Rotation(g.normalAt(0,0),-f.normalAt(0,0))
        pose=obj.Placement
        pose.Base=f.CenterOfMass+r.multVec(pose.Base-g.CenterOfMass)
        pose.Rotation=r.multiply(pose.Rotation)
        obj.Placement=pose
    else:
        shift(obj,anchor(a,mode)-anchor(b,mode))
    return obj
