"""Broadcast archive (Visual Programming addendum 08): preserve what aired, segmented later by set.

When an operator turns the archive on (only with the director's permission for the show), the
engine records exactly what viewers received (after the safety delay and any dumps) to a private
file, and logs engine-confirmed events beside it: takes, artist names, visuals, kills, dumps,
stops. tools/archive_cut.py later cuts per-set files from these, only for artists who gave
archive permission. Nothing here publishes anything.

Timing: the log's file times are where each event appears in the recording: events happen at the
programme (before the delay), and the recording starts with the first tag that reached it.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from gi.repository import Gst

from .delay import VIDEO, headers_from_caps, tag_info, with_ts


class Archive:
    def __init__(self, directory: Path, delay_s: float):
        self.dir = Path(directory)
        self.delay_s = delay_s
        self.lock = threading.Lock()
        self.caps = None
        self.file = None
        self.log = None
        self.path: Path | None = None
        self.base_ts: int | None = None          # first written tag's timestamp (file starts at 0)
        self.t0: float | None = None             # programme time (monotonic) of the file's start
        self.started_wall: float | None = None
        self.bytes = 0

    @property
    def on(self) -> bool:
        return self.file is not None

    def set_caps(self, caps) -> None:
        if self.caps is None:
            self.caps = caps

    def start(self) -> Path:
        with self.lock:
            if self.file is not None:
                return self.path
            self.dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
            self.path = self.dir / f"programme-{stamp}.flv"
            self.file = self.path.open("wb")
            self.log = (self.dir / f"programme-{stamp}.segments.jsonl").open("a")
            self.base_ts, self.t0, self.started_wall, self.bytes = None, None, time.time(), 0
            # FLV file header (video + audio), then the stream's codec headers, then a keyframe.
            self.file.write(b"FLV\x01\x05\x00\x00\x00\x09\x00\x00\x00\x00")
            self._pending_headers = True
        self._log({"event": "archive_start", "file": self.path.name})
        return self.path

    def stop(self) -> None:
        self._log({"event": "archive_stop"})
        with self.lock:
            f, lg, self.file, self.log = self.file, self.log, None, None
        if f:
            f.close()
        if lg:
            lg.close()

    # Called from the output stage (delay thread or programme streaming thread).
    def push_bytes(self, data: bytes, header: bool) -> None:
        if self.file is None or header:
            return
        ti = tag_info(data)
        if not ti:
            return
        with self.lock:
            if self.file is None:
                return
            if self.base_ts is None:
                if not (ti["type"] == VIDEO and ti["key"]):
                    return                                     # start at a keyframe
                self.base_ts = ti["ts"]
                self.t0 = time.monotonic() - self.delay_s      # this tag left the programme delay_s ago
                if self._pending_headers:
                    for h in headers_from_caps(self.caps):
                        self._write(with_ts(h, 0))
                    self._pending_headers = False
            self._write(with_ts(data, ti["ts"] - self.base_ts))

    def _write(self, data: bytes) -> None:
        self.file.write(data)
        self.bytes += len(data)

    def event(self, rec: dict) -> None:
        """An engine-confirmed event, with where it falls in the recording."""
        if self.file is not None:
            self._log(rec)

    def _log(self, rec: dict) -> None:
        if self.log is None:
            return
        now = time.monotonic()
        rec = {"wall": round(time.time(), 3),
               "file_s": round(now - self.t0, 3) if self.t0 is not None else 0.0, **rec}
        with self.lock:
            if self.log is not None:
                self.log.write(json.dumps(rec) + "\n")
                self.log.flush()

    def status(self) -> dict:
        return {"on": self.on, "file": self.path.name if self.path and self.on else None,
                "since": self.started_wall if self.on else None, "bytes": self.bytes if self.on else None,
                "dir": str(self.dir)}
