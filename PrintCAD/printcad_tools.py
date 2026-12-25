"""Solid operations for PrintCAD. All distances in millimetres."""
import os
import math
import FreeCAD as App
import Part
from printcad_core import V, shift, center, combine


def solid(doc, label, shape):
    if shape.isNull() or not shape.Solids or not shape.isValid():
        raise ValueError("形状を作成できません。寸法を確認してください。")
    obj = doc.addObject("Part::Feature", "PrintShape")
    obj.Label = label
    obj.Shape = shape
    return obj


def case_pair(doc, x, y, z, t, gap):
    if min(x, y) <= 4*t+2*gap or z <= 2*t:
        raise ValueError("肉厚またはすき間を小さくしてください。")
    params = doc.addObject("App::VarSet","CaseDimensions")
    params.Label = "ケース寸法"
    for key,label,value in zip(("OuterX","OuterY","BodyHeight","Wall","Clearance"),
                                ("外幅","外奥行","本体高さ","肉厚・蓋厚","片側すき間"),(x,y,z,t,gap)):
        params.addProperty("App::PropertyLength",key,"PrintCAD",label)
        setattr(params,key,value)
    X,Y,Z,W,G = [params.Name+"."+s for s in ("OuterX","OuterY","BodyHeight","Wall","Clearance")]
    # Store layout in native source geometry. Result placements stay free for manual moves.
    def block(label, inset, height, base=None,lid=False):
        obj = doc.addObject("Part::Box","Panel")
        obj.Label = label
        obj.setExpression("Length",X+" - 2 * ("+inset+")")
        obj.setExpression("Width",Y+" - 2 * ("+inset+")")
        obj.setExpression("Height",height)
        for axis,dimension,test in (("x",X,X+" <= "+Y),("y",Y,Y+" < "+X)):
            # Centre the pair along the shorter axis with a 4 mm gap.
            paired="92 mm" if lid else "88 mm - "+dimension
            pos=f"({test} ? {paired} : 90 mm - {dimension} / 2)"
            obj.setExpression("Placement.Base."+axis,pos+" + ("+inset+")")
        if base:
            obj.setExpression("Placement.Base.z",base)
        return obj
    outside = block("本体外形","0 mm",Z)
    cavity = block("内側",W,Z,W)
    plate = block("天板","0 mm",W,lid=True)
    lip = block("はめ込み外形",W+" + "+G,W,W,lid=True)
    center_cut = block("はめ込み内側","2 * "+W+" + "+G,"3 * "+W,lid=True)
    doc.recompute()
    a = combine(outside,cavity,True)
    ring = combine(lip,center_cut,True)
    doc.recompute()
    b = combine(plate,ring,False)
    a.Label,b.Label = "ケース","蓋（裏返して使用）"
    doc.recompute()
    return a,b


def arrange_pair(a,b,gap=4):
    """Repack independent parts on the XY bed without changing their orientation."""
    if a in b.OutListRecursive or b in a.OutListRecursive:
        raise ValueError("加工履歴の親子を同時に移動できません。完成した部品を2つ選んでください。")
    boxes=[o.Shape.BoundBox for o in (a,b)]
    sizes=[(s.XLength,s.YLength) for s in boxes]
    spans=[sizes[0][i]+sizes[1][i]+gap for i in range(2)]
    axis=0 if spans[0]<=spans[1] else 1
    start=(180-spans[axis])/2
    for obj,box,size in zip((a,b),boxes,sizes):
        mid=[90,90]
        mid[axis]=start+size[axis]/2
        shift(obj,V(mid[0]-box.Center.x,mid[1]-box.Center.y,-box.ZMin))
        start+=size[axis]+gap
    a.Document.recompute()


def hollow(a, t):
    x,y,z = (getattr(a,k).Value for k in ("Length","Width","Height"))
    if min(x,y)<=2*t or z<=t:
        raise ValueError("肉厚が大きすぎます")
    tool = a.Document.addObject("Part::Box","Cavity")
    tool.Label = "内側"
    tool.Length,tool.Width,tool.Height = x-2*t,y-2*t,z
    tool.Placement = a.Placement.multiply(App.Placement(V(t,t,t),App.Rotation()))
    a.Document.recompute()
    return combine(a,tool,True)


def top(a, face):
    if not isinstance(face.Surface,Part.Plane) or face.normalAt(0,0).z < 0.999999:
        raise ValueError("水平な上面を選んでください。")
    return face.BoundBox.Center


def pocket(a, face, diameter, depth, x, y):
    point = top(a,face)+V(x,y,0)
    if not face.isInside(point,1e-5,True):
        raise ValueError("穴の中心を選択面の内側にしてください。")
    tool = a.Document.addObject("Part::Cylinder","Pocket")
    tool.Label = "磁石穴の工具"
    tool.Radius,tool.Height = diameter/2,depth+0.01
    tool.Placement = App.Placement(point+V(0,0,0.01),App.Rotation(V(1,0,0),180))
    a.Document.recompute()
    return combine(a,tool,True)


def lettering(a,face,text,font,size,height,x,y):
    p = top(a,face)+V(x,y,0)
    if not os.path.isfile(font) or not text.strip() or abs(height)<0.01:
        raise ValueError("文字、フォント、0以外の高さを指定してください。")
    import Draft
    doc = a.Document
    string = Draft.make_shapestring(text,font,size,0)
    doc.recompute()
    if string.Shape.isNull() or not string.Shape.Faces:
        raise ValueError("この文字を描画できません。")
    b = string.Shape.BoundBox
    string.Placement = App.Placement(p-V(b.Center.x,b.Center.y,b.ZMin+0.01*(1 if height>0 else -1)),App.Rotation())
    tool = doc.addObject("Part::Extrusion","Letters")
    tool.Base = string
    tool.DirMode = "Custom"
    tool.Dir = V(0,0,1 if height>0 else -1)
    tool.LengthFwd = abs(height)+0.01
    tool.Solid = True
    string.Visibility = False
    doc.recompute()
    s = tool.Shape
    if not s.Solids:
        raise ValueError("文字を立体化できません。")
    if any(a.Shape.common(letter).Volume<1e-8 for letter in s.Solids):
        raise ValueError("文字が立体から外れています。サイズや位置を調整してください。")
    return combine(a,tool,height<0)


def pattern(a, circular, count, *values):
    copies = []
    for i in range(1,int(count)):
        if circular:
            radius, = values
            pivot = center(a)-V(radius,0,0)
            rot = App.Rotation(V(0,0,1),360*i/count)
            pos = App.Placement(pivot-rot.multVec(pivot),rot).multiply(a.Placement)
        else:
            pos = a.Placement
            pos.Base = pos.Base+V(*values)*i
        obj = a.Document.copyObject(a,True)
        obj.Placement = pos
        copies.append(obj)
    return copies


def align(a,b,mode):
    first,second = a.Shape.BoundBox,b.Shape.BoundBox
    delta = first.Center-second.Center
    if mode==0:
        shift(b,delta)
    else:
        axis = "XYZ"[(mode-1)//2]
        high = mode%2==1
        dist = getattr(first,axis+("Max" if high else "Min"))-getattr(second,axis+("Min" if high else "Max"))
        shift(b,V(*(dist if key==axis else 0 for key in "XYZ")))


def measure(sel):
    shapes = [item for s in sel for item in (s.SubObjects or [s.Object.Shape])]
    if len(shapes)==1 and shapes[0].ShapeType=="Edge":
        return "辺の長さ   %.3f mm" % shapes[0].Length
    if len(shapes)==2:
        return "最短距離   %.3f mm" % shapes[0].distToShape(shapes[1])[0]
    raise ValueError("辺を1本、またはCtrlで頂点・辺・面・立体を2つ選択してください。")
