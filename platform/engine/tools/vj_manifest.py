"""Build the Visual Booth's clip manifest from the visual library and the Director's rights decisions.

    python3 tools/vj_manifest.py LIBRARY.json DECISIONS.json OUT.json

The booth composites only clips whose rights explicitly include live, recording, composite and modify (vj_media.py,
review blocker PB-3: a composite is eligible only where every one of its sources is). The library's own rights blocks
do not say that, so nothing is eligible until the Director decides per source. DECISIONS.json records those decisions:

    {"decided_by": "Eron Surdam", "decided_at": "2026-12-11",
     "creators": {
       "CLUB66":     {"grant": ["composite", "modify"], "evidence": "Original CLUB66 work", "credit_mode": "metadata"},
       "Neb Motion": null,
       "Fosfora":    null}}

A creator that is missing, or set to null, grants nothing: its clips are left out and listed. Nothing else is changed:
every clip keeps its checksum, expiry, destinations, approval, photosensitivity result and credit, and the booth
re-checks all of them when it loads the manifest and while a clip plays.
"""
import json
import sys
from pathlib import Path

NEEDED = {"live", "recording", "composite", "modify"}


def build(library: dict, decisions: dict) -> tuple[dict, list[str]]:
    creators = decisions.get("creators") or {}
    out, left_out = {}, []
    for aid, a in sorted((library.get("assets") or {}).items()):
        d = creators.get(a.get("creator"))
        rights = dict(a.get("rights") or {})
        uses = set(rights.get("uses") or []) | set((d or {}).get("grant") or [])
        why = None
        if not d:
            why = f"no rights decision for creator {a.get('creator')!r}"
        elif not NEEDED <= uses:
            why = f"uses {sorted(uses)} lack {sorted(NEEDED - uses)}"
        elif not a.get("approved") or not a.get("photosensitive_safe"):
            why = "not approved or not photosensitive-safe"
        elif a.get("artists"):
            why = "restricted to particular artists"
        if why:
            left_out.append(f"{aid}: {why}")
            continue
        rights.update(uses=sorted(uses), credit_mode=d.get("credit_mode", "metadata"),
                      evidence=f"{rights.get('evidence', '')} | Director's decision {decisions.get('decided_at')}: "
                               f"{d.get('evidence', '')}".strip(" |"))
        out[aid] = {**a, "rights": rights}
    return {"generated_from": "visual library + Director's rights decisions", "decided_by": decisions.get("decided_by"),
            "decided_at": decisions.get("decided_at"), "assets": out}, left_out


def main() -> None:
    lib, dec, dst = (Path(p) for p in sys.argv[1:4])
    manifest, left_out = build(json.loads(lib.read_text()), json.loads(dec.read_text()))
    dst.write_text(json.dumps(manifest, indent=1))
    print(f"{dst}: {len(manifest['assets'])} clips eligible for the booth")
    for line in left_out:
        print("  left out:", line)


if __name__ == "__main__":
    main()
