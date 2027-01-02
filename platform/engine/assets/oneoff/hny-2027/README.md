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
