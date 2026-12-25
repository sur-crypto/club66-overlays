"""Independent music and visual timelines, executed by the engine (VJ scheduling addendum 02, 05).

The portal sends the programme: slots on two lanes against one UTC clock. Every half second the engine
works out what each lane should have now and changes only what differs, so boundaries are idempotent
and a restart lands in the right state without repeating anything (VJ-09).

- Music lane: the programme sound (and the artist's name for their card).
- Visual lane: the picture. visual:auto and visual:collection:<id> run the visual player in that mode;
  any other source (a live VJ input, station:loop, a recorded file) is taken as the picture.
- No visual slot: the picture follows the music source if it has one (the artist's camera), otherwise
  CLUB66's automatic visuals (approved continuity).

Priority (addendum 05): safety and destination rules, then an operator's manual lock (engine in
MANUAL, or the visuals held in Manual mode by an operator), then the schedule. A music boundary never
changes a scheduled picture; a visual boundary never touches the sound.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("club66.timeline")


def _ts(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()


FORMATS = {"local_live", "remote_live", "exclusive_recorded", "archive_recorded"}


class Timeline:
    def __init__(self, state_dir: Path | None = None):
        self.slots: list[dict] = []
        self.path = state_dir / "timeline.json" if state_dir else None
        self.applied: dict[str, str | None] = {"music": None, "visual": None}   # slot key last carried out per lane
        # Separate observed selection acknowledgement from attempted/idempotent slot keys.
        self.confirmed: dict[str, str | None] = {"music": None, "visual": None}
        self.held: dict[str, str] = {}
        # A refused slot is not retried, so its reason stands while that slot is the one applied: lane -> (key, why).
        # held is rebuilt from it every tick (it used to last the one tick of the refusal, ~0.5 s: review, 24 Dec).
        self.refused: dict[str, tuple[str, str]] = {}
        if self.path and self.path.exists():                 # a portal outage must not stop a planned show
            try:
                self.slots = json.loads(self.path.read_text())
            except (OSError, ValueError):
                self.slots = []

    def update(self, slots: list[dict]) -> None:
        clean = []
        for s in slots or []:
            try:
                clean.append({"id": str(s["id"]), "lane": s["lane"], "start": _ts(s["start"]), "end": _ts(s["end"]),
                              "source": str(s["source"]), "rev": int(s.get("rev", 1)), "name": s.get("name"),
                              "credit": (str(s["credit"])[:80] if s.get("credit") else None),
                              "format": s.get("format") if s.get("format") in FORMATS else None})
            except (KeyError, ValueError, TypeError):
                continue
        self.slots = sorted(clean, key=lambda x: x["start"])
        if self.path:
            try:
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.slots))
                tmp.replace(self.path)
            except OSError:
                pass

    def current(self, lane: str, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        return next((s for s in self.slots if s["lane"] == lane and s["start"] <= now < s["end"]), None)

    def status(self) -> dict:
        now = time.time()
        out = {}
        for lane in ("music", "visual"):
            cur = self.current(lane, now)
            nxt = next((s for s in self.slots if s["lane"] == lane and s["start"] > now), None)
            out[lane] = {"current": cur and {k: cur.get(k) for k in ("id", "source", "name", "start", "end", "credit", "rev")},
                         "next": nxt and {k: nxt[k] for k in ("id", "source", "name", "start", "end")},
                         "applied": self.applied.get(lane), "confirmed": self.confirmed.get(lane), "held": self.held.get(lane),
                         # What the operator's programme clock draws: 30 minutes back, 2 hours ahead.
                         "window": [{k: x.get(k) for k in ("id", "name", "source", "start", "end", "credit")}
                                    for x in self.slots if x["lane"] == lane and x["end"] > now - 1800 and x["start"] < now + 7200]}
        out["now"] = now                     # the engine's clock is the programme clock
        return out
