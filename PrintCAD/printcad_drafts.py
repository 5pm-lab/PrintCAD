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
                guides={str(i):[[point(a),point(b)] for a,b in ed.segment_sets.get(l.workspace,[])]
                        for i,l in enumerate(ed.project.layers) if l.workspace is not ed.active_plane},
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
    ed.select("補助線" if data["tool"]=="軸コピー" else data["tool"])
    ed.grid.setCurrentIndex(max(0,ed.grid.findText(f'{data["step"]:g} mm')))
    ed.widthbox.setValue(data["width"])
    ed.erase.setChecked(data["erase"])
    ed.aids.mirror.setCurrentIndex(data["mirror"])
    for index,lines in data.get("guides",{}).items():
        ed.segment_sets[ed.project.layers[int(index)].workspace]=[(complex(*a),complex(*b)) for a,b in lines]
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

def interrupted():
    result=[]
    for path in drafts():
        marker=path.with_suffix(".pending")
        if not marker.exists():
            continue
        lock=C.QLockFile(str(path.with_suffix(".lock")))
        lock.setStaleLockTime(0)
        if lock.tryLock(0):
            result.append(path)
            lock.unlock()
    return result

def choose(panel):
    files=drafts()
    if not files:
        raise ValueError("復元できる下書きはありません。ペイントスケッチ下部で自動保存を設定できます。")
    pending=interrupted()
    labels=[("中断　" if f in pending else "")+datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y/%m/%d  %H:%M:%S")+f"   {i+1} 件目" for i,f in enumerate(files)]
    path=files[panel.choose("下書きを別の立体として復元",labels)]
    data=json.loads(path.read_text("utf8"))
    if path in pending:
        data["_recovery"]=str(path)
    return data

class AutoSave:
    def __init__(self,ed,footer):
        self.ed=ed
        self.path=folder()/("sketch-"+uuid.uuid4().hex+".json")
        self.previous=None
        self.lock=None
        self.indicator=Q.QPushButton("下書き保存")
        self.indicator.setAutoDefault(False)
        self.indicator.setToolTip("今すぐPC内に下書きを保存。FreeCAD文書の保存は別途必要です。")
        self.indicator.clicked.connect(lambda:self.save(True))
        footer.addWidget(self.indicator)
        self.watch=C.QTimer(ed)
        self.watch.timeout.connect(self.check)
        self.watch.start(650)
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
    def check(self):
        key=self.signature()
        if key!=self.previous and key is not None:
            self.indicator.setText("未保存 · 下書き保存")
            if self.field.currentData() and self.previous is None and not getattr(self,"failed",False):
                self.save()
        elif key==self.previous and key is not None:
            self.indicator.setText("下書き保存済み")

    def close(self):
        self.timer.stop()
        self.watch.stop()
        self.save()
        if self.lock:
            if self.signature()==self.previous:
                self.path.with_suffix(".pending").unlink(missing_ok=True)
            self.lock.unlock()
            self.lock=None

    def signature(self):
        ed=self.ed
        cv=ed.canvas
        if not (ed.history or cv.vertices or cv.segments or ed.future or cv.arc_end is not None):
            return
        return (tuple(id(l) for l in ed.project.layers),ed.index,tuple(cv.vertices),tuple(cv.bends),
             cv.arc_end,tuple(cv.segments),ed.arc_next.isChecked(),ed.widthbox.value(),ed.step(),
             ed.erase.isChecked(),ed.aids.mirror.currentIndex(),ed.tool)
    def save(self,manual=False):
        ed=self.ed
        key=self.signature()
        if key is None or not (manual or self.field.currentData()) or key==self.previous:
            return
        try:
            data=encode(ed)
            self.path.parent.mkdir(parents=True,exist_ok=True)
            if not self.lock:
                lock=C.QLockFile(str(self.path.with_suffix(".lock")))
                lock.setStaleLockTime(0)
                if not lock.tryLock(0):
                    raise OSError("draft locked")
                self.lock=lock
            tmp=self.path.with_suffix(".tmp")
            with tmp.open("w",encoding="utf8") as out:
                json.dump(data,out,ensure_ascii=False,allow_nan=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp,self.path)
            self.path.with_suffix(".pending").touch()
            self.failed=False
            self.previous=key
            self.indicator.setText("下書き保存済み")
            for old in drafts()[8:]:
                if not old.with_suffix(".pending").exists() and not old.is_symlink() and len(old.stem)==39 and all(c in "0123456789abcdef" for c in old.stem[7:]):
                    old.unlink(missing_ok=True)
            self.field.setToolTip("下書きを保存しました　"+datetime.now().strftime("%H:%M:%S")+"　「便利」→「下書きを復元」")
        except Exception as exc:
            self.failed=True
            self.indicator.setText("保存失敗 · 再試行")
            ed.message("下書きを保存できません。保存先の空き容量と書き込み権限を確認してください。")
            App.Console.PrintWarning("PrintCAD 下書き保存失敗 "+str(exc)+"\n")



class OperationDraft:
    """One recoverable parameter set per tool. Restoring only updates the preview."""
    def __init__(self,dlg,buttons,key,fields,mode=None):
        self.path=folder()/("operation-"+key+".json")
        self.fields=fields
        self.mode=mode
        self.previous=self.values()
        self.timer=C.QTimer(dlg)
        self.timer.timeout.connect(self.save)
        self.enabled=bool(prefs.GetInt("DraftInterval",30))
        self.btn=buttons.addButton("復元",Q.QDialogButtonBox.ActionRole)
        self.btn.setAutoDefault(False)
        self.btn.setToolTip("前回の加工設定を読み込みます。現在の面で位置を確認してから確定してください。")
        self.btn.clicked.connect(self.restore)
        self.saved=None
        try:
            if self.path.is_file():
                self.saved=json.loads(self.path.read_text("utf8"))
        except (OSError,ValueError):
            pass
        self.btn.setVisible(bool(self.saved))
        if self.enabled:
            self.timer.start(1500)
        dlg.finished.connect(self.finish)

    def values(self):
        return dict(mode=self.mode.currentText() if self.mode else "",
                    fields=[f.value() for f in self.fields()])

    def save(self):
        state=self.values()
        if state==self.previous:
            return
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            out=C.QSaveFile(str(self.path))
            blob=json.dumps(state,ensure_ascii=False,allow_nan=False).encode()
            if not out.open(C.QIODevice.WriteOnly) or out.write(blob)!=len(blob) or not out.commit():
                raise OSError(out.errorString())
            self.previous=state
        except (OSError,ValueError) as exc:
            self.timer.stop()
            App.Console.PrintWarning("PrintCAD 加工下書き "+str(exc)+"\n")

    def restore(self):
        if self.mode:
            if self.mode.findText(self.saved["mode"])<0:
                return
            self.mode.setCurrentText(self.saved["mode"])
        fields=self.fields()
        if len(fields)==len(self.saved["fields"]):
            for field,v in zip(fields,self.saved["fields"]):
                field.setValue(v)

    def finish(self,result):
        self.timer.stop()
        if self.enabled:
            self.save()
