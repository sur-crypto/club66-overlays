"""Recorded sets onto the engine: platform/tools/set_loader.py and platform/infra/gcp/load-sets.sh.

The end-to-end test runs the real script with a stand-in `gcloud` on PATH: the portal query returns fixture rows,
storage is a folder, and "ssh to the engine" runs locally with the engine's settings file and media folder in a temp
directory (ENGINE_ENV / SETS_MEDIA), so nothing on this machine outside the temp directory is touched.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import set_loader as sl  # noqa: E402

SCRIPT = ROOT / "infra" / "gcp" / "load-sets.sh"


def row(name, source=None, status="confirmed", up=True, tech="approved", rights="approved", filename="mix.wav", at="2026-12-18 20:00"):
    return {"slot_id": f"slot-{name}", "source": source or f"file:{name}", "starts_at": at, "stage_name": name.upper(),
            "reg_status": status, "upload_id": f"up-{name}" if up else None, "object_name": f"recordings/{name}/v1/{filename}" if up else None,
            "filename": filename if up else None, "size_bytes": 4, "version": 1, "technical_status": tech, "rights_status": rights}


def test_plan_loads_only_confirmed_approved_recordings_and_says_why_not():
    rows = [row("mthd", at="2026-12-18 19:00"), row("jackie-c", tech="pending"), row("ille", up=False),
            row("dj-dan", status="registered"), row("odd", source="live/artist-a"), row("bad", filename="mix.exe"),
            row("Weird Name", source="file:Weird Name")]
    p = sl.plan(rows)
    assert [e["name"] for e in p["entries"]] == ["mthd"]
    text = "\n".join(p["table"])
    assert "OK upload" in text and "not approved yet (sound pending, rights approved)" in text
    assert "no recording received from ILLE" in text and "DJ-DAN is not confirmed" in text
    assert "not a loadable set name" in text and "not a supported file type" in text
    assert len(p["problems"]) == 6


def test_plan_render_replaces_upload_and_shared_set_is_a_note():
    rows = [row("mthd"), row("mthd", at="2026-12-18 23:00")]
    p = sl.plan(rows, {"mthd": "/renders/mthd.mp4"})
    assert len(p["entries"]) == 1 and p["entries"][0]["origin"] == "render" and p["entries"][0]["ext"] == ".mp4"
    assert not p["problems"] and any(t.split()[-1] and "NOTE also used" in t for t in p["table"])


def test_engine_args_replaces_same_names_keeps_everything_else_and_drops_mocks_on_request():
    cur = "--file mock-a=/var/lib/club66/media/mock-a.wav --station-loop /x/loop.mp4 --file mthd=/old/mthd.mp3 --file=keep=/k.wav"
    e = [{"name": "mthd", "ext": ".wav"}, {"name": "ille", "ext": ".mp3"}]
    out = sl.engine_args(cur, e)
    assert out == ("--file mock-a=/var/lib/club66/media/mock-a.wav --station-loop /x/loop.mp4 --file=keep=/k.wav "
                   "--file mthd=/var/lib/club66/media/mthd.wav --file ille=/var/lib/club66/media/ille.mp3")
    assert "mock-a" not in sl.engine_args(cur, e, drop_mocks=True)
    assert sl.engine_args("", []) == ""
    with pytest.raises(ValueError):
        sl.engine_args("--overlay '/a b.png'", e)               # would not survive the start script's word splitting
    with pytest.raises(ValueError):
        sl.engine_args("", [{"name": "Bad Name", "ext": ".wav"}])


def test_verify_reports_missing_sets():
    e = [{"name": "mthd", "artist": "MTHD"}, {"name": "ille", "artist": "ILLE"}]
    assert sl.verify({"sources": {"file:mthd": {"running": True}}}, e) == ["file:ille (ILLE) is not an engine source"]


FAKE_GCLOUD = r'''#!/usr/bin/env bash
# Stand-in for gcloud in the loader's test. FAKE holds: rows.json, bucket/, state.json
set -euo pipefail
if [ "$1 $2" = "compute ssh" ]; then
  vm="$3"; cmd=""; for a in "$@"; do case "$a" in --command=*) cmd="${a#--command=}";; esac; done
  if [ "$vm" = club66-sync ]; then cat >/dev/null; cat "$FAKE/rows.json"; exit 0; fi
  cmd="${cmd//sudo env /env }"; cmd="${cmd//curl -s --max-time 5 http:\/\/127.0.0.1:8700\/state/cat $FAKE\/state.json}"
  exec bash -c "$cmd"
elif [ "$1 $2" = "compute scp" ]; then
  args=(); for a in "${@:3}"; do case "$a" in --*) ;; *) args+=("$a");; esac; done
  dest="${args[-1]#*:}"; unset 'args[-1]'; cp "${args[@]}" "$dest"
elif [ "$1 $2 $3" = "storage objects describe" ]; then
  f="$FAKE/bucket/${4#gs://*/}"
  python3 -c 'import base64,hashlib,json,os,sys; p=sys.argv[1]; print(json.dumps({"size": os.path.getsize(p), "md5_hash": base64.b64encode(hashlib.md5(open(p,"rb").read()).digest()).decode()}))' "$f"
elif [ "$1 $2" = "storage cat" ]; then
  cat "$FAKE/bucket/${3#gs://*/}"
else
  echo "fake gcloud: unhandled $*" >&2; exit 9
fi
'''


@pytest.fixture()
def fake(tmp_path):
    if not shutil.which("bash"):
        pytest.skip("bash needed")
    f = tmp_path / "fake"; (f / "bin").mkdir(parents=True); (f / "bucket").mkdir()
    g = f / "bin" / "gcloud"; g.write_text(FAKE_GCLOUD); g.chmod(0o755)
    eng = tmp_path / "engine"; (eng / "media").mkdir(parents=True)
    (eng / "engine.env").write_text("CLUB66_STREAM_KEY_SECRET=club66-stream-key\n"
                                    "CLUB66_ENGINE_ARGS=--file mock-a=/var/lib/club66/media/mock-a.wav --preset veryfast\n")
    os.chmod(eng / "engine.env", 0o640)
    env = {**os.environ, "PATH": f"{f / 'bin'}:{os.environ['PATH']}", "FAKE": str(f), "HOME": str(tmp_path / "home"),
           "SETS_TEST_ENV": f"ENGINE_ENV={eng / 'engine.env'} SETS_MEDIA={eng / 'media'}", "USER": "test"}
    def put(name, data, rows):
        obj = f / "bucket" / "recordings" / name / "v1"; obj.mkdir(parents=True, exist_ok=True)
        (obj / "mix.wav").write_bytes(data)
        (f / "rows.json").write_text(json.dumps(rows))
    def run(*args):
        return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=60)
    return f, eng, put, run


def test_load_sets_end_to_end_dry_run_apply_and_verify(fake):
    f, eng, put, run = fake
    data = b"RIFF" + bytes(range(256)) * 64
    r1 = {**row("mthd"), "size_bytes": len(data)}
    put("mthd", data, [r1])
    plan = run("plan", "2026-12-18")
    assert plan.returncode == 0 and "OK upload" in plan.stdout, plan.stdout + plan.stderr
    dry = run("load", "2026-12-18", "--drop-mocks")
    assert dry.returncode == 0, dry.stdout + dry.stderr
    assert "Dry run" in dry.stdout and "--file mthd=" in dry.stdout
    assert "mock-a" in (eng / "engine.env").read_text() and not (eng / "media" / "mthd.wav").exists()
    assert "club66-stream-key" not in dry.stdout                       # only the args line is ever printed
    done = run("load", "2026-12-18", "--drop-mocks", "--apply")
    assert done.returncode == 0, done.stdout + done.stderr
    installed = eng / "media" / "mthd.wav"
    assert installed.read_bytes() == data
    env_text = (eng / "engine.env").read_text()
    assert f"CLUB66_ENGINE_ARGS=--preset veryfast --file mthd={eng / 'media' / 'mthd.wav'}" in env_text
    assert "CLUB66_STREAM_KEY_SECRET=club66-stream-key" in env_text and oct(os.stat(eng / "engine.env").st_mode & 0o777) == "0o640"
    assert list(eng.glob("engine.env.pre-sets-*"))
    book = json.loads((eng / "media" / "sets.json").read_text())
    assert book["loads"][0]["sets"][0]["sha256"] == hashlib.sha256(data).hexdigest()
    (f / "state.json").write_text(json.dumps({"sources": {}}))
    assert run("verify", "2026-12-18").returncode == 1
    (f / "state.json").write_text(json.dumps({"sources": {"file:mthd": {"running": True}}}))
    ok = run("verify", "2026-12-18")
    assert ok.returncode == 0 and "All sets are engine sources" in ok.stdout


def test_load_refuses_incomplete_plan_and_corrupt_transfer(fake):
    f, eng, put, run = fake
    data = b"0123456789"
    put("mthd", data, [{**row("mthd"), "size_bytes": len(data)}, row("ille", up=False)])
    r = run("load", "2026-12-18", "--apply")
    assert r.returncode == 1 and "Refused: the plan is not complete" in r.stdout
    assert not (eng / "media" / "mthd.wav").exists()
    # storage and the portal disagree on the size: refused before anything is installed
    put("mthd", data, [{**row("mthd"), "size_bytes": 999}])
    r = run("load", "2026-12-18", "--apply")
    assert r.returncode != 0 and "storage holds 10 bytes" in (r.stdout + r.stderr)
    assert not (eng / "media" / "mthd.wav").exists() and "mock-a" in (eng / "engine.env").read_text()
