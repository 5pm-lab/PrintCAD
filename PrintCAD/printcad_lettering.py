"""Top view lettering. Preview and extrusion share the same Draft outline."""
import os
import printcad_placement as P
import FreeCAD as App
from printcad_design import processing,dimension, Q,C,G,Measure,STYLE,label,actions
from printcad_tools import top,lettering


def outline(faces,center):
    result=G.QPainterPath()
    for face in faces:
        path=G.QPainterPath()
        path.setFillRule(C.Qt.OddEvenFill)
        for wire in face.Wires:
            points=wire.discretize(Deflection=.008)
            if not points:
                continue
            path.moveTo(points[0].x-center.x,center.y-points[0].y)
            for v in points[1:]:
                path.lineTo(v.x-center.x,center.y-v.y)
            path.closeSubpath()
        result.addPath(path)
    return result


class Surface(Q.QWidget):
    def __init__(self,host,face):
        super().__init__()
        self.host=host
        self.area=outline([face],face.BoundBox.Center)
        self.holes=P.centers(face,face.BoundBox.Center)
        self.ink=G.QPainterPath()
        self.anchor=None
        self.setMinimumSize(390,255)
        self.setCursor(C.Qt.CrossCursor)

    def scale(self):
        r=self.area.boundingRect()
        return min((self.width()-44)/max(.001,r.width()),(self.height()-44)/max(.001,r.height()))

    def paintEvent(self,event):
        p=G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        p.fillRect(self.rect(),G.QColor("#e9eff5"))
        p.translate(self.width()/2,self.height()/2)
        s=self.scale()
        p.scale(s,s)
        p.setPen(G.QPen(G.QColor("#368982"),1.4/s))
        p.setBrush(G.QColor("#b4e2db"))
        p.drawPath(self.area)
        if self.anchor is not None:
            box=self.area.boundingRect()
            p.setPen(G.QPen(G.QColor("#8440b0"),1.5/s,C.Qt.DashLine))
            for axis,pos,_ in self.host.lines:
                if axis=="X":
                    p.drawLine(C.QLineF(pos,box.top(),pos,box.bottom()))
                else:
                    p.drawLine(C.QLineF(box.left(),-pos,box.right(),-pos))
        if not self.ink.isEmpty():
            for x,y in self.host.copies:
                p.fillPath(self.host.rotated.translated(x,-y),G.QColor("#546883"))
            color="#b83919" if self.host.invalid else "#123c54"
            p.fillPath(self.ink,G.QColor(color))
            p.setPen(G.QPen(G.QColor(color),1/s,C.Qt.DashLine))
            p.setBrush(C.Qt.NoBrush)
            pad=4/s
            p.drawRect(self.ink.boundingRect().adjusted(-pad,-pad,pad,pad))
            pt=p.transform().map(self.ink.boundingRect().topLeft())
            dimension(p,self.rect(),pt,f"{self.host.angle.value():g}°",not self.host.invalid)
        p.end()

    def point(self,e):
        pos=e.position() if hasattr(e,"position") else e.localPos()
        return (pos-C.QPointF(self.width()/2,self.height()/2))/self.scale()

    def mousePressEvent(self,e):
        if e.button()!=C.Qt.LeftButton or self.ink.isEmpty():
            return
        pt=self.point(e)
        bounds=self.ink.boundingRect()
        self.origin=(self.host.xval.value(),self.host.yval.value())
        self.axis=None
        P.start_copy(self,e,self.origin)
        self.anchor=pt-C.QPointF(self.host.xval.value(),-self.host.yval.value()) if bounds.contains(pt) else C.QPointF()
        self.setCursor(C.Qt.ClosedHandCursor)
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self,e):
        if self.anchor is not None:
            pt=self.point(e)-self.anchor
            h=self.host
            P.copy_on_move(self,e,h.copies)
            shift=e.modifiers() & C.Qt.ShiftModifier
            x,y,self.axis=P.constrain(pt.x(),-pt.y(),self.origin,self.axis,shift,self.scale())
            h.lines=[]
            if h.snap.isChecked() and not e.modifiers() & C.Qt.AltModifier and (self.axis or not shift):
                b=self.area.boundingRect()
                r=h.rotated.boundingRect()
                if self.axis!="Y":
                    x=P.align(x,b.left(),b.right(),r.left(),r.right(),"X",self.scale(),[q[0] for q in self.holes],h.lines)
                if self.axis!="X":
                    y=P.align(y,-b.bottom(),-b.top(),-r.bottom(),-r.top(),"Y",self.scale(),[q[1] for q in self.holes],h.lines)
            h.position(x,y)

    def mouseReleaseEvent(self,e):
        if self.anchor is not None:
            self.mouseMoveEvent(e)
            self.anchor=None
            self.host.lines=[]
            self.host.place()
            self.setCursor(C.Qt.CrossCursor)


class LetterDialog(Q.QDialog):
    def __init__(self,parent,obj,face,font):
        super().__init__(parent)
        self.obj,self.face,self.font=obj,face,font
        self.string=None
        self.path=G.QPainterPath()
        self.invalid=True
        self.setWindowTitle("文字入れ")
        self.setStyleSheet(STYLE)
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.finished.connect(lambda *_:self.timer.stop())
        layout=Q.QVBoxLayout(self)
        layout.setContentsMargins(18,16,18,16)
        row=Q.QHBoxLayout()
        layout.addLayout(row,1)
        form=Q.QFormLayout()
        form.setSpacing(10)
        row.addLayout(form)
        form.addRow(processing("文字入れ　·　加工方法","文字入れ"))
        self.text=Q.QLineEdit()
        self.text.setPlaceholderText("例　工具")
        self.text.setMinimumWidth(214)
        form.addRow(self.text)
        self.mode=Q.QComboBox()
        self.mode.addItems(["浮き彫り（追加）","彫り込み（削る）"])
        form.addRow(self.mode)
        def field(title,value,lo,hi):
            b=Measure()
            b.setDecimals(3)
            b.setRange(lo,hi)
            b.setSingleStep(.1)
            b.setValue(value)
            b.setSuffix(" mm")
            form.addRow(title,b)
            return b
        self.size=field("文字サイズ",6,.1,1000)
        self.amount=field("高さ",.8,.01,100)
        self.angle=field("回転角度",0,-360,360)
        self.angle.setSuffix("°")
        self.angle.setSingleStep(15)
        self.angle.valueChanged.connect(self.place)
        self.snap=Q.QCheckBox("スナップ")
        self.snap.setChecked(True)
        form.addRow(self.snap)
        form.addRow(label("面の中心からの移動","subtitle"))
        self.xval=field("横 X",0,-10000,10000)
        self.yval=field("縦 Y",0,-10000,10000)
        reset=Q.QPushButton("中央に戻す")
        reset.setAutoDefault(False)
        reset.clicked.connect(lambda *_:self.position(0,0))
        form.addRow(reset)
        self.mode.currentIndexChanged.connect(lambda i:form.labelForField(self.amount).setText("深さ" if i else "高さ"))
        right=Q.QVBoxLayout()
        row.addLayout(right,1)
        right.addWidget(label("選択した面を真上から表示","heading"))
        self.view=Surface(self,face)
        self.copies=[]
        self.lines=[]
        P.Keys(self.view,(self.xval,self.yval),self.copies,self.place)
        P.AngleKeys(self.view,self.angle,self.snap)
        right.addWidget(self.view,1)
        right.addWidget(label("青緑が加工面　Shift 縦横固定　Ctrl 複製　Alt 吸着解除"))
        self.status=label("文字を入力してください。","status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(buttons,"加工を確定")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        self.ok.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.text.textChanged.connect(self.schedule)
        self.size.valueChanged.connect(self.schedule)
        self.xval.valueChanged.connect(self.place)
        self.yval.valueChanged.connect(self.place)
        from printcad_drafts import OperationDraft
        self.params=OperationDraft(self,buttons,"letter",lambda:[self.size,self.amount,self.angle,self.xval,self.yval],self.mode)
        self.resize(830,482)
        self.text.setFocus()

    def schedule(self,*_):
        self.ok.setEnabled(False)
        self.timer.start(180)
        self.status.setText("文字の輪郭を計算中…")

    def refresh(self):
        self.timer.stop()
        self.path=G.QPainterPath()
        self.view.ink=G.QPainterPath()
        self.view.update()
        self.ok.setEnabled(False)
        value=self.text.text()
        if not value.strip():
            self.status.setText("文字を入力してください。")
            return
        try:
            import Draft
            if self.string is None:
                self.string=Draft.make_shapestring(value,self.font,self.size.value(),0)
                self.string.Visibility=False
            else:
                self.string.String=value
                self.string.Size=self.size.value()
            self.obj.Document.recompute()
            shape=self.string.Shape
            if not self.string.isValid() or shape.isNull() or not shape.Faces:
                raise ValueError("空の輪郭")
            self.path=outline(shape.Faces,shape.BoundBox.Center)
            self.place()
        except Exception as err:
            App.Console.PrintWarning("PrintCAD lettering: "+str(err)+"\n")
            self.status.setText("文字の輪郭を作れません。文字やサイズを変更してください。")

    def position(self,x,y):
        for box,n in ((self.xval,x),(self.yval,y)):
            box.blockSignals(True)
            box.setValue(n)
            box.blockSignals(False)
        self.place()

    def place(self,*_):
        if self.path.isEmpty() or self.timer.isActive():
            return
        self.rotated=G.QTransform().rotate(-self.angle.value()).map(self.path)
        ink=self.rotated.translated(self.xval.value(),-self.yval.value())
        self.view.ink=ink
        self.invalid=not ink.subtracted(self.view.area).isEmpty()
        used=[ink]
        for x,y in self.copies:
            copy=self.rotated.translated(x,-y)
            if not copy.subtracted(self.view.area).isEmpty() or any(copy.intersects(o) for o in used):
                self.invalid=True
            used.append(copy)
        self.view.update()
        self.ok.setEnabled(not self.invalid)
        r=ink.boundingRect()
        self.status.setStyleSheet("color:#a53c1b" if self.invalid else "color:#09685f")
        hint="穴や外周にかかっています。青緑の部分をクリックするか、文字を小さくしてください。" if self.invalid else "この位置に配置できます。"
        self.status.setText(f"文字の実寸　{r.width():.2f} × {r.height():.2f} mm　｜　{hint}")
        if self.copies and self.invalid:
            self.status.setText("文字同士の重なり、穴や外周を確認してください。Backspace で複製を戻せます。")
        b=self.view.area.boundingRect()
        self.status.setText(self.status.text()+"\n"+P.distances(self.xval.value(),self.yval.value(),
                            (b.left(),b.right(),-b.bottom(),-b.top()))+"　"+" ".join(i+k for i,_,k in self.lines))

    def accept(self):
        if self.timer.isActive():
            self.refresh()
        if self.ok.isEnabled():
            super().accept()


def create(parent,obj,face):
    top(obj,face)
    font=os.path.join(os.environ.get("WINDIR",r"C:\Windows"),"Fonts","meiryo.ttc")
    if not os.path.isfile(font):
        font=Q.QFileDialog.getOpenFileName(parent,"フォントを選択","","Font (*.ttf *.ttc *.otf)")[0]
        if not font:
            raise InterruptedError()
    dlg=LetterDialog(parent,obj,face.copy(),font)
    if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
        raise InterruptedError()
    height=dlg.amount.value()*(-1 if dlg.mode.currentIndex() else 1)
    for i,(x,y) in enumerate([(dlg.xval.value(),dlg.yval.value())]+dlg.copies):
        obj=lettering(obj,dlg.face,dlg.text.text(),font,dlg.size.value(),height,
                      x,y,dlg.string if not i else None,dlg.angle.value())
        obj.Document.recompute()
    return obj
