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


def health(**kw):
    p = VisualPlayer.__new__(VisualPlayer)
    p.stopped, p.asset, p.relay_failed = False, "clip", False
    p._relay, p._relay_since, p._relay_restarts = object(), 0.0, []
    p.clip_last, p.last_video = 100.0, 90.0
    p.restarted = 0
    p._relay_stop = lambda keep_feeder=False: setattr(p, "_relay", None)
    def start():
        p._relay, p._relay_since = object(), p.now
        p.restarted += 1
    p._relay_start = start
    p.__dict__.update(kw)
    return p


def test_quiet_relay_with_a_live_clip_is_restarted_then_given_up():
    p = health()
    for i, t in enumerate((100.5, 103.0, 105.5)):
        p.now, p.clip_last = t, t
        assert "restarted" in p.check_relay(t) and p.restarted == i + 1
    p.now = p.clip_last = 108.0
    msg = p.check_relay(108.0)
    assert p.relay_failed and "held on the fallback" in msg and "sound unaffected" in msg and p.restarted == 3
    assert p.check_relay(120.0) is None                  # given up: no more restarts


def test_no_restart_after_kill_with_visuals_off_or_while_frames_flow():
    assert health(stopped=True).check_relay(100.5) is None          # killed
    assert health(asset=None).check_relay(100.5) is None            # visuals off
    assert health(last_video=100.0).check_relay(100.5) is None      # relay passing frames
    assert health(clip_last=90.0).check_relay(100.5) is None        # the clip itself stopped: not the relay's fault


def test_old_restarts_age_out_of_the_window():
    p = health(_relay_restarts=[0.0, 1.0, 2.0], now=700.0, clip_last=700.0)
    assert "restarted (1 of 3)" in p.check_relay(700.0)


def test_relay_queue_is_bounded_and_drops_old_frames():
    p = VisualPlayer.__new__(VisualPlayer)
    p._relay, p.relay_failed = None, False
    p._mark = lambda attr: (lambda pad, info: Gst.PadProbeReturn.OK)
    p._relay_start()
    src = p._relay_src
    assert src.get_property("max-buffers") == VisualPlayer.RELAY_QUEUE_BUFFERS
    assert src.get_property("leaky-type").value_nick == "downstream" and src.get_property("block") is False
    p._relay_stop()
