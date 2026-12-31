"""Stack interfaces share a cell pitch. Shapes are built in assembly coordinates."""
import FreeCAD as App
import Part
from printcad_core import V, bed_size

MODES = ("底面リブ式", "段差式", "蓋かみ合わせ式", "四隅ガイド式")
HINTS = ("底の細い枠が下の箱の内側に入ります。",
         "厚い底を上端の段に載せます。内側の壁が厚くなります。",
         "蓋の上のくぼみで受けます。蓋は両面に突起があります。",
         "底の四隅に短い L 字のガイドを付けます。")


def block(x, y, z, w, d, h, r=0):
    s = Part.makeBox(w, d, h, V(x, y, z))
    if r > .001:
        s = s.makeFillet(r, [e for e in s.Edges if e.BoundBox.ZLength > h*.99])
    return s


def join(base, parts):
    return base.fuse(tuple(parts)).removeSplitter()


def moved(s, x=0, y=0, z=0):
    a = s.copy()
    a.translate(V(x, y, z))
    return a


def check(s):
    if len(s.Solids) != 1 or not s.isValid():
        raise ValueError("一体になりません。角の半径やガイド厚を小さくしてください。")
    return s


class Stack:
    def __init__(self, dims, mode=0, depth=2., guide=1.6, radius=0., bevel=True,
                 pitch=0., nx=1, ny=1):
        x, y, h, t, gap = dims
        if pitch:
            # Leave 0.4 mm between neighbouring boxes, independent of fit.
            x, y = nx*pitch-.4, ny*pitch-.4
        else:
            nx = ny = 1
        a, b = (pitch-.4, pitch-.4) if pitch else (x, y)
        if min(a,b) <= 2*(t+gap+max(t,guide)+radius+1) or h <= t+max(depth,t)+.2:
            raise ValueError("箱または基準サイズを大きくするか、深さ・厚さ・角の半径を小さくしてください。")
        if mode==1 and guide <= gap+.1:
            raise ValueError("段差の受け幅を確保するため、ガイド厚をすき間より大きくしてください。")
        self.x,self.y,self.h,self.mode,self.depth = x,y,h,mode,depth
        self.pitch,self.nx,self.ny=pitch,nx,ny
        self.cells=[(i*pitch,j*pitch) for i in range(nx) for j in range(ny)]
        def cell(inset,z,height):
            return block(inset,inset,z,a-2*inset,b-2*inset,height,max(0,radius-inset))
        def repeat(piece):
            return [moved(piece,u,v) for u,v in self.cells]
        def ring(z,height,width):
            k=t+gap
            return cell(k,z,height).cut(cell(k+width,z-1,height+2))
        # Body bottom is at depth. Every cell has the same receiving aperture.
        shell=block(0,0,depth,x,y,h,radius)
        opening=cell(t,depth+t,h)
        if mode==1:
            # Leave a small vertical tolerance so that both rims seat.
            opening=cell(t+guide,depth+t,h).fuse(cell(t,h-.2,depth+1))
        shell=shell.cut(tuple(repeat(opening))).removeSplitter()
        foot=cell(t+gap,0,depth) if mode==1 else ring(0,depth,guide)
        if mode==3:
            length=t+gap+guide+min(7,(min(a,b)/2-t-gap-guide)*.65)
            if length <= radius+.1:
                raise ValueError("四隅のガイドより角の半径を小さくしてください。")
            foot=foot.cut(block(length,-1,-1,a-2*length,b+2,depth+2))
            foot=foot.cut(block(-1,length,-1,a+2,b-2*length,depth+2))
        if bevel:
            size=min(.5,guide*.28,depth*.4)
            pieces=[]
            for s in foot.Solids:
                pieces.append(s.makeChamfer(size,[e for e in s.Edges if e.BoundBox.ZMax<.001]))
            foot=Part.makeCompound(pieces)
        self.body=check(join(shell,repeat(foot)))
        # The lid is modelled in use orientation, at the top of the first box.
        top=h+depth
        lip=min(t,depth)
        cap=block(0,0,top,x,y,t,radius)
        self.step=h
        if mode==2:
            cap=block(0,0,top,x,y,t+depth,radius)
            cap=cap.cut(tuple(repeat(cell(t,top+t,depth+1))))
            self.step=h+t+depth
        self.lid=check(join(cap,repeat(ring(top-lip,lip,t))))
        self.total=top+(t+depth if mode==2 else 0)
        self.receiver=self.lid if mode==2 else self.body
        upper=moved(self.body,z=self.step)
        for left,right in ((self.body,self.lid),(self.receiver,upper)):
            if left.common(right).Volume>1e-5:
                raise ValueError("かみ合わせ部分が干渉します。寸法を調整してください。")

    def preview(self,n,split=False,unit=None):
        pieces=[]
        for i in range(n):
            model=unit if i and unit else self
            for x,y in (self.cells if model is not self else [(0,0)]):
                z=i*(self.step+(self.depth+5 if split else 0))
                pieces.append(moved(model.body,x,y,z))
                if self.mode==2:
                    pieces.append(moved(model.lid,x,y,z))
        return Part.makeCompound(pieces)

    def printing(self,sample=False):
        body,lid=self.body.copy(),self.lid.copy()
        if sample:
            # One corner of the upper foot and the corresponding lower socket.
            w=min(22,(self.pitch-.4 if self.pitch else min(self.x,self.y))*.48)
            body=check(body.common(block(-1,-1,-1,w+1,w+1,self.depth+2)))
            base=self.step-2 if self.mode!=2 else self.step-1
            lid=check(self.receiver.common(block(-1,-1,base,w+1,w+1,self.depth+3)))
        elif self.mode!=2:
            lid.rotate(V(),V(1,0,0),180)
        w,d=bed_size()
        bb,lb=body.BoundBox,lid.BoundBox
        along=bb.XLength<=bb.YLength
        dx=bb.XLength+4 if along else 0
        dy=0 if along else bb.YLength+4
        x=(w-dx-lb.XLength)/2
        y=(d-dy-lb.YLength)/2
        return (moved(body,x-bb.XMin,y-bb.YMin,-bb.ZMin),
                moved(lid,x+dx-lb.XMin,y+dy-lb.YMin,-lb.ZMin))
