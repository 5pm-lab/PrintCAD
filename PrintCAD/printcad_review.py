"""Local model inspection."""
import FreeCAD as App
try:
    from PySide6 import QtWidgets as Q
except ImportError:
    from PySide2 import QtWidgets as Q

NAMES = {"Box":"直方体","Cylinder":"円柱","Sphere":"球","Cut":"切り抜き","Fuse":"合体",
         "Common":"共通部分","Fillet":"角丸","Chamfer":"面取り","Extrusion":"押し出し",
         "SketchObject":"スケッチ","VarSet":"寸法設定","Feature":"立体","MultiFuse":"一括合体",
         "Pocket":"ポケット","Pad":"パッド","Body":"ボディ","Cone":"円錐"}
def name(o):
    key=o.TypeId.split("::")[-1]
    return NAMES.get(key,key)

def analyze(o):
    b=o.Shape.BoundBox
    tree=[o]+list(o.OutListRecursive)
    case=next((p for p in tree if p.TypeId=="App::VarSet" and hasattr(p,"OuterX")),None)
    holes=[p.Tool for p in tree if p.TypeId=="Part::Cut" and p.Tool.TypeId=="Part::Cylinder"]
    info=[f"{name(o)}　外寸 XYZ {b.XLength:g} × {b.YLength:g} × {b.ZLength:g} mm",
          f"体積 {o.Shape.Volume/1000:.2f} cm³　立体 {len(o.Shape.Solids)}　面 {len(o.Shape.Faces)}"]
    if case:
        info.append(f"ケース系　設計肉厚 {case.Wall.Value:g} mm　片側すき間 {case.Clearance.Value:g} mm")
    if holes:
        info.append(f"円柱での切削 {len(holes)} 回　工具径 mm "+", ".join(f"{h.Radius.Value*2:g}" for h in holes[:16]))
    info.append("構成（結果から元形状へ） "+" / ".join(name(p) for p in tree[:30]))
    return "\n".join(info)

def history(doc):
    return [str(s).replace("Add object","部品を追加")
            for s in doc.UndoNames]

def restore(doc,count):
    if not 1<=count<=doc.UndoCount or doc.HasPendingTransaction:
        raise ValueError("作業中の編集を終了してください。")
    for _ in range(count):
        doc.undo()
    doc.recompute()

def timeline(owner,doc):
    items=history(doc)
    if not items:
        Q.QMessageBox.information(owner,"履歴","この文書に戻せる操作はありません。")
        return
    options=[f"{i} 手戻す ｜ {s} の直前" for i,s in enumerate(items,1)]
    n=owner.choose("操作履歴（新しい順）",options)+1
    if Q.QMessageBox.question(owner,"履歴から戻す",f"{n} 手を取り消します。続けますか？",
            Q.QMessageBox.Yes|Q.QMessageBox.No,Q.QMessageBox.No)==Q.QMessageBox.Yes:
        restore(doc,n)
