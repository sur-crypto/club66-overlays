# CLUB66 — TWO YEARS — Show-night record, 18 December 2026

| Field | Record |
|---|---|
| Document | CLUB66-REC-SHOW-20261218 |
| Show | CLUB66 — TWO YEARS, Friday 18 December 2026, public 18:30:03 to 02:21:05 PT |
| Engineering | Adrian Laurent |
| Director | Eron Surdam |
| Records | Marcus Adler |
| Independent review | Sophia Weiss — pending |
| Status | Record V1, 20 December 2026 |
| Sources | The engine's archive segment log (`programme-20261219-022935.segments.jsonl`, 512 events, in `gs://club66-broadcast-28540-archive/2026-12-18-two-years/`); the show-night engineering session log; the helper scripts on the Director's Mac (`~/c66-*.sh`); the engine code (`visuals.py`, `playout.py`, `infra/gcp/load-loops.sh`); audit §57 |
| Companion files | Visual airtime log, one row per clip turn (488 rows): Drive, MASTER ARCHIVE / CLUB66 / "CLUB66 — TWO YEARS — 18.12.2026 — visual airtime log.csv". Broadcast recording: same folder. Sets: "CLUB66 — TWO YEARS — Sets" |

This record covers the visual loop programme and every live change made on show night. It meets the record
requirements of the Development Specification V2 §09, the Visual Programming, Guest VJs & Archive addendum §08 and the
Transmission Runbook §06–07, except where section 9 says otherwise. Where it corrects audit §57, it says so.

## 1. Summary

- Seven sets ran on time and each file played in full: 19:00, 19:59:30, 21:02, 22:03, 23:01:30, 00:02 and 01:07:30.
  "Thank you" aired at 02:10:38. Recording stopped at 02:20:39, Mixcloud at 02:20:40, and Twitch went private at
  02:21:05.
- Visuals were on screen for **7.13 hours**. The picture was the visual library throughout every set, because the
  Visual Booth was off by the Director's decision. Each set had 14 to 32 different clips; section 5 gives the
  breakdown.
- The visual programme was **changed live 17 times without a restart**, each change made on the Director's word. The
  changes covered dwell (30, 60, 90, then 120 s), the band twice, new loops loaded, the Fosfora loops and the moon
  loop taken out, and new loops weighted double. Section 3 lists every change.
- No safety limit was relaxed. The Director asked to switch flash safety off (21:38); this was declined, because
  under 3 flashes/s is the photosensitive-epilepsy limit. The two LA traffic clips that failed were slowed to 0.4x
  until they passed.
- **Correction to audit §57:**
  - The slowed traffic clips loaded only at 02:19:20, after "Thank you". They were on screen for **0 seconds**.
  - Engineering ran no checks between 00:34 and 02:19, covering the whole Paradisexclub set, because the session
    dropped. The server's own timers and automation ran the show.

## 2. How the loop programme works

**The library.** One file on the show server, `/var/lib/club66/visuals/library.json`, holds every clip and the
rotation rules. Clips are stored as `clips/show-<name>.mp4`. Each clip entry records:
- its file and sha256 checksum;
- title, creator and credit;
- length, tags ("descriptors") and motion;
- its flash-check result;
- approval;
- rights: uses, destinations and expiry;
- provenance.

Two settings and one collection drive the programme:
- `programme.dwell_s`: how long each clip stays on screen.
- `programme.exclude`: on show night this was `["abstract"]`, so any clip tagged "abstract" is out of rotation.
- The collection `show-loops`: lists the show's clips.

**How the next clip is chosen (Auto).**
1. The pool is every clip that passes all of these at that moment:
   - approved;
   - file present with a matching checksum;
   - flash-safe;
   - cleared for live use on Twitch, Mixcloud and the recording;
   - not expired.
2. Clips with an excluded tag drop out, and so do the current clip and the last 6 played.
3. The rest are scored:
   - novelty: +1.0 if not yet shown since the engine started, +0.5 if shown but not recently;
   - continuity: +0.5 if the clip shares a tag with the clip on screen.
4. The highest score wins, with random tie-breaks.

Consequences of this rule:
- A newly loaded clip outranks everything until it has been shown.
- "Prefer" was deliberately left empty. With prefer set, a low-confidence score makes the engine fall back to the
  default collection, which holds the built-in test patterns.

**Live reload.** The engine re-reads the library whenever the file changes, with no restart, and logs "visual library
reloaded". It moves to the next clip once the dwell time has passed. A clip shorter than the dwell loops within its
turn.

**Weighting and taking out.**
- **Double:** a second entry `<clip>-2` points at the same file. It gets its own rotation chances, so the clip comes up
  about twice as often. The two entries carry different tags, so continuity never plays them back to back.
- **Out:** add the tag "abstract". **Back in:** remove it. Nothing is ever deleted.

**The tools used on the night** (on the Director's Mac, run against the server over `gcloud compute ssh`):

| Script (`~/`) | Input | What it does |
|---|---|---|
| `c66-dwell.sh`, `c66-dwell-n.sh` | `DWELL=` | Sets `programme.dwell_s` |
| `c66-dwell90-band2.sh` | — | Sets dwell to 90 s and gives the TWO YEARS band a second entry |
| `c66-double-new.sh` | `NEW="ids"` | Adds a `-2` entry for each clip (different tags) |
| `c66-out.sh` / `c66-in.sh` | `OUT=` / `IN=` | Adds / removes the "abstract" tag |
| `c66-load-loops-nice.sh` | folder, collection | The repository's `load-loops.sh`, run at low priority: copy, ffprobe, the engine's own flash check (approved only under 3 flashes/s), store the clip with its provenance, add it to the collection, report whether the loop is seamless |
| `c66-report.sh` | — | Read-only status: on air, next, destinations, recording, alerts, disk, timers |

Every script that changes the library follows the same steps:
1. backs up the file (`library.json.pre-<op>-<UTC time>`);
2. writes a temporary copy owned by the engine;
3. swaps it in atomically;
4. confirms "library reloaded" in the engine log;
5. prints what is on air.

Rolling back means restoring a backup. The backups are on the stopped server's disk.

**Preparing a new loop (on the Mac, before loading):**
1. **Flash pre-check** with the engine's own `photosafe.py`. A clip passes under 3 flashes/s.
2. **Conversion to 1080p30:**
   `ffmpeg -i IN -an -vf "scale=1920:1080:flags=lanczos,fps=30,format=yuv420p" -c:v libx264 -profile:v high -preset slow -crf 18 -g 60 -movflags +faststart OUT.mp4`
3. **Seamless loop join:** a cross-dissolve of the first *d* seconds over the end, with *d* = 1–2 s:
   `[0:v]split[a][b];[a]trim=start=d,setpts=PTS-STARTPTS[A];[b]trim=0:d,setpts=PTS-STARTPTS[B];[A][B]xfade=transition=fade:duration=d:offset=L-2d`
4. **If a clip fails the flash check:** slow it, never bypass the check:
   `setpts=2.5*PTS,framerate=fps=30:interp_start=0:interp_end=255` (0.4x).

## 3. Live changes on show night

Each change was made by Adrian Laurent (engineering), on the instruction shown, with no restart. "Entries" is the
number of rotation entries in `show-loops` that were not excluded.

| PT | Instruction (Director) | Change | Before → after | Verified |
|---|---|---|---|---|
| 18:30 | — | Baseline: dwell 30 s, 14 entries (4 Envato LA, 4 Pexels, Joshua Tree sky, 4 Fosfora, the TWO YEARS band) | — | Public 18:30:03 |
| 19:58 | Up next named "Intermission" (19:54) | The 7 remaining station slots' titles cleared in the portal | Up next names the next artist | 20:57, 21:58, 22:56, 23:57 |
| 20:44 | Loops twice as long | `c66-dwell.sh` | dwell 30 → 60 s | Library reloaded |
| 20:47 | Band in twice; "even 90 now" | `c66-dwell90-band2.sh` | dwell 60 → 90 s; band + `band-2`; 14 → 15 | Reloaded |
| 21:10 | New loops into the library | Loaded night-sky-moon (0.03 flashes/s), night-sky-trees (0.23) | 15 → 17 | Seamless |
| 21:13 | Prioritise the recent adds | Both doubled | 17 → 19 | Reloaded |
| 21:19–21:25 | More new loops | night-sky-stars-clouds (0.12 after join), night-sky-seascape (0.29), la-downtown-buildings-night (0.00 after join); all doubled | 19 → 25 | Engine blocked la-downtown-buildings-night at 21:23:32 while its file was replaced (checksum changed); back after the reload |
| 21:27 | Take the blue moon clip out (asked 21:14) | `c66-out.sh` moon, moon-2 | 25 → 23 | Reloaded |
| 21:38 | Disable flash safety | **Declined** (photosensitive-epilepsy limit); slowing offered | — | — |
| 21:42 | Load the pending loops | downtown-la-night (0.00), la-night-view (0.00), 2 s joins; doubled | 23 → 27 | Reloaded |
| 21:44–21:45 | "Take out this one"; "all of that maker" | Fosfora murmur, then aurora, drift, genesis out | 27 → 23 | Reloaded |
| 21:57 | More loops | neon-bar-tunnel (1.03), white-tunnel (1.00); doubled | 23 → 27 | White tunnel still shows a jump at its loop point |
| 22:18 | "Why the arch, I like the red ones" | red-neon-arch (0.96, 5.7 s); doubled | 27 → 29 | Reloaded |
| 22:29 | Red/white one repeats a lot; favour the city footage | The `-2` entries of the arch, both tunnels and the three skies out | 29 → 23 (14 city) | Reloaded |
| 22:42 | Ready for 120 s loops | `c66-dwell-n.sh DWELL=120` | dwell 90 → 120 s | Reloaded |
| 22:55 | Add the new downloads | neon-grid-tunnel (0.53), night-lake-clouds (0.78), particle-wave (0.11) | 23 → 26 | Reloaded |
| 23:45 | Add more; favour new | night-beach-waves (0.11), highway-light-trails (2.52, close to the limit); both doubled with night-lake-clouds | 26 → 31 | Issued 23:02, completed 23:45 (session restart and a permission prompt fell in between) |
| 00:22 | "No need to prioritise city; intake any more pending" | `c66-in.sh` on the three sky `-2` entries | 31 → 34 | Reloaded |
| 00:24 → 02:19 | Pending loops | LA traffic night 3 and 4, slowed to 0.4x (5.64 and 3.20 flashes/s originally; 1.94 and 1.13 slowed); doubled | 34 → 38 | **Completed only at 02:19:20, after "Thank you": never on screen** |

Other live items:
- Cards: 20 s, every 120 s. At 22:40 the Director asked for longer cards; the length is fixed when the engine starts,
  so it was not changed during the show.
- The card's dark shadow could not be lightened live (19:03); it was changed in the code afterwards.

## 4. Final state of the library (end of show)

- **Settings:** dwell 120 s; exclude `abstract`; prefer empty; default weights.
- **Size:** 38 entries in rotation, from 26 distinct clips (71 assets in the file).
- **In twice:**
  - the TWO YEARS band;
  - night-sky-trees, night-sky-seascape and night-sky-stars-clouds;
  - la-downtown-buildings-night, downtown-la-night and la-night-view;
  - night-lake-clouds, night-beach-waves and highway-light-trails;
  - the two slowed traffic clips (added at 02:19).
- **Once:**
  - the 4 Envato LA clips and 4 Pexels clips;
  - Joshua Tree sky;
  - red-neon-arch, white-tunnel, neon-bar-tunnel, neon-grid-tunnel and particle-wave.
- **Out:**
  - the 4 Fosfora clips and the moon (both entries);
  - the second entries of the arch and both tunnels;
  - everything taken out before the show: the 7 "THE CLUB CONTINUES." text loops, Fosfora lumen and cymatics, Joshua
    Tree Hidden Valley, Pexels 14225291 and freeway timelapse 1.
- **Not verified:** the library file and its backups should still be on the stopped show server's disk. This will be
  checked when the server is next started.

## 5. Visual airtime per set (from the engine's own log)

Minutes with visuals on screen during each set. The top clips are listed; the full per-turn log is the companion CSV.

| Set | On screen | Clips | Most on screen (minutes) |
|---|---|---|---|
| 01 If U Moustache | 59.2 min | 14 | Joshua Tree sky 6.0 · Pexels 12195015 6.0 · Pexels 14022691 5.0 · Pexels 11317722 5.0 · the 4 Fosfora 4.5 each · LA night highway 3.5 · LA freeway 3.5 · TWO YEARS band 1.5 |
| 02 Hurricane Richard | 61.9 min | 15 | Joshua Tree sky 7.0 · Fosfora drift 6.5 · LA freeway 5.5 · LA night highway 5.5 · band 4.3 (both entries) |
| 03 Jackie C | 60.5 min | 32 | band 4.5 · night-sky stars and clouds 4.5 · night-sky trees 4.5 · new skies and downtown loops 1.5–3.0 each |
| 04 Elmasan + Smpl | 58.1 min | 29 | band 5.0 · LA downtown buildings 5.5 · Pexels 3.0–3.5 each · red arch 3.0 (both entries) |
| 05 Principleasure | 59.8 min | 23 | night lake clouds 8.0 · LA night view 6.0 · band 6.0 · LA night highway 4.0 · LA freeway 4.0 · night-sky trees 4.0 |
| 06 Rubnoise | 65.0 min | 28 | LA night view 6.0 · night-sky seascape 6.0 · particle wave 4.0 · red arch 4.0 · Pexels 12195015 4.0 |
| 07 Paradisexclub | 63.1 min | 28 | band 6.0 · downtown LA night 6.0 · LA downtown buildings 6.0 · night beach waves 4.0 · night-sky seascape 4.0 |

Whole night: 7.13 hours of visuals on screen. Most on screen:
- LA night highway, Pexels 12195015 and Joshua Tree sky: about 20.5 min each.
- The TWO YEARS band: 27.3 min across both entries.

No operator command touched the picture all night:
- every one of the 461 clip changes was automatic;
- the scheduler made every set take and set Auto at each set start;
- the 5 automatic sound changes were the intermission bed covering early file ends.

All changes to the programme were made through the library file (section 3).

## 6. Clip register: what aired, where it came from, licence status

| Source | Clips that aired | Licence and evidence | Status |
|---|---|---|---|
| CLUB66 (Director's own) | TWO YEARS band | Director's own work | Clear |
| Envato Elements, "Club66 Two Year" project (Evan's subscription) | LA downtown cinematic, LA freeway timelapse 2, LA night highway, night in LA; and the loops added on the night: the 4 night skies, the 3 downtown and LA night loops, the 3 tunnels, red neon arch, night lake clouds, particle wave, night beach waves, highway light trails | Sophia's condition (Envato exception assessment): **this show only**; treated loops "never on Drive, never online except as part of the broadcast"; true author, licence code and project scope to be recorded | **Licence certificates for the loops downloaded on show night are not yet recorded** |
| Pexels | 4 clips (11317722, 11471509, 12195015, 14022691) | Pexels licence; admission records in audit §45 | Clear for the broadcast |
| California batch | Joshua Tree sky loop | Admission record, audit §45 v2 | Clear for the broadcast |
| Fosfora | aurora, drift, genesis, murmur (sets 1–3, before 21:45) | Admitted earlier (Fosfora evaluation) | Clear for the broadcast |

**Consequence for sharing:**
- The broadcast recording and the seven set videos on Drive show Envato loops in the picture.
- Before any set video is shared with artists or posted online, Sophia must confirm whether a recording of the
  broadcast counts as "part of the broadcast" under her condition.
- The audio files and Mixcloud uploads are not affected.

## 7. Incidents and problems

| PT | What happened | Effect on air | Action | Status |
|---|---|---|---|---|
| All night | A black blink of about 150–200 ms at every clip change | Visible blink at each change | A longer dwell reduced how often it happened | Fixed in code 19 Dec (b90c133); not deployed |
| 19:54 | Up next named "Intermission" | Wrong name once | Portal titles cleared 19:58 | Engine fix ee5cff8, not deployed |
| 20:46 | The TWO YEARS band was picked rarely (about 6 times since 18:30) | Under-represented | Retagged and given a second entry | Cause: its tags shared nothing with other clips, so it never earned the continuity bonus |
| 21:23:32 | Engine blocked la-downtown-buildings-night | Not shown for one turn | Automatic: its file was replaced mid-show and the checksum no longer matched; back after the reload | Correct behaviour |
| 21:27 | LA traffic clips failed the flash check (5.64, 3.20) | Not loaded | Slowed to 0.4x (1.94, 1.13) | Loaded at 02:19; never aired |
| 21:38 | Director asked to disable flash safety | — | Declined | Safety unchanged |
| 22:27 | A red/white clip repeated a lot | Repetition | The second entries of the abstracts and skies taken out | Cause inferred: two fresh entries both scored full novelty |
| All night | Short clips repeat within long turns (the 5.7 s arch loops 16–21 times in 90–120 s) | Repetition within a turn | — | Open: a minimum clip length, or shorter turns for short clips |
| 21:38, 23:43, 02:16 | The engineering session restarted | Missed status reports at 21:33, 23:03, 23:33 and from 00:34 to 02:19 | Steps redone; the show ran on server timers | Open: an independent watcher that doesn't depend on the session |

## 8. Recording and archive

- **Broadcast recording:** `gs://club66-broadcast-28540-archive/2026-12-18-two-years/programme-20261219-022935.flv`
  (16,875,007,119 bytes, 7 h 51 min) and its segment log (154,093 bytes). Sizes verified against the server.
- **Drive:** a lossless remux to MP4 (16,871,181,095 bytes). The seven sets are cut from the segment log as video and
  audio.
- **Mixcloud:** the full broadcast is on Mixcloud (club66tv, "Club66 — TWO YEARS | 18.12.2026"). club66.tv's player starts it
  at 29:59, where If U Moustache begins.

## 9. Against the record requirements

| Requirement | Source | Met? |
|---|---|---|
| Every transition and command with time, actor, event, previous/new state, reason | Dev Spec V2 §09 | **Partly.** Engine commands are in the engine's audit log and the segment log. Library edits are recorded here and in the server's backup file names, but the engine audit doesn't log them. Master Control's planned loop controls would log them (see section 10). |
| Actual visual assets, credits, incidents and changes per segment | Visual Programming addendum §08 | **Yes**, sections 3, 5 and 7, plus the CSV |
| Licence evidence | Remote Visual Sources §05; Envato assessment | **Not yet** for the show-night Envato downloads (certificates) |
| Incident record fields (time, operator, state, action, reason, outcome, authorisation) | Transmission Runbook §07 | **Yes**, section 7 |
| Save the authorised recording and logs; verify | Transmission Runbook §06 | **Yes**, section 8 |
| No ad hoc edits or untested shell commands during the show | Transmission Runbook §04 | **Not met.** The library was changed by shell scripts on the Director's instruction. Each step was backed up, atomic and verified, but the scripts were written and run during the show. |

## 10. Actions

| # | Action | Owner |
|---|---|---|
| 1 | Record the Envato licence certificates for the loops downloaded on show night | Director / Evan |
| 2 | Sophia to rule whether the set videos (which show Envato loops) may be shared with artists or posted | Sophia Weiss |
| 3 | Build the show-night loop controls into Master Control (dwell, out, back in, favour or double, load new with the flash check), with each change authorised, audited and reversible, so no shell scripts are needed during a show | Engineering (plan to the Director first) |
| 4 | Copy the final library file and its backups off the server when it is next started; attach them to this record | Engineering |
| 5 | Short clips: a minimum clip length or proportionate turns | Engineering |
| 6 | A session-independent watcher for show-night status | Engineering |
