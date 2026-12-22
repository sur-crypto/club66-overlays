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
