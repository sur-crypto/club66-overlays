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

Rules:
- Eligibility first, always: approved, technically ready (file present, checksum
  matches), photosensitive-safe, cleared for live use on this destination and not
  expired. Unknown or missing rights fail closed. Nothing outside the pool plays.
- Then operator locks (handled by the engine state), artist exclusions, the
  programme's prohibited categories and motion limits.
- Approved artist-specific visuals take precedence for that artist.
- Then rank by artist preferences, genre/style tags, energy, novelty, recency and
  continuity, with configurable weights. Every choice records its reasons.
- Low confidence or no match falls back to the default collection.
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
    """The measured flash rate of a library entry: its number if recorded, else read from the measurement text."""
    v = entry.get("flashes_per_s")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
        return float(v)
    m = _FLASH_RE.search(str(entry.get("photosensitive_check") or ""))
    return float(m.group(1)) if m else None


def flash_reason(safe: bool, rate: float | None, policy: str) -> str | None:
    """Why the flash rules stop a clip, or None. "warn" relaxes only the flash limit (D-016)."""
    if safe:
        return None
    if policy == "warn":
        if rate is None:
            return "no flash measurement recorded"
        if rate >= FLASH_LIMIT:
            return None
    return "not cleared as photosensitive-safe"


def approvable(entry: dict, policy: str) -> bool:
    return flash_reason(entry.get("photosensitive_safe") is True, flashes_per_s(entry), policy) is None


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


def _tags(xs) -> set[str]:
    return {" ".join(str(x).lower().split()) for x in (xs or []) if str(x).strip()}


def _parse_time(v) -> datetime | None:
    if not v:
        return None
    t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"time without zone: {v}")
    return t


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
    flash_policy: str = "block"    # set by the library: "warn" lets a measured flashing clip play (Director, 20 Dec)
    flashes_per_s: float | None = None   # measured rate (None: never measured)

    def eligibility(self, destination: str, now: datetime) -> str | None:
        """None if the asset may go on air on this destination now; otherwise the reason it may not."""
        if not self.approved:
            return "not approved"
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

    def public(self) -> dict:
        return {"id": self.id, "title": self.title, "creator": self.creator, "credit": self.credit,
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


class Library:
    def __init__(self, path: Path | None, flash_policy: str = "block"):
        if flash_policy not in ("warn", "block"):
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
        self._hash_cache: dict[tuple[str, float, int], str] = {}
        self.load()

    # ------------------------------------------------------------------ loading
    def changed(self) -> bool:
        if not self.path:
            return False
        try:
            return self.path.stat().st_mtime != self.mtime
        except OSError:
            return self.mtime is not None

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
                    flash_policy=self.flash_policy, flashes_per_s=flashes_per_s(a))
            self.collections = {cid: {"label": c.get("label", cid), "items": [i for i in c.get("items", [])],
                                      "shuffle": bool(c.get("shuffle"))}
                                for cid, c in doc.get("collections", {}).items()}
            prog = doc.get("programme") or {}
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
        self.verify()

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
        self.cursor: dict[str, int] = {}          # collection id -> next index
        self.rng = random.Random(seed)

    def played(self, asset: str | None) -> None:
        if asset:
            self.history.append(asset)
            del self.history[:-50]

    # -- curated: follow the collection in order (or shuffled), skipping anything ineligible
    def from_collection(self, cid: str | None, now: datetime, avoid: set[str] = frozenset(),
                        advance: bool = True) -> Selection:
        col = self.lib.collections.get(cid or "")
        if not col:
            return Selection(None, [f"collection {cid!r} not found"], fallback=True)
        items = list(col["items"])
        if not items:
            return Selection(None, [f"collection {cid!r} is empty"], fallback=True)
        reasons = []
        if col["shuffle"]:
            pool = [i for i in items if i in self.lib.assets
                    and self.lib.assets[i].eligibility(self.destination, now) is None]
            fresh = [i for i in pool if i not in self.history[-RECENT:] and i not in avoid] or \
                    [i for i in pool if i not in avoid] or pool
            if not fresh:
                return Selection(None, [f"nothing in {cid!r} is eligible"], fallback=True)
            pick = self.rng.choice(fresh)
            return Selection(pick, [f"shuffled from {col['label']}"])
        start = self.cursor.get(cid, 0)
        for step in range(len(items)):
            i = items[(start + step) % len(items)]
            a = self.lib.assets.get(i)
            why = "not in library" if a is None else a.eligibility(self.destination, now)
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
        kept = {}
        for i, a in pool.items():
            if a.descriptors & excluded:
                continue
            if a.motion > motion_max:
                continue
            if a.artists and (not artist or " ".join(artist.lower().split()) not in a.artists):
                continue                      # another artist's own visuals
            kept[i] = a
        if len(kept) < len(pool):
            reasons.append(f"{len(pool) - len(kept)} eligible clip(s) excluded by profile or motion limit")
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
            if a.id not in self.history:
                parts += w["novelty"]
                why.append("not yet shown")
            elif a.id in self.history[-RECENT:]:
                pass
            else:
                parts += w["novelty"] * 0.5
            if cur and a.descriptors & cur.descriptors:
                parts += w["continuity"]
            return parts, why

        ranked = sorted(((score(a), i) for i, a in candidates.items()),
                        key=lambda x: (-x[0][0], self.rng.random()))
        (top, why), pick = ranked[0]
        confidence = top / best_possible
        if (prefer or genres) and confidence < MIN_CONFIDENCE:
            return self.fallback(now, reasons + [f"low confidence ({confidence:.2f})"], avoid)
        return Selection(pick, reasons + (why or ["best available"]) + [f"score {top:.2f}"], top)

    def fallback(self, now, reasons, avoid=frozenset()) -> Selection:
        sel = self.from_collection(self.lib.default_collection, now, avoid)
        return Selection(sel.asset, reasons + ["default collection: " + "; ".join(sel.reasons)], fallback=True)

    def now(self) -> datetime:
        return datetime.now(timezone.utc)
