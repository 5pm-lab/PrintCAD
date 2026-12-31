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
class Loft:
    group:int
    smooth:bool=True
    hollow:bool=False
    wall:float=2.
    floor:float=2.
    top_open:bool=True
    bottom_open:bool=False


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
    sides:int=0
    across_flats:bool=True
    start_angle:float=0.
    sweep:float=360.
    bore:float=0.
    loft:object=None
    anchors:tuple=()

    @property
    def workspace(self):
        return XZ if self.revolve else self.plane

    def items(self):
        if self.figures or self.shape is None:
            return self.figures
        # Older projects store only the combined faces.
        return tuple((face,False) for face in self.shape.Faces)

    def edited(self,index,delta=0j,angle=0,delete=False,size=None,anchor=None,parallel=None):
        items=list(self.items())
        shape,erase=items[index]
        if delete:
            items.pop(index)
        else:
            changed=moved(shape,delta)
            if size is not None:
                width,height=size
                box=changed.optimalBoundingBox(False)
                if min(width,height,box.XLength,box.YLength)<=0:
                    raise ValueError("幅と高さを正の値にしてください。")
                sx,sy=width/box.XLength,height/box.YLength
                center=box.Center
                if abs(sx-sy)<1e-7:
                    changed.scale(sx,center)
                else:
                    matrix=App.Matrix()
                    matrix.A11,matrix.A22=sx,sy
                    matrix.A14,matrix.A24=center.x*(1-sx),center.y*(1-sy)
                    # Keep straight sides and planar faces for downstream finishing.
                    if all(isinstance(e.Curve,Part.Line) for e in changed.Edges):
                        wires=[]
                        for wire in changed.Wires:
                            points=[matrix.multVec(v.Point) for v in wire.OrderedVertexes]
                            wires.append(Part.makePolygon(points+[points[0]]))
                        changed=Part.makeFace(wires,"Part::FaceMakerBullseye")
                    else:
                        changed=changed.transformGeometry(matrix)
                if not changed.isValid() or not changed.Faces:
                    raise ValueError("この寸法では図形が崩れます。寸法を確認してください。")
            if parallel is not None:
                lines=straight_directions(changed)
                if not lines:
                    raise ValueError("平行にする直線がありません。")
                angle=(parallel-lines[0]+90)%180-90
            if angle:
                changed.rotate(changed.BoundBox.Center,V(0,0,1),angle)
            items[index]=(changed,erase)
        links=[]
        for child,parent,xmode,x,ymode,y,center,bounds in self.anchors:
            if delete and index in (child,parent):
                continue
            if child==index and anchor is not None:
                continue
            if delete:
                child-=int(child>index)
                parent-=int(parent>index)
            elif child==index and delta:
                x+=delta.real*(-1 if xmode==1 else 1)
                y+=delta.imag*(-1 if ymode==1 else 1)
            links.append((child,parent,xmode,x,ymode,y,center,bounds))
        if anchor:
            links.append((index,*anchor))
        for child,parent,xmode,x,ymode,y,center,bounds in sorted(links):
            if not -1<=parent<child<len(items):
                raise ValueError("寸法の基準図形がありません。")
            ref=figure_bounds(items[parent][0]) if parent>=0 else bounds
            part,subtract=items[child]
            target=figure_bounds(part)
            dx=(x-axis_distance(ref,target,0,xmode,center))*(-1 if xmode==1 else 1)
            dy=(y-axis_distance(ref,target,2,ymode,center))*(-1 if ymode==1 else 1)
            if abs(dx)+abs(dy)>1e-7:
                items[child]=(moved(part,complex(dx,dy)),subtract)
        result=None
        for part,subtract in items:
            result=combine(result,part,subtract)
        return replace(self,shape=result,figures=tuple(items),anchors=tuple(links))

def straight_directions(shape):
    directions=[]
    for e in sorted(shape.Edges,key=lambda e:-e.Length):
        if isinstance(e.Curve,Part.Line):
            v=e.tangentAt(e.FirstParameter)
            angle=math.degrees(math.atan2(v.y,v.x))%180
            if not any(abs((angle-a+90)%180-90)<1e-6 for a in directions):
                directions.append(angle)
    return directions

def figure_bounds(shape):
    b=shape.optimalBoundingBox(False)
    return b.XMin,b.XMax,b.YMin,b.YMax

def axis_distance(ref,target,offset,mode,center):
    a,b=ref[offset:offset+2]
    c,d=target[offset:offset+2]
    if center:
        c=d=(c+d)/2
    return (c-a,b-d,(c+d-a-b)/2)[mode]

def plane_frame(face):
    right,up=face_axes(face)
    return App.Placement(face.CenterOfMass,App.Rotation(right,up,face.normalAt(0,0),"ZXY"))

def faceted_wire(wire,sides,flats,sweep):
    """Sweep an XZ outline between successive vertices of a regular polygon."""
    profile=[complex(abs(v.x),v.y) for v in wire.discretize(Deflection=.02)][:-1]
    if len(profile)<3 or len(profile)*sides>12000:
        raise ValueError("断面を簡単にするか、分割数を減らしてください。")
    if sum((p.conjugate()*q).imag for p,q in zip(profile,profile[1:]+profile[:1]))<0:
        profile.reverse()
    pitch=2*math.pi/sides
    scale=1/math.cos(pitch/2) if flats else 1
    angle=math.radians(sweep)
    count=int(math.floor(angle/pitch+1e-10))
    directions=[scale*complex(math.cos(i*pitch),math.sin(i*pitch)) for i in range(count+1)]
    if sweep==360:
        directions[-1]=directions[0]
    elif angle-count*pitch>1e-9:
        # Intersect the end ray with the last flat instead of stretching it.
        distance=scale*math.cos(pitch/2)/math.cos(angle-(count+.5)*pitch)
        directions.append(distance*complex(math.cos(angle),math.sin(angle)))
    rings=[[V(p.real*d.real,p.real*d.imag,p.imag) for p in profile] for d in directions]
    faces=[]
    def add(points):
        clean=[p for i,p in enumerate(points) if (p-points[i-1]).Length>1e-7]
        if len(clean)>=3:
            faces.append(Part.Face(Part.makePolygon(clean+[clean[0]])))
    for a,b in zip(rings,rings[1:]):
        for i in range(len(profile)):
            add([a[i-1],b[i-1],b[i],a[i]])
    if sweep<360:
        add(rings[0])
        add(rings[-1][::-1])
    shell=Part.makeShell(faces)
    if not shell.isClosed():
        raise ValueError("断面を閉じ、回転軸との接点を確認してください。")
    return Part.makeSolid(shell).removeSplitter()


def revolve_profile(shape,sides=0,across_flats=True,start_angle=0.,sweep=360.,bore=0.):
    b=shape.BoundBox
    if b.XMin < -1e-6 and b.XMax > 1e-6:
        raise ValueError("断面はZ軸の片側に描いてください。軸に接する辺は使えます。")
    if not 0<sweep<=360 or (sides and not 3<=sides<=128) or bore<0:
        raise ValueError("分割数と回転角度を確認してください。")
    solids=[]
    for face in shape.Faces:
        if sides:
            outer=face.OuterWire
            solid=faceted_wire(outer,sides,across_flats,sweep)
            for wire in face.Wires:
                if not wire.isSame(outer):
                    solid=solid.cut(faceted_wire(wire,sides,across_flats,sweep))
        else:
            section=face.copy()
            if b.XMax<=1e-6:
                section.rotate(V(),V(0,1,0),180)
            section.rotate(V(),V(1,0,0),90)
            solid=section.revolve(V(),V(0,0,1),sweep)
        if start_angle:
            solid.rotate(V(),V(0,0,1),start_angle)
        if solid.isNull() or not solid.Solids or not solid.isValid() or solid.Volume<=0:
            raise ValueError("回転できない断面です。軸への接し方や輪郭を確認してください。")
        solids.append(solid)
    result=merge(solids)
    if bore:
        result=result.cut(Part.makeCylinder(bore/2,b.YLength+2,V(0,0,b.YMin-1)))
        if result.isNull() or not result.Solids or not result.isValid():
            raise ValueError("中央の丸穴を小さくしてください。")
    return result


def section_indices(layers,layer):
    return [i for i,l in enumerate(layers) if l.loft and l.loft.group==layer.loft.group]

def section_solid(wires,ruled):
    tool=Part.makeLoft(wires,True,ruled)
    if not ruled and len(wires)==2:
        # A two-wire loft is straight. Sample the ruled transition at
        # smoothstep fractions, then interpolate at uniform heights.
        lo,hi=[w.CenterOfMass.z for w in wires]
        guides=[]
        for t in (.25,.75):
            z=lo+(hi-lo)*t*t*(3-2*t)
            slices=tool.slice(V(0,0,1),z)
            if len(slices)!=1 or not slices[0].isClosed():
                raise ValueError("曲面を補間できません。直線接続を試してください。")
            guide=slices[0]
            guide.translate(V(0,0,lo+(hi-lo)*t-z))
            guides.append(guide)
        tool=Part.makeLoft([wires[0],*guides,wires[-1]],True,False)
    if len(tool.Solids)!=1 or not tool.isValid() or tool.Volume<=1e-7:
        raise ValueError("断面が交差しています。形を近づけるか「直線」を試してください。")
    return tool.Solids[0]

def hollow_loft(outer,opt,lo,hi):
    wall=opt.wall
    floor=0 if opt.bottom_open else opt.floor
    lid=0 if opt.top_open else wall
    if wall<=0 or floor+lid>=hi-lo-1e-6:
        raise ValueError("底と天井が重なります。高さを増やすか、底厚・壁厚を減らしてください。")
    bounds=outer.optimalBoundingBox(False)
    caps=[f for f in outer.Faces if f.BoundBox.ZLength<1e-5 and
          min(abs(f.CenterOfMass.z-z) for z in (lo,hi))<1e-5]
    problem="この形では壁厚を確保できません。壁を薄くするか、断面の形をそろえてください。"
    if len(caps)!=2 or any(min(f.BoundBox.XLength,f.BoundBox.YLength)<=2*wall for f in caps):
        raise ValueError(problem)
    # Offset the sides in 3D, then close either end to its own axial depth.
    try:
        shell=outer.makeThickness(caps,-wall,.001,False,False,0,2)
        if not shell.isValid() or len(shell.Solids)!=1 or not 0<shell.Volume<outer.Volume:
            raise ValueError(problem)
        for z in (lo,hi):
            rings=[f for f in shell.Faces if f.BoundBox.ZLength<1e-5 and abs(f.CenterOfMass.z-z)<1e-5]
            if len(rings)!=1 or len(rings[0].Wires)!=2:
                raise ValueError(problem)
        for z,depth in ((lo,floor),(hi-lid,lid)):
            if depth:
                slab=Part.makeBox(bounds.XLength+2,bounds.YLength+2,depth,V(bounds.XMin-1,bounds.YMin-1,z))
                shell=shell.fuse(outer.common(slab)).removeSplitter()
        if len(shell.Solids)!=1 or not shell.isValid() or not 0<shell.Volume<outer.Volume-1e-6:
            raise ValueError(problem)
        return shell
    except Exception as exc:
        raise ValueError(problem) from exc

def loft_shape(sections):
    opt=sections[0].loft
    if len(sections)<2 or any(l.shape is None or len(l.shape.Faces)!=1 for l in sections):
        raise ValueError("各断面に、ひと続きの閉じた図形を1つ描いてください。")
    if any(b.z-a.z<.00999 for a,b in zip(sections,sections[1:])):
        raise ValueError("底面から上面へ、断面の高さを順に大きくしてください。")
    if any(l.plane is not sections[0].plane or l.loft!=opt or l.revolve or l.cut!=sections[0].cut for l in sections):
        raise ValueError("各断面の加工の種類と作図面をそろえてください。")
    tracks=[]
    for l in sections:
        face=l.shape.Faces[0]
        outside=face.OuterWire
        holes=[w for w in face.Wires if not w.isSame(outside)]
        if opt.hollow and holes:
            raise ValueError("壁厚でくり抜くときは穴を消してください。貫通穴を使う場合は「くり抜く」をオフにします。")
        if not tracks:
            tracks=[[] for _ in range(1+len(holes))]
        if len(holes)!=len(tracks)-1:
            raise ValueError("各断面の穴の数をそろえてください。穴は近い中心どうしでつなぎます。")
        for i,path in enumerate(tracks):
            if i==0:
                wire=outside.copy()
            else:
                if path:
                    last=path[-1].CenterOfMass
                    holes.sort(key=lambda w:(w.CenterOfMass-last).Length)
                wire=holes.pop(0).copy()
                wire.reverse()
            wire.translate(V(0,0,l.z))
            path.append(wire)
    try:
        result=section_solid(tracks[0],not opt.smooth)
        if opt.hollow:
            return hollow_loft(result,opt,sections[0].z,sections[-1].z)
        for i,path in enumerate(tracks[1:],1):
            cutter=section_solid(path,not opt.smooth)
            before=result.Volume
            result=result.cut(cutter)
            if (not result.isValid() or len(result.Solids)!=1 or
                abs(before-result.Volume-cutter.Volume)>max(1e-5,cutter.Volume*1e-5)):
                raise ValueError("穴が外周や他の穴に重なります。位置や大きさを調整してください。")
        return result
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("断面をつなげません。輪郭を簡単にするか、直線接続を試してください。") from exc

class PreviewCache:
    """Bounded to the editor. Layer instances are immutable undo snapshots."""
    def __init__(self):
        self.entries={}
        self.hits=0

    def build(self,base,layers):
        self.entries={i:v for i,v in self.entries.items() if i<len(layers)}
        return build(base,layers,self)

def build(base,layers,cache=None):
    result=base
    for index,layer in enumerate(layers):
        if layer.loft:
            indices=section_indices(layers,layer)
            if index!=indices[0]:
                continue
            group=tuple(layers[i] for i in indices)
        elif layer.shape is None:
            continue
        else:
            group=(layer,)
        previous=result
        entry=cache.entries.get(index) if cache else None
        reusable=(entry and len(group)==len(entry[0]) and all(a is b for a,b in zip(group,entry[0])))
        if reusable:
            cache.hits+=1
            if previous is entry[1]:
                result=entry[3]
                continue
            tool=entry[2]
        elif layer.loft:
            tool=loft_shape(group)
        elif layer.revolve:
            tool=revolve_profile(layer.shape,layer.sides,layer.across_flats,layer.start_angle,layer.sweep,layer.bore)
            tool.translate(V(0,0,layer.z))
        else:
            # Cuts start at the specified plane and run downwards.
            tool=merge([f.extrude(V(0,0,layer.height)) for f in layer.shape.Faces])
            tool=tool.copy()
            tool.translate(V(0,0,layer.z-(layer.height if layer.cut else 0)))
        if not reusable and layer.plane is not None:
            tool=transformed(tool,plane_frame(layer.plane))
        if layer.cut:
            if result is None or result.common(tool).Volume<1e-8:
                raise ValueError(layer.name+" が立体と重なりません。開始高さと深さを確認してください。")
            result=result.cut(tool).removeSplitter()
        else:
            result=merge([result,tool])
        if result.isNull() or not result.Solids or not result.isValid():
            raise ValueError("立体を作れません。線の接触や削る深さを確認してください。")
        if cache:
            cache.entries[index]=(group,previous,tool,result)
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
            anchors={str(i):l.anchors for i,l in enumerate(self.layers) if l.anchors},
            lofts={str(i):vars(l.loft) for i,l in enumerate(self.layers) if l.loft},
            revolutions=[i for i,l in enumerate(self.layers) if l.revolve],
            turn_settings={str(i):[l.sides,l.across_flats,l.start_angle,l.sweep,l.bore]
                           for i,l in enumerate(self.layers) if l.revolve},
            figures=[[[dump(s),cut] for s,cut in l.figures] for l in self.layers],
            planes=[dump(f) for f in planes.values()],layers=rows)

    def read_data(self,data):
        planes=[load(s).Faces[0] for s in data.get("planes",[])]
        self.layers=[Layer(name,h,z,cut,load(s),planes[ref[0]] if ref else None)
                     for name,h,z,cut,s,*ref in data["layers"]]
        for key,links in data.get("anchors",{}).items():
            i=int(key)
            self.layers[i]=replace(self.layers[i],anchors=tuple(tuple(link) for link in links))
        for key,values in data.get("lofts",{}).items():
            i=int(key)
            self.layers[i]=replace(self.layers[i],loft=Loft(**values))
        for i in data.get("revolutions",[]):
            sides,flats,start,sweep,bore=data.get("turn_settings",{}).get(str(i),[0,True,0,360,0])
            self.layers[i]=replace(self.layers[i],revolve=True,sides=sides,across_flats=flats,
                                   start_angle=start,sweep=sweep,bore=bore)
        for i,items in enumerate(data.get("figures",[])):
            self.layers[i]=replace(self.layers[i],figures=tuple((load(s),cut) for s,cut in items))
        self.base=load(data["base"])
        self.face=load(data["face"])
