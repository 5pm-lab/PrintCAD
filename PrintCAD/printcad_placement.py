"""Shared face placement gestures; local units are mm, positive Y points up."""
import Part
from printcad_design import C,Q,G
import math

HELP="Shift 縦横固定 ／ Ctrl＋ドラッグ 複製 ／ Alt 吸着解除 ／ 矢印 1 mm（Shift 0.1）／ Backspace 複製取消 ／ ダブルクリック 数値入力"


def centers(face,origin):
    points=[]
    for wire in face.Wires:
        if wire.isSame(face.OuterWire):
            continue
        edges=wire.Edges
        if edges and all(isinstance(e.Curve,Part.Circle) for e in edges):
            v=edges[0].Curve.Center
            if all((e.Curve.Center-v).Length<1e-5 for e in edges):
                points.append((v.x-origin.x,v.y-origin.y))
    return points


def constrain(x,y,origin,axis,shift,scale):
    if not shift:
        return x,y,None
    dx,dy=abs(x-origin[0]),abs(y-origin[1])
    if not axis and max(dx,dy)*scale>=3:
        axis="X" if dx>=dy else "Y"
    return (x if axis=="X" else origin[0],y if axis=="Y" else origin[1],axis)


def align(value,lo,hi,left,right,axis,scale,holes,lines):
    targets=[((lo+hi)/2,(lo+hi)/2,"中央"),(lo,lo,"端"),(hi,hi,"端")]
    if right-left<=hi-lo:
        targets.extend([(lo-left,lo,"外側合わせ"),(hi-right,hi,"外側合わせ")])
    targets.extend((pt,pt,"穴と整列") for pt in holes)
    target,line,name=min(targets,key=lambda t:abs(t[0]-value))
    if abs(target-value)*scale<=7:
        lines.append((axis,line,name))
        return target
    return value


def distances(x,y,bounds):
    a,b,c,d=bounds
    return f"基準点から外接枠まで（mm）　左 {x-a:.2f}　右 {b-x:.2f}　上 {d-y:.2f}　下 {y-c:.2f}"


class AngleKeys(C.QObject):
    def __init__(self,view,angle,snap):
        super().__init__(view)
        self.angle,self.snap=angle,snap
        view.installEventFilter(self)
        view.angleKeys=self
        view.setToolTip(HELP+" ／ ホイール 回転")

    def eventFilter(self,view,event):
        if event.type()!=C.QEvent.Wheel or not self.angle.isVisible():
            return False
        delta=event.angleDelta().y()
        if not delta:
            return False
        old=self.angle.value()
        if self.snap.isChecked() and not event.modifiers() & C.Qt.AltModifier:
            new=(math.floor(old/15)+1 if delta>0 else math.ceil(old/15)-1)*15
        else:
            new=old+(1 if delta>0 else -1)
        self.angle.setValue(new-360 if new>360 else new+360 if new< -360 else new)
        return True


class Keys(C.QObject):
    """Keep normal editing keys in text/spin boxes. Click the plan for arrow keys."""
    def __init__(self,view,fields,copies,refresh,enabled=lambda:True):
        super().__init__(view)
        self.view=view
        self.fields=fields
        self.copies=copies
        self.refresh=refresh
        self.enabled=enabled
        view.setFocusPolicy(C.Qt.StrongFocus)
        view.setToolTip(HELP)
        view.installEventFilter(self)
        view.keys=self

    def eventFilter(self,view,e):
        if e.type()==C.QEvent.MouseButtonPress:
            view.setFocus()
        if e.type() not in (C.QEvent.KeyPress,C.QEvent.MouseButtonDblClick) or not self.enabled():
            return False
        if e.type()==C.QEvent.MouseButtonDblClick:
            self.fields[0].setFocus()
            self.fields[0].selectAll()
            return True
        code=e.key()
        if code==C.Qt.Key_Backspace and self.copies:
            self.copies.pop()
            self.refresh()
            return True
        moves={C.Qt.Key_Left:(0,-1),C.Qt.Key_Right:(0,1),C.Qt.Key_Up:(1,1),C.Qt.Key_Down:(1,-1)}
        if code in moves:
            i,d=moves[code]
            field=self.fields[i]
            field.setValue(field.value()+d*(.1 if e.modifiers() & C.Qt.ShiftModifier else 1))
            return True
        return False


def start_copy(view,event,origin):
    view.copy_origin=origin if event.modifiers() & C.Qt.ControlModifier else None
    view.press=event.pos()


def copy_on_move(view,event,copies):
    origin=getattr(view,"copy_origin",None)
    if origin is not None and (event.pos()-view.press).manhattanLength()>=4:
        view.copy_origin=None
        if len(copies)<63 and origin not in copies:
            copies.append(origin)
            return True
    return False
