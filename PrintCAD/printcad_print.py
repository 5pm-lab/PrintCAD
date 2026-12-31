"""Axis-aligned division, loose alignment keys and sampled print diagnostics."""
import math
from itertools import product
import Part
from printcad_core import V,combine,bed_size,inside
from printcad_core import valid
import FreeCAD as App


def preflight(shape,limit=1.2,marks=None):
    b=shape.BoundBox
    report=[f"外寸　{b.XLength:.2f} × {b.YLength:.2f} × {b.ZLength:.2f} mm",
            f"立体　{len(shape.Solids)} 個　"+("形状は有効" if shape.isValid() and shape.Solids else "形状を確認してください")]
    w,d=bed_size()
    report.append(f"ベッド　{w:g} × {d:g} mm（高さは判定対象外）")
    if b.XLength>w+1e-5 or b.YLength>d+1e-5:
        report.append("ベッド寸法を超えます。向きや分割を確認してください。")
    elif not inside(shape):
        report.append("ベッドからはみ出しています。配置を確認してください。")
    try:
        count,warnings=inspect_walls(shape,limit)
        if marks is not None:
            marks.update({i:"#ce3845" for i,_ in warnings})
        report.append(f"肉厚　{count} 点を測定、{limit:g} mm 未満の候補 {len(warnings)} 面")
        if warnings:
            report.append("薄い候補　"+"、".join(f"面{i}（{v:.2f} mm）" for i,v in sorted(warnings,key=lambda x:x[1])[:5]))
    except Exception:
        report.append("肉厚　測定できませんでした。")
    over=[]
    for i,f in enumerate(shape.Faces,1):
        if f.BoundBox.ZMax<=b.ZMin+.001:
            continue
        u,v,s,t=f.ParameterRange
        try:
            if any(f.normalAt(u+(v-u)*a,s+(t-s)*c).z<-.707106 and
                   f.isInside(f.valueAt(u+(v-u)*a,s+(t-s)*c),1e-6,True)
                   for a,c in product((.15,.5,.85),repeat=2)):
                over.append(i)
        except Exception:
            continue
    if marks is not None:
        for i in over:
            marks.setdefault(i,"#ee8832")
    report.append(f"下向きの面（約45°以上）　{len(over)} 面"+("　面"+", ".join(map(str,over[:8])) if over else ""))
    report.append("現在の向きでの部分測定です。サポートの要否と薄い壁はスライサーで確認してください。")
    return "\n".join(report)


def inspect_walls(shape,limit):
    # Intersect short inward rays with the actual material, including cavities.
    warnings=[]
    checked=0
    faces=shape.Faces
    if len(faces)>240:
        raise ValueError("面数が240を超えています。部品ごとに確認してください。")
    for i,face in enumerate(faces,1):
        a,b,c,d=face.ParameterRange
        best=limit
        for fu,fv in product((.5,.18,.82),repeat=2):
            u,v=a+(b-a)*fu,c+(d-c)*fv
            p=face.valueAt(u,v)
            if not face.isInside(p,1e-6,False):
                continue
            n=face.normalAt(u,v)
            start=p-n*.0001
            line=Part.makeLine(start,p-n*(limit+.01))
            hits=line.common(shape).Edges
            for edge in hits:
                if any((w.Point-start).Length<.0002 for w in edge.Vertexes):
                    checked+=1
                    best=min(best,edge.Length+.0001)
                    break
        if best<limit-1e-4:
            warnings.append((i,best))
    if not checked:
        raise ValueError("測定点が得られませんでした。")
    return checked,warnings


def block(doc,base,size,label):
    o=doc.addObject("Part::Box","Region")
    o.Label=label
    o.Length,o.Width,o.Height=size
    o.Placement=App.Placement(V(*base),App.Rotation())
    return o


def key(doc,point,axis,diam,length,square):
    if square:
        base=[x-diam/2 for x in point]
        base[axis]=point[axis]-length/2
        size=[diam]*3
        size[axis]=length
        return block(doc,base,size,"角ダボ")
    obj=doc.addObject("Part::Cylinder","Pin")
    obj.Radius=diam/2
    obj.Height=length
    direction=V(*(1 if k==axis else 0 for k in range(3)))
    obj.Placement=App.Placement(V(*point)-direction*(length/2),App.Rotation(V(0,0,1),direction))
    return obj


def join(doc,left,right,axis,limits,diam,depth,clearance,kind):
    # Find two positions where the complete socket and a surrounding wall fit.
    axes=[i for i in range(3) if i!=axis]
    axes.sort(key=lambda i:limits[i][1]-limits[i][0],reverse=True)
    width=diam+2*clearance
    margin=width/2+1
    sizes=[hi-lo for lo,hi in limits]
    if min(sizes[i] for i in axes)<2*margin or sizes[axis]<depth+1:
        raise ValueError("接合部に肉厚が足りません。小さな径・深さか、分割のみを選択してください。")
    pins=[]
    used=[]
    for f,g in product((.25,.75,.5,.1,.9),(.5,.25,.75,.1,.9)):
        pos=[hi for lo,hi in limits]
        for i,ratio in zip(axes,(f,g)):
            lo,hi=limits[i]
            pos[i]=min(hi-margin,max(lo+margin,lo+ratio*(hi-lo)))
        if any((V(*pos)-q).Length<width+2 for q in used):
            continue
        probes=[]
        for side,obj in enumerate((left,right)):
            size=[2*margin]*3
            size[axis]=depth+1
            start=[x-margin for x in pos]
            start[axis]=pos[axis]-(0 if side else depth+1)
            probe=Part.makeBox(*size,V(*start))
            if probe.cut(obj.Shape).Volume>1e-5:
                break
            probes.append(probe)
        if len(probes)!=2:
            continue
        used.append(V(*pos))
        halves=[]
        for sign,obj in ((-1,left),(1,right)):
            mid=pos[:]
            mid[axis]+=sign*(depth-.2)/2
            tool=key(doc,mid,axis,width,depth+.2,kind==2)
            tool.Label="接合穴"
            doc.recompute()
            halves.append(combine(obj,tool,True))
        left,right=halves
        doc.recompute()
        if kind!=3:
            pin=key(doc,pos,axis,diam,depth*2-.4,kind==2)
            pin.Label="別体ダボ"
            pins.append(pin)
        if len(used)==2:
            break
    if not used:
        raise ValueError("接合穴の入る位置がありません。径を小さくするか、分割のみを選択してください。")
    return left,right,pins


def split(a,limit=175,kind=0,diam=4,depth=5,gap=.2):
    if not 10<=limit<=10000 or kind not in (0,1,2,3) or diam<1 or depth<1 or gap<0:
        raise ValueError("分割寸法を確認してください。")
    doc=a.Document
    b=a.Shape.BoundBox
    origin=[b.XMin,b.YMin,b.ZMin]
    lengths=[b.XLength,b.YLength,b.ZLength]
    counts=[max(1,math.ceil((v-1e-5)/limit)) for v in lengths]
    if math.prod(counts)==1:
        raise ValueError("指定した上限内です。分割したい場合は上限を下げてください。")
    if math.prod(counts)>32:
        raise ValueError("分割数が32を超えます。上限を大きくしてください。")
    step=[v/n for v,n in zip(lengths,counts)]
    chunks={}
    for idx in product(*(range(n) for n in counts)):
        lo=[x+i*s for x,i,s in zip(origin,idx,step)]
        mask=block(doc,lo,step,"切り出し範囲")
        doc.recompute()
        if a.Shape.common(mask.Shape).Volume<1e-6:
            doc.removeObject(mask.Name)
            continue
        obj=doc.addObject("Part::Common","Segment")
        obj.Base,obj.Tool=a,mask
        a.Visibility=mask.Visibility=False
        chunks[idx]=obj
    doc.recompute()
    if len(chunks)<2:
        raise ValueError("分割位置を見直してください。")
    pins=[]
    if kind:
        for idx in chunks:
            for axis in range(3):
                other=list(idx)
                other[axis]+=1
                other=tuple(other)
                if other not in chunks:
                    continue
                limits=[(x+i*s,x+(i+1)*s) for x,i,s in zip(origin,idx,step)]
                left,right,new=join(doc,chunks[idx],chunks[other],axis,limits,diam,depth,gap,kind)
                chunks[idx],chunks[other]=left,right
                pins.extend(new)
    doc.recompute()
    for i,o in enumerate(chunks.values(),1):
        o.Label=f"分割部品 {i:02}"
    for obj in list(chunks.values())+pins:
        valid(obj)
        bb=obj.Shape.BoundBox
        if max(bb.XLength,bb.YLength,bb.ZLength)>limit+.001:
            raise ValueError("接合部を含めると上限を超えます。")
    return list(chunks.values()),pins

def check_dialog(panel,objects):
    from printcad_paint import Preview
    import printcad_design as D
    from printcad_design import Q,G,C
    prefs=App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD")
    dlg=Q.QDialog(panel)
    dlg.setWindowTitle("印刷チェック")
    dlg.setStyleSheet(D.STYLE)
    dlg.resize(860,540)
    main=Q.QVBoxLayout(dlg)
    main.addWidget(D.processing("印刷チェック　·　現在の向きで試算","STL出力"))
    options=Q.QHBoxLayout()
    main.addLayout(options)
    fields=[]
    for title,key,default in (("ノズル径","Nozzle",.4),("積層ピッチ","LayerPitch",.2)):
        options.addWidget(D.label(title))
        f=D.Measure()
        f.setRange(.01,5)
        f.setDecimals(3)
        f.setSingleStep(.05)
        f.setSuffix(" mm")
        f.setValue(prefs.GetFloat(key,default))
        fields.append((key,f))
        options.addWidget(f)
    update=Q.QPushButton("再チェック")
    options.addWidget(update)
    body=Q.QHBoxLayout()
    main.addLayout(body,1)
    view=Preview()
    body.addWidget(view,3)
    report=Q.QTextBrowser()
    report.setStyleSheet("QTextBrowser{background:white;color:#193446;padding:7px;border:1px solid #a3bdc7}")
    body.addWidget(report,2)
    main.addWidget(D.label("赤  薄い壁　　橙  下向き　　紫  ベッドから浮く立体　　赤枠  ベッド範囲外　　ドラッグで回転"))
    close=Q.QDialogButtonBox(Q.QDialogButtonBox.Close)
    close.rejected.connect(dlg.reject)
    main.addWidget(close)
    def run():
        shape=objects[0].Shape if len(objects)==1 else Part.makeCompound([obj.Shape for obj in objects])
        width,pitch=[field.value() for key,field in fields]
        marks={}
        limit=round(3*width,5)
        text=preflight(shape,limit,marks)
        lines=[f"肉厚の目安はノズル径の3倍（{limit:g} mm）",text]
        lifted=[s for s in shape.Solids if s.BoundBox.ZMin>pitch+.001]
        lines.append(f"ベッドから1層以上離れた立体　{len(lifted)} 個")
        if shape.BoundBox.ZMin<-.001:
            lines.append("ベッドより下にある部分があります。")
        if pitch>width:
            lines.append("積層ピッチがノズル径を超えています。設定を確認してください。")
        for i,obj in enumerate(objects[:8]):
            for other in objects[:i]:
                gap=obj.Shape.distToShape(other.Shape)[0]
                lines.append(f"{obj.Label} ↔ {other.Label}　最短 {gap:.3f} mm" if gap>1e-6 else f"{obj.Label} ↔ {other.Label}　接触または重なり")
        if len(objects)>8:
            lines.append("すき間は先頭8部品まで測定")
        view.set_shape(shape)
        w,d=bed_size()
        view.outside=set()
        index={}
        floating={face.hashCode() for solid in lifted for face in solid.Faces}
        j=0
        for face in view.faces:
            if id(face) in index:
                continue
            j+=1
            index[id(face)]=j
            b=face.BoundBox
            if b.XMin<-.001 or b.XMax>w+.001 or b.YMin<-.001 or b.YMax>d+.001:
                view.outside.add(id(face))
            if floating and face.hashCode() in floating:
                marks[j]="#904bd8"
        def color(face,light):
            return G.QColor(marks.get(index[id(face)],"#6291a3")).lighter(int(80+40*light))
        view.part_color=color
        report.setPlainText("\n\n".join(lines))
        for key,field in fields:
            prefs.SetFloat(key,field.value())
    def refresh(*_):
        try:
            run()
        except Exception as exc:
            report.setPlainText("測定できませんでした。"+str(exc))
    update.clicked.connect(refresh)
    for _,field in fields:
        field.valueChanged.connect(lambda *_:report.setPlainText("設定が変わりました。「再チェック」を押してください。"))
    try:
        refresh()
        dlg.exec()
    finally:
        dlg.deleteLater()
