"""Visual library and selection (Visual Programming addendum 03-05).

Pure Python, no GStreamer: the playout worker asks this module what to play and
mirrors the answer into the visual player.

The library is a JSON manifest (``visuals/library.json`` in the assets folder),
written by the control plane or by hand:

    {
      "assets": {
        "<id>": {
          "file": "clips/<id>.mp4", "sha256": "...", "title": "...", "creator": "...", "credit": "...",
          "duration_s": 12.0, "descriptors": ["optical geometry", "monochrome"], "genres": ["house"],
          "energy": 0.6, "motion": 0.4, "photosensitive_safe": true, "approved": true,
          "artists": [],                 # non-empty: approved artist-specific visuals for these artists
          "rights": {"uses": ["live"], "destinations": ["twitch", "mixcloud", "recording"],
                     "expires": "2027-12-31T00:00:00Z", "evidence": "..."}
        }
      },
      "collections": {"default": {"label": "...", "items": ["<id>", ...], "shuffle": false}},
      "programme": {"default_collection": "default", "dwell_s": 30, "prohibited": [], "prefer": [],
                    "motion_max": 1.0, "energy": 0.5},
      "profiles": {"<artist name, lower case>": {"prefer": [], "exclude": [], "genres": [],
                                                  "energy": 0.6, "motion_max": 0.8}},
      "weights": {...}                    # optional, overrides DEFAULT_WEIGHTS
    }

Beside it, ``rotation.json`` holds the operator's live programming, set from Master Control during a show:

    {"dwell_s": 120,                                   # optional; else the library's programme.dwell_s
     "assets": {"<id>": {"rotation": "out"}, "<id>": {"weight": 2}},
     "undo": [...], "changes": [...]}                  # undo stack and change log (time, actor, before, after, reason)

It is a separate file on purpose. library.json says what MAY play (files, rights, approval, flash checks) and is
written by the admission tools; rotation.json says how the cleared pool is programmed and is written only by the
engine. Neither can overwrite the other, a deploy cannot reset the operator's choices, and nothing in
rotation.json can widen the pool: "in" and a weight only ever apply to clips that are already eligible.

Rules:
- Eligibility first, always: approved, technically ready (file present, checksum
  matches), flashes measured, cleared for live use on this destination and not
  expired. Unknown or missing rights fail closed. Nothing outside the pool plays.
- Flashing (Director, 20 Dec, D-016: blocking strobes is excessive for music-led programming;
  a warning suffices): with the flash policy "warn" (CLUB66_FLASH_POLICY, the engine's
  default; read by flash_policy()) a clip measured at 3 flashes/s or more may play once a
  person approves it, and is marked flashing wherever it is shown. Only the flash limit is
  relaxed: a clip never measured, or refused for anything else, still never plays. "block"
  (and a Library built without a policy) keeps the earlier rule.
- Then operator locks (handled by the engine state), artist exclusions, the
  programme's prohibited categories and motion limits.
- Approved artist-specific visuals take precedence for that artist.
- Then rank by artist preferences, genre/style tags, energy, novelty, recency and
  continuity, with configurable weights. Every choice records its reasons.
- Low confidence or no match falls back to the default collection.
- Rotation: a clip the operator took "out" is never chosen by automation (Auto, a collection, the fallback); an
  operator can still cue it by hand. A weight of 2 or 3 makes a clip that many times as likely as a clip that
  scores the same (Auto, shuffled collections); an ordered collection keeps its order.
- Genres and descriptors are free-form tags: matching is a preference, never a
  hard-coded mapping, and never a booking filter.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_WEIGHTS = {
    "prefer": 3.0,       # overlap with the artist's (or programme's) preferred descriptors
    "genre": 2.0,        # overlap with the artist's genre/style tags
    "energy": 1.5,       # closeness to the wanted energy
    "novelty": 1.0,      # not played recently
    "continuity": 0.5,   # shares a descriptor with the current clip
}
DEFAULT_DWELL_S = 30
MIN_CONFIDENCE = 0.25    # below this share of the best possible score, use the default collection
RECENT = 6               # how many recent clips repeat avoidance looks back over
HISTORY = 50             # "not yet shown" means not in this many recent turns
LONG_HISTORY = 400       # turns a weighted share is measured over
FLASH_POLICIES = ("warn", "block")
FLASH_LIMIT = 3.0                          # flashes per second in any screen area (WCAG 2.3.1 general flash idea)
_FLASH_RE = re.compile(r"max ([0-9]+(?:\.[0-9]+)?) flashes/s")


def flash_policy() -> str:
    """The engine's flash policy, from CLUB66_FLASH_POLICY: "warn" (the Director's decision, D-016) or "block".
    One reader for every part of the engine; anything else stops the engine at start with this message."""
    p = os.environ.get("CLUB66_FLASH_POLICY", "warn").strip().lower()
    if p not in FLASH_POLICIES:
        raise ValueError(f"CLUB66_FLASH_POLICY={os.environ.get('CLUB66_FLASH_POLICY')!r}: use warn or block")
    return p


def flashes_per_s(entry: dict) -> float | None:
    """The measured flash rate of a library entry: its number if recorded, else read from the measurement text
    ("max 4.88 flashes/s ..."). None when there is no measurement: such a clip never plays."""
    v = entry.get("flashes_per_s")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
        return float(v)
    m = _FLASH_RE.search(str(entry.get("photosensitive_check") or ""))
    return float(m.group(1)) if m else None


def flash_reason(safe: bool, rate: float | None, policy: str) -> str | None:
    """Why the flash rules stop a clip, or None. A clip recorded as safe plays under either policy. "warn" relaxes only
    the flash limit: a clip measured at FLASH_LIMIT or more may play; one refused for anything else (CLUB66's own
    brightness cap, say: then its rate is under the limit) or never measured stays refused."""
    if safe:
        return None
    if policy == "warn":
        if rate is None:
            return "no flash measurement recorded"
        if rate >= FLASH_LIMIT:
            return None
    return "not cleared as photosensitive-safe"


def approvable(entry: dict, policy: str) -> bool:
    """Whether a person may approve this entry under the policy (shown to Master Control and the portal)."""
    return flash_reason(entry.get("photosensitive_safe") is True, flashes_per_s(entry), policy) is None
DWELL_STEPS = tuple(range(30, 301, 30))    # dwell the operator can set live: 30 s to 5 min in 30 s steps
WEIGHTS = (1, 2, 3)                        # how often a clip comes up, relative to a clip that scores the same


def _tags(xs) -> set[str]:
    return {" ".join(str(x).lower().split()) for x in (xs or []) if str(x).strip()}


def _parse_time(v) -> datetime | None:
    if not v:
        return None
    t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"time without zone: {v}")
    return t


def _safe_time(v) -> datetime | None:
    """A camera field's time, or None when it is missing, malformed or has no zone (never raises: these are read on
    the engine's main loop)."""
    try:
        return _parse_time(v)
    except (ValueError, TypeError):
        return None


def camera_caption(c: dict, now: datetime) -> tuple[str, str]:
    """The two lines of a camera picture's on-air credit: the place, then the operator's credit and when it was
    filmed, in the camera's own local time. Never more than it is: a recorded clip says when it was recorded, a
    near-live one how many minutes old it is (it cannot air past its freshness ceiling), a time-lapse its window;
    a time we only estimated says "about"."""
    try:
        return _camera_caption(c, now)
    except Exception:          # noqa: BLE001 - a caption that cannot be formed says only the place and the credit
        return str(c.get("place") or "")[:60], str(c.get("credit") or c.get("operator") or "")[:80]


def _camera_caption(c: dict, now: datetime) -> tuple[str, str]:
    from zoneinfo import ZoneInfo
    try:
        tz = ZoneInfo(str(c.get("tz") or "UTC"))
    except (KeyError, ValueError):
        tz = timezone.utc
    end, start = _safe_time(c.get("captured_to")), _safe_time(c.get("captured_from"))
    if end is None:
        return str(c.get("place") or ""), str(c.get("credit") or "")
    start = start or end
    e, b = end.astimezone(tz), start.astimezone(tz)
    zone = e.strftime("%Z")
    day = lambda t: f"{t.day} {t.strftime('%b')}"
    about = "about " if c.get("approximate") else ""
    media = c.get("media")
    if c.get("freshness") == "near-live":
        mins = int(max(0, (now - end).total_seconds()) // 60)
        ago = "under a minute ago" if mins < 1 else f"{about}{mins} min ago"
        when = ("Still · " if media == "still" else "Near-live · ") + ago
    elif media == "timelapse":
        when = (f"Time-lapse · {day(b)}, {b:%H:%M}–{e:%H:%M} {zone}" if b.date() == e.date()
                else f"Time-lapse · {day(b)} {b:%H:%M} – {day(e)} {e:%H:%M} {zone}")
    elif media == "still":
        when = f"Still · {day(e)}, {about}{e:%H:%M} {zone}"
    else:
        when = f"Recorded {day(e)}, {about}{e:%H:%M} {zone}"
    return str(c.get("place") or "")[:60], f"{c.get('credit') or c.get('operator') or ''} · {when}"


def load_blacklist(folder) -> list[dict]:
    """blacklist.json beside the library: clips that never air and cannot come back in. Unreadable means none (a
    broken file must not take every clip off); each entry needs an id, a checksum or a fingerprint."""
    try:
        doc = json.loads((Path(folder) / "blacklist.json").read_text())
        return [i for i in doc.get("items", []) if isinstance(i, dict) and (i.get("id") or i.get("sha256") or i.get("fingerprint"))]
    except (OSError, ValueError, AttributeError):
        return []


def blacklisted_reason(black: list[dict], aid: str | None = None, sha: str | None = None, fp: list | None = None) -> str:
    """Why a clip is blacklisted (its entry's reason), or "": by id, by checksum, or by the same picture."""
    from .acquire import same_picture
    for i in black:
        if (aid and i.get("id") == aid) or (sha and i.get("sha256") == sha) or (fp and same_picture(fp, i.get("fingerprint") or [])):
            return str(i.get("why") or "blacklisted")
    return ""


def bar_lead(asset, now: datetime) -> str | None:
    """What the bar says first about the picture on screen (bar27): a camera's credit (its place, the operator's credit
    and when it was filmed, as the credit layer has it), a stock clip's required credit, our own archive footage's
    label (never passed off as live), or nothing for CLUB66's own loops."""
    if asset is None:
        return None
    if asset.camera is not None:
        place, line = camera_caption(asset.camera, now)
        return " · ".join(x for x in (place, line) if x) or None
    if asset.credit_required:
        return f"Visuals · {asset.credit or asset.creator}".strip(" ·")
    if asset.archive:
        ed, d = str(asset.archive.get("edition") or "").strip(), str(asset.archive.get("date") or "").strip()
        try:
            d = datetime.strptime(d, "%Y-%m-%d").strftime("%d.%m.%Y") if d else ""
        except ValueError:
            d = ""
        return " · ".join(x for x in ("From the archive", f"CLUB66 {ed}".strip() if ed else "", d) if x)
    return None


@dataclass
class Asset:
    id: str
    path: Path
    title: str
    creator: str
    credit: str
    duration_s: float
    descriptors: set[str]
    genres: set[str]
    energy: float
    motion: float
    photosensitive_safe: bool
    approved: bool
    artists: set[str]
    uses: set[str]
    destinations: set[str]
    expires: datetime | None
    sha256: str | None
    ready: bool = False            # set by verify(): file present and checksum matches
    problem: str = ""
    flash_check: str = ""          # the photosensitivity measurement, as recorded at admission
    source: str = ""               # provenance: who supplied it (director, envato, pexels, an acquired source...)
    licence: str = ""              # provenance: licence or certificate reference, if recorded
    flash_policy: str = "block"    # set by the library: "warn" lets a measured flashing clip play
    flashes_per_s: float | None = None   # measured rate (None: never measured)
    weight: int = 1                # from rotation.json: 1, 2 or 3
    out: bool = False              # from rotation.json: taken out of rotation (automation never picks it)
    camera: dict | None = None     # a camera feed capture (cameras.py): where, when, recorded or near-live
    superseded: bool = False       # a near-live capture replaced by a newer approved one of the same camera
    credit_required: bool = False
    commercial: bool = False       # camera captures: the grant allowed commercial use (recorded at capture)
    archive: dict | None = None    # our own past footage: {"edition": "#019", "date": "2026-06-14"} (the bar labels it)
    blacklisted: str = ""          # why it never airs (blacklist.json beside the library; Director, 1 Jan 2027)
    library: "Library | None" = field(default=None, repr=False, compare=False)

    def camera_problem(self, now: datetime) -> str | None:
        """Camera captures (geographic spec V0.2): the camera switch, one near-live picture per camera, the
        freshness ceiling, a known capture time, and the operator's credit on screen when the grant needs it."""
        c = self.camera
        lib = self.library
        if lib is None or not lib.cameras_on:
            return "camera feeds are switched off"
        if self.superseded:
            return "a newer capture of this camera replaced it"
        if not self.commercial:          # CLUB66 is treated as commercial (Director, 24 Dec): checked on air too
            return "its grant does not allow commercial use"
        end = _safe_time(c.get("captured_to"))
        if end is None or (c.get("captured_from") and _safe_time(c.get("captured_from")) is None) \
                or c.get("media") not in ("clip", "still", "timelapse"):
            return "no capture time recorded"
        if c.get("freshness") == "near-live":
            fu = _safe_time(c.get("fresh_until"))
            if c.get("media") == "timelapse" or fu is None or now >= fu:
                return "near-live picture too old to air"
        elif c.get("freshness") != "recorded":
            return "unknown camera freshness"
        # Every camera picture carries its caption (what it is and when it was filmed), credit required or not: the
        # label is what keeps a recording from passing for live (independent review, 24 Dec).
        if not lib.captions_ok:
            return "its caption (what and when) cannot be shown now (Clean picture, or no caption layer)"
        return None

    def eligibility(self, destination: str, now: datetime) -> str | None:
        """None if the asset may go on air on this destination now; otherwise the reason it may not."""
        if self.blacklisted:
            return f"blacklisted: {self.blacklisted}"
        if not self.approved:
            return "not approved"
        if self.camera is not None and self.camera.get("media") == "still" and not (self.library is not None and self.library.stills_on_air):
            return "stills don't go on air"          # Director, 1 Jan 2027: only moving pictures (clips, time-lapses)
        if self.camera is not None:
            why = self.camera_problem(now)
            if why:
                return why
        elif self.credit_required and not (self.library is not None and self.library.bar_ok):
            # A stock clip whose licence needs its credit on screen: the bar carries it (bar_lead), as the credit
            # layer carries a camera's. No bar, no credit: the clip does not air (Director, 31 Dec).
            return "its licence needs its credit on screen: turn the bar on"
        if not self.ready:
            return self.problem or "not technically ready"
        why = flash_reason(self.photosensitive_safe, self.flashes_per_s, self.flash_policy)
        if why:
            return why
        if "live" not in self.uses:
            return "no live-use permission"
        for d in destination.split("+"):          # every destination the programme goes to
            if d not in self.destinations:
                return f"not cleared for {d}"
        if self.expires is None:
            return "rights have no expiry recorded"
        if now >= self.expires:
            return "rights expired"
        return None

    @property
    def flashing(self) -> bool:
        """Measured at the flash limit (3 flashes/s) or more."""
        return self.flashes_per_s is not None and self.flashes_per_s >= FLASH_LIMIT

    def public(self) -> dict:
        return {"id": self.id, "title": self.title, "creator": self.creator, "credit": self.credit, "blacklisted": self.blacklisted,
                "duration_s": self.duration_s, "descriptors": sorted(self.descriptors),
                "genres": sorted(self.genres), "energy": self.energy, "motion": self.motion,
                "expires": self.expires.isoformat() if self.expires else None}


@dataclass
class Profile:
    prefer: set[str] = field(default_factory=set)
    exclude: set[str] = field(default_factory=set)
    genres: set[str] = field(default_factory=set)
    energy: float | None = None
    motion_max: float = 1.0

    @classmethod
    def from_json(cls, d: dict | None) -> "Profile":
        d = d or {}
        return cls(_tags(d.get("prefer")), _tags(d.get("exclude") or d.get("prohibited")), _tags(d.get("genres")),
                   float(d["energy"]) if d.get("energy") is not None else None, float(d.get("motion_max", 1.0)))


@dataclass
class Selection:
    asset: str | None
    reasons: list[str]
    score: float = 0.0
    fallback: bool = False


class Refused(Exception):
    """An operator change the engine will not make; the message says why."""


def validate_rotation(doc: dict) -> tuple:
    """rotation.json's settings, checked: (dwell, {asset: (out, weight)}, cameras). Raises ValueError."""
    if not isinstance(doc, dict):
        raise ValueError("not an object")
    dwell = doc.get("dwell_s")
    if dwell is not None and (type(dwell) is not int or not 5 <= dwell <= 3600):
        raise ValueError(f"dwell_s {dwell!r}")
    settings = {}
    for aid, r in (doc.get("assets") or {}).items():
        if r.get("rotation", "in") not in ("in", "out") or r.get("weight", 1) not in WEIGHTS:
            raise ValueError(f"settings for {aid!r}")
        settings[aid] = (r.get("rotation") == "out", r.get("weight", 1))
    cams = doc.get("cameras")
    if cams is not None and cams not in ("on", "off"):
        raise ValueError(f"cameras {cams!r}")
    return dwell, settings, cams


def cameras_switched_on(base: Path) -> bool:
    """The camera switch as the engine applies it, for any process that needs it (the refresh worker, one-off
    acquisition runs): rotation.json's "cameras", else the library's programme.cameras (only "on" means on); an
    unreadable or invalid file of either means off."""
    try:
        prog = json.loads((base / "library.json").read_text()).get("programme") or {}
        default = "on" if prog.get("cameras", "on") == "on" else "off"
        _, _, cams = validate_rotation(RotationFile(base / "rotation.json").read())
    except (OSError, ValueError, TypeError, AttributeError):
        return False
    return (cams or default) == "on"


class RotationFile:
    """rotation.json beside the library, written only by the engine: atomically (temporary file, then rename),
    after copying the current file to rotation-backups/ (the last KEEP_BACKUPS are kept)."""
    KEEP_CHANGES = 200
    KEEP_UNDO = 50
    KEEP_BACKUPS = 20

    def __init__(self, path: Path):
        self.path = path

    def mtime(self) -> float | None:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def read(self) -> dict:
        try:
            doc = json.loads(self.path.read_text())
        except FileNotFoundError:
            return {}
        except OSError as e:
            raise ValueError(str(e)) from e
        if not isinstance(doc, dict):
            raise ValueError("not an object")
        return doc

    def write(self, doc: dict) -> None:
        if self.path.exists():
            backups = self.path.parent / "rotation-backups"
            backups.mkdir(exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
            (backups / f"rotation-{stamp}.json").write_bytes(self.path.read_bytes())
            for old in sorted(backups.glob("rotation-*.json"))[:-self.KEEP_BACKUPS]:
                old.unlink(missing_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        with tmp.open("w") as f:
            json.dump(doc, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


class Library:
    def __init__(self, path: Path | None, flash_policy: str = "block"):
        if flash_policy not in FLASH_POLICIES:
            raise ValueError(f"flash policy {flash_policy!r}: warn or block")
        self.flash_policy = flash_policy
        self.path = path
        self.assets: dict[str, Asset] = {}
        self.collections: dict[str, dict] = {}
        self.programme = Profile()
        self.default_collection: str | None = None
        self.dwell_s = DEFAULT_DWELL_S
        self.profiles: dict[str, Profile] = {}
        self.external: dict[str, Profile] = {}      # from the Artist Sync portal (artists' own genre tags)
        self.weights = dict(DEFAULT_WEIGHTS)
        self.mtime: float | None = None
        self.error: str = ""
        self.rotation = RotationFile(path.parent / "rotation.json") if path else None
        self.rotation_mtime: float | None = None
        self.rotation_error: str = ""
        self.dwell_set_by = "library"              # or "operator" (rotation.json)
        self.rotation_doc: dict = {}
        self.cameras_on = False                    # camera switch: rotation.json "cameras", else programme.cameras
        self.cameras_default = "on"
        self.captions_ok = False                   # set by the engine: a camera's credit can be shown on air now
        self.stills_on_air = False                 # held stills: programme "stills": "on" only (Director, 1 Jan 2027)
        self.bar_ok = False                        # set by the engine: the bar is on and can carry a clip's credit
        self._hash_cache: dict[tuple[str, float, int], str] = {}
        self.load()

    # ------------------------------------------------------------------ loading
    def changed(self) -> bool:
        if not self.path:
            return False
        try:
            if self.path.stat().st_mtime != self.mtime:
                return True
        except OSError:
            return self.mtime is not None
        return self.rotation.mtime() != self.rotation_mtime

    def load(self) -> None:
        """(Re)read the manifest. A broken manifest empties the pool (fail closed) and says why."""
        self.assets, self.collections, self.profiles = {}, {}, {}
        self.programme, self.default_collection = Profile(), None
        if not self.path or not self.path.exists():
            self.mtime, self.error = None, "no visual library"
            return
        try:
            self.mtime = self.path.stat().st_mtime
            doc = json.loads(self.path.read_text())
            base = self.path.parent
            for aid, a in doc.get("assets", {}).items():
                rights = a.get("rights") or {}
                self.assets[aid] = Asset(
                    id=aid, path=(base / a["file"]).resolve(), title=a.get("title", aid),
                    creator=a.get("creator", ""), credit=a.get("credit", a.get("creator", "")),
                    duration_s=float(a.get("duration_s", 0) or 0),
                    descriptors=_tags(a.get("descriptors")), genres=_tags(a.get("genres")),
                    energy=float(a.get("energy", 0.5)), motion=float(a.get("motion", 0.5)),
                    photosensitive_safe=a.get("photosensitive_safe") is True, approved=a.get("approved") is True,
                    artists=_tags(a.get("artists")), uses=_tags(rights.get("uses")),
                    destinations=_tags(rights.get("destinations")), expires=_parse_time(rights.get("expires")),
                    sha256=a.get("sha256"), flash_check=str(a.get("photosensitive_check") or ""),
                    source=str((a.get("provenance") or {}).get("source") or ""),
                    licence=str((a.get("provenance") or {}).get("licence") or ""), flash_policy=self.flash_policy,
                    flashes_per_s=flashes_per_s(a),
                    camera=a.get("camera") if isinstance(a.get("camera"), dict) else None,
                    superseded=a.get("superseded") is True,
                    credit_required=(rights.get("credit_required") is not False) if isinstance(a.get("camera"), dict)
                    else rights.get("credit_required") is True, commercial=rights.get("commercial") is True,
                    archive=a.get("archive") if isinstance(a.get("archive"), dict) else None,
                    library=self)
            # The blacklist (beside the library): by id, checksum or picture fingerprint; a blacklisted clip never airs.
            black = load_blacklist(self.path.parent)
            for a in self.assets.values():
                a.blacklisted = blacklisted_reason(black, a.id, a.sha256)
            self.collections = {cid: {"label": c.get("label", cid), "items": [i for i in c.get("items", [])],
                                      "shuffle": bool(c.get("shuffle"))}
                                for cid, c in doc.get("collections", {}).items()}
            prog = doc.get("programme") or {}
            self.cameras_default = "on" if prog.get("cameras", "on") == "on" else "off"      # only "on" means on
            # Held stills (a camera's still, held for seconds): off unless the library says "on" (Director, 1 Jan 2027:
            # "i don't want stills on air"). A time-lapse made from stills moves, so it is not a still.
            self.stills_on_air = prog.get("stills") == "on"
            self.programme = Profile.from_json(prog)
            self.default_collection = prog.get("default_collection")
            self.dwell_s = max(5, int(prog.get("dwell_s", DEFAULT_DWELL_S)))
            self.profiles = {" ".join(k.lower().split()): Profile.from_json(v)
                             for k, v in (doc.get("profiles") or {}).items()}
            self.weights = {**DEFAULT_WEIGHTS, **{k: float(v) for k, v in (doc.get("weights") or {}).items()
                                                   if k in DEFAULT_WEIGHTS}}
            self.error = ""
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.assets, self.collections, self.profiles = {}, {}, {}
            self.error = f"visual library unreadable: {e}"
        self._apply_rotation()
        self.verify()

    def _apply_rotation(self) -> None:
        """Lay the operator's rotation file over the library. An unreadable file is ignored, not obeyed: every
        cleared clip stays in at weight 1 and the library's dwell applies (a broken file can make the programme
        plainer, never empty), the console says why, and edits are refused until it is fixed, so it is never
        overwritten blind."""
        self.dwell_set_by, self.rotation_error, self.rotation_mtime, self.rotation_doc = "library", "", None, {}
        self.cameras_on = False                    # fail closed until the rotation file has been read
        if not self.rotation:
            self.cameras_on = self.cameras_default == "on"
            return
        self.rotation_mtime = self.rotation.mtime()
        try:
            doc = self.rotation.read()
            dwell, settings, cams = validate_rotation(doc)
        except (ValueError, TypeError, AttributeError) as e:
            self.rotation_error = (f"rotation settings unreadable ({e}): all cleared clips in, weight 1, library dwell, "
                                   "camera feeds off")
            return
        self.rotation_doc = doc
        self.cameras_on = (cams or self.cameras_default) == "on"
        if dwell is not None:
            self.dwell_s, self.dwell_set_by = dwell, "operator"
        for aid, (out, weight) in settings.items():
            a = self.assets.get(aid)
            if a is not None:            # settings for clips no longer in the library are kept, and do nothing
                a.out, a.weight = out, weight

    # ------------------------------------------------------------------ live programming (Master Control)
    def edit(self, op: str, asset: str | None, value, actor: str, reason: str = "",
             destination: str = "", now: datetime | None = None, undo_of: int | None = None) -> dict:
        """One operator change to the rotation file: rotation (in/out), weight (1-3) or dwell (30 s to 5 min in
        30 s steps; None = back to the library's). Validated; written atomically after a backup; logged with time,
        actor, before, after and reason; applied at once (the library is reloaded). Raises Refused with the
        reason. Never writes library.json, so it cannot change rights, approval or a flash check."""
        if not self.rotation or self.error:
            raise Refused(self.error or "no visual library")
        if self.rotation_error:
            raise Refused("rotation settings unreadable: fix or remove rotation.json first")
        now = now or datetime.now(timezone.utc)
        doc = json.loads(json.dumps(self.rotation_doc))          # edit a copy; the loaded settings stay as they are
        entries = doc.setdefault("assets", {})
        if op == "dwell":
            if value is not None and (type(value) is not int or value not in DWELL_STEPS):
                raise Refused("dwell is 30 s to 5 min, in 30 s steps")
            before = doc.get("dwell_s")
            doc.pop("dwell_s", None) if value is None else doc.update(dwell_s=value)
            lib = self._library_dwell()
            shown = (lib if before is None else before, lib if value is None else value)
        elif op == "cameras":
            # The camera switch (geographic spec V0.2, kill switch): off takes every camera capture out of the pool
            # at once (the engine takes one on air off immediately) and stops the refresh worker fetching.
            if value not in ("on", "off"):
                raise Refused("camera feeds are on or off")
            before = doc.get("cameras", self.cameras_default)
            doc["cameras"] = value
            shown = (before, value)
        elif op in ("rotation", "weight"):
            a = self.assets.get(asset or "")
            if a is None:
                raise Refused(f"unknown clip {asset!r}")
            e = entries.setdefault(asset, {})
            if op == "rotation":
                if value not in ("in", "out"):
                    raise Refused("rotation is in or out")
                before = e.get("rotation", "in")
                if value == "out" and before == "in" and a.eligibility(destination, now) is None \
                        and not [i for i, b in self.eligible(destination, now).items() if i != asset and not b.out]:
                    raise Refused("this is the last cleared clip in rotation: put another in first")
                e.pop("rotation", None) if value == "in" else e.update(rotation="out")
            else:
                if type(value) is not int or value not in WEIGHTS:
                    raise Refused("weight is 1, 2 or 3")
                before = e.get("weight", 1)
                e.pop("weight", None) if value == 1 else e.update(weight=value)
            if not e:
                entries.pop(asset)
            shown = (before, value)
        else:
            raise Refused(f"unknown change {op!r}")
        stack = doc.setdefault("undo", [])
        if undo_of is not None and stack and stack[-1]["n"] == undo_of:
            stack.pop()
        if before == value:
            if undo_of is not None:                 # already as it was: just drop the undo entry
                self.rotation.write(doc)
                self.load()
            return {"op": op, "asset": asset, "before": shown[0], "after": shown[1], "unchanged": True}
        log = doc.setdefault("changes", [])
        change = {"n": (log[-1]["n"] + 1) if log else 1, "at": now.isoformat(timespec="seconds"),
                  "actor": (actor or "operator")[:60], "op": op, "asset": asset, "before": shown[0], "after": shown[1],
                  "reason": (reason or "")[:200]}
        if undo_of is not None:
            change["undo_of"] = undo_of
        elif op != "cameras":       # the camera switch is a safety control: Undo never turns camera feeds back on
            stack.append({"n": change["n"], "op": op, "asset": asset, "before": before})
            del stack[:-RotationFile.KEEP_UNDO]
        log.append(change)
        del log[:-RotationFile.KEEP_CHANGES]
        self.rotation.write(doc)
        self.load()
        return change

    def undo(self, actor: str, destination: str = "", now: datetime | None = None) -> dict:
        """Reverse the most recent change not yet undone, through the same checks (so an undo that would empty
        the rotation is refused like any other change)."""
        last = self.undoable()
        if last is None:
            raise Refused("rotation settings unreadable" if self.rotation_error else "nothing to undo")
        return self.edit(last["op"], last["asset"], last["before"], actor, f"undo of change {last['n']}",
                         destination, now, undo_of=last["n"])

    def undoable(self) -> dict | None:
        stack = self.rotation_doc.get("undo") or []
        return stack[-1] if stack else None

    def changes(self, n: int = 20) -> list[dict]:
        return (self.rotation_doc.get("changes") or [])[-n:]

    def _library_dwell(self) -> int:
        try:
            return max(5, int((json.loads(self.path.read_text()).get("programme") or {}).get("dwell_s", DEFAULT_DWELL_S)))
        except (OSError, ValueError, TypeError, AttributeError):
            return DEFAULT_DWELL_S

    def verify(self) -> None:
        """Technical readiness: the file is present and matches its recorded checksum."""
        for a in self.assets.values():
            a.ready, a.problem = False, ""
            if not a.sha256:
                a.problem = "no checksum recorded"
                continue
            try:
                st = a.path.stat()
            except OSError:
                a.problem = "file missing"
                continue
            key = (str(a.path), st.st_mtime, st.st_size)
            digest = self._hash_cache.get(key)
            if digest is None:
                h = hashlib.sha256()
                with a.path.open("rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                digest = self._hash_cache[key] = h.hexdigest()
            if digest != a.sha256:
                a.problem = "checksum mismatch"
                continue
            a.ready = True

    # ------------------------------------------------------------------ queries
    def eligible(self, destination: str, now: datetime) -> dict[str, Asset]:
        return {i: a for i, a in self.assets.items() if a.eligibility(destination, now) is None}

    def resolve(self, item: str, destination: str, now: datetime) -> str:
        """A collection entry as a clip id. "camera:<source>/<camera id>" stands for that camera: its newest capture
        that may air now (approved, not replaced, within its ceiling). A near-live camera gets a new id at every
        refresh, so a curated collection names the camera, not one capture. Anything else is a clip id as it is; an
        entry that resolves to nothing comes back unchanged (and is skipped as not in the library)."""
        if not item.startswith("camera:"):
            return item
        ref = item[len("camera:"):]
        best = None
        for aid, a in self.assets.items():
            c = a.camera
            if c is None or f"{c.get('source')}/{c.get('camera_id')}" != ref or a.eligibility(destination, now) is not None:
                continue
            t = _safe_time(c.get("captured_to"))
            if t is not None and (best is None or t > best[0]):
                best = (t, aid)
        return best[1] if best else item

    def set_external_profiles(self, data: dict[str, dict]) -> None:
        self.external = {" ".join(k.lower().split()): Profile.from_json(v) for k, v in (data or {}).items()}

    def profile_for(self, artist: str | None) -> Profile | None:
        """The library's curated profile, with the artist's own genre tags from the portal added."""
        if not artist:
            return None
        key = " ".join(artist.lower().split())
        own, ext = self.profiles.get(key), self.external.get(key)
        if own and ext:
            return Profile(own.prefer, own.exclude, own.genres | ext.genres, own.energy, own.motion_max)
        return own or ext


class Selector:
    """Chooses the next clip. Keeps its own play history for novelty and repeat avoidance."""

    def __init__(self, library: Library, destination: str, seed: int | None = None):
        self.lib = library
        self.destination = destination
        self.history: list[str] = []
        self.long_history: list[str] = []
        self.cursor: dict[str, int] = {}          # collection id -> next index
        self.rng = random.Random(seed)

    def played(self, asset: str | None) -> None:
        if asset:
            self.history.append(asset)
            del self.history[:-HISTORY]
            self.long_history.append(asset)          # for weighted shares: long enough that counts are not coarse
            del self.long_history[:-LONG_HISTORY]

    # -- curated: follow the collection in order (or shuffled), skipping anything ineligible
    def from_collection(self, cid: str | None, now: datetime, avoid: set[str] = frozenset(),
                        advance: bool = True) -> Selection:
        col = self.lib.collections.get(cid or "")
        if not col:
            return Selection(None, [f"collection {cid!r} not found"], fallback=True)
        items = [self.lib.resolve(i, self.destination, now) for i in col["items"]]     # camera entries: the current capture
        if not items:
            return Selection(None, [f"collection {cid!r} is empty"], fallback=True)
        reasons = []
        if col["shuffle"]:
            pool = [i for i in items if i in self.lib.assets and not self.lib.assets[i].out
                    and self.lib.assets[i].eligibility(self.destination, now) is None]
            fresh = [i for i in pool if i not in self.history[-RECENT:] and i not in avoid] or \
                    [i for i in pool if i not in avoid] or pool
            if not fresh:
                return Selection(None, [f"nothing in {cid!r} is eligible and in rotation"], fallback=True)
            weights = [self.lib.assets[i].weight for i in fresh]
            pick = self.rng.choices(fresh, weights)[0] if max(weights) > 1 else self.rng.choice(fresh)
            return Selection(pick, [f"shuffled from {col['label']}"])
        start = self.cursor.get(cid, 0)
        for step in range(len(items)):
            i = items[(start + step) % len(items)]
            a = self.lib.assets.get(i)
            why = "not in library" if a is None else a.eligibility(self.destination, now)
            if why is None and a.out:
                why = "out of rotation"
            if why is None and i in avoid and len(items) > 1:
                why = "just played"
            if why:
                reasons.append(f"skipped {i}: {why}")
                continue
            if advance:
                self.cursor[cid] = (start + step + 1) % len(items)
            return Selection(i, reasons + [f"next in {col['label']}"])
        return Selection(None, reasons + [f"nothing in {cid!r} is eligible"], fallback=True)

    # -- auto: filter, then rank
    def choose(self, artist: str | None, now: datetime, current: str | None = None,
               avoid: set[str] = frozenset()) -> Selection:
        pool = self.lib.eligible(self.destination, now)
        reasons: list[str] = []
        prof = self.lib.profile_for(artist)
        prog = self.lib.programme
        excluded = (prof.exclude if prof else set()) | prog.exclude
        motion_max = min(prog.motion_max, prof.motion_max if prof else 1.0)
        kept, out = {}, 0
        for i, a in pool.items():
            if a.out:
                out += 1
                continue
            if a.descriptors & excluded:
                continue
            if a.motion > motion_max:
                continue
            if a.artists and (not artist or " ".join(artist.lower().split()) not in a.artists):
                continue                      # another artist's own visuals
            kept[i] = a
        if out:
            reasons.append(f"{out} clip(s) out of rotation")
        if len(kept) + out < len(pool):
            reasons.append(f"{len(pool) - len(kept) - out} eligible clip(s) excluded by profile or motion limit")
        own = {i: a for i, a in kept.items() if artist and a.artists}
        if own:
            kept = own
            reasons.append(f"using {artist}'s approved visuals")
        candidates = {i: a for i, a in kept.items() if i not in avoid and i not in self.history[-RECENT:]} or \
                     {i: a for i, a in kept.items() if i not in avoid} or kept
        if not candidates:
            return self.fallback(now, reasons + ["no eligible clip matches"], avoid)

        w = self.lib.weights
        prefer = (prof.prefer if prof else set()) | prog.prefer
        genres = prof.genres if prof else set()
        energy = prof.energy if prof and prof.energy is not None else prog.energy
        cur = self.lib.assets.get(current or "")
        best_possible = (w["prefer"] * (1.0 if prefer else 0) + w["genre"] * (1.0 if genres else 0)
                         + w["energy"] * (1.0 if energy is not None else 0) + w["novelty"]
                         + w["continuity"] * (1.0 if cur else 0)) or 1.0

        # Weighted pool: "novel" also means behind its share of the last LONG_HISTORY turns (its weight over the
        # pool's total weight), so a 2x clip is due twice as often; repeat avoidance still applies to it. With every
        # weight 1 nothing changes: "novel" stays "not in the last HISTORY turns".
        weighted = any(a.weight > 1 for a in kept.values())
        share = len(self.long_history) / (sum(a.weight for a in kept.values()) or 1)    # turns per unit of weight

        def score(a: Asset) -> tuple[float, list[str]]:
            parts, why = 0.0, []
            if prefer:
                m = a.descriptors & prefer
                parts += w["prefer"] * len(m) / len(prefer)
                if m:
                    why.append("matches " + ", ".join(sorted(m)))
            if genres:
                m = a.genres & genres
                parts += w["genre"] * len(m) / len(genres)
                if m:
                    why.append("genre " + ", ".join(sorted(m)))
            if energy is not None:
                parts += w["energy"] * (1 - min(1.0, abs(a.energy - energy)))
            if a.id not in self.history or (weighted and self.long_history.count(a.id) < share * a.weight):
                parts += w["novelty"]
                why.append("not yet shown" if a.id not in self.history else "behind its weighted share")
            elif a.id in self.history[-RECENT:]:
                pass
            else:
                parts += w["novelty"] * 0.5
            if cur and a.descriptors & cur.descriptors:
                parts += w["continuity"]
            return parts, why

        # Equal scores: a weighted draw (Efraimidis-Spirakis keys), so a clip of weight 2 wins a tie twice as often
        # as a clip of weight 1. With every weight 1 this is the same draw, in the same order, as a plain shuffle.
        ranked = sorted(((score(a), i) for i, a in candidates.items()),
                        key=lambda x: (-x[0][0], -(1.0 - self.rng.random()) ** (1.0 / candidates[x[1]].weight)))
        (top, why), pick = ranked[0]
        if candidates[pick].weight > 1:
            why = why + [f"weighted {candidates[pick].weight}x"]
        confidence = top / best_possible
        if (prefer or genres) and confidence < MIN_CONFIDENCE:
            return self.fallback(now, reasons + [f"low confidence ({confidence:.2f})"], avoid)
        return Selection(pick, reasons + (why or ["best available"]) + [f"score {top:.2f}"], top)

    def fallback(self, now, reasons, avoid=frozenset()) -> Selection:
        sel = self.from_collection(self.lib.default_collection, now, avoid)
        return Selection(sel.asset, reasons + ["default collection: " + "; ".join(sel.reasons)], fallback=True)

    def now(self) -> datetime:
        return datetime.now(timezone.utc)
