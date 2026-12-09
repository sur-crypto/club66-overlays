# CLUB66 Visual Synthesis — isolated Stage A/B lab

Reference: CLUB66-ADD-VISUAL-SYNTHESIS-2026-V1. Director requested development; independent review disposition REVISE BEFORE APPROVAL. This branch is independent of held Smart VJ PR #1 and has no playout imports or commands.

Enabled pilot families:
- SIGNAL: FIELD, OFFSET, ECHO — spatial displacement, scanlines, restrained channel shift, bounded feedback.
- GLYPH: GRID, VECTOR, FIELD TYPE — original character-density atlas, hysteresis, procedural or same-size RGB input.

TYPE, RASTER, MATTER and SYNTH prototype functions authored before review are retained but blocked by the renderer; no pilot use or additional development. SYNTH is a procedural proxy, not AI. No external assets/fonts/code/model weights imported. VRCH catalog is read-only reference. WebGL and AI future experiments off-host only.

Run: python -m pip install numpy==2.2.6; python test_renderer.py from this directory. Unit tests and CI CPU diagnostics do not establish live readiness. Full-resolution p95 target <=15 ms per scene; <0.1% dropped frames over one-hour concurrent stress; sustained CPU/GPU <=70%; queue <=2; mandatory temporal general/red flash analysis of final encoded output. A failed diagnostic is not hidden by passing unit tests. These gates are unverified. No queue or adapter implemented yet. Temporal slew, reset and luminance limits are not flash certification, especially across scene cuts. Do not use on air. Stage C blocked until PR #1 inconsistency and merge hold are resolved. Stable December 18 programme is independent of this lab. No production release or integration.
