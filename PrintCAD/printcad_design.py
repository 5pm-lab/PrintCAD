"""Visual components shared by the command palette, guide and dialogs."""
try:
    from PySide6 import QtCore as C, QtWidgets as Q, QtGui as G
except ImportError:
    from PySide2 import QtCore as C, QtWidgets as Q, QtGui as G

STYLE="""
QWidget {font: 14px "Yu Gothic UI","Meiryo UI"; color:#203448;}
QWidget#canvas,QFrame#surface,QDialog {background:#f1f5f8;}
QFrame#top {background:#ffffff;border-bottom:1px solid #dbe3ea;}
QLabel#brand {font-size:17px;font-weight:700;color:#132f41;}
QLabel#caption {font-size:12px;color:#54687b;}
QLabel#subtitle {font-size:13px;font-weight:600;color:#415569;}
QLabel#heading {font-size:16px;font-weight:700;}
QLabel#status {color:#09685f;font-weight:600;}
QLabel#warning {color:#a44117;font-weight:600;}
QFrame#hint {background:#e3f3f0;border-radius:9px;border:1px solid #c7e6df;}
QFrame#hint QLabel {color:#184c49;}
QFrame#hint QLabel#caption {color:#30645f;}
QFrame#bottom {background:#ffffff;border-top:1px solid #dde6ed;}
QPushButton,QToolButton {min-width:0px;background:#ffffff;color:#203448;border:1px solid #cbd9e2;border-radius:7px;min-height:30px;padding:1px 7px;font-weight:600;}
QPushButton#tool {min-height:38px;text-align:left;padding-left:9px;padding-right:1px;font-size:13px;}
QPushButton#card {text-align:left;padding-left:10px;min-height:33px;}
QPushButton#nav {min-width:0px;border:1px solid transparent;background:transparent;color:#40586c;padding:0 5px;min-height:31px;}
QPushButton#section {text-align:left;color:#43586a;padding:0 2px;border:0;background:transparent;min-height:27px;}
QPushButton:hover,QToolButton:hover,QPushButton#section:hover,QPushButton#nav:hover {background:#e7f5f2;border:1px solid #74baae;color:#075e55;}
QPushButton:checked,QPushButton#nav:checked {background:#deefee;color:#06665e;border:1px solid #94cfc6;}
QPushButton#destructive {color:#9a311c;border-color:#e5c7bf;}
QPushButton#destructive:hover {background:#ffede7;}
QPushButton#destructive:disabled {color:#89949c;border-color:#dfe6ec;}
QPushButton:pressed {background:#c7e9e3;}
QPushButton#primary {background:#08776d;color:white;border:1px solid #08776d;font-weight:700;}
QPushButton#primary:hover {background:#065e56;}
QPushButton#primary:pressed {background:#034f49;}
QPushButton:disabled,QPushButton#primary:disabled {background:#eef2f5;color:#647789;border-color:#e2e8ef;}
QPushButton:focus,QToolButton:focus,QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus {border:1px solid #0a9589;}
QLineEdit,QPlainTextEdit,QComboBox,QDoubleSpinBox,QSpinBox {color:#193446;background:white;border:1px solid #cbd8e1;border-radius:7px;padding:5px 7px;selection-background-color:#097970;selection-color:white;}
QComboBox,QLineEdit,QDoubleSpinBox,QSpinBox {min-height:22px;}
QComboBox QAbstractItemView,QMenu {background:#ffffff;color:#172f43;border:1px solid #b3c7d3;selection-background-color:#09695f;selection-color:#ffffff;}
QMenu::item {padding:6px 24px;}
QMenu::item:selected {background:#09695f;color:white;}
QComboBox:hover,QLineEdit:hover {border-color:#59968f;}
QPushButton#tool:disabled {background:#edf2f5;border-color:#dfe7ec;color:#697a89;}
QPushButton#tool:enabled:hover {background:#e0f4ef;border-color:#68ac9f;color:#064e48;}
QCheckBox {spacing:6px;font-size:12px;min-height:20px;}
QScrollArea {border:none;background:transparent;}
QScrollBar:vertical {width:8px;background:transparent;margin:1px;}
QScrollBar::handle:vertical {min-height:24px;background:#bfccd7;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
QToolTip {color:#fff;background:#233a49;padding:5px;border:0;}
"""
PATHS={
"offset":"M2 3h20v18H2z M6 7h12v10H6z",
"closewire":"M9 3H3v17h18V3h-5M7 1l3 2-3 2M18 1l-3 2 3 2",

"slide":"M2 4h6l-2 5h12l-2-5h6v8H2Z M2 21v-3h6l-2-4h12l-2 4h6v3Z",
"prism":"M3 6l9-4 9 4v12l-9 4-9-4Z M3 6l9 4 9-4 M12 10v12",
"obround":"M7 4h10a5 5 0 0 1 0 10H7a5 5 0 0 1 0-10Z M2 9v6a5 5 0 0 0 5 5h10a5 5 0 0 0 5-5V9",
"cube":"M12 2 22 7 12 12 2 7Z M2 7v10l10 5 10-5V7 M12 12v10",
"cyl":"M4 6a8 3.7 0 1 0 16 0 8 3.7 0 1 0-16 0 M4 6v12a8 3.7 0 0 0 16 0V6",
"ball":"M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0 M2 12c4 5 16 5 20 0M12 2c-6 3-6 17 0 20",
"case":"M2 11l10 5 10-5v6l-10 5-10-5Z M12 16v6 M2 7l10-5 10 5-10 5Z",
"hole":"M3 4h18v16H3Z M8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0",
"round":"M4 20V10a6 6 0 0 1 6-6h10 M4 5V4h1 M4 15h5M15 4v5",
"bevel":"M4 20V10l6-6h10 M4 4h1 M10 8V4 M4 10h4",
"move":"M3 12h18m-3-3 3 3-3 3M6 9l-3 3 3 3M12 3v18m-3-3 3 3 3-3M9 6l3-3 3 3",
"size":"M3 5v14M21 5v14M4 12h16M8 8l-4 4 4 4M16 8l4 4-4 4",
"copy":"M8 8h13v13H8zM15 5V3H3v12h2",
"rotate":"M4 11a8 8 0 1 1 2 7 M4 5v6h6",
"star":"M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z",
"print":"M6 8V3h12v5 M6 17H3V8h18v9h-3M6 13h12v8H6z",
"img":"M3 4h18v16H3z M3 16l6-6 5 5 3-3 4 4 M15 8h1",
"align":"M3 3v18M7 5h14v5H7zM7 14h9v5H7z",
"grid":"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
"history":"M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v6l3 2",
"search":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
"fit":"M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6 M9 9h6v6H9Z",
"download":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5",
"text":"M4 7V4h16v3 M12 4v16 M8 20h8",
"split":"M3 5h6v14H3zM15 5h6v14h-6zM12 2v20",
"ruler":"M2 15 15 2l7 7L9 22Z M6 11l3 3 M9 8l2 2 M12 5l3 3",
"right":"M9 5l7 7-7 7","down":"M5 9l7 7 7-7","close":"M6 6l12 12M6 18 18 6",
"check":"M4 12l5 5 11-11","plus":"M5 12h14M12 5v14",
"undo":"M9 4 3 10l6 6M3 10h11q7 0 7 9",
"send":"M3 3l19 9-19 9 3-9Z M6 12h15",
"book":"M12 6C8 3 5 3 2 4v15q5-2 10 1 5-3 10-1V4q-5-1-10 2v14",
"tray":"M3 5h18v14H3zM9 5v14M15 5v14M9 12h12",
"layers":"M12 2 2 7l10 5 10-5zM2 12l10 5 10-5M2 17l10 5 10-5",
"bracket":"M4 3h4v13h12v5H4zM6 7v1M16 18v1",
"bolt":"M12 2l9 5v10l-9 5-9-5V7zM8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0",
"plate":"M2 5h20v14H2zM6 9h1M17 9h1M6 15h1M17 15h1",
"array":"M12 2a2 2 0 1 0 .01 0M12 18a2 2 0 1 0 .01 0M4 10a2 2 0 1 0 .01 0M20 10a2 2 0 1 0 .01 0",
"wave":"M3 17l5-9 4 5 4-10 5 14M3 21h18",
"target":"M4 12a8 8 0 1 1 16 0 8 8 0 1 1-16 0 M12 1v6M12 17v6M1 12h6M17 12h6"
}
SYMBOLS={"溝・レール":"slide","正多角柱":"prism","長円柱":"obround","四角柱":"cube","円柱":"cyl","球":"ball","ケースと蓋":"case","寸法変更":"size",
"規格スペーサー":"bolt","電池トレー":"tray","仕切りトレー":"tray","積み重ね箱":"layers","L字金具":"bracket",
"取付プレート":"plate","ベアリングホルダー":"bolt","円形複製":"array","写真の浮き彫り":"wave","ネジ通し穴":"bolt",
"複製":"copy","回転":"rotate","移動":"move","角丸":"round","面取り":"bevel","文字入れ":"text",
"モデル分析":"search","定規":"ruler","全体表示":"fit","スナップ":"target","操作履歴":"history","加工履歴":"history","スケッチ再編集":"paint","印刷チェック":"search",
"自動分割":"split","肉厚チェック":"ruler",
"別版を保存":"download","面を伸縮":"size","くり抜き":"hole","空洞化":"case","合体":"plus"}
PATHS.update({
    "library":"M3 4h5v16H3zM9 4h4v16H9zM15 6l4-1 3 14-4 1zM3 9h5M9 15h4",
    "machine":"M6 2h12v5l-4 4v3l-2 3-2-3v-3L6 7zM3 14v7h18v-7M7 7h10",
    "clearance":"M3 4h5v16H3zM16 4h5v16h-5zM10 12h4M11 10l-2 2 2 2M13 10l2 2-2 2",
    "paint":"M3 3h8v8H3zM3 15h5v6H3zM14 3h6v4M11 21l1-5 8-8 3 3-8 8zM18 10l3 3",
    "pen":"M4 15 16 3l5 5L9 20l-6 1zM13 6l5 5M4 15l5 5",
    "eraser":"M3 14 14 3l7 7-10 10H9zM8 9l7 7M10 20h11",
    "rectangle":"M3 5h18v14H3z",
    "circle":"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 12h.1",
    "profile":"M3 9L12 3L21 9L18 20H6ZM1 7h4v4H1zM10 1h4v4h-4zM19 7h4v4h-4zM16 18h4v4h-4zM4 18h4v4H4z",
    "arc":"M3 17A9 11 0 0 1 21 17M1 15h4v4H1zM19 15h4v4h-4zM10 4h4v4h-4z",
    "line":"M6 18 18 6M2 17h5v5H2zM17 2h5v5h-5z",
    "bucket":"M3 12 13 2l8 8-10 10H9zM5 13h13M3 3l9 9M20 15q-5 6 0 6t0-6z",
    "region":"M3 8V3h5M12 3h3M19 3h2v5M3 12v3M3 19v2h5M12 12l10 4-5 1-1 5z",
    "guide":"M2 19h4M10 19h4M18 19h4M5 22v-5M5 13V9M5 5V2M10 14l3-3M16 8l4-4",
    "redo":"M15 4l6 6-6 6M21 10H10q-7 0-7 9",
    "trash":"M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7",
    "extrude":"M2 13l10 5 10-5v4l-10 5-10-5zM12 18v4M2 13l5-3M22 13l-5-3M12 13V2M8 6l4-4 4 4",
    "drill":"M3 7h6v11H3zM15 7h6v11h-6zM12 2v20M9 19l3 3 3-3",
    "magnet":"M4 3h5v11a3 3 0 0 0 6 0V3h5v11a8 8 0 0 1-16 0zM4 8h5M15 8h5",
    "overlap":"M3 3h12v12H3zM9 9h12v12H9zM10 14l4-4",
    "aligncenter":"M12 2v20M3 5h18v5H3zM6 14h12v5H6z",
    "arrayline":"M2 7h4v10H2zM10 7h4v10h-4zM18 7h4v10h-4z",
    "bed":"M2 20h20M6 4h12v10H6zM9 14l3 3 3-3",
    "stand":"M3 13h18v8H3zM7 13V3h3v10M15 13V6h3v7",
    "pipe":"M2 20h20M4 20V11a8 8 0 0 1 16 0v9M8 20v-9a4 4 0 0 1 8 0v9",
    "washer":"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
    "battery":"M4 5h16v16H4zM8 2v3M16 2v3M12 5v16M6 10h4M8 8v4M14 16h4",
    "wall":"M3 3h5v18H3zM16 3h5v18h-5zM8 12h8M11 9l-3 3 3 3M13 9l3 3-3 3",
    "splitfile":"M3 4h6v9H3zM15 4h6v9h-6zM12 12v10M8 18l4 4 4-4",
    "pocket":"M3 4h5v10h8V4h5v16H3zM12 2v8M10 8l2 2 2-2",
    "pointer":"M4 3l16 9-7 1 5 7-3 2-5-7-4 6z",
})
PATHS.update({
    "jigTray":"M2 8l10-5 10 5v8l-10 5-10-5z M2 8l10 5 10-5 M12 13v8 M6 8l6-3 6 3-6 3z",
    "jigAngle":"M3 4h5v11h13v5H3z M11 5h9v7h-9z",
    "jigV":"M2 10h4l6 6 6-6h4v10H2z M17 8a5 5 0 1 1-10 0 5 5 0 1 1 10 0z",
    "jigWedge":"M2 19l15-13v13z M17 6l5 2v9l-5 2 M7 19a5 5 0 0 0-1-3",
    "jigGuide":"M2 6h20v12H2z M7.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0 M13.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0 M19.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
})
SYMBOLS.update({
    "STLを再作成":"extrude","なぞって作る":"pen","実寸で作る":"ruler","グリッドケース":"case",
    "材料の受け台":"jigTray","穴あけ定規":"jigGuide","写真から作図":"img","治具の再編集":"paint",
    "穴位置を転写":"pocket","固定・補強":"machine","すき間加工":"clearance","重なり確認":"overlap",
    "部分試し刷り":"splitfile","すき間見本":"ruler",
    "部品ライブラリ":"library","はめ合い調整":"clearance","専用加工":"machine",
    "ペイントスケッチ":"paint","SVGハンコ":"img","輪郭を立体化":"img","工具スタンド":"stand","パイプ固定具":"pipe",
    "電池トレー":"battery","平座金":"washer","基板用ボス":"cyl","ベアリングホルダー":"washer",
    "貫通穴":"drill","面に穴":"pocket","磁石穴":"magnet","干渉チェック":"overlap","肉厚チェック":"wall",
    "位置合わせ":"align","面を合わせる":"align","中心を揃える":"aligncenter","2部品を再配置":"move",
    "マウスで移動":"pointer","ベッドに置く":"bed","等間隔複製":"arrayline","分割STL出力":"splitfile","STL出力":"download",
    "輪郭":"profile","円弧":"arc","ペン":"pen","消しゴム":"eraser","四角":"rectangle","円":"circle","直線":"line","補助線":"guide",
    "塗りつぶし":"bucket","範囲":"region","オフセット":"offset","診断":"search","隙間を閉じる":"closewire","図形削除":"trash","範囲を削除":"trash","元に戻す":"undo","やり直す":"redo","削除":"trash",
    "立体化":"extrude","立体を更新":"extrude","追加":"plus"
})
PATHS.update({
    "drawer":"M3 4h18v16H3z M3 13h18 M10 4v9 M9 16.5h6",
    "hook":"M11 9V6a4 4 0 0 1 8 0v2 M11 9v9a4 4 0 0 1-8 0v-2",
    "basket":"M13 12V6a4 4 0 0 1 8 0v3 M2 12h17l-2 9H4z M8 15h5",
    "plate":"M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5",
    "lesson":"M4 4h16v16H4z M10 8l6 4-6 4z",
})
SYMBOLS.update({"引き出し配置":"drawer","基本フック":"hook","フック付き収納":"basket",
                "ベースプレート":"plate","練習を始める":"lesson"})
CACHE={}
def icon(key,color="#117a70"):
    if color in ("#117a70","#117970","#7836ae","#b2492c") and is_dark():
        color={"#7836ae":"#d3adff","#b2492c":"#ffaf88"}.get(color,"#75e3d3")
    key=SYMBOLS.get(key,key)
    if key not in PATHS:
        key=next((v for s,v in (("穴","hole"),("移動","move"),("合わせ","align"),("中心","align"),
                  ("STL","download"),("写真","img"),("輪郭","img"),("ベッド","align"),("座金","hole"),
                  ("ケース","case"),("トレー","case"),("ボス","cyl"),("スペーサー","cyl")) if s in key),"grid")
    if (key,color) not in CACHE:
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 24 24"><path d="{PATHS[key]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        pix=G.QPixmap()
        pix.loadFromData(svg.encode(),"SVG")
        CACHE[key,color]=G.QIcon(pix)
    return CACHE[key,color]

def label(text,role="caption"):
    w=Q.QLabel(text)
    w.setTextFormat(C.Qt.PlainText)
    w.setObjectName(role)
    return w

def button(text,role="",glyph=None):
    b=Q.QPushButton(text)
    b.setMinimumWidth(1)
    b.setObjectName(role)
    b.setCursor(C.Qt.PointingHandCursor)
    b.setSizePolicy(Q.QSizePolicy.Ignored,Q.QSizePolicy.Fixed)
    if glyph:
        b.setIcon(icon(glyph,"#ffffff" if role=="primary" else "#117a70"))
        b.setIconSize(C.QSize(18,18))
    return b

def shadow(widget):
    effect=Q.QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(14)
    effect.setOffset(0,3)
    effect.setColor(G.QColor(14,38,56,46))
    widget.setGraphicsEffect(effect)

class GridChoice(Q.QComboBox):
    """Draw the label and chevron together so host styles cannot override just one color."""
    def __init__(self,parent):
        super().__init__(parent)
        self.setCursor(C.Qt.PointingHandCursor)
        self.setView(Q.QListView())
        self.view().setStyleSheet("""
            QListView {background:#fff;color:#142e42;border:1px solid #90acb9;outline:none;}
            QListView::item {padding:7px 10px;background:white;color:#142e42;}
            QListView::item:selected,QListView::item:hover {background:#075f58;color:white;}
        """)
        self.setFont(G.QFont("Yu Gothic UI",10,G.QFont.DemiBold))
        shadow(self)

    def sizeHint(self):
        fm=self.fontMetrics()
        return C.QSize(max([fm.horizontalAdvance(self.itemText(i)) for i in range(self.count())]+[100])+66,max(38,fm.height()+16))

    def paintEvent(self,event):
        dark=is_dark()
        ink="#f5fbff" if dark else "#132e44"
        accent="#7ee9d6" if dark else "#08675d"
        p=G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        hot=self.underMouse() or self.hasFocus()
        p.setPen(G.QPen(G.QColor(accent if hot else "#8ca8b6"),2 if hot else 1))
        p.setBrush(G.QColor("#183246" if dark else "#ffffff"))
        p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),9,9)
        y=self.height()//2
        icon("grid",accent).paint(p,10,y-9,18,18)
        p.setPen(G.QColor(ink))
        p.drawText(self.rect().adjusted(35,0,-24,0),C.Qt.AlignVCenter|C.Qt.AlignLeft,self.currentText())
        x=self.width()-16
        p.setPen(G.QPen(G.QColor(ink),2))
        p.drawPolyline(G.QPolygon([C.QPoint(x-4,y-2),C.QPoint(x,y+2),C.QPoint(x+4,y-2)]))
        p.end()

def dimension(p,rect,point,text,valid=True):
    p.save()
    p.resetTransform()
    font=p.font()
    font.setPixelSize(13)
    font.setBold(True)
    p.setFont(font)
    fm=p.fontMetrics()
    text=fm.elidedText(text,C.Qt.ElideRight,max(1,rect.width()-24))
    w,h=fm.horizontalAdvance(text)+16,fm.height()+10
    x=max(3,min(point.x()+14,rect.width()-w-3))
    y=point.y()-h-16
    if y<3:
        y=point.y()+18
    box=C.QRectF(x,max(3,min(y,rect.height()-h-3)),w,h)
    p.setPen(C.Qt.NoPen)
    p.setBrush(G.QColor("#104958" if valid else "#a32a27"))
    p.drawRoundedRect(box,6,6)
    p.setPen(G.QColor("white"))
    p.drawText(box,C.Qt.AlignCenter,text)
    p.restore()


def calculate(text):
    import ast, re, math, operator
    if len(text)>64 or not re.fullmatch(r"[0-9.+*/() cm-]+",text):
        raise ValueError
    text=re.sub(r"(\d+(?:\.\d*)?|\.\d+)\s*(cm|mm)",lambda m:"("+m[1]+("*10)" if m[2]=="cm" else ")"),text)
    ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}
    def read(x):
        if isinstance(x,ast.Constant) and type(x.value) in (float,int):
            v=x.value
        elif isinstance(x,ast.BinOp) and type(x.op) in ops:
            v=ops[type(x.op)](read(x.left),read(x.right))
        elif isinstance(x,ast.UnaryOp) and isinstance(x.op,(ast.UAdd,ast.USub)):
            v=read(x.operand)*(-1 if isinstance(x.op,ast.USub) else 1)
        else:
            raise ValueError
        if not math.isfinite(v) or abs(v)>1e12:
            raise ValueError
        return v
    return read(ast.parse(text.strip(),mode="eval").body)


class ScrubSpin(Q.QDoubleSpinBox):
    def formula(self,text):
        raw=text.removeprefix(self.prefix()).removesuffix(self.suffix()).strip().replace(self.locale().decimalPoint(),".")
        if not any(c in raw[1:] for c in "+-*/()cm") and not raw.startswith("("):
            return None
        if ("cm" in raw or "mm" in raw) and self.suffix().strip() not in ("","mm"):
            raise ValueError
        value=calculate(raw)
        if not self.minimum()<=value<=self.maximum():
            raise ValueError
        return value

    def validate(self,text,pos):
        try:
            if self.formula(text) is not None:
                return G.QValidator.Acceptable,text,pos
        except (SyntaxError,ArithmeticError,ValueError):
            return G.QValidator.Intermediate,text,pos
        return super().validate(text,pos)

    def valueFromText(self,text):
        try:
            value=self.formula(text)
            return super().valueFromText(text) if value is None else value
        except (SyntaxError,ArithmeticError,ValueError):
            return self.value()

    scrubbing=False
    _start=None

    def __init__(self,*args):
        super().__init__(*args)
        self.lineEdit().installEventFilter(self)
        self.setToolTip("左右ドラッグで調整  1刻み / Shift 0.1 / Ctrl 5  ·  ダブルクリックで入力（100/3、25+0.3、2.5cm）")

    def eventFilter(self,obj,e):
        t=e.type()
        if obj is self.lineEdit() and not self.isReadOnly():
            if t in (C.QEvent.MouseButtonPress,C.QEvent.MouseButtonDblClick) and e.button()==C.Qt.LeftButton:
                if t==C.QEvent.MouseButtonDblClick:
                    self._start=None
                    self.selectAll()
                    return True
                self._start=e.globalPosition().x() if hasattr(e,"globalPosition") else e.globalX()
            elif t==C.QEvent.MouseMove and self._start is not None and e.buttons() & C.Qt.LeftButton:
                pos=e.globalPosition().toPoint() if hasattr(e,"globalPosition") else e.globalPos()
                steps=int((pos.x()-self._start)/8)
                if steps:
                    self.scrubbing=True
                    self._start+=steps*8
                    mods=e.modifiers()
                    step=.1 if mods & C.Qt.ShiftModifier else 5 if mods & C.Qt.ControlModifier else 1
                    self.setValue(self.value()+steps*max(step,10**-self.decimals()))
                    Q.QToolTip.showText(pos+C.QPoint(10,-45),self.text(),self)
                if self.scrubbing:
                    return True
            elif t in (C.QEvent.MouseButtonRelease,C.QEvent.FocusOut,C.QEvent.Hide):
                self._start=None
                if self.scrubbing:
                    self.scrubbing=False
                    Q.QToolTip.hideText()
                    if t==C.QEvent.MouseButtonRelease:
                        self.editingFinished.emit()
        return super().eventFilter(obj,e)


class Measure(ScrubSpin):
    def textFromValue(self,value):
        return self.locale().toString(value,"f",3).rstrip("0").rstrip(self.locale().decimalPoint())

def title(dock):
    w=Q.QFrame()
    w.setObjectName("top")
    row=Q.QHBoxLayout(w)
    row.setContentsMargins(14,9,12,9)
    logo=Q.QLabel()
    from pathlib import Path
    mark=G.QIcon(str(Path(__file__).with_name("PrintCAD.svg")))
    logo.setPixmap((mark if not mark.isNull() else icon("cube")).pixmap(28,28))
    row.addWidget(logo)
    row.addWidget(label("PrintCAD","brand"))
    row.addWidget(label("1.0.0-rc.28"))
    row.addStretch()
    row.addWidget(label("単位  mm"))
    dock.setTitleBarWidget(w)

def frame(role,layout=Q.QVBoxLayout,pad=10):
    w=Q.QFrame()
    w.setObjectName(role)
    box=layout(w)
    box.setContentsMargins(pad,pad,pad,pad)
    box.setSpacing(6)
    return w,box

def processing(title,glyph):
    card=Q.QFrame()
    card.setObjectName("operation")
    card.setStyleSheet("QFrame#operation{background:#e0f2ee;border:1px solid #b6dbd3;border-radius:7px} QLabel{color:#104c48;background:transparent;font-size:14px;font-weight:700}")
    row=Q.QHBoxLayout(card)
    row.setContentsMargins(9,5,9,5)
    mark=Q.QLabel()
    mark.setPixmap(icon(glyph).pixmap(18,18))
    row.addWidget(mark)
    row.addWidget(label(title,"heading"),1)
    return card

def dialog(dlg,heading,hint=""):
    dlg.setStyleSheet(STYLE)
    dlg.setMinimumWidth(310)
    form=Q.QFormLayout(dlg)
    form.setContentsMargins(18,16,18,16)
    form.setSpacing(10)
    form.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
    form.addRow(processing(heading,heading))
    if hint:
        tip=label(hint)
        tip.setWordWrap(True)
        if len(hint)>80:
            more=button("使い方を表示","section","right")
            more.setCheckable(True)
            tip.hide()
            def show(on):
                more.setText("使い方を閉じる" if on else "使い方を表示")
                more.setIcon(icon("down" if on else "right"))
                tip.setVisible(on)
                dlg.adjustSize()
            more.toggled.connect(show)
            form.addRow(more)
        form.addRow(tip)
    return form

def actions(box,text="確定"):
    accept=box.button(Q.QDialogButtonBox.Ok)
    accept.setObjectName("primary")
    accept.setText(text)
    box.button(Q.QDialogButtonBox.Cancel).setText("キャンセル")
    for b in box.buttons():
        b.setMinimumWidth(88)
        b.setCursor(C.Qt.PointingHandCursor)



def active_tool(btn,name):
    btn.setAccessibleName(name)
    btn.setToolTip(name)
    def recolor(on):
        btn.setIcon(icon(name,"#ffffff" if on else "#117a70"))
    recolor(btn.isChecked())
    btn.toggled.connect(recolor)
    btn.setStyleSheet("QPushButton:checked{background:#08776d;color:white;border:1px solid #075e55;}")

def explain(action,err):
    text=str(err).strip()
    if isinstance(err,PermissionError):
        return "書き込みできません。ファイルを開いているアプリを閉じるか、別の保存先を選んでください。"
    if isinstance(err,FileNotFoundError):
        return "ファイルや保存先が見つかりません。フォルダーの場所を確認してください。"
    if text and any("ぁ"<=c<="ヿ" or "一"<=c<="龯" for c in text) and "BRep" not in text:
        return text
    hints={"角丸":"半径を小さくし、辺を1本ずつ試してください。","面取り":"幅を小さくし、短い辺や穴に届かないか確認してください。",
           "空洞化":"肉厚を小さくするか、角丸より先に空洞化してください。",
           "STL出力":"完成した立体を1つ選び、別の名前で保存してください。",
           "下書きを復元":"別の日時の下書きを選んでください。",
           "ペイントスケッチ":"輪郭の交差や重なり、切り欠きの深さを確認してください。"}
    tip=hints.get(action,"加工する面や辺を選び直し、寸法と部品の重なりを確認してください。")
    return f"{action}を完了できませんでした。{tip}"

def is_dark():
    import FreeCAD as App
    theme=App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD").GetInt("Theme",0)
    return theme==2 or not theme and Q.QApplication.palette().color(G.QPalette.Window).lightness()<128

def themed(widget,dark):
    """Only touch PrintCAD-owned styles. Keep the original for switching back."""
    import re
    original=getattr(widget,"_pc_original",None)
    current=widget.styleSheet()
    if not current:
        return
    if original is None or current!=getattr(widget,"_pc_active",None):
        original=current
        widget._pc_original=original
    def convert(match):
        key,token=match.groups()
        color=G.QColor(token)
        if not color.isValid():
            return match.group()
        value=color.lightness()
        if key.startswith("background") and value>155:
            token="#224c4c" if color.green()-color.red()>14 and color.green()>color.blue() else "#314458" if value>245 else "#233345"
        elif key=="color" and value<170:
            token=("#ffb390" if color.red()>color.blue()+32 else "#7ce3d0" if color.green()>color.red()+45 and color.green()>color.blue() else "#e5eef7")
        elif key.startswith("border") and value>150:
            token="#506478"
        return key+":"+token
    result=original
    if dark:
        result=re.sub(r"(?<![-\w])(background(?:-color)?|color|border-color):\s*(#[a-fA-F0-9]{6}|white|black)\b",convert,original)
        result=result.replace("placeholder-text-color:#526b7a","placeholder-text-color:#c2d6e1")
        result=result.replace("rgba(255,255,255,248)","rgba(31,48,65,248)").replace("rgba(240,248,251,248)","rgba(31,48,65,248)")
        result=re.sub(r"(solid )#[bcdef][0-9a-f]{5}",r"\1#53687b",result)
        if 'QWidget {font:' in original:
            result+='''QDialog,QFrame#top,QFrame#bottom,QWidget#canvas,QFrame#surface{background:#182637;}
                QLineEdit,QSpinBox,QDoubleSpinBox,QComboBox,QListWidget,QTextBrowser,QMenu,QComboBox QAbstractItemView{background:#273b4e;color:#edf4fc;selection-background-color:#14796e;selection-color:white;}
                QLineEdit{placeholder-text-color:#b2c5d6;}
                QPushButton:disabled,QPushButton#tool:disabled{background:#223245;color:#99adbf;}
                QScrollArea>QWidget>QWidget{background:#182637;}
                QCheckBox,QRadioButton,QLabel{color:#deeaf6;}
                QToolTip{background:#20354a;color:white;}'''
    widget._pc_active=result
    if result!=current:
        widget.setStyleSheet(result)
