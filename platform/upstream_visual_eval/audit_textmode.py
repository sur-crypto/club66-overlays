"""Download-only audit for approved textmode.js candidate. No package execution."""
import base64, hashlib, io, json, pathlib, tarfile, urllib.request
NAME,VERSION="textmode.js","0.19.0"
CORE_SHA="5afd49aaaff42307b2d90b8257e39e95b625410ebcd55ceb3f0d49920f2cbeba"
ROOT="https://registry.npmjs.org"
LIMIT=32*1024*1024

def fetch(url,limit=LIMIT):
    if not url.startswith(ROOT+"/"): raise ValueError("unexpected registry origin")
    with urllib.request.urlopen(url,timeout=30) as r:
        if not r.geturl().startswith(ROOT+"/"): raise ValueError("unexpected redirect")
        body=r.read(limit+1)
    if len(body)>limit: raise ValueError("download exceeds limit")
    return body

def audit(name,version):
    NAME,VERSION=name,version
    meta=json.loads(fetch(f"{ROOT}/{NAME}/{VERSION}",2*1024*1024))
    if (meta["name"],meta["version"])!=(NAME,VERSION): raise ValueError("identity mismatch")
    url=f"{ROOT}/{NAME}/-/{NAME}-{VERSION}.tgz"
    if meta["dist"]["tarball"]!=url: raise ValueError("unexpected tarball URL")
    archive=fetch(url)
    integrity="sha512-"+base64.b64encode(hashlib.sha512(archive).digest()).decode()
    if integrity!=meta["dist"]["integrity"]: raise ValueError("integrity mismatch")
    out=pathlib.Path("upstream-audit-evidence");out.mkdir(exist_ok=True)
    report={"name":NAME,"version":VERSION,"integrity":integrity,
            "sha256":hashlib.sha256(archive).hexdigest(),"url":url,
            "license":meta.get("license"),"dependencies":meta.get("dependencies",{}),
            "status":"registry integrity matched; independent license/bundle review and hardware pending",
            "files":[],"notices":[],"flags":[]}
    if NAME=="textmode.js" and report["sha256"]!=CORE_SHA: raise ValueError("core archive changed from approved candidate")
    total=0
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:gz") as tf:
        for m in tf:
            p=pathlib.PurePosixPath(m.name)
            if p.is_absolute() or ".." in p.parts or not p.parts or p.parts[0]!="package":
                raise ValueError("unsafe archive path")
            if m.isdir(): continue
            if not m.isfile(): raise ValueError("nonregular archive member")
            total+=m.size
            if total>128*1024*1024: raise ValueError("expanded archive limit")
            data=tf.extractfile(m).read()
            report["files"].append({"path":m.name,"size":m.size,"sha256":hashlib.sha256(data).hexdigest()})
            if m.name=="package/package.json":
                pkg=json.loads(data)
                if (pkg.get("name"),pkg.get("version"))!=(NAME,VERSION): raise ValueError("manifest identity mismatch")
                report["manifest"]={k:pkg.get(k) for k in ("name","version","license","dependencies","optionalDependencies","peerDependencies","bundledDependencies","scripts","exports")}
            if any(x in p.name.lower() for x in ("license","notice","copyright")):
                report["notices"].append({"path":m.name,"text":data[:65536].decode("utf-8",errors="replace")})
            if p.suffix in (".js",".mjs",".cjs"):
                hits=[s.decode() for s in (b"fetch(",b"WebSocket",b"XMLHttpRequest",b"eval(",b"new Function",b"import(",b"navigator.mediaDevices") if s in data]
                if hits: report["flags"].append({"path":m.name,"indicators":hits})
    if "manifest" not in report: raise ValueError("missing package manifest")
    (out/f"{NAME}-{VERSION}-report.json").write_text(json.dumps(report,indent=2)+"\n")
    (out/f"{NAME}-{VERSION}.tgz").write_bytes(archive)
    print("AUDIT_ONLY",json.dumps({k:report[k] for k in ("name","version","integrity","sha256","license","dependencies","status")}))
    return report

def main():
    audit("textmode.js","0.19.0")
    r=audit("textmode.filters.js","1.3.1")
    p=r["manifest"]
    if p.get("peerDependencies")!={"textmode.js":">=0.18.0 <1.0.0"}: raise ValueError("peer range differs from inspected upstream source; review required")
    if p.get("dependencies") or p.get("optionalDependencies") or p.get("bundledDependencies"): raise ValueError("unexpected dependency; audit required")
    if p.get("license")!="MIT" or not r["notices"]: raise ValueError("license evidence missing")
    print("FILTER_PEER_COMPATIBLE 0.19.0 satisfies >=0.18.0 <1.0.0; no execution")
if __name__=="__main__": main()
