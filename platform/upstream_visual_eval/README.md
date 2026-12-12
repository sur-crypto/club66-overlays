# CLUB66 upstream visual integration evaluation

Director clarification: footage already in the CLUB66 visual library is the eventual input. Existing VJ engines/effects process the media. No replacement graphics engine, no native prototype revival.

## This increment
- Pin and inventory textmode.js 0.19.0 distribution with registry SHA512 verification and per-file SHA256, manifest, notices, and static indicators. Download only; no npm install, lifecycle scripts, imports or bundle execution in CI. Registry integrity is not independent trust or a completed SBOM audit.
- Isolated static preview uses the documented textmode.create / createTexture / image APIs directly. Raw footage and GPU textmode result share a muted browser video element. Existing converter handles all rendering. No custom shader, no new graphics primitives.
- No actual media or vendor bundle committed. Preview cannot function until the reviewed package is supplied locally. No server or engine integration in this PR.

## Required before preview execution
1. Sophia reviews the exact downloaded bundle, its notices, dependencies and flagged browser API calls. Record the independently accepted digest. Extract only the audited UMD file from that artifact into an isolated workstation directory at vendor/textmode.umd.js; do not execute package scripts.
2. Use a dedicated GPU workstation with known hardware and driver. Confirm actual GPU rendering, not software fallback. Establish network isolation outside the browser; CSP is defense in depth, not a substitute.
3. Supply a local synthetic video fixture named fixture.mp4, without audio, in a dedicated staging directory containing only the preview files, audited vendor bundle and fixture. Serve on loopback only. No production asset use under the current synthetic-only approval. Context loss requires reload and review.
4. Compare raw and treated picture. Measure actual GPU render + readback, queue, drops and resource use; run independent encoded flash analysis. The preview is not a broadcast source.

## Next approved architecture
- Keep platform/engine/club66_engine/visuals.py as the single manifest/eligibility authority. PR #1's strict local ClipBank and existing VJ booth are the candidate integration surface, not merged or release-approved. Do not replicate manifest selection or bypass modify/composite, expiry, destination, checksum and credit checks.
- After a specific media-use trial clearance, map an explicitly approved media ID to a local staged copy with its verified hash and rights record. A separate off-host processing source returns picture only to the existing VJ compositor after integration gates; no programme audio or transport authority. Raw clip bypass remains available in the authorized engine.
- Existing textmode.filters.js plugin (MIT) provides glitch, gridDistortion, chromaticAberration, CRT and other effects; separate exact version/peer-dependency/hash audit and approval needed. Filters are post-conversion, not a raw-video SIGNAL engine. For raw-video displacement/feedback, evaluate a separately approved mature ISF host and individually cleared ISF shaders, rather than write a new renderer.
- The eventual parameter mapping consumes existing beat/audio telemetry read-only. No separate musicality engine. 
- PR #1 merge hold, Stage C block and December 18 production firewall remain unchanged.

References: https://code.textmode.art/docs/media-sources ; https://code.textmode.art/docs/media-conversion ; https://code.textmode.art/docs/installation ; https://code.textmode.art/docs/filters ; https://github.com/Vidvox/ISF-Files .
