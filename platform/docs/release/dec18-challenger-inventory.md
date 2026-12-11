# Challenger build for Wed 16 December: what is specified, built and missing (11 December)

**Director, 11 Dec: KICK and venue mode are deferred past the 18th.** Wednesday's challenger covers Visuals (beat-synced renders), Operations (drag-and-drop schedule, staff format edit) and Audience (device QA).

Engineering: Adrian Laurent. This inventory was read from Drive specifications, the repository branches and CI, and
the deployed baseline 157fbc2. It works alongside `dec18-plan.md`. Size: S = hours, M = a day or two, L = more.

## Summary and recommendation per track

| Track | Specified | Built | In the baseline already | Recommendation for Wed 16 |
|---|---|---|---|---|
| Distribution (KICK) | **No specification in Drive.** The Venue addendum §08 says rights are per destination ("No permission transfers"); decision D-08 says added destinations start OFF | Nothing for KICK | Per-destination relays with on/off, reconnect, status and `multi_output_check` | **Build (S–M), off by default:** see Distribution below. Needs a **Director decision** on KICK's terms for prerecorded DJ mixes and on adding "kick" to every clip's rights |
| Visuals | Smart VJ addendum (composite rights = intersection; composite flash safety; phase error ≤ 50 ms median, ≤ 100 ms p95); Implementation Review: Sophia "REVISE BEFORE MERGE; production BLOCK" | `beatsync.py` (offline, committed); `smart-vj-booth` (production BLOCK); synthesis labs closed as superseded prototypes | Visual library with rights checks; 18-clip pool; Fosfora loops; guest-VJ inputs. With no overlapping visual slot, the scheduler shows a set's own picture, so a beat-synced recorded set plays as is | **Beat-synced renders for all 8 mixes (M)**, through admission. **Smart VJ is not for the 18th** |
| Venue mode | Local Global Party & Venue addendum: the room's PA must not depend on the cloud; a clean feed or mix-minus; the safety delay never bypassed; Phase 0: "Do not introduce a physical party or remote return solely to meet the anniversary date" | Nothing | Speaker feed (full programme, private, before the safety delay); `local_live` slot type | **Defer past the 18th.** No artist needs it (all eight are prerecorded), and the addendum itself says not to rush it |
| Audience | Website addendum: the player stays mounted; never infer LIVE from the schedule; keep the Twitch embed; device test matrix; never delay the broadcast for the website | club66tv `main` V0.66.083 (persistent player, Twitch embed, station API); club66tv PR #13 depends on overlays PR #3 (`feature/event-specific-audience`, migration 020, no CI, needs a rebase) | Public API; `/live/<slug>` share page | **Device QA of the existing player (S–M).** PR #3 and #13 only if the Director wants signups before the 18th |
| Operations | Staff Ops addendum (development direction only, "PRODUCTION RELEASE NOT AUTHORIZED"): manual take of standby mandatory; automatic standby take disabled; atomic running-order revisions | Continuity, preflight and intake branches merged or identical in the baseline (the PR #5 and #11 drafts are still open) | Running order with music and visual lanes; staff add/edit artist | **Drag-and-drop schedule (M)**, staff format edit (S), close stale draft PRs. Content needed now: TWO YEARS running order, event end time (says 23:00; the show runs about 8 h), graphics package |

## Distribution: KICK, in detail

1. **Rights label (S).** `destination_id()` (playout.py) labels any `*.live-video.net` host as Twitch. KICK ingests
   through Amazon IVS (`*.global-contribute.live-video.net`, to be confirmed on the KICK dashboard), so it would be
   rights-checked as Twitch. KICK needs its own label, without changing how Twitch is labelled.
2. **Clip rights (S + Director).** Clips are eligible only if cleared for every configured destination. Adding "kick"
   without adding it to each clip's rights empties the visual pool (fail-closed). Each licence needs reviewing for
   KICK.
3. **Setup (S).** `add-destination.sh` accepts only mixcloud or youtube; `start-engine.sh` wires one extra
   destination. A KICK option and a third output are needed, starting OFF (D-08).
4. **Tests (S–M).** A three-output `multi_output_check`, and sizing with every destination on.
5. **Risks:**
   - KICK's terms for prerecorded DJ mixes are unverified.
   - KICK may have no private test mode, so a real test could be public. Test against a local receiver; the first
     real KICK output only on the Director's word.
6. **Links (S).** The share page and club66.tv link only to Twitch and Mixcloud.

## Visuals: beat-synced renders, in detail

- **Tool:** `platform/visuals/beatsync/beatsync.py` (f5c0305 and later).
- **Demo on a synthetic 124 BPM track:**
  - Section changes found exactly.
  - Every cut within 31 ms of a kick (under one frame).
  - Flash check 0.75–0.9 per second.
- **Loudness:** two-pass normalisation to −14 LUFS, true peak under −1 dBTP, by gain alone where possible.
- **Admission must cover what the engine cannot re-check once a clip is baked into a set's picture:**
  - each clip's rights for every destination, **including permission to modify and composite it**;
  - **the artist's consent to a picture on their mix**;
  - a photosafe check of the final render;
  - Sophia's review.
- **Schedule:**
  - mixes are due at intake on Mon 14;
  - rendering takes about real time per mix on 4 cores;
  - renders must be admitted before the rehearsal on Wed 16.

## Must not go into the 18th, or must stay off

- **Smart VJ booth:** production BLOCK.
- **Visual synthesis and labs:** deferred. textmode.synth.js is AGPL and must not be embedded.
- **Automatic standby take:** disabled.
- **Venue return:** never into a room or the public player until a return-safety policy is approved.
- **§22 rulings:**
  - projectM: do not load.
  - ISF Bad TV and Broken LCD: held.
  - Fosfora HUD loops: held.
  - The raw promo master stays out of the library.
  - The offline tools are not run live on the engine server.
- **Added destinations:** start OFF.
- **Fault script:** never on show night.
- **Up next and card repeat:** off by default.
- **Sponsor campaign:** off by default.
- **Twitch replay:** never the default fallback.
- **Chromatic Signal:** needs an on-air load test first.

## To check

The `smart-vj-booth` PR run failed 2 of 3 repeats of "VJ green room shows their picture on air", with Smart VJ
switched off. Run `live_check` on the baseline to see whether guest-VJ preview has the same fault before relying
on VJ inputs.
