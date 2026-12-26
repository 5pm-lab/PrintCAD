"""Feature-aware handles on the 3D view. No custom objects are needed to reopen a model."""
import math
import FreeCAD as App
import FreeCADGui as Gui
import Part
from printcad_design import Q,C,G,Measure
import printcad_core as M
from printcad_core import valid

V=App.Vector
X,Y,Z=V(1,0,0),V(0,1,0),V(0,0,1)

def axis_basis(axis):
    # Use a stable right/up pair even if the cutting tool runs downwards.
    up=Z if abs(axis.z)<.999999 else Y
    right=up.cross(axis)
    right.normalize()
    if right.x<-.00001 or (abs(right.x)<.00001 and right.y<0):
        right=-right
    up=axis.cross(right)
    if up.z<-.00001 or (abs(up.z)<.00001 and up.y<0):
        up=-up
    return right,up

def unlocked(obj,key):
    return ("ReadOnly" not in obj.getEditorMode(key) and
            not any(k.split(".")[0]==key for k,_ in obj.ExpressionEngine))

def round_index(obj,sub):
    """Identify the individual fillet edge by its radius and original edge position."""
    if obj.TypeId!="Part::Fillet" or not unlocked(obj,"Edges"):
        return None
    faces=[sub] if sub.ShapeType=="Face" else obj.Shape.ancestorsOfType(sub,Part.Face)
    for face in faces:
        if not isinstance(face.Surface,Part.Cylinder):
            continue
        surf=face.Surface
        matches=[]
        for i,(index,r,end) in enumerate(obj.Edges):
            if abs(r-surf.Radius)>1e-5 or abs(end-r)>1e-5:
                continue
            edge=obj.Base.Shape.Edges[index-1]
            local=Part.Vertex(obj.Placement.inverse().multVec(face.CenterOfMass))
            dist=local.distToShape(edge)[0]
            if dist<max(r*2,1e-6):
                matches.append((dist,i,r))
        if matches:
            return min(matches)[1:]
    return None

def hole(obj,face):
    """Map the cylindrical surface back through translated/rotated booleans."""
    if face.ShapeType!="Face" or not isinstance(face.Surface,Part.Cylinder):
        return
    axis,center=face.Surface.Axis,face.Surface.Center
    frame=App.Placement()
    while obj.TypeId in ("Part::Cut","Part::Fuse","Part::Fillet","Part::Chamfer"):
        frame=frame.multiply(obj.Placement)
        if obj.TypeId=="Part::Cut":
            tool=obj.Tool
            compound=tool.TypeId=="Part::Compound"
            tools=tool.Links if compound else [tool]
            parent=frame.multiply(tool.Placement) if compound else frame
            for cutter in tools:
                if cutter.TypeId!="Part::Cylinder" or abs(cutter.Radius.Value-face.Surface.Radius)>1e-5:
                    continue
                pose=parent.multiply(cutter.Placement)
                direction=pose.Rotation.multVec(Z)
                t=(face.CenterOfMass-pose.Base).dot(direction)
                if (abs(direction.dot(axis))>.999999 and
                        (center-pose.Base).cross(axis).Length<1e-5 and -.001<=t<=cutter.Height.Value+.001):
                    if len(cutter.InList)>1 or (compound and len(tool.InList)>1):
                        return
                    return cutter,parent,obj,frame,pose,direction,tools
        obj=obj.Base

class Feature:
    """A snapshot of the selected feature taken before the first edit."""
    def __init__(self,obj,name):
        self.obj=obj
        self.name=name
        self.sub=obj.Shape.getElement(name)
        self.anchor=self.sub.CenterOfMass
        self.actions=[]
        self.kind=""
        self.initial=0.
        self.original=obj.Placement
        self.result=obj
        self.temp=None
        self.vector=X
        self.mode=None
        self.shape=obj.Shape
        self.notice=""
        f=self.sub
        if f.ShapeType=="Face" and isinstance(f.Surface,Part.Plane):
            self.kind="face"
            self.vector=f.normalAt(0,0)
            self.actions=[("face","押す・引く","面の外側へ押し出す、内側へ削る。Tabで移動量を入力")]
            if obj.TypeId in ("Part::Box","Part::Cylinder"):
                n=self.original.Rotation.inverted().multVec(self.vector)
                i=max(range(3),key=lambda k:abs(n[k]))
                key=("Length","Width","Height")[i]
                if unlocked(obj,key) and (n[i]>0 or unlocked(obj,"Placement")):
                    self.mode=key,n[i]<0,getattr(obj,key).Value
            return
        record=hole(obj,f)
        if record:
            self.kind="hole"
            self.cutter,self.parent,self.cut,self.frame,pose,self.normal,tools=record
            self.r=self.cutter.Radius.Value
            self.start=self.cutter.Placement
            self.axes=axis_basis(self.normal)
            self.anchor=pose.Base+self.normal*((f.CenterOfMass-pose.Base).dot(self.normal))
            self.neighbors=[]
            for tool in tools:
                if tool!=self.cutter and tool.TypeId=="Part::Cylinder":
                    self.neighbors.append((self.parent.multVec(tool.Placement.Base),tool.Radius.Value))
            if unlocked(self.cutter,"Placement"):
                self.actions.append(("center","穴の位置","ドラッグで穴を移動。Tabで現在位置からの横・縦の移動量を入力"))
            if unlocked(self.cutter,"Radius"):
                self.actions.append(("diameter",f"径 {self.r*2:g}","左右にドラッグして直径を変更。Tabで直径を入力"))
            return
        index=round_index(obj,f)
        if index is not None:
            self.kind="round"
            self.idx,self.initial=index
            self.edges=list(obj.Edges)
            self.actions=[("round",f"角丸 R{self.initial:g}","左右にドラッグして半径を変更。Tabで入力")]
        elif f.ShapeType=="Edge":
            self.kind="round"
            self.actions=[("round","角丸","右にドラッグして角を丸める。Tabで半径を入力")]

    def describe(self,action,amount):
        if action=="center":
            return f"穴　横 {amount[0]:+.2f}　縦 {amount[1]:+.2f} mm"
        label={"face":"押し出し" if amount>0 else "削り","diameter":"穴径","round":"角丸 R"}[action]
        return f"{label}  {abs(amount):.2f} mm"

    def apply(self,action,amount):
        obj=self.obj
        doc=obj.Document
        self.notice=""
        if action=="face" and self.mode:
            key,negative,length=self.mode
            if length+amount<.01:
                raise ValueError("削る量を小さくしてください。")
            setattr(obj,key,length+amount)
            if negative:
                pose=App.Placement(self.original)
                pose.Base=self.original.Base+self.vector*amount
                obj.Placement=pose
        elif action=="face":
            if abs(amount)<.001:
                raise ValueError("移動量を指定してください。")
            tool=self.sub.extrude(self.vector*amount)
            shape=(self.shape.fuse(tool) if amount>0 else self.shape.cut(tool)).removeSplitter()
            if shape.isNull() or not shape.Solids or not shape.isValid() or abs(shape.Volume-self.shape.Volume)<1e-7:
                raise ValueError("この面は指定した量だけ動かせません。")
            if self.temp is None:
                self.temp=doc.addObject("Part::Feature","FacePreview")
                self.temp.ViewObject.ShapeColor=obj.ViewObject.ShapeColor
                obj.Visibility=False
            self.temp.Shape=shape
            self.tool=tool
            self.result=self.temp
        elif action=="round":
            if amount<.01:
                raise ValueError("半径を0.01 mm以上にしてください。")
            if self.initial:
                edges=self.edges[:]
                edges[self.idx]=(edges[self.idx][0],amount,amount)
            else:
                if self.result==obj:
                    self.result=doc.addObject("Part::Fillet","Round")
                    self.result.Base=obj
                    obj.Visibility=False
                edges=[(int(self.name[4:]),amount,amount)]
            self.result.Edges=edges
        elif action in ("center","diameter"):
            radius=self.r if action=="center" else amount/2
            delta=(self.axes[0]*amount[0]+self.axes[1]*amount[1]) if action=="center" else V()
            if radius<.005:
                raise ValueError("直径を0.01 mm以上にしてください。")
            center=self.anchor+delta
            if not self.cut.Base.Shape.isInside(self.frame.inverse().multVec(center),.0001,True):
                raise ValueError("穴の中心を元の部品内に戻してください。")
            if self.neighbors:
                distance,r=min(((center-p).cross(self.normal).Length,r) for p,r in self.neighbors)
                if distance<=radius+r+.0001:
                    raise ValueError("隣の穴と重なります。")
                self.notice=f"  隣の中心まで {distance:.2f} mm"
            if action=="center":
                pos=App.Placement(self.start)
                pos.Base=self.start.Base+self.parent.Rotation.inverted().multVec(delta)
                self.cutter.Placement=pos
            else:
                self.cutter.Radius=radius
        doc.recompute()
        valid(self.result)
        if self.kind=="hole":
            valid(self.cut)

    def commit(self,amount):
        if self.temp is not None:
            doc=self.obj.Document
            self.temp.Shape=self.tool
            self.temp.Label="面の押し出し工具" if amount>0 else "面の切削工具"
            doc.recompute()
            self.result=M.combine(self.obj,self.temp,amount<0)
            self.result.Refine=True
            doc.recompute()
            valid(self.result)
        return self.result

def position_dialog(parent,old):
    dialog=Q.QDialog(parent)
    dialog.setWindowTitle("穴の移動量")
    form=Q.QFormLayout(dialog)
    fields=[]
    for name,v in zip(("横","縦"),old):
        field=Measure()
        field.setDecimals(3)
        field.setRange(-100000,100000)
        field.setSuffix(" mm")
        field.setValue(v)
        form.addRow(name,field)
        fields.append(field)
    box=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    form.addRow(box)
    fields[0].selectAll()
    ok=dialog.exec() if hasattr(dialog,"exec") else dialog.exec_()
    return tuple(f.value() for f in fields),ok

class Guides(Q.QWidget):
    """Noninteractive projected line between moving and nearest stationary centers."""
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(C.Qt.WA_NoSystemBackground)
        self.hide()

    def display(self,editor,moving,axis,project):
        area=editor.area
        box=moving.Shape.BoundBox
        pairs=[(other.Shape.BoundBox,other.Label) for other in editor.neighbors if other.Visibility]
        if not pairs:
            self.hide()
            return ""
        nearest,name=min(pairs,key=lambda pair:(abs((pair[0].Center-box.Center)[axis]),(pair[0].Center-box.Center).Length))
        diff=abs((nearest.Center-box.Center)[axis])
        gap=diff-(getattr(nearest,"XYZ"[axis]+"Length")+getattr(box,"XYZ"[axis]+"Length"))/2
        self.aligned=diff<.0005
        self.ends=[project(editor.view,area,b.Center) for b in (box,nearest)]
        self.setGeometry(C.QRect(area.mapTo(editor.main,C.QPoint()),area.size()))
        self.show()
        self.raise_()
        self.update()
        if self.aligned:
            return f"   {name} と中心一致"
        return f"   中心差 {diff:.2f} mm"+(f"   隙間 {gap:.2f} mm" if gap>0 else "")

    def paintEvent(self,event):
        painter=G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        color=G.QColor("#04766d" if self.aligned else "#7636b6")
        for ink,width in [(G.QColor("white"),3.5),(color,1.8)]:
            painter.setPen(G.QPen(ink,width,C.Qt.DashLine))
            painter.drawLine(*self.ends)
            painter.setPen(G.QPen(ink,width))
            for p in self.ends:
                painter.drawEllipse(p,5,5)
        painter.end()


class Direct:
    def __init__(self,editor,grip_class,project):
        self.editor=editor
        self.project=project
        self.buttons=[grip_class(editor,0,False) for i in range(2)]
        for button in self.buttons:
            button.setStyleSheet("QPushButton{font:bold 12px 'Yu Gothic UI';color:white;background:#7243a1;"
                "border:1px solid white;border-radius:10px;padding:3px 7px;} QPushButton:hover{background:#493063;}")
        self.hover=None
        self.cache=None
        self.feature=None
        self.dragging=False
        self.active=False
        self.linger=C.QTimer(editor.panel)
        self.linger.setSingleShot(True)
        self.linger.timeout.connect(self.hide_hover)
        self.hover_timer=C.QTimer(editor.panel)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self.show_hover)
        Gui.Selection.addObserver(self)

    def setPreselection(self,doc,name,sub,*args):
        e=self.editor
        if not e.area or e.obj or e.dragging or not e.handles.isChecked() or not sub.startswith(("Face","Edge")):
            return
        self.linger.stop()
        self.pending=(doc,name,sub)
        if not self.hover_timer.isActive():
            self.hover_timer.start(260)

    def removePreselection(self,*args):
        self.hover_timer.stop()
        if self.hover:
            self.linger.start(450)

    def show_hover(self):
        e=self.editor
        if not e.area or e.dragging or e.obj or Q.QApplication.activeModalWidget() or Gui.Selection.getSelection():
            return
        doc,name,sub=self.pending
        if not App.ActiveDocument or doc!=App.ActiveDocument.Name:
            return
        obj=App.ActiveDocument.getObject(name)
        if obj and obj.Visibility and hasattr(obj,"Shape") and obj.Shape.Solids:
            self.hover=obj,sub
            e.layout()

    def hide_hover(self):
        if any(b.underMouse() for b in self.buttons):
            self.linger.start(350)
        else:
            self.hover=None
            self.editor.layout()

    def hide(self):
        for b in self.buttons:
            b.hide()

    def close(self):
        self.hover_timer.stop()
        self.linger.stop()
        Gui.Selection.removeObserver(self)
        for b in self.buttons:
            b.hide()
            b.deleteLater()

    def layout(self,occupied,offset,screen):
        e=self.editor
        if self.dragging:
            return
        if e.obj is not None:
            self.hover=None
            self.linger.stop()
            self.hover_timer.stop()
        if e.dragging or Q.QApplication.activeModalWidget() or not e.handles.isChecked():
            self.hide()
            return
        names=e.signature[2] if e.signature else ()
        if e.obj is not None and len(names)==1 and names[0].startswith(("Face","Edge")):
            obj,name=e.obj,names[0]
        elif self.hover and e.obj is None:
            obj,name=self.hover
        else:
            self.cache=self.feature=None
            self.hide()
            return
        try:
            if not obj.Visibility or obj.Document!=App.ActiveDocument:
                self.hover=None
                self.hide()
                return
            key=(obj,name,obj.Shape.hashCode())
            if self.cache!=key:
                self.feature=Feature(obj,name)
                self.cache=key
            f=self.feature
            p=offset+self.project(e.view,e.area,f.anchor)
        except Exception:
            self.hover=self.cache=self.feature=None
            self.hide()
            return
        for i,b in enumerate(self.buttons):
            if i>=len(f.actions):
                b.hide()
                continue
            b.action,title,hint=f.actions[i]
            b.setText(title)
            b.setToolTip(hint)
            b.setFixedSize(b.fontMetrics().horizontalAdvance(title)+20,26)
            rect=C.QRect(C.QPoint(),b.size())
            rect.moveCenter(p)
            rect.moveLeft(max(screen.left(),min(rect.left(),screen.right()-rect.width())))
            rect.moveTop(max(screen.top(),min(rect.top(),screen.bottom()-rect.height())))
            orig=rect.top()
            for dy in (0,-30,30,-60,60,-90,90,-120,120):
                rect.moveTop(orig+dy)
                if screen.contains(rect) and not any(rect.intersects(other) for other in occupied):
                    break
            else:
                b.hide()
                continue
            occupied.append(rect)
            b.setGeometry(rect)
            b.show()
            b.raise_()

    def begin(self,button,pos):
        e=self.editor
        if not self.feature or e.dragging:
            return
        obj,name=self.feature.obj,self.feature.name
        if self.hover:
            self.hover=None
            Gui.Selection.addSelection(obj,name)
            e.panel.refresh()
        if not e.current() or e.obj!=obj or e.obj.Document.HasPendingTransaction or e.signature[2]!=(name,):
            return
        self.feature=Feature(obj,name)
        f=self.feature
        e.doc=obj.Document
        self.dragging=True
        self.active=self.valid=False
        self.amount=None
        e.dragging=button
        e.update_keys()
        button.origin=pos
        button.setFocus()
        p=self.project(e.view,e.area,f.anchor)
        def direction(axis):
            q=self.project(e.view,e.area,f.anchor+axis*10)-p
            return q.x()*.1,q.y()*.1
        world=e.view.getPoint(0,0)-e.view.getPoint(e.view.getSize()[0],0)
        self.scale=e.area.width()/max(1e-6,world.Length)
        self.direction=direction(f.vector)
        if f.kind=="hole":
            self.axes=[direction(x) for x in f.axes]
        if button.action!="face":
            self.direction=self.scale,0.
        elif math.hypot(*self.direction)<self.scale*.15:
            self.direction=0.,-self.scale
        self.direction=tuple(self.direction)

    def drag(self,pos,mods):
        e=self.editor
        button=e.dragging
        diff=pos-button.origin
        if not self.active and diff.manhattanLength()<3:
            return
        dx,dy=self.direction
        fine=bool(mods & C.Qt.ShiftModifier)
        k=.1 if fine else 1
        step=e.step() if e.snap.isChecked() and not fine else .001
        def snap(x):
            return round(x/step)*step
        x,y=diff.x()*k,diff.y()*k
        amount=(x*dx+y*dy)/(dx*dx+dy*dy)
        if button.action=="center":
            (ax,ay),(bx,by)=self.axes
            det=ax*by-ay*bx
            if abs(det)>self.scale*self.scale*.08:
                amount=(snap((by*x-bx*y)/det),snap((ax*y-ay*x)/det))
            else:
                amount=(snap(x/self.scale),snap(-y/self.scale))
        elif button.action=="face" and self.feature.mode and step>.001:
            length=self.feature.mode[2]
            amount=max(.01,snap(length+amount))-length
        elif button.action=="round":
            amount=max(.01,snap(self.feature.initial+amount))
        elif button.action=="diameter":
            amount=max(.01,snap(self.feature.r*2+amount))
        else:
            amount=snap(amount)
        self.preview(amount)

    def preview(self,amount):
        e=self.editor
        if not self.active:
            if e.doc!=App.ActiveDocument or e.doc.HasPendingTransaction:
                self.finish(False)
                return
            e.doc.openTransaction("直接編集")
            self.active=True
            e.panel.timer.stop()
            e.panel.selectionTimer.stop()
            e.panel.highlighting.clear()
            e.panel.measurements.update(None,None)
            for grip in e.grips+self.buttons:
                if grip!=e.dragging:
                    grip.hide()
        self.amount=amount
        self.valid=False
        try:
            self.feature.apply(e.dragging.action,amount)
            self.valid=True
            text=self.feature.describe(e.dragging.action,amount)+self.feature.notice+"   ·   "+e.snap_note(e.last_drag[1] if e.last_drag else C.Qt.NoModifier)
        except Exception as exc:
            text="変更できません　"+str(exc)[:53]
        e.live.setText(text)
        e.live.adjustSize()
        e.live.move(e.bar.x(),e.bar.geometry().bottom()+6)
        e.live.show()
        e.live.raise_()

    def finish(self,commit):
        if not self.dragging:
            return
        e=self.editor
        f=self.feature
        self.dragging=False
        e.dragging.origin=None
        e.dragging=None
        e.update_keys()
        e.live.hide()
        if not self.active:
            return
        self.active=False
        self.cache=None
        result=None
        try:
            if commit and self.valid and App.ActiveDocument==e.doc:
                result=f.commit(self.amount)
                e.doc.commitTransaction()
                e.message("確定しました。Ctrl+Z で戻せます。")
            else:
                if commit:
                    e.message(e.live.text())
                e.doc.abortTransaction()
        except Exception as exc:
            result=None
            if e.doc.HasPendingTransaction:
                e.doc.abortTransaction()
            e.message(str(exc))
        finally:
            if not getattr(e,"closed",False):
                e.panel.timer.start()
        if e.doc==App.ActiveDocument:
            if result is not None:
                Gui.Selection.clearSelection()
                if result==f.obj and f.kind!="round":
                    Gui.Selection.addSelection(result,f.name)
                else:
                    Gui.Selection.addSelection(result)
            elif not Gui.Selection.getSelection():
                Gui.Selection.addSelection(f.obj,f.name)
            e.panel.selectionTimer.start(0)

    def number(self,button):
        e=self.editor
        f=self.feature
        if not f:
            return
        action=button.action
        amount=self.amount if self.dragging else None
        self.finish(False)
        if not e.current() or e.obj!=f.obj:
            return
        if action=="center":
            value,ok=position_dialog(e.panel,amount or (0.,0.))
        else:
            title={"round":"角丸の半径","face":"面の移動量  （負の値で削る）","diameter":"穴の直径"}[action]
            if amount is None:
                amount=f.r*2 if action=="diameter" else f.initial or 1.
            value,ok=Q.QInputDialog.getDouble(e.panel,"直接編集",title+"  mm",amount,
                                            -100000 if action=="face" else .01,100000,3)
        if ok and e.obj==f.obj and e.current():
            self.feature=f
            self.begin(button,C.QPoint())
            if self.dragging:
                self.preview(value)
                self.finish(True)

