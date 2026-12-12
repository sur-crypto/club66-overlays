"""Recorded sets onto the engine (audit §35: "no path from uploaded mixes to the engine"). Pure Python, no deps.

Used by platform/infra/gcp/load-sets.sh. The running order is the source of truth: every planned music slot whose
source is `file:<name>` needs a set loaded under exactly that name. For each one this module decides which file to
load (the artist's latest received recording with sound and rights both approved, or an Engineering render that
replaces it), and builds the engine's new `--file` settings. It never restarts anything.

  plan    <rows.json> [--renders DIR]          table of what would load, and why not, from the portal's rows
  args    <current args> <entries.json> [--drop-mocks]   new CLUB66_ENGINE_ARGS (prints it)
  verify  <state.json> <entries.json>          after the planned restart: every set present on the engine

Exit status: 0 all good, 1 something is missing or refused (the table says what), 2 usage.
"""
from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

MEDIA = "/var/lib/club66/media"
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")          # programme.set_slug output; no spaces, safe in word-split args
EXT = {".wav", ".mp3", ".flac", ".mp4", ".m4a", ".mov"}
MOCK = re.compile(r"^mock-[a-z0-9-]+$")


def set_name(source: str) -> str | None:
    """`file:<name>` -> name, when the name is one the engine settings can carry safely."""
    if not source.startswith("file:"):
        return None
    name = source[5:]
    return name if NAME.fullmatch(name) and len(name) <= 60 else None


def ext_of(filename: str) -> str | None:
    e = Path(filename).suffix.lower()
    return e if e in EXT else None


def plan(rows: list[dict], renders: dict[str, str] | None = None) -> dict:
    """rows: one per planned music slot from the portal (slot_id, source, starts_at, stage_name, reg_status,
    upload_id, object_name, filename, size_bytes, technical_status, rights_status, version).
    renders: name -> local path of an Engineering render admitted to replace that artist's upload.

    Returns {"entries": [...loadable...], "problems": [...], "table": [...one line per slot...]}."""
    renders = renders or {}
    entries, problems, table, seen = [], [], [], {}
    for r in sorted(rows, key=lambda x: x.get("starts_at") or ""):
        who = r.get("stage_name") or r.get("source")
        name = set_name(r.get("source") or "")
        why = None
        if name is None:
            why = f"source {r.get('source')!r} is not a loadable set name (file:<lowercase-name>)"
        elif name in seen:
            why = f"also used by {seen[name]}'s slot; two slots share one set (fine if intended, loaded once)"
        elif name in renders:
            p = renders[name]
            ext = ext_of(p)
            if not ext:
                why = f"render {p} is not a supported file type"
            else:
                entries.append({"name": name, "origin": "render", "path": p, "ext": ext, "artist": who,
                                "slot_id": r.get("slot_id"), "starts_at": r.get("starts_at")})
        elif r.get("reg_status") != "confirmed":
            why = f"{who} is not confirmed ({r.get('reg_status') or 'no artist on the slot'})"
        elif not r.get("upload_id"):
            why = f"no recording received from {who}"
        elif r.get("technical_status") != "approved" or r.get("rights_status") != "approved":
            why = (f"{who}'s recording v{r.get('version')} is not approved yet (sound {r.get('technical_status')}, "
                   f"rights {r.get('rights_status')})")
        elif not ext_of(r.get("filename") or ""):
            why = f"{who}'s recording {r.get('filename')!r} is not a supported file type"
        else:
            entries.append({"name": name, "origin": "upload", "object_name": r["object_name"], "ext": ext_of(r["filename"]),
                            "size_bytes": int(r["size_bytes"]), "upload_id": r["upload_id"], "version": r.get("version"),
                            "artist": who, "slot_id": r.get("slot_id"), "starts_at": r.get("starts_at")})
        if name and name not in seen:
            seen[name] = who
        note = why is not None and why.startswith("also used")
        if why and not note:
            problems.append(why)
        status = ("NOTE " + why) if note else ("MISSING " + why) if why else ("OK " + entries[-1]["origin"])
        table.append(f"{(r.get('starts_at') or '')[:16]:16}  {who[:28]:28}  {r.get('source') or '':28}  {status}")
    return {"entries": entries, "problems": problems, "table": table}


def media_path(entry: dict, media: str = MEDIA) -> str:
    return f"{media}/{entry['name']}{entry['ext']}"


def _file_args(args: list[str]) -> list[tuple[int, str]]:
    """Positions and names of `--file NAME=PATH` pairs (both spellings: `--file X=Y` and `--file=X=Y`)."""
    out = []
    for i, a in enumerate(args):
        if a == "--file" and i + 1 < len(args):
            out.append((i, args[i + 1].split("=", 1)[0]))
        elif a.startswith("--file="):
            out.append((i, a[7:].split("=", 1)[0]))
    return out


def engine_args(current: str, entries: list[dict], drop_mocks: bool = False, media: str = MEDIA) -> str:
    """New CLUB66_ENGINE_ARGS: every other setting kept in order; `--file` entries for these names replaced;
    with drop_mocks, the dry-run stand-ins (`mock-*`) removed. Refuses anything it cannot represent safely."""
    args = shlex.split(current)
    names = {e["name"] for e in entries}
    drop = set()
    for i, n in _file_args(args):
        if n in names or (drop_mocks and MOCK.fullmatch(n)):
            drop.add(i)
            if args[i] == "--file":
                drop.add(i + 1)
    kept = [a for i, a in enumerate(args) if i not in drop]
    for e in entries:
        if not NAME.fullmatch(e["name"]) or e["ext"] not in EXT:
            raise ValueError(f"unsafe set entry {e['name']!r}")
        kept += ["--file", f"{e['name']}={media_path(e, media)}"]
    for a in kept:
        if any(c.isspace() or c in "'\"\\$`;&|<>" for c in a):
            raise ValueError(f"engine argument {a!r} would not survive the start script's word splitting")
    return " ".join(kept)


def verify(state: dict, entries: list[dict]) -> list[str]:
    """Problems after the restart: a set missing from the engine's sources, or one the engine reports as not running."""
    sources = state.get("sources") or {}
    out = []
    for e in entries:
        s = sources.get(f"file:{e['name']}")
        if s is None:
            out.append(f"file:{e['name']} ({e['artist']}) is not an engine source")
        elif not s.get("running", True) and s.get("restarts", 0) > 3:
            out.append(f"file:{e['name']} ({e['artist']}) keeps failing to start")
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "plan" and len(argv) >= 2:
        rows = json.loads(Path(argv[1]).read_text() or "[]") or []
        renders = {}
        if "--renders" in argv:
            d = Path(argv[argv.index("--renders") + 1])
            renders = {p.stem: str(p) for p in sorted(d.iterdir()) if p.is_file() and NAME.fullmatch(p.stem)}
        p = plan(rows, renders)
        print("\n".join(p["table"]) or "(no planned music slots that play a file)")
        Path("entries.json").write_text(json.dumps(p["entries"], indent=1))
        print(f"\n{len(p['entries'])} to load; {len(p['problems'])} missing or refused. Entries written to entries.json")
        return 1 if p["problems"] or not p["entries"] else 0
    if cmd == "args" and len(argv) >= 3:
        print(engine_args(argv[1], json.loads(Path(argv[2]).read_text()), "--drop-mocks" in argv))
        return 0
    if cmd == "verify" and len(argv) >= 3:
        problems = verify(json.loads(Path(argv[1]).read_text()), json.loads(Path(argv[2]).read_text()))
        print("\n".join(problems) or "All sets are engine sources.")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
