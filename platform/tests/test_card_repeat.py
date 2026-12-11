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
