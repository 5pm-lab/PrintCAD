"""Templates built only from native Part primitives and boolean operations."""
import FreeCAD as App
from printcad_core import bed_center
import Part
from printcad_core import V,combine,shift
from printcad_print import block

SIZES={"M2":2.4,"M2.5":2.9,"M3":3.4,"M4":4.5,"M5":5.5,"M6":6.6,"M8":9,"M10":11}
TEMPLATES={
 "規格スペーサー":[("外径",10),("高さ",8),("穴径補正",0)],
 "平座金":[("外径",12),("厚さ",1.5),("穴径補正",0)],
 "ベアリングホルダー":[("外輪径",22),("幅",7),("片側すき間",.15),("壁厚",3),("底の開口",16)],
 "仕切りトレー":[("幅",120),("奥行",80),("高さ",30),("肉厚",2),("横の区画数",3),("縦の区画数",2)],
 "積み重ね箱":[("幅",80),("奥行",60),("高さ",32),("肉厚",2),("片側すき間",.25)],
 "工具スタンド":[("工具径",12),("穴の数",5),("穴の間隔",20),("高さ",35),("底厚",3)],
 "L字金具":[("横幅",25),("脚の長さ",40),("高さ",35),("板厚",4),("穴径",4.5)],
 "取付プレート":[("幅",80),("奥行",45),("厚さ",4),("端から",7),("穴径",3.4)],
 "パイプ固定具":[("管の外径",20),("片側すき間",.3),("幅",20),("肉厚",4),("穴径",4.5)],
 "基板用ボス":[("外径",8),("高さ",8),("下穴径",2.7),("底厚",1.5)],
 "電池トレー":[("電池径",14.5),("電池長",50.5),("本数",4),("すき間",.5),("肉厚",2)]
}
COUNTS=("横の区画数","縦の区画数","穴の数","本数")

def build(doc,k,args,nominal="M3"):
    def box(x,y,z,u=0,v=0,w=0):
        if min(x,y,z)<=0:
            raise ValueError("箱の寸法と厚みを確認してください。")
        return block(doc,(u,v,w),(x,y,z),"直方体")
    def cyl(d,h,x=0,y=0,z=0,side=False):
        o=doc.addObject("Part::Cylinder","Tool")
        o.Radius=d/2
        o.Height=h
        o.Placement=App.Placement(V(x,y,z),App.Rotation(V(1,0,0),-90 if side else 0))
        return o
    def cut(a,b):
        doc.recompute()
        return combine(a,b,True)
    def fuse(a,b):
        return combine(a,b,False)
    def require(test):
        if not test:
            raise ValueError("肉厚・穴径・間隔の組み合わせを確認してください。")
    if k in ("規格スペーサー","平座金"):
        d,h,extra=args
        dia=SIZES[nominal]+extra
        require(d>dia>0)
        o=cut(cyl(d,h),cyl(dia,h+2,z=-1))
        k=nominal+" "+k
    elif k=="ベアリングホルダー":
        d,h,g,t,opening=args
        require(opening<d)
        o=cut(cyl(d+2*(t+g),h+t),cyl(d+2*g,h+1,z=t))
        o=cut(o,cyl(opening,t+2,z=-1))
    elif k in ("仕切りトレー","電池トレー"):
        if k=="電池トレー":
            d,length,n,g,t=args
            x,y,z,m=(d+g+t)*n+t,length+g+2*t,d*.65+t,1
        else:
            x,y,z,t,n,m=args
        n,m=int(n),int(m)
        require(n*m<=36 and z>t)
        dx,dy=(x-t)/n,(y-t)/m
        o=box(x,y,z)
        for i in range(n):
            for j in range(m):
                o=cut(o,box(dx-t,dy-t,z,t+i*dx,t+j*dy,t))
    elif k=="積み重ね箱":
        x,y,h,t,g=args
        require(h>2*t)
        o=cut(box(x,y,h,w=t),box(x-2*t,y-2*t,h,t,t,2*t))
        o=fuse(o,box(x-2*(t+g),y-2*(t+g),t,t+g,t+g,0))
    elif k=="工具スタンド":
        d,n,p,h,t=args
        require(p>d and h>t)
        o=box(n*p,p,h)
        for i in range(int(n)):
            o=cut(o,cyl(d,h,(i+.5)*p,p/2,t))
    elif k=="L字金具":
        x,y,z,t,d=args
        require(min(x,y-t,z-t)>d)
        o=fuse(box(x,y,t),box(x,t,z-t,w=t))
        o=cut(o,cyl(d,t+2,x/2,(y+t)/2,-1))
        o=cut(o,cyl(d,t+2,x/2,-1,(z+t)/2,True))
    elif k=="取付プレート":
        x,y,t,m,d=args
        require(min(m*2,x-2*m,y-2*m)>d)
        o=box(x,y,t)
        for u in (m,x-m):
            for v in (m,y-m):
                o=cut(o,cyl(d,t+2,u,v,-1))
    elif k=="パイプ固定具":
        diameter,g,y,t,d=args
        r=diameter/2+g
        require(y>d and d<r)
        wing=d+2*t
        arch=cyl(2*(r+t),y,0,0,0,True)
        o=cut(arch,box(2*(r+t+1),y+2,r+t+1,-r-t-1,-1,-r-t-1))
        o=fuse(o,box(2*(r+t+wing),y,t,-r-t-wing))
        o=cut(o,cyl(2*r,y+2,0,-1,0,True))
        for sign in (-1,1):
            o=cut(o,cyl(d,t+2,sign*(r+t+wing/2),y/2,-1))
    elif k=="基板用ボス":
        d,h,dia,t=args
        require(d>dia and h>t)
        o=cut(cyl(d,h),cyl(dia,h,z=t))
    else:
        raise ValueError(k)
    doc.recompute()
    o.Label=k
    b=o.Shape.BoundBox
    shift(o,bed_center()-V(b.Center.x,b.Center.y,b.ZMin))
    return o
