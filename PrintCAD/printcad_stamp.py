"""Build a face-up mirrored rubber stamp from a local monochrome SVG."""
import io
from pathlib import Path
import xml.etree.ElementTree as ET
import Part
from printcad_design import C,G,Q,Measure,dialog,actions,label
from printcad_core import V,bed_center


def artwork(data):
    import numpy as np
    from PIL import Image
    from printcad_image import trace_pixels
    try:
        from PySide6.QtSvg import QSvgRenderer
    except ImportError:
        from PySide2.QtSvg import QSvgRenderer
    if len(data)>4000000 or b"<!ENTITY" in data.upper() or b"\x00" in data:
        raise ValueError("4 MB以下のUTF-8のSVGを選んでください。")
    try:
        root=ET.fromstring(data)
    except ET.ParseError:
        raise ValueError("SVGを読み込めません。保存形式を確認してください。")
    for node in root.iter():
        if node.tag.split("}")[-1] in ("image","script","foreignObject","text","tspan"):
            raise ValueError("画像や文字はパスに変換してから読み込んでください。")
        if any(k.split("}")[-1]=="href" and not v.startswith("#") for k,v in node.attrib.items()):
            raise ValueError("外部参照を含まないSVGを使用してください。")
    svg=QSvgRenderer(C.QByteArray(data))
    size=svg.viewBoxF().size()
    if not svg.isValid() or size.isEmpty():
        raise ValueError("図柄のあるSVGを選んでください。")
    size.scale(1024,1024,C.Qt.KeepAspectRatio)
    if min(size.width(),size.height())<4:
        raise ValueError("縦横比が大きすぎます。SVGの余白を減らしてください。")
    img=G.QImage(size.toSize(),G.QImage.Format_RGB32)
    img.fill(G.QColor("white"))
    painter=G.QPainter(img)
    try:
        svg.render(painter)
    finally:
        painter.end()
    buffer=C.QBuffer()
    buffer.open(C.QIODevice.WriteOnly)
    img.save(buffer,"PNG")
    mask=np.asarray(Image.open(io.BytesIO(bytes(buffer.data()))).convert("L"))<128
    if not mask.any():
        raise ValueError("黒い部分がありません。白または透明の背景に黒で描いてください。")
    loops=trace_pixels(np.pad(mask,1),1.3,5)
    if not loops or sum(map(len,loops))>600:
        raise ValueError("図柄が細かすぎます。線を太くするか、図柄を簡略化してください。")
    return loops


def build(loops,width,margin,base,height,plate=None):
    from printcad_image_ui import geometry
    _,face,_,_=geometry([[(-x,y) for x,y in loop] for loop in loops],width)
    b=face.BoundBox
    x,y=plate or (width+2*margin,b.YLength+2*margin)
    if x<width-1e-6 or y<b.YLength-1e-6:
        raise ValueError("印面に図柄が収まりません。")
    pad=Part.makeBox(x,y,base,V(-x/2,-y/2,0))
    face.translate(V(0,0,base))
    result=pad.fuse([f.extrude(V(0,0,height)) for f in face.Faces])
    if not result.isValid() or len(result.Solids)!=1 or abs(result.Volume-pad.Volume-face.Area*height)>.001:
        raise ValueError("印面を結合できません。図柄の細い部分や重なりを確認してください。")
    result.check(True)
    result.translate(bed_center())
    return result


def pin_x(x,hole,row,release=True):
    # Preserve the previous holder and button pin layout.
    inset=1 if release and row<0 and x/2-hole-2.4>=6.4 else 0
    return x/2-hole/2-1.5-inset


def holder(x,y,base,grip,hole,gap,release=False):
    """Pocket faces up. Four vertical beads grip the flexible sheet locally."""
    depth=base-1
    a,b=x/2+gap,y/2+gap
    r=hole/2
    if min(x,y)<2*hole+6 or depth<1 or grip-depth<3:
        raise ValueError("印面を広げるか、穴を小さくして持ち手の底を3 mm以上残してください。")
    body=Part.makeBox(2*a+5,2*b+5,grip,V(-a-2.5,-b-2.5,0))
    body=body.makeFillet(2,[e for e in body.Edges if e.BoundBox.ZLength>grip-.01])
    pocket=Part.makeBox(2*a,2*b,depth+1,V(-a,-b,grip-depth))
    body=body.cut(pocket)
    for sign in (-1,1):
        for pos in (V(sign*(a+.65),0,grip-depth),V(0,sign*(b+.65),grip-depth)):
            body=body.fuse(Part.makeCylinder(1,depth,pos))
        for side in (-1,1):
            center=V(sign*pin_x(x,hole,side,release),side*(y/2-r-1.5),-1)
            body=body.cut(Part.makeCylinder(r,grip+2,center))
    if release:
        # Grip the X walls, leaving both ends of the Y slide unobstructed.
        half=(grip-depth)/2
        inset=min(1.65,(half-2)*.32)
        radius=((half-2)**2+inset**2)/(2*inset)
        for side in (-1,1):
            pos=V(side*(a+2.5+radius-inset),-b-5,half)
            body=body.cut(Part.makeCylinder(radius,2*b+10,pos,V(0,1,0)))
        body=body.cut(track(b+4,0,1))
        # Recess on the top (positive Y) edge marks the top of the artwork.
        body=body.cut(Part.makeCylinder(1,grip+2,V(0,b+2.5,-1)))
    body=body.removeSplitter()
    if not body.isValid() or len(body.Solids)!=1:
        raise ValueError("持ち手の形状を作れません。穴径と印面サイズを確認してください。")
    body.check(True)
    body.translate(bed_center())
    return body


def prism(start,length,points):
    path=[V(start,y,z) for y,z in points]
    return Part.Face(Part.makePolygon(path+[path[0]])).extrude(V(length,0,0))


BUTTON_DEPTH=3.0


def track(span,z,direction):
    depth=2 if direction>0 else BUTTON_DEPTH
    half=2.2+.7*depth
    profile=[(-1.5,z-direction),(1.5,z-direction),(half,z+depth*direction)]
    if direction>0:
        profile.append((0,z+6))
    profile.append((-half,z+depth*direction))
    groove=prism(-span,2*span,profile)
    groove.rotate(V(),V(0,0,1),-90)
    return groove


def mechanism(x,y,base,grip,hole,gap,art=None):
    """Three PLA parts in their print orientations, centred about the bed."""
    if min(x,y)<2*hole+13 or grip-base<7 or hole<3:
        raise ValueError("押し出し式には穴径3 mm以上、印面の各辺は穴径×2＋13 mm以上、持ち手はTPUより7 mm以上高くしてください。")
    body=holder(x,y,base,grip,hole,gap,True)
    w,h=x+2*gap+5,y+2*gap+5
    cap=Part.makeBox(w,h,6,V(-w/2,-h/2,0))
    cap=cap.makeFillet(3,[e for e in cap.Edges if e.BoundBox.ZLength>5])
    cap=cap.makeChamfer(1.4,1.1,[e for e in cap.Edges if e.BoundBox.ZMax<.01])
    cap=cap.cut(track(h/2+2,6,-1))
    for i in (-1,1):
        for j in (-1,1):
            p=V(i*pin_x(x,hole,j),j*(y/2-hole/2-1.5),6)
            pin=Part.makeCylinder((hole-1)/2,grip+1.5,p)
            pin=pin.makeFillet(.5,[e for e in pin.Edges if e.BoundBox.ZMin>grip+7.4])
            cap=cap.fuse(pin)
    # A through notch matches the holder without bridging a recessed mark.
    cap=cap.cut(Part.makeCylinder(2,8,V(0,h/2,-1)))
    if art:
        from printcad_image_ui import geometry
        _,face,_,_=geometry([[(-u,v) for u,v in loop] for loop in art],w-10)
        if face.BoundBox.YLength>h-14:
            face.scale((h-14)/face.BoundBox.YLength)
        face.translate(V(0,-1,-.1))
        cap=cap.cut([f.extrude(V(0,0,.7)) for f in face.Faces])
    # Keep the full bearing thickness, with 0.50 mm lateral rail clearance.
    side=x/2-hole-2.7
    stroke=base+2  # 1.5 mm retracted gap and 1.5 mm beyond the rim
    key=Part.makeBox(h,2*side,stroke,V(-h/2,-side,0))
    reach=BUTTON_DEPTH-.45
    lower=prism(-h/2,h,[(sign*(1.7+.7*d),-d)
                         for sign,d in [(-1,0),(1,0),(1,reach),(-1,reach)]])
    key=key.fuse(lower)
    # Compact flat tab doubles as the print foot.
    length=5
    start=-h/2-length
    tab_width=max(2*side+.4,min(23,2*side+3))
    pull=Part.makeBox(length,tab_width,stroke+6,V(start,-tab_width/2,-3))
    pull=pull.makeFillet(1.2,[e for e in pull.Edges if e.BoundBox.XLength>length-.1])
    # Offset the 0.9:1 roof by 0.50 mm along its normal. Intersect it
    # with the 0.70:1 flanks and leave a 0.50 mm flat at the ridge.
    intercept=5.4-.5*(1+.9**2)**.5
    shoulder=(intercept-1.7)/1.6
    half=1.7+.7*shoulder
    peak=(intercept-.25)/.9
    # Extend the ridge into the tab to support the first rail layers.
    upper=prism(start,h+length,[(u,stroke+d) for u,d in
                [(-1.7,0),(1.7,0),(half,shoulder),(.25,peak),
                 (-.25,peak),(-half,shoulder)]])
    key=key.fuse(pull).fuse(upper).removeSplitter()
    # Stand on the wide pull tab so neither dovetail needs supports.
    key.rotate(V(),V(0,1,0),-90)
    key.translate(V(stroke/2,0,h/2+length))
    for part in (cap,key):
        if not part.isValid() or len(part.Solids)!=1:
            raise ValueError("交換機構を作れません。印面と穴の寸法を確認してください。")
        part.check(True)
        part.translate(bed_center())
    return body,cap,key


def run(parent,doc):
    path=Q.QFileDialog.getOpenFileName(parent,"黒い図柄のSVGを選択","","SVG (*.svg *.SVG)")[0]
    if not path:
        raise InterruptedError()
    loops=artwork(Path(path).read_bytes())
    dlg=Q.QDialog(parent)
    dlg.setWindowTitle("SVGハンコ")
    form=dialog(dlg,"SVGハンコ","黒い部分が浮き上がります。左右反転は自動です。細い線や文字の抜けを確認してください。")
    bounds=G.QPolygonF([C.QPointF(x,-y) for loop in loops for x,y in loop]).boundingRect()
    row=Q.QHBoxLayout()
    for sign,title in [(1,"紙に押したとき"),(-1,"印面を上から見たとき")]:
        column=Q.QVBoxLayout()
        column.addWidget(label(title,"subtitle"))
        pix=G.QPixmap(200,160)
        pix.fill(G.QColor("white"))
        p=G.QPainter(pix)
        p.setRenderHint(G.QPainter.Antialiasing)
        p.translate(100,80)
        scale=min(180/bounds.width(),140/bounds.height())
        p.scale(sign*scale,scale)
        p.translate(-bounds.center())
        outline=G.QPainterPath()
        for loop in loops:
            outline.addPolygon(G.QPolygonF([C.QPointF(x,-y) for x,y in loop]))
            outline.closeSubpath()
        p.fillPath(outline,G.QColor("#134e54"))
        p.end()
        preview=Q.QLabel()
        preview.setPixmap(pix)
        column.addWidget(preview)
        row.addLayout(column)
    form.addRow(row)
    mode=Q.QComboBox()
    mode.addItems(["押し出し式  ·  印面＋持ち手＋ボタン＋スペーサー","交換用  ·  TPU印面のみ","従来型  ·  台座付きハンコ","簡易交換式  ·  印面＋穴付き持ち手"])
    form.addRow("作るもの",mode)
    dlg.setMinimumWidth(565)
    grid=Q.QGridLayout()
    form.addRow(grid)
    fields=[]
    captions=[]
    def measure(name,value,low=.1,high=1000):
        field=Measure()
        field.setRange(low,high)
        field.setValue(value)
        field.setSuffix(" mm")
        captions.append(label(name))
        fields.append(field)
        return field
    for name,value in [("図柄の幅",30),("周囲の余白",2),("台座の厚さ",5),("浮き出しの高さ",1.5)]:
        measure(name,value)
    pw=measure("印面の横幅",40,16)
    ph=measure("印面の縦幅",30,16)
    thick=measure("TPUの厚さ",4,2,10)
    grip=measure("持ち手の高さ",24,12,100)
    hole=measure("押し出し穴の直径",6,2,10)
    gap=measure("片側のすき間",.2,0,.6)
    gap.setSingleStep(.05)
    gap.setToolTip("内壁の4か所が0.35 mm出ています。きついときはすき間を増やし、緩いときは減らしてください。")
    engrave=Q.QCheckBox("背面に図柄を刻印（サポートなしで印刷する場合はオフ）")
    form.addRow(engrave)
    note=label("","status")
    form.addRow(note)
    note.setWordWrap(True)
    ratio=bounds.height()/bounds.width()
    def values():
        x,y=pw.value(),ph.value()
        width=min(fields[0].value(),x-2,(y-2)/ratio)
        return x,y,width
    def update(*_):
        kit=mode.currentIndex() in (0,3)
        single=mode.currentIndex()==2
        w,m,b,h=[f.value() for f in fields[:4]]
        if single:
            note.setText(f"完成寸法　{w+2*m:g} × {w*ratio+2*m:.2f} × {b+h:g} mm")
            return
        x,y,width=values()
        msg=f"図柄 {width:.2f} × {width*ratio:.2f} mm（余白は最低1 mm）"
        if kit:
            if mode.currentIndex()==0:
                msg+=f"\n山形を印面側、台形をボタン側に。つまみが図柄の上です（抜け止めなし）。押し棒 Ø{hole.value()-1:g} mm。交換はつまみを抜いて背面を {thick.value()+2:g} mm 押します。"
            else:
                msg+="\n背面の四隅から棒で押し出します。印面は縁より1 mm高くなります。"
            if gap.value()>=.35:
                msg+="\nすき間が広く、印面が抜けやすい設定です。"
        else:
            msg+="\n横幅・縦幅・TPUの厚さは元の印面に合わせてください。"
        note.setText(msg)
    def layout_fields(*_):
        index=mode.currentIndex()
        engrave.setVisible(index==0)
        order={1:[0,3,4,5,6],2:[0,1,2,3]}.get(index,[0,3,4,5,6,7,8,9])
        captions[0].setText("図柄の幅" if index==2 else "図柄の最大幅")
        for i,pair in enumerate(zip(captions,fields)):
            for j,widget in enumerate(pair):
                grid.removeWidget(widget)
                widget.setVisible(i in order)
                if i in order:
                    pos=order.index(i)
                    grid.addWidget(widget,pos//2,2*(pos%2)+j)
        update()
        dlg.adjustSize()
    mode.currentIndexChanged.connect(layout_fields)
    for field in fields:
        field.valueChanged.connect(update)
    layout_fields()
    buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
    actions(buttons,"ハンコを作成")
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    form.addRow(buttons)
    try:
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            raise InterruptedError()
        single=mode.currentIndex()==2
        extra=[]
        if single:
            shape=build(loops,*(f.value() for f in fields[:4]))
        else:
            x,y,width=values()
            shape=build(loops,width,0,thick.value(),fields[3].value(),(x,y))
            if mode.currentIndex() in (0,3):
                args=(x,y,thick.value(),grip.value(),hole.value(),gap.value())
                release=mode.currentIndex()==0
                if release:
                    body,cap,key=mechanism(*args,art=loops if engrave.isChecked() else None)
                else:
                    body=holder(*args)
                offset=body.BoundBox.YLength/2+3 if release else 0
                shape.translate(V(-body.BoundBox.XLength/2-3,offset,0))
                body.translate(V(x/2+3,offset,0))
                handle=doc.addObject("Part::Feature","StampPLA")
                handle.Label=f"PLA 持ち手 · 印面 {x:g} × {y:g} × {thick.value():g} mm"
                handle.Shape=body
                handle.ViewObject.ShapeColor=(.25,.45,.60)
                extra.append(handle)
                if release:
                    cap.translate(V(-key.BoundBox.XLength/2-3,-offset,0))
                    key.translate(V(cap.BoundBox.XLength/2+3,-offset,0))
                    for name,title,part,color in [
                        ("StampButtonPLA","PLA 背面ボタン · 4本ピン",cap,(.18,.38,.50)),
                        ("StampLockPLA","PLA 上側スペーサー",key,(.88,.42,.16))]:
                        piece=doc.addObject("Part::Feature",name)
                        piece.Label=title
                        piece.Shape=part
                        piece.ViewObject.ShapeColor=color
                        extra.append(piece)
        obj=doc.addObject("Part::Feature","Stamp" if single else "StampTPU")
        obj.Label=("ハンコ · " if single else f"TPU 印面 {x:g} × {y:g} × {thick.value():g} mm · ")+Path(path).stem
        obj.Shape=shape
        if not single:
            obj.ViewObject.ShapeColor=(.91,.57,.25)
        return obj,extra
    finally:
        dlg.deleteLater()
