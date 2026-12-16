#!/usr/bin/python3
"""Rehearsal test sender for R04 (dropped picture) and R05 (dropped sound): a synthetic SRT encoder (test pattern
and a 440 Hz tone, like tools/live_check.py) whose picture and sound can each be stopped and restarted while the
SRT connection stays up. Synthetic content only.

    /usr/bin/python3 platform/tools/fault_sender.py 'srt://HOST:PORT?streamid=...&passphrase=...&pbkeylen=16'

Commands on stdin, one per line: picture off | picture on | sound off | sound on | quit.
Every command and pipeline event is printed with a UTC timestamp, for the evidence record (last valid signal time).
The SRT URL carries the green-room passphrase: it is never printed.
"""
import datetime
import sys
import threading

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")


def main():
    if len(sys.argv) != 2 or not sys.argv[1].startswith("srt://"):
        sys.exit(__doc__)
    Gst.init(None)
    uri = sys.argv[1].replace('"', "")
    p = Gst.parse_launch(
        "videotestsrc is-live=true pattern=smpte ! video/x-raw,width=1280,height=720,framerate=30/1 ! "
        "clockoverlay halignment=right valignment=bottom font-desc=\"Sans 28\" ! valve name=pic drop=false ! "
        "x264enc tune=zerolatency speed-preset=veryfast bitrate=2500 key-int-max=30 ! h264parse config-interval=-1 ! "
        "queue ! mux. "
        "audiotestsrc is-live=true wave=sine freq=440 volume=0.3 ! audioconvert ! valve name=snd drop=false ! "
        "avenc_aac ! aacparse ! queue ! mux. "
        f"mpegtsmux name=mux alignment=7 latency=100000000 ! srtsink name=out uri=\"{uri}\" latency=200 wait-for-connection=false")
    pic, snd = p.get_by_name("pic"), p.get_by_name("snd")
    loop = GLib.MainLoop()

    def on_msg(_bus, m):
        if m.type == Gst.MessageType.ERROR:
            err, _ = m.parse_error()
            print(f"{now()}  ERROR {err.message}", flush=True)
            loop.quit()
        elif m.type == Gst.MessageType.EOS:
            loop.quit()
    bus = p.get_bus()
    bus.add_signal_watch()
    bus.connect("message", on_msg)

    def commands():
        print(f"{now()}  sending: picture on, sound on. Commands: picture off|on, sound off|on, quit", flush=True)
        for line in sys.stdin:
            c = line.strip().lower()
            if c in ("picture off", "picture on"):
                GLib.idle_add(pic.set_property, "drop", c.endswith("off"))
            elif c in ("sound off", "sound on"):
                GLib.idle_add(snd.set_property, "drop", c.endswith("off"))
            elif c == "quit":
                break
            elif c:
                print(f"{now()}  unknown command: {c}", flush=True)
                continue
            else:
                continue
            print(f"{now()}  {c}", flush=True)
        GLib.idle_add(loop.quit)
    p.set_state(Gst.State.PLAYING)
    threading.Thread(target=commands, daemon=True).start()
    try:
        loop.run()
    finally:
        p.set_state(Gst.State.NULL)
        print(f"{now()}  stopped", flush=True)


if __name__ == "__main__":
    main()
