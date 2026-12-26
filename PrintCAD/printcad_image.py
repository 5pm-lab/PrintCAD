"""Trace foreground pixel boundaries including internal cutouts into native Sketcher geometry."""
import math
from collections import defaultdict
import FreeCAD as App
from printcad_core import bed_center
import Part
from printcad_core import V
from printcad_core import valid


def simplify(path,tol):
    # Iterative Douglas-Peucker on a closed loop, split at the farthest vertex.
    def sq(a,b):
        return (a[0]-b[0])**2+(a[1]-b[1])**2
    end=len(path)-1
    pivot=max(range(end),key=lambda i:sq(path[i],path[0]))
    keep={0,pivot,end}
    todo=[(0,pivot),(pivot,end)]
    while todo:
        i,j=todo.pop()
        x,y=path[i]
        dx,dy=path[j][0]-x,path[j][1]-y
        dist=dx*dx+dy*dy
        best=tol*tol
        selected=None
        for k in range(i+1,j):
            u,v=path[k][0]-x,path[k][1]-y
            t=min(1,max(0,(dx*u+dy*v)/dist)) if dist else 0
            error=(u-t*dx)**2+(v-t*dy)**2
            if error>best:
                best,selected=error,k
        if selected is not None:
            keep.add(selected)
            todo.extend([(i,selected),(selected,j)])
    return [path[k] for k in sorted(keep)[:-1]]


def load(path,resolution):
    from PIL import Image,ImageOps
    with Image.open(path) as source:
        if source.width*source.height>40000000:
            raise ValueError("画像を4000万画素以下に縮小してください。")
        image=ImageOps.exif_transpose(source).convert("RGBA")
    image.thumbnail((resolution,resolution))
    bg=Image.new("RGBA",image.size,"white")
    bg.alpha_composite(image)
    return bg.convert("L")


def trace(path,width,threshold=128,invert=False,tol=1,minimum=10):
    import numpy as np
    mask=np.asarray(load(path,512))<threshold
    if invert:
        mask=~mask
    if not mask.any() or mask.all():
        raise ValueError("輪郭がありません。しきい値と白黒の反転を確認してください。")
    edges=defaultdict(list)
    rows,cols=mask.shape
    padded=np.pad(mask,1)
    for dy,dx,a,b in [(0,-1,(0,0),(0,1)),(1,0,(0,1),(1,1)),(0,1,(1,1),(1,0)),(-1,0,(1,0),(0,0))]:
        yy,xx=np.nonzero(mask & ~padded[1+dy:1+dy+rows,1+dx:1+dx+cols])
        for x,y in zip(xx.tolist(),yy.tolist()):
            edges[(x+a[0],-y-a[1])].append((x+b[0],-y-b[1]))
    if len(edges)>35000:
        raise ValueError("輪郭が多すぎます。背景を単色にしてください。")
    loops=[]
    while edges:
        p=next(iter(edges))
        loop=[p]
        while True:
            choices=edges[p]
            if len(choices)>1:
                prev=loop[-2] if len(loop)>1 else p
                choices.sort(key=lambda q:(p[0]-prev[0])*(q[1]-p[1])-(p[1]-prev[1])*(q[0]-p[0]))
            q=choices.pop()
            if not choices:
                del edges[p]
            loop.append(q)
            p=q
            if p==loop[0]:
                break
        area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(loop,loop[1:])))/2
        if area>=minimum:
            simple=simplify(loop,tol)
            if len(simple)>=3:
                loops.append(simple)
    points=[p for loop in loops for p in loop]
    if not points or len(points)>600:
        raise ValueError("輪郭が空か600辺を超えます。簡略化・最小面積を調整してください。")
    xx,yy=zip(*points)
    scale=width/(max(xx)-min(xx))
    return [[V((x-min(xx))*scale,(y-min(yy))*scale,0) for x,y in loop] for loop in loops]


def extrude(doc,loops,height):
    import Sketcher
    sketch=doc.addObject("Sketcher::SketchObject","ImageOutline")
    sketch.Label="画像の輪郭"
    lines=[Part.LineSegment(p,q) for loop in loops for p,q in zip(loop,loop[1:]+loop[:1])]
    sketch.addGeometry(lines,False)
    offset=0
    constraints=[]
    for loop in loops:
        for i in range(len(loop)):
            constraints.append(Sketcher.Constraint("Coincident",offset+i,2,offset+(i+1)%len(loop),1))
        offset+=len(loop)
    sketch.addConstraint(constraints)
    doc.recompute()
    b=sketch.Shape.BoundBox
    sketch.Placement=App.Placement(bed_center()-V(b.Center.x,b.Center.y,0),App.Rotation())
    obj=doc.addObject("Part::Extrusion","OutlinePad")
    obj.Label="輪郭の押し出し"
    obj.Base=sketch
    obj.DirMode="Normal"
    obj.LengthFwd=height
    obj.Solid=True
    sketch.Visibility=False
    doc.recompute()
    valid(obj)
    return obj


def relief(doc,path,width,base,depth,invert=False):
    origin=bed_center()
    # A closed, triangulated grayscale height field. Use one vertex per sample.
    im=load(path,64)
    nx,ny=im.size
    if min(nx,ny)<2:
        raise ValueError("画像は縦横2画素以上が必要です。")
    scale=width/(nx-1)
    def point(x,y):
        shade=im.getpixel((x,ny-1-y))/255
        h=base+depth*(shade if invert else 1-shade)
        return origin+V(-width/2+x*scale,(y-(ny-1)/2)*scale,h)
    grid=[[point(x,y) for x in range(nx)] for y in range(ny)]
    faces=[]
    def face(*v):
        faces.append(Part.Face(Part.makePolygon(list(v)+[v[0]])))
    for y in range(ny-1):
        for x in range(nx-1):
            a,b,c,d=grid[y][x],grid[y][x+1],grid[y+1][x+1],grid[y+1][x]
            face(a,b,c)
            face(a,c,d)
    ring=grid[0][:-1]+[r[-1] for r in grid[:-1]]+grid[-1][:0:-1]+[r[0] for r in grid[:0:-1]]
    bottom=[V(p.x,p.y,0) for p in ring]
    face(*bottom[::-1])
    for i,p in enumerate(ring):
        face(ring[i-1],bottom[i-1],bottom[i],p)
    shape=Part.makeSolid(Part.makeShell(faces))
    if shape.Volume<0:
        shape.reverse()
    obj=doc.addObject("Part::Feature","PhotoRelief")
    obj.Label="写真の浮き彫り"
    obj.Shape=shape
    doc.recompute()
    valid(obj)
    return obj


def dialog(parent,doc,photo):
    try:
        from PySide6 import QtWidgets as Q,QtGui,QtCore as C
    except ImportError:
        from PySide2 import QtWidgets as Q,QtGui,QtCore as C
    path=Q.QFileDialog.getOpenFileName(parent,"画像を選択","","Images (*.png *.jpg *.jpeg *.bmp *.webp)")[0]
    if not path:
        raise InterruptedError()
    dlg=Q.QDialog(parent)
    dlg.setWindowTitle("写真の浮き彫り" if photo else "輪郭 → スケッチ → 押し出し")
    layout=Q.QFormLayout(dlg)
    preview=Q.QLabel()
    preview.setAlignment(C.Qt.AlignCenter)
    preview.setMinimumSize(320,180)
    layout.addRow(preview)
    invert=Q.QCheckBox("白と黒を反転")
    layout.addRow(invert)
    def field(label,value,low,high):
        box=Q.QDoubleSpinBox()
        box.setRange(low,high)
        box.setValue(value)
        layout.addRow(label,box)
        return box
    width=field("完成幅 mm",70,1,500)
    height=field("凹凸の差 mm" if photo else "厚さ mm",2,.1,100)
    if photo:
        base=field("土台 mm",1,.1,100)
        layout.addRow(Q.QLabel("黒いほど高くなります。長辺は最大64画素。"))
    else:
        threshold=field("黒と判定する明るさ未満",128,1,255)
        tol=field("簡略化 px",1,0,10)
        minimum=field("最小面積 px²",10,1,10000)
        layout.addRow(Q.QLabel("黒い部分を立体化。透明部分は白として扱います。"))
    im=load(path,64 if photo else 512)
    def redraw(*args):
        source=im.point(lambda v:v if photo else (0 if v<threshold.value() else 255))
        if invert.isChecked():
            source=source.point(lambda v:255-v)
        buf=source.tobytes()
        pix=QtGui.QImage(buf,source.width,source.height,source.width,QtGui.QImage.Format_Grayscale8)
        preview.setPixmap(QtGui.QPixmap.fromImage(pix).scaled(340,240,C.Qt.KeepAspectRatio))
    if not photo:
        threshold.valueChanged.connect(redraw)
    invert.toggled.connect(redraw)
    redraw()
    buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    layout.addRow(buttons)
    if not dlg.exec_():
        raise InterruptedError()
    if photo:
        return relief(doc,path,width.value(),base.value(),height.value(),invert.isChecked())
    loops=trace(path,width.value(),threshold.value(),invert.isChecked(),tol.value(),minimum.value())
    return extrude(doc,loops,height.value())
