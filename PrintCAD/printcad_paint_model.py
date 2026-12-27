"""Planar paint operations. Keep native BREP layers in an ordinary Part feature."""
import json
import math
from dataclasses import dataclass,replace
import FreeCAD as App
from printcad_core import bed_center
import Part
from printcad_tools import face_axes

V=App.Vector
XZ=object()

def vec(p):
    return V(p.real,p.imag,0)

def polygon(points):
    return Part.Face(Part.makePolygon([vec(p) for p in points+[points[0]]]))

def arc_info(a,b,via):
    """Circle through a, via, b with a signed sweep through the third point."""
    if min(abs(a-b),abs(via-a),abs(via-b))<1e-6:
        raise ValueError("3点を別々の位置に置いてください。")
    z=(via-a)/(b-a)
    if abs(z.imag)<1e-7:
        raise ValueError("3点目を直線から離してください。")
    center=a+(b-a)*complex(.5,(abs(z)**2-z.real)/(2*z.imag))
    radius=abs(a-center)
    end=(b-center)/(a-center)
    sweep=math.atan2(end.imag,end.real)
    if sweep*z.imag>0:
        sweep-=math.copysign(2*math.pi,sweep)
    return center,radius,sweep


def arc_points(a,b,via):
    center,r,sweep=arc_info(a,b,via)
    count=max(12,min(240,math.ceil(abs(sweep)*math.sqrt(r/.04))))
    return [center+(a-center)*complex(math.cos(sweep*i/count),math.sin(sweep*i/count))
            for i in range(count+1)]


def profile_edge(a,b,via):
    if via is None:
        return Part.makeLine(vec(a),vec(b))
    arc_info(a,b,via)
    return Part.Arc(vec(a),vec(via),vec(b)).toShape()


def arc_strip(a,b,via,width):
    center,r,_=arc_info(a,b,via)
    if r<=width/2+1e-6:
        raise ValueError("半径に対して線幅が太すぎます。線幅を小さくしてください。")
    def offset(p,delta):
        return p+(p-center)*(delta/r)
    u,v,w=[offset(p,width/2) for p in (a,via,b)]
    x,y,z=[offset(p,-width/2) for p in (a,via,b)]
    return Part.Face(Part.Wire([profile_edge(u,w,v),profile_edge(w,z,None),
                                profile_edge(z,x,y),profile_edge(x,u,None)]))


def closed_profile(vertices,bends,last=None):
    edges=[profile_edge(a,b,c) for a,b,c in zip(vertices,vertices[1:]+vertices[:1],bends+[last])]
    face=Part.Face(Part.Wire(edges))
    if not face.isValid() or face.Area<1e-8:
        raise ValueError("辺が交差しています。右クリックで頂点を戻してください。")
    return face


def rect(a,b):
    if abs(a.real-b.real)<1e-6 or abs(a.imag-b.imag)<1e-6:
        raise ValueError("対角の2点を離してください。")
    return polygon([a,complex(b.real,a.imag),b,complex(a.real,b.imag)])

def circle(a,b):
    if abs(b-a)<1e-6:
        raise ValueError("中心から外へドラッグしてください。")
    return Part.Face(Part.Wire([Part.makeCircle(abs(b-a),vec(a))]))

def wall(a,b,width,side,rounded=False):
    if abs(b-a)<1e-6:
        raise ValueError("線の終点までドラッグしてください。")
    t=(b-a)/abs(b-a)
    n=t*1j*width
    if rounded:
        # Exact semicircles also form the outer fillet when two strokes meet.
        a+=n*side/2
        b+=n*side/2
        r=n/2
        cap=t*width/2
        return Part.Face(Part.Wire([
            Part.makeLine(vec(a-r),vec(b-r)),
            Part.Arc(vec(b-r),vec(b+cap),vec(b+r)).toShape(),
            Part.makeLine(vec(b+r),vec(a+r)),
            Part.Arc(vec(a+r),vec(a-cap),vec(a-r)).toShape()]))
    # Standalone lines retain their square end caps.
    start=a-t*width/2+n*(side-1)/2
    end=b+t*width/2+n*(side-1)/2
    return polygon([start,end,end+n,start+n])

def joined_wall(points,width,side,rounded,round_join=None):
    """Flat internal ends plus an outer join. Overlap trims the inside corner."""
    if round_join is None:
        round_join=rounded
    if len(points)==2:
        return wall(*points,width,side,rounded)
    closed=abs(points[0]-points[-1])<1e-6
    edges=[b-a for a,b in zip(points,points[1:])]
    if min(map(abs,edges))<1e-6:
        raise ValueError("線の終点までドラッグしてください。")
    directions=[e/abs(e) for e in edges]
    pieces=[]
    half=width/2
    for i,t in enumerate(directions):
        a,b=points[i:i+2]
        n=t*1j*half
        a+=n*side
        b+=n*side
        for end,sign,outer in ((a,-1,i==0),(b,1,i==len(edges)-1)):
            if not closed and outer:
                if rounded:
                    r=sign*n
                    pieces.append(Part.Face(Part.Wire([
                        Part.Arc(vec(end-r),vec(end+sign*t*half),vec(end+r)).toShape(),
                        Part.makeLine(vec(end+r),vec(end-r))])))
                elif sign<0:
                    a-=t*half
                else:
                    b+=t*half
        pieces.append(polygon([a-n,b-n,b+n,a+n]))
        if i==0 and not closed:
            continue
        prev=directions[i-1]
        turn=(prev.conjugate()*t).imag
        if abs(turn)<1e-8:
            continue
        offset=half*(side-1 if turn>0 else side+1)
        if not offset:
            continue
        center=points[i]
        u,v=prev*1j*offset,t*1j*offset
        # Orient every patch counterclockwise so OCC can remove internal seams.
        if turn<0:
            u,v=v,u
        left,right=center+u,center+v
        if round_join:
            mid=center+(u+v)*abs(offset)/abs(u+v)
            pieces.append(Part.Face(Part.Wire([
                Part.makeLine(vec(center),vec(left)),
                Part.Arc(vec(left),vec(mid),vec(right)).toShape(),
                Part.makeLine(vec(right),vec(center))])))
        else:
            # Limit the miter to three offset lengths, bevel sharper returns.
            corners=[center,left]
            if abs(u+v)*3>=2*abs(offset):
                corners.append(center+2*offset*offset/(u+v).conjugate())
            pieces.append(polygon(corners+[right]))
    return merge(pieces)

def mirrored(shape,axes):
    for flag,normal in ((1,V(1,0,0)),(2,V(0,1,0))):
        if axes & flag:
            shape=merge([shape,shape.mirror(V(0,0,0),normal)])
    return shape

def sample_wall(layers,p):
    """Measure the filled span perpendicular to the nearest wall boundary."""
    v=vec(p)
    probe=Part.Vertex(v)
    for layer in reversed(layers):
        if layer.cut or layer.shape is None:
            continue
        for face in layer.shape.Faces:
            if not face.isInside(v,1e-6,True):
                continue
            edge=min(face.Edges,key=lambda e:probe.distToShape(e)[0])
            near=probe.distToShape(edge)[1][0][1]
            t=edge.tangentAt(edge.Curve.parameter(near))
            n=V(-t.y,t.x,0)*(face.BoundBox.DiagonalLength+1)
            for segment in Part.makeLine(v-n,v+n).common(face).Edges:
                if probe.distToShape(segment)[0]<1e-6 and segment.Length>.001:
                    return segment.Length,layer.height
    raise ValueError("読み取る壁の中央付近をクリックしてください。")

def merge(shapes):
    items=[s for s in shapes if s is not None and not s.isNull()]
    if not items:
        return None
    if len(items)==1:
        return items[0]
    return items[0].fuse(items[1:]).removeSplitter()

def combine(old,new,erase):
    if not erase:
        result=merge([old,new])
    elif old is None:
        return None
    else:
        result=old.cut(new).removeSplitter()
    if result is None or result.isNull() or not result.Faces:
        return None
    if not result.isValid():
        raise ValueError("境界が重なっています。位置を少しずらしてください。")
    return result

def guide_regions(segments,contour):
    """Split a temporary surrounding face. Ignore its unbounded outside cell."""
    edges=[Part.makeLine(vec(a),vec(b)) for a,b in segments if abs(a-b)>1e-6]
    if contour is not None:
        edges.extend(contour.Edges)
    if not edges:
        return []
    bounds=Part.makeCompound(edges).BoundBox
    pad=max(1.,bounds.DiagonalLength*.05)
    left=bounds.XMin-pad
    frame=Part.makePlane(bounds.XLength+2*pad,bounds.YLength+2*pad,
                         V(left,bounds.YMin-pad,0))
    split,_=frame.generalFuse(edges)
    return [f for f in split.Faces if f.BoundBox.XMin>left+pad/2 and f.Area>1e-8
            and f.isValid()]


def pixels(cells,step):
    # Coalesce each run, then combine matching runs in adjacent rows.
    rows={}
    for x,y in cells:
        rows.setdefault(y,[]).append(x)
    runs={}
    for y,xs in sorted(rows.items()):
        xs.sort()
        start=last=xs[0]
        for x in xs[1:]+[xs[-1]+2]:
            if x!=last+1:
                spans=runs.setdefault((start,last+1),[])
                if spans and spans[-1][1]==y:
                    spans[-1][1]+=1
                else:
                    spans.append([y,y+1])
                start=x
            last=x
    return merge([rect(complex(x,y)*step,complex(u,v)*step)
                  for (x,u),ranges in runs.items() for y,v in ranges])

def fill(shape,p):
    if shape is not None:
        possible=[Part.Face(w) for f in shape.Faces for w in f.Wires if not w.isSame(f.OuterWire)]
        matches=[f for f in possible if f.isInside(vec(p),1e-6,True)]
        if matches:
            return min(matches,key=lambda f:f.Area)
    raise ValueError("このレイヤーの線で囲まれた空白をクリックしてください。")

def moved(shape,delta):
    s=shape.copy()
    s.translate(vec(delta))
    return s

def region(shape,a,b,delta=None,copy=False):
    box=rect(a,b)
    if shape is None:
        raise ValueError("先に範囲を描いてください。")
    selected=shape.common(box)
    if not selected.Faces:
        raise ValueError("塗った部分を囲んでください。")
    rest=shape if copy else combine(shape,box,True)
    return rest if delta is None else combine(rest,moved(selected,delta),False)

@dataclass(frozen=True)
class Layer:
    name:str
    height:float=2.
    z:float=0.
    cut:bool=False
    shape:object=None
    plane:object=None
    figures:tuple=()
    revolve:bool=False

    @property
    def workspace(self):
        return XZ if self.revolve else self.plane

    def items(self):
        if self.figures or self.shape is None:
            return self.figures
        # Older projects store only the combined faces.
        return tuple((face,False) for face in self.shape.Faces)

    def edited(self,index,delta=0j,angle=0,delete=False):
        items=list(self.items())
        shape,erase=items[index]
        if delete:
            items.pop(index)
        else:
            changed=moved(shape,delta)
            if angle:
                changed.rotate(changed.BoundBox.Center,V(0,0,1),angle)
            items[index]=(changed,erase)
        result=None
        for part,subtract in items:
            result=combine(result,part,subtract)
        return replace(self,shape=result,figures=tuple(items))

def plane_frame(face):
    right,up=face_axes(face)
    return App.Placement(face.CenterOfMass,App.Rotation(right,up,face.normalAt(0,0),"ZXY"))

def revolve_profile(shape):
    b=shape.BoundBox
    if b.XMin < -1e-6 and b.XMax > 1e-6:
        raise ValueError("断面はZ軸の片側に描いてください。軸に接する辺は使えます。")
    solids=[]
    for face in shape.Faces:
        section=face.copy()
        section.rotate(V(),V(1,0,0),90)
        solid=section.revolve(V(),V(0,0,1),360)
        if solid.isNull() or not solid.Solids or not solid.isValid() or solid.Volume<=0:
            raise ValueError("回転できない断面です。軸への接し方や輪郭を確認してください。")
        solids.append(solid)
    return merge(solids)


def build(base,layers):
    result=base
    for layer in layers:
        if layer.shape is None:
            continue
        if layer.revolve:
            tool=revolve_profile(layer.shape)
            tool.translate(V(0,0,layer.z))
        else:
            # Cuts start at the specified plane and run downwards.
            tool=merge([f.extrude(V(0,0,layer.height)) for f in layer.shape.Faces])
            tool=tool.copy()
            tool.translate(V(0,0,layer.z-(layer.height if layer.cut else 0)))
        if layer.plane is not None:
            tool=transformed(tool,plane_frame(layer.plane))
        if layer.cut:
            if result is None or result.common(tool).Volume<1e-8:
                raise ValueError(layer.name+" が立体と重なりません。開始高さと深さを確認してください。")
            result=result.cut(tool).removeSplitter()
        else:
            result=merge([result,tool])
        if result.isNull() or not result.Solids or not result.isValid():
            raise ValueError("立体を作れません。線の接触や削る深さを確認してください。")
    return result

def dump(shape):
    return shape.exportBrepToString() if shape is not None else ""

def load(data):
    if not data:
        return None
    shape=Part.Shape()
    shape.importBrepFromString(data,False)
    return shape

def transformed(shape,placement):
    s=shape.copy()
    s.Placement=placement.multiply(s.Placement)
    return s

class Project:
    def __init__(self,selection,reopen=False):
        self.layers=[Layer("レイヤー 1")]
        self.base=self.face=self.target=self.source=None
        self.frame=App.Placement()
        if not selection:
            self.frame.Base=bed_center()
            return
        if len(selection)!=1:
            raise ValueError("作図する面を1つだけ選んでください。")
        sel=selection[0]
        obj=sel.Object
        if (reopen or not sel.SubElementNames) and hasattr(obj,"PaintData"):
            data=json.loads(obj.PaintData)
            self.read_data(data)
            self.frame=obj.Placement.multiply(obj.PaintFrame)
            self.target=obj
        elif len(sel.SubObjects)==1 and isinstance(getattr(sel.SubObjects[0],"Surface",None),Part.Plane):
            face=sel.SubObjects[0]
            if not obj.Shape.Solids:
                raise ValueError("立体の平面を選択してください。")
            right,up=face_axes(face)
            self.frame=App.Placement(face.CenterOfMass,App.Rotation(right,up,face.normalAt(0,0),"ZXY"))
            self.base=transformed(obj.Shape,self.frame.inverse())
            self.face=transformed(face,self.frame.inverse())
            self.source=obj
        else:
            raise ValueError("新規作成は選択を解除、追加作図は平面、再編集はペイント立体全体を選んでください。")

    def save(self,doc,result):
        if self.target is None:
            obj=doc.addObject("Part::Feature","PaintSketch")
            obj.Label="ペイントスケッチ"
            obj.addProperty("App::PropertyString","PaintData","PrintCAD")
            obj.addProperty("App::PropertyPlacement","PaintFrame","PrintCAD")
            for key in ("PaintData","PaintFrame"):
                obj.setEditorMode(key,2)
        else:
            obj=self.target
        obj.Shape=transformed(result,self.frame)
        obj.PaintFrame=obj.Placement.inverse().multiply(self.frame)
        obj.PaintData=json.dumps(self.data(),ensure_ascii=False)
        if self.source is not None:
            self.source.Visibility=False
        doc.recompute()
        return obj

    def data(self):
        planes={id(l.plane):l.plane for l in self.layers if l.plane is not None}
        keys=list(planes)
        rows=[[l.name,l.height,l.z,l.cut,dump(l.shape)]+
              ([keys.index(id(l.plane))] if l.plane is not None else []) for l in self.layers]
        return dict(base=dump(self.base),face=dump(self.face),
            revolutions=[i for i,l in enumerate(self.layers) if l.revolve],
            figures=[[[dump(s),cut] for s,cut in l.figures] for l in self.layers],
            planes=[dump(f) for f in planes.values()],layers=rows)

    def read_data(self,data):
        planes=[load(s).Faces[0] for s in data.get("planes",[])]
        self.layers=[Layer(name,h,z,cut,load(s),planes[ref[0]] if ref else None)
                     for name,h,z,cut,s,*ref in data["layers"]]
        for i in data.get("revolutions",[]):
            self.layers[i]=replace(self.layers[i],revolve=True)
        for i,items in enumerate(data.get("figures",[])):
            self.layers[i]=replace(self.layers[i],figures=tuple((load(s),cut) for s,cut in items))
        self.base=load(data["base"])
        self.face=load(data["face"])
