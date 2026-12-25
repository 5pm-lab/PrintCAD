"""An allowlist for model proposals. No model text is executable."""
import json
import math
import FreeCAD as App
import Part
import printcad_core as M
import printcad_tools as T

V = App.Vector
KINDS = {"四角柱":"Part::Box","円柱":"Part::Cylinder","球":"Part::Sphere"}
FIELDS = {
    "四角柱":"幅 奥行 高さ", "円柱":"直径 高さ", "球":"直径",
    "長方形スケッチ押出":"幅 奥行 高さ", "円スケッチ押出":"直径 高さ",
    "ケースと蓋":"外幅 外奥行 本体高さ 肉厚 片側すき間",
    "幅変更":"新しい幅", "奥行変更":"新しい奥行", "高さ変更":"新しい高さ",
    "直径変更":"新しい直径", "肉厚変更":"新しい肉厚", "すき間変更":"新しいすき間",
    "移動":"ΔX ΔY ΔZ", "回転":"X度 Y度 Z度", "複製":"ΔX ΔY ΔZ",
    "等間隔複製":"総数 ΔX ΔY ΔZ", "円形複製":"総数 半径",
    "貫通穴":"直径 中心からX 中心からY", "四隅穴":"直径 端からX 端からY",
    "磁石穴":"直径 深さ 中心からX 中心からY", "空洞化":"肉厚",
    "四隅角丸":"半径", "選択辺角丸":"半径", "選択辺面取り":"幅",
    "合体":"", "くり抜き":"", "中央揃え":"", "底面配置":""
}
NEW = set(KINDS)|{"ケースと蓋","長方形スケッチ押出","円スケッチ押出"}
PAIR = {"合体","くり抜き","中央揃え"}
DIM = {"幅変更":"Length","奥行変更":"Width","高さ変更":"Height","直径変更":"Radius"}
CASE = {"幅変更":"OuterX","奥行変更":"OuterY","高さ変更":"BodyHeight","肉厚変更":"Wall","すき間変更":"Clearance"}
PROMPT = """FreeCAD PrintCADの操作計画を立てる。操作はまだ実行しない。
printcad_guide MCP以外のツール禁止。最終出力は説明やコード囲みのないJSONのみ。
形式 {"steps":[["四角柱",60,40,5],["四隅穴",3.4,6,6]]}。数値単位mm、回転は度。最大12手。
質問や非対応の指示、必要な寸法が不明なら {"ask":"日本語で短く確認または説明"} のみ。要求を黙って省かない。
失敗の修正では {"reason":"原因と変更した寸法を日本語で説明","steps":[...]} 形式で返す。
作成は先頭のみ。その後は直前の立体（ケースと蓋ならケース本体）に適用。
作成なしなら現在の選択が対象。2個の操作と選択辺の操作は先頭限定。
穴は世界Z方向。四隅角丸は外側の垂直4辺。M3通し穴の例は3.4、ケースの既定肉厚2、片側すき間0.25。
前の操作を繰り返さず、今回の依頼だけを計画する。対応する操作名と引数順は以下のみ。
"""+"\n".join(k+" "+v for k,v in FIELDS.items())


def parse(text):
    if len(text)>6000:
        raise ValueError("計画が長すぎます。")
    data = json.loads(text)
    if type(data)!=dict:
        raise ValueError("計画の形式が違います。")
    if set(data)=={"ask"} and isinstance(data["ask"],str):
        return [],data["ask"]
    steps = data.get("steps")
    if set(data)-{"steps","reason"} or type(data.get("reason",""))!=str or type(steps)!=list or not 1<=len(steps)<=12:
        raise ValueError("計画は1〜12手で指定してください。")
    lines = ["修正案："+data["reason"][:400]] if data.get("reason") else []
    for i,row in enumerate(steps):
        if type(row)!=list or not row or type(row[0])!=str or row[0] not in FIELDS:
            raise ValueError("未対応の操作です。")
        op,*args = row
        keys = FIELDS[op].split()
        if len(args)!=len(keys) or (i and (op in NEW|PAIR or op.startswith("選択辺"))):
            raise ValueError(op+" の順序か引数を確認してください。")
        for key,v in zip(keys,args):
            if type(v) not in (float,int) or not -1000<=v<=1000 or not math.isfinite(v):
                raise ValueError("範囲外の値です。")
            if key=="総数" and (type(v)!=int or not 2<=v<=20):
                raise ValueError("総数は2〜20の整数です。")
            if not key.startswith(("Δ","中心から")) and not key.endswith("度") and v<(0 if "すき間" in key else .01):
                raise ValueError(key+" が小さすぎます。")
        if op.endswith("複製") and i!=len(steps)-1:
            raise ValueError("複製は最後に行ってください。")
        if op in ("複製","等間隔複製") and not any(args[-3:]):
            raise ValueError("複製の間隔を指定してください。")
        lines.append(f"{i+1}. {op}　"+"  ".join(f"{key} {v:g}" for key,v in zip(keys,args)))
    return steps,"\n".join(lines)


def snapshot(sel):
    return [(s.Object,s.Object.Shape.hashCode(),tuple(s.SubElementNames),s.Object.Visibility)
            for s in sel]


def sketch_pad(doc,values):
    import Sketcher
    sketch = doc.addObject("Sketcher::SketchObject","Profile")
    constrain = Sketcher.Constraint
    if len(values)==2:
        diameter,height = values
        sketch.addGeometry(Part.Circle(V(),V(0,0,1),diameter/2),False)
        sketch.addConstraint(constrain("Coincident",0,3,-1,1))
        sketch.addConstraint(constrain("Diameter",0,diameter))
        origin = V(90,90,0)
    else:
        x,y,height = values
        pts = [V(),V(x,0,0),V(x,y,0),V(0,y,0)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(pts[i],pts[(i+1)%4]),False)
        for i in range(4):
            sketch.addConstraint(constrain("Coincident",i,2,(i+1)%4,1))
            sketch.addConstraint(constrain("Vertical" if i%2 else "Horizontal",i))
        sketch.addConstraint(constrain("Coincident",0,1,-1,1))
        sketch.addConstraint(constrain("DistanceX",0,x))
        sketch.addConstraint(constrain("DistanceY",1,y))
        origin = V(90-x/2,90-y/2,0)
    sketch.Placement = App.Placement(origin,App.Rotation())
    doc.recompute()
    extrusion = doc.addObject("Part::Extrusion","SketchPad")
    extrusion.Base = sketch
    extrusion.DirMode = "Normal"
    extrusion.LengthFwd = height
    extrusion.Solid = True
    sketch.Visibility = False
    return extrusion


def round_edges(obj,keys,r,chamfer=False):
    if not keys or not all(k.startswith("Edge") for k in keys):
        raise ValueError("加工する辺を選択してください。")
    new = obj.Document.addObject("Part::Chamfer" if chamfer else "Part::Fillet","Finish")
    new.Base = obj
    new.Edges = [(int(k[4:]),r,r) for k in keys]
    obj.Visibility = False
    return new


def corners(obj):
    b = obj.Shape.BoundBox
    result = []
    for i,edge in enumerate(obj.Shape.Edges):
        e = edge.BoundBox
        if (e.XLength<1e-4 and e.YLength<1e-4 and e.ZLength>0.001
            and min(abs(e.XMin-b.XMin),abs(e.XMax-b.XMax))<1e-4
            and min(abs(e.YMin-b.YMin),abs(e.YMax-b.YMax))<1e-4):
            result.append("Edge"+str(i+1))
    if len(result)!=4:
        raise ValueError("外側の垂直な四隅を特定できません。辺を選んでください。")
    return result


def change(obj,op,val):
    variables = [o for o in obj.OutListRecursive if o.TypeId=="App::VarSet" and hasattr(o,"OuterX")]
    if len(variables)==1 and op in CASE:
        p = variables[0]
        setattr(p,CASE[op],val)
        if min(p.OuterX.Value,p.OuterY.Value)<=4*p.Wall.Value+2*p.Clearance.Value or p.BodyHeight.Value<=2*p.Wall.Value:
            raise ValueError("肉厚・すき間に対してケースが小さすぎます。")
    elif op in DIM and DIM[op] in M.dims.get(obj.TypeId,()) and not obj.ExpressionEngine:
        setattr(obj,DIM[op],val/2 if op=="直径変更" else val)
    else:
        raise ValueError("基本形状か、ケースまたは蓋を選択してください。")


def drill(obj,diam,x,y):
    box = obj.Shape.BoundBox
    face = next((f for f in obj.Shape.Faces if isinstance(f.Surface,Part.Plane)
                 and abs(f.normalAt(0,0).z)>.999999),None)
    if face is None or abs(x)+diam/2>=box.XLength/2 or abs(y)+diam/2>=box.YLength/2:
        raise ValueError("水平面と穴の位置を確認してください。")
    return M.hole(obj,face,diam,x,y)


def valid(obj):
    if not obj.isValid() or obj.Shape.isNull() or not obj.Shape.Solids or not obj.Shape.isValid():
        raise ValueError("加工に失敗しました。寸法・重なりを確認してください。")


def execute(doc,sel,steps):
    first = steps[0][0]
    if first not in NEW and len(sel)!=(2 if first in PAIR else 1):
        raise ValueError("対象の立体を"+("2つ" if first in PAIR else "1つ")+"選択してください。")
    a = sel[0].Object if first not in NEW else None
    others = []
    for op,*v in steps:
        if op in KINDS:
            a = M.make(doc,KINDS[op],v)
            a.Label = op
        elif op=="ケースと蓋":
            a,lid = T.case_pair(doc,*v)
            others.append(lid)
        elif op.endswith("スケッチ押出"):
            a = sketch_pad(doc,v)
        elif op in DIM or op in CASE:
            change(a,op,v[0])
        elif op=="移動":
            M.shift(a,V(*v))
        elif op=="底面配置":
            M.shift(a,V(0,0,-a.Shape.BoundBox.ZMin))
        elif op=="回転":
            for axis,angle in zip((V(1,0,0),V(0,1,0),V(0,0,1)),v):
                M.rotate(a,axis,angle)
        elif op=="複製":
            others.append(doc.copyObject(a,True))
            M.shift(others[-1],V(*v))
        elif op in ("等間隔複製","円形複製"):
            others.extend(T.pattern(a,op=="円形複製",*v))
        elif op=="空洞化" and a.TypeId=="Part::Box":
            a = T.hollow(a,*v)
        elif op=="四隅角丸":
            a = round_edges(a,corners(a),v[0])
        elif op.startswith("選択辺"):
            a = round_edges(a,sel[0].SubElementNames,v[0],op=="選択辺面取り")
        elif op=="貫通穴":
            a = drill(a,*v)
        elif op=="四隅穴":
            b = a.Shape.BoundBox
            x,y = b.XLength/2-v[1],b.YLength/2-v[2]
            if min(x,y)<=v[0]/2:
                raise ValueError("穴の間隔が足りません。")
            for dx,dy in ((x,y),(-x,y),(-x,-y),(x,-y)):
                a = drill(a,v[0],dx,dy)
                doc.recompute()
                valid(a)
        elif op=="磁石穴":
            top = max((f for f in a.Shape.Faces if isinstance(f.Surface,Part.Plane)
                       and f.normalAt(0,0).z>.999999),key=lambda f:f.CenterOfMass.z,default=None)
            if top is None:
                raise ValueError("水平な上面が必要です。")
            a = T.pocket(a,top,*v)
        elif op=="中央揃え":
            b = sel[1].Object
            delta = M.center(a)-M.center(b)
            M.shift(b,V(delta.x,delta.y,0))
            others.append(b)
        elif op in ("合体","くり抜き"):
            a = M.combine(a,sel[1].Object,op=="くり抜き")
        else:
            raise ValueError(op+" はこの形状に適用できません。")
        doc.recompute()
        for obj in [a]+others:
            valid(obj)
    return [a]+others
