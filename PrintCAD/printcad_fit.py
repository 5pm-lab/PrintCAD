"""Clearance gauge, saved print settings and non-destructive socket cuts."""
import FreeCAD as App
from printcad_core import bed_center
import Part
from printcad_design import Q,C,STYLE,label,actions,Measure
from printcad_paint import Preview
from printcad_core import combine
V=App.Vector
GAPS=(.10,.15,.20,.25,.30,.35)
MATERIALS=("PLA","PETG","ABS","TPU","その他")
PREF="User parameter:BaseApp/Preferences/PrintCAD/Fit"

def default_gap(fallback=.25):
    pref=App.ParamGet(PREF)
    return pref.GetFloat("Gap"+str(pref.GetInt("Material",0)),fallback)

def gauge(marked=False):
    # A single bevel marks the small end, even with the plate upside down.
    corners=[V(x,y,0) for x,y in ((0,0),(84,0),(84,16),(4,16),(0,12),(0,0))]
    strip=Part.Face(Part.makePolygon(corners)).extrude(V(0,0,5))
    for i,g in enumerate(GAPS):
        strip=strip.cut(Part.makeCylinder(4+g,7,V(7+14*i,8,-1)))
    if marked:
        # Seven-segment labels engraved in the top, independent of installed fonts.
        marks=[]
        for i,gap in enumerate(GAPS):
            x=7+14*i
            for j,digit in enumerate(f"{gap:.2f}"):
                if digit==".":
                    marks.append(Part.makeCylinder(.32,.6,V(x-1.4,1.15,4.5)))
                    continue
                origin=x+(-4,0,-.35,2.25)[j]
                for k in {"0":"012345","1":"12","2":"01643","3":"01623","5":"05623"}[digit]:
                    dx,dy,w,h=[(0,2,1.8,.48),(1.32,1,.48,1.48),(1.32,0,.48,1.48),
                               (0,0,1.8,.48),(0,0,.48,1.48),(0,1,.48,1.48),(0,1,1.8,.48)][int(k)]
                    marks.append(Part.makeBox(w,h,.6,V(origin+dx,.8+dy,4.5)))
        strip=strip.cut(marks).removeSplitter()
    pin=Part.makeCylinder(7,2,V(42,-10,0)).fuse(Part.makeCylinder(4,9,V(42,-10,2)))
    result=Part.makeCompound([strip,pin])
    result.translate(bed_center()-V(42,0,0))
    return result

def offset(socket,insert,gap,center):
    if len(insert.Solids)!=1:
        raise ValueError("差し込む側は1つの立体を選んでください。")
    solid=insert.Solids[0].copy()
    if center:
        solid.translate(socket.BoundBox.Center-solid.BoundBox.Center)
    tool=solid.makeOffsetShape(gap,.0001,join=2) if gap else solid
    if tool.isNull() or not tool.isValid() or len(tool.Solids)!=1 or (gap and tool.Volume<=solid.Volume):
        raise ValueError("すき間を作れません。値を小さくしてください。")
    shape=socket.cut(tool)
    if shape.isNull() or not shape.Solids or not shape.isValid() or shape.Volume<1e-7:
        raise ValueError("受け側が残りません。部品の順番や位置を確認してください。")
    if socket.Volume-shape.Volume<1e-7:
        raise ValueError("削る部分がありません。重ねるか「中心を合わせる」を試してください。")
    if len(shape.Shells)>len(socket.Shells) and len(shape.Solids)==len(socket.Solids):
        raise ValueError("立体内部に閉じた空洞ができます。差し込む部品を外まで伸ばすか移動してください。")
    return shape,tool

def lid_preview(params,g):
    x,y,t=params.OuterX.Value,params.OuterY.Value,params.Wall.Value
    a=t+g
    b=2*t+g
    plate=Part.makeBox(x,y,t)
    rim=Part.makeBox(x-2*a,y-2*a,t,V(a,a,t))
    hollow=Part.makeBox(x-2*b,y-2*b,3*t,V(b,b,0))
    return plate.fuse(rim.cut(hollow))

def case_parameters(pair):
    if len(pair)!=2 or {o.TypeId for o in pair}!={"Part::Cut","Part::Fuse"}:
        return None
    shared=set(o.Name for o in pair[0].OutListRecursive)
    for o in pair[1].OutListRecursive:
        if (o.Name in shared and o.Name.startswith("CaseDimensions") and
                all(hasattr(o,k) for k in ("Clearance","OuterX","OuterY","BodyHeight","Wall"))):
            return o

class Fit(Q.QDialog):
    def __init__(self,parent,objects,marked=False):
        super().__init__(parent)
        self.setWindowTitle("はめ合い調整")
        self.setStyleSheet(STYLE)
        self.resize(730,430)
        self.pair=objects[:] if len(objects)==2 else []
        self.params=case_parameters(self.pair)
        self.pref=App.ParamGet(PREF)
        self.tool=None
        self.sample=gauge(marked)
        root=Q.QVBoxLayout(self)
        root.setContentsMargins(18,16,18,14)
        root.addWidget(label("はめ合い調整","brand"))
        layout=Q.QHBoxLayout()
        root.addLayout(layout,1)
        controls=Q.QWidget()
        controls.setFixedWidth(317)
        form=Q.QFormLayout(controls)
        form.setContentsMargins(0,6,12,6)
        form.setSpacing(10)
        form.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
        layout.addWidget(controls)
        self.preview=Preview()
        layout.addWidget(self.preview,1)
        self.mode=Q.QComboBox()
        self.mode.addItems(["ケースと蓋のすき間" if self.params else "2部品のはめ合い","テストピースを作る","印刷結果を記録"])
        if not self.pair:
            self.mode.setCurrentIndex(1)
        form.addRow("目的",self.mode)
        self.pieces=label("","subtitle")
        self.pieces.setWordWrap(True)
        form.addRow(self.pieces)
        self.flip=Q.QPushButton("受け側と差し込む側を入れ替え")
        self.flip.setAutoDefault(False)
        self.flip.clicked.connect(self.swap)
        form.addRow(self.flip)
        self.align=Q.QCheckBox("工具の中心を受け側の中心に合わせる")
        form.addRow(self.align)
        self.material=Q.QComboBox()
        self.material.addItems(MATERIALS)
        self.material.setCurrentIndex(max(0,min(4,self.pref.GetInt("Material",0))))
        form.addRow("材料",self.material)
        self.preset=Q.QComboBox()
        self.preset.addItems(["保存値・自由指定","きつめ　0.10 mm","標準　0.20 mm","ゆるめ　0.30 mm"])
        form.addRow("目安",self.preset)
        self.gap=Measure()
        self.gap.setDecimals(3)
        self.gap.setRange(0,5)
        self.gap.setSingleStep(.05)
        self.gap.setSuffix(" mm")
        self.gap.setValue(self.params.Clearance.Value if self.params else default_gap(.2))
        form.addRow("片側のすき間",self.gap)
        self.tip=label("")
        self.tip.setWordWrap(True)
        form.addRow(self.tip)
        self.status=label("","status")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(buttons)
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        buttons.accepted.connect(self.finish)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.preview_now)
        self.mode.currentIndexChanged.connect(self.update_mode)
        self.material.currentIndexChanged.connect(self.material_changed)
        self.preset.currentIndexChanged.connect(self.pick_gap)
        self.gap.valueChanged.connect(self.manual)
        self.align.toggled.connect(self.schedule)
        self.update_mode()

    def swap(self):
        self.pair.reverse()
        self.update_mode()

    def update_mode(self,*args):
        i=self.mode.currentIndex()
        if i==2 and args:
            self.material_changed()
        general=not i and bool(self.pair) and self.params is None
        self.flip.setVisible(general)
        self.align.setVisible(general)
        self.pieces.setVisible(general)
        if general:
            self.pieces.setText("受け側　"+self.pair[0].Label+"\n差し込む側　"+self.pair[1].Label)
        self.ok.setText(["適用","作成","保存"][i])
        for field in (self.gap,self.material,self.preset):
            field.setEnabled(i!=1)
        guide="角を落とした側から順に、片側 0.10・0.15・0.20・0.25・0.30・0.35 mm。付属の直径8 mmのピンで試します。"
        if i==0:
            msg="元のケース寸法で蓋のはめ込みを更新します。" if self.params else "差し込む部品を全方向に広げた工具で受け側を削ります。元の位置と形は残ります。"
            if not self.pair:
                msg="一度閉じて、受け側、差し込む側の順にCtrlで2部品を選びます。"
        else:
            msg=guide+(" 印刷後、ここで「印刷結果を記録」を選びます。" if i==1 else " 保存した材料の値を次回のはめ合いと新規ケースに使用します。")
        self.tip.setText(msg)
        self.preview_now()

    def material_changed(self,*args):
        self.preset.setCurrentIndex(0)
        self.gap.setValue(self.pref.GetFloat("Gap"+str(self.material.currentIndex()),.2))
        self.schedule()

    def pick_gap(self,i):
        if i:
            self.gap.setValue((0,.1,.2,.3)[i])
        self.schedule()

    def manual(self,*args):
        i=self.preset.currentIndex()
        if i and abs(self.gap.value()-(0,.1,.2,.3)[i])>1e-6:
            self.preset.setCurrentIndex(0)
        self.schedule()

    def schedule(self,*args):
        self.ok.setEnabled(False)
        self.timer.start(130)

    def preview_now(self):
        self.timer.stop()
        self.ok.setEnabled(False)
        self.status.setStyleSheet("color:#08776d")
        i=self.mode.currentIndex()
        g=self.gap.value()
        try:
            if i:
                shape=self.sample
                text="テスト用プレートとピンをまとめて出力できます。" if i==1 else f"{self.material.currentText()}　片側 {g:g} mm を記録します。"
            elif not self.pair:
                raise ValueError("2部品を選ぶと調整を開始できます。")
            elif self.params:
                p=self.params
                if min(p.OuterX.Value,p.OuterY.Value)<=4*p.Wall.Value+2*g:
                    raise ValueError("すき間が大きすぎます。")
                shape=lid_preview(p,g)
                text=f"変更後の蓋　片側 {p.Clearance.Value:g} → {g:g} mm"
            else:
                shape,self.tool=offset(self.pair[0].Shape,self.pair[1].Shape,g,self.align.isChecked())
                text=f"加工後の受け側　片側 {g:g} mm　・　削る量 {self.pair[0].Shape.Volume-shape.Volume:.2f} mm³"
            self.preview.set_shape(shape)
            self.status.setText(text)
            self.ok.setEnabled(True)
        except Exception as exc:
            self.preview.set_shape(None)
            self.status.setStyleSheet("color:#b44925")
            self.status.setText(str(exc)[:150])

    def finish(self):
        self.preview_now()
        if self.ok.isEnabled():
            self.accept()

    def commit(self,doc):
        if self.mode.currentIndex()==1:
            obj=doc.addObject("Part::Feature","FitGauge")
            obj.Label="はめ合い試験　0.10 ～ 0.35 mm（角落とし側から）"
            obj.Shape=self.sample
            return obj,[]
        if self.mode.currentIndex()==2:
            i=self.material.currentIndex()
            self.pref.SetFloat("Gap"+str(i),self.gap.value())
            self.pref.SetInt("Material",i)
            raise InterruptedError()
        if self.params:
            self.params.Clearance=self.gap.value()
            doc.recompute()
            return self.pair[0],self.pair[1:]
        cutter=doc.addObject("Part::Feature","FitTool")
        cutter.Label=f"はめ合い工具　片側 {self.gap.value():g} mm"
        cutter.Shape=self.tool
        doc.recompute()
        result=combine(self.pair[0],cutter,True)
        result.Label=self.pair[0].Label+"（はめ合い）"
        return result,[]

def dialog(panel,doc,objects,marked=False):
    dlg=Fit(panel,objects,marked)
    try:
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            raise InterruptedError()
        if dlg.mode.currentIndex()==2:
            import FreeCADGui
            FreeCADGui.getMainWindow().statusBar().showMessage("印刷結果を保存しました。新しいケースにも適用されます。",4500)
        return dlg.commit(doc)
    finally:
        dlg.timer.stop()
        dlg.deleteLater()
