# Desktop review brief: recent CLUB66 development work (26 Dec 2026)

Written by the "Club66 broadcast platform" session (engineering: Adrian Laurent) at Eron's request: "have another chat
review everything with them, they have desktop access". Paste this into a Claude session on Eron's Mac, or point it at
this file. It asks for findings, not changes: report back; do not push to these branches, merge, deploy or publish.

## What to review (sur-crypto/club66-overlays)

- **Development branch** `claude/club66-broadcast-platform-npwhhj` at 1c3a521: portal, engine, docs.
- **Booth line** `rc/challenger-vj` at 694468d: the development branch merged in on 25 Dec, plus the Visual Booth work.
- **The record of what was built**, with evidence and open items: `platform/docs/release/dec20-development-batch.md`.
  For the latest work, read from "UX addendum, Programming (24 Dec)" to the end.
- **Other records:**
  - Booth: `platform/docs/smart-vj/README.md` on `rc/challenger-vj`, from "MIDI controller" on.
  - Cards: `platform/docs/design/onair-checklist.md`, the "Two-line names" section.
  - Cameras: `platform/docs/remote-visuals/cameras.md`.

## Priorities: what a cloud container could not test

1. **Visual Booth live layers** (Smart VJ review gate PB-3), on the booth line.
   - **How it should work:**
     - A guest's live picture can be mixed only with their own permission: the portal asks on the guest's Live page
       ("Your picture in the mix", db/031).
     - The guest must also be connected, fresh and not killed, checked on every frame.
     - A take that breaks this is refused with the reason.
     - One guest per input.
     - The on-air visuals credit names the guests in the mix.
   - **Code:** `engine/club66_engine/vj_live.py`, `link.py` (IngestGate), `vj_bridge.py`, `playout.py`;
     `tests/test_vj_live.py`.
   - **Existing end-to-end check:** `engine/tools/vj_live_layer_check.py`, on loopback, with a stand-in portal and a
     gst-launch SRT sender.
   - **On the Mac, if you can:**
     - run a real OBS SRT sender (Window or Display Capture of a VJ program) into a local engine started the way
       `vj_live_layer_check.py` does, on loopback;
     - check the picture formats a real encoder produces (the booth reads 23 formats and refuses others by name);
     - check withdraw, Kill, reconnect and second-guest behaviour;
     - check that the programme's own live picture is unaffected.
2. **Booth controls with real hardware:**
   - a physical MIDI controller: learn, pickup and lights. Kill, Black and Send to programme must never be
     mappable.
   - the OSC bridge (`engine/tools/vj_osc_bridge.py`), from TouchOSC or Open Stage Control on the local network, with
     `--allow-network --allow-from`.
3. **Browsers and assistive tech we could not run:** Safari (WebKit), Firefox and VoiceOver. The repo's design audit
   (`tools/design_audit.py`) is Chromium-only, so manual checks are what is missing. On:
   - Master Control: the merged one-screen three-column layout, at 1280, 1440 and 1920, and at a phone width;
   - the Visual Booth page: Safari has no Web MIDI, so check that it says so clearly;
   - Staff > Programme live states: seen late, running over, end not seen, not seen on air;
   - Event Studio > Graphics: the preview wraps long names;
   - Event Studio > Artwork: the Post, Square and Story downloads;
   - the guest Live page section "Your picture in the mix";
   - the staff signup detail "Mixing" row.
4. **On-air cards, on a real screen and a phone:**
   - multi-artist names on two lines, breaking before b2b or vs only;
   - the red and white looks now wrap names wider than 860 px. For example, "Hurricane Richard" goes on two lines.
     This visible change is left to the Director.
   - Code: `engine/club66_engine/cards.py`; tests: `tests/test_card_names.py`.
5. **Anything else in the record that looks wrong to you.**

## Running things locally

- **Portal tests:** `cd platform/sync && python3 -m pytest -q tests`. This needs a local PostgreSQL; the tests start a
  throwaway cluster.
- **Engine tests:** `cd platform && python3 -m pytest -q tests`. This needs GStreamer with Python bindings; on the
  server it is python3.12.
- **Booth:**
  - unit tests: `cd platform/engine && PYTHONPATH=. python3 tools/vj_live_check.py`;
  - end to end, loopback only: `tools/vj_live_layer_check.py`.

If the Mac lacks GStreamer's Python bindings, say so, and review what you can by reading the code and in browsers.

## Rules (standing, from Eron)

- **Development only.** No deployment, no merge, and no publication to club66.tv (Director, 20 Dec). Nothing on the
  live servers.
- **No secrets.** Never paste or print the Twitch stream key, API keys, SRT passphrases or stream codes. Keep any test
  on loopback or the local network, with made-up codes.
- **No outside media.** No real camera footage fetched, and no acquired creator clips (Envato, Pexels) uploaded
  anywhere.
- **Processes:** stop only the processes you start.
- **Branches:** do not push to either branch above. Show a fix by describing it with file:line.

## What to send back

The cloud session cannot receive messages from sessions on Eron's computer. So:

- Put your report in your own chat for Eron.
- Also commit it, alone, as `platform/docs/release/desktop-review-findings.md` on a new branch
  `claude/review-desktop-<yyyymmdd>`. The engineering session will fetch it, verify each finding in the code, fix it,
  and record it.

In the report:

- **Findings, most severe first:** file:line, what is wrong, how to reproduce (browser, device and version), severity
  (important or minor), and whether you confirmed it.
- **What you tested, and on what:** browser and version, macOS version, controller model, OBS version.
- **What you could not test,** and why.
