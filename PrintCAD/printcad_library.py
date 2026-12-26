"""Local reusable solids, dimensioned hardware and XY drag placement."""
from pathlib import Path
import json
import math
import uuid
import FreeCAD as App
import Part
from printcad_design import Q,G,C,STYLE,label,actions,Measure
from printcad_paint import Preview
from printcad_paint_model import dump,load
V=App.Vector
# Nominal envelopes for layout only. No threads or rolling elements.
PARTS=[
    ("M3 ネジ", "screw",(3,12,5.5,3)),("M4 ネジ","screw",(4,16,7,4)),
    ("M5 ネジ","screw",(5,20,8.5,5)),
    ("M3 ナット","nut",(3,5.5,2.4)),("M4 ナット","nut",(4,7,3.2)),
    ("M5 ナット","nut",(5,8,4)),
    ("608 ベアリング","ring",(8,22,7)),("625 ベアリング","ring",(5,16,5)),
    ("623 ベアリング","ring",(3,10,4))]
FIELDS={"screw":("軸径","首下長さ","頭の直径","頭の高さ"),
        "nut":("穴径","二面幅","厚さ"),"ring":("内径","外径","幅"),
        "part":("幅 X","奥行 Y","高さ Z")}

def dimensions(s):
    b=s.BoundBox
    return b.XLength,b.YLength,b.ZLength

def visible_solid(obj):
    return (obj.Visibility and hasattr(obj,"Shape") and not obj.Shape.isNull()
            and bool(obj.Shape.Solids))

def resize(shape,values):
    factors=[a/b for a,b in zip(values,dimensions(shape))]
    if all(abs(x-1)<1e-8 for x in factors):
        return shape.copy()
    q=shape.copy()
    q.translate(-q.BoundBox.Center)
    m=App.Matrix()
    m.A11,m.A22,m.A33=factors
    return q.transformGeometry(m)

def model(kind,values,original=None):
    if min(values)<=0:
        raise ValueError("寸法は0より大きくしてください。")
    if kind=="part":
        shape=resize(original,values)
    elif kind=="screw":
        shaft,length,head,h=values
        if head<shaft:
            raise ValueError("頭の直径は軸径以上にしてください。")
        shape=Part.makeCylinder(head/2,h).fuse(Part.makeCylinder(shaft/2,length,V(0,0,h)))
    else:
        inside,outside,thick=values
        if inside>=outside:
            raise ValueError("穴径を外側の寸法より小さくしてください。")
        if kind=="nut":
            r=outside/math.sqrt(3)
            pts=[V(r*math.cos(i*math.pi/3),r*math.sin(i*math.pi/3),0) for i in range(6)]
            shape=Part.Face(Part.makePolygon(pts+[pts[0]])).extrude(V(0,0,thick))
        else:
            shape=Part.makeCylinder(outside/2,thick)
        shape=shape.cut(Part.makeCylinder(inside/2,thick+2,V(0,0,-1)))
    if not shape.Solids or not shape.isValid() or shape.Volume<=0:
        raise ValueError("有効な立体になりません。寸法を確認してください。")
    return shape

def place(shape,x,y,z):
    s=shape.copy()
    b=s.BoundBox
    s.translate(V(x-b.Center.x,y-b.Center.y,z-b.ZMin))
    return s

def folder():
    return Path(App.getUserAppDataDir())/"PrintCAD-parts"

def store(name,shape):
    name=name.strip()
    if not name or not shape.Solids or not shape.isValid():
        raise ValueError("部品名と形状を確認してください。")
    root=folder()
    root.mkdir(exist_ok=True)
    path=root/(uuid.uuid4().hex+".json")
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"name":name,"brep":dump(shape)},ensure_ascii=False),encoding="utf8")
    tmp.replace(path)
    return path

def entries():
    root=folder()
    for path in sorted(root.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            if path.is_symlink() or path.stem!=uuid.UUID(path.stem).hex:
                continue
            data=json.loads(path.read_text(encoding="utf8"))
            shape=load(data["brep"])
            if shape and shape.Solids and shape.isValid():
                yield str(data["name"]),shape,path
        except Exception:
            App.Console.PrintWarning("PrintCAD　登録部品を読み込めません　"+path.name+"\n")

class Board(Q.QWidget):
    """A scalable top view. Grey rectangles are existing XY bounds."""
    def __init__(self,ui):
        super().__init__()
        self.ui=ui
        self.setAcceptDrops(True)
        self.setCursor(C.Qt.CrossCursor)
        self.setMinimumHeight(175)
        self.setToolTip("クリックまたは左の部品をドラッグして配置位置を指定します。")
        self.bounds=[]
        for obj in ui.doc.Objects:
            if visible_solid(obj):
                self.bounds.append(obj.Shape.BoundBox)

    def transform(self):
        return min((self.width()-20)/self.ui.span.value(),(self.height()-18)/self.ui.span.value())

    def paintEvent(self,event):
        p=G.QPainter(self)
        p.fillRect(self.rect(),G.QColor("#f5f8fa"))
        s=self.transform()
        mid=self.ui.span.value()/2
        p.translate(self.width()/2,self.height()/2)
        p.scale(s,-s)
        p.translate(-mid,-mid)
        p.setPen(G.QPen(G.QColor("#c1d8df"),1/s))
        for i in range(11):
            x=i*mid/5
            p.drawLine(C.QLineF(x,0,x,2*mid))
            p.drawLine(C.QLineF(0,x,2*mid,x))
        for b in self.bounds:
            p.fillRect(C.QRectF(b.XMin,b.YMin,b.XLength,b.YLength),G.QColor(75,104,127,65))
        if self.ui.shape is not None:
            w,h,_=dimensions(self.ui.shape)
            x,y,_=[b.value() for b in self.ui.pos]
            p.setPen(G.QPen(G.QColor("#08776d"),1.5/s))
            p.setBrush(G.QColor(25,163,143,90))
            p.drawRect(C.QRectF(x-w/2,y-h/2,w,h))
            p.drawEllipse(C.QPointF(x,y),3/s,3/s)
        p.end()

    def locate(self,p):
        s=self.transform()
        for field,d in zip(self.ui.pos,((p.x()-self.width()/2)/s,(self.height()/2-p.y())/s)):
            field.setValue(round(self.ui.span.value()/2+d,1))

    def mousePressEvent(self,event):
        if event.button()==C.Qt.LeftButton:
            self.locate(event.pos())

    def mouseMoveEvent(self,event):
        if event.buttons() & C.Qt.LeftButton:
            self.locate(event.pos())

    def dragEnterEvent(self,event):
        if event.source() is self.ui.items:
            event.setDropAction(C.Qt.CopyAction)
            event.accept()

    def dragMoveEvent(self,event):
        if event.source() is self.ui.items:
            event.setDropAction(C.Qt.CopyAction)
            event.accept()

    def dropEvent(self,event):
        if event.source() is self.ui.items:
            self.locate(event.position() if hasattr(event,"position") else event.pos())
            event.setDropAction(C.Qt.CopyAction)
            event.accept()

class Library(Q.QDialog):
    def __init__(self,parent,doc,objects):
        super().__init__(parent)
        self.setWindowTitle("部品ライブラリ")
        self.setStyleSheet(STYLE+"QListWidget{background:white;border:1px solid #cedeeb;border-radius:8px} QListWidget::item{padding:4px} QListWidget::item:selected{background:#dcf2eb;color:#075f55} QTabBar::tab{padding:7px 4px;color:#496579;border-bottom:2px solid #c8d7e3} QTabBar::tab:selected{border-color:#078878;color:#08685f;font-weight:bold}")
        self.resize(910,610)
        self.doc=doc
        self.selected=objects[0] if len(objects)==1 else None
        self.shape=None
        self.records=[]
        root=Q.QVBoxLayout(self)
        root.setContentsMargins(16,14,16,14)
        root.addWidget(label("部品ライブラリ","brand"))
        body=Q.QHBoxLayout()
        root.addLayout(body,1)
        left=Q.QVBoxLayout()
        body.addLayout(left,1)
        self.tabs=Q.QTabBar()
        for word in ("規格部品","お気に入り","開いている文書"):
            self.tabs.addTab(word)
        left.addWidget(self.tabs)
        self.query=Q.QLineEdit()
        self.query.setPlaceholderText("部品名を検索")
        left.addWidget(self.query)
        self.items=Q.QListWidget()
        self.items.setMinimumWidth(278)
        self.items.setIconSize(C.QSize(76,56))
        self.items.setDragEnabled(True)
        self.items.setDragDropMode(Q.QAbstractItemView.DragOnly)
        self.items.setDefaultDropAction(C.Qt.CopyAction)
        left.addWidget(self.items,1)
        self.add=Q.QPushButton("選択中の立体を登録" if self.selected else "登録するには先に立体を選択")
        self.add.setEnabled(self.selected is not None)
        self.add.setAutoDefault(False)
        self.add.clicked.connect(lambda:self.register(self.selected.Label,self.selected.Shape))
        left.addWidget(self.add)
        center=Q.QVBoxLayout()
        body.addLayout(center,1)
        self.title=label("","subtitle")
        self.title.setWordWrap(True)
        center.addWidget(self.title)
        self.preview=Preview()
        center.addWidget(self.preview,1)
        dims=Q.QFormLayout()
        center.addLayout(dims)
        self.fields=[]
        for i in range(4):
            field=Measure()
            field.setRange(.001,10000)
            field.setDecimals(3)
            field.setSuffix(" mm")
            field.setKeyboardTracking(False)
            field.valueChanged.connect(self.update_model)
            name=label("")
            dims.addRow(name,field)
            self.fields.append((name,field))
        self.lock=Q.QCheckBox("縦横比を維持")
        self.lock.setChecked(True)
        center.addWidget(self.lock)
        self.save=Q.QPushButton("この寸法でお気に入り登録")
        self.save.setAutoDefault(False)
        self.save.clicked.connect(lambda:self.register(self.record[0],self.shape))
        center.addWidget(self.save)
        self.remove=Q.QPushButton("登録を解除")
        self.remove.setAutoDefault(False)
        self.remove.clicked.connect(self.forget)
        center.addWidget(self.remove)
        right=Q.QVBoxLayout()
        body.addLayout(right,1)
        right.addWidget(label("配置図　·　上から見た位置","subtitle"))
        self.span=Q.QSpinBox()
        self.span.setRange(10,10000)
        self.span.setValue(180)
        self.span.setSuffix(" mm 四方")
        self.pos=[]
        self.board=Board(self)
        right.addWidget(self.board,1)
        self.span.valueChanged.connect(lambda *_:self.board.update())
        positions=Q.QFormLayout()
        right.addLayout(positions)
        positions.addRow("表示範囲",self.span)
        for key,val in (("中心 X",90),("中心 Y",90),("底面 Z",0)):
            field=Measure()
            field.setRange(-10000,10000)
            field.setValue(val)
            field.setSuffix(" mm")
            field.setAccessibleName(key)
            field.valueChanged.connect(lambda *_:self.board.update())
            positions.addRow(key,field)
            self.pos.append(field)
        tip=label("左の部品を配置図へドラッグ、または図をクリック。灰色は既存部品の外接枠です。")
        tip.setWordWrap(True)
        right.addWidget(tip)
        self.status=label("")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(buttons,"配置する")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self.thumb=Preview()
        self.thumb.resize(300,216)
        self.items.currentRowChanged.connect(self.choose)
        self.tabs.currentChanged.connect(self.reload)
        self.query.textChanged.connect(self.filter)
        self.reload()

    def reload(self,*args):
        self.query.clear()
        self.items.clear()
        self.records=[]
        i=self.tabs.currentIndex()
        if i==0:
            for name,kind,values in PARTS:
                self.records.append((name,kind,values,None,None))
        elif i==1:
            for name,s,path in entries():
                self.records.append((name,"part",dimensions(s),s,path))
        else:
            for doc in App.listDocuments().values():
                for o in doc.Objects:
                    if visible_solid(o) and o.Shape.isValid():
                        self.records.append((doc.Label+" / "+o.Label,"part",dimensions(o.Shape),o.Shape.copy(),None))
        self.remove.setVisible(i==1)
        for name,kind,values,shape,path in self.records:
            self.thumb.set_shape(shape if shape is not None else model(kind,values))
            icon=G.QIcon(self.thumb.grab())
            item=Q.QListWidgetItem(icon,name)
            item.setToolTip(name)
            self.items.addItem(item)
        self.items.setCurrentRow(0 if self.records else -1)
        if not self.records:
            self.choose(-1)

    def filter(self,text):
        match=-1
        for i,r in enumerate(self.records):
            show=text.lower().strip() in r[0].lower()
            self.items.item(i).setHidden(not show)
            if show and match<0:
                match=i
        self.items.setCurrentRow(match)

    def choose(self,i):
        self.shape=None
        self.status.setStyleSheet("color:#54687b")
        self.ok.setEnabled(False)
        self.save.setEnabled(False)
        self.remove.setEnabled(i>=0)
        self.preview.set_shape(None)
        self.board.update()
        if i<0:
            self.title.setText("候補がありません")
            self.status.setText("他の作品は、先にFreeCADで開いてから「開いている文書」を選びます。")
            for name,field in self.fields:
                name.hide()
                field.hide()
            self.lock.hide()
            return
        self.record=self.records[i]
        title,kind,values,shape,path=self.record
        self.title.setText(title[:40])
        self.lock.setVisible(kind=="part")
        for j,(name,field) in enumerate(self.fields):
            name.setVisible(j<len(values))
            field.setVisible(j<len(values))
            if j<len(values):
                name.setText(FIELDS[kind][j])
                field.setAccessibleName(name.text())
                field.blockSignals(True)
                field.setValue(values[j])
                field.blockSignals(False)
        self.update_model()

    def update_model(self,*args):
        name,kind,values,shape,path=self.record
        self.shape=None
        try:
            fields=[f for n,f in self.fields[:len(values)]]
            if kind=="part" and self.sender() in fields and self.lock.isChecked():
                i=fields.index(self.sender())
                ratio=fields[i].value()/values[i]
                for field,v in zip(fields,values):
                    field.blockSignals(True)
                    field.setValue(v*ratio)
                    field.blockSignals(False)
                if any(v*ratio>fields[0].maximum() or v*ratio<fields[0].minimum() for v in values):
                    raise ValueError("変更後の寸法が範囲外です。倍率を調整してください。")
            sizes=[f.value() if abs(f.value()-s)>.000501 else s for f,s in zip(fields,values)]
            candidate=model(kind,sizes,shape)
            self.preview.set_shape(candidate)
            self.shape=candidate
            self.status.setStyleSheet("color:#54687b")
            self.status.setText("独立した立体として配置します。寸法変更は穴も含めた全体の拡大縮小です。" if kind=="part" else
                                "配置確認用の簡略形状です。ねじ山や内部構造は含みません。寸法は実物に合わせて調整してください。")
        except Exception as exc:
            self.preview.set_shape(None)
            self.status.setStyleSheet("color:#b44925")
            self.status.setText(str(exc)[:130])
        self.board.update()
        self.ok.setEnabled(self.shape is not None)
        self.save.setEnabled(self.shape is not None)

    def register(self,name,shape):
        title,ok=Q.QInputDialog.getText(self,"お気に入り登録","部品名（このPCに保存）",Q.QLineEdit.Normal,name)
        if not ok:
            return
        try:
            store(title,shape)
            if self.tabs.currentIndex()==1:
                self.reload()
            else:
                self.tabs.setCurrentIndex(1)
            self.status.setText("登録しました。配置せずに閉じても登録は残ります。")
        except Exception as exc:
            self.status.setText(str(exc)[:140])

    def forget(self):
        path=self.record[4]
        if path and Q.QMessageBox.question(self,"登録を解除",self.record[0]+" をお気に入りから外しますか？",
            Q.QMessageBox.Yes|Q.QMessageBox.No,Q.QMessageBox.No)==Q.QMessageBox.Yes:
            try:
                path.rename(path.with_suffix(".removed"))
                self.reload()
            except OSError as exc:
                self.status.setText(str(exc))

    def insert(self):
        if self.shape is None:
            raise ValueError("部品を選んでください。")
        obj=self.doc.addObject("Part::Feature","LibraryPart")
        obj.Label=self.record[0]
        obj.Shape=place(self.shape,*[b.value() for b in self.pos])
        return obj

def dialog(panel,doc,objects):
    ui=Library(panel,doc,objects)
    try:
        if not (ui.exec() if hasattr(ui,"exec") else ui.exec_()):
            raise InterruptedError()
        return ui.insert()
    finally:
        ui.thumb.deleteLater()
        ui.deleteLater()
