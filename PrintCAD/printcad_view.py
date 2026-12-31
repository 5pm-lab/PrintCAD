"""Transient dimensions and exact selection-based placement."""
from pivy import coin
import FreeCAD as App
import Part
from printcad_core import V,shift


from printcad_design import Q,C


class Dimension(Q.QLabel):
    def __init__(self,panel,axis):
        super().__init__(panel.parentWidget())
        self.panel,self.axis=panel,axis
        self.setCursor(C.Qt.PointingHandCursor)
        self.setStyleSheet("QLabel{background:rgba(255,255,255,224);color:#28465b;border:1px solid #89a7b7;border-radius:5px;padding:3px 6px;font:600 12px 'Yu Gothic UI';} QLabel:hover{background:#d8f3ef;} QLabel[editing=true]{background:#145ab0;color:white;border-color:white;}")
        self.hide()

    def mouseDoubleClickEvent(self,event):
        if event.button()!=C.Qt.LeftButton:
            return
        event.accept()
        e=self.panel.editor
        if e.obj!=self.obj or not e.current() or e.dragging:
            return
        from printcad_edit import NAMES,value,source
        obj,key=self.obj,self.key
        if key.startswith(("Jig.","Paint.")):
            resize_model(self.panel,obj,key,self.axis)
            return
        owner,_=source(obj)
        x,ok=Q.QInputDialog.getDouble(self.panel,"寸法を変更",
            "XYZ"[self.axis]+"  ·  "+NAMES[key]+" (mm)",value(owner,key),.01,100000,3)
        if ok and e.obj==obj and e.current() and key==dimension_keys(obj)[self.axis]:
            e.apply({key:x})


def model_axes(obj):
    if obj.InList:
        return (None,)*3
    if hasattr(obj,"JigData"):
        import json
        from printcad_jig import TRAY,ANGLE,GUIDE,WEDGE,VEE,TRACE
        kind=json.loads(obj.JigData)["kind"]
        table={TRAY:("材料の幅","材料の奥行","壁の高さ"),ANGLE:("材料の幅","材料の奥行","壁の高さ"),
               VEE:("側面の余白","長さ","底厚"),WEDGE:("底の長さ","幅","底厚"),
               GUIDE:(None,None,"板厚"),TRACE:(None,None,"板厚")}
        return tuple("Jig."+k if k else None for k in table.get(kind,(None,)*3))
    if hasattr(obj,"PaintData"):
        import json
        data=json.loads(obj.PaintData)
        if not data.get("base") and not data.get("planes"):
            return ("Paint.0","Paint.1","Paint.2")
    return (None,)*3


def resize_model(panel,obj,key,axis):
    import json
    from types import SimpleNamespace
    before=getattr(obj.Shape.BoundBox,"XYZ"[axis]+"Length")
    jig=key.startswith("Jig.")
    message=("連動して変更する項目　"+key[4:] if jig else
             "作図全体をこの方向だけ伸縮します。穴や壁の寸法も変わります。")
    target,ok=Q.QInputDialog.getDouble(panel,"外寸を変更",message+"\n"+"XYZ"[axis]+" の外寸 (mm)",before,.01,10000,3)
    if not ok or obj!=panel.editor.obj or not panel.editor.current() or abs(target-before)<.0005:
        return
    doc=obj.Document
    if doc.HasPendingTransaction or dimension_keys(obj)[axis]!=key:
        return
    doc.openTransaction("外寸を変更")
    try:
        if jig:
            from printcad_jig import model,FIELDS
            data=json.loads(obj.JigData)
            kind,values=data["kind"],data["values"]
            name=key[4:]
            values[name]+=(target-before)/ (2 if name=="側面の余白" else 1)
            if not .01<=values[name]<=10000:
                raise ValueError(name+" が範囲外です。")
            shape=model(kind,[values[k] for k,_ in FIELDS[kind]],data["points"])
            if data.get("flip"):
                shape=shape.mirror(V(),V(1,0,0))
            placement=obj.Placement
            obj.Shape=Part.makeCompound([shape])
            obj.Placement=placement
            obj.JigData=json.dumps(data,ensure_ascii=False)
        else:
            import printcad_paint_model as M
            project=M.Project([SimpleNamespace(Object=obj)],True)
            ratio=target/before
            index=int(key[-1])
            matrix=App.Matrix()
            matrix.scale(V(*[ratio if i==index else 1 for i in range(3)]))
            for i,l in enumerate(project.layers):
                if index==2:
                    layer=M.replace(l,height=l.height*ratio,z=l.z*ratio)
                    if layer.height<.01:
                        raise ValueError("高さが小さすぎます。")
                else:
                    layer=M.replace(l,shape=l.shape.transformGeometry(matrix) if l.shape is not None else None,
                                    figures=tuple((s.transformGeometry(matrix),cut) for s,cut in l.figures))
                project.layers[i]=layer
            project.save(doc,M.build(None,project.layers))
        doc.recompute()
        from printcad_core import valid
        valid(obj)
        if abs(getattr(obj.Shape.BoundBox,"XYZ"[axis]+"Length")-target)>.001:
            raise ValueError("指定した外寸に変更できません。")
        doc.commitTransaction()
    except Exception as error:
        doc.abortTransaction()
        doc.recompute()
        panel.editor.message(str(error))
    panel.refresh()


def dimension_keys(obj):
    from printcad_edit import source,editable,AXES,CASE,value
    owner,keys=source(obj)
    rotation=obj.Placement.Rotation
    model=hasattr(obj,"PaintData") or hasattr(obj,"JigData")
    if model:
        candidates=model_axes(obj)
        if hasattr(obj,"PaintData"):
            rotation=obj.Placement.multiply(obj.PaintFrame).Rotation
    elif keys==CASE:
        candidates=("OuterX","OuterY","BodyHeight" if obj.Name.startswith("Result") and
                    getattr(obj,"Base",None) and obj.Base.TypeId=="Part::Box" and obj.TypeId=="Part::Cut" else None)
    else:
        candidates={"Part::Box":("Length","Width","Height"),
                    "Part::Cylinder":("Radius","Radius","Height"),
                    "Part::Sphere":("Radius",)*3}.get(obj.TypeId)
    mapped=[None]*3
    if candidates:
        b=obj.Shape.BoundBox
        for i,axis in enumerate(AXES):
            local=rotation.inverted().multVec(axis)
            j=max(range(3),key=lambda k:abs(local[k]))
            key=candidates[j]
            if model and key and abs(local[j])>.999999:
                mapped[i]=key
            elif not model and key and abs(local[j])>.999999 and editable(owner,key) and abs(value(owner,key)-getattr(b,"XYZ"[i]+"Length"))<1e-4:
                mapped[i]=key
    return mapped


def dimensions(b,anchors=None,keys=()):
    group=coin.SoSeparator()
    pick=coin.SoPickStyle()
    pick.style=coin.SoPickStyle.UNPICKABLE
    group.addChild(pick)
    colour=coin.SoBaseColor()
    colour.rgb=(.32,.53,.63)
    group.addChild(colour)
    style=coin.SoDrawStyle()
    style.lineWidth=1
    group.addChild(style)
    font=coin.SoFont()
    font.size=15
    group.addChild(font)
    x,y,z=b.XMin,b.YMin,b.ZMin
    space=max(3,b.DiagonalLength*.07)
    p=V(x,y,z)
    for label,start,delta,offset in [
            ("X",p,V(b.XLength,0,0),V(0,-space,0)),
            ("Y",p,V(0,b.YLength,0),V(-space,0,0)),
            ("Z",V(b.XMax,y,z),V(0,0,b.ZLength),V(space,0,0))]:
        end=start+delta
        u=start+offset
        v=end+offset
        coords=coin.SoCoordinate3()
        coords.point.setValues(0,4,[tuple(k) for k in (start,u,v,end)])
        group.addChild(coords)
        line=coin.SoLineSet()
        line.numVertices.setValue(4)
        group.addChild(line)
        if anchors is not None:
            anchors.append((u+v)*.5+offset*.22)
            if keys[len(anchors)-1]:
                continue
        tag=coin.SoSeparator()
        loc=coin.SoTranslation()
        loc.translation.setValue(*tuple((u+v)*.5+offset*.22))
        text=coin.SoText2()
        text.justification=coin.SoText2.CENTER
        text.string.setValue(f"{label}  {round(delta.Length,2):g} mm")
        tag.addChild(loc)
        tag.addChild(text)
        group.addChild(tag)
    return group


class Overlay:
    def __init__(self,panel):
        self.panel=panel
        self.labels=[Dimension(panel,i) for i in range(3)]
        self.root=self.node=self.key=None

    def position(self,view,obj):
        from printcad_edit import project
        e=self.panel.editor
        area=e.area
        if not area or e.obj!=obj or e.direct.active:
            for tag in self.labels:
                tag.hide()
            return
        offset=area.mapTo(e.main,C.QPoint())
        bounds=C.QRect(offset,area.size())
        occupied=[g.geometry() for g in e.grips+e.frame.buttons+e.direct.buttons+[e.bar,e.controls.strip,e.controls.tools,e.live,self.panel.gridBox] if g.isVisible()]
        for tag,key,point in zip(self.labels,self.keys,self.anchors):
            if not key:
                tag.hide()
                continue
            tag.obj,tag.key=obj,key
            axis="XYZ"[tag.axis]
            length=f"{getattr(obj.Shape.BoundBox,axis+'Length'):.2f}".rstrip("0").rstrip(".")
            tag.setText(f"{axis}  {length} mm")
            grip=e.dragging
            pair=getattr(grip,"pair",None)
            active=bool(grip and (tag.axis<2 and pair and (pair[tag.axis] or grip.moving)
                        or grip in e.grips and (grip.axis==tag.axis or grip==e.corner and tag.axis<2)))
            if tag.property("editing")!=active:
                tag.setProperty("editing",active)
                tag.style().unpolish(tag)
                tag.style().polish(tag)
            tag.setToolTip("ダブルクリックで"+("直径" if key=="Radius" else "寸法")+"を変更")
            tag.adjustSize()
            rect=C.QRect(C.QPoint(),tag.size())
            pos=offset+project(view,area,point)
            pos.setX(max(bounds.left()+rect.width()//2+5,min(pos.x(),bounds.right()-rect.width()//2-5)))
            pos.setY(max(bounds.top()+rect.height()//2+5,min(pos.y(),bounds.bottom()-rect.height()//2-5)))
            for dy in (0,-28,28,-56,56,-84,84,-112,112):
                rect.moveCenter(pos+C.QPoint(0,dy))
                if bounds.contains(rect) and not any(rect.intersects(r) for r in occupied):
                    tag.setGeometry(rect)
                    tag.show()
                    tag.raise_()
                    occupied.append(rect)
                    break
            else:
                tag.hide()

    def update(self,view,obj):
        root=view.getSceneGraph() if obj and hasattr(view,"getSceneGraph") else None
        if root is not None and (hasattr(obj,"PaintData") or hasattr(obj,"JigData")):
            stamp=(obj.Name,obj.Shape.hashCode(),root,bool(obj.InList))
            if stamp!=getattr(self,"model_stamp",None):
                self.model_stamp=stamp
                self.model_keys=dimension_keys(obj)
            self.keys=self.model_keys
        else:
            self.keys=dimension_keys(obj) if root is not None else []
        key=(obj.Name,obj.Shape.hashCode(),tuple(self.keys)) if root is not None else None
        if self.root==root and key==self.key:
            if root is not None:
                self.position(view,obj)
            return
        for tag in self.labels:
            tag.hide()
        if self.root is not None:
            self.root.removeChild(self.node)
        self.root,self.key=root,key
        if root is not None:
            self.anchors=[]
            self.node=dimensions(obj.Shape.BoundBox,self.anchors,self.keys)
            root.addChild(self.node)
            self.position(view,obj)


def anchor(s,mode):
    shape=s.SubObjects[0] if len(s.SubObjects)==1 else s.Object.Shape
    if mode==0:
        if shape.ShapeType=="Vertex":
            return shape.Point
        if shape.ShapeType=="Edge":
            return shape.valueAt(shape.getParameterByLength(shape.Length/2))
        return shape.BoundBox.Center
    b=s.Object.Shape.BoundBox
    return [b.Center,V(b.XMin,b.YMin,b.ZMin),V(b.XMax,b.YMax,b.ZMax)][mode-1]


def snap(sel,mode):
    if len(sel)!=2:
        raise ValueError("固定側の次に、Ctrlで移動側を選択します。")
    a,b=sel
    obj=b.Object
    if mode==4:
        if not all(len(s.SubObjects)==1 and s.SubObjects[0].ShapeType=="Face"
                   and isinstance(s.SubObjects[0].Surface,Part.Plane) for s in sel):
            raise ValueError("別々の立体の平面を1枚ずつ選択してください。")
        f,g=a.SubObjects[0],b.SubObjects[0]
        r=App.Rotation(g.normalAt(0,0),-f.normalAt(0,0))
        pose=obj.Placement
        pose.Base=f.CenterOfMass+r.multVec(pose.Base-g.CenterOfMass)
        pose.Rotation=r.multiply(pose.Rotation)
        obj.Placement=pose
    else:
        shift(obj,anchor(a,mode)-anchor(b,mode))
    return obj

class SelectionColor:
    """Unpickable selection marks, with no changes to the saved view properties."""
    def __init__(self):
        self.root=self.group=self.key=None

    def clear(self):
        if self.root is not None and self.root.findChild(self.group)>=0:
            self.root.removeChild(self.group)
        self.root=self.group=self.key=None

    def update(self,view,items,hover=None):
        preview=bool(hover and not items)
        if preview:
            from types import SimpleNamespace
            obj,name=hover
            try:
                if obj.Document==App.ActiveDocument and obj.Visibility:
                    items=[SimpleNamespace(Object=obj,SubElementNames=[name],SubObjects=[obj.Shape.getElement(name)])]
            except (RuntimeError,ReferenceError,Part.OCCError):
                return self.clear()
        root=view.getSceneGraph() if items and hasattr(view,"getSceneGraph") else None
        key=tuple((s.Object.Name,s.Object.Shape.hashCode(),tuple(s.SubElementNames),s.Object.Visibility) for s in items)
        key=(preview,key)
        if root==self.root and self.key==key:
            return
        self.clear()
        if root is None:
            return
        group=coin.SoSeparator()
        pick=coin.SoPickStyle()
        pick.style=coin.SoPickStyle.UNPICKABLE
        group.addChild(pick)
        light=coin.SoLightModel()
        light.model=coin.SoLightModel.BASE_COLOR
        group.addChild(light)
        depth=coin.SoDepthBuffer()
        depth.function=coin.SoDepthBuffer.LEQUAL
        depth.getField("write").setValue(False)
        group.addChild(depth)
        offset=coin.SoPolygonOffset()
        offset.factor=-1
        offset.units=-2
        group.addChild(offset)
        style=coin.SoDrawStyle()
        style.lineWidth=5 if preview else 4
        style.pointSize=10
        group.addChild(style)
        for s in items:
            if not s.Object.Visibility:
                continue
            whole=not s.SubElementNames
            if whole and (len(s.Object.Shape.Edges)>1800 or s.Object.ViewObject.Transparency>0):
                continue
            for sub in ([s.Object.Shape] if whole else s.SubObjects):
                if not whole and sub.ShapeType not in ("Face","Edge","Vertex"):
                    continue
                node=coin.SoSeparator()
                if whole or sub.ShapeType=="Face":
                    fill=coin.SoSeparator()
                    mode=coin.SoTransparencyType()
                    mode.value=coin.SoTransparencyType.BLEND
                    fill.addChild(mode)
                    mat=coin.SoMaterial()
                    if whole:
                        shading=coin.SoLightModel()
                        shading.model=coin.SoLightModel.PHONG
                        fill.addChild(shading)
                    mat.diffuseColor=(.44,.69,.92) if whole else (1,.67,.29)
                    mat.transparency=.53 if preview else .16 if whole else .22
                    fill.addChild(mat)
                    vertices,triangles=sub.tessellate(max(.03,sub.BoundBox.DiagonalLength/450))
                    points=coin.SoCoordinate3()
                    points.point.setValues(0,len(vertices),[tuple(v) for v in vertices])
                    fill.addChild(points)
                    faces=coin.SoIndexedFaceSet()
                    indices=[i for tri in triangles for i in (*tri,-1)]
                    faces.coordIndex.setValues(0,len(indices),indices)
                    fill.addChild(faces)
                    node.addChild(fill)
                color=coin.SoBaseColor()
                if whole:
                    outline=coin.SoDrawStyle()
                    outline.lineWidth=1.6
                    node.addChild(outline)
                color.rgb=(.97,.59,.24) if preview else (.08,.32,.62) if whole else (.05,.40,.78) if sub.ShapeType=='Edge' else (.94,.32,.04)
                node.addChild(color)
                if sub.ShapeType=="Edge" and not preview and sub.Length>1e-7:
                    marker=coin.SoCoordinate3()
                    marker.point.setValue(*tuple(sub.valueAt(sub.getParameterByLength(sub.Length/2))))
                    node.addChild(marker)
                    node.addChild(coin.SoPointSet())
                if sub.ShapeType=="Vertex":
                    coords=coin.SoCoordinate3()
                    coords.point.setValue(*tuple(sub.Point))
                    node.addChild(coords)
                    node.addChild(coin.SoPointSet())
                else:
                    coords=coin.SoCoordinate3()
                    lines=coin.SoLineSet()
                    points=[]
                    counts=[]
                    for edge in sub.Edges:
                        if edge.Length<1e-7:
                            continue
                        samples=edge.discretize(Deflection=max(.01,edge.Length/1000))
                        counts.append(len(samples))
                        points.extend(tuple(pt) for pt in samples)
                    if points:
                        coords.point.setValues(0,len(points),points)
                        lines.numVertices.setValues(0,len(counts),counts)
                        node.addChild(coords)
                        node.addChild(lines)
                group.addChild(node)
        root.addChild(group)
        self.root,self.group,self.key=root,group,key
