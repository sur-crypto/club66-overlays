"""One-time bounded intake from Beeple's official MANIFEST download page.
Only follow the publicly offered download anchor; no login, captcha handling,
alternate mirrors, hidden endpoints or retries around an access denial.
Staging only, no production credentials or editorial approval.
"""
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlparse, unquote
import zipfile
from club66_engine.acquire import Worker, fetch, status, sha256, probe, Refused

PAGE = "https://www.mediafire.com/file/wxck3hz5hpvaple/BEEPLE_MANIFEST-DESTINY_CLIPS.zip/file"
FILENAME = "BEEPLE_MANIFEST-DESTINY_CLIPS.zip"
HOSTS = ["www.mediafire.com", "mediafire.com", "*.mediafire.com"]
MAX_BYTES = 2 * 1024**3
SAMPLE = 12

class DownloadAnchor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag != "a" or a.get("id") != "downloadButton":
            return
        href = a.get("href", "")
        u = urlparse(href)
        if (u.scheme == "https" and u.hostname and
                u.hostname.startswith("download") and u.hostname.endswith(".mediafire.com")
                and not u.username and not u.password and u.port in (None,443)
                and unquote(u.path).rsplit("/",1)[-1] == FILENAME):
            self.links.append(href)

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=False)
source = {
    "id":"beeple","creator":"Beeple (Mike Winkelmann)","credit":"Visuals: Beeple — MANIFEST; https://beeple-crap.com/vjloops ; normalized, source audio removed",
    "status":"approved_source","adapter":"mediafire","url":"https://beeple-crap.com/vjloops","delivery_hosts":HOSTS,
    "grant":{"statement":"The creator's official VJ loops page expressly permits commercial and noncommercial use of the listed visuals under Creative Commons; exact version unspecified. Source audio rights excluded. Review exact pack notices and attribution before release.",
             "url":"https://beeple-crap.com/vjloops","checked":"2026-12-07","uses":["live","recording","archive","commercial"],
             "destinations":["twitch","mixcloud","recording"],"credit_required":True},
    "standing_approval":None,"recheck_days":180,
    "items":[{"id":"manifest","title":"MANIFEST VJ PACK (65 listed HD clips)","url":PAGE,"sample":SAMPLE,"tags":["constructed worlds","cinematic","architectural","Beeple"]}]
}
(out/"sources.json").write_text(json.dumps({"sources":[source]},indent=2))
library=out/"library.json"
library.write_text('{"assets":{},"collections":{}}')
try:
    with tempfile.TemporaryDirectory(prefix="c66-beeple-") as td:
        td=Path(td)
        fetch(PAGE,td/"page.html",HOSTS,2*1024**2)
        parser=DownloadAnchor();parser.feed((td/"page.html").read_text(errors="replace"))
        if len(set(parser.links))!=1:
            raise Refused("Official download button unavailable; manual authorized intake required.")
        pack=td/FILENAME
        facts=fetch(parser.links[0],pack,HOSTS,MAX_BYTES)
        if not zipfile.is_zipfile(pack):
            raise Refused("Public download did not return a ZIP archive.")
        with zipfile.ZipFile(pack) as z:
            # Inventory only; no executable project files or unrelated media are published.
            members=[{"filename":i.filename,"size":i.file_size} for i in z.infolist()]
            if len(members)>400:
                raise Refused("Archive member limit exceeded")
            (out/"archive-inventory.json").write_text(json.dumps({"pack_sha256":facts["sha256"],"bytes":facts["bytes"],"members":members},indent=2))
        n,d=Worker(library,budget_bytes=2*1024**3,engine_state_url=None).intake("beeple","manifest",pack)
    assets=json.loads(library.read_text())["assets"]
    for aid,a in assets.items():
        assert not a["approved"] and sha256(out/a["file"])==a["sha256"]
        assert not probe(out/a["file"])["had_audio"]
        assert (out/"previews"/(aid+".jpg")).is_file()
    report={"batch":"007","acquired":n,"duplicates":d,"library_status":status(library),
            "assets":[{"id":k,"sha256":a["sha256"],"approved":a["approved"],"photosensitive_safe":a["photosensitive_safe"]} for k,a in assets.items()]}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if n==0:raise Refused("No clips acquired")
except (OSError,ValueError,Refused) as e:
    # Never print per-request download URL or credentials.
    (out/"blocked.json").write_text(json.dumps({"error_type":type(e).__name__,"status":"incomplete","note":"Inspect authorized delivery or intake failure. No retries or alternate access attempted."},indent=2))
    print("MANIFEST intake incomplete:",type(e).__name__,file=sys.stderr)
    sys.exit(1)
