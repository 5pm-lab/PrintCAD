"""Edit native finishing features inside the panel's undo transaction."""
from types import SimpleNamespace
import FreeCAD as App
import Part
from printcad_design import Q
from printcad_direct import unlocked,axis_basis

V=App.Vector
EDGES={"Part::Fillet":"角丸","Part::Chamfer":"面取り"}


def drills(node):
    if node.TypeId!="Part::Cut" or not node.Tool:
        return []
    t=node.Tool
    tools=list(t.Links) if t.TypeId=="Part::Compound" else [t]
    return tools if all(c.TypeId=="Part::Cylinder" and c.Name.startswith(("Drill","Pocket")) for c in tools) else []


def chain(obj):
    steps=[]
    while obj and (obj.TypeId in EDGES or drills(obj)):
        steps.append(obj)
        obj=obj.Base
    return obj,steps[::-1]


def remap(point,old,new):
    # Preserve the nearer edge clearance on each axis, with a center constraint at ties.
    result=[]
    for k,val in zip("XYZ",(point.x,point.y,point.z)):
        lo,hi=getattr(old,k+"Min"),getattr(old,k+"Max")
        a,b=getattr(new,k+"Min"),getattr(new,k+"Max")
        if abs(2*val-lo-hi)<1e-5:
            result.append((a+b)/2)
        else:
            result.append(val+(a-lo if val<(lo+hi)/2 else b-hi))
    return V(*result)


def mapped_name(shape,key):
    return shape.getElementMappedName(key) if shape.ElementMapSize else ""

def resolve_name(shape,name,kind):
    if not name:
        return None
    key=shape.getElementIndexedName(name)
    if key and key.startswith(kind) and key[len(kind):].isdigit():
        i=int(key[len(kind):])
        if 1<=i<=shape.countElement(kind):
            return i
    return None

def support(shape,tool):
    pose=tool.Placement
    axis=pose.Rotation.multVec(V(0,0,1))
    matches=[]
    for i,f in enumerate(shape.Faces,1):
        if not isinstance(f.Surface,Part.Plane) or f.normalAt(0,0).dot(axis)>-.999999:
            continue
        depth=(f.CenterOfMass-pose.Base).dot(axis)
        if -.0001<=depth<=1.001 and f.isInside(pose.Base+axis*depth,1e-5,True):
            matches.append((depth,mapped_name(shape,"Face"+str(i)),f.BoundBox))
    return min(matches,key=lambda x:x[0]) if matches else None

def follow_face(shape,ref,point,axis,fallback):
    if not ref:
        return fallback
    depth,name,box=ref
    idx=resolve_name(shape,name,"Face")
    options=[]
    for i,f in enumerate(shape.Faces,1):
        if not isinstance(f.Surface,Part.Plane) or f.normalAt(0,0).dot(axis)>-.999999:
            continue
        local=remap(point+axis*depth,box,f.BoundBox)
        on_face=local+axis*((f.CenterOfMass-local).dot(axis))
        if not f.isInside(on_face,1e-5,True):
            continue
        target=on_face-axis*depth
        if i==idx:
            return target
        if (target-fallback).Length<1e-4 or (local-on_face).Length<1e-4:
            options.append(target)
    if len(options)==1:
        return options[0]
    exact=[p for p in options if (p-fallback).Length<1e-4]
    if len(exact)==1:
        return exact[0]
    raise ValueError("穴の基準面を特定できません。位置を確認してください。")

def matching(edge,old,shape,name=""):
    points=[remap(v.Point,old,shape.BoundBox) for v in edge.Vertexes]
    center=remap(edge.CenterOfMass,old,shape.BoundBox)
    candidates=[]
    for i,e in enumerate(shape.Edges,1):
        if type(e.Curve)!=type(edge.Curve) or len(e.Vertexes)!=len(points):
            continue
        if all(any((v.Point-p).Length<1e-4 for v in e.Vertexes) for p in points):
            if len(points)<2 or not isinstance(e.Curve,Part.Line):
                if (e.CenterOfMass-center).Length>1e-4:
                    continue
            candidates.append(i)
    tracked=resolve_name(shape,name,"Edge")
    if tracked in candidates:
        return tracked
    if not candidates and tracked:
        e=shape.Edges[tracked-1]
        if type(e.Curve)==type(edge.Curve) and len(e.Vertexes)==len(points):
            # Reject stale generated names if the edge has moved off its support.
            if (e.CenterOfMass-center).Length<1e-4 and abs(e.Length-edge.Length)<1e-5:
                return tracked
    if len(candidates)!=1:
        raise ValueError("仕上げる辺を特定できません。角丸・面取りを外してから形を変更してください。")
    return candidates[0]


def snapshot(steps):
    saved=[]
    for node in steps:
        base=node.Base
        if any(o!=node for o in base.InList):
            raise ValueError("元形状を共有する別の加工があります。独立した部品で編集してください。")
        edges=[]
        refs=[]
        if node.TypeId in EDGES:
            if not unlocked(node,"Edges"):
                raise ValueError("式で制御された辺は変更できません。")
            shape=base.Shape
            edges=[(shape.Edges[i-1].copy(),r,t,mapped_name(shape,"Edge"+str(i))) for i,r,t in node.Edges]
        else:
            for tool in drills(node):
                refs.append(support(base.Shape,tool))
                if (len(tool.InList)!=1 or len(node.Tool.InList)!=1 or
                    not all(unlocked(tool,k) for k in ("Radius","Placement","Height"))):
                    raise ValueError("共有または拘束された工具は変更できません。")
                if node.Tool.TypeId=="Part::Compound" and not node.Tool.Placement.isIdentity():
                    raise ValueError("移動した工具グループには対応していません。")
        saved.append((node,base.Shape.BoundBox,edges,refs))
    return saved


def replay(doc,saved):
    doc.recompute()
    for node,old,edges,refs in saved:
        shape=node.Base.Shape
        new=shape.BoundBox
        if edges:
            mapped=[(matching(e,old,shape,name),r,t) for e,r,t,name in edges]
            if len({i for i,r,t in mapped})!=len(mapped):
                raise ValueError("加工する辺が重なりました。")
            node.Edges=mapped
        else:
            tools=drills(node)
            rows=redistribute(tools,old,new)
            for tool,ref in zip(tools,refs):
                pose=tool.Placement
                axis=pose.Rotation.multVec(V(0,0,1))
                if abs(axis.z-1)<1e-6 and pose.Base.z<old.ZMin and pose.Base.z+tool.Height.Value>old.ZMax:
                    tool.Height=new.ZLength+2
                target=follow_face(shape,ref,pose.Base,axis,remap(pose.Base,old,new))
                for k,mapping in rows.items():
                    target[k]=mapping[round(pose.Base[k],6)]
                pose.Base=target
                tool.Placement=pose
            doc.recompute()
            for tool in tools:
                if shape.common(tool.Shape).Volume<1e-7:
                    raise ValueError("穴が部品から外れます。位置を確認してください。")
            for i,t in enumerate(tools):
                if any(t.Shape.common(other.Shape).Volume>1e-7 for other in tools[:i]):
                    raise ValueError("配列の穴が重なります。")
        doc.recompute()
        if (not node.isValid() or node.Shape.isNull() or not node.Shape.Solids or not node.Shape.isValid()
                or (edges and not finish_valid(node.Shape,shape))):
            raise ValueError("後の加工を再計算できません。寸法を確認してください。")


def repaint(panel,doc,obj):
    import printcad_paint
    root,steps=chain(obj)
    if obj.InList:
        raise ValueError("ツリーで最後の加工結果を選択してください。")
    if not hasattr(root,"PaintData"):
        raise ValueError("ペイントスケッチから作った部品を選択してください。")
    saved=snapshot(steps)
    printcad_paint.dialog(panel,doc,[SimpleNamespace(Object=root,SubElementNames=[])])
    replay(doc,saved)
    return obj


def describe(node):
    if node.TypeId in EDGES:
        return f"{EDGES[node.TypeId]}　{node.Edges[0][1]:g} mm　辺 {len(node.Edges)} 本"
    tools=drills(node)
    return f"穴　直径 {2*tools[0].Radius.Value:g} mm　{len(tools)} 個"


def without(steps,index):
    step=steps[index]
    if not step.Placement.isIdentity():
        raise ValueError("移動した加工は比較できません。")
    before=step.Base.Shape
    candidate=before
    for node in steps[index+1:]:
        if not node.Placement.isIdentity():
            raise ValueError()
        if drills(node):
            candidate=candidate.cut(node.Tool.Shape)
        else:
            edges=[candidate.Edges[matching(node.Base.Shape.Edges[i-1],node.Base.Shape.BoundBox,candidate)-1] for i,_,_ in node.Edges]
            if len({r for i,r,t in node.Edges})!=1 or any(r!=t for i,r,t in node.Edges):
                raise ValueError()
            fn=candidate.makeFillet if node.TypeId=="Part::Fillet" else candidate.makeChamfer
            candidate=fn(node.Edges[0][1],edges)
        if candidate.isNull() or not candidate.isValid() or not candidate.Solids:
            raise ValueError()
    return candidate


def redistribute(tools,old,new):
    # Rectangular arrays only. Preserve end margins and interpolate inner rows.
    if len(tools)<3:
        return {}
    pts=[t.Placement.Base for t in tools]
    axes=[sorted(set(round(p[k],6) for p in pts)) for k in range(3)]
    if len(axes[0])*len(axes[1])*len(axes[2])!=len(pts):
        return {}
    updates={}
    for k,values in enumerate(axes):
        if len(values)<3:
            continue
        pitch=values[1]-values[0]
        if any(abs(b-a-pitch)>.0001 for a,b in zip(values,values[1:])):
            continue
        lo,hi=[remap(p,old,new)[k] for p in (min(pts,key=lambda p:p[k]),max(pts,key=lambda p:p[k]))]
        if hi<=lo:
            raise ValueError("穴の間隔を確保できません。")
        updates[k]=dict(zip(values,[lo+(hi-lo)*i/(len(values)-1) for i in range(len(values))]))
    return updates


def pause_copy(doc,obj,index):
    steps=chain(obj)[1]
    shape=without(steps,index)
    result=doc.addObject("Part::Feature","PrintCADComparison")
    result.addProperty("App::PropertyLink","PrintCADOriginal","PrintCAD")
    result.PrintCADOriginal=obj
    result.addProperty("App::PropertyBool","PrintCADFixed","PrintCAD")
    result.PrintCADFixed=True
    result.Label="一時停止中  "+describe(steps[index])
    result.Shape=shape.copy()
    obj.Visibility=False
    result.Visibility=True
    return result


def choose_step(panel,steps):
    import printcad_design as D
    dlg=Q.QDialog(panel)
    dlg.setWindowTitle("加工履歴")
    from printcad_paint import Preview
    from printcad_design import C
    form=D.dialog(dlg,"加工履歴","左から加工順。ポイントで変更箇所、ダブルクリックで寸法を編集します。")
    dlg.resize(730,470)
    views=Q.QHBoxLayout()
    left,right=Preview(),Preview()
    for title,preview in (("加工前",left),("加工後　·　赤は削った部分",right)):
        column=Q.QVBoxLayout()
        column.addWidget(D.label(title,"subtitle"))
        column.addWidget(preview,1)
        views.addLayout(column)
    form.addRow(views)
    caption=D.label("")
    form.addRow(caption)
    dlg.setMinimumWidth(390)
    listing=Q.QListWidget()
    for i,node in enumerate(steps,1):
        listing.addItem(f"{i}　{describe(node)}")
    listing.setFlow(Q.QListView.LeftToRight)
    listing.setWrapping(False)
    listing.setHorizontalScrollMode(Q.QAbstractItemView.ScrollPerPixel)
    listing.setMouseTracking(True)
    listing.setFixedHeight(65)
    listing.setSpacing(4)
    disabled=Q.QCheckBox("選んだ加工を一時的に外して最終形を確認（プレビューのみ）")
    def show(index,*_):
        if index<0:
            return
        step=steps[index]
        before=step.Base.Shape
        after=step.Shape
        caption.setText(f"{index+1} / {len(steps)}　{describe(step)}")
        try:
            left.set_shape(before)
            if disabled.isChecked():
                candidate=without(steps,index)
                left.set_shape(steps[-1].Shape)
                right.set_shape(candidate)
                caption.setText("左は現在の最終形　右は "+describe(step)+" を外した試算")
            else:
                removed=before.cut(after) if step.Placement.isIdentity() else None
                right.set_shape(after,removed if removed and removed.Solids else None)
        except Exception:
            right.set_shape(None if disabled.isChecked() else after)
            caption.setText("後の加工が依存しています。比較できません。" if disabled.isChecked() else "差分表示は利用できません。")
    def hover(item):
        if not disabled.isChecked():
            listing.setCurrentItem(item)
    listing.currentRowChanged.connect(show)
    listing.itemEntered.connect(hover)
    disabled.toggled.connect(lambda *_:show(listing.currentRow()))
    listing.setCurrentRow(len(steps)-1)
    form.addRow(disabled)
    form.addRow(listing)
    buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
    D.actions(buttons,"変更")
    pause=buttons.addButton("一時停止して比較",Q.QDialogButtonBox.ActionRole)
    pause.clicked.connect(lambda:dlg.done(3))
    remove=buttons.addButton("削除…",Q.QDialogButtonBox.ActionRole)
    remove.clicked.connect(lambda:dlg.done(2))
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    listing.itemDoubleClicked.connect(lambda *_:dlg.accept())
    form.addRow(buttons)
    try:
        action=dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()
        if not action:
            raise InterruptedError()
        index=listing.currentRow()
        if action==2 and Q.QMessageBox.question(panel,"加工の削除",describe(steps[index])+" を削除しますか？",
                Q.QMessageBox.Yes|Q.QMessageBox.No,Q.QMessageBox.No)!=Q.QMessageBox.Yes:
            raise InterruptedError()
        return index,"pause" if action==3 else action==2
    finally:
        dlg.deleteLater()


def history(panel,doc,obj):
    root,steps=chain(obj)
    if not steps:
        raise ValueError("穴・角丸・面取りがある部品を選択してください。")
    if obj.InList:
        raise ValueError("ツリーで最後の加工結果を選択してください。")
    saved=snapshot(steps)
    quick=getattr(panel,"history_index",None)
    index,action=choose_step(panel,steps) if quick is None else (quick,False)
    if action=="pause":
        return pause_copy(doc,obj,index)
    node=steps[index]
    tools=drills(node)
    if action:
        if not node.Placement.isIdentity():
            raise ValueError("移動済みの加工は位置を保って削除できません。")
        base=node.Base
        if index+1<len(steps):
            steps[index+1].Base=base
        else:
            obj=base
            base.Visibility=True
        group=node.Tool if tools and node.Tool.TypeId=="Part::Compound" else None
        doc.removeObject(node.Name)
        if group:
            doc.removeObject(group.Name)
        for t in tools:
            doc.removeObject(t.Name)
        replay(doc,saved[index+1:])
    elif tools:
        t=tools[0]
        dia,x,y=panel.ask("穴の調整",[("直径",2*t.Radius.Value,.01),("横に移動",0,-10000),("縦に移動",0,-10000)])
        for t in tools:
            pose=t.Placement
            right,up=axis_basis(pose.Rotation.multVec(V(0,0,1)))
            pose.Base=pose.Base+right*x+up*y
            t.Placement=pose
            t.Radius=dia/2
        replay(doc,saved[index:])
    else:
        value=panel.ask("仕上げの調整",[("半径" if node.TypeId=="Part::Fillet" else "幅",node.Edges[0][1],.01)])[0]
        actual=apply_finish(node,[(i,value,value) for i,r,t in node.Edges],value)
        replay(doc,saved[index+1:])
        if actual!=value:
            Q.QMessageBox.information(panel,"仕上げの調整",adjustment(node,value,actual))
        if not node.isValid() or not node.Shape.isValid() or not node.Shape.Solids:
            raise ValueError("仕上げ寸法を小さくしてください。")
    return obj


def tangent_chain(shape,indices):
    """Walk only smooth, unambiguous continuations at shared vertices."""
    edges=shape.Edges
    chosen=set(indices)
    pending=list(indices)
    while pending:
        edge=edges[pending.pop()-1]
        for v in edge.Vertexes:
            tangent=edge.tangentAt(edge.FirstParameter if (edge.valueAt(edge.FirstParameter)-v.Point).Length<1e-6 else edge.LastParameter)
            matches=[]
            for i,other in enumerate(edges,1):
                if other.isSame(edge) or not any(w.isSame(v) for w in other.Vertexes):
                    continue
                t=other.FirstParameter if (other.valueAt(other.FirstParameter)-v.Point).Length<1e-6 else other.LastParameter
                if abs(tangent.dot(other.tangentAt(t)))>.999999:
                    matches.append(i)
            if len(matches)==1 and matches[0] not in chosen:
                chosen.add(matches[0])
                pending.append(matches[0])
    return sorted(chosen)


def finish_valid(result,base):
    try:
        if (result.isNull() or not result.isValid() or result.Volume<=0
                or not result.Solids or len(result.Solids)!=len(base.Solids)):
            return False
        # isValid alone can miss self-intersections at tangent endpoints.
        result.check(True)
        return True
    except Exception:
        return False


def adjustment(node,requested,actual):
    label="角丸の半径" if node.TypeId=="Part::Fillet" else "面取りの幅"
    return f"{label}を {requested:.3f} mm → {actual:.3f} mm に調整しました。"


def apply_finish(node,edges,requested,index=None):
    base=node.Base.Shape
    rounding=node.TypeId=="Part::Fillet"
    ids=[i for i,_,_ in edges]
    # Limit automatic dimensional changes to 0.05 mm.
    for step in range(6):
        value=round(requested-step*.01,9) if step else requested
        if value<.01:
            break
        candidate=[(i,value,value) if index is None or j==index else (i,r,t)
                   for j,(i,r,t) in enumerate(edges)]
        if all(r==t==value for _,r,t in candidate) and not edge_fits(base,ids,value,rounding):
            continue
        node.Edges=candidate
        node.Document.recompute()
        if node.isValid() and finish_valid(node.Shape,base):
            return value
    raise ValueError("加工面が干渉するか、寸法が大きすぎます。寸法を小さくしてください。")


def edge_fits(shape,ids,r,rounding=True):
    try:
        make=shape.makeFillet if rounding else shape.makeChamfer
        trial=make(r,[shape.Edges[i-1] for i in ids])
        return finish_valid(trial,shape)
    except Exception:
        return False


def safe_limit(shape,ids,rounding,failed):
    # Largest tested size below the failure, at 0.01 mm resolution.
    lo,hi=0,int(failed*100+.99999)
    while hi-lo>1:
        mid=(lo+hi)//2
        if edge_fits(shape,ids,mid/100,rounding):
            lo=mid
        else:
            hi=mid
    return lo/100

def initial_radius(shape,ids,rounding=True):
    # Probe temporary shapes only. FreeCAD logs failed document features.
    default=2 if rounding else 1
    if edge_fits(shape,ids,default,rounding):
        return default
    lo,hi=0,default*100
    while hi-lo>1:
        mid=(lo+hi)//2
        if edge_fits(shape,ids,mid/100,rounding):
            lo=mid
        else:
            hi=mid
    return lo/100 if lo else None


def finish_edges(panel,doc,obj,keys,title):
    import printcad_design as D
    ids=[int(k[4:]) for k in keys]
    rounding=title=="角丸"
    dlg=Q.QDialog(panel)
    dlg.setWindowTitle(title)
    form=D.dialog(dlg,title,"立体を見ながら寸法を調整します。")
    amount=D.Measure()
    amount.setRange(.01,10000)
    amount.setDecimals(3)
    amount.setSingleStep(.1)
    amount.setSuffix(" mm")
    default=2 if rounding else 1
    initial=initial_radius(obj.Shape,ids,rounding)
    previous=getattr(panel,"repeat_values",None)
    amount.setValue(previous[1] if previous and previous[0]==title else initial or .01)
    amount.setKeyboardTracking(False)
    form.addRow("半径" if rounding else "幅",amount)
    extend=Q.QCheckBox("滑らかにつながる辺も含める")
    form.addRow(extend)
    note=D.label("","status")
    note.setWordWrap(True)
    form.addRow(note)
    retry=D.button("推奨値で再試行","","undo")
    retry.setObjectName("fitRetry")
    retry.setAutoDefault(False)
    retry.clicked.connect(lambda *_:amount.setValue(retry.property("suggestion")))
    form.addRow(retry)
    buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
    D.actions(buttons,"確定")
    form.addRow(buttons)
    feature=doc.addObject("Part::Fillet" if rounding else "Part::Chamfer","Round" if rounding else "Chamfer")
    feature.Base=obj
    class Feedback(Q.QWidget):
        groups=()
        def paintEvent(self,event):
            if not self.groups:
                return
            from printcad_edit import project
            painter=D.G.QPainter(self)
            try:
                painter.setRenderHint(D.G.QPainter.Antialiasing)
                painter.setPen(D.G.QPen(D.G.QColor("#ed3434"),4))
                for index,points in enumerate(self.groups):
                    path=[project(panel.editor.view,self.parentWidget(),pt) for pt in points]
                    if not index:
                        anchor=path[len(path)//2]
                    if not self.valid:
                        painter.drawPolyline(D.G.QPolygon(path))
                D.dimension(painter,self.rect(),anchor,self.text,self.valid)
            finally:
                painter.end()
    area=panel.editor.area
    overlay=Feedback(area) if area is not None else None
    if overlay is not None:
        overlay.setObjectName("finishFeedback")
        overlay.setAttribute(D.C.Qt.WA_TransparentForMouseEvents)
        overlay.setAttribute(D.C.Qt.WA_TranslucentBackground)
        overlay.setGeometry(area.rect())
        overlay.show()
        overlay.raise_()
    paths={}
    def update(*args):
        timer.stop()
        valid=False
        selected=[]
        try:
            selected=tangent_chain(obj.Shape,ids) if extend.isChecked() else ids
            r=amount.value()
            actual=apply_finish(feature,[(i,r,r) for i in selected],r)
            valid=True
        except Exception:
            pass
        retry.hide()
        if not valid and selected:
            suggested=safe_limit(obj.Shape,selected,rounding,amount.value()) if len(selected)<=8 else initial
            if suggested and suggested!=amount.value():
                retry.setProperty("suggestion",suggested)
                retry.setText(f"確認できた寸法 {suggested:g} mm を使う")
                retry.show()
        if overlay is not None:
            marked=selected or ids
            if not valid and 1<len(marked)<=8:
                marked=[i for i in marked if not edge_fits(obj.Shape,[i],amount.value(),rounding)] or marked
            groups=[]
            for i in marked if not valid else marked[:1]:
                if i not in paths:
                    try:
                        paths[i]=obj.Shape.Edges[i-1].discretize(Number=33)
                    except Exception:
                        paths[i]=[]
                if paths[i]:
                    groups.append(paths[i])
            overlay.groups=groups
            overlay.valid=valid
            overlay.text=("角丸 R " if rounding else "面取り幅 ")+f"{actual if valid else amount.value():g} mm"
            overlay.update()
        feature.Visibility=valid
        obj.Visibility=not valid
        buttons.button(Q.QDialogButtonBox.Ok).setEnabled(valid)
        if valid and actual!=r:
            note.setText(adjustment(feature,r,actual))
        elif valid and initial==r and r<default and not extend.isChecked():
            label="半径" if rounding else "幅"
            note.setText(f"{default} mm では収まらないため、{label} {r:g} mm に調整しました。")
        else:
            note.setText(f"プレビュー中　辺 {len(selected)} 本" if valid else "この寸法では形を作れません。赤い辺は干渉の候補です。近くの穴や短い辺を確認し、寸法を小さくするか辺を1本ずつ試してください。")
    timer=D.C.QTimer(dlg)
    timer.setSingleShot(True)
    timer.timeout.connect(update)
    def schedule(*args):
        if amount.scrubbing:
            buttons.button(Q.QDialogButtonBox.Ok).setEnabled(False)
            retry.hide()
            if not timer.isActive():
                timer.start(75)
        else:
            update()
    amount.valueChanged.connect(schedule)
    amount.editingFinished.connect(lambda: update() if timer.isActive() else None)
    extend.toggled.connect(update)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    dlg.move(panel.mapToGlobal(D.C.QPoint(6,90)))
    visible=obj.Visibility
    try:
        update()
        if not (dlg.exec() if hasattr(dlg,"exec") else dlg.exec_()):
            obj.Visibility=visible
            raise InterruptedError()
        return feature
    finally:
        timer.stop()
        if overlay is not None:
            overlay.hide()
            overlay.deleteLater()
        dlg.deleteLater()
