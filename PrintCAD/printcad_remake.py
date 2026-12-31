"""Reconstruct piecewise constant STL sections as editable Paint Sketch layers."""
from collections import defaultdict
from pathlib import Path
import math
import FreeCAD as App
import FreeCADGui as Gui
import Mesh
import Part
import numpy as np
from printcad_design import Q
import printcad_paint_model as M

V=App.Vector
UNSUPPORTED="この形状は自動で再作成できません。単一部品を選び、段差の面をXY・YZ・XZのいずれかに合わせてください。曲面や斜面がある場合は加工前のSTLをお試しください。"


def cylinders(faces,points,normals,lengths,axis,flat):
    """Accept sloping facets only on a verified coaxial ring of vertices."""
    unit=normals/lengths[:,None]
    tilted=set(np.flatnonzero(~flat & (abs(unit[:,axis])>1e-6)))
    if not tilted:
        return {}
    if np.max(abs(unit[list(tilted),axis]))>.02:
        return None
    edges={}
    adjacent=defaultdict(list)
    for i in np.flatnonzero(~flat):
        a,b,c=faces[i]
        for u,v in ((a,b),(b,c),(c,a)):
            key=min(u,v),max(u,v)
            j=edges.get(key)
            if j is not None and unit[i].dot(unit[j])>.97:
                adjacent[i].append(j)
                adjacent[j].append(i)
            edges[key]=i
    labels={}
    xy=points[:,[(axis+1)%3,(axis+2)%3]]
    while tilted:
        stack=[next(iter(tilted))]
        group=set(stack)
        while stack:
            for j in adjacent[stack.pop()]:
                if j not in group:
                    stack.append(j)
                    group.add(j)
        tilted.difference_update(group)
        patch=faces[list(group)]
        samples=xy[np.unique(patch)]
        if len(np.unique(samples,axis=0))<12:
            return None
        origin=samples.mean(axis=0)
        uv=samples-origin
        x,y,r=np.linalg.lstsq(np.c_[2*uv,np.ones(len(uv))],(uv*uv).sum(axis=1),rcond=None)[0]
        center=origin+[x,y]
        radius=math.sqrt(max(0,r+x*x+y*y))
        # Test all original vertices, including both ends of the cylinder.
        # A cone, even a shallow one, must not be straightened.
        error=abs(np.linalg.norm(samples-center,axis=1)-radius)
        if radius<=0 or error.max()>1e-5:
            return None
        corners=xy[patch]
        mid=(corners+np.roll(corners,1,axis=1))/2
        if abs(np.linalg.norm(mid-center,axis=2)-radius).max()>.05:
            return None
        profile=(complex(*center),radius)
        labels.update(dict.fromkeys(group,profile))
    return labels


def outlines(faces,points,z,level,labels):
    # Join intersections by shared mesh edge, not by rounded XY coordinates.
    below=z<level
    flags=below[faces]
    links=defaultdict(list)
    coords={}
    curves={}
    for index in np.flatnonzero(flags.any(axis=1) & ~flags.all(axis=1)):
        i,j,k=faces[index]
        ends=[]
        for a,b in ((i,j),(j,k),(k,i)):
            if below[a]==below[b]:
                continue
            edge=(min(a,b),max(a,b))
            if edge not in coords:
                t=(level-z[a])/(z[b]-z[a])
                coords[edge]=complex(*(points[a]+t*(points[b]-points[a])))
            ends.append(edge)
        a,b=ends
        if index in labels:
            curves[a,b]=curves[b,a]=labels[index]
        links[a].append(b)
        links[b].append(a)
    if not links or len(links)>3000 or any(len(row)!=2 for row in links.values()):
        raise ValueError(UNSUPPORTED)
    loops=[]
    while links:
        start=cur=next(iter(links))
        prev=None
        chain=[]
        tags=[]
        while True:
            chain.append(coords[cur])
            a,b=links.pop(cur)
            prev,cur=cur,b if a==prev else a
            tags.append(curves.get((prev,cur)))
            if cur==start:
                break
        loops.append((chain,tags))
    if len(loops)>41:
        raise ValueError("断面が細かすぎます。1段あたりの輪郭は穴を含めて41個までです。")
    return loops


def curved_figure(loop,tags):
    # Split only at transitions. Use the same projected joins for line and arc.
    starts=[i for i,t in enumerate(tags) if t!=tags[i-1]]
    if not starts:
        center,r=tags[0]
        return M.circle(center,center+r),True
    pts=loop[:]
    for i in starts:
        center,r=tags[i] or tags[i-1]
        v=pts[i]-center
        if abs(abs(v)-r)>1e-5:
            raise ValueError(UNSUPPORTED)
        pts[i]=center+r*v/abs(v)
    edges=[]
    for i,j in zip(starts,starts[1:]+starts[:1]):
        span=(j-i)%len(pts)
        if tags[i]:
            center,r=tags[i]
            v=pts[(i+span//2)%len(pts)]-center
            if span<2 or abs(v)<1e-9:
                raise ValueError(UNSUPPORTED)
            edges.append(Part.Arc(M.vec(pts[i]),M.vec(center+r*v/abs(v)),M.vec(pts[j])).toShape())
        else:
            edges.extend(Part.makePolygon([M.vec(pts[k%len(pts)]) for k in range(i,i+span+1)]).Edges)
    return Part.Face(Part.Wire(edges)).removeSplitter(),True


def figure(loop):
    # Drop points splitting straight edges without rounding corners.
    clean=[]
    for i,p in enumerate(loop):
        u,v=p-loop[i-1],loop[(i+1)%len(loop)]-p
        if abs(u+v)>0 and (u.conjugate()*v).real>0 and abs((u.conjugate()*v).imag)<1e-5*abs(u+v):
            continue
        clean.append(p)
    if len(clean)<3:
        raise ValueError(UNSUPPORTED)
    if len(clean)>=24:
        # Only restore a full circle if each chord deviates by <= 0.05 mm.
        a=np.array([(p.real,p.imag) for p in clean])
        x,y,r=np.linalg.lstsq(np.c_[2*a,np.ones(len(a))],(a*a).sum(axis=1),rcond=None)[0]
        center=complex(x,y)
        radius=math.sqrt(max(0,r+x*x+y*y))
        if radius>0 and all(abs(abs(p-center)-radius)<.001 and
                abs(abs((p+q)/2-center)-radius)<=.05 for p,q in zip(clean,clean[1:]+clean[:1])):
            return M.circle(center,center+radius),True
    if len(clean)>600:
        raise ValueError("輪郭が細かすぎます。簡略化したSTLを使用してください。")
    return M.polygon(clean),False


def section(loops):
    parts=[]
    for loop,tags in loops:
        face,circle=curved_figure(loop,tags) if any(tags) else figure(loop)
        raw=abs(sum((a.conjugate()*b).imag for a,b in zip(loop,loop[1:]+loop[:1])))/2
        if not face.isValid() or abs(raw-face.Area)>max(.0001,raw*.015):
            raise ValueError(UNSUPPORTED)
        parts.append((face,circle,raw))
    parts.sort(key=lambda item:item[2],reverse=True)
    shape=None
    items=[]
    area=0
    for part,_,raw in parts:
        overlap=shape.common(part).Area if shape and shape.BoundBox.intersect(part.BoundBox) else 0
        cut=overlap>1e-7
        if cut and abs(overlap-part.Area)>1e-6:
            raise ValueError(UNSUPPORTED)
        shape=M.combine(shape,part,cut)
        items.append((part,cut))
        area+=-raw if cut else raw
    if not shape or len(shape.Wires)!=len(loops) or abs(shape.Area-area)>max(.0001,area*.015):
        raise ValueError(UNSUPPORTED)
    return shape,tuple(items),area,sum(int(c) for _,c,_ in parts)


def reconstruct(mesh):
    if not 4<=mesh.CountFacets<=50000:
        raise ValueError("自動変換は三角形が5万枚以下の単純な部品に対応しています。")
    if not mesh.isSolid():
        raise ValueError("STLに開いた場所があります。閉じた立体を選んでください。")
    vertices,indices=mesh.Topology
    points=np.array([tuple(p) for p in vertices])
    faces=np.asarray(indices)
    if not np.isfinite(points).all():
        raise ValueError(UNSUPPORTED)
    low,high=points.min(axis=0),points.max(axis=0)
    if np.min(high-low)<.01 or np.max(high-low)>10000:
        raise ValueError("STLの単位と寸法を確認してください。mm単位の部品を選んでください。")
    tri=points[faces]
    normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    lengths=np.linalg.norm(normals,axis=1)
    if np.min(lengths)<1e-12:
        raise ValueError(UNSUPPORTED)
    candidates=[]
    for axis in (2,0,1):
        z=tri[:,:,axis]
        flat=np.ptp(z,axis=1)<1e-5
        if not flat.any():
            continue
        levels=[]
        for value in np.unique(z[flat,0]):
            if not levels or value-levels[-1]>1e-5:
                levels.append(float(value))
        if len(levels)>=2 and levels[0]-low[axis]<1e-5 and high[axis]-levels[-1]<1e-5:
            labels=cylinders(faces,points,normals,lengths,axis,flat)
            if labels is not None:
                candidates.append((axis,levels,labels))
    if not candidates:
        raise ValueError(UNSUPPORTED)
    axis,levels,labels=min(candidates,key=lambda item:len(item[1]))
    if len(levels)>17 or min(np.diff(levels))<.01:
        raise ValueError("段差は16層まで、各層の厚みは0.01 mm以上にしてください。")
    origin=(low+high)/2
    origin[axis]=low[axis]
    axes=[(axis+1)%3,(axis+2)%3]
    xy=(points-origin)[:,axes]
    labels={i:(c-complex(*origin[axes]),r) for i,(c,r) in labels.items()}
    z=points[:,axis]
    layers=[]
    volume=circles=0
    for start,end in zip(levels,levels[1:]):
        # Slice inside the largest vertex-free gap to avoid coincident edges.
        gaps=np.unique(np.r_[start,z[(z>start)&(z<end)],end])
        j=np.argmax(np.diff(gaps))
        loops=outlines(faces,xy,z,(gaps[j]+gaps[j+1])/2,labels)
        shape,items,area,count=section(loops)
        volume+=area*(end-start)
        circles+=count
        layers.append(M.Layer(f"STL 第{len(layers)+1}段",end-start,start-levels[0],shape=shape,figures=items))
    expected=abs(mesh.Volume)
    if abs(volume-expected)>max(.0001,expected*.0001):
        raise ValueError("復元した形とSTLの寸法に差があるため変換を中止しました。")
    project=M.Project([])
    project.frame=App.Placement(V(*origin),App.Rotation(V(1,1,1),(0,120,240)[(axis+1)%3]))
    project.layers=layers
    result=M.build(None,project.layers)
    if not result.isValid() or len(result.Solids)!=1:
        raise ValueError(UNSUPPORTED)
    result.check(True)
    return project,"XYZ"[axis],circles


def run(panel,doc):
    from printcad_paint import dialog
    picks=Gui.Selection.getSelection()
    meshes=[o for o in picks if o.isDerivedFrom("Mesh::Feature")]
    if meshes and len(picks)!=1:
        raise ValueError("変換したいメッシュを1個だけ選んでください。")
    source=meshes[0] if meshes else None
    if source:
        if source.getParentGeoFeatureGroup():
            raise ValueError("グループ内のメッシュはSTLファイルから直接読み込んでください。")
        mesh=source.Mesh
        name=source.Label
    else:
        path=Q.QFileDialog.getOpenFileName(panel,"編集するSTLを選択（mm）","","STL (*.stl *.STL)")[0]
        if not path:
            raise InterruptedError()
        if Path(path).stat().st_size>32000000:
            raise ValueError("ファイルが大きすぎます。単純な部品のSTLを選んでください。")
        mesh=Mesh.Mesh(path)
        name=Path(path).stem
    try:
        project,axis,circles=reconstruct(mesh)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(UNSUPPORTED) from exc
    info=f"{axis}方向に {len(project.layers)} 層  ·  円・円弧に近似した輪郭 {circles} 個"
    obj=dialog(panel,doc,[],remake=(project,info))
    obj.Label=name+" · 再作成"
    if not source:
        source=doc.addObject("Mesh::Feature","OriginalSTL")
        source.Label=name+" · 元のSTL"
        source.Mesh=mesh
    source.Visibility=False
    return obj
