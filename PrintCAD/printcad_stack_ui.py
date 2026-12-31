"""Stack settings and a document-free assembly preview."""
from printcad_design import Q,C
import printcad_design as D
from printcad_stack import Stack,MODES,HINTS
from printcad_paint import Preview
from printcad_tools import solid
from printcad_core import bed_size
from printcad_fit import MATERIALS, PREF
import FreeCAD as App


class Settings(Q.QDialog):
    def __init__(self,parent,dims):
        super().__init__(parent)
        self.dims=dims
        self.setWindowTitle("ケースと蓋  /  積み重ね")
        self.setStyleSheet(D.STYLE)
        layout=Q.QHBoxLayout(self)
        left=Q.QFormLayout()
        left.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
        layout.addLayout(left)
        right=Q.QVBoxLayout()
        layout.addLayout(right,1)
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        left.addRow(D.label("積み重ね設定","heading"))
        self.mode=Q.QComboBox()
        self.mode.addItems(MODES)
        left.addRow("方式",self.mode)
        self.tip=D.label("")
        self.tip.setFixedWidth(280)
        self.tip.setWordWrap(True)
        left.addRow(self.tip)
        def number(name,default,lo,hi,unit=" mm"):
            b=Q.QSpinBox() if unit!=" mm" else D.Measure()
            if unit==" mm":
                b.setDecimals(3)
                b.setSingleStep(.1)
            b.setRange(lo,hi)
            b.setSuffix(unit)
            b.setValue(default)
            b.setKeyboardTracking(False)
            b.valueChanged.connect(self.changed)
            left.addRow(name,b)
            return b
        def toggle(name,on=False):
            b=Q.QCheckBox(name)
            b.setChecked(on)
            b.toggled.connect(self.changed)
            left.addRow(b)
            return b
        self.depth=number("はめ込み深さ",2,.5,15)
        self.gap=number("片側のすき間",dims[4],0,5)
        material=Q.QComboBox()
        material.addItem("入力値を使用")
        material.addItems(MATERIALS)
        material.setToolTip("「はめ合い調整」に記録した値を呼び出します。未記録なら仮の値です。")
        pref=App.ParamGet(PREF)
        material.currentIndexChanged.connect(lambda i: self.gap.setValue(
            pref.GetFloat("Gap"+str(i-1),.30) if i else dims[4]))
        left.addRow("材料別の記録",material)
        self.guide=number("ガイド厚",1.6,.6,10)
        self.radius=number("角の半径",0,0,100)
        self.bevel=toggle("底の差し込み口に 45° の面取り",True)
        self.mod=toggle("モジュール式（マスごとに仕切る）")
        self.pitch=number("基準サイズ",50,15,500)
        self.nx=number("横",2,1,4," マス")
        self.ny=number("奥行き",1,1,4," マス")
        self.small=toggle("上段に 1 × 1 の箱を並べて確認")
        self.n=number("確認する段数",3,1,6," 段")
        self.sample=toggle("試し刷り用に角の一組だけ作る")
        self.mode.currentIndexChanged.connect(self.changed)
        self.mode.setToolTip("蓋を毎段使う場合は「蓋かみ合わせ式」を選んでください。")
        self.gap.setToolTip("蓋と積み重ねに共通です。材料に合わせて試し刷りで調整してください。")
        self.pitch.setToolTip("外寸は基準サイズ × マス数 − 0.4 mm。隣の箱との間を 0.4 mm 空けます。")
        right.addWidget(D.label("組み立て確認  ·  ドラッグで回転","heading"))
        self.preview=Preview()
        self.preview.setMinimumSize(320,210)
        right.addWidget(self.preview,1)
        self.split=Q.QCheckBox("上下を離して見る")
        self.split.toggled.connect(self.changed)
        right.addWidget(self.split)
        self.info=D.label("","status")
        self.info.setWordWrap(True)
        self.info.setMinimumWidth(330)
        right.addWidget(self.info)
        note=D.label("作成するのは下段の箱と蓋を各1個です。上段は確認専用です。\n作成後は固定形状です。寸法を変える場合は作り直してください。\n底や蓋の張り出しはスライサーでサポートの要否を確認してください。")
        note.setWordWrap(True)
        right.addWidget(note)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"箱と蓋を作成")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        right.addWidget(buttons)
        self.resize(820,620)
        self.changed()
        self.timer.stop()
        self.refresh()
        self.finished.connect(lambda *_: self.timer.stop())

    def changed(self,*args):
        self.ok.setEnabled(False)
        self.ok.setText("試し刷り一組を作成" if self.sample.isChecked() else "箱と蓋を作成")
        self.tip.setText(HINTS[self.mode.currentIndex()])
        for b in (self.pitch,self.nx,self.ny,self.small):
            b.setEnabled(self.mod.isChecked())
        self.info.setText("形状を確認しています…")
        self.timer.start(280)

    def refresh(self):
        try:
            dims=list(self.dims)
            dims[4]=self.gap.value()
            pitch=self.pitch.value() if self.mod.isChecked() else 0
            mode=self.mode.currentIndex()
            args=(dims,mode,self.depth.value(),self.guide.value(),self.radius.value(),self.bevel.isChecked(),pitch)
            s=Stack(*args,self.nx.value(),self.ny.value())
            n=self.n.value()
            unit=Stack(*args) if pitch and self.small.isChecked() and n>1 else None
            self.parts=s.printing(self.sample.isChecked())
            shape=s.preview(n,self.split.isChecked(),unit)
            self.preview.set_shape(shape)
            w,d=bed_size()
            msg=f"本体外寸  {s.x:g} × {s.y:g} × {s.h+s.depth:g} mm（底の突起込み）\n"
            msg+=f"{n}段  合計 {s.total+(n-1)*s.step:g} mm  ·  "+("各段に蓋" if mode==2 else "蓋なし")+"  ·  かみ合わせ確認済み"
            if pitch:
                msg+=f"\nマス間のすき間 0.4 mm。1 × 1 の外幅は {pitch-.4:g} mm。"
            if not dims[4]:
                msg+="\nすき間がゼロです。印刷時にはまらないことがあります。"
            if self.sample.isChecked():
                msg+="\n出力対象は底の角と受けの角のみです。"
            if any(o.BoundBox.XMin<0 or o.BoundBox.YMin<0 or o.BoundBox.XMax>w or o.BoundBox.YMax>d for o in self.parts):
                msg+="\nベッドを超えます。別々の印刷や寸法変更を検討してください。"
            self.info.setText(msg)
            self.ok.setEnabled(True)
        except Exception as err:
            self.preview.set_shape(None)
            self.info.setText("作成できません。"+str(err))
            self.ok.setEnabled(False)


def create(parent,doc,dims):
    dlg=Settings(parent,dims)
    if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
        raise InterruptedError()
    name=MODES[dlg.mode.currentIndex()]
    labels=("試し刷り・底","試し刷り・受け") if dlg.sample.isChecked() else ("ケース","蓋")
    return tuple(solid(doc,label+"（"+name+"）",shape) for label,shape in zip(labels,dlg.parts))
