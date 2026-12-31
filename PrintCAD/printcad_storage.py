"""Size rectangular storage from usable space, independently of preview objects."""
import math
from dataclasses import dataclass
import Part
from printcad_core import V,bed_size
from printcad_stack import Stack,block,moved,check


@dataclass(frozen=True)
class Plan:
    cols:int
    rows:int
    levels:int
    boxes:int
    count:int
    a:float
    b:float
    height:float
    x:float
    y:float
    z:float
    fits:bool
    turned:bool


def plans(size,qty,wall,space,above,divider,rotate,layers,mode,bed):
    """Uniform upright items. Rank fitting grids first, allowing repeated boxes."""
    a,b,h=size
    border=wall+(1.6 if mode==1 else 0)
    opts=[]
    for turn in range(2 if rotate and a!=b else 1):
        u,v=(b,a) if turn else (a,b)
        for levels in range(1,min(layers,qty)+1):
            slots=math.ceil(qty/levels)
            for cols in range(1,slots+1):
                x=2*border+cols*(u+2*space)+(cols-1)*divider
                rows=math.ceil(slots/cols)
                maxrows=math.floor((bed[1]-2*border+divider+1e-7)/(v+2*space+divider))
                for n in sorted({rows,min(maxrows,rows)}):
                    if n<1:
                        continue
                    y=2*border+n*(v+2*space)+(n-1)*divider
                    fits=x<=bed[0]+1e-7 and y<=bed[1]+1e-7
                    boxes=math.ceil(qty/(n*cols*levels))
                    if boxes>1 and not fits:
                        continue
                    qty_one=math.ceil(qty/boxes)
                    if (n-1)*cols*levels>=qty_one or (levels-1)*n*cols>=qty_one:
                        continue
                    z=wall+h*levels+above+(wall if mode<0 else max(2.,wall))
                    opts.append(Plan(cols,n,levels,boxes,qty_one,u,v,h,x,y,z,fits,bool(turn)))
    def rank(p):
        return (not p.fits,p.boxes,p.cols*p.rows*p.levels-p.count,
                max(p.x/bed[0],p.y/bed[1]),p.x*p.y,p.turned)
    opts.sort(key=rank)
    # Keep a compact, a wide and a deep alternative, then fill remaining slots.
    out=[]
    for p in opts:
        key=(p.x>p.y,p.levels,p.boxes,p.fits)
        if not any((q.x>q.y,q.levels,q.boxes,q.fits)==key for q in out):
            out.append(p)
    for p in opts:
        if not any((p.x,p.y,p.z)==(q.x,q.y,q.z) for q in out):
            out.append(p)
        if len(out)>=6:
            break
    return sorted(out,key=rank)[:6]


def plain(x,y,h,t,g):
    if min(x,y)<=4*t+2*g or h<=2*t:
        raise ValueError("箱を大きくするか、肉厚・蓋のすき間を小さくしてください。")
    def rect(k,z,height):
        return block(k,k,z,x-2*k,y-2*k,height)
    body=rect(0,0,h).cut(rect(t,t,h))
    lip=rect(t+g,h-t,t).cut(rect(2*t+g,h-t-1,t+2))
    return body,rect(0,h,t).fuse(lip).removeSplitter()


def build(p,t,g,space,divider,mode,kind,ratio=1.,push=False):
    x,y,h=p.x,p.y,p.z
    if mode<0:
        body,lid=plain(x,y,h,t,g)
    else:
        model=Stack((x,y,h,t,g),mode)
        body,lid=model.body,model.lid
    border=t+(1.6 if mode==1 else 0)
    floor=t+(2 if mode>=0 else 0)
    width,depth=p.a+2*space,p.b+2*space
    divh=p.height*p.levels*ratio
    if divider and p.cols*p.rows>1:
        bars=[block(border+i*(width+divider)-divider,border,floor,divider,y-2*border,divh)
              for i in range(1,p.cols)]
        bars.extend(block(border,border+j*(depth+divider)-divider,floor,x-2*border,divider,divh)
                    for j in range(1,p.rows))
        body=check(body.fuse(tuple(bars)).removeSplitter())
    if kind==1:
        item=Part.makeCylinder(p.a/2,p.height,V(p.a/2,p.b/2,0))
    elif kind==2:
        pts=[V(p.a/2*(1+math.cos(i*math.pi/3)),p.b/2+p.a/2*math.sin(i*math.pi/3),0) for i in range(6)]
        item=Part.Face(Part.makePolygon(pts+[pts[0]])).extrude(V(0,0,p.height))
    else:
        item=block(0,0,0,p.a,p.b,p.height)
    items=[]
    cuts=[]
    for i in range(p.count):
        u=border+space+(i%p.cols)*(width+divider)
        v=border+space+((i//p.cols)%p.rows)*(depth+divider)
        z=floor+(i//(p.rows*p.cols))*p.height
        items.append(moved(item,u,v,z))
        if push and z==floor:
            cuts.append(Part.makeCylinder(min(6,p.a*.28,p.b*.28),t+2,V(u+p.a/2,v+p.b/2,-1)))
    if cuts:
        body=check(body.cut(tuple(cuts)).removeSplitter())
    return check(body),check(lid),Part.makeCompound(items)


def printing(body,lid,mode):
    cap=lid.copy()
    if mode!=2:
        cap.rotate(V(),V(1,0,0),180)
    w,d=bed_size()
    b=body.BoundBox
    along=b.XLength<=b.YLength
    dx,dy=(b.XLength+4,0) if along else (0,b.YLength+4)
    x,y=(w-dx-b.XLength)/2,(d-dy-b.YLength)/2
    bb=cap.BoundBox
    return moved(body,x,y),moved(cap,x+dx-bb.XMin,y+dy-bb.YMin,-bb.ZMin)
