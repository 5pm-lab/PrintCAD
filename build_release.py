"""Build an allowlisted, repeatable local release candidate with integrity checks."""
import hashlib,io,os,re,zipfile
from pathlib import Path
from xml.etree import ElementTree
base=Path(__file__).resolve().parent
version="0.9.2"
name=f"PrintCAD-v{version}-MIT"
items={k:(base/k).read_bytes() for k in ("Install-PrintCAD.FCMacro","README.md","はじめに.html","配布条件.txt","LICENSE","CHANGELOG.md")}
items["Case-Trainer.FCStd"]=(base/"Case-Trainer-092.FCStd").read_bytes()
for py in sorted((base/"PrintCAD").glob("*.py")):
    assert f'"{py.name}"' in items["Install-PrintCAD.FCMacro"].decode()
    items["PrintCAD/"+py.name]=py.read_bytes()
assert len(items)==21
for key in ("PrintCAD/printcad_design.py","PrintCAD/printcad_chat.py","PrintCAD/printcad_mcp.py","README.md","Install-PrintCAD.FCMacro","はじめに.html"):
    assert version in items[key].decode(),key
for key,raw in items.items():
    if key.endswith((".py",".FCMacro")):
        compile(raw,key,"exec")
    if key.endswith(".FCStd"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            assert z.testzip() is None
            xml=ElementTree.fromstring(z.read("Document.xml"))
            assert all(o.get("type") in ("App::VarSet","Part::Box","Part::Cut","Part::Fuse") for o in xml.findall("./Objects/Object"))
            raw=b"\n".join(z.read(n) for n in z.namelist())
    assert not re.search(rb"(?i)users[\\/]|[a-z]:[\\/]users|@gmail\.com|sk-[a-zA-Z0-9_-]{24,}",raw),key
    if len(os.environ.get("USERNAME",""))>=4:
        assert os.environ["USERNAME"].encode().lower() not in raw.lower(),key
def digest(data):return hashlib.sha256(data).hexdigest()
items["SHA256SUMS.txt"]="".join(f"{digest(v)}  {k}\n" for k,v in sorted(items.items())).encode()
out=base/(name+".zip")
with zipfile.ZipFile(out,"w") as z:
    for key,data in sorted(items.items()):
        meta=zipfile.ZipInfo(key,(2026,12,25,0,0,0))
        meta.create_system=0
        z.writestr(meta,data,compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None and all(z.read(k)==v for k,v in items.items())
checksum=digest(out.read_bytes())
(base/(name+".sha256")).write_text(f"{checksum}  {out.name}\n",encoding="ascii")
print(out.name,len(items),"files",checksum)
