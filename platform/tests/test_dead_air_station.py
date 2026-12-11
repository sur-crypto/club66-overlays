"""No dead-air alert while a silent station screen is on air (Director, 11 Dec, after the dry run: the alerts fired on
Starting soon and the intermission loop, which are silent by design). A silent set still raises it."""
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")
from club66_engine.playout import Worker  # noqa: E402


def worker(bus, level=-90.0):
    w = SimpleNamespace(engine=SimpleNamespace(state=SimpleNamespace(audio_bus=bus)),
                        programme=SimpleNamespace(level_db=[level, level]), sources={}, alerts={},
                        DEAD_AIR_DB=Worker.DEAD_AIR_DB, DEAD_AIR_S=Worker.DEAD_AIR_S, _sound_at=0.0)
    w._alert = lambda key, on, *a, **k: w.alerts.__setitem__(key, on)
    return w


def run(w, now):
    Worker._check_dead_air(w, now, True)
    return w.alerts.get("dead_air")


@pytest.mark.parametrize("bus", ["station:starting", "station:loop", "station:end"])
def test_silent_station_screen_never_alerts(bus):
    w = worker(bus)
    assert run(w, 10.0) is False and run(w, 600.0) is False


def test_silent_set_still_alerts():
    w = worker("file:mock-a")
    w._sound_at = 0.0
    assert run(w, 10.0) is False
    assert run(w, 31.0) is True


def test_count_restarts_when_the_station_screen_leaves_air():
    w = worker("station:loop")
    run(w, 500.0)
    w.engine.state.audio_bus = "file:mock-b"              # a silent set follows the loop
    assert run(w, 520.0) is False                          # 20 s, not 520 s
    assert run(w, 531.0) is True


def test_sound_clears_the_count():
    w = worker("file:mock-a", level=-20.0)
    assert run(w, 100.0) is False and w._sound_at == 100.0
