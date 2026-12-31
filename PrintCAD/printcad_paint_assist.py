"""Local, non-destructive sketch aids. All distances in mm, in the active plane."""
import math
import Part
from printcad_design import Q,C,G
import printcad_paint_model as M

def xy(v):
    return complex(v.x,v.y)

def references(aids,shape):
    for e in shape.Edges[:300]:
        a,b=xy(e.valueAt(e.FirstParameter)),xy(e.valueAt(e.LastParameter))
        aids.refs.extend((a,b))
        if isinstance(e.Curve,Part.Line) and abs(a-b)>1e-6:
            aids.lines.append((a,b))
        elif isinstance(e.Curve,Part.Circle):
            aids.circles.append((xy(e.Curve.Center),e.Curve.Radius,e))

def infer(aids,raw,p,locked):
    cv=aids.ui.canvas
    pts=cv.vertices
    a=pts[-1] if pts else cv.start
    if cv.arc_end is not None or aids.ui.tool not in ("直線","輪郭","補助線","円弧","円","四角"):
        return p
    lines=aids.lines+cv.segments+[(x,y) for x,y,c in zip(pts,pts[1:],cv.bends) if c is None]
    tol=min(5/cv.scale,.38*aids.ui.step())
    locked=locked or abs(raw-p)*cv.scale<1.1
    best=None
    def offer(t,name,x,y,priority=1):
        nonlocal best
        if a is not None and abs(t-a)<1e-7:
            return
        if abs(t-p)<1e-6 or (not locked and abs(raw-t)<tol and abs(raw-t)<abs(raw-p)+1e-8):
            score=(priority,abs(raw-t))
            if best is None or score<best[0]:
                best=(score,t,name,x,y)
    for center,r,e in aids.circles[:100]:
        offer(center,"中心",center,center,0)
        if aids.ui.tool=="円" and a is not None and abs(raw-a)>1e-7:
            offer(a+(raw-a)*r/abs(raw-a),"同じ半径",center,center+r,0)
        if a is not None and abs(a-center)>r:
            d=a-center
            for side in (-1,1):
                t=center+d*(r*r+side*1j*r*math.sqrt(abs(d)**2-r*r))/abs(d)**2
                if abs(t-raw)<tol and e.distToShape(Part.Vertex(M.vec(t)))[0]<1e-6:
                    offer(t,"接点",center,t,0)
    for x,y in lines[-200:]:
        v=y-x
        if abs(v)<1e-6:
            continue
        u=((raw-x)/v).real
        if u<0 or u>1:
            offer(x+v*u,"延長線",x,x+v*u,2)
        if a is None or abs(raw-a)<1e-7 or aids.ui.tool in ("四角","円"):
            continue
        for j,name in ((1,"平行"),(1j,"直角")):
            t=a+j*v*((raw-a)/(j*v)).real
            offer(t,name,x,y)
        offer(a+(raw-a)*abs(v)/abs(raw-a),"同じ長さ",x,y,2)
        if abs(abs(p-a)-abs(v))<1e-6 and best and best[2] in ("平行","直角") and abs(best[1]-p)<1e-6:
            best=(best[0],p,best[2]+"・同じ長さ",best[3],best[4])
    if len(pts)>=2:
        offer(2*pts[-1]-pts[-2],"等間隔",pts[-2],2*pts[-1]-pts[-2],0)
    centers=tuple(aids.centers[-40:])
    if getattr(aids,"spacing_key",None)!=centers:
        aids.spacing_key=centers
        aids.spacing=sorted(((t.real,t.imag,b,c) for i,c in enumerate(centers)
                             for b in centers[:i] if abs(b-c)>1e-6
                             for t in (2*c-b,2*b-c,(b+c)/2)),key=lambda x:x[0])
    from bisect import bisect_left
    radius=tol+abs(raw-p)+1e-6
    start=bisect_left(aids.spacing,(raw.real-radius,))
    for i in range(start,len(aids.spacing)):
        x,y,b,c=aids.spacing[i]
        if x>raw.real+radius:
            break
        if abs(y-raw.imag)<=radius:
            offer(complex(x,y),"等間隔",b,c,0)
    if best:
        _,p,aids.note,x,y=best
        aids.reference=x,y
    elif aids.axes:
        aids.note="縦横一致" if len(aids.axes)==2 else ("垂直" if aids.axes[0][0]==0 else "水平")
    return p

def guide_edit(cv,raw):
    from printcad_guides import intersections
    ui=cv.ui
    if ui.tool=="領域追加":
        face=cv.locate_region(raw)
        if face is None:
            raise ValueError("補助線で閉じた領域をクリックしてください。")
        shape=face
    else:
        hits=[]
        for i,(a,b) in enumerate(cv.segments):
            if abs(b-a)<1e-7:
                continue
            t=max(0,min(1,((raw-a)/(b-a)).real))
            hits.append((abs(raw-a-t*(b-a)),i,t))
        if not hits or min(hits)[0]*cv.scale>10:
            raise ValueError("紫の補助線をクリックしてください。")
        _,i,t=min(hits)
        a,b=cv.segments[i]
        if ui.tool=="トリム":
            cuts={0.,1.}
            for other in cv.segments:
                for z in intersections((a,b),other):
                    cuts.add(round(((z-a)/(b-a)).real,10))
            cuts=sorted(cuts)
            lo,hi=next((x,y) for x,y in zip(cuts,cuts[1:]) if x<=t<=y)
            ui.remember()
            cv.segments[i:i+1]=[(a+x*(b-a),a+y*(b-a)) for x,y in ((0,lo),(hi,1)) if (y-x)*abs(b-a)>1e-6]
            cv.guide()
            ui.message("補助線を交点まで削除しました。Ctrl+Z で戻せます。")
            return
        source=ui.current().shape
        if source is None:
            raise ValueError("コピーする図形を描いてください。")
        if cv.mirror_index is not None:
            source=ui.current().items()[cv.mirror_index][0]
        shape=source.mirror(M.vec(a),M.vec((b-a)*1j))
    layer=ui.current()
    result=M.combine(layer.shape,shape,False)
    if layer.shape and result.Area<=layer.shape.Area+1e-7:
        raise ValueError("元の図形と完全に重なります。")
    ui.paint(result,layer.items()+((shape,False),))
    ui.select("補助線" if ui.tool=="領域追加" else "範囲")

def dimension(cv,first=""):
    ui=cv.ui
    tool=ui.tool
    a=cv.vertices[-1] if cv.vertices else cv.start
    if a is None:
        ui.message("始点を指定してから数字を入力します。")
        return
    d=cv.cursor-a
    cv.live.stop()
    dlg=Q.QDialog(ui)
    dlg.setWindowTitle(tool+"の寸法")
    form=Q.QFormLayout(dlg)
    rect=tool=="四角"
    labels=["幅 (mm)","高さ (mm)"] if rect else ["直径 (mm)"] if tool=="円" else ["長さ (mm)","角度 (°)"]
    values=[abs(d.real),abs(d.imag)] if rect else [2*abs(d)] if tool=="円" else [abs(d),math.degrees(math.atan2(d.imag,d.real))]
    fields=[]
    for name,value in zip(labels,values):
        field=Q.QLineEdit(f"{value:.6f}".rstrip("0").rstrip("."))
        fields.append(field)
        form.addRow(name,field)
    hint=Q.QLabel("Tab で次へ  ·  Enter で確定  ·  Esc で中止")
    form.addRow(hint)
    ok=Q.QPushButton("確定")
    ok.setDefault(True)
    form.addRow(ok)
    def accept():
        try:
            values=[float(f.text()) for f in fields]
            if not all(math.isfinite(v) and abs(v)<=100000 for v in values) or values[0]<=0 or (rect and values[1]<=0):
                raise ValueError()
            dlg.values=values
            dlg.accept()
        except ValueError:
            hint.setText("寸法には正の数を入力してください。")
    ok.clicked.connect(accept)
    if first:
        fields[0].setText(first)
    else:
        fields[0].selectAll()
    fields[0].setFocus()
    cv.start=None
    cv.releaseMouse()
    dlg.adjustSize()
    anchor=G.QCursor.pos()
    screen=(G.QGuiApplication.screenAt(anchor) or cv.screen()).availableGeometry()
    x=anchor.x()+18 if anchor.x()+dlg.width()+32<screen.right() else anchor.x()-dlg.width()-18
    dlg.move(max(screen.left()+8,x),max(screen.top()+36,min(anchor.y()+16,screen.bottom()-dlg.height()-14)))
    accepted=dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()
    dlg.deleteLater()
    if not accepted:
        ui.preview.set_shape(ui.result)
        cv.update()
        return
    n=dlg.values[0]
    if rect:
        b=a+complex(math.copysign(n,d.real),math.copysign(dlg.values[1],d.imag))
    elif tool=="円":
        b=a+n/2
    else:
        angle=math.radians(dlg.values[1])
        b=a+n*complex(math.cos(angle),math.sin(angle))
    cv.cursor=b
    if cv.vertices:
        cv.path_click()
    elif tool=="補助線":
        ui.remember()
        cv.segments.append((a,b))
        cv.guide()
    else:
        try:
            stroke=ui.aids.stroke(a,b)
            ui.paint_stroke(stroke)
            ui.aids.set_latest(stroke)
            ui.aids.adding(a,b)
        except Exception as exc:
            ui.message(str(exc))
    cv.update()

def modify(shape,mode,size,which,corner):
    parts=[]
    for face in shape.Faces:
        if mode=="オフセット":
            outer=which not in (1,3)
            def expand(w,grow):
                wires=w.makeOffset2D(size if grow else -size,2).Wires
                if len(wires)!=1 or not wires[0].isClosed():
                    raise ValueError("外周が分割されます。")
                f=Part.Face(wires[0])
                if (f.Area>Part.Face(w).Area)!=grow:
                    raise ValueError("幅を小さくしてください。")
                return f
            changed=expand(face.OuterWire,outer)
            for hole in face.Wires:
                if not hole.isSame(face.OuterWire):
                    changed=changed.cut(expand(hole,not outer))
            if not changed.Faces or (changed.Area>face.Area)!=outer:
                raise ValueError("オフセット量を小さくしてください。")
            if which==2:
                changed=changed.cut(face)
            elif which==3:
                changed=face.cut(changed)
            parts.extend(changed.Faces)
            continue
        solid=face.extrude(M.V(0,0,1))
        edges=[]
        for e in solid.Edges:
            if e.BoundBox.ZLength<.99:
                continue
            p=xy(e.Vertexes[0].Point)
            if corner is not None and abs(p-corner)>1e-5:
                continue
            if which and not any(abs(xy(v.Point)-p)<1e-5 for v in face.OuterWire.Vertexes)==(which==1):
                continue
            neighbors=[s for s in face.Edges if any(abs(xy(v.Point)-p)<1e-5 for v in s.Vertexes)]
            if len(neighbors)!=2:
                continue
            def tangent(s):
                return s.tangentAt(min((s.FirstParameter,s.LastParameter),key=lambda t:abs(xy(s.valueAt(t))-p)))
            if tangent(neighbors[0]).cross(tangent(neighbors[1])).Length>1e-6:
                edges.append(e)
        if edges:
            solid=(solid.makeFillet if mode=="角丸" else solid.makeChamfer)(size,edges)
        parts.extend(f for f in solid.Faces if abs(f.BoundBox.ZMax)<1e-6)
    if not parts:
        raise ValueError("加工できる面がありません。")
    result=Part.makeCompound(parts) if len(parts)>1 else parts[0]
    if not result.isValid() or result.Area<1e-7:
        raise ValueError("寸法を小さくしてください。")
    if mode!="オフセット" and abs(result.Area-shape.Area)<1e-8 and result.cut(shape).Area+shape.cut(result).Area<1e-9:
        raise ValueError("指定した種類の角がありません。")
    return result

def adjust(ui,mode):
    cv=ui.canvas
    index=cv.picked
    if index is None:
        return
    layer=ui.current()
    shape,erase=layer.items()[index]
    dlg=Q.QDialog(ui)
    dlg.setWindowTitle(mode+"  ·  選択図形")
    form=Q.QFormLayout(dlg)
    scope=Q.QComboBox()
    offset=mode=="オフセット"
    scope.addItems(["外側に広げる","内側に縮める","外側に枠を作る","内側に枠を作る"] if offset else ["選んだ位置に近い角","すべての角","外周の角","内周の角"])
    form.addRow("対象",scope)
    duplicate=Q.QCheckBox("元の図形を残して複製")
    if offset:
        form.addRow(duplicate)
    from printcad_design import ScrubSpin
    box=ScrubSpin()
    box.setRange(.01,1000)
    box.setSingleStep(.1)
    box.setValue(1)
    box.setSuffix(" mm")
    form.addRow("半径" if mode=="角丸" else "幅",box)
    slider=Q.QSlider(C.Qt.Horizontal)
    slider.setRange(1,2000)
    slider.setValue(100)
    slider.valueChanged.connect(lambda n:box.setValue(n/100))
    form.addRow(slider)
    msg=Q.QLabel()
    form.addRow(msg)
    ok=Q.QPushButton("適用")
    form.addRow(ok)
    ok.clicked.connect(dlg.accept)
    def preview():
        ok.setEnabled(False)
        cv.proposed=[]
        try:
            i=scope.currentIndex()
            corner=None
            if not offset and i==0:
                corner=min((xy(v.Point) for v in shape.Vertexes),key=lambda p:abs(p-cv.pick_at))
            part=modify(shape,mode,box.value(),i if offset else max(0,i-1),corner)
            items=list(layer.items())
            if duplicate.isChecked():
                items.append((part,erase))
            else:
                items[index]=(part,erase)
            result=None
            for obj,cut in items:
                result=M.combine(result,obj,cut)
            dlg.change=(result,tuple(items))
            cv.proposed=[[xy(v) for v in w.discretize(Deflection=.025)] for w in part.Wires]
            b=part.BoundBox
            msg.setText(f"青線が変更後の形です　{b.XLength:.2f} × {b.YLength:.2f} mm")
            ok.setEnabled(True)
        except Exception:
            msg.setText("対象の角や寸法を変更してください。")
        cv.update()
    timer=C.QTimer(dlg)
    timer.setSingleShot(True)
    timer.timeout.connect(preview)
    def schedule(*args):
        slider.blockSignals(True)
        slider.setValue(round(box.value()*100))
        slider.blockSignals(False)
        ok.setEnabled(False)
        timer.start(65)
    box.valueChanged.connect(schedule)
    scope.currentIndexChanged.connect(schedule)
    duplicate.toggled.connect(schedule)
    preview()
    dlg.move(ui.mapToGlobal(C.QPoint(max(0,ui.width()-370),160)))
    accepted=(dlg.exec() if hasattr(dlg,'exec') else dlg.exec_())
    timer.stop()
    cv.proposed=[]
    cv.update()
    if accepted and ok.isEnabled():
        ui.paint(*dlg.change)
        cv.pick_figure(len(dlg.change[1])-1 if duplicate.isChecked() else index)
    dlg.deleteLater()


def inspect_path(cv,closing=True,via=None):
    pts=cv.vertices
    issues=[]
    edges=[]
    for a,b,c in zip(pts,pts[1:]+pts[:1],cv.bends+([via] if closing else [])):
        if abs(a-b)<1e-6:
            issues.append((a,"頂点の重複"))
            continue
        edge=M.profile_edge(a,b,c)
        bounds=edge.BoundBox
        for old,x,y,box,line in edges:
            if not box.intersect(bounds):
                continue
            if line and c is None:
                # Analytic segment test avoids OCC Boolean operations at every corner.
                u,v=b-a,y-x
                k=(u.conjugate()*v).imag
                if abs(k)<1e-12:
                    if abs(((x-a)/u).imag)<1e-9:
                        lo,hi=sorted((((x-a)/u).real,((y-a)/u).real))
                        if min(1,hi)-max(0,lo)>1e-8:
                            issues.append((a+u*(min(1,hi)+max(0,lo))/2,"辺の重複"))
                else:
                    t=((x-a).conjugate()*v).imag/k
                    r=((x-a).conjugate()*u).imag/k
                    if -1e-8<=t<=1+1e-8 and -1e-8<=r<=1+1e-8 and (1e-8<t<1-1e-8 or 1e-8<r<1-1e-8):
                        issues.append((a+t*u,"自己交差"))
            else:
                if old.common(edge).Length>1e-6:
                    issues.append(((a+b)/2,"辺の重複"))
                for v in old.section(edge).Vertexes:
                    z=xy(v.Point)
                    if min(abs(z-x),abs(z-y))<1e-6 and min(abs(z-a),abs(z-b))<1e-6:
                        continue
                    issues.append((z,"自己交差"))
        edges.append((edge,a,b,bounds,c is None))
    return issues

def diagnose(ui):
    try:
        diagnose_current(ui)
    except Exception:
        ui.message("診断できない形状です。直前の操作を戻して確認してください。")

def diagnose_current(ui):
    cv=ui.canvas
    cv.issues=[]
    cv.proposed=[]
    pts=cv.vertices
    if cv.arc_end is not None:
        ui.message("先に円弧の膨らみを指定してください。")
        return
    if not pts:
        layer=ui.current()
        if layer.shape is None:
            ui.message("輪郭を描き始めるか、図形のあるレイヤーを選んでください。")
            return
        if not layer.shape.isValid():
            ui.message("無効な面があります。元に戻して輪郭を確認してください。")
            return
        items=layer.items()
        for i,(part,cut) in enumerate(items):
            for other,subtract in items[:i]:
                if cut==subtract and abs(part.Area-other.Area)<1e-7 and part.BoundBox.intersect(other.BoundBox) and part.cut(other).Area<1e-7:
                    cv.issues.append((xy(part.BoundBox.Center),"同一図形"))
        ui.message(f"同じ図形が {len(cv.issues)} 個重複しています。選択して削除できます。" if cv.issues else "確定済みの面は有効です。完全に重複した図形はありません。")
        cv.update()
        return
    if len(pts)<2:
        ui.message("もう1点追加してください。")
        return
    ready=len(pts)>2 or cv.bends[0] is not None
    cv.issues=inspect_path(cv,ready)
    if cv.issues:
        ui.message("・".join(sorted({n for _,n in cv.issues}))+" を検出。赤丸を確認し、右クリックで戻してください。")
    elif ready:
        cv.issues=[(pts[0],"始点"),(pts[-1],"終点")]
        cv.proposed=[[pts[-1],pts[0]]]
        gap=abs(pts[-1]-pts[0])
        ui.message(("微小な隙間" if gap<ui.step() else "未閉鎖")+f" {gap:.3f} mm。青線で結ぶには「隙間を閉じる」。")
    else:
        ui.message("直線1本では面になりません。頂点または円弧を追加してください。")
    cv.update()
