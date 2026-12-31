"""Storage wizard. Only the accepted printable solid enters the document."""
from printcad_design import Q,C,G
import printcad_design as D
from printcad_core import bed_size
from printcad_jig import JigPreview
import printcad_tools as T
import printcad_rack as R
from printcad_hanger import PRESETS


class Preview(JigPreview):
    def set_shape(self,shape,highlight=None):
        import MeshPart
        super().set_shape(None)
        if shape is not None:
            self.center=shape.BoundBox.Center
            mesh=MeshPart.meshFromShape(Shape=shape,LinearDeflection=.13,
                                        AngularDeflection=.38,Relative=False)
            points,faces=mesh.Topology
            self.pts=[p-self.center for p in points]
            self.tris=list(faces)
            # The interactive renderer reserves None for the translucent rail.
            self.faces=[shape]*len(faces)
            self.update()

    def raster(self):
        image=super().raster()
        if self.material_start is not None:
            # Keep the same projection bounds while rendering the model alone.
            triangles=self.tris
            try:
                self.tris=[f for f in triangles if f[0]<self.material_start]
                model=super().raster()
            finally:
                self.tris=triangles
            painter=G.QPainter(image)
            painter.setOpacity(.5)
            painter.drawImage(0,0,model)
            painter.end()
        return image


class Rack(Q.QDialog):
    def __init__(self,parent,mode):
        super().__init__(parent)
        self.mode=mode
        self.setWindowTitle("PrintCAD   /   収納")
        self.setStyleSheet(D.STYLE)
        self.resize(865,620)
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        outer=Q.QHBoxLayout(self)
        scroll=Q.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(335)
        outer.addWidget(scroll)
        form=Q.QWidget()
        scroll.setWidget(form)
        left=Q.QVBoxLayout(form)
        left.addWidget(D.label(R.TOOLS[mode],"heading"))
        self.fields={}
        self.rows={}
        def add(key,title,widget):
            row=Q.QWidget()
            line=Q.QHBoxLayout(row)
            line.setContentsMargins(0,0,0,0)
            if title:
                line.addWidget(D.label(title))
            line.addWidget(widget,1)
            left.addWidget(row)
            self.fields[key]=widget
            self.rows[key]=row
        def number(key,title,value,low,high,integer=False):
            b=Q.QSpinBox() if integer else D.Measure()
            b.setRange(low,high)
            b.setValue(value)
            if not integer:
                b.setSuffix(" mm")
                b.setSingleStep(.1 if high<=10 else 1)
            b.valueChanged.connect(self.schedule)
            add(key,title,b)
        def choice(key,title,items):
            b=Q.QComboBox()
            b.addItems(items)
            b.currentIndexChanged.connect(self.schedule)
            add(key,title,b)
        def toggle(key,title,on=False):
            b=Q.QCheckBox(title)
            b.setChecked(on)
            b.toggled.connect(self.schedule)
            add(key,"",b)
        choice("type","ケース",["Gridfinity","自由寸法"])
        toggle("auto","収納物からサイズを提案")
        for k,s,v in zip("abc",("物の幅","物の奥行","物の高さ"),(30,25,20)):
            number(k,s,v,1,300)
        number("qty","収納する個数",2,1,64,True)
        number("n","横のマス数",2,1,8,True)
        number("m","奥のマス数",1,1,8,True)
        number("units","高さ（1段 7 mm）",5,2,50,True)
        for k,s,v in zip(("w","d","h"),("幅","奥行","高さ"),(85,50,65)):
            number(k,s,v,20,500)
        number("wall","壁厚",2,1.2,4)
        number("cols","横の区画数",1,1,32,True)
        number("rows","奥の区画数",1,1,32,True)
        toggle("rim","積み重ね用の縁",True)
        toggle("magnet","磁石穴　直径 6.2 × 深さ 2.15 mm")
        toggle("screw","M3 用の穴")
        toggle("notch","前面に指掛け")
        toggle("label","背面にラベル棚")
        add("mount","",D.label("取り付け先","heading"))
        mounts=["丸棒・手すり","角棒","板・扉"]
        if mode==2:
            mounts.extend(["机の端・M6クランプ","壁・ネジ固定","丸棒・S字","丸棒・真下に吊るすS字"])
        choice("kind","形状",mounts)
        choice("use","掛ける物",[p[0] for p in PRESETS]+["従来の掛け口"])
        number("hole","ネジ通し穴径",4.5,2,8)
        number("insert","差し込み",40,24,120)
        number("diam","直径",25,3,150)
        number("depth","厚み",20,1,150)
        number("height","高さ",35,2,250)
        number("gap","片側のすき間",.6,.1,5)
        number("t","フックの厚み",5,2,15)
        number("width","フックの幅",22,6,180)
        number("drop","裏側の長さ",25,5,180)
        choice("style","掛け口",["J型","U型","返し付き","ダブル"])
        number("reach","掛け口の内幅",24,6,120)
        number("span","本体の長さ",55,25,250)
        number("lip","先端の立ち上がり",14,2,60)
        number("extra","直線の延長（片側）",0,0,150)
        number("count","フック数",3,2,10,True)
        number("spacing","隣とのすき間",18,4,100)
        toggle("round","全体の角を丸める",True)
        toggle("rib","根元に補強リブ")
        toggle("show","取り付け先を半透明で表示",True)
        left.addStretch()
        right=Q.QVBoxLayout()
        outer.addLayout(right,1)
        right.addWidget(D.label("仕上がり　·　ドラッグで回転","heading"))
        self.preview=Preview()
        self.preview.setMinimumSize(375,230)
        right.addWidget(self.preview,1)
        self.info=D.label("","status")
        self.info.setWordWrap(True)
        right.addWidget(self.info)
        note=D.label("オレンジは取り付け先です。印刷には含まれません。\n耐荷重は未検証です。人を支える用途や落下が危険な場所では使わないでください。" if mode>=2 else
                     "非公式のGridfinity互換機能です。実物互換は未検証です。まず1マスで試してください。","caption")
        note.setWordWrap(True)
        right.addWidget(note)
        box=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(box,"立体を作成")
        self.ok=box.button(Q.QDialogButtonBox.Ok)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        right.addWidget(box)
        if mode==2:
            self.fields["use"].currentIndexChanged.connect(self.preset)
            self.preset(0)
        self.schedule()
        self.render()

    def preset(self,index):
        if index<len(PRESETS):
            for key,value in zip(("width","t","reach","lip"),PRESETS[index][1:]):
                self.fields[key].setValue(value)

    def schedule(self,*args):
        self.ok.setEnabled(False)
        self.body=None
        f=self.fields
        case=self.mode in (0,3)
        grid=self.mode!=3 or f["type"].currentIndex()==0
        auto=case and grid and f["auto"].isChecked()
        visible=set()
        if self.mode==3:
            visible.add("type")
        if self.mode!=2 and grid:
            visible.update(("magnet","screw"))
            if not auto:
                visible.update(("n","m"))
        if case:
            visible.add("wall")
            if grid:
                visible.update(("auto","rim"))
            if auto:
                visible.update(("a","b","c","qty"))
            else:
                visible.update(("cols","rows","notch","label"))
                visible.update(("units",) if grid else ("w","d","h"))
        if self.mode>=2:
            visible.update(("mount","kind","gap","t","width","drop","show"))
            kind=f["kind"].currentIndex()
            visible.add("depth" if kind else "diam")
            if kind==1:
                visible.add("height")
            if self.mode==2:
                visible.update(("use","reach","span"))
                f["use"].model().item(len(PRESETS)).setEnabled(kind<3)
                if kind>=3 and f["use"].currentIndex()==len(PRESETS):
                    f["use"].setCurrentIndex(0)
                use=f["use"].currentIndex()
                if use==len(PRESETS):
                    visible.add("style")
                else:
                    visible.add("lip")
                    visible.add("round")
                    if kind!=5:
                        visible.add("rib")
                    if use in (3,4):
                        visible.add("spacing")
                    if use==4:
                        visible.add("count")
                if kind==3:
                    visible.remove("drop")
                    visible.add("insert")
                if kind==4:
                    visible.difference_update(("drop","depth","gap"))
                    visible.add("hole")
                if kind==5:
                    visible.remove("depth")
                    visible.add("diam")
                if kind==6:
                    visible={"mount","kind","diam","gap","t","width","lip","extra","round","show"}
        for k,row in self.rows.items():
            row.setVisible(k in visible)
        self.timer.start(260)

    def render(self):
        self.timer.stop()
        f=self.fields
        def val(k):
            return f[k].value()
        def on(k):
            return f[k].isChecked()
        grid=self.mode!=3 or f["type"].currentIndex()==0
        n,m,u,cols,rows=[val(k) for k in ("n","m","units","cols","rows")]
        auto=self.mode in (0,3) and grid and on("auto")
        lines=[]
        try:
            if auto:
                n,m,u,cols,rows,a,b=R.recommend(val("a"),val("b"),val("c"),val("qty"),max(val("wall"),2.7 if on("rim") else 0),1.6)
                lines.append(f"提案　{n} × {m} マス・{u} 段　横 {cols} × 奥 {rows} 区画")
                lines.append(f"1個の向き　幅 {a:g} × 奥行 {b:g} mm（片側 1 mm の余裕）")
            if grid and self.mode!=2 and (max(n,m)>8 or n*m>16):
                raise ValueError("一度に作れるのは各方向8マス、合計16マスまでです。")
            kind=f["kind"].currentIndex()
            hanger=None
            use=f["use"].currentIndex()
            if self.mode==2 and use<len(PRESETS):
                hanger=dict(preset=use,lip=val("lip"),rib=on("rib") and kind!=5,
                            rounded=on("round"),count=val("count"),spacing=val("spacing"),diameter=val("hole"))
                if kind==6:
                    hanger["extra"]=val("extra")
                    lines.append("上下の掛け口は同じ内径です。延長すると上下の直線が同じ長さだけ伸びます。")
                elif kind==3:
                    lines.append("別途 M6 ボルト・ナットが必要です。下あごにナットを入れ、下から締めます。")
                elif kind==4:
                    lines.append("ネジ穴は縦に15 mm間隔です。固定ネジは別途用意してください。")
                elif kind==5:
                    lines.append("S字では下側も半円になります。")
                lines.append("側面を下にして、スライサーでサポートの要否を確認してください。")
            body,rail=R.build(self.mode,grid,n,m,u,val("w"),val("d"),val("h"),val("wall"),
                cols,rows,on("rim"),on("magnet"),on("screw"),not auto and on("label"),not auto and on("notch"),
                kind,val("diam" if kind in (0,5,6) else "depth"),100 if kind==2 else val("height"),
                val("gap"),val("t"),val("width"),val("insert" if kind==3 else "drop"),val("reach"),f["style"].currentIndex(),val("span"),hanger)
            self.preview.set_shape(body)
            if rail is not None and on("show"):
                self.preview.show_material(*rail.tessellate(.15))
            b=body.BoundBox
            if kind==6:
                c=body.CenterOfMass
                lines.append(f"掛け口の内径　{val('diam')+2*val('gap'):g} mm　重心の横ずれ（均一密度）　{(c.x**2+c.y**2)**.5:.2f} mm")
            lines.append(f"外寸　{b.XLength:g} × {b.YLength:g} × {b.ZLength:g} mm")
            if any(a>limit for a,limit in zip((b.XLength,b.YLength),bed_size())):
                lines.append("この向きでは設定中のベッドからはみ出します。")
            if self.mode==3:
                lines.append("印刷前にフック下のサポートを確認してください。")
            self.body=body
            self.ok.setEnabled(True)
        except Exception as exc:
            self.preview.set_shape(None)
            lines.append(str(exc))
        self.info.setText("\n".join(lines))


def create(parent,doc,mode):
    dlg=Rack(parent,mode)
    if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()) or dlg.body is None:
        raise InterruptedError()
    return T.solid(doc,R.TOOLS[mode],dlg.body)
