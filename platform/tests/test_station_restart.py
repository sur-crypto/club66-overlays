"""Station screens restart from the top when they come on air (18 Dec: intermission voice line cut mid-sentence)."""
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")
from club66_engine.playout import Worker  # noqa: E402


class Pipe:
    def __init__(self):
        self.seeks = 0

    def seek_simple(self, fmt, flags, pos):
        assert pos == 0
        self.seeks += 1


def setup():
    loop, start = Pipe(), Pipe()
    w = SimpleNamespace(by_channel={"station:loop": SimpleNamespace(pipeline=loop, loop_file=True),
                                    "station:starting": SimpleNamespace(pipeline=start, loop_file=True)})
    return w, loop, start


def state(a, v):
    return SimpleNamespace(audio_bus=a, video_bus=v)


def test_restarts_once_when_it_comes_on_air():
    w, loop, _ = setup()
    assert Worker._restart_stations_coming_on(w, state("file:set1", "visual:player")) == []
    assert Worker._restart_stations_coming_on(w, state("station:loop", "visual:player")) == ["station:loop"]  # bed first
    assert Worker._restart_stations_coming_on(w, state("station:loop", "station:loop")) == []                # then picture
    assert loop.seeks == 1
    Worker._restart_stations_coming_on(w, state("file:set2", "visual:player"))
    Worker._restart_stations_coming_on(w, state("station:loop", "station:loop"))
    assert loop.seeks == 2                                                       # the next intermission starts over


def test_starting_soon_too_and_unstarted_sources_are_left_alone():
    w, _, start = setup()
    Worker._restart_stations_coming_on(w, state("station:starting", "station:starting"))
    assert start.seeks == 1
    w.by_channel["station:end"] = SimpleNamespace(pipeline=None, loop_file=True)
    assert Worker._restart_stations_coming_on(w, state("station:end", "station:end")) == []
