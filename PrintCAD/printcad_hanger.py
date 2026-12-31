"""Standalone hangers. The back of the spine faces +Y."""
import math
import Part
from FreeCAD import Vector as V

# Name, contact width, thickness, opening, return height
PRESETS=[("カバン",36,9,32,14),("ヘッドホン",65,8,40,10),
         ("鍵・小物",18,5,16,8),("ダブル",18,7,22,10),("連結",16,7,22,10)]


def soften(shape,edges,radius):
    if edges:
        for r in (radius,radius*.55):
            try:
                result=shape.makeFillet(r,edges)
                if result.isValid() and len(result.Solids)==1:
                    return result
            except (Part.OCCError,RuntimeError,ValueError):
                continue
    return shape


def box(w,y,z,d,h):
    return Part.makeBox(w,d,h,V(-w/2,y,z))


def mount(kind,depth,height,gap,t,w,drop,span,diameter):
    if kind in (0,1,2,5):
        from printcad_rack import hook
        return hook(0 if kind==5 else kind,depth,height,gap,t,w,drop,0,0,0,span,True)
    spine=box(w,0,0,t,span)
    if kind==4:
        if w<diameter+6 or span<45:
            raise ValueError("ネジ穴の周囲に余白が必要です。幅を広げ、長さを45 mm以上にしてください。")
        for z in (span-8,span-23):
            spine=spine.cut(Part.makeCylinder(diameter/2,t+2,V(0,-1,z),V(0,1,0)))
        return spine,box(w+40,t,0,10,span+10)
    # M6 bolt from below, captive nut inserted from the desk side.
    if w<17 or drop<24:
        raise ValueError("クランプは幅17 mm以上、差し込み24 mm以上が必要です。")
    jaw=max(t,9)
    upper=span+depth+2*gap
    body=spine.fuse(box(w,0,span,t,depth+2*gap)).fuse(box(w,0,upper,t+drop,t))
    lower=box(w,t,span-jaw,drop,jaw)
    y=t+drop-11
    pts=[V(6*math.cos(i*math.pi/3),y+6*math.sin(i*math.pi/3),span-5.4) for i in range(6)]
    socket=Part.Face(Part.makePolygon(pts+pts[:1])).extrude(V(0,0,6))
    lower=lower.cut(socket).cut(Part.makeCylinder(3.4,jaw+2,V(0,y,span-jaw-1)))
    return body.fuse(lower),box(w+40,t+gap,span+gap,drop+20,depth)


def arm(width,t,reach,lip,rounded,rib,s_curve,headphones):
    if s_curve:
        radius=reach/2
        center=V(-width/2,-radius,radius+t)
        def cylinder(r):
            return Part.makeCylinder(r,width,center,V(1,0,0))
        ring=cylinder(radius+t).cut(cylinder(radius))
        curved=ring.common(box(width,-reach-t,0,reach+2*t,radius+t)).fuse(
            box(width,-reach-t,radius+t,t,lip))
        if rounded:
            curved=soften(curved,[e for e in curved.Edges if e.BoundBox.XLength>width-.01
                                 and e.CenterOfMass.z>radius+t+lip-.01],min(t*.43,lip*.45))
        return curved
    # Short vertical tab gives the inside corner a real fillet before joining the spine.
    base=box(width,-reach-t,0,reach+2*t,t).fuse(box(width,0,t,t,reach/2))
    base=base.fuse(box(width,-reach-t,t,t,lip)).removeSplitter()
    if rounded:
        edges=[e for e in base.Edges if e.BoundBox.XLength>width-.01 and
               (abs(e.CenterOfMass.z-t)<.001 or abs(e.CenterOfMass.z-t-lip)<.001 and e.CenterOfMass.y<0
                or abs(e.CenterOfMass.z)<.001 and e.CenterOfMass.y<0)]
        base=base.makeFillet(min(t*.43,reach*.2,lip*.4),edges)
    if headphones:
        rise=min(lip*.6,width*.13)
        contact=width-2*min(t*.34,width*.2) if rounded else width
        r=contact**2/(8*rise)+rise/2
        inset=min(t*.43,reach*.2,lip*.4)+.25
        saddle=Part.makeCylinder(r,reach-2*inset,V(0,-reach+inset,t+rise-r),V(0,1,0))
        base=base.fuse(saddle.common(box(width,-reach,t-.5,reach,rise+1)))
    if rib:
        length=reach*.65
        pts=[V(-t/2,y,z) for y,z in ((-length,0),(0,0),(0,-length*.6))]
        base=base.fuse(Part.Face(Part.makePolygon(pts+pts[:1])).extrude(V(t,0,0)))
    return base


def vertical_s(depth,gap,t,width,lip,extra,rounded):
    """Point-symmetric profile: both seats and the solid centroid lie on Y=0."""
    r=depth/2+gap
    outer=r+t
    straight=lip+r+3+.35*t+extra
    diagonal=2*r+t
    low=outer
    high=low+2*straight+diagonal
    axis=V(1,0,0)
    center=V(-width/2,0,high)
    rail=Part.makeCylinder(depth/2,width+60,center-V(30,0,0),axis)
    arc=Part.makeCylinder(outer,width,center,axis).cut(Part.makeCylinder(r,width,center,axis))
    upper=arc.common(box(width,-outer,high,2*outer,outer))
    upper=upper.fuse(box(width,r,high-lip,t,lip))
    lower=upper.copy()
    lower.rotate(V(0,0,(high+low)/2),axis,180)
    # Miter offsets keep the 45 degree bridge as thick as the vertical legs.
    delta=t*(math.sqrt(2)-1)/2
    a,b=high-straight,low+straight
    outline=[(-outer,high),(-outer,a-delta),(r,b-delta),(r,low),
             (outer,low),(outer,b+delta),(-r,a+delta),(-r,high)]
    pts=[V(-width/2,y,z) for y,z in outline]
    bridge=Part.Face(Part.makePolygon(pts+pts[:1])).extrude(V(width,0,0))
    body=bridge.fuse(upper).fuse(lower).removeSplitter()
    if rounded:
        tips=[e for e in body.Edges if e.BoundBox.XLength>width-.01 and
              min(abs(e.CenterOfMass.z-high+lip),abs(e.CenterOfMass.z-low-lip))<.001]
        body=soften(body,tips,min(.43*t,.45*lip))
        bends=[e for e in body.Edges if e.BoundBox.XLength>width-.01 and
               b-delta-.001<=e.CenterOfMass.z<=a+delta+.001]
        body=soften(body,bends,min(t*.85,straight*.5))
        sides=[e for e in body.Edges if abs(abs(e.CenterOfMass.x)-width/2)<.001]
        body=soften(body,sides,min(t*.24,width*.18,lip*.25))
    if len(body.Solids)!=1:
        raise ValueError("吊り下げ部分が接続できません。")
    body=body.Solids[0]
    c=body.CenterOfMass
    if math.hypot(c.x,c.y)>.01:
        raise ValueError("重心がずれています。角丸を解除してください。")
    return body,rail


def build(kind,depth,height,gap,t,width,drop,reach,span,preset,lip,rib,rounded,count,spacing,diameter,extra=0):
    if kind==6:
        return vertical_s(depth,gap,t,width,lip,extra,rounded)
    count=2 if preset==3 else count if preset==4 else 1
    full=count*width+(count-1)*spacing
    curve=kind==5
    if t>width or span<=max(reach/2+t,lip+t)+3:
        raise ValueError("厚みを幅以下にし、掛け口に合わせて本体を長くしてください。")
    if kind==4 and span-23-diameter/2<=t+lip:
        raise ValueError("ネジを締められるように本体を長くしてください。")
    body,rail=mount(kind,depth,height,gap,t,full,drop,span,diameter)
    if rounded:
        body=body.removeSplitter()
        bounds=body.BoundBox
        edges=[]
        for edge in body.Edges:
            p=edge.CenterOfMass
            if edge.BoundBox.XLength<full-.01 or p.z<.01:
                continue
            # Keep the inner corners square so the rail still seats fully.
            if (kind in (0,5) and abs(p.z-(span+6-drop))<.01 or
                kind in (1,2,3,4) and (p.z>bounds.ZMax-.01 or p.y>bounds.YMax-.01) or
                kind in (1,2) and abs(p.z-(span+6+height/2-drop))<.01):
                edges.append(edge)
        body=soften(body,edges,min(t*.42,drop*.4))
    if curve:
        body=body.cut(box(full,0,0,t,reach/2+t))
    part=arm(width,t,reach,lip,rounded,rib,curve,preset==1)
    if rounded and count>1:
        part=part.removeSplitter()
        ends=[e for e in part.Edges if e.BoundBox.XLength<.001 and
              abs(abs(e.CenterOfMass.x)-width/2)<.001 and e.CenterOfMass.y<-reach]
        part=soften(part,ends,min(t*.26,width*.18,lip*.28))
    if rib and not curve:
        body=body.fuse(box(full,0,-reach*.39,t,reach*.39))
    for i in range(count):
        copy=part.copy()
        copy.translate(V((i-(count-1)/2)*(width+spacing),0,0))
        body=body.fuse(copy)
    if rounded:
        body=body.removeSplitter()
        edges=[e for e in body.Edges if e.BoundBox.XLength<.001 and
               abs(abs(e.CenterOfMass.x)-full/2)<.001]
        body=soften(body,edges,min(t*.26,width*.18,lip*.28))
    return body,rail
