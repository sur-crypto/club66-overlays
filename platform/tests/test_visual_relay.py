"""Visual relay (19 Dec): one long-lived writer of the shared picture; the old clip feeds it until the new clip's first
frame, then only the new clip does. Nothing passes once the visuals are off."""
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")
from club66_engine.playout import Gst, VisualPlayer  # noqa: E402

Gst.init(None)


class Sink:
    def emit(self, name):
        assert name == "pull-sample"
        return SimpleNamespace(get_buffer=lambda: Gst.Buffer.new_allocate(None, 4, None))


class Src:
    def __init__(self):
        self.pushed = 0

    def emit(self, name, buf):
        assert name == "push-buffer" and buf.pts == Gst.CLOCK_TIME_NONE
        self.pushed += 1


def player():
    p = VisualPlayer.__new__(VisualPlayer)
    p._relay_src, p._feeder, p.pipeline = Src(), None, None
    return p


def test_old_clip_feeds_until_new_clip_frame_then_only_new():
    p, old, new = player(), object(), object()
    p.pipeline = old
    p._forward(old, Sink()); assert p._relay_src.pushed == 1 and p._feeder is old
    p.pipeline = new                                  # play(): the new clip is starting
    p._forward(old, Sink()); assert p._relay_src.pushed == 2   # old still moves the picture
    p._forward(new, Sink()); assert p._feeder is new and p._relay_src.pushed == 3
    p._forward(old, Sink()); assert p._relay_src.pushed == 3   # old clip ignored from now on


def test_nothing_passes_with_the_relay_stopped():
    p, clip = player(), object()
    p.pipeline, p._relay_src = clip, None
    assert p._forward(clip, Sink()) == Gst.FlowReturn.OK
