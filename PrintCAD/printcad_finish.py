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


def matching(edge,old,shape):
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
        if node.TypeId in EDGES:
            if not unlocked(node,"Edges"):
                raise ValueError("式で制御された辺は変更できません。")
            edges=[(base.Shape.Edges[i-1].copy(),r,t) for i,r,t in node.Edges]
        else:
            for tool in drills(node):
                if (len(tool.InList)!=1 or len(node.Tool.InList)!=1 or
                    not all(unlocked(tool,k) for k in ("Radius","Placement","Height"))):
                    raise ValueError("共有または拘束された工具は変更できません。")
                if node.Tool.TypeId=="Part::Compound" and not node.Tool.Placement.isIdentity():
                    raise ValueError("移動した工具グループには対応していません。")
        saved.append((node,base.Shape.BoundBox,edges))
    return saved


def replay(doc,saved):
    doc.recompute()
    for node,old,edges in saved:
        shape=node.Base.Shape
        new=shape.BoundBox
        if edges:
            mapped=[(matching(e,old,shape),r,t) for e,r,t in edges]
            if len({i for i,r,t in mapped})!=len(mapped):
                raise ValueError("加工する辺が重なりました。")
            node.Edges=mapped
        else:
            tools=drills(node)
            for tool in tools:
                pose=tool.Placement
                axis=pose.Rotation.multVec(V(0,0,1))
                if abs(axis.z-1)<1e-6 and pose.Base.z<old.ZMin and pose.Base.z+tool.Height.Value>old.ZMax:
                    tool.Height=new.ZLength+2
                pose.Base=remap(pose.Base,old,new)
                tool.Placement=pose
            doc.recompute()
            for tool in tools:
                if shape.common(tool.Shape).Volume<1e-7:
                    raise ValueError("穴が部品から外れます。位置を確認してください。")
            for i,t in enumerate(tools):
                if any(t.Shape.common(other.Shape).Volume>1e-7 for other in tools[:i]):
                    raise ValueError("配列の穴が重なります。")
        doc.recompute()
        if not node.isValid() or node.Shape.isNull() or not node.Shape.Solids or not node.Shape.isValid():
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


def choose_step(panel,steps):
    import printcad_design as D
    dlg=Q.QDialog(panel)
    dlg.setWindowTitle("加工履歴")
    form=D.dialog(dlg,"加工履歴","上から順に加工しています。配列の穴はまとめて変更します。")
    dlg.setMinimumWidth(390)
    listing=Q.QListWidget()
    for i,node in enumerate(steps,1):
        listing.addItem(f"{i}　{describe(node)}")
    listing.setCurrentRow(len(steps)-1)
    listing.setFixedHeight(min(280,max(110,len(steps)*32+10)))
    form.addRow(listing)
    buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
    D.actions(buttons,"変更")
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
        return index,action==2
    finally:
        dlg.deleteLater()


def history(panel,doc,obj):
    root,steps=chain(obj)
    if not steps:
        raise ValueError("穴・角丸・面取りがある部品を選択してください。")
    if obj.InList:
        raise ValueError("ツリーで最後の加工結果を選択してください。")
    saved=snapshot(steps)
    index,action=choose_step(panel,steps)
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
        node.Edges=[(i,value,value) for i,r,t in node.Edges]
        replay(doc,saved[index+1:])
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


def edge_fits(shape,ids,r,rounding=True):
    try:
        make=shape.makeFillet if rounding else shape.makeChamfer
        trial=make(r,[shape.Edges[i-1] for i in ids])
        return (not trial.isNull() and len(trial.Solids)==len(shape.Solids)
                and trial.isValid() and trial.Volume>0)
    except Exception:
        return False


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
    amount.setValue(initial or .01)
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
    def update(*args):
        valid=False
        selected=[]
        try:
            selected=tangent_chain(obj.Shape,ids) if extend.isChecked() else ids
            r=amount.value()
            if not (not extend.isChecked() and initial==r) and not edge_fits(obj.Shape,selected,r,rounding):
                raise ValueError("半径を小さくしてください。")
            feature.Edges=[(i,r,r) for i in selected]
            doc.recompute()
            valid=feature.isValid() and not feature.Shape.isNull() and bool(feature.Shape.Solids) and feature.Shape.isValid()
        except Exception:
            pass
        retry.hide()
        if not valid and selected:
            suggested=initial_radius(obj.Shape,selected,rounding) if extend.isChecked() else initial
            if suggested and suggested!=amount.value():
                retry.setProperty("suggestion",suggested)
                retry.setText(f"{suggested:g} mm で再試行")
                retry.show()
        feature.Visibility=valid
        obj.Visibility=not valid
        buttons.button(Q.QDialogButtonBox.Ok).setEnabled(valid)
        if valid and initial==r and r<default and not extend.isChecked():
            label="半径" if rounding else "幅"
            note.setText(f"{default} mm では収まらないため、{label} {r:g} mm に調整しました。")
        else:
            note.setText(f"プレビュー中　辺 {len(selected)} 本" if valid else "この寸法では形を作れません。近くの穴や短い辺を確認し、寸法を小さくするか辺を1本ずつ試してください。")
    amount.valueChanged.connect(update)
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
        dlg.deleteLater()
