import FreeCAD as App
import Part
import MeshPart

V = App.Vector
dims = {"Part::Box": ("Length","Width","Height"), "Part::Cylinder": ("Radius","Height"),
        "Part::Sphere": ("Radius",)}

def bed_size():
    prefs=App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD")
    values=[prefs.GetFloat(k,180.0) for k in ("BedWidth","BedDepth")]
    return tuple(v if 1<=v<=10000 else 180.0 for v in values)

def bed_center():
    w,d=bed_size()
    return V(w/2,d/2,0)

def center(o):
    return o.Shape.BoundBox.Center

def shift(o, delta):
    p = o.Placement
    p.Base = p.Base + delta
    o.Placement = p

def rotate(o, axis, degrees):
    c = center(o)
    r = App.Rotation(axis, degrees)
    p = o.Placement
    p.Base = c + r.multVec(p.Base-c)
    p.Rotation = r.multiply(p.Rotation)
    o.Placement = p

def resize(o, values):
    if min(values) <= 0:
        raise ValueError("寸法は正の値にしてください")
    for key, value in zip(dims[o.TypeId], values):
        setattr(o, key, value/2 if key == "Radius" else value)

def make(doc, kind, values):
    o = doc.addObject(kind, "PrintPart")
    resize(o, values)
    doc.recompute()
    b = o.Shape.BoundBox
    shift(o, bed_center()-V(b.Center.x,b.Center.y,b.ZMin))
    return o

PROFILES={"正多角柱":("辺の数","外接円の直径","高さ"),"長円柱":("全長","幅","高さ")}

def profile_name(o):
    if o is not None and o.TypeId=="Part::Prism":
        return "正多角柱"
    if o is not None and o.TypeId=="Part::Feature" and hasattr(o,"PrintCADObround"):
        return "長円柱"

def profile_fields(name,o=None):
    if name=="正多角柱":
        values=(o.Polygon,o.Circumradius.Value*2,o.Height.Value) if o else (6,40,20)
    else:
        values=tuple(o.PrintCADObround) if o else (60,20,10)
    return [(k,v,.01) for k,v in zip(PROFILES[name],values)]

def resize_profile(o,values):
    a,b,h=values
    if min(values)<=0:
        raise ValueError("寸法は正の値にしてください。")
    if o.TypeId=="Part::Prism":
        o.Polygon,o.Circumradius,o.Height=int(a),b/2,h
        return
    if a<=b:
        raise ValueError("全長は幅より大きくしてください。同じ場合は円柱を使います。")
    r=b/2
    x=(a-b)/2
    p,q,s,t=V(-x,-r,0),V(x,-r,0),V(x,r,0),V(-x,r,0)
    wire=Part.Wire([Part.makeLine(p,q),Part.Arc(q,V(x+r,0,0),s).toShape(),
                    Part.makeLine(s,t),Part.Arc(t,V(-x-r,0,0),p).toShape()])
    shape=Part.Face(wire).extrude(V(0,0,h))
    shape.Placement=o.Placement
    o.Shape=shape
    o.PrintCADObround=V(a,b,h)

def make_profile(doc,name,values):
    o=doc.addObject("Part::Prism" if name=="正多角柱" else "Part::Feature","ProfileSolid")
    if name=="長円柱":
        o.addProperty("App::PropertyVector","PrintCADObround","PrintCAD","全長・幅・高さ（mm）",1)
    o.Label=name
    resize_profile(o,values)
    o.Placement=App.Placement(bed_center(),App.Rotation())
    doc.recompute()
    return o

def stretch(o, face, amount):
    n = face.normalAt(0,0)
    local = o.Placement.Rotation.inverted().multVec(n)
    i = max(range(3), key=lambda j: abs(local[j]))
    key = dims["Part::Box"][i]
    length = getattr(o,key).Value + amount
    if length <= 0:
        raise ValueError("縮めすぎです")
    setattr(o,key,length)
    if local[i] < 0:
        shift(o,n*amount)

def combine(a,b,cut):
    if cut and a.Shape.common(b.Shape).Volume < 1e-8:
        raise ValueError("立体が重なっていません")
    o = a.Document.addObject("Part::Cut" if cut else "Part::Fuse","Result")
    o.Base, o.Tool = a,b
    a.Visibility = b.Visibility = False
    return o

def hole(a, face, diameter, x,y):
    if not isinstance(face.Surface, Part.Plane):
        raise ValueError("平らな面を選択してください")
    n = face.normalAt(0,0)
    if abs(n.z)<0.999999:
        raise ValueError("水平な面を選択してください")
    b = a.Shape.BoundBox
    tool = a.Document.addObject("Part::Cylinder","Drill")
    tool.Radius, tool.Height = diameter/2,b.ZLength+2
    tool.Placement = App.Placement(V(b.Center.x+x,b.Center.y+y,b.ZMin-1),App.Rotation())
    a.Document.recompute()
    return combine(a,tool,True)

def inside(shape):
    b = shape.BoundBox
    w,d=bed_size()
    return min(b.XMin,b.YMin)>=-1e-5 and b.XMax<=w+1e-5 and b.YMax<=d+1e-5

def collisions(objects):
    """Positive-volume intersections only. Tangency does not count."""
    hits=[]
    solids=[]
    for obj in objects:
        if not obj.isValid() or obj.Shape.isNull() or not obj.Shape.isValid() or not obj.Shape.Solids:
            raise ValueError(f"{obj.Label} の形状を確認してください。")
        for solid in obj.Shape.Solids:
            b=solid.BoundBox
            for other,part,box in solids:
                if not b.intersect(box):
                    continue
                volume=solid.common(part).Volume
                if volume>1e-6:
                    hits.append((other.Label,obj.Label,volume))
                    if len(hits)==8:
                        return hits
            solids.append((obj,solid,b))
    return hits

def check_export(objects):
    if not objects:
        raise ValueError("印刷する部品を選択してください。")
    hits=collisions(objects)
    if hits:
        details="\n".join(f"{a} と {b}　{v:.6g} mm³" for a,b,v in hits)
        raise ValueError("重なった部品があります。位置を直すか「合体」してから出力してください。\n"+details)

def export(objects,path):
    check_export(objects)
    shape = Part.makeCompound([o.Shape for o in objects])
    mesh = MeshPart.meshFromShape(Shape=shape,LinearDeflection=0.05,
                                  AngularDeflection=0.25,Relative=False)
    if not mesh.CountFacets or not mesh.isSolid():
        raise ValueError("閉じたメッシュを生成できません。隣接する部品は個別に出力してください。")
    mesh.write(path)


def valid(obj):
    if not obj.isValid() or obj.Shape.isNull() or not obj.Shape.Solids or not obj.Shape.isValid():
        raise ValueError("加工に失敗しました。寸法・重なりを確認してください。")
