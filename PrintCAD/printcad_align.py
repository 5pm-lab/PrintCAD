"""Whole-part selection and axis alignment. Preview never edits the document."""
import FreeCAD as App
import FreeCADGui as Gui
from printcad_design import Q,C,G,STYLE,label,button
from printcad_paint import Preview
from printcad_direct import unlocked
from printcad_core import shift,valid

V=App.Vector
AXES=(("横 X","左端","右端","左に接触","右に接触"),
      ("奥行 Y","手前端","奥端","手前に接触","奥に接触"),
      ("高さ Z","底面","上面","下に接触","上に接触"))


def plan(boxes,chosen,modes,gap=0):
    offsets={i:V() for i in chosen}
    if len(chosen)<2:
        return offsets
    for axis,mode in enumerate(modes):
        if not mode:
            continue
        key="XYZ"[axis]
        def span(i):
            b=boxes[i]
            return getattr(b,key+"Min"),getattr(b,key+"Max")
        lo,hi=span(chosen[0])
        for i in chosen[1:]:
            left,right=span(i)
            if mode==4:
                delta=lo-right-gap
                lo=left+delta
            elif mode==5:
                delta=hi-left+gap
                hi=right+delta
            else:
                delta=(lo-left,(lo+hi-left-right)/2,hi-right)[mode-1]
            offsets[i][axis]=delta
    return offsets


class Scene(Preview):
    def __init__(self,ui):
        super().__init__(ui)
        self.red=set()
        self.faces=[]
        self.parts=[]
        self.mating=None
        self.surfaces=[]
        for i,obj in enumerate(ui.objects):
            shape=obj.Shape
            import Part
            pts,tris=[],[]
            for face in shape.Faces:
                points,tri=face.tessellate(max(.04,shape.BoundBox.DiagonalLength/400))
                normal=face.normalAt(0,0) if isinstance(face.Surface,Part.Plane) else None
                self.surfaces.extend([(i,normal,face.CenterOfMass)]*len(tri))
                base=len(pts)
                pts.extend(points)
                tris.extend((a+base,b+base,c+base) for a,b,c in tri)
            start=sum(len(group) for group in self.parts)
            self.parts.append(pts)
            self.tris.extend((a+start,b+start,c+start) for a,b,c in tris)
            self.faces.extend([i]*len(tris))

    def surface(self,pos):
        original=self.screen
        try:
            target=self.pick(pos)
            self.screen=[item for item in getattr(self,"rays",[]) if item[3][0]==target and
                         (not self.mating or self.mating[1] is None or
                          item[3][1] is not None and self.mating[1].dot(item[3][1])<-.999999)]
            return self.pick(pos)
        finally:
            self.screen=original

    def mousePressEvent(self,e):
        if e.button()==C.Qt.LeftButton and e.modifiers() & C.Qt.ShiftModifier:
            self.origin=self.tip=e.pos()
            self.mating=self.surface(e.pos())
            if self.mating is not None:
                self.ui.note.setText("固定側の向かい合う平面へドラッグして離します。")
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self,e):
        if self.mating is not None:
            self.tip=e.pos()
            self.update()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self,e):
        if self.mating is not None:
            target=self.surface(e.pos())
            first,self.mating=self.mating,None
            self.ui.mate(first,target)
            self.update()
            return
        if e.modifiers() & C.Qt.ControlModifier:
            self.last=None
            i=self.pick(e.pos())
            if i is not None:
                if i not in self.ui.chosen:
                    self.ui.chosen.append(i)
                self.ui.change_ref(self.ui.chosen.index(i))
            return
        super().mouseReleaseEvent(e)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.mating:
            painter=G.QPainter(self)
            painter.setPen(G.QPen(G.QColor("#1967be"),3,C.Qt.DashLine))
            painter.drawLine(self.origin,self.tip)
            painter.end()

    def part_color(self,i,light):
        c=self.colors[i]
        return c.lighter(125 if i==self.hover else int(78+42*light))

    def show_plan(self,offsets):
        self.colors=[]
        self.pts=[]
        for i,pts in enumerate(self.parts):
            self.colors.append(G.QColor(self.ui.color(i)))
            delta=offsets.get(i,V())
            self.pts.extend(p+delta for p in pts)
        self.screen=[]
        self.mapping={}
        self.update()


class Align(Q.QDialog):
    def __init__(self,parent,doc,selected):
        super().__init__(parent)
        self.setWindowTitle("位置合わせ  ·  複数選択と整列")
        self.setStyleSheet(STYLE)
        self.resize(920,620)
        self.objects=[o for o in doc.Objects if o.Visibility and hasattr(o,"Shape")
                      and not o.Shape.isNull() and o.Shape.Solids and hasattr(o,"Placement")]
        if not self.objects:
            raise ValueError("立体を表示してから位置合わせを開いてください。")
        self.boxes=[o.Shape.BoundBox for o in self.objects]
        self.chosen=list(dict.fromkeys(self.objects.index(o) for o in selected if o in self.objects))
        self.modes=[0,0,0]
        root=Q.QVBoxLayout(self)
        root.addWidget(label("複数選択と整列","heading"))
        root.addWidget(label("クリックで追加・解除　Ctrl＋クリックで固定　Shift＋ドラッグで平面を接触　通常ドラッグで回転"))
        mid=Q.QHBoxLayout()
        root.addLayout(mid,1)
        self.scene=Scene(self)
        mid.addWidget(self.scene,1)
        side=Q.QVBoxLayout()
        mid.addLayout(side)
        self.count=label("","subtitle")
        side.addWidget(self.count)
        self.list=Q.QListWidget()
        self.list.setFixedWidth(255)
        self.list.setSelectionMode(Q.QAbstractItemView.NoSelection)
        for obj in self.objects:
            item=Q.QListWidgetItem()
            item.setToolTip(obj.Label+"  ·  "+obj.Name)
            self.list.addItem(item)
        self.list.itemClicked.connect(lambda item:self.draw_on(self.list.row(item)))
        side.addWidget(self.list)
        row=Q.QHBoxLayout()
        side.addLayout(row)
        def add(layout,text,fn,role=""):
            b=button(text,role)
            b.setSizePolicy(Q.QSizePolicy.Minimum,Q.QSizePolicy.Fixed)
            b.setAutoDefault(False)
            b.clicked.connect(lambda *_:fn())
            layout.addWidget(b)
            return b
        add(row,"全選択",self.all_parts)
        add(row,"全解除",self.clear_parts)
        self.ref=Q.QComboBox()
        self.ref.activated.connect(self.change_ref)
        side.addWidget(label("固定する部品（青）"))
        side.addWidget(self.ref)
        grid=Q.QGridLayout()
        root.addLayout(grid)
        self.contact=None
        self.gap=Q.QDoubleSpinBox()
        self.gap.setRange(0,10000)
        self.gap.setDecimals(3)
        self.gap.setSingleStep(.1)
        self.gap.setSuffix(" mm")
        self.gap.valueChanged.connect(lambda *_:self.refresh())
        side.addWidget(label("接触時のすき間"))
        side.addWidget(self.gap)
        self.buttons={}
        for axis,(name,low,high,before,after) in enumerate(AXES):
            grid.addWidget(label(name,"subtitle"),axis,0)
            for mode,text in enumerate(("変更なし",low,"中央",high,before,after)):
                b=button(text)
                b.setMinimumWidth(94)
                b.setCheckable(True)
                b.setAutoDefault(False)
                b.clicked.connect(lambda checked=False,a=axis,m=mode:self.set_mode(a,m))
                b.setProperty("alignment",(axis,mode))
                b.setAttribute(C.Qt.WA_Hover)
                b.installEventFilter(self)
                if mode in (1,2,3):
                    b.setText(("●──","─●─","──●")[mode-1]+" "+text)
                grid.addWidget(b,axis,mode+1)
                self.buttons[axis,mode]=b
        self.note=label("")
        root.addWidget(self.note)
        actions=Q.QHBoxLayout()
        root.addLayout(actions)
        add(actions,"位置をリセット",self.reset)
        add(actions,"全軸の中心を一致",self.center_all)
        actions.addStretch()
        add(actions,"キャンセル",self.reject)
        self.pick=add(actions,"選択だけ確定",self.select_only)
        self.apply_btn=add(actions,"整列を確定",self.accept,"primary")
        self.refresh()

    def eventFilter(self,w,event):
        if event.type() in (C.QEvent.HoverEnter,C.QEvent.HoverLeave) and hasattr(self,"offsets") and w in self.buttons.values():
            if event.type()==C.QEvent.HoverEnter and len(self.chosen)>1:
                axis,mode=w.property("alignment")
                modes=self.modes[:]
                modes[axis]=mode
                self.scene.show_plan(plan(self.boxes,self.chosen,modes,self.gap.value()))
            else:
                self.scene.show_plan(self.offsets)
        return super().eventFilter(w,event)

    def mate(self,source,target):
        if target is None or source[0]==target[0] or source[1] is None or target[1] is None or source[1].dot(target[1])>-.999999:
            self.note.setText("別の立体で、互いに向かい合う平面を指定してください。")
            return
        self.chosen=[target[0],source[0]]
        self.modes=[0,0,0]
        self.contact=(source,target)
        self.refresh()

    def color(self,i):
        return ("#2381ce" if self.chosen and self.chosen[0]==i else
                "#df7624" if i in self.chosen else "#93a5b5")

    def draw_on(self,i):
        if i in self.chosen:
            self.chosen.remove(i)
        else:
            self.chosen.append(i)
        self.refresh()

    def all_parts(self):
        self.chosen.extend(i for i in range(len(self.objects)) if i not in self.chosen)
        self.refresh()

    def clear_parts(self):
        self.chosen=[]
        self.reset()

    def change_ref(self,index):
        if index>=0:
            self.chosen.insert(0,self.chosen.pop(index))
            self.refresh()

    def reset(self):
        self.contact=None
        self.modes=[0,0,0]
        self.refresh()

    def center_all(self):
        self.contact=None
        self.modes=[2,2,2]
        self.refresh()

    def set_mode(self,axis,mode):
        self.contact=None
        self.modes[axis]=mode
        self.refresh()

    def select_only(self):
        self.reset()
        self.accept()

    def refresh(self):
        n=len(self.chosen)
        self.count.setText(f"{n} / {len(self.objects)} 個を選択  ·  オレンジが移動")
        self.ref.clear()
        for i in self.chosen:
            self.ref.addItem(f"{i+1}  {self.objects[i].Label}")
        self.ref.setEnabled(n>1)
        for i,o in enumerate(self.objects):
            item=self.list.item(i)
            tag=("基準" if i==self.chosen[0] else f"移動 {self.chosen.index(i)}") if i in self.chosen else "未選択"
            item.setText(f"  {tag}    {i+1}  {o.Label}")
            item.setSizeHint(C.QSize(220,34))
            item.setForeground(G.QColor(self.color(i) if i in self.chosen else "#54687b"))
            item.setBackground(G.QColor("#ffffff" if i not in self.chosen else "#eef5fb" if i==self.chosen[0] else "#fff3e6"))
        for (axis,mode),b in self.buttons.items():
            b.setEnabled(n>1)
            b.setChecked(self.modes[axis]==mode)
        self.offsets=plan(self.boxes,self.chosen,self.modes,self.gap.value())
        if self.contact:
            src,dst=self.contact
            if self.chosen==[dst[0],src[0]]:
                normal=dst[1]
                self.offsets[src[0]]=normal*((dst[2]-src[2]).dot(normal)+self.gap.value())
            else:
                self.contact=None
        self.scene.show_plan(self.offsets)
        self.pick.setEnabled(n>0)
        self.apply_btn.setEnabled(any(v.Length>1e-7 for v in self.offsets.values()))
        self.note.setText("選択した2平面の間隔を合わせます。面に沿う方向の位置は維持します。" if self.contact else "基準の立体を選んでください。" if not n else "次に動かす立体を選んでください。Ctrlは不要です。" if n==1 else
                          "接触は外形の端を選択順に並べます。中央や端を揃えると部品が重なる場合があります。")


def run(panel,doc,objects):
    dlg=Align(panel,doc,objects)
    try:
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            return
        chosen=[dlg.objects[i] for i in dlg.chosen]
        moves=[(dlg.objects[i],v) for i,v in dlg.offsets.items() if v.Length>1e-7]
        if moves:
            for o,v in moves:
                if not unlocked(o,"Placement") or any(other in o.OutListRecursive or o in other.OutListRecursive for other in chosen if other!=o):
                    raise ValueError("固定された部品や、互いに依存する部品は個別に移動してください。")
            doc.openTransaction("位置合わせ")
            try:
                for o,v in moves:
                    shift(o,v)
                doc.recompute()
                for o,v in moves:
                    valid(o)
                doc.commitTransaction()
            except Exception:
                doc.abortTransaction()
                doc.recompute()
                raise
        Gui.Selection.clearSelection()
        for o in chosen:
            Gui.Selection.addSelection(o)
        panel.refresh()
    finally:
        dlg.deleteLater()
