# Desktop review findings (26 Dec 2026)

A review from a session on Eron's Mac, as asked in `desktop-review-brief.md`. These are findings only. Nothing was
pushed to `claude/club66-broadcast-platform-npwhhj` or `rc/challenger-vj`, and nothing was merged, deployed or
published.

- **Reviewed:**
  - development branch at ca41c44 (1c3a521 plus the brief);
  - booth line `rc/challenger-vj` at 694468d.
- **How:** two private worktrees.
- **Who:** two parts were reviewed by independent reviewers inside this session: the portal, and the booth's MIDI
  and OSC controls together with the record. Their findings were checked against the cited lines before inclusion.

Severity: **important** means behaviour an operator, guest or viewer would meet; **minor** means cosmetic, unlikely,
or robustness. Each finding says whether it is confirmed and how.

## All findings, most severe first

| # | Severity | Where | In short |
| --- | --- | --- | --- |
| 1 | important | `engine/club66_engine/vj_live.py:57-78, 187-210` | Live frames read with the caps' layout, not the decoder's padded one: wrong colours or a sheared picture in the booth |
| P1 | important | `sync/club66_sync/live.py:90-128` | "Mix my picture during my set" is granted for soundchecks, tests and the gaps between sets |
| C1 | important | `engine/club66_engine/vj_engine.html:151, 329` | A MIDI Take or Cancel pad right after a knob move does nothing, though the status names it |
| C2 | important | `engine/club66_engine/vj_engine.html:315-317` | MIDI pickup jumps after a recall or an on-screen change |
| C3 | important | `engine/tools/vj_osc_bridge.py:127-128` | An OSC Take button sends two takes; the release becomes an instant cut |
| 2 | minor | `vj_live.py:149-150, 213-214` | One frame-copy error turns off every live layer until restart |
| 3 | minor | `vj_bridge.py:76-82, 168-172` | A queued take is not cancelled when its guest's permission lapses |
| 4 | minor | `vj_live.py:73-75` | BT.2020 and HDR guests are read as BT.709 |
| 5 | minor | `cards.py:86, 374, 451, 559`; `studio.html:178` | Upper-casing gives "SMPL." where the Director's caps form is "SMPL" |
| 6 | minor | `console.html:330` | Safari draws Master Control's dropdowns natively, and its slider tracks almost invisibly |
| 7 | minor | `console.html:459-460` | One-screen layout needs 720 px of height |
| P2 | minor | `db/031_picture_mix.sql:13` | Waitlist or release to review keeps the mix permission |
| P3 | minor | `programme.py:754-757` | After a portal restart a set gets an end it never had |
| P4 | minor | `programme.py:722-726` | One missed report ends a set that is still running over |
| P5 | minor | `programme.html:124, 165` | Timeline and slot list name the same state differently |
| P6 | minor | `lineup_poster.py:170-173` | A very long lineup overlaps the footer on Square and Story |
| P7 | minor | `live.html:182` | Headings inside `<summary>` may be missing from VoiceOver's rotor (suspected) |
| C4–C9 | minor | `vj_engine.html`, `vj_osc_bridge.py`, booth `README.md` | Reconnect state, a forbidden mapping listed, held speed values, OSC address rules, OSC errors and flooding, a README condition |

Details follow, grouped by area.

## Engine findings (booth line): live layers, cards and Master Control

### 1. Important (decoder behaviour confirmed from the GStreamer 1.24 source; the booth's result simulated, not run). The booth reads a guest's live frames with the wrong memory layout.

**Where:** `platform/engine/club66_engine/vj_live.py:57-78` (`sampler`) and `:187-210` (the probe's caps and copy), booth
line.

**What is wrong.**
- The probe sits on `vtap`, which is directly after `decodebin` (`playout.py:347-348`), so it sees the decoder's own
  buffers.
- On the server (Ubuntu 24.04, GStreamer 1.24, `gstreamer1.0-libav`), H.264 and HEVC are decoded by `avdec_h264` and
  `avdec_h265`.
- gst-libav 1.24 (`ext/libav/gstavviddec.c`, read on GStreamer's GitHub mirror) works like this:
  - direct rendering is on by default (`DEFAULT_DIRECT_RENDERING TRUE`), for codecs with `AV_CODEC_CAP_DR1`, which
    H.264 and HEVC have;
  - `gst_ffmpegvideodec_prepare_dr_pool` pads the picture to `avcodec_align_dimensions2`'s size, then adds one more
    row (`align.padding_bottom++`), and aligns every plane's stride to at least 32 bytes;
  - when downstream accepts `GstVideoMeta`, as `videoconvert` does, those padded buffers are pushed as they are ("If
    we have videometa, we never have to copy").
  The real plane offsets and strides are only in the buffer's `GstVideoMeta`.
- `sampler` builds its byte indices from `GstVideo.VideoInfo.new_from_caps(caps)` instead: the default, unpadded
  layout.

**Effect.**
- The chroma planes are read from the wrong place. Colours bleed or band across the top of the guest's picture.
- For widths that are not a multiple of the stride alignment, every row is offset and the picture shears into
  stripes. Examples: 1366 × 768, and a vertical 1080 × 1920.
- The programme itself is not affected: `videoconvert` honours the meta.

**Measured on this Mac.** This is a numeric simulation, not a GStreamer run. It uses `vj_live._plan` and
`vj_live.to_rgb` unchanged, fed a real VideoToolbox-encoded frame laid out as gst-libav pads it.
- 1920 × 1080 (1091 rows): mean error 9.3/255; 12 % of booth pixels off by more than 40.
- 1366 × 768 (strides 1376 and 704 against the caps' 1368 and 684): mean error 117/255; 96 % of pixels wrong.
- Solid magenta at 640 × 360 (the end-to-end check's own input): 68 of the 180 booth rows are wrong.

**Why the tests pass anyway.**
- `tests/test_vj_live.py:171-199` feeds buffers made by `videoconvert`, which are unpadded.
- `tools/vj_live_layer_check.py:130-163` sends solid magenta and judges the whole picture's average colour. That
  predicate still passes with the bug: about (226, 21, 178) instead of (255, 0, 255).

**Reproduce (needs a GStreamer machine):**
- Run `tools/vj_live_layer_check.py` and read the colour printed for "the guest's picture is in the booth's output".
  About (255, 0, 255) means no bug; about (226, 21, 178) confirms it.
- Or send `videotestsrc pattern=smpte` at 1366 × 768 through x264, and save the booth frame.

**Fix.**
- In the probe, take `GstVideo.buffer_get_video_meta(buf)`. When present, build the sampler from `meta.offset` and
  `meta.stride`, and cache it per (caps, offsets, strides). Or map with `GstVideo.VideoFrame`.
- Add a test that decodes x264 → `avdec_h264` at 1366 × 768 with a spatial pattern, and checks positions, not means.

### 2. Minor (confirmed by reading). One copy error turns off every guest's live layer until the engine restarts.

**Where:** `vj_live.py:213-214` and `:149-150`.

**What is wrong.**
- Any exception in any input's frame copy sets `LiveLayers.error`.
- `problem()` then refuses every live layer on every input ("live layers unavailable: …").
- Nothing ever clears it.

Failing closed is right. But it should be per input and should recover on the next good frame or caps change, and
Master Control should say so.

**Reproduce:** make `to_rgb` raise once for one input (for example, an index past the end of a short buffer). Every
other guest's layer stays refused afterwards.

### 3. Minor (confirmed by reading). A queued take is not cancelled when its guest's permission lapses before it lands.

**Where:** `vj_bridge.py:168-172` and `:76-82`.

**What is wrong.**
- The permission, connection, freshness and Kill checks run when the take is asked for.
- A quantized take can land up to 128 beats later. `tick()` cancels a queued take when the beat lock is lost or the
  set stops ("Queued take cancelled: …"), but not when a live layer in it has become unmixable.

**Effect:** the take lands with that layer black. This is safe, because the per-frame check holds, but the operator
gets no refusal. Use the same cancellation with the reason.

**Reproduce:** queue a take of a live layer at 32 beats, then withdraw permission on the Live page. The take still
lands, with that layer black and no message.

### 4. Minor (confirmed by reading and by the encoder test). Colour from HDR or wide-gamut guests is read as BT.709.

**Where:** `vj_live.py:73-75`.

**What is wrong.**
- Only the BT.601 and SMPTE 240M matrices are distinguished; BT.2020 is treated as BT.709. A PQ or HLG transfer is
  ignored.
- VideoToolbox HEVC Main 10 on this Mac (what OBS uses for HEVC 10-bit and HDR) tags `bt2020nc`. Its picture in the
  booth would be tinted and washed out.
- SMPTE 240M is approximated as BT.601. GRAY8 in limited range is read as full range.

**Effect:** booth layer only.

### 5. Minor (confirmed by render). On-air cards upper-case names mechanically, against the Director's spelling.

**Where:** `cards.py:86, 374, 451, 559` (`name.strip().upper()`) and `sync/club66_sync/templates/studio.html:178`
(`toUpperCase`).

**What is wrong:**
- The Director's all-caps form of the artist smpl. is "SMPL", without the full stop (confirmed 19 Dec).
- The cards render "ELMASAN + SMPL." and "SMPL.". Any act whose capitalised form is not a plain upper-casing has the
  same problem.

**Fix:** a caps form per artist in the running order, or a short exception list the Director owns.

### 6. Minor (seen in WebKit 18.4; real Safari not checked). Master Control's dropdowns and sliders look different in Safari.

**Where:** `console.html:330`.

**What is wrong:**
- `select.c66` has no `appearance: none`. WebKit on macOS draws its native glossy menulist (a grey gradient with
  arrows) in the flat dark console. Chromium draws it flat.
- The range inputs are unstyled. In WebKit their track is almost invisible on the dark panel; only the thumb shows.
  Chromium shows the track.

**Effect:** both stay legible and usable.

**Seen at:** Chromatic Signal colours, Collection, Music response, Movement.

### 7. Minor (measured). Master Control's one-screen layout needs a viewport at least 720 px high.

**Where:** `console.html:459-460` (`min-width: 1280px` and `min-height: 720px`).

**What is wrong:**
- At 1280 × 800, 1440 × 900 and 1920 × 1080 the page does not scroll in either engine, and no control sticks out of
  its column or has its text cut.
- At 1280 × 700 both engines fall back to the single column, which is 3,224 px long. Safari on a 1280 × 800 screen,
  with its toolbar and a tab bar, leaves about 690 to 720 px.

This Mac's default 1440 × 900 is fine. Check the actual show-night laptop, or lower the height limit.

## Portal findings (the same on both branches: nothing under `platform/sync` or `platform/db` differs)

### P1. Important (confirmed by reading). "May mix my picture during my set" is sent for every connection window, not the set.

**Where:**
- `sync/club66_sync/live.py:90-101` (`windows`), `:111-114` (`live_regs`) and `:116-128` (`grants`);
- the engine's `link.py:96, 106-116`;
- the wording at `templates/live.html:187`.

**What is wrong.** `grants()` puts `mix: true` on every window the guest has:
- each connection test (`test`, 2 h, which the guest or staff open);
- the `show` window. It runs from 2 h before the first planned slot (`BEFORE_SLOT`) to 30 min after the last
  (`AFTER_SLOT`), so a guest with two slots is covered for the whole gap between them.

The engine keys permission on (input, code) and checks only that some window is open. `live_regs` also includes
`registered` guests:
- staff "release to review" (`app.py:2089`) keeps their input;
- a test window can then be opened for them, so a guest who is no longer booked can be mixed.

The booth README (`docs/smart-vj/README.md:157`) says "sent to the engine on every grant window", so the code does
what the record says. What the guest is told does not match.

**Reproduce (code path).**
1. A live A/V guest is confirmed for 22:00 to 23:00 and allows mixing.
2. They connect at 20:15 for a soundcheck; the show window opened at 20:00.
3. The telemetry reply carries `mix: true`, so `live_problem_for` returns None.
4. A booth take of their input is accepted during another artist's set, and the on-air credit names them.

**Fix:** send `mix` only for the `show` window, clipped to `prog_start` to `prog_end` (or to each slot). Otherwise
change the wording, and the record, to say what is granted.

### P2. Minor (confirmed by reading). Waitlisting or releasing a booking keeps the yes.

**Where:** `db/031_picture_mix.sql:13` and `app.py:2087-2091`.

**What is wrong.**
- The trigger clears `picture_mix_ok_at` only on a format change or on `withdrawn` or `declined`.
- Staff "Waitlist" and "release to review" (`registered`) keep it. A guest confirmed again later, for another time,
  carries the old yes.
- This goes against db/031's own rule that "the permission belongs to the set it was given for".

The Live page does show "allowed", so the state is not hidden.

### P3. Minor (confirmed by reading). Programme gives a set an end it never saw.

**Where:** `sync/club66_sync/programme.py:754-757`, against its docstring at `:713-714`.

**What is wrong.**
- When the next slot of a lane starts, an earlier open slot with no sighting in `seen` (the portal restarted) gets
  `actual_end = now()`: the next set's start.
- The docstring says such a set "keeps no end".

**Effect:** after a restart, set A first reads "end not seen", then "ran 10 min over" once B starts at 21:10. If B
starts later, it reads "ran 25 min over", with a false running-over notice.

### P4. Minor (confirmed by reading). One missed report ends a set that is still running over.

**Where:** `programme.py:722-726`.

**What is wrong.** After the planned end, the first report in which the set is not carried writes `actual_end`. That
can be a 2-second Safe slate, a Kill and Allow, or a source cut. The row then leaves the open-slot query, so when the
set comes back it is never seen again.

**Effect:** the page says "ran N min over", in the past tense, while the set is still on air.

### P5. Minor (confirmed by reading). The timeline and the slot list name the same state differently.

**Where:** `templates/programme.html:165` against `:124`.

**What is wrong:**
- A set inside its time but not carried reads "not on air now" (or "engine not reporting") on the timeline, and
  "…–end not seen" in the list.
- With telemetry stale, `slot_states` still says "not on air yet", where the `unseen` mark already distinguishes
  "engine not reporting" (`programme.py:489-495`).

### P6. Minor, unlikely (confirmed by arithmetic, not rendered). A very long lineup runs into the footer.

**Where:** `sync/club66_sync/lineup_poster.py:170-173`.

**What is wrong.** The shrink loop stops at 24 px and draws anyway. On Square (610 px of room) about 26 or more
single-tier names overlap the footer, and Event Studio gives no warning.

### P7. Minor (suspected; needs VoiceOver). Headings inside `<summary>` may be missing from VoiceOver's rotor.

**Where:** `templates/live.html:182` ("Your picture in the mix") and the page's other `<details>` sections.

**What is wrong.** An `<h2>` inside `<summary>`: WebKit treats a summary's children as presentational, so the
headings rotor may not list them.

**Checked and found correct in the portal:**
- **Who can set the permission:** only the guest. It needs their artist session, and a CSRF double-submit token.
  Staff cannot set it.
- **When it is cleared:** on every format-change path (signup resubmission, `app.py:832`; staff edit, `:1769`), and
  on withdraw and decline.
- **No crossing between guests:** grants are keyed by each signup's own code hash. The engine rebuilds its mix set
  on every reply, and it lapses after 30 s.
- **Truthful display:** the Live page and the staff "Mixing" row reflect the stored state.
- **Programme times:** they use timezone-aware timestamps, so midnight and DST are fine.
- **Name wrapping:** Studio's preview gives the same lines as `cards.name_lines` on 17 edge cases (single word, only
  joiners, CJK, ß, NBSP).
- **Browser APIs:** no Safari- or Firefox-only gaps in the portal's templates or JS. Dates are parsed as ISO with a
  "T". Poster downloads are same-origin links with `download`, which work in both.

## Booth controls: MIDI and OSC (booth line)

The booth's MIDI code is in `engine/club66_engine/vj_engine.html`, the page served at /visual-booth
(`playout.py:3734`). `vj_booth.html` is the older lab page, with no MIDI.

**How these were run:**
- **MIDI:** the real page in Playwright, Chromium and WebKit. Every request was answered by a stand-in engine with
  40 ms latency, and the same stand-in Web MIDI controller that `vj_midi_check.cjs` uses.
- **OSC:** the bridge was imported with a stand-in `pythonosc` over the standard library's `socketserver`, which is
  what python-osc builds on. The real python-osc was not installed.

### C1. Important (confirmed by running and by reading). A MIDI Take or Cancel pad pressed just after a knob move does nothing.

**Where:** `vj_engine.html:151`, `:329` and `:333`.

**What is wrong.**
- `action()` returns at once while an edit is in flight (`busy||dirty`), and a knob's edit is sent after a 90 ms
  pause.
- The MIDI path still clicks the button and shows its name, as if it had acted.

**Measured with 40 ms engine latency:**
- **Take, 0 to 50 ms after a knob message:** not sent, while the status reads "Take scene".
- **Take, 80 to 120 ms:** "not available now".
- **Take, from about 200 ms:** works.
- **Cancel:** dropped at every delay up to 120 ms, with the status reading "Cancel".

**Effect:** with one hand on a fader, Cancel does not cancel. A queued take then lands, on air if the booth is on
programme.

**Reproduce:** learn CC 21 → Layer 1 opacity and Note 36 → Cancel. Queue a take at 4 beats, then send CC 21 and Note
36 within 50 ms. The take lands.

**Fix:** flush the pending knob edit before a button acts (the OSC bridge does), or queue the action behind the edit.

### C2. Important (confirmed by running and by reading). Pickup can jump after a recall or a change made on the screen.

**Where:** `vj_engine.html:315-317`.

**What is wrong.** The side of the value that a knob sits on is recorded on its first far-away message. It is
cleared only once the knob picks up. If the value changes in between (a recall, or the mouse), the next message
counts as a crossing and picks up at once.

**Reproduce:**
1. Opacity is 30 %. Send CC 64; the page says "move to 30 % to pick up".
2. Recall a scene with opacity 100 %.
3. Send CC 65. Opacity jumps from 100 % to 51 %, and the edit is sent.

**Record:** this contradicts `docs/smart-vj/README.md:109` ("nothing jumps … after a recall … pick the value up
again").

### C3. Important (confirmed by reading and by a stand-in run). An OSC Take button takes twice.

**Where:** `tools/vj_osc_bridge.py:127-128`. The release filter at `:133-135` covers the other buttons, not take.

**What is wrong.**
- TouchOSC and Open Stage Control buttons send 1 on press and 0 on release. The bridge sends `take beats=1`, then
  `take beats=0`.
- In the engine (`vj_bridge.py:159-190`) the second take replaces the queued one. A "next beat" take becomes an
  instant cut on release.
- A take without arguments is always an instant cut, whatever Launch on and Transition say on the page.
- `vj_osc_check.py` does not test take.

### C4. Minor (confirmed by running). Reconnecting a controller keeps old pickup and pad state.

**Where:** `vj_engine.html:348` (`wire()` keeps `pick`) and `:327`.

**What is wrong:**
- After an unplug and replug, a knob that had picked up at 31 % jumps straight to 100 % on CC 127.
- A pad held during the unplug loses its first press afterwards.

### C5. Minor (confirmed by running). A saved mapping that names a forbidden control is listed as mapped.

**Where:** `vj_engine.html:285-287`.

**What is wrong:**
- Hand-edited mappings to kill, route or black are listed ("Note 40 · ch 1 → kill") and counted.
- Pressing them sends nothing, so this is safe.
- But `README.md:107` says the booth refuses such a mapping, and it shows it instead.

### C6. Minor (confirmed by reading). A Speed value for a GL clip layer is held, then applied later.

**Where:** `vj_engine.html:319, 336`.

**What is wrong:**
- On MIDI, a knob value for a disabled Speed slider waits in `pending`. It is applied, without pickup, once the
  layer's source changes.
- On OSC, a speed for a GL clip layer gets the whole 50 ms batch refused (`vj_lab.py:40-41`). The other faders'
  values in that batch are lost with it.

### C7. Minor (confirmed by running). The OSC bridge's address rules.

**Where:** `vj_osc_bridge.py:151-168`.

**What is wrong:**
- **`--allow-from` is an exact string match.** A hostname or a range (192.168.1.0/24) is accepted, then never
  matches.
- **Refused senders are dropped with no log line,** so a tablet whose address changed just stops working.
- **No allow list:** `--allow-network` without `--allow-from` on a loopback `--listen` starts and ignores everyone.
- **IPv6:** `--listen ::1:9000` passes the loopback check, then fails to bind, because the server is IPv4.
- **No authentication:** UDP source addresses can be forged by any machine on the network.
- **Audit:** the engine records OSC commands as actor "console" (`playout.py:3850`), so an OSC take cannot be told
  from one made on the screen.

### C8. Minor (confirmed). OSC error handling and flooding.

**Where:** `vj_osc_bridge.py:63, 67-82, 108-110, 128, 139`.

**What is wrong:**
- **Exceptions escape the handler** and print a traceback, with no "refused" line in the bridge's log. This happens
  when the engine is down, on NaN or infinity on `/source`, on a word sent to `/booth/take`, and on a non-JSON error
  body.
- **Fader changes can be lost.** They are taken off the queue before the request, so they are lost if it fails or
  after two 409s. The pump and button threads also flush at the same time, which causes avoidable 409s.
- **No rate limit:** each button or choice message starts a thread with a GET (and a POST), so a fader mapped to
  `/source` floods the engine.

### C9. Minor. The README misses a condition for the OSC check.

**Where:** `README.md:128` against `tools/vj_live_check.py:357-362`.

**What is wrong:** the OSC check also needs `C66_VJ_BROWSER_TEST=1`; the README names only `C66_VJ_OSC_PYTHON`.

**Checked and found correct:**
- **Forbidden controls:** no MIDI or OSC path reaches Kill, Black, Send to programme, Cut to slate, Allow, Reset,
  Smart VJ, auto tempo, Set BPM, Save or Delete. This covers crafted stored mappings and 14 odd OSC addresses
  (`/booth/Kill`, `/booth//kill`, `/booth/layer/1/kill`, …). The safety rail works during Learn.
- **MIDI messages:**
  - note-off and velocity 0 release a pad; CC pads count as pressed from 64;
  - the channel is part of the mapping key;
  - lights are sent only on change, and re-sent after a reconnect;
  - a broken saved mapping loads as empty.
- **Safari (WebKit 18.4):** after Connect, the booth says "This browser has no MIDI. Use Chrome or Edge (Safari has
  none)." and Learn stays off. Before Connect it says only "Not connected.", which could be clearer.
- **Token:** the OSC token comes from the environment and is never printed or logged.
- **The record's numbers match the code:**
  - MIDI 14/14, OSC 9/9, booth unit tests 22, `test_vj_live` 34 (11 + 23 formats);
  - permission confirmed within 30 s, one guest per input for 5 s, 15 fps, 2 s freshness, 320 × 180;
  - 24 scenes at most;
  - the card canvas and joiners;
  - the poster sizes;
  - the portal's 179 tests.
  - Not settled: a static count of engine tests gives 297 (dev) and 333 (booth), against the 299 and 335 claimed;
    pytest could not run here.

## What was tested, and on what

- **Machine:**
  - MacBook Pro 13" 2019 (Intel Core i5-8279U), macOS 15.7.7 (24G720);
  - the screen was locked for the whole review, so no app could be driven on screen.
- **Browsers:**
  - Playwright WebKit 18.4 (build 2140; Safari's engine, headless);
  - Playwright Chromium 134.0.6998.35;
  - installed but not driven: Safari 18.6 and Google Chrome 159.0.8154.113.
- **Encoder formats.** FFmpeg 8.1 with Apple VideoToolbox, the hardware encoder OBS uses on a Mac (OBS 32.1.0 is
  installed but was not started):

  | Encoder setting | Stream | Decoded by `avdec` as | On the booth's list of 23 |
  | --- | --- | --- | --- |
  | H.264 NV12 or I420 | High, `yuv420p` | I420 | yes |
  | H.264, full range | High, `yuvj420p` | I420, range 0–255 | yes |
  | HEVC 8-bit | Main, `yuv420p` | I420 | yes |
  | HEVC 10-bit (P010) | Main 10, `yuv420p10le`, `bt2020nc` | I420_10LE | yes; colour, see 4 |
  | x264 I444 | High 4:4:4, `yuv444p` | Y444 | yes |
  | x264 4:2:2 10-bit | High 4:2:2, `yuv422p10le` | I422_10LE | yes |

  Vertical 1080 × 1920 and 1366 × 768 also encode; see 1. The booth refuses nothing a Mac encoder produces through
  avdec. A hardware decoder, which the server lacks, could give P010_10LE, which it would refuse by name.
- **Frame-copy cost.** `vj_live.to_rgb` takes 2.3 ms per copied frame at 1920 × 1080 → 320 × 180 here (Python 3.9,
  numpy 2.0). At 15 copies a second on the input's streaming thread, that is not a risk to the programme's live
  picture.
- **Tests that run without GStreamer or Python 3.10.** These ran under a small pytest stand-in (no install):
  - `tests/test_card_names.py`: 16 passed; 1 needs GStreamer.
  - `tests/test_cards.py`: 19 passed; 1 needs pytest's monkeypatch.
  - `tests/test_vj_live.py`: cannot load here, because `state.py` uses `match` (Python 3.10) and this Mac has 3.9.6.
- **Cards.** Rendered with Inter 4 (the variable font set to the static cuts the server uses), in red, white and
  Line: Hurricane Richard, Paradisexclub, If You Moustache, Elmasan + smpl., DJ Dan b2b Jackie C, Kerri Chandler b2b
  Aïsha Devi, and Ille vs Hurricane Richard.
  - Two-line breaks fall only before b2b or vs, and no line ends on a joiner.
  - "+" is not a joiner, by design.
  - "Ille vs Hurricane Richard" breaks "ILLE / VS HURRICANE RICHARD": correct by the rule, but the long second line
    shrinks the whole name.
  - The red and white looks put "HURRICANE / RICHARD" on two lines. This is the visible change left to the Director;
    the sheet was sent to the Director's phone.
- **Master Control (booth line).** The page ran in both engines with a stand-in engine state at 1280 × 800,
  1280 × 700, 1440 × 900, 1920 × 1080 and 390 × 844 (see 6 and 7).
  - No page errors from the console's own render.
  - No horizontal scroll, and no control outside its column at any size.
  - Every visible control has an accessible name in Chromium's accessibility tree.
  - WebKit's tree also showed one unnamed button in the status strip, which could not be pinned down. The hidden
    "more" button (`console.html:499`) has no text or label until conditions fill it; an `aria-label` would cover
    it.

## What could not be tested, and why

- **Engine runs, the end-to-end live-layer check, a real OBS SRT feed, withdraw, Kill, reconnect, a second guest, and
  the programme picture during a live layer.**
  - This Mac has no GStreamer or PyGObject, and its Python is 3.9 while the engine needs 3.10 or later.
  - Installing them was out of scope.
  - OBS was not started: the screen is locked, and its profile holds the stream settings.
  - These parts were reviewed by reading the code instead (findings 1 to 4).
- **Portal tests and pages.** No PostgreSQL, FastAPI or Jinja here, so the portal could not be served. The Live page,
  the staff Mixing row, Staff › Programme and Event Studio were reviewed in code only.
- **A physical MIDI controller.** None is connected (USB shows none). Learn, pickup and lights were run with a stand-in
  controller in Chromium and WebKit (C1 to C6).
- **The OSC bridge with TouchOSC or Open Stage Control.** python-osc is not installed, and there is no phone app here.
  The bridge was run with a stand-in python-osc on loopback (C3, C7, C8).
- **Firefox:** not installed. **VoiceOver:** needs the screen unlocked, and turning it on changes a system setting.
  Real Safari 18.6 could not be driven either, because remote automation is off and the screen is locked. WebKit
  18.4 stood in for it.
- **A real phone and screen for the cards:** the card sheet was sent to the Director's phone, to be
  judged there.
