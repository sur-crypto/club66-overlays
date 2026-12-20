"""Visual programming: engine rules and selection (Visual Programming addendum 02, 05; VP-01..VP-03, VP-07)."""

import hashlib
import itertools
import json
from datetime import datetime, timedelta, timezone

import pytest

from club66_engine.state import (
    SAFE_VIDEO, VISUAL_PLAYER, Command, Engine, Op, Origin, Output, VisualMode,
)
from club66_engine.visuals import Library, Selector

_k = itertools.count()
NOW = datetime(2026, 12, 19, 4, 0, tzinfo=timezone.utc)


def cmd(op, origin=Origin.OPERATOR, authorized=True, **kw):
    return Command(op=op, origin=origin, actor="test", idempotency_key=f"v{next(_k)}", authorized=authorized, **kw)


def sup(op, **kw):
    return cmd(op, origin=Origin.SUPERVISOR, authorized=False, **kw)


# ------------------------------------------------------------------ engine rules
def test_only_operator_sets_visual_mode_collection_and_hold():
    e = Engine()
    for op, value in ((Op.VISUAL_MODE, "manual"), (Op.VISUAL_HOLD, None)):
        assert not e.apply(cmd(op, origin=Origin.SCHEDULER, value=value)).accepted
    for op, value in ((Op.VISUAL_MODE, "manual"), (Op.VISUAL_COLLECTION, "calm"), (Op.VISUAL_HOLD, None)):
        assert not e.apply(sup(op, value=value)).accepted


def test_timeline_sets_visual_mode_but_never_over_a_manual_lock():
    e = Engine()
    assert e.apply(cmd(Op.VISUAL_COLLECTION, origin=Origin.SCHEDULER, value="calm")).accepted
    assert e.apply(cmd(Op.VISUAL_MODE, origin=Origin.SCHEDULER, value="curated")).state.visual_mode is VisualMode.CURATED
    e.apply(cmd(Op.VISUAL_CUE, value="x"))                      # operator cue: Manual lock
    assert not e.apply(cmd(Op.VISUAL_MODE, origin=Origin.SCHEDULER, value="auto")).accepted
    assert not e.apply(cmd(Op.VISUAL_COLLECTION, origin=Origin.SCHEDULER, value="geo")).accepted
    e.apply(cmd(Op.VISUAL_MODE, value="auto"))
    e.apply(cmd(Op.SET_MODE, value="manual"))                   # engine in MANUAL: timeline does nothing
    assert not e.apply(cmd(Op.VISUAL_MODE, origin=Origin.SCHEDULER, value="curated")).accepted
    assert e.apply(cmd(Op.VISUAL_COLLECTION, value="calm")).accepted
    assert e.apply(cmd(Op.VISUAL_MODE, value="curated")).state.visual_mode is VisualMode.CURATED


def test_curated_needs_a_collection():
    e = Engine()
    ack = e.apply(cmd(Op.VISUAL_MODE, value="curated"))
    assert not ack.accepted and "collection" in ack.reason


def test_automation_advances_only_in_auto_or_curated_and_not_held():
    e = Engine()
    assert e.apply(sup(Op.VISUAL_PLAY, value="a", next_asset="b")).state.visual_current == "a"
    e.apply(cmd(Op.VISUAL_HOLD))
    assert not e.apply(sup(Op.VISUAL_PLAY, value="c")).accepted            # hold is latched
    e.apply(cmd(Op.VISUAL_RELEASE))
    assert e.apply(sup(Op.VISUAL_PLAY, value="c")).accepted
    e.apply(cmd(Op.VISUAL_MODE, value="manual"))
    assert not e.apply(sup(Op.VISUAL_PLAY, value="d")).accepted            # manual: operator only
    assert not e.apply(cmd(Op.VISUAL_PLAY, value="d")).accepted            # and the operator cues instead


def test_cue_is_a_latched_manual_override():
    e = Engine()
    e.apply(sup(Op.VISUAL_PLAY, value="a"))
    s = e.apply(cmd(Op.VISUAL_CUE, value="x")).state
    assert s.visual_current == "x" and s.visual_mode is VisualMode.MANUAL
    assert not e.apply(sup(Op.VISUAL_PLAY, value="b")).accepted            # stays until released
    e.apply(cmd(Op.VISUAL_MODE, value="auto"))
    assert e.apply(sup(Op.VISUAL_PLAY, value="b")).accepted


def test_skip_moves_on_even_while_held_but_not_in_manual():
    e = Engine()
    e.apply(sup(Op.VISUAL_PLAY, value="a", next_asset="b"))
    e.apply(cmd(Op.VISUAL_HOLD))
    s = e.apply(cmd(Op.VISUAL_SKIP, value="b", next_asset="c")).state
    assert (s.visual_current, s.visual_next, s.visual_hold) == ("b", "c", True)
    e.apply(cmd(Op.VISUAL_MODE, value="manual"))
    assert not e.apply(cmd(Op.VISUAL_SKIP, value="c")).accepted


def test_visual_kill_spares_music_purges_and_blocks_reentry():
    purged = []
    e = Engine(purge_buffer=purged.append)
    e.apply(cmd(Op.TAKE_SOURCE, source="live/a"))
    e.apply(cmd(Op.SELECT_VIDEO, source=VISUAL_PLAYER))
    e.apply(sup(Op.VISUAL_PLAY, value="a"))
    s = e.apply(cmd(Op.KILL_SOURCE, source=VISUAL_PLAYER)).state
    assert purged == [VISUAL_PLAYER]
    assert s.audio_bus == "live/a" and s.video_bus == SAFE_VIDEO and s.visual_current is None
    assert s.mode.value == "auto"                       # the rest of the programme is not forced to manual
    e.apply(cmd(Op.VISUAL_MODE, value="auto"))
    for c in (sup(Op.VISUAL_PLAY, value="b"), cmd(Op.VISUAL_CUE, value="b"),
              cmd(Op.SELECT_VIDEO, source=VISUAL_PLAYER)):
        assert not e.apply(c).accepted                  # VP-07: no re-entry until reauthorized
    assert not e.apply(cmd(Op.REAUTHORIZE_SOURCE, source=VISUAL_PLAYER, authorized=False)).accepted
    e.apply(cmd(Op.REAUTHORIZE_SOURCE, source=VISUAL_PLAYER))
    assert e.apply(cmd(Op.VISUAL_CUE, value="b")).accepted


def test_stop_latch_blocks_visual_changes_but_not_settings():
    e = Engine()
    e.apply(cmd(Op.STOP_ALL_OUTPUT))
    assert e.state.output is Output.STOPPED_LATCHED
    assert not e.apply(sup(Op.VISUAL_PLAY, value="a")).accepted
    assert not e.apply(cmd(Op.VISUAL_CUE, value="a")).accepted
    assert e.apply(cmd(Op.VISUAL_HOLD)).accepted
    assert e.apply(sup(Op.VISUAL_BLOCK, value=None)).accepted


def test_block_clears_only_the_named_clip():
    e = Engine()
    e.apply(sup(Op.VISUAL_PLAY, value="a", next_asset="b"))
    e.apply(cmd(Op.VISUAL_MODE, value="manual"))       # supervisor may still pull a lapsed clip
    s = e.apply(sup(Op.VISUAL_BLOCK, value="b")).state
    assert (s.visual_current, s.visual_next) == ("a", None)
    assert not e.apply(sup(Op.VISUAL_BLOCK, value="zzz")).accepted
    assert not e.apply(cmd(Op.VISUAL_BLOCK, value="a")).accepted        # automation only


# ------------------------------------------------------------------ library and selector
def asset(name, tmp, **kw):
    f = tmp / f"{name}.mp4"
    f.write_bytes(name.encode())
    a = {"file": f.name, "sha256": hashlib.sha256(name.encode()).hexdigest(), "title": name,
         "descriptors": [], "genres": [], "energy": 0.5, "motion": 0.3, "photosensitive_safe": True,
         "approved": True, "artists": [],
         "rights": {"uses": ["live"], "destinations": ["twitch"], "expires": "2027-01-01T00:00:00Z"}}
    for k, v in kw.items():
        if k in ("uses", "destinations", "expires"):
            a["rights"][k] = v
        else:
            a[k] = v
    return a


@pytest.fixture()
def lib(tmp_path):
    def make(assets, **doc):
        p = tmp_path / "library.json"
        p.write_text(json.dumps({"assets": assets, **doc}))
        return Library(p)
    return make


def test_eligibility_fails_closed(lib, tmp_path):
    L = lib({
        "ok": asset("ok", tmp_path),
        "unapproved": asset("unapproved", tmp_path, approved=False),
        "flashy": asset("flashy", tmp_path, photosensitive_safe=False),
        "norights": asset("norights", tmp_path, uses=[]),
        "otherdest": asset("otherdest", tmp_path, destinations=["mixcloud"]),
        "expired": asset("expired", tmp_path, expires="2026-12-01T00:00:00Z"),
        "noexpiry": asset("noexpiry", tmp_path, expires=None),
        "nochecksum": asset("nochecksum", tmp_path, sha256=None),
        "tampered": asset("tampered", tmp_path, sha256="0" * 64),
    })
    assert set(L.eligible("twitch", NOW)) == {"ok"}
    reasons = {i: a.eligibility("twitch", NOW) for i, a in L.assets.items()}
    assert reasons["expired"] == "rights expired" and reasons["tampered"] == "checksum mismatch"
    assert reasons["otherdest"] == "not cleared for twitch"
    assert L.eligible("unknown", NOW) == {}             # unknown destination: nothing


def test_two_destinations_need_rights_for_both(lib, tmp_path):
    L = lib({"twitch": asset("twitch", tmp_path), "both": asset("both", tmp_path, destinations=["twitch", "mixcloud"])})
    assert set(L.eligible("twitch+mixcloud", NOW)) == {"both"}
    assert L.assets["twitch"].eligibility("twitch+mixcloud", NOW) == "not cleared for mixcloud"


def test_broken_manifest_empties_the_pool(tmp_path):
    p = tmp_path / "library.json"
    p.write_text("{not json")
    L = Library(p)
    assert L.assets == {} and "unreadable" in L.error


def test_auto_prefers_profile_and_genre_and_explains(lib, tmp_path):
    L = lib({
        "geo": asset("geo", tmp_path, descriptors=["optical geometry"], genres=["techno"]),
        "nature": asset("nature", tmp_path, descriptors=["nature"]),
        "urban": asset("urban", tmp_path, descriptors=["urban", "optical geometry"]),
    }, profiles={"Kerri Chandler": {"prefer": ["optical geometry"], "exclude": ["urban"], "genres": ["techno"]}},
        collections={"default": {"items": ["nature"]}}, programme={"default_collection": "default"})
    sel = Selector(L, "twitch", seed=1).choose("kerri chandler", NOW)
    assert sel.asset == "geo" and not sel.fallback
    assert any("optical geometry" in r for r in sel.reasons) and any("excluded" in r for r in sel.reasons)


def test_low_confidence_or_no_match_uses_default_collection(lib, tmp_path):
    L = lib({"a": asset("a", tmp_path, descriptors=["nature"]), "b": asset("b", tmp_path)},
            profiles={"x": {"prefer": ["archival"], "genres": ["jazz"], "energy": 0.0}},
            collections={"default": {"items": ["b"]}}, programme={"default_collection": "default"},
            weights={"novelty": 0, "energy": 0})
    sel = Selector(L, "twitch").choose("x", NOW)
    assert sel.fallback and sel.asset == "b" and any("low confidence" in r for r in sel.reasons)


def test_artist_specific_visuals_win_for_that_artist_only(lib, tmp_path):
    L = lib({"mine": asset("mine", tmp_path, artists=["Honey Dijon"]), "gen": asset("gen", tmp_path)})
    s = Selector(L, "twitch")
    assert s.choose("Honey Dijon", NOW).asset == "mine"
    assert s.choose("Someone Else", NOW).asset == "gen"
    assert s.choose(None, NOW).asset == "gen"


def test_motion_limit_and_repeat_avoidance(lib, tmp_path):
    L = lib({"calm": asset("calm", tmp_path, motion=0.2), "calm2": asset("calm2", tmp_path, motion=0.3),
             "wild": asset("wild", tmp_path, motion=0.9)}, programme={"motion_max": 0.5})
    s = Selector(L, "twitch", seed=3)
    seen = []
    for _ in range(4):
        a = s.choose(None, NOW, current=seen[-1] if seen else None,
                     avoid={seen[-1]} if seen else set()).asset
        s.played(a)
        seen.append(a)
    assert "wild" not in seen and all(x != y for x, y in zip(seen, seen[1:]))


def test_curated_follows_order_and_skips_ineligible(lib, tmp_path):
    L = lib({"a": asset("a", tmp_path), "b": asset("b", tmp_path, approved=False), "c": asset("c", tmp_path)},
            collections={"set": {"label": "Set", "items": ["a", "b", "c", "missing"]}})
    s = Selector(L, "twitch")
    picks = [s.from_collection("set", NOW).asset for _ in range(4)]
    assert picks == ["a", "c", "a", "c"]
    peek = s.from_collection("set", NOW, advance=False)
    assert peek.asset == "a" and s.from_collection("set", NOW).asset == "a"
    assert s.from_collection("nope", NOW).fallback


def test_genres_never_hard_filter(lib, tmp_path):
    # An artist whose genre matches nothing still gets eligible visuals (VP-02: never restricts booking).
    L = lib({"a": asset("a", tmp_path, genres=["house"])}, profiles={"y": {"genres": ["uncategorised noise"]}})
    assert Selector(L, "twitch").choose("y", NOW).asset == "a"


def test_portal_genre_tags_join_the_curated_profile(lib, tmp_path):
    L = lib({"geo": asset("geo", tmp_path, genres=["techno"]), "warm": asset("warm", tmp_path, genres=["disco"])},
            profiles={"Honey Dijon": {"prefer": ["architectural"]}})
    L.set_external_profiles({"honey dijon": {"genres": ["Disco"]}, "Kerri Chandler": {"genres": ["techno"]}})
    p = L.profile_for("HONEY  DIJON")
    assert p.prefer == {"architectural"} and p.genres == {"disco"}
    assert L.profile_for("kerri chandler").genres == {"techno"}
    assert Selector(L, "twitch", seed=1).choose("Kerri Chandler", NOW).asset == "geo"
    assert Selector(L, "twitch", seed=1).choose("Honey Dijon", NOW).asset == "warm"


def test_flash_policy_warn_lets_a_measured_flashing_clip_play_and_says_so(lib, tmp_path):
    """Director, 20 Dec (D-016): blocking strobes is excessive for music-led programming; a warning suffices. Only the
    flash limit is relaxed: never measured, or refused for anything else, still never plays. "block" (and a Library
    built without a policy) keeps the earlier rule."""
    lib({"ok": asset("ok", tmp_path),
         "strobe": asset("strobe", tmp_path, photosensitive_safe=False, photosensitive_check="max 4.88 flashes/s in any grid cell"),
         "numeric": asset("numeric", tmp_path, photosensitive_safe=False, flashes_per_s=3.0),
         "bright": asset("bright", tmp_path, photosensitive_safe=False,
                         photosensitive_check="max 0.40 flashes/s in any grid cell; peak brightness 0.70"),
         "freetext": asset("freetext", tmp_path, photosensitive_safe=False, photosensitive_check="pending formal test"),
         "unmeasured": asset("unmeasured", tmp_path, photosensitive_safe=False)})
    L = Library(tmp_path / "library.json", "warn")
    assert set(L.eligible("twitch", NOW)) == {"ok", "strobe", "numeric"}
    assert L.assets["strobe"].flashing and L.assets["numeric"].flashing and not L.assets["ok"].flashing
    assert not L.assets["bright"].flashing                       # refused for brightness, not flashing
    assert L.assets["bright"].eligibility("twitch", NOW) == "not cleared as photosensitive-safe"
    for i in ("freetext", "unmeasured"):
        assert L.assets[i].eligibility("twitch", NOW) == "no flash measurement recorded"
    B = Library(tmp_path / "library.json", "block")
    assert set(B.eligible("twitch", NOW)) == {"ok"} and set(Library(tmp_path / "library.json").eligible("twitch", NOW)) == {"ok"}
    assert B.assets["strobe"].eligibility("twitch", NOW) == "not cleared as photosensitive-safe"
    with pytest.raises(ValueError):
        Library(tmp_path / "library.json", "off")
    # The same rule decides what Master Control and the portal offer for approval.
    from club66_engine.visuals import approvable
    doc = json.loads((tmp_path / "library.json").read_text())["assets"]
    assert {i for i, a in doc.items() if approvable(a, "warn")} == {"ok", "strobe", "numeric"}
    assert {i for i, a in doc.items() if approvable(a, "block")} == {"ok"}


def test_flash_policy_is_read_once_and_checked(monkeypatch):
    from club66_engine.visuals import flash_policy
    monkeypatch.delenv("CLUB66_FLASH_POLICY", raising=False)
    assert flash_policy() == "warn"
    monkeypatch.setenv("CLUB66_FLASH_POLICY", " Block ")
    assert flash_policy() == "block"
    monkeypatch.setenv("CLUB66_FLASH_POLICY", "off")
    with pytest.raises(ValueError, match="use warn or block"):
        flash_policy()
