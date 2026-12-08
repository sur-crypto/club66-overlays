"""Isolated visual intake. No live engine access, no editorial approval."""
from pathlib import Path
import json
import shutil
import sys
from urllib.parse import urlparse
from club66_engine.acquire import Worker, status, sha256, probe

root = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve()
batch = sys.argv[2]
assert batch in {"003", "004", "005", "006", "008", "009", "010", "011"}
out.mkdir(parents=True, exist_ok=False)
registry_path = root / f"batch-{batch}.json"
registry = json.loads(registry_path.read_text())
expected = sum(len(s["items"]) for s in registry["sources"])
assert 0 < expected <= 12
for source in registry["sources"]:
    assert source["standing_approval"] is None
    assert source["adapter"] == "direct_https"
    assert source["status"] == "approved_source"
    assert set(source["delivery_hosts"]) <= {"files.immerground.com", "upload.wikimedia.org", "svs.gsfc.nasa.gov"}
    for item in source["items"]:
        u = urlparse(item["url"])
        assert u.scheme == "https" and u.hostname in source["delivery_hosts"]
        assert item["max_bytes"] <= 125000000
shutil.copyfile(registry_path, out / "sources.json")
library = out / "library.json"
library.write_text(json.dumps({"assets": {}, "collections": {}}, indent=2))
report = Worker(library, budget_bytes=1024*1024**2, engine_state_url=None).run()
summary = status(library)
assets = json.loads(library.read_text())["assets"]
for aid, asset in assets.items():
    assert not asset["approved"], aid
    assert asset["provenance"]["source"] in {s["id"] for s in registry["sources"]}, aid
    media = out / asset["file"]
    assert media.is_file() and sha256(media) == asset["sha256"], aid
    assert not probe(media)["had_audio"], aid
    assert (out / "previews" / f"{aid}.jpg").is_file(), aid
    print(f"REVIEW {aid}: {asset['photosensitive_check']}; approved=false")
result = {"batch": batch, "requested": expected, "worker_report": report, "library_status": summary,
          "assets": [{"id": aid, "photosensitive_safe": a["photosensitive_safe"],
                      "approved": a["approved"], "sha256": a["sha256"]} for aid,a in assets.items()]}
(out / "report.json").write_text(json.dumps(result, indent=2)+"\n")
print(json.dumps(result, indent=2))
if not assets:
    sys.exit("No assets acquired; inspect report.")
if len(assets) != expected:
    sys.exit("Partial batch; inspect report before retry.")
