"""Drawer planner. Preview and editing are local until the user accepts."""
from dataclasses import replace
from FreeCAD import Vector as V
from printcad_design import Q,C,G
import printcad_design as D
import printcad_drawer as M
from printcad_core import bed_size
from printcad_jig import JigPreview
import printcad_tools as T


class Orbit(JigPreview):
    """Lightweight boxes for an interactive assembly view without CAD booleans."""
    def part_color(self,face,light):
        return G.QColor(face).darker(int(156-64*light))

    def display(self,plan):
        self.set_shape(None)
        self.pts=[]
        if not plan:
            return
        def box(x,y,z,w,d,h,color):
            start=len(self.pts)
            self.pts.extend(V(x+w*i,y+d*j,z+h*k) for k in (0,1) for i,j in ((0,0),(1,0),(1,1),(0,1)))
            for a,b,c,e in ((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):
                self.tris.extend(((a+start,b+start,c+start),(a+start,c+start,e+start)))
                self.faces.extend([color,color])
        box(0,0,-2,plan.w,plan.d,2,"#c7d3df")
        for p in plan.parts:
            x,y,w,d,h,color=p.x,p.y,p.w,p.d,p.h,p.color
            if p.kind=="台座":
                n,m,l,r,f,b=p.params
                box(x,y,0,w,d,h,color)
                for i in range(n):
                    for j in range(m):
                        box(x+l+42*i+2,y+f+42*j+2,h,38,38,.05,"#a8c5d7")
            elif p.kind=="スペーサー":
                box(x,y,0,w,d,h,color)
            else:
                z=1.2 if p.kind=="ケース" else 0
                floor=7 if z else 2
                cols,rows=p.params[-2:] if z else (1,1)
                box(x,y,z,w,d,floor,color)
                for i in range(cols+1):
                    box(x+i*(w-2)/cols,y,z+floor,2,d,h-floor,color)
                for j in range(rows+1):
                    box(x,y+j*(d-2)/rows,z+floor,w,2,h-floor,color)
        self.update()


class Board(Q.QWidget):
    def __init__(self,ui):
        super().__init__()
        self.ui=ui
        self.start=self.end=None
        self.setCursor(C.Qt.CrossCursor)
        self.setMinimumSize(315,320)

    def scale(self):
        p=self.ui.plan
        return min((self.width()-26)/p.w,(self.height()-56)/p.d)

    def frame_rect(self,x,y,w,d):
        p=self.ui.plan
        s=self.scale()
        return C.QRectF((self.width()-s*p.w)/2+x*s,(self.height()+s*p.d)/2-(y+d)*s,w*s,d*s)

    def cell(self,pos):
        p=self.ui.plan
        r=self.frame_rect(p.x,p.y,42*p.n,42*p.m)
        return int((pos.x()-r.left())//(42*self.scale())),int((r.bottom()-pos.y())//(42*self.scale()))

    def mousePressEvent(self,event):
        if self.ui.plan and event.button()==C.Qt.LeftButton:
            x,y=self.cell(event.pos())
            if 0<=x<self.ui.plan.n and 0<=y<self.ui.plan.m:
                self.start=self.end=(x,y)
                self.moving=next((i for i,q in enumerate(self.ui.items) if q.x<=x<q.x+q.w and q.y<=y<q.y+q.d),-1)
                self.update()

    def mouseMoveEvent(self,event):
        if self.start and self.ui.plan:
            self.end=self.cell(event.pos())
            self.update()

    def proposed(self):
        x,y=self.start
        a,b=self.end
        if self.moving>=0:
            q=self.ui.items[self.moving]
            return replace(q,x=q.x+a-x,y=q.y+b-y)
        i=len(self.ui.items)
        return M.Bin(min(x,a),min(y,b),abs(a-x)+1,abs(b-y)+1,f"ケース {i+1}",i%6,self.ui.plan.units)

    def mouseReleaseEvent(self,event):
        if self.start and self.ui.plan:
            self.end=self.cell(event.pos())
            q=self.proposed()
            self.start=None
            self.ui.place(q,self.moving)
            self.update()

    def paintEvent(self,event):
        painter=G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.fillRect(Q.QWidget.rect(self), G.QColor("#edf3f8"))
        p=self.ui.plan
        if p:
            def draw(rect,fill,stroke,width=1):
                painter.setPen(G.QPen(G.QColor(stroke),width))
                painter.setBrush(G.QColor(fill))
                painter.drawRoundedRect(rect,3,3)
            def caption(rect,text,color):
                painter.setPen(G.QColor(color))
                painter.drawText(rect,C.Qt.AlignCenter,text)
            draw(self.frame_rect(0,0,p.w,p.d),"#fdfefe","#688199",2)
            caption(C.QRectF(0,2,self.width(),24),f"奥　　幅 {p.w:g} mm","#425e74")
            caption(C.QRectF(0,self.height()-26,self.width(),24),f"手前　　奥行 {p.d:g} mm","#425e74")
            for part in p.parts[:p.base_count]:
                frame=self.frame_rect(part.x,part.y,part.w,part.d)
                if part.kind=="台座":
                    draw(frame,"#c4d9e8","#93b0c2")
                else:
                    draw(frame,"#f4d292" if part.kind=="トレー" else "#eadac3","#bb9553")
            for x in range(p.n):
                for y in range(p.m):
                    draw(self.frame_rect(p.x+42*x,p.y+42*y,42,42).adjusted(2,2,-2,-2),"#f9fdff","#aec6d5")
            for i,q in enumerate(self.ui.items):
                r=self.frame_rect(p.x+42*q.x,p.y+42*q.y,42*q.w,42*q.d).adjusted(2,2,-2,-2)
                draw(r,M.COLORS[q.color],"#112e42" if i==self.ui.index else "#ffffff",3 if i==self.ui.index else 1)
                painter.setPen(G.QPen(G.QColor("#80ffffff"),1))
                for j in range(1,q.cols):
                    a=r.left()+r.width()*j/q.cols
                    painter.drawLine(C.QPointF(a,r.top()),C.QPointF(a,r.bottom()))
                for j in range(1,q.rows):
                    a=r.top()+r.height()*j/q.rows
                    painter.drawLine(C.QPointF(r.left(),a),C.QPointF(r.right(),a))
                text=painter.fontMetrics().elidedText(q.name,C.Qt.ElideRight,max(1,int(r.width()-5)))
                caption(r,text,"white")
            painter.setBrush(C.Qt.NoBrush)
            painter.setPen(G.QPen(G.QColor("#294e6d"),1.5,C.Qt.DashLine))
            for part in p.parts[:p.plates]:
                painter.drawRect(self.frame_rect(part.x,part.y,part.w,part.d))
            if self.start:
                q=self.proposed()
                r=self.frame_rect(p.x+42*q.x,p.y+42*q.y,42*q.w,42*q.d)
                draw(r,"#ad165970","#0a4556",2)
                caption(r,f"{q.w}×{q.d}","white")
        painter.end()


class Drawer(Q.QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle("PrintCAD   /   引き出し配置")
        self.setStyleSheet(D.STYLE+"""
            QTabWidget::pane {border:1px solid #c8d6df;}
            QTabBar::tab {padding:7px 16px;background:#e5ecf2;color:#3b556d;}
            QTabBar::tab:selected {background:#087469;color:white;}
            QPlainTextEdit {background:white;border:1px solid #c8d6df;border-radius:6px;padding:5px;font-size:13px;}
        """)
        self.resize(1090,690)
        self.items=[]
        self.index=-1
        self.loading=True
        self.bed=bed_size()
        self.plan=None
        self.fields={}
        root=Q.QVBoxLayout(self)
        row=Q.QHBoxLayout()
        root.addLayout(row,1)
        def column(width):
            frame=Q.QWidget()
            frame.setFixedWidth(width)
            row.addWidget(frame)
            return Q.QVBoxLayout(frame)
        left=column(258)
        center=Q.QVBoxLayout()
        row.addLayout(center,1)
        right=column(268)
        def line(parent,key,label,items=None,value=0,lo=1,hi=2000,unit=" mm"):
            bar=Q.QHBoxLayout()
            bar.addWidget(D.label(label))
            parent.addLayout(bar)
            if items:
                field=Q.QComboBox()
                field.addItems(items)
                field.setCurrentIndex(value)
                signal=field.currentIndexChanged
            else:
                field=D.Measure() if unit else Q.QSpinBox()
                field.setRange(lo,hi)
                field.setSuffix(unit)
                field.setValue(value)
                field.setKeyboardTracking(False)
                signal=field.valueChanged
            self.fields[key]=field
            bar.addWidget(field,1)
            signal.connect(self.edit if key in ("cols","rows","units","color") else self.refresh)
            return field
        left.addWidget(D.label("01　引き出しの内寸","heading"))
        for k,title,v in zip("wdh",("幅","奥行","高さ"),(350,450,80)):
            line(left,k,title,value=v,hi=2000)
        line(left,"gap","片側すき間",value=.5,lo=0,hi=10).setSingleStep(.1)
        left.addSpacing(10)
        left.addWidget(D.label("02　余白の使い方","heading"))
        line(left,"mode","処理",M.MODES)
        line(left,"ax","左右",["左寄せ","中央","右寄せ"],1)
        line(left,"ay","前後",["手前寄せ","中央","奥寄せ"],1)
        self.stats=D.label("","status")
        self.stats.setWordWrap(True)
        left.addWidget(self.stats)
        left.addStretch()
        left.addWidget(D.label("印刷ベッド　%g × %g mm"%self.bed,"subtitle"))
        hint=D.label("実物互換は未検証です。まず1マスで試してください。青い破線が台座の分割位置です。ケースは分割線をまたいで配置できます。","caption")
        hint.setWordWrap(True)
        left.addWidget(hint)
        self.tabs=Q.QTabWidget()
        self.board=Board(self)
        self.orbit=Orbit()
        self.tabs.addTab(self.board,"配置を編集")
        self.tabs.addTab(self.orbit,"3D プレビュー")
        center.addWidget(self.tabs,1)
        self.tip=D.label("","subtitle")
        self.tip.setWordWrap(True)
        center.addWidget(self.tip)
        self.tabs.currentChanged.connect(self.view)
        right.addWidget(D.label("03　ケースの編集","heading"))
        self.pick=Q.QComboBox()
        self.pick.currentIndexChanged.connect(self.select)
        right.addWidget(self.pick)
        self.name=Q.QLineEdit()
        self.name.setMaxLength(40)
        self.name.setPlaceholderText("収納物の名前")
        self.name.textEdited.connect(self.edit)
        right.addWidget(self.name)
        colors=line(right,"color","色",["青緑","青","紫","オレンジ","赤","緑"])
        for i,color in enumerate(M.COLORS):
            icon=G.QPixmap(16,16)
            icon.fill(G.QColor(color))
            colors.setItemIcon(i,G.QIcon(icon))
        for key,title in (("units","高さ（段）"),("cols","横の区画数"),("rows","奥の区画数")):
            line(right,key,title,lo=2 if key=="units" else 1,hi=300 if key=="units" else 32,unit="")
        self.fit=D.button("高さを自動設定")
        self.fit.clicked.connect(self.auto)
        self.remove=D.button("選択したケースを削除")
        self.remove.clicked.connect(self.delete)
        right.addWidget(self.fit)
        right.addWidget(self.remove)
        self.total=D.label("","heading")
        right.addWidget(self.total)
        self.listing=Q.QPlainTextEdit()
        self.listing.setReadOnly(True)
        right.addWidget(self.listing,1)
        self.message=D.label("","warning")
        self.message.setWordWrap(True)
        root.addWidget(self.message)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"一括作成")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self.loading=False
        self.select(-1)

    def layout_plan(self):
        f=self.fields
        return M.Plan(*(f[k].value() for k in "wdh"),self.bed,
            *(f[k].currentIndex() for k in ("mode","ax","ay")),f["gap"].value())

    def view(self,*args):
        if self.tabs.currentIndex():
            self.orbit.display(self.plan)
            self.tip.setText("ドラッグで回転。配置確認用に角丸と台座のくぼみを簡略表示しています。")
        else:
            self.tip.setText("空きマスをドラッグして作成。ケースをクリックで選択、ドラッグで移動。")
            self.board.update()

    def refresh(self,*args):
        if self.loading:
            return
        self.plan=None
        self.ok.setEnabled(False)
        self.listing.clear()
        self.total.setText("印刷部品")
        self.stats.clear()
        self.board.start=None
        try:
            p=self.layout_plan()
            l,r,f,b=p.margins
            self.stats.setText(f"{p.n} × {p.m} マス　計 {p.n*p.m} マス\n左 {l:g} / 右 {r:g} mm\n手前 {f:g} / 奥 {b:g} mm\n"+
                (f"推奨 {p.units} 段（上に1 mm以上）" if p.units>=2 else "高さ不足のため台座のみ"))
            for i,item in enumerate(self.items):
                try:
                    p.add(item)
                except ValueError as exc:
                    raise ValueError(f"{i+1}　{item.name}　{exc}") from exc
            self.plan=p
            self.total.setText(f"印刷部品　{len(p.parts)} 点")
            self.listing.setPlainText(p.summary())
            self.message.setText("　".join(dict.fromkeys(p.notes)))
            self.ok.setEnabled(True)
        except ValueError as exc:
            self.message.setText(str(exc))
        self.view()

    def select(self,index):
        if self.loading:
            return
        self.loading=True
        self.index=index
        self.pick.clear()
        self.pick.addItems([f"{i+1}　{q.name}" for i,q in enumerate(self.items)])
        self.pick.setCurrentIndex(index)
        for field in [self.pick,self.name,self.fit,self.remove]+[self.fields[k] for k in ("units","cols","rows","color")]:
            field.setEnabled(index>=0)
        self.name.setText(self.items[index].name if index>=0 else "")
        if index>=0:
            q=self.items[index]
            for k in ("units","cols","rows"):
                self.fields[k].setValue(getattr(q,k))
            self.fields["color"].setCurrentIndex(q.color)
        self.loading=False
        self.refresh()

    def edit(self,*args):
        if self.loading or self.index<0:
            return
        q=self.items[self.index]
        q.name=self.name.text().strip() or "ケース"
        self.pick.setItemText(self.index,f"{self.index+1}　{q.name}")
        q.color=self.fields["color"].currentIndex()
        for k in ("cols","rows","units"):
            setattr(q,k,self.fields[k].value())
        self.refresh()

    def auto(self):
        try:
            self.fields["units"].setValue(max(2,self.layout_plan().units))
        except ValueError as exc:
            self.message.setText(str(exc))

    def place(self,q,index):
        try:
            p=self.layout_plan()
            if p.units<2:
                raise ValueError("ケースの配置には引き出しの高さが20 mm以上必要です。")
            for i,item in enumerate(self.items):
                if i!=index:
                    p.add(item)
            p.add(q)
        except ValueError as exc:
            self.message.setText(str(exc))
            return
        if index<0:
            self.items.append(q)
            index=len(self.items)-1
        else:
            self.items[index]=q
        self.select(index)

    def delete(self):
        self.items.pop(self.index)
        self.select(min(self.index,len(self.items)-1))


def frame(view,objects):
    """Frame the assembly directly, avoiding animated fit for many solids."""
    import FreeCAD as App
    import math
    bounds=App.BoundBox()
    for obj in objects:
        bounds.add(obj.Shape.BoundBox)
    rotation=App.Rotation(V(0,0,1),35).multiply(App.Rotation(V(1,0,0),42))
    view.setCameraOrientation(rotation)
    camera=view.getCameraNode()
    w,h=view.getSize()
    span=bounds.DiagonalLength*1.12*max(1,h/max(w,1))
    distance=span*1.5
    if hasattr(camera,"height"):
        camera.height.setValue(span)
    else:
        distance=span/(2*math.tan(camera.heightAngle.getValue()/2))+span/2
    point=bounds.Center+rotation.multVec(V(0,0,distance))
    camera.position.setValue(point.x,point.y,point.z)
    camera.focalDistance.setValue(distance)


def create(parent,doc):
    dlg=Drawer(parent)
    if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()) or not dlg.plan:
        raise InterruptedError()
    result=[]
    cache={}
    progress=Q.QProgressDialog("印刷部品を作成中…","中止",0,len(dlg.plan.parts),parent)
    progress.setWindowModality(C.Qt.ApplicationModal)
    try:
        for i,(piece,shape) in enumerate(M.models(dlg.plan,cache)):
            progress.setValue(i)
            if progress.wasCanceled():
                raise InterruptedError()
            obj=T.solid(doc,piece.name or piece.title(),shape)
            obj.ViewObject.ShapeColor=G.QColor(piece.color).getRgbF()[:3]
            result.append(obj)
    finally:
        progress.close()
    return result[0],result[1:]
