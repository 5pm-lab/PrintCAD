"""Contextual marking menu shared by the PrintCAD viewport and paint canvas."""
import math
import json
import time
from printcad_design import C,G,Q,icon,label,actions,STYLE

KEYS=("Q","W","R","D","Shift+Q","オフ")
SHORT={"ペイントスケッチ":"スケッチ","部品ライブラリ":"部品一覧","STLを再作成":"STL再作成",
       "引き出し配置":"引き出し","ケースと蓋":"ケース","溝・レール":"溝加工",
       "ネジ通し穴":"ネジ穴","材料の受け台":"治具","スケッチ再編集":"再編集",
       "分割STL出力":"分割出力","モデル分析":"分析","ベッドに置く":"接地","はめ合い調整":"はめ合い"}
SKETCH=("輪郭","直線","四角","範囲","作図補助","消しゴム","円","円弧")
EMPTY=("ペイントスケッチ","円柱","部品ライブラリ","材料の受け台","STLを再作成","引き出し配置","ケースと蓋","四角柱")
FACE=("面を伸縮","文字入れ","空洞化","ペイントスケッチ","定規","溝・レール","専用加工","貫通穴")
PART=("寸法変更","移動","複製","回転","定規","ベッドに置く","空洞化","位置合わせ")
HOLD=.27
GROUPS={"作成":EMPTY,"作図":SKETCH,"輪郭":("直線","円弧"),
        "平面":FACE+("ネジ通し穴","磁石穴","断面","面に穴"),
        "立体":("スケッチ再編集","加工履歴")+PART,
        "辺":("角丸","面取り","定規","モデル分析"),
        "複数部品":("面を合わせる","位置合わせ","スナップ","はめ合い調整","合体","くり抜き","干渉チェック","定規","STL出力"),
        "曲面":("面を伸縮","貫通穴","面に穴","ネジ通し穴","磁石穴","文字入れ","定規","断面","半透明"),
        "頂点":("定規","移動","複製")}
HINT={"角丸":"辺を丸く","面取り":"角を削る","貫通穴":"裏まで抜く","輪郭":"線で囲む","円弧":"弧を描く","定規":"距離を測る","空洞化":"中を抜く","複製":"コピーする","位置合わせ":"位置を揃える","ペイントスケッチ":"描いて立体化"}

HINT.update({"円柱":"円柱を作る","四角柱":"箱型の立体","部品ライブラリ":"部品を選ぶ","材料の受け台":"材料を支える",
             "STLを再作成":"立体に変換","引き出し配置":"収納を割付","ケースと蓋":"箱を作る","直線":"線を引く",
             "四角":"矩形を描く","範囲":"囲んで選択","作図補助":"補助線を引く","消しゴム":"描画を消す","円":"円を描く",
             "面を伸縮":"高さを変える","文字入れ":"文字を配置","溝・レール":"凹凸を作る","専用加工":"加工を選ぶ",
             "ネジ通し穴":"ねじを通す","磁石穴":"磁石を埋める","断面":"内部を見る","面に穴":"面から掘る",
             "スケッチ再編集":"下絵を直す","加工履歴":"加工を直す","寸法変更":"大きさ変更","移動":"位置を変更",
             "回転":"向きを変更","ベッドに置く":"底面を接地","モデル分析":"形状を調査","面を合わせる":"面を揃える",
             "スナップ":"吸着を設定","はめ合い調整":"隙間を調整","合体":"一体にする","くり抜き":"重なりを削る",
             "干渉チェック":"重なり確認","STL出力":"印刷用に保存","半透明":"奥を透かす"})

def arranged(title,names,layouts):
    group=("平面" if title in ("上面","底面","側面","傾斜面") else
           "辺" if title.startswith("辺 ") else "複数部品" if title.endswith(" 部品") else title)
    data=layouts.get(group)
    if not data or not names:
        return names[:8]
    order,pins=data
    slots=[None]*min(8,len(names))
    for i,k in enumerate(order[:len(slots)]):
        if k in pins and k in names:
            slots[i]=k
    rest=iter(k for k in dict.fromkeys(order+list(names)) if k in names and k not in slots)
    return tuple(k or next(rest) for k in slots)


def context(panel,editor):
    if editor is not None:
        if editor.canvas.arc_end is not None or editor.canvas.start is not None:
            return "",()
        if editor.canvas.vertices:
            if editor.tool!="輪郭":
                return "",()
            return "輪郭",("直線","円弧")
        return "作図",SKETCH
    panel.refresh()
    selected=panel.selection()
    if not selected:
        return "作成",EMPTY
    import printcad_edit
    active={k for k,b in panel.buttons.items() if b.isEnabled()}
    title,ops=printcad_edit.context(selected,active)
    if len(selected)>1:
        names=ops
    elif title in ("上面","底面","側面","傾斜面"):
        names=[("面に穴" if k=="貫通穴" and k not in active else k) for k in FACE]
        names+=["ネジ通し穴","磁石穴","断面"]
    elif title=="立体":
        names=["スケッチ再編集","加工履歴"]+list(PART)
    else:
        names=ops
    return title,tuple(k for k in dict.fromkeys(names) if k in active)


def tint(color,opacity):
    c=G.QColor(color)
    c.setAlphaF(opacity)
    return c


class Wheel(Q.QWidget):
    def __init__(self,parent,pos,title,names,controller):
        super().__init__(parent)
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.setGeometry(parent.rect())
        self.names,self.title=names,title
        self.origin=pos
        self.radius=min(controller.size/2,min(self.width(),self.height())/2-12)
        pad=int(self.radius+10)
        self.center=C.QPoint(max(pad,min(self.width()-pad,pos.x())),max(pad,min(self.height()-pad,pos.y())))
        self.opacity=controller.opacity/100
        self.hot=-1
        self.held=True
        self.started=time.monotonic()
        self.fade=C.QVariantAnimation(self)
        self.fade.setDuration(90)
        self.fade.setStartValue(0.)
        self.fade.setEndValue(1.)
        self.fade.valueChanged.connect(lambda *_:self.update())
        self.icons=controller.icons
        self.key=controller.key
        self.show()
        self.raise_()
        self.fade.start()

    def sector(self,pos):
        if math.hypot(pos.x()-self.center.x(),pos.y()-self.center.y())<self.radius*.32:
            return -1
        d=pos-(self.origin if self.held else self.center)
        distance=math.hypot(d.x(),d.y())
        if distance<self.radius*.32 or (not self.held and distance>self.radius):
            return -1
        angle=math.atan2(d.x(),-d.y())/math.tau
        return int(math.floor(angle*len(self.names)+.5))%len(self.names)

    def hover(self,pos):
        index=self.sector(pos)
        if index!=self.hot:
            self.hot=index
            self.update()

    def paintEvent(self,event):
        painter=G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.translate(self.center)
        amount=float(self.fade.currentValue() or 0)
        painter.setOpacity(amount)
        painter.scale(.94+.06*amount,.94+.06*amount)
        r=self.radius
        hub=r*.32
        step=360/len(self.names)
        # Paint a continuous annulus so antialiasing cannot open radial gaps.
        ring=G.QPainterPath()
        ring.setFillRule(C.Qt.OddEvenFill)
        ring.addEllipse(C.QPointF(),r,r)
        ring.addEllipse(C.QPointF(),hub,hub)
        painter.fillPath(ring,tint("#f8fcff",self.opacity))
        if self.hot>=0:
            sector=G.QPainterPath()
            sector.moveTo(0,0)
            sector.arcTo(C.QRectF(-r,-r,2*r,2*r),90-(self.hot+.5)*step,step)
            sector.closeSubpath()
            painter.save()
            painter.setClipPath(ring)
            painter.fillPath(sector,tint("#00786e",.95))
            painter.restore()
        painter.setPen(G.QPen(tint("#245369",.36),1))
        painter.setBrush(C.Qt.NoBrush)
        painter.drawPath(ring)
        for i in range(len(self.names)):
            angle=math.radians(90-(i+.5)*step)
            unit=C.QPointF(math.cos(angle),-math.sin(angle))
            painter.drawLine(unit*hub,unit*r)
        font=painter.font()
        font.setBold(True)
        font.setPixelSize(max(10,min(15,int(r*.09))))
        painter.setFont(font)
        for i,name in enumerate(self.names):
            active=i==self.hot
            angle=90-i*step
            mid=math.radians(angle)
            dr=4 if active else 0
            painter.save()
            painter.translate(r*.69*math.cos(mid),-r*.69*math.sin(mid))
            sz=int(r*.16)+dr
            glyph={"作図補助":"guide","練習を始める":"lesson"}.get(name,name)
            icon(glyph,"#ffffff" if active else "#00665e").paint(painter,C.QRect(-sz//2,-sz//2 if self.icons else -sz-2,sz,sz))
            painter.setPen(G.QColor("#ffffff" if active else "#122d43"))
            if not self.icons:
                painter.drawText(C.QRectF(-r*.41,0,r*.82,24),C.Qt.AlignCenter,SHORT.get(name,name))
            painter.restore()
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(tint("#10283f",.60))
        painter.drawEllipse(C.QPointF(0,0),hub,hub)
        painter.setBrush(G.QColor("white"))
        if self.hot>=0:
            name=self.names[self.hot]
            font.setPixelSize(int(hub*.25))
            painter.setFont(font)
            painter.setPen(G.QColor("white"))
            for y,string in ((-21,SHORT.get(name,name)),(0,HINT.get(name,self.title+"で使用"))):
                painter.drawText(C.QRectF(-hub,y,hub*2,21),C.Qt.AlignCenter,
                                 painter.fontMetrics().elidedText(string,C.Qt.ElideRight,int(hub*1.84)))
            painter.end()
            return
        keywidth=painter.fontMetrics().horizontalAdvance(self.key)+14
        cap=C.QRectF(-keywidth/2,-24,keywidth,22)
        painter.drawRoundedRect(cap,5,5)
        painter.setPen(G.QColor("#10283f"))
        painter.drawText(cap,C.Qt.AlignCenter,self.key)
        painter.setPen(G.QColor("white"))
        painter.drawText(C.QRectF(-r*.32,0,r*.64,22),C.Qt.AlignCenter,self.title)
        painter.end()


class Controller(C.QObject):
    def __init__(self,panel,prefs):
        super().__init__(panel)
        self.panel=panel
        self.prefs=prefs
        self.key=prefs.GetString("PieKey","Q")
        if self.key not in KEYS:
            self.key="Q"
        self.size=max(260,min(380,prefs.GetInt("PieSize",300)))
        self.opacity=max(55,min(100,prefs.GetInt("PieOpacity",75)))
        self.icons=prefs.GetBool("PieIcons",False)
        self.layouts={}
        try:
            for key,(order,pins) in json.loads(prefs.GetString("PieLayouts","{}")).items():
                if key in GROUPS and sorted(order)==sorted(GROUPS[key]) and isinstance(pins,list):
                    self.layouts[key]=[list(order),pins]
        except (TypeError,ValueError,AttributeError):
            pass
        self.wheel=None
        self.editor=None
        self.configure_key()
        Q.QApplication.instance().installEventFilter(self)

    def configure_key(self):
        self.code=ord(self.key[-1]) if self.key!="オフ" else 0
        self.mods=C.Qt.ShiftModifier if "+" in self.key else C.Qt.NoModifier
        self.panel.pie_button.setText("パイメニュー　"+self.key+"　設定")
        self.panel.editor.pie_key=self.key if self.code else ""

    def stop(self):
        Q.QApplication.instance().removeEventFilter(self)
        self.close()

    def settings(self):
        dlg=Q.QDialog(self.panel)
        dlg.setWindowTitle("パイメニュー")
        dlg.setStyleSheet(STYLE)
        form=Q.QFormLayout(dlg)
        form.addRow(label("マウスの位置で操作を選択","heading"))
        keys=Q.QComboBox()
        keys.addItems(KEYS)
        keys.setCurrentText(self.key)
        form.addRow("呼び出しキー",keys)
        size=Q.QSpinBox()
        size.setRange(260,380)
        size.setSingleStep(10)
        size.setValue(self.size)
        size.setSuffix(" px")
        form.addRow("直径",size)
        alpha=Q.QSpinBox()
        alpha.setRange(55,100)
        alpha.setSingleStep(5)
        alpha.setValue(self.opacity)
        alpha.setSuffix(" %")
        form.addRow("背景の不透明度",alpha)
        form.addRow(label("短押し → クリックで選択\n長押し → 方向を選んでキーを離す\n中央・右クリック・Esc でキャンセル"))
        icons=Q.QCheckBox("アイコンのみ表示")
        icons.setChecked(self.icons)
        form.addRow(icons)
        group=Q.QComboBox()
        group.addItems(list(GROUPS))
        form.addRow("対象",group)
        form.addRow(label("上から時計回りに最大8件。ドラッグで並べ替え\nチェックで位置を固定（使えない操作は省略）"))
        items=Q.QListWidget()
        items.setDragDropMode(Q.QAbstractItemView.InternalMove)
        items.setFixedHeight(164)
        form.addRow(items)
        reset=Q.QPushButton("この対象を初期設定に戻す")
        form.addRow(reset)
        layouts=self.layouts.copy()
        current=[]
        def save():
            if current:
                rows=[items.item(i) for i in range(items.count())]
                order=[row.text() for row in rows]
                pins=[row.text() for row in rows[:8] if row.checkState()==C.Qt.Checked]
                if pins or order!=list(GROUPS[current[0]]):
                    layouts[current[0]]=[order,pins]
                else:
                    layouts.pop(current[0],None)
        def load(key):
            save()
            current[:]=[key]
            items.clear()
            order,pins=layouts.get(key,(GROUPS[key],[]))
            for name in order:
                row=Q.QListWidgetItem(name,items)
                row.setCheckState(C.Qt.Checked if name in pins else C.Qt.Unchecked)
        def restore():
            current.clear()
            layouts.pop(group.currentText(),None)
            load(group.currentText())
        load(group.currentText())
        group.currentTextChanged.connect(load)
        reset.clicked.connect(restore)
        box=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(box,"適用")
        form.addRow(box)
        box.accepted.connect(dlg.accept)
        box.rejected.connect(dlg.reject)
        accepted=dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()
        if accepted:
            save()
            self.layouts=layouts
            self.icons=icons.isChecked()
            self.prefs.SetBool("PieIcons",self.icons)
            self.prefs.SetString("PieLayouts",json.dumps(layouts))
            self.key,self.size,self.opacity=keys.currentText(),size.value(),alpha.value()
            self.prefs.SetString("PieKey",self.key)
            self.prefs.SetInt("PieSize",self.size)
            self.prefs.SetInt("PieOpacity",self.opacity)
            self.configure_key()
        dlg.deleteLater()

    def target(self):
        app=Q.QApplication
        if app.activePopupWidget() or app.mouseButtons()!=C.Qt.NoButton or self.panel.editor.dragging:
            return None,None
        focus=app.focusWidget()
        if isinstance(focus,(Q.QLineEdit,Q.QAbstractSpinBox,Q.QTextEdit,Q.QPlainTextEdit,Q.QComboBox)):
            return None,None
        window=app.activeModalWidget() or app.activeWindow()
        if window is self.panel.window() and self.panel.isVisible():
            area=self.panel.editor.area
            editor=None
            if area is None or not area.inherits("Gui::View3DInventor"):
                return None,None
        elif type(window).__module__=="printcad_paint" and hasattr(window,"canvas"):
            editor=window
            area=window.canvas
        else:
            return None,None
        if area and area.isVisible() and min(area.width(),area.height())>=230:
            pos=area.mapFromGlobal(G.QCursor.pos())
            if area.rect().contains(pos):
                return area,editor
        return None,None

    def close(self,index=-1,animate=False):
        w=self.wheel
        if not w:
            return
        editor=self.editor
        self.wheel=self.editor=None
        if animate and w.isVisible():
            w.setAttribute(C.Qt.WA_TransparentForMouseEvents)
            w.fade.setDirection(C.QAbstractAnimation.Backward)
            w.fade.finished.connect(w.deleteLater)
            w.fade.start()
        else:
            w.hide()
            w.deleteLater()
        if index>=0:
            name=w.names[index]
            if editor:
                button=editor.aids.toggle if name=="作図補助" else editor.buttons[name]
                button.click()
            elif self.panel.buttons[name].isEnabled():
                C.QTimer.singleShot(0,lambda:self.execute(name))

    def execute(self,name):
        if self.panel.isVisible():
            self.panel.refresh()
            if self.panel.buttons[name].isEnabled():
                self.panel.run(name)

    def eventFilter(self,obj,event):
        t=event.type()
        w=self.wheel
        if not w:
            if t!=C.QEvent.KeyPress or not self.code or event.key()!=self.code or event.modifiers()!=self.mods:
                return False
            area,editor=self.target()
            if area is None:
                return False
            if not event.isAutoRepeat():
                title,names=context(self.panel,editor)
                names=arranged(title,names,self.layouts)
                if names:
                    self.editor=editor
                    self.wheel=Wheel(area,area.mapFromGlobal(G.QCursor.pos()),title,names,self)
            return True
        if (t==C.QEvent.ApplicationDeactivate or
            (t in (C.QEvent.Hide,C.QEvent.Resize,C.QEvent.Close) and obj is w.parentWidget()) or
            (t==C.QEvent.WindowDeactivate and obj is w.window())):
            self.close()
            return False
        if t in (C.QEvent.KeyPress,C.QEvent.ShortcutOverride):
            if t==C.QEvent.KeyPress and not event.isAutoRepeat():
                if event.key()==C.Qt.Key_Escape:
                    self.close(animate=True)
                elif event.key()==self.code and not w.held:
                    self.close(animate=True)
            event.accept()
            return True
        if t==C.QEvent.KeyRelease and event.key()==self.code:
            if not event.isAutoRepeat() and w.held:
                if time.monotonic()-w.started>=HOLD:
                    self.close(w.hot,True)
                else:
                    w.held=False
                    w.hover(w.mapFromGlobal(G.QCursor.pos()))
            return True
        if t==C.QEvent.MouseMove:
            point=event.globalPosition().toPoint() if hasattr(event,"globalPosition") else event.globalPos()
            w.hover(w.mapFromGlobal(point))
            return obj is w
        if t==C.QEvent.MouseButtonPress:
            if obj is w and event.button()==C.Qt.LeftButton:
                w.held=False
                self.close(w.sector(event.pos()),True)
            else:
                self.close()
            return True
        if t in (C.QEvent.Wheel,C.QEvent.MouseButtonDblClick):
            return True
        return False
