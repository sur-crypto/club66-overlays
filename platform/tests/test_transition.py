"""Master Control's transition choice (north-star review, 20 Dec): only the offered values, applied to the programme,
remembered across a restart, audited."""
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")
from club66_engine.playout import Worker  # noqa: E402


def worker(tmp_path):
    return SimpleNamespace(programme=SimpleNamespace(fade_ms=0), state_dir=tmp_path, audit=[], TRANSITIONS=Worker.TRANSITIONS)


def test_offered_values_only(tmp_path):
    w = worker(tmp_path)
    assert Worker.set_transition(w, 600) and w.programme.fade_ms == 600
    assert not Worker.set_transition(w, 250) and w.programme.fade_ms == 600     # not offered: refused, unchanged
    assert not Worker.set_transition(w, 5000) and w.programme.fade_ms == 600
    assert Worker.set_transition(w, 0) and w.programme.fade_ms == 0


def test_remembered_and_audited(tmp_path):
    w = worker(tmp_path)
    Worker.set_transition(w, 1000, actor="operator")
    assert (tmp_path / "transition-ms").read_text() == "1000"
    assert w.audit[-1]["op"] == "set_transition" and w.audit[-1]["value"] == 1000 and w.audit[-1]["accepted"]


def test_emergency_and_safe_changes_still_cut():
    import inspect
    from club66_engine.playout import Programme
    src = inspect.getsource(Programme._switch_video)
    assert "target == SAFE_VIDEO" in src and "state.output is not Output.ON" in src and '"emergency"' in src
