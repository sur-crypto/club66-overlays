"""Engine safety rules — AT-05, AT-06, AT-07 (logic level; media-level proofs come in Gate I/II)."""

import itertools

from club66_engine.state import (
    SAFE_AUDIO, SAFE_VIDEO, Command, Engine, Mode, Op, Origin, Output,
)

_k = itertools.count()


def cmd(op, origin=Origin.OPERATOR, authorized=True, **kw):
    return Command(op=op, origin=origin, actor="test", idempotency_key=f"k{next(_k)}", authorized=authorized, **kw)


def test_audio_and_video_buses_are_independent():
    e = Engine()
    e.apply(cmd(Op.TAKE_SOURCE, source="live/artist-a"))
    e.apply(cmd(Op.SELECT_VIDEO, source="playlist:night"))
    assert e.state.audio_bus == "live/artist-a"
    assert e.state.video_bus == "playlist:night"   # AT-03: music uninterrupted


def test_kill_source_purges_buffer_and_blocks_until_reauthorized():
    purged = []
    e = Engine(purge_buffer=purged.append)
    e.apply(cmd(Op.TAKE_SOURCE, source="live/a"))
    ack = e.apply(cmd(Op.KILL_SOURCE, source="live/a"))
    assert ack.accepted and purged == ["live/a"]
    assert (e.state.audio_bus, e.state.video_bus) == (SAFE_AUDIO, SAFE_VIDEO)
    assert e.state.mode is Mode.MANUAL

    assert not e.apply(cmd(Op.TAKE_SOURCE, source="live/a")).accepted
    assert not e.apply(cmd(Op.SELECT_AUDIO, source="live/a")).accepted
    e.apply(cmd(Op.REAUTHORIZE_SOURCE, source="live/a"))
    assert e.apply(cmd(Op.TAKE_SOURCE, source="live/a")).accepted


def test_kill_only_clears_the_bus_carrying_the_source():
    e = Engine()
    e.apply(cmd(Op.SELECT_AUDIO, source="live/a"))
    e.apply(cmd(Op.SELECT_VIDEO, source="playlist:x"))
    e.apply(cmd(Op.KILL_SOURCE, source="live/a"))
    assert e.state.audio_bus == SAFE_AUDIO and e.state.video_bus == "playlist:x"


def test_stop_all_latches_and_requires_explicit_authorized_resume():
    e = Engine()
    e.apply(cmd(Op.TAKE_SOURCE, source="live/a"))
    e.apply(cmd(Op.SPONSOR_LAYER, value="camp-1"))
    e.apply(cmd(Op.STOP_ALL_OUTPUT, origin=Origin.EMERGENCY_CONSOLE))
    assert e.state.output is Output.STOPPED_LATCHED and e.state.sponsor_campaign is None

    # Nothing else can bring it back.
    assert not e.apply(cmd(Op.TAKE_SOURCE, source="live/a")).accepted
    assert not e.apply(cmd(Op.SET_MODE, origin=Origin.SCHEDULER, value="auto")).accepted
    assert not e.apply(cmd(Op.RESUME, authorized=False)).accepted
    assert not e.apply(cmd(Op.RESUME, origin=Origin.SCHEDULER)).accepted

    ack = e.apply(cmd(Op.RESUME))
    assert ack.accepted and e.state.output is Output.ON
    # AT-07: no source is restored automatically.
    assert (e.state.audio_bus, e.state.video_bus) == (SAFE_AUDIO, SAFE_VIDEO)


def test_scheduler_cannot_override_manual_or_issue_safety_commands():
    e = Engine()
    e.apply(cmd(Op.SET_MODE, value="manual"))
    e.apply(cmd(Op.TAKE_SOURCE, source="live/operator-choice"))
    assert not e.apply(cmd(Op.TAKE_SOURCE, origin=Origin.SCHEDULER, source="live/next")).accepted
    assert e.state.audio_bus == "live/operator-choice"
    assert not e.apply(cmd(Op.STOP_ALL_OUTPUT, origin=Origin.SCHEDULER)).accepted
    # The scheduler cannot flip itself back to AUTO either.
    assert not e.apply(cmd(Op.SET_MODE, origin=Origin.SCHEDULER, value="auto")).accepted
    assert e.state.mode is Mode.MANUAL


def test_commands_are_idempotent():
    e = Engine()
    c = cmd(Op.TAKE_SOURCE, source="live/a")
    first = e.apply(c)
    again = e.apply(c)
    assert again.duplicate and again.state.version == first.state.version == 1


def test_sponsor_layer_blocked_in_emergency():
    e = Engine()
    e.apply(cmd(Op.STOP_ALL_OUTPUT))
    e.apply(cmd(Op.RESUME))
    assert e.apply(cmd(Op.SPONSOR_LAYER, value="camp-1")).accepted
    e.apply(cmd(Op.STOP_ALL_OUTPUT))
    assert e.state.sponsor_campaign is None


def test_every_command_is_audited_with_before_and_after():
    log = []
    e = Engine(audit=lambda c, b, a, ack: log.append((c.op, b.version, a.version, ack.accepted)))
    e.apply(cmd(Op.TAKE_SOURCE, source="live/a"))
    e.apply(cmd(Op.RESUME))  # rejected: not stopped
    assert log == [(Op.TAKE_SOURCE, 0, 1, True), (Op.RESUME, 1, 1, False)]


def test_graphics_on_off_and_cleared_by_stop_and_kill():
    e = Engine()
    e.apply(cmd(Op.TAKE_SOURCE, source="live/a"))
    e.apply(cmd(Op.SET_ARTIST, source="live/a", value="Illé"))
    e.apply(cmd(Op.GRAPHIC_ON, value="bug"))
    e.apply(cmd(Op.GRAPHIC_ON, value="card:live/a"))
    assert e.state.graphics == {"bug", "card:live/a"}
    e.apply(cmd(Op.GRAPHIC_OFF, value="bug"))
    assert e.state.graphics == {"card:live/a"}
    e.apply(cmd(Op.KILL_SOURCE, source="live/a"))
    assert e.state.graphics == frozenset()
    e.apply(cmd(Op.GRAPHIC_ON, value="bug"))
    e.apply(cmd(Op.STOP_ALL_OUTPUT))
    assert e.state.graphics == frozenset()
    assert not e.apply(cmd(Op.GRAPHIC_ON, value="bug")).accepted      # refused while stopped
    assert e.apply(cmd(Op.GRAPHIC_OFF)).accepted                      # clearing is always allowed


def test_scheduler_cannot_change_graphics_in_manual():
    e = Engine()
    e.apply(cmd(Op.SET_MODE, value="manual"))
    assert not e.apply(cmd(Op.GRAPHIC_ON, origin=Origin.SCHEDULER, value="bug")).accepted


def test_artist_names_and_cards():
    e = Engine()
    assert not e.apply(cmd(Op.GRAPHIC_ON, value="card:live/a")).accepted        # no name yet
    e.apply(cmd(Op.SET_ARTIST, source="live/a", value="  Kerri Chandler "))
    assert e.state.artist("live/a") == "Kerri Chandler"
    assert e.apply(cmd(Op.GRAPHIC_ON, value="card:live/a")).accepted
    e.apply(cmd(Op.SET_ARTIST, source="live/a", value=""))                       # clearing the name
    assert e.state.artist("live/a") is None and "card:live/a" not in e.state.graphics
    e.apply(cmd(Op.STOP_ALL_OUTPUT))
    assert e.apply(cmd(Op.SET_ARTIST, source="live/b", value="Next Up")).accepted  # names can be set while stopped


def test_preview_bus_never_changes_what_is_on_air():
    e = Engine()
    e.apply(cmd(Op.TAKE_SOURCE, source="live/a"))
    assert e.apply(cmd(Op.PREVIEW_SOURCE, source="live/b")).accepted
    assert e.state.preview == "live/b" and (e.state.audio_bus, e.state.video_bus) == ("live/a", "live/a")


def test_take_preview_by_kind_of_input():
    e = Engine()
    for how, src, buses in (("av", "live/b", ("live/b", "live/b")), ("picture", "live/vj-a", ("live/b", "live/vj-a")),
                            ("sound+visuals", "file:a", ("file:a", "visual:player")), ("safe", "safe", (SAFE_AUDIO, SAFE_VIDEO))):
        e.apply(cmd(Op.PREVIEW_SOURCE, source=src))
        assert e.apply(cmd(Op.TAKE_PREVIEW, source=src, value=how)).accepted, how
        assert (e.state.audio_bus, e.state.video_bus) == buses, how


def test_take_preview_refused_when_empty_killed_or_stopped_and_preview_allowed_while_stopped():
    e = Engine()
    assert not e.apply(cmd(Op.TAKE_PREVIEW, source=None, value=None)).accepted
    e.apply(cmd(Op.PREVIEW_SOURCE, source="live/a"))
    e.apply(cmd(Op.KILL_SOURCE, source="live/a"))
    assert not e.apply(cmd(Op.TAKE_PREVIEW, source="live/a", value="av")).accepted
    e.apply(cmd(Op.STOP_ALL_OUTPUT))
    assert e.apply(cmd(Op.PREVIEW_SOURCE, source="live/b")).accepted          # checking the next source is safe
    assert not e.apply(cmd(Op.TAKE_PREVIEW, source="live/b", value="av")).accepted
    assert e.state.output is Output.STOPPED_LATCHED


def test_scheduler_cannot_take_preview_in_manual():
    e = Engine()
    e.apply(cmd(Op.SET_MODE, value="manual"))
    e.apply(cmd(Op.PREVIEW_SOURCE, source="live/b"))
    assert not e.apply(cmd(Op.TAKE_PREVIEW, origin=Origin.SCHEDULER, source="live/b", value="av")).accepted


def test_layers_on_air_and_the_logo_gives_way_to_up_next():
    """Graphics layers (playout.layer_shown): the CLUB66 logo and Up next share the bottom-right corner, so the logo
    steps aside while Up next is on and comes back after it (they overlapped in every look, 24 Dec)."""
    import pytest
    pytest.importorskip("gi")
    from club66_engine.playout import VISUAL_PLAYER, layer_shown
    e = Engine()
    e.apply(cmd(Op.SELECT_VIDEO, source=VISUAL_PLAYER))
    e.apply(cmd(Op.GRAPHIC_ON, value="bug"))
    assert layer_shown("bug", False, e.state)
    e.apply(cmd(Op.GRAPHIC_ON, value="upnext"))
    assert layer_shown("upnext", False, e.state) and not layer_shown("bug", False, e.state)
    e.apply(cmd(Op.GRAPHIC_OFF, value="upnext"))
    assert layer_shown("bug", False, e.state)
    assert not layer_shown("bug", False, e.state, clean=True)              # Clean picture: nothing
    # The camera credit: over the visual player only, while its picture is on.
    assert layer_shown("camcap", False, e.state, camcap_for="cam-1") and not layer_shown("camcap", False, e.state)
    e.apply(cmd(Op.SELECT_VIDEO, source="station:loop"))
    assert not layer_shown("camcap", False, e.state, camcap_for="cam-1") and not layer_shown("bug", False, e.state)
    # "Next set" only over the intermission loop, once drawn; nothing over the safe slate; the partner credit only
    # while authorised, and never in an emergency (stop).
    assert layer_shown("next", False, e.state, next_ready=True) and not layer_shown("next", False, e.state)
    e.apply(cmd(Op.SELECT_VIDEO, source=VISUAL_PLAYER))
    assert not layer_shown("next", False, e.state, next_ready=True)
    e.apply(cmd(Op.SPONSOR_LAYER, value="camp-1"))
    assert layer_shown("sponsor", False, e.state) and layer_shown("logo-always", True, e.state)
    e.apply(cmd(Op.SELECT_VIDEO, source=SAFE_VIDEO))
    assert not layer_shown("logo-always", True, e.state) and not layer_shown("sponsor", False, e.state)
    e.apply(cmd(Op.STOP_ALL_OUTPUT))
    assert not any(layer_shown(g, True, e.state, next_ready=True, camcap_for="c") for g in ("sponsor", "next", "camcap", "bug"))
