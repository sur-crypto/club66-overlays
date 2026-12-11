#!/usr/bin/env python3
"""Rehearsal test artist (R04 dropped picture, R05 dropped sound, R10 restart mid-set, R11/R06 sources).

Streams an obviously synthetic test signal to the engine over the internet like a real artist: SMPTE bars with
"CLUB66 TEST ARTIST" and a running clock, plus a quiet tone, over SRT with the artist's own connection settings.
While connected, the picture or the sound can be stopped and restored WITHOUT dropping the connection,
which is what an artist's encoder losing its camera or its audio interface looks like to the engine.

    python3 test-artist.py ~/c66-rehearsal/test-artist.url

The file holds the artist's full SRT address from the portal (srt://host:port?streamid=...&passphrase=...).
It is read, never printed. Commands on standard input:
    p  picture off/on      s  sound off/on      q  quit (disconnect)
Needs (Cloud Shell, Ubuntu): sudo apt-get install -y python3-gi gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base
  gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav

Tested: picture off stops only picture packets (sound continues, link stays up); sound off stops only sound.
Dropped buffers become GAP events (valve drop-mode=transform-to-gap) so the muxer keeps the other stream flowing.
"""
import os
import sys
import threading

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

path = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/c66-rehearsal/test-artist.url")
if os.stat(path).st_mode & 0o077:
    sys.exit(f"{path} is readable by others: chmod 600 it first")
uri = open(path).read().strip()
if not uri.startswith("srt://") or "streamid=" not in uri:
    sys.exit("the file must hold the artist's full srt:// address from the portal")

Gst.init(None)
pipe = Gst.parse_launch(
    "videotestsrc is-live=true pattern=smpte ! video/x-raw,width=1280,height=720,framerate=30/1 ! "
    "textoverlay text=\"CLUB66 TEST ARTIST\" valignment=top halignment=center font-desc=\"Sans Bold 36\" ! "
    "clockoverlay time-format=\"%H:%M:%S\" valignment=bottom halignment=center font-desc=\"Sans 28\" ! "
    "videoconvert ! x264enc tune=zerolatency speed-preset=veryfast bitrate=2500 key-int-max=60 ! "
    "video/x-h264,profile=main ! h264parse config-interval=-1 ! valve name=picture drop=false drop-mode=transform-to-gap ! queue ! mux. "
    "audiotestsrc is-live=true wave=sine freq=440 volume=0.08 ! audio/x-raw,rate=48000,channels=2 ! audioconvert ! "
    "avenc_aac bitrate=128000 ! aacparse ! valve name=sound drop=false drop-mode=transform-to-gap ! queue ! mux. "
    "mpegtsmux name=mux alignment=7 latency=100000000 ! "
    "srtsink name=out latency=2000 wait-for-connection=false")
pipe.get_by_name("out").set_property("uri", uri)
loop = GLib.MainLoop()


def on_message(_bus, msg):
    if msg.type == Gst.MessageType.ERROR:
        err, _ = msg.parse_error()
        print("error:", err.message, flush=True)       # the message never contains the address
        loop.quit()
    return True


bus = pipe.get_bus()
bus.add_signal_watch()
bus.connect("message", on_message)


def commands():
    names = {"p": "picture", "s": "sound"}
    for line in sys.stdin:
        c = line.strip().lower()[:1]
        if c == "q":
            break
        if c in names:
            v = pipe.get_by_name(names[c])
            v.set_property("drop", not v.get_property("drop"))
            print(f"{names[c]} {'OFF (packets stopped, still connected)' if v.get_property('drop') else 'ON'}", flush=True)
    GLib.idle_add(loop.quit)


pipe.set_state(Gst.State.PLAYING)
print("test artist streaming. p = picture off/on, s = sound off/on, q = quit", flush=True)
threading.Thread(target=commands, daemon=True).start()
try:
    loop.run()
finally:
    pipe.set_state(Gst.State.NULL)
    print("disconnected", flush=True)
