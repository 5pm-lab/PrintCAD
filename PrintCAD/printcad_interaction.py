"""Transient controls for the active PrintCAD viewport."""
import math
import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
import printcad_design as D
from printcad_design import C,Q

def rail(panel,base):
    panel.full=base
    panel.rail=Q.QWidget(panel)
    column=Q.QVBoxLayout(panel.rail)
    column.setContentsMargins(4,6,4,4)
    panel.rail.hide()
    title=panel.titleBarWidget()
    pin=Q.QPushButton("固定",title)
    pin.setCheckable(True)
    pin.setChecked(True)
    pin.setToolTip("固定を解除すると操作後にメニューを収納")
    panel.pin=pin
    fold=Q.QPushButton("«",title)
    fold.setToolTip("メニューを収納")
    for b in (pin,fold):
        b.setStyleSheet("padding:2px;min-width:22px;font-size:12px")
        title.layout().addWidget(b)
    def toggle(small,tab=None):
        if panel.widget()==(panel.rail if small else base):
            return
        if small:
            panel.fullWidth=max(316,panel.width())
        previous=panel.widget()
        previous.hide()
        previous.setParent(None)
        panel.setWidget(panel.rail if small else base)
        previous.setParent(panel)
        previous.hide()
        title.setVisible(not small)
        panel.setMinimumWidth(52 if small else 316)
        panel.setMaximumWidth(52 if small else 16777215)
        panel.widget().show()
        Gui.getMainWindow().resizeDocks([panel],[52 if small else panel.fullWidth],C.Qt.Horizontal)
        if tab:
            panel.switch(tab)
    panel.fold=lambda:toggle(True)
    fold.clicked.connect(lambda:toggle(True))
    for name,key in zip(["展開",*panel.nav],["cube","四角柱","角丸","位置合わせ","ケースと蓋","貫通穴","STL出力","定規"]):
        b=Q.QToolButton()
        b.setFixedSize(42,40)
        b.setToolTip(name)
        b.setAccessibleName(name)
        if name=="展開":
            b.setText("»")
        else:
            b.setIcon(D.icon(key))
            b.setIconSize(C.QSize(23,23))
        b.clicked.connect(lambda checked=False,k=name:toggle(False,None if k=="展開" else k))
        column.addWidget(b)
    column.addStretch()

class EdgePicker:
    """Measure projected distances on the front face in logical viewport pixels."""
    def __init__(self,controls):
        from printcad_view import SelectionColor
        self.controls=controls
        self.e=controls.e
        self.mark=SelectionColor()
        self.measure=Q.QLabel(self.e.main)
        self.measure.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.measure.setStyleSheet("background:#15374b;color:white;border-radius:5px;padding:4px 8px")
        self.measure.hide()
        self.pending=None
        self.cache={}
        self.options=[]
        self.cycle=None
        self.key=None
        self.timer=C.QTimer(controls)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.preview)

    def clear(self,*args):
        self.measure.hide()
        self.timer.stop()
        self.options=[]
        self.cycle=None
        self.mark.clear()

    def preview(self):
        e=self.e
        if e.closed or not e.area or e.dragging or not e.panel.timer.isActive() or Q.QApplication.activeModalWidget():
            self.clear()
            return
        try:
            hit=self.nearest(self.pos)
            if self.cycle in self.options:
                hit=self.cycle
            if hit:
                self.mark.update(e.view,[],hit)
                import Part
                edge=hit[0].Shape.getElement(hit[1])
                text=f"長さ  {edge.Length:.3f} mm"
                if isinstance(edge.Curve,Part.Circle):
                    text=f"直径  {edge.Curve.Radius*2:.3f} mm  ·  "+text
                self.measure.setText(text)
                self.measure.adjustSize()
                x=min(self.pos.x()+16,e.area.width()-self.measure.width()-4)
                self.measure.move(e.area.mapTo(e.main,C.QPoint(max(0,x),max(4,self.pos.y()-38))))
                self.measure.show()
                self.measure.raise_()
            else:
                self.measure.hide()
                self.mark.clear()
        except (RuntimeError,ValueError,AttributeError,ReferenceError):
            self.clear()

    def edges(self,obj,name):
        shape=obj.Shape
        key=(obj,shape.hashCode())
        if self.key!=key:
            self.key=key
            self.document=App.ActiveDocument
            self.cache={}
            self.projected={}
            self.index={edge.hashCode():i for i,edge in enumerate(shape.Edges,1)}
        if name not in self.cache:
            import Part
            lines=[]
            for edge in shape.getElement(name).Edges:
                i=self.index.get(edge.hashCode())
                if not i or edge.Length<1e-7:
                    continue
                pts=edge.discretize(Number=2 if isinstance(edge.Curve,Part.Line) else 65)
                lines.append(("Edge"+str(i),pts))
            if len(self.cache)>=32:
                self.cache.clear()
            self.cache[name]=lines
        return self.cache[name]

    def nearest(self,pos):
        self.options=[]
        e=self.e
        mode=self.controls.mode.currentIndex()
        if mode not in (0,3):
            return
        radius=(4,8,12)[max(0,min(2,e.prefs.GetInt("EdgePickWidth",1)))]
        hits=self.controls.hits(pos,0)
        if hits and hits[0][1].startswith("Vertex") and not mode:
            return
        if not hits:
            # Sample around empty space only, to include the outside of silhouettes.
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(.71,.71),(-.71,.71),(.71,-.71),(-.71,-.71)):
                q=pos+C.QPoint(round(radius*dx),round(radius*dy))
                if e.area.rect().contains(q):
                    found=self.controls.hits(q,0)
                    if found:
                        hits=found
                        break
        if not hits:
            return
        obj,name=hits[0]
        if name.startswith("Vertex"):
            return next(((o,n) for o,n in hits if o==obj and n.startswith("Edge")),None)
        if not name.startswith(("Face","Edge")):
            return
        width,height=e.view.getSize()
        sx,sy=e.area.width()/max(width,1),e.area.height()/max(height,1)
        near=[]
        lines=self.edges(obj,name)
        cam=e.view.getCameraNode()
        key=(tuple(cam.orientation.getValue().getValue()),tuple(cam.position.getValue().getValue()),
             (cam.height if hasattr(cam,"height") else cam.heightAngle).getValue(),width,height,sx,sy)
        if getattr(self,"camera_key",None)!=key or len(self.projected)>=16:
            self.camera_key=key
            self.projected={}
        if name not in self.projected:
            projected=[]
            for edge,points in lines:
                pixels=[complex(x*sx,(height-y)*sy) for x,y in map(e.view.getPointOnScreen,points)]
                if len(pixels)<2:
                    continue
                xs,ys=zip(*[(p.real,p.imag) for p in pixels])
                projected.append((edge,pixels,min(xs),max(xs),min(ys),max(ys)))
            self.projected[name]=projected
        cursor=complex(pos.x(),pos.y())
        margin=radius*2.5
        for edge,pts,left,right,top,bottom in self.projected[name]:
            if not (left-margin<=cursor.real<=right+margin and top-margin<=cursor.imag<=bottom+margin):
                continue
            best=math.inf
            prev=None
            for point in pts:
                p=point-cursor
                if prev is not None:
                    d=p-prev
                    if abs(d)>1e-8:
                        q=prev+d*max(0,min(1,(-prev/d).real))
                        if abs(q)<best:
                            best,offset=abs(q),q
                prev=p
            if best<=radius*2.5:
                near.append((best,edge,offset))
        if not near:
            return
        near.sort(key=lambda item:item[0])
        distance,edge,offset=near[0]
        if distance>radius:
            return
        if not mode and distance>1:
            # Preserve the central band between opposing projected boundaries.
            if any(other<distance*2 and (offset.conjugate()*v).real<-.55*distance*other for other,_,v in near[1:]):
                return
        self.options=[(obj,n) for distance,n,_ in near if distance<=radius]
        return obj,edge

    def select(self,hit,chain=False,ctrl=False):
        obj,name=hit
        edge_mode=self.controls.mode.currentIndex()==3
        selected=Gui.Selection.getSelectionEx()
        if not chain and any(s.Object==obj and name in s.SubElementNames for s in selected):
            Gui.Selection.removeSelection(obj,name)
            self.clear()
            return
        if (not ctrl and not edge_mode) or (edge_mode and any(s.Object!=obj or not s.SubElementNames or
                any(not n.startswith("Edge") for n in s.SubElementNames) for s in selected)):
            Gui.Selection.clearSelection()
        current={n for s in Gui.Selection.getSelectionEx() if s.Object==obj for n in s.SubElementNames}
        if chain:
            from printcad_finish import tangent_chain
            for i in tangent_chain(obj.Shape,[int(name[4:])]):
                n="Edge"+str(i)
                if n not in current:
                    Gui.Selection.addSelection(obj,n)
        elif name in current:
            Gui.Selection.removeSelection(obj,name)
        else:
            Gui.Selection.addSelection(obj,name)
        self.clear()

    def event(self,w,event):
        e=self.e
        t=event.type()
        if (t in (C.QEvent.ShortcutOverride,C.QEvent.KeyPress) and event.key()==C.Qt.Key_Tab
                and event.modifiers()==C.Qt.NoModifier and len(self.options)>1 and not e.dragging
                and self.controls.mode.currentIndex()==3 and not Q.QApplication.activeModalWidget()
                and e.area and isinstance(w,Q.QWidget) and (w==e.area or e.area.isAncestorOf(w))):
            event.accept()
            if t==C.QEvent.KeyPress:
                i=(self.options.index(self.cycle) if self.cycle in self.options else 0)+1
                self.cycle=self.options[i%len(self.options)]
                self.preview()
                e.main.statusBar().showMessage(f"辺の候補 {i%len(self.options)+1} / {len(self.options)}　クリックで選択",2500)
            return True
        if t not in (C.QEvent.MouseMove,C.QEvent.MouseButtonPress,C.QEvent.MouseButtonRelease,
                     C.QEvent.MouseButtonDblClick,C.QEvent.Leave,C.QEvent.Wheel,C.QEvent.ApplicationDeactivate,C.QEvent.KeyPress):
            return False
        if t==C.QEvent.ApplicationDeactivate or (t==C.QEvent.KeyPress and event.key()==C.Qt.Key_Escape):
            self.pending=None
            self.clear()
            return False
        if t==C.QEvent.KeyPress:
            return False
        if self.pending and t in (C.QEvent.MouseMove,C.QEvent.MouseButtonRelease):
            hit,start,mods=self.pending
            if t==C.QEvent.MouseButtonRelease:
                self.pending=None
                if event.button()==C.Qt.LeftButton:
                    self.select(hit,ctrl=bool(mods & C.Qt.ControlModifier))
                return True
            if not event.buttons() & C.Qt.LeftButton:
                self.pending=None
                return False
            now=event.globalPosition().toPoint()
            if (now-start).manhattanLength()>=4:
                self.pending=None
                action="chamfer" if mods & C.Qt.ShiftModifier else "round"
                grip=next((b for b in e.direct.buttons if b.isVisible() and getattr(b,"action",None)==action),None)
                if grip and e.handles.isChecked() and e.prefs.GetBool("SurfaceDrag",True):
                    e.begin(grip,start)
                    if e.dragging:
                        self.controls.gesture=("edit",start,C.Qt.LeftButton)
                        e.drag(now,event.modifiers())
            return True
        if not e.area or not isinstance(w,Q.QWidget) or not (w==e.area or e.area.isAncestorOf(w)):
            return False
        if t in (C.QEvent.Leave,C.QEvent.Wheel):
            self.clear()
            return False
        mode=self.controls.mode.currentIndex()
        if mode not in (0,3) or e.dragging or self.controls.gesture or not e.panel.timer.isActive() or Q.QApplication.activeModalWidget():
            return False
        if t==C.QEvent.MouseMove:
            if event.buttons()==C.Qt.NoButton:
                newpos=e.area.mapFromGlobal(event.globalPosition().toPoint())
                if self.cycle and (newpos-self.pos).manhattanLength()>3:
                    self.cycle=None
                self.pos=newpos
                if not self.timer.isActive():
                    self.timer.start(30)
            else:
                self.clear()
            return False
        if t not in (C.QEvent.MouseButtonPress,C.QEvent.MouseButtonDblClick) or event.button()!=C.Qt.LeftButton or event.modifiers() & C.Qt.AltModifier:
            return False
        cycle=self.cycle
        self.clear()
        start=event.globalPosition().toPoint()
        pos=e.area.mapFromGlobal(start)
        hit=self.nearest(pos)
        if cycle and cycle in self.options and (self.pos-pos).manhattanLength()<=3:
            hit=cycle
        self.options=[]
        if not hit:
            if mode:
                if not self.controls.hits(pos,0):
                    Gui.Selection.clearSelection()
                return True
            return False
        ctrl=bool(event.modifiers() & C.Qt.ControlModifier)
        if not mode and not ctrl and e.obj==hit[0] and e.direct.feature and e.direct.feature.kind=="hole":
            if any(hit[0].Shape.getElement(hit[1]).isSame(edge) for edge in e.direct.feature.sub.Edges):
                return False
        if t==C.QEvent.MouseButtonDblClick:
            self.pending=None
            self.select(hit,True,ctrl)
        elif e.obj==hit[0] and e.signature and hit[1] in e.signature[2] and not ctrl:
            self.pending=(hit,start,event.modifiers())
        else:
            self.select(hit,ctrl=ctrl)
        return True


class Controls(C.QObject):
    def __init__(self,e):
        super().__init__(e.main)
        self.e=e
        self.focused=False
        self.repeat=None
        self.face_key=None
        self.exit_button=Q.QPushButton("集中モードを終了  Shift+Space",e.main)
        self.exit_button.clicked.connect(lambda:self.focus(False))
        self.exit_button.hide()
        self.gesture=None
        self.layer=None
        self.last=None
        self.cache=None
        self.history=Q.QListWidget(e.main)
        self.history.setObjectName("historyRibbon")
        self.history.setFlow(Q.QListView.LeftToRight)
        self.history.setWrapping(False)
        self.history.setMouseTracking(True)
        self.history.setSpacing(2)
        self.history.setHorizontalScrollMode(Q.QAbstractItemView.ScrollPerPixel)
        self.history.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.history.setStyleSheet("QListWidget{background:white;color:#183448;border:1px solid #acc4d2;border-radius:8px;padding:2px} QListWidget::item{background:#e4f2f1;color:#11534d;padding:4px 10px;border-radius:5px} QListWidget::item:hover,QListWidget::item:selected{background:#0b7167;color:white}")
        self.history.itemDoubleClicked.connect(self.edit_step)
        self.history.itemEntered.connect(self.hover_step)
        self.history.setToolTip("ポイントで加工箇所を表示・ダブルクリックで編集・右クリックで一時停止")
        self.history.setContextMenuPolicy(C.Qt.CustomContextMenu)
        self.history.customContextMenuRequested.connect(self.pause_menu)
        self.camera=None
        self.operation=None
        self.history.hide()
        self.history_key=None
        self.hovering=False
        self.tools=Q.QFrame(e.main)
        self.tools.setObjectName("contextTools")
        self.tools.setStyleSheet("""#contextTools{background:rgba(255,255,255,248);border:1px solid #afc5d1;border-radius:12px}
            QToolButton{color:#184353;background:transparent;border:none;padding:6px 8px;font:600 13px 'Yu Gothic UI'}
            QToolButton:hover{background:#c6ede7;border-radius:6px}
            QMenu{background:white;color:#163349;border:1px solid #abc1ce}
            QMenu::item{padding:7px 24px}
            QMenu::item:selected{background:#08675d;color:white}
            QToolButton::menu-indicator{width:0}""")
        D.shadow(self.tools)
        self.row=Q.QHBoxLayout(self.tools)
        self.row.setContentsMargins(6,4,6,4)
        self.row.setSpacing(3)
        self.tools.hide()
        self.strip=Q.QFrame(e.main)
        self.strip.setStyleSheet("QFrame{background:#f1f5f8;border-radius:8px} QComboBox QAbstractItemView{background:white;color:#15354b;selection-background-color:#09695f;selection-color:white} QComboBox,QToolButton{color:#174553;background:white;padding:3px;border:1px solid #b2c8cf;border-radius:4px}")
        r=Q.QHBoxLayout(self.strip)
        r.setContentsMargins(4,3,4,3)
        self.mode=Q.QComboBox()
        self.mode.addItems(["自動","立体","面","辺","頂点"])
        self.edges=EdgePicker(self)
        self.mode.currentIndexChanged.connect(self.edges.clear)
        self.mode.setToolTip("面モードは近くの細い面を優先。辺モードではクリックで追加・解除、ダブルクリックで滑らかにつながる辺を選択。近い辺はTabで切替。ほかのモードではCtrlで追加、Alt＋クリックで奥の候補を選択。")
        r.addWidget(self.mode)
        opts=Q.QToolButton()
        opts.setText("表示")
        menu=Q.QMenu(opts)
        opts.setMenu(menu)
        opts.setPopupMode(Q.QToolButton.InstantPopup)
        r.addWidget(opts)
        for name,key,default in [("外周ハンドル（オフでXYZ）","Frame",False),("選択ツールバー","Floating",True),("変更前を重ねる","Ghost",True)]:
            a=menu.addAction(name)
            a.setCheckable(True)
            a.setChecked(e.prefs.GetBool(key,default))
            a.toggled.connect(lambda on,k=key:e.prefs.SetBool(k,on))
            setattr(self,key,a)
        menu.addSeparator()
        menu.addAction("集中モード   Shift+Space").triggered.connect(lambda:self.focus(True))
        menu.addAction("同じ移動量で複製   Ctrl+D").triggered.connect(self.duplicate)
        menu.addAction("円形に複製…").triggered.connect(lambda:e.panel.run("円形複製") if e.obj else e.message("立体を1つ選択してください"))
        self.face_info=Q.QToolButton()
        self.face_info.setToolTip("面を正面から見る（平面のみ）")
        self.face_info.clicked.connect(self.face_view)
        r.addWidget(self.face_info)
        self.face_info.hide()
        self.dim=Q.QToolButton()
        self.dim.setText("透過")
        self.dim.setCheckable(True)
        self.dim.setToolTip("選択面を強調して周囲を一時的に透過")
        self.dim.toggled.connect(self.shade)
        r.addWidget(self.dim)
        self.dim.hide()
        self.layers=[]
        menu.addAction("操作と外観の設定…").triggered.connect(lambda *_:settings(e))
        self.batch=Q.QToolButton()
        self.batch.setText("辺を追加")
        choices=Q.QMenu(self.batch)
        self.batch.setMenu(choices)
        self.batch.setPopupMode(Q.QToolButton.InstantPopup)
        for i,title in enumerate(("同じ長さ","平行な直線","同じ高さの水平な辺")):
            choices.addAction(title).triggered.connect(lambda _,i=i:self.expand_edges(i))
        r.addWidget(self.batch)
        self.back_view=Q.QToolButton()
        self.back_view.setText("↶ 視点")
        self.back_view.setToolTip("直前の視点に戻す")
        self.back_view.clicked.connect(self.restore_camera)
        r.addWidget(self.back_view)
        self.pin=Q.QToolButton()
        self.pin.clicked.connect(self.lock)
        r.addWidget(self.pin)
        self.again=Q.QToolButton()
        self.again.clicked.connect(self.repeat_operation)
        r.addWidget(self.again)
        self.resume=Q.QToolButton()
        self.resume.setText("加工を戻す")
        self.resume.clicked.connect(lambda:self.pause(-1))
        r.addWidget(self.resume)
        self.timeline=Q.QToolButton()
        self.timeline.setText("履歴")
        self.timeline.setCheckable(True)
        self.timeline.setToolTip("下部に加工履歴を表示。ダブルクリックで編集、右クリックで一時停止")
        self.timeline.setChecked(e.prefs.GetBool("Timeline",False))
        self.timeline.toggled.connect(lambda on:e.prefs.SetBool("Timeline",on))
        r.addWidget(self.timeline)
        self.strip.adjustSize()
        self.strip.hide()
        self.toast=Q.QFrame(e.main)
        self.toast.hide()
        self.toast.setObjectName("notice")
        layout=Q.QHBoxLayout(self.toast)
        layout.setContentsMargins(12,6,10,6)
        self.info=Q.QLabel()
        self.info.setTextFormat(C.Qt.PlainText)
        layout.addWidget(self.info)
        self.back=Q.QPushButton("元に戻す")
        self.back.clicked.connect(self.undo)
        layout.addWidget(self.back)
        self.timeout=C.QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.toast.hide)
        Q.QApplication.instance().installEventFilter(self)

    def notice(self,text,warning=False,undo=False):
        e=self.e
        e.main.statusBar().showMessage(text,5500)
        if not e.area or e.closed:
            return
        self.record=(App.ActiveDocument,App.ActiveDocument.UndoCount) if undo and App.ActiveDocument else None
        self.back.setVisible(bool(self.record))
        self.info.setText(text)
        self.info.setMaximumWidth(max(140,min(450,e.area.width()-150)))
        self.info.setWordWrap(self.info.fontMetrics().horizontalAdvance(text)>self.info.maximumWidth())
        bg="#843b10" if warning else "#095d53" if undo else "#23465d"
        self.toast.setStyleSheet("QFrame#notice{background:"+bg+";border-radius:9px} QLabel,QPushButton{background:transparent;color:white;font:13px 'Yu Gothic UI'} QPushButton{border:1px solid white;border-radius:5px;padding:4px 8px} QPushButton:hover{background:#183449}")
        self.toast.adjustSize()
        self.toast.move(e.area.mapTo(e.main,C.QPoint(12,max(0,e.area.height()-self.toast.height()-64))))
        self.toast.show()
        self.toast.raise_()
        self.timeout.start(8000 if warning else 4000)

    def undo(self):
        self.toast.hide()
        doc=App.ActiveDocument
        if doc and self.record==(doc,doc.UndoCount) and not doc.HasPendingTransaction:
            self.e.panel.undo_last()

    def lock(self):
        e=self.e
        obj=e.obj
        if not obj or not e.current() or e.dragging or obj.Document.HasPendingTransaction:
            return
        doc=obj.Document
        doc.openTransaction("位置固定の切替")
        try:
            if "PrintCADFixed" not in obj.PropertiesList:
                obj.addProperty("App::PropertyBool","PrintCADFixed","PrintCAD")
            obj.PrintCADFixed=not obj.PrintCADFixed
            doc.recompute()
            doc.commitTransaction()
        except Exception as exc:
            doc.abortTransaction()
            return e.message(str(exc))
        e.snapshot=None
        e.panel.refresh()
        e.message("PrintCADでの位置を固定しました" if obj.PrintCADFixed else "固定を解除しました")

    def repeat_operation(self):
        panel=self.e.panel
        if self.operation and self.e.obj and self.e.current():
            panel.repeat_values=self.operation
            try:
                panel.run(self.operation[0])
            finally:
                panel.repeat_values=None

    def pause_menu(self,pos):
        item=self.history.itemAt(pos)
        if item:
            index=self.history.row(item)
            menu=Q.QMenu(self.history)
            menu.addAction("この加工を一時停止して比較")
            if menu.exec(self.history.viewport().mapToGlobal(pos)):
                self.pause(index)

    def pause(self,index):
        import printcad_finish as F
        e=self.e
        obj=e.obj
        if not obj or not e.current() or e.dragging or obj.Document.HasPendingTransaction:
            return
        doc=obj.Document
        self.clear()
        doc.openTransaction("加工の一時停止・復帰")
        try:
            if index<0:
                result=obj.PrintCADOriginal
                if not result or obj.InList or obj.TypeId!="Part::Feature" or not obj.Name.startswith("PrintCADComparison"):
                    raise ValueError("比較形状を参照する加工を先に解除してください。")
                doc.removeObject(obj.Name)
                result.Visibility=True
            else:
                result=F.pause_copy(doc,obj,index)
            doc.recompute()
            doc.commitTransaction()
        except Exception as exc:
            doc.abortTransaction()
            return e.message("加工を切り替えられません。"+str(exc))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(result)
        e.panel.refresh()

    def hover_step(self,item):
        e=self.e
        if e.dragging or not e.obj or not e.current():
            return
        import printcad_finish as F
        steps=F.chain(e.obj)[1]
        i=self.history.row(item)
        if 0<=i<len(steps):
            node=steps[i]
            try:
                before=node.Base.Shape.copy()
                before.Placement=node.Placement.multiply(before.Placement)
                removed=before.cut(node.Shape)
                for later in steps[i+1:]:
                    removed.Placement=later.Placement.multiply(removed.Placement)
                self.ghost(removed,(1.,.36,.05),True)
                self.hovering=True
            except Exception:
                self.clear()

    def edit_step(self,item):
        e=self.e
        if e.obj and not e.dragging and e.current():
            self.clear()
            e.panel.history_index=self.history.row(item)
            try:
                e.panel.run("加工履歴")
            finally:
                e.panel.history_index=None

    def show_history(self,ops):
        e=self.e
        available=bool(e.area and e.obj and "加工履歴" in ops)
        self.timeline.setVisible(available)
        self.strip.adjustSize()
        if not available or e.dragging or not self.timeline.isChecked():
            self.history.hide()
            return
        import printcad_finish as F
        steps=F.chain(e.obj)[1]
        key=[(s.Name,F.describe(s)) for s in steps]
        if key!=self.history_key:
            self.history_key=key
            self.history.clear()
            for i,(name,desc) in enumerate(key,1):
                self.history.addItem(f"{i}   {desc}")
        self.history.setFixedSize(max(100,e.area.width()-110),54)
        self.history.move(e.area.mapTo(e.main,C.QPoint(16,e.area.height()-62)))
        self.history.show()
        self.history.raise_()

    def apply_theme(self):
        e=self.e
        self.dark=D.is_dark()
        for name,btn in e.panel.buttons.items():
            btn.setIcon(D.icon(name))
        for widget in (e.panel,e.panel.full,e.panel.rail,e.bar,e.props,self.strip,self.tools,self.history):
            D.themed(widget,self.dark)
            for child in widget.findChildren(Q.QWidget):
                if child.styleSheet() and not isinstance(child,Q.QMenu):
                    D.themed(child,self.dark)
        e.panel.gridBox.update()
        self.cache=None

    def input_event(self,w,event):
        e=self.e
        t=event.type()
        if t in (C.QEvent.Leave,C.QEvent.Hide) and w==self.history and self.hovering:
            self.hovering=False
            if not e.dragging:
                self.clear()
        if t==C.QEvent.Show and getattr(self,"dark",False) and isinstance(w,Q.QDialog):
            if "QWidget {font:" in w.styleSheet() or type(w).__module__.startswith("printcad_"):
                D.themed(w,True)
                for child in w.findChildren(Q.QWidget):
                    if child.styleSheet():
                        D.themed(child,True)
        if t==C.QEvent.ShortcutOverride and e.dragging and (C.Qt.Key_0<=event.key()<=C.Qt.Key_9 or event.key() in (C.Qt.Key_Period,C.Qt.Key_Minus)):
            event.accept()
            return True
        if t not in (C.QEvent.MouseButtonPress,C.QEvent.MouseButtonRelease,C.QEvent.MouseMove,C.QEvent.Wheel,C.QEvent.KeyPress,C.QEvent.ApplicationDeactivate):
            return False
        if t==C.QEvent.ApplicationDeactivate:
            if self.gesture and e.dragging:
                e.finish(False)
            self.gesture=None
            return False
        if t==C.QEvent.KeyPress:
            first=chr(event.key()) if C.Qt.Key_0<=event.key()<=C.Qt.Key_9 else event.text()
            if e.dragging and first and first in "0123456789-." and not Q.QApplication.activeModalWidget():
                self.gesture=None
                def seed():
                    dlg=Q.QApplication.activeModalWidget()
                    if dlg:
                        if isinstance(dlg,Q.QInputDialog) and first.isdigit():
                            dlg.setDoubleValue(float(first))
                        field=dlg.findChild(Q.QLineEdit)
                        if field:
                            field.setFocus()
                            field.setText(first)
                            field.setCursorPosition(1)
                C.QTimer.singleShot(0,seed)
                e.number(e.dragging)
                return True
            if self.gesture and event.key()==C.Qt.Key_Escape:
                self.gesture=None
                e.finish(False)
                return True
            return False
        if not e.area or Q.QApplication.activeModalWidget():
            self.gesture=None
            return False
        pos=event.globalPosition().toPoint()
        if self.gesture:
            kind,start,button=self.gesture
            if t==C.QEvent.MouseButtonRelease:
                self.gesture=None
                if kind=="edit" and e.dragging:
                    e.finish(event.button()==button)
                return True
            if t!=C.QEvent.MouseMove:
                return False
            if not event.buttons() & button:
                self.gesture=None
                if kind=="edit":
                    e.finish(False)
                return False
            if kind=="edit":
                if e.dragging:
                    e.drag(pos,event.modifiers())
                else:
                    self.gesture=None
            else:
                self.navigate(kind,pos-start)
                self.gesture=(kind,pos,button)
            return True
        if t==C.QEvent.ShortcutOverride and e.dragging and (C.Qt.Key_0<=event.key()<=C.Qt.Key_9 or event.key() in (C.Qt.Key_Period,C.Qt.Key_Minus)):
            event.accept()
            return True
        if t not in (C.QEvent.MouseButtonPress,C.QEvent.Wheel) or not isinstance(w,Q.QWidget) or not (w==e.area or e.area.isAncestorOf(w)) or e.dragging or not e.panel.timer.isActive():
            return False
        if t==C.QEvent.Wheel:
            if e.prefs.GetBool("ReverseZoom",False) and event.angleDelta().y():
                (e.view.zoomOut if event.angleDelta().y()>0 else e.view.zoomIn)()
                return True
            return False
        if event.button() in (C.Qt.RightButton,C.Qt.MiddleButton) and event.modifiers()==C.Qt.AltModifier:
            mode=e.prefs.GetInt("Navigation",0)
            if mode:
                rotate=(event.button()==C.Qt.RightButton)==(mode==1)
                self.gesture=("rotate" if rotate else "pan",pos,event.button())
                return True
        if event.button()!=C.Qt.LeftButton or event.modifiers() & (C.Qt.AltModifier|C.Qt.ControlModifier) or not e.obj or not e.handles.isChecked() or not e.prefs.GetBool("SurfaceDrag",True):
            return False
        f=e.direct.feature
        if not f or f.obj!=e.obj or not f.actions or not e.signature[2]:
            return False
        hits=self.hits(e.area.mapFromGlobal(pos),0)
        if not hits or hits[0][0]!=e.obj:
            return False
        sub=hits[0][1]
        if sub not in f.names:
            if f.kind!="hole" or not sub.startswith("Edge") or not any(e.obj.Shape.getElement(sub).isSame(edge) for edge in f.sub.Edges):
                return False
        action=f.actions[0][0]
        if f.kind=="round" and event.modifiers() & C.Qt.ShiftModifier:
            action="chamfer"
        if f.kind=="hole":
            action="diameter"
        grip=next((b for b in e.direct.buttons if b.isVisible() and getattr(b,"action",None)==action),None)
        if grip:
            e.begin(grip,pos)
            if e.dragging:
                self.gesture=("edit",pos,event.button())
                return True
        return False

    def navigate(self,kind,delta):
        e=self.e
        cam=e.view.getCameraNode()
        rot=App.Rotation(*cam.orientation.getValue().getValue())
        distance=cam.focalDistance.getValue()
        pivot=App.Vector(*cam.position.getValue().getValue())+rot.multVec(App.Vector(0,0,-distance))
        rate=e.prefs.GetFloat("DragGain",1.)
        if kind=="rotate":
            rot=rot.multiply(App.Rotation(App.Vector(0,1,0),-delta.x()*.4*rate)).multiply(App.Rotation(App.Vector(1,0,0),-delta.y()*.4*rate))
            cam.orientation.setValue(*rot.Q)
        else:
            scale=(e.view.getPoint(0,0)-e.view.getPoint(e.view.getSize()[0],0)).Length/max(1,e.area.width())
            pivot+=rot.multVec(App.Vector(-delta.x(),delta.y(),0))*scale*rate
        cam.position.setValue(*tuple(pivot+rot.multVec(App.Vector(0,0,distance))))

    def shade(self,on):
        for root,node in self.layers:
            if root.findChild(node)>=0:
                root.removeChild(node)
        self.layers=[]
        if on and self.e.obj:
            for obj in self.e.obj.Document.Objects:
                if obj.Visibility and hasattr(obj,"Shape") and obj.Shape.Solids:
                    root=obj.ViewObject.RootNode
                    node=coin.SoMaterial()
                    for field in ("ambientColor","diffuseColor","specularColor","emissiveColor","shininess"):
                        getattr(node,field).setIgnored(True)
                    node.transparency.setValue(.74)
                    node.setOverride(True)
                    root.insertChild(node,0)
                    self.layers.append((root,node))

    def face_update(self,sel):
        import Part
        e=self.e
        names=tuple(sel[0].SubElementNames) if e.area and len(sel)==1 else ()
        key=(e.obj,e.obj.Shape.hashCode(),names) if len(names)==1 and names[0].startswith("Face") else None
        if self.edges.key and (not e.area or getattr(self.edges,"document",None)!=App.ActiveDocument):
            self.edges.key=None
            self.edges.cache={}
            self.edges.projected={}
        if self.face_key==key:
            return
        self.dim.setChecked(False)
        self.face_key=key
        self.face_info.setVisible(bool(key))
        self.dim.setVisible(bool(key))
        if key:
            f=e.obj.Shape.getElement(names[0])
            text=f"{f.Area:.2f} mm²"
            flat=isinstance(f.Surface,Part.Plane)
            self.face_info.setEnabled(flat)
            if flat:
                z=f.normalAt(0,0)
                line=max((b for b in f.Edges if isinstance(b.Curve,Part.Line)),key=lambda b:b.Length,default=None)
                x=line.tangentAt(line.FirstParameter) if line else App.Rotation(App.Vector(0,0,1),z).multVec(App.Vector(1,0,0))
                if x.x<-.00001 or abs(x.x)<.00001 and x.y<0:
                    x=-x
                rot=App.Rotation(x,z.cross(x),z,"ZXY")
                self.pose=(rot,f.CenterOfMass,z)
                local=f.copy()
                local.Placement=App.Placement(App.Vector(),rot.inverted()).multiply(f.Placement)
                box=local.optimalBoundingBox(False)
                text=f"正面へ  {box.XLength:.2f} × {box.YLength:.2f} mm  ·  "+text
            self.face_info.setText(text)
        self.strip.adjustSize()

    def remember(self):
        if self.e.area:
            self.camera=(self.e.root,self.e.view.getCamera())
            self.back_view.show()

    def restore_camera(self):
        if self.camera and self.camera[0]==self.e.root:
            self.e.view.setCamera(self.camera[1])
        self.camera=None
        self.e.panel.refresh()

    def expand_edges(self,mode):
        import Part
        e=self.e
        if not e.obj or not e.current() or not e.signature[2]:
            return
        obj=e.obj
        ref=obj.Shape.getElement(e.signature[2][-1])
        linear=lambda edge:isinstance(edge.Curve,Part.Line)
        if mode==1 and not linear(ref) or mode==2 and ref.BoundBox.ZLength>.001:
            return e.message("平行は直線、高さは水平な辺を選んでください。")
        added=0
        for i,edge in enumerate(obj.Shape.Edges,1):
            name=f"Edge{i}"
            if name in e.signature[2] or edge.Length<1e-6:
                continue
            if (mode==0 and abs(edge.Length-ref.Length)<.001 or
                mode==1 and linear(edge) and ref.tangentAt(ref.FirstParameter).cross(edge.tangentAt(edge.FirstParameter)).Length<1e-6 or
                mode==2 and edge.BoundBox.ZLength<.001 and abs(edge.CenterOfMass.z-ref.CenterOfMass.z)<.001):
                Gui.Selection.addSelection(obj,name)
                added+=1
        e.message(f"{added} 本の辺を追加しました")

    def face_view(self):
        self.remember()
        rot,center,z=self.pose
        cam=self.e.view.getCameraNode()
        cam.orientation.setValue(*rot.Q)
        cam.position.setValue(*tuple(center+z*cam.focalDistance.getValue()))
        self.e.panel.refresh()

    def focus(self,on):
        e=self.e
        p=e.panel
        if self.focused==on or on and (not e.area or e.dragging):
            return
        self.focused=on
        self.exit_button.setVisible(on)
        if on:
            self.gesture=None
            self.edges.clear()
            self.dim.setChecked(False)
            self.restore=[w for w in (p,e.props) if w.isVisible()]
            for w in self.restore+[p.gridBox,e.bar,e.live,e.marker,e.guides,self.strip,self.tools,self.history,self.toast]+e.grips+e.frame.buttons:
                w.hide()
            e.direct.hide()
            p.detach()
            p.highlighting.clear()
            p.measurements.update(None,None)
            self.exit_button.adjustSize()
            self.exit_button.move(e.area.mapTo(e.main,C.QPoint(12,12)))
            self.exit_button.raise_()
        else:
            for w in self.restore:
                w.show()
            p.refresh()
        if e.area:
            e.area.setFocus()

    def duplicate(self):
        from printcad_core import valid
        e=self.e
        d=App.ActiveDocument
        if getattr(e.obj,"PrintCADOriginal",None):
            return e.message("比較を終了してから複製してください。")
        if not self.repeat or self.repeat[0]!=d or not e.obj or not e.current() or d.HasPendingTransaction:
            return e.message("立体を1つ選び、先に移動ハンドルで移動してください")
        d.openTransaction("同じ移動量で複製")
        try:
            obj=d.copyObject(e.obj,True)
            pose=App.Placement(obj.Placement)
            pose.Base=pose.Base+self.repeat[1]
            obj.Placement=pose
            d.recompute()
            valid(obj)
            d.commitTransaction()
        except Exception as exc:
            d.abortTransaction()
            return e.message(str(exc))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        e.panel.refresh()

    def eventFilter(self,w,event):
        e=self.e
        kind=event.type()
        if kind in (C.QEvent.MouseButtonPress,C.QEvent.MouseButtonRelease,C.QEvent.Wheel,C.QEvent.KeyPress,C.QEvent.Resize) and hasattr(e.panel,"idle"):
            e.panel.wake()
        if kind in (C.QEvent.ShortcutOverride,C.QEvent.KeyPress) and not Q.QApplication.activeModalWidget() and not e.dragging and e.area and isinstance(w,Q.QWidget) and (w==e.area or e.area.isAncestorOf(w)):
            key,mods=event.key(),event.modifiers()
            toggle=(key==C.Qt.Key_Space and mods==C.Qt.ShiftModifier or self.focused and key==C.Qt.Key_Escape)
            copy=key==C.Qt.Key_D and mods==C.Qt.ControlModifier and not self.focused
            if toggle or copy:
                event.accept()
                if kind==C.QEvent.KeyPress and not event.isAutoRepeat():
                    self.focus(not self.focused) if toggle else self.duplicate()
                return True
        if self.focused:
            return False
        if (kind in (C.QEvent.KeyPress,C.QEvent.ShortcutOverride) and event.key()==C.Qt.Key_Escape
                and not Q.QApplication.activeModalWidget() and not Q.QApplication.activePopupWidget()
                and e.area and isinstance(w,Q.QWidget) and (e.dragging or w==e.area or e.area.isAncestorOf(w) or self.strip.isAncestorOf(w))
                and (e.dragging or self.gesture or Gui.Selection.getSelection() or self.mode.currentIndex())):
            event.accept()
            if kind==C.QEvent.KeyPress and not event.isAutoRepeat():
                self.edges.pending=None
                self.edges.clear()
                if e.dragging or self.gesture:
                    self.gesture=None
                    e.finish(False)
                elif Gui.Selection.getSelection():
                    Gui.Selection.clearSelection()
                else:
                    self.mode.setCurrentIndex(0)
            return True
        if kind==C.QEvent.Wheel and e.dragging and not e.direct.dragging and e.copying:
            e.quantity=max(1,min(50,e.quantity+(1 if event.angleDelta().y()>0 else -1)))
            e.live.setText(f"複製 {e.quantity} 個  ·  ホイールで個数変更")
            e.live.adjustSize()
            return True
        try:
            if self.edges.event(w,event) or self.input_event(w,event):
                return True
        except Exception as exc:
            self.gesture=None
            if e.dragging:
                e.finish(False)
            e.main.statusBar().showMessage(str(exc),4000)
        if (event.type()!=C.QEvent.MouseButtonPress or event.button()!=C.Qt.LeftButton or
                not e.area or e.dragging or not isinstance(w,Q.QWidget) or
                not (w==e.area or e.area.isAncestorOf(w)) or Q.QApplication.activeModalWidget()
                or not e.panel.timer.isActive() or event.modifiers() & C.Qt.ShiftModifier):
            return False
        cycle=bool(event.modifiers() & C.Qt.AltModifier)
        idx=self.mode.currentIndex()
        if not idx and not cycle:
            return False
        pos=e.area.mapFromGlobal(event.globalPosition().toPoint())
        try:
            options=self.hits(pos,idx)
            if idx==2 and not cycle:
                candidates={}
                for dx,dy in ((0,0),(3,0),(-3,0),(0,3),(0,-3),(5,0),(-5,0),(0,5),(0,-5)):
                    hits=self.hits(pos+C.QPoint(dx,dy),0)
                    if hits and hits[0][1].startswith("Face"):
                        obj,name=hits[0]
                        if (obj,name) not in candidates:
                            f=obj.Shape.getElement(name)
                            candidates[obj,name]=f.Area/max(f.Length,1e-9)*(1+.25*(abs(dx)+abs(dy)))
                if candidates:
                    front=min(candidates,key=candidates.get)
                    options=[front]+[item for item in options if item!=front]
            if not options:
                if not event.modifiers() & C.Qt.ControlModifier:
                    Gui.Selection.clearSelection()
                e.message("対象が見つかりません。選択モードを確認してください。")
                return True
            n=0
            if cycle and self.last and (self.last[0]-pos).manhattanLength()<5 and self.last[1]==options:
                n=(self.last[2]+1)%len(options)
            self.last=pos,options,n
            obj,name=options[n]
            if not event.modifiers() & C.Qt.ControlModifier:
                Gui.Selection.clearSelection()
            if any(s.Object==obj and (not name or name in s.SubElementNames) for s in Gui.Selection.getSelectionEx()):
                Gui.Selection.removeSelection(obj,name) if name else Gui.Selection.removeSelection(obj)
            else:
                Gui.Selection.addSelection(obj,name) if name else Gui.Selection.addSelection(obj)
            if cycle and len(options)>1:
                e.message(f"候補 {n+1}/{len(options)}  ·  Alt＋クリックで次へ")
            else:
                self.toast.hide()
            return True
        except Exception as err:
            e.message(str(err))
            return False

    def hits(self,pos,idx):
        e=self.e
        width,height=e.view.getSize()
        xy=round(pos.x()*width/e.area.width()),round(height-pos.y()*height/e.area.height())
        result=[]
        for hit in e.view.getObjectsInfo(xy) or []:
            obj=App.ActiveDocument.getObject(hit.get("Object",""))
            if not obj or not hasattr(obj,"Shape") or not obj.Shape.Solids or not obj.Visibility:
                continue
            name=hit.get("Component","")
            if idx==1:
                name=""
            elif idx and not name.startswith(("","","Face","Edge","Vertex")[idx]):
                continue
            if (obj,name) not in result:
                result.append((obj,name))
        return result

    def update(self,sel,ops):
        e=self.e
        if self.toast.isVisible() and (not e.area or e.dragging or self.record and
                (self.record[0]!=App.ActiveDocument or self.record[1]!=App.ActiveDocument.UndoCount)):
            self.toast.hide()
        names=e.signature[2] if e.obj and e.signature else ()
        edges=bool(names and all(n.startswith("Edge") for n in names))
        paused=bool(e.obj and getattr(e.obj,"PrintCADOriginal",None))
        locked=bool(e.obj and getattr(e.obj,"PrintCADFixed",False))
        self.pin.setVisible(bool(e.obj and not names and not paused))
        self.pin.setText("固定解除" if locked else "位置固定")
        self.batch.setVisible(edges and not paused)
        self.resume.setVisible(paused)
        self.back_view.setVisible(bool(self.camera and self.camera[0]==e.root))
        op=self.operation
        self.again.setVisible(bool(op and e.obj and not paused and ((edges and op[0] in ("角丸","面取り")) or
            (len(names)==1 and names[0].startswith("Face") and op[0] in ("面に穴","貫通穴")))))
        if op:
            self.again.setText(f"{op[0]} {op[1]:g} mm を反復")
        self.face_update(sel)
        self.show_history(ops)
        self.strip.setVisible(bool(e.area) and not e.dragging)
        if not e.area:
            self.tools.hide()
            return
        origin=e.area.mapTo(e.main,C.QPoint())
        self.strip.move(e.bar.x(),e.bar.geometry().bottom()+5)
        self.strip.raise_()
        if not sel or not ops or e.dragging or not self.Floating.isChecked():
            self.tools.hide()
            return
        count=max(1,min(4,(e.area.width()-70)//110))
        if self.cache!=(tuple(ops),count):
            self.cache=tuple(ops),count
            while self.row.count():
                old=self.row.takeAt(0).widget()
                old.hide()
                old.deleteLater()
            for k in ops[:count]:
                b=Q.QToolButton()
                b.setIconSize(C.QSize(20,20))
                b.setCursor(C.Qt.PointingHandCursor)
                b.setToolButtonStyle(C.Qt.ToolButtonTextBesideIcon)
                b.setText(k)
                b.setIcon(D.icon(k))
                b.setToolTip(e.panel.buttons[k].toolTip() or k if k in e.panel.buttons else k)
                b.clicked.connect(lambda checked=False,key=k:e.panel.run(key))
                self.row.addWidget(b)
            if len(ops)>count:
                b=Q.QToolButton()
                b.setText("•••")
                menu=Q.QMenu(b)
                for k in ops[count:]:
                    menu.addAction(D.icon(k),k).triggered.connect(lambda checked=False,key=k:e.panel.run(key))
                b.setMenu(menu)
                b.setPopupMode(Q.QToolButton.InstantPopup)
                self.row.addWidget(b)
            for i in range(self.row.count()):
                self.row.itemAt(i).widget().show()
            self.row.activate()
            self.tools.adjustSize()
        reserve=68 if self.history.isVisible() else 8
        if reserve==68 and self.tools.width()+2*e.panel.gridBox.width()>e.area.width():
            reserve=135
        self.tools.move(origin+C.QPoint(max(0,(e.area.width()-self.tools.width())//2),e.area.height()-self.tools.height()-reserve))
        self.tools.show()
        self.tools.raise_()

    def clear(self):
        if self.layer:
            root,node=self.layer
            self.layer=None
            if root.findChild(node)>=0:
                root.removeChild(node)

    def ghost(self,shape,color=(.15,.58,.92),force=False):
        self.clear()
        if (not force and not self.Ghost.isChecked()) or not self.e.root:
            return
        try:
            if shape.countElement("Face")>3000:
                return
            pts,tris=shape.tessellate(.18)
            if not tris or len(tris)>80000:
                return
            node=coin.SoSeparator()
            pick=coin.SoPickStyle()
            pick.style=coin.SoPickStyle.UNPICKABLE
            mat=coin.SoMaterial()
            mat.diffuseColor.setValue(*color)
            mat.transparency=.18 if force else .58
            coords=coin.SoCoordinate3()
            coords.point.setValues(0,len(pts),[tuple(p) for p in pts])
            mesh=coin.SoIndexedFaceSet()
            mesh.coordIndex.setValues(0,len(tris)*4,[v for t in tris for v in (*t,-1)])
            bias=coin.SoPolygonOffset()
            bias.factor=-1
            bias.units=-2
            for item in (pick,bias,mat,coords,mesh):
                node.addChild(item)
            self.e.root.addChild(node)
            self.layer=self.e.root,node
        except Exception as exc:
            self.e.message(str(exc))

    def close(self):
        self.shade(False)
        self.exit_button.hide()
        self.exit_button.deleteLater()
        self.edges.clear()
        self.edges.measure.deleteLater()
        Q.QApplication.instance().removeEventFilter(self)
        self.clear()
        for w in (self.strip,self.tools,self.toast,self.history):
            w.hide()
            w.deleteLater()
        self.deleteLater()

def place(rect,screen,occupied):
    center=rect.center()
    for radius in range(0,211,30):
        for x,y in ((0,1),(0,-1),(1,0),(-1,0),(1,1),(-1,1),(1,-1),(-1,-1)):
            rect.moveCenter(center+C.QPoint(x*radius,y*radius))
            if screen.contains(rect) and not any(rect.intersects(r) for r in occupied):
                occupied.append(rect.adjusted(-2,-2,2,2))
                return True
            if not radius:
                break
    return False


class Frame:
    def __init__(self,e,Grip):
        self.buttons=[]
        for pair in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,0),(1,0),(0,-1),(0,1),(0,0),None]:
            b=Grip(e,0,pair==(0,0))
            b.pair=pair
            b.setText("↻" if pair is None else "✥" if b.moving else "")
            b.setToolTip("左右にドラッグでZ回転・吸着時は15°刻み" if pair is None else
                         "XY移動・Altで複製" if b.moving else "反対側を固定して伸縮・ダブルクリックで詳細")
            size=30 if b.text() else 16
            b.setFixedSize(size,size)
            bg="#8653bd" if pair is None else "#1e69ae" if b.moving else "#ffffff"
            b.setStyleSheet(f"QPushButton{{min-width:{size-4}px;max-width:{size-4}px;min-height:{size-4}px;max-height:{size-4}px;padding:0;color:white;font-size:18px;background:"+bg+";border:2px solid "+("white" if b.text() else "#234964")+";border-radius:"+str(12 if b.text() else 4)+"px} QPushButton:hover{background:#ee8834}")
            if not b.text():
                b.setStyleSheet(b.styleSheet()+" QPushButton:hover{min-width:16px;max-width:16px;min-height:16px;max-height:16px;background:#e2f5ff;border-color:#155da1;}")
            b.ensurePolished()
            b.setFixedSize(size,size)
            self.buttons.append(b)

    def layout(self,e,offset,screen,occupied):
        from printcad_edit import project,editable,AXES,V
        o=e.obj
        center=o.Shape.BoundBox.Center
        for b in self.buttons:
            pair=b.pair
            if pair is None or b.moving:
                if not editable(o,"Placement"):
                    continue
                anchor=center
                axes=AXES[:2]
            else:
                if o.TypeId!="Part::Box" or not all(editable(o,k) for k in ("Length","Width","Placement")):
                    continue
                x,y=pair
                anchor=o.Placement.multVec(V((1+x)*o.Length.Value/2,(1+y)*o.Width.Value/2,0))
                axes=[o.Placement.Rotation.multVec(a) for a in AXES[:2]]
            p=project(e.view,e.area,anchor)
            vectors=[project(e.view,e.area,anchor+axis*10)-p for axis in axes]
            a,c=[(q.x()/10,q.y()/10) for q in vectors]
            if pair is not None and abs(a[0]*c[1]-a[1]*c[0])<.05 and (b.moving or all(pair)):
                continue
            b.direction=(a,c)
            size=(30 if b.text() else 16)+4*(e.prefs.GetInt("GripSize",1)-1)
            if getattr(b,"scaled",None)!=size:
                import re
                b.scaled=size
                b.setStyleSheet(re.sub(r"(min|max)-(width|height):[0-9]+px",lambda m:f"{m[1]}-{m[2]}:{size-4}px",b.styleSheet()))
                b.setFixedSize(size,size)
            rect=C.QRect(C.QPoint(),C.QSize(size,size))
            rect.moveCenter(offset+p+C.QPoint(46 if pair is None else 0,0))
            if place(rect,screen,occupied):
                b.move(rect.topLeft())
                b.show()
                b.raise_()

    def begin(self,e,b):
        from printcad_edit import value,targets,anchors
        self.center=e.obj.Shape.BoundBox.Center
        if b.moving:
            self.refs=[anchors(e.obj.Shape.BoundBox,i) for i in range(2)]
            self.candidates=[targets(e.obj,i) for i in range(2)] if e.magnet.isChecked() else [[],[]]
        elif b.pair:
            self.lengths=[value(e.obj,k) for k in ("Length","Width")]

    def drag(self,e,b,diff,fine,step):
        from printcad_edit import V,rounded,assign,movement
        x,y=diff.x(),diff.y()
        factor=.1 if fine else 1.
        pose=App.Placement(e.base)
        if b.pair is None:
            deg=x*.5*factor
            if not fine and e.magnet.isChecked():
                deg=15*round(deg/15)
            rot=App.Rotation(V(0,0,1),deg)
            pose.Rotation=rot.multiply(e.base.Rotation)
            pose.Base=self.center+rot.multVec(e.base.Base-self.center)
            e.obj.Placement=pose
            return f"Z 回転  {deg:+.1f}°"
        (ax,ay),(bx,by)=e.direction
        if b.pair in [(1,0),(-1,0)]:
            delta=[(x*ax+y*ay)/max(.01,ax*ax+ay*ay),0]
        elif b.pair in [(0,1),(0,-1)]:
            delta=[0,(x*bx+y*by)/max(.01,bx*bx+by*by)]
        else:
            det=ax*by-ay*bx
            delta=[(by*x-bx*y)/det,(ax*y-ay*x)/det]
        if b.moving:
            vals=[]
            notes=[]
            for i,scale in enumerate((math.hypot(ax,ay),math.hypot(bx,by))):
                v,n=movement(delta[i]*factor,self.refs[i],[] if fine else self.candidates[i],step,min(5,e.prefs.GetInt("MagnetPx",7)/scale))
                vals.append(v)
                if n:
                    notes.append("XY"[i]+" "+n)
            pose.Base=e.base.Base+V(*vals,0)
            e.moving.Placement=pose
            return ("複製  " if e.copying else "")+f"ΔX {vals[0]:+.2f}  ΔY {vals[1]:+.2f} mm  "+"  ".join(notes)
        shift=V()
        for i,sign in enumerate(b.pair):
            if sign:
                length=rounded(self.lengths[i]+sign*delta[i]*factor,step)
                assign(e.obj,("Length","Width")[i],length)
                if sign<0:
                    shift[i]=self.lengths[i]-length
        pose.Base=e.base.Base+pose.Rotation.multVec(shift)
        e.obj.Placement=pose
        return f"横幅 {e.obj.Length.Value:.2f} × 奥行 {e.obj.Width.Value:.2f} mm"

def settings(e):
    from printcad_pie import KEYS
    prefs=e.prefs
    dlg=Q.QDialog(e.panel)
    dlg.setWindowTitle("PrintCAD  ·  操作と外観")
    form=D.dialog(dlg,"操作と外観","設定はこのPCのPrintCADに保存します。3Dビューの回転・平行移動は Alt を押してドラッグします。")
    dlg.setMinimumWidth(415)
    entries=[]
    def option(title,key,default,choices=None,limits=None):
        if choices:
            field=Q.QComboBox()
            field.addItems(choices)
            field.setCurrentIndex(prefs.GetInt(key,default))
        elif limits:
            field=Q.QDoubleSpinBox() if type(default)==float else Q.QSpinBox()
            field.setRange(*limits)
            if type(default)==float:
                field.setSingleStep(.1)
            field.setValue((prefs.GetFloat if type(default)==float else prefs.GetInt)(key,default))
        else:
            field=Q.QCheckBox()
            field.setChecked(prefs.GetBool(key,default))
        form.addRow(title,field)
        entries.append((field,key,default))
    option("マウス操作","Navigation",0,["FreeCAD 標準","右で回転・中で移動","中で回転・右で移動"])
    option("ホイールを反転","ReverseZoom",False)
    option("選択面・辺を直接ドラッグ","SurfaceDrag",True)
    option("ドラッグ感度","DragGain",1.,limits=(.2,3.))
    option("辺の判定幅（片側）","EdgePickWidth",1,["精密　4 px","標準　8 px","ゆったり　12 px"])
    option("吸着距離（px）","MagnetPx",7,limits=(2,24))
    option("操作点の大きさ","GripSize",1,["小","標準","大"])
    option("配色","Theme",0,["FreeCAD に合わせる","ライト","ダーク"])
    option("左メニューの状態を記憶","RememberPanel",True)
    keybox=Q.QComboBox()
    keybox.addItems(KEYS)
    keybox.setCurrentText(e.panel.pie.key)
    form.addRow("パイメニュー",keybox)
    buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
    D.actions(buttons,"適用")
    reset=buttons.addButton("初期値に戻す",Q.QDialogButtonBox.ResetRole)
    def defaults():
        for f,k,d in entries:
            if isinstance(f,Q.QComboBox):
                f.setCurrentIndex(d)
            elif isinstance(f,Q.QCheckBox):
                f.setChecked(d)
            else:
                f.setValue(d)
        keybox.setCurrentText("Q")
    reset.clicked.connect(defaults)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    form.addRow(buttons)
    try:
        if dlg.exec():
            for f,k,d in entries:
                if isinstance(f,Q.QComboBox):
                    prefs.SetInt(k,f.currentIndex())
                elif isinstance(f,Q.QCheckBox):
                    prefs.SetBool(k,f.isChecked())
                else:
                    (prefs.SetFloat if type(d)==float else prefs.SetInt)(k,f.value())
            pie=e.panel.pie
            pie.key=keybox.currentText()
            prefs.SetString("PieKey",pie.key)
            pie.configure_key()
            e.controls.apply_theme()
            e.panel.refresh()
    finally:
        dlg.deleteLater()
