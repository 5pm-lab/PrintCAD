"""Gridfinity drawer layout. Coordinates start at the front left corner."""
from dataclasses import dataclass
from collections import Counter
from math import ceil, floor

P=42
COLORS=("#168678","#3479bb","#9256ad","#ce7132","#bd5064","#547640")
MODES=("余白を残す","スペーサー","外周を延長","細長いトレー")


@dataclass
class Bin:
    x:int
    y:int
    w:int
    d:int
    name:str
    color:int
    units:int
    cols:int=1
    rows:int=1


@dataclass
class Piece:
    kind:str
    x:float
    y:float
    w:float
    d:float
    h:float
    params:tuple=()
    name:str=""
    color:str="#7894ae"

    def key(self):
        return self.kind,self.w,self.d,self.h,self.params

    def title(self):
        size=f"{self.w:g}×{self.d:g} mm"
        if self.kind=="台座":
            n,m,*ext=self.params
            size=f"{n}×{m} マス"+(f"  {size}" if any(ext) else "")
        if self.kind=="ケース":
            n,m,u,c,r=self.params
            size=f"{n}×{m} マス {u}段 {c}×{r}区画"
        return self.kind+" "+size


def cuts(n,limit,left,right):
    # Pack from the front, reserving the outer margin on the final tile.
    if limit<P+max(left,right):
        raise ValueError("外周を含む1マスがベッドを超えます。余白処理を変更してください。")
    out=[]
    while n:
        cap=int((limit-left)//P)
        k=n if n*P+left+right<=limit else min(cap,n-1)
        if not k:
            raise ValueError("外周が収まりません。スペーサーを選んでください。")
        out.append((k,left,right if k==n else 0))
        n-=k
        left=0
    return out


class Plan:
    def __init__(self,w,d,h,bed,mode=0,ax=1,ay=1,gap=.5):
        self.w,self.d,self.h=w,d,h
        self.bed=bed
        self.parts=[]
        self.notes=[]
        self.n,self.m=[floor((s-2*gap+1e-8)/P) for s in (w,d)]
        if min(self.n,self.m)<1 or h<5.8:
            raise ValueError("台座には内寸42 mm角＋両側のすき間、高さ5.8 mm以上が必要です。")
        self.units=max(0,floor((h-1.2-3.8-1)/7))
        dx,dy=w-P*self.n-2*gap,d-P*self.m-2*gap
        l,f=dx*ax/2,dy*ay/2
        r,b=dx-l,dy-f
        self.x,self.y=gap+l,gap+f
        self.margins=(self.x,r+gap,self.y,b+gap)
        xs=cuts(self.n,bed[0],l if mode==2 else 0,r if mode==2 else 0)
        ys=cuts(self.m,bed[1],f if mode==2 else 0,b if mode==2 else 0)
        y=self.y
        for m,front,back in ys:
            x=self.x
            for n,left,right in xs:
                self.parts.append(Piece("台座",x-left,y-front,n*P+left+right,m*P+front+back,5.8,
                                        (n,m,left,right,front,back)))
                x+=n*P
            y+=m*P
        self.plates=len(self.parts)
        if mode in (1,3):
            def strip(x,y,length,width,vertical):
                if width<.001:
                    return
                if width<1.2:
                    self.notes.append("1.2 mm未満の余白は空けます。")
                    return
                size=length/ceil(length/bed[int(vertical)])
                tray=mode==3 and min(width,size)>=12 and h>=10
                if mode==3 and not tray:
                    self.notes.append("幅12 mm未満または高さ不足の部分はスペーサーにします。")
                for i in range(round(length/size)):
                    a,c=(width,size) if vertical else (size,width)
                    self.parts.append(Piece("トレー" if tray else "スペーサー",
                        x+(0 if vertical else i*size),y+(i*size if vertical else 0),
                        a,c,min(35,h-1) if tray else 5.8,color="#be904e"))
            strip(gap,gap,d-2*gap,l,True)
            strip(w-gap-r,gap,d-2*gap,r,True)
            strip(self.x,gap,self.n*P,f,False)
            strip(self.x,d-gap-b,self.n*P,b,False)
        self.base_count=len(self.parts)
        self.bins=[]

    def add(self,item):
        x,y,n,m=item.x,item.y,item.w,item.d
        if min(x,y)<0 or min(n,m)<1 or x+n>self.n or y+m>self.m:
            raise ValueError("ケースが枠を超えています。位置か引き出し寸法を戻してください。")
        if not 2<=item.units<=self.units:
            raise ValueError("ケースが高すぎます。段数または引き出しの高さを変更してください。")
        if any(x<q.x+q.w and q.x<x+n and y<q.y+q.d and q.y<y+m for q in self.bins):
            raise ValueError("ケースが重なります。空いているマスを選んでください。")
        w,d=P*n-.5,P*m-.5
        if w>self.bed[0] or d>self.bed[1]:
            raise ValueError("ケースがベッドを超えます。小さな範囲に分けてください。")
        if min((w-4)/item.cols,(d-4)/item.rows)<7:
            raise ValueError("仕切りを減らしてください。")
        self.parts.append(Piece("ケース",self.x+x*P+.25,self.y+y*P+.25,w,d,
            item.units*7+3.8,(n,m,item.units,item.cols,item.rows),item.name,COLORS[item.color]))
        self.bins.append(item)

    def summary(self):
        counts=Counter(p.key() for p in self.parts)
        labels={p.key():p.title() for p in self.parts}
        return "\n".join(f"{labels[k]}　× {v}" for k,v in counts.items())


def geometry(part):
    import Part
    import printcad_rack as R
    from FreeCAD import Vector as V
    w,d,h=part.w,part.d,part.h
    if part.kind=="台座":
        n,m,l,r,f,b=part.params
        shape=R.grid(n,m,True,False,False,(l,r,f,b))
    elif part.kind=="ケース":
        n,m,u,c,r=part.params
        shape=R.container(w,d,7*u,2,4.75,c,r,True,False,False).fuse(R.grid(n,m,False,False,False))
    else:
        shape=Part.makeBox(w,d,h)
        if part.kind=="トレー":
            shape=shape.cut(Part.makeBox(w-4,d-4,h,V(2,2,2)))
    shape=shape.removeSplitter()
    if len(shape.Solids)!=1 or not shape.isValid():
        raise ValueError(part.title()+" の形状を確認してください。")
    return shape.Solids[0]


def models(plan,cache):
    from FreeCAD import Vector as V
    for p in plan.parts:
        if p.key() not in cache:
            cache[p.key()]=geometry(p)
        s=cache[p.key()].copy()
        bb=s.optimalBoundingBox()
        s.translate(V(p.x-bb.XMin,p.y-bb.YMin,(1.2 if p.kind=="ケース" else 0)-bb.ZMin))
        yield p,s
