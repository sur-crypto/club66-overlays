"""OSC to the Visual Booth (dec18 open items: MIDI/OSC). For TouchOSC, Lemur, Open Stage Control or a VJ program that
sends OSC: messages become the booth's own guarded commands (session, revision and request id, as the page sends).

    pip install python-osc==1.9.3          (the OSC server; the engine does not need it)
    CLUB66_OPERATOR_TOKEN=... python3 vj_osc_bridge.py --booth http://127.0.0.1:8080 [--listen 127.0.0.1:9000]

Addresses (the same controls MIDI may map; nothing else):
  /booth/layer/<1-3>/opacity      0..1        /booth/layer/<n>/speed       0..2
  /booth/layer/<n>/threshold      0..1        /booth/layer/<n>/softness    0..1
  /booth/layer/<n>/enabled        0 or 1      /booth/layer/<n>/source      a source name, or its number
  /booth/layer/<n>/effect         a name or number                /booth/layer/<n>/blend  a name or number
  /booth/tap  /booth/downbeat  /booth/cancel  /booth/nudge <ms, -50..50>  /booth/recall <scene>
  /booth/take <beats> <fade s>   two values: when (0 = now, 1/2/4/8/16... beats) and the dissolve in seconds
  /booth/take [1]                a button: its press takes with --take-beats and --take-fade (default: next beat, cut);
                                 its release (0) does nothing. One take per press.
Never: Send to programme, Cut to slate, Booth black, Kill, Allow or Reset (the keyboard and MIDI rule). A message for
anything else is refused and logged, and changes nothing.

OSC has no authentication: the bridge listens on 127.0.0.1 unless --allow-network is given, and then only accepts
senders whose address is in --allow-from (an IP address or a range such as 192.168.1.0/24; refused senders are logged,
once a minute each). UDP sender addresses can be forged by any machine on that network: use it only on one you trust.
Fader moves are coalesced: at most one edit every 50 ms, the latest values winning; a failed edit keeps them for the next.
Buttons are limited to 10 a second each. The engine logs these commands as from the OSC bridge. The operator token is
read from the environment and never printed.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import math
import os
import re
import socket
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
    def __init__(self, url: str, token: str, take_beats: int = 1, take_fade: float = 0.0):
        self.url, self.token = url.rstrip("/"), token
        self.take_beats, self.take_fade = take_beats, take_fade
        self.pending: dict[tuple[int, str], object] = {}
        self.lock = threading.Lock()
        self.send_lock = threading.Lock()          # one request at a time: the pump and buttons no longer race (409s)
        self.log: list[str] = []
        self.edits = 0
        self._st, self._st_at = None, 0.0
        self._pressed: dict[str, float] = {}

    def state(self, fresh: bool = True) -> dict:
        """The booth's state; for choices a copy up to 0.25 s old (a fader mapped to /source no longer floods)."""
        if not fresh and self._st is not None and time.monotonic() - self._st_at < 0.25:
            return self._st
        self._st = json.loads(urllib.request.urlopen(self.url + "/state", timeout=3).read())["smart_vj"]
        self._st_at = time.monotonic()
        return self._st

    def send(self, body: dict, st: dict | None = None) -> tuple[int, dict]:
        st = st or self.state()
        body = {**body, "session": st["session"], "expected_revision": st["revision"], "request_id": uuid.uuid4().hex,
                "via": "osc"}
        req = urllib.request.Request(self.url + "/vj/command", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:                     # not JSON (a proxy's error page): the code says enough
                return e.code, {}

    def command(self, body: dict) -> tuple[int, dict]:
        with self.send_lock:
            return self.send(body)

    def press_ok(self, op: str) -> bool:
        """At most 10 presses a second for each button."""
        now = time.monotonic()
        if now - self._pressed.get(op, 0.0) < 0.1:
            return False
        self._pressed[op] = now
        return True

    def flush(self) -> None:
        """Every pending layer change in one edit, on the booth's current preview; once more on a stale revision. A
        failed edit puts its values back (newer ones win), so a fader move is not lost to a busy or unreachable engine."""
        with self.send_lock:
            with self.lock:
                changes, self.pending = self.pending, {}
            if not changes:
                return
            try:
                for _ in range(2):
                    st = self.state()
                    layers = json.loads(json.dumps(st["preview"]))
                    gl = (st.get("renderer") or {}).get("kind") == "gl"
                    for (n, key), v in changes.items():
                        if n >= len(layers):
                            continue
                        if key == "speed" and gl and str(layers[n].get("source", "")).startswith("clip:"):
                            continue                   # clips play at 1x in the GL booth: this value alone is left out
                        layers[n][key] = v
                    code, res = self.send({"op": "edit", "layers": layers}, st)
                    if code != 409:
                        break
            except Exception:
                with self.lock:
                    self.pending = {**changes, **self.pending}
                raise
            self.edits += 1
            if code != 200:
                if code >= 500 or code == 409:
                    with self.lock:
                        self.pending = {**changes, **self.pending}
                self.say(f"edit refused: {res.get('error') or code}")

    def say(self, text: str) -> None:
        line = time.strftime("%H:%M:%S ") + text
        self.log.append(line)
        print(line, flush=True)


def number(v) -> float | None:
    """A finite number, or None (NaN, infinity, a word)."""
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def handler(booth: Booth):
    def on(address: str, *args):
        """Never raises: anything wrong with a message (or an unreachable engine) is refused, with a log line."""
        try:
            handle(address, *args)
        except Exception as e:                                           # noqa: BLE001 - keep listening
            booth.say(f"refused {address}: {type(e).__name__}: {str(e)[:80]}")

    def handle(address: str, *args):
        parts = [p for p in address.strip("/").split("/") if p]
        if len(parts) < 2 or parts[0] != "booth" or any(p in NEVER for p in parts[1:]):
            booth.say(f"refused {address}: not a booth control (programme and safety stay on the screen)")
            return
        if parts[1] == "layer" and len(parts) == 4 and re.fullmatch(r"[1-3]", parts[2]):
            n, what = int(parts[2]) - 1, parts[3]
            if what in RANGES and args:
                x = number(args[0])
                if x is None:
                    booth.say(f"refused {address} {args[0]!r}: a number")
                    return
                lo, hi = RANGES[what]
                with booth.lock:
                    booth.pending[(n, what)] = round(min(hi, max(lo, x)), 3)
                return
            if what == "enabled" and args:
                x = number(args[0])
                with booth.lock:
                    booth.pending[(n, "enabled")] = x >= 0.5 if x is not None else str(args[0]) in ("1", "true", "on")
                return
            if what in CHOICES and args:
                values = booth.state(fresh=False).get(CHOICES[what]) or []
                v, x = args[0], number(args[0])
                pick = values[int(x)] if x is not None and 0 <= int(x) < len(values) else str(v) if str(v) in values else None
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
                ms = number(args[0]) if args else None
                if ms is None or not -50 <= ms <= 50 or not ms:
                    booth.say(f"refused {address}: nudge in milliseconds, -50 to 50")
                    return
                body = {"op": "nudge", "ms": ms}
            elif op == "take":
                # A button sends one value: 1 on press, 0 on release. Before, the release was sent as a second take
                # (beats 0): a next-beat take became an instant cut (desktop review, 26 Dec).
                if len(args) >= 2:
                    beats, fade = number(args[0]), number(args[1])
                    if beats is None or fade is None or beats < 0 or fade < 0:
                        booth.say(f"refused {address}: take <beats> <fade seconds>")
                        return
                    body = {"op": "take", "beats": int(beats), "fade": fade}
                else:
                    if args and number(args[0]) == 0:
                        return                               # the button's release
                    body = {"op": "take", "beats": booth.take_beats, "fade": booth.take_fade}
            elif op == "recall":
                if not args:
                    booth.say(f"refused {address}: which scene?")
                    return
                body = {"op": "recall", "name": str(args[0])}
            else:
                if args and number(args[0]) == 0:
                    return                                   # a button's release: one press per press
                body = {"op": op}
            if not booth.press_ok(op):
                booth.say(f"refused {address}: too fast (10 a second at most)")
                return
            booth.flush()                                    # fader values first, so a take carries them
            code, res = booth.command(body)
            booth.say(f"{op}: " + ("accepted" if code == 200 else f"refused ({res.get('error') or code})"))
            return
        booth.say(f"refused {address}: not a booth control")
    return on


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--booth", required=True, help="the engine's address, e.g. http://127.0.0.1:8080")
    ap.add_argument("--listen", default="127.0.0.1:9000", help="where to receive OSC (default 127.0.0.1:9000)")
    ap.add_argument("--allow-network", action="store_true", help="listen beyond this computer (OSC has no password)")
    ap.add_argument("--allow-from", action="append", default=[],
                    help="with --allow-network: a sender's IP address or range, e.g. 192.168.1.20 or 192.168.1.0/24 (repeat)")
    ap.add_argument("--take-beats", type=int, default=1, help="a take button's launch: beats (0 = now; default 1, the next beat)")
    ap.add_argument("--take-fade", type=float, default=0.0, help="a take button's dissolve in seconds (default 0, a cut)")
    a = ap.parse_args(argv)
    token = os.environ.get("CLUB66_OPERATOR_TOKEN", "")
    if not token:
        print("set CLUB66_OPERATOR_TOKEN (the booth needs an operator)", file=sys.stderr)
        return 2
    host, _, port = a.listen.rpartition(":")
    host = host.strip("[]")
    try:
        nets = [ipaddress.ip_network(x, strict=False) for x in a.allow_from]
    except ValueError as e:
        print(f"--allow-from takes IP addresses or ranges, not names: {e}", file=sys.stderr)
        return 2
    if a.allow_network and not nets:
        print("--allow-network needs at least one --allow-from <sender IP or range>", file=sys.stderr)
        return 2
    if host not in ("127.0.0.1", "localhost", "::1") and not a.allow_network:
        print("refusing to listen beyond this computer without --allow-network and --allow-from <sender IP>", file=sys.stderr)
        return 2
    booth = Booth(a.booth, token, a.take_beats, a.take_fade)
    d = Dispatcher()
    d.set_default_handler(handler(booth))
    server_cls = ThreadingOSCUDPServer
    if ":" in host:                                                    # an IPv6 address such as ::1
        server_cls = type("OSCUDPServer6", (ThreadingOSCUDPServer,), {"address_family": socket.AF_INET6})
    server = server_cls((host, int(port)), d)
    if nets:
        refused_at: dict[str, float] = {}
        base_verify = server.verify_request

        def verify(request, client_address):
            ip = ipaddress.ip_address(client_address[0].split("%")[0])
            if getattr(ip, "ipv4_mapped", None):
                ip = ip.ipv4_mapped
            if any(ip in n for n in nets):
                return base_verify(request, client_address)
            if time.monotonic() - refused_at.get(str(ip), -60.0) >= 60:  # once a minute per sender
                refused_at[str(ip)] = time.monotonic()
                booth.say(f"refused a sender not in --allow-from: {ip}")
            return False
        server.verify_request = verify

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
