"""Build an allowlisted, repeatable local release candidate with integrity checks."""
import hashlib,io,os,re,zipfile
from pathlib import Path
from xml.etree import ElementTree
base=Path(__file__).resolve().parent
version="1.0.0-rc.29"
name=f"PrintCAD-v{version}-MIT"
items={k:(base/k).read_bytes() for k in ("Install-PrintCAD.FCMacro","README.md","はじめに.html","配布条件.txt","LICENSE","CHANGELOG.md")}
# Bundle only models that already carry the project license.
items["Case-Trainer.FCStd"]=(base/"Case-Trainer-MIT.FCStd").read_bytes()
items["PaintSketch-Tray.FCStd"]=(base/"examples/04-Tray.FCStd").read_bytes()
for key in ("STORAGE.md","PrintCAD/THIRD_PARTY_NOTICES.md","PrintCAD/SAFETY.md"):
    items[key]=(base/key).read_bytes()
for asset in ("PrintCAD/package.xml","PrintCAD/LICENSE","PrintCAD/PrintCAD.svg","docs/paint.png","docs/paint-z.png","docs/paint-arc.png","docs/paint-cells.png","docs/workbench.png",
              "docs/machining.png","docs/library.png","docs/fit.png","docs/paint-aids.png","docs/jig.png"):
    items[asset]=(base/asset).read_bytes()
examples=("01-CableClip","02-Nameplate","03-HexSpacer","04-Tray",
          "05-MagnetCase","06-DrillGuide","07-SlideLid","08-Adapter")
for stem in examples:
    path=base/"examples"/(stem+".FCStd")
    items["examples/"+path.name]=path.read_bytes()
for key in ("docs/PrintCAD-QuickControls-JA.md","examples/README.md","docs/Quickstart-EN.md","docs/PrintCAD-first-sketch.mp4","docs/paint-selection.png"):
    items[key]=(base/key).read_bytes()
assert b'"PrintCAD.svg"'  in items["Install-PrintCAD.FCMacro"]
for target in re.findall(r'(?:src|href)="([^"]+)"',items["はじめに.html"].decode()):
    assert target.startswith("https://") or target in items or (target.startswith("#") and f'id="{target[1:]}"' in items["はじめに.html"].decode()),target
for py in sorted((base/"PrintCAD").glob("*.py")):
    assert f'"{py.name}"' in items["Install-PrintCAD.FCMacro"].decode()
    items["PrintCAD/"+py.name]=py.read_bytes()
assert len(items)==79
for removed in ("chat","bridge","mcp","plan"):
    assert "PrintCAD/printcad_"+removed+".py" not in items
meta=ElementTree.fromstring(items["PrintCAD/package.xml"])
assert meta.findtext("{*}version")==version
assert meta.findtext("{*}name")=="PrintCAD"
assert meta.find("{*}license").get("file")=="LICENSE"
assert meta.findtext("{*}license")=="MIT"
assert items["PrintCAD/LICENSE"]==items["LICENSE"]
assert meta.findtext(".//{*}classname")=="PrintCADWorkbench"
for key in ("PrintCAD/printcad_design.py","README.md","Install-PrintCAD.FCMacro","はじめに.html"):
    assert version in items[key].decode(),key
for key,raw in items.items():
    if key.endswith((".py",".FCMacro")):
        compile(raw,key,"exec")
    if key.endswith(".FCStd"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            assert z.testzip() is None
            xml=ElementTree.fromstring(z.read("Document.xml"))
            types=[o.get("type") for o in xml.findall("./Objects/Object")]
            if key=="PaintSketch-Tray.FCStd" or key.startswith("examples/"):
                assert types==["Part::Feature"] and b'PaintData' in z.read("Document.xml")
            else:
                assert all(t in ("App::VarSet","Part::Box","Part::Cut","Part::Fuse") for t in types)
            assert xml.find("./Properties/Property[@name='License']/String").get("value")=="MIT License"
            raw=b"\n".join(z.read(n) for n in z.namelist())
    assert not re.search(rb"(?i)users[\\/]|[a-z]:[\\/]users|@gmail\.com|sk-[a-zA-Z0-9_-]{24,}",raw),key
    if len(os.environ.get("USERNAME",""))>=4:
        assert os.environ["USERNAME"].encode().lower() not in raw.lower(),key
def digest(data):return hashlib.sha256(data).hexdigest()
items["SHA256SUMS.txt"]="".join(f"{digest(v)}  {k}\n" for k,v in sorted(items.items())).encode()
out=base/(name+".zip")
with zipfile.ZipFile(out,"w") as z:
    for key,data in sorted(items.items()):
        meta=zipfile.ZipInfo(key,(2026,12,31,0,0,0))
        meta.create_system=0
        z.writestr(meta,data,compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None and all(z.read(k)==v for k,v in items.items())
checksum=digest(out.read_bytes())
(base/(name+".sha256")).write_text(f"{checksum}  {out.name}\n",encoding="ascii")
print(out.name,len(items),"files",checksum)
