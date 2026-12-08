"""Repack verified intake assets without transcoding; one self-contained review part
per group of clips, below the Drive connector's 100 MiB transfer ceiling.
No production library or approval is changed.
"""
import json,hashlib,shutil,sys
from pathlib import Path
from copy import deepcopy

src,out,batch=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
out.mkdir(parents=True,exist_ok=True)
limit=90*1024**2
library=json.loads((src/"library.json").read_text())
registry=json.loads((src/"sources.json").read_text())
assets=library["assets"]
parts=[]
oversize=[]
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
for aid,a in sorted(assets.items(),key=lambda v:-(src/v[1]["file"]).stat().st_size):
    media=(src/a["file"]).resolve()
    preview=(src/"previews"/(aid+".jpg")).resolve()
    if not media.is_relative_to(src.resolve()) or not preview.is_relative_to(src.resolve()):
        raise ValueError("unsafe path")
    assert a["approved"] is False and digest(media)==a["sha256"]
    n=media.stat().st_size+preview.stat().st_size
    if n>limit-1024*1024:
        oversize.append({"id":aid,"bytes":n,"sha256":a["sha256"]})
        continue
    dest=next((p for p in parts if p["bytes"]+n<limit-1024*1024),None)
    if dest is None:
        dest={"bytes":0,"assets":[]}
        parts.append(dest)
    dest["bytes"]+=n;dest["assets"].append(aid)
assert len(parts)<=12
for i,p in enumerate(parts,1):
    root=out/f"part-{i:02}"
    root.mkdir()
    manifest=deepcopy(library)
    manifest["assets"]={aid:assets[aid] for aid in p["assets"]}
    manifest["collections"]={}
    for aid,a in manifest["assets"].items():
        for path in (a["file"],"previews/"+aid+".jpg"):
            dst=root/path
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src/path,dst)
    (root/"library.json").write_text(json.dumps(manifest,indent=2))
    (root/"sources.json").write_text(json.dumps(registry,indent=2))
    (root/"transport.json").write_text(json.dumps({"batch":batch,"part":i,"total_parts":len(parts),"review_only":True,"assets":p["assets"],"oversize_assets_preserved_in_original":oversize},indent=2))
    assert sum(f.stat().st_size for f in root.rglob("*") if f.is_file())<limit
result={"batch":batch,"parts":parts,"oversize":oversize,"asset_count":len(assets),"repacked_count":sum(len(p["assets"]) for p in parts)}
(out/"partition-report.json").write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
