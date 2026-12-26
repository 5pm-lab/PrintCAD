"""Temporary planar construction graphics. All coordinates are in face-local mm."""
import math
import cmath
import Part
from printcad_design import Q,C,G,button,label


def divisions(a,b,n):
    return [a+(b-a)*i/(n-1) for i in range(n)]


def cross(a,b):
    return (a.conjugate()*b).imag


def intersections(first,second):
    a,b=first
    c,d=second
    den=cross(b-a,d-c)
    if abs(den)>1e-9:
        t=cross(c-a,d-c)/den
        u=cross(c-a,b-a)/den
        if 0<=t<=1 and 0<=u<=1:
            yield a+t*(b-a)


def inset(outer,margin):
    """Keep exactly one closed contour inside the original boundary."""
    if not margin:
        return outer
    shape=outer.makeOffset2D(-margin,0)
    if shape.isNull() or len(shape.Wires)!=1:
        raise ValueError()
    wire=shape.Wires[0]
    if not wire.isClosed() or not wire.isValid():
        raise ValueError()
    face=Part.Face(wire)
    if not face.isValid():
        # OCC may reject a face bounded by GeomOffsetCurve. Validate its
        # NURBS representation, keeping the exact curve for spacing.
        face=Part.Face(wire.toNurbs())
    original=Part.Face(outer)
    if (not face.isValid() or not 0<face.Area<original.Area or
            not original.isInside(wire.Vertexes[0].Point,1e-6,True) or
            abs(outer.distToShape(wire)[0]-margin)>.005):
        raise ValueError()
    return wire


def along(edge,distance):
    if edge.Orientation=="Reversed":
        distance=edge.Length-distance
    if distance<=1e-8:
        return edge.valueAt(edge.FirstParameter)
    if distance>=edge.Length-1e-8:
        return edge.valueAt(edge.LastParameter)
    return edge.valueAt(edge.getParameterByLength(distance))


def stations(wire,count,shift):
    """Measure distance on the actual arcs and splines, not display chords."""
    edges=wire.OrderedEdges
    step=wire.Length/count
    for i in range(count):
        distance=(shift+i*step)%wire.Length
        for edge in edges:
            if distance<=edge.Length+1e-8:
                yield along(edge,distance)
                break
            distance-=edge.Length
        else:
            raise ValueError()


class Guides:
    def __init__(self,h,form):
        self.h=h
        self.start=self.hover=self.hit=None
        self.edges=[]
        self.base=[]
        def local(p):
            v=p-h.origin
            return complex(v.dot(h.right),v.dot(h.up))
        self.local=local
        self.cached=None
        for e in h.face.OuterWire.Edges:
            if isinstance(e.Curve,Part.Line):
                a,b=local(e.Vertexes[0].Point),local(e.Vertexes[-1].Point)
                self.edges.append((a,b))
                self.base.extend([(a,"端点"),(b,"端点"),((a+b)/2,"中点")])
            elif isinstance(e.Curve,Part.Circle):
                self.base.append((local(e.Curve.Center),"円の中心" if e.isClosed() else "円弧の中心"))
        self.mid=local(h.face.CenterOfMass)
        self.neighbors=[]
        for wire in h.face.Wires:
            if wire.isSame(h.face.OuterWire):
                continue
            edges=wire.Edges
            if edges and isinstance(edges[0].Curve,Part.Circle):
                curve=edges[0].Curve
                if all(isinstance(e.Curve,Part.Circle) and (e.Curve.Center-curve.Center).Length<1e-5
                       and abs(e.Curve.Radius-curve.Radius)<1e-5 for e in edges):
                    self.neighbors.append(local(curve.Center))
        self.base.append((self.mid,"面の中心"))
        self.circle=None
        outer=h.face.OuterWire.Edges
        if len(outer)==1 and isinstance(outer[0].Curve,Part.Circle) and outer[0].isClosed():
            self.circle=local(outer[0].Curve.Center),outer[0].Curve.Radius
        self.rect=None
        if len(self.edges)==4 and len(h.face.OuterWire.Edges)==4:
            pts=[a for pair in self.edges for a in pair]
            x,y=min(p.real for p in pts),min(p.imag for p in pts)
            w=max(p.real for p in pts)-x
            height=max(p.imag for p in pts)-y
            if all(min(abs((a-b).real),abs((a-b).imag))<1e-6 for a,b in self.edges):
                self.rect=complex(x,y),w,height
        row=Q.QHBoxLayout()
        self.snap=Q.QCheckBox("スナップ")
        self.snap.setChecked(True)
        self.snap.toggled.connect(self.clear_hit)
        row.addWidget(self.snap)
        self.mode=Q.QComboBox()
        self.mode.addItems(["補助作図なし","直線を描く","四角形を描く","外周から内側","円・円弧","格子"])
        self.mode.setAccessibleName("補助作図")
        row.addWidget(self.mode,1)
        form.addRow(row)
        self.group=Q.QWidget()
        box=Q.QFormLayout(self.group)
        box.setContentsMargins(0,0,0,0)
        box.setSpacing(5)
        legend=label("┄ 紫の破線は補助線（印刷されません）")
        legend.setStyleSheet("color:#7231b6;font-weight:bold")
        box.addRow(legend)
        self.rows=[]
        def number(key,value,lo,hi,suffix,modes,integer=False):
            field=Q.QSpinBox() if integer else Q.QDoubleSpinBox()
            field.setRange(lo,hi)
            field.setValue(value)
            field.setSuffix(suffix)
            field.setAccessibleName(key)
            field.setKeyboardTracking(False)
            field.valueChanged.connect(self.change)
            name=label(key)
            box.addRow(name,field)
            self.rows.append([name,field,modes])
            return field
        self.margin=number("外周から",5,0,10000," mm",(3,5))
        self.uniform=Q.QCheckBox("輪郭全体を等間隔にする")
        self.uniform.toggled.connect(self.change)
        box.addRow(self.uniform)
        self.shift=number("開始位置の移動",0,-10000,10000," mm",())
        self.radius=number("配置半径",10,.01,10000," mm",(4,))
        self.angle=number("開始角度",0,-360,360,"°",(4,))
        self.span=number("配置範囲",360,.01,360,"°",(4,))
        self.count=number("個数 / 横",3,2,64," 個",(1,2,3,4,5),True)
        self.pitch=number("間隔（0で自動）",0,0,10000," mm",(1,))
        self.vertical=number("縦の個数",2,2,24," 個",(2,5) if self.circle else (2,3,5),True)
        self.hint=label("")
        self.hint.setWordWrap(True)
        box.addRow(self.hint)
        self.redraw=button("描き直す")
        self.redraw.setAutoDefault(False)
        self.redraw.clicked.connect(self.restart)
        box.addRow(self.redraw)
        self.batch=Q.QCheckBox("等分点に一括配置")
        self.batch.toggled.connect(self.change)
        box.addRow(self.batch)
        form.addRow(self.group)
        self.mode.currentIndexChanged.connect(self.restart)
        self.restart()

    def clear_hit(self,*args):
        self.hit=None
        self.h.surface.update()

    def restart(self,*args):
        self.start=self.end=self.hover=None
        self.batch.setChecked(False)
        m=self.mode.currentIndex()
        self.group.setVisible(bool(m))
        self.redraw.setVisible(m in (1,2,4))
        for name,field,modes in self.rows:
            name.setVisible(m in modes)
            field.setVisible(m in modes)
        self.change()
        if hasattr(self.h,"card"):
            self.h.resize_card()

    def contour(self,n):
        margin=self.margin.value()
        if self.cached is None or self.cached[0]!=margin:
            wire=inset(self.h.face.OuterWire,margin)
            path=[]
            marks=[]
            for e in wire.OrderedEdges:
                samples=e.discretize(Deflection=.025)
                if (samples[-1]-along(e,0)).Length<(samples[0]-along(e,0)).Length:
                    samples.reverse()
                path.extend(self.local(p) for p in samples)
                marks.extend([(self.local(along(e,0)),"端点"),
                              (self.local(along(e,e.Length/2)),"中点")])
                if isinstance(e.Curve,Part.Circle):
                    marks.append((self.local(e.Curve.Center),"円弧の中心"))
            self.cached=margin,wire,path,marks
        _,wire,path,marks=self.cached
        self.points=[self.local(p) for p in stations(wire,n,self.shift.value())]
        self.wire=wire
        self.path=path
        self.targets.extend(marks)
        self.message=f"輪郭に沿って {wire.Length/n:.2f} mm 間隔"

    def change(self,*args):
        self.clear_hit()
        self.segments=[]
        self.points=[]
        self.targets=list(self.base)
        self.path=[]
        self.message=""
        m=self.mode.currentIndex()
        self.wire=None
        self.uniform.setVisible(m==3 and bool(self.rect))
        follow=m==3 and not self.circle and (not self.rect or self.uniform.isChecked())
        for name,field,modes in self.rows:
            if field is self.shift or field is self.vertical:
                show=follow if field is self.shift else m in modes and not follow
                name.setVisible(show)
                field.setVisible(show)
            if field is self.count:
                name.setText("穴の個数" if follow or m in (1,4) or (m==3 and self.circle) else "横の個数")
        n,k=self.count.value(),self.vertical.value()
        if m in (1,2) and self.end is None:
            self.message="面の始点をクリック" if self.start is None else "終点をクリックしてください"
        elif m==1:
            self.segments=[(self.start,self.end)]
            if self.pitch.value():
                delta=self.end-self.start
                self.points=[self.start+delta/abs(delta)*i*self.pitch.value() for i in range(n)]
                self.segments=[(self.start,self.points[-1])]
            else:
                self.points=divisions(self.start,self.end,n)
            self.message=f"間隔 {abs(self.points[1]-self.points[0]):.3f} mm"
        elif follow:
            try:
                self.contour(n)
            except Exception:
                self.message="輪郭を1本にできません。余白を小さくするか、別の作図方法を選んでください。"
        elif m==3 and self.circle:
            center,r=self.circle
            r-=self.margin.value()
            if r<=0:
                self.message="余白を小さくしてください"
            else:
                self.points=[center+cmath.rect(r,math.tau*i/n) for i in range(n)]
                self.path=[center+cmath.rect(r,math.tau*i/128) for i in range(129)]
                self.message=f"角度間隔 {360/n:.2f}°"
        elif m in (2,3,5):
            if m==2:
                a,c=self.start,self.end
                w,height=(c-a).real,(c-a).imag
            elif self.rect:
                a,w,height=self.rect
                t=self.margin.value()
                a+=complex(t,t)
                w-=2*t
                height-=2*t
                if min(w,height)<=0:
                    self.message="余白を小さくしてください"
            else:
                self.message="格子は長方形の面に対応します。"
            if not self.message:
                b,c,d=a+w,a+w+height*1j,a+height*1j
                self.segments=[(a,b),(b,c),(c,d),(d,a)]
                self.targets.append(((a+c)/2,"中心"))
                xs=divisions(a,b,n)
                ys=divisions(a,d,k)
                if m==5:
                    self.segments.extend((p,p+d-a) for p in xs[1:-1])
                    self.segments.extend((p,p+b-a) for p in ys[1:-1])
                self.points=[x+y-a for i,x in enumerate(xs) for j,y in enumerate(ys)
                             if m==5 or i in (0,n-1) or j in (0,k-1)]
                self.message=f"横 {abs(w)/(n-1):.2f} · 縦 {abs(height)/(k-1):.2f} mm"
        elif m==4:
            center=self.mid if self.start is None else self.start
            self.targets.append((center,"円の中心"))
            span=self.span.value()
            step=span/(n if span==360 else n-1)
            def at(deg):
                return center+cmath.rect(self.radius.value(),math.radians(self.angle.value()+deg))
            self.points=[at(step*i) for i in range(n)]
            self.path=[at(span*i/128) for i in range(129)]
            self.message=f"角度間隔 {step:.2f}°"+(" · クリックで中心指定" if self.start is None else "")
        for a,b in self.segments:
            self.targets.extend([(a,"端点"),(b,"端点"),((a+b)/2,"中点")])
            for edge in self.edges:
                self.targets.extend((p,"交点") for p in intersections((a,b),edge))
        self.targets.extend((p,"交点" if m==5 else "等分点") for p in self.points)
        self.hint.setText(self.message)
        self.blocked=bool(m and not self.points)
        if hasattr(self.h,"scroll"):
            C.QTimer.singleShot(0,self.h.resize_card)
        self.batch.setEnabled(bool(self.points))
        self.batch.setText(f"等分点に一括配置（{len(self.points)}個）" if self.points else "等分点に一括配置")
        if hasattr(self.h,"ok"):
            self.h.request()

    def world(self,p):
        return self.h.origin+self.h.right*p.real+self.h.up*p.imag

    def pick(self,p):
        self.hit=None
        if not self.snap.isChecked():
            return p
        s=self.h.surface
        frame=s.frame()
        def project(x):
            return s.screen(self.world(x),frame)
        pos=project(p)
        best=13
        # Prefer construction points when an original vertex or center
        # projects to effectively the same pixel.
        for q,name in reversed(self.targets):
            delta=project(q)-pos
            dist=math.hypot(delta.x(),delta.y())
            if dist<best and (self.hit is None or best-dist>1):
                best=dist
                self.hit=(q,name)
        if not self.hit:
            for a,b in self.segments:
                t=((p-a)/(b-a)).real
                if 0<=t<=1:
                    q=a+(b-a)*t
                    if (project(q)-pos).manhattanLength()<8:
                        self.hit=(q,"補助線")
                        break
            if self.wire is not None:
                nearest=Part.Vertex(self.world(p)).distToShape(self.wire)[1]
                if nearest:
                    q=self.local(nearest[0][1])
                    if (project(q)-pos).manhattanLength()<8:
                        self.hit=(q,"輪郭")
            elif self.path and self.mode.currentIndex()==3:
                center,r=self.circle
                q=center+cmath.rect(r-self.margin.value(),cmath.phase(p-center))
                if (project(q)-pos).manhattanLength()<8:
                    self.hit=(q,"円周")
            elif self.path:
                center=self.mid if self.start is None else self.start
                angle=(math.degrees(cmath.phase(p-center))-self.angle.value())%360
                q=center+cmath.rect(self.radius.value(),cmath.phase(p-center))
                if angle<=self.span.value() and (project(q)-pos).manhattanLength()<8:
                    self.hit=(q,"円周")
        if not self.hit and self.h.surface.grab_delta is not None:
            center=self.rect[0]+complex(self.rect[1],self.rect[2])/2 if self.rect else self.mid
            axes=[center]+self.neighbors
            for target in sorted(axes,key=lambda a:min(abs((a-p).real),abs((a-p).imag))):
                q=min((complex(target.real,p.imag),complex(p.real,target.imag)),key=lambda a:abs(a-p))
                if (project(q)-pos).manhattanLength()<=5:
                    self.hit=(q,"中央" if target==center else "穴と整列")
                    break
        return self.hit[0] if self.hit else p

    def dimensions(self,painter,frame):
        """Display transient center distances while the mouse is down."""
        h=self.h
        if h.surface.grab_delta is None or self.batch.isChecked():
            return
        p=self.local(h.center)
        def at(q):
            return h.surface.screen(self.world(q),frame)
        painter.save()
        painter.setPen(G.QPen(G.QColor("#1769a0"),1.6,C.Qt.DashLine))
        captions=[]
        if self.rect:
            a,w,height=self.rect
            x,y=(p-a).real,(p-a).imag
            captions.append(f"左右 {x:.2f} / {w-x:.2f}   上下 {height-y:.2f} / {y:.2f} mm")
            for flag,u,v in ((abs(2*x-w)<.002,a+w/2,a+w/2+height*1j),
                             (abs(2*y-height)<.002,a+height*.5j,a+w+height*.5j)):
                if flag:
                    captions.append("余白均等")
                    painter.drawLine(at(u),at(v))
        else:
            dist=h.face.OuterWire.distToShape(Part.Vertex(h.center))[0]
            captions.append(f"中心から外周 {dist:.2f} mm")
        if self.neighbors:
            other=min(self.neighbors,key=lambda q:abs(p-q))
            captions.append(f"最寄りの穴まで中心間 {abs(p-other):.2f} mm")
            painter.drawLine(at(p),at(other))
            for q in self.neighbors:
                if min(abs((q-p).real),abs((q-p).imag))<.001:
                    painter.drawLine(at(p),at(q))
        text="   ·   ".join(dict.fromkeys(captions))
        box=C.QRect(6,h.surface.height()-60,h.surface.width()-12,54)
        painter.fillRect(box,G.QColor(21,53,71,230))
        painter.setPen(G.QColor("white"))
        painter.drawText(box,C.Qt.AlignCenter|C.Qt.TextWordWrap,text)
        painter.restore()

    def click(self,p):
        m=self.mode.currentIndex()
        if m in (1,2) and self.end is None:
            q=self.pick(p)
            if self.start is None:
                self.start=q
            elif abs(q-self.start)>.001 and (m==1 or min(abs((q-self.start).real),abs((q-self.start).imag))>.001):
                self.end=q
            self.change()
            return True
        if m==4 and self.start is None and not self.batch.isChecked():
            self.start=self.pick(p)
            self.change()
            return True
        return self.batch.isChecked()

    def draw(self,painter,frame):
        def project(p):
            return self.h.surface.screen(self.world(p),frame)
        painter.save()
        ink=G.QColor("#802acf")
        segments=list(self.segments)
        if self.start is not None and self.end is None and self.hover is not None and self.mode.currentIndex() in (1,2):
            segments.append((self.start,self.hover))
        lines=[(project(a),project(b)) for a,b in segments]
        path=G.QPolygonF([C.QPointF(project(p)) for p in self.path])
        for color,width in [(G.QColor("white"),3),(ink,1.6)]:
            painter.setPen(G.QPen(color,width,C.Qt.DashLine))
            for a,b in lines:
                painter.drawLine(a,b)
            if self.path:
                painter.drawPolyline(path)
        painter.setPen(G.QPen(ink,1.6))
        painter.setBrush(G.QColor("white"))
        for q in self.points:
            p=project(q)
            painter.drawRect(p.x()-3,p.y()-3,6,6)
        if self.hit:
            q,name=self.hit
            p=project(q)
            painter.setBrush(C.Qt.NoBrush)
            painter.drawEllipse(p,10,10)
            box=C.QRect(max(0,min(p.x()+14,self.h.surface.width()-90)),max(0,p.y()-36),86,26)
            painter.fillRect(box,ink)
            painter.setPen(G.QColor("white"))
            painter.drawText(box,C.Qt.AlignCenter,name)
        painter.restore()

