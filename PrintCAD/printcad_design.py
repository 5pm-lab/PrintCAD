"""Visual components shared by the command palette, guide and dialogs."""
try:
    from PySide6 import QtCore as C, QtWidgets as Q, QtGui as G
except ImportError:
    from PySide2 import QtCore as C, QtWidgets as Q, QtGui as G

STYLE="""
QWidget {font: 14px "Yu Gothic UI","Meiryo UI"; color:#203448;}
QWidget#canvas,QFrame#surface,QDialog {background:#f4f7fa;}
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
QPushButton,QToolButton {min-width:0px;background:#ffffff;color:#203448;border:1px solid #d6e0e8;border-radius:7px;min-height:30px;padding:1px 7px;font-weight:600;}
QPushButton#tool {min-height:38px;text-align:left;padding-left:9px;padding-right:1px;font-size:13px;}
QPushButton#card {text-align:left;padding-left:10px;min-height:33px;}
QPushButton#nav {min-width:0px;border:1px solid transparent;background:transparent;color:#53677b;padding:0 5px;min-height:31px;}
QPushButton#section {text-align:left;color:#43586a;padding:0 2px;border:0;background:transparent;min-height:27px;}
QPushButton:hover,QToolButton:hover,QPushButton#section:hover,QPushButton#nav:hover {background:#e7f5f2;border:1px solid #74baae;color:#075e55;}
QPushButton:checked,QPushButton#nav:checked {background:#deefee;color:#06665e;border:1px solid #94cfc6;}
QPushButton:pressed {background:#c7e9e3;}
QPushButton#primary {background:#08776d;color:white;border:1px solid #08776d;font-weight:700;}
QPushButton#primary:hover {background:#065e56;}
QPushButton#primary:pressed {background:#034f49;}
QPushButton:disabled,QPushButton#primary:disabled {background:#eef2f5;color:#77899a;border-color:#e2e8ef;}
QPushButton:focus,QToolButton:focus,QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus {border:1px solid #0a9589;}
QLineEdit,QPlainTextEdit,QComboBox,QDoubleSpinBox,QSpinBox {color:#193446;background:white;border:1px solid #cbd8e1;border-radius:7px;padding:5px 7px;selection-background-color:#097970;selection-color:white;}
QComboBox,QLineEdit,QDoubleSpinBox,QSpinBox {min-height:22px;}
QComboBox QAbstractItemView {background:white;selection-background-color:#d9f2ef;selection-color:#124c49;}
QPlainTextEdit#conversation {background:#ffffff;border:1px solid #e0e7ed;padding:9px;}
QCheckBox {spacing:6px;font-size:12px;min-height:20px;}
QScrollArea {border:none;background:transparent;}
QScrollBar:vertical {width:8px;background:transparent;margin:1px;}
QScrollBar::handle:vertical {min-height:24px;background:#bfccd7;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
QToolTip {color:#fff;background:#233a49;padding:5px;border:0;}
"""
PATHS={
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
"ai":"M10 3q0 9 8 9-8 0-8 9 0-9-8-9 8 0 8-9Z M19 2v6M16 5h6",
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
SYMBOLS={"四角柱":"cube","円柱":"cyl","球":"ball","ケースと蓋":"case","寸法変更":"size",
"規格スペーサー":"bolt","電池トレー":"tray","仕切りトレー":"tray","積み重ね箱":"layers","L字金具":"bracket",
"取付プレート":"plate","ベアリングホルダー":"bolt","円形複製":"array","写真の浮き彫り":"wave","ネジ通し穴":"bolt",
"複製":"copy","回転":"rotate","移動":"move","角丸":"round","面取り":"bevel","文字入れ":"text",
"モデル分析":"search","定規":"ruler","全体表示":"fit","スナップ":"target","操作履歴":"history",
"自動分割":"split","Bambu Studio":"print","プロンプト集":"book","次の加工":"ai","肉厚チェック":"ruler",
"別版を保存":"download","面を伸縮":"size","くり抜き":"hole","空洞化":"case","合体":"plus"}
CACHE={}
def icon(key,color="#117a70"):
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

class Measure(Q.QDoubleSpinBox):
    def textFromValue(self,value):
        return self.locale().toString(value,"f",3).rstrip("0").rstrip(self.locale().decimalPoint())

def title(dock,assistant=False):
    w=Q.QFrame()
    w.setObjectName("top")
    row=Q.QHBoxLayout(w)
    row.setContentsMargins(14,9,12,9)
    logo=Q.QLabel()
    logo.setPixmap(icon("ai" if assistant else "cube").pixmap(25,25))
    row.addWidget(logo)
    row.addWidget(label("AI アシスタント" if assistant else "PrintCAD  0.9.2","brand"))
    row.addStretch()
    if assistant:
        close=button("","nav","close")
        close.setFixedWidth(32)
        close.setToolTip("閉じる")
        close.setAccessibleName("閉じる")
        close.clicked.connect(dock.hide)
        row.addWidget(close)
    else:
        row.addWidget(label("A1 mini   /   PLA"))
    dock.setTitleBarWidget(w)

def frame(role,layout=Q.QVBoxLayout,pad=10):
    w=Q.QFrame()
    w.setObjectName(role)
    box=layout(w)
    box.setContentsMargins(pad,pad,pad,pad)
    box.setSpacing(6)
    return w,box

def dialog(dlg,heading,hint=""):
    dlg.setStyleSheet(STYLE)
    dlg.setMinimumWidth(310)
    form=Q.QFormLayout(dlg)
    form.setContentsMargins(18,16,18,16)
    form.setSpacing(10)
    form.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
    form.addRow(label(heading,"heading"))
    if hint:
        tip=label(hint)
        tip.setWordWrap(True)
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


