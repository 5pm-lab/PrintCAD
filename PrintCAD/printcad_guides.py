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
        self.mode.addItems(["補助作図なし","直線を描く","四角形を描く","外周から内側","円・円弧","格子","点をクリックして配置"])
        self.mode.setAccessibleName("補助作図")
        self.mode.setParent(h)
        self.mode.hide()
        row.insertWidget(0,label("穴の配置","subtitle"))
        row.insertStretch(1)
        form.addRow(row)
        self.choices=Q.QButtonGroup(h)
        grid=Q.QGridLayout()
        grid.setSpacing(3)
        from printcad_design import icon
        for i,(key,title,glyph) in enumerate(((0,"単独","drill"),(6,"任意点","pointer"),
                (1,"直線","arrayline"),(4,"円周","circle"),(2,"四角","rectangle"),
                (3,"外周","offset"),(5,"格子","grid"))):
            b=Q.QToolButton()
            b.setCheckable(True)
            b.setText(title)
            b.setToolTip(self.mode.itemText(key) if key else "穴を1つ配置")
            b.setIcon(icon(glyph))
            b.setToolButtonStyle(C.Qt.ToolButtonTextBesideIcon)
            b.setSizePolicy(Q.QSizePolicy.Expanding,Q.QSizePolicy.Fixed)
            b.setStyleSheet("QToolButton{background:#f5f9fc;border:1px solid #ccdae4;border-radius:5px;padding:5px 1px;color:#16354b} QToolButton:hover{border-color:#137366} QToolButton:checked{background:#d6f5ef;border-color:#008575;color:#00554b}")
            self.choices.addButton(b,key)
            b.clicked.connect(lambda _,k=key:self.mode.setCurrentIndex(k))
            grid.addWidget(b,i//4,i%4)
        form.addRow(grid)
        self.group=Q.QWidget()
        box=Q.QFormLayout(self.group)
        box.setContentsMargins(0,0,0,0)
        box.setSpacing(5)
        legend=label("┄ 紫の破線は補助線（印刷されません）")
        legend.setStyleSheet("color:#7231b6;font-weight:bold")
        box.addRow(legend)
        self.rows=[]
        def number(key,value,lo,hi,suffix,modes,integer=False):
            from printcad_design import ScrubSpin
            field=Q.QSpinBox() if integer else ScrubSpin()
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
        self.method=Q.QComboBox()
        self.method.addItems(["個数で指定","間隔で指定"])
        self.method.currentIndexChanged.connect(self.switch_method)
        box.addRow(self.method)
        self.shift=number("開始位置の移動",0,-10000,10000," mm",())
        self.spacing=number("最大間隔",0,0,10000," mm",(3,))
        self.angular=number("最大角度",0,0,360,"°",(4,))
        self.radius=number("配置半径",10,.01,10000," mm",(4,))
        self.arc_details=button("角度の詳細")
        self.arc_details.setCheckable(True)
        self.arc_details.setAutoDefault(False)
        self.arc_details.toggled.connect(self.change)
        box.addRow(self.arc_details)
        self.angle=number("開始角度",0,-360,360,"°",(4,))
        self.span=number("配置範囲",360,.01,360,"°",(4,))
        self.count=number("個数 / 横",3,2,64," 個",(1,2,3,4,5),True)
        self.pitch=number("穴の間隔",0,0,10000," mm",(1,))
        self.vertical=number("縦の個数",2,2,24," 個",(2,5) if self.circle else (2,3,5),True)
        self.previous_pitch={}
        for field in (self.spacing,self.angular,self.pitch):
            field.setSpecialValueText("自動")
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

    def switch_method(self,index):
        field={1:self.pitch,3:self.spacing,4:self.angular}.get(self.mode.currentIndex())
        if field is not None:
            if not index and field.value():
                self.previous_pitch[field]=field.value()
            field.setValue(self.previous_pitch.get(field,45 if field is self.angular else 10) if index else 0)

    def restart(self,*args):
        self.start=self.end=self.hover=None
        m=self.mode.currentIndex()
        self.choices.button(m).setChecked(True)
        self.manual=[]
        self.batch.blockSignals(True)
        self.batch.setChecked(m==6)
        self.batch.blockSignals(False)
        self.batch.setVisible(m!=6)
        self.group.setVisible(bool(m))
        self.redraw.setVisible(m in (1,2,4,6))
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
        n=self.station_count(wire.Length,n)
        self.points=[self.local(p) for p in stations(wire,n,self.shift.value())]
        self.wire=wire
        self.path=path
        self.targets.extend(marks)
        self.message=f"外周に {n}個・{wire.Length/n:.2f} mm 間隔"

    def station_count(self,length,n):
        pitch=self.spacing.value()
        count=max(2,math.ceil(length/pitch-1e-9)) if pitch else n
        if count>64:
            raise OverflowError()
        return count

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
        self.arc_details.setVisible(m==4)
        self.arc_details.setText(("▾ " if self.arc_details.isChecked() else "▸ ")+
                                 f"開始 {self.angle.value():g}°　範囲 {self.span.value():g}°")
        for name,field,_ in self.rows:
            if field is self.angle or field is self.span:
                name.setVisible(m==4 and self.arc_details.isChecked())
                field.setVisible(m==4 and self.arc_details.isChecked())
        follow=m==3 and not self.circle and (not self.rect or self.uniform.isChecked())
        for name,field,modes in self.rows:
            if field is self.shift or field is self.vertical:
                show=follow if field is self.shift else m in modes and not follow
                name.setVisible(show)
                field.setVisible(show)
            if field is self.count:
                name.setText("穴の個数" if follow or m in (1,4) or (m==3 and self.circle) else "横の個数")
        by_length=m==3 and (follow or self.circle is not None)
        active={1:self.pitch,4:self.angular}.get(m,self.spacing if by_length else None)
        self.method.setVisible(active is not None)
        self.method.blockSignals(True)
        self.method.setItemText(0,"個数で指定" if m!=1 else "始点と終点を等分")
        self.method.setItemText(1,"角度で指定" if m==4 else "個数と間隔で指定" if m==1 else "間隔で指定")
        self.method.setCurrentIndex(int(bool(active and active.value())))
        self.method.blockSignals(False)
        for name,field,modes in self.rows:
            if field in (self.spacing,self.angular,self.pitch):
                show=field is active and bool(field.value())
            elif field is self.count:
                show=m in modes and not (active and active.value() and m!=1)
            else:
                continue
            name.setVisible(show)
            field.setVisible(show)
        self.count.setEnabled(not ((by_length and self.spacing.value()) or (m==4 and self.angular.value())))
        n,k=self.count.value(),self.vertical.value()
        if m==6:
            self.points=self.manual[:]
            self.message=f"{len(self.points)} / 64 点　クリックで追加・同じ点で解除"
        elif m in (1,2) and self.end is None:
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
            except OverflowError:
                self.message="64個を超えます。最大間隔を広げてください。"
            except Exception:
                self.message="輪郭を1本にできません。余白を小さくするか、別の作図方法を選んでください。"
        elif m==3 and self.circle:
            center,r=self.circle
            r-=self.margin.value()
            if r<=0:
                self.message="余白を小さくしてください"
            else:
                try:
                    n=self.station_count(math.tau*r,n)
                except OverflowError:
                    n=0
                self.points=[center+cmath.rect(r,math.tau*i/n) for i in range(n)]
                self.path=[center+cmath.rect(r,math.tau*i/128) for i in range(129)]
                self.message=f"角度間隔 {360/n:.2f}° · 弧長 {math.tau*r/n:.2f} mm" if n else "64個を超えます。間隔を広げてください。"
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
            if self.angular.value():
                n=max(2,math.ceil(span/self.angular.value()-1e-9)+int(span<360))
            step=span/(n if span==360 else n-1)
            def at(deg):
                return center+cmath.rect(self.radius.value(),math.radians(self.angle.value()+deg))
            self.points=[at(step*i) for i in range(n)] if n<=64 else []
            self.path=[at(span*i/128) for i in range(129)]
            self.message=f"{n}個・{step:.2f}°間隔"+(" · クリックで中心指定" if self.start is None else " · 描き直すで中心変更")
            if n>64:
                self.message="64個を超えます。最大角度を広げてください。"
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
        if m==6:
            q=self.pick(p)
            pixel=self.h.surface.screen(self.world(p))
            near=next((i for i,t in enumerate(self.manual)
                       if abs(q-t)<1e-6 or (self.h.surface.screen(self.world(t))-pixel).manhattanLength()<8),None)
            if near is not None:
                self.manual.pop(near)
            elif len(self.manual)<64:
                self.manual.append(q)
            self.change()
            return True
        if m in (1,2) and self.end is None:
            q=self.pick(p)
            if self.start is None:
                self.start=q
            elif abs(q-self.start)>.001 and (m==1 or min(abs((q-self.start).real),abs((q-self.start).imag))>.001):
                self.end=q
            self.change()
            return True
        if m==4 and self.start is None:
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
        for i,q in enumerate(self.points,1):
            p=project(q)
            if self.mode.currentIndex()==6:
                painter.drawText(p.x()+6,p.y()-5,str(i))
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

