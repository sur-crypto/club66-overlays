"""Artist card repeat (MTV-style locator): Worker._card_repeat_tick at logic level, with a fake clock and engine."""
import types

import pytest

pytest.importorskip("gi")
from club66_engine import playout  # noqa: E402
from club66_engine.state import EngineState, Output, Op  # noqa: E402


class Fake:
    _card_repeat_tick = playout.Worker._card_repeat_tick
    _auto_hide = playout.Worker._auto_hide

    def __init__(self, every=180, **st):
        self.auto_card_every_s, self.auto_card_s = every, 10
        self.graphics = {"card:live/a": object(), "card:live/b": object()}
        base = dict(output=Output.ON, audio_bus="live/a", artists=(("live/a", "DJ A"), ("live/b", "DJ B")))
        base.update(st)
        self.engine = types.SimpleNamespace(state=EngineState(**base))
        self._card_last, self._card_muted, self._auto_card, self.shown = {}, None, None, []

    def _sup(self, op, source, reason, value=None):
        return (op, value, reason)

    def submit(self, c):
        self.shown.append(c)


@pytest.fixture
def clock(monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(playout.time, "monotonic", lambda: t[0])
    monkeypatch.setattr(playout.GLib, "timeout_add_seconds", lambda *a: None)
    return t


def test_repeats_every_interval_while_the_artist_stays_on(clock):
    w = Fake(every=180)
    w._card_repeat_tick()                     # first sight starts the count (the take showed it already)
    clock[0] += 179; w._card_repeat_tick()
    assert w.shown == []
    clock[0] += 1; w._card_repeat_tick()
    assert w.shown == [(Op.GRAPHIC_ON, "card:live/a", "artist card repeat (every 180 s)")]
    clock[0] += 180; w._card_repeat_tick()
    assert len(w.shown) == 2


@pytest.mark.parametrize("why", ["off", "stopped", "killed", "card up", "muted", "no artist"])
def test_never_repeats_when_it_must_not(clock, why):
    st = {}
    if why == "stopped":
        st["output"] = Output.STOPPED_LATCHED
    if why == "killed":
        st["killed_sources"] = frozenset({"live/a"})
    if why == "card up":
        st["graphics"] = frozenset({"card:live/b"})
    if why == "no artist":
        st["artists"] = ()
    w = Fake(every=0 if why == "off" else 60, **st)
    if why == "muted":
        w._card_muted = "card:live/a"         # the operator hid it by hand
    for _ in range(5):
        w._card_repeat_tick(); clock[0] += 61
    assert w.shown == []


# ---- "Up next" bug (bottom-right), near the end of a set
class FakeNext(Fake):
    _upnext_tick = playout.Worker._upnext_tick
    card_style = "line"                       # the bug is drawn in the on-air look

    def __init__(self, window=900, every=240, at_in=600, **st):
        super().__init__(every=0, video_bus="live/a", **st)
        self.graphics["upnext"] = object()
        self.upnext_window_s, self.upnext_every_s = window, every
        self._upnext_last, self._upnext_busy = 0.0, False
        self._info = {"name": "DJ B", "at": playout.time.time() + at_in} if at_in is not None else None
        self.drawn = []
        self.programme = types.SimpleNamespace(set_card=lambda g, b: self.drawn.append(len(b)))

    def _next_info(self):
        return self._info


@pytest.fixture
def sync(monkeypatch, clock):
    class T:
        def __init__(self, target, **k): self.t = target
        def start(self): self.t()
    monkeypatch.setattr(playout.threading, "Thread", T)
    monkeypatch.setattr(playout.GLib, "idle_add", lambda f, *a: f(*a))
    return clock


def test_upnext_shows_inside_the_window_then_waits(sync):
    w = FakeNext(window=900, every=240, at_in=600)
    w._upnext_tick()
    assert w.shown == [(Op.GRAPHIC_ON, "upnext", "up next near the end of the set")] and w.drawn
    sync[0] += 100; w._upnext_tick()
    assert len(w.shown) == 1                         # not again before upnext_every_s
    sync[0] += 141; w._upnext_tick()
    assert len(w.shown) == 2


@pytest.mark.parametrize("why", ["off", "too early", "no next", "station screen", "stopped", "card up"])
def test_upnext_never_when_it_must_not(sync, why):
    st = {}
    if why == "station screen":
        st["video_bus"] = "station:loop"
    if why == "stopped":
        st["output"] = Output.STOPPED_LATCHED
    if why == "card up":
        st["graphics"] = frozenset({"card:live/a"})
    w = FakeNext(window=0 if why == "off" else 900, at_in=None if why == "no next" else (5000 if why == "too early" else 600))
    if st:
        vb = st.pop("video_bus", "live/a")
        w.engine.state = EngineState(audio_bus="live/a", video_bus=vb, artists=(("live/a", "DJ A"),),
                                     **{"output": Output.ON, **st})
    w._upnext_tick()
    assert w.shown == []


def test_upnext_bug_canvas_is_right_aligned():
    from club66_engine.cards import CANVAS_W, CANVAS_H, render_upnext
    im = render_upnext("DJ B", "21:30 PT · in 10 min")
    assert im.size == (CANVAS_W, CANVAS_H)
    bbox = im.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
    assert bbox and bbox[0] > CANVAS_W // 2 and bbox[2] <= CANVAS_W - 70
