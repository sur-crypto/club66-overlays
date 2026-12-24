"""Speaker and VJ monitor feeds restart once per failure (independent review, 24 Dec): two errors from one failure used to
start two pipelines, one orphaned and still publishing, doubling at every later failure."""
import pytest

pytest.importorskip("gi")
import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

Gst.init(None)
from club66_engine import speaker  # noqa: E402


class FakePipeline:
    def __init__(self):
        self.states = []

    def get_bus(self):
        return self

    def remove_signal_watch(self):
        pass

    def set_state(self, s):
        self.states.append(s)


class FakeMsg:
    def parse_error(self):
        return GLib.Error("srtsink: connection lost"), None


def spin(seconds=0.3, until=None):
    """Run the main loop for a while, or until a condition holds (whole-second GLib timers fire up to 1 s late)."""
    ctx, end = GLib.MainContext.default(), GLib.get_monotonic_time() + int(seconds * 1e6)
    while GLib.get_monotonic_time() < end and not (until and until()):
        ctx.iteration(False)


@pytest.mark.parametrize("make", [
    lambda: speaker.SpeakerFeed("c66-test-speaker", 19999, "speaker-passphrase-1"),
    lambda: speaker.VjMonitorFeed("c66-test-vjmon", "srt://127.0.0.1:1", "vjmon-test-secret-0123456789"),
])
def test_one_restart_per_failure_and_old_pipelines_ignored(make):
    feed = make()
    feed.RESTART_S = 0
    started = []

    def fake_start():
        p = FakePipeline(); started.append(p)
        feed.pipeline = p
    feed._start = fake_start
    feed.start()
    first = feed.pipeline
    feed._on_error(None, FakeMsg(), first)            # one failure, two errors, as srtsink and its source post them
    feed._on_error(None, FakeMsg(), first)
    spin(3.0, until=lambda: len(started) >= 2)
    spin(1.5)                                           # long enough for a second start, had one been scheduled
    assert len(started) == 2 and feed.restarts == 1     # started once more, not twice
    assert first.states == [Gst.State.NULL]             # the failed pipeline was stopped
    feed._on_error(None, FakeMsg(), first)              # a late error from the replaced pipeline: nothing
    spin(1.5)
    assert len(started) == 2 and feed.restarts == 1
    second = feed.pipeline
    feed.start()                                        # a start with one running stops it first: only ever one
    assert second.states == [Gst.State.NULL] and len(started) == 3
