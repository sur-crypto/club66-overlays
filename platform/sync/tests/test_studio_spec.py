"""Event Studio graphics spec: card repeat entered in minutes, stored in seconds for the engine."""
from club66_sync.studio import DEFAULT_SPEC, clean_spec

BASE = dict(card_label="Now playing", sub_line="Club66 · {series} · club66.tv", intermission="Next set loading",
            accent="ink", auto_card_s="20")


def test_repeat_defaults_off():
    spec, errs = clean_spec(BASE)
    assert not errs and spec["auto_card_every_s"] == 0 and DEFAULT_SPEC["auto_card_every_s"] == 0


def test_repeat_minutes_to_seconds_and_bounds():
    assert clean_spec({**BASE, "auto_card_every_min": "3"})[0]["auto_card_every_s"] == 180
    assert clean_spec({**BASE, "auto_card_every_min": "1.5"})[0]["auto_card_every_s"] == 90
    assert clean_spec({**BASE, "auto_card_every_min": "99"})[0]["auto_card_every_s"] == 1800
    spec, errs = clean_spec({**BASE, "auto_card_every_min": "often"})
    assert errs and spec["auto_card_every_s"] == 0


def test_upnext_minutes_to_seconds():
    spec, errs = clean_spec({**BASE, "upnext_window_min": "15", "upnext_every_min": "3"})
    assert not errs and spec["upnext_window_s"] == 900 and spec["upnext_every_s"] == 180
    assert clean_spec(BASE)[0]["upnext_window_s"] == 0
