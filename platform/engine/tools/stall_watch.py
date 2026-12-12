"""Watch a running engine for a stall and capture where it is stuck (11 Dec investigation; Sophia: required before
Wednesday). Read-only apart from one diagnostic signal; never restarts or stops anything.

    python3 tools/stall_watch.py --pid <engine pid> [--url http://127.0.0.1:8700/state] [--out DIR] [--stall-s 10]

Polls /state once a second (2 s timeout). When the engine has not answered for --stall-s seconds it:
  1. saves the C stacks of every thread (gdb, if installed) to DIR/gdb-<time>.txt,
  2. sends SIGUSR1: the engine (VJ branch and later) writes every Python thread's stack to its own log,
  3. notes the stall in DIR/watch.log, then keeps watching (one capture per stall).
At the end (Ctrl-C or --seconds) it prints the longest gap and the number of stalls.
"""
from __future__ import annotations

import argparse
import os
import signal
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pid", type=int, required=True)
    p.add_argument("--url", default="http://127.0.0.1:8700/state")
    p.add_argument("--out", default="stall-watch")
    p.add_argument("--stall-s", type=float, default=10.0)
    p.add_argument("--seconds", type=float, default=0.0, help="stop after this long (0: until Ctrl-C)")
    a = p.parse_args(argv)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    log = (out / "watch.log").open("a")
    def note(msg):
        line = time.strftime("%Y-%m-%dT%H:%M:%S") + " " + msg
        print(line, flush=True); log.write(line + "\n"); log.flush()
    note(f"watching pid {a.pid} at {a.url}, stall after {a.stall_s:.0f} s")
    start = last_ok = time.monotonic()
    longest, stalls, captured = 0.0, 0, False
    try:
        while not a.seconds or time.monotonic() - start < a.seconds:
            try:
                os.kill(a.pid, 0)
            except ProcessLookupError:
                note("engine process is gone"); break
            t = time.monotonic()
            try:
                with urllib.request.urlopen(a.url, timeout=2) as r:
                    r.read()
                gap = t - last_ok
                if captured:
                    note(f"answering again after {gap:.1f} s")
                last_ok, captured = time.monotonic(), False
            except Exception as e:                       # refused, timed out, reset: all count as not answering
                gap = time.monotonic() - last_ok
                if gap >= a.stall_s and not captured:
                    stalls += 1; captured = True
                    stamp = time.strftime("%Y%m%dT%H%M%S")
                    note(f"STALL {stalls}: no answer for {gap:.1f} s ({type(e).__name__}); capturing stacks")
                    if shutil.which("gdb"):
                        with (out / f"gdb-{stamp}.txt").open("w") as fh:
                            subprocess.run(["gdb", "-p", str(a.pid), "-batch", "-ex", "thread apply all bt 40"],
                                           stdout=fh, stderr=subprocess.STDOUT, timeout=120)
                        note(f"  C stacks: {out / f'gdb-{stamp}.txt'}")
                    else:
                        note("  gdb not installed: no C stacks")
                    os.kill(a.pid, signal.SIGUSR1)
                    note("  SIGUSR1 sent: Python stacks are in the engine's log")
            longest = max(longest, time.monotonic() - last_ok)
            time.sleep(max(0.0, 1.0 - (time.monotonic() - t)))
    except KeyboardInterrupt:
        pass
    note(f"done: longest gap {longest:.1f} s, stalls {stalls}")
    return 1 if stalls else 0


if __name__ == "__main__":
    raise SystemExit(main())
