# CLUB66 studies: circles and pills (27 Dec 2026)

CLUB66's own generative studies, as ISF shaders. ISF is the Interactive Shader Format VDMX, Resolume and others read.
The Director asked for this after looking at a Berlin studio's (Teknosis) generative studies: "build some out, I like
the shapes like circles, pills, not the flowers stuff; use libraries if they exist".

## The studies

All twelve are in `shaders/`. Each is a seamless loop: every movement completes a whole number of cycles per
`loopSeconds`.

They are faster after the Director's note ("they're faster, morphing, scrolling"; "a bit slow"). Speed is capped only
by the flash limit, which every render measures.

**Direction (Director, 28 Dec):** "the last three are the best direction-wise": Pill Grid, Halftone Drift and Bead
Tide. That means 3D spheres and pills, fields with depth, and steady flow. "3, 4, 5 were beautiful, keep."
- **Kept unchanged:** Pill Grid, Halftone Drift and Bead Tide.
- **Reworked** ("should scroll horizontally, more pulsing and interesting"): Pill Lanes, now with depth and
  beat pulses, and Liquid Pills, now sideways and pumping on the beat.
- **New in that direction** ("let's go", 28 Dec): Halftone Tunnel, Pill Tide and Pill Helix.
- **The reference, described by the Director** (28 Dec): "flat; they don't move with depth, just scroll sideways; the fun
  is in their morphing". So a flat set was added: Split and Merge, Bubble Chain and Jelly Pills.
- **The Director then sent four frames of the studio's "Dots" reel.** It is a full-frame surface, like a stretched
  sheet with circles pressed into it, rows sliding and colour shifting. Morph Sheet takes the technique: a full-frame
  height field, its colour from the slope. It does not copy the piece: one sheet flowing one way, not rows sliding
  against each other; morphing shapes; CLUB66 palettes.
- **"I like them in straight paths"** (Director, 28 Dec): in the flat set the shapes keep to straight lanes. Nothing
  sways or turns off its lane. The split happens along the lane, and in place of the turn one half swells as the
  other shrinks.
- **"Closer so it's more rows like our reference"** (Director, 28 Dec): the flat set has five close rows, the shapes
  nearly filling their lanes and spaced about two widths apart along them, as in the reference. Five, not the
  reference's seven: more rows of repeated shapes would be a stripe pattern under ITU-R BT.1702.
- **Peer reviews** are briefed with the reference screenshots and this direction (Director: "so they know what we're
  going for"), and still check for closeness to any particular reference piece.

| Study | What it does | Motion, for BT.1702 | Rendered in |
| --- | --- | --- | --- |
| Pill Lanes | Five rows of pills scrolling sideways with depth: far rows small and slow at the top, near rows large and fast at the bottom (parallax). They pulse on a 120 BPM beat that ripples down the rows (size, never brightness). | one-way flow, five rows | citrus, 30 s, motion blur |
| Liquid Pills | A woven field of large pills scrolling sideways. On every beat (120 BPM), alternate pills shoot out, merge with their neighbours like liquid and pull back (Quilez's smooth minimum). | one-way flow, about four across | sunset bloom, 16 s |
| Pill Grid | A grid of large pills, five across at most, bleeding off the frame. Each tumbles in 3D and snaps between a sphere and a long pill, in a ripple from the centre, settling with a small overshoot. | in place, five columns | candy, 16 s |
| Halftone Drift | A hexagonal field of spheres sized like a halftone print. The whole field scrolls upward, the sizes travelling with it. | one-way flow | pacific dusk, 12 s |
| Bead Tide | Beads on a rolling surface, streaming towards the viewer out of a fogged distance. | one-way flow, out of the screen | citrus, 16 s |
| Halftone Tunnel (new) | A gently curving tunnel lined with spheres sized like a halftone print in spiral bands (each band its own colour), flowing towards the viewer; the far end wanders as the tunnel bends. | one-way flow, out of the screen | sunset bloom, 16 s |
| Pill Tide (new) | Short pills on a rolling surface, streaming towards the viewer, each tumbling and stretching between a sphere and a pill as it comes. | one-way flow, out of the screen | candy, 16 s |
| Pill Helix (new) | Three double spirals of pills rising steadily through the frame, turning in 3D: pills on the far side pass behind those on the near side. Replaces Pill Cascade, which the review found too close to the reference's scattered capsules and to Pill Grid. | one-way flow upward, at most six across | pacific dusk, 16 s |
| Split and Merge (flat) | Five close rows of shapes, nearly filling their lanes, scrolling sideways on straight lanes. A morph travels along each row as a wave, a second per stage: a circle stretches into a pill and pinches in two, one half swells as the other shrinks, and they melt back, with a small overshoot; split halves just meet their neighbours. True 3D shading of the melted shape. | one-way flow, five rows, about five across | sunset bloom, 16 s |
| Bubble Chain (flat) | Five close chains of fused bubbles on straight lanes, scrolling sideways. Swells travel with the flow; between them the chain pinches until it breaks into droplets, which fuse again. True 3D shading; colour blends where bubbles fuse. | one-way flow, five rows | pacific dusk, 16 s |
| Jelly Pills (flat) | Five close rows of pills sliding sideways. On the beat each snaps between a sphere and a pill with a small overshoot and wobbles like jelly, keeping its volume; the snap travels along each row as a wave. | one-way flow, five rows, about five across | citrus, 16 s |
| Morph Sheet (flat, full frame) | One continuous sheet flowing sideways, with shapes pressed up into it in five close, straight lanes, about two widths apart along each. A morph crosses the sheet as a wave: a circle stretches into a pill and pinches in two, one half swells as the other shrinks, and they melt back. Shapes that meet melt into one; the sheet is drawn up around them and tents between neighbours. The colour comes from the slope and drifts through the palette. True 3D shading; one colour per shape. | one-way flow, five rows | sunset bloom, 16 s |

**Inputs, as ISF:**
- three colours (`colorA` to `colorC`), from the station's palettes;
- `drive`, 0 to 1: the music's strength, from size, swell or stretch;
- `loopSeconds`.

**Look:**
- Pills and spheres are real 3D forms, from Inigo Quilez's ray–capsule and ray–sphere intersections (MIT), seen
  straight on.
- Their edges are anti-aliased from the exact silhouette: the 2D distance to the projected axis.
- Colour follows the form: the palette ramp, in bands, is read by how far the surface turns from the viewer, and
  rolls round each shape as it spins.
- A clay diffuse light comes from the upper left, in screen space whatever the object does, with a highlight tinted
  by the surface and a rim of the opposite colour.
- The background is near black, so the colour carries the picture.

## Tools: existing ones, not new ones

- **Renderer:** `fetch.sh` gets the same pinned ISF renderer as `../isf_offline`: interactive-shader-format 2.8.1,
  ISC, same digest.
- **`render.cjs`** renders one study offline at full size, frame by frame, in headless Chromium. It uses a virtual
  clock, is loopback only and blocks every other request; frames are read from the canvas itself.
- **Motion blur:** `sub=N` averages N sub-frames over half a frame interval, like a 180° shutter.
- **`render_studies.py <out dir>`** renders every study as one loop in a CLUB66 palette, with `drive` breathing once
  per loop. It measures each loop with `photosafe.analyse`, the clip library's own check (flashes, brightness,
  motion), and with a full-size colour seam check: last frame to first, against ordinary frame steps.
  photosafe's own seam figure is brightness at 64 × 36 and missed a colour jump. It writes `report.json`.
- **To the library:** loops enter it only through the usual admission (`load-loops.sh`, photosafe, review). For
  recorded sets, `../beatsync` already cuts admitted clips on the beat.
- **Considered and not used:**
  - **Skia (skia-python):** about 31 ms a frame at 640 × 360 on the server's kind of CPU, with soft shadows.
  - **Drawing live in the engine:** a hand-written numpy renderer was prototyped, then set aside in favour of
    standard shaders.
  - **The engine's GL path (GStreamer `glshader`):** it runs these shaders live; measured on CPU-only Mesa at 8 ms a
    frame at 640 × 360 and 17 ms at 720p, using all four cores. It stays an option for a machine with a GPU.
  - Offline loops cost nothing on show night.

## Photosensitivity

Research, 27 Dec, sources in the record:

- **ITU-R BT.1702-3** counts rows of repeated elements, such as polka dots or rows of shapes, as stripes. More than
  five light-dark pairs is harmful:
  - when the pattern is still over 40 % of the screen;
  - or when it oscillates, changes direction, flashes or reverses contrast over 25 %.
- **Exempt:** a pattern that flows smoothly across, into or out of the screen in one direction.
- **So, in these studies:**
  - the grid that moves in place has five columns at most, and Liquid Pills about four across;
  - the lanes are five rows: the rows stand still while their pills flow, so they count as bars;
  - the dense fields only ever flow one way, as a whole;
  - nothing reverses or flashes;
  - `drive` changes size, never brightness.
- **WCAG 2.3.1 flash limit** (3 a second) and BT.1702's flash rules: measured on every render by
  `photosafe.analyse`.

## What was looked at, and what was left alone

The reference was two screenshots of Teknosis's Instagram grid; the reels themselves could not be fetched. These are
common techniques, used here:
- shaded spheres and capsules;
- colour from the surface's facing;
- halftone size gradients;
- grids;
- near-black grounds;
- seamless loops.

Left alone as that studio's own pieces:
- scattered two-tone capsules tumbling on black;
- a single glowing pill-shaped ring;
- a round cluster of spheres;
- stripe and ray fields;
- flowers on stems and stacked floral towers;
- their colour pairings.

CLUB66's studies use their own compositions (lanes, switchboard, morph grid, flowing halftone, tide) and CLUB66's
palettes. Licensing their actual work is a separate route: the Director is messaging them.

## Rendered loops (29 Dec): all twelve pass

From `render_studies.py`, after the precision fix, the five-row flat set and Pill Tide's row-period fix. A seam
ratio near 1 means the last frame flows into the first like any other step.

| Study | Master | Loop | Flashes/s (limit 3) | Peak brightness | Motion | Seam / frame step | SHA-256 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pill Grid | `club66-study-pill-grid-candy.mp4` | 16 s | 0.5 | 1.00 | 0.03 | 0.71 | 6cdf81c6989c… |
| Halftone Drift | `club66-study-halftone-drift-pacific-dusk.mp4` | 12 s | 0.5 | 0.94 | 0.20 | 1.00 | 54efbdaf0506… |
| Bead Tide | `club66-study-bead-tide-citrus.mp4` | 16 s | 0.5 | 0.89 | 0.10 | 1.00 | 505a3447305a… |
| Jelly Pills | `club66-study-jelly-pills-citrus.mp4` | 16 s | 1.5 | 0.91 | 0.26 | 0.99 | ce1cdb03e67e… |
| Morph Sheet | `club66-study-morph-sheet-sunset-bloom.mp4` | 16 s | 0.5 | 0.75 | 0.11 | 1.00 | 7d37bc8fba69… |
| Split and Merge | `club66-study-split-and-merge-sunset-bloom.mp4` | 16 s | 0.0 | 0.89 | 0.20 | 0.99 | f89eca39e713… |
| Bubble Chain | `club66-study-bubble-chain-pacific-dusk.mp4` | 16 s | 1.0 | 0.97 | 0.25 | 1.00 | 4697b9362e53… |
| Halftone Tunnel | `club66-study-halftone-tunnel-sunset-bloom.mp4` | 16 s | 1.5 | 0.93 | 0.19 | 1.00 | 46098044d3e7… |
| Pill Helix | `club66-study-pill-helix-pacific-dusk.mp4` | 16 s | 0.5 | 0.95 | 0.15 | 1.00 | d88cb5ffcd16… |
| Pill Tide | `club66-study-pill-tide-candy.mp4` | 16 s | 0.5 | 1.00 | 0.13 | 1.00 | 5d043e75a0b6… |
| Liquid Pills | `club66-study-liquid-pills-sunset-bloom.mp4` | 16 s | 1.5 | 0.82 | 0.25 | 0.69 | 326e1f94d8ec… |
| Pill Lanes | `club66-study-pill-lanes-citrus.mp4` | 30 s | 1.5 | 0.95 | 0.21 | 0.96 | 4647f99ccf7f… |

- **Pill Tide failed its first full render:** seam ratio 1.92. Its row number was taken modulo the 17 rows
  drawn instead of the pattern's 14-row period, so its per-row variation did not line up after a loop. Fixed;
  the seam is now 1.0.

**Where they are:**
- **Drive:** CLUB66 › 04_PROMOTION & CONTENT › 01_VIDEO ASSETS › Visual Library — CLUB66 Studies — REVIEW ONLY.
  - Pill Grid and Pill Helix are there as the masters.
  - The other ten are "-review" copies, two-pass encoded to fit the Drive connector's 7 MB limit. Superseded
    versions were trashed.
  - The masters themselves are in its "Load package" folder, byte for byte. They are split into parts under 6.5 MB,
    with `SHA256SUMS` and `LOAD.txt` (rejoin, verify, then `load-loops.sh`). The rejoin was tested here: all twelve
    verify.
- **The masters** are reproduced exactly by `render_studies.py`: the renderer is deterministic. The checksums above
  identify them for `load-loops.sh`.
- **Not loaded:** each is PROPOSED in `../show-library-admissions.md`, for Sophia.

## Independent review (27 Dec), and what changed

A peer review of the first set of five found 2 blocking faults, 1 lighting fault, 1 pattern risk and 1 closeness
risk, and said the set undersold the brief. Each finding was checked in the code before it was fixed.

**Blocking: Bead Tide did not loop, and its front row vanished on screen.** The colour of every bead jumped at the
seam. photosafe's seam figure did not see it, hence the new full-size colour check. Rows also ended inside the frame.
- Fixed: the colour term is periodic, and rows run past the bottom of the frame.
- Also changed: a higher horizon, and fog towards the ground with distance.

**Lighting: the light turned with the object.** The turning pills were lit from below when standing. The light is now
in screen space, and the surfaces are real 3D.

**Pattern risk: Pill Lanes' seven rows.** The rows stand still while their pills move, so a checker could count seven
stationary bars over the whole frame. Fixed: there are now five rows.

**Too close to the reference: Pill Switchboard's two-tone capsules.** They were close to one of the reference
studio's pieces, and in some palettes looked like medicine. It is merged with Circle to Pill into Pill Grid: large
pills that tumble in 3D, colour that rolls, no two-tone split.
- Halftone Drift is no longer in the blue-green-pink palette close to the reference's spheres.
- Every shader's default palette is now sunset bloom.

**Underselling:**
- **colour:** bands that follow the form, and a rim light;
- **depth:** real 3D capsules that tumble, with the colour rolling as they turn;
- **scale:** larger forms that bleed off the frame;
- **motion:** motion blur on the fast lanes;
- **palettes:** chosen for contrast on black.

**Checked and found correct:**
- GLSL ES 1.0 validity;
- the hexagonal-lattice nearest centre;
- no shape clipped at a cell edge;
- the drawing order in Bead Tide.

## Later: more reactive

Director, 27 Dec: "maybe we can make them more reactive later". Every study already takes `drive`, the music's
strength, as an input. Two routes:

- **Live in the engine:** these shaders run through its GL path (GStreamer `glshader`), with `drive` fed from the
  programme's smoothed loudness, as Chromatic Signal is now. That needs a GPU, or the CPU budget: measured at 8 ms a
  frame at 640 × 360 on four cores.
- **Per recorded mix:** render with `drive` from that mix's own loudness and beats, using `../beatsync`'s analysis.
  Music-locked, offline, and no cost on show night.

## Second independent review (28 Dec): the three new studies

Each finding was checked in the code before it was fixed.

- **Blocking: Pill Tide's front row vanished on screen at every row wrap,** every 1.1 s, and Bead Tide's did on a
  smaller scale. In both, rows now start well below the frame. Bead Tide keeps its look and speed: the surface's
  period is unchanged, and the rows are simply drawn further down.
- **Pill Tide's pills did not tumble:** the tilt turned them about their own long axis. The tilt is now across the
  axis. Its pills are also shorter, no longer running into the next row, and its columns reach the far field's full
  width.
- **Grainy highlights on small shapes, in all eight:** the ray started far away, at z = 10, and single precision lost
  the small shapes' surface. It now starts just in front of each shape.
  - On the Director's three, a frame before and after differs by 0.02 to 0.15 levels on average.
  - At most 0.3 % of pixels changed, and those were the speckles; the look is unchanged.
- **Pill Cascade:** too close to the reference's scattered tumbling capsules, and a scrolled Pill Grid. Replaced by
  Pill Helix.
- **Halftone Tunnel:**
  - the spiral now shows in colour as well as size;
  - the tunnel bends, so its far end wanders: more depth, and further from the reference's round cluster;
  - `drive` opens the tunnel and swells the spheres visibly.
- **Checked and found correct:**
  - seams (frames at t = 0 and t = 16 identical);
  - the tunnel's ring parity, atan seam and draw order;
  - Pill Tide's column search;
  - nothing clipped at cell edges;
  - BT.1702: all three flow one way.

## Third independent review (28 Dec): the flat set

Briefed with the reference and the Director's direction. Each finding was checked in the code before it was fixed.

- **Faked 3D shading:** Split and Merge and Bubble Chain took their 3D look from the flat outline, which gave cones
  on small lobes, flat discs on big ones and creases at the necks. Now each point's height is found on the true 3D
  melted shape, by bisection, and its normal from the field's gradient.
- **Bubble Chain's swells ran against the flow:** this also made it borderline under BT.1702. They now travel with
  the flow. The chain also pinches until it breaks into droplets, colour blends where bubbles fuse with no seam, and
  the palette is off sky blue and cream, which were close to the reference's spheres.
- **Split and Merge was slow and random:** it now morphs every 4 s, in one-second stages with overshoot. The morph
  travels along each row as a wave, and neighbours melt where they touch.
- **Jelly Pills was barely a morph:** each pill now snaps between a sphere and a pill on the beat with overshoot,
  with a squash that keeps its volume, travelling along the row. Its beat now loops at any loop length.

## Fourth independent review (28 Dec): the flat set against the "Dots" frames

Briefed with the reference, the four "Dots" frames and the Director's direction. Each finding was checked in the code
before it was fixed.

- **Morph Sheet:**
  - **Domes cut into each other like solid balls, with inner rim lines,** where shapes met. Now the shapes' outlines
    are melted into one first, and the domes come from that, so shapes that meet flow together.
  - **Straight creases in the sheet** where a shape split. The sheet now uses a softer outline.
  - **Aliased rims.** The dome and the sheet are now shaded separately and mixed by coverage.
  - **A valley, not a tent, between neighbours.** The sheet's rises are now added together, so it tents.
  - **Domes like striped beach balls; a blotchy sheet.** The domes now have fewer bands and less gloss, and the
    sheet's colour comes from the slope along the flow.
  - **Too slow:** four morphs and eight cells per loop now, with an eight-cell pattern, so no repeat across the frame.
  - **Shape sizes** now vary.
  - **Not a copy of "Dots":** no rows sliding against each other, no seams between rows, led by the morph.
- **Split and Merge:** shapes were clipped at the middle of the frame when upright. The lobes now pull in as they
  turn.
- **Jelly Pills:**
  - **A hard colour line across near-spheres.** Fixed in the shared pill helper: unchanged for pills at least a
    radius long, and for spheres.
  - **A BPM input on every study,** with whole beats per loop at any tempo and loop length. At the default 120 BPM
    each study renders as before.
- **Checked, and confirmed unchanged where intended:**
  - Liquid Pills is identical to the pixel.
  - Halftone Drift, Bead Tide and Pill Lanes differ only at anti-aliased edge pixels (mean under 0.07 levels), which
    now take their shape's colour.
  - Pill Grid differs only at its near-sphere moments, which is the colour-line fix.
- **Checked and found correct:**
  - all loops seamless;
  - no seams between Morph Sheet's search cells;
  - flashes 1 to 1.5 a second;
  - Morph Sheet's full-frame mean luminance swings at most 0.037 in a second.

## Straight paths (28 Dec)

After the Director's "I like them in straight paths":

- Bubble Chain's chains no longer sway: they run on straight lines.
- Split and Merge and Morph Sheet no longer turn upright mid-morph. The halves split along the lane, one swells
  while the other shrinks, and they melt back.
- Morph Sheet's shapes were still shaded from their flat outline. That left a ridge where halves met and a flat top
  on big lobes, so the earlier "no inner rims" fix was incomplete. They now use the same true 3D melted shading as
  Split and Merge: height by bisection, normal from the field's gradient. The outline is the 3D shape's slice at
  the sheet, so the rim and the shading agree.
- Previews: Morph Sheet 0.5 flashes a second, Split and Merge 1.0, Bubble Chain 0.5.

## Five close rows (28 Dec)

After the Director's "closer so it's more rows like our reference":

- **Layout:** all four flat studies have five rows. The shapes nearly fill their lanes and are spaced about two
  widths apart along them; Morph Sheet's cells are 1.8 times as wide as a lane.
- **Speeds:** all rows run the same way, with speeds alternating between rows. The patterns along a row repeat less
  often than once per frame width.
- **Why five, not seven:** the reference has about seven rows, but more than five rows of repeated shapes would be a
  regular pattern under ITU-R BT.1702.
- **`stripes.py` checks this:** it counts light-dark pairs (a step of at least 0.1 in relative luminance) down each
  column and along each row of pixels. Since 29 Dec it also reports regular patterns: five or more pairs at a
  near-constant period, which is what BT.1702 concerns. The raw count also counts type and unrelated bands.
  - Down the frame, with rows standing still vertically while shapes change, under 25% of columns may have more than
    five pairs: Split and Merge 6%, Bubble Chain 12%, Jelly Pills 18%, Morph Sheet 16%.
  - Morph Sheet's first try scored 43%, because of the bands inside each dome. Its domes are now one colour each,
    shaded by light.
  - Along the rows the patterns flow smoothly one way, which BT.1702 exempts.
- **Flashes in the previews:** Morph Sheet 0.5 a second, Split and Merge 0, Bubble Chain 1.0, Jelly Pills 1.5.
