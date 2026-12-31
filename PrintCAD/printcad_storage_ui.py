"""Case wizard. Only the accepted pair enters the active document."""
import math
from printcad_design import Q,C
import printcad_design as D
from printcad_core import bed_size
from printcad_fit import default_gap
from printcad_jig import JigPreview
from printcad_stack import MODES
from printcad_storage import plain,plans,build,printing
import printcad_tools as T


class Storage(Q.QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle("ケースと蓋")
        self.setStyleSheet(D.STYLE+"""
        QListWidget{background:white;border:1px solid #cbd8e1;border-radius:7px;outline:0}
        QListWidget::item{padding:5px;border-bottom:1px solid #e5ecf0}
        QListWidget::item:selected{background:#d5efeb;color:#07594f}
        """)
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.finished.connect(lambda *_:self.timer.stop())
        layout=Q.QHBoxLayout(self)
        layout.setSpacing(16)
        panel=Q.QWidget()
        scroll=Q.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(Q.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(332)
        scroll.setWidget(panel)
        left=Q.QFormLayout(panel)
        left.setContentsMargins(2,0,6,5)
        left.setSpacing(5)
        left.setFormAlignment(C.Qt.AlignTop)
        left.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
        layout.addWidget(scroll)
        right=Q.QVBoxLayout()
        layout.addLayout(right,1)
        left.addRow(D.label("01　サイズの決め方","heading"))
        self.rows={}
        def add(title,b):
            label=D.label(title)
            left.addRow(label,b)
            self.rows[b]=label
            return b
        def combo(name,options):
            b=Q.QComboBox()
            b.addItems(options)
            b.currentIndexChanged.connect(self.changed)
            return add(name,b)
        def measure(name,value,lo=.1,hi=10000,integer=False):
            b=Q.QSpinBox() if integer else D.Measure()
            if not integer:
                b.setDecimals(3)
                b.setSingleStep(.1 if value<5 else 1)
                b.setSuffix(" mm")
            b.setRange(lo,hi)
            b.setValue(value)
            b.setKeyboardTracking(False)
            b.valueChanged.connect(self.changed)
            return add(name,b)
        def toggle(name,on=False):
            b=Q.QCheckBox(name)
            b.setChecked(on)
            b.toggled.connect(self.changed)
            left.addRow(b)
            return b
        self.source=combo("基準",["外寸から作る","内寸から作る","収納物から作る"])
        self.kind=combo("収納物",["直方体","円柱（立てて収納）","六角柱（立てて収納）"])
        self.read=Q.QWidget()
        imports=Q.QHBoxLayout(self.read)
        imports.setContentsMargins(0,0,0,0)
        for name,stl in (("選択した立体の外寸",False),("STL の外寸",True)):
            btn=Q.QPushButton(name)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda _,file=stl:self.read_size(file))
            imports.addWidget(btn)
        left.addRow(self.read)
        self.x=measure("幅",80)
        self.y=measure("奥行き",55)
        self.z=measure("高さ",25)
        self.qty=measure("収納個数",6,1,64,True)
        self.fit=combo("取り出しやすさ",["標準　0.5 mm","ぴったり　0.2 mm","ゆったり　1 mm","自分で指定"])
        self.space=measure("物の片側すき間",.5,0,100)
        self.divider=combo("仕切り",["物と同じ高さ","半分の高さ","なし"])
        self.mode=combo("箱の積み重ね",["なし"]+list(MODES))
        self.details=toggle("詳細設定　肉厚・すき間・重ね方")
        self.wall=measure("肉厚・蓋厚",2)
        self.gap=measure("蓋の片側すき間",default_gap(),0)
        self.above=measure("上の余裕",1,0,100)
        self.layers=combo("縦に重ねる",["重ねない","最大 2 個","最大 3 個","最大 4 個"])
        self.rotate=toggle("平面で 90° 回転した候補も探す",True)
        self.push=toggle("底に押し出し用の穴を開ける")
        self.stack=toggle("積み重ね対応（スタッキング・モジュール）")
        self.hint=D.label("","caption")
        self.hint.setFixedWidth(302)
        self.hint.setWordWrap(True)
        self.hint.setSizePolicy(Q.QSizePolicy.Preferred,Q.QSizePolicy.Maximum)
        left.addRow(self.hint)
        right.addWidget(D.label("02　仕上がりを確認","heading"))
        self.preview=JigPreview()
        self.preview.setMinimumSize(340,175)
        right.addWidget(self.preview,1)
        row=Q.QHBoxLayout()
        self.show_items=Q.QCheckBox("収納物を表示（確認用）")
        self.show_items.setChecked(True)
        self.closed=Q.QCheckBox("蓋を閉じる")
        for b in (self.show_items,self.closed):
            row.addWidget(b)
            b.toggled.connect(self.draw)
        row.addStretch()
        right.addLayout(row)
        self.heading=D.label("","subtitle")
        right.addWidget(self.heading)
        self.list=Q.QListWidget()
        self.list.setFixedHeight(115)
        self.list.currentRowChanged.connect(self.schedule)
        right.addWidget(self.list)
        self.info=D.label("","status")
        self.info.setWordWrap(True)
        self.info.setMinimumWidth(420)
        right.addWidget(self.info)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"作成")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        right.addWidget(buttons)
        self.resize(858,624)
        self.memo={}
        self.last=0
        self.source.currentIndexChanged.disconnect(self.changed)
        self.source.currentIndexChanged.connect(self.switch)
        self.changed()

    def read_size(self,file):
        try:
            if file:
                import Mesh
                path=Q.QFileDialog.getOpenFileName(self,"収納物の外寸を取得（mm）","","STL (*.stl)")[0]
                if not path:
                    return
                bb=Mesh.Mesh(path).BoundBox
            else:
                import FreeCADGui as Gui
                selected=Gui.Selection.getSelection()
                if len(selected)!=1 or not hasattr(selected[0],"Shape"):
                    raise ValueError("一度閉じて、収納したい立体を1個選んでから開いてください。")
                bb=selected[0].Shape.BoundBox
            sizes=[math.ceil(v*1000)/1000 for v in (bb.XLength,bb.YLength,bb.ZLength)]
            if min(sizes)<.1 or max(sizes)>10000:
                raise ValueError("外寸が入力範囲（0.1〜10000 mm）を超えています。")
            self.kind.setCurrentIndex(0)
            for field,value in zip((self.x,self.y,self.z),sizes):
                field.setValue(value)
            self.read.setToolTip("現在の向きで外寸を測り、直方体として計算します。")
        except Exception as err:
            Q.QMessageBox.warning(self,"外寸を取得できません",str(err))

    def switch(self,index):
        self.memo[self.last]=(self.x.value(),self.y.value(),self.z.value())
        self.last=index
        for b,v in zip((self.x,self.y,self.z),self.memo.get(index,[(80,55,25),(76,51,21),(40,25,15)][index])):
            b.blockSignals(True)
            b.setValue(v)
            b.blockSignals(False)
        self.changed()

    def changed(self,*_):
        item=self.source.currentIndex()==2
        inner=self.source.currentIndex()==1
        kind=self.kind.currentIndex() if item else 0
        for b in (self.kind,self.qty,self.fit,self.space,self.above,self.divider,self.layers,self.mode):
            self.rows[b].setVisible(item)
            b.setVisible(item)
        for b in (self.list,self.show_items,self.details,self.read):
            b.setVisible(item)
        expanded=self.details.isChecked()
        for b in (self.wall,self.gap,self.above,self.layers):
            visible=(item and expanded) or (not item and b in (self.wall,self.gap))
            self.rows[b].setVisible(visible)
            b.setVisible(visible)
        self.push.setVisible(item and expanded)
        self.space.setVisible(item and self.fit.currentIndex()==3)
        self.rows[self.space].setVisible(item and self.fit.currentIndex()==3)
        self.rotate.setVisible(item and expanded and not kind)
        self.push.setEnabled(self.mode.currentIndex()==0)
        self.stack.setVisible(not item)
        self.stack.setEnabled(not inner)
        self.rows[self.x].setText(["幅","直径","対角の長さ"][kind] if item else "内幅" if inner else "外幅")
        self.rows[self.y].setVisible(not kind)
        self.y.setVisible(not kind)
        self.rows[self.y].setText("内奥行き" if inner else "奥行き")
        self.rows[self.z].setText("物の高さ" if item else "有効高さ" if inner else "本体高さ")
        self.hint.setText(("立体と STL は現在の向きの外寸を直方体として使います。仕切り厚は肉厚と共通です。作成後の寸法変更は再作成です。" if item else
            "有効高さは底から蓋の突起まで。積み重ねの詳細設定は外寸から開けます。" if inner else
            "蓋を除いた本体の大きさです。積み重ねをオンにすると、次の画面で方式やマス数を選べます。"))
        self.ok.setText("積み重ね設定へ" if self.last==0 and self.stack.isChecked() else "作成")
        w,d=bed_size()
        self.heading.setText(f"並べ方　｜　横 × 奥行 × 段　・　ベッド {w:g} × {d:g} mm" if item else "ドラッグで回転　・　蓋は印刷用に別部品として作成")
        if item:
            a=self.x.value()
            b=[self.y.value(),a,a*math.sqrt(3)/2][kind]
            self.margin=[.5,.2,1.,self.space.value()][self.fit.currentIndex()]
            self.bar=self.wall.value() if self.divider.currentIndex()!=2 else 0
            self.options=plans((a,b,self.z.value()),self.qty.value(),self.wall.value(),self.margin,
                               self.above.value(),self.bar,not kind and self.rotate.isChecked(),
                               self.layers.currentIndex()+1,self.mode.currentIndex()-1,(w,d))
            self.list.blockSignals(True)
            self.list.clear()
            for i,p in enumerate(self.options):
                tag="範囲外" if not p.fits else f"{p.boxes}箱に分割" if p.boxes>1 else "おすすめ" if not i else "範囲内"
                self.list.addItem(f"{tag}　{p.cols} × {p.rows} × {p.levels}　 {p.x:.1f} × {p.y:.1f} mm"+("　90°" if p.turned else ""))
            self.list.setCurrentRow(0)
            self.list.blockSignals(False)
            self.schedule()
        else:
            self.timer.stop()
            self.render()

    def schedule(self,*_):
        self.ok.setEnabled(False)
        self.info.setText("配置を計算しています…")
        self.timer.start(180)

    def draw(self,*_):
        if not self.shapes:
            return
        body,lid,items=self.shapes
        self.preview.set_shape(body)
        overlay=lid if self.closed.isChecked() else items if self.show_items.isChecked() else None
        if overlay is not None:
            self.preview.show_material(*overlay.tessellate(.12))

    def render(self):
        self.ok.setEnabled(False)
        self.shapes=None
        t,g=self.wall.value(),self.gap.value()
        bed=bed_size()
        try:
            if self.last==2:
                p=self.options[self.list.currentRow()]
                mode=self.mode.currentIndex()-1
                self.shapes=build(p,t,g,self.margin,self.bar,mode,self.kind.currentIndex(),
                                  .5 if self.divider.currentIndex()==1 else 1.,
                                  self.push.isEnabled() and self.push.isChecked())
                x,y=p.x,p.y
                detail=f"1箱に {p.count} 個　・　箱と蓋を1組作成"
                if p.boxes>1:
                    detail+=f"（同じ箱を {p.boxes} 個印刷）"
                if mode>=0:
                    detail+="\n"+("蓋付き" if mode==2 else "蓋なし")+"で積み重ね　深さ 2 mm・ガイド厚 1.6 mm"
            else:
                x,y,h=self.x.value(),self.y.value(),self.z.value()
                if self.last==1:
                    x,y,h=x+2*t,y+2*t,h+2*t
                self.dims=(x,y,h,t,g)
                self.shapes=(*plain(*self.dims),None)
                detail=f"内寸（蓋の突起まで）  {x-2*t:g} × {y-2*t:g} × {h-2*t:g} mm"
            body,lid,_=self.shapes
            self.draw()
            w,d=bed
            pair=(2*x+4<=w and y<=d) if x<=y else (2*y+4<=d and x<=w)
            note="ベッドの幅・奥行きを超えます" if x>w or y>d else "箱と蓋は別々の印刷を推奨" if not pair else "ベッド平面内"
            self.info.setStyleSheet("color:#09685f" if pair else "color:#a44117")
            self.info.setText(f"蓋込み外寸　{x:g} × {y:g} × {lid.BoundBox.ZMax:g} mm\n{detail}\n{note}　・　形状体積 {(body.Volume+lid.Volume)/1000:.1f} cm³")
            self.ok.setEnabled(True)
        except Exception as err:
            self.preview.set_shape(None)
            self.info.setStyleSheet("color:#a44117")
            self.info.setText("寸法を確認してください。"+str(err))

    def accept(self):
        if self.timer.isActive():
            self.timer.stop()
            self.render()
        if self.ok.isEnabled():
            super().accept()


def create(parent,doc):
    dlg=Storage(parent)
    if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
        raise InterruptedError()
    if dlg.last==2:
        pair=printing(*dlg.shapes[:2],dlg.mode.currentIndex()-1)
        return tuple(T.solid(doc,name,s) for name,s in zip(("収納ケース","収納ケースの蓋"),pair))
    if dlg.last==0 and dlg.stack.isChecked():
        import printcad_stack_ui
        return printcad_stack_ui.create(parent,doc,dlg.dims)
    return T.case_pair(doc,*dlg.dims)
