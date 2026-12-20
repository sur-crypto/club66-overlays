"""Output monitor under the warn policy (D-016; engineering peer review, 20 Dec): a long strobe leaves one record and
one timer, the warning clears once after 15 s calm, and a critical alert is never downgraded."""
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")
from club66_engine import playout  # noqa: E402
from club66_engine.playout import Worker  # noqa: E402


class FakeGLib:
    def __init__(self):
        self.timers = []

    def timeout_add_seconds(self, s, fn):
        self.timers.append(fn)
        return len(self.timers)


def worker():
    w = SimpleNamespace(alerts={}, _out_flash_trips=[], _out_flash_quiet_id=None, _out_flash_last=0.0,
                        engine=SimpleNamespace(state=SimpleNamespace(video_bus="file:artist")))
    w._alert = lambda *a, **k: Worker._alert(w, *a, **k)
    w._output_flash_quiet = lambda: Worker._output_flash_quiet(w)
    return w


def test_a_long_strobe_is_one_record_one_timer_and_clears_once(monkeypatch):
    g = FakeGLib()
    monkeypatch.setattr(playout, "GLib", g)
    clock = {"t": 1000.0, "m": 50.0}
    monkeypatch.setattr(playout.time, "time", lambda: clock["t"])
    monkeypatch.setattr(playout.time, "monotonic", lambda: clock["m"])
    w = worker()
    for _ in range(40):                                        # 40 s of strobe, one hand-off a second
        w._out_flash_last = clock["m"]
        Worker._output_flash_warn(w, "flash: 4.0 in one second")
        clock["t"] += 1; clock["m"] += 1
    assert len(w._out_flash_trips) == 1 and w._out_flash_trips[0]["last"] - w._out_flash_trips[0]["at"] == 39
    assert len(g.timers) == 1 and w.alerts["output_flash"]["level"] == "warning"
    clock["m"] += 5
    assert g.timers[0]() is True and "output_flash" in w.alerts       # 6 s calm: still up
    clock["m"] += 10
    assert g.timers[0]() is False and "output_flash" not in w.alerts  # 16 s calm: cleared, timer ends
    assert w._out_flash_quiet_id is None


def test_a_critical_alert_is_never_downgraded_or_cleared_by_the_warning(monkeypatch):
    g = FakeGLib()
    monkeypatch.setattr(playout, "GLib", g)
    monkeypatch.setattr(playout.time, "monotonic", lambda: 100.0)
    w = worker()
    w._alert("output_flash", True, "output_flash", "critical", "Output flash gate: tripped")
    Worker._output_flash_warn(w, "flash: 4.0")
    assert w.alerts["output_flash"]["level"] == "critical"
    w._out_flash_last = 0.0
    assert g.timers[0]() is False and w.alerts["output_flash"]["level"] == "critical"
    w._alert("x", True, "x", "warning", "a")
    w._alert("x", True, "x", "critical", "b")
    assert w.alerts["x"]["level"] == "critical"
