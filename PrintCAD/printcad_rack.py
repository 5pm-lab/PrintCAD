"""Gridfinity feet, matching sockets and over-rail storage. All dimensions in mm."""
import math
import Part
from FreeCAD import Vector as V

TOOLS=("グリッドケース","ベースプレート","基本フック","フック付き収納")
PITCH=42


def recommend(w,d,h,qty,wall,divider):
    # 1 mm handling allowance on each side of each item.
    def cells(n,size):
        return math.ceil((n*(size+2)+(n-1)*divider+2*wall+.5)/PITCH)
    candidates=[]
    for a,b in ((w,d),(d,w)):
        for cols in range(1,qty+1):
            rows=math.ceil(qty/cols)
            x,y=cells(cols,a),cells(rows,b)
            candidates.append((x*y,max(x,y),cols*rows,x,y,cols,rows,a,b))
    _,_,_,x,y,c,r,a,b=min(candidates)
    return x,y,math.ceil((h+9)/7),c,r,a,b


def rounded(w,d,h,r,z=0):
    box=Part.makeBox(w,d,h,V(-w/2,-d/2,z))
    return box.makeFillet(r,[e for e in box.Edges if e.BoundBox.ZLength>0])


def loft(sections):
    wires=[]
    for w,d,r,z in sections:
        s=rounded(w,d,1,r,z)
        wires.append(min(s.Faces,key=lambda f:f.CenterOfMass.z).OuterWire)
    return Part.makeLoft(wires,True,True)


def cells(shape,n,m):
    copies=[]
    for i in range(n):
        for j in range(m):
            s=shape.copy()
            s.translate(V((i-(n-1)/2)*PITCH,(j-(m-1)/2)*PITCH,0))
            copies.append(s)
    return Part.makeCompound(copies)


def grid(n,m,plate,magnet,screw,border=(0,0,0,0)):
    # Concentric corner centres at +/-17. Socket clears the foot on each slope.
    if plate:
        floor=2.8 if magnet or screw else 1.2
        left,right,front,back=border
        outer=Part.makeBox(n*42+left+right,m*42+front+back,floor+4.6,V(-21*n-left,-21*m-front,0))
        socket=loft([(a,a,(a-34)/2,floor+z) for a,z in
                     [(36.2,0),(37.8,.8),(37.8,2.55),(41.94,4.62)]])
        body=outer.cut(cells(socket,n,m))
    else:
        floor=0
        foot=loft([(a,a,(a-34)/2,z) for a,z in
                   [(35.6,0),(37.2,.8),(37.2,2.6),(41.5,4.75)]])
        body=cells(foot,n,m)
    holes=[]
    for x in (-13,13):
        for y in (-13,13):
            if magnet:
                holes.append(Part.makeCylinder(3.1,2.3,V(x,y,floor-2.15 if plate else -.15)))
            if screw:
                holes.append(Part.makeCylinder(1.7 if plate else 1.5,floor+.3 if plate else 5.7,V(x,y,-.15)))
    if holes:
        cutter=holes[0].multiFuse(holes[1:]) if magnet and screw else Part.makeCompound(holes)
        body=body.cut(cells(cutter,n,m))
    return body


def container(w,d,h,wall,base,cols,rows,rim,label,notch):
    iw,idp=w-2*wall,d-2*wall
    if min(iw/cols,idp/rows,h-base)<7:
        raise ValueError("区画が狭すぎます。仕切りを減らすか、ケースを大きくしてください。")
    body=rounded(w,d,h-base,3.75,base)
    cavity=rounded(iw,idp,h+1,max(.6,3.75-wall),base+2.25)
    body=body.cut(cavity)
    for count,length,axis in ((cols,iw,0),(rows,idp,1)):
        for i in range(1,count):
            p=(length+1.6)*i/count-length/2-1.6
            size,pos=((1.6,idp+.4),(p,-idp/2-.2)) if axis==0 else ((iw+.4,1.6),(-iw/2-.2,p))
            body=body.fuse(Part.makeBox(*size,h-base-2.5,V(*pos,base+2)))
    if label:
        # Sloped writing ledge on the rear wall.
        if idp<24 or h-base<13:
            raise ValueError("ラベル棚には高さと奥行きが必要です。")
        back=idp/2+.2
        pts=[V(-iw/2,y,z) for y,z in [(back,h-1),(back-9,h-1),(back,h-10)]]
        body=body.fuse(Part.Face(Part.makePolygon(pts+pts[:1])).extrude(V(iw,0,0)))
    if rim:
        # Seat the next foot at z=h. Keep the top clear of its second taper.
        sections=[(w-2*a,d-2*a,max(.6,3.75-a),h+z)
                  for a,z in [(3,-.1),(2.65,0),(1.85,.8),(1.85,2.55),(.5,3.9)]]
        lip=rounded(w,d,3.8,3.75,h).cut(loft(sections))
        body=body.fuse(lip)
    if notch:
        body=body.cut(Part.makeCylinder(min(12,w*.29,(h-base-3)*.8),wall+2,
                                        V(0,-d/2-1,h+(3.8 if rim else 0)),V(0,1,0)))
    return body


def hook(kind,depth,height,gap,t,width,drop,reach,style,back,top,attached):
    # Y points toward the rail. The front leg overlaps the container's rear wall.
    a=depth/2+gap
    y=back+t+a
    z=top+6
    x=-width/2
    def bar(y0,z0,dy,dz):
        return Part.makeBox(width,dy,dz,V(x,y0,z0))
    if kind==0:
        pos=V(x,y,z)
        ring=Part.makeCylinder(a+t,width,pos,V(1,0,0)).cut(Part.makeCylinder(a,width,pos,V(1,0,0)))
        cap=ring.common(bar(back,z,2*(a+t),a+t))
        rail=Part.makeCylinder(depth/2,width+60,V(x-30,y,z),V(1,0,0))
        end=z-drop
    else:
        z+=height/2
        cap=bar(back,z,2*(a+t),t)
        rail=Part.makeBox(width+60,depth,height,V(x-30,y-depth/2,z-gap-height))
        end=z-drop
    body=cap.fuse(bar(y+a,end,t,z-end)).fuse(bar(back,0,t,z))
    if not attached:
        body=body.fuse(bar(back-reach-t,0,reach+t,t))
        lip=(t+6,top*.65,top*.4,t+6)[style]
        body=body.fuse(bar(back-reach-t,0,t,lip))
        if style==2:
            body=body.fuse(bar(back-reach-t,lip,t+min(reach*.45,8),t))
        if style==3:
            slot=max(4,width*.25)
            if width-slot<8:
                raise ValueError("ダブルフックの幅は12 mm以上にしてください。")
            body=body.cut(Part.makeBox(slot,reach+t+1,lip+2,V(-slot/2,back-reach-t-1,-1)))
    return body,rail


def build(mode,grid_case,n,m,units,w,d,h,wall,cols,rows,rim,magnet,screw,label,notch,
          kind,depth,height,gap,t,width,drop,reach,style,span,hanger=None):
    rail=None
    if mode==1:
        body=grid(n,m,True,magnet,screw)
    elif mode==2 and hanger is not None:
        import printcad_hanger
        body,rail=printcad_hanger.build(kind,depth,height,gap,t,width,drop,reach,span,**hanger)
    elif mode==2:
        body,rail=hook(kind,depth,height,gap,t,width,drop,reach,style,0,span,False)
    else:
        if grid_case:
            w,d,h=42*n-.5,42*m-.5,7*units
        base=4.75 if grid_case else 0
        body=container(w,d,h,wall,base,cols,rows,grid_case and rim,label,notch)
        if grid_case:
            body=body.fuse(grid(n,m,False,magnet,screw))
        if mode==3:
            if width>w-8:
                raise ValueError("フック幅をケース幅より8 mm以上小さくしてください。")
            mount,rail=hook(kind,depth,height,gap,t,width,drop,reach,style,d/2-.3,h+4,True)
            # Leave the bottom of the grid foot unobstructed.
            if grid_case:
                mount=mount.cut(Part.makeBox(w,2*t+depth+2*gap+2,base,V(-w/2,d/2-1,0)))
            body=body.fuse(mount)
    body=body.removeSplitter()
    if len(body.Solids)!=1 or not body.isValid():
        raise ValueError("一体化できません。肉厚や寸法を調整してください。")
    return body.Solids[0],rail
