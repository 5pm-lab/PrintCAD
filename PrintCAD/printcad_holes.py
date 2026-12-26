"""Interactive drilling. Keep a temporary cut inside the command's undo transaction."""
import math
from printcad_guides import Guides
import FreeCAD as App
import FreeCADGui as Gui
import Part
import printcad_design as D
from printcad_design import Q,C,G
from printcad_tools import face_axes

V=App.Vector
HOLES=("貫通穴","ネジ通し穴","磁石穴","面に穴")


class Pattern(list):
    """Pass native cylinder placements to commit without persisting guides."""
    def __init__(self,values,cylinders):
        super().__init__(values)
        self.cylinders=cylinders


def apply_pattern(obj,face,operation,values):
    if not isinstance(values,Pattern):
        return operation(obj,face,*values)
    from printcad_core import combine
    doc=obj.Document
    tools=[]
    for r,length,pos,direction in values.cylinders:
        tool=doc.addObject("Part::Cylinder","Drill")
        tool.Radius,tool.Height=r,length
        tool.Placement=App.Placement(pos,App.Rotation(V(0,0,1),direction))
        tool.Visibility=False
        tools.append(tool)
    group=doc.addObject("Part::Compound","HoleTools")
    group.Links=tools
    doc.recompute()
    return combine(obj,group,True)


class Surface(Q.QWidget):
    """Transparent mouse layer above the real FreeCAD viewport."""
    def __init__(self,dialog):
        super().__init__(dialog)
        self.dialog=dialog
        self.grab_delta=None
        self.setCursor(C.Qt.CrossCursor)
        self.setMouseTracking(True)

    def frame(self):
        # Derive both directions from the same FreeCAD focal plane. With a
        # portrait viewport getPointOnScreen and getPoint use different scales.
        v=self.dialog.view
        w,h=v.getSize()
        base=v.getPoint(0,0)
        across=v.getPoint(w,0)-base
        above=v.getPoint(0,h)-base
        camera=v.getCameraNode()
        eye=V(*camera.position.getValue().getValue()) if hasattr(camera,"heightAngle") else None
        return base,across,above,eye,v.getViewDirection()

    def screen(self,point,frame=None):
        base,across,above,eye,normal=frame or self.frame()
        if eye is not None:
            ray=point-eye
            factor=normal.dot(base-eye)/max(1e-6,normal.dot(ray))
            point=eye+ray*factor
        offset=point-base
        x=self.width()*offset.dot(across)/across.dot(across)
        y=self.height()*(1-offset.dot(above)/above.dot(above))
        return C.QPoint(round(max(-1e6,min(x,1e6))),round(max(-1e6,min(y,1e6))))

    def coordinates(self,pos):
        h=self.dialog
        base,across,above,eye,ray=self.frame()
        q=base+across*(pos.x()/self.width())+above*(1-pos.y()/self.height())
        if eye is not None:
            ray=q-eye
            ray.normalize()
        divisor=ray.dot(h.normal)
        if abs(divisor)<.01:
            return None
        offset=q+ray*((h.origin-q).dot(h.normal)/divisor)-h.origin
        return offset.dot(h.right),offset.dot(h.up)

    def paintEvent(self,event):
        h=self.dialog
        painter=G.QPainter(self)
        painter.fillRect(self.rect(),G.QColor(0,0,0,1))
        painter.setRenderHint(G.QPainter.Antialiasing)
        frame=self.frame()
        h.guides.draw(painter,frame)
        h.guides.dimensions(painter,frame)
        if h.guides.batch.isChecked() or h.guides.blocked:
            painter.end()
            return
        p=self.screen(h.center,frame)
        color=G.QColor("#00776e" if h.valid else "#bc4119")
        ring=G.QPolygonF()
        for i in range(65):
            angle=i*math.pi/32
            point=h.center+(h.right*math.cos(angle)+h.up*math.sin(angle))*h.radius
            ring.append(C.QPointF(self.screen(point,frame)))
        for ink,size in ((G.QColor("white"),3.5),(color,1.8)):
            painter.setPen(G.QPen(ink,size))
            painter.drawPolyline(ring)
            painter.drawLine(p+C.QPoint(-12,0),p+C.QPoint(12,0))
            painter.drawLine(p+C.QPoint(0,-12),p+C.QPoint(0,12))
        painter.setPen(G.QPen(G.QColor("white"),2))
        painter.setBrush(color)
        painter.drawEllipse(p,5,5)
        painter.end()

    def mousePressEvent(self,event):
        if event.button()!=C.Qt.LeftButton:
            return
        pos=event.pos()
        coords=self.coordinates(pos)
        if coords is None:
            self.dialog.align()
            return
        if self.dialog.guides.click(complex(*coords)):
            return
        if (pos-self.screen(self.dialog.center)).manhattanLength()<16:
            self.grab_delta=[b.value()-v for b,v in zip(self.dialog.boxes[-2:],coords)]
        else:
            self.grab_delta=(0,0)
            self.place(pos)
        self.setCursor(C.Qt.ClosedHandCursor)

    def place(self,pos):
        xy=self.coordinates(pos)
        if xy is None:
            return
        guides=self.dialog.guides
        p=guides.pick(complex(*xy)+complex(*self.grab_delta))
        for field,x in zip(self.dialog.boxes[-2:],(p.real,p.imag)):
            field.blockSignals(True)
            field.setValue(round(x,3))
            field.blockSignals(False)
        self.dialog.request()

    def mouseMoveEvent(self,event):
        if self.grab_delta is not None:
            self.place(event.pos())
        else:
            xy=self.coordinates(event.pos())
            if xy is not None:
                g=self.dialog.guides
                g.hover=g.pick(complex(*xy))
                self.update()

    def leaveEvent(self,event):
        self.dialog.guides.clear_hit()
        self.dialog.guides.hover=None

    def mouseReleaseEvent(self,event):
        if self.grab_delta is not None:
            self.place(event.pos())
            self.grab_delta=None
            self.setCursor(C.Qt.CrossCursor)
            self.dialog.render_cut()

    def wheelEvent(self,event):
        if event.angleDelta().y()>0:
            self.dialog.view.zoomIn()
        elif event.angleDelta().y()<0:
            self.dialog.view.zoomOut()
        self.update()
        event.accept()


class Drill(Q.QDialog):
    def __init__(self,panel,title,fields,selection):
        self.main=Gui.getMainWindow()
        super().__init__(self.main,C.Qt.Dialog|C.Qt.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        self.panel=panel
        self.title=title
        self.area=panel.editor.area
        self.obj=selection.Object
        self.doc=self.obj.Document
        self.face=selection.SubObjects[0]
        self.sub=selection.SubElementNames[0]
        self.view=Gui.activeDocument().activeView()
        self.saved_camera=None
        self.normal=self.face.normalAt(0,0)
        self.through=title in HOLES[:2]
        self.right,self.up=V(1,0,0),V(0,1,0)
        if title=="面に穴":
            self.right,self.up=face_axes(self.face)
            self.origin=self.face.CenterOfMass
        elif self.through:
            b=self.obj.Shape.BoundBox
            self.origin=V(b.Center.x,b.Center.y,self.face.CenterOfMass.z)
        else:
            self.origin=self.face.BoundBox.Center
        self.center=self.origin
        self.radius=fields[0][1]/2
        self.valid=False
        self.preview=None
        self.follow=C.QTimer(self)
        self.follow.timeout.connect(self.follow_camera)
        self.last_camera=None
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render_cut)
        self.setGeometry(C.QRect(self.main.mapToGlobal(C.QPoint()),self.main.size()))
        self.surface=Surface(self)
        self.surface.setGeometry(C.QRect(self.area.mapTo(self.main,C.QPoint()),self.area.size()))
        card=Q.QFrame(self)
        card.setObjectName("drill")
        card.setStyleSheet(D.STYLE+"QFrame#drill{background:#f6f9fb;border:1px solid #92b4bd;border-radius:10px;}")
        form=Q.QFormLayout(card)
        form.setContentsMargins(14,14,14,14)
        form.setSpacing(9)
        form.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
        form.addRow(D.label(title+"　/　プレビュー","heading"))
        help_text=D.label("十字をドラッグするか、面をクリックして穴の中心を移動します。ホイールで拡大できます。")
        help_text.setWordWrap(True)
        form.addRow(help_text)
        self.boxes=[]
        for i,(key,val,minimum) in enumerate(fields):
            field=D.Measure()
            field.setDecimals(3)
            field.setRange(minimum,10000)
            field.setValue(val)
            field.setSingleStep(.1 if i<len(fields)-2 else 1)
            field.setSuffix(" mm")
            field.setAccessibleName(key)
            field.valueChanged.connect(self.request)
            form.addRow("直径" if i==0 else key,field)
            self.boxes.append(field)
        row=Q.QHBoxLayout()
        for text,callback in [("面を正面に",self.align),("位置リセット",self.reset)]:
            b=D.button(text)
            b.setAutoDefault(False)
            b.clicked.connect(callback)
            row.addWidget(b)
        form.addRow(row)
        self.help_text=help_text
        self.guides=Guides(self,form)
        self.note=D.label("")
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(42)
        form.addRow(self.note)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons)
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        self.ok.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        card.setFixedWidth(max(290,min(340,panel.width()-14)))
        self.card=card
        self.scroll=Q.QScrollArea(self)
        self.scroll.setWidget(card)
        self.scroll.setFrameShape(Q.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.scroll.move(panel.mapTo(self.main,C.QPoint(3,12)))
        self.resize_card()

    def resize_card(self):
        self.card.layout().activate()
        self.card.adjustSize()
        height=min(self.card.height(),self.height()-self.scroll.y()-12)
        self.scroll.resize(self.card.width()+(20 if height<self.card.height() else 0),height)

    def follow_camera(self):
        camera=self.view.getCamera()
        if camera!=self.last_camera:
            self.last_camera=camera
            self.surface.update()

    def align(self):
        if self.saved_camera is None:
            self.saved_camera=self.view.getCamera()
        rotation=App.Rotation(self.right,self.up,self.normal,"ZYX")
        self.view.setCameraOrientation(rotation)
        self.view.fitAll()
        self.surface.update()

    def reset(self):
        for field in self.boxes[-2:]:
            field.setValue(0)

    def request(self,*args):
        x,y=[b.value() for b in self.boxes[-2:]]
        self.center=self.origin+self.right*x+self.up*y
        self.radius=self.boxes[0].value()/2
        batch=self.guides.batch.isChecked()
        self.help_text.setText("紫の四角すべてに穴を配置します。位置は補助作図の設定で調整します。" if batch else "十字をドラッグ、または面をクリックして穴を移動します。ホイールで拡大できます。")
        for b in self.boxes[-2:]:
            b.setEnabled(not batch)
        if self.guides.blocked:
            self.timer.stop()
            self.invalid("補助作図を完成させるか「補助作図なし」を選んでください。")
            return
        self.valid=batch or self.face.isInside(self.center,1e-5,True)
        self.surface.update()
        if not self.valid:
            self.timer.stop()
            self.invalid("中心が選択面の外です。面内をクリックしてください。")
        elif not self.timer.isActive():
            self.timer.start(35)

    def invalid(self,reason):
        self.valid=False
        self.ok.setEnabled(False)
        self.note.setStyleSheet("color:#b44018")
        self.note.setText(reason)
        if self.preview is not None:
            self.preview.Visibility=False
            self.obj.Visibility=True
        self.surface.update()

    def render_cut(self):
        self.timer.stop()
        batch=self.guides.batch.isChecked()
        if self.guides.blocked:
            self.invalid("補助作図を完成させるか「補助作図なし」を選んでください。")
            return
        centers=[self.guides.world(p) for p in self.guides.points] if batch else [self.center]
        if not 1<=len(centers)<=64:
            self.invalid("一括配置は64個までです。個数を減らしてください。")
            return
        if any(not self.face.isInside(p,1e-5,True) for p in centers):
            self.invalid("面の外に中心があります。位置や余白を調整してください。")
            return
        if any((p-q).Length<=2*self.radius+1e-6 for i,p in enumerate(centers) for q in centers[:i]):
            self.invalid("穴同士が接触します。直径を小さくするか間隔を広げてください。")
            return
        try:
            self.cylinders=[]
            b=self.obj.Shape.BoundBox
            for p in centers:
                if self.through:
                    args=(self.radius,b.ZLength+2,V(p.x,p.y,b.ZMin-1),V(0,0,1))
                else:
                    args=(self.radius,self.boxes[1].value()+.01,p+self.normal*.01,-self.normal)
                self.cylinders.append(args)
            tools=[Part.makeCylinder(*args) for args in self.cylinders]
            cutter=Part.makeCompound(tools) if batch else tools[0]
            shape=self.obj.Shape.cut(cutter)
            if shape.isNull() or not shape.Solids or not shape.isValid() or self.obj.Shape.Volume-shape.Volume<1e-8:
                raise ValueError()
            self.preview.Shape=shape
            self.obj.Visibility=False
            self.preview.Visibility=True
            self.doc.recompute()
            self.valid=True
            self.ok.setEnabled(True)
            boundary=self.face.OuterWire
            clearance=min(boundary.distToShape(Part.Vertex(p))[0] for p in centers)-self.radius
            if clearance<=1e-6:
                self.note.setStyleSheet("color:#ac420e;font-weight:bold")
                self.note.setText("注意　穴が外周に接触、またははみ出します。余白を広げてください。")
            else:
                self.note.setStyleSheet("color:#09685f")
                self.note.setText(f"プレビュー中　穴の縁から外周まで最短 {clearance:.2f} mm")
            self.surface.update()
        except Exception:
            self.invalid("穴を作れません。直径や位置を調整してください。")

    def accept(self):
        for field in self.boxes:
            field.interpretText()
        self.request()
        self.render_cut()
        if self.valid:
            super().accept()

    def run(self):
        visible=self.obj.Visibility
        self.panel.timer.stop()
        self.panel.selectionTimer.stop()
        self.panel.highlighting.clear()
        self.panel.measurements.update(None,None)
        self.panel.editor.clear_view()
        widgets=self.panel.editor.grips+[self.panel.editor.bar,self.panel.gridBox]
        for widget in widgets:
            widget.hide()
        try:
            self.follow.start(40)
            self.preview=self.doc.addObject("Part::Feature","HolePreview")
            self.preview.Label="穴のプレビュー"
            self.preview.ViewObject.ShapeColor=self.obj.ViewObject.ShapeColor
            self.preview.ViewObject.LineColor=self.obj.ViewObject.LineColor
            self.preview.ViewObject.Selectable=False
            if self.view.getViewDirection().dot(self.normal)>-.06:
                self.align()
            self.request()
            self.render_cut()
            if not (self.exec() if hasattr(self,"exec") else self.exec_()):
                raise InterruptedError()
            values=[b.value() for b in self.boxes]
            return Pattern(values,self.cylinders) if self.guides.batch.isChecked() else values
        finally:
            self.follow.stop()
            self.timer.stop()
            if self.preview is not None:
                self.doc.removeObject(self.preview.Name)
            self.obj.Visibility=visible
            if self.saved_camera:
                self.view.setCamera(self.saved_camera)
            self.panel.timer.start()
            self.deleteLater()
