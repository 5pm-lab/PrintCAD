"""Private per-profile Paint Sketch recovery. No document writes."""
import json, os, uuid
from pathlib import Path
from datetime import datetime
import FreeCAD as App
from printcad_design import Q,C
import printcad_paint_model as M

prefs=App.ParamGet("User parameter:BaseApp/Preferences/PrintCAD")
def folder():
    return Path(App.getUserAppDataDir())/"PrintCAD-Drafts"

def drafts():
    return sorted(folder().glob("sketch-*.json"),key=lambda p:p.stat().st_mtime_ns,reverse=True)

def point(z):
    return None if z is None else [z.real,z.imag]

def encode(ed):
    cv=ed.canvas
    frame=ed.project.frame
    return dict(version=1,project=ed.project.data(),frame=[list(frame.Base),list(frame.Rotation.Q)],
                layer=ed.index,tool=ed.tool,step=ed.step(),width=ed.widthbox.value(),
                vertices=list(map(point,cv.vertices)),bends=list(map(point,cv.bends)),
                end=point(cv.arc_end),arc=ed.arc_next.isChecked(),erase=ed.erase.isChecked(),
                mirror=ed.aids.mirror.currentIndex(),segments=[[point(a),point(b)] for a,b in cv.segments])

def decode(data):
    if data["version"]!=1:
        raise ValueError("この下書きは新しい版で開いてください。")
    project=M.Project([])
    project.read_data(data["project"])
    pos,rot=data["frame"]
    project.frame=App.Placement(App.Vector(*pos),App.Rotation(*rot))
    return project

def restore(ed,data):
    cv=ed.canvas
    ed.index=data["layer"]
    ed.refresh()
    ed.select(data["tool"])
    ed.grid.setCurrentIndex(max(0,ed.grid.findText(f'{data["step"]:g} mm')))
    ed.widthbox.setValue(data["width"])
    ed.erase.setChecked(data["erase"])
    ed.aids.mirror.setCurrentIndex(data["mirror"])
    cv.segments=[(complex(*a),complex(*b)) for a,b in data["segments"]]
    cv.guide()
    cv.vertices=[complex(*p) for p in data["vertices"]]
    cv.bends=[complex(*p) if p else None for p in data["bends"]]
    cv.arc_end=complex(*data["end"]) if data["end"] else None
    ed.arc_next.setChecked(data["arc"])
    ed.render()
    if cv.vertices:
        cv.cursor=cv.vertices[-1]
        cv.path_status()
    cv.fit()

def choose(panel):
    files=drafts()
    if not files:
        raise ValueError("復元できる下書きはありません。ペイントスケッチ下部で自動保存を設定できます。")
    labels=[datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y/%m/%d  %H:%M:%S")+f"   {i+1} 件目" for i,f in enumerate(files)]
    path=files[panel.choose("下書きを別の立体として復元",labels)]
    return json.loads(path.read_text("utf8"))

class AutoSave:
    def __init__(self,ed,footer):
        self.ed=ed
        self.path=folder()/("sketch-"+uuid.uuid4().hex+".json")
        self.previous=None
        self.timer=C.QTimer(ed)
        self.timer.timeout.connect(self.save)
        self.field=Q.QComboBox()
        self.field.setAccessibleName("下書きの自動保存")
        for sec,label in [(15,"15秒"),(30,"30秒"),(60,"1分"),(180,"3分"),(0,"オフ")]:
            self.field.addItem("自動保存　"+label,sec)
        self.field.setCurrentIndex(max(0,self.field.findData(prefs.GetInt("DraftInterval",30))))
        self.field.currentIndexChanged.connect(self.configure)
        self.field.setToolTip("PC内の下書きに保存。キャンセル時も保存します。「便利」→「下書きを復元」で開けます。")
        footer.addWidget(self.field)
        self.configure()
    def configure(self,*args):
        interval=self.field.currentData()
        prefs.SetInt("DraftInterval",interval)
        self.timer.stop()
        if interval:
            self.timer.start(interval*1000)
    def save(self):
        ed=self.ed
        cv=ed.canvas
        if not self.field.currentData() or not (ed.history or cv.vertices or cv.segments or ed.future):
            return
        key=(tuple(id(l) for l in ed.project.layers),ed.index,tuple(cv.vertices),tuple(cv.bends),
             cv.arc_end,tuple(cv.segments),ed.arc_next.isChecked(),ed.widthbox.value(),ed.step(),
             ed.erase.isChecked(),ed.aids.mirror.currentIndex(),ed.tool)
        if key==self.previous:
            return
        try:
            data=encode(ed)
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix(".tmp")
            with tmp.open("w",encoding="utf8") as out:
                json.dump(data,out,ensure_ascii=False,allow_nan=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp,self.path)
            self.previous=key
            for old in drafts()[8:]:
                if not old.is_symlink() and len(old.stem)==39 and all(c in "0123456789abcdef" for c in old.stem[7:]):
                    old.unlink(missing_ok=True)
            self.field.setToolTip("下書きを保存しました　"+datetime.now().strftime("%H:%M:%S")+"　「便利」→「下書きを復元」")
        except Exception as exc:
            ed.message("下書きを保存できません。保存先の空き容量と書き込み権限を確認してください。")
            App.Console.PrintWarning("PrintCAD 下書き保存失敗 "+str(exc)+"\n")

