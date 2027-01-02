# New Year stream (one-off)

Requested by the Director on 1 Jan 2027, then postponed the same day ("let's wait"). The Director may replace the
TWO YEARS mix with a new mix or a dozen new tracks.

## What it's made of

- **Look:** Spectrum, the new colours ("not red, our new colours").
  - The screens read CLUB66 · 2027 · 01.01.2027; Starting soon and End say HAPPY NEW YEAR.
  - `screens/` holds the three clean station screens (168 s each, with the bed).
  - They were built by `tools/build_station_sets27.sh '2027' '01.01.2027' spectrum`, in a scratch copy of station/sets
    with the status words changed for this stream only.
- **Pictures:** weather and space, in place of the Envato clips. All are public domain: NOAA GOES-West and GOES-East,
  NASA SDO and NASA EPIC.
  - `recipe/build_space.py` downloads the agencies' own files and builds eight loops.
  - `credits/` holds each loop's credit: micro meta on paper tabs (cards27.render_camera27, Fog). NOAA/NESDIS STAR
    requires its credit; NASA asks for its own.
- **The analog instrument, the whole time** (Director, 1 Jan): every loop and screen goes through PERFORM's composite
  signal chain, with the heavy bending from the Director's mock: timebase 30, wow 50, jitter 40, bentSignal 35,
  vbend 40, ghost 15.
  - The chain is `platform/engine/perform/signal.js` and `controls.js` on `feature/perform-analog-lab` (f798c92).
  - The driver is `tools/perform_bend.cjs`.
  - `recipe/bend_air.py` bends the loops and puts each credit on after the bend, so it stays crisp.
  - `recipe/bend_screens.py` bends the screens and keeps their sound.

## Why the bent files aren't here

Analog noise barely compresses: each bent screen is 120 to 160 MB, past GitHub's 100 MB limit. Git holds everything
that makes them. They rebuild in about a minute per screen.

## To rebuild

Put these side by side in one folder:

1. `recipe/*.py`;
2. `credits/`;
3. `screens/`;
4. a `perform/` folder with signal.js and controls.js (from the branch above) and tools/perform_bend.cjs.

Then run:

```
python3 build_space.py && python3 bend_air.py && python3 bend_screens.py
```

You need Python 3.9+ with Pillow, plus node and ffmpeg. The last build was made on the Director's Mac.

## Played by the music (Director: "isn't it supposed to be live with the music?")

The bakes above are a steady character. The stream's picture is rendered against the final audio with
`tools/perform_music.cjs`: PERFORM's own analyser settings, ear (listen.js) and knobs (modulate), plus the sound on the
deflection.

**Preview** (`recipe/music_preview.py`): 45 s of the TWO YEARS mix from 20:00.
- The picture follows the mix: bass repeats every 0.500 s, its 120 BPM, and bend swings 0–80.
- The look: heavy bending, H AUDIO 30, V AUDIO 20, the kick on bend at 80.

**Flashes:** with the kick on bend 80, the red Sun (SDO 304) flashed saturated red 6 to 7 times a second. The limit is 3;
the Earth and California loops stayed at 1.0 to 1.5.
- `recipe/sun_variant.py` measured each setting on the Sun: the sound on the deflection alone, 0; the kick on bend 40,
  3.0; on bend 25, 1.0; on drive 80, 0.
- The preview gives the Sun bend 25 (`parts`), and then measures max 2.0 flashes/s.
- Under the Director's policy (warn, don't block) he can choose 80 with an audience warning instead.

**Timing:** the preview rendered at about 7x real time on the Director's Mac, so an hour takes hours. Render it in
parallel parts, once the music is final.

## Longer clips, a slow zoom, the glitch varied with normal (Director: "try longer clips of the graphics and slowly zoom in on them; vary the glitch with normal too")

`recipe/long_preview.py` makes a 2 min preview with the TWO YEARS mix from 20:00: California for 60 s, then the Earth for 60 s.
- **Longer:** every frame of the last 48 h (California 577, the Earth 288), at 60 s a clip, blended to 30 fps.
- **Zoom:** slow and sub-pixel (ffmpeg perspective, cubic), at a steady perceived speed: 1.5x into the LA lights, 1.6x
  into the disk.
- **Variation,** section by section with 2 s eased changes:
  - NORMAL: the clean 1080p picture.
  - KICK: the clean picture, with the glitch ghosting through on each kick (PERFORM's BASS).
  - GLITCH: PERFORM in full.
  - In the preview: normal 46%, glitch 32%, kick the rest.
- **Flashes:** a full-strength kick swing (up to all glitch) measured 4.5 to 5 flashes/s over California and the Earth.
  `recipe/kick_test.py` measured each strength: half (at most 50% glitch) 0.5; a third 0.5 to 1.0. The preview uses
  half and measures max 1.0 flashes/s in every section.

## The card: SYNTHETIC DREAMS (Director, 1 Jan 2027)

Director: "SYNTHETIC DREAMS is much stronger. It gives the broadcast its own identity while introducing the potential
album title without formally announcing the album."

- **Show:** SYNTHETIC DREAMS · PARADISEXCLUB · 01.01.2027 — 22:00 PT · "An experiment in electronic music." (before: "A preview of unreleased music.", then "A 35-minute set of new original music.")
- **Files:** `card/synthetic-dreams-4x5.png` (1080×1350, the event flyer) and `card/synthetic-dreams-9x16.png`
  (1080×1920, stories).
- **How it's made:** the Spectrum poster from station/sets (`poster.cjs`), in a copy with `card/poster-lines.patch`,
  which lets the poster's lines break at `|`. The design system itself is unchanged.
  - Query: `set=C&screen=poster&num=SYNTHETIC|DREAMS&date=PARADISEXCLUB|01.01.2027 — 22:00 PT&site=AN EXPERIMENT IN|ELECTRONIC MUSIC|CLUB66.TV`
  - Checked: nothing touches the frame's edge.
