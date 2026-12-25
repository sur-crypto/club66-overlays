"""Engine <-> Artist Sync link: per-artist ingest access and green-room telemetry (spec 04, 07).

Access: with a portal link configured, the SRT listeners only accept a caller whose stream ID
is currently allowed for that input. The portal issues each confirmed live artist their own
stream ID and sends the engine only its SHA-256 and an expiry, never the ID itself. Allowed
IDs are saved locally, so a portal outage never interrupts an artist who is already allowed
(spec: a portal outage must not interrupt healthy transmission); expiry is enforced by the
engine's own clock. When an ID is withdrawn or expires, that artist's connection is dropped.

Telemetry: every couple of seconds the engine posts what it receives from each live input
(signal ages, sound level, picture size, SRT link figures) and what is on air, so the artist's
green room shows engine truth, not a guess. The reply carries the current allowed IDs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

log = logging.getLogger("club66.link")


def digest(stream_id: str) -> str:
    return hashlib.sha256(stream_id.encode()).hexdigest()


MIX_FRESH_S = 30.0          # the portal reports every 2 s: 30 s without it and mixing permissions lapse


class IngestGate:
    """Which stream IDs (by hash) may connect to which input, until when."""

    def __init__(self, state_dir: Path | None = None):
        self.grants: dict[str, list[tuple[str, float, float]]] = {}      # input -> [(sha256, from, until)]
        self.connected: dict[str, str] = {}          # input -> hash of the caller it accepted
        self.names: dict[str, str] = {}              # hash -> artist's stage name (from the portal)
        # The guest's own permission to mix their picture in the Visual Booth (portal db/031), per (input, hash).
        # Held in memory only and only while the portal keeps confirming it: never from the saved grants, so after a
        # restart, or with the portal silent for MIX_FRESH_S, nobody's picture is mixed (fail closed; a withdrawal
        # can never be missed).
        self.mix: set[tuple[str, str]] = set()
        self.mix_at = 0.0                             # monotonic time of the portal's last grants
        self.busy = lambda sid: False                 # set by the engine: the connected caller is still sending
        self.rejections: dict[str, int] = {}
        self._last_log: dict[str, float] = {}
        self.path = state_dir / "ingest-grants.json" if state_dir else None
        if self.path and self.path.exists():
            try:
                self.grants = {k: [tuple(x) for x in v if len(x) == 3] for k, v in json.loads(self.path.read_text()).items()}
                log.info("loaded saved ingest grants for %s", ", ".join(sorted(self.grants)) or "no inputs")
            except (OSError, ValueError):
                self.grants = {}

    def allowed(self, sid: str, stream_id: str | None) -> bool:
        if not stream_id:
            return False
        return self.hash_allowed(sid, digest(stream_id))

    def hash_allowed(self, sid: str, h: str) -> bool:
        now = time.time()
        return any(h == g and start <= now < until for g, start, until in self.grants.get(sid, ()))

    # Called on SRT's own thread for every connection attempt.
    def on_connecting(self, sid: str, stream_id: str | None) -> bool:
        ok = self.allowed(sid, stream_id)
        held = self.connected.get(sid)
        if ok and held and held != digest(stream_id) and self.busy(sid):
            # Another guest is still sending on this input: never take over its identity (credit, permission, card).
            now = time.time()
            if now - self._last_log.get(sid, 0) > 30:
                self._last_log[sid] = now
                log.warning("%s: refused a second guest's code while the connected one is still sending", sid)
            return False
        if ok:
            self.connected[sid] = digest(stream_id)
            log.info("%s: artist connected (code %s…)", sid, self.connected[sid][:6])
        else:
            self.rejections[sid] = self.rejections.get(sid, 0) + 1
            now = time.time()
            if now - self._last_log.get(sid, 0) > 30:          # a refused encoder retries many times a second
                self._last_log[sid] = now
                log.warning("%s: refused a connection with a code that is not allowed now (%d so far)", sid,
                            self.rejections[sid])
        return ok

    def update(self, grants: dict[str, list[dict]]) -> None:
        self.grants = {sid: [(g["sha256"], float(g.get("from", 0)), float(g["until"])) for g in v]
                       for sid, v in grants.items()}
        self.names = {g["sha256"]: g["name"] for v in grants.values() for g in v if g.get("name")}
        self.mix = {(sid, g["sha256"]) for sid, v in grants.items() for g in v if g.get("mix") is True}
        self.mix_at = time.monotonic()
        if self.path:
            try:
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.grants))
                tmp.replace(self.path)
            except OSError as e:
                log.warning("could not save ingest grants: %s", e)

    def mix_problem(self, sid: str) -> str | None:
        """Why the picture on `sid` may not be mixed now, or None: connected with a code allowed now, the guest's
        permission on that grant, and confirmed by the portal within MIX_FRESH_S."""
        h = self.connected.get(sid)
        if not h or not self.hash_allowed(sid, h):
            return "no guest connected"
        if time.monotonic() - self.mix_at > MIX_FRESH_S:
            return "the portal has not confirmed the guest's permission lately"
        if (sid, h) not in self.mix:
            return f"{self.names.get(h) or 'the guest'} has not allowed mixing"
        return None

    def name_for(self, sid: str) -> str | None:
        h = self.connected.get(sid)
        return self.names.get(h) if h else None

    def to_drop(self) -> list[str]:
        """Inputs whose connected caller is no longer allowed (withdrawn or expired)."""
        return [sid for sid, h in list(self.connected.items()) if not self.hash_allowed(sid, h)]


class PortalLink(threading.Thread):
    """Posts telemetry to the portal and applies the allowed IDs it returns."""

    def __init__(self, url: str, token: str, telemetry, apply, interval: float = 2.0):
        super().__init__(daemon=True, name="portal-link")
        self.url = url.rstrip("/") + "/engine/telemetry"
        self.token, self.telemetry, self.apply, self.interval = token, telemetry, apply, interval
        self.ok_at = 0.0
        self.error = ""
        self._stop = threading.Event()

    def run(self):
        last_err_log = 0.0
        while not self._stop.is_set():
            try:
                body = json.dumps(self.telemetry()).encode()
                req = urllib.request.Request(self.url, data=body, method="POST", headers={
                    "Authorization": "Bearer " + self.token, "Content-Type": "application/json",
                    "User-Agent": "club66-engine"})
                with urllib.request.urlopen(req, timeout=5) as r:
                    reply = json.loads(r.read())
                self.apply(reply.get("grants", {}), reply)
                self.ok_at, self.error = time.time(), ""
            except (urllib.error.URLError, OSError, ValueError) as e:
                self.error = str(e)[:200]
                if time.time() - last_err_log > 60:
                    last_err_log = time.time()
                    log.warning("portal link: %s (keeping the last allowed codes)", self.error)
            self._stop.wait(self.interval)

    def stop(self):
        self._stop.set()

    def status(self) -> dict:
        return {"connected": bool(self.ok_at) and time.time() - self.ok_at < 10, "error": self.error,
                "last_ok_s": round(time.time() - self.ok_at, 1) if self.ok_at else None}
