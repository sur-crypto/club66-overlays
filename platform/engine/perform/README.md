# CLUB66 Analog 14

A local visual instrument for [the Analog work order](../../docs/work-orders/wo-analog.md). This prototype has no links to programme control, stream credentials, station audio, artist data, station schedules or broadcast destinations. SIMPLE and PRO are two views of a single private preview. PRO is a look editor in this build. Actual Master Control remains unchanged.

## Build and play

From platform/engine/perform use Python 3.12 with NumPy, Pillow and DejaVuSans-Bold.ttf to bundle the existing dusk generator, presets, GLSL and UI into one HTML file.

    python3 build.py /tmp/CLUB66_Analog_11.html
    node --test test.cjs

Open the resulting local file in a WebGL browser. It starts paused and clean on the CLUB66 type target; choose a look to bring effects in. The built-in scene, slider values and screen remain local. Use only footage you may process. The image may contain intense colors and moving high-contrast patterns.

- Play the Dusk loop or choose a local video or image. Video is muted and scaled to fit. Press Play after selecting a clip. Space toggles playback, except in a text field or on a button reached with the keyboard. The letter keys keep working after a menu or button has been used with the pointer; a menu reached with the keyboard keeps its letters for choosing an option.
- On a wide window the performance sliders (MIX, AMOUNT and the rest), the transport (126 LOOP, LOAD AUDIO, RECORD) and the tempo row (MOD, TAP, BPM, DEPTH) sit in the column beside the picture, under the looks and effects. If the window is tall enough too (an iPad either way round, a laptop) the picture, the status line under it and the sampler stay in view while that column scrolls, and the picture is sized so they fit; at the very top of the page in landscape the sampler can sit partly below the header's fold until the page scrolls a little. On a phone or a short window the status line shows over the controls for six seconds whenever it changes, the opening message too.
- Touch: a button acts when the finger that pressed it lifts over it, so a tap with a second finger works while another finger holds the pad, HOLD FX or a fault. Sliders are grabbed by a 44-pixel thumb drawn as a thin bar (Safari on iPad moves a slider only from its thumb). A long hold on the pad or the picture neither selects text nor opens a callout, and a double tap does not zoom. Every action says what it did on the status line; one refused on the clean picture says what to do, naming BYPASS when it is on.
- Keys 1 through 8 select SIGNAL, GREEN CRT, GLITCH, ACID, CRT, VHS, TAPE and KALEIDO. Drag anywhere on the image or grid to add bend horizontally and color vertically. Release to return. Focus the pad and use the arrow keys for momentary keyboard control.
- PRO adds reflection, kaleidoscope geometry, grading, curve, mask and resolution. Curve affects MONITOR. Sides affects KALEIDO. Press SIMPLE to return. View changes preserve settings.
- STORE A and B save base values including geometry and grade. RECALL restores those values but leaves bypass and media alone. RESET loads the current look's defaults; the camera, PAINT, COLOUR and SCAN settings, which stay across looks, are left as they are. B toggles clean bypass. SAVE PNG exports the processed canvas without UI.
- A/B settings persist if local storage works. Export the bank before closing on devices that restrict local file storage. Imported banks replace A/B after validation and confirmation. No account, remote services, third-party scripts or uploads. The local recording tool uses MediaRecorder when available. Motion proofs below use a separate local test.

## Signal

Faults act on a composite video signal, and a modeled television has to lock to it (signal.js). Each frame becomes one field: 262 lines of 910 samples at four times the colour subcarrier, with horizontal sync, colour burst, equalising and broad pulses in the vertical interval, and colour on a subcarrier that crawls from field to field. The television works from that signal alone. AGC sets its gain from the sync tip. A sync separator slices off sync. A flywheel (AFC) follows the horizontal pulses, and a vertical oscillator with a hold control catches the vertical pulse. A colour reference locks to the burst, with automatic colour control and a colour killer, and a notch filter and demodulator recover the picture. Rolls, tears, snow, ghosts, bounce and colour loss are the set's response to what arrives. Nothing is drawn over the picture. The timing is NTSC-like. This is a creative model, not a calibrated broadcast simulation.

- TIMEBASE, WOW and JITTER are the tape deck's timing error: drift and sway, slips of single lines and bands, and the head switch near the bottom. The flywheel follows slow drift, so less of it reaches the screen than is in the signal. A lower AFC lets more through.
- TRACKING is mistracking: a band of FM noise and white clicks where the head leaves the track, with the deck's dropout compensator repeating the line above. Noise that reaches the vertical integrator makes the picture bounce.
- SNOW is noise at the tuner, through a negative-modulation detector. With no carrier the screen fills with grey snow at full gain.
- WEAK SYNC crushes the sync pulses, as an overdriven amplifier does. The AGC raises the gain to find them, the picture blows out and the set loses hold.
- GHOST adds two reflections of the signal (multipath), the first positive and the second inverted.
- HUM puts a mains ripple on the signal, a slow bar drifting up the picture.
- SYNC (PRO) breaks the signal in the look's own way, and HOLD FX and the audio modulation push it like any knob. On VHS and TAPE the tape is creased: the crease lifts it off the heads as it passes, so the lines it crosses jump sideways and lose RF, and it runs down the picture field by field; the head switch also sits early, up in the picture, and steps harder, so the bottom lines skew and fill with noise while the flywheel catches up. On GLITCH a studio frame synchroniser fails: seven times a second some of its 23 bands of line memory are written at the wrong address (the band wraps sideways), with luminance and colour slipping by different amounts, or are not written at all and hold old picture. It regenerates sync, so the set stays locked through all of it. Every other look picks up impulse interference from an appliance: bursts drift up through the picture with strays between, negative modulation turns each impulse toward black, and impulses just ahead of a sync pulse pass for sync, so the flywheel pulls those lines early and the picture tears where the burst is. A faster AFC tears more.
- BEND (the pad's horizontal axis, and HOLD FX) couples a waveform into the set's horizontal oscillator, locked to its vertical scan and drifting slowly. The oscillator is pulled sideways line by line and the AFC pulls back, so slow bends are held down and fast ripples pass; a hard bend can pull the set out of lock. AFC 0 lets the whole bend through. GREEN CRT and SIGNAL add a fast swing to it.
- NOISE is snow at the tuner, added to SNOW (a third of NOISE).
- AFC, V HOLD and H HOLD are the set's own controls: how fast the flywheel follows, how fast the picture rolls without vertical sync, and how steep a tear is without horizontal sync.
- ROLL, TEAR and TRACK are momentary. Hold to strip vertical sync, strip horizontal sync or detune the tracking. On release the set finds the signal again. SIGNAL LOSS removes the carrier for 0.3 s, so the set runs at full gain on snow with colour killed, then relocks with colour returning a field or two after the picture. CH + tunes to a station at a different timing after a moment of dead air, so the set has to find it.

All signal faults are off by default. The SIMPLE looks bring starting values for review (looks.py): VHS TIMEBASE 45 (JITTER 65), TRACKING 12, SNOW 6; TAPE TIMEBASE 35 (WOW 65, JITTER 40), TRACKING 6; BENT TV TIMEBASE 30, GHOST 25, SNOW 10; SIGNAL TIMEBASE 25, HUM 25, SNOW 6, AFC 60; GREEN CRT TIMEBASE 20, SNOW 20, AFC 70; ACID 20; CIRCUIT 15; CRT 10 (JITTER 25). SYNC, BEND and NOISE come from the look presets (SYNC: GLITCH 75, GREEN CRT and SIGNAL 67, BENT TV 55, VHS 54, ACID 41, TAPE 22, KALEIDO and CIRCUIT 12, LIQUID 6, CRT 2). TUNNEL and SPIRAL stay steady until the pad bends them. RESET returns to the look's values. HOLD FX raises TIMEBASE to at least 70. TIMEBASE and the ROLL, TEAR and TRACK buttons sit in SIMPLE. The rest are in PRO under SIGNAL & TV.

The chain runs only while a fault is set or held, and for 1.5 s after a momentary one so the relock is seen. Otherwise the looks see the clean source, and BYPASS and zero MIX stay exact. The faults need a look: on the clean picture the buttons ask for one first. The chain runs on its own thread at 736 × 240 and is one frame behind the source. Where a worker cannot start it runs in line. Its effect time follows SPEED and stops while paused. BENT TV takes its input from the decoded picture when the chain is running. BENT TV's own circuit also runs on its own thread, a frame behind its input. The first frame of each run is made in line, so the look never opens on an empty or stale frame. Nothing in the shader or in BENT TV's circuit moves or speckles the picture any more: every tear, slip, bend, band and grain comes from the signal. BEND still sets the stripe density of ACID's colour pattern. Looks saved before bank version 5 load with the signal faults off.

The instrument opens on the clean picture: MIX, AMOUNT, DRIVE, FEEDBACK and TIMEBASE at 0, and no look lit. Choosing a look, a scene, AUTO FX or raising MIX brings effects in. RESET before that keeps it clean.

## Camera

CAMERA films the set with a modelled video camera (camera.frag, camera.js). The screen pass draws the set's picture into a texture. Every output pixel is one photosite of a Bayer sensor looking at it through a lens. Nothing is drawn on top.

- The bar comes from the rolling shutter. The set's beam lights each line once a field, 60.05 times a second (the signal chain's field rate). The phosphors decay in well under a millisecond, red slowest. Each sensor row is open for the exposure time, starting a little later than the row above, and collects only the beam passes inside its window. An exposure shorter than a field leaves the rows that missed the beam dark except for red afterglow, so a bar appears. At 30 fps against 60.05 Hz the bar crawls; at 25 fps it jumps. Auto exposure holds the average level, so a short shutter overexposes the band it catches.
- The moiré comes from the sensor sampling the tube. The tube has 420 aperture-grille triads across and 240 lines, at their own pitch on the screen. Each photosite averages its square aperture behind the lens blur and sees one colour through its filter, and the picture is demosaiced from neighbours. Where the triads or lines come close to the photosite pitch they alias into coloured beats that move when the camera moves. FOCUS blurs them away. FRAMING and RENDER change the pitch ratio.
- SHUTTER sets the exposure, 1/30 s to 1/2000 s, never longer than a frame. FPS sets the frame rate. READOUT is the time the sensor takes to read top to bottom, as a share of the frame period: 0 is a global shutter. At the default 95, a slow phone-style rolling shutter, one bar is always in frame. A readout close to the beam's own scan speed makes whole frames go dark and light. FRAMING is how much of the frame the screen fills, TILT rolls the camera, and HANDHELD moves it with slow drift and a little tremor, so the moiré swims. Shot noise rises with the gain a short exposure needs. The camera balances for daylight, so the 9300 K tube reads a little blue, and the lens darkens the corners.
- With the camera on, the looks stop drawing the mask and scanlines on the output pixels; the camera sees the tube's own. DENSITY sets how much of that structure there is. Feedback and trails use the set's picture from before the camera.
- CAMERA is in SIMPLE, the rest in PRO under CAMERA. The settings stay when the look changes and are stored with scenes. It needs a look; BYPASS and zero MIX skip it. Banks from before version 6 load with the camera off. Starting values for review: 1/69 s, 30 fps, READOUT 95, FRAMING 20, TILT 1.2°, FOCUS 85, HANDHELD 35.
- Checked 21 December 2026 in Chrome (ANGLE Metal): on a flat field the shader's bar matches a brute-force simulation of beam, phosphor decay and shutter (the same share of rows lit, row profile within 0.03 RMS), and sharp focus shows about four times the colour moiré of soft focus. Chrome holds 30 FPS with the camera on. Playwright WebKit drops from 21–22 to 18–19 FPS.
- Not modelled: the set's field rate does not follow V HOLD, so the bar keeps its speed while the picture rolls; the set itself runs 240 progressive lines (INTERLACED, below, is the camera's); no glass reflections, bezel, motion blur within an exposure, or the camera's sharpening and compression.

Camera timing. While the camera films, the set's last four pictures are kept (units 8 to 11), each with the field it went up in: a new picture goes up at the start of a field (vertical sync), as the set is fed whole fields. Each camera frame is filmed once, at the first render tick after the last of its rows has closed, from those pictures: every pass of the beam a row catches draws the picture the set showed in that field. The canvas holds the frame until the next one closes, so 24 and 25 FPS repeat frames at their own cadence, and the camera runs a frame or two behind the set, as a real camera's readout does. A long shutter and readout at 24 FPS can reach back further than four pictures; the top rows' earliest passes then see the oldest kept. Paused, just switched on, or after a FORMAT or RENDER change, every pass sees the picture as it is. A GPU with fewer than 12 texture units films the picture as it is every tick. The nine sites a pixel is demosaiced from share its exposure. Progressive, the rows above and below are read out a row's time earlier and later, which changes their exposure only where a pass of the beam falls at a window's edge; measured, one or two rows of a frame at 1/2000 s differ, by a colour fringe. Giving them their own exposure cost Playwright WebKit about a sixth of its frame rate at 720p (25.1 to 21.2 FPS), so it is left out.

INTERLACED makes the camera an interlaced one (60i at 30 FPS, 50i at 25): each frame is two fields exposed 1/(2 × FPS) s apart, even rows first. The odd rows' field opens one field later, so where the set's picture changed between them the even rows see the earlier picture and the odd rows the new one, and anything that moves combs at the field gap; the rolling bars and the strobe land differently on alternate rows too. Each field is open, and read out, within a field's time. A progressive camera with a long shutter catches both pictures the same way, blended. The camera makes its colour from each field on its own: every pixel is demosaiced from sites sharing its row's field and exposure. A still picture never combs. Stored with scenes (bank version 9; older banks load progressive).

## Formats

FORMAT, next to SAVE PNG, renders the whole set at 16:9, 9:16, 4:5 or 1:1, so takes and stills come out at the feed's own shape and size: at 1080p, 1080 × 1920, 1080 × 1350 and 1080 × 1080. RENDER sets the short side.

- The set's tube takes the format's shape. It keeps its 240 lines, and its triads keep their pitch, so the mask, lines and camera moiré look the same at every format. The signal still runs one picture width per line.
- 16:9 shows the whole clip, letterboxed where needed. The other formats fill the frame and crop the clip's sides, except the CLUB66 card, which stays whole.
- Takes and stills are named for their format, such as CLUB66-take-9x16.mp4. FORMAT is locked while recording.
- Takes are H.264 High with AAC where the browser offers it (Chrome and Safari do), as the social platforms want, at about 0.2 bits a pixel a frame: 5.5 Mbit/s at 720p, 12 at 1080p. Noise and strobes need the bits; the browsers' default is about 2.5.
- The set is fed a source picture of at most 720 lines; above that, RENDER sets the size the set draws at. The signal carries far less, and copying a larger picture to the GPU each frame took Safari most of a frame.
- Measured at 16:9 on the CLUB66 card with VHS, Playwright on this Mac: Chrome 30 FPS in every case up to 1080p with everything on. The Safari engine 30 FPS at 432p in every case; at 720p 30 with a look, SCAN, MOSH or STROBE, 26 with the camera (28 interlaced), 23 with the camera and SCAN, 18.5 with everything on; at 1080p 30 with a look, 29 STROBE, 27.5 SCAN, 26 MOSH, 19 with the camera, 15 with everything on (22 December 2026, after the camera began filming from the set's last four pictures). On iPad, perform and record at 720p or below.

## Modulation

Two LFOs and a motion recorder (mod.js) move the instrument's own knobs on the beat, from the track's grid, TAP, BPM or MIDI clock. They act when the picture is drawn: scenes and the sliders keep what the performer set. Neither is stored with scenes; both stay on across looks.

The beat count they follow runs on from the start of the set. A typed BPM, a clock beat, a track's grid, a clip change and a track's loop point carry it on rather than restart it, and never take it back, so the bar, the LFOs, TAKE and REC MOTION never jump back; TAP puts the beat where it is struck, on the nearest whole beat. A looping track's grid starts again with each pass, a whole number of beats on, so the count stays on the track's beat however long it loops; passes are also counted as the track seeks back to its start, so none is missed while the page is hidden. Under MIDI clock each clock beat counts one (more only if a new BPM has moved the count on), and between beats the count waits at the next beat rather than run ahead of a late clock. TAP is refused while the clock runs; releasing CLOCK lets the count run on at once.

- LFO A and LFO B: a target (BEND, CHROMA, DRIVE, AMOUNT, FREQ, FEEDBACK, TIMEBASE, MIX, HUE, SNOW, GHOST, ZOOM, ROTATION, HUE STEP, KEY CLIP, LOOP ZOOM, COLOUR, FRAMING, TILT, FOCUS, HEIGHT, PERSIST), a shape (SINE, TRI, RAMP ↑, RAMP ↓, SQUARE, RANDOM, which holds a new value each cycle) and a rate from 4 bars to 1/16. Each swings its knob either side of where it was left; DEPTH (PRO) 100 spans the knob's whole range. An LFO on a signal fault keeps the signal chain running through its zero crossings. LFOs are worked out once a frame, so the fastest rates step: 1/16 at 126 BPM is 8.4 cycles a second against 30 frames.
- REC MOTION (after PLAY) records every knob and the XY pad for 1, 2 or 4 bars from the beat it is pressed on, 24 steps a beat, then loops it on the beat. Press again while recording to stop early (the loop is rounded up to whole beats), or while it plays to clear it. If nothing moved, nothing is recorded, and the note says so. AUTO FX turning the look keeps the lanes. Any change to a recorded knob, by slider, button or menu, hands it back; holding the pad overrides its recorded BEND and CHROMA. Choosing another look ends a take. M toggles it; LFO A, LFO B and REC MOTION can be mapped to MIDI notes.

## Mosh

MOSH (mosh.js) decodes the source through a codec that loses its key frames, which is what datamoshing does to a file. The source is coded at about 480 × 270, as luma and quarter-size colour difference (4:2:0), in 16-pixel macroblocks, in a worker a frame behind the picture.

- Motion: each block gets a vector to a quarter pixel by block matching on luma: the neighbours' vectors and its own last one, a diamond around the best, a full ±16-pixel search when that match is poor, then whole-, half- and quarter-pixel refinement.
- Residual: what the prediction misses is coded with a 4 × 4 DCT, quantised with a dead zone; blocks with nothing left to code are skipped. The encoder predicts from its own decoded picture, as real encoders do, so quantisation error does not build up. Every reconstruction is clipped to 8 bits, as a decoder's is, so a picture BLOOM has driven to white still comes down when the source darkens.
- Intra: a block that costs less coded on its own than predicted is coded intra, through the same transform and quantiser.
- Key frames: when the whole frame would cost nearly as much predicted as coded on its own (a new clip, CH +, a cut inside a clip), the encoder sends a key frame. MOSH loses it, so the old picture holds and the new picture's motion and residual are applied to it, while intra blocks break through.
- A clip presents its own frames (24 or 25 a second, say) while the set ticks at up to 30, so the codec codes a frame only when the clip has shown a new one (requestVideoFrameCallback), as a player feeding an encoder would; a repeated frame would be a P frame with no motion. DUSK and stills are coded every tick.
- BLOOM repeats the last coded frame's motion and residual, so the picture flows on while the source stands still; that frame's intra blocks hold. BLOOM is dimmed while MOSH is off, and turning MOSH off turns it off.
- KEY sends a key frame on the beat (every beat, bar, 2 or 4 bars) that does arrive, under BLOOM too; turning MOSH off and on sends one too. Paused, the decoder holds its picture.

MOSH acts on the set's source, A, ahead of the sampler, SLIT SCAN and the signal. B joins later, in the signal's vision mixer, so TAKE to B mixes cleanly and is not moshed. On the page's own thread MOSH costs about 4 ms a frame in Chrome and Playwright WebKit with a still source, most of it reading the picture back; the codec runs in the worker. Playwright WebKit takes far longer with a video source, which its software video path may explain; a physical iPad check is pending. D toggles it; MOSH and BLOOM can be mapped to MIDI notes. Refused on the clean picture; kept across looks; not stored with scenes.

## Scan

SCAN (scan.js) is a scan processor in the manner of the Rutt/Etra: the set's picture drives a vector display instead of the raster tube.

- Sweeps: each of LINES horizontal sweeps (32 to 128) is deflected up the screen by the brightness under it, read in the vertex shader from the frame the screen pass just drew, without the tube's mask and lines. The deflection amplifier's bandwidth is limited, so the brightness is smoothed a little along the sweep. HEIGHT sets the deflection (LOW, MID, HIGH, or DOWN, which deflects the other way).
- Light: the deflection and the beam's drive follow the video voltage, the picture's display-encoded values. The light the beam makes goes as that drive to the power 2.2 (and never quite to black: 4% of full drive), as in any picture tube, and everything after acts on light: the beam's spread across its width, the slope dimming, sweeps that overlap, and the phosphor. Each frame's sweeps add up in a half-float target where the GPU can draw into one (every current iPad and Mac browser), otherwise in 8 bits rounded at random. Measured with PERSIST 50 and the picture gone black, the light falls by 0.847 a frame at 30 frames a second, the phosphor's own 0.2 s; the light per area of screen is the same at every RENDER within 9%.
- Beam: it is drawn square to its own path, and dimmer where the path is steep, since the beam crosses more screen there in the same time. Its current is fixed, so with fewer sweeps each is drawn for longer and is brighter. BEAM sets its brightness. The beam is never drawn narrower than about two pixels; at low RENDER it is dimmed to match, so the picture's brightness does not change with RENDER.
- Phosphor: RGB lights each sweep with the picture's own colour, so COLOUR and the looks carry onto the beam. P31 is green, P4 white, and P7 a blue flash over a long yellow-green afterglow (each colour of its light lasts its own time). PERSIST is the phosphor's time constant, 0.02 s to 2 s. The phosphor charges toward what the beam draws, so PERSIST sets how long light stays, not how bright it is; it is kept in 8 bits as (light / 4) to the power 1/2.2, so its faint glow keeps its precision, and rounded at random (at full precision where the GPU offers it, as tablets' 16-bit arithmetic would bias it), so faint light fades to black instead of sticking. It starts dark when SCAN comes on. Paused, the still picture is shown settled.
- STROBE acts on the display's beam: CUT blanks the sweeps and FLASH drives them to white, and the phosphor holds its light through a cut. With CAMERA on, the camera films the display with no mask or raster, and does not strobe it again. The phosphor's own decay, colour by colour, and the time in the field each sweep was drawn go to the camera: with a short PERSIST a fast shutter catches bands where the sweeps passed long before, and with a long one the light is steady.

The trails, feedback and PAINT keep reading the set's own picture. HEIGHT and PERSIST can be swung by an LFO. X toggles it; SCAN can be mapped to a MIDI note. It needs WebGL with vertex textures (every current iPad and Mac browser has them); without, SCAN says so and stays off. Refused on the clean picture; kept across looks; stored with scenes (bank version 8, PHOSPHOR version 10; older banks load with SCAN off and RGB).

## Slit scan

SLIT SCAN reads the sampler's frame store (48 frames, 1.6 s at 30 frames a second, each about 512 × 288) with its address offset band by band, so each band of the picture comes from its own moment. Every band, the newest too, comes from the store, so the picture has one resolution and no seam. It reads the store from where the sampler is playing, so REPEAT, REVERSE, SCRATCH, DELAY and FREEZE come through it; with ECHO both the live picture and the echo are slit. A clip that loops keeps the store. DOWN has the top of the picture now and the bottom DEPTH ago; UP the reverse; ACROSS runs left to right; WAVE rolls the delay down the picture once a bar. DEPTH is 1/4 beat to 3 beats, limited to what the store holds. The delay steps a stored frame at a time, as a frame buffer's would. It acts ahead of the signal, on the set's source, and needs no memory beyond the sampler's. T toggles it; SLIT SCAN can be mapped to a MIDI note. Refused on the clean picture; kept across looks; not stored with scenes.

## Source B

A second picture through a vision mixer at the start of the signal, ahead of the colorizer, the encoder and every fault, so B is taped, ghosted and rolled with A as one signal. B is the CLUB66 card, the DUSK scene, any of the clips, or a file opened with OPEN B (kept on this device). It is framed into the same raster as A, as a frame synchroniser would, so the two are locked. A choice made while B is still loading wins, and the menu shows what is on: a file or clip that cannot be opened leaves B and the menu as they were, and one that fails while showing takes B off.

- MIX dissolves. NAM, the non-additive mix, shows whichever of A and B is brighter, each at its gain from the fader: both are full at the middle, and each fades out over its far half.
- KEY keys B in by its own brightness, through the keyer's own bandwidth along the line: the fader lowers the clip from above white to below black, so B's bright parts come in first.
- WIPE and IRIS compare the fader with the wipe generator's ramp and circle, with a soft edge of a few percent. IRIS opens by area, so its radius goes with the square root of the fader.
- TAKE runs the fader to the other side over a bar, from the next beat. Paused, it waits for PLAY. TAKE can be mapped to a MIDI note.

B is refused on the clean picture, like COLOUR and PAINT. It is not stored with scenes and stays across looks.

## Paint

PAINT is a keyer and a feedback loop: a camera pointed at the monitor, fed back into the keyer. Where the key passes, the set's picture goes to the monitor; elsewhere the loop does, so what the key lets through is painted into the loop and stays.

- The keyer is the last stage before the monitor, after MIX, so the loop holds exactly what is on screen. Its comparator watches the input's luma along the line, through the line's bandwidth. BRIGHT keys the bright parts through, DARK the dark ones. In PRO, KEY CLIP sets the level and KEY GAIN how hard it switches.
- TRAIL is the loop's gain: SHORT fades in about 0.3 s, LONG in 1.6 s, HOLD keeps everything (PRO: from 0.1 to 10 s, and 100 holds). Each pass loses a little bandwidth along the line, as a camera and monitor do.
- The loop's camera moves on its own: STILL, ZOOM IN, ZOOM OUT, SPIN or DRIFT; in PRO, LOOP ZOOM, SPIN and DRIFT. PAINT takes the place of a look's own FEEDBACK while it is on.
- PAINT stays on across looks and is stored with scenes. It needs a look. P toggles it, and it can be mapped to a MIDI note.
- Checked in Chrome and Safari's engine: at HOLD a painted square stays at full level after its source is gone; at SHORT it fades within 4% of the 0.32 s time constant.

## Colour

COLOUR is a colorizer ahead of the encoder, as in an analog rig: a bank of comparators on the picture's luma at even steps, each adding its band's colour from the palette. The colours then go through the composite encoder and the set's decoder with everything else, so they smear along the line as colorized video does on a composite set, and every look and fault works on them.

- PALETTE: CLUB66 (the brief's violet, magenta and lime over black), HEAT, ICE or ACID. BANDS: 2 to 8 comparators; the palette repeats when there are more bands than colours. Banks from versions 7 to 9 kept COLOUR's BANDS under BENT TV's key; version 10 gives each its own, and those banks load with BENT TV's BANDS at its default.
- STEP turns the palette by one colour on the beat (once a bar to 1/16, from the track's grid, TAP, BPM or MIDI clock); HOLD keeps it still. The sequencer works line by line: a step that falls during a field changes the colours from that line down.
- In PRO, COLOUR MIX blends the colorizer with the picture, and COLOUR SOFT widens each comparator's edge.
- COLOUR runs the signal chain while it is on (about 3 ms a field more in the worker). It stays on across looks, is stored with scenes and needs a look. C toggles it, and it can be mapped to a MIDI note.

## Strobe

STROBE acts on the set's beam, locked to the beat: the track's beat grid, TAP, a typed BPM or MIDI clock.

- CUT blanks the beam for the first part of each hit. FLASH drives the tube to peak white. DOUBLE flashes twice with a dark gap between. HOLD is a frame store: it grabs the picture at the start of each hit and holds it, a stutter with no change of light.
- The rate runs from once a bar to 1/32 notes; the length from 25 to 100% of each hit.
- The beam draws the picture top to bottom once a field, 60.05 times a second, so a strobe change that falls mid-field cuts the picture at the beam: the rows above it are already drawn the new way. With CAMERA on, each sensor row integrates what the beam did on every pass inside its exposure, so the rolling shutter slices the strobe into bands, and a short shutter can catch or miss a flash.
- STROBE needs a look; BYPASS and zero MIX stop it. S toggles it, and it can be mapped to a MIDI note. It is not stored with scenes.
- Checked in Chrome: with the camera off, every row of a cut frame matches the beam model, mid-field cuts included; with the camera on, the flash bands match a brute-force simulation within 0.01 RMS.
- No flash limiter. The Director accepts flicker and strobe, with audience warnings.

## BENT TV in both views

Start with a moving subject. Select BENT TV, press PLAY and toggle BYPASS to compare with clean input. AMOUNT sets the proportion of the composite signal sent back from the resonant stage. FREQ and DRIVE tune that stage. FEEDBACK remains the frame return. SPEED changes effect time and MIX sets the final wet level.

PRO exposes BANDS, WAVES, REACT, LOOP GAIN, DELAY and GLASS on this look. Set WAVES to zero to audition the scanline circuit on its own. Set LOOP GAIN to zero to remove its delayed return. A lower REACT gives more regular bands. Dial up the delay or resonance on hard transitions to see ringing around edges. Settings travel with named looks and A/B.

### Research and implementation

- [RESEARCH.md](RESEARCH.md) compares this build with GLAZE CRT, STROBFY and comparable analog video instruments, ranks what could come next and sets out the flash-safety rules any strobe must meet. Directions for review only.

- [Glassface on his studio](https://faceworld.video/about) describes taking inspiration from processing shots through CRTs, tape and glitch gear. No attribution to any particular hardware model.
- [Glassface and the NaeNae Twins on Genius](https://www.youtube.com/watch?v=GTNnz00RVGw) describe using a VHS camera, mirrors and a rotating set in one production. This is context for his visual process, separate from the reel.
- [Faceworld control manual](https://docs.faceworld.video/glaze/controls.html) distinguishes circuit feedback from trails and brightness-reactive modulation from screen optics. The [comparison guide](https://faceworld.video/product/glaze) points to separate screen and signal controls. No vendor binaries, code or presets were used. No ntsc-rs integration.
- The original implementation in receiver.js modulates YIQ on a four-phase carrier, drives a two-pole resonator and nonlinear limiter with delayed sample feedback, and performs low-pass and quadrature decoding. A parallel brightness tap retains the subject. A separate color mapping responds to local brightness, band phase and sync error. The shader samples the result through a soft spot, misregistration, bloom and mask. Its drawn brightness band is gone; the CAMERA makes bars physically. This is a creative model at 512 × 288 with relative parameters. It has no calibrated timing, physical component model or claim to match the vendor's algorithm.
- The reference was a still with a hand over part of the screen. Motion was designed independently. Instrument preview uses CPU readback and an extra texture upload. Measure end-to-end performance on the target machine. Existing GL timings exclude that CPU work.

### Repeatable filmed test

Run bash proof07.sh /tmp/proof-07 /path/to/friday.mp4 /path/to/flower.mp4 on Linux with FFmpeg, Node and Mesa. Use a new folder and allow 1 GB. The proof runs the same scan function in Node, then the optics in GLES. It alternates short clean lead-ins and processed video. It does not exercise browser capture. The general GL benchmark alone omits the CPU stage.

Test material comes from [MDN's CC0 video folder](https://github.com/mdn/interactive-examples/tree/main/live-examples/media/cc0-videos) and the existing TWO YEARS title. The optional ANALOG_SAMPLES directory adds local friday.mp4 and flower.mp4 to the HTML build. The review bundle uses silent clips and center-crops the film to 16:9. These samples stay outside station assets and programming.

## Video sampler and channel changes

Select TWO YEARS, 126 LOOP and PLAY. Wait one beat, choose ½ BEAT and tap REPEAT. Use LIVE to return to current video. FREEZE holds one source frame while the shader continues. REVERSE plays the last selected interval backwards on a loop. SCRATCH pins the buffer and the horizontal slider scrubs through it. Release the slider to return. DELAY shows older frames and ECHO lightens the live image using those frames. BYPASS discards captured frames and returns clean video. Music runs independently. Timing is relative to the trigger and the BPM field. There is no automatic downbeat detection.

The sampler stores up to 48 source frames at 512 × 288 at up to 30 fps (about 27 MiB of RGBA pixels plus browser overhead). Sampler playback can look softer than the source. A long interruption discards stale rolling frames. LIVE and cuts reset the queue. SIGNAL LOSS drops the carrier (see Signal). CH + tunes to the next available bundled clip and keeps transport running if already playing. Ordinary source buttons still pause the transport.

The 06 offline proof uses the same JS sampler on frame indices. It scripts reverse, freeze, repeat, scratch and echo against the original 768 × 432 inputs. The proof uses beat-centered dropout envelopes and a maximum blend for the echo approximation. Browser cue timing, downsampling and canvas blending can differ.

## Presets and MIDI

SAVE stores up to 32 named looks alongside A/B, including the Pro parameters. EXPORT backs up all looks. IMPORT replaces the whole bank after validation and confirmation. Media, time buffers, bypass state, transient modulation and MIDI bindings stay outside the bank.

CONNECT MIDI requests input access only when pressed. Choose a target, press LEARN and move a standard absolute CC knob for a macro or tap a note for a button. The first message binds the control. The next matching message operates it. UNMAP clears that target. Mappings match channel and number across all connected inputs. Disconnect before other MIDI use. Storage is local when available.

Loading a track (or the 126 LOOP) finds its tempo and beat grid (tempo.js), off the main thread: onsets from spectral flux in eight bands, the tempo from their autocorrelation weighted towards 120 BPM, related tempos (half, double, 2/3, 3/2, 3/4, 4/3) scored on their metre, then a straight line through the beat onsets for the BPM to a hundredth and the first beat. PULSE, AUTO FX (on the track's own bars), the sampler's beat lengths and STROBE follow the grid. TAP, a typed BPM or MIDI clock replace it. On synthetic house, techno and hip-hop it finds the exact tempo with the beat within 2.5 ms, The 15-second 126 LOOP reads 125.98 with its first kick within 0.3 ms: tracks loop, and the grid restarts with each pass, so that is about 1 ms by the end of the loop. Syncopated drum and bass can read at 2/3 of its tempo (116 for 174); TAP or type to correct it. The analysis takes about a second for two minutes of audio.

CLOCK (after CONNECT MIDI, off by default) follows an external MIDI clock. The BPM is measured from the 24 pulses a beat (the mean interval over the last two beats). The pulse modulation is put back in phase on every beat, at the time the beat arrived rather than the next frame. AUTO FX turns the look on the first beat of each 4, 8, 16 or 32 bar group, counted from the clock's START or song position. The status line shows the clock's BPM, or NO CLOCK after two seconds without a beat, when the BPM stays where it was. No SysEx, output or relative encoder support. If the browser does not offer MIDI access, the on-screen controls still work.

## Circuit and feedback

Try TWO YEARS with CIRCUIT or SPIRAL, LATTICE with TUNNEL and SPIRAL footage with LIQUID. The lower CLIPS buttons change the source and pause playback. The upper bank changes effects. These three muted sources are included by build.py when available under ../assets. Private preview only. Nothing is added to the broadcast rotation.

- AMOUNT introduces a circuit stage after any look. FREQ sweeps its spatial frequency. DRIVE increases the input gain and contrast. The circuit uses a 12-tap damped quadrature filter on horizontal luminance differences and a clipped color carrier. Values are relative controls, not electrical measurements or a full composite encoder.
- FEEDBACK feeds transformed output back beneath bright input detail. SPEED scales the effect clock from stationary to double speed without changing media playback. Feedback transforms still advance by frame time. MIX blends the full chain with the original.
- PRO sets resonance and clipping, signed zoom, rotation, per-pass hue shift and liquid displacement. A/B banks now use version 3. Versions 1 and 2 receive defaults for BENT TV. Version 1 imports set the two new stages to zero. The modulator can also target amount, frequency or feedback.
- Feedback clears on cuts, discontinuities, bypass or zero mix. The paused image cannot generate a new trail until playback resumes. The software test renders the same shader with a scripted source sequence and knob changes. It tests pixel equality on clean frames before encoding. Allow 750 MB scratch for the full proof with Linux Mesa, Node and FFmpeg.

    bash proof.sh /tmp/club66-proof-06

## Simple FX
SIGNAL maps luminance to a moving color carrier with a stronger horizontal sync error near the bottom. GREEN CRT layers a delayed edge, rolling noise band and phosphor persistence. Both are original interpretations of a single still. Temporal behavior is approximate. The thirteen presets in looks.py are specific to the preview. The station preset list stays unchanged.

Mix blends with the clean input. HOLD FX temporarily increases distortion. Bypass overrides the gesture. AUTO FX advances after the selected number of four-beat bars at the displayed BPM, using elapsed playback time. This cycles looks on one source. It does not detect musical downbeats or change clips. Pause, bypass and pad gestures suspend the count. Choosing another look, editing a Pro parameter or recalling a scene ends rotation.

Use --signal instead of --groove for the 04 proof. It opens clean, cycles SIGNAL and GREEN CRT on an optical target, switches to Dusk in SIGNAL, then returns clean. The proof uses scripted pulse depths and cuts, independently of the browser recorder.

## Performing with audio

Choose 126 LOOP to load the original eight-bar test groove, then press PLAY. Loading or removing a track while the picture plays keeps it playing; a new track starts with it. Or use LOAD AUDIO with an authorized local music file. PULSE follows the BPM field. Tap a few beats to align it manually. BASS and HATS use spectral energy from the separate audio track. They do not estimate tempo. Choose the modulation destination and depth. The envelopes temporarily raise a knob without rewriting its saved base. Video source audio stays muted. The separate track is audible.

RECORD while playing captures the canvas with the selected audio, or silence if no music is loaded. Press STOP REC or pause, then use the save link before finishing the next take. Takes end at 60 seconds. Container and codec depend on the browser. No microphone, camera or external server is used.

Use --groove in place of --motion for a separate 126 BPM shader proof. This option runs a scripted replica of the pulse envelope and changes looks over 32 beats. Mux the WAV generated by groove.groove() with the RGB output at 24 fps. This proof is independent of MediaRecorder.

## Engineering and attribution

- MONITOR adapts Warp and aperture-grille Mask from the PUBLIC DOMAIN CRT STYLED SCAN-LINE SHADER by Timothy Lottes. [libretro source](https://github.com/libretro/glsl-shaders/blob/master/crt/shaders/crt-lottes.glsl), Git blob dc0647d62124721671df08d30300e9be34491982. The GPU port simplifies sampling and adds local highlight diffusion.
- Reused the CLUB66 [Smart VJ shader expressions](https://github.com/sur-crypto/club66-overlays/blob/847c73e38cf3d55400c78721df397a8693100a5a/platform/engine/club66_engine/vj_gl.py) for mirror, kaleidoscope and grade with a single-source texture and uniform parameters. No Smart VJ branch merge. A direct GStreamer integration requires engineering the history input and testing routing, resets and revocation.
- The original Python field displacement, TAPE and ACID palette inform the new shader. This is a creative simulation. No GLAZE files or third-party commercial plugin code. ntsc-rs remains a candidate for more accurate composite signal emulation. It was not integrated or benchmarked. No emulation parity claim.
- The shader retains one previous output texture for persistence. Bypass overwrites it. Discontinuities cancel its contribution. The CPU reference retains a pre-mix picture, so partial mixes differ. The browser source is drawn to a 2D canvas and uploaded each frame. There is no full-length clip buffer in the application. Actual media decoding depends on the browser.
- This iteration leaves station graphics, rights decisions, scheduler, audio FX and safety controls outside the lab. Never connect this file directly to an output. There is one output: the A/B mixer (Source B) feeds it directly, with no separate preview bus.

## Evidence and limitations

Sixty-nine Node tests (with all three bundled sources present) exercise bundled control logic and a simulated DOM/GL API. Eight previous Python tests pass. The isolated WebGL-compatible shader pair compiled, linked and rendered in a real Mesa EGL pbuffer. MIDI input, MediaRecorder and audio routing were exercised with test doubles only. First browser run, 21 December 2026: the built file opened from disk in Chrome on macOS (Intel Iris Plus 655, ANGLE Metal) ran at 768 × 432 and 30 FPS. All thirteen looks, BYPASS, the pad gesture, SIMPLE / PRO and SAVE PNG worked. The run found two faults, now fixed and tested. First, real WebGL refused to copy the alpha-less screen into the RGBA history texture, which left persistence, feedback and the TUNNEL, LIQUID and SPIRAL trails black (Mesa allowed the copy). Second, PLAY pressed while a clip was still opening was cancelled when it loaded. Safari engine run, same day: Playwright WebKit at desktop and iPad Pro 11 sizes passed the same checks, and RECORD produced H.264 with AAC (Chrome: H.264 with Opus). It found that Safari draws native menus at 18 px and ignores min-height, so menus are now drawn by the page at 40 px or more. WebKit frame rates in that harness are not representative. Real Safari needs Allow Remote Automation for scripted checks. A physical iPad check is pending. No Firefox, touchscreen hardware or MIDI hardware run yet. Do not infer flash safety or broadcast approval from these checks.

Run on Linux Mesa with EGL and GLESv2. Do not use python -O because assertions are part of the checks. The optional motion test needs an empty output folder and roughly 365 MiB of space.

    LIBGL_ALWAYS_SOFTWARE=1 python3 check_gl.py
    dest=$(mktemp -d)
    LIBGL_ALWAYS_SOFTWARE=1 python3 check_gl.py "$dest" --motion
    ffmpeg -f rawvideo -s 768x432 -pixel_format rgb24 -framerate 24 -i "$dest/motion.rgb" -c:v libx264 -pix_fmt yuv420p -crf 16 -movflags +faststart -an "$dest/analog.mp4"

Version 02 initial local measurement in milliseconds per shader draw, history copy and finish. Mesa 25.0.7 llvmpipe software rendering on a shared AMD EPYC 9V74 host. Static resident texture, 4 warmup frames then 20 timed frames per case. Browser decode, uploads, presentation, live engine and encoding excluded. The default preview resolution is 768 × 432.

| Picture | MONITOR median / p95 | TAPE median / p95 | ACID median / p95 |
| --- | --- | --- | --- |
| 768 × 432 | 14.55 / 26.72 | 5.82 / 7.86 | 5.38 / 15.00 |
| 1920 × 1080 | 33.46 / 44.43 | 49.84 / 96.56 | 29.08 / 62.33 |

Native 1080p30 still misses the 33.3 ms frame budget on this host. The separate CPU reference measurement used a different pipeline. Check GPU hardware, full processing latency, source authorization, flash safety, independent emergency controls and the work order's sustained rehearsal requirements before considering live use.

During the 03 motion run, software rendering under load reached 138.59 ms median for ACID even at 768 × 432. The host is variable and no sustained frame rate is guaranteed. Use 216p if needed.
