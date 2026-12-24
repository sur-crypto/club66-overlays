"""The programme timeline's hold reasons last as long as the hold (review, 24 Dec): a refused slot is not retried, and
its reason used to be cleared on the next tick (~0.5 s), so the portal, polling every 2 s, rarely saw why."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
pytest.importorskip("gi")

from club66_engine.playout import Worker  # noqa: E402
from club66_engine.state import Ack, Mode, Output, VisualMode  # noqa: E402
from club66_engine.timeline import Timeline  # noqa: E402


def worker(refuse_video: str = ""):
    w = Worker.__new__(Worker)
    state = SimpleNamespace(output=Output.ON, mode=Mode.AUTO, visual_mode=VisualMode.AUTO, audio_bus="live/a", video_bus="safe:slate",
                            visual_collection=None, artist=lambda s: None)
    w.engine = SimpleNamespace(state=state)
    w.timeline = Timeline()
    w.achannels, w.vchannels, w.card_sources, w.graphics, w.auto_card_s = {"live/a"}, {"live/vj"}, set(), {}, 0
    w._timeline_generation = 0
    w.submit = lambda cmd: Ack(True, state)
    w._sched = lambda op, source=None, value=None, key="": (Ack(False, state, refuse_video) if refuse_video and source == "live/vj"
                                                           else Ack(True, state))
    now = time.time()
    w.timeline.slots = [{"id": "m1", "lane": "music", "start": now - 60, "end": now + 600, "source": "live/a", "rev": 1, "name": None},
                        {"id": "v1", "lane": "visual", "start": now - 60, "end": now + 600, "source": "live/vj", "rev": 1, "name": None},
                        {"id": "m2", "lane": "music", "start": now + 600, "end": now + 900, "source": "live/zz", "rev": 1, "name": None}]
    return w


def test_a_refusal_reason_stands_while_the_refused_slot_does():
    w = worker(refuse_video="live/vj was killed: restore it by hand")
    w._timeline_tick()
    assert w.timeline.held == {"visual": "live/vj was killed: restore it by hand"}
    for _ in range(5):                                        # later ticks: same slot, not retried, reason kept
        w._timeline_tick()
    assert w.timeline.status()["visual"]["held"] == "live/vj was killed: restore it by hand"
    assert w.timeline.status()["music"]["held"] is None


def test_the_reason_goes_with_its_slot_and_manual_says_manual():
    w = worker()
    now = time.time()
    w.timeline.slots[0]["end"] = now - 1                      # m1 over; m2 (an unknown source) is due now
    w.timeline.slots[2]["start"] = now - 1
    w._timeline_tick(); w._timeline_tick()
    assert w.timeline.held.get("music") == "unknown sound source live/zz"
    w.timeline.slots[2]["end"] = now - 0.5                     # m2's time is over: nothing in the lane, no reason left
    w._timeline_tick()
    assert "music" not in w.timeline.held
    w.engine.state.mode = Mode.MANUAL
    w._timeline_tick()
    assert w.timeline.held == {"music": "engine in Manual", "visual": "engine in Manual"}
