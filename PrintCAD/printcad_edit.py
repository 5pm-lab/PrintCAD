"""Selection-aware edits. Handles and section planes are transient view objects."""
import math
import FreeCAD as App
import FreeCADGui as Gui
import Part
from pivy import coin
from printcad_design import C,Q
import printcad_design as D
import printcad_core as M
import printcad_direct as Direct
from printcad_core import valid

V=App.Vector
AXES=(V(1,0,0),V(0,1,0),V(0,0,1))
NAMES={"Length":"横幅","Width":"奥行","Height":"高さ","Radius":"直径",
       "OuterX":"外幅","OuterY":"外奥行","BodyHeight":"本体高さ","Wall":"肉厚","Clearance":"すき間"}
CASE=("OuterX","OuterY","BodyHeight","Wall","Clearance")
VIEWS={"斜め":"viewAxonometric","上面":"viewTop","正面":"viewFront","右側":"viewRight",
       "左側":"viewLeft","背面":"viewRear","底面":"viewBottom"}

def editable(obj,key):
    return (not (key=="Placement" and getattr(obj,"PrintCADFixed",False)) and "ReadOnly" not in obj.getEditorMode(key)
            and not any(k.split(".")[0]==key for k,_ in obj.ExpressionEngine))

def source(obj):
    if obj.TypeId in M.dims:
        return obj,M.dims[obj.TypeId]
    import printcad_finish as F
    root,steps=F.chain(obj)
    if steps and root and root.TypeId in ("Part::Box","Part::Cylinder"):
        return root,M.dims[root.TypeId]
    params=[p for p in obj.OutListRecursive if p.TypeId=="App::VarSet"
            and all(hasattr(p,k) for k in CASE)]
    if len(params)==1:
        return params[0],CASE
    return obj,()

def value(obj,key):
    return getattr(obj,key).Value*(2 if key=="Radius" else 1)

def assign(obj,key,x):
    if not math.isfinite(x) or x<(.0 if key=="Clearance" else .01):
        raise ValueError("寸法を確認してください。")
    setattr(obj,key,x/2 if key=="Radius" else x)

def check_case(obj):
    x,y,z,t,g=(value(obj,k) for k in CASE)
    if min(x,y)<=4*t+2*g or z<=2*t:
        raise ValueError("肉厚かすき間を小さくするか、ケースを大きくしてください。")

def context(sel,active):
    if not sel:
        return "作成",["四角柱","円柱","ケースと蓋","全体表示"]
    item=sel[0]
    subs=item.SubElementNames
    if len(sel)>1:
        label=f"{len(sel)} 部品"
        ops=["面を合わせる","位置合わせ","スナップ","合体","くり抜き","干渉チェック","定規","STL出力"]
        if len(sel)==2:
            ops.insert(3,"はめ合い調整")
    elif len(subs)==1 and subs[0].startswith("Face"):
        f=item.SubObjects[0]
        z=f.normalAt(0,0).z
        if not isinstance(f.Surface,Part.Plane):
            label="曲面"
        elif abs(z)>.999999:
            label="上面" if z>0 else "底面"
        else:
            label="側面" if abs(z)<1e-6 else "傾斜面"
        ops=["面を伸縮","貫通穴","面に穴","ネジ通し穴","磁石穴","文字入れ","定規","断面","半透明"]
        if isinstance(f.Surface,Part.Plane):
            ops[3:3]=["専用加工","ペイントスケッチ"]
    elif subs and all(n.startswith("Edge") for n in subs):
        label=f"辺 {len(subs)} 本"
        ops=["角丸","面取り","定規","モデル分析"]
    elif subs and all(n.startswith("Vertex") for n in subs):
        label="頂点"
        ops=["定規","移動","複製"]
    else:
        label="立体" if not subs else "複数箇所"
        ops=["寸法変更","移動","複製","回転","空洞化","モデル分析","STL出力"]
    return label,[k for k in ops if k in active]

def bounds(box,i):
    return (box.XMin,box.YMin,box.ZMin)[i],(box.XMax,box.YMax,box.ZMax)[i]

def anchors(box,i):
    a,b=bounds(box,i)
    return a,(a+b)*.5,b

def targets(obj,i):
    result=[]
    spans=[]
    for other in obj.Document.Objects:
        if other==obj or not hasattr(other,"Shape") or not other.Visibility or other.Shape.isNull():
            continue
        if not other.Shape.Solids or obj in other.OutListRecursive or other in obj.OutListRecursive:
            continue
        box=other.Shape.BoundBox
        spans.append(bounds(box,i))
        result.extend((v,other.Label+" "+name) for v,name in zip(anchors(box,i),("端","中心","端")))
        if len(other.Shape.Faces)<=150:
            for face in other.Shape.Faces:
                if isinstance(face.Surface,Part.Cylinder) and abs(face.Surface.Axis[i])<1e-6:
                    result.append((face.Surface.Center[i],other.Label+" 円筒中心"))
                if isinstance(face.Surface,Part.Plane) and abs(face.normalAt(0,0)[i])>.999999:
                    v=face.CenterOfMass[i]
                    if all(abs(v-ref)>1e-6 for ref in anchors(box,i)):
                        result.append((v,other.Label+" 面"))
    spans.sort()
    size=bounds(obj.Shape.BoundBox,i)
    for (_,end),(start,_) in zip(spans,spans[1:]):
        if start-end>=size[1]-size[0]:
            result.append(((end+start)/2,"等間隔"))
    return result

def movement(delta,refs,candidates,step,tolerance):
    # Grid uses the lower bound, so off-grid placements can be realigned.
    closest=min(((abs(v-r-delta),v-r,label) for v,label in candidates for r in (refs[1:2] if label=='等間隔' else refs)),default=None)
    if closest and closest[0]<=tolerance:
        return closest[1],closest[2]
    if step:
        return round((refs[0]+delta)/step)*step-refs[0],"方眼"
    return delta,""

def rounded(x,step):
    return max(step or .01,round(x/step)*step if step else round(x,3))

def point(event):
    return event.globalPosition().toPoint() if hasattr(event,"globalPosition") else event.globalPos()

def project(view,area,xyz):
    w,h=view.getSize()
    x,y=view.getPointOnScreen(xyz)
    return C.QPoint(round(x*area.width()/max(1,w)),round((h-y)*area.height()/max(1,h)))

def move_direction(view,area,anchor,axis,dp):
    # Near a head-on view a projected millimetre can collapse to zero pixels.
    if abs(view.getViewDirection().dot(AXES[axis]))>.995 or dp.manhattanLength()<2:
        origin=project(view,area,anchor)
        vectors=[project(view,area,anchor+a*10)-origin for a in AXES]
        scale=max(1.,max(math.hypot(v.x(),v.y()) for v in vectors)/10)
        return ((scale,0.) if axis==0 else (0.,-scale)),True
    return (dp.x()/10,dp.y()/10),False


class Grip(Q.QPushButton):
    def __init__(self,editor,axis,move):
        super().__init__(Gui.getMainWindow())
        self.editor,self.axis,self.moving=editor,axis,move
        self.origin=None
        self.setAutoDefault(False)
        self.setCursor(C.Qt.SizeAllCursor)
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.setToolTip("ドラッグで移動・Altで複製・Tabで位置入力" if move else "ドラッグで伸縮・Tabまたはダブルクリックで寸法入力")
        self.setStyleSheet("QPushButton{font: bold 12px 'Yu Gothic UI';color:white;background:"+
                          (("#ad4147","#16734d","#265eb0")[axis] if move else "#086660")+
                          ";border:1px solid white;border-radius:10px;padding:3px 7px;} QPushButton:hover{background:#21384c;}")
        self.hide()

    def orient(self,depth):
        dx,dy=self.direction
        angle=round(math.degrees(math.atan2(dy,dx)))%180
        if getattr(self,"arrow_state",None)==(angle,depth):
            return
        self.arrow_state=(angle,depth)
        pix=D.G.QPixmap(72,72)
        pix.fill(C.Qt.transparent)
        painter=D.G.QPainter(pix)
        painter.setRenderHint(D.G.QPainter.Antialiasing)
        painter.translate(36,36)
        painter.rotate(angle)
        painter.setPen(D.G.QPen(D.G.QColor("white"),7,C.Qt.SolidLine,C.Qt.RoundCap))
        painter.drawLine(-29,0,29,0)
        for sign in (-1,1):
            for side in (-1,1):
                painter.drawLine(sign*29,0,sign*13,side*16)
        painter.end()
        self.setIcon(D.G.QIcon(pix))
        self.setIconSize(C.QSize(18,18))
        cursor=(C.Qt.SizeHorCursor,C.Qt.SizeFDiagCursor,C.Qt.SizeVerCursor,C.Qt.SizeBDiagCursor)
        self.setCursor(cursor[round(angle/45)%4])
        name="XYZ"[self.axis]+" 軸を移動"
        hint=("右へドラッグで＋X" if self.axis==0 else "上へドラッグで＋"+"YZ"[self.axis-1]) if depth else "矢印に沿ってドラッグ"
        self.setAccessibleName(name)
        self.setToolTip(name+"　"+hint+"  ·  Altで複製・ホイールで個数  ·  Ctrl+Dで反復  ·  Tabで位置入力")

    def mousePressEvent(self,event):
        if event.button()==C.Qt.LeftButton:
            self.editor.begin(self,point(event),event.modifiers())

    def mouseMoveEvent(self,event):
        if self.origin is not None:
            self.editor.drag(point(event),event.modifiers())

    def mouseReleaseEvent(self,event):
        if self.origin is not None:
            self.editor.finish(event.button()==C.Qt.LeftButton)

    def mouseDoubleClickEvent(self,event):
        self.editor.finish(False)
        if event.button()==C.Qt.LeftButton:
            self.editor.number(self)

    def keyPressEvent(self,event):
        if event.key()==C.Qt.Key_Escape:
            self.editor.finish(False)
        elif event.key() in (C.Qt.Key_Enter,C.Qt.Key_Return):
            self.editor.number(self)
        else:
            super().keyPressEvent(event)

    def event(self,event):
        if (event.type() in (C.QEvent.ShortcutOverride,C.QEvent.KeyPress) and event.key()==C.Qt.Key_S
                and not (event.modifiers() & (C.Qt.ControlModifier|C.Qt.AltModifier|C.Qt.MetaModifier))
                and self.origin is not None and self.editor.dragging is self):
            event.accept()
            if event.type()==C.QEvent.KeyPress and not event.isAutoRepeat():
                self.editor.snap.toggle()
            return True
        if event.type()==C.QEvent.KeyPress and event.key()==C.Qt.Key_Tab:
            self.editor.number(self)
            return True
        return super().event(event)

    def focusOutEvent(self,event):
        if self.origin is not None:
            self.editor.finish(False)
        super().focusOutEvent(event)


def mass_properties(shape,density):
    # Sum individual solids. Empty cavities in each BREP have already been removed.
    parts=[(s.Volume,s.CenterOfMass) for s in shape.Solids if s.Volume>1e-9]
    volume=sum(v for v,_ in parts)
    if not volume:
        return None
    center=sum((c*(v/volume) for v,c in parts),V())
    return volume/1000,volume*density/1000,center


class Editor:
    def __init__(self,panel,prefs):
        self.panel=panel
        self.prefs=prefs
        self.main=Gui.getMainWindow()
        self.area=self.obj=self.dragging=self.root=self.plane=self.translucent=None
        self.in_transaction=False
        self.grips=[Grip(self,i,m) for m in (False,True) for i in range(3)]
        self.corner=Grip(self,3,False)
        self.corner.setToolTip("角をドラッグして横幅・奥行を同時に変更。ダブルクリックで詳細。")
        self.grips.append(self.corner)
        self.bar=Q.QFrame(self.main)
        self.bar.setStyleSheet(D.STYLE+"QFrame#bar{background:#f1f5f8;border:1px solid #afc5d1;border-radius:10px;} QPushButton{font-size:12px;min-height:24px;padding:1px 5px;}")
        self.bar.setObjectName("bar")
        D.shadow(self.bar)
        self.rows=Q.QVBoxLayout(self.bar)
        self.rows.setContentsMargins(4,4,4,4)
        self.rows.setSpacing(2)
        row=Q.QHBoxLayout()
        self.rows.addLayout(row)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(3)
        self.views=Q.QComboBox()
        self.views.addItems(["視点"]+list(VIEWS)+["全体表示"])
        self.views.activated.connect(self.view_change)
        row.addWidget(self.views)
        self.snap=D.button("スナップ")
        self.snap.setAccessibleName("寸法スナップ")
        self.snap_interval=prefs.GetFloat("SnapInterval",0.)
        self.snap.setContextMenuPolicy(C.Qt.CustomContextMenu)
        self.snap.customContextMenuRequested.connect(self.choose_step)
        self.snap.toggled.connect(self.snap_changed)
        self.magnet=D.button("吸着")
        self.handles=D.button("操作点")
        for btn,key,default,tip in [(self.snap,"SnapGrid",False,"移動時に立体の最小座標を方眼に合わせます。伸縮は寸法を丸めます。"),
                                    (self.magnet,"AutoSnap",True,"移動時に他の部品の端・中心・面へ吸着します。Shiftで一時解除。"),
                                    (self.handles,"EditGrips",True,"立体上の寸法と移動ハンドルを表示します。")]:
            btn.setFixedWidth(56)
            btn.setCheckable(True)
            btn.setChecked(prefs.GetBool(key,default))
            btn.setToolTip(tip)
            btn.toggled.connect(lambda on,k=key:prefs.SetBool(k,on))
            row.addWidget(btn)
        self.show=D.button("詳細")
        self.show.setFixedWidth(52)
        self.show.setToolTip("プロパティと断面表示")
        self.show.clicked.connect(self.open_properties)
        row.addWidget(self.show)
        self.key_toggle=D.button("キー")
        self.key_toggle.setSizePolicy(Q.QSizePolicy.Fixed,Q.QSizePolicy.Fixed)
        self.key_toggle.setFixedWidth(43)
        self.key_toggle.setCheckable(True)
        self.key_toggle.setChecked(prefs.GetBool("ShowKeyGuide",True))
        self.key_toggle.setAccessibleName("ショートカットキーの表示")
        self.key_toggle.setToolTip("よく使うショートカットキーを表示・非表示")
        self.key_toggle.clicked.connect(self.toggle_keys)
        row.addWidget(self.key_toggle)
        self.keys=Q.QWidget()
        self.keys.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.rows.addWidget(self.keys)
        self.key_grid=Q.QGridLayout(self.keys)
        self.key_grid.setContentsMargins(3,1,3,2)
        self.key_grid.setHorizontalSpacing(4)
        self.key_grid.setVerticalSpacing(3)
        self.key_pairs=[]
        self.key_mode=None
        for i in range(4):
            cap=D.label("")
            cap.setAlignment(C.Qt.AlignCenter)
            cap.setStyleSheet("border:1px solid #bdd1d9;border-bottom:2px solid #b3c8d2;background:#ffffff;border-radius:4px;color:#11685f;font:bold 12px 'Segoe UI';padding:0 4px;")
            cap.setFixedHeight(21)
            action=D.label("")
            action.setStyleSheet("font:12px 'Yu Gothic UI';color:#344f63;")
            self.key_pairs.append((cap,action))
            self.key_grid.addWidget(cap,0,i*2)
            self.key_grid.addWidget(action,0,i*2+1)
        self.bar.ensurePolished()
        self.views.setFixedWidth(86)
        for b,width in zip((self.snap,self.magnet,self.handles,self.show),(74,49,64,51)):
            b.setSizePolicy(Q.QSizePolicy.Fixed,Q.QSizePolicy.Fixed)
            b.setFixedWidth(width)
        self.bar.setFixedSize(397,44)
        self.bar.hide()
        self.live=D.label("")
        self.live.setParent(self.main)
        self.live.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.live.setStyleSheet("background:#152f42;color:white;border-radius:6px;padding:7px;font-size:13px;")
        self.live.hide()
        self.closed=False
        self.direct=Direct.Direct(self,Grip,project)
        self.guides=Direct.Guides(self.main)
        self.make_properties()
        from printcad_interaction import Controls,Frame
        self.frame=Frame(self,Grip)
        self.controls=Controls(self)

    def toggle_keys(self,checked):
        self.prefs.SetBool("ShowKeyGuide",checked)
        self.update_keys()
        self.layout()

    def update_keys(self):
        if not self.area:
            return
        compact=self.area.width()<416
        self.handles.setVisible(not compact)
        width=330 if compact else 397
        narrow=self.area.width()<350
        self.views.setFixedWidth(76 if narrow else 86)
        self.key_toggle.setFixedWidth(33 if narrow else 43)
        if narrow:
            width=310
        if self.dragging:
            items=(("S","スナップ"),("Shift","微調整"),("Tab","詳細" if self.dragging==self.corner else "数値入力"),("Esc","取消"))
        elif self.edge_selection():
            items=((("クリック","辺を追加・解除") if self.controls.mode.currentIndex()==3 else ("Ctrl","辺を追加")),("↔","左右ドラッグ"),("Tab","数値入力"))
        elif self.obj and self.handles.isChecked() and self.obj.Document and editable(self.obj,"Placement"):
            items=(("Ctrl+Z","戻す"),("Ctrl","追加選択"),("Alt","軸をドラッグで複製"))
        else:
            items=(("Ctrl+Z","戻す"),("Ctrl+S","保存"),("Ctrl","クリックで追加選択"))
        if not self.dragging and getattr(self,"pie_key",""):
            items=items+((self.pie_key,"パイメニュー"),)
        show=self.key_toggle.isChecked()
        mode=(items,show,width)
        if mode==self.key_mode:
            return
        self.key_mode=mode
        self.keys.setVisible(show)
        for i,(cap,action) in enumerate(self.key_pairs):
            cap.setVisible(i<len(items))
            action.setVisible(i<len(items))
            if i<len(items):
                cap.setText(items[i][0])
                action.setText(items[i][1])
                cap.setFixedWidth(cap.fontMetrics().horizontalAdvance(cap.text())+13)
        needed=sum(c.width()+a.fontMetrics().horizontalAdvance(a.text())+10 for c,a in self.key_pairs[:len(items)])+14
        columns=2 if needed>width else len(items)
        for i,(cap,action) in enumerate(self.key_pairs[:len(items)]):
            r,k=divmod(i,columns)
            self.key_grid.addWidget(cap,r,k*2)
            self.key_grid.addWidget(action,r,k*2+1)
        lines=(len(items)+columns-1)//columns
        self.keys.setFixedHeight(24*lines)
        self.bar.setFixedSize(width,44+(24*lines+2 if show else 0))

    def step(self):
        return self.snap_interval or self.panel.gridStep

    def choose_step(self,pos):
        menu=Q.QMenu(self.snap)
        for size in (0,.1,.5,1,2,5,10):
            a=menu.addAction("グリッドと同じ" if not size else f"{size:g} mm")
            a.setCheckable(True)
            a.setChecked(size==self.snap_interval)
            a.setData(size)
        point=self.snap.mapToGlobal(pos)
        choice=menu.exec(point) if hasattr(menu,"exec") else menu.exec_(point)
        if choice:
            self.snap_interval=float(choice.data())
            self.prefs.SetFloat("SnapInterval",self.snap_interval)
            self.snap.setChecked(True)
            self.snap_changed()
        menu.deleteLater()

    def snap_changed(self,*args):
        if self.dragging and getattr(self,"last_drag",None):
            self.drag(*self.last_drag)

    def snap_note(self,mods):
        enabled=self.snap.isChecked() and not (mods & C.Qt.ShiftModifier)
        return "スナップ "+(f"{self.step():g} mm" if enabled else "OFF")

    def view_change(self,index):
        self.controls.remember()
        name=self.views.itemText(index)
        self.views.setCurrentIndex(0)
        if name=="全体表示":
            self.view.fitAll()
        elif name in VIEWS:
            getattr(self.view,VIEWS[name])()
        self.panel.refresh()

    def current(self):
        sel=self.panel.selection()
        return len(sel)==1 and sel[0].Object==self.obj and self.obj.Document==App.ActiveDocument

    def begin(self,grip,pos,mods=C.Qt.NoModifier):
        self.last_drag=None
        if grip in self.direct.buttons:
            self.direct.begin(grip,pos)
            return
        if self.dragging or not self.current() or self.obj.Document.HasPendingTransaction:
            return
        self.quantity=1
        self.copying=grip.moving and bool(mods & C.Qt.AltModifier)
        self.moving=self.obj
        self.dragging=grip
        self.update_keys()
        self.doc=self.obj.Document
        grip.origin=pos
        grip.setFocus()
        i=grip.axis
        self.base=App.Placement(self.obj.Placement)
        if grip in self.frame.buttons:
            self.frame.begin(self,grip)
        if grip==self.corner:
            self.start=(value(self.obj,"Length"),value(self.obj,"Width"))
        elif grip.moving:
            self.refs=anchors(self.obj.Shape.BoundBox,i)
            self.targets=targets(self.obj,i) if self.magnet.isChecked() else []
            self.neighbors=[o for o in self.doc.Objects if o!=self.obj and o.Visibility
                            and hasattr(o,"Shape") and not o.Shape.isNull() and o.Shape.Solids
                            and self.obj not in o.OutListRecursive and o not in self.obj.OutListRecursive]
            self.start=self.base.Base[i]
        elif grip not in self.frame.buttons:
            self.start=value(self.obj,grip.key)
        self.direction=grip.direction
        self.layout()

    def drag(self,pos,mods):
        self.last_drag=(pos,mods)
        grip=self.dragging
        if grip and grip.origin is not None:
            pos=grip.origin+(pos-grip.origin)*self.prefs.GetFloat("DragGain",1.)
        if not grip:
            return
        if self.direct.dragging:
            self.direct.drag(pos,mods)
            return
        try:
            if not self.current():
                self.finish(False)
                return
            diff=pos-grip.origin
            if not self.in_transaction:
                if diff.manhattanLength()<3:
                    return
                self.copying=self.copying or (grip.moving and bool(mods & C.Qt.AltModifier))
                self.doc.openTransaction("複製して移動" if self.copying else "移動" if grip.moving else "伸縮")
                self.in_transaction=True
                self.controls.tools.hide()
                self.panel.highlighting.clear()
                self.controls.ghost(self.obj.Shape)
                if self.copying:
                    self.moving=self.doc.copyObject(self.obj,True)
                    self.copy_alpha=self.moving.ViewObject.Transparency
                    if self.controls.Ghost.isChecked():
                        self.moving.ViewObject.Transparency=55
                    self.neighbors.append(self.obj)
                    if self.magnet.isChecked():
                        self.targets.extend((v,self.obj.Label+" 端") for v in (self.refs[0],self.refs[2]))
            fine=mods & C.Qt.ShiftModifier
            step=self.step() if self.snap.isChecked() and not fine else 0
            label=""
            if grip in self.frame.buttons:
                text=self.frame.drag(self,grip,diff,fine,step)
            elif grip==self.corner:
                (ax,ay),(bx,by)=self.direction
                det=ax*by-ay*bx
                x,y=diff.x(),diff.y()
                for key,old,increment in zip(("Length","Width"),self.start,((by*x-bx*y)/det,(ax*y-ay*x)/det)):
                    assign(self.obj,key,rounded(old+increment*(.1 if fine else 1),step))
                text=f"横幅 {self.obj.Length.Value:.2f} × 奥行 {self.obj.Width.Value:.2f} mm"
            else:
                dx,dy=self.direction
                scale=dx*dx+dy*dy
                delta=(diff.x()*dx+diff.y()*dy)/scale*(.1 if fine else 1)
            if grip in self.frame.buttons:
                pass
            elif grip.moving:
                delta,label=movement(delta,self.refs,[] if fine else self.targets,step,min(5,self.prefs.GetInt("MagnetPx",7)/math.sqrt(scale)))
                pose=App.Placement(self.base)
                pose.Base=self.base.Base+AXES[grip.axis]*delta
                self.moving.Placement=pose
                text=("複製  " if self.copying else "")+f"{'XYZ'[grip.axis]}  {self.start+delta:.2f} mm   Δ {delta:+.2f}"
            elif grip!=self.corner:
                x=self.start+delta*(2 if grip.key=="Radius" else 1)
                x=rounded(x,step)
                assign(self.obj,grip.key,x)
                text=f"{NAMES[grip.key]}  {x:.2f} mm"
            self.doc.recompute()
            if grip.moving:
                text+=self.guides.display(self,self.moving,grip.axis,project,label)
                if self.copying:
                    text+=f"  ×{self.quantity}（ホイール）"
            self.live.setText(text+("  ·  "+label if label else "")+"  ·  "+self.snap_note(mods))
            self.live.adjustSize()
            self.live.move(self.bar.x(),self.bar.geometry().bottom()+6)
            self.live.show()
            self.live.raise_()
            self.layout()
            if self.panel.measurements.root is not None:
                self.panel.measurements.position(self.view,self.obj)
        except Exception as exc:
            self.finish(False)
            self.message(str(exc))

    def message(self,text):
        self.controls.notice(text,undo="Ctrl+Z" in text,warning="できません" in text or "確認" in text)

    def finish(self,commit):
        if self.direct.dragging:
            self.direct.finish(commit)
            return
        grip=self.dragging
        if not grip:
            return
        self.controls.clear()
        self.dragging=grip.origin=None
        self.update_keys()
        self.live.hide()
        self.guides.hide()
        if self.in_transaction:
            self.in_transaction=False
            try:
                if commit and self.current():
                    if self.copying:
                        self.moving.ViewObject.Transparency=self.copy_alpha
                    valid(self.moving)
                    if self.copying and (self.moving.Placement.Base-self.base.Base).Length<1e-6:
                        raise ValueError("元の部品と重なっています。離れた位置で複製してください。")
                    delta=self.moving.Placement.Base-self.base.Base
                    if self.copying and self.quantity>1:
                        from printcad_tools import pattern
                        extra=pattern(self.moving,False,self.quantity,*tuple(delta))
                        self.doc.recompute()
                        for obj in extra:
                            valid(obj)
                        self.moving=extra[-1]
                    self.doc.commitTransaction()
                    if grip.moving and delta.Length>1e-6:
                        self.controls.repeat=(self.doc,delta)
                    if self.copying:
                        Gui.Selection.clearSelection()
                        Gui.Selection.addSelection(self.moving)
                    self.message("確定しました。Ctrl+Z で戻せます。")
                else:
                    self.doc.abortTransaction()
            except Exception as exc:
                try:
                    self.doc.abortTransaction()
                except Exception:
                    pass
                self.message(str(exc))
        if not self.closed and self.current():
            self.layout()

    def number(self,grip):
        if grip in self.direct.buttons:
            self.direct.number(grip)
            return
        if not self.current():
            return
        obj=self.obj
        if grip==self.corner or grip in self.frame.buttons:
            self.finish(False)
            self.open_properties()
            return
        key="XYZ"[grip.axis] if grip.moving else grip.key
        copying=self.dragging==grip and self.copying
        old=(self.moving if copying else obj).Placement.Base[grip.axis] if grip.moving else value(obj,key)
        self.finish(False)
        x,ok=Q.QInputDialog.getDouble(self.panel,"位置" if grip.moving else "寸法",NAMES.get(key,key)+" (mm)",old,-100000 if grip.moving else .01,100000,3)
        if ok and obj==self.obj and self.current():
            if copying:
                doc=obj.Document
                if abs(x-obj.Placement.Base[grip.axis])<1e-6:
                    return
                doc.openTransaction("複製して移動")
                try:
                    clone=doc.copyObject(obj,True)
                    M.shift(clone,AXES[grip.axis]*(x-obj.Placement.Base[grip.axis]))
                    doc.recompute()
                    valid(clone)
                    doc.commitTransaction()
                except Exception as exc:
                    doc.abortTransaction()
                    self.message(str(exc))
                    return
                Gui.Selection.clearSelection()
                Gui.Selection.addSelection(clone)
            else:
                self.apply({key:x})

    def edge_selection(self):
        return (self.obj is not None and self.handles.isChecked() and self.signature
                and bool(self.signature[2]) and all(k.startswith("Edge") for k in self.signature[2]))

    def layout(self):
        if self.controls.focused:
            return
        if self.dragging:
            for button in self.grips+self.frame.buttons+self.direct.buttons+[self.direct.parallel]:
                if button!=self.dragging:
                    button.hide()
            return
        from printcad_interaction import place
        for b in self.frame.buttons:
            if b!=self.dragging:
                b.hide()
        if hasattr(self,"marker"):
            self.position_center()
        if self.direct.dragging:
            return
        if not self.handles.isChecked() or not self.area:
            for g in self.grips:
                g.hide()
            self.direct.hide()
            return
        occupied=[self.bar.geometry(),self.panel.gridBox.geometry(),self.controls.strip.geometry()]
        if self.controls.history.isVisible():
            occupied.append(self.controls.history.geometry())
        if self.controls.tools.isVisible():
            occupied.append(self.controls.tools.geometry())
        offset=self.area.mapTo(self.main,C.QPoint())
        screen=C.QRect(offset,self.area.size()).adjusted(3,3,-3,-3)
        self.direct.layout(occupied,offset,screen)
        if not self.obj or self.edge_selection():
            for g in self.grips:
                g.hide()
            return
        obj=self.obj
        center=obj.Shape.BoundBox.Center
        keys=M.dims.get(obj.TypeId,())
        framed=self.controls.Frame.isChecked() and not self.signature[2]
        if framed:
            self.frame.layout(self,offset,screen,occupied)
        for g in self.grips:
            if framed and (g==self.corner or (g.axis<2 and (g.moving or obj.TypeId=="Part::Box"))):
                g.hide()
                continue
            i=g.axis
            if g==self.corner:
                if obj.TypeId!="Part::Box" or not all(editable(obj,k) for k in ("Length","Width")):
                    g.hide()
                    continue
                anchor=obj.Placement.multVec(V(obj.Length.Value,obj.Width.Value,obj.Height.Value))
                p=project(self.view,self.area,anchor)
                axes=[]
                for axis in AXES[:2]:
                    q=project(self.view,self.area,anchor+obj.Placement.Rotation.multVec(axis)*10)-p
                    axes.append((q.x()/10,q.y()/10))
                (ax,ay),(bx,by)=axes
                if abs(ax*by-ay*bx)<.05:
                    g.hide()
                    continue
                g.direction=axes
                text="↗"
            elif g.moving:
                if not editable(obj,"Placement"):
                    g.hide()
                    continue
                anchor=V(center)
                anchor[i]=bounds(obj.Shape.BoundBox,i)[0]
                direction=AXES[i]
                text="XYZ"[i]
            else:
                if i>=len(keys) or not editable(obj,keys[i]):
                    g.hide()
                    continue
                g.key=keys[i]
                idx=0 if g.key=="Radius" else 2 if g.key=="Height" else i
                direction=obj.Placement.Rotation.multVec(AXES[idx])
                length=value(obj,g.key)
                anchor=center+direction*(length*.5)
                text=f"{NAMES[g.key]} {length:g}"
                if g.key=="Height":
                    text="↕ "+text
                    g.setStyleSheet("QPushButton{font:bold 12px 'Yu Gothic UI';color:white;background:#225fa5;border:1px solid white;border-radius:10px;padding:2px 5px;} QPushButton:hover{background:#174374;}")
            p=project(self.view,self.area,anchor)
            if g!=self.corner:
                dp=project(self.view,self.area,anchor+direction*10)-p
                if g.moving:
                    g.direction,depth=move_direction(self.view,self.area,anchor,i,dp)
                    g.orient(depth)
                else:
                    if dp.manhattanLength()<2:
                        dp=C.QPoint(10,0)
                    g.direction=(dp.x()/10,dp.y()/10)
            g.setText(text)
            pad=4*(self.prefs.GetInt("GripSize",1)-1)
            g.setFixedSize((22 if g==self.corner else 50 if g.moving else g.fontMetrics().horizontalAdvance(text)+20)+pad,25+pad)
            rect=C.QRect(C.QPoint(),g.size())
            rect.moveCenter(offset+p)
            rect.moveLeft(max(screen.left(),min(rect.left(),screen.right()-rect.width())))
            rect.moveTop(max(screen.top(),min(rect.top(),screen.bottom()-rect.height())))
            mid=project(self.view,self.area,center)
            if (mid-p).manhattanLength()<26:
                rect.translate((1 if p.x()>=mid.x() else -1)*(20+rect.width()//2),0)
            if not place(rect,screen,occupied):
                g.hide()
                continue
            g.setGeometry(rect)
            g.show()
            g.raise_()


    def make_properties(self):
        self.props=Q.QDockWidget("PrintCAD  /  プロパティ",self.main)
        self.props.setObjectName("PrintCADProperties")
        self.props.setMinimumWidth(292)
        self.props.setStyleSheet(D.STYLE)
        self.props.setFeatures(Q.QDockWidget.DockWidgetClosable)
        self.props.hide()
        area=Q.QScrollArea()
        area.setWidgetResizable(True)
        self.props.setWidget(area)
        page,col=D.frame("surface",pad=12)
        area.setWidget(page)
        self.name=D.label("立体を選択してください","heading")
        self.name.setWordWrap(True)
        col.addWidget(self.name)
        self.summary=D.label("")
        self.summary.setWordWrap(True)
        col.addWidget(self.summary)
        self.mass_toggle=D.button("重量と重心")
        self.mass_toggle.setCheckable(True)
        self.mass_toggle.setChecked(self.prefs.GetBool("MassExpanded",False))
        self.mass_toggle.setAutoDefault(False)
        col.addWidget(self.mass_toggle)
        self.mass_panel=Q.QWidget()
        details=Q.QVBoxLayout(self.mass_panel)
        details.setContentsMargins(0,0,0,0)
        col.addWidget(self.mass_panel)
        self.mass_key=None
        self.mass_data=None
        self.material=Q.QComboBox()
        for title,rho in (("PLA",1.24),("PETG",1.27),("ABS",1.04),("TPU",1.2),("密度を指定",0)):
            self.material.addItem(title,rho)
        self.material.setCurrentIndex(max(0,self.material.findText(self.prefs.GetString("MassMaterial","PLA"))))
        self.density=D.Measure()
        self.density.setDecimals(3)
        self.density.setRange(.001,100)
        self.density.setSuffix(" g/cm³")
        self.density.setValue(self.prefs.GetFloat("MassDensity",1.24))
        row=Q.QHBoxLayout()
        row.addWidget(self.material)
        row.addWidget(self.density)
        details.addLayout(row)
        self.mass_text=D.label("")
        self.mass_text.setWordWrap(True)
        details.addWidget(self.mass_text)
        self.show_center=Q.QCheckBox("重心を3D画面に表示")
        details.addWidget(self.show_center)
        self.mass_detail=D.button("質量特性の詳細を開く")
        self.mass_detail.setAutoDefault(False)
        self.mass_detail.clicked.connect(lambda *_:Gui.runCommand("Std_MassProperties"))
        self.mass_detail.setToolTip("FreeCADの標準機能を開きます。上の密度はPrintCAD内の試算専用です。")
        details.addWidget(self.mass_detail)
        self.marker=Q.QLabel("⊕",self.main)
        self.marker.setAlignment(C.Qt.AlignCenter)
        self.marker.setStyleSheet("background:#ffcb52;color:#322108;border:2px solid white;border-radius:13px;font: bold 18px;")
        self.marker.setFixedSize(26,26)
        self.marker.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.marker.hide()
        self.material.currentIndexChanged.connect(lambda *_:self.update_mass("material"))
        self.density.valueChanged.connect(self.update_mass)
        self.show_center.toggled.connect(self.position_center)
        self.mass_toggle.toggled.connect(self.expand_mass)
        self.expand_mass(self.mass_toggle.isChecked())
        self.fields={}
        for title,keys in [("寸法   /   mm",list(NAMES)),("位置   /   mm　（配置の基点）","XYZ")]:
            col.addWidget(D.label(title,"subtitle"))
            for key in keys:
                row,layout=D.frame("surface",Q.QHBoxLayout,pad=0)
                layout.addWidget(D.label(NAMES.get(key,key),"subtitle"))
                field=D.Measure()
                field.setDecimals(3)
                field.setRange(-100000 if key in "XYZ" else 0 if key=="Clearance" else .01,100000)
                field.setMinimumWidth(125)
                field.setKeyboardTracking(False)
                field.setAccessibleName(NAMES.get(key,key))
                field.valueChanged.connect(lambda x,k=key:self.changed(k))
                layout.addWidget(field)
                col.addWidget(row)
                self.fields[key]=(row,field)
        self.pending=set()
        self.apply_btn=D.button("変更を適用","primary")
        self.apply_btn.clicked.connect(self.submit)
        col.addWidget(self.apply_btn)
        self.error=D.label("","warning")
        self.error.setWordWrap(True)
        col.addWidget(self.error)
        col.addWidget(D.label("表示   /   形状には影響しません","subtitle"))
        group=Q.QHBoxLayout()
        col.addLayout(group)
        self.glass=D.button("半透明")
        self.section=D.button("断面")
        for b in (self.glass,self.section):
            b.setCheckable(True)
            group.addWidget(b)
        self.glass.toggled.connect(self.transparency)
        self.section.toggled.connect(self.clip)
        self.cut_axis=Q.QComboBox()
        self.cut_axis.addItems(["X 方向","Y 方向","Z 方向"])
        self.cut_axis.setCurrentIndex(2)
        self.reverse=Q.QCheckBox("反対側を表示")
        self.slider=Q.QSlider(C.Qt.Horizontal)
        self.slider.setRange(0,100)
        self.slider.setValue(50)
        self.cut_text=D.label("")
        self.cut_axis.currentIndexChanged.connect(self.clip)
        self.slider.valueChanged.connect(self.clip)
        self.reverse.toggled.connect(self.clip)
        for w in [self.cut_axis,self.reverse,self.slider,self.cut_text]:
            col.addWidget(w)
            w.hide()
        col.addStretch()
        self.props.visibilityChanged.connect(self.visibility)
        self.signature=None
        self.snapshot=None

    def visibility(self,on):
        if not on:
            self.marker.hide()
            self.clear_view()
            self.pending.clear()
            self.snapshot=None

    def open_properties(self):
        self.main.addDockWidget(C.Qt.RightDockWidgetArea,self.props)
        self.props.show()
        self.props.raise_()
        self.main.resizeDocks([self.props],[306],C.Qt.Horizontal)
        self.panel.refresh()

    def changed(self,key):
        self.pending.add(key)
        self.apply_btn.setEnabled(bool(self.pending))

    def submit(self):
        self.apply({k:self.fields[k][1].value() for k in self.pending})

    def apply(self,values):
        obj=self.obj
        if not values or not self.current() or obj.Document.HasPendingTransaction:
            return
        doc=obj.Document
        owner,keys=source(obj)
        doc.openTransaction("プロパティ変更")
        try:
            import printcad_finish as F
            linked=owner!=obj and keys!=CASE and any(k in keys for k in values)
            saved=F.snapshot(F.chain(obj)[1]) if linked else []
            base=V(obj.Placement.Base)
            for k,x in values.items():
                if k in "XYZ" and editable(obj,"Placement"):
                    base["XYZ".index(k)]=x
                elif k in keys and editable(owner,k):
                    assign(owner,k,x)
                else:
                    raise ValueError("式で決まる値は元の形状で変更してください。")
            if saved:
                F.replay(doc,saved)
            if keys==CASE:
                check_case(owner)
            if any(k in values for k in "XYZ"):
                pos=obj.Placement
                pos.Base=base
                obj.Placement=pos
            doc.recompute()
            valid(obj)
            if keys==CASE:
                for part in owner.InListRecursive:
                    if hasattr(part,"Shape") and part.Visibility:
                        valid(part)
            doc.commitTransaction()
        except Exception as exc:
            doc.abortTransaction()
            self.message(str(exc))
            self.error.setText(str(exc))
            return False
        self.pending.clear()
        self.snapshot=None
        self.error.clear()
        self.panel.refresh()
        return True

    def expand_mass(self,on):
        self.prefs.SetBool("MassExpanded",on)
        self.mass_panel.setVisible(on)
        self.mass_toggle.setText(("▾ " if on else "▸ ")+"重量と重心")
        if on and self.props.isVisible():
            self.update_mass()
        else:
            self.marker.hide()

    def position_center(self,*args):
        if not (self.area and self.mass_panel.isVisible() and self.show_center.isChecked() and self.mass_data):
            self.marker.hide()
            return
        point=project(self.view,self.area,self.mass_data[2])
        self.marker.move(self.area.mapTo(self.main,point)-C.QPoint(13,13))
        self.marker.setVisible(self.area.rect().contains(point))
        self.marker.raise_()

    def update_mass(self,*args):
        rho=self.material.currentData()
        self.density.setEnabled(not rho)
        if rho:
            self.density.blockSignals(True)
            self.density.setValue(rho)
            self.density.blockSignals(False)
        elif args and args[0]=="material":
            self.density.setValue(self.prefs.GetFloat("MassDensity",1.24))
        if args:
            self.prefs.SetString("MassMaterial",self.material.currentText())
            if not rho:
                self.prefs.SetFloat("MassDensity",self.density.value())
        shape=self.obj.Shape if self.obj and hasattr(self.obj,"Shape") else None
        rho=self.density.value()
        if shape is None or shape.isNull():
            self.mass_key=self.mass_data=None
        elif not self.mass_key or self.mass_key[0]!=rho or not shape.isSame(self.mass_key[1]):
            self.mass_key=(rho,shape)
            self.mass_data=mass_properties(shape,rho)
        self.show_center.setEnabled(bool(self.mass_data))
        self.mass_detail.setEnabled(bool(self.mass_data))
        if self.mass_data:
            vol,mass,c=self.mass_data
            self.mass_text.setText(f"体積 {vol:.2f} cm³　中実 約 {mass:.2f} g\n重心 XYZ  {c.x:.2f}, {c.y:.2f}, {c.z:.2f} mm\n均一な密度で計算。充填率は含みません。")
        else:
            self.mass_text.clear()
        self.position_center()

    def update_properties(self,label,ops):
        if not self.props.isVisible():
            return
        if self.mass_toggle.isChecked():
            self.update_mass()
        obj=self.obj
        self.name.setText(label+"  ·  "+obj.Label if obj else label)
        owner,keys=source(obj) if obj else (None,())
        values={k:value(owner,k) for k in keys}
        if obj:
            values.update(zip("XYZ",obj.Placement.Base))
            values["_locked"]=bool(getattr(obj,"PrintCADFixed",False))
            b=obj.Shape.BoundBox
            self.summary.setText(("元形状と穴が連動  ·  " if keys and owner!=obj and keys!=CASE else "")+f"外寸  {b.XLength:.2f} × {b.YLength:.2f} × {b.ZLength:.2f} mm"+
                                 ("\nケースと蓋の寸法は連動します。" if keys==CASE else ""))
        else:
            self.summary.setText("寸法と位置を編集するには立体を1つ選びます。")
        for button in (self.glass,self.section):
            button.setEnabled(bool(obj))
        if self.snapshot!=values:
            self.pending.clear()
            self.error.clear()
            self.snapshot=values
            for k,(row,field) in self.fields.items():
                row.setVisible(k in values)
                if k in values:
                    field.blockSignals(True)
                    field.setValue(values[k])
                    field.blockSignals(False)
                    field.setEnabled(editable(obj,"Placement") if k in "XYZ" else editable(owner,k))
            self.apply_btn.setEnabled(False)
            if self.section.isChecked():
                self.clip()

    def transparency(self,on):
        if self.translucent is not None:
            obj,original=self.translucent
            self.translucent=None
            try:
                if obj.ViewObject.Transparency==65:
                    obj.ViewObject.Transparency=original
            except (ReferenceError,RuntimeError,AttributeError):
                pass
        if on and self.obj:
            self.translucent=(self.obj,self.obj.ViewObject.Transparency)
            self.obj.ViewObject.Transparency=65

    def clip(self,*args):
        if self.plane is not None:
            if self.root.findChild(self.plane)>=0:
                self.root.removeChild(self.plane)
            self.plane=None
        on=self.section.isChecked() and self.obj is not None
        for w in [self.cut_axis,self.reverse,self.slider,self.cut_text]:
            w.setVisible(on)
        if not on:
            return
        i=self.cut_axis.currentIndex()
        a,b=bounds(self.obj.Shape.BoundBox,i)
        pos=a+(b-a)*self.slider.value()/100
        sign=1 if self.reverse.isChecked() else -1
        self.plane=coin.SoClipPlane()
        self.plane.plane.setValue(coin.SbPlane(coin.SbVec3f(*tuple(AXES[i]*sign)),float(pos*sign)))
        self.root.insertChild(self.plane,0)
        self.cut_text.setText(f"{'XYZ'[i]} = {pos:.2f} mm　·　ビュー全体を切断表示")

    def clear_view(self):
        self.direct.hide()
        self.glass.setChecked(False)
        self.section.setChecked(False)

    def update(self,view,sel,label,ops):
        mdi=self.main.findChild(Q.QMdiArea)
        sub=mdi.activeSubWindow() if mdi else None
        self.area=sub.widget() if sub else None
        if not hasattr(view,"getSceneGraph") or not self.area or not self.area.isVisible() or not self.area.inherits("Gui::View3DInventor"):
            self.area=None
        root=view.getSceneGraph() if self.area else None
        obj=sel[0].Object if len(sel)==1 and self.area else None
        signature=(root,obj,tuple(sel[0].SubElementNames) if obj else ())
        if self.signature!=signature:
            self.finish(False)
            self.clear_view()
            self.snapshot=None
            self.pending.clear()
            self.signature=signature
        self.view,self.obj,self.root=view,obj,root
        self.snap.setToolTip(f"寸法・移動を {self.step():g} mm 刻みにします。ドラッグ中は S で切替、右クリックで間隔を変更。Shiftで一時解除・微調整。")
        self.bar.setVisible(bool(self.area))
        if self.area:
            self.update_keys()
            self.bar.move(self.area.mapTo(self.main,C.QPoint(9,8)))
            self.bar.raise_()
        self.controls.update(sel,ops)
        self.layout()
        self.update_properties(label,ops)

    def close(self):
        self.closed=True
        self.finish(False)
        self.clear_view()
        self.controls.close()
        self.direct.close()
        self.main.removeDockWidget(self.props)
        for w in self.grips+self.frame.buttons+[self.bar,self.live,self.props,self.guides,self.marker]:
            w.hide()
            w.deleteLater()

