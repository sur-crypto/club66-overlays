"""Isolated CC0 acquisition. Never opens a live engine or modifies its library."""
from pathlib import Path
import json
import shutil
import sys
from club66_engine.acquire import Worker, status, sha256, probe

root = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=False)
registry = json.loads((root / "sources.json").read_text())
assert len(registry["sources"]) == 1
source = registry["sources"][0]
assert source["id"] == "immerground" and source["standing_approval"] is None
assert source["delivery_hosts"] == ["files.immerground.com"]
shutil.copyfile(root / "sources.json", out / "sources.json")
library = out / "library.json"
library.write_text(json.dumps({"assets": {}, "collections": {}}, indent=2))
report = Worker(library, budget_bytes=256*1024**2, engine_state_url=None).run("immerground")
summary = status(library)
assets = json.loads(library.read_text())["assets"]
for aid, asset in assets.items():
    assert not asset["approved"], aid
    assert asset["provenance"]["source"] == "immerground", aid
    media = out / asset["file"]
    assert media.is_file() and sha256(media) == asset["sha256"], aid
    assert not probe(media)["had_audio"], aid
    assert (out / "previews" / f"{aid}.jpg").is_file(), aid
    print(f"REVIEW {aid}: {asset['photosensitive_check']}; approved=false")
result = {"batch": "immerground", "worker_report": report, "library_status": summary,
          "assets": [{"id": aid, "photosensitive_safe": a["photosensitive_safe"],
                      "approved": a["approved"], "sha256": a["sha256"]} for aid,a in assets.items()]}
(out / "report.json").write_text(json.dumps(result, indent=2)+"\n")
print(json.dumps(result, indent=2))
if not assets:
    sys.exit("No assets acquired; inspect report and acquisition log.")
if len(assets) != len(source["items"]):
    sys.exit("Partial batch; review report before retry.")
