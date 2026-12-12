"""Collect upstream SIGNAL materials as inert review evidence, never execute them.
Only explicitly enumerated upstream endpoints; no installer, import or shader runtime.
"""
import base64, hashlib, json, pathlib, re, urllib.request, urllib.parse
OUT=pathlib.Path("signal-audit-evidence")
API="https://api.github.com"
FILES={
    "LICENSE":"ab602974d200aa6849e6ad8220951ef9a78d9f08",
    "ISF/Chromatic Aberration.fs":"56368a0faa8ce4a96998667dc1811cc32240e675",
    "ISF/Circular Feedback Mask.fs":"baab2494ea7d86defbb0e26ba7b2d0948b0ad4f5",
    "ISF/Channel Slide.fs":"a26fac7257c37bbab2a401445a7e7eb6cc21e476",
    "ISF/Bad TV.fs":"48ce081ed640d1256782311dda28c329ee5d846f",
    "ISF/Broken LCD.fs":"ead59312f50b6ddf3e168b15af41479922837e99",
}
HOST_TAG="v3.9.0"
PROJECT="https://ossia.io/score-docs/assets/scores/examples/advanced/gpu-data-bending.score"

def fetch(url,limit=8*1024*1024):
    req=urllib.request.Request(url,headers={"User-Agent":"CLUB66-download-only-review","Accept":"application/json, */*"})
    with urllib.request.urlopen(req,timeout=30) as r:
        if urllib.parse.urlparse(r.geturl()).hostname!=urllib.parse.urlparse(url).hostname:
            raise ValueError("unexpected redirect")
        data=r.read(limit+1)
    if len(data)>limit: raise ValueError("artifact exceeds limit")
    return data

def main():
    OUT.mkdir(exist_ok=True)
    report={"status":"inert review inventory only; no execution or license acceptance","isf":[]}
    commit=json.loads(fetch(API+"/repos/Vidvox/ISF-Files/commits/master"))["sha"]
    if not re.fullmatch("[0-9a-f]{40}",commit): raise ValueError("invalid commit")
    report["isf_commit"]=commit
    for path,blob in FILES.items():
        url=API+"/repos/Vidvox/ISF-Files/contents/"+urllib.parse.quote(path)+"?ref="+commit
        obj=json.loads(fetch(url))
        data=base64.b64decode(obj["content"])
        actual=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
        if obj["sha"]!=blob or actual!=blob: raise ValueError("upstream file differs from inspected blob: "+path)
        dst=OUT/path
        dst.parent.mkdir(exist_ok=True,parents=True)
        dst.write_bytes(data)
        item={"path":path,"git_blob":blob,"sha256":hashlib.sha256(data).hexdigest()}
        if path.endswith(".fs"):
            m=re.search(rb"/\*\s*(\{.*?\})\s*\*/",data,re.S)
            if not m: raise ValueError("ISF JSON missing "+path)
            hdr=json.loads(m.group(1))
            item.update(credit=hdr.get("CREDIT"),inputs=hdr.get("INPUTS",[]),passes=hdr.get("PASSES",[]),imports=hdr.get("IMPORTED",{}))
            item["review_notes"]="Check file-level rights, imports, parameters and encoded flash."
            if path.endswith("Bad TV.fs"): item["review_notes"]="Hold: adapted Felix Turner and Ashima noise; verify both notices."
            if path.endswith("Broken LCD.fs"): item["review_notes"]="Hold: check author and upstream attribution; flicker states excluded."
        report["isf"].append(item)
    rel=json.loads(fetch(API+"/repos/ossia/score/releases/tags/"+HOST_TAG))
    if rel.get("draft") or rel.get("prerelease") or rel.get("tag_name")!=HOST_TAG: raise ValueError("host must be stable pinned release")
    report["host"]={"tag":HOST_TAG,"url":rel["html_url"],"published":rel["published_at"],"assets":[{"name":a["name"],"size":a["size"],"digest":a.get("digest"),"url":a["browser_download_url"]} for a in rel["assets"]],"status":"release manifest only; choose actual workstation OS/arch then verify binary hash/license/SBOM"}
    try:
        data=fetch(PROJECT)
        (OUT/"gpu-data-bending.score").write_bytes(data)
        report["upstream_project"]={"url":PROJECT,"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),"status":"untrusted inert project; inspect embedded effects, licenses, scripts, devices and external references before opening"}
    except Exception as e:
        report["upstream_project"]={"url":PROJECT,"status":"not retrieved","reason":str(e)}
    (OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("SIGNAL_AUDIT",json.dumps({"commit":commit,"host":HOST_TAG,"files":len(report["isf"]),"project":report["upstream_project"],"status":report["status"]}))
if __name__=="__main__": main()
