import os
import tempfile
import FreeCAD as App
import FreeCADGui as Gui
try:
    from PySide6 import QtCore as C, QtWidgets as Q
except ImportError:
    from PySide2 import QtCore as C, QtWidgets as Q
import printcad_tools as T
import printcad_review as Review
import printcad_finish as Finish
import printcad_design as D
import printcad_print as Print
import printcad_image as ImageTools
import printcad_view as ViewTools
import printcad_templates as Templates
from printcad_core import valid
from pivy import coin
import printcad_core as M
import printcad_edit as Edit
import printcad_holes as Holes

panel = None
V = App.Vector
labels = {"Length":"横幅","Width":"奥行","Height":"高さ","Radius":"直径"}

GRID_STEPS=(1,2,5,10,20,50,100)

def grid_fade(camera):
    # Evaluate with Coin's camera on every frame, not the panel's 250 ms poll.
    rotation=coin.SoComposeMatrix()
    rotation.rotation.connectFrom(camera.orientation)
    normal=coin.SoTransformVec3f()
    normal.matrix.connectFrom(rotation.matrix)
    normal.vector.setValue(0,0,1)
    fade=coin.SoCalculator()
    fade.A.connectFrom(normal.direction)
    fade.expression.setValue("ta=fabs(A[2])*5; tb=ta>1?1:ta; oa=1-tb*tb*(3-2*tb)")
    return fade

def bed(camera,step=20,highlight=True):
    """World-aligned display lines only. Never add geometry to the document."""
    root=coin.SoSeparator()
    # Keep the exact projection, but don't clip the floor to the model's depth.
    perspective=isinstance(camera,coin.SoPerspectiveCamera)
    floor=coin.SoPerspectiveCamera() if perspective else coin.SoOrthographicCamera()
    for field in ("position","orientation","aspectRatio","viewportMapping","focalDistance",
                  "heightAngle" if perspective else "height"):
        getattr(floor,field).connectFrom(getattr(camera,field))
    floor.nearDistance=.01 if perspective else -100000
    floor.farDistance=100000
    root.addChild(floor)
    depth=coin.SoDepthBuffer()
    depth.getField("write").setValue(False)
    root.addChild(depth)
    blend=coin.SoTransparencyType()
    blend.value=coin.SoTransparencyType.BLEND
    root.addChild(blend)
    lighting=coin.SoLightModel()
    lighting.model=coin.SoLightModel.BASE_COLOR
    root.addChild(lighting)
    fade=grid_fade(camera)
    pick=coin.SoPickStyle()
    pick.style=coin.SoPickStyle.UNPICKABLE
    root.addChild(pick)
    minor=coin.SoCalculator()
    minor.a.connectFrom(fade.oa)
    minor.b.connectFrom(camera.focalDistance if perspective else camera.height)
    minor.expression.setValue(f"ta=b/{step}.0; tb=ta<55?0:(ta>125?1:(ta-55)/70); oa=a+(1-a)*tb*tb*(3-2*tb)")
    groups=[[] for _ in range(7)]
    def segment(group,x,y,u,v):
        groups[group].extend([(x,y,-.05),(u,v,-.05)])
    w,d=M.bed_size()
    extent=max(1000,int(max(w,d)/100+1)*100)
    for i in range(-extent,extent+1,step):
        major=int(i%(5*step)==0)
        for vertical,limit,length in ((True,w,d),(False,d,w)):
            spans=[(-extent,extent,major)]
            if highlight and 0<=i<=limit:
                spans=[(-extent,0,major),(length,extent,major)]
                if 0<i<limit:
                    spans.append((0,length,major+2))
            for lo,hi,tone in spans:
                if vertical:
                    segment(tone,i,lo,i,hi)
                else:
                    segment(tone,lo,i,hi,i)
    if highlight:
        for x in (0,w):
            segment(4,x,0,x,d)
        for y in (0,d):
            segment(4,0,y,w,y)
        surface=coin.SoSeparator()
        tint=coin.SoMaterial()
        tint.diffuseColor=(.38,.76,.73)
        opacity=coin.SoCalculator()
        opacity.a.connectFrom(fade.oa)
        opacity.expression.setValue("oa=.93+.07*a")
        tint.transparency.connectFrom(opacity.oa)
        corners=coin.SoCoordinate3()
        corners.point.setValues(0,4,[(0,0,-.06),(w,0,-.06),(w,d,-.06),(0,d,-.06)])
        for item in (tint,corners,coin.SoFaceSet()):
            surface.addChild(item)
        root.addChild(surface)
    segment(5,-extent,0,extent,0)
    segment(6,0,-extent,0,extent)
    for index,(coords,rgb) in enumerate(zip(groups,[(.85,.88,.90),(.65,.72,.77),(.72,.84,.84),(.39,.65,.66),(.10,.51,.52),(.78,.38,.36),(.18,.55,.41)])):
        if not coords:
            continue
        color=coin.SoMaterial()
        color.diffuseColor=rgb
        color.transparency.connectFrom(minor.oa if index in (0,2) else fade.oa)
        root.addChild(color)
        style=coin.SoDrawStyle()
        style.lineWidth=1 if index in (0,2) else 2 if index==4 else 1.5
        root.addChild(style)
        points=coin.SoCoordinate3()
        points.point.setValues(0,len(coords),coords)
        root.addChild(points)
        lines=coin.SoLineSet()
        count=len(coords)//2
        lines.numVertices.setValues(0,count,[2]*count)
        root.addChild(lines)
    origin=coin.SoCoordinate3()
    origin.point.setValue(0,0,0)
    marker=coin.SoDrawStyle()
    marker.pointSize=7
    for item in (origin,marker,coin.SoPointSet()):
        root.addChild(item)
    # This grid must be the first child so only its own bounds are discarded.
    reset=coin.SoResetTransform()
    reset.whatToReset=coin.SoResetTransform.BBOX
    root.addChild(reset)
    return root


prefs = App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD")
from printcad_rack import TOOLS as RACK_TOOLS
types = {"四角柱":"Part::Box","円柱":"Part::Cylinder","球":"Part::Sphere"}
groups = [
    ("基本の形","作成",["四角柱","円柱","正多角柱","長円柱","球","ケースと蓋","ペイントスケッチ","部品ライブラリ"]),
    ("ファイルから作る","作成",["STLを再作成"]),
    ("画像から作る","作成",["SVGハンコ","輪郭を立体化","写真の浮き彫り","なぞって作る","実寸で作る"]),
    ("収納・整理","作成",["仕切りトレー","積み重ね箱","工具スタンド","電池トレー"]),
    ("規格部品・DIY","作成",[k for k in Templates.TEMPLATES if k not in ("仕切りトレー","積み重ね箱","工具スタンド","電池トレー")]),
    ("形を変える","加工",["加工履歴","スケッチ再編集","寸法変更","面を伸縮","角丸","面取り","空洞化","文字入れ"]),
    ("穴をあける","加工",["貫通穴","面に穴","ネジ通し穴","磁石穴"]),
    ("3Dプリント用","加工",["専用加工","はめ合い調整","溝・レール"]),
    ("組み合わせる","加工",["合体","くり抜き"]),
    ("動かす","配置",["移動","回転","マウスで移動","ベッドに置く"]),
    ("位置を合わせる","配置",["位置合わせ","中心を揃える","面を合わせる","スナップ"]),
    ("複製する","配置",["複製","等間隔複製","円形複製"]),
    ("印刷前の確認","印刷",["印刷チェック","モデル分析","肉厚チェック","干渉チェック","2部品を再配置","自動分割","定規"]),
    ("書き出す","印刷",["STL出力","分割STL出力"]),
    ("設計と保存","便利",["全体表示","操作履歴","別版を保存"]),
    ("引き出しを設計","収納",["引き出し配置"]),
    ("Gridfinity　42 mm","収納",RACK_TOOLS[:2]),
    ("引っ掛ける","収納",RACK_TOOLS[2:]),
    ("01　基本形を作る","治具",["材料の受け台","穴あけ定規","写真から作図","治具の再編集"]),
    ("02　位置決め・加工","治具",["穴位置を転写","固定・補強","すき間加工","重なり確認"]),
    ("03　試し刷り","治具",["部分試し刷り","すき間見本"])
]
HELP={
    "STLを再作成":"段差やくぼみのあるSTLを高さごとに分け、編集できるペイントスケッチにします。",
    "位置合わせ":"複数選択・整列　面や辺をクリックしても立体ごとに選べます。Ctrlは不要です。",
    "プリンタベッドの寸法":"印刷できる幅と奥行きを入力します。既存の部品は移動しません。高さは判定対象外です。",
    "材料の受け台":"材料の寸法から受け台、L字受け、丸棒のV溝を作ります。",
    "穴あけ定規":"穴径・個数・間隔・ガイド高さを指定します。",
    "治具の再編集":"テンプレートから作った治具本体を選択します。",
    "写真から作図":"下敷きに画像やPDFを選び、2点で実寸を合わせて描きます。",
    "固定・補強":"平面を選び、ピン・長穴・リブ・肉抜きなどを配置します。",
    "穴位置を転写":"丸穴が開いた平面から別のガイド板を作ります。",
    "すき間加工":"受け側と差し込む部品をCtrlで選択し、すき間付きでくり抜きます。",
    "重なり確認":"Ctrlで2つ以上の部品を選びます。",
    "部分試し刷り":"選択部品の一部分をSTLに書き出します。元の立体はそのままです。",
    "すき間見本":"6段階のすき間を試せるプレートとピンを作ります。",
    "加工履歴":"穴・角丸・面取りを後から変更、削除します。",
    "スケッチ再編集":"ペイントスケッチを編集し、外寸に合わせて穴と辺を再計算します。",
    "印刷チェック":"外寸、薄い部分、下向きの面を調べます。",
    "部品ライブラリ":"部品を選んで登録できます。標準部品や開いている文書からも再利用できます。",
    "溝・レール":"平面を選び、凹のスライド溝か、差し込む凸のレールを作ります。",
    "専用加工":"平面を1つ選びます。ネジ穴、補強リブ、ハニカムなどをプレビューできます。",
    "はめ合い調整":"受け側と差し込む側をCtrlで選択。選択なしでテストピースを作れます。",
    "干渉チェック":"Ctrlで選んだ部品どうしが重なっていないか調べます。",
    "2部品を再配置":"Ctrlで独立した2つの部品を選び、4 mm離して底面に並べます。",
    "四角柱":"横幅・奥行・高さを指定して、箱のもとになる立体を作ります。",
    "ペイントスケッチ":"選択なしで新規作成。平面を選ぶと追加作図。作成した立体全体を選ぶと再編集。",
    "正多角柱":"辺の数と、頂点を通る円の直径、高さを入力します。",
    "長円柱":"両端が半円の小判型です。全長は端から端まで、幅は半円の直径です。",
    "円柱":"直径と高さを指定します。穴をあける工具にも使えます。",
    "ケースと蓋":"外寸・内寸・収納物と個数から箱と蓋を設計します。",
    "寸法変更":"基本の形で作った立体を1つ選びます。",
    "面を伸縮":"四角柱の面を選択。負の値で縮めます。",
    "角丸":"丸くする辺を選びます。Ctrlを押すと複数の辺を選べます。",
    "面取り":"選んだ辺を斜めに削ります。",
    "空洞化":"円柱・四角柱・角丸付きの四角柱に使えます。上側を開き、底と側面を残します。",
    "面に穴":"側面や斜めの平面に垂直な穴を開けます。深さを指定できます。",
    "貫通穴":"水平な面を選びます。位置は立体の中心からの距離です。",
    "ネジ通し穴":"水平な面を選びます。ねじ山のない通し穴を開けます。",
    "文字入れ":"水平な上面を選び、文字をドラッグして浮き彫り・彫り込みを選べます。",
    "磁石穴":"水平な上面の中心を基準に、磁石を埋める穴を作ります。",
    "くり抜き":"残す立体を先に選び、Ctrlで引く立体を追加します。",
    "合体":"重なる立体をCtrlで2つ選びます。",
    "スナップ":"固定側を先に選び、Ctrlで移動側の頂点・辺・面を選びます。",
    "面を合わせる":"固定側の平面、移動側の平面の順にCtrlで選びます。",
    "移動":"現在の位置から動かす距離を入力します。逆方向は負の値です。",
    "複製":"元の部品からどれだけ離して置くかを入力します。",
    "SVGハンコ":"SVGの黒い部分を左右反転し、台座付きのハンコを作ります。",
    "輪郭を立体化":"白背景に黒い図形の画像から、スケッチと立体を作ります。",
    "なぞって作る":"画像を下敷きにしてペイントスケッチで描きます。",
    "実寸で作る":"写真の2点間の長さを指定してから作図します。",
    "写真の浮き彫り":"写真の明暗を高さに変換します。",
    "自動分割":"大きな部品を選び、1個あたりの最大寸法を指定します。",
    "肉厚チェック":"薄い箇所を部分測定します。印刷前にスライサーでも確認してください。",
    "STL出力":"印刷用の立体を選択します。編集用にはFCStdも保存してください。",
}
ALIASES={"正多角柱":"三角柱 六角柱 八角柱 多角形 正六角形","長円柱":"小判型 カプセル 長丸 長穴 トラック 楕円","材料の受け台":"基本形 V溝 丸棒 L字 角度ブロック","固定・補強":"ピン 長穴 リブ 結束 目盛り インサート ナット ゴム ハニカム クランプ","角丸":"フィレット 角を丸める","四角柱":"箱 直方体 ブロック","ケースと蓋":"箱 ふた フタ 容器 収納物 内寸 個数 積み重ね スタッキング モジュール",
         "専用加工":"ヒートインサート穴 六角ナットポケット 皿ネジ穴 皿ねじ 座ぐり穴 補強リブ ハニカム ケーブル通し スライド溝 スナップフィット 象の足対策 面取り",
         "溝・レール":"凹 凸 スライド溝 スライドレール はめ込み はめ合い ほぞ アリ溝 突起",
         "はめ合い調整":"すき間 隙間 クリアランス テストピース 印刷結果",
         "部品ライブラリ":"ねじ ネジ ナット ベアリング 保存 お気に入り 再利用",
         "寸法変更":"サイズ 大きさ","空洞化":"箱 シェル","定規":"測定 計測 長さ 距離","面取り":"角削り",
         "位置合わせ":"複数選択 整列 まとめて 揃える","輪郭を立体化":"画像 イラスト ロゴ","自動分割":"ダボ 接合","スナップ":"吸着 整列","複製":"コピー",
         "操作履歴":"取り消し 戻す","文字入れ":"彫刻 文字 テキスト","移動":"動かす","円柱":"丸 棒"}

ALIASES["基本フック"]="カバン バッグ 鞄 ヘッドホン 鍵 手すり 机 クランプ S字 ダブル 連結"
ALIASES["引き出し配置"]="Gridfinity グリッドフィニティ 収納 自動分割 レイアウト"
HELP["引き出し配置"]="内寸から台座を割り付け、ドラッグでケースを配置します。"
HELP["基本フック"]="取り付け先と掛ける物を選んでフックを作ります。"

class Panel(Q.QDockWidget):
    def __init__(self, main):
        super().__init__("PrintCAD",main)
        self.setObjectName("PrintCADPanel")
        self.setFeatures(Q.QDockWidget.NoDockWidgetFeatures)
        self.setStyleSheet(D.STYLE+"""
            QFrame#hint {background:#f9fdfc;border:1px solid #a4d5cc;border-radius:10px;}
            QFrame#hint QLabel#status {font-size:15px;color:#105851;font-weight:700;}
            QFrame#hint QLabel#caption {color:#385467;font-size:13px;}
            QFrame#hint QLabel#selected {background:#c8ede4;color:#07534c;font-weight:700;border-radius:5px;}
            QLineEdit#panelSearch QToolButton {padding:0;min-height:0;border:none;background:transparent;}
            QFrame#hint QToolButton {font-size:12px;color:#14665e;padding:3px 6px;min-height:20px;}
            QPushButton#nav:checked {background:#126e66;color:white;border:1px solid #126e66;}
            QPushButton#section {font-size:13px;font-weight:700;color:#254259;}
            QLineEdit#panelSearch {background:white;color:#193446;placeholder-text-color:#526b7a;padding:6px 8px;}
        """)
        self.setMinimumWidth(316)
        D.title(self)
        base,outer=D.frame("surface",pad=0)
        self.setWidget(base)
        outer.setSpacing(0)
        top,tools=D.frame("surface",pad=12)
        outer.addWidget(top)
        info,card=D.frame("hint",pad=10)
        heading=Q.QHBoxLayout()
        heading.setAlignment(C.Qt.AlignLeft)
        self.selectionTitle=D.label("","status")
        self.selectionTitle.setSizePolicy(Q.QSizePolicy.Ignored,Q.QSizePolicy.Preferred)
        self.selected_name=D.label("")
        self.selected_name.setSizePolicy(Q.QSizePolicy.Ignored,Q.QSizePolicy.Preferred)
        self.selected_name.setAlignment(C.Qt.AlignRight|C.Qt.AlignVCenter)
        heading.addWidget(self.selectionTitle,0,C.Qt.AlignLeft)
        heading.addWidget(self.selected_name,1)
        card.addLayout(heading)
        self.tip=D.label("")
        self.tip.setWordWrap(True)
        tiprow=Q.QHBoxLayout()
        tiprow.addWidget(self.tip,1)
        self.allOps=Q.QToolButton()
        self.allOps.setCheckable(True)
        self.allOps.setCursor(C.Qt.PointingHandCursor)
        self.allOps.setToolTip("選んだ箇所で使える操作をすべて表示")
        self.allOps.clicked.connect(lambda *_:self.refresh())
        self.allOps.hide()
        tiprow.addWidget(self.allOps)
        card.addLayout(tiprow)
        self.lesson=None
        self.lesson_doc=None
        self.lesson_target=None
        self.quick=[]
        self.actions=Q.QGridLayout()
        self.actions.setSpacing(4)
        for i in range(12):
            btn=D.button("","primary" if i==0 else "")
            btn.clicked.connect(lambda checked=False,b=btn:self.recommended(b.property("command")))
            self.quick.append(btn)
            self.actions.addWidget(btn,i//2,i%2)
        card.addLayout(self.actions)
        tools.addWidget(info)
        self.search=Q.QLineEdit()
        self.search.setObjectName("panelSearch")
        self.search.addAction(D.icon("search"),Q.QLineEdit.LeadingPosition)
        self.search.setPlaceholderText("すべての操作を検索　例：穴、収納")
        self.search.setClearButtonEnabled(True)
        tools.addWidget(self.search)
        self.search.installEventFilter(self)
        self.tab="作成"
        self.nav={}
        nav=Q.QHBoxLayout()
        nav.setSpacing(2)
        for name in ("作成","加工","配置","収納","治具","印刷","便利"):
            b=D.button(name,"nav")
            b.setStyleSheet("padding:0 1px;")
            b.setCheckable(True)
            b.setChecked(name==self.tab)
            b.clicked.connect(lambda checked=False,k=name:self.switch(k))
            self.nav[name]=b
            nav.addWidget(b)
        tools.addLayout(nav)
        for btn,key in zip(self.nav.values(),("cube","round","move","case","hole","STL出力","定規")):
            btn.symbol=key
        self.scroll=scroll=Q.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(Q.QFrame.NoFrame)
        outer.addWidget(scroll,1)
        w=Q.QWidget()
        w.setObjectName("canvas")
        scroll.setWidget(w)
        layout=Q.QVBoxLayout(w)
        layout.setContentsMargins(12,0,12,12)
        layout.setSpacing(6)
        self.empty=D.label("見つかりませんでした。短い言葉で検索するか、上の分類を選んでください。")
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        self.selectionHelp=D.label("")
        self.selectionHelp.setWordWrap(True)
        layout.addWidget(self.selectionHelp)
        self.available=None
        self.moreTools=D.button("選択が必要な操作も表示","section")
        self.moreTools.setCheckable(True)
        self.moreTools.clicked.connect(self.filter)
        layout.addWidget(self.moreTools)
        self.buttons = {}
        self.favs = {}
        self.sections = []
        self.stars = set(prefs.GetString("Stars","四角柱|移動|貫通穴|STL出力").split("|"))
        self.categories=[]
        for heading,category,names in [("お気に入り","便利",[])]+groups:
            # Keep registration order stable for saved FreeCAD shortcuts.
            if heading=="基本の形":
                names=["ペイントスケッチ"]+[n for n in names if n!="ペイントスケッチ"]
            self.categories.append(category)
            header=D.button(heading,"section")
            header.setCheckable(True)
            header.setChecked(heading not in ("画像から作る","収納・整理","規格部品・DIY"))
            layout.addWidget(header)
            body = Q.QWidget()
            grid = Q.QGridLayout(body)
            grid.setContentsMargins(0,0,0,0)
            grid.setColumnStretch(0,1)
            grid.setColumnStretch(1,1)
            grid.setSpacing(6)
            layout.addWidget(body)
            header.toggled.connect(self.filter)
            self.sections.append((header,body,names))
            for i,name in enumerate(names):
                for target in (self.buttons,self.favs):
                    btn=D.button(name,"tool",name)
                    btn.setAttribute(C.Qt.WA_Hover,True)
                    btn.installEventFilter(self)
                    btn.setAccessibleName(name)
                    btn.clicked.connect(lambda checked=False,k=name:self.run(k))
                    btn.setContextMenuPolicy(C.Qt.CustomContextMenu)
                    btn.customContextMenuRequested.connect(lambda pos,k=name:self.star(k))
                    btn.setToolTip(HELP.get(name,name)+"\n右クリックでお気に入りを切り替え")
                    target[name] = btn
                grid.addWidget(self.buttons[name],i//2,i%2)
            if category=="治具":
                text={"01":"「基本形を選ぶ」で受け台・L字・V溝・角度ブロックを選べます。",
                      "02":"平面を選択 → 穴の転写・固定・補強\nCtrlで2部品を選択 → すき間・重なり",
                      "03":"部品を選ぶと一部分だけSTLにできます。"}[heading[:2]]
                guide=D.label(text)
                guide.setWordWrap(True)
                guide.setStyleSheet("padding:2px 3px;color:#486075")
                grid.addWidget(guide,2,0,1,2)
                body.jig_hint=guide
                if "材料の受け台" in names:
                    self.buttons["材料の受け台"].setText("基本形を選ぶ")
                    self.buttons["材料の受け台"].setAccessibleName("基本形を選ぶ")
        self.search.textChanged.connect(self.filter)
        self.search.textChanged.connect(lambda *_:self.selectionTimer.start(0))
        self.check=Q.QCheckBox("グリッドを表示")
        self.check.setChecked(prefs.GetBool("GridVisible",True))
        self.highlight=Q.QCheckBox("ベッドの範囲を色分け")
        self.bed_button=Q.QPushButton()
        self.update_bed_label()
        self.bed_button.clicked.connect(self.configure_bed)
        self.highlight.setChecked(prefs.GetBool("GridHighlight",True))
        self.measurements=ViewTools.Overlay(self)
        self.highlighting=ViewTools.SelectionColor()
        self.show_sizes=Q.QCheckBox("立体の寸法線を表示")
        self.show_sizes.setChecked(True)
        self.help_button=D.button("はじめての使い方","","book")
        self.help_button.clicked.connect(lambda checked=False:self.recommended("使い方"))
        self.help_button.setToolTip("ケースの作成からSTL保存までを確認します")
        layout.addWidget(self.help_button)
        import printcad_drafts
        self.resume=D.button("中断したスケッチを復元","primary","undo")
        self.resume.clicked.connect(lambda *_:self.run("下書きを復元"))
        self.resume.setVisible(bool(printcad_drafts.interrupted()))
        tools.insertWidget(0,self.resume)
        self.recover=D.button("下書きを復元","","undo")
        self.recover.clicked.connect(lambda *_:self.run("下書きを復元"))
        self.recover.setToolTip("ペイントスケッチの自動保存を別の立体として開きます。")
        layout.addWidget(self.recover)
        self.releases=D.button("公開版を確認  ↗","","history")
        self.releases.setToolTip("ブラウザーで GitHub の公開履歴を開きます。自動更新はしません。")
        self.releases.clicked.connect(lambda *_:D.G.QDesktopServices.openUrl(C.QUrl("https://github.com/5pm-lab/PrintCAD/releases")))
        layout.addWidget(self.releases)
        self.options=D.label("表示設定　·　検索では全機能が使えます","subtitle")
        self.level=Q.QComboBox()
        self.level.addItems(["初級　基本操作を中心に表示","標準　分割・接合や配置を追加","上級　すべての機能を表示"])
        self.level.setCurrentIndex(max(0,min(2,prefs.GetInt("Level",0))))
        self.level.currentIndexChanged.connect(self.change_level)
        self.preferences=D.button("操作と外観","","grid")
        layout.addWidget(self.preferences)
        self.pie_button=Q.QPushButton()
        self.pie_button.setToolTip("3D画面とペイントスケッチの円形メニューを設定")
        for widget in (self.options,self.level,self.pie_button,self.check,self.bed_button,self.highlight,self.show_sizes):
            layout.addWidget(widget)
        self.explain=D.label("よく使う操作は右クリックでお気に入りに登録できます。")
        self.explain.setWordWrap(True)
        layout.addWidget(self.explain)
        layout.addStretch()
        foot,footer=D.frame("bottom",Q.QHBoxLayout,pad=10)
        self.undo=D.button("戻す","","undo")
        self.undo.setToolTip("直前の操作を取り消す（Ctrl+Z）")
        self.undo.clicked.connect(self.undo_last)
        standard=D.button("標準編集")
        standard.setToolTip("FreeCAD 標準の Part で編集")
        standard.clicked.connect(self.standard)
        for btn in (self.undo,standard):
            footer.addWidget(btn)
        outer.addWidget(foot)
        self.update_stars()
        self.root = None
        self.gridBox=D.GridChoice(main)
        self.gridBox.setAccessibleName("グリッド間隔")
        self.gridBox.setToolTip("グリッド間隔を変更します。スナップの間隔は上部の「スナップ」を右クリックして指定できます。")
        self.gridBox.addItem("グリッド  非表示",0)
        for step in GRID_STEPS:
            self.gridBox.addItem(f"グリッド  {step} mm",step)
        self.gridStep=prefs.GetInt("GridStep",20)
        if self.gridStep not in GRID_STEPS:
            self.gridStep=20
        self.gridBox.setCurrentIndex(self.gridBox.findData(self.gridStep if self.check.isChecked() else 0))
        self.gridBox.setFixedSize(self.gridBox.sizeHint())
        self.gridBox.hide()
        self.node=self.camera=None
        self.gridBox.currentIndexChanged.connect(self.change_grid)
        self.check.toggled.connect(lambda on:self.gridBox.setCurrentIndex(self.gridBox.findData(self.gridStep if on else 0)))
        self.highlight.toggled.connect(self.change_grid)
        import printcad_interaction
        printcad_interaction.rail(self,base)
        self.editor=Edit.Editor(self,prefs)
        import printcad_pie
        self.pie=printcad_pie.Controller(self,prefs)
        self.pie_button.clicked.connect(self.pie.settings)
        self.preferences.clicked.connect(lambda *_:printcad_interaction.settings(self.editor))
        self.editor.controls.apply_theme()
        self.handles=self.editor.grips[:3]
        self.timer = C.QTimer(self)
        self.idle=C.QElapsedTimer()
        self.idle.start()
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)
        self.selectionTimer=C.QTimer(self)
        self.selectionTimer.setSingleShot(True)
        self.selectionTimer.timeout.connect(self.refresh)
        Gui.Selection.addObserver(self)
        self.refresh()

    def wake(self):
        self.idle.restart()
        if self.timer.interval()!=250:
            self.timer.setInterval(250)

    def tick(self):
        if self.idle.elapsed()>4000 and not self.editor.dragging and self.timer.interval()!=900:
            self.timer.setInterval(900)
        self.refresh()

    def selectionChanged(self,*args):
        self.wake()
        if self.timer.isActive():
            self.selectionTimer.start(0)

    addSelection=removeSelection=clearSelection=setSelection=selectionChanged

    def eventFilter(self,obj,event):
        if obj is self.search and event.type()==C.QEvent.KeyPress and event.key()==C.Qt.Key_Escape:
            self.search.clear()
            return True
        if event.type()==C.QEvent.HoverEnter and isinstance(obj,Q.QPushButton):
            k="材料の受け台" if obj is self.buttons.get("材料の受け台") else obj.text()
            if k in HELP or not obj.isEnabled():
                Gui.getMainWindow().statusBar().showMessage(HELP.get(k,"操作する立体を選択してください。"),4500)
        return super().eventFilter(obj,event)

    def recommended(self,command):
        self.refresh()
        if command=="練習を始める" and command in self.context_ops:
            self.begin_lesson()
            return
        if command=="練習を終了":
            self.lesson=None
            self.refresh()
            return
        if command not in self.context_ops and command!="使い方":
            return
        if command!="使い方":
            self.run(command)
            return
        dlg=Q.QDialog(self)
        dlg.setWindowTitle("はじめての PrintCAD")
        form=D.dialog(dlg,"初めての立体を作る")
        practice=D.button("新しい文書で 5 ステップ練習","","book")
        practice.setMinimumWidth(250)
        practice.clicked.connect(lambda *_:dlg.done(2))
        form.addRow(practice)
        form.addRow(D.label("または、ふた付きケースを作る","subtitle"))
        for step,body in [
                ("1   形を作る","「ケースと蓋」を開きます。最初はそのままの寸法で「作成」を押してください。"),
                ("2   部品を選ぶ","背景をクリックして選択を解除し、箱の辺をクリックします。「角丸」で半径を 1 mm にし、仕上がりを見て「確定」を押します。"),
                ("3   ベッドを設定する","「便利」→「ベッド寸法」で幅（X）と奥行き（Y）を入力します。青緑の枠が印刷範囲の目安です。"),
                ("4   保存する","Ctrl+S で編集用に保存します。印刷する部品を選び、「印刷」→「STL出力」で保存します。")]:
            form.addRow(D.label(step,"status"))
            line=D.label(body)
            line.setWordWrap(True)
            form.addRow(line)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"ケースと蓋を開く")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        answer=dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()
        if answer==2:
            self.begin_lesson()
        elif answer==1:
            self.run("ケースと蓋")

    lessons=[
        ("四角柱","初期寸法のまま「作成」を押します。"),
        ("寸法変更","四角柱を選び、横幅を 60 mm に変更します。"),
        ("貫通穴","板の上面だけをクリックし、直径 5 mm の穴を開けます。"),
        ("角丸","外側の縦の辺を1本選び、半径 2 mm で確定します。"),
        ("STL出力","完成品を選び、印刷用ファイルを保存します。")]
    def begin_lesson(self):
        doc=App.newDocument("PrintCADPractice")
        self.lesson_doc=doc.Name
        self.lesson_target=None
        self.lesson=0
        self.switch("作成")

    def lesson_done(self,k,doc,old,new):
        if self.lesson is None or doc.Name!=self.lesson_doc or k!=self.lessons[self.lesson][0]:
            return
        if self.lesson and (not old or old.Name!=self.lesson_target):
            return
        if self.lesson==4:
            self.lesson=None
            self.refresh()
            Q.QMessageBox.information(self,"練習完了","5 ステップ完了です。編集用の文書は Ctrl+S で FCStd として保存してください。")
            return
        self.lesson+=1
        self.lesson_target=new.Name


    def undo_last(self):
        if App.ActiveDocument and App.ActiveDocument.UndoCount and not App.ActiveDocument.HasPendingTransaction:
            Review.restore(App.ActiveDocument,1)
            self.refresh()

    def switch(self,tab):
        self.tab=tab
        self.moreTools.setChecked(False)
        self.search.clear()
        self.filter()
        self.refresh()
        self.scroll.verticalScrollBar().setValue(0)

    def standard(self):
        selected = self.selection()
        queue = [s.Object for s in selected]
        visited = set()
        target = None
        while queue:
            obj = queue.pop(0)
            if obj.Name in visited:
                continue
            visited.add(obj.Name)
            if obj.TypeId=="App::VarSet" and hasattr(obj,"OuterX"):
                target = obj
                break
            if target is None and obj.TypeId in M.dims:
                target = obj
            queue.extend(obj.OutList)
        Gui.activateWorkbench("PartWorkbench")
        for widget in Gui.getMainWindow().findChildren(Q.QDockWidget):
            if widget.objectName() in ("Combo View","Tree view","Property view","Model"):
                widget.show()
        if target:
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(target)

    def star(self,k):
        self.stars.symmetric_difference_update([k])
        prefs.SetString("Stars","|".join(sorted(self.stars)))
        self.update_stars()
        Gui.getMainWindow().statusBar().showMessage(k+(" を「便利」のお気に入りに追加しました。" if k in self.stars else " をお気に入りから外しました。"),4500)

    def update_stars(self):
        grid = self.sections[0][1].layout()
        names = self.sections[0][2]
        names.clear()
        for k,btn in self.favs.items():
            grid.removeWidget(btn)
            btn.hide()
            if k in self.stars:
                i = len(names)
                grid.addWidget(btn,i//2,i%2)
                names.append(k)
        self.filter()

    def change_level(self,index):
        prefs.SetInt("Level",index)
        self.filter()

    def filter(self,*args):
        query=self.search.text().strip().lower()
        limited=set()
        if self.level.currentIndex()<2:
            limited.update(("面を合わせる","円形複製","スナップ"))
        if self.level.currentIndex()==0:
            limited.update(("自動分割","分割STL出力","等間隔複製","マウスで移動","磁石穴","ベアリングホルダー","パイプ固定具","基板用ボス"))
        found=False
        for tab,button in self.nav.items():
            button.setChecked(not query and self.tab==tab)
            if hasattr(button,"symbol"):
                button.setIcon(D.icon(button.symbol,"#ffffff" if button.isChecked() else "#117a70") if button.isChecked() or self.width()>440 else D.G.QIcon())
                button.setIconSize(C.QSize(13,13))
                button.setMinimumWidth(48 if button.isChecked() else 32)
        hidden=0
        for i,(header,body,names) in enumerate(self.sections):
            opened=bool(query) or header.isChecked()
            header.setIcon(D.icon("down" if opened else "right"))
            show=False
            grid=body.layout()
            pos=0
            ordered=sorted(names,key=lambda k:k not in self.available) if self.available is not None and not query else names
            for k in ordered:
                btn=(self.buttons if i else self.favs)[k]
                match=(query in (k+" "+ALIASES.get(k,"")+" "+header.text()).lower() if query else not i or k not in limited)
                if match and i and not query and self.available is not None and k not in self.available:
                    if self.categories[i]==self.tab:
                        hidden+=1
                    match=self.moreTools.isChecked()
                btn.setVisible(match)
                if match:
                    grid.addWidget(btn,pos//2,pos%2)
                    pos+=1
                    show=True
            show=show and (bool(i) if query else self.categories[i]==self.tab)
            found |= show
            if hasattr(body,"jig_hint"):
                body.jig_hint.setVisible(not query)
            header.setVisible(show)
            body.setVisible(show and opened)
        settings=not query and self.tab=="便利"
        def matches(words):
            return settings or bool(query and any(query in word for word in words.split()))
        self.setting_matches=0
        for widget,words in (
            (self.releases,"公開版 更新 アップデート バージョン GitHub"),
            (self.recover,"下書き 復元 自動保存 ペイントスケッチ バックアップ"),
            (self.help_button,"使い方 はじめての使い方 ヘルプ 入門 ガイド チュートリアル help"),
            (self.bed_button,"ベッド寸法 プリンタベッド プリンター サイズ 印刷範囲 造形範囲 bed 設定"),
            (self.highlight,"色分け ベッド グリッド 印刷範囲 造形範囲 設定"),
            (self.check,"グリッド 方眼 設定"),
            (self.show_sizes,"寸法表示 設定"),
            (self.preferences,"設定 操作 外観 ダーク 感度 マウス ホイール"),
            (self.pie_button,"パイメニュー 円形 ショートカット キー 設定 pie"),
            (self.level,"初級 標準 上級 レベル 設定")):
            visible=matches(words)
            self.setting_matches+=int(visible)
            widget.setVisible(visible)
            found |= visible
        self.empty.setVisible(not found and not hidden)
        self.moreTools.setVisible(bool(hidden))
        self.moreTools.setIcon(D.icon("down" if self.moreTools.isChecked() else "right"))
        self.moreTools.setText(("選択が必要な操作を隠す" if self.moreTools.isChecked() else "選択が必要な操作も表示")+f"  ({hidden})")
        self.scroll.verticalScrollBar().setValue(0)
        for widget in (self.options,self.explain):
            widget.setVisible(not query and self.tab=="便利")

    def change_grid(self,*args):
        step=self.gridBox.currentData()
        self.gridStep=step or self.gridStep
        self.check.setChecked(bool(step))
        prefs.SetInt("GridStep",self.gridStep)
        prefs.SetBool("GridVisible",bool(step))
        prefs.SetBool("GridHighlight",self.highlight.isChecked())
        self.detach()
        self.refresh()

    def frame_empty_bed(self,view,force=False):
        doc=App.ActiveDocument
        if doc is None or not hasattr(view,"getCameraNode"):
            return
        mdi=Gui.getMainWindow().findChild(Q.QMdiArea)
        sub=mdi.activeSubWindow() if mdi else None
        area=sub.widget() if sub else None
        if not area or not area.inherits("Gui::View3DInventor") or not area.isVisible() or area.height()<50:
            return
        if not force and area.property("printcadFramed"):
            return
        area.setProperty("printcadFramed",True)
        if doc.Objects or doc.FileName:
            return
        cam=view.getCameraNode()
        w,d=M.bed_size()
        span=1.16*(w*w+d*d)**.5*max(1,area.height()/max(area.width(),1))
        distance=span*1.5
        if hasattr(cam,"height"):
            cam.height.setValue(span)
        else:
            import math
            distance=span/(2*math.tan(cam.heightAngle.getValue()/2))+span/2
        pos=M.bed_center()+view.getCameraOrientation().multVec(V(0,0,distance))
        cam.focalDistance.setValue(distance)
        cam.position.setValue(pos.x,pos.y,pos.z)

    def position_grid(self,view):
        main=Gui.getMainWindow()
        mdi=main.findChild(Q.QMdiArea)
        sub=mdi.activeSubWindow() if mdi else None
        area=sub.widget() if sub else None
        if not hasattr(view,"getSceneGraph") or not area or not area.isVisible() or area.width()<210:
            self.gridBox.hide()
            return
        if not area.inherits("Gui::View3DInventor"):
            self.gridBox.hide()
            return
        pos=area.mapTo(main,C.QPoint(area.width()-self.gridBox.width()-14,max(8,area.height()-self.gridBox.height()-82)))
        self.gridBox.move(pos)
        if self.gridBox.isHidden():
            self.gridBox.show()
            self.gridBox.raise_()

    def detach(self):
        if self.root is not None:
            self.root.removeChild(self.node)
            self.root = None
            self.node=self.camera=None

    def selection(self):
        return [s for s in Gui.Selection.getSelectionEx() if s.Object.Document==App.ActiveDocument and hasattr(s.Object,"Shape")
                and not s.Object.Shape.isNull() and s.Object.Shape.Solids]

    def refresh(self):
        doc = Gui.activeDocument()
        view = doc.activeView() if doc else None
        if self.editor.controls.focused:
            if view!=self.editor.view:
                self.editor.controls.focus(False)
            return
        self.frame_empty_bed(view)
        self.position_grid(view)
        root = view.getSceneGraph() if self.check.isChecked() and hasattr(view,"getSceneGraph") else None
        camera=view.getCameraNode() if root is not None else None
        if root != self.root or camera!=self.camera:
            self.detach()
            if root is not None:
                self.node=bed(camera,self.gridStep,self.highlight.isChecked())
                self.root,self.camera=root,camera
                root.insertChild(self.node,0)
        sel = self.selection() if doc else []
        n = len(sel)
        a = sel[0].Object if n else None
        sub = sel[0].SubElementNames if n else []
        face = n==1 and len(sub)==1 and sub[0].startswith("Face")
        active = set(types) | set(M.PROFILES) | {"全体表示","ペイントスケッチ","STLを再作成"}
        if n:
            active.add("STL出力")
        if n==1:
            active.update(["移動","回転","複製","ベッドに置く","マウスで移動"])
            if a.TypeId in M.dims or M.profile_name(a):
                active.add("寸法変更")
            if face:
                active.add("貫通穴")
                if a.TypeId=="Part::Box":
                    active.add("面を伸縮")
            if sub and all(k.startswith("Edge") for k in sub):
                active.add("角丸")
        if n==2:
            active.update(["合体","くり抜き","中心を揃える"])
        active.add("ケースと蓋")
        active.update(RACK_TOOLS)
        active.add("引き出し配置")
        if n:
            active.update(["定規","干渉チェック"])
        if n==1:
            active.update(["円形複製","等間隔複製"])
            if a.TypeId=="Part::Cylinder" or T.rounded_box(a):
                active.add("空洞化")
            if face:
                active.update(["ネジ通し穴","磁石穴","文字入れ"])
            if "角丸" in active:
                active.add("面取り")
        if doc:
            active.add("位置合わせ")
        active.update(Templates.TEMPLATES)
        active.update(("部品ライブラリ","はめ合い調整"))
        if face and isinstance(sel[0].SubObjects[0].Surface,T.Part.Plane):
            active.update(("専用加工","溝・レール"))
        active.update(["SVGハンコ","輪郭を立体化","写真の浮き彫り","なぞって作る","実寸で作る"])
        if doc:
            active.update(["操作履歴","別版を保存"])
        if n:
            active.update(["モデル分析","分割STL出力","印刷チェック"])
        if n==1:
            active.update(["自動分割","肉厚チェック","印刷チェック"])
            root,steps=Finish.chain(a)
            if steps:
                active.add("加工履歴")
                if root and root.TypeId in ("Part::Box","Part::Cylinder"):
                    active.add("寸法変更")
            if hasattr(root,"PaintData"):
                active.add("スケッチ再編集")
        if n==2:
            active.update(["面を合わせる","スナップ","2部品を再配置"])
        active.update(("材料の受け台","穴あけ定規","写真から作図","すき間見本"))
        if n==1:
            active.add("部分試し刷り")
            if hasattr(a,"JigData") and not a.InList:
                active.add("治具の再編集")
        if "専用加工" in active:
            active.update(("穴位置を転写","固定・補強"))
        if n==2:
            active.add("すき間加工")
        if n>=2:
            active.add("重なり確認")
        if not self.editor.dragging:
            self.highlighting.update(view,sel,self.editor.direct.hover)
        else:
            self.highlighting.clear()

        horizontal=False
        if face:
            f=sel[0].SubObjects[0]
            horizontal=isinstance(f.Surface,T.Part.Plane) and abs(f.normalAt(0,0).z)>.999999
            active.update(["断面","半透明"])
            if not horizontal and isinstance(f.Surface,T.Part.Plane):
                active.add("面に穴")
            if not horizontal:
                active.difference_update(["貫通穴","ネジ通し穴"])
            if not horizontal or f.normalAt(0,0).z<0:
                active.difference_update(["文字入れ","磁石穴"])
        if n!=2 or not all(len(s.SubObjects)==1 and s.SubObjects[0].ShapeType=="Face" and isinstance(s.SubObjects[0].Surface,T.Part.Plane) for s in sel):
            active.discard("面を合わせる")
        self.undo.setEnabled(bool(App.ActiveDocument and App.ActiveDocument.UndoCount and not App.ActiveDocument.HasPendingTransaction))
        title="初めての立体づくり"
        hint="箱づくりからSTL保存まで、5ステップで練習できます。"
        choices=["練習を始める","使い方"]
        if not n and App.ActiveDocument and App.ActiveDocument.Objects:
            title="編集する場所を選択"
            hint="穴を開けるときは面を、角を丸めるときは辺をクリックします。"
            choices=["全体表示","使い方"]
        if sum(max(1,len(s.SubObjects)) for s in sel)>2:
            active.discard("定規")
        if n==1 and a.TypeId in M.dims and not all(Edit.editable(a,k) for k in M.dims[a.TypeId]):
            active.difference_update(["寸法変更","面を伸縮"])
        label,ops=Edit.context(sel,active)
        extras=[k for k in ("加工履歴","スケッチ再編集") if k in active]
        if extras:
            ops=ops+extras if sub else extras+["印刷チェック"]+ops
        self.context_ops=ops
        if not n:
            if self.tab=="作成":
                self.context_ops=ops+["練習を始める"]
            elif self.tab=="加工":
                title,hint,choices="加工する場所を選択","穴を開けるときは面を、角を丸めるときは辺をクリックします。",[]
            elif self.tab=="印刷":
                title,hint,choices="印刷する部品を選択","部品を選ぶと印刷チェックとSTL出力が使えます。",[]
            elif self.tab=="配置":
                title,hint,choices="部品を並べる","位置合わせを開いて、動かす部品を選びます。",[]
            elif self.tab=="便利":
                title,hint,choices="設定とヘルプ","プリンタのサイズや表示する機能を変更できます。",["使い方"]
        if n:
            choices=ops if sub or n>1 else ops[:3] if extras else ops[:2]
            title=label+"を選択中"
            if face:
                hint=f"面積　{f.Area:,.2f} mm²"
                if label=="曲面":
                    hint+="\n穴あけには平面を選びます。"
            elif n>1:
                hint="「位置合わせ」で部品を追加・解除できます。"
            elif not sub:
                b=a.Shape.BoundBox
                size=" × ".join(f"{x:.2f}".rstrip("0").rstrip(".") for x in (b.XLength,b.YLength,b.ZLength))
                hint="外寸　"+size+" mm"
            elif all(k.startswith("Edge") for k in sub):
                hint=("長さ" if len(sub)==1 else "合計の長さ")+f"　{sum(e.Length for e in sel[0].SubObjects):,.2f} mm"
            else:
                hint="選んだ箇所に使える操作です。"
        if self.tab=="治具" and not self.search.text():
            if not n:
                title="治具作成"
                hint="まず基本形を選ぶか、写真から輪郭を描きます。"
                choices=[]
            elif "固定・補強" in active:
                hint="選んだ平面に加工するか、丸穴からガイド板を作ります。"
                choices=["固定・補強","穴位置を転写"]
            elif n==1:
                hint="材料寸法を変更できます。追加加工するには平面を選びます。" if "治具の再編集" in active else "穴や固定具を追加するには平面を選びます。"
                choices=[k for k in ("治具の再編集","部分試し刷り","印刷チェック") if k in active][:2]
            else:
                hint="受け側と相手の順番は加工画面で入れ替えられます。" if n==2 else "複数部品の重なりを確認できます。"
                choices=[k for k in ("すき間加工","重なり確認") if k in active]
            self.context_ops=list(dict.fromkeys(choices+ops))
        if doc and not n and self.tab=="作成" and not self.search.text() and any(o.isDerivedFrom("Mesh::Feature") for o in Gui.Selection.getSelection()):
            title="STL・メッシュを選択中"
            hint="段差・くぼみ・穴を高さごとに分けて編集できます。"
            choices=["STLを再作成","全体表示"]
            self.context_ops=choices[:]
        if self.tab=="配置" and "位置合わせ" in active and not self.search.text():
            choices=["位置合わせ"]+[k for k in choices if k!="位置合わせ"][:2]
            self.context_ops=list(dict.fromkeys(choices+ops))
            if not n or n>1:
                hint="「位置合わせ」で面をクリックしても立体ごとに選べます。"
        if self.tab=="印刷" and n and not self.search.text():
            choices=["印刷チェック","STL出力"] if n==1 else ["分割STL出力","STL出力"]
            if n>1:
                hint="分割で部品ごとに、通常出力でまとめて保存します。"
            self.context_ops=list(dict.fromkeys(choices+ops))
        if self.tab=="収納" and not self.search.text():
            if not n:
                title="収納を作る"
                hint="引き出しの中や手すりに合う収納を作れます。"
            choices=["引き出し配置",RACK_TOOLS[3]]
            self.context_ops=["引き出し配置"]+list(RACK_TOOLS)
        if self.lesson is not None:
            if self.lesson_doc not in App.listDocuments():
                self.lesson=None
            elif App.ActiveDocument and App.ActiveDocument.Name==self.lesson_doc:
                command,hint=self.lessons[self.lesson]
                title=f"練習  {self.lesson+1} / 5    {command}"
                ready=command in active and (not self.lesson or (n==1 and a.Name==self.lesson_target))
                choices=[command,"練習を終了"]
                if ready and command not in self.context_ops:
                    self.context_ops=self.context_ops+[command]
        if self.available!=active:
            self.available=frozenset(active)
            old_scroll=self.scroll.verticalScrollBar().value()
            self.filter()
            self.scroll.verticalScrollBar().setValue(old_scroll)
        self.editor.update(view,sel,label,ops)
        self.measurements.update(view,a if n==1 and self.show_sizes.isChecked() and not self.editor.edge_selection() else None)
        selected=bool(n and not (self.lesson is not None and App.ActiveDocument and App.ActiveDocument.Name==self.lesson_doc))
        query=self.search.text().strip()
        matches=[k for k,btn in self.buttons.items() if not btn.isHidden()] if query else []
        if query and not n and self.lesson is None:
            settings=getattr(self,"setting_matches",0)
            count=len(matches)+settings
            available=sum(k in active for k in matches)+settings
            title=f"検索結果　{count} 件"
            hint=f"今使える操作は {available} 件です。Esc で検索を終了" if count else "Esc で検索を終了できます。"
            choices=[]
        if getattr(self,"selected_badge",None)!=selected:
            self.selected_badge=selected
            self.selectionTitle.setObjectName("selected" if selected else "status")
            self.selectionTitle.setContentsMargins(8 if selected else 0,3,8 if selected else 0,3)
            self.selectionTitle.style().unpolish(self.selectionTitle)
            self.selectionTitle.style().polish(self.selectionTitle)
        name=a.Label if selected and n==1 else ""
        self.selected_name.setVisible(bool(name))
        self.selected_name.setToolTip(name)
        self.selectionTitle.setToolTip("  ".join(filter(None,(title,name,hint))))
        fm=self.selectionTitle.fontMetrics()
        available=self.width()-54
        self.selectionTitle.setText(fm.elidedText(title,C.Qt.ElideRight,max(1,available-18)))
        self.selectionTitle.setFixedWidth(min(fm.horizontalAdvance(title)+(18 if selected else 3),max(1,available)))
        self.selected_name.setText(self.selected_name.fontMetrics().elidedText(name,C.Qt.ElideRight,
            max(1,self.width()-self.selectionTitle.width()-62)))
        self.tip.setText(hint)
        help_text=""
        if query:
            if "貫通穴" in matches and "貫通穴" not in active and "面に穴" not in active:
                help_text="水平な面は「貫通穴」、側面は「面に穴」を使います。"
            elif matches and not any(k in active for k in matches):
                help_text=HELP.get(matches[0],"先に加工したい部品を選んでください。")
        elif self.tab=="印刷" and n:
            help_text="編集用のデータは Ctrl+S で保存できます。"
        self.selectionHelp.setText(help_text)
        self.selectionHelp.setVisible(bool(help_text))
        signature=tuple(choices)
        if signature!=getattr(self,"lastChoices",None):
            self.allOps.setChecked(False)
            self.lastChoices=signature
        self.allOps.setVisible(len(choices)>4)
        if len(choices)>4:
            self.allOps.setText("閉じる" if self.allOps.isChecked() else f"他 {len(choices)-4} 件")
            if not self.allOps.isChecked():
                choices=choices[:4]
        for i,btn in enumerate(self.quick):
            btn.setVisible(i<len(choices))
        for btn,k in zip(self.quick,choices):
            if btn.property("command")!=k:
                btn.setProperty("command",k)
                btn.setText(k)
                btn.setToolTip(HELP.get(k,k))
                btn.setIcon(D.icon("book" if k=="使い方" else k,"#ffffff" if btn==self.quick[0] else "#117a70"))
        for btn,k in zip(self.quick,choices):
            btn.setEnabled(ready if "練習を終了" in choices and k!="練習を終了" else True)
        for key,btn in self.buttons.items():
            btn.setEnabled(key in active)
            self.favs[key].setEnabled(key in active)

    def ask(self,title,fields):
        if title in Holes.HOLES:
            sel=self.selection()
            if len(sel)!=1 or len(sel[0].SubObjects)!=1 or not isinstance(getattr(sel[0].SubObjects[0],"Surface",None),T.Part.Plane):
                raise ValueError("加工する平面を1つ選んでください。")
            self.refresh()
            if not self.editor.area:
                raise ValueError("3Dビューで面を選び直してください。")
            if title not in self.context_ops:
                raise ValueError("選択面に対応する穴を選んでください。")
            previous=getattr(self,"repeat_values",None)
            if previous and previous[0]==title:
                fields=[(key,previous[i+1] if i<len(previous)-1 else default,minimum) for i,(key,default,minimum) in enumerate(fields)]
            return Holes.Drill(self,title,fields,sel[0]).run()
        dlg = Q.QDialog(self)
        dlg.setWindowTitle(title)
        form = D.dialog(dlg,title,HELP.get(title,"入力した寸法で形を作成します。" if title in Templates.TEMPLATES else ""))
        boxes = []
        for key,value,minimum in fields:
            if key=="辺の数":
                box=Q.QSpinBox()
                box.setRange(3,1000)
            elif key in Templates.COUNTS:
                box=Q.QSpinBox()
                box.setRange(1,24)
            elif key=="総数":
                box = Q.QSpinBox()
                box.setRange(2,100)
            else:
                box = D.Measure()
                box.setRange(minimum,10000)
                box.setDecimals(3)
                box.setSingleStep(.1 if value<5 and title!="回転" else 1)
                box.setAlignment(C.Qt.AlignRight)
                box.setKeyboardTracking(False)
                box.setSuffix(" °" if title=="回転" else " mm")
            box.setValue(value)
            form.addRow(key,box)
            boxes.append(box)
        profile=title if title in M.PROFILES else None
        if title=="寸法変更":
            profile=M.profile_name(self.selection()[0].Object)
        if profile:
            doc=App.ActiveDocument
            values=[b.value() for b in boxes]
            if title in M.PROFILES:
                preview=M.make_profile(doc,profile,values)
                view=Gui.activeDocument().activeView()
                view.viewAxonometric()
                view.fitAll()
            else:
                preview=self.selection()[0].Object
            status=D.label("","status")
            status.setWordWrap(True)
            form.addRow(status)
        elif title in types or title=="寸法変更":
            doc = App.ActiveDocument
            if title in types:
                preview = M.make(doc,types[title],[b.value() for b in boxes])
                doc.recompute()
                view = Gui.activeDocument().activeView()
                view.viewAxonometric()
                view.fitAll()
            else:
                preview = self.selection()[0].Object
            def update(*args):
                M.resize(preview,[b.value() for b in boxes])
                doc.recompute()
                if title in types:
                    c = M.center(preview)
                    M.shift(preview,M.bed_center()-V(c.x,c.y,preview.Shape.BoundBox.ZMin))
                    doc.recompute()
            for box in boxes:
                box.valueChanged.connect(update)
            form.addRow(D.label("プレビュー中  ·  キャンセルで元に戻ります","status"))
        buttons = Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        D.actions(buttons,"作成" if title in types or title in M.PROFILES or title in Templates.TEMPLATES or title=="ケースと蓋" else "確定")
        if profile:
            def update_profile(*args):
                try:
                    M.resize_profile(preview,[b.value() for b in boxes])
                    doc.recompute()
                    valid(preview)
                    status.setText("プレビュー中  ·  キャンセルで元に戻ります")
                    buttons.button(Q.QDialogButtonBox.Ok).setEnabled(True)
                except Exception as err:
                    status.setText(str(err))
                    buttons.button(Q.QDialogButtonBox.Ok).setEnabled(False)
            for box in boxes:
                box.valueChanged.connect(update_profile)
            update_profile()
        if title=="空洞化":
            part=self.selection()[0].Object
            cyl=part.TypeId=="Part::Cylinder"
            base,frame=(part,part.Placement) if cyl else T.rounded_box(part)
            limits=[base.Radius.Value] if cyl else [base.Length.Value/2,base.Width.Value/2]
            limits.append(base.Height.Value)
            limit=min(limits)
            maximum=max(0,(int(limit*1000+.999999)-1)/1000)
            box=boxes[0]
            box.setKeyboardTracking(True)
            hint=D.label("")
            hint.setWordWrap(True)
            form.addRow(hint)
            def check_wall(*_):
                bad=box.value()>=limit
                buttons.button(Q.QDialogButtonBox.Ok).setEnabled(not bad)
                axes=["半径","高さ"] if cyl else ["横幅","奥行","高さ"]
                axis=axes[limits.index(limit)]
                hint.setStyleSheet("color:#b6341a" if bad else "color:#12685c")
                hint.setText(f"{axis}による上限　{maximum:g} mm"+("　壁が干渉します" if bad else "　角丸部分は別途判定" if base!=part else ""))
                self.editor.controls.clear()
                if bad:
                    self.highlighting.clear()
                    conflict=[]
                    for f in part.Shape.Faces:
                        if isinstance(f.Surface,T.Part.Cylinder) and cyl and box.value()>=limits[0]:
                            conflict.append(f)
                        elif isinstance(f.Surface,T.Part.Plane):
                            normal=frame.Rotation.inverted().multVec(f.normalAt(0,0))
                            if abs(normal.z)>.999 and box.value()>=limits[-1]:
                                conflict.append(f)
                            elif not cyl and any(abs(normal[i])>.999 and box.value()>=limits[i] for i in (0,1)):
                                conflict.append(f)
                    self.editor.controls.ghost(T.Part.makeCompound(conflict) if conflict else part.Shape,(1.,.07,.02))
            box.valueChanged.connect(check_wall)
            if box.value()>=limit:
                box.setValue(max(.1,round(limit*.6,3)))
            check_wall()
            dlg.finished.connect(lambda *_:self.editor.controls.clear())
        buttons.accepted.connect(dlg.accept)
        boxes[0].setFocus()
        boxes[0].selectAll()
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        dlg.move(self.mapToGlobal(C.QPoint(6,90)))
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            raise InterruptedError()
        if title in types or title in M.PROFILES:
            doc.removeObject(preview.Name)
        return [b.value() for b in boxes]

    def choose(self,title,items):
        item,ok = Q.QInputDialog.getItem(self,title,title,items,0,False)
        if not ok:
            raise InterruptedError()
        return items.index(item)

    def update_bed_label(self):
        w,d=M.bed_size()
        self.bed_button.setText(f"ベッド寸法　{w:g} × {d:g} mm　変更")

    def configure_bed(self):
        w,d=M.bed_size()
        try:
            w,d=self.ask("プリンタベッドの寸法",[("幅（X）",w,1),("奥行き（Y）",d,1)])
        except InterruptedError:
            return
        prefs.SetFloat("BedWidth",w)
        prefs.SetFloat("BedDepth",d)
        self.update_bed_label()
        self.change_grid()
        if Gui.activeDocument():
            self.frame_empty_bed(Gui.activeDocument().activeView(),True)

    def run(self,k):
        transaction = False
        try:
            if self.editor.dragging:
                self.editor.finish(False)
            if k in ("半透明","断面"):
                self.editor.open_properties()
                (self.editor.glass if k=="半透明" else self.editor.section).toggle()
                return
            d = App.ActiveDocument or App.newDocument()
            view = Gui.getDocument(d.Name).activeView()
            sel = self.selection()
            objs = [s.Object for s in sel]
            a = objs[0] if objs else None
            if any(getattr(o,"PrintCADOriginal",None) for o in objs) and k not in ("全体表示","定規","STL出力","印刷チェック"):
                raise ValueError("比較中です。立体を選んで「加工を戻す」を押してください。")
            moving=objs[:1] if k in ("移動","回転","マウスで移動","ベッドに置く","面を伸縮") else objs[1:] if k in ("中心を揃える","面を合わせる","スナップ") else objs if k=="2部品を再配置" else []
            if any(getattr(o,"PrintCADFixed",False) for o in moving):
                raise ValueError("位置固定中です。立体を選んで「固定解除」を押してください。")
            if k=="位置合わせ":
                import printcad_align
                printcad_align.run(self,d,objs)
                return
            if k=="操作履歴":
                Review.timeline(self,d)
                return
            if k=="別版を保存":
                path=Q.QFileDialog.getSaveFileName(self,k,"Design-v2.FCStd","FreeCAD (*.FCStd)")[0]
                if path:
                    path=path if path.lower().endswith(".fcstd") else path+".FCStd"
                    if os.path.exists(path):
                        raise ValueError("別版用に新しい名前を指定してください。")
                    d.saveCopy(path)
                return
            if k=="印刷チェック":
                Print.check_dialog(self,objs)
                return
            if k=="モデル分析":
                Q.QMessageBox.information(self,k,"\n\n".join(Review.analyze(o) for o in objs[:6]))
                return
            if k=="部分試し刷り":
                import printcad_jig
                printcad_jig.dialog(self,d,sel,k)
                return
            if k=="重なり確認":
                import printcad_jig
                printcad_jig.overlap(self,objs)
                return
            if k=="干渉チェック":
                hits=M.collisions(objs)
                report="\n".join(f"{left} と {right}　{v:.6g} mm³" for left,right,v in hits)
                Q.QMessageBox.information(self,k,"重なりを検出（最大8組）\n"+report if hits else
                    f"選択した {len(objs)} 部品内で、体積を持つ重なりは見つかりませんでした。")
                return
            if k=="分割STL出力":
                folder=Q.QFileDialog.getExistingDirectory(self,"出力先を選択")
                if folder:
                    out=tempfile.mkdtemp(prefix="PrintCAD-",dir=folder)
                    for i,obj in enumerate(objs,1):
                        M.export([obj],os.path.join(out,f"{i:02}-{obj.Name}.stl"))
                    Q.QMessageBox.information(self,k,f"{len(objs)}個を個別に保存しました。\n"+out)
                return
            if k=="肉厚チェック":
                threshold=self.ask(k,[("警告する厚さ未満",1.2,.01)])[0]
                count,issues=Print.inspect_walls(a.Shape,threshold)
                if issues:
                    Gui.Selection.clearSelection()
                    for index,_ in issues:
                        Gui.Selection.addSelection(a,"Face"+str(index))
                report="\n".join(f"面 {i}　{v:.3f} mm" for i,v in issues[:12])
                Q.QMessageBox.information(self,k,f"{count} 点で測定。薄い候補 {len(issues)} 面を選択。\n部分測定のため見落としがあります。\n"+report)
                return
            if k=="全体表示":
                self.editor.controls.remember()
                view.fitAll()
                return
            if k=="マウスで移動":
                for dock in self.hiddenItems:
                    if dock.objectName() in ("Tasks","Task panel","Combo View"):
                        dock.show()
                Gui.activeDocument().setEdit(a.Name,1)
                return
            if k=="定規":
                Q.QMessageBox.information(self,k,T.measure(sel))
                return
            if k=="STL出力":
                path = Q.QFileDialog.getSaveFileName(self,k,"PrintCAD.stl","STL (*.stl)")[0]
                if path:
                    M.export(objs,path if path.lower().endswith(".stl") else path+".stl")
                    self.lesson_done(k,d,a,a)
                return
            if k in ("角丸","面取り","面に穴","貫通穴"):
                self.editor.controls.remember()
            d.openTransaction(k)
            transaction = True
            result = a
            more = []
            offset = [("中心から X",0,-10000),("中心から Y",0,-10000)]
            if k=="引き出し配置":
                import printcad_drawer_ui
                result,more=printcad_drawer_ui.create(self,d)
            elif k in RACK_TOOLS:
                import printcad_rack_ui
                result=printcad_rack_ui.create(self,d,RACK_TOOLS.index(k))
            elif k in ("材料の受け台","穴あけ定規","治具の再編集","穴位置を転写"):
                import printcad_jig
                result=printcad_jig.dialog(self,d,sel,k)
            elif k=="固定・補強":
                import printcad_machining
                result=printcad_machining.dialog(self,d,sel,True)
            elif k=="写真から作図":
                import printcad_paint
                result=printcad_paint.dialog(self,d,[],photo=True)
            elif k in ("すき間加工","すき間見本"):
                import printcad_fit
                result,more=printcad_fit.dialog(self,d,objs if k=="すき間加工" else [],marked=k=="すき間見本")
            elif k=="加工履歴":
                result=Finish.history(self,d,a)
            elif k=="スケッチ再編集":
                result=Finish.repaint(self,d,a)
            elif k=="2部品を再配置":
                T.arrange_pair(*objs)
                M.check_export(objs)
                more=[objs[1]]
            elif k in Templates.TEMPLATES:
                size="M3"
                if k in ("規格スペーサー","平座金"):
                    options=list(Templates.SIZES)
                    size=options[self.choose("通し穴の呼び径",options)]
                fields=[(key,value,0 if key in ("穴径補正","片側すき間","すき間") else .01)
                        for key,value in Templates.TEMPLATES[k]]
                if k in ("規格スペーサー","平座金"):
                    fields[0]=("外径",max(fields[0][1],Templates.SIZES[size]+4),.01)
                result=Templates.build(d,k,self.ask(k,fields),size)
            elif k in ("専用加工","溝・レール"):
                import printcad_machining
                result=printcad_machining.dialog(self,d,sel,slide=k=="溝・レール")
            elif k=="部品ライブラリ":
                import printcad_library
                result=printcad_library.dialog(self,d,objs)
            elif k=="はめ合い調整":
                import printcad_fit
                result,more=printcad_fit.dialog(self,d,objs)
            elif k=="下書きを復元":
                import printcad_paint,printcad_drafts
                result=printcad_paint.dialog(self,d,[],draft=printcad_drafts.choose(self))
                self.resume.setVisible(bool(printcad_drafts.interrupted()))
            elif k=="ペイントスケッチ":
                import printcad_paint
                if a and len(sel)==1 and Finish.chain(a)[1] and hasattr(Finish.chain(a)[0],"PaintData") and (
                    not sel[0].SubElementNames or self.choose("ペイントスケッチの操作",["スケッチ再編集","この面に新しく描く"])==0):
                    result=Finish.repaint(self,d,a)
                else:
                    result=printcad_paint.dialog(self,d,sel)
            elif k=="STLを再作成":
                import printcad_remake
                result=printcad_remake.run(self,d)
            elif k=="SVGハンコ":
                import printcad_stamp
                result,more=printcad_stamp.run(self,d)
            elif k in ("輪郭を立体化","写真の浮き彫り","なぞって作る","実寸で作る"):
                result=ImageTools.dialog(self,d,selection=sel,mode=("輪郭を立体化","写真の浮き彫り","なぞって作る","実寸で作る").index(k))
            elif k=="自動分割":
                style=self.choose("接合方法",["分割のみ","丸ダボと穴","角ダボと穴","磁石穴のみ"])
                fields=[("各軸の上限",175,10)]
                if style:
                    fields.extend([("直径・角幅",4,1),("片側深さ",5,1),("片側すき間",.2,0)])
                limit,*args=self.ask(k,fields)
                pieces,pins=Print.split(a,limit,style,*args)
                result=pieces[0]
                more=pieces[1:]+pins
            elif k in ("面を合わせる","スナップ"):
                mode=4 if k=="面を合わせる" else self.choose("固定側 → 移動側",["頂点・辺の中点・面の中心","立体の中心","外接箱の最小点","外接箱の最大点"])
                result=ViewTools.snap(sel,mode)
            elif k=="ケースと蓋":
                import printcad_storage_ui
                result,lid=printcad_storage_ui.create(self,d)
                more.append(lid)
            elif k=="空洞化":
                result = T.hollow(a,self.ask(k,[("壁・底厚",2,0.1)])[0])
            elif k=="磁石穴":
                result = Holes.apply_pattern(a,sel[0].SubObjects[0],T.pocket,self.ask(k,[("直径",6.2,0.1),("深さ",2.1,0.1)]+offset))
            elif k=="ネジ通し穴":
                sizes = [2,2.5,3,4,5,6,8,10]
                size = sizes[self.choose(k,["M%g" % v for v in sizes])]
                result = Holes.apply_pattern(a,sel[0].SubObjects[0],M.hole,self.ask(k,[("穴径（実測で調整）",size+0.4,0.1)]+offset))
            elif k=="文字入れ":
                import printcad_lettering
                result=printcad_lettering.create(self,a,sel[0].SubObjects[0])
            elif k in ("等間隔複製","円形複製"):
                circular = k=="円形複製"
                fields = [("半径（中心は左側）",25,0.01)] if circular else [("間隔 "+axis,45 if axis=="X" else 0,-10000) for axis in "XYZ"]
                values = self.ask(k,[("総数",4,2)]+fields)
                if not any(values[1:]):
                    raise ValueError("間隔を指定してください")
                more = T.pattern(a,circular,*values)
            elif k=="面取り":
                result=Finish.finish_edges(self,d,a,sel[0].SubElementNames,k)
            elif k in M.PROFILES:
                result=M.make_profile(d,k,self.ask(k,M.profile_fields(k)))
            elif k=="寸法変更" and M.profile_name(a):
                M.resize_profile(a,self.ask(k,M.profile_fields(M.profile_name(a),a)))
            elif k in types or k=="寸法変更":
                base,steps=Finish.chain(a) if k=="寸法変更" else (None,[])
                kind = types[k] if k in types else base.TypeId
                fields = []
                for key in M.dims[kind]:
                    val = 20 if key=="Height" else 40
                    if k=="寸法変更":
                        val = getattr(base,key).Value*(2 if key=="Radius" else 1)
                    fields.append((labels[key],val,0.01))
                values = self.ask(k,fields)
                if k in types:
                    result = M.make(d,kind,values)
                    result.Label = k
                else:
                    saved=Finish.snapshot(steps)
                    if steps and any(not Edit.editable(base,key) and abs(Edit.value(base,key)-v)>1e-7 for key,v in zip(M.dims[kind],values)):
                        raise ValueError("式で固定された寸法は変更できません。")
                    for key,v in zip(M.dims[kind],values):
                        if abs(Edit.value(base,key)-v)>1e-7:
                            Edit.assign(base,key,v)
                    if saved:
                        Finish.replay(d,saved)
            elif k in ("移動","回転","複製"):
                xyz = self.ask(k,[(axis+" 方向" if k!="回転" else axis+" 軸",0,-10000) for axis in "XYZ"])
                if k=="回転":
                    for axis,angle in zip([V(1,0,0),V(0,1,0),V(0,0,1)],xyz):
                        M.rotate(a,axis,angle)
                else:
                    if k=="複製":
                        result = d.copyObject(a,True)
                    M.shift(result,V(*xyz))
            elif k=="ベッドに置く":
                M.shift(a,V(0,0,-a.Shape.BoundBox.ZMin))
            elif k=="中心を揃える":
                delta = M.center(a)-M.center(objs[1])
                M.shift(objs[1],V(delta.x,delta.y,0))
            elif k in ("合体","くり抜き"):
                result = M.combine(a,objs[1],k=="くり抜き")
            elif k=="面を伸縮":
                M.stretch(a,sel[0].SubObjects[0],self.ask(k,[("外向き（負で縮小）",5,-10000)])[0])
            elif k=="面に穴":
                fields=[("直径",5,.01),("深さ",5,.01),("面の中心から横",0,-10000),("面の中心から縦",0,-10000)]
                result=Holes.apply_pattern(a,sel[0].SubObjects[0],T.face_hole,self.ask(k,fields))
            elif k=="貫通穴":
                values = self.ask(k,[("直径",5,0.01),("立体中心から X",0,-10000),("立体中心から Y",0,-10000)])
                result = Holes.apply_pattern(a,sel[0].SubObjects[0],M.hole,values)
            elif k=="角丸":
                result=Finish.finish_edges(self,d,a,sel[0].SubElementNames,k)
            d.recompute()
            if not result.isValid() or result.Shape.isNull() or not result.Shape.Solids or not result.Shape.isValid():
                raise ValueError("形状を作成できません。寸法や選択を確認してください。")
            for item in more:
                valid(item)
            if a and result!=a and getattr(a,"PrintCADFixed",False) and getattr(result,"Base",None)==a:
                if "PrintCADFixed" not in result.PropertiesList:
                    result.addProperty("App::PropertyBool","PrintCADFixed","PrintCAD")
                result.PrintCADFixed=True
            d.commitTransaction()
            transaction = False
            if k in ("角丸","面取り"):
                self.editor.controls.operation=(k,result.Edges[0][1])
            elif k in ("面に穴","貫通穴") and Finish.drills(result):
                tool=Finish.drills(result)[0]
                self.editor.controls.operation=(k,2*tool.Radius.Value)+((tool.Height.Value-.01,) if k=="面に穴" else ())
            self.lesson_done(k,d,a,result)
            self.editor.controls.notice(k+" が完了しました",undo=True)
            Gui.Selection.clearSelection()
            if k!="引き出し配置":
                Gui.Selection.addSelection(result)
                for obj in more:
                    Gui.Selection.addSelection(obj)
            if k=="引き出し配置" or k in types or k in M.PROFILES or more or k in Templates.TEMPLATES or k in ("STLを再作成","下書きを復元","SVGハンコ","輪郭を立体化","写真の浮き彫り","なぞって作る","実寸で作る","ペイントスケッチ","部品ライブラリ","はめ合い調整","材料の受け台","穴あけ定規","穴位置を転写","すき間見本","写真から作図"):
                self.refresh()
                if k=="引き出し配置":
                    printcad_drawer_ui.frame(view,[result]+more)
                else:
                    view.viewAxonometric()
                    view.fitAll()
            if k=="自動分割":
                Q.QMessageBox.information(self,k,f"部品 {len(pieces)} 個・別体ダボ {len(pins)} 個。組み立て位置に表示しています。選択したまま「分割STL出力」で個別に保存できます。")
        except Exception as err:
            if transaction:
                d.abortTransaction()
                d.recompute()
            if isinstance(err,InterruptedError) and k in Holes.HOLES and sel:
                if not self.selection():
                    Gui.Selection.addSelection(a,sel[0].SubElementNames[0])
                self.refresh()
            if not isinstance(err,InterruptedError):
                App.Console.PrintWarning(f"PrintCAD {k}  {err}\n")
                detail=D.explain(k,err)
                if self.editor.area and len(detail)<130:
                    self.editor.controls.notice(detail,warning=True)
                else:
                    Q.QMessageBox.warning(self,"PrintCAD  ·  "+k,detail)

        finally:
            if not self.pin.isChecked() and self.widget()==self.full and self.isVisible():
                self.fold()

def start():
    global panel
    if panel:
        return
    main = Gui.getMainWindow()
    panel = Panel(main)
    panel.hiddenItems = []
    panel.shownBars=[]
    current=panel
    def bars():
        if panel is not current:
            return
        for bar in main.findChildren(Q.QToolBar):
            if bar.parent()!=main:
                continue
            if bar.objectName() in ("File","Edit","Workbench","View"):
                if bar.isHidden():
                    panel.shownBars.append(bar)
                    bar.show()
            elif bar.isVisible() and bar.objectName() in ("Structure","Help","Individual Views","Clipboard","Macro"):
                if bar not in panel.hiddenItems:
                    panel.hiddenItems.append(bar)
                bar.hide()
    bars()
    for w in main.findChildren(Q.QDockWidget):
        if w.parent()!=main or not w.isVisible() or w==panel:
            continue
        if w.objectName() in ("Combo View","Tree view","Property view"):
            panel.hiddenItems.append(w)
            w.hide()
    main.addDockWidget(C.Qt.LeftDockWidgetArea,panel)
    panel.show()
    def settle():
        if panel is not current:
            return
        for dock in main.findChildren(Q.QDockWidget):
            if dock is not panel and dock.isVisible() and main.dockWidgetArea(dock)==C.Qt.LeftDockWidgetArea and dock.objectName() in ("Combo View","Tree view","Property view","Tasks","Task panel","Model"):
                if dock not in panel.hiddenItems:
                    panel.hiddenItems.append(dock)
                dock.hide()
        bars()
        main.resizeDocks([panel],[332],C.Qt.Horizontal)
        if prefs.GetBool("RememberPanel",True):
            tab=prefs.GetString("LastCategory","作成")
            if tab in panel.nav:
                panel.switch(tab)
            panel.pin.setChecked(prefs.GetBool("PanelPinned",True))
            if prefs.GetBool("PanelFolded",False):
                panel.fold()
    C.QTimer.singleShot(100,settle)
    # FreeCAD restores global bars after the workbench activation callback.
    panel.barTimer=C.QTimer(panel)
    retries=iter(range(4))
    def finish_bars():
        bars()
        if next(retries,None) is None:
            current.barTimer.stop()
    panel.barTimer.timeout.connect(finish_bars)
    panel.barTimer.start(250)

def stop():
    global panel
    if panel:
        if prefs.GetBool("RememberPanel",True):
            prefs.SetString("LastCategory",panel.tab)
            prefs.SetBool("PanelPinned",panel.pin.isChecked())
            prefs.SetBool("PanelFolded",panel.widget()==panel.rail)
        Gui.Selection.removeObserver(panel)
        panel.selectionTimer.stop()
        panel.timer.stop()
        panel.barTimer.stop()
        panel.pie.stop()
        panel.editor.close()
        panel.gridBox.hide()
        panel.gridBox.deleteLater()
        panel.detach()
        panel.highlighting.clear()
        panel.measurements.update(None,None)
        for tag in panel.measurements.labels:
            tag.deleteLater()
        for bar in panel.shownBars:
            try:
                bar.hide()
            except RuntimeError:
                pass
        for w in panel.hiddenItems:
            try:
                w.show()
            except RuntimeError:
                pass
        Gui.getMainWindow().removeDockWidget(panel)
        panel.deleteLater()
        panel = None




class ContextAction:
    def __init__(self,name):
        self.name=name

    def GetResources(self):
        return {"MenuText":self.name,"ToolTip":HELP.get(self.name,self.name)}

    def Activated(self):
        if panel:
            panel.refresh()
            if self.name=="プロパティ":
                panel.editor.open_properties()
            elif self.name in panel.context_ops:
                panel.run(self.name)


def register_context():
    names=list(dict.fromkeys(["プロパティ","半透明","断面"]+[name for _,_,group in groups for name in group]))
    new=["加工履歴","スケッチ再編集","印刷チェック"]+[k for _,tab,keys in groups if tab=="治具" for k in keys]
    new.append("STLを再作成")
    new.append("引き出し配置")
    names=[n for n in names if n not in new]+new
    for i,name in enumerate(names):
        key=f"PrintCAD_Selection_{i}"
        Gui.addCommand(key,ContextAction(name))
        context_ids[name]=key


context_ids={}
