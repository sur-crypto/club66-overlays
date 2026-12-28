# Offline ISF loops (VIDVOX ISF-Files through the existing JS ISF renderer)

Pinned `interactive-shader-format` 2.8.1 (ISC) runs the inspected VIDVOX shaders (MIT, commit 395072d, blob IDs
checked by `fetch.sh`) in a headless browser over the Director's footage, frame by frame. A virtual clock in the page
(Date.now advances exactly 1/30 s per frame) keeps time-based shaders correct offline; canvases are opaque.
Same harness as `../textmode_offline/render.cjs` (loopback only, every other request blocked).

    ./fetch.sh
    node render.cjs site out.mp4 'src=clip.webm&chain=[["Chromatic Aberration.fs",{"amount":0.03}]]&mod=[[0,"amount",0.01,0.06,7]]' 15

`chain` is a JSON list of [shader file, {input: value}]; `mod` gives slow cosine modulation [step, input, min, max,
period s] (no audio coupling). Output is an ordinary clip for `load-loops.sh` (photosafe). Bad TV and Broken LCD stay
held (attribution/flicker review). Engine unchanged.

Attribution (kept here per the MIT notices; no on-screen credit, Sophia ruling, audit §22): Chromatic Aberration and
Circular Feedback Mask by VIDVOX; Channel Slide by zoidberg; ISF-Files © VIDVOX, MIT. Renderer: interactive-shader-format
(msfeldstein), ISC.

## FX looks on the CLUB66 studies (28 Dec, preview only)

The Director asked for effects on the five-row flat studies. These are previews: nothing is admitted to the library.
The new effects are candidates at the same pinned commit, fetched by `CANDIDATES=1 ./fetch.sh` with their blob IDs
checked. They still need inspection (Marcus) and a ruling (Sophia).

| Look | Study | Chain | Flashes/s | Columns >5 pairs |
|---|---|---|---|---|
| Lens bulge | Bubble Chain | Bump Distortion (level 0.1–0.5 over 8 s, radius 0.45), Chromatic Aberration 0.015 | 1.5 | 8% |
| Soft RGB trails | Split and Merge | ffmpeg `lagfun` per channel (decay R 0.80, G 0.88, B 0.94) | 0.5 | 9% |
| Neon trails | Split and Merge | the trails above, then Glow 0.6 | 0.5 | 7% |
| Mirror tunnel | Jelly Pills | Mirror (horizontal), Circular Feedback Mask (style 4, twirl 0.01 one way) | 1.5 | 16% |
| Bloom | Jelly Pills | Bloom (12, intensity 0.5–0.9 over 8 s), Chroma Zoom (G 1.006, B 1.012) | 1.5 | 14% |

The stripe figures come from `../studies/stripes.py`; the limit is 25% for a pattern that changes.

- **Trails:** VIDVOX "RGB Trails 3.0" renders black here, because its float accumulation buffer is not supported by
  the software GPU. The trails are made with ffmpeg instead, with the colour planes split, decayed and merged back:

      ffmpeg -i in.webm -filter_complex "[0]format=gbrp,extractplanes=r+g+b[r][g][b];[r]lagfun=decay=0.80[r2];[g]lagfun=decay=0.88[g2];[b]lagfun=decay=0.94[b2];[g2][b2][r2]mergeplanes=0x001020:gbrp,format=yuv420p" out.webm

  `extractplanes` returns the planes in its own fixed order (r, g, b) whatever order they are listed in.
- **Left out:**
  - a four-way mirror: the rows flow in from both sides, so it is not one-way flow, and 59% of its pixel rows are
    dense;
  - the mirror tunnel's twirl swinging both ways, which counts as reversing;
  - Bloom on Morph Sheet's bright sheet, which washes out;
  - Channel Slide on Morph Sheet, which left green smears;
  - Ripples, which zoomed into one blob.
- **Before any look is used on air:** inspection and admission, then rendering as seamless loops (`load-loops.sh`,
  photosafe).
- **Attribution** (MIT, kept here): Bloom, Glow, Mirror by VIDVOX; Bump Distortion by carter rosenberg; Chroma Zoom by
  toneburst.
