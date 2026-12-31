"""Printing-specific tools using the selected plane as a local XY surface."""
import math
import printcad_placement as P
from dataclasses import dataclass

import FreeCAD as App
import Part
from printcad_design import processing,dimension, C, G, Q, STYLE, Measure, actions, button, label
from printcad_tools import face_axes
from printcad_paint import Preview

V = App.Vector
EPS = 0.02
INSERT = "ヒートインサート穴"
NUT = "六角ナットポケット"
SINK = "皿ネジ穴"
BORE = "座ぐり穴"
RIB = "補強リブ"
COMB = "ハニカム"
CABLE = "ケーブル通し"
SLIDE = "凹　スライド溝"
RAIL = "凸　スライドレール"
SNAP = "スナップフィット"
FOOT = "象の足対策"

# Dimensions are editable examples, not vendor-specific standards.
RECIPES = {
    INSERT: ("金具の指定下穴径を入力します。入口を少し広げた止まり穴です。",
             [("下穴の直径",4.2),("深さ",5.5),("入口の直径",4.8),("入口の深さ",.6)]),
    NUT: ("六角の平行な辺の間隔を入力します。通し穴は 0 で省略できます。",
          [("二面幅",5.8),("深さ",2.6),("通し穴の直径",3.4)]),
    SINK: ("通し穴の入口を円すい状に広げます。皿の角度は両側を含む角度です。",
           [("通し穴の直径",3.4),("頭の直径",6.6),("皿の角度",90)]),
    BORE: ("通し穴にネジ頭を収める平底のくぼみを作ります。",
           [("通し穴の直径",3.4),("頭の直径",6.2),("座ぐり深さ",3.2)]),
    RIB: ("三角形の補強板を追加します。太い側を壁に寄せるには位置と向きを調整します。",
          [("長さ",14),("高さ",10),("厚さ",2)]),
    COMB: ("面の内側に六角形の通気孔を並べます。外周や既存の穴に近い候補は省きます。",
           [("穴の二面幅",5),("残す壁の厚さ",1.5),("横の個数",5),("縦の個数",3)]),
    CABLE: ("円形の貫通穴を開けます。開口幅を指定すると外周まで切り込みが入ります。",
            [("穴の直径",8),("開口幅",6)]),
    SLIDE: ("入口と底幅を変えると台形の溝になります。端まで通すには長さを面より大きくします。",
            [("長さ",30),("入口の幅",5),("底の幅",7),("深さ",3)]),
    RAIL: ("溝の寸法を入力すると、すき間を引いた凸を面から伸ばします。",
           [("長さ",30),("入口の幅",5),("底の幅",7),("深さ",3),("片側すき間",.2)]),
    SNAP: ("片持ち式の爪を追加します。材料や積層方向でしなり方が変わるため試し刷りしてください。",
           [("爪の幅",6),("板の厚さ",1.5),("全高",14),("突き出し",1.2),("返しの高さ",3)]),
    FOOT: ("造形ベッドに置く面を選んでください。選択面の外周だけを面取りし、初層の膨らみを逃がします。",
           [("面取り幅",.3)]),
}
PIN,SLOT,REST,PAD,STRAP="位置決めピン","長穴","L字ストッパー","滑り止めのくぼみ","結束バンド穴"
CLAMP,SCALE="クランプ逃げ","目盛り"
JIG_ONLY={
    CLAMP:("面の端に重ねてクランプ用の切り欠きを作ります。",[("横幅",16),("奥行",12),("深さ",3)]),
    SCALE:("中央を基準に等間隔に刻み、5本おきに長くします。",[("目盛りの個数",11),("間隔",2),("線幅",.6),("長さ",6),("深さ",.5)]),
    PIN:("選んだ面から円柱を伸ばします。",[("直径",5),("高さ",8)]),
    REST:("内角を基準に直交する壁を付けます。",[("横幅",20),("奥行",15),("壁厚",3),("高さ",8)]),
    SLOT:("両端が半円の貫通穴です。全長は端から端までの寸法です。",[("全長",18),("幅",5)]),
    STRAP:("左右に結束バンドを通す長方形の穴を2つ開けます。",[("バンド幅",5),("通し幅",2),("中心間隔",14)]),
    PAD:("滑り止めゴムを貼るための丸い座ぐりです。",[("直径",10),("深さ",1)])}
RECIPES.update(JIG_ONLY)
ROTATABLE = {NUT, RIB, COMB, CABLE, SLIDE, RAIL, SNAP,REST,SLOT,STRAP,CLAMP,SCALE}
ADDITIVE = {RAIL,RIB, SNAP,PIN,REST}


def defaults(name):
    return dict(RECIPES[name][1])


def prism(points, direction):
    return Part.Face(Part.makePolygon(points+[points[0]])).extrude(direction)


def hexagon(x, y, width, depth):
    radius = width/math.sqrt(3)
    ring = [V(x+radius*math.sin(i*math.pi/3), y+radius*math.cos(i*math.pi/3), EPS)
            for i in range(6)]
    return prism(ring,V(0,0,-depth-EPS))


def cylinder(diameter,depth):
    return Part.makeCylinder(diameter/2,depth+EPS,V(0,0,-depth))


def joined(a, b):
    return a.fuse(b).removeSplitter()


def honeycomb(face, placement, depth, width, wall, columns, rows):
    if columns*rows > 100:
        raise ValueError("候補は100個までです。横か縦の個数を減らしてください。")
    pitch = width+wall
    radius = width/math.sqrt(3)
    boundaries = Part.makeCompound(face.Wires)
    cells = []
    for j in range(rows):
        stagger = ((j%2)-.5)*.5 if rows>1 and columns>1 else 0.
        for i in range(columns):
            x = (i-(columns-1)/2+stagger)*pitch
            y = (j-(rows-1)/2)*pitch*math.sqrt(3)/2
            center = placement.multVec(V(x,y,0))
            if not face.isInside(center,1e-6,True):
                continue
            # Reject partial cells using the circumscribed circle, including at inner wires.
            if boundaries.distToShape(Part.Vertex(center))[0] < radius+wall-1e-6:
                continue
            cells.append(hexagon(x,y,width,depth))
    if not cells:
        raise ValueError("面内に穴が収まりません。穴の幅や位置を調整してください。")
    return Part.makeCompound(cells),f"面内の {len(cells)} / {columns*rows} 個を貫通"


def tool_shape(kind, values, face, placement, depth, span):
    """Return a local part, preview note and any blind depth requiring validation."""
    p = [values[key] for key,_ in RECIPES[kind][1]]
    if any(v<=0 for (key,_),v in zip(RECIPES[kind][1],p)
           if not (kind==CABLE and key=="開口幅" or kind==NUT and key=="通し穴の直径")):
        raise ValueError("寸法は正の値で入力してください。")
    note = ""
    pocket = 0.
    if kind==CLAMP:
        w,l,pocket=p
        shape=Part.makeBox(w,l,pocket+EPS,V(-w/2,-l/2,-pocket))
    elif kind==SCALE:
        count,pitch,width,length,pocket=p
        if width>=pitch:
            raise ValueError("線幅を目盛りの間隔より小さくしてください。")
        shape=Part.makeCompound([Part.makeBox(width,length if i%5==0 else length*.6,pocket+EPS,
                    V((i-(count-1)/2)*pitch-width/2,-length/2,-pocket)) for i in range(int(count))])
    elif kind==PIN:
        shape=Part.makeCylinder(p[0]/2,p[1])
    elif kind==REST:
        w,l,t,h=p
        if min(w,l)<=t:
            raise ValueError("壁厚を横幅・奥行より小さくしてください。")
        shape=prism([V(x,y,0) for x,y in [(-t,-t),(w-t,-t),(w-t,0),(0,0),(0,l-t),(-t,l-t)]],V(0,0,h))
    elif kind==PAD:
        pocket=p[1]
        shape=cylinder(p[0],pocket)
    elif kind==SLOT:
        length,w=p
        if length<=w:
            raise ValueError("全長は幅より大きくしてください。")
        a=(length-w)/2
        shape=Part.makeBox(2*a,w,depth+EPS,V(-a,-w/2,-depth))
        for x in (-a,a):
            shape=joined(shape,Part.makeCylinder(w/2,depth+EPS,V(x,0,-depth)))
    elif kind==STRAP:
        w,t,d=p
        if d<=t:
            raise ValueError("中心間隔を通し幅より大きくしてください。")
        shape=Part.makeCompound([Part.makeBox(t,w,depth+EPS,V(x-t/2,-w/2,-depth)) for x in (-d/2,d/2)])
    elif kind==INSERT:
        diameter,pocket,entry,lead = p
        if not lead<pocket or entry<diameter:
            raise ValueError("入口の深さは穴より浅く、入口径は下穴径以上にします。")
        shape = cylinder(diameter,pocket)
        if entry>diameter:
            slope = (entry-diameter)/2/lead
            cone = Part.makeCone(diameter/2,entry/2+EPS*slope,lead+EPS,V(0,0,-lead))
            shape = joined(shape,cone)
    elif kind==NUT:
        width,pocket,d = p
        if d>=width or d<0:
            raise ValueError("通し穴は二面幅より小さくしてください。")
        shape = hexagon(0,0,width,pocket)
        if d>0:
            shape = joined(shape,cylinder(d,depth))
    elif kind in (SINK,BORE):
        d,head,value = p
        if head<=d:
            raise ValueError("頭の直径を通し穴より大きくしてください。")
        if kind==SINK:
            if not 10<=value<=170:
                raise ValueError("皿の角度は10〜170°で指定してください。")
            slope = math.tan(math.radians(value/2))
            pocket = (head-d)/2/slope
            cap = Part.makeCone(d/2,head/2+EPS*slope,pocket+EPS,V(0,0,-pocket))
            note = f"皿の深さ {pocket:.2f} mm"
        else:
            pocket = value
            cap = cylinder(head,pocket)
        shape = joined(cylinder(d,depth),cap)
    elif kind==RIB:
        length,h,w = p
        shape = prism([V(-length/2,-w/2,0),V(length/2,-w/2,0),V(-length/2,-w/2,h)],V(0,w,0))
    elif kind==COMB:
        w,wall,n,m = p
        shape,note = honeycomb(face,placement,depth,w,wall,int(n),int(m))
    elif kind==CABLE:
        d,opening = p
        if not 0<=opening<=d:
            raise ValueError("開口幅は穴の直径以下にしてください。")
        shape = cylinder(d,depth)
        if opening:
            slot = Part.makeBox(opening,span,depth+EPS,V(-opening/2,0,-depth))
            shape = joined(shape,slot)
    elif kind==RAIL:
        length,opening,bottom,depth_in,gap=p
        height=depth_in-gap
        root=opening-2*gap
        tip=root+(bottom-opening)*height/depth_in
        if min(height,root,tip)<=0:
            raise ValueError("すき間を小さくしてください。溝の幅または深さが足りません。")
        shape=prism([V(-length/2,y,z) for y,z in
                     ((-root/2,0),(root/2,0),(tip/2,height),(-tip/2,height))],V(length,0,0))
        note=f"凸の実寸　根元 {root:.2f} / 先端 {tip:.2f} / 高さ {height:.2f} mm"
    elif kind==SLIDE:
        length,top,bottom,pocket = p
        lip = top+(top-bottom)*EPS/pocket
        if lip<=0:
            raise ValueError("入口が狭すぎます。深さか入口の幅を大きくしてください。")
        shape = prism([V(-length/2,y,z) for y,z in
                       ((-lip/2,EPS),(lip/2,EPS),(bottom/2,-pocket),(-bottom/2,-pocket))],
                      V(length,0,0))
    elif kind==SNAP:
        width,t,h,lip,ramp = p
        if ramp>=h:
            raise ValueError("返しの高さは全高より小さくしてください。")
        shape = prism([V(-width/2,y,z) for y,z in
                       ((-t/2,0),(t/2,0),(t/2,h-ramp),(t/2+lip,h-ramp),(t/2,h),(-t/2,h))],
                      V(width,0,0))
    else:
        raise ValueError("加工方法を選んでください。")
    return shape,note,pocket


def transformed(shape, placement):
    result=shape.copy()
    result.Placement=placement.multiply(result.Placement)
    return result


@dataclass
class Operation:
    shape: object
    tool: object
    note: str
    edges: tuple = ()


class Surface:
    def __init__(self, obj, face):
        if not isinstance(getattr(face,"Surface",None),Part.Plane):
            raise ValueError("加工したい立体の平らな面を1つクリックしてください。")
        self.obj = obj
        self.base = obj.Shape
        self.face = face
        self.normal = face.normalAt(0,0)
        x,y = face_axes(face)
        self.frame = App.Placement(face.CenterOfMass,App.Rotation(x,y,self.normal,"ZXY"))
        self.local = transformed(face,self.frame.inverse())
        self.span = self.base.BoundBox.DiagonalLength+1
        self.depth = -transformed(self.base,self.frame.inverse()).BoundBox.ZMin+1

    def run(self,kind,values,x=0.,y=0.,angle=0.):
        if kind==FOOT:
            edges=self.face.OuterWire.Edges
            width=values["面取り幅"]
            if width<=0 or width>=self.depth-1:
                raise ValueError("面取り幅を小さくしてください。")
            indices=tuple((i,width,width) for i,edge in enumerate(self.base.Edges,1)
                          if any(edge.isSame(candidate) for candidate in edges))
            if len(indices)!=len(edges):
                raise ValueError("元の立体の底面を選び直してください。")
            shape=self.base.makeChamfer(width,edges)
            op=Operation(shape,None,f"外周 {len(edges)} 辺を面取り",indices)
        else:
            move=App.Placement(V(x,y,0),App.Rotation(V(0,0,1),angle))
            placement=self.frame.multiply(move)
            if kind!=COMB and not self.face.isInside(placement.Base,1e-5,True):
                raise ValueError("中心が選択面の外です。左の図で位置を選び直してください。")
            local,note,pocket=tool_shape(kind,values,self.face,placement,self.depth,self.span)
            if pocket and pocket>=self.depth-1-1e-6:
                raise ValueError("深さが立体の厚さ以上です。浅くしてください。")
            tool=transformed(local,placement)
            if kind in ADDITIVE:
                shape=self.base.fuse(tool)
                if len(shape.Solids)>len(self.base.Solids):
                    raise ValueError("部品から離れています。位置を調整してください。")
            else:
                shape=self.base.cut(tool)
            op=Operation(shape,tool,note)
        if (shape.isNull() or not shape.Solids or not shape.isValid() or
                abs(self.base.Volume-shape.Volume)<1e-7):
            raise ValueError("加工が成立しません。寸法や位置を調整してください。")
        return op

    def commit(self,doc,kind,op):
        if op.edges:
            result = doc.addObject("Part::Chamfer","PrintChamfer")
            result.Base = self.obj
            result.Edges = list(op.edges)
        else:
            cutter = doc.addObject("Part::Feature","PrintTool")
            cutter.Shape = op.tool
            cutter.Label = kind+"の工具"
            cutter.Visibility = False
            result = doc.addObject("Part::Fuse" if kind in ADDITIVE else "Part::Cut","PrintOperation")
            result.Base = self.obj
            result.Tool = cutter
        result.Label = kind
        self.obj.Visibility = False
        doc.recompute()
        if (not result.isValid() or result.Shape.isNull() or not result.Shape.isValid() or
                abs(result.Shape.Volume-op.shape.Volume)>max(1e-4,op.shape.Volume*1e-6)):
            raise ValueError("プレビューと結果が一致しません。位置や寸法を調整してください。")
        return result


def project(edge):
    return G.QPolygonF([C.QPointF(v.x,v.y) for v in edge.discretize(Deflection=.03)])


def slide_profile(studio):
    v=studio.values()
    a,b,h=v["入口の幅"],v["底の幅"],v["深さ"]
    gap=v.get("片側すき間",0.)
    return (v["長さ"],max(0,a-2*gap),max(0,b-2*gap-(b-a)*gap/h),
            h-gap if studio.kind==RAIL else -h)


def profile(studio):
    """Root and tip of the moving guide, in the face coordinate system."""
    k=studio.kind
    v=list(studio.values().values())
    def rect(w,h,x=0,y=0):
        return [(x+i*w/2,y+j*h/2) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
    def circle(r,n=32,x=0,y=0):
        return [(x+r*math.sin(i*math.tau/n),y+r*math.cos(i*math.tau/n)) for i in range(n)]
    z=0
    tip=None
    if k in (SLIDE,RAIL):
        l,a,b,z=slide_profile(studio)
        root,tip=[rect(l,a)],[rect(l,b)]
    elif k==NUT:
        root=[circle(v[0]/math.sqrt(3),6)]
        z=-v[1]
    elif k==SLOT:
        l,w=v
        root=[[(r*math.cos(t)+side*(l-w)/2,r*math.sin(t))
              for r in [w/2] for side in (1,-1) for i in range(17)
              for t in [math.pi*i/16-math.pi/2+(0 if side==1 else math.pi)]]]
    elif k==COMB:
        w,wall,n,m=v
        pitch=w+wall
        root=[circle(w/math.sqrt(3),6,(i-(n-1)/2+(((j%2)-.5)*.5 if min(n,m)>1 else 0))*pitch,
                     (j-(m-1)/2)*pitch*math.sqrt(3)/2)
              for j in range(int(m)) for i in range(int(n)) if j*n+i<100]
    elif k==CABLE:
        root=[circle(v[0]/2)]
        if v[1]:
            root.append(rect(v[1],studio.surface.span,0,studio.surface.span/2))
    elif k==SCALE:
        n,pitch,w,l,h=v
        root=[rect(w,l if not i%5 else l*.6,(i-(n-1)/2)*pitch,0 if not i%5 else -l*.2) for i in range(int(n))]
    elif k==STRAP:
        root=[rect(v[1],v[0],i*v[2]/2) for i in (-1,1)]
    elif k==REST:
        w,l,t,z=v
        root=[[(-t,-t),(w-t,-t),(w-t,0),(0,0),(0,l-t),(-t,l-t)]]
    elif k==RIB:
        l,z,w=v
        root,tip=[rect(l,w)],[rect(0,w,-l/2)]
    elif k==SNAP:
        w,t,z,lip,ramp=v
        root,tip=[rect(w,t)],[rect(w,t+lip,0,lip/2)]
    elif k==CLAMP:
        root=[rect(*v[:2])]
        z=-v[2]
    else:
        diameter=v[2] if k==INSERT else v[1] if k in (SINK,BORE) else v[0]
        root=[circle(diameter/2)]
        if k in (PAD,INSERT,PIN):
            z=v[1] if k==PIN else -v[1]
    rot=G.QTransform()
    if k in ROTATABLE:
        rot.rotate(studio.degrees.value())
    def polys(groups):
        return [rot.map(G.QPolygonF([C.QPointF(x,y) for x,y in points])) for points in groups]
    return polys(root),polys(tip or root),z


def footprint(studio,xy=None):
    a,b,h=studio.plan.guide()
    x,y=xy if xy is not None else (studio.x.value(),studio.y.value())
    return [poly.translated(x,y) for poly in a+(b if h else [])]


class SlideOverlay(Q.QWidget):
    """Cached base projection with movable machining guides."""
    def __init__(self,studio):
        super().__init__(studio.preview)
        self.studio=studio
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.base=None
        self.key=None
        self.hide()

    def prepare(self):
        view=self.studio.preview
        key=(view.width(),view.height(),view.pitch,view.yaw)
        if self.key==key:
            return
        if self.base is None:
            self.base=Preview()
            self.base.setParent(self.studio)
            self.base.hide()
            s=self.studio.surface
            self.base.set_shape(transformed(s.base,s.frame.inverse()))
        base=self.base
        base.resize(view.size())
        base.pitch,base.yaw=view.pitch,view.yaw
        self.background=base.grab()
        self.rotation=App.Rotation(V(1,0,0),-view.pitch).multiply(App.Rotation(V(0,0,1),view.yaw))
        pts=[self.rotation.multVec(v) for v in base.pts]
        xs,ys=[v.x for v in pts],[v.y for v in pts]
        self.mx=(min(xs)+max(xs))/2
        self.my=(min(ys)+max(ys))/2
        self.scale=.88*min(view.width()/max(.001,max(xs)-min(xs)),view.height()/max(.001,max(ys)-min(ys)))
        self.key=key

    def follow(self):
        self.prepare()
        self.setGeometry(self.studio.preview.rect())
        self.show()
        self.update()

    def paintEvent(self,event):
        p=G.QPainter(self)
        p.drawPixmap(0,0,self.background)
        p.setRenderHint(G.QPainter.Antialiasing)
        def point(pt,z):
            v=self.rotation.multVec(V(pt.x(),pt.y(),z)-self.base.center)
            return C.QPointF(self.width()/2+(v.x-self.mx)*self.scale,
                              self.height()/2-(v.y-self.my)*self.scale)
        roots,tips,height=self.studio.plan.guide()
        color=G.QColor("#00766b" if self.studio.kind in ADDITIVE else "#b94715")
        p.setPen(G.QPen(color,1.5))
        color.setAlpha(90)
        p.setBrush(color)
        for x,y in self.studio.copies+[(self.studio.x.value(),self.studio.y.value())]:
            for root,end in zip(roots,tips):
                a=G.QPolygonF([point(pt,0) for pt in root.translated(x,y)])
                p.drawPolygon(a)
                if height:
                    b=G.QPolygonF([point(pt,height) for pt in end.translated(x,y)])
                    p.drawPolygon(b)
                    for i in range(0,len(a),max(1,len(a)//4)):
                        p.drawLine(a[i],b[i])
        p.end()


class Plan(Q.QWidget):
    """Pick a local XY point without changing the user's camera or document."""
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.setMinimumSize(260,145)
        self.setAccessibleName("選択面の正面図")
        self.outline=G.QPainterPath()
        face=owner.surface.local
        for wire in face.Wires:
            self.outline.addPolygon(project(wire))
        self.box=face.BoundBox
        self.holes=P.centers(face,V())
        self.cached=None
        self.marks=[]
        self.drag=None
        self.axis=None
        self.guides=[]

    def guide(self):
        if self.cached is None:
            self.cached=profile(self.owner)
            root,tip,_=self.cached
            polys=root[:1] if self.owner.kind==CABLE else root+tip
            self.extent=polys[0].boundingRect()
            for poly in polys[1:]:
                self.extent=self.extent.united(poly.boundingRect())
        return self.cached

    def set_tool(self,tool):
        self.marks=[]
        if tool is not None:
            local=transformed(tool,self.owner.surface.frame.inverse())
            self.marks=[project(e) for e in local.Edges]
        self.update()

    def mapping(self):
        box=self.box
        scale=min((self.width()-30)/max(box.XLength,.001),(self.height()-30)/max(box.YLength,.001))
        center=box.Center
        return self.width()/2-scale*center.x,self.height()/2+scale*center.y,scale

    def position(self,event):
        x,y,s=self.mapping()
        u,v=(event.pos().x()-x)/s,(y-event.pos().y())/s
        if self.drag is None:
            self.owner.locate(u,v)
            return
        ox,oy,dx,dy=self.drag
        u,v=u-dx,v-dy
        P.copy_on_move(self,event,self.owner.copies)
        shift=event.modifiers() & C.Qt.ShiftModifier
        u,v,self.axis=P.constrain(u,v,(ox,oy),self.axis,shift,s)
        self.guides=[]
        if self.owner.snap.isChecked() and not (event.modifiers() & C.Qt.AltModifier) and (self.axis or not shift):
            self.guide()
            r=self.extent
            if self.axis!="Y":
                u=P.align(u,self.box.XMin,self.box.XMax,r.left(),r.right(),"X",s,[q[0] for q in self.holes],self.guides)
            if self.axis!="X":
                v=P.align(v,self.box.YMin,self.box.YMax,r.top(),r.bottom(),"Y",s,[q[1] for q in self.holes],self.guides)
        self.owner.drag_to(u,v)

    def mousePressEvent(self,event):
        if event.button()==C.Qt.LeftButton:
            if self.owner.kind!=FOOT:
                x,y,s=self.mapping()
                ox,oy=self.owner.x.value(),self.owner.y.value()
                dx,dy=(event.pos().x()-x)/s-ox,(y-event.pos().y())/s-oy
                P.start_copy(self,event,(ox,oy))
                inside=any(poly.containsPoint(C.QPointF(ox+dx,oy+dy),C.Qt.OddEvenFill)
                           for poly in footprint(self.owner))
                self.drag=(ox,oy,dx,dy) if inside or math.hypot(dx,dy)*s<=7 else (ox,oy,0,0)
                self.axis=None
                self.setCursor(C.Qt.ClosedHandCursor)
            self.position(event)

    def mouseMoveEvent(self,event):
        if event.buttons() & C.Qt.LeftButton:
            self.position(event)

    def mouseReleaseEvent(self,event):
        if self.drag is not None and event.button()==C.Qt.LeftButton:
            if (event.pos()-self.press).manhattanLength()<3:
                self.drag=(*self.drag[:2],0,0)
            self.position(event)
            self.drag=None
            self.axis=None
            self.guides=[]
            self.setCursor(C.Qt.CrossCursor)
            self.owner.timer.start(0)
            self.update()

    def paintEvent(self,event):
        p=G.QPainter(self)
        p.fillRect(self.rect(),G.QColor("#ffffff"))
        p.setRenderHint(G.QPainter.Antialiasing)
        x,y,s=self.mapping()
        p.translate(x,y)
        p.scale(s,-s)
        p.setPen(G.QPen(G.QColor("#49778f"),1.4/s))
        p.setBrush(G.QColor("#e8f0f4"))
        p.drawPath(self.outline)
        p.setBrush(C.Qt.NoBrush)
        if self.owner.kind==FOOT:
            p.setPen(G.QPen(G.QColor("#b85529"),3/s))
            p.drawPolyline(project(self.owner.surface.local.OuterWire))
        else:
            additive=self.owner.kind in ADDITIVE
            ink=G.QColor("#028576" if additive else "#b85529")
            p.setPen(G.QPen(ink,1.5/s))
            p.save()
            if not additive:
                p.setClipPath(self.outline)
            if self.drag is not None or not self.owner.overlay.isHidden():
                fill=G.QColor(ink)
                fill.setAlpha(50)
                p.setBrush(fill)
                for xy in self.owner.copies+[(self.owner.x.value(),self.owner.y.value())]:
                    for path in footprint(self.owner,xy):
                        p.drawPolygon(path)
            else:
                for path in self.marks:
                    p.drawPolyline(path)
            p.restore()
            p.setPen(G.QPen(G.QColor("#8440b0"),1.6/s,C.Qt.DashLine))
            for axis,line,_ in self.guides:
                if axis=="X":
                    p.drawLine(C.QLineF(line,self.box.YMin-8/s,line,self.box.YMax+8/s))
                else:
                    p.drawLine(C.QLineF(self.box.XMin-8/s,line,self.box.XMax+8/s,line))
            a,b=self.owner.x.value(),self.owner.y.value()
            p.setPen(G.QPen(G.QColor("#1559ae"),1.6/s))
            p.drawEllipse(C.QPointF(a,b),4/s,4/s)
            p.drawLine(C.QLineF(a-11/s,b,a+11/s,b))
            p.drawLine(C.QLineF(a,b-11/s,a,b+11/s))
            pt=p.transform().map(C.QPointF(a,b))
            text=f"X {a:g}   Y {b:g} mm"
            if self.owner.degrees.isVisible():
                text+=f"   {self.owner.degrees.value():g}°"
            dimension(p,self.rect(),pt,text)
        p.end()


def field(name,value,minimum=.01,maximum=10000,suffix=" mm"):
    spin=Measure()
    spin.setDecimals(2)
    spin.setRange(minimum,maximum)
    spin.setValue(value)
    spin.setSingleStep(.1)
    spin.setAccessibleName(name)
    spin.setKeyboardTracking(False)
    spin.setSuffix(suffix)
    return spin


def tip(text):
    w=label(text)
    w.setWordWrap(True)
    w.setMinimumHeight(38)
    return w


class Studio(Q.QDialog):
    def __init__(self,panel,surface,jig=False):
        super().__init__(panel)
        title="固定・補強" if jig else "専用加工"
        self.setWindowTitle("PrintCAD   /   "+title)
        self.setStyleSheet(STYLE)
        self.resize(788,585)
        self.surface=surface
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.op=None
        self.settings={}
        self.kind=None
        self.fields={}
        root=Q.QVBoxLayout(self)
        root.setContentsMargins(16,14,16,14)
        upper=Q.QHBoxLayout()
        root.addLayout(upper,1)
        left=Q.QVBoxLayout()
        left.setSpacing(8)
        pane=Q.QWidget()
        pane.setFixedWidth(325)
        pane.setLayout(left)
        upper.addWidget(pane)
        left.addWidget(processing(title,"machine"))
        self.menu=Q.QComboBox()
        self.menu.setAccessibleName("加工方法")
        if jig:
            from printcad_design import icon
            for group,glyph,items in (
                ("位置決め","jigAngle",(PIN,REST,SCALE)),
                ("固定と逃げ","machine",(SLOT,CLAMP,STRAP,PAD,CABLE,SLIDE,RAIL)),
                ("ネジ・金具","drill",(INSERT,NUT,BORE,SINK)),
                ("補強と軽量化","wall",(RIB,COMB))):
                self.menu.addItem(group)
                item=self.menu.model().item(self.menu.count()-1)
                item.setFlags(C.Qt.NoItemFlags)
                item.setForeground(G.QColor("#117a70"))
                for kind in items:
                    self.menu.addItem(icon(glyph),kind)
                    self.menu.setItemData(self.menu.count()-1,RECIPES[kind][0],C.Qt.ToolTipRole)
            self.menu.setCurrentIndex(1)
            self.menu.setMaxVisibleItems(19)
        else:
            self.menu.addItems([k for k in RECIPES if k not in JIG_ONLY])
        left.addWidget(self.menu)
        self.partner=Q.QPushButton()
        self.partner.setAutoDefault(False)
        self.partner.clicked.connect(lambda checked=False:self.menu.setCurrentText(RAIL if self.kind==SLIDE else SLIDE))
        left.addWidget(self.partner)
        self.hint=tip("")
        left.addWidget(self.hint)
        self.form=Q.QFormLayout()
        self.form.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
        left.addLayout(self.form)
        self.position=Q.QWidget()
        pos=Q.QVBoxLayout(self.position)
        pos.setContentsMargins(0,8,0,0)
        row=Q.QHBoxLayout()
        row.addWidget(label("配置　·　面の重心からの距離","subtitle"),1)
        reset=button("中央に戻す")
        reset.setMinimumWidth(100)
        reset.setAutoDefault(False)
        reset.clicked.connect(lambda:self.locate(0,0))
        row.addWidget(reset)
        pos.addLayout(row)
        row=Q.QHBoxLayout()
        self.x=field("横の位置",0,-10000)
        self.y=field("縦の位置",0,-10000)
        for key,spin in [("横",self.x),("縦",self.y)]:
            row.addWidget(label(key))
            spin.setSingleStep(1)
            spin.valueChanged.connect(self.schedule)
            row.addWidget(spin,1)
        pos.addLayout(row)
        row=Q.QHBoxLayout()
        self.degrees=field("回転角度",0,-360,360,"°")
        self.degrees.setSingleStep(15)
        self.degrees.valueChanged.connect(self.schedule)
        self.angle_label=label("向き")
        row.addWidget(self.angle_label)
        row.addWidget(self.degrees,1)
        pos.addLayout(row)
        left.addWidget(self.position)
        left.addStretch()
        self.caution=tip("")
        left.addWidget(self.caution)
        right=Q.QVBoxLayout()
        self.plan_label=label("","subtitle")
        plan_header=Q.QHBoxLayout()
        plan_header.addWidget(self.plan_label,1)
        self.snap=Q.QCheckBox("スナップ")
        self.snap.setChecked(True)
        self.snap.setToolTip("面の外接枠の中央・端に合わせます。Alt で一時解除。")
        plan_header.addWidget(self.snap)
        right.addLayout(plan_header)
        self.plan=Plan(self)
        right.addWidget(self.plan,1)
        right.addWidget(label("立体プレビュー   ·   ドラッグで回転","subtitle"))
        if jig:
            from printcad_jig import JigPreview
            self.preview=JigPreview()
        else:
            self.preview=Preview()
        self.copies=[]
        P.Keys(self.plan,(self.x,self.y),self.copies,self.schedule,lambda:self.kind!=FOOT)
        P.AngleKeys(self.plan,self.degrees,self.snap)
        self.overlay=SlideOverlay(self)
        right.addWidget(self.preview,1)
        upper.addLayout(right,1)
        bottom=Q.QHBoxLayout()
        self.status=tip("")
        bottom.addWidget(self.status,1)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(buttons,"加工を確定")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        bottom.addWidget(buttons)
        root.addLayout(bottom)
        self.menu.currentIndexChanged.connect(self.change)
        self.change()
        from printcad_drafts import OperationDraft
        self.params=OperationDraft(self,buttons,"jig" if jig else "machining",
            lambda:[*self.fields.values(),self.x,self.y,self.degrees],self.menu)

    def locate(self,x,y):
        self.x.setValue(round(x,2))
        self.y.setValue(round(y,2))

    def drag_to(self,x,y):
        self.timer.stop()
        self.op=None
        self.ok.setEnabled(False)
        for spin,value in ((self.x,x),(self.y,y)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self.plan.update()
        self.overlay.follow()
        hints=["横方向に固定" if self.plan.axis=="X" else "縦方向に固定"] if self.plan.axis else []
        hints.extend(axis+" "+name for axis,_,name in self.plan.guides)
        self.status.setStyleSheet("color:#663699")
        u,v=self.x.value(),self.y.value()
        box=self.plan.box
        self.plan.guide()
        rect=self.plan.extent.translated(u,v)
        if not self.plan.outline.contains(C.QPointF(u,v)) and self.kind!=COMB:
            hints.append("中心が面の外です")
            self.status.setStyleSheet("color:#bc4119")
        elif not self.plan.outline.contains(rect):
            hints.append("外周・穴付近　要確認")
        self.status.setText(P.distances(u,v,(box.XMin,box.XMax,box.YMin,box.YMax))+"\n"+"　".join(hints or ["離すと加工結果を計算します"]))

    def values(self):
        return {key:spin.value() for key,spin in self.fields.items()}

    def change(self,*args):
        if self.kind:
            self.settings[self.kind]=self.values()
            if self.kind in (SLIDE,RAIL):
                other=RAIL if self.kind==SLIDE else SLIDE
                opposite=self.settings.setdefault(other,defaults(other))
                for key in defaults(SLIDE):
                    opposite[key]=self.settings[self.kind][key]
        while self.form.rowCount():
            self.form.removeRow(0)
        self.kind=self.menu.currentText()
        kind=self.kind
        self.overlay.hide()
        self.snap.setVisible(kind!=FOOT)
        self.copies.clear()
        self.partner.setVisible(kind in (SLIDE,RAIL))
        self.partner.setText("凸　レールに切り替え" if kind==SLIDE else "凹　溝に切り替え")
        self.hint.setText(RECIPES[kind][0])
        self.fields={}
        for key,value in self.settings.get(kind,defaults(kind)).items():
            if "個数" in key:
                spin=Q.QSpinBox()
                spin.setRange(1,100)
                spin.setValue(int(value))
                spin.setSuffix(" 個")
                spin.setAccessibleName(key)
                spin.setKeyboardTracking(False)
            elif key=="皿の角度":
                spin=field(key,value,10,170,"°")
                spin.setSingleStep(1)
            else:
                optional=(kind==NUT and key=="通し穴の直径") or key=="開口幅"
                spin=field(key,value,0 if optional else .01)
            self.fields[key]=spin
            self.form.addRow(key,spin)
            spin.valueChanged.connect(self.schedule)
        self.position.setVisible(kind!=FOOT)
        self.degrees.setVisible(kind in ROTATABLE)
        self.angle_label.setVisible(kind in ROTATABLE)
        self.plan.setEnabled(kind!=FOOT)
        self.degrees.setToolTip("矢印で15°単位。任意の角度は直接入力してください。")
        self.plan.setCursor(C.Qt.ArrowCursor if kind==FOOT else C.Qt.CrossCursor)
        self.plan_label.setText("選択面の外周" if kind==FOOT else "Shift 縦横固定　Ctrl 複製　Alt 吸着解除")
        if kind in (NUT,SINK,BORE,COMB,CABLE):
            self.caution.setText("貫通加工は裏側の壁にも届きます。プレビューを回転して確認してください。")
        elif kind in (SLIDE,RAIL):
            self.caution.setText("台形は端から差し込みます。溝は端まで通し、レールの長さは相手に合わせてください。")
        elif kind==INSERT:
            self.caution.setText("初期値は一例です。金具の図面と実際の板厚を確認してください。")
        elif kind==FOOT:
            self.caution.setText("印刷時にベッドと接する面に使います。スライサーの補正設定と重複しないよう確認してください。")
        else:
            self.caution.setText("初期値は一例です。プレビューで位置と向きを確認してください。")
        self.schedule()

    def schedule(self,*args):
        self.plan.cached=None
        self.overlay.hide()
        self.op=None
        self.ok.setEnabled(False)
        self.plan.set_tool(None)
        self.status.setStyleSheet("color:#54687b")
        self.status.setText("プレビューを更新中…")
        self.timer.start(150)

    def render(self):
        self.timer.stop()
        self.overlay.hide()
        self.ok.setEnabled(False)
        self.op=None
        try:
            ops=[self.surface.run(self.kind,self.values(),x,y,
                         self.degrees.value() if self.kind in ROTATABLE else 0)
                 for x,y in self.copies+[(self.x.value(),self.y.value())]]
            op=ops[-1]
            if self.copies:
                tools=[o.tool for o in ops]
                for i,t in enumerate(tools):
                    if any(t.BoundBox.intersect(q.BoundBox) and t.distToShape(q)[0]<1e-6 for q in tools[:i]):
                        raise ValueError("加工同士が接触しています。位置を離すか Backspace で複製を戻してください。")
                tool=Part.makeCompound(tools)
                base=self.surface.base
                shape=base.fuse(tool) if self.kind in ADDITIVE else base.cut(tool)
                if not shape.Solids or not shape.isValid():
                    raise ValueError("複製位置を離してください。")
                op=Operation(shape,tool,f"{len(tools)} か所　Backspace で直前の複製を取り消します。")
            self.plan.set_tool(op.tool)
            self.preview.set_shape(transformed(op.shape,self.surface.frame.inverse()))
            self.status.setStyleSheet("color:#08776d")
            self.status.setText(op.note or "プレビュー中　確定するまで元の形は変わりません。")
            self.op=op
            self.ok.setEnabled(True)
            if self.kind!=FOOT:
                self.overlay.prepare()
                self.plan.guide()
                if any(not self.plan.outline.contains(self.plan.extent.translated(x,y))
                       for x,y in self.copies+[(self.x.value(),self.y.value())]):
                    self.status.setStyleSheet("color:#a44117")
                    self.status.setText("外周・穴付近です。加工結果を確認してください。　"+op.note)
        except Exception as exc:
            self.preview.set_shape(None)
            self.plan.set_tool(None)
            self.status.setStyleSheet("color:#b64918")
            self.status.setText(str(exc) if isinstance(exc,ValueError) else "加工できません。位置や寸法を調整してください。")

    def accept(self):
        for spin in list(self.fields.values())+[self.x,self.y,self.degrees]:
            spin.interpretText()
        if self.op is None:
            self.render()
        if self.op is not None:
            super().accept()


def dialog(panel,doc,selection,jig=False,slide=False):
    if len(selection)!=1 or len(selection[0].SubObjects)!=1:
        raise ValueError("加工する平らな面を1つ選び、「専用加工」を開いてください。象の足対策には底面を選びます。")
    s=selection[0]
    surface=Surface(s.Object,s.SubObjects[0])
    editor=Studio(panel,surface,jig)
    if slide:
        editor.menu.setCurrentText(SLIDE)
    try:
        if not (editor.exec() if hasattr(editor,"exec") else editor.exec_()):
            raise InterruptedError()
        return surface.commit(doc,editor.kind,editor.op)
    finally:
        editor.timer.stop()
        editor.deleteLater()

