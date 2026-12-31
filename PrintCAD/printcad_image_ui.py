"""Image workspace: keep editing state in memory until the final command."""
import numpy as np
from PIL import Image,ImageOps
import Part
from printcad_design import C,G,Q,STYLE,Measure,label,actions
from printcad_core import V
from printcad_paint import Preview
import printcad_paint_model as M
import printcad_image as I

MODES=("輪郭を立体化","写真の浮き彫り","なぞって作る","実寸で作る")
HELP=("ロゴやシルエット向け。青緑の部分を立体にします。穴も残せます。",
      "写真の暗い部分ほど高くなります。明暗の差を凹凸にします（長辺最大64画素）。",
      "画像を半透明の下敷きにして、ペイントスケッチで輪郭を描きます。",
      "長さが分かる2点を画像上でクリックし、実際の長さを入力してください。")


def qimage(im):
    rgb=im.convert("RGB")
    return G.QImage(rgb.tobytes(),rgb.width,rgb.height,3*rgb.width,G.QImage.Format_RGB888).copy()


def foreground(image,auto,threshold,invert):
    im=image.copy()
    im.thumbnail((512,512))
    if auto:
        pixels=np.asarray(im.convert("RGB"),dtype=np.float32)
        h,w=pixels.shape[:2]
        n=max(1,min(w,h)//20)
        corners=np.concatenate([pixels[i:i+n,j:j+n].reshape(-1,3)
                              for i in (0,h-n) for j in (0,w-n)])
        bg=np.median(corners,axis=0)
        mask=np.max(abs(pixels-bg),axis=2)>threshold
    else:
        mask=np.asarray(im.convert("L"))<threshold
    return ~mask if invert else mask


def geometry(loops,width):
    points=[p for loop in loops for p in loop]
    if not points:
        raise ValueError("残す輪郭がありません。削除を戻すか、境界の設定を変えてください。")
    if len(points)>600:
        raise ValueError("輪郭が600辺を超えます。詳細設定で簡略化や最小面積を上げてください。")
    xx,yy=zip(*points)
    middle=complex((min(xx)+max(xx))/2,(min(yy)+max(yy))/2)
    scale=width/(max(xx)-min(xx))
    vectors=[[V((x-middle.real)*scale,(y-middle.imag)*scale,0) for x,y in loop] for loop in loops]
    wires=[Part.makePolygon(v+[v[0]]) for v in vectors]
    shape=Part.makeFace(wires,"Part::FaceMakerBullseye")
    if not shape.Faces or not shape.isValid():
        raise ValueError("輪郭が重なっています。簡略化を下げるか、小さい部分を削除してください。")
    return vectors,shape,middle,scale


class Picture(Q.QWidget):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.setMinimumSize(310,220)
        self.setCursor(C.Qt.CrossCursor)
        self.start=self.end=None

    def frame(self):
        w,h=self.host.image.size
        scale=min((self.width()-18)/w,(self.height()-18)/h)
        return C.QRectF((self.width()-w*scale)/2,(self.height()-h*scale)/2,w*scale,h*scale)

    def paintEvent(self,event):
        p=G.QPainter(self)
        p.fillRect(self.rect(),G.QColor("#e6eef4"))
        h=self.host
        if h.image is None:
            p.drawText(self.rect(),C.Qt.AlignCenter,"画像を選択 または Ctrl＋V")
            p.end()
            return
        r=self.frame()
        p.setRenderHint(G.QPainter.SmoothPixmapTransform)
        p.drawImage(r,h.source,C.QRectF(h.source.rect()))
        p.setRenderHint(G.QPainter.Antialiasing)
        if h.mode.currentIndex()==0 and h.polys:
            p.save()
            p.translate(r.topLeft())
            p.scale(r.width()/h.mw,-r.height()/h.mh)
            area=G.QPainterPath()
            area.setFillRule(C.Qt.OddEvenFill)
            for i,poly in enumerate(h.polys):
                if i not in h.removed:
                    area.addPolygon(poly)
            p.setPen(G.QPen(G.QColor("#11b4a0"),0))
            p.setBrush(G.QColor(0,184,160,114))
            p.drawPath(area)
            p.restore()
        p.setPen(G.QPen(G.QColor("#eb6120"),2))
        p.setBrush(G.QColor("#fff1cc"))
        if self.start is not None:
            p.setBrush(G.QColor(18,84,130,45))
            p.drawRect(C.QRectF(self.start,self.end).normalized())
        for pt in h.marks:
            p.drawEllipse(C.QPointF(r.left()+pt.real*r.width(),r.top()+pt.imag*r.height()),5,5)
        if len(h.marks)==2:
            a,b=h.marks
            p.drawLine(C.QLineF(r.left()+a.real*r.width(),r.top()+a.imag*r.height(),
                                r.left()+b.real*r.width(),r.top()+b.imag*r.height()))
        p.end()

    def mousePressEvent(self,event):
        h=self.host
        if h.image is None or event.button()!=C.Qt.LeftButton:
            return
        pos=C.QPointF(event.pos())
        r=self.frame()
        if not r.contains(pos):
            return
        x,y=(pos.x()-r.left())/r.width(),(pos.y()-r.top())/r.height()
        if h.crop.isChecked():
            self.start=self.end=pos
        elif h.measure.isChecked():
            h.mark(complex(x,y))
        elif h.erase.isChecked():
            h.remove_at(C.QPointF(x*h.mw,-y*h.mh))
        self.update()

    def mouseMoveEvent(self,event):
        if self.start is not None:
            self.end=C.QPointF(event.pos())
            self.update()

    def mouseReleaseEvent(self,event):
        if self.start is None:
            return
        r=self.frame()
        box=C.QRectF(self.start,C.QPointF(event.pos())).normalized().intersected(r)
        self.start=self.end=None
        self.update()
        if min(box.width(),box.height())<5:
            return
        h=self.host
        w,d=h.image.size
        bounds=(round((box.left()-r.left())*w/r.width()),round((box.top()-r.top())*d/r.height()),
                round((box.right()-r.left())*w/r.width()),round((box.bottom()-r.top())*d/r.height()))
        if min(bounds[2]-bounds[0],bounds[3]-bounds[1])>=2:
            h.set_image(h.image.crop(bounds),False)
            h.crop.setChecked(False)


def relief_preview(view,im,width,base,depth,invert):
    """Preview a decimated height map without constructing thousands of BRep faces."""
    im=I.load(im,32)
    nx,ny=im.size
    if min(nx,ny)<2:
        raise ValueError("細長すぎる画像です。範囲を切り出してください。")
    step=width/(nx-1)
    pts=[]
    tris=[]
    for y in range(ny):
        for x in range(nx):
            v=im.getpixel((x,ny-1-y))/255
            pts.append(V(x*step,y*step,base+depth*(v if invert else 1-v)))
            i=y*nx+x
            if x and y:
                tris.extend([(i-nx-1,i-nx,i),(i-nx-1,i,i-1)])
    ring=list(range(nx-1))+[y*nx+nx-1 for y in range(ny-1)]+list(range(nx*ny-1,nx*(ny-1),-1))+[y*nx for y in range(ny-1,0,-1)]
    k=len(pts)
    for j,i in enumerate(ring):
        pts.append(V(pts[i].x,pts[i].y,0))
        prev=k+(j-1)%len(ring)
        tris.extend([(ring[j-1],prev,k+j),(ring[j-1],k+j,i)])
    tris.extend([(k,k+j+1,k+j) for j in range(1,len(ring)-1)])
    view.set_shape(None)
    view.pts=pts
    view.tris=tris
    # Preview treats None as the orange overlay for material in jig mode.
    view.faces=[im]*len(tris)
    view.update()


class Studio(Q.QDialog):
    def __init__(self,parent,selection,mode):
        super().__init__(parent)
        self.setWindowTitle("PrintCAD　／　画像から作る")
        self.setStyleSheet(STYLE+"""
            QPushButton:checked {background:#12695f;color:white;}
            QLabel#section {font-size:15px;font-weight:bold;color:#154d57;}
            QSlider::groove:horizontal {height:5px;background:#bfd6db;border-radius:2px;}
            QSlider::handle:horizontal {width:16px;margin:-6px 0;background:#0c786f;border-radius:7px;}
        """)
        self.resize(968,650)
        self.selection=selection
        self.can_cut=(len(selection)==1 and len(selection[0].SubObjects)==1 and
                      isinstance(getattr(selection[0].SubObjects[0],"Surface",None),Part.Plane))
        self.image=self.original=None
        self.polys=[]
        self.removed=set()
        self.undo=[]
        self.marks=[]
        self.mw=self.mh=1
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.finished.connect(lambda *_:self.timer.stop())
        root=Q.QVBoxLayout(self)
        root.setContentsMargins(16,14,16,14)
        bar=Q.QHBoxLayout()
        root.addLayout(bar)
        bar.addWidget(label("画像から作る","heading"))
        self.mode=Q.QComboBox()
        self.mode.addItems(MODES)
        self.mode.setCurrentIndex(mode)
        bar.addWidget(self.mode)
        bar.addStretch()
        def button(row,text,fn=None,check=False):
            b=Q.QPushButton(text)
            b.setAutoDefault(False)
            b.setCheckable(check)
            if fn:
                b.clicked.connect(lambda *_:fn())
            row.addWidget(b)
            return b
        button(bar,"見本を試す",self.example)
        button(bar,"画像を選択",self.open_image)
        button(bar,"貼り付け  Ctrl＋V",self.paste)
        self.pdf=button(bar,"PDF を下敷きに",self.open_pdf)
        self.pdf_path=None
        self.help=label("","status")
        root.addWidget(self.help)
        views=Q.QHBoxLayout()
        root.addLayout(views,1)
        left=Q.QVBoxLayout()
        right=Q.QVBoxLayout()
        views.addLayout(left,1)
        views.addLayout(right,1)
        left.addWidget(label("01　元画像・範囲の編集","section"))
        self.picture=Picture(self)
        left.addWidget(self.picture,1)
        tools=Q.QHBoxLayout()
        left.addLayout(tools)
        self.crop=button(tools,"切り出す",check=True)
        self.measure=button(tools,"2点で実寸",check=True)
        self.erase=button(tools,"輪郭を削除",check=True)
        self.back=button(tools,"削除を戻す",self.restore)
        button(tools,"元画像に戻す",self.reset)
        for b in (self.crop,self.erase,self.measure):
            b.toggled.connect(lambda on,tool=b:self.choose(tool,on))
        self.title=label("","section")
        right.addWidget(self.title)
        self.preview=Preview()
        self.preview.setMinimumSize(310,220)
        right.addWidget(self.preview,1)
        self.manual=label("","subtitle")
        self.manual.setAlignment(C.Qt.AlignCenter)
        self.manual.setWordWrap(True)
        self.manual.setMinimumSize(310,220)
        self.manual.setStyleSheet("background:#e1f1ef;padding:20px;")
        right.addWidget(self.manual,1)
        self.result=label("","subtitle")
        self.result.setMinimumHeight(32)
        right.addWidget(self.result)
        self.form=Q.QGridLayout()
        root.addLayout(self.form)
        self.labels={}
        def spin(row,col,text,start,lo,hi,unit=" mm"):
            box=Measure()
            box.setDecimals(3 if unit==" mm" else 0)
            box.setRange(lo,hi)
            box.setSingleStep(.1 if start<10 else 1)
            box.setValue(start)
            box.setKeyboardTracking(False)
            box.setSuffix(unit)
            title=label(text)
            self.labels[box]=title
            self.form.addWidget(title,row,col)
            self.form.addWidget(box,row,col+1)
            return box
        self.width_mm=spin(0,0,"完成幅",70,.01,10000)
        self.height_mm=spin(0,2,"厚さ",2,.1,100)
        self.base=spin(0,4,"土台",1,.1,100)
        self.output=Q.QComboBox()
        self.output.addItems(["新しい立体を作る","選択面に追加","選択面を切り抜く"])
        for i in (1,2):
            self.output.model().item(i).setEnabled(self.can_cut)
        self.output.setToolTip("追加・切り抜きは先に立体の平面を1つ選んでください。")
        self.form.addWidget(self.output,0,4,1,2)
        self.dx=spin(1,0,"面の中心から X",0,-10000,10000)
        self.dy=spin(1,2,"面の中心から Y",0,-10000,10000)
        self.auto=Q.QCheckBox("背景を自動除去")
        self.auto.setToolTip("四隅の色に近い部分を除きます。背景が単色の写真に向いています。")
        self.invert=Q.QCheckBox("白と黒を反転")
        self.details=Q.QCheckBox("詳細設定")
        self.form.addWidget(self.auto,2,0,1,2)
        self.form.addWidget(self.invert,2,2,1,2)
        self.form.addWidget(self.details,2,4,1,2)
        self.slider=Q.QSlider(C.Qt.Horizontal)
        self.slider.setRange(1,255)
        self.slider.setValue(128)
        self.threshold=label("")
        self.form.addWidget(self.threshold,3,0)
        self.form.addWidget(self.slider,3,1,1,5)
        self.tol=spin(4,0,"輪郭の簡略化",1,0,10," px")
        self.minimum=spin(4,2,"残す最小面積",10,1,10000," px²")
        self.relief_slider=Q.QSlider(C.Qt.Horizontal)
        self.relief_slider.setRange(1,1000)
        self.relief_slider.setValue(20)
        self.form.addWidget(self.relief_slider,3,1,1,5)
        line=Q.QHBoxLayout()
        root.addLayout(line)
        self.info=label("","status")
        self.info.setWordWrap(True)
        line.addWidget(self.info,1)
        self.edit=button(line,"ペイントスケッチで修正",self.to_paint)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(buttons,"立体化")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        line.addWidget(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.paint=False
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.details.toggled.connect(self.controls)
        self.output.currentIndexChanged.connect(self.changed)
        self.auto.toggled.connect(self.background)
        self.invert.toggled.connect(self.retrace)
        for spinbox in self.labels:
            spinbox.valueChanged.connect(self.retrace if spinbox in (self.tol,self.minimum) else self.changed)
        self.slider.valueChanged.connect(self.retrace)
        self.relief_slider.valueChanged.connect(lambda n:self.height_mm.setValue(n/10))
        self.mode_changed()

    def choose(self,tool,on):
        if on:
            for b in (self.crop,self.erase,self.measure):
                if b!=tool:
                    b.setChecked(False)
            self.help.setText({self.crop:"残したい部分をドラッグで囲みます。",
                self.erase:"消したい輪郭の内側をクリックします。内側にある輪郭もまとめて消えます。",
                self.measure:"画像の中で、長さが分かる2点をクリックしてください。"}[tool])
        elif not any(b.isChecked() for b in (self.crop,self.measure,self.erase)):
            self.help.setText(HELP[self.mode.currentIndex()])

    def mode_changed(self,*_):
        self.crop.setChecked(False)
        self.erase.setChecked(False)
        self.measure.setChecked(self.mode.currentIndex()==3 and len(self.marks)!=2)
        self.help.setText(HELP[self.mode.currentIndex()])
        self.retrace()

    def controls(self,*_):
        mode=self.mode.currentIndex()
        trace=mode==0
        photo=mode==1
        for box,show in ((self.height_mm,mode<2),(self.base,photo),
                         (self.tol,trace and self.details.isChecked()),(self.minimum,trace and self.details.isChecked()),
                         (self.dx,trace and self.output.currentIndex()!=0),(self.dy,trace and self.output.currentIndex()!=0)):
            self.labels[box].setVisible(show)
            box.setVisible(show)
        for b in (self.erase,self.back,self.auto,self.slider,self.details,self.edit,self.output):
            b.setVisible(trace)
        self.preview.setVisible(mode<2)
        self.invert.setVisible(mode<2)
        self.threshold.setVisible(mode<2)
        self.relief_slider.setVisible(photo)
        self.manual.setVisible(mode>=2)
        self.title.setText("02　立体プレビュー　／　ドラッグで回転" if mode<2 else "02　ペイントスケッチへ")
        self.manual.setText("画像を下敷きにして描きます。\n\n"+("2点間の長さを指定 → " if mode==3 else "")+
            "輪郭をなぞる → 始点で閉じる → 立体化\n\n下敷きは印刷されません。")
        self.labels[self.width_mm].setText("完成幅" if mode<2 else "下敷きの幅")
        self.labels[self.height_mm].setText("凹凸の差" if photo else "深さ" if self.output.currentIndex()==2 else "厚さ")
        self.ok.setText("作図へ" if mode>=2 else "切り抜く" if trace and self.output.currentIndex()==2 else "立体化")
        self.threshold.setText("凹凸の差" if photo else ("背景色との差 " if self.auto.isChecked() else "黒の範囲 ")+str(self.slider.value()))
        self.back.setEnabled(bool(self.undo))
        if photo:
            self.relief_slider.blockSignals(True)
            self.relief_slider.setValue(round(self.height_mm.value()*10))
            self.relief_slider.blockSignals(False)


    def example(self):
        from PIL import ImageDraw
        im=Image.new("RGB",(480,300),"white")
        draw=ImageDraw.Draw(im)
        draw.rounded_rectangle((40,60,439,239),radius=45,fill="#183854")
        draw.ellipse((65,125,114,174),fill="white")
        draw.polygon([(158,197),(237,101),(284,156),(321,122),(389,197)],fill="white")
        draw.ellipse((273,87,305,119),fill="white")
        self.auto.setChecked(False)
        self.invert.setChecked(False)
        self.slider.setValue(128)
        self.tol.setValue(1)
        self.minimum.setValue(10)
        self.set_image(im)
        if self.mode.currentIndex()==0:
            self.help.setText("見本の名札です。「輪郭を削除」を押して山の中をクリックすると、その穴が埋まります。")

    def open_image(self):
        path=Q.QFileDialog.getOpenFileName(self,"画像を選択","","画像 (*.png *.jpg *.jpeg *.bmp *.webp)")[0]
        if path:
            self.read(path)

    def read(self,path):
        try:
            with Image.open(path) as source:
                if source.width*source.height>40000000:
                    raise ValueError("4000万画素以下に縮小してください。")
                im=ImageOps.exif_transpose(source).convert("RGBA")
            self.set_image(im)
        except Exception as err:
            Q.QMessageBox.warning(self,"画像を開けません",str(err))

    def open_pdf(self):
        path=Q.QFileDialog.getOpenFileName(self,"下敷きに使うPDFを選択","","PDF (*.pdf)")[0]
        if path:
            self.pdf_path=path
            super().accept()

    def paste(self):
        im=Q.QApplication.clipboard().image()
        if im.isNull() or im.width()*im.height()>40000000:
            self.info.setText("画像をコピーしてください。Windows では Win＋Shift＋S で範囲を撮影できます。")
            return
        data=C.QByteArray()
        buffer=C.QBuffer(data)
        buffer.open(C.QIODevice.WriteOnly)
        im.save(buffer,"PNG")
        buffer.close()
        import io
        self.read(io.BytesIO(bytes(data)))

    def keyPressEvent(self,e):
        if e.matches(G.QKeySequence.Paste):
            self.paste()
            return
        super().keyPressEvent(e)

    def set_image(self,im,new=True):
        if min(im.size)<2:
            raise ValueError("縦横2画素以上の画像を選んでください。")
        if new:
            im.thumbnail((3000,3000))
            bg=Image.new("RGBA",im.size,"white")
            bg.alpha_composite(im.convert("RGBA"))
            im=bg.convert("RGB")
            self.original=im
        self.image=im
        self.source=qimage(im)
        self.marks=[]
        self.crop.setChecked(False)
        self.erase.setChecked(False)
        self.measure.setChecked(self.mode.currentIndex()==3)
        self.retrace()

    def reset(self):
        if self.original:
            self.set_image(self.original,False)

    def mark(self,pt):
        if len(self.marks)!=1:
            self.marks=[pt]
            self.changed()
            return
        d=pt-self.marks[0]
        pixels=abs(complex(d.real*self.image.width,d.imag*self.image.height))
        if pixels<1:
            self.info.setText("2点をもう少し離してください。")
            return
        length,ok=Q.QInputDialog.getDouble(self,"2点で実寸","実際の長さ（mm）",50,.01,10000,3)
        if not ok:
            self.marks=[]
            return
        self.marks.append(pt)
        self.mm_per_pixel=length/pixels
        self.measure.setChecked(False)
        self.changed()

    def remove_at(self,pt):
        hits=[i for i,poly in enumerate(self.polys) if i not in self.removed and poly.containsPoint(pt,C.Qt.OddEvenFill)]
        if not hits:
            return
        area=lambda i:self.polys[i].boundingRect().width()*self.polys[i].boundingRect().height()
        idx=min(hits,key=area)
        outer=self.polys[idx]
        self.undo.append(self.removed.copy())
        self.removed.add(idx)
        self.removed.update(i for i,p in enumerate(self.polys) if outer.containsPoint(p[0],C.Qt.OddEvenFill))
        self.changed()

    def restore(self):
        if self.undo:
            self.removed=self.undo.pop()
            self.changed()

    def background(self,on):
        self.slider.setValue(35 if on else 128)
        self.retrace()

    def retrace(self,*_):
        self.loops=None
        self.polys=[]
        self.undo=[]
        self.removed=set()
        self.changed()

    def changed(self,*_):
        if self.sender() is self.width_mm:
            self.marks=[]
        self.controls()
        self.ok.setEnabled(False)
        self.edit.setEnabled(False)
        self.picture.update()
        self.timer.start(140 if self.image else 0)

    def calibrated_width(self,span):
        if len(self.marks)==2:
            width=span*self.mm_per_pixel
            if not .01<=width<=10000:
                raise ValueError("換算後の幅が範囲外です。2点を選び直してください。")
            self.width_mm.blockSignals(True)
            self.width_mm.setValue(width)
            self.width_mm.blockSignals(False)
        return self.width_mm.value()

    def render(self):
        self.timer.stop()
        self.ok.setEnabled(False)
        self.edit.setEnabled(False)
        self.preview.set_shape(None)
        self.info.setStyleSheet("color:#09685f")
        self.result.setText("")
        if not self.image:
            self.info.setText("上の「画像を選択」か「貼り付け」から始めます。")
            return
        mode=self.mode.currentIndex()
        height=self.height_mm.value()
        self.center=0j
        self.project=None
        try:
            if mode==0:
                if self.loops is None:
                    mask=foreground(self.image,self.auto.isChecked(),self.slider.value(),self.invert.isChecked())
                    self.mh,self.mw=mask.shape
                    self.loops=I.trace_pixels(mask,self.tol.value(),self.minimum.value())
                    self.polys=[G.QPolygonF([C.QPointF(x,y) for x,y in loop]) for loop in self.loops]
                loops=[loop for i,loop in enumerate(self.loops) if i not in self.removed]
                xs=[x for loop in loops for x,y in loop]
                if not xs:
                    raise ValueError("輪郭がありません。削除を戻すか、黒の範囲を変えてください。")
                width=self.calibrated_width((max(xs)-min(xs))*self.image.width/self.mw)
                self.vectors,flat,mid,scale=geometry(loops,width)
                self.full_width=self.mw*scale
                self.center=(complex(self.mw/2,-self.mh/2)-mid)*scale
                operation=self.output.currentIndex()
                self.project=M.Project(self.selection if operation else [])
                if operation:
                    flat.translate(V(self.dx.value(),self.dy.value(),0))
                    self.center+=complex(self.dx.value(),self.dy.value())
                self.project.layers[0]=M.Layer("画像の輪郭",height=height,cut=operation==2,shape=flat)
                self.edit.setEnabled(True)
                self.solid=M.build(self.project.base,self.project.layers)
                if not self.solid or not self.solid.Solids:
                    raise ValueError("立体が残りません。寸法を確認してください。")
                self.preview.set_shape(self.solid)
                self.result.setText(f"輪郭 {len(loops)} 本　／　幅 {width:g} × 奥行 {flat.BoundBox.YLength:.2f} mm")
                self.info.setText("元画像の青緑の範囲を加工します。" if self.can_cut else "追加や切り抜きは、先に立体の平面を1つ選んでから開きます。")
            elif mode==1:
                w=self.calibrated_width(self.image.width)
                relief_preview(self.preview,self.image,w,self.base.value(),height,self.invert.isChecked())
                self.info.setText("右は軽量表示です。確定すると最大64画素で立体化します。")
                self.result.setText(f"幅 {w:g} mm　／　最大高さの設定 {self.base.value()+height:g} mm")
            else:
                self.full_width=self.calibrated_width(self.image.width)
                self.result.setText(f"下敷きの幅 {self.full_width:g} mm")
                if mode==3 and len(self.marks)!=2:
                    raise ValueError("「2点で実寸」で画像の中の長さを指定してください。")
                self.info.setText("次の画面で、下敷きに沿って輪郭を描きます。")
            self.ok.setEnabled(True)
        except Exception as err:
            self.info.setStyleSheet("color:#ad4117")
            self.info.setText(str(err) if isinstance(err,ValueError) else "形状を計算できません。輪郭を簡略化するか、取り込む範囲を小さくしてください。")
        finally:
            self.picture.update()

    def to_paint(self):
        if self.edit.isEnabled():
            self.paint=True
            super().accept()

    def accept(self):
        if self.timer.isActive():
            self.render()
        if self.ok.isEnabled():
            super().accept()


def run(parent,doc,selection,mode):
    from printcad_paint import dialog
    ui=Studio(parent,selection,mode)
    try:
        if not (ui.exec() if hasattr(ui,"exec") else ui.exec_()):
            raise InterruptedError()
        if ui.pdf_path:
            return dialog(parent,doc,selection if ui.can_cut else [],photo=True,pdf=ui.pdf_path)
        mode=ui.mode.currentIndex()
        if ui.paint or mode>=2:
            project=ui.project or M.Project(selection if ui.can_cut else [])
            seed=(project,ui.source,ui.full_width,ui.center)
            return dialog(parent,doc,[],seed=seed)
        if mode==1:
            return I.relief(doc,ui.image,ui.width_mm.value(),ui.base.value(),ui.height_mm.value(),ui.invert.isChecked())
        if ui.output.currentIndex():
            return ui.project.save(doc,ui.solid)
        return I.extrude(doc,ui.vectors,ui.height_mm.value())
    finally:
        ui.timer.stop()
        ui.deleteLater()
