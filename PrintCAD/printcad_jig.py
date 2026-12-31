"""Jig templates, local hole layout and non-destructive STL coupons."""
import json
import math
from types import SimpleNamespace
import FreeCAD as App
from printcad_core import bed_center
import Part
from printcad_design import Q,C,G,STYLE,label,actions,button
try:
    import numpy as np
except ImportError:
    np=None
from printcad_paint import Preview
from printcad_machining import field,prism,Surface
from printcad_core import export

V=App.Vector
TRAY,ANGLE,VEE,GUIDE,TRACE,TEST="材料の受け台","L字受け","丸棒のV溝","穴あけ定規","穴位置を転写","部分試し刷り"
WEDGE="角度ブロック"
BODY=[("材料の幅",60),("材料の奥行",30),("片側すき間",.25),("壁厚",4),("底厚",4),("壁の高さ",12),("角逃げ半径",1),("指掛け幅",16)]
BORE=[("板厚",5),("ガイド高さ",4),("ガイド肉厚",2)]
FIELDS={WEDGE:[("底の長さ",40),("幅",30),("底厚",4),("傾斜角",30)],TRAY:BODY,ANGLE:BODY[:-1],
        VEE:[("丸棒の直径",20),("長さ",65),("底厚",5),("側面の余白",5)],
        GUIDE:[("穴径",4),("穴の個数",4),("中心間隔",20),("端から中心",10)]+BORE,
        TRACE:[("穴径の上書き",0),("外周の余白",6)]+BORE,
        TEST:[("切り出し幅",25),("切り出し奥行",25),("中心から X",0),("中心から Y",0)]}
HINT={WEDGE:"底面に対する傾斜角を指定します。30°や45°の位置決めに使えます。",TRAY:"内寸は材料寸法に両側のすき間を加えた値です。角逃げと指掛けは 0 で省略できます。",
      ANGLE:"左と奥の壁で材料を位置決めします。角逃げは 0 で省略できます。",
      VEE:"90°の溝で丸棒を受けます。溝の頂点から底までが底厚です。",
      GUIDE:"穴の中心を等間隔に配置します。ブッシュ用には取付穴径を指定します。ガイド高さ 0 で平板になります。",
      TRACE:"選択面の円形内周を新しい板に転写します。穴径 0 で元の直径を使います。突起の根元も候補になるので確認してください。",
      TEST:"選択した部品を上から見た矩形で切り出し、全高をSTLに保存します。面を選ぶとその外接箱の中心が基準です。"}

def holes(face):
    found=[]
    for wire in face.Wires:
        if wire.isSame(face.OuterWire) or not wire.isClosed():
            continue
        curves=[e.Curve for e in wire.Edges]
        if not curves or not all(isinstance(c,Part.Circle) for c in curves):
            continue
        first=curves[0]
        if all((c.Center-first.Center).Length<1e-5 and abs(c.Radius-first.Radius)<1e-5 for c in curves):
            found.append((first.Center.x,first.Center.y,2*first.Radius))
    if not found:
        raise ValueError("丸穴のある平面をクリックしてください。")
    if len(found)>100:
        raise ValueError("一度に転写できる穴は100個までです。")
    return found


def plate(points,margin,thick,h,wall):
    rmax=max(d for x,y,d in points)/2
    if margin<=rmax+(wall if h else 0):
        raise ValueError("穴やガイドが端を越えます。余白を大きくしてください。")
    xs,ys=[a[0] for a in points],[a[1] for a in points]
    shape=Part.makeBox(max(xs)-min(xs)+2*margin,max(ys)-min(ys)+2*margin,thick,V(min(xs)-margin,min(ys)-margin,0))
    for i,(x,y,d) in enumerate(points):
        if any(math.hypot(x-a,y-b)<=(d+dia)/2+(2*wall if h else 0) for a,b,dia in points[:i]):
            raise ValueError("穴かガイドが重なります。穴径・肉厚・間隔を調整してください。")
        if h:
            shape=shape.fuse(Part.makeCylinder(d/2+wall,h,V(x,y,thick)))
        shape=shape.cut(Part.makeCylinder(d/2,thick+h+2,V(x,y,-1)))
    return shape.removeSplitter()


def model(kind,values,points=(),source=None,center=None):
    if kind in (TRAY,ANGLE):
        w,l,g,t,b,h,r=values[:7]
        x,y=w+2*g,l+2*g
        if r>=min(t,x/2,y/2):
            raise ValueError("角逃げ半径を壁厚と内寸の半分より小さくしてください。")
        shape=Part.makeBox(x+2*t,y+2*t,b+h)
        if kind==TRAY:
            pocket=Part.makeBox(x,y,h+1,V(t,t,b))
            corners=[(i,j) for i in (t,t+x) for j in (t,t+y)]
            span=values[7]
            if span>=x:
                raise ValueError("指掛け幅は内幅より小さくしてください。")
            if span:
                shape=shape.cut(Part.makeBox(span,t+1,h+1,V(t+(x-span)/2,-1,b)))
        else:
            pocket=Part.makeBox(x+t+1,y+t+1,h+1,V(t,-1,b))
            corners=[(t,t+y)]
        shape=shape.cut(pocket)
        if r:
            for i,j in corners:
                shape=shape.cut(Part.makeCylinder(r,h+1,V(i,j,b)))
        shape=shape.removeSplitter()
    elif kind==WEDGE:
        length,w,b,angle=values
        h=length*math.tan(math.radians(angle))
        shape=prism([V(),V(length,0,0),V(length,0,h+b),V(0,0,b)],V(0,w,0))
    elif kind==VEE:
        dia,l,b,m=values
        half=dia/math.sqrt(2)
        a=half+m
        shape=Part.makeBox(2*a,l,b+half)
        cutter=prism([V(a,-1,b),V(m-1,-1,b+half+1),V(2*a-m+1,-1,b+half+1)],V(0,l+2,0))
        shape=shape.cut(cutter)
    elif kind==GUIDE:
        dia,n,pitch,margin,b,h,wall=values
        shape=plate([(i*pitch,0,dia) for i in range(int(n))],margin,b,h,wall)
    elif kind==TRACE:
        dia,extra,b,h,wall=values
        pts=[(x,y,dia or d) for x,y,d in points]
        shape=plate(pts,extra+max(d for x,y,d in pts)/2,b,h,wall)
    else:
        w,l,x,y=values
        box=source.BoundBox
        shape=source.common(Part.makeBox(w,l,box.ZLength+2,V(center.x+x-w/2,center.y+y-l/2,box.ZMin-1)))
    if shape.isNull() or not shape.Solids or not shape.isValid() or shape.Volume<1e-7:
        raise ValueError("立体が残りません。寸法や位置を確認してください。")
    box=shape.BoundBox
    shape.translate(V(-box.Center.x,-box.Center.y,-box.ZMin))
    return shape


def export_coupon(shape,path):
    export([SimpleNamespace(Shape=shape,isValid=shape.isValid,Label=TEST)],path)


class JigPreview(Preview):
    """Depth-test the static view so recessed surfaces stay behind the front wall."""
    def set_shape(self,shape,highlight=None):
        self.cache=None
        self.material_start=None
        super().set_shape(shape,highlight)

    def show_material(self,vertices,faces):
        self.material_start=len(self.pts)
        offset=self.material_start
        self.pts.extend(v-self.center for v in vertices)
        self.tris.extend((a+offset,b+offset,c+offset) for a,b,c in faces)
        self.faces.extend([None]*len(faces))
        self.cache=None
        self.update()

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        self.update()

    def raster(self):
        scale=2
        w,h=self.width()*scale,self.height()*scale
        rot=App.Rotation(V(1,0,0),-self.pitch).multiply(App.Rotation(V(0,0,1),self.yaw))
        pts=np.array([tuple(rot.multVec(point)) for point in self.pts])
        xy=pts[:,:2]
        xy-=(xy.max(axis=0)+xy.min(axis=0))/2
        unit=.88*min(np.array([w,h])/np.maximum(np.ptp(xy,axis=0),.001))
        xy*=np.array([unit,-unit])
        xy+=np.array([w,h])/2
        depth=np.full((h,w),-np.inf,dtype=np.float32)
        pixels=np.full((h,w),0xffe6eef4,dtype=np.uint32)
        for index,(i,j,k) in enumerate(self.tris):
            a,b,c=pts[i],pts[j],pts[k]
            u,v=b-a,c-a
            det=u[0]*v[1]-v[0]*u[1]
            if det>=-1e-9:
                continue
            x0,y0=np.floor(np.minimum(np.minimum(a[:2],b[:2]),c[:2])).astype(int)
            x1,y1=np.ceil(np.maximum(np.maximum(a[:2],b[:2]),c[:2])).astype(int)
            x=np.arange(x0,x1)[None,:]+.5-a[0]
            y=np.arange(y0,y1)[:,None]+.5-a[1]
            s=(x*v[1]-y*v[0])/det
            t=(y*u[0]-x*u[1])/det
            z=a[2]+s*u[2]+t*v[2]
            region=depth[y0:y1,x0:x1]
            mask=(s>=-1e-7)&(t>=-1e-7)&(s+t<=1.0000001)&(z>region)
            region[mask]=z[mask]
            nx=(u[1]*v[2]-u[2]*v[1])*(-unit)
            ny=(u[2]*v[0]-u[0]*v[2])*unit
            nz=-det
            light=max(0,(-.35*nx+.55*ny+.72*nz)/math.sqrt(nx*nx+ny*ny+nz*nz))
            color=G.QColor.fromRgbF(.09+.25*light,.39+.4*light,.41+.4*light)
            if hasattr(self,"part_color"):
                color=self.part_color(self.faces[index],light)
            if self.material_start is not None and i>=self.material_start:
                color=G.QColor.fromRgbF(.72+.28*light,.39+.34*light,.1+.22*light)
            pixels[y0:y1,x0:x1][mask]=color.rgb()
        raw=pixels.tobytes()
        return G.QImage(raw,w,h,w*4,G.QImage.Format_RGB32).scaled(self.size(),C.Qt.IgnoreAspectRatio,C.Qt.SmoothTransformation)

    def paintEvent(self,event):
        if not self.tris:
            p=G.QPainter(self)
            p.fillRect(self.rect(),G.QColor("#e6eef4"))
            p.setPen(G.QColor("#53677b"))
            p.drawText(self.rect(),C.Qt.AlignCenter,"寸法を調整すると、ここに形が表示されます")
            p.end()
            return
        if np is None or self.last is not None or self.width()*self.height()>1200000 or len(self.tris)>6000:
            return super().paintEvent(event)
        key=(self.width(),self.height(),self.pitch,self.yaw)
        if self.cache!=key:
            self.image=self.raster()
            self.cache=key
        p=G.QPainter(self)
        p.drawImage(0,0,self.image)
        p.end()


class Jig(Q.QDialog):
    def __init__(self,parent,kind,target=None,points=(),source=None,center=None):
        super().__init__(parent)
        self.setWindowTitle("PrintCAD   /   治具作成")
        self.setStyleSheet(STYLE+"""
            QDialog {background:#f3f6f9}
            QFrame#jigPanel {background:white;border:1px solid #d6e1e9;border-radius:10px}
            QFrame#jigPanel QLabel,QFrame#jigPanel QCheckBox {background:transparent}
            QPushButton#template {min-height:46px;font-size:13px;border-radius:8px}
            QPushButton#template:checked {background:#ddf3ed;border:2px solid #128176;color:#07554f}
            QLabel#group {color:#0b7369;font-weight:700;font-size:13px;padding-top:4px}
            QLabel#dimension {font-size:17px;font-weight:700;color:#153d54}
            QLabel#helpBox {background:#e0f1ef;color:#195e58;border-radius:7px;padding:9px;font-size:13px}
            QPushButton#camera {min-height:25px;font-size:12px;padding:1px 9px}
        """)
        self.resize(876,616 if kind not in (TEST,TRACE) else 490)
        self.target,self.points,self.source,self.center=target,points,source,center
        self.mesh=None
        self.inputs={}
        self.drafts={}
        self.kind=None
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        outer=Q.QVBoxLayout(self)
        outer.setContentsMargins(16,14,16,14)
        outer.setSpacing(10)
        heading=Q.QHBoxLayout()
        outer.addLayout(heading)
        name="治具の再編集　·　"+kind if target else kind if kind in (TRACE,TEST) else "治具作成"
        heading.addWidget(label(name,"brand"))
        heading.addStretch()
        heading.addWidget(label("単位　mm"))
        self.templates={}
        if not target and kind not in (TRACE,TEST):
            strip=Q.QHBoxLayout()
            strip.setSpacing(7)
            outer.addLayout(strip)
            for key,glyph in zip((TRAY,ANGLE,VEE,WEDGE,GUIDE),("jigTray","jigAngle","jigV","jigWedge","jigGuide")):
                btn=button(key,"template",glyph)
                btn.setIconSize(C.QSize(26,26))
                btn.setAutoDefault(False)
                btn.setCheckable(True)
                btn.setToolTip(HINT[key])
                btn.clicked.connect(lambda checked=False,k=key:self.change(k))
                strip.addWidget(btn,1)
                self.templates[key]=btn
        row=Q.QHBoxLayout()
        row.setSpacing(12)
        outer.addLayout(row,1)
        panel=Q.QFrame()
        panel.setObjectName("jigPanel")
        panel.setFixedWidth(302)
        row.addWidget(panel)
        col=Q.QVBoxLayout(panel)
        col.setContentsMargins(15,10,15,10)
        self.form=Q.QFormLayout()
        self.form.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
        self.form.setVerticalSpacing(6)
        self.form.setHorizontalSpacing(16)
        self.form.setLabelAlignment(C.Qt.AlignLeft|C.Qt.AlignVCenter)
        col.addLayout(self.form)
        col.addStretch()
        self.flip=Q.QCheckBox("左右を反転")
        self.flip.setVisible(kind!=TEST)
        self.flip.toggled.connect(self.schedule)
        col.addWidget(self.flip)
        right=Q.QVBoxLayout()
        right.setSpacing(9)
        row.addLayout(right,1)
        toolbar=Q.QHBoxLayout()
        right.addLayout(toolbar)
        toolbar.addWidget(label("ドラッグで回転"))
        toolbar.addStretch()
        self.preview=JigPreview()
        self.preview.setMinimumHeight(200)
        self.views=[]
        for text,yaw,pitch in (("斜め",-35,55),("上面",0,0),("正面",0,90),("側面",-90,90)):
            btn=button(text,"camera")
            btn.setSizePolicy(Q.QSizePolicy.Fixed,Q.QSizePolicy.Fixed)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda checked=False,a=yaw,b=pitch:self.view(a,b))
            self.views.append(btn)
            toolbar.addWidget(btn)
        right.addWidget(self.preview,1)
        self.material=Q.QFrame()
        self.material.setObjectName("jigPanel")
        right.addWidget(self.material)
        layout=Q.QVBoxLayout(self.material)
        layout.setContentsMargins(10,6,10,6)
        options=Q.QHBoxLayout()
        layout.addLayout(options)
        self.show_board=Q.QCheckBox("板を表示")
        self.show_board.setToolTip("オレンジは確認用です。治具の立体には含めません。")
        options.addWidget(self.show_board)
        self.lift=Q.QCheckBox("離して見る")
        options.addWidget(self.lift)
        options.addStretch()
        self.load_stl=button("STLを重ねる")
        self.load_stl.setSizePolicy(Q.QSizePolicy.Fixed,Q.QSizePolicy.Fixed)
        self.load_stl.setFixedWidth(126)
        self.load_stl.setAutoDefault(False)
        self.load_stl.clicked.connect(self.pick_stl)
        options.addWidget(self.load_stl)
        self.stock=Q.QWidget()
        dims=Q.QHBoxLayout(self.stock)
        dims.setContentsMargins(0,0,0,0)
        self.board_fields=[]
        for title,initial in (("幅",100),("奥行",40),("板厚",10)):
            tag=label(title)
            spin=field("当てる板の"+title,initial)
            spin.setKeyboardTracking(True)
            spin.valueChanged.connect(self.schedule)
            dims.addWidget(tag)
            dims.addWidget(spin,1)
            self.board_fields.append((tag,spin))
        layout.addWidget(self.stock)
        self.stock_note=label("")
        self.stock_note.setWordWrap(True)
        self.stock_note.setStyleSheet("color:#955110")
        layout.addWidget(self.stock_note)
        self.show_board.toggled.connect(self.board_mode)
        self.lift.toggled.connect(self.schedule)
        dimensions=Q.QFrame()
        dimensions.setObjectName("jigPanel")
        right.addWidget(dimensions)
        numbers=Q.QGridLayout(dimensions)
        numbers.setContentsMargins(14,9,14,9)
        self.sizes=[]
        for i,axis in enumerate(("外幅  X","奥行  Y","高さ  Z")):
            numbers.addWidget(label(axis),0,i)
            value=label("—","dimension")
            self.sizes.append(value)
            numbers.addWidget(value,1,i)
            numbers.setColumnStretch(i,1)
        self.note=label("","status")
        self.note.setWordWrap(True)
        numbers.addWidget(self.note,2,0,1,3)
        self.hint=label("","helpBox")
        self.hint.setWordWrap(True)
        right.addWidget(self.hint)
        footer=Q.QHBoxLayout()
        outer.addLayout(footer)
        reset=button("保存時の値に戻す" if target else "初期値に戻す","", "undo")
        reset.setSizePolicy(Q.QSizePolicy.Fixed,Q.QSizePolicy.Fixed)
        reset.setAutoDefault(False)
        reset.clicked.connect(lambda *_:self.change(self.kind,True))
        footer.addWidget(reset)
        footer.addStretch()
        self.buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(self.buttons,"STLを保存" if kind==TEST else "治具を更新" if target else "治具を作成")
        footer.addWidget(self.buttons)
        self.buttons.rejected.connect(self.reject)
        self.buttons.accepted.connect(self.finish)
        self.change(kind)

    def pick_stl(self,*args):
        if self.mesh:
            self.mesh=None
        else:
            path=Q.QFileDialog.getOpenFileName(self,"装着を確認するSTL（mm）","","STL (*.stl)")[0]
            if not path:
                return
            try:
                import Mesh
                data=Mesh.Mesh(path)
                if not 0<data.CountFacets<=50000:
                    raise ValueError("1～50,000三角形のSTLを選んでください。")
                box=data.BoundBox
                dims=(box.XLength,box.YLength,box.ZLength)
                if not all(math.isfinite(x) and x>0 for x in dims):
                    raise ValueError("厚さのあるSTLを選んでください。")
                pts,tris=data.Topology
                self.mesh=([V(q)-box.Center for q in pts],tris,dims)
            except Exception as error:
                Q.QMessageBox.warning(self,"STLを読み込めません",str(error)[:200])
                return
        self.show_board.setChecked(True)
        self.board_mode()

    def board_mode(self,*args):
        enabled=self.kind in (TRAY,ANGLE,TRACE,GUIDE)
        self.material.setVisible(enabled)
        active=enabled and self.show_board.isChecked()
        self.show_board.setText("STLを表示" if self.mesh else "板を表示")
        self.load_stl.setText("STLを外す" if self.mesh else "STLを重ねる")
        self.lift.setEnabled(active)
        self.stock.setVisible(active and not self.mesh)
        self.stock_note.setVisible(active)
        for i,(tag,spin) in enumerate(self.board_fields):
            tag.setVisible(i==2 or self.kind in (TRACE,GUIDE))
            spin.setVisible(i==2 or self.kind in (TRACE,GUIDE))
        self.schedule()

    def mount(self,b):
        if not self.show_board.isChecked() or self.kind not in (TRAY,ANGLE,TRACE,GUIDE):
            return
        tray=self.kind in (TRAY,ANGLE)
        if self.mesh:
            pts,tris,(w,l,t)=self.mesh
        else:
            w,l,t=[spin.value() for _,spin in self.board_fields]
            if tray:
                w,l=self.values["材料の幅"],self.values["材料の奥行"]
            board=Part.makeBox(w,l,t,V(-w/2,-l/2,-t/2))
            pts,tris=board.tessellate(.05)
        z=self.values["底厚"]+t/2 if tray else -t/2
        if self.lift.isChecked():
            z+=b.ZLength+5 if tray else -10
        x=y=0
        if self.kind==ANGLE:
            x=(w-self.values["材料の幅"])/2
            y=(self.values["材料の奥行"]-l)/2
            if self.flip.isChecked():
                x=-x
        self.preview.show_material([v+V(x,y,z) for v in pts],tris)
        note=f"確認用　{w:g} × {l:g} × {t:g} mm　·　印刷対象外"
        if tray and (w>self.values["材料の幅"]+2*self.values["片側すき間"] or l>self.values["材料の奥行"]+2*self.values["片側すき間"]):
            note+="　寸法が設定範囲を超えています"
        self.stock_note.setText(note)

    def view(self,yaw,pitch):
        self.preview.yaw=yaw
        self.preview.pitch=pitch
        self.preview.update()

    def change(self,kind,reset=False):
        for key,button_ in self.templates.items():
            button_.setChecked(key==kind)
        if self.kind==kind and not reset:
            return
        if self.kind is not None:
            self.drafts[self.kind]=({k:f.value() for k,f in self.inputs.items()},self.flip.isChecked())
        if reset:
            self.drafts.pop(kind,None)
        while self.form.rowCount():
            self.form.removeRow(0)
        self.kind=kind
        self.hint.setText(HINT[kind])
        self.view(-35,55)
        self.inputs={}
        original=json.loads(self.target.JigData) if self.target else {}
        saved,flip=self.drafts.get(kind,(original.get("values",{}),original.get("flip",False)))
        self.flip.setChecked(flip)
        groups={TRAY:{0:"材料とすき間",3:"受け台の寸法",6:"取り出し・角逃げ"},
                ANGLE:{0:"材料とすき間",3:"受けの寸法",6:"角逃げ"},
                GUIDE:{0:"穴の配置",4:"板とガイド"},
                TRACE:{0:"転写する穴",2:"板とガイド"},
                TEST:{0:"試し刷りの範囲",2:"切り出す位置"}}
        for i,(key,value) in enumerate(FIELDS[kind]):
            section=groups.get(kind,{0:kind+"の寸法"}).get(i)
            if section:
                self.form.addRow(label(section,"group"))
            value=saved.get(key,value)
            if key=="傾斜角":
                spin=field(key,value,.1,89," °")
            elif key=="穴の個数":
                spin=Q.QSpinBox()
                spin.setRange(1,100)
                spin.setValue(int(value))
                spin.setSuffix(" 個")
            else:
                low=-10000 if key.startswith("中心から") else 0 if key in ("片側すき間","角逃げ半径","指掛け幅","ガイド高さ","穴径の上書き") else .01
                spin=field(key,value,low)
                if key in ("角逃げ半径","指掛け幅","ガイド高さ","穴径の上書き"):
                    spin.setSpecialValueText("元の径" if key=="穴径の上書き" else "なし")
                    spin.setToolTip("0 で元の穴径を使用" if key=="穴径の上書き" else "0 にすると省略できます")
            spin.setAccessibleName(key)
            spin.setAlignment(C.Qt.AlignRight)
            spin.setKeyboardTracking(True)
            self.inputs[key]=spin
            self.form.addRow(key,spin)
            spin.valueChanged.connect(self.schedule)
        if self.target and kind in (TRAY,ANGLE,TRACE,GUIDE):
            for (_,spin),size in zip(self.board_fields,original.get("stock",[])):
                spin.setValue(size)
        self.board_mode()
        self.render()

    def schedule(self,*args):
        self.buttons.button(Q.QDialogButtonBox.Ok).setEnabled(False)
        self.timer.start(220)

    def render(self):
        self.timer.stop()
        self.shape=None
        try:
            self.values={k:f.value() for k,f in self.inputs.items()}
            if "ガイド肉厚" in self.inputs:
                self.inputs["ガイド肉厚"].setEnabled(self.values["ガイド高さ"]>0)
            shape=model(self.kind,list(self.values.values()),self.points,self.source,self.center)
            if self.flip.isChecked():
                shape=shape.mirror(V(),V(1,0,0))
            self.preview.set_shape(shape)
            b=shape.BoundBox
            self.mount(b)
            self.shape=shape
            for f,v in zip(self.sizes,(b.XLength,b.YLength,b.ZLength)):
                f.setText(f"{v:.2f}")
            v=self.values
            note="左右反転あり" if self.flip.isChecked() else "仕上がり外寸  /  mm"
            if self.kind in (TRAY,ANGLE):
                g=v["片側すき間"]
                note=f"材料の収まる幅と奥行　{v['材料の幅']+2*g:g} × {v['材料の奥行']+2*g:g} mm"
            elif self.kind==TRACE:
                note=f"転写する穴　{len(self.points)} 個"
            elif self.kind==GUIDE:
                note=f"最初と最後の穴の中心間　{(v['穴の個数']-1)*v['中心間隔']:g} mm"
            elif self.kind==TEST:
                note="切り出した部分だけを保存します"
            self.note.setStyleSheet("color:#09685f")
            self.note.setText(note)
        except Exception as exc:
            self.preview.set_shape(None)
            for f in self.sizes:
                f.setText("—")
            self.note.setStyleSheet("color:#a44117")
            self.note.setText(str(exc)[:140])
        self.buttons.button(Q.QDialogButtonBox.Ok).setEnabled(self.shape is not None)

    def finish(self):
        self.render()
        if self.shape is not None:
            self.accept()

    def commit(self,doc):
        if self.target:
            obj=self.target
            placement=obj.Placement
        else:
            obj=doc.addObject("Part::Feature","PrintJig")
            obj.Label=self.kind
            obj.addProperty("App::PropertyString","JigData","PrintCAD")
            obj.setEditorMode("JigData",2)
            placement=App.Placement(bed_center(),App.Rotation())
        obj.Shape=Part.makeCompound([self.shape])
        obj.Placement=placement
        obj.JigData=json.dumps(dict(kind=self.kind,values=self.values,points=self.points,flip=self.flip.isChecked(),stock=[spin.value() for _,spin in self.board_fields]),ensure_ascii=False)
        doc.recompute()
        return obj


def dialog(panel,doc,sel,kind):
    target=source=center=None
    points=[]
    if kind=="治具の再編集":
        target=sel[0].Object
        if target.InList:
            raise ValueError("追加加工前の独立した治具を選択してください。")
        data=json.loads(target.JigData)
        points=data["points"]
        kind=data["kind"]
    elif kind==TRACE:
        points=holes(Surface(sel[0].Object,sel[0].SubObjects[0]).local)
    elif kind==TEST:
        source=sel[0].Object.Shape
        center=(sel[0].SubObjects[0] if sel[0].SubObjects else source).BoundBox.Center
    dlg=Jig(panel,kind,target,points,source,center)
    try:
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            raise InterruptedError()
        if kind==TEST:
            path=Q.QFileDialog.getSaveFileName(panel,"部分試し刷り","Jig-test.stl","STL (*.stl)")[0]
            if path:
                if not path.lower().endswith(".stl"):
                    import os
                    path+=".stl"
                    if os.path.exists(path) and Q.QMessageBox.question(panel,"上書き",path+" を上書きしますか？")!=Q.QMessageBox.Yes:
                        return
                export_coupon(dlg.shape,path)
            return
        result=dlg.commit(doc)
        if kind==TRACE:
            # Keep the source visible; don't place the new plate inside it.
            b=sel[0].Object.Shape.BoundBox
            if result.Shape.BoundBox.intersect(b):
                pose=result.Placement
                pose.Base=V(b.XMax+8+result.Shape.BoundBox.XLength/2,b.Center.y,0)
                result.Placement=pose
                doc.recompute()
        return result
    finally:
        dlg.timer.stop()
        dlg.deleteLater()

def overlap(panel,objects):
    cuts=[]
    lines=[]
    for i,a in enumerate(objects):
        for b in objects[:i]:
            if not a.Shape.BoundBox.intersect(b.Shape.BoundBox):
                continue
            hit=a.Shape.common(b.Shape)
            if hit.Volume>1e-6:
                cuts.append(hit)
                lines.append(f"{a.Label} × {b.Label}　{hit.Volume:.3f} mm³")
    if not cuts:
        Q.QMessageBox.information(panel,"重なり確認","体積を持つ重なりはありません。")
        return
    dlg=Q.QDialog(panel)
    dlg.setWindowTitle("重なり確認")
    dlg.setStyleSheet(STYLE)
    dlg.resize(545,455)
    layout=Q.QVBoxLayout(dlg)
    layout.addWidget(label("赤は内部を含む重なりです。ドラッグで回転できます。","subtitle"))
    preview=Preview()
    preview.set_shape(Part.makeCompound([o.Shape for o in objects]),Part.makeCompound(cuts))
    layout.addWidget(preview,1)
    report=Q.QListWidget()
    report.addItems(lines)
    report.setMaximumHeight(86)
    layout.addWidget(report)
    close=Q.QPushButton("閉じる")
    close.clicked.connect(dlg.accept)
    layout.addWidget(close)
    try:
        dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()
    finally:
        dlg.deleteLater()
