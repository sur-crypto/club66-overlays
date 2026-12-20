"""Move a library programmed with the show-night workarounds (18 Dec) onto the native rotation controls.

On show night, loops were favoured by adding a second entry "<id>-2" for the same file, and taken out by tagging them
"abstract" while programme.exclude was ["abstract"] (show-night record, section 2). With the rotation controls in
Master Control those workarounds are no longer needed, and they would now mislead: a "-2" copy shows as a second loop
in the library view, and favouring a clip that still has a copy would make it come up three times as often.

This tool, between shows with the engine stopped:
  - for each "<id>-2" entry with the same file and checksum as "<id>": weight 2 for "<id>" (in rotation.json), and
    the copy removed from library.json and from its collections;
  - if programme.exclude holds "abstract": every clip tagged "abstract" set "out" (in rotation.json), and "abstract"
    removed from programme.exclude (the tags themselves are left alone);
  - library.json backed up beside itself first (library.json.bak-migrate-<UTC>), both files written atomically, and
    each change recorded in rotation.json's change log (actor "migration"), so it can be undone from Master Control.

Rights, approval, flash checks and files are never touched. Dry run unless --apply.

    python3 tools/migrate_show_rotation.py /var/lib/club66/visuals/library.json [--apply]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from club66_engine.visuals import RotationFile  # noqa: E402

OUT_TAG = "abstract"


def plan(doc: dict, rot: dict) -> tuple[list[tuple], list[str]]:
    """The changes to make, as (op, asset, before, after) tuples, and the copies to remove."""
    assets = doc.get("assets", {})
    settings = rot.get("assets", {})
    changes, copies = [], []
    for aid, a in sorted(assets.items()):
        base = aid[:-2] if aid.endswith("-2") else None
        if base and base in assets and (a.get("file"), a.get("sha256")) == (assets[base].get("file"), assets[base].get("sha256")):
            copies.append(aid)
            if settings.get(base, {}).get("weight", 1) == 1:
                changes.append(("weight", base, 1, 2))
    excl = [str(x).lower() for x in (doc.get("programme") or {}).get("exclude") or []]
    if OUT_TAG in excl:
        for aid, a in sorted(assets.items()):
            if aid in copies:
                continue
            if OUT_TAG in [str(t).lower() for t in a.get("descriptors") or []] and settings.get(aid, {}).get("rotation") != "out":
                changes.append(("rotation", aid, "in", "out"))
    return changes, copies


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("library", type=Path)
    ap.add_argument("--apply", action="store_true", help="write the changes (default: show them only)")
    a = ap.parse_args(argv)
    doc = json.loads(a.library.read_text())
    rf = RotationFile(a.library.parent / "rotation.json")
    rot = rf.read()
    changes, copies = plan(doc, rot)
    excl = (doc.get("programme") or {}).get("exclude") or []
    drop_tag = OUT_TAG in [str(x).lower() for x in excl]
    for op, aid, before, after in changes:
        print(f"  {op:8} {aid}: {before} -> {after}")
    for c in copies:
        print(f"  remove   {c} (copy of {c[:-2]})")
    if drop_tag:
        print(f'  programme.exclude: "{OUT_TAG}" removed')
    if not (changes or copies or drop_tag):
        print("nothing to migrate")
        return 0
    if not a.apply:
        print("dry run: nothing written (add --apply, with the engine stopped)")
        return 0
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    shutil.copy2(a.library, a.library.with_name(f"{a.library.name}.bak-migrate-{stamp}"))
    for c in copies:
        doc["assets"].pop(c)
        for col in doc.get("collections", {}).values():
            col["items"] = [i for i in col.get("items", []) if i != c]
    if drop_tag:
        doc["programme"]["exclude"] = [x for x in excl if str(x).lower() != OUT_TAG]
    entries = rot.setdefault("assets", {})
    log = rot.setdefault("changes", [])
    undo = rot.setdefault("undo", [])
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for op, aid, before, after in changes:
        entries.setdefault(aid, {})[op if op == "weight" else "rotation"] = after
        n = (log[-1]["n"] + 1) if log else 1
        log.append({"n": n, "at": at, "actor": "migration", "op": op, "asset": aid, "before": before, "after": after,
                    "reason": "show-night workaround moved to the rotation controls"})
        undo.append({"n": n, "op": op, "asset": aid, "before": before})
    del log[:-RotationFile.KEEP_CHANGES]
    del undo[:-RotationFile.KEEP_UNDO]
    tmp = a.library.with_name(a.library.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False))
    shutil.copystat(a.library, tmp)
    os.replace(tmp, a.library)
    rf.write(rot)
    print(f"written: {a.library.name} (backup .bak-migrate-{stamp}) and rotation.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
