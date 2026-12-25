"""A fatal stall must end the process even if shutting the pipelines down blocks (CI 18-19 Dec: the engine logged
"programme stalled ... exiting" and never exited, so nothing would have restarted it)."""
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

pytest.importorskip("gi")

CHILD = textwrap.dedent("""
    import time
    from types import SimpleNamespace
    from club66_engine.playout import Worker
    w = SimpleNamespace(fatal=None, FATAL_EXIT_S=1.0, programme=SimpleNamespace(pipeline=None), sources={},
                        _loop=SimpleNamespace(quit=lambda: None))
    w._force_exit = lambda: Worker._force_exit(w)
    w._log_pipeline_states = lambda: Worker._log_pipeline_states(w)
    Worker._fatal(w, "programme stalled: no frames for 9 s")
    time.sleep(60)          # stands for a shutdown that never returns
""")


def test_fatal_stall_exits_even_when_shutdown_blocks():
    t = time.monotonic()
    p = subprocess.run([sys.executable, "-c", CHILD], cwd=Path(__file__).resolve().parents[1] / "engine",
                       capture_output=True, text=True, timeout=30)
    assert p.returncode == 1
    assert time.monotonic() - t < 15
    assert "exiting now" in p.stderr


def test_the_emergency_exit_is_armed_before_the_diagnostics():
    """Marcus, 19 Dec: diagnostics that hang must not stop the exit. Here they never return."""
    child = CHILD.replace("w._log_pipeline_states = lambda: Worker._log_pipeline_states(w)",
                          "w._log_pipeline_states = lambda: time.sleep(60)")
    t = time.monotonic()
    p = subprocess.run([sys.executable, "-c", child], cwd=Path(__file__).resolve().parents[1] / "engine",
                       capture_output=True, text=True, timeout=30)
    assert p.returncode == 1 and time.monotonic() - t < 15


def test_a_second_fatal_does_not_start_another_timer():
    from types import SimpleNamespace
    from club66_engine.playout import Worker
    calls = []
    w = SimpleNamespace(fatal="already", _log_pipeline_states=lambda: calls.append(1))
    Worker._fatal(w, "again")
    assert w.fatal == "already" and calls == []


def test_output_sinks_behind_the_stop_valve_do_not_wait_for_a_first_buffer():
    """Root cause of the restart-while-Stopped stall (19 Dec): the Stop valve closed before the output sink had its
    first buffer, and a sink waiting to preroll held the programme in PAUSED for good."""
    from club66_engine.playout import Programme
    for out in ("rtmp://127.0.0.1/live/x", "/tmp/out.flv"):
        assert "async=false" in Programme._sink(out)
