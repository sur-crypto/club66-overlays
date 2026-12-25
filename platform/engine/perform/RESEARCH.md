# Analog 08: reference research, 21 December 2026

Where the instrument could go next, measured against the Director's reference tools (Glassface's GLAZE CRT, and a strobe app the Director called Strobify, most likely STROBFY) and comparable analog video instruments. These are directions for the Director's review. Nothing here is approved for building. Costs are estimates, not measurements.

## The reference tools

**STROBFY ("Strobfy – Strobe Video").** iPhone only, iOS 17 or later, free with an $8.99 one-time Pro upgrade. [App Store](https://apps.apple.com/us/app/strobfy-strobe-video/id6813027970). It renders camera-roll photos into strobing clips; it is not a live instrument.
- Recipes STROBE, PULSE and BREAK set every slider at once.
- Pulse: frame interval, double-blink, white flash rate, blank shutter rate.
- Look: kinetic jitter, black-and-white contrast, grain, scanline/VHS overlay, pixelation bursts, slice glitch.
- Timing: manual tempo, or Sync to beat from an imported song; Perfect loop cuts to whole bars.
- A camcorder PLAY label with a date.
- Exports 15 s (60 s with Pro) at 9:16, 1:1, 4:5 and 16:9.

The name is unconfirmed: no video app called Strobify was found. The [DMX controller](https://github.com/Ike-Mbolisa/Strobify) and [sim-racing tool](https://github.com/RWitanski/Strobify) of that name are not it.

**GLAZE CRT by Faceworld (Glassface).** $89 app and plugins. [Product](https://faceworld.video/product/glaze), [controls](https://docs.faceworld.video/glaze/controls.html).
- 18 presets in Camera, TV and Glitch groups.
- EASY and ADVANCED views of one look.
- Modules: COLOR SIGNAL (hue drift, chroma bleed, RGB split, halation), CIRCUIT BEND (MHz, Q, dB boost, IRE clipping, feedback delayed in µs), DAMAGE (shake, tear, vertical roll with blanking bar, exposure flash, dropouts in five styles, hum band, signal echo, head-switch band), NOISE, WAVES, SCREEN (masks, phosphor, flicker), CAPTURE (a camera filming the screen: shutter, refresh, sensor readout, band angle, moiré, rainbow), CONVERGENCE, GLASS & OPTICS.
- A Signal Clean macro keeps screen and damage while cleaning the signal.
- Built for post: no MIDI, audio reaction or live input are documented.
- Faceworld's [guide](https://faceworld.video/guides/crt-vs-vhs-emulation) treats signal faults and screen look as separate layers.

## What Analog 08 already covers

Seven-knob SIMPLE row and PRO editor (GLAZE's EASY/ADVANCED), a composite circuit model with resonance and delayed feedback (BENT TV), timebase error, CRT screen optics, frame feedback looks, momentary XY and HOLD FX, beat-synced source sampler, audio envelopes, MIDI learn, scenes, RECORD. Not yet present: ghosting, chroma bleed, vertical roll of the real picture, tracking band, camera-capture bands, moiré, interlace, palettes, strobe, MIDI clock, social aspect ratios.

## Ranked gaps

Status, Analog 14: gaps 2 and 3 are built as faults on a composite signal (README, "Signal"), and all the looks' damage, BEND and NOISE included, comes from the signal. Gap 1 is built as a modelled camera filming the set (README, "Camera"): the bars and moiré come from its shutter and sensor, not from a drawn band term. Gap 4 is built as STROBE (README, "Strobe"), on the set's beam rather than drawn, with light strobes as well as HOLD. Gap 5 is built: MIDI clock in, and tempo and beat grid from a loaded track (README, "Presets and MIDI"). Gap 6 is built as PAINT, a keyer after MIX feeding a camera-on-monitor loop (README, "Paint"); gap 7 as COLOUR, a colorizer ahead of the composite encoder with a beat sequencer (README, "Colour"). Gap 8 is built as FORMAT (README, "Formats"). Gap 9 is built as LFO A, LFO B and REC MOTION (README, "Modulation"). Gap 10 is built as source B and a vision mixer on the signal (README, "Source B"). Gap 11 is built as SLIT SCAN on the sampler's frame store, which needed no new memory (README, "Slit scan"). Gap 12 is built: scan processing as SCAN (README, "Scan") and datamosh as MOSH, a block codec with motion estimation that loses its key frames (README, "Mosh").

1. **Camera filming the screen (GLAZE CAPTURE).** Rolling-shutter exposure bands that drift with shutter and refresh, plus moiré and rainbow. The most Glassface-specific layer; he films CRTs. Shader: a band term from `fract(y*angle + t*(refresh-shutter))` over the screen pass, moiré from the mask beating against a second grid. Cheap.
2. **DAMAGE as momentary gestures.** Vertical roll of the real picture with the blanking bar and an overshoot on relock; tracking band; dropouts (white streak, line hold, chroma loss); ghost echoes; hum band. Sources: GLAZE, [ntsc-rs](https://mltframework.org/plugins/FilterOpenfx-wtf-vala^ntscrs/), [Sapphire TV Damage](https://borisfx.com/documentation/sapphire/ofx/tvdamage/) and [VHS Damage](https://borisfx.com/documentation/sapphire/ofx/vhsdamage/). Cheap. The audience reads these as a real deck failing.
3. **Composite colour faults.** Chroma delay and bleed, hue drift, line-alternating phase (dot crawl), rainbow cross-colour, colour lost on random lines. Add line and frame phase to the BENT TV carrier and decode with a short filter. Cheap to medium. Makes the look read as a signal rather than a filter.
4. **Beat strobe as frame hold (STROBFY's core, done safely).** Hold the picture on 1/8 to 1 beat divisions and stutter, rather than flashing light. Double-blink and blank shutter go through the flash guard below. [Mosh Pro](https://moshpro.app/guides/effects/) and LZX [Memory Palace](https://modulargrid.net/e/lzx-industries-memory-palace) strobe the freeze. Cheap; the sampler already holds frames.
5. **Tempo lock.** MIDI clock in (24 pulses per beat), better tap tempo, and BPM detection from the loaded track (STROBFY's Sync to beat). [Hypno 2](https://sleepycircuits.gitbook.io/sleepy-circuits/hypno2/hypno-2-manual) and [VDMX](https://docs.vidvox.net/vdmx/vdmx_plugins) follow external clock. JS only.
6. **Keyed feedback ("painting").** Feedback written only where a luma key passes. The core video-synth image (Memory Palace, Hypno 2). One `smoothstep` key on the existing history texture. Cheap.
7. **Colorizer palettes.** Brightness bands mapped to a palette whose phase steps on the beat; one palette shared across looks for a consistent set (the lime and magenta of the brief). [EYESY](https://docs.critterandguitari.com/EYESY/ey_os_3/), [Lumen](https://lumen-app.com//press). Cheap.
8. **Social formats.** RECORD at 9:16, 4:5 and 1:1 as well as 16:9. STROBFY exports all four; the North Star addendum asks for the same set. Medium (layout and framing).
9. **Per-knob LFOs and a motion recorder.** Shapes locked to bar divisions; record a knob for 1 to 4 bars and loop it (Hypno 2, EYESY v3). JS only.
10. **Second source with mixer and keyer.** Crossfade or key a clip against a camera or second clip ([TBC2](https://lzxindustries.net/modules/tbc2/manual), Signal Culture). Medium.
11. **Time effects.** Slit-scan and time displacement from a frame ring buffer ([Signal Culture](https://signalculture.org/sc-modular-apps.html), Resolume). About 10 MB of frames; check iPad memory. Medium to heavy.
12. **Scan processing (Rutt-Etra) and datamosh.** Iconic but the heaviest; datamosh needs motion estimation. Leave until the target machine is measured.

Also small: the camcorder PLAY/date overlay from STROBFY (any text on picture is the Director's call), interlace combing and field ghosts (nearly free; built as the camera's INTERLACED, README "Camera").

## Flash safety (prerequisite for any strobe)

Director, 21 December 2026: no flash guard in the instrument, and damage has to come from breaking the signal, not from an effect drawn over it. The proposal below is not being built. The work order's test of the composed output for flash and red-flash risk before live use still applies. Director, 22 December 2026: flicker and strobe are accepted, with audience warnings; STROBE includes black and white flashes.

The work order requires "no abrupt flashing", and the North Star addendum asks for audio reaction "without strobing". Rules:
- [WCAG 2.3.1](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html): no more than three flashes in any second unless below the general and red thresholds (a flash is a pair of opposite luminance changes of 10% or more with the darker state below 0.80; saturated red counts separately; the area allowance is 25% of a 10° field).
- [ITU-R BT.1702-3](https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.1702-3-202311-I!!PDF-E.pdf): fails above three flashes per second over more than 25% of the screen; transitions to or from saturated red are potentially harmful; flashing longer than 5 s may be a risk even when compliant; oscillating stripes are worse than still ones.
- Apple's real-time [flash reduction](https://developer.apple.com/accessibility/downloads/Video-Flashing-Reduction-12.pdf) measures frame brightness and lowers contrast when risky frequencies appear.
- No flash limiter is documented in Resolume, VDMX or Mosh Pro.

Proposal (not from a source): a flash guard on by default for every look, not only strobe. Measure the output on a 16 × 9 grid on the GPU, count brightness reversals per cell over one second, and compress contrast and desaturate red when more than a quarter of the cells exceed three. Space full-screen blinks at least 334 ms apart and cap bursts at 5 s. Verify with a Harding test before any public use.

## Method

Two research passes on 21 December 2026 using public pages only, then a spot check of the STROBFY App Store page and the GLAZE controls page. Effects already in Analog 08 were checked against analog.frag and the scripts. No vendor code, presets or binaries were used.

## Pass 11: checked against the north stars

On 22 December 2026, two peer reviewers compared Analog 22 plus the pass-11 additions with GLAZE CRT, STROBFY and the comparable instruments above. They compared fidelity, how analog it looks, and how far distortion and bending go. Sources were public documentation only: control lists and manuals, no code or assets. The GLAZE and STROBFY entries are judged from what their pages say each control does. Resolume and VDMX publish no effect lists, so those entries are judged from general knowledge.

**Where PERFORM goes past**
- Sync, timing and the receiver: tear, roll with its blanking bar, hum, ghosts, head switch, weak sync with the AGC, the failing frame synchroniser, and impulses taken for sync.
- RF snow, through a detector with a colour killer.
- The filmed camera: rolling shutter, beam and phosphor integration, Bayer sensor, lens MTF, interlace.
- The strobe on the beam: it cuts mid-field and keeps the phosphor's light.
- Glitches from the real raster and tape chain rather than overlays.
- Of the comparables: ntsc-rs has no sync, and Sapphire's damage, VDMX, Resolume and Mosh Pro use overlays.

**Where PERFORM matches**
- Wet/dry, gain, chroma level, phosphor persistence and flicker.
- Supply ripple on the deflection, horizontal (BEND) and vertical (V BEND).
- Keyed feedback and freeze (Memory Palace, Hypno).
- Frame-interval strobe, contrast, grain, beat sync and formats (STROBFY).

**Closed this pass** (original, physically modelled; off by default, unchanged up to 70, extreme at 100)
- V BEND: vertical deflection bending with line-density brightness, folding past 70.
- V HOLD both ways: a fast oscillator rolls the other way, and at -100 three retraces a field.
- TAPE NOISE: FM luminance noise, colour-under streaks, and FM clicks past 70.
- HALATION: faceplate internal reflection, a ring plus a near glow.
- CONVERGE: in-line gun misconvergence growing toward the edges.
- The camera and STROBE now follow the set's real sweep, so a roll, a fast V HOLD and V BEND reach them.

**Code review of the additions.** Two more reviewers checked the signal, timing, face and controls. They found 13 problems, all fixed before the commit:
- Timing:
  - the free sweep's timing was 16.5 lines late, and its length one line short;
  - the camera saw three times the light of a sweep under a field;
  - the pass loops were too short for the shortest sweeps;
  - the bar jumped between camera frames.
- Signal:
  - unreached rows went dark on the bending path;
  - tape sparks switched on at full rate just past 70.
- Face:
  - the halation ring showed as separate copies;
  - converge reached SCAN through the camera and softened red and blue.
- The chain reset when V HOLD swung through its edges.

With the new controls at 0 and V HOLD in 0..100, the chain is bit-identical to pass 10. V HOLD -16 to -19 gives exactly the picture of V HOLD 30, and V BEND rises from 0 continuously. A locked set's camera timing is unchanged.

**Where PERFORM still falls short**, ranked by what closing it would add:
1. The tape path as a full FM channel: pre-emphasis, deviation limit, a 1H chroma comb, and SP/LP/EP speeds. TAPE NOISE models the noise but not the modulation. (Closed in pass 13.)
2. Purity and a magnet with DEGAUSS: beams landing on the wrong phosphor, and a local raster bend. (Closed in pass 14.)
3. Audio into the yoke: the track's waveform on H and V BEND. (Closed in pass 15.)
4. A VCR shuttle: noise bars and fields read across. (Closed in pass 16.)
5. EHT sag: the raster swells with brightness, and the power-off collapse. (Closed in pass 17.)
6. Peaking and detail enhancement. (Closed in pass 18.)
7. Mask types: slot and delta masks, and a maskless P31 tube for GREEN CRT. (Closed in pass 19.)
8. Circuit bend inside the composite signal, so BENT TV can break sync and burst. (Closed in pass 20.)
9. An interfering carrier. (Closed in pass 21.)
10. A tube camera with lag. (Closed in pass 22.)
11. A camera auto-iris. (Closed in pass 23.)
12. A 480i set. (Left: see pass 23.)

STROBFY's pixelation bursts and whole-bar takes are also absent. So are LZX's feedback gain above unity and EYESY's audio scopes. The SIGNAL, ACID and GREEN CRT inks and BENT TV's colour map are still drawn palettes, not modelled faults. On-screen text such as a PLAY or date label is the Director's call.

## Passes 12 and 13: the worker's cost, then the tape's FM path

**Pass 12** brought the worker's cost down with the same output byte for byte, before anything was added:
- the frame synchroniser copies its line memory in slices;
- the impulse ring and the byte levels read from tables.

With everything at 100 a field went from 26.2 to 22.4 ms (Node on the Mac). The page draws 30 frames a second and the worker makes one field each, so its budget is 33 ms a frame, not the 16.7 ms pass 11's README gave.

**Pass 13** closes gap 1 above: the tape as a full FM channel. It replaces pass 11's TAPE NOISE, which was added beside the path, with noise that comes out of it.
- Pre-emphasis and the deviation limiter (white and dark clip).
- FM at a 3.9 MHz centre, 1 MHz from sync tip to peak white, through the head's band and its spacing loss.
- The tape and head's noise; crosstalk from the next track.
- A phase-difference demodulator, so clicks come from real phase slips, with de-emphasis after it.
- Colour under the carrier with its phase turned line by line, crosstalk flipping line to line, and the one-line comb.
- Tape speeds SP, LP and EP on one slider.

All of it is worked at half the line's rate (the carrier) and a quarter (the colour), which costs about 5 ms a field. A first version at the full rate cost 13 ms.

**Measured** (a flat grey picture; standard deviation in 8-bit levels of the green channel, which carries some of the colour noise):

| TAPE NOISE | Pass 11 | Pass 13 |
|---|---|---|
| 70 | 6.7 | 7.6 |
| 100 | 40 | 64, with 40,000 of 132,000 pixels past 70 levels off |

| TAPE SPEED | Green-channel SD |
|---|---|
| SP | 2.8 |
| EP | 5.4 |

**Judged by eye** on a test card:
- DEVIATION 70 trails dark streaks after hard whites.
- 90 still holds.
- 95 sparks on the leading edges of whites.
- 100 breaks whites into clicks, and the set keeps its lock.

**Still short in the tape path:**
- the nonlinear emphasis of later decks (HQ);
- the hi-fi and linear audio tracks;
- the dropout compensator, which still works on the composite signal (TRACKING and the crease), not inside this path;
- the head switch's position at each speed.

## Pass 14: beam landing (PURITY, MAGNET, DEGAUSS)

This closes gap 2: beams landing on the wrong phosphor, and the bend a magnet puts into the picture. All of it is in the glass and camera shaders (glass.frag, camera.frag), so the signal worker's cost is unchanged.

- **Landing.** A beam's error across the grille is counted in stripes. Its spot, 0.9 of a stripe's pitch, lights whichever of the 0.65-wide phosphor stripes and the black matrix between them it overlaps.
  - Each gun's current is what its own phosphor needs.
  - So a red field a stripe out turns green, and errors under 0.125 of a stripe do not show.
- **PURITY.** A yoke and purity rings set wrong: an offset plus an error growing to the sides.
- **MAGNET.** A dipole held at the glass. Its field across the beams turns them around it, so the picture swirls and the colour rings. The swirl uses a wider profile than the colour, because the bend's lever is the throw to the screen.
- **The mask keeps it.** The mask keeps 30% of the strongest error a magnet gave it.
- **DEGAUSS.** A mains-frequency field strongest at the rim, dying away over 2.6 s, which takes what the mask kept.

**Measured:**
- With PURITY and MAGNET at 0 and nothing kept, paused frames are byte-identical to pass 13 in WebKit and Chrome. That covers 5 cases, with the camera, HALATION and CONVERGE among them.
- Frame rate in Playwright on the Mac, at 432p, 720p and 1080p:

| Case | Chrome | WebKit |
|---|---|---|
| PURITY and MAGNET at 100 | 30/30/30 fps | 29/30/28 |
| With the camera too | 30/30/30 | 29/29/22, against 30/28/25 for pass 13's camera case |

The WebKit runs vary by about 3 fps between runs at this machine's load.

**Judged by eye and from general knowledge, not measured:**
- the phosphor efficiencies (0.62, 1 and 0.78);
- the spot and stripe widths;
- the 30% the mask keeps;
- the degauss time.

With red's gun running hardest, white shifts toward green and cyan, never magenta. Real sets show magenta too, which this model leaves out:
- currents closer to equal;
- in-line guns whose outer beams land differently;
- a vertical error on slot and delta masks (gap 7).

**Still short:**
- MAGNET's position is fixed, a little right of and below the centre. Moving it would take two more controls.
- The degauss coil's hum is not in the audio.
- The bend does not reach the trails, the feedback or what SCAN reads, as CONVERGE does not.

## Pass 15: audio into the yoke (H AUDIO, V AUDIO)

This closes gap 3. The track's waveform is summed into the yoke current after the oscillators, so the AFC and the vertical lock do not correct it.
- **The coupling.** A 20 Hz coupling capacitor, then each yoke's band: the vertical to 300 Hz (its inductance), the horizontal to 2.5 kHz (its output stage).
- **The waveform.** It is read from the audio graph's analyser each frame: the last two fields, averaged to a value a line. The first field warms the filters.
- **What it moves.** Each line moves across (H) or down (V) as it is drawn. V AUDIO uses V BEND's path: rows spread, bunch and fold, and the camera's beam timing follows.

**Measured** (Node, synthetic tones):
- With both at 0, or with no track, the chain is byte-identical to pass 14 (80 random configurations).
- A 1 kHz tone at H AUDIO 70 moves a bar's edge with a standard deviation over 6 px; 100 moves it more than twice as far. An 8 kHz tone moves it less than 60% as far.
- A 100 Hz tone at V AUDIO 70 moves the rows by over 8 lines RMS; 3 kHz moves them less than a quarter of that.

**Judged by eye** in Chrome with 126 LOOP: at 70 the lines wiggle and the raster bounces on the kick; at 100 the picture is thrown into waves and folds.

**Still short:**
- The waveform is the graph's latest. It is not aligned to the sound heard (the graph renders about 100 ms ahead in WebKit), so on the iPad the movement may lead the beat by a few frames.
- The audio of a clip's own soundtrack is not routed to the yoke: only the track's.

**Review fixes** (pass 15's peer review, each measured in Node against the reviewed version):
- The yoke's waveform is indexed by the order lines are drawn, not by the vertical count. A long sweep (V HOLD 100) had drawn 185 lines in one block; a rolling picture (V HOLD -100) had drawn three identical pictures.
- With the sweep locked, a row V AUDIO throws the raster off now goes dark instead of keeping the last field's picture. A 55 Hz kick at 0.8 had left 0 to 13 stale rows a field at V AUDIO 70 to 100, and a full-scale 40 Hz square 75; now 0 in all four.
- A REC MOTION lane on H or V AUDIO keeps the chain running while a track plays, so it no longer resets at 0.
- The loop leaves room for H AUDIO's furthest read, so a line no longer reads past the field's signal.
- The coupling filters start from the window's mean. Against a continuous filter on kick and bass at 44.1 or 48 kHz, the worst vertical error per field fell from 0.127 to 0.056 of full scale: 6.8 rows at 100, 1.2 at 70.
- Safari without float time-domain data falls back to the byte data. A suspended audio graph gives nothing, so the picture does not freeze on its last buffer.

**Still short after review:** at 88.2 or 96 kHz the analyser's 2048 samples hold 335 lines, not two fields. The filters warm on less, and the raster wobbles by up to about 5 rows a field at V AUDIO 70 (34 at 100).

## Pass 16: the VCR shuttle (SHUTTLE)

This closes gap 4. SHUTTLE runs the tape at k times play speed (0 is play), from reverse x23 to search x25. The speed eases away from play (k - 1 grows as the control's power 1.5 up to 70), so the first steps are slow.
- **Bars.** The heads still scan a field a turn, so each drifts k - 1 track pitches across the tracks in a field. The head is a search head, 0.6 of the SP track pitch: it reads all of its own track near the band's centre, and none of it while it rides the other head's track, recorded at the other azimuth (3% through). The bar comes from the FM path itself: the pickup falls, the carrier nears the path's noise, and the demodulator clicks and streaks. Nothing is drawn over the picture. The colour under falls with it; its automatic gain holds the level and lifts its noise.
- **Bands from other fields.** The deck keeps its last 26 fields as recorded (luminance whole, colour at the quarter rate the colour under keeps), at 16 bits. Each band is read from its own field, and the field changes at the bar: later toward the bottom when searching forward, earlier when reversing.
- **Motion.** The heads' phase against the tracks moves on k - 1 pitches a field, starting on the track. The bars crawl, and stand still at whole speeds. Just off play, the whole picture slides off the track and back, more rarely the closer to play.
- **Skew.** Each band's lines slide sideways as the head crosses its track, by up to a pitch's worth as the speed leaves play, and jump back at the bar (through the timebase, so the set's flywheel follows it). The deck adds its own vertical sync, so the picture holds still.

**Measured** (Node, a grey field and a field-by-field ramp):
- At 0 the chain is byte-identical to pass 15 (80 random configurations; the reviewer's 47 more, with SHUTTLE undefined, 0, -0, null and NaN).
- Noise bars counted from row noise: none at play, one at still (-17), seven or eight at x9 (70, about 7.3 fit the picture), eleven at 85, 22 at 100; the same in reverse.
- With the source brightening each field, the bands run from older at the top to newer at the bottom searching forward, and the reverse when reversing. No field change falls between two clean rows: each is inside a bar (the bars at 70 sit at rows 25-32, 58-64 and on every 33 rows).
- SHUTTLE 1 starts on the track (envelope .93 to 1); a reset (the chain stopped) empties the store, so no field from before shows.
- Worker cost on the Mac, 120 fields: SHUTTLE 70, 16.0 ms a field (p95 18.4); 100, 19.1 (p95 22.8); -100, 18.8; with every tape fault at 100, 23.8 (p95 25.8). The store is 14 MB, allocated the first time the tape shuttles.

**Review fixes** (pass 16's peer review):
- The bars and the field changes were half a band apart, so each field change was a hard cut through clean picture. The bar is now where the band changes.
- After a stop the store kept old fields, which came back for about 8 fields. A reset now empties it.
- MIDI could not reach play (CC 63 gave -1 and CC 64 gave +1). CC 64 is now play.
- SHUTTLE 1 could start inside the bar (the phase followed the clock). The phase now starts on the track and moves with the speed, the speed eases from play, and the skew scales with it.
- At 100 the 16-field store left about 9 bands on one field. It now holds 26.
- A lane passing through 0 kept the store for two fields instead of emptying it.

**Still short:**
- A real deck's servo takes a moment to change speed, and some decks mute the colour in search. Here the speed follows the control at once and the colour stays.
- The bars do not drift with the tape's own speed error (wow).
- The field at exactly 0 drops back to play, with no FM path or tape bandwidth unless another tape fault is up. A lane passing through 0 shows that field clean.

## Pass 17: high voltage (EHT, POWER)

This closes gap 5.
- **EHT.** The beam current loads the tube's high voltage through the supply's source resistance. Lower voltage means slower electrons, which the deflection throws further, and less light. So the raster grows and dims with the picture's light: 3% and 8% for a white field at 70, and 17% and 46% by 100 (a failing supply). Line by line, the supply's charge falls as the beam draws it and recovers over about 30 lines, so the raster bulges sideways beside and below a bright part.
- **Measured on the GPU.** The first version read an 8 x 20 grid of the picture back to the CPU a frame late. In the browsers that read stalled the main thread: a median of 1.0 ms in WebKit and 3.2 ms in Chrome, a 95th percentile of 7.0 and 8.8 ms, and up to 10.7 ms. On the iPad it could wait out a whole GPU frame. So the measure and the supply's state now stay on the GPU. Two passes a frame, only while EHT is up, write a state texture on unit 13 from the picture and from the state's own last frame, and the face reads it. The grid is 64 x 40: review found that 8 x 20 read only about 3% of a 432p picture, so 2 px stripes measured 0 or 56/255 depending on a 2 px shift, and at 100 fine detail panning across would pump the size by about 4%. At 64 x 40 the same stripes measure 33 to 35 at every shift. The supply recovers over the time since its state was last made (filming at 24 FPS no longer stretches it), and after a gap of more than 0.5 s it starts from the picture as it is.
- **POWER.** Off: the vertical collapses (0.035 s), then the horizontal (0.22 s); the charge drains over 1.1 s, and the rising beam leaves a line, then a spot, saturating as it concentrates (up to 40 times the light). On: the cathodes warm over 4 s from cold, sooner while still hot (they cool over 20 s).

**Measured:**
- Cost on the Mac, the two passes alone (200 draws to a finish, the median of 5): grid 0.07 to 0.09 ms in Chrome and 0.19 to 0.21 in WebKit; state 0.19 to 0.20 and 0.22 to 0.23. That is 0.27 to 0.43 ms a frame while EHT is up, against 1.0 to 3.2 ms (median) for the readback it replaces. The halo shader's compile time is unchanged (5 to 8 ms warm). WebKit and Chrome held 30 frames a second at 432p with EHT at 0 and 100, alternating.
- POWER off at 432p in WebKit: a take still holds the line and the spot (peak 239 of 255 at 0.3 s, 2 s and 4 s), where the first version's take was black from about 0.3 s. Review found that a raster thinner than a pixel fell between the pixel centres; now each pixel is lit by the share of it the raster covers.
- With EHT at 0 and the set on, paused frames are pixel-identical to pass 16 in WebKit and Chrome over 5 cases (MONITOR, HALATION with CONVERGE, VHS, TUNNEL at full density, and the camera with HALATION).
- On the CLUB66 card on MONITOR, the letters span 735 px at 0, 745 at 70 (1.4%: the card's light is about 0.3 of white, and the letters' rows widen past the rest) and run past the 768 px edge at 100. The measured rows in both browsers put the light on the letters' rows, 0.4 to 0.67 of white against 0.06 to 0.15 above and below.
- Node: the uniforms at 70 and 100 (0.03, 0.171), two extra draws a frame with EHT up and nothing read back, the POWER sequence (a line by 0.07 s, a spot by 1 s, dark after 6 s, warm-up from cold and hot), RESET, MIDI and banks.

**Judged by eye:** the bulge beside the bright letters at 100, the line and spot on power-off, and the warm-up, in both browsers and through the camera.

**Still short:**
- The spot after power-off has no glow round it, and no burn. The camera sees the spot through the face's own pixels, not at its own resolution.
- The supply's line-by-line recovery starts afresh at the top of each field, and its state is held to 8 bits (steps of about 0.1% of the width at 100).
- Focus does not soften with the sag.
- The cost on the iPad's GPU (the two passes, and two texture reads a pixel on the face) is not measured. The state pass runs 20 fragments of 2,560 reads each, so it is bound by one fragment's latency rather than by the GPU's width.

## Pass 18: the set's peaking (SHARPNESS)

This closes gap 6.
- **SHARPNESS.** A receiver's sharpness control is a peaking stage on the luminance after the chroma trap: a transversal filter (the signal less the mean of itself one delay early and one late, added back) with coring, so the smallest steps are not lifted. At the decoder's 4 x subcarrier rate (14.3 MHz), a delay of three samples (210 ns) puts the peak at 2.4 MHz, just below the trap. At 70 the gain is 6 dB there. Past 70 the stage is overdriven: 5.7 times the gain at 70 by 100, the delay lengthening to 5.5 samples (380 ns, a peak at 1.3 MHz, and outlines that stand off the edge), no coring, and the white rail down to 110%. The delay is fractional (interpolated), so the outlines grow with no step as the knob turns.
- It is in the receiver (signal.js), so it acts on the picture the set decodes: on tape noise, snow and the FM path's own edges as on the source.
- Review found that the rails at first clipped the whole line as soon as SHARPNESS left 0, so SHARPNESS 1 changed saturated colour bars with INTERFERENCE 100 by up to 255 levels. The rails now limit only the boost: from 0 to 1 the picture changes by at most 4 levels, as from 1 to 2. The decoded line is one sample longer, so the longest delay reaches the last column (it jumped 125 levels as the delay crossed 5 samples).

**Measured** (Node, the chain alone; a mid-grey edge from 70 to 150 and flat grey with SNOW 25):
- Overshoot and undershoot of the edge, in luma levels (a step of 81): 0 and 1 at 0; 5 and 10 at 50; 9 and 14 at 70; 24 and 31 at 85; 101 and 71 (clipped at black) by 100. The 10-to-90% rise falls from 5 px to 1 px by 100. The plateaus are unchanged.
- Snow's spread: 18.5 levels at 0, 24.9 at 70, 63.6 at 100.
- With SHARPNESS at 0 the chain's output is byte-identical to pass 17 over 80 random mixes of faults (40 up to 70, 40 up to 100 with V HOLD from -100).
- Cost in Node: the chain went from 11.4 ms a field to 13.9 at 70 and 15.4 at 100. A first version cost 15.3 and 16.1. It was cut by a separate path for a whole-sample delay (up to 70) and by having the decoder read the peaked line in place of copying it back.
- The peaking is its own function (peakLine), not part of the decoder's scanline. Inside scanline, the larger function cost WebKit far more than Node shows. In the page, the worker returned 17 to 19 fields a second at SHARPNESS 70 on the VHS look, against 30 before, and 27.5 to 28.3 even at 0. Split out, the same look returns 28 to 30 at 0, 70 and 100, within the runs' noise (pass 17's build, which has no SHARPNESS, read 29.3 to 30).
- Counting the worker's replies in the page (the right measure; see below), WebKit's round trip per field is 12 to 13 ms at 0, 13 to 15 at 70 and 14 to 17 at 100.

**A correction to passes 15 to 17.** Their frame rates counted the page's draws, which hold 30 whatever the worker does, not the fields the worker returns. Counted again on pass 17's build at 432p:
- 29.3 to 30 fields a second on the VHS look in WebKit and Chrome;
- 21 (WebKit) and 18 to 25 (Chrome) with SHUTTLE, TAPE NOISE, TAPE SPEED, DEVIATION and TIMEBASE at 100;
- about 15.5 with every fault at 100.

Pass 18's build reads the same within the noise (18 to 20, and 15). With the tape faults at 100 the round trip is 26 to 30 ms. Fields start to be lost from about 25 ms, not 33: the draw spends part of its frame before it sends the next field. The heavy settings were already past the budget before this pass. The iPad's numbers will be lower than the Mac's.

**Not changed:** the app sends the next field only at a draw, so the worker idles between its reply and the next draw. Sending from the reply instead would win back the lost fields, but each field would then be made from the previous draw's source, a frame later. That is a change of timing, left for a pass of its own.

**Judged by eye:** the outlines round the CLUB66 card's letters at 70 (crisper, no visible ring) and at 100 (white rims and dark moats, the snow coarsened), in WebKit and Chrome.

**Still short:**
- No vertical peaking (a line delay's worth), which some sets had. It would need the line above and below in the decoder.
- No scan-velocity modulation (the beam slowed on edges by an auxiliary yoke), which some later sets used in place of, or with, peaking.
- The iPad's cost is not measured.

## Pass 19: mask types (MASK TYPE)

This closes gap 7.
- **MASK TYPE** chooses the tube: GRILLE (0, the aperture grille, as before), SLOT, DELTA or MONO. It is a face control, kept across looks, learnable by MIDI (CC 0 the grille, 127 MONO) and saved with banks.
- **SLOT.** The grille's stripes times a bridge pattern. The bridges, a fifth of their pitch wide, sit 180 a picture height and step half a pitch from one triad column to the next. That stagger turns the bridges' fundamental into two diagonal components, at half the triad rate across, and leaves their second harmonic vertical.
- **DELTA.** Each colour's dots on a triangular lattice, with the three colours at a third of a cell from one another. Their pattern is the lattice's first ring of components, cos(G·r − 2πc/3) for each of the three G (which sum to nothing, so a colour's three phases must too), for Gaussian dots of the grille's stripe width. Through the camera the ring's gain is held to 2/3: past that the ring alone dips below nothing, and the sites' clipped reading would brighten the picture. The true dots are sharper.
- **MONO.** No mask. The picture's light, by Rec. 709 luminance, lights the P31 tint SCAN already uses, (0.28, 1, 0.38) in light, at the screen and through the camera, STROBE's flashes included. PURITY's wrong-stripe landing does not apply, since there are no stripes (the raster still bends), and CONVERGE does not, since there is one gun.
- **Sampling.** Each component is weighted by what the pixels keep (their box, faded out before the limit at either sign of frequency). A 216p take keeps neither pattern. A 432p take keeps the delta's two slanted components but not its rows, so its dots show as a diamond lattice, and almost none of the slot's bridges. 720p and up keep all of both, at about 0.29 to 0.31 per component (0.06 to 0.08 for the slot's). Through the camera the lens and sites keep it, rotated with TILT, so a tilted camera keeps the two slanted components differently.
- **Pitch.** The first trial set both patterns at 300 and 360 a height. At a 2x screen the dots were at the pixels' limit and faded out. 180 shows at 2x and beats with the 240 lines at 60 a height, a fine ripple.
- **The inks.** GREEN CRT, BENT TV, SIGNAL and ACID are unchanged at MASK GRILLE. MONO is the maskless P31 tube RESEARCH asked for. It shows GREEN CRT in the phosphor's mint green with no stripes, which is a different look from the ink, so it is offered, not substituted.

**Review:** a peer review found four bugs, all fixed before commit:
- The delta's phases were 2π(c + 0.5)/3, whose three sum to π, so each colour showed as dark holes in a bright web, tinted magenta.
- A negative frequency was never faded, so in small takes one of the delta's components aliased (at 216p, 0.72 cycles a pixel showed as 0.28).
- A guard around PURITY's landing changed the compiled shader, so with PURITY or MAGNET up and MASK on GRILLE three pixels in a 2x screen (and one to seven in a 1080p take) were one level out. The landing now takes an error of 0 instead, and the identity holds.
- Filmed, MONO flashed white under STROBE's FLASH and DOUBLE.
It also caught CONVERGE acting on a one-gun tube, and a second slider named MASK beside DENSITY's (this one is now MASK TYPE, and reads its type to a screen reader).

**Measured:**
- At MASK TYPE GRILLE, paused frames are pixel-identical to pass 18 in WebKit and Chrome over 28 cases, screen and take: MONITOR, HALATION with CONVERGE, VHS, TUNNEL at full density, the camera with HALATION, GREEN CRT, BENT TV, SIGNAL, ACID and GREEN CRT filmed; then (the reviewer's set, after the fixes) takes at 216p, 432p and 1080p, 9:16 and 4:5, PURITY with MAGNET on MONITOR, BENT TV and GREEN CRT, a kept magnet, EHT, POWER, HALATION with EHT and PURITY, the camera with TILT and with PURITY, SCAN and BYPASS.
- Node: 95 of 95 tests.
- At a 1194 x 834 window at 2x, with DENSITY 100, both browsers drew 29 to 30 frames a second, and the worker returned 29 to 30 fields, with every mask, filmed or not. The draw's main-thread time did not change measurably (WebKit 10 to 12 ms median at every mask).
- The glass alone on this Mac's GPU, at an iPad Pro 11's 2388 x 1668 pixels (40 draws to a finish, median of 5): GRILLE 3.1 ms in Chrome and 6.3 ms in WebKit; SLOT 0.2 to 0.3 ms more, DELTA 0.1 ms more, MONO 0.6 ms less.
- Node: the shapes (the slot's darkening diagonals, the delta's three equal gains, nothing past a cutoff, a tilted camera's unequal diagonals), the uniforms at each type, the names shown, the face kept across looks, MIDI and banks.

**Judged by eye:** the slot's staggered bridges and the delta's lattice at 2x and through the camera (where the delta beats with the colour filter in bright dot moiré, as filming a delta tube does), and MONO on CRT and GREEN CRT.

**Still short:**
- PURITY's landing model is the grille's (across only), applied to the slot and the delta. A delta's beams can also land wrong vertically.
- The slot's products are not weighted on their own: the grille's stripes times the bridges' diagonals (1.5 times the triad rate across) and the raster lines times the bridges (420 and 600 a height). In a 1080p take the 600 aliases, at about 0.3% of the light.
- MONO has P31's colour but the colour tube's phosphor decay, so filming it shows P22's timing. There are no P4 or amber monochrome tubes.
- The iPad's GPU cost is not measured. On the Mac the slot and the delta add 2 to 8% to the glass.

## Pass 20: the circuit in the composite (BENT SIGNAL)

This closes gap 8.
- **BENT SIGNAL** wires the circuit into the set's video amplifier, on any look: after the detector, and ahead of the sync separator, the keyed AGC and the colour decoder. The circuit is the one FREQ, DRIVE, RESONANCE, CLIP, LOOP GAIN and DELAY already set. BENT SIGNAL is the share of the composite that passes through it. It is learnable as a MIDI CC and kept in banks (version 19; older banks load it at 0).
- **The stage.** A two-pole resonator is kicked by each step in the composite and fed back, a DELAY later, from the line as it leaves (BENT SIGNAL's mix of the stage and the clean signal, as BENT TV's circuit returns its own), so it rings after every edge, sync's and the burst's among them. DRIVE sets how hard the ring drives the stage. Its rails sit either side of a bias of 0.3, CLIP apart, so the sync tips (at -0.4) and the most saturated colour crush first. Both soft clips are cubic.
- **After the AGC's gain.** The keyed AGC sets the gain of the IF, ahead of the detector, so the stage works on the signal at that gain and its rails are absolute: the AGC drives it harder and cannot lift what comes out past them.
- **The set answers.** A burst the circuit rings on turns the hue. The keyed AGC, which measures the tip, turns the gain up as the tip shrinks. A ringing or crushed sync pulse slices late, or not at all.
- **Past 70.** The loop's gain rises to ten times by 100 and the ring drives the stage three times as hard. With LOOP GAIN up the circuit oscillates on its own: sync is lost, the picture rolls, and the killer takes the colour off. With LOOP GAIN at 0 there is no loop to oscillate; the stage is overdriven and the AGC runs to its limit (4) after tips the rails have crushed.
- **Placement.** It runs after the tuner and the noise, so SNOW rings through it as well. BENT TV's own circuit, on the decoded picture, is untouched: at BENT SIGNAL 0 the look is exactly as before. With both up, the picture is bent twice: once in the signal, where it breaks sync and burst, and again in BENT TV's colour map.

**Measured** (colour bars, BENT TV's circuit settings: FREQ 48, DRIVE 58, RESONANCE 79, CLIP 44, LOOP GAIN 38, DELAY 32; the faults off; fields 30 to 60 of a fresh chain):

| BENT SIGNAL | lines locked (of 262) | lines with sync | AGC gain | burst | hue turn | colour |
|---|---|---|---|---|---|---|
| 0 | 262 | 262 | 1.01 | 0.20 | 0° | on |
| 10 | 262 | 262 | 1.04 | 0.26 | 13° | on |
| 30 | 261 | 262 | 1.12 | 0.38 | 26° | on |
| 50 | 261 | 262 | 1.25 | 0.52 | 34° | on |
| 70 | 147 | 262 | 1.56 | 0.68 | 40° | on |
| 85 | 0 | 0 | held | 0.49 | | killed |
| 100 | 0 | 0 | held | 0.08 | | killed |

- As the look plays (TIMEBASE 30, GHOST 25, SNOW 16, the interference SYNC adds at 55), the lines slip sooner: 233 locked at 0, 147 at 30, 32 at 70 (AGC 3.2), none at 100.
- LOOP GAIN 0, BENT SIGNAL 100: 60 to 67 lines locked, AGC at its limit of 4, colour on, mean level 88 against 103 at 0, no pixel pure white. (Before the review's fix, with the gain after the stage: 222, and 32% pure white.)
- Lock-out: CLIP 0 at 50 from a fresh chain finds no sync (gain held at 1); the same setting reached by turning up over 2 s holds all 262 lines at a gain of 2.2. The bypassed half of the line still carries a tip, which only a gain that climbed with it can find.

- At 0 (and with the key absent) the chain is byte-identical to pass 19's over 40 random fault sets at 70 and at 100.
- Cost: the stage adds about 4.5 ms a field in Node (8 to 12.5 ms on a plain chain) and about 3 ms in WebKit's JS engine (9 to 10, against 12 to 13 at 50; the reviewer's worst combined case 14 to 15, under the budget of about 25). Only while it is up. A square-root soft clip and a branchless loop measured within noise of the cubic one.
- Fields the worker delivers a second (VHS at 432p, 2x, 4 s each; the Mac, not the iPad): WebKit 28 off, 27 at 50, 28.3 at 100; Chrome 29.5, 29.5, 29.3. A heavy fault set (TIMEBASE 60, SNOW 40, GHOST 50, TAPE NOISE 50, DEVIATION 60, SHARPNESS 60) was already short at 21.5 (WebKit) and 27.5 (Chrome), and with BENT SIGNAL 100 gave 24 and 21: within the run-to-run noise of these sets.
- In the browser, at 0: paused frames pixel-identical to pass 19 on VHS, BENT TV, TAPE, FOLD, GREEN CRT, MONITOR with TIMEBASE and SNOW, BENT TV filmed, and ACID (WebKit and Chrome).
- Node: the pass-20 test (identity at 0, with and without a fault; the burst, the hue and the AGC at 30; lines slipping at 70; no sync and no colour at 100; LOOP GAIN 0 at 100 overdriven, without blow-out; every reported level a number, at the knobs' extremes too; the chain run on any look; MIDI; banks).

**Review:** a peer review found that the AGC's gain was applied after the stage, so at LOOP GAIN 0 the AGC lifted the stage's output past its rails and blew the picture out (fixed: the stage works on the signal at the AGC's gain). It also found the docs' claims of oscillation past 70 hold only with LOOP GAIN up (now said), the table measured with the faults off (now said, and the look as played added), a test of finiteness that could not fail (it now checks what the set reports), and the history dependence above (kept: it is a keyed AGC's lock-out). Two notes left as they are: with TIMEBASE up, up to 254 samples of the vertical interval are copied into line 0 after they were bent and are bent again; and the return, as on the picture, is BENT SIGNAL's mix, not the stage alone.

**Judged by eye** (stills, WebKit): on BENT TV the bands break up and the edges ring from 30, the picture tears by 70, and by 100 the oscillating stage leaves only BENT TV's palette over its own stripes. CRT, with its milder circuit settings, changes little at 50; at 100 it loses sync and colour and rolls.

**Still short:**
- The stage is one block in the video amplifier. A real bent set can be bridged at the sync separator, the burst gate or the chroma's oscillator on their own, which this cannot do.
- Its resonator is in samples at 4fsc, so FREQ is a frequency in the signal (1 to 6 MHz), not the same spatial frequency as BENT TV's circuit at 512 samples a row.

## Pass 21: an interfering carrier (RF BEAT)

This closes gap 9.
- **RF BEAT** puts a second carrier in the channel, as a transmitter's harmonic or a neighbour's local oscillator does: 1.25 MHz above the vision carrier, the offset drifting 40 kHz either way with a period of about 20 s of the effect's clock (so SPEED changes it). It is learnable as a MIDI CC and kept in banks (version 20; older banks load it at 0).
- **Where.** It is added in link(), to the carrier as a phasor before the envelope detector, with the snow. The detector takes the envelope of the two together, so the picture carries their beat; the receiver then does what it does with that. It acts on every look whose chain runs (on the tape looks it is the link from the deck to the set), and before BENT SIGNAL. Between stations (the gap CH + leaves) the tuner is off the channel and the interferer goes with it; through SIGNAL LOSS it stays, as another transmitter's carrier would, and the AGC's normalisation turns up for it, so the screen goes dark with the beat rather than grey with snow (a steady carrier quiets the noise).
- **The bars.** At 1.25 MHz there are about 79 cycles a line, so about 65 across the picture. The beat's phase runs on from sample to sample and field to field, so the bars slide; the fraction of a cycle each line adds moves with the drift, so they lean one way and then the other (measured: from 5 pixels a row one way to 3 the other over the 20 s). While the interferer is the weaker, the envelope swings by its amplitude whatever the picture, so the bars are as strong in the darks as in the whites; they show in the greys and darks, and whites driven past peak white clip them away (judged by eye on CRT at 70). Where the interferer is the stronger, it takes over: first in the whites, where the vision carrier is weakest (an eighth of its peak in negative modulation), which go grey.
- **Curve.** The second carrier is 8% of the vision carrier's peak at 70, rising as the control does. Past 70 it rises to 32% at 85 and 114% by 100. Between 79.4 and 79.6 (on grey and on colour bars, at every point of the drift, up or down) every line loses sync at once and the colour is killed: the beat repeats every 11.45 samples, the separator needs a run of 12 below its slice, and its low-pass barely touches 1.25 MHz, so once the beat's peaks lift the tips past the slice no pulse is long enough. By 100 the interferer is stronger than the station: the detector follows it, and the picture is dark and lost in the beat.

**Measured** (a flat grey field; fields 20 to 40 of a fresh chain; the bars' contrast as the standard deviation of the green channel):

| RF BEAT | bars' contrast (sd, of 255) | mean level | lines locked | lines with sync | colour |
|---|---|---|---|---|---|
| 0 | 1.4 | 129.6 | 262 | 262 | on |
| 10 | 3.1 | 129.6 | 262 | 262 | on |
| 30 | 7.4 | 129.5 | 262 | 262 | on |
| 50 | 12.0 | 129.4 | 262 | 262 | on |
| 70 | 16.7 | 129.2 | 261 | 262 | on |
| 85 | 64.3 | 95.0 | 0 | 0 | killed |
| 100 | 28.9 | 20.8 | 0 | 0 | killed |

- At 0, and with the key absent, the chain is byte-identical to pass 20's over 40 random fault sets at 70 and at 100 (BENT SIGNAL among them). In the browser, paused frames at 0 are pixel-identical to pass 20 on VHS, BENT TV, TAPE, FOLD, GREEN CRT, MONITOR with TIMEBASE and SNOW, BENT TV filmed, and ACID (WebKit and Chrome).
- Cost, the chain's time a field in each browser's JS engine (median of 45 fields, third warmed run): WebKit 10 ms plain, 11 at RF BEAT 50, 10 at 100; a heavy fault set (TIMEBASE 60, SNOW 40, GHOST 50, TAPE NOISE 50, DEVIATION 60, SHARPNESS 60) 18, and 18 with RF BEAT 70. Chrome 9.1, 10.8, 11.1; 23.8 and 24.0. RF BEAT costs what moving to the full detector costs (as SNOW does), about 1 to 2 ms, and nothing once SNOW is up. Fields delivered a second at 432p, 2x (VHS): 27 to 30 in WebKit and 29.5 to 29.8 in Chrome with it off, at 50 and at 100; the heavy set gave 17 to 28 in WebKit with or without it, run to run.
- Node: the pass-21 test (identity at 0, with and without SNOW; the beat growing to 70 with sync and colour held; sync and colour lost by 100; the drift; gone between stations; the chain run on any look; MIDI; banks).

**Review:** a peer review found no bugs in the code (the envelope, the phasor's renormalisation, the phase across fields, gaps, compaction and resets; identity at 0, undefined or absent over 8 fault sets; nothing infinite at 100 or 150 with SNOW 100 and no carrier). It found: the sync cliff above, at 79.5 where the docs said 85 (the docs now say what happens); the interferer staying between stations (it now goes with the channel) and through SIGNAL LOSS (kept, and documented); that WEAK SYNC 50 and RF BEAT 20 from a fresh start lock the AGC out (the trap SNOW 30 and WEAK SYNC 50 already springs; documented); that any RF BEAT, like SNOW 1, runs the full detector, where over-modulated colour folds (documented); and that the bars' motion is the drift sampled at the frame rate, gliding near the drift's middle and jumping near its extremes, so "crawl" was the wrong word.

**Still short:** the separator slices; it does not integrate over the pulse. A real separator would show the beat as jitter and tearing before it lost sync, where this one loses every line at once at about 80. Changing the separator would change every look's picture, so it stays as it is.

## Pass 22: a tube camera (LAG)

This closes gap 10.
- **LAG** (CAMERA, off by default, kept across looks with the camera's settings) makes the camera a vidicon. It is learnable as a MIDI CC and kept in banks (version 21; older banks load it at 0).
- **The target.** RAW, the sensor's reading in stage 1, holds instead the charge on the tube's photoconductive target: last frame's charge, less what the beam read, plus this frame's light. Stage 2 shows what the beam reads: beamRead(q) = min((1 - s/(1 + q/q0))·q, cap). The beam leaves a share s of a small charge, less of a large one (q0 = 0.25 halves it): lag is worst in the shadows, as on a real vidicon. It reads at most cap a frame; past that, charge stays on the target (beam starvation).
- **The charge is collected light.** The target holds the light it collects while the shutter is open, against what it collects at the camera's usual shutter (SHUTTER 20): a shorter shutter collects less and starves the beam less, a longer one more. The camera's gain lifts what the beam reads afterwards, so a fast shutter's strobe bars (20 to 30 times white after the gain) do not clip at the beam. RAW keeps the charge in the reading's units (the charge over the share collected), so the 8-bit path keeps RAW's own precision at any shutter.
- **Steady pictures keep their levels.** A charge that holds steady is one where the beam reads, each frame, the light that falls, so a still picture is unchanged in level. On a fresh start (LAG turned up, the camera on, a new size), and while paused, the target holds that steady charge, solved exactly (a quadratic), rather than starting at zero or stepping once per draw. After a gap of up to four camera frames it advances once for each frame missed; the same camera frame drawn again keeps its charge.
- **Curve.** s rises to 0.6 at 70, and to 0.95 by 100; cap falls from 1.5 at 70 (above peak white, so whites are as before) to 0.42 by 100.
- **Two RAW textures** in turn, the last on texture unit 14 while the next is drawn. They are RAW's format: half float where the GPU can draw into it, otherwise 8 bits encoded.

**Measured** (the beam's model in JS, as the shader runs it; a step of light that then goes):
- At 70: a mid-grey (0.18) edge leaves 22%, then 11%, of its level in the next frames; a dark grey (0.03) 42%, then 23%. White goes in three frames.
- At 30: mid-grey leaves 11%, then 6%.
- At 100: white reads 0.42 (held there), and when it goes the stored charge reads off at 0.42 a frame for 11 frames (0.37 s at 30 FPS): a comet tail. On the GPU the reviewer measured 8 frames.
- Node: the pass-22 test (the shapes; a steady light read whole; a trail that dies; a comet tail at the cap; the app's uniforms, frames since, the fresh start; the share collected at the usual and a fast shutter; paused, the steady picture; off again; MIDI; banks; no lag without a fifteenth unit). The suite: 98 of 98.
- At LAG 0, paused frames pixel-identical to pass 21 in WebKit and Chrome: 8 camera cases (BENT TV, GREEN CRT, MONITOR with HALATION, ACID, VHS at SHUTTER 60, interlaced; BENT TV and GREEN CRT unfilmed) and the 18-case set of pass 19's review, screen and take (36 of 36). The reviewer's further cases also identical: SHUTTER 100; FPS 24; interlace with SHUTTER 80 at FPS 60; SCAN; forced 8-bit RAW; 14 and 11 texture units; EHT with HALATION at 1080p.
- On the GPU (Chrome, paused, settled against LAG 0): with half-float RAW, within 2 levels at LAG 30 to 70 and at SHUTTER 50 to 100; the first frame equal to the settled one at 85, 92 and 100. LAG 100 holds the peak at 177 of 255. With 8-bit RAW, LAG 70 is within 12 levels (1.6% of channels over 4); at SHUTTER 100 the strobe bar's highlights, over RAW's range in the reading's units, clip (up to 30 levels, 8.6% of channels over 4).
- Feedback check: LAG 50 for one draw and for two, then LAG 0: no GL error, the picture the same as a fresh page's.
- Cost (the reviewer, this Mac): within noise at 432p; about 0.5 to 1 ms a draw at 1080p.

**Review:** a peer review found three bugs, all fixed: after an odd number of LAG frames, unit 14 kept RAW bound, so at LAG 0 stage 1 drew into a texture its own sampler held (a feedback loop: GL error 1282, the picture frozen until LAG went up again; now unbound after stage 1); paused, each draw stepped the charge once, leaving a ghost of the picture before a change that never cleared (paused now shows the steady charge); and an older test's shader regex. It also found the charge taken after the short-exposure gain, so fast-shutter strobe bars clipped at the beam and tailed below 70 (now the collected light), and the fixed-point start not converging at 92 to 100 (now solved exactly). Left as they are: the read noise in the charge (above), and the second RAW texture kept once made.

**Judged by eye:** the trails behind the filmed picture under HANDHELD 80 (renders at 0, 30, 70, 100).

**Still short:**
- No image burn (a highlight held still for minutes leaves a lasting mark) and no target's spatial spread or beam bending (the comet tail is in place, not dragged along the scan).
- Lag is per camera frame, not per field: with interlace on, both fields share the frame's step.
- The read noise goes into the charge with the shot noise, so LAG smooths it as it smooths the light (roughly halving the shadows' noise); a vidicon's preamp noise comes after the read.
- On the 8-bit RAW path a stored charge is quantized each frame (about 3% of a mid-grey charge a step), which may band a slow trail. Whether the iPad draws into half float decides which path it takes; that needs the iPad.

## Pass 23: the camera's auto-iris (AUTO IRIS), and why there is no 480i set

This closes gap 11.
- **AUTO IRIS** (CAMERA, off by default, kept across looks with the camera's settings) lets the camera set its own exposure. It is learnable as a MIDI CC and kept in banks (version 22; older banks load it at 0).
- **The meter is the camera's own video**, as with a video-drive auto-iris lens. Before the camera draws a frame, the halo program averages its last frame to a 64 x 40 grid (mode 0, EHT's grid pass) and a 1 x 1 pass (mode 3) meters that at 16 x 12 points weighted to the centre. So everything the camera sees counts: the room beside the screen, the mask and lines, HALATION, EHT, the strobe, POWER, its own noise and clipping. The reference (0.26 in light) was set so typical looks film near their level without it: settled at 50, the looks sit between 0.85 stop closed (TUNNEL) and 0.1 open (ACID).
- **The servo.** Second order: the error is the stops that bring the metered light to the reference, metered once a camera frame and held through it, four steps a frame, its speed slew-limited. The opening and its speed are kept in 16 bits each (0 exact), in two 1 x 1 textures in turn on texture unit 15. The camera multiplies each photosite's light by the opening before its noise, so the noise follows the light, as at a lens.
- **Curve.** Up to 70 it is quicker as it rises and as damped (0.7). Past 70 it is up to twice as quick and its damping falls to a tenth by 100, where, metering once a frame, it is unstable.
- **Starts, stalls and holds.** Turned on, or after the camera was off or in BYPASS, it starts where the iris stands at 0 and eases to its level, so the picture does not jump. After a stall in the page's drawing it steps through each camera frame missed (up to 32), each with the error it would have metered; after half a second or more it holds.

**Measured** (WebKit, the iris's 1 x 1 state read after every pass; a grey test still on MONITOR, SHUTTER fully open so the roll bar does not move the meter):
- A step of 1.45 stops (the set's BRIGHTNESS and CONTRAST): overshoot 3.1% at 10, 3.5% at 30, 4.3% at 70, 13% at 85; to 5% of the step in 1.07 s at 10, 0.60 s at 30 and 0.29 s at 70. At 100 it never settles: it swings between 0.76 closed and 0.59 open at 3.8 cycles a second.
- The servo's model in JS (the shader's steps, 16-bit state): a two-stop change, slew-limited, overshoots 5% at 70 and 10% at 85; at 100 a limit cycle of ±0.71 stop at 3.9 Hz. The reviewer found steps of a stop or less overshoot more (7% at 70, 19% at 85 in the model).
- Stalls: with the page stalled 300 ms just after the change, at 70 the pass after the stall went from 1.11 to 0.13 and the iris settled at 0.12 closed, never past 0.13. Pass 23's first draft, integrating the stall against one held error, went to 1.39 closed.
- What the meter sees (at 70): settled at 0.11 closed; POWER off for 4 s, fully open (+4); EHT 100, 0.05 open (the raster dims); HALATION 100, 1.0 closed; FRAMING 0, 0.16 open; FRAMING 100, 0.59 closed.
- With the usual SHUTTER on a still, the roll bar's drift moves the meter, so at 70 the opening wanders by about a quarter of a stop at a third of a cycle a second.
- Resets: CAMERA off and on, and BYPASS on and off, start again from 0 (they had carried on from the old opening).
- At IRIS 0, paused frames pixel-identical to pass 22 in WebKit and Chrome over 8 cases (the camera on BENT TV, GREEN CRT, MONITOR with HALATION, ACID with EHT, VHS at SHUTTER 60, interlaced with LAG; TUNNEL with EHT and HALATION and GREEN CRT unfilmed) and the 18-case set, screen and take (36 of 36).
- Node: the pass-23 test (the shapes; the shader's error recomputed each frame over a stall; the same 16-bit decoding in both shaders; the app: on, the start from where it stands, a frame at a time, a stall of nine frames, CAMERA off and on; off; on again; MIDI; banks; no iris without a sixteenth unit). The suite: 99 of 99.
- Cost: the grid pass is EHT's (0.07 to 0.21 ms on this Mac); the 1 x 1 pass reads 192 texels.

**Review:** a peer review found that a stall in the page's drawing was integrated against one held error, so the iris flew past its level (fixed: stepped frame by frame); that the meter read the set's picture, not what the camera saw, so POWER off, EHT and HALATION did not move it (now driven by the camera's own video); and that the resets depended on the camera's frame being drawn (CAMERA off and on carried on from the old opening; now it starts again whenever it has not been filming). Its notes on the overshoot of small steps and the range are in the README.

**Judged by eye:** the pumping at 100 in the time trace, and the breathing with the roll bar.

**Still short:**
- No iris diffraction (sharpness falling as it closes) and no depth of field change: the opening changes only the light.
- The camera's noise is metered with the picture, so in the dark it holds the iris a little short of where a black-clamped meter would.

**Gap 12, a 480i set, is left, for PERFORM's own reason.** Each field would still be 262.5 lines, so the signal worker's cost a field would hardly change (it would need the half-line field timing and the equalising pulses). But at the 432p PERFORM plays at on the iPad, the output has 432 rows for the 480 lines a 480i raster draws, so the line structure, the twitter and the combing that make interlace what it is fall below the output's resolution and alias away. It would show only at 1080p, with the glass and the take drawing twice the lines. The camera's own INTERLACED mode already gives the combing of interlaced capture.

## Pass 24: BENT SIGNAL and RF BEAT played to their ends (KILLER)

Played on VHS in Chrome after pass 21, BENT SIGNAL at the circuit's stock settings was hard to tell from plain up to 70 and mild at 80; at 90 and 100 it was a flat grey streak with the colour killed. With the circuit pushed (LOOP GAIN 80, DRIVE 80, RESONANCE 75) 80 was the best picture on the slider (sync gone, black blanking bars raking across, colour at full) and 90 to 100 were grey again. RF BEAT's top end went dark and grey the same way. Measured on the worker's own input frames (24 VHS fields of the Dusk demo, 75 fields a setting, turned up in order as a player would): at 80 synced 98% of lines with colour on; at 90 2%, colour off, saturation 0. The grey was the colour killer: the oscillating stage leaves no steady burst, the killer averages burst presence to nothing and turns the colour off.
- **How far BENT SIGNAL goes.** The share of the composite through the stage rises as 1-(1-u)² with u = level/70 (two thirds by 30, all of it by 70), and the stage's gain rises by 1.7 times by 70, so the bend is plain by 30 and strong by 70. Past 70, as before, the loop's gain rises tenfold and the ring drives three times as hard.
- **Squegging.** The stage now has a coupling that charges on the oscillation's swing (its size from its power over 32 samples, charging with a time constant of about 20 samples and leaking over about 6 lines) and cuts the loop's gain by 1/(1+6q). The oscillation builds, quenches itself, dies and starts again, so it comes in bursts that rake through the picture as black bars, rather than sitting at the stage's rails.
- **KILLER**, a new bend point on the colour killer's line (BEND default, WORKS, HELD, KILLS; learnable as a CC across 0 to 3; banks version 23, older banks load BEND). In BEND the bends hold it: BENT SIGNAL's wire from 50 (fully by 62), RF BEAT's from 78 (fully by 90). Held, the decoder runs on whatever the gate finds at whatever gain its ACC gives (up to 3 times). The oscillation sits near the subcarrier, so the decoder takes it for colour: that is the colour at the top end. KILLS ties the killer off: black and white, and the old grey top end.
- **RF BEAT's top end.** Past 70 the second carrier is another transmitter. It carries the same programme (the last two fields as this set's source encodes them, so with what the deck and ROLL and TEAR do to it, but ahead of TIMEBASE, TRACKING, the crease and the link; turned up from 0, both fields start from that field) with its own sync, offset by about 0.31 of a line (wandering ±0.04 over 11 s) and a part of a field that rolls once every 23 s, and its frequency slides from 1.25 MHz down to 15 kHz above the vision carrier by 100 (exponentially with RF BEAT's top-end curve). The bars coarsen into broad bands; the other station's sync fights this one's.
- Tuning was done in a copy with the knobs live, on Dusk and the CLUB66 card, at stock and pushed. Rejected: a faster drive rise (at 1.5 times by 70 sync was gone by 50, and the killer took the colour before the bend's hold began, leaving a grey hole at 60 to 70); the killer's hold from 60 (a grey hole at 60); a peak-following charge (0.3 to 0.5 ms more a field than the power-based one, same look); harder quenching (12 and 60 against 6: little change).

**Measured** (Node, worker input frames, VHS, stock circuit, turned up in order):
- BENT SIGNAL, lines synced / colour / mean saturation: 0: 100% / on / 72; 15: 99% / on / 76; 30: 97% / on / 85, the AGC at 1.74; 50: 91% / on / 118; 60: 75% / on / 173; 70: 18% / on / 113; 80: 11% / on / 115; 90: 2% / on / 120; 100: 0 / on / 133. Pass 23: 80: 98% / on / 91; 90: 2% / off / 0; 100: 0 / off / 0.
- Pushed (LOOP GAIN 80, DRIVE 80, RESONANCE 75): 30: 92% synced, saturation 114; 50 to 100: sync gone, colour on, saturation 116 to 146.
- The card at 70 to 100: sync gone, colour on (saturation 122 to 164) on black and white type.
- On the test bars with BENT TV's circuit and no faults: the burst is 2.2 times its size at 15 (1.4 before) and 3.3 times at 30 (1.9), the hue turned 32° and 39° (17° and 26°), the AGC at its limit by 50 (1.24 before); 23% of lines unlocked at 30, 47% at 70 (0 and 47% before); 90 and 100 sync gone with the colour on (off before).
- RF BEAT on Dusk: 70 and below identical to pass 23 in every report; 85: 81% synced, colour on; 90: 93% synced (the other station's sync); 100: 35% synced, colour on, saturation 66 (0 before), brightness 88 (32 before: dark).
- KILLER: WORKS and HELD on a clean signal, pixel-identical to off (and in the app they do not start the chain on their own); KILLS: saturation 0.
- Recovery: after 30 fields with both bends at 100 (KILLER HELD), the set is locked with colour within 3 fields of turning them down, and the picture within 1 level of a set never bent. A peer review found the same after either bend alone.
- At 0 (BENT SIGNAL 0, RF BEAT 0 to 70, KILLER BEND): the worker's output byte-identical to pass 23 over 80 random fault mixes (all faults to 70 with RF BEAT, to 100 without); the page pixel-identical to pass 23 over 11 cases each in WebKit and Chrome (VHS with RF BEAT 60, VHS with SNOW and TRACKING, TUNNEL with RF BEAT 70 and the camera, and the 8 camera cases of pass 23).
- Cost (Node, this Mac; alternated, quiet machine): the stage 3.1 to 3.2 ms a field before; 4.0 at 30, 4.5 at 50, 4.3 at 90 after. Most of the rise follows the picture, not the code: the stage's clips branch more often as it is driven harder. Branch-free clips were slower (3.4 against 3.1 before). With the slide and the other station, RF BEAT costs no more at 70 and below (the loop is the old one) and about 0.4 ms more a field above it. The chain's whole field at BENT SIGNAL 90 rose more (13.5 to 15.8 ms) because the colour is now decoded where it was killed.
- Fields a second the worker delivered (VHS at 432p, 4 s each, two rounds alternating pass 23 and pass 24, this Mac): WebKit, pass 23 26.5 to 30 and pass 24 28.5 to 30.3 across VHS alone, BENT SIGNAL 50 and 90, RF BEAT 90, and both at 50; Chrome 29.3 to 30 for both. On the Mac the bends stay at the 30 a second the set is drawn at; the iPad's figure is still to measure.

- The quench: with it, the stage on a flat grey at 80 quenches itself and keeps sync (saturation 9); without it (the loop's gain unquenched) it holds in oscillation there (saturation 224, no sync). On Dusk, unquenched 100 is a flat moiré; quenched, the blanking bars still rake through.

**Review:** a peer review checked byte identity (six more mixes, with the controls undefined as older callers send them), recovery, the ring buffer's indexing and the KILLER wiring. Fixed from it: WORKS and HELD on their own started the chain, so a clean look switched to the decoded picture; the other station could replay a field from long before when RF BEAT jumped from 0 past 70 (it now starts from the field it comes up on); this section said the other station's programme was taken before the tape (it is after the deck); two figures (23%, not 30%, of lines unlocked at 30) and two README claims (where sync goes under RF BEAT; that 100 is the most saturated, which holds on the bars and not on Dusk, where 60 is). Tests were added for the quench, recovery, WORKS and HELD in the app, and a refused bank.

**Judged by eye** (Node bench renders and the page in Chrome and WebKit): stock 30 is visibly bent on Dusk (lifted noise, the burst rung up, colour pushed) but still mild on the card; 50 and 60 are strongly bent with the colour screaming; 70 to 80 are the raking-bars picture reported as the best at pushed 80; 90 and 100 thin the bars and fill with coloured oscillation, the most violent and most saturated on the slider, with little of the picture left. RF BEAT 85 to 90 is broad black and white zigzag bands with colour, 100 is coloured bands with the other station's picture in them; with KILLER on WORKS, 100 is the same bands in black and white.

**Still short:** the squegging's period is fixed by the coupling's constants, not by the circuit's own components, and there is no audible counterpart (the bend's oscillation would sing in the sound IF on a real set).

## Pass 25: hits (BENT HIT, RF HIT)

A bend is often something you hit rather than set: on a bent set, a momentary switch or a finger on the board slams the circuit and lets go. BENT HIT and RF HIT, beside their sliders, put BENT SIGNAL or RF BEAT at 100 while held and leave the slider untouched, so letting go returns exactly to where it was (the slider's own value, motion lane or LFO).
- **Holders.** Each hit keeps who holds it: pointers by id, the keyboard, and MIDI keys by name. It lets go when the last holder does. MIDI holds a hit while its note or CC button is held (a toggle-mode pad holds it from one press to the next), and a release always lets go, ahead of the latching-pad detection and the button's enabled state.
- **REC MOTION** records each hit as a lane of its own (0 or 1), so a hit plays back where it fell and the slider keeps its own lane. Pressing a hit while its lane plays hands the lane back; a hit held as its lane plays stays at the top.
- **The set** runs its signal chain while a hit is held and for 1.5 s after, as after a fault, so the relock is seen.

**Measured:** in WebKit and Chrome (real pointer down and up, VHS, BENT SIGNAL at 20): held, the chain is given 100 and the slider still reads 20; mean saturation 85 before, 142 held, 83 after; released, 20 at once. No console errors. Node: the pass-25 test (fingers, two fingers, keyboard, a hit running the chain and the set running on 1.5 s, BYPASS, window blur, MIDI notes and CC buttons, LEARN, UNMAP and DISCONNECT while held, REC MOTION playback, a hit held across a take's end).

**Review:** a peer review found five defects, all fixed: a key's release while LEARN was on was swallowed, and UNMAP, rebinding, DISCONNECT or an unplugged input left a MIDI-held hit stuck; a playing lane overrode a hit still held; leaving the window dropped MIDI holds that were still physically held; and the focus guard counted MIDI holders, so a tapped button could not take focus while a pad held a hit. The suite then caught a name the fix gave twice in the page's one script (the MIDI helper replaced the clip loader's own `letGo`, so a cut no longer stopped the old clip); it is renamed, and a test now fails on any top-level function declared twice.

## Pass 26: FB GAIN, the loop camera's gain past unity

Video feedback (a camera looking at its own monitor) settles while the loop's gain is below 1 and runs away above it: every pass comes back brighter than it went, until the camera clips. The looks' FEEDBACK and PAINT's TRAIL only set the mix, which is always below 1. FB GAIN is the camera's own video gain on both loops: 1 a pass at 0, 1.6 by 70 and 4.8 by 100, raised to the frame's length in passes (a frame at 15 a second is two passes). Each colour clips on its own, so the flood comes out coloured. Turned down, the loop is below 1 again and the flood dies away at the rate the loop's own trail sets. A still picture makes no pass, so its redraws have no gain. At 0 every use is behind `fbGain>0.`, so the shader computes exactly what it did.

**Measured** (Chrome and WebKit, the mean level, saturation and white share of the screen, read inside each draw every 150 ms):
- TUNNEL: 67 at 0; 119 at 60, 151 at 85, 171 at 100, with 10% of the screen at white; back at 0, 68 within 300 ms. The two engines agree within 1.
- SPIRAL: 77 → 189 at 100; back to 82 at 300 ms and 76 at 450 ms.
- LIQUID (WebKit), whose own FEEDBACK is high: 86 → 224 at 100; back at 0, 156, 124, 107, 98 … 87 over 1.2 s.
- CIRCUIT, with light feedback: 88 → 136 at 100, back at 89 at once.
- PAINT with TRAIL on HOLD: the flood stays, as anything painted at HOLD does, and the key paints over it (white share 85% → 62% in 3 s).
- At 0, byte for byte against pass 25: 10 cases (TUNNEL, CIRCUIT, SPIRAL, LIQUID, PAINT at HOLD and at 60 with the camera, RF BEAT with the camera, RECEIVER, MONITOR, GREEN) in both engines.

**Judged by eye:** the TUNNEL's nested frames flood out to white and magenta from the bright parts inward, the way a gained-up camera loop does, and the return to 0 is clean.

**Review** found two defects, both fixed. Paused redraws (dt 0) still applied the gain, so PAINT's loop grew with every slider moved while paused; the gain is now off when no pass is made. On PAINT the gain amplified the loop's random rounding, so black no longer stayed black; the gain now acts on what comes back, before the rounding. The README's decay wording was corrected: decay follows FEEDBACK or TRAIL.

**Eron's call:** FB GAIN is the look's, as FEEDBACK is, so a change of look (AUTO FX included) sets it back to 0. It could instead be carried across looks with PAINT's settings.

## Pass 27: speed: fields a second, FIELDS

The target: 30 fields a second at 432p on VHS with one or two bends up, counted as fields the signal thread returns, not page draws. The page draws at about 30 a second; a draw that needs the chain sends a field if the thread is free and shows the field that came back since. So a thread that takes longer than a draw misses every other draw, and the signal halves to 15, a cliff rather than a slope.

**Measured on this Mac** (VHS, BENT SIGNAL 30 and RF BEAT 20, 4 s per run, builds run in alternation, the machine otherwise idle):
- As shipped, the thread's round trip is 15–16 ms: 29–30 fields a second in WebKit and Chrome. The target holds here.
- To stand in for a slower machine, scratch builds add a busy wait to every field in the worker (20, 30 and 40 ms, so the round trip is about 35, 45 and 55 ms). At each, the fields fall to 15 or 14: the cliff.
- Node, the chain on captured frames: 16.6 ms a field with the two bends, 12.4 ms stock. The decoder's line loop is the largest share (26%), then BENT SIGNAL's stage (12%), the RF link (11%) and the raster (9%).

**Savings tried:** the decoder's line loop multiplies each sample by the gain three times; a version that multiplies once and rolls the products along is byte-identical (50 random fault sets up to 100), but measured in alternation it was within noise (16.2–17.0 ms against 16.2–16.7). Not kept: not worth the change. The loops are already tight; a real saving would mean restructuring the chain, which risks its output.

**Sending the next field when the thread comes back** (not at the next draw) is what moves the cliff. It is kept as FIELDS, beside RENDER: ON TIME (the default, exactly as before) or +1 FRAME. On +1 FRAME, a draw that finds the thread busy, while its round trip is longer than a draw, keeps that draw's knobs and sends the field the moment the thread is free. Measured (fields a second, ON TIME → +1 FRAME, WebKit / Chrome):
- round trip ~15 ms (this Mac): 30 → 30 / 29.3 → 29.5, unchanged; nothing waits;
- ~35 ms: 15 → 21.5–25 / 15 → 23.8–24.3;
- ~45 ms: 15 → 20.3–20.8 / 15 → 19.3–19.8;
- ~55 ms: 13.8 → 16.8 / 14.3 → 17.0.

**Timing:**
- Control to picture: on ON TIME a field is shown one draw after its knobs are read, or two when the thread is slower than a draw. On +1 FRAME, a field that waited is shown three draws after its knobs: a knob moved by hand shows a frame (33 ms) later. This is the one-frame delay, and why it is Eron's choice and off by default.
- Beat: the knobs that follow the beat (LFOs, motion lanes, COLOUR's step, TAKE's fader) are read ahead by the draws the field will take. On +1 FRAME a waiting field reads two ticks ahead. It was measured to be shown exactly one draw later than ON TIME's fields (the test checks the two-tick read), so against the beat it lands on the same tick as ON TIME's.
- STROBE and the camera are drawn at each draw, not in the chain, so they are unchanged. The draw rate stays at 30. The draws' 90th-percentile gap is unchanged (34.7–35 ms). The worst gap in 4 s rose from about 36 ms to 41 ms (Chrome) and 48 ms (WebKit), because the source is copied for the waiting field between draws.

**Review** found three races on +1 FRAME, all fixed and tested: an RF gap (a channel cut) arriving while a field waited went onto that field, a frame early and over the old picture's full carrier, so the gap now goes with the draw it was due at; a resize blanks the source, so a waiting field is dropped; a switch back to ON TIME, BYPASS or MIX 0 drops it too. The round trip was a smoothed mean, so one main-thread stall could turn waiting on for a quick thread; it is now the quickest of the last four. The test is a timed simulation: draws every 33 ms, each field back a set time after it was sent. At 45 ms it gives 20 to 24 fields a second on +1 FRAME and 14 to 16 ON TIME. At 12 ms the two are the same, and nothing waits. Every field's beat-locked knobs are read one tick ahead, or two for a field that waited.

**Still needs the iPad:** the thread's round trip there. If it is under 33 ms, FIELDS changes nothing. If it is over, ON TIME runs at 15 and +1 FRAME at 20–25. Whether that smoothness is worth a frame of hand delay is judged by eye and hand, on the iPad.

## Pass 28: READY presets and the quick guide

Nine built-in presets at the end of the PRESETS menu, as starting points for the new controls, from a light touch to destroyed: BEND LIGHT (VHS, BENT SIGNAL 30), BEND HARD (70), BEND OUT (100), BEND GREY (100 with KILLER on KILLS), RF BEAT (VHS, 85), BEND + RF (60 and 70), FEEDBACK FLOOD (TUNNEL, FB GAIN 75), PAINT FLOOD (VHS, PAINT with TRAIL 30, FB GAIN 25 and LOOP ZOOM 30) and DESTROYED (SPIRAL, BENT SIGNAL 100, RF BEAT 90, FB GAIN 30). Each is a look and the controls it turns, over the look's own settings with the camera, PAINT, COLOUR, SCAN and face at their defaults, so a preset looks the same whatever was on before. They load only from the menu, are not stored in banks and cannot be deleted. The names and values are functional placeholders for Eron to rename or retune.

**Judged by eye** (stills of each, playing the dusk loop, in Chrome and WebKit, which agree):
- the bends step evenly from a soft wobble to no picture, and BEND GREY is the killed grey;
- RF BEAT is the zigzag bands;
- FEEDBACK FLOOD is TUNNEL flooding to white and magenta.

On PAINT any gain floods to white: TRAIL keeps the loop near unity, so any gain past 1 runs away. With FB GAIN at 20, 25, 30 or 35 and TRAIL at 30, 40 or 60, the keyed colour sits on a white field each time. PAINT FLOOD keeps that look, with LOOP ZOOM moving the flood. DESTROYED was tried on TUNNEL (FB GAIN 50, 65, 85: a white box), on VHS (bends, RF, snow, tracking and shuttle: an even purple noise) and on SPIRAL. SPIRAL was chosen: a twisting white flood edged with broken signal keeps a shape while nothing of the picture is left.

**Test:** the list and its order; nothing loaded at the start; each preset loads its look and values, and every other control is the look's own or the default (with the camera and PAINT on before); not stored; not deletable; saved presets listed first and still deletable.

## Pass 29: ON THE BEAT

A scripted 16-bar set showed sources landing visibly late: a clip is cued and cut in once it is moving, so it had to be pressed about 0.3 of a beat early. ON THE BEAT (beside BPM: OFF, BEAT, BAR) arms a source, a look, a scene or preset, and the set's switches for the next line of the beat count, and lands them on it. OFF, the default, is exactly as before.

**Design, and why:**
- A source starts cueing the moment it is pressed and plays on from its cue to the line, rather than restarting at its top there: a restart would show its stopped first frame on the beat, which is what the cue exists to avoid. One not ready by the line waits for the next, and what was armed with it waits too, so they still land together; the note says so.
- The switches (SCAN, MOSH, PAINT, COLOUR, SLIT SCAN, STROBE, CAMERA) are held as well, because each changes a section as a look does: STROBE pressed with a look comes in with it. At MIX 0 or bypassed they act at once, as there they only say they need a look, unless a look is armed, when they come in with it.
- Never held: what is played by hand (the hits, ROLL, TEAR, TRACK, SIGNAL LOSS, HOLD FX, FREEZE and the loops, sliders, pad, TAP, POWER, BYPASS, RESET), what already runs on the count (TAKE, AUTO FX's own turns, REC MOTION's start), and B's menu. AUTO FX and REC MOTION pressed while a look is armed wait with it and come after it, because a look landing stops AUTO FX and lets go of a recording, so acting at once would undo them at the line.
- What is armed lands in the order it was pressed, so it ends as OFF would (PAINT, then a scene stored with PAINT on, leaves PAINT on). A scene or preset lands as it was stored at the press.
- A press up to 40 ms after a line counts as on it (CLUB66 and DUSK too, which are ready at once). Without it, a hand a little late waits a whole beat or bar. A clip, a file or CH + pressed that late cannot be cued in time and takes the next line.
- A count put back by more than a line, or put forward past the line, or a stall over it (more than 100 ms between draws), takes the next line, so nothing lands off the beat.
- **The chain's frame.** While the signal chain runs on its thread, a source's picture goes through it and is shown a draw later. So an armed source lands that much before the line (the last draw's interval, at most 50 ms), and a look, a scene or a switch, drawn at once, lands on the first draw at or after it. Armed together, they are seen on the same frame. The first build landed everything early; measured, that put the looks a frame early (below).
- **A cued clip is checked as it is ready.** The check that the browser can read the clip (one pixel drawn and read back) cost the landing draw 28–39 ms in WebKit, because it decodes a frame there: the draw itself came late. It now runs when the cue is ready, and the cut on the line costs 1–2 ms (measured, WebKit). A clip that cannot be read is dropped then, and the note says so.

**Measured** (Playwright on this Mac, machine otherwise idle, the engines run one after the other; Chrome with ANGLE on Metal, headless WebKit; 1194 × 834, the 126 LOOP playing, VHS, the three built-in clips; each press at a random phase). Each draw records the count, what is armed, and a signature of the picture (8 × 32 RGB samples of its centre, read after the draw). The change is the largest frame-to-frame jump from two frames before the landing to three after, against the largest jump of ordinary motion before the press. Counted in drawn frames from the first frame drawn at or after the line (0 is on it).

| | Chrome, BEAT | Chrome, BAR | WebKit, BEAT | WebKit, BAR |
|---|---|---|---|---|
| Source (a clip) | 0 ×7, +1 | 0 ×7 | 0 ×7, +2 | 0 ×5, +1, +3 |
| Look (VHS↔GREEN, TUNNEL→VHS) | 0 ×6 | 0 ×5 | 0 ×6 | 0 ×4, +1 |
| Both (a clip and a look) | 0 ×8 | 0 ×7 | 0 ×3, +1 ×4, +2 | 0 ×5, +1 ×2 |

- Chrome: 40 of 41 on the frame, and the other one frame after. Draw gaps: median 33.3 ms, 90th percentile 34.9 ms.
- WebKit: 30 of 41 on the frame, 38 within one. Headless WebKit draws about 24 a second here (median gap 41 ms, 90th percentile 54 ms, worst 130 ms; its draws take 25–49 ms each), so the last draw's interval often underestimates the next. A source then lands on the line rather than a draw before it, and its picture shows a frame after the look. The +3 is a grid clip whose cut barely stands out from its motion (2.6 times); the +2 source landed on time and its picture came two draws later.
- VHS→TUNNEL is left out of the table: TUNNEL builds from the picture over several frames, so there is no one-frame cut to find (the largest jump is 1.4–1.9 times the motion). In all eight presses it landed on the first draw at or after the line.
- Before the look fix, VHS↔GREEN landed a frame early in Chrome in 5 of 6 presses (−1), and both together ranged from −2 to +1. Before the cut fix, WebKit sources were +1 to +3 in 10 of 11.

**OFF is unchanged:** one scripted set (play, every look, the seven switches, number keys, CLUB66, DUSK, a clip, CH +, a file, STORE and RECALL, a READY preset, BYPASS twice, RESET, pause, a look paused, play) was played on this build and on e66c053 in the Node harness. The uniforms, draw count, note, file name and state were compared at each of 199 frames and steps: identical. With the menu set to BEAT, the same set differs from the first frame, as it should.

**Review** found twelve issues, all fixed and tested. A switch could not come in with the first look from the clean opening. Switches landed after the look, so a toggle could be inverted by a scene. CLUB66 and DUSK had no late grace. A decode error on an armed clip said nothing. A count jumping forward landed off the line. AUTO FX or REC MOTION pressed after an armed look were undone at the line. An armed LOAD or RECALL used a preset changed or deleted since the press. An armed DUSK did not let go of a clip still opening. A file's note offered a cancel it could not do. The landing ran outside the draw's error guard. The armed outline was invisible on a lit button, and in a list with `:has()` it would be dropped in a browser without it. Each fix was then undone in a scratch copy, one at a time, and the tests failed for each. A thirteenth was there before this pass and is left for a later one: a clip refused for want of a tap (MIDI, or iPadOS in Low Power Mode) stays paused on its first frame without the tap note, because the cut returns nothing for a clip that is not CH +.

**Eron's calls:** the 40 ms grace; a clip that plays on from its cue rather than restarting on the line; the switches held; B's menu not held; AUTO FX and REC MOTION after an armed look waiting with it.

**Still needs the iPad:** the timing there by eye and ear: whether sources and looks land on the kick on BEAT and BAR with the 126 LOOP, and whether Safari's draws are steady enough for a source to land a draw ahead (if they vary as headless WebKit's do, a source with a look can show a frame after it).

## Local bumpers: ANALOG_BUMPERS (a build option)

Eron's bumper clips are played from the iPad build only and are never committed: the repository is public, and they are his own renders. `ANALOG_BUMPERS`, beside `ANALOG_SAMPLES`, names a local folder; each MP4 in it becomes a source button at the end of CLIPS, ordered by the number its name starts with and labelled with the rest of the name. Each is listed in `assets.clips` as the built-in clips are (its data rides outside the script: see the memory section below), so it is in B's menu and on CH +, and plays with ON THE BEAT, MOSH, SCAN and TAKE through the same path. Like the built-in clips, the buttons are not MIDI targets (CH + is). Without the variable the built page is byte-identical to the one before the option (compared with `cmp`), but for the few lines that read local clips, which find none, and the fix to a refused clip below. build.py refuses to write a page with them inside the repository, and the test suite builds its page with the variable cleared, so a shell that has it set neither fails the tests nor loads the clips into them.

**Measured** with eight 960 × 540 H.264 clips, about 8 MB, built into a 16.4 MB page (5.7 MB without). Playwright on this Mac, machine otherwise idle:
- Load (file to the controls ready): WebKit 0.7–1.0 s with them against 0.4–0.8 s without (two runs each); Chrome 0.7–1.0 s against 0.6 s.
- Memory, the test browser's content process: WebKit 432 MB idle with them against 171 MB without, and 524 MB against 264 MB after every clip played twice. Chrome's renderer: 154 against 136 MB, and 290 against 260 MB. WebKit holds about 260 MB more for 10.7 MB more page; broken down and cut in the next section.
- Press to cut (OFF): the bumpers 218–313 ms in WebKit and 61–117 ms in Chrome, as the built-in clips in the same page (222–466 and 80–339).
- With ON THE BEAT, the picture change from the line (bumpers, DUSK and the card; 30 presses each): Chrome 0–59 ms, 28 of 30 on the first frame at or after the line and all within one; WebKit 13–113 ms, 23 of 30 on it and 27 within one (one more reading, 69 ms early, is a cut too faint to find).
- The rack: two rows on the iPad in both orientations and three on a phone, every button at least 44 px, none outside the page or overlapping.
- With each bumper as the source, MOSH and SCAN change the picture, B with a bumper takes over a bar with TAKE, and CH + steps through all eleven clips. No page errors.

**Still needs the iPad:** whether Safari keeps the 16 MB page without reloading the tab (the memory above is headless WebKit on a Mac), and its load time there.

### The bumpers' memory: carried outside the script

**Correction.** The figures in this section's first two lists are resident size (RSS). RSS counts memory the system can take back, and it overstated the bumpers' cost several times over. macOS `footprint`, page process plus GPU (video) process, three fresh WebKit runs per page, load average about 7–9:
- Without the bumpers: 57–58 + 63–70 MB idle, a peak of 224–244 MB while flipping through every clip twice, and 82–86 + 103–107 MB after. Median press to cut: 243–297 ms.
- fff6387 (clips in the script): 108 + 61–66 MB idle, a peak of 278–297 MB, and 131–134 + 93–98 MB after. Median cut: 266–275 ms.
- 09e1c6a (clips outside it): 87–89 + 66–68 MB idle, a peak of 257–272 MB, and 103–106 + 94–104 MB after. Median cut: 253–267 ms.

So carrying them outside the script saves about 20 MB idle and 28 MB after, on the page process only. That is about 40% of what the bumpers cost there, with no change to how fast they cue. The change is kept. The RSS lists below are left as measured.

**Measured**, WebKit's content process idle after load, three fresh browsers per page. This is memory, so the Mac's load at the time (averages 6–14) matters little. Why WebKit holds so much more for the clips inside the script is not established. The script has a few characters past Latin-1, which makes WebKit hold all of it at two bytes a character, but the built-in clips' 4.2 MB costs almost nothing there (below), so that alone does not explain it.
- Without the bumpers: 160–176 MB. With them as data URLs in the script, as in fff6387: 331–469 MB.
- Their buttons kept and their data dropped: 161–177 MB, so the buttons cost nothing.
- The same bytes in inert `<script type="application/octet-stream">` elements the page never reads: 235–260 MB. Removed after load: 234–241 MB. Read into Blob URLs: 246–251 MB.
- The three built-in clips (4.2 MB of base64) moved out of the script the same way: 154–157 MB against 156–163 MB. The default page keeps them where they are.

**Chosen:** each bumper rides in an inert element, which the page reads once as it starts into the data URL the built-in clips already play from, then removes. Blob URLs were rejected: from one, WebKit took 0.7–2.2 s to cut a bumper in, against 0.2–0.3 s.

**Measured, before and after** (the bumper page, two runs per engine, load average 5–14; marked as under load):
- WebKit: 234–236 MB idle against 423–446 MB, and 327–330 MB against 512–540 MB after every clip played twice. Press to cut for the bumpers: 175–323 ms against 174–349 ms (the final page, at load average 8: 208–390 ms, 237 MB idle, 336 MB after). File to controls ready: 0.55–0.59 s against 0.68–0.71 s.
- Chrome (one run each): renderer 141 MB idle against 154 MB, and 266 MB against 297 MB after. Press to cut 57–86 ms against 59–131 ms. Controls ready 0.58 s against 1.07 s.
- ON THE BEAT (bumpers, DUSK and the card; 27 presses each): Chrome 25 of 27 on the first frame at or after the line, all within one. WebKit 19 of 27 on it and 23 within one; the worst was the first press, 433 ms late behind a 380 ms gap in drawing.
- Sources only in WebKit, the old page and the new one alternated, two runs each (30 presses each): 14 of 30 on the frame against 16 of 30. A cut from one bumper to the next is often too alike to place by picture: readings run from −3 to +4 frames, and the early ones cannot happen. No difference between the two pages shows through that.
- MOSH, SCAN, B with TAKE and CH + with every bumper, in both engines: as before, no page errors.

**Not measured:** Safari on the iPad itself.

## A clip refused for want of a tap (fix)

In the path where the browser refuses to start a clip without a tap (iPadOS in Low Power Mode, or a cut from MIDI), `cut()` returned nothing for a clip from the rack or a local file, and `true` only for CH + while playing. The clip was cut in on its first frame with a note saying it was playing, and no later tap started it. It now returns `true` for every cut it makes; paused meanwhile, the note says to press PLAY, which starts it. The test, which covered CH + only, now covers a rack clip, a local file and a pause before the refusal, and fails against the old code.

## Pass 31: sound sources (TRACK, LIVE INPUT, MASTER BUS) and what the bands hear

The Director's brief: one SOURCE selector in both views (TRACK, LIVE INPUT, MASTER BUS) so the picture reacts to whatever is on air, live DJ sets included, without touching the broadcast audio; reactivity automatic in SIMPLE and adjustable in PRO, on one engine. With it: BASS was pinned (measured by the parent on fff6387: the near-full-scale loop 100 on the kick and 98 between, WebKit 100/99; a sustained bassline 100/100; real sets at or above 99 for 75 to 100% of the time; the loop at -30 dB 70/39), and findTempo took any reading (room noise loaded as a track set 118.4 BPM).

### Why BASS was pinned

`band()` took the RMS of the analyser's byte spectrum (dB mapped 0 to 255 over -100 to -30 dBFS) over 35 to 155 Hz, subtracted 0.2 and multiplied by 1.8. A mixed track's bass sits well inside the top of that range all the time, so the level was near 1 between kicks too, and the envelope's 110 ms decay never fell before the next kick. It measured loudness against a fixed scale, so a hot track pinned and a quiet one barely moved.

### What the bands hear now (listen.js)

Each frame, from the analyser's float dB spectrum (2048 points, unsmoothed), for BASS (30 to 180 Hz), MIDS (250 Hz to 2 kHz) and HATS (4.6 to 9.6 kHz):

- HIT: the mean rise of the band's log spectrum from the frame before, falls ignored, against its own running peak (letting go over about 4 s, with a floor), 1.2 of the peak full (0.65 since pass 33, below). A sustained note does not rise, so it does not hold the knob up between kicks.
- LEVEL: the band's level against its running peak (letting go at 2 dB a second, floor -90 dBFS), as an amplitude (held to 1/1.12 of it until pass 33; full at the peak since).
- HYBRID: 0.65 HIT + 0.35 LEVEL, after the hybrid envelope of extract_frame_envelope in Kentskooking's ComfyUI-MiniMaxH3-Experiment (sampling/audio_lora.py, MIT), which normalises over a whole file; ours is causal, with the running references standing in.
- Then an instant attack (ATTACK slows it), a release to a tenth in RELEASE (167 ms, as the reference's), and a power of SHARP (1.75). SENS scales the input to the curve.
- A gate keeps silence and steady noise still: the sound's slow level (about 1 s) must be above -105 dBFS, and its onsets must stand out from their own average (the peak of the whole-spectrum rise over 3 s against its mean over 2 s: steady noise measured 1.0 to 1.2, music 1.6 and up, quiet passages of the real sets excepted, where it dips to 1.1); it opens over 0.15 s and closes over 0.6 s. (Pass 33: it closed below 1.35, which shut it on busy passages of real sets; it now closes below 1.2, and still opens above 1.6.) The first frame after a reset only sets where the next frame rises from; since pass 33 no rise counts after silence (under -105 dB) until the analyser's window is full of sound, 46 ms at 44.1 kHz. Since pass 34 a steady beat (a tempo reading of 7 or more) holds it open against everything but silence (below).

Why 2048 points and not the reference's 4096 (85 ms): offline (the analyser modelled: Blackman window, 30 frames a second) 2048 gave the kick a larger lead over the moment before the next kick on every sound and its peak 20 ms sooner; the tables below are at 2048.

### The tempo of a live source

A track's tempo comes from analysing the whole decoded file once. A live source has no file, so the last 8 s of the sound (time-domain samples from a second, 8192-point analyser fed by the first, decimated to about 11 kHz) go to the same finder (tempo.js, on its worker) every 2 s. A single 8 s window is not enough to trust: offline, over the clips, one window in nine read the beat 0.45 of a beat out, and a hard passage of a real set read 102 BPM against 128. So:

- a tempo is taken once two readings in a row agree within 0.5% (three, when it is more than 4% from the tempo the count runs at, which is what kept the set's 102 out);
- under a confidence floor of 7 (silence, noise, a breakdown with no beat) nothing is taken and the tempo holds;
- the beat is taken only when two readings agree on where it falls within 40 ms (modulo a beat), and the count is then drawn onto it a little at a time, at most 12% faster or slower than the tempo, so the bar count and AUTO FX never jump;
- once the count is on the sound's beat, a move of more than a quarter beat needs a third reading to agree. Found in Chrome: some 8 s windows put the 126 loop's beat on its off-beat (it is a dub loop: the off-beats are strong), and in one run of four two did so in a row, which drew the count onto the off-beat for 5 s until two good readings drew it back. The windows the page gathers match the sound throughout (each 100 ms of a window found in the file at one constant offset, 18 to 22 ms); what differs from the offline runs, where no window erred, is the rate: Chrome's context ran at 44.1 kHz here, and offline at 44.1 kHz 5 windows in 205 read the off-beat, at 48 kHz none. A move to the off-beat that is real (a track dropped out of phase) now takes 6 s instead of 4;
- a reading that comes back after the source changed, or after the window started afresh (a pause, a change of source, AUTO BPM), is dropped.

The same floor now gates a track's tempo: before this pass findTempo set a grid from any reading (room noise loaded as a track set 118.4 BPM). Measured confidences: the loops 11.6 to 17.7, steady passages of real sets 7.6 and up, room noise 2.2 to 5.1.

×2 and ÷2 (PRO) correct a reading at half or double time without changing the finder's prior (towards 120 BPM): fast_174 reads 87, as a track does. With a live source the factor is kept and every later reading scaled by it.

### MASTER BUS: the helper, and what VLC allowed

The speaker feed (F-13) is Opus in MPEG-TS over SRT, encrypted (pbkeylen 16), with speaker.py's srtsink as listener on port 9010. A page cannot speak SRT, so a helper on the Mac receives it. Constraints: receive-only, nothing installed (VLC.app was already there), the passphrase and address never on a command line, in a log, in the page or the repository.

- VLC 3.0.21's SRT access module is a caller only (it cannot listen), which is what the feed needs. ffmpeg on this Mac was built without libsrt.
- VLC takes the passphrase from an alternate settings file (`--config <file>`, section `[access_srt]`, `passphrase=`), not only from the command line. Verified: with a 5-character passphrase in the file VLC logs "Failed to set socket option passphrase", and with a valid one it goes on to schedule the SRT connect. The address goes in a one-line playlist file, so neither appears in the process's arguments (checked with ps).
- VLC's verbose log prints the address, so the helper never runs it verbose and never passes its messages on: it reads them only for the kind of failure (a refused passphrase, a rejected connection).
- The settings file must be a regular file, owned by the user, with no group or other permissions, outside any folder with a .git; the helper refuses it otherwise and says why. The files given to VLC are written 0600 in a 0700 temporary folder, removed whenever VLC exits, and the folder when the helper stops.
- The page and the sound share one origin (the helper serves both, under a random path new each start: 18 random bytes; since kept across restarts, see "The SRT hop" below), so the page's Content Security Policy needs only `connect-src 'self'`, and nothing else on the network can ask for the feed without the path. With --lan it serves the network too, over plain http.
- Pages: at most four at once; a page that stops reading (its network gone, an iPad asleep) is let go within about 10 s without holding the others up (measured: the other page kept 96.1 kB/s, real time, while one connection read nothing). VLC silent for 5 s once playing is a dropped feed: stopped, said, and started again (1 s, then backing off to 10 s while there is no feed; since then a refusal and no feed are said sooner, see "The SRT hop" below). The page says each state once and asks again quietly; an open connection with nothing for 3 s is a feed stopped, not a quiet one.

Tested against a stand-in on this Mac: ffmpeg encoding the 126 loop as Opus (stereo, 320 kbps: libopus caps mono at 256) in MPEG-TS over UDP, and the helper with a test address in place of the SRT one (both since replaced by a real SRT listener: see "The SRT hop" below). Not tested: the SRT hop itself (no SRT listener is available on this Mac to stand in: VLC is caller-only and ffmpeg has no SRT), so the passphrase, the latency and the wrong-passphrase and rejection messages are tested only as far as VLC accepting the settings file; the real feed (not connected, by instruction); the helper over the LAN to the iPad.

### Measured

Offline, the analyser modelled (2048 points, Blackman window, 30 frames a second, the same listen.js), BASS in HYBRID at the defaults; "kick" is the mean at the kick, "before next" the mean just before the next kick (the last twelfth of the beat), on fff6387 and now:

| Sound | fff6387: kick / before next, pinned | now: kick / before next (ratio), pinned, peak after the kick |
| --- | --- | --- |
| 126 loop, -11.8 dBFS | 100 / 100, 98% | 57 / 2 (26), 0%, 30 ms |
| 126 loop, -41.8 dBFS | 77 / 37, 0% | 58 / 2 (26), 0%, 30 ms |
| sustained bassline, 124 | 100 / 100, 100% | 67 / 7 (9.5), 0%, 30 ms |
| 174 | 100 / 100, 97% | 75 / 2 (48), 0%, 36 ms |
| real sets (six 40 s clips) | 79-100 / 75-100, 65-100% | 28-52 / 5-13 (2.3 to 9.9), 0%, 10-51 ms |
| room noise | 21 / 20 (mean 21) | 0 |
| silence | 0 | 0 |

The aim (the mean at the kick at least twice the mean just before the next, pinned under 10% of the time) is met on every sound; the closest is a real set with a busy low end (28 against 12). The loop 30 dB down moves as the hot one does. HATS on the loop: 72 against 1 (it hits on the off-beat, 268 ms after the kick).

In the browsers, the built page at 768 × 432 (the 126 loop as a track, 20 s; WebKit's kicks taken from the track's time as the page corrects it):

| Track | Chrome, fff6387 → now | WebKit, fff6387 → now |
| --- | --- | --- |
| loop -11.8 dBFS | 100 / 100, pinned 97% → 65 / 3, 0% | 100 / 100, 93% → 41 / 3, 0% |
| loop -41.8 dBFS | 73 / 35 → 65 / 2 | 71 / 39 → 56 / 4 |
| sustained bassline | 100 / 100, 100% → 59 / 7, 0% | 100 / 100, 95% → 50 / 7, 0% |
| room noise | 21 / 20 → 0 | 21 / 19 → 0 |
| silence | 0 → 0 | 0 → 0 |
| frames a second | 30 → 30 | 29.8-29.9 → 29.7-29.9 |

The live sources, with the 126 loop as the signal. Chrome's fake audio capture could not be used: in both Chrome and Playwright's Chromium on this Mac, getUserMedia waited on macOS's own microphone permission for the test browser, which was not given. So LIVE INPUT was fed, in both browsers, by a stand-in: getUserMedia replaced by a stream destination playing the sound from a second audio context, with a known start. That tests everything from the stream on (the analyser, the bands, the windows, the follower, the count); not a hardware input. MASTER BUS was fed by the bus helper from the stand-in feed over UDP. Beat error: where the count crosses each whole beat, against the nearest kick as the stand-in plays it, from 4 s after the first lock; sound to picture: from that kick to the first frame drawn with BASS at a quarter or more (the frame's start, before compositing). Nothing else running.

| LIVE INPUT, the loop | Chrome (5 runs of 60 s) | WebKit (2 runs of 60 s) |
| --- | --- | --- |
| BPM (126) | 125.99 to 126.03 | 126.02 to 126.04 |
| first lock, after choosing it | 11.6 s | 11.6 s |
| beat error, mean / worst | 25.8-29.6 / 32.4-36.1 ms, all late | 58.4-58.6 / 63.9-64.8 ms, all late |
| sound to picture, median / p90 | 60-64 / 75-79 ms | 93-94 / 108 ms |
| BASS, kick / before next | 57-62 / 4 | 58-59 / 7 |
| frames a second | 30 | 30 |

Other sounds through LIVE INPUT (40 s; Chrome / WebKit): the loop at -41.8 dBFS 126.01 / 126.01 BPM, beat error 26.7 / 59.9 ms mean, 37.1 / 65.0 worst; the sustained bassline 124.35 / 124.00 (truth 124), 24.4 / 57.2 mean, 34.3 / 61.1 worst; 174 reads 87.01 / 86.99 (half; ×2 gives 174), 26.6 ms mean in Chrome against the 174 kicks; the 122-125-128 mix ends at 128.01 / 128.00; room noise and silence: nothing moves (the largest value of any band or MOD 0), no tempo is taken, the BPM stays where it was. Three real-set clips (36 s, within their length; their grid from their first 15 s, which they keep within 12 ms offline): 119.89 / 122.01 / 127.96 BPM in Chrome against 119.91 / 122.03 / 127.95 offline, first lock at 11.7 to 13.7 s; beat error 20.7-32.6 ms mean, 33.6-41.6 worst in Chrome; 52.3-65.3 mean, 59.6-82.4 worst in WebKit. MASTER BUS from the stand-in feed: 126.01 BPM at 11.6 s in Chrome, 125.98 at 11.6 s in WebKit, 30 and 29.9 frames a second.

The beat is late by a constant, about 20-30 ms in Chrome and 50-65 ms in WebKit. Part of it is the stand-in's own hop (one audio context into another through a stream: each 100 ms of the window the page gathers sits 18 to 22 ms behind the stand-in's clock in Chrome). A real input has its own input latency instead, not measured here. A fixed lead set from the rig's measured latency would take it out; not done.

Cost: the hearing (listen.js, a frame) takes 0.054 ms and the gathering for the tempo 0.011 ms (Node, the same V8 as Chrome), against a 33 ms frame; the tempo finder runs on its worker, about 30 ms for each 8 s window every 2 s. Every run above held the page's 30 frames a second at 432p, as fff6387 did. 720p and the iPad were not measured for this pass.

SIMPLE's layout: the SOURCE menu (116 by 44 px) fits the transport's lines as they were. Measured in WebKit at 1180 × 820, 820 × 1180, 1366 × 1024, 1024 × 1366, 390 × 844 and 430 × 932: the page's height is the same as fff6387's at every size, and no visible control is under 44 px. Over 950 px wide the track name now takes 96 to 180 px of what its line leaves (103 px at 1366 × 1024: "126 / DUB LOOP" in full; longer names are cut with an ellipsis sooner than before).

### Not tested

- A hardware input (a mixer's record out, a line in): LIVE INPUT was fed by the stand-in; Chrome's fake capture needed a macOS permission not given.
- The SRT hop: no SRT listener could stand in on this Mac, so the passphrase, the latency and the refused-passphrase and rejection messages are tested only as far as VLC accepting its settings file. (Since tested against a real listener: see "The SRT hop" below.) The real feed was not connected (by instruction); opening its port to the helper is the Director's decision.
- The helper over the network (--lan) to the iPad, and anything on the iPad itself: LIVE INPUT there needs an https page; iPadOS's audio session with an input open.
- 720p with a live source.

## The SRT hop, against a real listener

OBS.app on this Mac carries libsrt 1.5.2, which works from Python by ctypes (its mbedTLS neighbours loaded first). Built on it, a listener with the speaker feed's shape stands in for the station: ffmpeg encodes stereo 48 kHz as Opus at 320 kb/s in 20 ms frames into MPEG-TS, paced in real time, and the listener sends it in 1316-byte packets, with a passphrase, pbkeylen 16 and latency 200 ms, to every caller, whether or not one is connected (as speaker.py's srtsink does). Loopback only, made-up passphrases, OBS itself never started. bus.py with VLC connects to it as the caller, exactly as it would to the station. bus_test.py is that stand-in and a test of the helper against it; it takes the library from CLUB66_SRT_LIB and skips without it. bus.py does not use the library.

What the real listener showed (measured):

- The right passphrase: connected, the sound arrives in real time (5.03 s of PCM in 5 s, -11.9 dBFS).
- A wrong passphrase: VLC does not give up. libsrt refuses the handshake ("Incorrect passphrase") and VLC asks again about 50 times a second (712 refusals in 15 s), forever, so the helper's state stayed "connecting" and the page never said why. Now the first refusal is said at once (the page shows "the feed refused the passphrase" within about 3 s), VLC is stopped, and the helper asks again every 30 s: a passphrase changes only when a setting does.
- No listener: VLC schedules a connect every 3 s and never exits, so the state also stayed "connecting". Now, 6 s with nothing is said as no feed, and VLC keeps trying: the sound follows once the listener is there.
- The listener killed mid-play: the page says the feed stopped arriving 4 s on (its 3 s watchdog), then the drop, then no feed; the listener back, the sound returns by itself, 4.0 s after it is there (VLC's own retry every 3 s is most of it).
- Muted (zeros, the stream open, as the feed is while the station's output is stopped): Opus carries digital silence as exact zeros, the page's stream stays open and on, BASS, MIDS and HATS fall to 0 within a frame, the beat runs on, and the tempo held (within 0.1 BPM; the one reading taken across the return of the sound, 88.95 BPM at confidence 29.6, was not taken, being more than 4% off and alone). The gate stays open for about 16 s of digital silence (its slow level falls 4.3 dB a second): harmless, as it only scales the bands, which are already 0.
- The helper restarted while the page was open: the page says the helper is not answering within 1 s; before, a restarted helper had a new random path, so the open page could never find it again (it would have to be reloaded from the new address). The path is now kept in bus.path beside the settings file (owner-only, created so from the start, replaced atomically), and the page carries on by itself; --new-path makes a new one.
- The page asked the helper again at most 8 s apart, so the feed or the helper back took up to 8 s to be followed (measured: 8.0 and 8.2 s). The page asks only the helper on this Mac or this network, never the station, so it now asks at most 2 s apart: measured again, 4.0 s for the listener back and 4.4 s for the helper back (of which VLC starting and connecting is about 2).

VLC and the passphrase (checked): VLC never prints the passphrase, at its default verbosity, -vv or -vvv. Its debug output (-vv and -vvv) prints the address (the playlist entry and the SRT connect), so the helper never runs it verbose and never passes its messages on; libsrt's own warnings ("Incorrect passphrase", with no address) reach stderr at every verbosity, --quiet included, which is what the helper reads for the kind of failure. The helper now runs VLC with --quiet, --no-file-logging and --no-syslog (off by default, but made explicit). VLC reads only the helper's own settings file (--config), so the user's VLC preferences are neither read nor written (unchanged since March). The files VLC is given are created owner-only (os.open with 0600, a fresh file each time, never chmod afterwards) in a 0700 temporary folder and removed whenever VLC exits.

The UDP stand-in of pass 31 is gone, and with it the helper's unencrypted test address: the SRT listener tests everything it did, and the passphrase, the refusals and the losses it could not. A test path in the helper is code the real feed never runs.

bus_test.py (5 cases, 79 s): the right passphrase, then muted, then sound again (VLC's files 0600 in a 0700 folder while VLC has them; silence read to the byte, so an ended stream cannot pass for it); a wrong passphrase said once within 5 s, VLC stopped and its files gone while it waits, and then, with the listener gone, no feed said rather than the refusal of before; no listener yet, then there; the listener lost mid-play and back; the helper restarted under an open stream keeps its address (bus.path 0600); and in each, that neither the passphrase nor the address shows in the helper's output or in any process's arguments (ps). Each check fails when what it guards is broken (tried: the refusal not acted on, no "no feed" while VLC tries, the old no-feed rule, a new path each start, the passphrase in VLC's arguments, the address printed). Its failure messages name what showed where, never the value. Every process it starts ends with it: with the test runner killed outright (SIGKILL), its four processes (stand-in, ffmpeg, helper, VLC) were gone within 8 s, and the helper's private folder with them; only the test's own folder (that run's made-up passphrase, owner-only) is left for the system to clear.

A peer review of this pass found, and this pass fixed:

- A refusal followed by the station going away stayed said as the refusal: the next VLC, with no listener, never exits and hears no refusal. Now 6 s with nothing and no refusal is no feed, whatever was said before. The check and the start of the sound share the state's lock, so "on" is never overwritten.
- The state is set before the pages are let go, so a page asking again meanwhile hears why, not "on".
- Refusals are read only before the first sound; a refused connection (some pass, such as a full backlog) is asked again every 10 s, a refused passphrase every 30 s.
- A VLC being started and the helper closing could cross, leaving a VLC running after the helper (one asking 50 times a second, if refused): starting VLC and closing now take one lock. A VLC that ignores being stopped is killed after 5 s. An error in the helper's loop (VLC moved or updated) is said by its kind, with no message or values, and tried again in 10 s, where it stopped the helper's feed silently. Closing the Terminal (SIGHUP) cleans up as Ctrl-C does.
- bus.path is written only once the port is bound (a copy that cannot start changes nothing), through mkstemp; unreadable bytes in it give a new path, not a traceback.
- The helper's own description said VLC prints neither the passphrase nor the address at any verbosity; its debug messages print the address. Corrected, as the reason it runs quiet.

### Sound to page, over 10 minutes

The 126 loop's shape from the stand-in through bus.py to the page, 600 s in each browser (432p, VHS on, 30 frames a second throughout). Every 2 min the feed was muted for 2 s and the sound brought back about 110 ms before a kick: the first sample that is not zero after the silence left the stand-in at a known time (its log, on this Mac's wall clock) and reaches the analyser when the page schedules it (on the context's clock, read against the same wall clock), so the delay is known to the sample, with no beat to mistake. The picture's delay is the first frame with BASS rising through 0.25 after each kick, on the anchors' branch. Chrome's minutes 2 to 7 ran beside the helper's own tests (another VLC, ffmpeg and stand-in): marked "load"; WebKit ran alone.

| | Chrome | WebKit |
| --- | --- | --- |
| sound to the analyser, at 0.4, 2.4, 4.4, 6.4, 8.4 min | 616, 614 (load), 607 (load), 610 (load), 607 ms | 609, 607, 605, 603, 602 ms |
| of which, to arrive at the page | 353, 334, 277, 339, 344 ms | 320, 329, 352, 339, 355 ms |
| of which, the page's schedule-ahead | 260, 277, 207, 268, 240 ms | 227, 255, 250, 261, 244 ms |
| the picture (BASS), each minute's median, first and last | 656, 647 ms | 656, 647 ms |
| the schedule-ahead, each minute's median, first and last | 289, 280 ms | 282, 270 ms |
| drift over 10 min: sound, picture | -11, -8 ms | -9, -6 ms |
| sound arriving in a burst (schedule-ahead 160 to 190 ms before; nothing ran short) | 3 (at 141, 189 and 270 s: load) | 0 |
| tempo (126) | 125.61 to 126.19; outside 0.15% for four stretches of 2 to 4 s | 125.85 to 126.45; two stretches |

Where the 610 ms goes: SRT's latency (200 ms, the feed's own setting), VLC's buffering and decoding with the helper's 85 ms chunks (about 130 ms together; it varies by up to 75 ms with where the sound falls in a chunk) and the page's 250 ms schedule-ahead; the picture follows about 40 ms after the sound (the analyser's window and the frame). Within a minute, most kicks are heard 625 to 672 ms on; the lower tenth (539 to 553 ms) is the loop's bass notes just before some kicks.

The drift is the page's clock: the arrival holds, and the schedule-ahead shrinks by about 1 ms a minute, the page's audio clock running 15 to 20 ppm faster than the stand-in's (this Mac's system clock). At that rate the schedule-ahead reaches its 50 ms floor after about 3 hours and is set back to 250 ms: a 200 ms gap in the sound analysed (heard by no one), and the count drawn back onto the beat over a few seconds, never jumped. A station clock running faster would instead grow it to the 1 s ceiling. The station's clock against this Mac's or the iPad's audio clock is another pair, with its own rate: not measured.

Left as it is, by decision: the 610 ms stays and the helper's chunks are not trimmed. Whether the count needs a lead depends on where the console's picture joins the programme, which is not settled.

An option, not built: a beat lead, off by default. A single setting for the rig, 0 ms unless set, that places the count that much ahead of the beat it hears (for MASTER BUS, the delay measured here, about 610 ms; for LIVE INPUT, the input's own latency), with nothing changed at 0. It would be a set setting, like ON THE BEAT, not saved in looks or presets. A small lead is safe to get slightly wrong, since the follower keeps drawing the count onto the heard beat less the lead; a large one is only worth it once the picture's own path to the programme is measured.

### Still not tested

- The real server: its firewall, the internet between it and here, and the feed itself (GStreamer's Opus encoder and MPEG-TS muxer, alignment 7; the stand-in uses ffmpeg's, with the same 1316-byte packets). That waits for the Director's OK to open the port.
- A refusal that prints none of the lines the helper reads would leave VLC asking again about 50 times a second while the helper says no feed: libsrt 1.5 prints one for a wrong passphrase and a rejection; other versions were not tried.
- The helper over the network (--lan) to the iPad; the iPad's clock against the feed's.

## Pass 32: SYNTH, a picture source made from nothing

Asked for: a source made from nothing, as a button in the source row, in B's menu and on CH +, through the same chain as footage, ON THE BEAT included. Generators (oscillators, noise fields and shapes) that modulate each other. The sound moves the picture: the motion follows the beat count, pushed 1.0 to 2.5 times on each hit; BASS, MIDS and HATS reach different things; with no sound it moves on the BPM, and silence settles it rather than freezing it. SIMPLE has one button and a short menu of patches; PRO has each generator's controls, as LFO, MOD and MIDI targets. Use the existing WebGL context: no second canvas, no library, nothing from hydra-synth. README.md, "SYNTH", describes what was built.

### How it reaches the chain

Everything that treats footage reads the source canvas (`base`): the sampler, MOSH, SLIT SCAN and HOLD on it, the screen pass from its upload, and the signal chain from its 752 x 240 raster. So SYNTH is drawn into `base` (and into B's raster), not beside it. It is drawn by one GL program in the screen's own context, into the top left of the canvas, and copied from there with `drawImage`. The screen pass then draws over the whole canvas, as it does at every draw, so nothing of SYNTH's own drawing is ever shown or saved. It is drawn inside the draw, after the knobs are read for it, so LFOs, motion lanes, MOD and the bands reach it on the frame they are read for; the source's FX then run on it, as they run on a clip's frame.

The alternative, drawing into a texture and reading it back, costs a read back of the whole picture at every draw (`readPixels`, a stall). For the take, at 1080p, that was measured at 29 ms in WebKit and 6 ms in Chrome. The copy from the canvas costs WebKit a snapshot of the whole buffer; Chrome copies on the GPU.

Where the screen's buffer is smaller than the picture by more than a tenth, SYNTH is drawn and copied a cell at a time, so it is not softer than a clip. Within a tenth it is drawn at the buffer's size and scaled up in one copy. In a 759 x 427 buffer at 432p, four cells cost WebKit 14 ms a draw, against 8 ms for one copy.

### Measured

The draw's main-thread time (drawSource plus gpu.draw, median over 6 s, about 180 draws) and the page's own fps meter, with the 126 loop playing. These were taken in Playwright on this Mac (8 cores), Chrome 159 and WebKit (Playwright build 2140), headless, in a 1180 x 820 window. The canvas's buffer was 759 x 427 at a pixel ratio of 1 and 1518 x 854 at 2. Load averages were 3.5 to 4.3, so these numbers were taken under load. The main-thread time leaves out the GPU's own time; the meter includes it.

fps (ms a draw):

| Case | Chrome | WebKit | WebKit at 2x |
|---|---|---|---|
| 432p clean, clip (TWO YEARS) | 30 (0.7) | 21 (42) | 21 (43) |
| 432p clean, SYNTH BARS / MARBLE | 30 (0.6 / 0.5) | 30 (9 / 8) | 30 (12 / 9) |
| 432p VHS, clip | 30 (6.2) | 19 (44) | 19 (44) |
| 432p VHS, SYNTH BARS / MARBLE | 30 (8.9 / 9.0) | 30 (11 / 12) | 30 (12 / 12) |
| 720p clean, clip | 30 (0.7) | 17 (51) | 17 (51) |
| 720p clean, SYNTH BARS / MARBLE | 30 (0.7 / 0.7) | 30 (22 / 22) | 30 (20 / 20) |
| 720p VHS, clip | 30 (7.0) | 15 (53) | 14 (53) |
| 720p VHS, SYNTH BARS / MARBLE | 30 (14.6 / 14.8) | 26 (24 / 24) | 27 to 28 (22 / 22) |
| 720p VHS, the CLUB66 card | | 30 (17) | 30 (17) |

- **432p holds 30 fps** with SYNTH in both browsers, clean and through VHS, at both pixel ratios. MARBLE, the heaviest patch (the noise field read twice more for WARP), costs no more than BARS.
- **Before and after, for a clip.** Playwright's WebKit takes about 43 ms a draw over a clip, the same in a build of the last commit (2434952): 21, 20, 17 and 15 fps there against 21, 19, 17 and 15 here. SYNTH changed nothing for a clip. That WebKit build's video decoding is a poor baseline (Safari's own decoder is not measured here), so the card is in the table as well.
- **720p in WebKit:** through VHS, SYNTH costs about 5 to 8 ms a draw more than the card (the copy's snapshot, and at a pixel ratio of 1, four cells), and the meter reads 26 to 28. Chrome holds 30.
- **The noise field repeats exactly at its period:** drawn at a drift and at the drift plus 256 cells in both browsers, no pixel differs by more than 1 level, while a move of 3 cells changes it by up to 235.
- **Tests:** the suite has 122 tests, all passing. Mutations caught by the SYNTH tests: the GL state left unrestored, a cell placed at the wrong rows, frameInto blanking B, the source's FX skipped, SYNTH drawn after the upload, SIDES not rounded, B drawn on the clean picture, the motion not reset as SYNTH comes in, and levels taken with no time passing. The shader's period is checked in the browsers, as above, not by the node tests.
- **Stills** of each candidate patch, clean and through VHS, MONITOR and BENT TV, were taken with SAVE PNG at 432p while the 126 loop played. They went to the Director, and the menu is theirs to settle.

### Not tested

- An iPad's GPU, Safari's own video decoder against SYNTH, and a large iPad buffer at 720p (the snapshot grows with the buffer).
- A live input or the master bus driving it (the track was used); MIDI CC on SYNTH's knobs from a controller (the mapping is the same code as every other CC).
- A browser that cannot build the program: the fallback is tested in the mock only.
- An option, not built: at 720p in WebKit, the screen pass could read SYNTH from a texture, with the CPU's copies made only for the signal chain and the sampler. That would save the snapshot on the clean picture, but would make SYNTH take a different road from footage.

## Pass 33: hit strength, and the start from silence

The parent's check of eab1e3c found that the hits were held too low on real sets. Its earlier aims set a ceiling (pinned under 10%) but no floor. Three things followed from that. Full could not be reached: 1/1.2 and 1/1.12 through SHARP 1.75 topped out at 75. The median beat's peak was 40 to 55 on the six real clips. And the gate shut on music, on 23% of set2_2400 (a clear 12 dB swing in the low band each beat, at 128 BPM). The new aims: the median beat's peak at least 55 on every real clip and 70 on the loop; the kick at least twice the level between; pinned under 10%; the gate never shut on the real clips; and shut on steady noise.

### The constants

The parent proposed: a hit full at 0.7 of the onset's running peak, the level's /1.12 dropped, and the gate opening above 1.4 (was 1.6) and closing below 1.2 (was 1.35). Measured offline over the same clips (listen.js, 2048-point Blackman FFT at 60 a second, the first 3 s left out), and changed in two places:

- **The hit is full at 0.65 of the peak** (0.7 proposed). BASS on the loop reaches 76 rather than 71, so it clears the aim by more than one point, and HATS on set1_600 reaches 56 rather than 54. The kick stays at least 2.07 times the level between. Below 0.65 the real sets gain nothing, because set1_1500 is held at 56 by its LEVEL part, and the kick's lead over the level between falls to 2.0.
- **The gate still opens above 1.6** (1.4 proposed). On the six clips, opening at 1.4, 1.5 or 1.6 makes no difference: only the close does. Hum with hiss reaches a crest of 1.40, so an opening at 1.4 has no margin over it. At 1.6 the margin is 0.2.
- As proposed: the gate closes below 1.2 (at 1.25 it still shut on 14% of set2_2400), and the level is full at its running peak.

### The start from silence

In the browsers, the clips ran differently from offline. With the new constants, set2_2400's mean gate over 12 s was 0.29 in Chrome and 0.25 in WebKit, and steady noise opened the gate (hum with hiss 0.56 in WebKit, room noise 0.29 in Chrome). The cause is how a sound starts. The page resets the listener whenever no sound plays, and a track or a source starts from silence. Captured from Chrome and replayed through listen.js (the gate the same to the last digit, frame for frame), a start goes:
- one frame just above nothing: -109.9 dB over the whole band, still under the gate's -105 floor, its bins up by 0.1 dB;
- then the analyser's window filling with sound. It is 2048 samples, 46 ms at 44.1 kHz, so three or four frames rise from nothing: room noise came up 4.8 and 7.2 dB, against 2.7 once steady, and set2_2400 came up 31.6 dB in one frame.

Counted, the frame above nothing set the gate's averages near 0, and the window's rise then stood 20 to 45 times above them. The gate opened on room noise within 0.3 s and held for 6 s. Where the window's rise came first instead, it set both averages, and every band's reference, to one huge value. The crest then sat near 1.0 for 11 s, and the gate stayed shut on music. Offline the clips started on their first frame with a full window, so none of this showed.

The first frame after a reset already only set where the next rises from. Now no rise counts until the analyser's window is full of sound: from the first frame over -105 dB, for twice the bins over the sample rate (46 ms at 44.1 kHz, 43 ms at 48), which is three frames at 30 a second and four at 60. Frames under -105 count none either. This was measured offline with half a second of digital silence before each clip, so the window fills as in the browsers, at 44.1 kHz with the browsers' uneven steps (below) and their 12 s window. Under those conditions set2_600's mean gate goes from 0.79–0.88 to 0.99–1.00, room noise goes from 0.16 to 0, and every steady noise stays shut. Without a silence before, the numbers are as before, but for set2_600: 88 to 94 at the median beat, because its first frames carried a large rise too.

### Hearing at the draw's 30 a second

The page hears once a draw, and it draws at most 30 times a second (a draw is at least 31 ms after the last), so the bands and the gate step at 30 a second. The parent's script steps at 60. The browsers also step unevenly: the audio clock moves 512 or 768 samples between frames at 60 a second, 1280 or 1536 at 30.

Hearing at 60 a second (each animation frame, at most once in 14 ms) was tried and not kept: it does not hold the gate better. With a start from silence, over whole clips, set2_2400's mean gate is 0.77 to 0.87 at 60 a second and 0.89 to 0.96 at 30, at 44.1 and 48 kHz with even or uneven steps. Every other clip is 0.99 to 1.00 at both, and the noises are shut at both. Measured at 30 a second, the page's rate, from each clip's first frame at 48 kHz (median beat peak / kick / between, pinned):

| Clip | BASS | MIDS | HATS | pinned (B/M/H) | gate shut |
| --- | --- | --- | --- | --- | --- |
| loop_hot | 92/81/5 | 79/47/6 | 99/61/3 | 3/3/5% | 0% |
| set1_600 | 77/45/17 | 74/50/11 | 65/42/6 | 1/2/1% | 0% |
| set1_1500 | 60/51/1 | 94/56/7 | 98/55/4 | 1/3/5% | 0% |
| set1_2400 | 90/73/21 | 97/58/18 | 97/56/9 | 1/4/3% | 0% |
| set2_600 | 89/52/22 | 99/69/43 | 92/55/12 | 2/7/3% | 0% |
| set2_1500 | 95/65/18 | 99/73/25 | 99/71/13 | 3/7/5% | 0% |
| set2_2400 | 81/56/16 | 96/62/28 | 99/75/23 | 1/3/4% | 3% (17% before the start rule) |

At 30 a second every aim is met but one: the gate is shut on 3% of set2_2400. Its first 12 s are a busy passage whose crest is 1.1 to 1.5, under the 1.6 that opens the gate, and above 1.6 only now and then. A gate that shuts there stays shut until the first clear beat. A track started in that passage opens the gate only at that beat, about 12 s in, at either rate. The opening cannot come down to meet that passage: with the browsers' uneven steps, hum with hiss reaches a crest of 1.57 (1.42 with even steps), and an opening at 1.4 or 1.5 opened on it. Holding a busy passage open from the start needs a measure that tells it from hum with hiss; the whole-band crest does not.

### Measured offline at 60 a second (whole clips, the first 3 s left out)

As the parent's script measures. Median beat peak / mean at the kick / mean between, before (2434952) and after; pinned and gate shut after (the gate shut before in brackets):

| Clip | BASS | MIDS | HATS | pinned (B/M/H) | gate shut |
| --- | --- | --- | --- | --- | --- |
| loop_hot | 45/31/3 → 76/57/7 | 54/28/3 → 78/45/7 | 58/26/2 → 83/41/6 | 0/1/0% | 0% |
| set1_600 | 51/26/10 → 82/44/21 | 41/23/4 → 68/39/9 | 31/16/3 → 56/28/7 | 1/0/0% | 0% |
| set1_1500 | 40/22/1 → 56/40/2 | 53/29/3 → 84/46/7 | 63/24/3 → 93/38/5 | 0/1/1% | 0% |
| set1_2400 | 54/35/14 → 87/64/29 | 64/33/9 → 96/52/18 | 58/30/5 → 88/48/10 | 0/1/1% | 0% |
| set2_600 | 54/31/14 → 94/62/29 | 69/38/22 → 99/67/44 | 52/29/5 → 86/50/13 | 1/4/1% | 0% (3%) |
| set2_1500 | 55/34/10 → 88/59/20 | 69/36/14 → 99/66/22 | 71/38/4 → 97/56/10 | 1/2/2% | 0% |
| set2_2400 | 42/26/6 → 82/53/16 | 62/32/8 → 97/60/27 | 58/34/6 → 94/68/27 | 0/2/2% | 0% (23%) |
| room noise, white, pink, hum with hiss, crowd-like pink | 0 | 0 | 0 | 0 | 100% |

- **BASS meets every aim.** The lowest real clip is 56 (set1_1500), the loop 76, the kick at least 2.1 times the level between (set1_600 and set2_600), and pinned at most 1%.
- **HATS:** at least 56 on every clip, with the strongest twelfth of the beat at least 2.5 times the weakest.
- **MIDS:** 68 to 99 at the median beat, pinned at most 4%. The kick-to-between ratio is 1.5 on set2_600 (1.7 before), because MIDS is not a kick band and is busy between kicks too. The "twice between" aim is for the kick, so it is not applied to MIDS.
- **Music into noise:** after 12 s of a set, the gate shuts 0.3 to 1.7 s later than before once steady noise takes over: 5.0 to 8.3 s after the change, against 4.6 to 7.9. It never reopens.
- **Tests:** the listen tests now include:
  - the beat's floor (the groove's median beat at least 0.7, where 0.59 and 0.38 before);
  - LEVEL full at its peak;
  - a busy passage, made exactly: onsets 1.23 to 1.32 above their average hold the gate open (at a close of 1.35 it shut after 11 s), a steady onset shuts it within a second, and 1.45 to 1.55 does not open a shut gate;
  - a sound from silence, a bassline started between kicks: the gate opens within 2 s and the median beat is at least 0.5 once open (0.19 when the start set the references);
  - steady noise from silence never opens the gate;
  - a start as the browsers make it, one frame just above nothing and then the window filling over three frames: on steady noise the gate stays shut (with the frame above nothing counted, it opened fully), and on music it opens within 2 s.
  
  Each change fails a test when reverted: the start rule for the gate and for the bands, counting the frame above nothing, counting from the second frame of sound rather than a full window, the close, the opening, the hit's reference and the level.

### Measured in the browsers

Playwright on this Mac, Chrome and then headless WebKit (load average 1.8 to 2.9), VHS on, each clip loaded as a file from silence, at 44.1 kHz; 12 s measured after a 3 s wait, from the page's own BASS, MIDS and HATS each animation frame. HEAD (677a0fa) → now, Chrome then WebKit; the median beat's peak; pinned now in the worse engine (0% everywhere at HEAD):

| Clip | gate | BASS | MIDS | HATS | pinned now (B/M/H) |
| --- | --- | --- | --- | --- | --- |
| loop_hot | 1.00, 1.00 → 1.00, 1.00 | 59, 57 → 99, 96 | 58, 67 → 98, 85 | 75, 74 → 99, 99 | 4/3/5% |
| set1_600 | 1.00, 1.00 → 1.00, 1.00 | 23, 32 → 57, 65 | 47, 51 → 81, 82 | 18, 14 → 25, 47 | 1/1/1% |
| set1_1500 | 1.00, 1.00 → 1.00, 1.00 | 46, 41 → 65, 74 | 66, 69 → 86, 87 | 64, 69 → 96, 96 | 2/2/4% |
| set1_2400 | 0.98, 0.87 → 1.00, 1.00 | 44, 48 → 86, 86 | 65, 64 → 99, 99 | 58, 49 → 92, 97 | 1/5/3% |
| set2_600 | 0.73, 0.98 → 1.00, 1.00 | 34, 44 → 98, 84 | 42, 59 → 99, 99 | 41, 45 → 87, 83 | 5/11/3% |
| set2_1500 | 0.91, 1.00 → 1.00, 1.00 | 52, 52 → 96, 96 | 75, 75 → 99, 99 | 75, 74 → 99, 99 | 3/8/5% |
| set2_2400 | 0.29, 0.19 → 0.66, 0.44 | 0, 0 → 46, 0 | 0, 0 → 83, 0 | 0, 0 → 66, 0 | 0/2/5% |
| hum with hiss | 0.00, 0.35 → 0.00, 0.03 | 0 | 0 | 0 | 0 |
| crowd-like pink | 0.29, 0.63 → 0.00, 0.00 | 0, 16 → 0, 0 | 0, 18 → 0, 0 | 0, 18 → 0, 0 | 0 |
| room noise, loud pink (not run at HEAD) | → 0.00, 0.00 | 0 | 0 | 0 | 0 |

- **The gate** holds on every real clip but set2_2400, whose 12 s here fall in its busy opening passage (above), and stays shut on every noise but for 0.03 of hum with hiss in WebKit. Before, hum with hiss and the crowd-like noise opened it in WebKit (0.35, 0.63), and the crowd-like noise did in Chrome (0.29).
- **BASS** reaches 57 to 99 at the median beat where the gate is open, against 23 to 59 at HEAD.
- **MIDS:** 81 to 99. Pinned reaches 10% (Chrome) and 11% (WebKit) on set2_600 in this window, at the aim's limit. Over the whole clip offline it is 7% at 30 a second and 4% at 60.
- **HATS on set1_600** stays under 55 in this window: 25 and 47, against 18 and 14 at HEAD. Over the whole clip offline it is 65 at 30 a second and 56 at 60.
- **Tempo** is untouched: the follower reads the waveform, not these bands.

### Not tested

- A real iPad: its sample rate (likely 48 kHz, where the window fills over 43 ms) and its frame pacing, which set the steps the bands and the gate take.
- LIVE INPUT and MASTER BUS with these constants. Both start from silence as a track does, so the start rule applies to them in the same way.
- A real silent break inside a set: the start rule applies after it as after a track's start.

## Pass 34: the gate held by a steady beat

The crest gate cannot hold set2_2400's opening passage (pass 33): a track started there opened the gate only at its first clear beat, about 12 s in. The tempo reading already tells a beat from noise. The parent measured detectTempo's confidence at 52a2cd3: whole files of the real clips 7.9 to 11.8 (set2_2400 8.2); set2_2400's 8 s windows 5.9 to 12.4 (7.4 from its fourth); whole-file noises 2.1 to 3.4, the highest single noise window 4.3. So a reading of 7 or more holds the gate open, and then only silence shuts it:

- **TRACK:** once findTempo reads 7 or more for the file, for as long as it is the track. A new track, REMOVE, or another source lets go; going back to TRACK reloads the file, which reads it again. Under 7, or before the reading lands, the crest gate works alone, as before.
- **LIVE INPUT, MASTER BUS:** each reading the follower takes holds it for 20 s. A reading is taken when two of its windows (8 s, every 2 s) in a row read 7 or more and agree within 0.5% (three when far from the count). One window alone does not count, however high it reads (below). The hold lets go when the source changes, when the follower starts afresh (after a pause, or AUTO BPM pressed), or 20 s after the last reading taken. The crest gate still opens it before then, as now.
- **Silence:** a held gate shuts on a frame under -105 dB over the whole band, or the slow level under -110. A muted feed's slow level never quite reaches -110, so the frame rule is what shuts it: within 3 s, the bands falling as before, over the release.

### Measured

As a TRACK in the browsers (Playwright on this Mac, Chrome then headless WebKit, load average 2.5 to 4.6; VHS on; each file loaded from silence at 44.1 kHz). The reading lands when the gate is held; the gate and the median beat's peak are measured over the 14 s from then:

| Clip | held after the sound starts | gate (Chrome, WebKit) | BASS | MIDS | HATS | before the reading |
| --- | --- | --- | --- | --- | --- | --- |
| set2_2400 | 0.27 s | 0.99, 0.96 | 56, 55 | 94, 95 | 88, 87 | 0.02, 0.00 |
| set2_600 | 0.26 s | 0.99, 0.97 | 95, 94 | 99, 99 | 92, 97 | 0.00, 0.00 |
| set1_600 | 0.24–0.26 s | 1.00, 0.97 | 64, 58 | 89, 86 | 34, 30 | 0.14, 0.00 |
| loop_hot | 0.14–0.16 s | 0.99, 0.96 | 95, 95 | 85, 86 | 99, 99 | 0.00, 0.00 |
| hum with hiss, crowd-like, room noise, loud pink | never | 0.00, 0.00 | 0 | 0 | 0 | |

The gate is under 1.00 for its first frames, as it opens over 0.15 s. Pinned is at most 3% for BASS and 6% for HATS; for MIDS it reaches 11% on set2_600 in Chrome (9% in WebKit), as without the hold. HATS on set1_600 is unchanged by the hold: that clip's hats are quiet in these 14 s.

The live path offline (the page's follower, detectTempo and listener on clips joined end to end, 48 kHz, 30 frames a second). A release of 0 is the crest gate alone:

| Sequence | gap between readings of 7 or more | gate, release 0 → 10, 15, 20, 30 s |
| --- | --- | --- |
| set1_2400, then set2_2400 (its opening passage) | 10 s | 0.95 → 1.00 at each |
| set2_1500, then set2_600 (its opening passage) | 22 s | 1.00 at each (the crest gate holds it) |
| set2_1500, then crowd-like noise 20 s, then hum with hiss | | crowd-like shut 6.2 s after the music; 12.5 s at 10; 17.4 s at 15; held throughout its 20 s at 20 and 30 |
| set1_600, then room noise 20 s, then loud pink | | room noise shut 7.3 s after the music; 14.4 s at 10; 19.4 s at 15; held throughout its 20 s at 20 and 30 |

**A window spanning silence reads high.** The steady noises after 5 s of digital silence, as on a muted feed brought back, gave the windows that spanned the step these readings: 6.6 to 31.6, each at another tempo. Hum with hiss read 30.3 at 93 BPM, 31.6 at 71 and 15.1 at 112. set2_2400 after silence read 25.2 at 74 BPM. Windows with no silence in them read 4.4 at most on noise. Holding on any window of 7 or more held the gate open on every noise but room noise after silence, for 20 s (mean gate 0.84). The follower takes none of those readings, since no two agree, so the hold is on the readings it takes. Measured that way, every noise after silence is never held (gate 0.00), and set2_2400 and set2_600 after silence read their beat from 26 s and 28 s in. As a TRACK, a whole noise file with 1 to 5 s of silence before it reads at most 5.9; set2_2400 reads 7.5 to 8.0.

**The release.** 20 s is kept. It bridges set2_2400's passage (a 10 s gap between readings taken). set2_600's 22 s gap outlasts it by 2 s, but the crest gate holds that passage alone. Judged from the window, not measured: a breakdown up to about 25 s is bridged, since the 8 s window still reads 7 or more for a few seconds into one. The cost: steady noise straight after a live sound's music holds the gate open for about 22 s, against 6 to 7 s with the crest gate alone. The bands then move on the noise's own rises. Silence shuts the gate at once, but it does not end the hold. With 1 s of silence between the music and the noise, the gate shut on the silence, then opened again on the noise for 19.4 s (4.7 s with the crest gate alone). Letting a silent stretch end a live hold would be a one-line change. At 10 s the noise would be held about 12 s, and the breakdowns bridged would be up to about 15 s. A real set's breakdowns would decide between them: there are no full set recordings here, only 40 s clips.

### Tests

- listen.js: held, a busy passage the crest would never open (onsets 1.32 above their average) opens the gate within a second and holds it; silence shuts a held gate within 3 s; the sound back, it opens again.
- TRACK: not held before the reading, nor on noise's; held once the 126 LOOP reads; still held through TAP; a new track is not held until its own reading; REMOVE lets go.
- LIVE: not held under 7 (6.9), nor on one window of 7.4; held on two agreeing; kept through readings under 7 for 19.9 s, let go at 20.1 s; AUTO BPM, TRACK and a new LIVE INPUT start afresh; the readings measured across silence into noise hold nothing.

Each fails a test when reverted: the hold in listen.js; silence shutting a held gate; the track's reading taken; the live reading taken; holding on one window rather than a reading taken; the 20 s; AUTO BPM's reset; the resets with the source and with a restarted follower.

### Not tested

- LIVE INPUT and MASTER BUS in a browser with real readings: the live path is measured offline, with the page's own follower, detectTempo and listener, and in the app's tests.
- A real set's breakdowns, for the release.
- A long file, where findTempo reads up to 126 s of it, so the reading lands later than these 0.3 s.
- A real iPad.

## Pass 35: SIMPLE cut down

The Director approved cutting SIMPLE down to the looks, AUTO FX, the clips and SYNTH, the sampler and the sound, with RESET, BYPASS and the READY presets ("sure if that's what's on simple"). Their table for SIMPLE: live audio reactivity automatic; presets a curated CLUB66 selection; the analog effects one click; a footage-only mode (BYPASS); beat synchronisation automatic. README, "SIMPLE and PRO", has what each view shows and does.

### Measured in the browsers

Playwright on this Mac, Chrome and headless WebKit; the build as committed (three clips); load average 2.9 to 3.7. "13 clips" is the same build with eight more clip buttons, named as the iPad's bumpers, to give the rack the iPad's length (no clip data).

| Window | SIMPLE's page height | with 13 clips | PRO's (as at HEAD) |
| --- | --- | --- | --- |
| 1180x820 | 886 (884 WebKit): 66 px of scroll | 933: 113 px | 5743 (5730) |
| 820x1180 | fits | fits | 6704 (6689) |
| 1366x1024 | fits | fits | 5639 (5626) |
| 390x844 | 1387 | 1485 | 7683 (7658) |

At HEAD, SIMPLE at 1180x820 was PRO less the panels below the deck: 1125 px, the right column empty under BYPASS. Now, at 1180x820, the header and status bar (125 px) scroll away before the picture does, so the whole picture stays in view at the foot of the page, with 13 clips too.

Further checks, all at the four sizes in both engines:
- No control under 44 px either way, and no sideways scroll, in either view.
- PRO: every element is where it was at HEAD, apart from the four wrappers given ids to hide (ON THE BEAT's, DEPTH's, the XY row, the scenes row) and the footer's keys.
- SIMPLE's Tab order: 50 stops, in the order picture, sampler, sound, looks, AUTO FX, RESET, BYPASS, PRESETS, LOAD; none in PRO.
- With scripts off, no PRO control shows.

SIMPLE's own beat with the 126 LOOP at 1180x820:
- Before the track's tempo is found, a look lands at once.
- Once it is found, a press 0.3 to 0.6 into a beat is armed, and lands 0.02 to 0.09 beats after the next beat (draws at 30 a second). This was 8 presses of 8 in Chrome. In WebKit it was 7 of 8: the press at 2.30 landed at 4.05.
- That skip is not SIMPLE's. In headless WebKit the count jumps 0.46 beats in one frame early in the track. The guard for a count put forward past the line (On the beat) then takes the next line. ON THE BEAT at HEAD skips the same beat, 2.30 to 4.05. Chrome's count steps 0.06 at most.

### Tests

Six tests:
- the controls each view shows, as explicit lists, and as written in the page (hidden before any script runs);
- a switch of view leaving everything the same, and the note of what PRO left on;
- SIMPLE's own beat with a track;
- SIMPLE's own beat with a live sound;
- the keys for PRO's controls in SIMPLE, and MIDI in both views;
- the presets menu in each view.

Each fails a test when reverted:
- the hiding;
- one hidden attribute in the page;
- a switch of view that stops AUTO FX;
- the note;
- sliders cleared by a look;
- SIMPLE's own beat;
- PRO taking it too;
- a live tempo counting;
- an armed press landing at once when the sound goes;
- the keys;
- the READY-only menu;
- each view's own choice in the menu.

The mock behind the tests now opens each element as the page writes it (hidden where it is hidden, a button with its label), and appends several children at once, as the DOM does.

### Not tested

- A real iPad, and the iPad's own bumpers.
- Phone landscape (under 560 px high), where SIMPLE keeps the two columns of PRO.
- The beat in SIMPLE with a live input or MASTER BUS in a browser: offline and in the page's unit tests only.

## Pass 36: RESET in SIMPLE turns off what PRO left on

The parent's decision, within the Director's brief: in SIMPLE, RESET also turns PRO's controls off and keeps their settings for PRO; PRO's RESET stays as it was.

What it does:
- STROBE, PAINT, COLOUR, SLIT SCAN, SCAN, MOSH and BLOOM, CAMERA, INTERLACED and LFO A and B go off through their own buttons' code (not through ON THE BEAT, which would arm them), so each keeps its mode, rate, palette, target and depth.
- REC MOTION stops as its own button would and keeps its take, in a new state the recorder calls kept: nothing plays, the button reads PLAY MOTION, unpressed, and a press loops the take again. Before, stopping a take that played cleared it.
- BASS, MIDS and HATS go to OFF; their depth and response stay.
- MOD's target and DEPTH go back to AMOUNT and 36 when either differs, whatever MOD's mode, since SIMPLE's MOD would use them and cannot show them. MOD's mode, which SIMPLE shows, is left.
- Source B is taken off, with the fader at A. Left alone: ON THE BEAT, RENDER, FIELDS, MIDI, SOURCE, the track, BPM, the count, the face's sliders and the AUDIO panel's settings.
- The status line says what was turned off and that the settings are kept in PRO, then what was taken off or put back, then what is left on. With nothing of PRO's on, RESET in SIMPLE does and says what RESET in PRO does.
- The note on entering SIMPLE now ends with what RESET does about it: "RESET turns them off." or "RESET turns off all but ON THE BEAT."

### Source B at the fader's A (measured, Chrome and headless WebKit, 1180x820, PLAY, 4 s a reading, load average 2.4 to 3.3)

B as CLUB66, the fader at A, against no B. The picture was paused so frames could be compared, and the fields sent to the signal chain were counted.

| Look | Engine | Chain fields in 4 s, no B / B at A | Main thread a draw (mean, p95), no B / B at A | Paused picture, B at A against no B |
| --- | --- | --- | --- | --- |
| TUNNEL (no faults) | Chrome | 0 / 120 | 0.25, 0.70 ms / 3.21, 9.40 ms | identical |
| TUNNEL | WebKit | 0 / 118 | 3.99, 11.0 ms / 6.10, 15.0 ms | identical |
| CIRCUIT (faults on) | Chrome | 120 / 119 | 2.78, 8.3 ms / 3.05, 9.0 ms | — |
| CIRCUIT | WebKit | 121 / 117 | 5.24, 14.0 ms / 5.97, 15.0 ms | — |

A loaded B at A leaves the picture as it is (the mixer returns A at a fader of 0), but it keeps the chain running every field, and on a look that would not run the chain it costs about 3 ms of main thread a draw in Chrome and 2 ms in WebKit, as well as the worker's time. So RESET takes B off rather than leaving it loaded. (A PRO-side change, not made: leave the chain idle while B is at A and no TAKE runs.)

### Tests

Two new tests:
1. From PRO with every item on and each one's settings moved, RESET in SIMPLE leaves the picture as a fresh page's on that look: every knob but the settings of what is off, every switch, B, the motion, MOD and the bands, and the same passes a frame. Back in PRO every setting is kept, and each item comes back on as it was, the take too.
2. RESET in PRO leaves every switch, B, the motion, MOD and the bands as they were. With nothing of PRO's on, RESET in SIMPLE leaves the same state and says the same as RESET in PRO.

The view-switch test now checks the note's RESET sentence.

Each of these fails a test when reverted:
- RESET in SIMPLE doing no more than before;
- RESET in PRO turning things off too;
- B left loaded;
- the take cleared;
- the switches turned off through ON THE BEAT (armed, not off);
- the bands left on;
- MOD left as PRO set it;
- PLAY MOTION not playing the take;
- the entry note without its RESET sentence;
- the entry note naming what RESET leaves as cleared.

## Pass 37: a late clip's note gives way when it lands

What the parent saw: in WebKit, with the 126 LOOP playing in SIMPLE, a bumper that missed its beat landed on the next one, but the note still read "SKYLINE was not ready for the beat: it lands on the next." after it had landed. The cut stays quiet when any note has come since the clip began opening, so that a newer note is not covered. The "not ready" note counted as one of those.

The fix: the late note is marked as the clip's own (the entry keeps the note's count), and when the clip lands it gives way to "Loaded … Playing." A note that came after it, about anything else, is still left alone. PRO's ON THE BEAT goes through the same path, so the fix covers it too.

Measured with the built-in clips pressed at 0.91 of a beat, so that each missed its line:
- Chrome: the late note came 0.05 to 0.08 beats after the press, then "Loaded … Playing." 1.06 to 1.11 beats after it.
- WebKit: the late note came 0.10 to 0.17 beats after the press, then "Loaded … Playing." 1.13 to 2.18 beats after it (the 2.18 missed two lines).
- The bumpers themselves were not available here.

Test: in SIMPLE with the 126 LOOP, a clip that misses its beat ends on "Loaded … Playing."; with a newer note in between, that note stays; and the same under ON THE BEAT at BAR in PRO. Reverting the fix fails the test, and so does letting every late cut speak over a newer note.

## Pass 38: SIMPLE on one screen in landscape

The parent's aim, within the SIMPLE brief: one screen at 1180x820. With the iPad's bumpers, the page was 933 px tall there, and the LIVE row (FREEZE to SCRATCH, LIVE, SIGNAL LOSS, CH +) sat half off the bottom. Safari's own bars take more of the height on a real iPad.

In SIMPLE landscape only:
- The picture takes the height its column leaves, instead of a fixed share of the width (it was the full column, or (100svh − 340 px) × the aspect).
  - app.js, fitPicture, measures what is around the picture and sets --around: above it the header (or the PREVIEW line on its own row) and an 8 px gap; under it the sources, the clips, the note and the sampler; then the page's foot.
  - The note is counted at its two lines, so a longer note does not resize the picture. The longest note so far stays at two lines at 759 px.
  - None of what is measured depends on the picture's size, so it is sized once for each change: on a resize, a change of view, or when the header, the sources, the clips or the sampler change size.
  - The picture is never narrower than 560 px, or the column if that is narrower.
- From 1000 px wide, the PREVIEW / size line sits in the header's line, the header is 64 px tall rather than 80, and the page's foot is 12 px rather than 36.

### Measured (Chrome and headless WebKit; WebKit within 2 px)

| Window, clip buttons | Page height before → now | LIVE row's bottom | Picture width before → now |
| --- | --- | --- | --- |
| 1180x820, 3 (no bumpers) | 886 → 820: no scroll | 782 | 759 → 759 |
| 1180x820, 11 | 933 → 820: no scroll | 797 | 759 → 693 |
| 1180x820, 13 | 933 → 820: no scroll | 797 | 759 → 693 |
| 1180x750, 11 or 13 | 916 → 809 | 727: all on screen | 729 → 569 |
| 1180x750, 3 | 886 → 809 | 818 → 727 | 729 → 661 |
| 1366x1024, 3 or 13 | fits → fits, 61 px higher | 849 / 901 | 879 → 879 |
| 1194x834 (iPad Pro 11), 13 | — → 834: no scroll | 811 | — → 718 |
| 1133x744 (iPad mini), 13 | — → 860 | 722: all on screen | — → 560 |
| 1080x810 (iPad), 13 | — → 871 | 787: all on screen | — → 676 |

- At 1180x750 the page still scrolls by 57 to 59 px. That is the right column's foot: the footer's text and key list, under the presets. Every control, LIVE's included, is on screen.
- No control is under 44 px and nothing scrolls sideways, at either size with 11 or 13 clips.
- PRO's boxes are identical to the previous build at 1180x820, 1180x750, 820x1180, 1366x1024 and 390x844, in both engines.
- So are SIMPLE's upright (820x1180) and on the phone (390x844).
- The fit follows a resize (750 to 820 and back), a trip to PRO and back, and the longest note.
- Under 1000 px wide (960x600, 800x600) the PREVIEW line keeps its own row. There the picture is 560 px or the column, against 462 and 427 before, and the page scrolls as it did.

The 11- and 13-button runs used builds with dummy buttons named as bumpers. No clip is in them.

### Tests

The page's rules (SIMPLE only, landscape only, the 560 px floor, the fold from 1000 px) and fitPicture's arithmetic: the header or the PREVIEW line on its own row, the gap, what is under the picture, the note at two lines, the foot. Each fails a test when reverted:
- the note at its real height;
- the PREVIEW line not counted;
- the gap not counted;
- the old fixed share;
- no fold.

### Not tested

- A real iPad with Safari's bars, and the bumpers themselves.

## Pass 39: RESET in SIMPLE turns the face off (FACE); AUDIO is left; the notes name only what acts

The open question from pass 36: RESET in SIMPLE left the face's sliders and AUDIO's settings as they were, and named them as left on. A peer review, read-only, weighed the two against the brief ("one press in SIMPLE clears them") and the lead's rule ("turn things off, don't wipe them"); its findings were checked against the code before anything was built.

- The face is acting, and SIMPLE cannot reach it. Most of it is not calibration: MAGNET is a hand held at the glass, wandering; MASK on MONO turns every look green; past 70 every face slider is a failing set. RESET was the one SIMPLE press that could not give a clean look on the look, and pass 36's "a fresh page's picture" held only with the face at rest. Setting the sliders to 0 would wipe a setup built in PRO, so the face gets a switch.
  - FACE (PRO, beside MASK) is on while any face slider is moved or a motion lane plays one. Off, each frame draws the face at rest (faceRanges' defaults, one line where the frame's values are made, so the glass, the camera's mask, the halo and EHT all follow), with neither what the mask keeps of a magnet nor DEGAUSS's ripple (they are outside the frame's values, so they are left out where the face is made). The sliders keep their values and the mask its field, so FACE on brings back what was there. FACE again, or any face slider moved by hand or MIDI, turns it on as it was. It is the set's, like POWER, so looks, presets and RECALL leave it, and it is not stored: the bank is unchanged.
  - RESET in SIMPLE turns it off and says so: "Off from PRO: …, FACE (HALATION, MAGNET); their settings are kept in PRO." Going to SIMPLE names it among what RESET clears. PRO's RESET leaves it, as it leaves the sliders.
- AUDIO's settings (SENS, ATTACK, RELEASE, SHARP and the bands' RESPONSE) calibrate how a sound is heard; they have no off. Once RESET has taken the bands off they act through MOD on BASS, MIDS or HATS, whose menu SIMPLE has, and through SYNTH, a SIMPLE source, whose PUSH, BASS ZOOM, MIDS WARP and HATS NOISE hear the sound. They are left, and named only while one of those hears.
- The notes now name only what acts:
  - INTERLACED acts only while CAMERA films. It is named with CAMERA ("CAMERA, INTERLACED"), as BLOOM is with MOSH, and RESET keeps it on for CAMERA instead of turning it off. With CAMERA off it is not named or touched.
  - MOD's target and DEPTH still go back to how the page opens, but RESET says so only with MOD on, as going to SIMPLE does.
  - A SOURCE B still loading is named on the way to SIMPLE, as RESET takes it off.

### Measured

| Check | Chrome | WebKit |
| --- | --- | --- |
| FACE, 1180x820 | 61 × 44 px | 61 × 44 px |
| HALATION 70, MAGNET 60 on TUNNEL, then SIMPLE | "Still on from PRO: FACE (HALATION, MAGNET). RESET turns it off." | the same |
| RESET | "… Off from PRO: FACE (HALATION, MAGNET); their settings are kept in PRO."; the blotch and the glow gone | the same |
| Back in PRO | FACE unpressed, sliders 70 and 60; FACE: "FACE on: HALATION, MAGNET." | the same |
| FACE in SIMPLE | not focusable | not focusable |
| Page errors | none | none |

- SIMPLE's boxes are unchanged at 820x1180, 390x844 and 1366x1024, in both engines.
- PRO gains the FACE cell after MASK, so the expert grid's later cells (HUE onwards) move one place along. The page's height is unchanged at 1180x820, 1180x750, 820x1180 and 1366x1024. On the phone (390x844) the grid gains a row, so PRO is 71 px taller.
- In the unit tests, RESET in SIMPLE with every PRO-only control on, the face included, draws the face's uniforms as a fresh page does, with the same passes a frame (the halo's goes). PRO's RESET leaves FACE on.
- A second review, of the code, found that FACE off still drew what the mask kept of a magnet (RESET clears that field itself, so RESET was not affected) and that SYNTH hears through AUDIO too. Both are fixed, and a motion lane on a face slider now counts as the face moved.
- Each of these, reverted, fails a test: the face drawn at rest; the mask's kept field and DEGAUSS's ripple left out while FACE is off; a lane counting as moved; AUDIO named while SYNTH hears; RESET's FACE; the entry note's FACE; a slider turning FACE on; FACE's pressed state; FACE in MIDI's list; AUDIO named only with MOD on a band; a B still loading; MOD said only with MOD on; INTERLACED left for CAMERA.

### Left for the Director

- READY presets set the carried settings (the camera's, PAINT's, COLOUR's, SCAN's, the face's and SYNTH's knobs) to their defaults, in both views, as the README describes them ("over the look's own settings with the camera, PAINT, COLOUR, SCAN and face at their defaults"). In SIMPLE that wipes settings RESET's note has just said are kept in PRO. Changing it would change PRO's presets, so it is reported, not changed.

## Pass 40: OUTPUT, the picture in a window of its own

The Director's request, by way of the parent: one button, OUTPUT, in both views, that opens a second window holding the picture alone for a projector. It should be as sharp as the set can be drawn, keep up at 30 a second at 1920 × 1080 in Chrome, and change nothing while it is closed. The README's OUTPUT section says what it does; this pass records how it was chosen and what was measured.

### How the picture gets there

- The window is a same-origin pop-up (`window.open('', '_blank', 'popup,width=960,height=540')`) with one 2D canvas in it, so it needs no page, no file and no permission of its own. The console's code draws into it.
- Fidelity (approach X): while OUTPUT is open, the screen's WebGL buffer takes the output picture's size in that window's device pixels (fit), so the glass, MASK and LINES are drawn at the output's pixels, and the output shows the buffer one for one. The preview is the browser's scaled copy of the same buffer.
  - The alternative (Y) kept the preview exact and drew the output's picture separately, in cells, through the smaller buffer. That costs two or more extra GPU copies a frame (nine or more where the console is on a 1x screen), and in WebKit each copy reads a snapshot of the whole buffer. Y was set aside as a judgement, not measured.
- Three hand-overs from the screen's canvas to the window were measured (below): drawImage, an ImageBitmap, and captureStream into a video element. drawImage was chosen. It is synchronous, so the output shows the frame the preview shows, in the same frame. Its pixels are exact, it lost no frames, and it was the cheapest in WebKit. ImageBitmap was as good in Chrome but lost frames in WebKit. captureStream compresses the picture (4:2:0 colour) and, in WebKit, arrived up to two seconds late.
- Pacing: a hidden page gets no animation frames (measured in Chrome: 0 a second with the console hidden, 60 in the output), and its timers are held to about one a second. So while the output window is drawing, its own frames drive the set (step), with their times put on the console's clock. The console's frames stand in when the output's stop for 60 ms, and step's 31 ms gate stops a second draw in the same frame. The 60 ms keeps the gap within a frame store's reach (125 ms). On a 50 Hz output screen this gives 25 a second, by the same gate (judged from the code, not measured).
- The wake lock follows the window on screen. A browser lets go of a hidden page's lock; while OUTPUT is open it is asked for again from the output's window, and back from the console when the output closes.

### Measured

Under load: the Mac's load average was 4 to 8 throughout (other sessions), on an Intel Iris Plus 655 (ANGLE Metal in Chrome). Its screen was locked, so the browsers ran headless, or headed but with every window treated as hidden (see the trap, below). Playwright 1.51.1, Chrome stable and its WebKit.

The hand-overs, at 1920 × 1080 (a 960 × 540 window at 2x), on VHS with a 12 s 1080p test clip (ffmpeg testsrc2 and noise, 10 Mbit/s, no sound) and the 126 LOOP, over 6 s:

| Engine | Hand-over | Set's draws/s | Shown/s | Lost | Main thread a draw, median / p90 | Output against the buffer | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Chrome | closed | 30 | – | – | 5.3 / 9.8 ms | – | |
| Chrome | drawImage | 30 | 30 | 0 | 6.0 / 10.0 ms | exact (max 0) | chosen |
| Chrome | ImageBitmap | 30 | 30 | 0 | 5.7 ms | exact | resolves in 0.1 ms |
| Chrome | captureStream | 29 to 30 | 26.8 to 30 | – | – | max 71 to 73, mean 7.9, PSNR 26.9 dB | 4:2:0; its delay could not be measured reliably |
| WebKit | closed | 16.3 | – | – | 45 ms | – | headless WebKit is slow |
| WebKit | drawImage | 11.7 | 11.7 | 0 | 77 ms | exact | |
| WebKit | ImageBitmap | 12 | 5.9 | 36 | 78 ms | exact | 104 ms to show |
| WebKit | captureStream | 13.6 | 8.6 | – | 50 ms | exact | 0.9 to 1.9 s late |

WebKit's cost by output size (drawImage, the final build, same clip and look, two runs each):

| Output | WebKit draws/s | WebKit main thread median | Chrome draws/s | Chrome main thread median |
| --- | --- | --- | --- | --- |
| closed | 16.8 to 16.9 | 44 ms | 30.0 | 9.2 ms |
| 960 × 540 | 16.5 to 16.6 | 56 to 57 ms | – | – |
| 1280 × 720 | 15.4 to 15.6 | 60 ms | 30.0 | 6.4 ms |
| 1920 × 1080 | 12.6 to 12.7 | 75 ms | 30.0 | 5.9 ms |

Headless WebKit misses 30 here even with OUTPUT closed on this clip, so it cannot say at what size Safari holds 30. Real Safari with OUTPUT still needs a run on a Mac.

The 30-a-second target, Chrome, the test clip and the 126 LOOP, OUTPUT closed against open at 1920 × 1080, 6 s each:

| RENDER | Conditions | Closed, draws/s | Open, draws/s | Main thread p90, open |
| --- | --- | --- | --- | --- |
| 432p | all 13 looks; the face (MONITOR, HALATION, CONVERGE, PURITY, MAGNET and EHT at 100, MASK 1); the camera; the face and the camera | 30.0 to 30.1 | 29.9 to 30.0 | 0.8 to 13.6 ms |
| 1080p | CIRCUIT, LIQUID, FOLD, GLITCH, ACID, MONITOR, RECEIVER; the face; the camera; the face and the camera | 30.0 to 30.1 | 29.9 to 30.1 | 8.5 to 11.6 ms; the face and the camera 26.8 ms (load average 8.3) |

The preview with OUTPUT open (the 1920 × 1080 buffer scaled into its 1518 × 854 box by the browser) against the preview drawn at its own pixels, on MONITOR over the CLUB66 card: mean difference 1.64, max 27 of 255, PSNR 40.4 dB. Fine detail (the RMS of a high-pass) is 14.24 against 15.7, about 9% less. No moiré was seen in 4x crops.

OUTPUT closed against 9652290:
- In the unit tests' simulated GL, for all 13 looks, each plain, with the camera, with the face and while recording, 20 frames: the same passes in the same order, the same uniforms, allocations, sizes, clock and meter.
- In the browsers, a frame clock of exactly 30 a second and a seeded Math.random, 40 frames played: the same build differs from itself from run to run, because the signal thread runs apart from the frames. The new build falls inside that spread in every case. Mean difference per channel:

| Look | Same build, pairs of runs | 9652290 against the new build |
| --- | --- | --- |
| Chrome, MONITOR | 2.46, 3.34, 3.37, 3.36 | 3.34, 2.44, 3.37, 2.48, 0.03, 3.36 |
| Chrome, VHS | 15.3 to 16.7 | 15.0 to 16.3 |
| Chrome, GLITCH | 0.61, 34.2, 34.6, 4.82 | 4.78 to 4.87, 34.3 |
| Chrome, the face | 1.00 to 1.39 | 1.00 to 1.40 |
| Chrome, the camera | 1.80 to 2.18 | 1.71 to 2.34 |
| WebKit, MONITOR | 0.00 to 3.42 | 0.00 to 3.42 |
| WebKit, VHS | 0.00 to 16.9 | 15.5 to 17.7 |
| WebKit, GLITCH | 0.00 to 33.8 | 6.83 to 32.0 |
| WebKit, the face | 1.04 to 1.28 | 0.01 to 1.28 |
| WebKit, the camera | 0.00 to 2.27 | 1.72 to 2.42 |

- Speed, Chrome, 432p, CIRCUIT, VHS and the face with the camera, three runs each, alternating the builds: 30.0 a second in every run of both. The main thread's median a draw falls at about 6 or about 9 ms from run to run in both builds (9652290: 6.1 to 9.3 ms; the new build: 6.1 to 9.4 ms), and its p90 is 10.0 to 10.3 ms against 10.0 to 10.6 ms.
- SAVE PNG with OUTPUT open and closed, on MONITOR, VHS and the face: identical files, 768 × 432, in both engines. A take is drawn by the same take() and is 768 × 432 open or closed. Its frames were not compared.

The trap: a console hidden behind the output. The Mac's screen was locked, so every window of a real Chrome was hidden. Chrome was started with a temporary profile and no automation flags (it is driven over its DevTools port), and the output was kept visible with the DevTools focus emulation, with the console left hidden. That is how a minimised or covered console looks to the page. Playwright's own Chrome keeps every page visible, so it cannot show this.

| Step | Console | Output | Set's draws/s | To the output/s | Clip and sound | Wake lock |
| --- | --- | --- | --- | --- | --- | --- |
| Both on screen | visible | visible | 30.0 | 30.0 | moving | the console's |
| Console hidden | hidden | visible | 30.0 | 30.0 | moving (32 of 32 samples over 8 s) | the output's |
| B in the output | hidden | visible | 30.0 | 30.0 | moving | the output's; BYPASS on |
| Space in the output | hidden | visible | 0 | 0 | paused | none |
| Space again | hidden | visible | 30.0 | 30.0 | moving | the output's |
| CH +, as MIDI sends it (no gesture) | hidden | visible | 29.5 to 30.0 | the same | TWO YEARS, and a 1080p test bumper (a scratch build), landed and moving | the output's |
| Output closed | hidden | closed | 0 | 0 | paused | none |
| Console shown | visible | closed | 0 | 0 | paused, as left | none |

- Each of the first two pieces, reverted, freezes the trap in the same run: without the visibility change the set pauses when the console hides; without the output's frames the set's draws fall to 0.
- In a bare test page, a new video-only clip created and played at once in the hidden console was refused (AbortError) until the console was shown. The set's own clips, built in and bumper, landed by CH + with the console hidden (above).

Pop-ups in a Chrome of its own, with its default settings: OUTPUT pressed without a gesture was blocked, with the note and the button off; a click opened the window, titled CLUB66 OUTPUT.

Layout, Chrome and WebKit, against 9652290: SIMPLE at 1180 × 820 with 13 clips is 820 px tall (no scroll), and LIVE ends at 797. At 1180 × 750 LIVE ends at 727. OUTPUT is 78 × 44 (70 × 44 at 900 wide). The PREVIEW line grows by the button, and every other box is where it was at 1180 × 820, 1180 × 750, 1366 × 1024 and 900 × 700. PRO's page is the same height at 1180 × 820, 1180 × 750, 820 × 1180, 1366 × 1024, 1440 × 900 and 900 × 700.

Each of these, reverted, fails a unit test:
- shown on a Mac, hidden where windows cannot open or the device has a touch screen;
- the buffer at the output's size; the copy each frame; the 4K cap; centring, and the shape kept, in whole device pixels; a new FORMAT, window size or pixel ratio refitted;
- the console's frames standing down, standing in within 60 ms, one clock across the hand-over, a frame's time behind the last draw, and the output's frames waiting for the picture to start;
- the console hidden running on; both hidden, or the output closed while the console is hidden, pausing;
- keys forwarded (down and up); F and a double-click for full screen; the pointer hidden after 2 s;
- the window's own close, a closed window noticed, the console's close, and a closing window's last frames, close and keys touching nothing of a new one;
- the blocked note; the title; black and nothing else; the button lit;
- the preview's size back on close, and a paused picture kept on opening and closing;
- SAVE PNG's draw reaching the output; black when the graphics are lost; no OUTPUT where the preview cannot start;
- the wake lock: asked from the output, asked again when let go, asked from the console when it is shown, from the output when the console hides with none, and from the console when the output closes.

A read-only peer review found nothing serious and eight smaller points. Seven are fixed and tested above: the wake lock, the clocks between the windows, a full redraw on close, a closing window's late events, SAVE PNG, the stand-in's timing, and the dead ends at context loss and a failed start. The eighth, Safari's cost a frame, is measured above in headless WebKit and still needs real Safari.

### What a real Mac must still show

- Full screen on an actual projector, the pointer hiding there, and Esc.
- Actually covering the console with the output on one screen, and minimising it, in Chrome. The DevTools stand-in above reproduces how the page sees it, not the window manager.
- Safari: the cost a frame, and whether a hidden console's clips and timers keep up (WebKit's hidden-page behaviour could not be produced here).
- A 1x projector's sharpness, and the preview's look with a large output.

### iPadOS (not built)

A second window on iPadOS is only a tab, and a tab out of sight stops drawing, so OUTPUT is hidden there. Here is what iPadOS Safari would allow, judged from what Safari supports and not tried:
- Element full screen: Safari on iPadOS has the Fullscreen API on any element (prefixed from iPadOS 12, unprefixed from Safari 16.4). The picture's own element could go full screen with touch still reaching it, so the picture stays bendable by finger. With a TV mirrored over AirPlay or a USB-C to HDMI adapter, the TV shows it.
- What that costs:
  - The controls are out of sight while it is full screen, so the set is played by touch on the picture and by MIDI.
  - The buffer grows to the iPad's own pixels (2388 × 1668 on an 11-inch iPad Pro, about twice 1080p's), and the README already asks iPads to perform at 720p or below.
  - Mirroring scales the iPad's own screen, shaped about 1.43:1, to the TV, so a 16:9 picture is letterboxed twice and the TV does not get its own pixels. AirPlay adds its own delay and compression; a cable does not compress.
  - An extended display under Stage Manager (M1 iPads and later) could carry a Safari window of its own, but window.open there still opens a tab, so OUTPUT as built would not carry over.
- The code: a full-screen button for #screen, the buffer fitted to the screen, and an exit. A real iPad and a TV are needed to judge the picture and the speed.
