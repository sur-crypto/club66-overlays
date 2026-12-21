# CLUB66 · PERFORM / MASTER — Analog video effects

**C66-WO-ANALOG-2026-V1**  ·  21 December 2026  ·  Engineering draft, revision 1.0

## Analog video effects

Build an instrument a solo operator can play over CLUB66 footage. A gesture bends the picture, release restores the chosen look, and BYPASS returns the clean frame.

### 01   BRIEF · One console with two views

PERFORM gives the operator the picture, essential status and playable controls. MASTER retains the full console. Changing views must leave the programme, schedule, destinations, selected source, audio, delay and record state untouched. Preserve Auto and Manual as separate engine controls.

### 02   OWNERS · Implementation and review

Eron Surdam directs the look and decides on release. Marcus Adler coordinates the specification and evidence. Codex starts the isolated prototype. Adrian Laurent is the proposed integration lead. Request independent technical review from Sophia Weiss before any engine integration.

### 03   FIRST BUILD · Deliver a repeatable offline proof

Run a picture-only processor on original moving test material. Deliver MONITOR, TAPE and ACID, seven controls, a momentary XY gesture, clean bypass and reset. Supply a short rendered comparison, source, automated checks and measured frame times. Keep broadcast code and existing media untouched.

### 04   DIRECTION · Make the signal bend

Use the Glassface GLAZE CRT reference for its horizontal ripples, saturated lime and magenta, displaced color and recognizable underlying silhouette. Build original effects. Preserve black levels, motion and readable contours. A tinted scanline overlay alone fails the brief.

### 05   REVIEW · The operator demonstration

Start clean, apply MONITOR, move to TAPE, then push ACID across the image. Sweep the pad once, release it and bypass. Show one unbroken source clock, no residual trails after bypass and no abrupt flashing. Repeat on approved LA night footage before selecting a house preset.

### 06   LIMITS · Development branch only

Start from the CLUB66 broadcast development branch at 403a0f4. Keep Smart VJ PR #1 separate. No merge, public stream, production assets, new services, purchases or deployment are included. The first build is a creative and engineering proof.

## PERFORM / MASTER

Put the seven controls under the picture. Keep their order fixed in both views. Use the existing dark console, Helvetica labels, square controls and explicit active states.

### 01   MONITOR · A restrained display look

Add fine scanlines, a subtle RGB mask, mild highlight bloom and short phosphor persistence. Test fine lettering, blacks and headlight detail. Avoid obvious bars at the output resolution.

### 02   TAPE · A softer moving picture

Offset and soften color relative to brightness. Add low horizontal drift and fine noise. Keep the picture recognizable with a smooth roll-off in the highlights. Simulate analog behavior without claiming calibrated NTSC hardware emulation.

### 03   ACID · The signature performance preset

Use row-dependent displacement, nonlinear color phase and bounded persistence. At rest, keep the subject clear. At the far corner of the pad, pull the silhouette into waves of lime, electric blue and magenta. Keep the motion continuous and avoid full-frame reversals.

### 04   CONTROLS · Seven continuous values, each from 0 to 100

DRIVE shapes contrast. CHROMA controls color strength. BEND sets horizontal displacement. SYNC changes the timing distortion. DECAY controls the previous-frame contribution. NOISE adds texture. MIX blends original and processed pictures. Zero mix is a clean bypass.

### 05   GESTURE · Momentary XY and independent bypass

X adds bend and Y adds color. Release, pointer cancellation or loss of focus restores the saved controls. BYPASS clears the effect history. RESET recalls the current preset defaults. A preset change must never select a source, change automation or take preview to air.

### 06   CONSOLE · Keep the operator oriented

Show preview and actual programme separately, plus current and next artist, time remaining, audio meters, recording, delay and each destination. Keep emergency controls accessible. MASTER adds signal detail, source routing and preset editing. Disable hidden shortcuts in PERFORM.

### 07   LATER · Extend after the first review

Add saved scenes, tap or beat modulation, freeze, deliberate feedback and more looks after testing. Keep audio FX, show creation, new graphics layers, paid plugins and automatic visual selection outside this order.

## Acceptance and handoff

These are proposed acceptance tests. Record the result and commit for each. An offline pass permits review of the look. It grants no permission to send output to viewers.

### A   OFFLINE · Prove frame behavior

Use repeatable RGB fixtures. Verify output size and type, deterministic motion, distinct presets, all seven controls, bounded XY, clean zero mix and bypass. Test an invalid value, scene cut, source change, time discontinuity and reset. Fail closed on invalid input. Retain at most one prior frame.

### B   MEASURE · Report the actual processing cost

Record host, resolution, frame count, median and p95 render time for each preset. Separate rendering from encoding. A 30 fps output has 33.3 ms per complete frame. Identify the internal effect resolution whenever upscaling. Treat any missed budget as open work.

### C   NEXT BUILD · Private controls and integration rehearsal

Prototype the interface with a private recording first. Keep the audio route and station graphics outside the effect. Confirm that preview edits stay private until an explicit take. Test view changes, focus loss, disconnection and command refusal. Match the recorded audio against a bypass run.

### D   PROTECTION · Respect the existing safety controls

On source loss, rights expiry, Kill, Stop, Dump or emergency, discard retained frames and invalidate pending work. A renderer fault must leave the eligible clean source or protected slate intact. Never restore an interrupted effect automatically. Preserve the independent emergency route.

### E   RELEASE · Require separate live evidence

Before live use, test the composed output for flash and red-flash risk, including preset changes. Verify permissions, credits and delay purge. Rehearse 60 minutes at 1080p30 on the intended host. Report dropped frames, memory, sync and recovery. Resolve open Smart VJ review findings if reused.

### F   RETURN · Attach the evidence to the branch

Return the commit, test command and logs, comparison clip, limitations and next decision. Keep the feature disabled in production. Obtain independent review and an explicit Director decision before enabling live output.

## Basis

- [Broadcast platform](https://github.com/sur-crypto/club66-overlays/tree/403a0f4b11d2398fce84e7e1a694d3472345f169/platform)
- [Smart VJ #1](https://github.com/sur-crypto/club66-overlays/pull/1)
- [Visual addendum](https://docs.google.com/document/d/1XkbWSM70B-UE3yuP_Flw1FCdMKRJX2g4PSPt0b0caFo/edit)
- [Prior review](https://docs.google.com/document/d/1Iw9e-n3QRh_k5ANDchuxb8Gq944wURpRmuEWs_WS0Wo/edit)
