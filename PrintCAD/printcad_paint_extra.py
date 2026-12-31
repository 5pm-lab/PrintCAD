"""Optional paint aids. References and construction marks never enter the solid."""
from dataclasses import dataclass,replace
import math
from printcad_design import Q,C,G,label,icon
import printcad_paint_model as M


@dataclass(frozen=True)
class Stroke:
    tool:str
    a:complex
    b:complex
    before:object
    erase:bool
    axes:int
    width:float
    side:int
    rounded:bool
    hollow:bool=False
    prefix:tuple=()
    round_join:bool=False

    def points(self):
        return self.prefix+(self.a,self.b)

    def footprint(self):
        if self.tool=="四角":
            shape=M.rect(self.a,self.b)
        elif self.tool=="円":
            shape=M.circle(self.a,self.b)
        else:
            shape=M.joined_wall(self.points(),self.width,self.side,self.rounded,self.round_join)
        if self.hollow:
            a,b,w=self.a,self.b,self.width
            if self.tool=="四角":
                d=b-a
                if min(abs(d.real),abs(d.imag))<=2*w:
                    raise ValueError("線幅は短い辺の半分より小さくしてください。")
                inset=complex(math.copysign(w,d.real),math.copysign(w,d.imag))
                inner=M.rect(a+inset,b-inset)
            else:
                if abs(b-a)<=w:
                    raise ValueError("線幅は半径より小さくしてください。")
                inner=M.circle(a,a+abs(b-a)-w)
            shape=M.combine(shape,inner,True)
        return M.mirrored(shape,self.axes)

    def result(self):
        return M.combine(self.before,self.footprint(),self.erase)

    def dimensions(self):
        d=self.b-self.a
        extra=(("線幅",self.width),) if self.hollow else ()
        if self.tool=="四角":
            return (("幅",abs(d.real)),("奥行",abs(d.imag)))+extra
        if self.tool=="円":
            return (("直径",2*abs(d)),)+extra
        return (("長さ",abs(d)),("線幅",self.width))

    def resized(self,key,value):
        d=self.b-self.a
        if key=="線幅":
            return replace(self,width=value)
        if key=="幅":
            d=complex(math.copysign(value,d.real),d.imag)
        elif key=="奥行":
            d=complex(d.real,math.copysign(value,d.imag))
        else:
            d=d/abs(d)*value/(2 if key=="直径" else 1)
        return replace(self,b=self.a+d)


class Aids:
    def __init__(self,ui,main,top,opts,btn,check):
        self.ui=ui
        self.first=self.last=None
        self.count=0
        self.latest=None
        self.image=G.QImage()
        self.picture_width=60.
        self.picture_center=0j
        self.opacity=.38
        self.refs=[]
        self.axes=[]
        self.bound=None
        self.chain=check(opts,"連続")
        self.chain.setToolTip("クリックで壁をつなぎます。始点で閉じ、右クリックかEscで終了します。")
        self.chain.toggled.connect(self.stop)
        self.rounded=check(opts,"両端を丸く")
        self.rounded.setToolTip("開いた線の始点と終点を線幅の半分の半径で丸めます。")
        self.round_join=check(opts,"角を丸く")
        self.round_join.setToolTip("線が曲がるところの外角を丸めます。閉じた輪郭にも適用します。")
        self.panel=Q.QFrame()
        self.panel.setObjectName("paintAids")
        self.panel.setStyleSheet("QFrame#paintAids{background:#edf5f8;border:1px solid #d6e6ed;border-radius:7px;} QLabel{background:transparent;}")
        main.addWidget(self.panel)
        bar=Q.QHBoxLayout(self.panel)
        bar.setContentsMargins(8,3,8,3)
        bar.setSpacing(6)
        self.toggle=btn(top,"作図補助",self.toggle_panel)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(True)
        self.toggle.setAccessibleName("作図補助の表示切替")
        self.toggle.setIconSize(C.QSize(15,15))
        bar.addWidget(label("作図補助","subtitle"))
        bar.addSpacing(4)
        bar.addWidget(label("ミラー"))
        self.mirror=Q.QComboBox()
        self.mirror.setAccessibleName("ミラー")
        self.mirror.addItems(["なし","左右","上下","左右＋上下"])
        self.mirror.setToolTip("原点を通る軸に対称な形を同じレイヤーに描きます。")
        self.mirror.currentIndexChanged.connect(self.change_mirror)
        bar.addWidget(self.mirror)
        self.mirror.setMinimumWidth(110)
        self.eye=btn(bar,"スポイト",self.eyemode)
        self.eye.setCheckable(True)
        self.eye.setToolTip("既存レイヤーの壁から線幅と高さを読み取ります。")
        self.align=check(bar,"整列ガイド",True)
        self.align.toggled.connect(self.hide_guides)
        bar.addStretch()
        bar.addWidget(label("下敷き","subtitle"))
        self.open_image=btn(bar,"画像・PDF",self.picture)
        self.open_image.setToolTip("画像やPDFを半透明の下敷きとして表示します。印刷には含まれません。")
        self.paste_button=btn(bar,"貼り付け",self.paste_picture)
        self.paste_button.setToolTip("クリップボードの画像を下敷きにする（Ctrl+V）")
        self.adjust=btn(bar,"大きさ・位置",self.configure)
        self.calibrate=btn(bar,"2点で実寸",self.measure_mode)
        self.calibrate.setCheckable(True)
        self.clear=btn(bar,"下敷きを外す",self.clear_picture)
        self.clear_picture()
        self.update_toggle()

    def update_toggle(self):
        opened=self.toggle.isChecked()
        text="作図補助"
        if not opened and self.mirror.currentIndex():
            text+="  ·  "+self.mirror.currentText()+"ミラー"
        self.toggle.setText(text)
        self.toggle.setFixedWidth(self.toggle.fontMetrics().horizontalAdvance(text)+46)
        self.toggle.setIcon(icon("down" if opened else "right"))
        self.toggle.setToolTip("作図補助を折りたたむ" if opened else "ミラー・スポイト・整列ガイド・下敷きを表示")

    def measure_mode(self):
        self.mark=None
        if self.calibrate.isChecked():
            self.stop()
            self.eye.setChecked(False)
            self.ui.help.setText("下敷き上で長さが分かる2点をクリックしてください。Escで解除します。")
        else:
            self.ui.select(self.ui.tool)
        self.ui.canvas.update()

    def measure_point(self,p):
        half=self.extent()
        d=p-self.picture_center
        if abs(d.real)>half.real or abs(d.imag)>half.imag:
            self.ui.message("画像の内側をクリックしてください。")
            return
        if self.mark is None:
            self.mark=p
            self.ui.canvas.update()
            return
        distance=abs(p-self.mark)
        if distance*self.ui.canvas.scale<4:
            self.ui.message("2点をもう少し離してください。")
            return
        length,ok=Q.QInputDialog.getDouble(self.ui,"2点で実寸","実際の長さ（mm）",distance,.01,10000,2)
        if ok:
            width=self.picture_width*length/distance
            if not .01<=width<=10000:
                self.ui.message("換算した画像幅が範囲外です。2点を選び直してください。")
                self.mark=None
                return
            self.picture_width=width
            self.ui.canvas.fit()
        self.calibrate.click()
        if ok:
            self.ui.help.setText(f"下敷きの幅を {width:.2f} mm に調整しました。描いた図形の寸法は変わりません。")

    def toggle_panel(self):
        if self.calibrate.isChecked() and not self.toggle.isChecked():
            self.calibrate.click()
        self.panel.setVisible(self.toggle.isChecked())
        self.update_toggle()
        if self.eye.isChecked() and not self.toggle.isChecked():
            self.eye.setChecked(False)
            self.eyemode()

    def eyemode(self):
        self.stop()
        if self.eye.isChecked():
            self.ui.help.setText("線幅と高さを読み取る壁の中央をクリックしてください。接合部は避けます。")
        else:
            self.ui.select(self.ui.tool)

    def sample(self,p):
        ui=self.ui
        try:
            width,height=M.sample_wall(ui.local_layers(),p)
            if abs(height-ui.current().height)>.001 and ui.current().shape is not None:
                answer=Q.QMessageBox.question(ui,"スポイト",
                    f"線幅 {width:.2f} mm を使います。現在のレイヤー全体の高さも {height:g} mm に変更しますか？",
                    Q.QMessageBox.Yes|Q.QMessageBox.No,Q.QMessageBox.No)
                if answer!=Q.QMessageBox.Yes:
                    height=ui.current().height
            self.eye.setChecked(False)
            ui.select("直線")
            ui.widthbox.setValue(width)
            ui.heightbox.setValue(height)
            ui.help.setText(f"読み取り結果　線幅 {width:.2f} mm ・ 高さ {height:g} mm　　直線を描けます。")
        except Exception as exc:
            ui.message(str(exc))

    def change_mirror(self,index):
        self.stop()
        self.update_toggle()
        self.ui.canvas.update()

    def hide_guides(self,*args):
        self.axes=[]
        self.ui.canvas.update()

    def picture(self):
        path=Q.QFileDialog.getOpenFileName(self.ui,"下敷きにする画像・PDF","","画像・PDF (*.png *.jpg *.jpeg *.bmp *.webp *.pdf);;PDF (*.pdf);;画像 (*.png *.jpg *.jpeg *.bmp *.webp)")[0]
        if not path:
            return
        if path.lower().endswith(".pdf"):
            self.configure(pdf=path)
            return
        reader=G.QImageReader(path)
        reader.setAutoTransform(True)
        size=reader.size()
        if size.isValid() and max(size.width(),size.height())>3000:
            reader.setScaledSize(size.scaled(3000,3000,C.Qt.KeepAspectRatio))
        image=reader.read()
        if image.isNull():
            self.ui.message("画像を開けません。PNGやJPEGをお試しください。")
            return
        self.configure(image)

    def paste_picture(self):
        image=Q.QApplication.clipboard().image()
        if image.isNull():
            self.ui.message("画像がありません。Win＋Shift＋S で範囲を撮影し、Ctrl＋V で貼り付けてください。")
            return
        if max(image.width(),image.height())>3000:
            image=image.scaled(3000,3000,C.Qt.KeepAspectRatio,C.Qt.SmoothTransformation)
        image.setDevicePixelRatio(1.0)
        if self.configure(image) and not self.toggle.isChecked():
            self.toggle.click()

    def configure(self,image=None,pdf=""):
        if self.calibrate.isChecked():
            self.calibrate.click()
        from printcad_reference import Settings
        dlg=Settings(self,image,pdf)
        dlg.adjustSize()
        dlg.move(self.ui.mapToGlobal(C.QPoint(max(0,self.ui.width()-dlg.width()-12),70)))
        try:
            return dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()
        finally:
            dlg.deleteLater()

    def clear_picture(self):
        self.pdf_info=None
        self.image=G.QImage()
        self.calibrate.setChecked(False)
        self.calibrate.hide()
        self.mark=None
        self.adjust.hide()
        self.clear.hide()
        self.ui.canvas.update()

    def extent(self):
        return complex(self.picture_width,self.picture_width*self.image.height()/max(1,self.image.width()))/2

    def background(self,p):
        if self.image.isNull():
            return
        half=self.extent()
        center=self.picture_center
        p.save()
        p.scale(1,-1)
        p.setRenderHint(G.QPainter.SmoothPixmapTransform)
        p.setCompositionMode(G.QPainter.CompositionMode_Multiply)
        p.setOpacity(self.opacity)
        p.drawImage(C.QRectF(center.real-half.real,-center.imag-half.imag,half.real*2,half.imag*2),self.image)
        p.restore()

    def active(self):
        return self.ui.tool=="直線" and self.chain.isChecked()

    def stop(self,*args):
        self.first=self.last=None
        self.count=0
        self.axes=[]
        if hasattr(self.ui,"help") and self.ui.tool=="直線":
            self.ui.help.setText("クリックで壁をつなぐ  ·  始点で閉じる  ·  右クリックかEscで終了" if self.active()
                                 else "始点から終点へドラッグ。右ドラッグで溝を描きます。")
        self.ui.canvas.update()

    def adding(self,a,b):
        if self.active():
            if self.first is None:
                self.first=a
            self.last=b
            if abs(b-a)>1e-6:
                self.count+=1
            if self.count>=3 and abs(self.first-b)<1e-6:
                self.stop()
                self.ui.help.setText("輪郭を閉じました。次の始点をクリックできます。")

    def closing(self,p):
        return self.active() and self.count>=2 and abs(p-self.first)*self.ui.canvas.scale<12

    def stroke(self,a,b):
        u=self.ui
        stroke=Stroke(u.tool,a,b,u.current().shape,u.canvas.erase,self.mirror.currentIndex(),
                      u.widthbox.value(),u.side(),self.rounded.isChecked(),u.tool in ("四角","円") and u.hollow.isChecked(),
                      round_join=self.round_join.isChecked())
        prev=self.latest
        if (u.tool=="直線" and prev and prev.tool=="直線"
                and (not self.active() or self.count>0)
                and (prev.width,prev.side,prev.erase,prev.axes)==
                    (stroke.width,stroke.side,stroke.erase,stroke.axes)):
            path=prev.points()
            if abs(path[0]-path[-1])>1e-6:
                if abs(a-path[-1])<1e-6:
                    return replace(stroke,before=prev.before,prefix=path[:-1])
                if not self.active() and not stroke.side and abs(a-path[0])<1e-6:
                    return replace(stroke,before=prev.before,prefix=path[:0:-1])
                if not self.active() and not stroke.side:
                    if abs(b-path[-1])<1e-6:
                        return replace(stroke,a=b,b=a,before=prev.before,prefix=path[:-1])
                    if abs(b-path[0])<1e-6:
                        return replace(stroke,a=b,b=a,before=prev.before,prefix=path[:0:-1])
        return stroke

    def edits(self,layout,btn):
        self.dims=[]
        for i in range(3):
            b=btn(layout,"寸法",lambda index=i:self.edit(index))
            b.setToolTip("この寸法を変更します")
            b.setStyleSheet("QPushButton{color:#00695e;background:#e6f5f2;min-height:23px;}")
            b.hide()
            layout.setStretchFactor(b,1)
            self.dims.append(b)

    def set_latest(self,stroke):
        self.latest=stroke
        values=stroke.dimensions() if stroke else ()
        for i,b in enumerate(self.dims):
            b.setVisible(i<len(values))
            if i<len(values):
                key,value=values[i]
                b.setText(f"{key} {round(value,2):g} mm")
                b.setSizePolicy(Q.QSizePolicy.Expanding,Q.QSizePolicy.Fixed)
                b.setMaximumWidth(320)
                b.setMinimumWidth(min(102,b.fontMetrics().horizontalAdvance(b.text())+24))
                b.setToolTip(b.text()+" を変更")

    def edit(self,i):
        s=self.latest
        if s is None:
            return
        key,old=s.dimensions()[i]
        title="つながった線全体の幅" if s.prefix and key=="線幅" else "直前の図形を調整"
        value,ok=Q.QInputDialog.getDouble(self.ui,title,key+"（mm）",old,.01,10000,2)
        if not ok:
            return
        try:
            changed=s.resized(key,value)
            self.ui.paint_stroke(changed,editing=True)
            if key=="線幅":
                self.ui.widthbox.setValue(value)
            if self.last is not None:
                self.last=changed.b
            self.set_latest(changed)
        except Exception as exc:
            self.ui.message(str(exc))

    def references(self):
        import printcad_paint_assist as assist
        self.lines,self.circles,self.centers=[],[],[]
        self.note,self.reference="",None
        for shape,_ in self.ui.current().items():
            self.centers.append(complex(shape.BoundBox.Center.x,shape.BoundBox.Center.y))
        self.axes=[]
        self.refs=[]
        self.bound=None
        base=self.ui.local_face()
        for shape in [base]+[l.shape for l in self.ui.local_layers()]:
            if shape is None:
                continue
            assist.references(self,shape)
            if self.bound is None:
                self.bound=shape.BoundBox
            for face in shape.Faces:
                b=face.BoundBox
                self.refs.extend([complex(b.Center.x,b.Center.y),complex(b.XMin,b.YMin),complex(b.XMax,b.YMax)])
                for w in face.Wires:
                    c=w.BoundBox.Center
                    self.refs.append(complex(c.x,c.y))

    def aligned(self,raw,p):
        import printcad_paint_assist as assist
        self.note,self.reference="",None
        self.axes=[]
        cv=self.ui.canvas
        if not self.align.isChecked() or self.ui.tool in ("ペン","消しゴム","範囲","塗りつぶし"):
            return p
        fixed=cv.hit is not None or not self.ui.snap.isChecked()
        coords=[p.real,p.imag]
        refs=self.refs+[0j]+cv.vertices
        if cv.start is not None and self.ui.tool in ("直線","補助線"):
            refs=refs+[cv.start]
        elif self.last is not None:
            refs=refs+[self.last]
        for i in range(2):
            current=(raw.real,raw.imag)[i]
            target=min(((q.real,q.imag)[i] for q in refs),key=lambda x:abs(x-current))
            if not fixed and abs(target-current)*cv.scale<4.5:
                coords[i]=target
            if abs(coords[i]-target)<1e-6:
                self.axes.append((i,target))
        return assist.infer(self,raw,complex(*coords),fixed)

    def draw_guides(self,p,lo,hi,scale):
        cv=self.ui.canvas
        p.save()
        p.setBrush(C.Qt.NoBrush)
        p.setPen(G.QPen(G.QColor("#a053bf"),1.7/scale,C.Qt.DashDotLine))
        mode=self.mirror.currentIndex()
        if mode&1:
            p.drawLine(C.QLineF(0,lo.imag,0,hi.imag))
        if mode&2:
            p.drawLine(C.QLineF(lo.real,0,hi.real,0))
        p.setPen(G.QPen(G.QColor("#007eb9"),1.3/scale,C.Qt.DashLine))
        if getattr(self,"reference",None) and self.align.isChecked():
            a,b=self.reference
            p.drawLine(C.QLineF(a.real,a.imag,b.real,b.imag))
            p.drawEllipse(C.QPointF(cv.cursor.real,cv.cursor.imag),5/scale,5/scale)
        for i,x in self.axes:
            p.drawLine(C.QLineF(x,lo.imag,x,hi.imag) if i==0 else C.QLineF(lo.real,x,hi.real,x))
        if self.first is not None:
            p.setPen(G.QPen(G.QColor("#126155"),2/scale))
            p.drawEllipse(C.QPointF(self.first.real,self.first.imag),7/scale,7/scale)
            if cv.start is None and self.last is not None:
                p.setPen(G.QPen(G.QColor("#087768"),1.5/scale,C.Qt.DashLine))
                p.drawLine(C.QLineF(self.last.real,self.last.imag,cv.cursor.real,cv.cursor.imag))
        p.restore()

    def distances(self,p):
        b=self.bound
        if not self.align.isChecked() or b is None or not (b.XMin<=p.real<=b.XMax and b.YMin<=p.imag<=b.YMax):
            return ""
        x=(p.real-b.XMin,b.XMax-p.real)
        y=(p.imag-b.YMin,b.YMax-p.imag)
        def fmt(pair,labels):
            if abs(pair[0]-pair[1])<1e-6:
                return f"{labels}均等 {pair[0]:.2f}"
            return f"{labels[int(pair[1]<pair[0])]} {min(pair):.2f}"
        return "   境界枠まで  "+fmt(x,"左右")+"  "+fmt(y,"下上")+" mm"
