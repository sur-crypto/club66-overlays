"""OSC to the Visual Booth (dec18 open items: MIDI/OSC). For TouchOSC, Lemur, Open Stage Control or a VJ program that
sends OSC: messages become the booth's own guarded commands (session, revision and request id, as the page sends).

    pip install python-osc==1.9.3          (the OSC server; the engine does not need it)
    CLUB66_OPERATOR_TOKEN=... python3 vj_osc_bridge.py --booth http://127.0.0.1:8080 [--listen 127.0.0.1:9000]

Addresses (the same controls MIDI may map; nothing else):
  /booth/layer/<1-3>/opacity      0..1        /booth/layer/<n>/speed       0..2
  /booth/layer/<n>/threshold      0..1        /booth/layer/<n>/softness    0..1
  /booth/layer/<n>/enabled        0 or 1      /booth/layer/<n>/source      a source name, or its number
  /booth/layer/<n>/effect         a name or number                /booth/layer/<n>/blend  a name or number
  /booth/tap  /booth/downbeat  /booth/cancel  /booth/nudge <ms, -50..50>  /booth/take [beats] [fade s]  /booth/recall <scene>
Never: Send to programme, Cut to slate, Booth black, Kill, Allow or Reset (the keyboard and MIDI rule). A message for
anything else is refused and logged, and changes nothing.

OSC has no authentication: the bridge listens on 127.0.0.1 unless --allow-network is given, and then only accepts
senders listed with --allow-from. Fader moves are coalesced: at most one edit every 50 ms, the latest values winning.
The operator token is read from the environment and never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer

RANGES = {"opacity": (0.0, 1.0), "speed": (0.0, 2.0), "threshold": (0.0, 1.0), "softness": (0.0, 1.0)}
CHOICES = {"source": "sources", "effect": "effects", "blend": "modes"}
LAYER_KEY = {"blend": "mode"}
BUTTONS = {"tap", "downbeat", "cancel", "nudge", "take", "recall"}
NEVER = {"route", "slate", "black", "kill", "allow", "reset", "reset_black", "reauthorize", "send", "programme"}


class Booth:
    def __init__(self, url: str, token: str):
        self.url, self.token = url.rstrip("/"), token
        self.pending: dict[tuple[int, str], object] = {}
        self.lock = threading.Lock()
        self.log: list[str] = []
        self.edits = 0

    def state(self) -> dict:
        return json.loads(urllib.request.urlopen(self.url + "/state", timeout=3).read())["smart_vj"]

    def send(self, body: dict, st: dict | None = None) -> tuple[int, dict]:
        st = st or self.state()
        body = {**body, "session": st["session"], "expected_revision": st["revision"], "request_id": uuid.uuid4().hex}
        req = urllib.request.Request(self.url + "/vj/command", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def flush(self) -> None:
        """Every pending layer change in one edit, on the booth's current preview; once more on a stale revision."""
        with self.lock:
            changes, self.pending = self.pending, {}
        if not changes:
            return
        for _ in range(2):
            st = self.state()
            layers = json.loads(json.dumps(st["preview"]))
            for (n, key), v in changes.items():
                if n < len(layers):
                    layers[n][key] = v
            code, res = self.send({"op": "edit", "layers": layers}, st)
            if code != 409:
                break
        self.edits += 1
        if code != 200:
            self.say(f"edit refused: {res.get('error') or code}")

    def say(self, text: str) -> None:
        line = time.strftime("%H:%M:%S ") + text
        self.log.append(line)
        print(line, flush=True)


def handler(booth: Booth):
    def on(address: str, *args):
        parts = [p for p in address.strip("/").split("/") if p]
        if len(parts) < 2 or parts[0] != "booth" or any(p in NEVER for p in parts[1:]):
            booth.say(f"refused {address}: not a booth control (programme and safety stay on the screen)")
            return
        if parts[1] == "layer" and len(parts) == 4 and re.fullmatch(r"[1-3]", parts[2]):
            n, what = int(parts[2]) - 1, parts[3]
            if what in RANGES and args and isinstance(args[0], (int, float)):
                lo, hi = RANGES[what]
                with booth.lock:
                    booth.pending[(n, what)] = round(min(hi, max(lo, float(args[0]))), 3)
                return
            if what == "enabled" and args:
                with booth.lock:
                    booth.pending[(n, "enabled")] = bool(float(args[0]) >= 0.5) if isinstance(args[0], (int, float)) else str(args[0]) in ("1", "true", "on")
                return
            if what in CHOICES and args:
                values = booth.state().get(CHOICES[what]) or []
                v = args[0]
                pick = values[int(v)] if isinstance(v, (int, float)) and 0 <= int(v) < len(values) else str(v) if str(v) in values else None
                if pick is None:
                    booth.say(f"refused {address} {v!r}: no such {what}")
                    return
                with booth.lock:
                    booth.pending[(n, LAYER_KEY.get(what, what))] = pick
                return
            booth.say(f"refused {address}: not a layer control")
            return
        if parts[1] in BUTTONS and len(parts) == 2:
            op = parts[1]
            if op == "nudge":
                ms = float(args[0]) if args and isinstance(args[0], (int, float)) else 0
                if not -50 <= ms <= 50 or not ms:
                    booth.say(f"refused {address}: nudge in milliseconds, -50 to 50")
                    return
                body = {"op": "nudge", "ms": ms}
            elif op == "take":
                body = {"op": "take", "beats": int(args[0]) if args else 0, "fade": float(args[1]) if len(args) > 1 else 0}
            elif op == "recall":
                if not args:
                    booth.say(f"refused {address}: which scene?")
                    return
                body = {"op": "recall", "name": str(args[0])}
            else:
                if args and isinstance(args[0], (int, float)) and float(args[0]) == 0:
                    return                                   # a button's release: one press per press
                body = {"op": op}
            booth.flush()                                    # fader values first, so a take carries them
            code, res = booth.send(body)
            booth.say(f"{op}: " + ("accepted" if code == 200 else f"refused ({res.get('error') or code})"))
            return
        booth.say(f"refused {address}: not a booth control")
    return on


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--booth", required=True, help="the engine's address, e.g. http://127.0.0.1:8080")
    ap.add_argument("--listen", default="127.0.0.1:9000", help="where to receive OSC (default 127.0.0.1:9000)")
    ap.add_argument("--allow-network", action="store_true", help="listen beyond this computer (OSC has no password)")
    ap.add_argument("--allow-from", action="append", default=[], help="with --allow-network: a sender's IP address (repeat)")
    a = ap.parse_args(argv)
    token = os.environ.get("CLUB66_OPERATOR_TOKEN", "")
    if not token:
        print("set CLUB66_OPERATOR_TOKEN (the booth needs an operator)", file=sys.stderr)
        return 2
    host, _, port = a.listen.rpartition(":")
    if host not in ("127.0.0.1", "localhost", "::1") and not (a.allow_network and a.allow_from):
        print("refusing to listen beyond this computer without --allow-network and --allow-from <sender IP>", file=sys.stderr)
        return 2
    booth = Booth(a.booth, token)
    d = Dispatcher()
    d.set_default_handler(handler(booth))
    server = ThreadingOSCUDPServer((host, int(port)), d)
    if a.allow_network:
        allowed = set(a.allow_from)
        base_verify = server.verify_request
        server.verify_request = lambda request, client_address: client_address[0] in allowed and base_verify(request, client_address)

    def pump():
        while True:
            time.sleep(0.05)
            try:
                booth.flush()
            except Exception as e:                                       # noqa: BLE001 - keep listening
                booth.say(f"booth unreachable: {str(e)[:80]}")
    threading.Thread(target=pump, daemon=True).start()
    booth.say(f"listening for OSC on {host}:{port}; booth {booth.url}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
