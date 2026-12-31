"""Paint sketch editor. Model coordinates are local mm, with Y pointing up."""
import math
import printcad_paint_assist as Assist
import FreeCAD as App
import Part
from printcad_design import Q,C,G,button,label,STYLE,active_tool
import printcad_paint_model as M
from printcad_design import is_dark
from printcad_paint_extra import Aids
from printcad_guides import inset,along

def basis_icon(sides,flat):
    """Top view with the same orientation for both measurement choices."""
    pix=G.QPixmap(132,132)
    pix.fill(C.Qt.transparent)
    p=G.QPainter(pix)
    p.setRenderHint(G.QPainter.Antialiasing)
    p.scale(3,3)
    p.translate(22,22)
    pts=[C.QPointF(18*math.cos(i*math.tau/sides),-18*math.sin(i*math.tau/sides))
         for i in range(sides)]
    p.setBrush(G.QColor("#f4fbfc"))
    p.setPen(G.QPen(G.QColor("#275973"),1.5))
    p.drawPolygon(G.QPolygonF(pts))
    end=(pts[0]+pts[1])/2 if flat else pts[0]
    p.setPen(G.QPen(G.QColor("#d45308"),2.5))
    p.drawLine(C.QPointF(),end)
    p.setPen(C.Qt.NoPen)
    p.setBrush(G.QColor("#d45308"))
    p.drawEllipse(end,3,3)
    p.setBrush(G.QColor("#173e52"))
    p.drawEllipse(C.QPointF(),2.3,2.3)
    p.end()
    pix.setDevicePixelRatio(3)
    return G.QIcon(pix)


def point(v):
    return complex(v.x,v.y)

def outline(w):
    return [point(p) for p in w.discretize(Deflection=.025)]

def paths(shape):
    return [[outline(w) for w in f.Wires] for f in shape.Faces] if shape is not None else []

def poly(pts):
    return G.QPolygonF([C.QPointF(p.real,p.imag) for p in pts])

def xy(pos):
    return complex(pos.x(),pos.y())

class Canvas(Q.QWidget):
    def __init__(self,ui):
        super().__init__()
        self.ui=ui
        self.setMouseTracking(True)
        self.setFocusPolicy(C.Qt.ClickFocus)
        self.setCursor(C.Qt.CrossCursor)
        self.setMinimumSize(340,260)
        self.scale=10
        self.center=0j
        self.start=self.pan=self.selection=self.hit=None
        self.cursor=0j
        self.issues=[]
        self.proposed=[]
        self.pick_at=0j
        self.vertices=[]
        self.bends=[]
        self.arc_end=None
        self.pointer=None
        self.cells=set()
        self.live=C.QTimer(self)
        self.live.setSingleShot(True)
        self.live.timeout.connect(self.live_preview)
        self.guides=[]
        self.targets=[]
        self.segments=[]
        self.reset_regions()
        self.back=paths(ui.project.face)
        self.layers=[]
        self.picked=None
        self.dim_hits=[]
        self.dim_drag=None
        self.variant=None
        self.variant_error=False
        self.reference=None
        self.dim_timer=C.QTimer(self)
        self.dim_timer.setSingleShot(True)
        self.dim_timer.timeout.connect(self.preview_dimension)
        self.shift=0j
        self.candidates=[]

    def fit(self):
        shapes=[l.shape for l in self.ui.local_layers() if l.shape is not None]
        if self.ui.local_face() is not None:
            shapes.append(self.ui.local_face())
        b=App.BoundBox()
        for s in shapes:
            b.add(s.BoundBox)
        use_image=not self.ui.aids.image.isNull()
        if use_image:
            half=self.ui.aids.extent()
            b.add(M.vec(self.ui.aids.picture_center-half))
            b.add(M.vec(self.ui.aids.picture_center+half))
        self.center=point(b.Center) if shapes or use_image else 0j
        if self.ui.current().revolve:
            b.add(M.vec(0j))
            self.center=point(b.Center) if shapes or use_image else 16+12j
        self.scale=min(self.width()/max(10,b.XLength if shapes or use_image else 60),
                       self.height()/max(10,b.YLength if shapes or use_image else 40))*.8
        self.update()

    def origin(self):
        return complex(self.width()/2,self.height()/2)-self.center.conjugate()*self.scale

    def local(self,pos):
        return ((xy(pos)-self.origin())/self.scale).conjugate()

    def wheelEvent(self,event):
        pos=event.position() if hasattr(event,"position") else event.pos()
        before=self.local(pos)
        reverse=App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD").GetBool("ReverseZoom",False)
        self.scale=max(.05,min(1000,self.scale*1.25**(event.angleDelta().y()/(-120 if reverse else 120))))
        self.center+=before-self.local(pos)
        self.update()

    def refresh(self):
        self.issues,self.proposed=[],[]
        self.back=paths(self.ui.local_face())
        self.layers=[paths(l.shape) if l.workspace is self.ui.current().workspace else [] for l in self.ui.project.layers]
        self.ui.aids.references()
        self.guide()

    def guide(self,*args):
        self.guides=[]
        self.reset_regions()
        self.targets=[(0j,"原点")]
        self.contour=None
        self.hit=None
        for a,b in self.segments:
            self.targets.extend([(a,"端点"),(b,"端点"),((a+b)/2,"中点")])
        from printcad_guides import intersections
        for i,s in enumerate(self.segments):
            for t in self.segments[:i]:
                self.targets.extend((p,"交点") for p in intersections(s,t))
        face=self.ui.local_face()
        if face is None:
            for l in self.ui.local_layers():
                if l.shape is not None:
                    face=max(l.shape.Faces,key=lambda f:f.Area)
                    break
        if face is not None:
            wires=[face.OuterWire]
            if self.ui.offset.isChecked():
                try:
                    self.contour=inset(wires[0],self.ui.margin.value())
                    self.guides=[outline(self.contour)]
                    wires.append(self.contour)
                except Exception:
                    self.ui.message("補助線を作れません。外周からの距離を小さくしてください。")
            for w in wires:
                for e in w.Edges:
                    self.targets.extend([(point(along(e,0)),"端点"),(point(along(e,e.Length/2)),"中点")])
                    if isinstance(e.Curve,Part.Circle):
                        self.targets.append((point(e.Curve.Center),"円の中心"))
        self.update()

    def reset_regions(self):
        self.regions=None
        self.region_index=None
        self.region_paths=[]

    def locate_region(self,raw):
        layer=self.ui.current()
        if self.regions is None:
            self.regions=M.guide_regions(self.segments,self.contour)
        pos=M.vec(raw)
        index=next((i for i,f in enumerate(self.regions) if f.isInside(pos,1e-6,False)),None)
        if index!=self.region_index:
            self.region_index=index
            self.region_paths=[]
            if index is not None and self.ui.tool=="領域追加":
                self.region_paths=paths(self.regions[index])
            elif index is not None and layer.shape is not None:
                self.region_paths=paths(layer.shape.common(self.regions[index]))
            self.update()
        return self.regions[index] if index is not None else None

    def remove_inside(self,raw):
        try:
            layer=self.ui.current()
            if layer.shape is None:
                raise ValueError("今のレイヤーに削る図形がありません。図形のあるレイヤーを選んでください。")
            part=self.locate_region(raw)
            if part is None:
                raise ValueError("紫の補助線で閉じた領域の内側をクリックしてください。")
            if not self.region_paths:
                raise ValueError("この範囲には削る部分がありません。")
            result=M.combine(layer.shape,part,True)
            if result is not None and result.Area>=layer.shape.Area-1e-8:
                raise ValueError("この範囲には削る部分がありません。")
            self.ui.paint(result,layer.items()+((part,True),))
        except Exception as exc:
            self.ui.message(str(exc))

    def cell_center(self,raw):
        step=self.ui.step()
        cell=complex(math.floor(raw.real/step)+.5,math.floor(raw.imag/step)+.5)*step
        origin=self.start if self.start is not None else self.ui.aids.last
        if origin is not None and self.ui.angle.isChecked():
            delta=cell-origin
            direction=round(math.atan2(delta.imag,delta.real)*4/math.pi)
            dx,dy=round(math.cos(direction*math.pi/4)),round(math.sin(direction*math.pi/4))
            n=round((dx*delta.real+dy*delta.imag)/(step*(dx*dx+dy*dy)))
            cell=origin+complex(dx,dy)*n*step
        return cell

    def line_point(self,raw):
        if self.ui.tool=="直線" and self.ui.center_snap.isChecked():
            self.ui.aids.axes=[]
            self.hit="マス中心"
            self.ui.aids.note,self.ui.aids.reference="",None
            q=self.cell_center(raw)
            if self.ui.aids.align.isChecked():
                Assist.infer(self.ui.aids,raw,q,True)
            return q
        return self.ui.aids.aligned(raw,self.snap(raw))

    def snap(self,p):
        self.hit=None
        if self.can_close() and abs(p-self.vertices[0])*self.scale<min(12,max(5,self.ui.step()*self.scale*.65)):
            self.hit="閉じる"
            return self.vertices[0]
        if self.ui.aids.closing(p):
            self.hit="閉じる"
            return self.ui.aids.first
        step=self.ui.step()
        q=complex(round(p.real/step),round(p.imag/step))*step
        if self.ui.snap.isChecked():
            t,name=min(self.targets,key=lambda item:abs(p-item[0]))
            # Keep distinct grid points reachable at low magnification.
            tolerance=max(2.5,min(9,.45*step*self.scale))
            if abs(t-p)*self.scale<tolerance:
                self.hit=name
                return t
            for a,b in self.segments:
                r=((p-a)/(b-a)).real
                if 0<=r<=1 and abs(a+r*(b-a)-p)*self.scale<6:
                    self.hit="補助線"
                    return a+r*(b-a)
            if self.contour is not None:
                near=Part.Vertex(M.vec(p)).distToShape(self.contour)[1]
                if near and (near[0][0]-near[0][1]).Length*self.scale<6:
                    self.hit="輪郭"
                    return point(near[0][1])
        origin=self.start if self.start is not None else self.ui.aids.last
        if self.vertices:
            origin=self.vertices[-1]
        if self.arc_end is None and origin is not None and self.ui.tool in ("直線","補助線","輪郭") and self.ui.angle.isChecked():
            d=q-origin
            a=round(math.atan2(d.imag,d.real)*4/math.pi)*math.pi/4
            v=complex(math.cos(a),math.sin(a))
            length=round((d/v).real*max(abs(v.real),abs(v.imag))/step)*step/max(abs(v.real),abs(v.imag))
            self.hit="45°刻み"
            return origin+length*v
        return q

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self.ui,"quick") and not self.ui.quick.isHidden():
            self.ui.place_quick()

    def pick_figure(self,index):
        self.dim_hits=[]
        self.picked=index
        self.shift=0j
        self.pick_paths=[]
        if index is not None:
            shape,erase=self.ui.current().items()[index]
            for wires in paths(shape):
                path=G.QPainterPath()
                for pts in wires:
                    path.addPolygon(poly(pts))
                self.pick_paths.append(path)
            self.ui.help.setText(("切り抜き" if erase else "図形")+"を選択中  ·  寸法を左右ドラッグ／ダブルクリックで入力  ·  紫は位置の基準")
        elif self.ui.tool=="範囲":
            self.ui.help.setText("クリックで図形を選択  ·  ドラッグで範囲を囲む  ·  Escで解除")
        self.ui.update_tools()
        self.update()

    def can_close(self):
        return (self.ui.tool=="輪郭" and self.arc_end is None and
                (len(self.vertices)>=3 or len(self.vertices)==2 and
                 (self.bends[0] is not None or self.ui.arc_next.isChecked())))

    def clear_path(self):
        self.issues,self.proposed=[],[]
        self.vertices.clear()
        self.bends.clear()
        self.arc_end=None
        self.live.stop()
        self.hit=None
        self.update()

    def path_status(self):
        self.issues,self.proposed=[],[]
        self.ui.update_tools()
        self.ui.ok.setEnabled(False)
        self.ui.status.setStyleSheet("color:#146859")
        if self.arc_end is not None:
            msg="③ 円弧が通る点をクリックして膨らみを決めます。"
        elif self.ui.tool=="円弧" or self.ui.arc_next.isChecked():
            msg="② 円弧の終点をクリックしてください。"
        else:
            msg="直線の終点をクリック。円弧にするには「次の辺」→「円弧」または A キー。"
        self.ui.status.setText(msg)
        self.update()

    def back_vertex(self):
        if self.arc_end is not None:
            self.arc_end=None
            self.live.stop()
            self.ui.preview.set_shape(self.ui.result)
        elif self.vertices:
            end=self.vertices.pop()
            if self.bends and self.bends.pop() is not None:
                self.ui.arc_next.setChecked(True)
                self.arc_end=end
        if self.vertices:
            self.path_status()
        else:
            self.ui.update_tools()
            self.ui.render()
        self.update()

    def commit_path(self,part):
        ui=self.ui
        part=M.mirrored(part,ui.aids.mirror.currentIndex())
        erase=ui.erase.isChecked()
        if erase and ui.current().shape is None:
            raise ValueError("切り抜く図形がありません。「切り抜く」をオフにしてください。")
        result=M.combine(ui.current().shape,part,erase)
        self.clear_path()
        ui.arc_next.setChecked(False)
        ui.paint(result,ui.current().items()+((part,erase),))

    def close_path(self,via=None):
        if self.ui.tool=="円弧" or (self.arc_end is not None and via is None):
            self.ui.message("円弧の点をクリックして確定してください。")
            return
        if len(self.vertices)<2 or (len(self.vertices)==2 and via is None and self.bends[0] is None):
            self.ui.message("頂点を追加してから閉じてください。")
            return
        try:
            self.issues=Assist.inspect_path(self,True,via)
            if self.issues:
                self.ui.message(self.issues[0][1]+"。赤丸を確認し、右クリックで戻してください。")
                self.update()
                return
            self.commit_path(M.closed_profile(self.vertices,self.bends,via))
        except Exception as exc:
            self.ui.message(str(exc))

    def path_click(self):
        ui=self.ui
        p=self.cursor
        if not self.vertices:
            self.vertices.append(p)
        elif self.arc_end is not None:
            a,b=self.vertices[-1],self.arc_end
            try:
                M.arc_info(a,b,p)
                if ui.tool=="円弧":
                    self.commit_path(M.arc_strip(a,b,p,ui.widthbox.value()))
                    return
                if abs(b-self.vertices[0])<1e-6:
                    self.close_path(p)
                    return
                self.vertices.append(b)
                self.bends.append(p)
                self.arc_end=None
                ui.arc_next.setChecked(False)
            except Exception as exc:
                ui.message(str(exc))
                return
        elif abs(p-self.vertices[-1])<1e-6:
            ui.message("終点を始点から離してください。")
            return
        elif ui.tool=="円弧" or ui.arc_next.isChecked():
            self.arc_end=p
        elif abs(p-self.vertices[0])<1e-6:
            self.close_path()
            return
        elif all(abs(p-v)>1e-6 for v in self.vertices):
            self.vertices.append(p)
            self.bends.append(None)
        self.path_status()

    def dimension_badges(self,p):
        self.dim_hits=[]
        if (self.ui.tool!="範囲" or self.picked is None or self.start is not None
                or not self.ui.show_dims.isChecked()):
            return
        layer=self.variant or self.ui.current()
        shape=layer.items()[self.picked][0]
        x,X,y,Y=M.figure_bounds(shape)
        o=self.origin()
        left,right=o.real+x*self.scale,o.real+X*self.scale
        top,bottom=o.imag-Y*self.scale,o.imag-y*self.scale
        cx,cy=(left+right)/2,(top+bottom)/2
        def badge(name,value,px,py,key,color):
            text=f"{name} {value:.3f}".rstrip("0").rstrip(".")+" mm"
            width=p.fontMetrics().horizontalAdvance(text)+16
            bx=max(4,min(px-width/2,self.width()-width-4))
            by=max(4,min(py-13,self.height()-30))
            rect=C.QRectF(bx,by,width,26)
            for delta in (0,30,-30,60,-60,90,-90):
                candidate=rect.translated(0,delta)
                if candidate.top()>=2 and candidate.bottom()<self.height() and not any(candidate.intersects(b[0]) for b in self.dim_hits):
                    rect=candidate
                    break
            self.dim_hits.append((rect,key,name,value))
            p.setPen(G.QPen(G.QColor("white"),1.5))
            p.setBrush(G.QColor(color))
            p.drawRoundedRect(rect,6,6)
            p.setPen(G.QColor("white"))
            p.drawText(rect,C.Qt.AlignCenter,text)
        p.setPen(G.QPen(G.QColor("#1763bb"),1.2))
        p.drawLine(C.QLineF(left,top-17,right,top-17))
        if len(shape.Edges)==1 and isinstance(shape.Edges[0].Curve,Part.Circle):
            badge("直径",X-x,cx,top-17,"d","#1658a0")
        else:
            p.drawLine(C.QLineF(right+18,top,right+18,bottom))
            badge("幅",X-x,cx,top-17,"w","#1658a0")
            badge("高さ",Y-y,right+52,cy,"h","#1658a0")
        for child,parent,xm,dx,ym,dy,center,bounds in layer.anchors:
            if child!=self.picked:
                continue
            ref=M.figure_bounds(layer.items()[parent][0]) if parent>=0 else bounds
            rx=o.real+self.scale*(ref[0],ref[1],sum(ref[:2])/2)[xm]
            ry=o.imag-self.scale*(ref[2],ref[3],sum(ref[2:])/2)[ym]
            endx=cx if center or xm==2 else (left,right)[xm]
            endy=cy if center or ym==2 else (bottom,top)[ym]
            p.setPen(G.QPen(G.QColor("#803cac"),1.6,C.Qt.DashLine))
            p.drawLine(C.QLineF(rx,cy,endx,cy))
            p.drawLine(C.QLineF(cx,ry,cx,endy))
            badge(("左","右","中心X")[xm],dx,(rx+endx)/2,(bottom+19 if bottom+36<self.height() else top-49),"x","#753598")
            badge(("下","上","中心Y")[ym],dy,left-54,(ry+endy)/2,"y","#753598")

    def hit_dimension(self,event):
        if self.ui.tool=="範囲" and self.ui.show_dims.isChecked() and self.picked is not None:
            return next((hit for hit in self.dim_hits if hit[0].contains(C.QPointF(event.pos()))),None)

    def dimension_options(self,key,value):
        layer=self.ui.current()
        if key in ("x","y"):
            link=list(next(a[1:] for a in layer.anchors if a[0]==self.picked))
            link[2 if key=="x" else 4]=value
            return {"anchor":tuple(link)}
        x,X,y,Y=M.figure_bounds(layer.items()[self.picked][0])
        return {"size":(value if key!="h" else X-x,value if key!="w" else Y-y)}

    def show_variant(self,options):
        try:
            layer=self.ui.current().edited(self.picked,**options)
            layers=self.ui.project.layers[:]
            layers[self.ui.index]=layer
            self.variant=layer
            self.update()
            self.ui.preview.set_shape(self.ui.cache.build(self.ui.project.base,layers))
            self.variant_error=False
            return True
        except Exception:
            self.variant_error=True
            self.update()
            self.ui.preview.set_shape(None)
            return False

    def preview_dimension(self):
        if self.dim_drag:
            hit,start,value=self.dim_drag
            ok=self.show_variant(self.dimension_options(hit[1],value))
            self.ui.status.setStyleSheet("color:#086655" if ok else "color:#ba3027")
            self.ui.status.setText(f"{hit[2]} {value:g} mm　離して確定・Esc で取消" if ok else "この寸法では作成できません。Esc で戻ります。")
            return ok

    def end_dimension(self,commit):
        self.dim_timer.stop()
        hit,start,value=self.dim_drag
        changed=abs(value-hit[3])>1e-7
        ok=commit and changed and self.preview_dimension()
        restore_preview=self.variant is not None or self.variant_error
        self.dim_drag=self.variant=None
        self.variant_error=False
        self.update()
        if ok:
            self.ui.transform_figure(**self.dimension_options(hit[1],value))
        elif changed or restore_preview:
            self.ui.render()
            if commit and changed:
                self.ui.message("この寸法では作成できないため元に戻しました。")

    def mouseDoubleClickEvent(self,event):
        hit=self.hit_dimension(event)
        if not hit or event.button()!=C.Qt.LeftButton:
            return super().mouseDoubleClickEvent(event)
        self.dim_drag=None
        rect,key,name,original=hit
        dlg=Q.QInputDialog(self)
        dlg.setWindowTitle("寸法を変更")
        dlg.setLabelText(name+"（mm）")
        dlg.setInputMode(Q.QInputDialog.DoubleInput)
        dlg.setDoubleDecimals(3)
        dlg.setDoubleRange(-100000 if key in "xy" else .001,100000)
        dlg.setDoubleValue(original)
        dlg.move(self.mapToGlobal(rect.bottomLeft().toPoint()))
        self.dim_drag=[hit,0,original]
        def update(value):
            self.dim_drag[2]=value
            self.dim_timer.start(100)
        dlg.doubleValueChanged.connect(update)
        accepted=dlg.exec()
        self.dim_drag[2]=dlg.doubleValue()
        self.end_dimension(bool(accepted))
        dlg.deleteLater()

    def mousePressEvent(self,event):
        hit=self.hit_dimension(event)
        if hit and event.button()==C.Qt.LeftButton:
            self.setFocus()
            self.dim_drag=[hit,event.pos().x(),hit[3]]
            return
        if event.button()==C.Qt.MiddleButton:
            self.pan=xy(event.pos())
            return
        if event.button() not in (C.Qt.LeftButton,C.Qt.RightButton):
            return
        self.setFocus()
        if self.ui.timer.isActive():
            self.ui.render()
        aids=self.ui.aids
        raw=self.local(event.pos())
        if aids.calibrate.isChecked():
            if event.button()==C.Qt.LeftButton:
                aids.measure_point(raw)
            else:
                aids.calibrate.click()
            return
        if aids.eye.isChecked():
            aids.sample(raw)
            return
        if self.ui.tool in ("軸コピー","トリム","領域追加"):
            if event.button()==C.Qt.RightButton:
                self.ui.select("補助線")
            else:
                try:
                    Assist.guide_edit(self,raw)
                except Exception as exc:
                    self.ui.message(str(exc))
            return
        if self.ui.tool=="内側を削除":
            if event.button()==C.Qt.RightButton:
                self.ui.select("補助線")
            else:
                self.remove_inside(raw)
            return
        if self.ui.tool in ("輪郭","円弧"):
            if event.button()==C.Qt.RightButton:
                self.back_vertex()
                return
            self.setFocus()
            self.track(raw)
            self.path_click()
            return
        if self.ui.tool=="範囲":
            self.drag=None
            self.pick_at=raw
            self.candidates=[]
            if event.button()!=C.Qt.LeftButton:
                self.selection=self.start=None
                self.pick_figure(None)
                return
            if self.selection:
                a,b=self.selection
                if min(a.real,b.real)<=raw.real<=max(a.real,b.real) and min(a.imag,b.imag)<=raw.imag<=max(a.imag,b.imag):
                    self.drag=self.selection
                else:
                    self.selection=None
            if not self.drag:
                for i,(shape,_) in reversed(list(enumerate(self.ui.current().items()))):
                    if any(f.isInside(M.vec(raw),1e-6,True) for f in shape.Faces):
                        self.candidates.append(i)
                if self.picked in self.candidates:
                    self.start=raw
                    return
                self.pick_figure(None)
            self.start=self.cursor=self.line_point(raw)
            self.update()
            return
        if aids.active() and event.button()==C.Qt.RightButton:
            aids.stop()
            return
        self.erase=event.button()==C.Qt.RightButton or (self.ui.erase.isEnabled() and self.ui.erase.isChecked()) or self.ui.tool=="消しゴム"
        self.cursor=self.line_point(raw)
        self.start=aids.last if aids.active() and aids.last is not None else self.cursor
        self.drag=None
        self.last=raw
        self.previous=None
        self.track(raw)

    def mouseMoveEvent(self,event):
        if self.dim_drag:
            hit,start,_=self.dim_drag
            step=.1 if event.modifiers() & C.Qt.ShiftModifier else 5 if event.modifiers() & C.Qt.ControlModifier else 1
            delta=int((event.pos().x()-start)/8)
            if delta:
                self.dim_drag[1]+=8*delta
                self.dim_drag[2]=min(100000,max(-100000 if hit[1] in "xy" else .001,self.dim_drag[2]+delta*step))
                if not self.dim_timer.isActive():
                    self.dim_timer.start(65)
            return
        if self.ui.tool=="範囲":
            self.setCursor(C.Qt.SizeHorCursor if self.hit_dimension(event) else C.Qt.CrossCursor)
        if self.ui.aids.calibrate.isChecked() and self.pan is None:
            self.cursor=self.local(event.pos())
            self.update()
            return
        if self.pan is not None:
            self.center-=(xy(event.pos())-self.pan).conjugate()/self.scale
            self.pan=xy(event.pos())
            self.update()
            return
        self.track(self.local(event.pos()))

    def track(self,raw):
        self.pointer=raw
        tool=self.ui.tool
        if tool in ("内側を削除","領域追加"):
            try:
                self.locate_region(raw)
            except Exception:
                self.reset_regions()
                self.update()
            return
        if tool=="範囲" and self.picked is not None:
            if self.start is not None:
                d=raw-self.start
                if not self.live.isActive():
                    self.live.start(110)
                step=self.ui.step() if self.ui.snap.isChecked() else .01
                self.shift=complex(round(d.real/step),round(d.imag/step))*step if abs(d)*self.scale>=3 else 0j
                self.ui.coord.setText(f"移動   X {self.shift.real:g} mm   Y {self.shift.imag:g} mm")
            self.update()
            return
        if tool not in ("ペン","消しゴム"):
            self.cursor=self.line_point(raw)
            if self.can_close() and abs(self.vertices[0]-self.cursor)<1e-6:
                self.hit="閉じる"
        if tool in ("ペン","消しゴム"):
            step=self.ui.step()
            self.hit=None
            self.cursor=complex(math.floor(raw.real/step),math.floor(raw.imag/step))*step
            if self.start is not None:
                count=max(1,math.ceil(abs(raw-self.last)*2/step))
                for i in range(count+1):
                    p=(self.last+(raw-self.last)*i/count)/step
                    x,y=math.floor(p.real),math.floor(p.imag)
                    if self.previous and self.previous[0]!=x and self.previous[1]!=y:
                        self.cells.add((min(x,self.previous[0]),y if x>self.previous[0] else self.previous[1]))
                    self.previous=(x,y)
                    self.cells.add((x,y))
                self.last=raw
        if tool=="円弧" and self.arc_end is not None and not self.live.isActive():
            self.live.start(100)
        p=self.cursor
        text=f"半径 {abs(p.real):.2f}   Z {p.imag:.2f} mm" if self.ui.current().revolve else f"X {p.real:.2f}   Y {p.imag:.2f} mm"
        if self.scale*self.ui.step()<6:
            text+="  ·  方眼を間引き表示中"
        if self.start is not None:
            if tool not in ("補助線","範囲","塗りつぶし") and not self.live.isActive():
                self.live.start(95)
            d=p-self.start
            text+=f"    {abs(d.real):.2f} × {abs(d.imag):.2f}    長さ {abs(d):.2f} mm"
        self.ui.coord.setText(text+"   "+(self.hit or ""))
        self.ui.distances.setText(self.ui.aids.distances(p))
        self.update()

    def stroke(self,a,b,commit=False):
        ui=self.ui
        if ui.tool in ("ペン","消しゴム"):
            shape=M.pixels(self.cells,ui.step())
        elif ui.tool in ("四角","円","直線"):
            return ui.aids.stroke(a,b).result()
        else:
            shape=M.fill(ui.current().shape,b)
        part=M.mirrored(shape,ui.aids.mirror.currentIndex())
        result=M.combine(ui.current().shape,part,self.erase)
        if commit:
            ui.paint(result,ui.current().items()+((part,self.erase),))
        return result

    def live_preview(self):
        ui=self.ui
        if ui.current().loft and ui.current().loft.hollow:
            # Offset surfaces are rebuilt once the pointer is released.
            return
        if ui.tool=="円弧" and self.arc_end is not None:
            try:
                part=M.arc_strip(self.vertices[0],self.arc_end,self.cursor,ui.widthbox.value())
                part=M.mirrored(part,ui.aids.mirror.currentIndex())
                layers=ui.project.layers[:]
                layers[ui.index]=M.replace(ui.current(),shape=M.combine(ui.current().shape,part,ui.erase.isChecked()))
                ui.preview.set_shape(ui.cache.build(ui.project.base,layers))
            except Exception:
                ui.preview.set_shape(ui.result)
            return
        if self.start is None:
            return
        ui=self.ui
        try:
            layers=ui.project.layers[:]
            if ui.tool=="範囲":
                layers[ui.index]=ui.current().edited(self.picked,delta=self.shift)
            else:
                layers[ui.index]=M.replace(ui.current(),shape=self.stroke(self.start,self.cursor))
            ui.preview.set_shape(ui.cache.build(ui.project.base,layers))
        except Exception:
            ui.preview.set_shape(ui.result)

    def mouseReleaseEvent(self,event):
        if self.dim_drag:
            self.end_dimension(event.button()==C.Qt.LeftButton)
            return
        if event.button()==C.Qt.MiddleButton:
            self.pan=None
            return
        if self.start is None:
            return
        self.track(self.local(event.pos()))
        self.live.stop()
        if self.ui.numeric.isChecked() and self.ui.tool in ("直線","四角","円","補助線") and event.button()==C.Qt.LeftButton:
            Assist.dimension(self)
            return
        a,b=self.start,self.cursor
        self.start=None
        ui=self.ui
        tool=ui.tool
        try:
            if tool=="範囲" and self.picked is not None:
                ui.preview.set_shape(ui.result)
                if self.shift:
                    ui.transform_figure(delta=self.shift)
                elif abs(self.local(event.pos())-a)*self.scale<3:
                    self.pick_figure(self.candidates[(self.candidates.index(self.picked)+1)%len(self.candidates)])
                return
            if tool=="補助線":
                if abs(b-a)>1e-6:
                    ui.remember()
                    self.segments.append((a,b))
                    self.guide()
                return
            if tool=="範囲":
                if abs(self.local(event.pos())-self.pick_at)*self.scale<3:
                    self.selection=None
                    self.pick_figure(self.candidates[0] if self.candidates else None)
                elif self.drag:
                    x,y=self.drag
                    ui.edit_region(b-a,ui.duplicate.isChecked() or bool(event.modifiers() & C.Qt.ControlModifier))
                    self.selection=x+b-a,y+b-a
                elif abs((b-a).real)>1e-6 and abs((b-a).imag)>1e-6:
                    self.selection=(a,b)
                ui.update_tools()
                return
            if ui.aids.active() and abs(a-b)<1e-6:
                ui.aids.adding(a,b)
                return
            if self.erase and ui.current().shape is None:
                ui.preview.set_shape(ui.result)
                ui.message("このレイヤーは空です。立体を削るには右の「切り欠き」を選び、切り抜くをオフにして描きます。")
                return
            if tool in ("四角","円","直線"):
                stroke=ui.aids.stroke(a,b)
                ui.paint_stroke(stroke)
                ui.aids.set_latest(stroke)
                ui.aids.adding(a,b)
            else:
                self.stroke(a,b,commit=True)
        except Exception as exc:
            ui.preview.set_shape(ui.result)
            ui.message(str(exc))
        finally:
            self.cells.clear()
            self.update()

    def paintEvent(self,event):
        p=G.QPainter(self)
        try:
            self.draw(p)
            p.resetTransform()
            self.overlay(p)
            self.dimension_badges(p)
        finally:
            p.end()

    def measure_text(self):
        tool=self.ui.tool
        a=self.vertices[-1] if self.vertices else self.start
        if a is None and tool=="直線":
            a=self.ui.aids.last
        if self.arc_end is not None:
            try:
                _,r,sweep=M.arc_info(a,self.arc_end,self.cursor)
                return f"半径 {r:.2f}   弧長 {r*abs(sweep):.2f} mm"
            except ValueError:
                return "③ 膨らみを指定"
        if a is None or tool not in ("四角","円","直線","補助線","輪郭","範囲","円弧"):
            return ""
        d=self.cursor-a
        if tool=="円":
            return f"直径 {2*abs(d):.2f} mm"
        if tool in ("四角","範囲"):
            return f"{abs(d.real):.2f} × {abs(d.imag):.2f} mm"
        if self.vertices and self.hit=="閉じる":
            return f"閉じる  {abs(d):.2f} mm"
        return f"{abs(d):.2f} mm   {math.degrees(math.atan2(d.imag,d.real)):.1f}°"

    def overlay(self,p):
        o=self.origin()
        def screen(v):
            q=o+v.conjugate()*self.scale
            return C.QPointF(q.real,q.imag)
        if self.ui.current().revolve:
            p.setPen(G.QPen(G.QColor("#078579"),1.6))
            p.drawLine(C.QLineF(0,o.imag,self.width(),o.imag))
            p.setPen(G.QPen(G.QColor("#c35b09"),2,C.Qt.DashLine))
            p.drawLine(C.QLineF(o.real,0,o.real,self.height()))
            p.setBrush(G.QColor("#f48521"))
            p.setPen(G.QPen(G.QColor("#ffffff"),1.5))
            p.drawEllipse(screen(0j),5,5)
            def tag(x,y,text,color):
                width=p.fontMetrics().horizontalAdvance(text)+16
                rect=C.QRectF(max(4,min(x,self.width()-width-4)),max(4,min(y,self.height()-29)),width,24)
                p.setPen(C.Qt.NoPen)
                p.setBrush(G.QColor(color))
                p.drawRoundedRect(rect,5,5)
                p.setPen(G.QColor("#ffffff"))
                p.drawText(rect,C.Qt.AlignCenter,text)
            tag(o.real+7,6,"↑ 高さ Z ・ 回転軸","#a44508")
            layer=self.ui.current()
            tag(self.width()-113,o.imag+7,("辺まで →" if layer.across_flats else "角まで →") if layer.sides else "半径 X →","#06695f")
            if 0<=o.real<=self.width() and 0<=o.imag<=self.height():
                tag(o.real-53,o.imag+7,"原点","#a44508")
        if self.ui.tool=="直線" and self.ui.center_snap.isChecked() and self.pointer is not None and self.underMouse():
            p.setPen(G.QPen(G.QColor("#006c65"),1.5))
            p.setBrush(G.QColor("#ffffff"))
            for pt in (self.start,self.cursor):
                if pt is not None:
                    p.drawEllipse(screen(pt),3.5,3.5)
        if self.ui.tool in ("輪郭","円弧") and self.pointer is not None and not self.vertices and self.underMouse():
            q=screen(self.cursor)
            p.setBrush(G.QColor(255,199,54,90))
            p.setPen(G.QPen(G.QColor("#945400"),1.5))
            p.drawEllipse(q,5,5)
        if self.vertices:
            p.setBrush(C.Qt.NoBrush)
            p.setPen(G.QPen(G.QColor("#057c70"),2))
            def segment(a,b,via):
                if via is not None:
                    try:
                        pts=M.arc_points(a,b,via)
                        p.drawPolyline(poly([o+v.conjugate()*self.scale for v in pts]))
                        return
                    except ValueError:
                        pass
                p.drawLine(C.QLineF(screen(a),screen(b)))
            for a,b,via in zip(self.vertices,self.vertices[1:],self.bends):
                segment(a,b,via)
            for i,v in enumerate(self.vertices):
                r=6 if i==0 else 3
                p.setBrush(G.QColor("#ffcd56" if i==0 else "#ffffff"))
                p.drawEllipse(screen(v),r,r)
            p.setPen(G.QPen(G.QColor("#1366af"),2,C.Qt.DashLine))
            if self.arc_end is None:
                segment(self.vertices[-1],self.cursor,None)
            else:
                p.drawEllipse(screen(self.arc_end),4,4)
                if self.ui.tool=="円弧":
                    pen=G.QPen(G.QColor(5,139,125,110),max(1,self.ui.widthbox.value()*self.scale))
                    pen.setCapStyle(C.Qt.FlatCap)
                    p.setPen(pen)
                    segment(self.vertices[-1],self.arc_end,self.cursor)
                p.setPen(G.QPen(G.QColor("#1366af"),2))
                segment(self.vertices[-1],self.arc_end,self.cursor)
                p.drawEllipse(screen(self.cursor),3,3)
            start=screen(self.vertices[0])
            closing=self.hit=="閉じる" and self.can_close()
            p.setPen(G.QPen(G.QColor("#007665" if closing else "#995500"),2))
            p.setBrush(G.QColor(0,177,149,75) if closing else C.Qt.NoBrush)
            radius=12 if closing else 8
            p.drawEllipse(start,radius,radius)
            if not closing:
                x=start.x()+10 if start.x()+55<self.width() else start.x()-53
                y=start.y()-28 if start.y()>30 else start.y()+9
                badge=C.QRectF(x,y,43,20)
                p.setPen(C.Qt.NoPen)
                p.setBrush(G.QColor("#ffe298"))
                p.drawRoundedRect(badge,5,5)
                p.setPen(G.QColor("#734000"))
                p.drawText(badge,C.Qt.AlignCenter,"始点")
        p.setBrush(C.Qt.NoBrush)
        p.setPen(G.QPen(G.QColor("#0084ff"),3))
        for pts in self.proposed:
            p.drawPolyline(G.QPolygonF([screen(v) for v in pts]))
        p.setPen(G.QPen(G.QColor("#de3428"),3))
        for v,_ in self.issues:
            p.drawEllipse(screen(v),9,9)
        text=self.measure_text()
        note=getattr(self.ui.aids,"note","")
        if note and self.ui.aids.align.isChecked() and self.hit!="閉じる":
            text={"直角":"⊥ ","平行":"∥ ","垂直":"⊥ ","等間隔":"↔ "}.get(note,"")+note+"  "+text
        if self.hit and self.hit!="閉じる":
            text={"端点":"■ ","中点":"▲ ","中心":"◎ ","マス中心":"◎ "}.get(self.hit,"")+self.hit+"  "+text
        if self.ui.tool=="輪郭" and self.vertices:
            if self.arc_end is not None:
                text="③ 円弧の膨らみを指定"
            elif self.ui.arc_next.isChecked():
                text="円弧の終点　"+text
            else:
                text="直線  ·  A で円弧　"+text
        if not text or self.pointer is None or self.pan is not None:
            return
        pos=screen(self.pointer)
        w=p.fontMetrics().horizontalAdvance(text)+18
        h=p.fontMetrics().height()+10
        x=pos.x()+16 if pos.x()+w+20<self.width() else pos.x()-w-16
        y=pos.y()-h-14 if pos.y()>h+18 else pos.y()+16
        box=C.QRectF(max(3,min(x,self.width()-w-3)),max(3,min(y,self.height()-h-3)),w,h)
        p.setPen(C.Qt.NoPen)
        p.setBrush(G.QColor("#16374c"))
        p.drawRoundedRect(box,5,5)
        p.setPen(G.QColor("#ffffff"))
        p.drawText(box,C.Qt.AlignCenter,text)

    def draw(self,p):
        from printcad_design import is_dark
        dark=is_dark()
        p.fillRect(self.rect(),G.QColor("#172535" if dark else "#ffffff"))
        s=self.scale
        o=self.origin()
        p.translate(o.real,o.imag)
        p.scale(s,-s)
        step=self.ui.step()
        while step*s<6:
            step*=2
        lo=self.local(C.QPoint(0,self.height()))
        hi=self.local(C.QPoint(self.width(),0))
        for axis in (0,1):
            start,end=(lo.real,hi.real) if axis==0 else (lo.imag,hi.imag)
            for i in range(math.floor(start/step),math.ceil(end/step)+1):
                p.setPen(G.QPen(G.QColor("#65819b" if i==0 else "#435971" if i%5==0 else "#293d51") if dark else G.QColor("#87a7be" if i==0 else "#d5e1eb" if i%5==0 else "#edf2f6"),1/s))
                p.drawLine(C.QLineF(i*step,lo.imag,i*step,hi.imag) if axis==0 else C.QLineF(lo.real,i*step,hi.real,i*step))
        self.ui.aids.background(p)
        p.setRenderHint(G.QPainter.Antialiasing)
        for i,faces in enumerate([self.back]+self.layers):
            ink="#8294a6" if i==0 or (self.ui.current().loft and i!=self.ui.index+1) else ("#d55837" if self.ui.project.layers[i-1].cut else "#018579")
            if self.variant is not None and i==self.ui.index+1:
                faces=paths(self.variant.shape)
            color=G.QColor(ink)
            color.setAlpha(142 if i==self.ui.index+1 else 48)
            p.setPen(G.QPen(G.QColor(ink),1.3/s))
            p.setBrush(color)
            for wires in faces:
                path=G.QPainterPath()
                for pts in wires:
                    path.addPolygon(poly(pts))
                p.drawPath(path)
        if self.ui.tool in ("内側を削除","領域追加"):
            p.setPen(G.QPen(G.QColor("#bc392b"),1.5/s))
            p.setBrush(G.QColor(24,176,141,144) if self.ui.tool=="領域追加" else G.QColor(244,76,48,158))
            for wires in self.region_paths:
                path=G.QPainterPath()
                for pts in wires:
                    path.addPolygon(poly(pts))
                p.drawPath(path)
        p.setPen(G.QPen(G.QColor("#813bb9"),1.6/s,C.Qt.DashLine))
        p.setBrush(C.Qt.NoBrush)
        for pts in self.guides+self.segments:
            p.drawPolyline(poly(pts))
        self.ui.aids.draw_guides(p,lo,hi,s)
        if self.ui.aids.calibrate.isChecked():
            start=self.ui.aids.mark
            if start is not None:
                p.setPen(G.QPen(G.QColor("#dc4d14"),2/s))
                p.drawLine(C.QLineF(start.real,start.imag,self.cursor.real,self.cursor.imag))
                p.drawEllipse(C.QPointF(start.real,start.imag),5/s,5/s)
            return
        if self.ui.tool=="範囲" and self.picked is not None:
            layer=self.variant or self.ui.current()
            ref=self.reference
            if ref is None:
                for child,parent,*_ in layer.anchors:
                    if child==self.picked:
                        ref=layer.items()[parent][0] if parent>=0 else self.ui.local_face()
            def tint(shape,stroke,fill):
                p.setPen(G.QPen(G.QColor(stroke),2/s,C.Qt.DashLine))
                p.setBrush(G.QColor(fill))
                for wires in paths(shape):
                    path=G.QPainterPath()
                    for pts in wires:
                        path.addPolygon(poly(pts))
                    p.drawPath(path)
            if ref is not None:
                tint(ref,"#7932ad",G.QColor(134,68,192,36))
            if self.pick_paths:
                p.translate(self.shift.real,self.shift.imag)
                p.setPen(G.QPen(G.QColor("#1656db"),2.5/s))
                p.setBrush(G.QColor(55,125,255,95))
                part,subtract=layer.items()[self.picked]
                if self.variant_error:
                    tint(part,"#b42428",G.QColor(212,44,45,112))
                elif self.variant is not None or subtract:
                    tint(part,"#1656db",G.QColor(230,109,30,120) if subtract else G.QColor(55,125,255,95))
                else:
                    for path in self.pick_paths:
                        p.drawPath(path)
            return
        axes=self.ui.aids.mirror.currentIndex() if self.ui.tool not in ("補助線","範囲") else 0
        for flip in range(4):
            if flip & ~axes:
                continue
            p.save()
            p.scale(-1 if flip&1 else 1,-1 if flip&2 else 1)
            self.draw_stroke(p,s)
            p.restore()

    def draw_stroke(self,p,s):
        ink=G.QColor("#2f68cc" if self.ui.tool=="範囲" else "#823ab9" if self.ui.tool=="補助線" else "#e15436" if getattr(self,"erase",False) else "#078879")
        p.setPen(G.QPen(ink,1.6/s,C.Qt.DashLine))
        ink.setAlpha(85)
        p.setBrush(ink)
        def box(a,b):
            p.drawRect(C.QRectF(C.QPointF(a.real,a.imag),C.QPointF(b.real,b.imag)).normalized())
        if self.selection and self.ui.tool=="範囲":
            box(*self.selection)
        a,b=self.start,self.cursor
        if self.ui.tool in ("ペン","消しゴム"):
            size=self.ui.step()
            for x,y in self.cells:
                p.fillRect(C.QRectF(x*size,y*size,size,size),ink)
            box(b,b+complex(size,size))
        elif a is not None:
            if self.ui.tool in ("四角","円") and self.ui.hollow.isChecked():
                w=self.ui.widthbox.value()
                path=G.QPainterPath()
                if self.ui.tool=="円":
                    for r in (abs(b-a),abs(b-a)-w):
                        if r>0:
                            path.addEllipse(C.QPointF(a.real,a.imag),r,r)
                else:
                    rect=C.QRectF(C.QPointF(a.real,a.imag),C.QPointF(b.real,b.imag)).normalized()
                    path.addRect(rect)
                    if min(rect.width(),rect.height())>2*w:
                        path.addRect(rect.adjusted(w,w,-w,-w))
                p.drawPath(path)
            elif self.ui.tool=="円":
                p.drawEllipse(C.QPointF(a.real,a.imag),abs(b-a),abs(b-a))
            elif self.ui.tool in ("直線","補助線"):
                if self.ui.tool=="直線" and abs(a-b)>1e-7:
                    shift=(b-a)/abs(b-a)*1j*self.ui.widthbox.value()*self.ui.side()/2
                    pen=G.QPen(ink,self.ui.widthbox.value())
                    pen.setCapStyle(C.Qt.RoundCap if self.ui.aids.rounded.isChecked() else C.Qt.SquareCap)
                    p.setPen(pen)
                    a=a+shift
                    b=b+shift
                p.drawLine(C.QLineF(a.real,a.imag,b.real,b.imag))
            elif self.ui.tool=="範囲" and self.drag:
                box(*(v+b-a for v in self.drag))
            elif self.ui.tool in ("四角","範囲"):
                box(a,b)
        if self.hit:
            p.setPen(G.QPen(G.QColor("#7c30c4"),2/s))
            p.drawEllipse(C.QPointF(self.cursor.real,self.cursor.imag),6/s,6/s)


class Preview(Q.QWidget):
    """Orbit a tessellation of the actual boolean result."""
    def __init__(self,ui=None):
        super().__init__()
        self.ui=ui
        self.setMouseTracking(True)
        self.screen=[]
        self.hover=None
        self.setMinimumSize(260,118)
        self.setCursor(C.Qt.OpenHandCursor)
        self.tris=[]
        self.yaw=-35
        self.pitch=55
        self.last=None

    def set_shape(self,shape,highlight=None):
        self.mode=0
        if shape is not None and getattr(self.ui,"loft",None) and self.ui.current().loft:
            self.mode=self.ui.loft.view.currentIndex()
            if self.mode==2:
                plane=self.ui.current().plane
                local=M.transformed(shape,M.plane_frame(plane).inverse()) if plane is not None else shape
                b=local.BoundBox
                half=Part.makeBox(b.XLength+2,b.YLength/2+1,b.ZLength+2,
                                  App.Vector(b.XMin-1,b.Center.y,b.ZMin-1))
                clipped=local.common(half)
                if clipped.Solids:
                    shape=M.transformed(clipped,M.plane_frame(plane)) if plane is not None else clipped
        self.red=set()
        self.tris=[]
        self.hover=None
        self.screen=[]
        self.faces=[]
        if shape is not None:
            self.center=shape.BoundBox.Center
            tolerance=max(.03,shape.BoundBox.DiagonalLength/700)
            self.pts=[]
            extra=highlight.Faces if highlight is not None else []
            self.red={id(f) for f in extra}
            for face in shape.Faces+extra:
                pts,idx=face.tessellate(tolerance)
                offset=len(self.pts)
                self.pts.extend(v-self.center for v in pts)
                self.tris.extend((a+offset,b+offset,c+offset) for a,b,c in idx)
                self.faces.extend([face]*len(idx))
        self.update()

    def pick(self,pos):
        x,y=pos.x()-self.width()/2,pos.y()-self.height()/2
        front=-math.inf
        hit=None
        for a,b,c,face,za,zb,zc in self.screen:
            dx,dy=x-a.x(),y-a.y()
            bx,by=b.x()-a.x(),b.y()-a.y()
            cx,cy=c.x()-a.x(),c.y()-a.y()
            det=bx*cy-by*cx
            if abs(det)<1e-9:
                continue
            u,v=(dx*cy-dy*cx)/det,(bx*dy-by*dx)/det
            if u>=0 and v>=0 and u+v<=1:
                z=za+u*(zb-za)+v*(zc-za)
                if z>front:
                    front,hit=z,face
        return hit

    def leaveEvent(self,e):
        self.hover=None
        self.update()

    def mousePressEvent(self,e):
        self.last=e.pos()
        self.rotating=False
    def mouseReleaseEvent(self,e):
        click=self.last is not None and not self.rotating and (e.pos()-self.last).manhattanLength()<5
        self.last=None
        if self.ui is not None and click and not getattr(self,"mode",0) and e.button()==C.Qt.LeftButton:
            face=self.pick(e.pos())
            if face is not None:
                self.ui.draw_on(face)
    def mouseMoveEvent(self,e):
        if self.last is None:
            if self.ui is None:
                return
            face=self.pick(e.pos())
            if face is not self.hover:
                self.hover=face
                self.setCursor(C.Qt.PointingHandCursor if face is not None else C.Qt.OpenHandCursor)
                self.update()
        else:
            d=e.pos()-self.last
            if not self.rotating and d.manhattanLength()<5:
                return
            self.rotating=True
            self.hover=None
            self.yaw+=d.x()*.7
            self.pitch+=d.y()*.7
            self.last=e.pos()
            self.update()

    def paintEvent(self,event):
        p=G.QPainter(self)
        from printcad_design import is_dark
        dark=is_dark()
        p.fillRect(self.rect(),G.QColor("#1c2d40" if dark else "#e6eef4"))
        if dark:
            p.setPen(G.QColor("#daebfa"))
        if not self.tris:
            p.drawText(self.rect(),C.Qt.AlignCenter,"描くとここに立体が表示されます")
            p.end()
            return
        rot=App.Rotation(App.Vector(1,0,0),-self.pitch).multiply(App.Rotation(App.Vector(0,0,1),self.yaw))
        pts=[rot.multVec(v) for v in self.pts]
        x,y=[(min(vals),max(vals)) for vals in ([v.x for v in pts],[v.y for v in pts])]
        scale=.88*min(self.width()/max(.001,x[1]-x[0]),self.height()/max(.001,y[1]-y[0]))
        p.translate(self.width()/2,self.height()/2)
        p.setRenderHint(G.QPainter.Antialiasing)
        coords=[C.QPointF((v.x-sum(x)/2)*scale,(sum(y)/2-v.y)*scale) for v in pts]
        self.screen=[]
        if hasattr(self,"surfaces"):
            self.rays=[(coords[a],coords[b],coords[c],f,pts[a].z,pts[b].z,pts[c].z)
                       for (a,b,c),f in zip(self.tris,self.surfaces)]
        for (a,b,c),face in sorted(zip(self.tris,self.faces),key=lambda t:(id(t[1]) in self.red,sum(pts[i].z for i in t[0]))):
            n=(pts[b]-pts[a]).cross(pts[c]-pts[a])
            if (n.z<=0 and getattr(self,"mode",0)!=1) or n.Length<1e-12:
                continue
            light=max(0,n.dot(App.Vector(-.35,.55,.72))/n.Length)
            color=G.QColor.fromRgbF(.09+.25*light,.39+.4*light,.41+.4*light)
            self.screen.append((coords[a],coords[b],coords[c],face,pts[a].z,pts[b].z,pts[c].z))
            if id(face) in self.red:
                color=G.QColor.fromRgbF(.7+.25*light,.1+.16*light,.08+.1*light)
            if hasattr(self,"part_color"):
                color=self.part_color(face,light)
            elif face is None:
                color=G.QColor.fromRgbF(.72+.28*light,.39+.34*light,.1+.22*light)
            elif face is self.hover:
                color=G.QColor("#2678df" if isinstance(face.Surface,Part.Plane) else "#ae795a")
            if getattr(self,"mode",0)==1:
                color.setAlpha(106)
            p.setPen(G.QPen(G.QColor("#cd283a"),1.5) if id(face) in getattr(self,"outside",()) else G.QPen(color,.8))
            p.setBrush(color)
            p.drawPolygon(G.QPolygonF([coords[a],coords[b],coords[c]]))
        if self.ui is not None and hasattr(self.ui,"sweep"):
            from printcad_design import dimension
            layer=self.ui.current()
            text=f"回転 {layer.sweep:g}°" if layer.revolve else ("切り欠き " if layer.cut else "押し出し ")+f"{layer.height:g} mm"
            if not layer.loft:
                dimension(p,self.rect(),C.QPoint(-6,52),text)
        p.end()

class LoftPanel(Q.QWidget):
    """Each linked section remains an ordinary editable sketch layer."""
    def __init__(self,ui,row,btn,num,check):
        super().__init__()
        self.ui=ui
        layout=Q.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(2)
        r=row(layout)
        self.stylebox=Q.QComboBox()
        self.stylebox.addItems(["直線","滑らか"])
        r.addWidget(self.stylebox)
        self.insert=btn(r,"＋中間面",self.middle)
        self.change=btn(r,"断面を編集",self.transform)
        r=row(layout)
        self.hollow=check(r,"くり抜く")
        self.cut=check(r,"切り欠き")
        self.view=Q.QComboBox()
        self.view.addItems(["通常表示","半透明","断面表示"])
        r.addWidget(self.view)
        self.options=Q.QWidget()
        options=Q.QVBoxLayout(self.options)
        options.setContentsMargins(0,0,0,0)
        options.setSpacing(2)
        layout.addWidget(self.options)
        r=row(options)
        self.wall=num(r,"壁厚",2)
        self.floor=num(r,"底厚",2)
        r=row(options)
        self.top=check(r,"上面を開ける",True)
        self.bottom=check(r,"底面を開ける")
        for item in (self.hollow,self.top,self.bottom,self.cut):
            item.toggled.connect(self.update_options)
        self.stylebox.currentIndexChanged.connect(self.update_options)
        self.view.currentIndexChanged.connect(self.preview)
        for field in (self.wall,self.floor):
            field.valueChanged.connect(self.update_options)

    def preview(self,*args):
        if not self.ui.loading:
            self.ui.render()

    def indices(self):
        return M.section_indices(self.ui.project.layers,self.ui.current())

    def start(self):
        ui=self.ui
        layer=ui.current()
        if layer.loft:
            ui.loft_button.setChecked(True)
            return
        ui.loft_button.setChecked(False)
        if ui.canvas.vertices or layer.revolve or layer.shape is None:
            ui.message("上から描く画面で底面を描き、輪郭を閉じてから「断面をつなぐ」を押してください。")
            return
        ui.remember()
        ui.aids.stop()
        layers=ui.project.layers
        key=max([0]+[l.loft.group for l in layers if l.loft])+1
        lo=layer.z-layer.height if layer.cut else layer.z
        base=M.replace(layer,loft=M.Loft(key),z=lo)
        layers[ui.index]=base
        ui.index+=1
        layers.insert(ui.index,M.replace(base,z=lo+layer.height))
        ui.canvas.selection=None
        ui.refresh()
        ui.select("範囲")

    def middle(self):
        ui=self.ui
        if ui.canvas.vertices:
            ui.message("輪郭を閉じてから断面を追加してください。")
            return
        indices=self.indices()
        layers=ui.project.layers
        pos=min(ui.index,indices[-1]-1)
        z=round((layers[pos].z+layers[pos+1].z)/2,2)
        if not layers[pos].z<z<layers[pos+1].z:
            ui.message("断面の間隔を0.02 mm以上に広げてください。")
            return
        ui.remember()
        ui.aids.stop()
        layers.insert(pos+1,M.replace(ui.current(),z=z))
        ui.index=pos+1
        ui.canvas.selection=None
        ui.refresh()

    def transform(self):
        ui=self.ui
        layer=ui.current()
        if ui.canvas.vertices:
            ui.message("先に輪郭を閉じてください。")
            return
        from printcad_design import ScrubSpin,actions
        dlg=Q.QDialog(ui)
        dlg.setWindowTitle("断面を編集")
        form=Q.QFormLayout(dlg)
        source=Q.QComboBox()
        source.addItem("現在の断面",ui.index)
        for i in self.indices():
            if i!=ui.index:
                source.addItem(ui.list.item(i).text()+" をコピー",i)
        source.addItem("空にして描き直す",-1)
        form.addRow("元の形",source)
        fields=[]
        for name,unit,v,low,high in (("倍率"," %",100,.1,10000),("左右 X"," mm",0,-10000,10000),
                                     ("上下 Y"," mm",0,-10000,10000),("回転","°",0,-360,360)):
            f=ScrubSpin()
            f.setRange(low,high)
            f.setSuffix(unit)
            f.setValue(v)
            form.addRow(name,f)
            fields.append(f)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(buttons,"適用")
        form.addRow(buttons)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            return
        idx=source.currentData()
        scale,x,y,degrees=[f.value() for f in fields]
        src=ui.project.layers[idx] if idx>=0 else None
        def move(s):
            new=s.copy()
            center=src.shape.BoundBox.Center
            if scale!=100:
                new.scale(scale/100,center)
            if degrees:
                new.rotate(center,App.Vector(0,0,1),degrees)
            new.translate(App.Vector(x,y,0))
            return new
        try:
            if src is None or src.shape is None:
                ui.paint(None)
                ui.erase.setChecked(False)
                ui.select("輪郭")
            else:
                ui.paint(move(src.shape),tuple((move(s),cut) for s,cut in src.figures))
        except Exception:
            ui.message("断面を変形できません。倍率や図形を確認してください。")

    def update_options(self,*args):
        ui=self.ui
        if ui.loading or not ui.current().loft:
            return
        ui.remember()
        opt=M.Loft(ui.current().loft.group,bool(self.stylebox.currentIndex()),self.hollow.isChecked(),
                   self.wall.value(),self.floor.value(),self.top.isChecked(),self.bottom.isChecked())
        ids=self.indices()
        cut=self.cut.isChecked()
        shift=0
        if cut!=ui.current().cut:
            span=ui.project.layers[ids[-1]].z-ui.project.layers[ids[0]].z
            shift=-span if cut else span
        for i in ids:
            layer=ui.project.layers[i]
            ui.project.layers[i]=M.replace(layer,loft=opt,cut=cut,z=layer.z+shift)
        ui.refresh()

    def sync(self,layer):
        opt=layer.loft
        self.setVisible(bool(opt))
        if not opt:
            return
        self.stylebox.setCurrentIndex(int(opt.smooth))
        self.cut.setChecked(layer.cut)
        self.hollow.setChecked(opt.hollow)
        self.options.setVisible(opt.hollow)
        self.wall.setValue(opt.wall)
        self.floor.setValue(opt.floor)
        self.top.setChecked(opt.top_open)
        self.bottom.setChecked(opt.bottom_open)
        self.floor.setEnabled(not opt.bottom_open)


class Editor(Q.QDialog):
    def __init__(self,parent,project):
        super().__init__(parent)
        self.project=project
        self.cache=M.PreviewCache()
        self.index=len(project.layers)-1
        self.history=[]
        self.future=[]
        self.loading=False
        self.result=None
        self.tool="ペン"
        self.setWindowTitle("PrintCAD   /   ペイントスケッチ")
        self.setStyleSheet(STYLE+"QListWidget{background:white;border:1px solid #ccdae4;border-radius:6px;padding:3px} QListWidget::item{padding:3px} QListWidget::item:selected{background:#d7efeb;color:#08685f;}")
        prefs=App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD")
        screen=self.screen().availableGeometry()
        self.resize(min(1130,screen.width()-30),min(745,screen.height()-70))
        if screen.width()<1180 or screen.height()<805:
            host=Q.QVBoxLayout(self)
            host.setContentsMargins(0,0,0,0)
            scroll=Q.QScrollArea()
            scroll.setWidgetResizable(True)
            content=Q.QWidget()
            content.setObjectName("canvas")
            scroll.setWidget(content)
            host.addWidget(scroll)
            main=Q.QVBoxLayout(content)
        else:
            main=Q.QVBoxLayout(self)
        main.setSpacing(8)
        def row(layout):
            r=Q.QHBoxLayout()
            r.setSpacing(6)
            layout.addLayout(r)
            return r
        def btn(layout,name,callback,role=""):
            marked=name in ("オフセット","角丸","面取り","診断","隙間を閉じる","図形削除","範囲を削除","輪郭","円弧","ペン","消しゴム","四角","円","直線","塗りつぶし","範囲","補助線","元に戻す","やり直す","全体表示","追加","削除","立体化","立体を更新")
            b=button(name,role,name if marked else None)
            if name in ("補助線","消しゴム","削除"):
                from printcad_design import icon
                b.setIcon(icon(name,"#7836ae" if name=="補助線" else "#b2492c"))
            b.setSizePolicy(Q.QSizePolicy.Fixed,Q.QSizePolicy.Fixed)
            b.setFixedWidth(b.fontMetrics().horizontalAdvance(name)+(46 if marked else 25))
            b.setAutoDefault(False)
            b.clicked.connect(lambda checked=False:callback())
            layout.addWidget(b)
            return b
        def num(layout,title,value,low=.01):
            layout.addWidget(label(title))
            from printcad_design import ScrubSpin
            f=ScrubSpin()
            f.setRange(low,10000)
            f.setValue(value)
            f.setSuffix(" mm")
            f.setKeyboardTracking(False)
            f.setAccessibleName(title)
            f.setMaximumWidth(116)
            layout.addWidget(f)
            return f
        def check(layout,title,on=False):
            w=Q.QCheckBox(title)
            w.setChecked(on)
            layout.addWidget(w)
            return w
        top=row(main)
        top.addWidget(label("ペイントスケッチ","brand"))
        self.flat_btn=btn(top,"上から描く（XY）",lambda:self.set_view_mode(False))
        self.turn_btn=btn(top,"横から描く（Z軸回転）",lambda:self.set_view_mode(True))
        self.loft_button=btn(top,"断面をつなぐ",lambda:self.loft.start())
        self.loft_button.setCheckable(True)
        self.loft_button.setToolTip("ロフト：底面を描いてから押すと、同じ形の上面を作ります。")
        self.flat_btn.setCheckable(True)
        self.turn_btn.setCheckable(True)
        self.flat_btn.setToolTip("今のレイヤーの図形を上から見て描き、押し出します。")
        self.turn_btn.setToolTip("縦断面をZ軸の周りに回転します。右側で多角形や回転角度を選べます。")
        self.plane_label=label("")
        top.addWidget(self.plane_label)
        top.addStretch()
        self.undo=btn(top,"元に戻す",lambda:self.restore(False))
        self.redo=btn(top,"やり直す",lambda:self.restore(True))
        self.active_plane=self.current().workspace
        self.segment_sets={}
        self.canvas=Canvas(self)
        btn(top,"全体表示",self.canvas.fit)
        rail=Q.QFrame()
        rail.setObjectName("paintRail")
        rail.setStyleSheet("QFrame#paintRail{background:#e7eef4;border:1px solid #c4d4df;border-radius:10px} QPushButton{text-align:left;padding-left:7px;min-height:28px} QPushButton:checked{background:#096b62;color:white;border-color:#096b62}")
        tools=Q.QVBoxLayout(rail)
        tools.setContentsMargins(5,6,5,6)
        tools.setSpacing(4)
        self.buttons={}
        for name in ("輪郭","ペン","消しゴム","四角","円","直線","円弧","塗りつぶし","範囲","補助線"):
            b=btn(tools,name,lambda t=name:self.select(t))
            b.setFixedWidth(108)
            b.setCheckable(True)
            active_tool(b,name)
            self.buttons[name]=b
        self.buttons["範囲"].setToolTip("クリックで図形を選択、ドラッグで矩形範囲を指定。選択後にドラッグで移動。")
        self.buttons["円弧"].setToolTip("始点、終点、弧が通る点の順にクリックして曲がった壁を描きます。")
        self.buttons["輪郭"].setToolTip("クリックで頂点を追加。始点または Enter で閉じて面にします。")
        tools.addStretch()
        opts=row(main)
        self.erase=check(opts,"切り抜く")
        self.erase.setStyleSheet("QCheckBox:checked{color:#ad381b;font-weight:bold;}")
        self.erase.setToolTip("今のレイヤーから描いた形を取り除きます。深さを指定する場合は右の面をクリックして「切り欠き」を選びます。")
        bottom=Q.QHBoxLayout()
        bottom.addWidget(label("マス"))
        self.grid=Q.QComboBox()
        self.grid.addItems(["0.1 mm","0.5 mm","1 mm","2 mm","5 mm"])
        self.grid.setCurrentIndex(max(0,min(4,prefs.GetInt("SketchGrid",2))))
        self.grid.currentIndexChanged.connect(self.change_grid)
        bottom.addWidget(self.grid)
        self.center_snap=check(opts,"マス中心",True)
        self.center_snap.setToolTip("直線の両端をマスの中心に合わせます。オフで交点や補助線に合わせます。")
        self.center_snap.toggled.connect(self.line_mode_changed)
        self.hollow=check(opts,"輪郭線")
        self.hollow.setToolTip("外寸を保ち、内側に指定した線幅で描きます")
        self.hollow.toggled.connect(self.update_tools)
        self.widthbox=num(opts,"線幅",self.step())
        self.widthbox.setToolTip("直線はマスと同じ幅で開始。手入力した幅は保持し、マスと同じ値に戻すと再び連動します。")
        self.line_width=None
        self.frame_width=2.
        self.widthbox.valueChanged.connect(self.width_changed)
        self.widthlabel=opts.itemAt(opts.count()-2).widget()
        self.sidebox=Q.QComboBox()
        self.sidebox.addItems(["中央","進行方向の左","進行方向の右"])
        opts.addWidget(self.sidebox)
        self.edge_label=label("次の辺")
        opts.addWidget(self.edge_label)
        self.line_next=btn(opts,"直線",lambda:self.arc_next.setChecked(False))
        self.arc_next=btn(opts,"円弧",lambda:self.arc_next.setChecked(True))
        for edge in (self.line_next,self.arc_next):
            edge.setCheckable(True)
            edge.setFixedWidth(94)
            active_tool(edge,edge.text())
        self.line_next.clicked.connect(lambda:self.line_next.setChecked(True))

        self.arc_next.setToolTip("次の1辺だけ円弧にします。終点のあと、弧が通る点をクリックしてください。")
        self.arc_next.toggled.connect(self.arc_mode_changed)
        self.angle=check(bottom,"45°刻み",prefs.GetBool("SketchAngle",False))
        self.snap=check(bottom,"スナップ",prefs.GetBool("SketchSnap",True))
        opts.addStretch()
        self.numeric=check(opts,"寸法入力")
        self.numeric.setToolTip("オンならクリックまたはドラッグ後に数値を入力。オフでもドラッグ中に数字を押せます。")
        self.adjustments=[btn(opts,name,lambda name=name:Assist.adjust(self,name)) for name in ("オフセット","角丸","面取り")]
        self.inspect_btn=btn(opts,"診断",lambda:Assist.diagnose(self))
        self.inspect_btn.setToolTip("輪郭の閉じ忘れ、自己交差、図形の重複を確認します。")
        self.repair_btn=btn(opts,"隙間を閉じる",self.canvas.close_path)
        self.size_btn=btn(opts,"寸法変更",self.resize_figure)
        self.rotate90=btn(opts,"90° 回転",lambda:self.transform_figure(angle=90))
        self.rotate=btn(opts,"角度を指定",self.rotate_figure)
        self.delete_item=btn(opts,"図形削除",lambda:self.transform_figure(delete=True),"destructive")
        self.duplicate=check(opts,"複製して移動")
        self.remove=btn(opts,"範囲を削除",self.delete_region,"destructive")
        self.guide_ops=[btn(opts,name,lambda n=name:self.select(n)) for name in ("領域追加","トリム","軸コピー")]
        self.aids=Aids(self,main,top,opts,btn,check)
        middle=Q.QSplitter(C.Qt.Horizontal)
        middle.setChildrenCollapsible(False)
        middle.setHandleWidth(8)
        middle.setStyleSheet("QSplitter::handle {background:#d6e2eb;border-radius:3px} QSplitter::handle:hover {background:#118477}")
        workspace=row(main)
        railScroll=Q.QScrollArea()
        railScroll.setWidgetResizable(True)
        railScroll.setWidget(rail)
        railScroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        railScroll.setFixedWidth(132)
        workspace.addWidget(railScroll)
        workspace.addWidget(middle,1)
        drawing=Q.QWidget()
        left=Q.QVBoxLayout(drawing)
        left.setContentsMargins(0,0,5,0)
        middle.addWidget(drawing)
        left.addWidget(self.canvas,1)
        self.quick=Q.QFrame(self.canvas)
        self.quick.setObjectName("figureTools")
        self.quick.setStyleSheet("QFrame#figureTools{background:rgba(240,248,251,248);border:1px solid #93b5c5;border-radius:9px} QPushButton{font-size:12px;min-height:25px}")
        floating=Q.QHBoxLayout(self.quick)
        floating.setContentsMargins(4,4,4,4)
        floating.setSpacing(3)
        for w in (self.size_btn,self.rotate90,self.rotate,self.delete_item):
            floating.addWidget(w)
        self.quick.hide()
        coords=row(left)
        self.coord=label("")
        self.coord.setMinimumWidth(1)
        coords.addWidget(self.coord,1)
        coords.addLayout(bottom)
        self.show_dims=check(coords,"寸法を表示",True)
        self.show_dims.toggled.connect(lambda *_:self.canvas.update())
        self.distances=label("")
        self.distances.setMinimumHeight(16)
        left.addWidget(self.distances)
        guides=row(left)
        self.offset=check(guides,"外周補助線")
        self.margin=num(guides,"内側へ",5,0)
        self.offset.toggled.connect(self.canvas.guide)
        self.margin.valueChanged.connect(self.canvas.guide)
        guides.addStretch()
        legend=label("紫の破線は印刷対象外")
        legend.setStyleSheet("color:#dcb1ff" if is_dark() else "color:#7336ae")
        guides.addWidget(legend)
        self.trim=btn(guides,"内側を削除",lambda:self.select("内側を削除" if self.trim.isChecked() else "補助線"))
        self.trim.setCheckable(True)
        self.trim.setToolTip("補助線で囲んだ赤い範囲を、今のレイヤーから切り抜きます。")
        btn(guides,"補助線クリア",self.clear_guides)
        right=Q.QVBoxLayout()
        pane=Q.QWidget()
        pane.setLayout(right)
        pane.setMinimumWidth(337)
        right.setContentsMargins(6,0,4,0)
        middle.addWidget(pane)
        middle.setStretchFactor(0,1)
        middle.setStretchFactor(1,0)
        middle.setSizes([760,337])
        middle.handle(1).setToolTip("左右にドラッグしてプレビューの幅を変更")
        self.preview_title=label("面をクリックで作図  ·  ドラッグで回転","subtitle")
        right.addWidget(self.preview_title)
        self.preview=Preview(self)
        self.split=Q.QSplitter(C.Qt.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(7)
        self.split.addWidget(self.preview)
        settings_scroll=Q.QScrollArea()
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setFrameShape(Q.QFrame.NoFrame)
        settings_scroll.setMinimumHeight(150)
        settings_page=Q.QWidget()
        settings_scroll.setWidget(settings_page)
        self.split.addWidget(settings_scroll)
        self.split.setStretchFactor(0,1)
        self.split.setStretchFactor(1,0)
        self.split.setSizes([190,300])
        self.split.handle(1).setToolTip("上下にドラッグしてプレビューの高さを変更")
        right.addWidget(self.split,1)
        right=Q.QVBoxLayout(settings_page)
        right.setContentsMargins(0,2,0,0)
        right.setSpacing(3)
        self.aids.edits(row(right),btn)
        layers=row(right)
        layers.addWidget(label("レイヤー","subtitle"))
        layers.addStretch()
        btn(layers,"追加",self.add_layer)
        self.drop=btn(layers,"削除",self.drop_layer)
        self.list=Q.QListWidget()
        self.list.setFixedHeight(80)
        self.list.currentRowChanged.connect(self.switch)
        right.addWidget(self.list)
        self.kind=Q.QComboBox()
        self.kind.addItems(["押し出し    ·    面から外へ","切り欠き    ·    面から内へ"])
        if self.project.face is None:
            self.kind.addItem("回転体    ·    XZ 断面を Z 軸で回転")
        self.kind.currentIndexChanged.connect(self.settings)
        right.addWidget(self.kind)
        dimensions=row(right)
        self.z=num(dimensions,"開始位置",0,-10000)
        self.z_label=dimensions.itemAt(0).widget()
        self.heightbox=num(dimensions,"高さ",2)
        self.depth_label=dimensions.itemAt(2).widget()
        for f in (self.z,self.heightbox):
            f.valueChanged.connect(self.settings)
        self.loft=LoftPanel(self,row,btn,num,check)
        right.addWidget(self.loft)
        self.turn_options=Q.QWidget()
        options=Q.QVBoxLayout(self.turn_options)
        options.setContentsMargins(0,0,0,0)
        options.setSpacing(4)
        right.addWidget(self.turn_options)
        style=row(options)
        self.turn_mode=Q.QComboBox()
        self.turn_mode.addItems(["滑らか","多角形"])
        style.addWidget(self.turn_mode)
        self.sides=Q.QSpinBox()
        self.sides.setRange(3,128)
        self.sides.setValue(6)
        self.sides.setSuffix(" 角形")
        self.sides.setAccessibleName("分割数")
        self.sides.setKeyboardTracking(False)
        style.addWidget(self.sides)
        self.basis_group=Q.QButtonGroup(self)
        basis_row=row(options)
        for i,name in enumerate(("辺まで描く","角まで描く")):
            b=button(name)
            b.setAutoDefault(False)
            b.setCheckable(True)
            b.setIconSize(C.QSize(42,42))
            b.setFixedHeight(48)
            b.setToolTip("上から見た図です。オレンジの線が回転軸から"+("辺の中央" if i==0 else "角")+"までの距離です。")
            self.basis_group.addButton(b,i)
            b.clicked.connect(self.settings)
            basis_row.addWidget(b)
        angles=row(options)
        self.start_angle=num(angles,"開始",0,-360)
        self.sweep=num(angles,"回転",360,1)
        for field in (self.start_angle,self.sweep):
            field.setMaximum(360)
            field.setSuffix("°")
            field.setSingleStep(15)
            field.setMaximumWidth(105)
        self.start_angle.setToolTip("最初の頂点の向き。0°は +X、正の角度は上から見て反時計回りです。")
        self.sweep.setToolTip("一周は360°。多角形では最後の面を指定角度で切ります。")
        self.bore=num(dimensions,"丸穴径",0,0)
        self.bore.setSpecialValueText("なし")
        self.bore.setToolTip("このレイヤーの中心に円形の貫通穴を開けます。0で解除。")
        self.bore_label=dimensions.itemAt(4).widget()
        for field in (self.sides,self.start_angle,self.sweep,self.bore):
            field.valueChanged.connect(self.settings)
        self.turn_mode.currentIndexChanged.connect(self.settings)
        self.info=label("")
        self.info.setWordWrap(True)
        self.info.setMinimumHeight(35)
        right.addWidget(self.info)
        self.example=button("例を描く　直径20 × 高さ20 mm")
        self.example.setAutoDefault(False)
        self.example.setToolTip("空のレイヤーに半径10 mm、高さ20 mmの断面を追加します。元に戻すこともできます。")
        self.example.clicked.connect(self.turn_example)
        right.addWidget(self.example)
        right.addStretch()
        self.help=label("")
        self.help.setWordWrap(True)
        main.addWidget(self.help)
        footer=row(main)
        self.status=label("","status")
        self.status.setWordWrap(True)
        footer.addWidget(self.status,1)
        import printcad_drafts
        self.draft=printcad_drafts.AutoSave(self,footer)
        btn(footer,"キャンセル",self.reject)
        self.ok=btn(footer,"立体を更新" if project.target else "立体化",self.finish,"primary")
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.select("ペン")
        self.refresh()
        def remember(*_):
            prefs.SetInt("SketchGrid",self.grid.currentIndex())
            prefs.SetBool("SketchSnap",self.snap.isChecked())
            prefs.SetBool("SketchAngle",self.angle.isChecked())
        self.finished.connect(remember)
        C.QTimer.singleShot(0,self.canvas.fit)

    def place_quick(self):
        self.quick.adjustSize()
        self.quick.move(max(0,(self.canvas.width()-self.quick.width())//2),8)
        self.quick.raise_()

    def local_face(self):
        plane=self.current().plane
        return self.project.face if plane is None else M.transformed(plane,M.plane_frame(plane).inverse())

    def local_layers(self):
        return [l for l in self.project.layers if l.workspace is self.current().workspace]

    def draw_on(self,face):
        if self.canvas.vertices:
            self.message("輪郭を閉じるか Esc で中止してから面を選んでください。")
            return
        if self.timer.isActive() or self.canvas.start is not None:
            return
        if not isinstance(face.Surface,Part.Plane):
            self.message("曲面には作図できません。青く光る平面をクリックしてください。")
            return
        self.aids.stop()
        self.remember()
        layers=self.project.layers
        if self.index==len(layers)-1 and self.current().shape is None and not self.current().loft:
            layers[self.index]=M.replace(self.current(),plane=face,z=0,revolve=False)
        else:
            self.index=len(layers)
            layers.append(M.Layer(f"レイヤー {self.index+1}",plane=face))
        self.erase.setChecked(False)
        self.select("四角" if self.tool in ("消しゴム","範囲","補助線","塗りつぶし") else self.tool)
        self.refresh()

    def current(self):
        return self.project.layers[self.index]

    def side(self):
        return [0,1,-1][self.sidebox.currentIndex()]

    def step(self):
        return [.1,.5,1,2,5][self.grid.currentIndex()]

    def width_changed(self,width):
        if self.tool in ("直線","円弧"):
            self.line_width=None if abs(width-self.step())<1e-7 else width
        elif self.tool in ("円","四角"):
            self.frame_width=width

    def sync_width(self):
        if self.tool not in ("直線","円弧","四角","円"):
            return
        value=(self.line_width or self.step()) if self.tool in ("直線","円弧") else self.frame_width
        blocked=self.widthbox.blockSignals(True)
        self.widthbox.setValue(value)
        self.widthbox.blockSignals(blocked)

    def line_mode_changed(self,*args):
        if self.tool=="直線":
            self.aids.stop()
            self.aids.set_latest(None)
            if self.canvas.pointer is not None:
                self.canvas.track(self.canvas.pointer)

    def change_grid(self,*args):
        self.line_mode_changed()
        self.sync_width()
        self.canvas.scale=max(self.canvas.scale,8/self.step())
        self.canvas.update()

    def arc_mode_changed(self,*args):
        self.line_next.setChecked(not self.arc_next.isChecked())
        if self.canvas.vertices and self.canvas.arc_end is None:
            self.canvas.path_status()
        self.canvas.update()

    def select(self,tool):
        if self.tool=="輪郭" and self.canvas.vertices and tool in ("直線","円弧","輪郭"):
            self.buttons[tool].setChecked(False)
            self.buttons["輪郭"].setChecked(True)
            if self.canvas.arc_end is None:
                self.arc_next.setChecked(tool=="円弧")
            else:
                self.message("膨らみを指定するか、右クリックで終点を戻してください。")
            return
        if self.canvas.vertices:
            self.canvas.clear_path()
            self.render()
        self.tool=tool
        self.canvas.setCursor(C.Qt.CrossCursor)
        self.arc_next.setChecked(False)
        self.sync_width()
        if tool=="軸コピー":
            self.canvas.mirror_index=self.canvas.picked
        self.trim.setChecked(tool=="内側を削除")
        self.canvas.reset_regions()
        self.aids.calibrate.setChecked(False)
        self.aids.eye.setChecked(False)
        for key,b in self.buttons.items():
            b.setChecked(key==tool)
        self.canvas.issues,self.canvas.proposed=[],[]
        self.canvas.selection=None
        self.canvas.picked=None
        if self.canvas.start is not None:
            self.preview.set_shape(self.result)
        self.canvas.start=None
        self.aids.note,self.aids.reference="",None
        self.canvas.setCursor(C.Qt.ArrowCursor if tool=="範囲" else C.Qt.CrossCursor)
        if tool=="範囲":
            self.aids.set_latest(None)
        self.help.setText({
            "ペン":"左ドラッグでマスを塗る    ·    右で消す    ·    ホイールで拡大    ·    中ボタンで移動",
            "消しゴム":"ドラッグして、このレイヤーのマスを消します。",
            "四角":"対角の2点をドラッグ。右ドラッグで四角く削ります。",
            "円":"中心から外へドラッグ。右ドラッグで丸く削ります。",
            "円弧":"① 始点 → ② 終点 → ③ 弧が通る点をクリック  ·  右クリックで1点戻す  ·  Escで中止",
            "輪郭":"頂点をクリック  ·  数字で寸法入力  ·  A で直線／円弧  ·  始点か Enter で閉じる  ·  右クリックで1点戻す",
            "直線":"始点から終点へドラッグ。両端は線幅の半分ずつ延びます。右ドラッグで溝を描きます。",
            "塗りつぶし":"このレイヤーの線で閉じた空白をクリックします。",
            "トリム":"紫の補助線をクリックすると、交点までの区間を削除します。",
            "領域追加":"補助線で囲んだ場所をクリックして現在のレイヤーに追加。右側で押し出し高さを調整できます。",
            "軸コピー":"対称軸にする紫の補助線をクリック。範囲で選んだ図形、未選択ならレイヤー全体を複製します。",
            "内側を削除":"紫の補助線で囲んだ赤い部分をクリックして削除  ·  右クリックか Esc で補助線に戻る",
            "補助線":"ドラッグで目印を作ります。端点・中点・交点にスナップできます。",
            "範囲":"クリックで図形を選択  ·  ドラッグで範囲を囲む  ·  選択後はドラッグで移動、Deleteで削除"}[tool])
        self.canvas.selection=None
        self.canvas.hit=None
        self.aids.stop()
        self.update_tools()
        self.canvas.update()

    def update_tools(self):
        for b in self.guide_ops:
            b.setVisible(self.tool in ("補助線","領域追加","トリム","軸コピー") or
                         (b.text()=="軸コピー" and self.tool=="範囲" and self.canvas.picked is not None))
            b.setCheckable(True)
            b.setChecked(self.tool==b.text())
        self.show_dims.setVisible(self.tool=="範囲")
        for widget in (self.edge_label,self.line_next,self.arc_next):
            widget.setVisible(self.tool=="輪郭")
        self.line_next.setEnabled(self.canvas.arc_end is None)
        self.line_next.setChecked(not self.arc_next.isChecked())
        self.arc_next.setEnabled(self.canvas.arc_end is None)
        self.center_snap.setVisible(self.tool=="直線")
        self.aids.chain.setVisible(self.tool=="直線")
        self.aids.rounded.setVisible(self.tool=="直線")
        self.aids.round_join.setVisible(self.tool=="直線")
        figure=self.tool in ("四角","円")
        self.hollow.setVisible(figure)
        line=self.tool in ("直線","円弧") or (figure and self.hollow.isChecked())
        self.sidebox.setVisible(self.tool=="直線")
        for widget in (self.widthlabel,self.widthbox):
            widget.setVisible(line)
        self.angle.setVisible(self.tool in ("直線","補助線","輪郭"))
        self.erase.setVisible(self.tool in ("ペン","四角","円","直線","円弧","輪郭"))
        self.numeric.setVisible(self.tool in ("直線","四角","円","補助線"))
        self.inspect_btn.setVisible(self.tool in ("輪郭","範囲"))
        self.repair_btn.setVisible(self.tool=="輪郭")
        self.repair_btn.setEnabled(self.canvas.can_close() and not self.arc_next.isChecked())
        for button in (self.size_btn,self.rotate90,self.rotate,self.delete_item,*self.adjustments):
            button.setVisible(self.tool=="範囲" and self.canvas.picked is not None)
            button.setEnabled(self.canvas.picked is not None)
        self.quick.setVisible(self.tool=="範囲" and self.canvas.picked is not None)
        if not self.quick.isHidden():
            self.place_quick()
        self.remove.setVisible(self.tool=="範囲" and self.canvas.picked is None)
        self.duplicate.setVisible(self.tool=="範囲" and self.canvas.picked is None)
        self.remove.setEnabled(self.tool=="範囲" and self.canvas.selection is not None)
        self.duplicate.setEnabled(self.tool=="範囲")
        self.erase.setEnabled(self.tool in ("ペン","四角","円","直線","円弧","輪郭"))
        self.widthbox.setEnabled(line)
        self.sidebox.setEnabled(self.tool=="直線")
        self.angle.setEnabled(self.tool in ("直線","補助線","輪郭"))
        self.undo.setEnabled(bool(self.canvas.vertices or self.history))
        self.redo.setEnabled(bool(self.future) and not self.canvas.vertices)
        self.example.setEnabled(not self.canvas.vertices)

    def state(self):
        self.segment_sets[self.active_plane]=self.canvas.segments[:]
        return self.project.layers[:],self.index,self.segment_sets.copy(),self.aids.latest

    def remember(self):
        self.history.append(self.state())
        self.history=self.history[-60:]
        self.future.clear()
        self.update_tools()

    def restore(self,redo):
        if self.canvas.vertices:
            if not redo:
                self.canvas.back_vertex()
            return
        self.aids.stop()
        src,dst=(self.future,self.history) if redo else (self.history,self.future)
        if src:
            dst.append(self.state())
            self.project.layers,self.index,self.segment_sets,latest=src.pop()
            self.canvas.segments=self.segment_sets.get(self.current().workspace,[])[:]
            if self.active_plane is not self.current().workspace:
                self.active_plane=self.current().workspace
                self.canvas.fit()
            self.canvas.selection=None
            self.refresh()
            if self.tool!="範囲":
                self.aids.set_latest(latest)
            if self.aids.active() and latest and latest.tool=="直線":
                points=latest.points()
                if abs(points[0]-points[-1])>1e-6:
                    self.aids.first,self.aids.last=points[0],points[-1]
                    self.aids.count=len(points)-1

    def clear_guides(self):
        self.remember()
        if self.tool=="内側を削除":
            self.select("補助線")
        self.canvas.segments=[]
        self.offset.setChecked(False)
        self.canvas.guide()

    def edit_region(self,delta=None,copy=False):
        shape=M.region(self.current().shape,*self.canvas.selection,delta,copy)
        box=M.rect(*self.canvas.selection)
        items=[]
        for part,subtract in self.current().items():
            remaining=part if copy else M.combine(part,box,True)
            if remaining is not None:
                items.append((remaining,subtract))
        if delta is not None:
            items.append((M.moved(self.current().shape.common(box),delta),False))
        self.paint(shape,tuple(items))

    def delete_region(self):
        try:
            self.edit_region()
            self.canvas.selection=None
            self.update_tools()
            self.canvas.update()
        except Exception as exc:
            self.message(str(exc))

    def resize_figure(self):
        from printcad_design import dialog,actions,Measure
        if self.canvas.picked is None:
            return
        shape,cut=self.current().items()[self.canvas.picked]
        box=shape.optimalBoundingBox(False)
        circle=(len(shape.Edges)==1 and isinstance(shape.Edges[0].Curve,Part.Circle))
        dlg=Q.QDialog(self)
        dlg.setWindowTitle("寸法変更")
        form=dialog(dlg,"切り抜きの寸法" if cut else "図形の寸法",
                    "直径と位置を変更します。" if circle else "画面の横・縦方向に図形全体を伸縮します。線の太さも変わります。")
        fields=[]
        for name,value in ([("直径",box.XLength)] if circle else [("幅",box.XLength),("高さ",box.YLength)]):
            field=Measure()
            field.setDecimals(3)
            field.setRange(.001,100000)
            field.setSuffix(" mm")
            field.setValue(value)
            form.addRow(name,field)
            fields.append(field)
        if not circle:
            lock=Q.QCheckBox("縦横比を固定")
            form.addRow(lock)
            def sync(source):
                if lock.isChecked():
                    dest=fields[1-source]
                    dest.blockSignals(True)
                    dest.setValue(fields[source].value()*(box.XLength/box.YLength if source else box.YLength/box.XLength))
                    dest.blockSignals(False)
            for i,field in enumerate(fields):
                field.valueChanged.connect(lambda _,i=i:sync(i))
            lock.toggled.connect(lambda _:sync(0))
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        reference=Q.QComboBox()
        reference.addItem("位置を固定しない")
        index=self.canvas.picked
        external=self.local_face()
        if external is not None:
            reference.addItem("作図面の外形", -1)
        items=self.current().items()
        for i,(part,subtract) in enumerate(items[:index]):
            bounds=M.figure_bounds(part)
            reference.addItem(f"{'切り抜き' if subtract else '図形'} {i+1} ｜ {bounds[1]-bounds[0]:g} × {bounds[3]-bounds[2]:g}",i)
        if reference.count()>1:
            form.addRow("位置の基準",reference)
            center=Q.QCheckBox("図形の中心まで測る")
            center.setChecked(circle)
            form.addRow(center)
            def direction(names):
                combo=Q.QComboBox()
                combo.addItems(names)
                value=Measure()
                value.setDecimals(3)
                value.setRange(-100000,100000)
                value.setSuffix(" mm")
                form.addRow(combo,value)
                return combo,value
            horizontal,dx=direction(["左端から","右端から","中心から X"])
            vertical,dy=direction(["下端から","上端から","中心から Y"])
            parallel=Q.QComboBox()
            if M.straight_directions(shape):
                form.addRow("最長辺の向き",parallel)
            def directions(*args):
                parallel.clear()
                parallel.addItem("向きを変えない")
                if reference.currentIndex()>0:
                    parent=reference.currentData()
                    base=external if parent==-1 else items[parent][0]
                    for deg in M.straight_directions(base):
                        parallel.addItem(f"基準の辺と平行（{deg:.2f}°）",deg)
                parallel.setEnabled(parallel.count()>1)
            reference.currentIndexChanged.connect(directions)
            directions()
            def populate(axis=None):
                active=reference.currentIndex()>0
                for w in (horizontal,vertical,dx,dy,center):
                    w.setEnabled(active)
                if not active:
                    return
                parent=reference.currentData()
                ref=M.figure_bounds(external if parent==-1 else items[parent][0])
                target=M.figure_bounds(shape)
                if axis!=1:
                    dx.setValue(M.axis_distance(ref,target,0,horizontal.currentIndex(),center.isChecked()))
                if axis!=0:
                    dy.setValue(M.axis_distance(ref,target,2,vertical.currentIndex(),center.isChecked()))
            reference.currentIndexChanged.connect(lambda *_:populate())
            center.toggled.connect(lambda *_:populate())
            horizontal.currentIndexChanged.connect(lambda *_:populate(0))
            vertical.currentIndexChanged.connect(lambda *_:populate(1))
            populate()
            for child,parent,xm,x,ym,y,c,_ in self.current().anchors:
                if child==index:
                    reference.setCurrentIndex(reference.findData(parent))
                    center.setChecked(c)
                    horizontal.setCurrentIndex(xm)
                    vertical.setCurrentIndex(ym)
                    dx.setValue(x)
                    dy.setValue(y)
            note=label("外接枠を基準にします。先に描いた図形の寸法変更に追従します。")
            note.setWordWrap(True)
            form.addRow(note)
        actions(buttons,"変更する")
        def apply_preview():
            if pending.isActive():
                pending.stop()
                preview()
            if buttons.button(Q.QDialogButtonBox.Ok).isEnabled():
                dlg.accept()
        buttons.accepted.connect(apply_preview)
        buttons.rejected.connect(dlg.reject)
        feedback=label("")
        feedback.setWordWrap(True)
        form.addRow(feedback)
        form.addRow(buttons)
        def options():
            anchor=None
            direction_angle=None
            if reference.count()>1:
                direction_angle=parallel.currentData() if parallel.currentIndex()>0 else None
                anchor=()
                if reference.currentIndex():
                    parent=reference.currentData()
                    bounds=M.figure_bounds(external) if parent==-1 else ()
                    anchor=(parent,horizontal.currentIndex(),dx.value(),vertical.currentIndex(),dy.value(),center.isChecked(),bounds)
            return dict(size=(fields[0].value(),fields[-1].value()),anchor=anchor,parallel=direction_angle)
        def preview():
            changes=options()
            self.canvas.reference=None
            if changes["anchor"]:
                parent=changes["anchor"][0]
                self.canvas.reference=external if parent==-1 else items[parent][0]
            valid=self.canvas.show_variant(changes)
            feedback.setStyleSheet("color:#146859" if valid else "color:#bc292a")
            feedback.setText("プレビュー中　紫は位置の基準" if valid and changes["anchor"] else
                             "プレビュー中" if valid else "立体を作れません。寸法と位置を確認してください。")
            buttons.button(Q.QDialogButtonBox.Ok).setEnabled(valid or self.result is None)
        pending=C.QTimer(dlg)
        pending.setSingleShot(True)
        pending.timeout.connect(preview)
        def schedule(*args):
            pending.start(95)
        if reference.count()>1:
            for combo in (reference,horizontal,vertical,parallel):
                combo.currentIndexChanged.connect(schedule)
            center.toggled.connect(schedule)
            dx.valueChanged.connect(schedule)
            dy.valueChanged.connect(schedule)
            def details(*args):
                linked=reference.currentIndex()>0
                for widget in (horizontal,vertical,dx,dy,center,note):
                    widget.setVisible(linked)
                if form.labelForField(parallel):
                    parallel.setVisible(linked and parallel.count()>1)
                    form.labelForField(parallel).setVisible(not parallel.isHidden())
                dlg.adjustSize()
            reference.currentIndexChanged.connect(details)
            details()
        for f in fields:
            f.valueChanged.connect(schedule)
        fields[0].selectAll()
        self.timer.stop()
        dlg.adjustSize()
        center_x=self.canvas.origin().real+box.Center.x*self.canvas.scale
        offset=6 if center_x>=self.canvas.width()/2 else max(6,self.canvas.width()-dlg.width()-6)
        dlg.move(self.canvas.mapToGlobal(C.QPoint(offset,6)))
        accepted=dlg.exec()
        pending.stop()
        self.canvas.reference=self.canvas.variant=None
        self.canvas.variant_error=False
        self.canvas.update()
        if accepted:
            self.transform_figure(**options())
        else:
            self.render()
        dlg.deleteLater()

    def rotate_figure(self):
        angle,ok=Q.QInputDialog.getDouble(self,"図形の中心で回転","角度（°）  正の値は反時計回り",45,-360,360,2)
        if ok and angle:
            self.transform_figure(angle=angle)

    def transform_figure(self,**changes):
        index=self.canvas.picked
        if index is None:
            return
        try:
            layer=self.current().edited(index,**changes)
            self.remember()
            self.project.layers[self.index]=layer
            self.refresh()
            if not changes.get("delete"):
                self.canvas.pick_figure(index)
        except Exception as exc:
            self.canvas.shift=0j
            self.canvas.update()
            self.message(str(exc))

    def paint_stroke(self,stroke,editing=False):
        part=stroke.footprint()
        result=M.combine(stroke.before,part,stroke.erase)
        items=self.current().items()
        if editing or stroke.prefix:
            items=items[:-1]
        self.paint(result,items+((part,stroke.erase),))

    def paint(self,shape,figures=()):
        self.remember()
        layer=self.current()
        # Appending a stroke keeps figure IDs. Rebuilding a region changes them.
        old=layer.items()
        keep=len(figures)>=len(old) and all(a is b and c==d for (a,c),(b,d) in zip(old,figures))
        self.project.layers[self.index]=M.replace(layer,shape=shape,figures=figures,anchors=layer.anchors if keep else ())
        self.refresh()

    def switch(self,index):
        if not self.loading and index>=0:
            self.aids.stop()
            self.canvas.clear_path()
            self.index=index
            self.canvas.selection=None
            self.refresh()

    def set_view_mode(self,turn):
        layer=self.current()
        self.turn_btn.setChecked(layer.revolve)
        self.flat_btn.setChecked(not layer.revolve)
        if layer.revolve==turn or layer.plane is not None or self.project.face is not None:
            return
        self.kind.setCurrentIndex(2 if turn else 0)

    def turn_example(self):
        layer=self.current()
        if not layer.revolve or layer.shape is not None or self.canvas.vertices:
            return
        self.aids.stop()
        part=M.rect(0j,10+20j)
        self.paint(part,((part,False),))
        self.canvas.fit()
        self.render()

    def settings(self,*args):
        if not self.loading:
            changing_plane=self.current().revolve!=(self.kind.currentIndex()==2)
            if changing_plane and self.canvas.vertices:
                self.loading=True
                self.kind.setCurrentIndex(2 if self.current().revolve else int(self.current().cut))
                self.loading=False
                self.message("輪郭を閉じるか、Escで中止してから作図面を切り替えてください。")
                return
            latest=None if changing_plane else self.aids.latest
            self.remember()
            if changing_plane:
                self.aids.stop()
                self.canvas.selection=None
            self.project.layers[self.index]=M.replace(self.current(),z=self.z.value(),
                sides=self.sides.value() if self.turn_mode.currentIndex() else 0,
                across_flats=self.basis_group.checkedId()==0,start_angle=self.start_angle.value(),
                sweep=self.sweep.value(),bore=self.bore.value(),
                height=self.heightbox.value(),cut=self.kind.currentIndex()==1,revolve=self.kind.currentIndex()==2)
            self.refresh()
            if changing_plane and self.current().revolve and self.current().shape is None:
                self.erase.setChecked(False)
                self.hollow.setChecked(False)
                self.aids.mirror.setCurrentIndex(0)
                self.select("四角")
            self.aids.set_latest(latest)

    def add_layer(self):
        self.aids.stop()
        self.remember()
        layers=self.project.layers
        plane=self.current().plane
        self.index=len(layers)
        self.canvas.clear_path()
        z=max([0]+[l.z+(0 if l.loft else l.height) for l in layers if not l.revolve and l.plane is plane and l.shape is not None and not l.cut])
        layers.append(M.Layer(f"レイヤー {self.index+1}",z=z,plane=plane))
        self.canvas.selection=None
        self.refresh()

    def drop_layer(self):
        self.aids.stop()
        if len(self.project.layers)>1:
            self.remember()
            self.canvas.clear_path()
            layer=self.current()
            if layer.loft and len(self.loft.indices())==2:
                a,b=self.loft.indices()
                other=a+b-self.index
                layers=self.project.layers
                layers[other]=M.replace(layers[other],loft=None,z=layers[b if layer.cut else a].z,
                                        height=max(.01,layers[b].z-layers[a].z))
            self.project.layers.pop(self.index)
            self.index=max(0,self.index-1)
            self.canvas.selection=None
            self.refresh()

    def refresh(self):
        self.aids.set_latest(None)
        if self.tool=="範囲":
            self.canvas.start=None
            self.canvas.pick_figure(None)
        plane=self.current().plane
        workspace=self.current().workspace
        if self.active_plane is not workspace:
            self.segment_sets[self.active_plane]=self.canvas.segments[:]
            self.active_plane=workspace
            self.canvas.segments=self.segment_sets.get(workspace,[])[:]
            self.canvas.fit()
        face_mode=plane is not None or self.project.face is not None
        self.plane_label.setVisible(face_mode)
        self.plane_label.setText("選択面に作図")
        self.plane_label.setToolTip("Z軸回転は選択を解除して新規作図すると使えます。")
        self.turn_btn.setVisible(not face_mode)
        self.flat_btn.setVisible(not face_mode)
        self.loft_button.setChecked(bool(self.current().loft))
        self.loft_button.setEnabled(not self.current().revolve)
        self.turn_btn.setEnabled(not self.current().loft)
        self.flat_btn.setEnabled(not self.current().loft)
        self.turn_btn.setChecked(self.current().revolve)
        self.flat_btn.setChecked(not self.current().revolve and not self.current().loft)
        self.example.setVisible(self.current().revolve and self.current().shape is None)
        self.loading=True
        self.list.clear()
        for i,l in enumerate(self.project.layers):
            if l.loft:
                ids=M.section_indices(self.project.layers,l)
                title="底面" if i==ids[0] else "上面" if i==ids[-1] else "中間面 "+str(ids.index(i))
                self.list.addItem(f"ロフト {l.loft.group}   {title}   Z {l.z:g} mm"+("   空" if l.shape is None else ""))
                continue
            if l.revolve:
                mode=f"{l.sides}角形" if l.sides else "滑らか"
                self.list.addItem(f"{i+1}   XZ   {mode}   {l.sweep:g}°   Z {l.z:g} mm"+("   空" if l.shape is None else ""))
                continue
            end=l.z+(-l.height if l.cut else l.height)
            location="選択面" if l.plane is not None else "基準面"
            self.list.addItem(f"{i+1}   {location}   {'切り欠き' if l.cut else '追加'}    {l.z:g} → {end:g} mm"+("   空" if l.shape is None else ""))
        self.list.setCurrentRow(self.index)
        self.list.scrollToItem(self.list.currentItem())
        self.drop.setEnabled(len(self.project.layers)>1)
        l=self.current()
        if self.kind.count()>2:
            self.kind.model().item(2).setEnabled(plane is None)
        self.kind.setVisible(not l.loft)
        self.loft.sync(l)
        self.kind.setCurrentIndex(2 if l.revolve else int(l.cut))
        self.heightbox.setVisible(not l.revolve and not l.loft)
        self.depth_label.setVisible(not l.revolve and not l.loft)
        self.z_label.setText("断面の高さ Z" if l.loft else "上下" if l.revolve else "開始位置")
        self.list.setFixedHeight(56 if l.revolve else 76 if l.loft else 80)
        self.info.setVisible(not (l.loft and l.loft.hollow))
        self.loft.change.setToolTip("別の断面をコピー、変形、または空にして描き直します。")
        self.drop.setText("削除")
        self.drop.setToolTip("残り1面になると押し出しに戻ります" if l.loft else "このレイヤーを削除")
        for field in (self.turn_options,self.bore,self.bore_label):
            field.setVisible(l.revolve)
        self.turn_mode.setCurrentIndex(int(bool(l.sides)))
        self.sides.setValue(l.sides or 6)
        self.sides.setVisible(bool(l.sides))
        for i in (0,1):
            b=self.basis_group.button(i)
            b.setVisible(bool(l.sides))
            if l.sides:
                b.setIcon(basis_icon(l.sides,i==0))
        self.basis_group.button(int(not l.across_flats)).setChecked(True)
        self.start_angle.setValue(l.start_angle)
        self.sweep.setValue(l.sweep)
        self.bore.setValue(l.bore)
        self.heightbox.setValue(l.height)
        self.z.setValue(l.z)
        title="深さ" if l.cut else "高さ"
        self.depth_label.setText(title)
        self.heightbox.setAccessibleName(title)
        self.example.setText("例を描く　軸から10 × 高さ20 mm" if l.sides else "例を描く　直径20 × 高さ20 mm")
        if l.loft:
            self.info.setText("「断面を編集」で変形・描き直し。中間面を追加すると膨らみも調整できます。")
        elif l.revolve and l.sides:
            radius=max(abs(l.shape.BoundBox.XMin),abs(l.shape.BoundBox.XMax)) if l.shape else 10
            ratio=math.cos(math.pi/l.sides)
            corner=radius/ratio if l.across_flats else radius
            edge=corner*ratio
            tip="中心から辺まで" if l.across_flats else "中心から角まで"
            prefix="例　" if l.shape is None else ""
            if l.sides%2:
                dims=f"中心 → 辺 {edge:.2f} mm　中心 → 角 {corner:.2f} mm"
            else:
                dims=f"辺から辺 {2*edge:.2f} mm　角から角 {2*corner:.2f} mm"
            self.info.setText(f"{prefix}{tip} {radius:.2f} mm"+("（一周分）" if l.sweep<360 else "")+"\n"+dims)
        elif l.revolve:
            self.info.setText("軸から右に10 mm描くと直径20 mmになります。丸穴径は直径で指定します。")
        else:
            self.info.setText(
                          "開始位置から内側へ削ります。" if l.cut else
                          "左に描くと、この面から外側に伸びます。" if plane is not None else
                          "立体の平面をクリックすると、そこに描けます。")
        self.loading=False
        self.update_tools()
        self.canvas.refresh()
        self.ok.setEnabled(False)
        self.status.setStyleSheet("color:#ccdeee" if is_dark() else "color:#54687b")
        self.status.setText("プレビューを更新中…")
        self.timer.start(260 if l.loft and l.loft.hollow else 100)

    def message(self,text):
        self.status.setStyleSheet("color:#ffac99" if is_dark() else "color:#bc292a")
        if text and text.isascii():
            from printcad_design import explain
            App.Console.PrintWarning("PrintCAD  "+text+"\n")
            text=explain("ペイントスケッチ",text)
        self.status.setText(text[:170])

    def render(self):
        self.timer.stop()
        self.result=None
        self.ok.setEnabled(False)
        layer=self.current()
        caption="面をクリックで作図  ·  ドラッグで回転"
        if layer.loft:
            caption=f"断面 Z {layer.z:g} mm" + (f"   壁 {layer.loft.wall:g} mm" if layer.loft.hollow else "")+"   ·   ドラッグで回転"
        self.preview_title.setText(caption)
        try:
            result=self.cache.build(self.project.base,self.project.layers)
            self.preview.set_shape(result)
            if result is None or not any(l.shape is not None for l in self.project.layers):
                self.message("軸の片側に断面を描くか、右の「例を描く」を押してください。" if self.current().revolve else "左のグリッドに形を描いてください。")
                return
            self.result=result
            self.ok.setEnabled(not self.canvas.vertices)
            b=result.optimalBoundingBox(False) if any(l.loft for l in self.project.layers) else result.BoundBox
            ok_color,warn_color=("#77e7d1","#ffb487") if is_dark() else ("#08776d","#ab491a")
            self.status.setStyleSheet("color:"+(ok_color if len(result.Solids)==1 else warn_color))
            self.status.setText(f"{b.XLength:.2f} × {b.YLength:.2f} × {b.ZLength:.2f} mm    ·    {len(result.Solids)} 個の立体")
        except Exception as exc:
            self.preview.set_shape(None)
            self.message(str(exc))

    def finish(self):
        if self.canvas.vertices:
            self.message("先に輪郭を閉じてください。")
            return
        self.render()
        if self.result is not None:
            self.accept()

    def canvas_paste(self,event):
        return event.matches(G.QKeySequence.Paste) and not isinstance(
            self.focusWidget(),(Q.QAbstractSpinBox,Q.QLineEdit,Q.QTextEdit,Q.QPlainTextEdit))

    def event(self,event):
        if event.type()==C.QEvent.ShortcutOverride and self.canvas_paste(event):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self,event):
        cv=self.canvas
        if cv.dim_drag:
            if event.key()==C.Qt.Key_Escape:
                cv.end_dimension(False)
            return
        if ((cv.vertices or cv.start is not None) and cv.arc_end is None
                and self.tool in ("輪郭","直線","円","四角","補助線","円弧")
                and event.modifiers()==C.Qt.NoModifier and event.text() and event.text() in "0123456789."):
            Assist.dimension(cv,event.text())
            return
        if (self.tool=="輪郭" and self.canvas.vertices and event.key()==C.Qt.Key_A
                and event.modifiers()==C.Qt.NoModifier and self.canvas.arc_end is None):
            if not event.isAutoRepeat():
                self.arc_next.toggle()
            return
        if event.key()==C.Qt.Key_Escape and self.tool in ("内側を削除","トリム","領域追加","軸コピー"):
            self.select("補助線")
            return
        if self.canvas.vertices:
            if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter):
                self.canvas.close_path()
                return
            if event.key()==C.Qt.Key_Escape:
                self.canvas.clear_path()
                self.arc_next.setChecked(False)
                self.update_tools()
                self.render()
                return
            if event.key()==C.Qt.Key_Backspace:
                self.canvas.back_vertex()
                return
        if event.key()==C.Qt.Key_Escape and self.aids.calibrate.isChecked():
            self.aids.calibrate.click()
            return
        if self.canvas_paste(event):
            event.accept()
            self.aids.paste_picture()
            return
        if self.tool=="範囲" and event.key()==C.Qt.Key_Escape:
            self.canvas.start=self.canvas.selection=None
            self.canvas.live.stop()
            self.preview.set_shape(self.result)
            self.canvas.pick_figure(None)
            return
        if self.tool=="範囲" and self.canvas.picked is not None and event.key()==C.Qt.Key_Delete:
            self.canvas.start=None
            self.canvas.live.stop()
            self.preview.set_shape(self.result)
            self.transform_figure(delete=True)
            return
        if event.key()==C.Qt.Key_Escape and self.aids.last is not None:
            self.canvas.start=None
            self.canvas.live.stop()
            self.canvas.cells.clear()
            self.preview.set_shape(self.result)
            self.aids.stop()
        elif event.key()==C.Qt.Key_Escape and self.aids.eye.isChecked():
            self.aids.eye.setChecked(False)
            self.aids.eyemode()
        elif event.matches(G.QKeySequence.Undo):
            self.restore(False)
        elif event.matches(G.QKeySequence.Redo):
            self.restore(True)
        elif event.key()==C.Qt.Key_Delete and self.remove.isEnabled():
            self.delete_region()
        else:
            super().keyPressEvent(event)

def dialog(panel,doc,selection,photo=False,draft=None,seed=None,pdf=None,remake=None):
    import printcad_drafts
    reopen=False
    if not seed and len(selection)==1 and selection[0].SubElementNames and hasattr(selection[0].Object,"PaintData"):
        reopen=panel.choose("ペイントスケッチの操作",["作成済みのレイヤーを再編集","この面に新しく描く"])==0
    project=printcad_drafts.decode(draft) if draft else M.Project(selection,reopen)
    if seed:
        project,image,width,center=seed
    if remake:
        project,info=remake
    editor=Editor(panel,project)
    if remake:
        editor.setWindowTitle("STLを再作成  ·  "+info)
        editor.list.setCurrentRow(len(project.layers)-1)
        editor.select("範囲")
        editor.ok.setText("承認して立体化")
        editor.ok.setFixedWidth(editor.ok.fontMetrics().horizontalAdvance(editor.ok.text())+60)
        editor.help.setText("右のレイヤーで高さを選び、輪郭や穴をクリックして編集します。元のSTLは承認後も残ります。")
        C.QTimer.singleShot(0,editor.canvas.fit)
    if seed:
        aids=editor.aids
        aids.image=image
        aids.picture_width=width
        aids.picture_center=center
        aids.opacity=.42
        if not aids.toggle.isChecked():
            aids.toggle.click()
        for control in (aids.calibrate,aids.adjust,aids.clear):
            control.show()
        editor.select("範囲" if project.layers[0].shape is not None else "輪郭")
        C.QTimer.singleShot(0,editor.canvas.fit)
    if draft:
        printcad_drafts.restore(editor,draft)
    if photo:
        if not editor.aids.toggle.isChecked():
            editor.aids.toggle.click()
        editor.setWindowTitle("治具作成   /   写真から作図")
        editor.help.setText("画像・PDF または Ctrl+V で下敷きを用意し、「2点で実寸」で縮尺を合わせてください。")
    try:
        if pdf and not editor.aids.configure(pdf=pdf):
            raise InterruptedError()
        if not (editor.exec() if hasattr(editor,"exec") else editor.exec_()):
            raise InterruptedError()
        result=project.save(doc,editor.result)
        if draft and draft.get("_recovery"):
            for path in printcad_drafts.interrupted():
                if str(path)==draft["_recovery"]:
                    path.with_suffix(".pending").unlink(missing_ok=True)
        return result
    finally:
        editor.draft.close()
        editor.timer.stop()
        editor.deleteLater()
