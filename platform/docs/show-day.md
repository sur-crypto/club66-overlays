# Show day: runbook and rehearsal script

For CLUB66 transmissions on this platform (first: TWO YEARS, Friday 18 December 2026, 19:00 Pacific).
Times are Pacific. Every command here exists in this repository; nothing needs to be typed during an emergency except
from the Emergency page, which works from a phone.

## Who does what on the night

| Role | Where | Job |
|---|---|---|
| Director | Staff → Today | Go / no-go at 18:30; decides on anything unsafe; signs off going public |
| Broadcast operator | Master Control (`c66-console` in Cloud Shell) | Preview → Take, cues, graphics, watching the status strip |
| Second operator | Phone: `sync.club66.tv/staff/emergency` | Stop / Safe if Master Control or the tunnel fails |
| Programming | Staff → Signups (Live tonight) | Artist messages, connection tests, soundchecks |

Two people can be one person for a small show, but the Emergency page must be open on a phone either way.

## Before the day

The tracker (Staff → Tracker) holds the show's milestones. Five tick themselves when the system can see they are
done (published, line-up, graphics, files, soundchecks); the rest are ticked by their owner:
T−21 published · T−14 line-up · T−10 graphics · T−7 files · T−5 visuals cleared · T−3 partner placements ·
T−2 connection tests · T−1 rehearsal and go / no-go · Show · T+1 archive and publishing · T+2 edition report.

Flyer: Staff → Programme → the event → **Flyer**: add or replace it at any time (JPEG, PNG or WebP). Once the event
is published, club66.tv's PROGRAMME card, the share page and social previews use the new one at once. The
countdowns (club66.tv, share page, the Next set card on Starting soon) all run on the station's clock.

## Show day

| Time | Do | You should see |
|---|---|---|
| 15:00 | Start the engine server: `gcloud compute instances start club66-engine --zone=us-west1-b` | Ready in about 2 minutes |
| 15:05 | `c66 state` | `"output": "on"`, about 30 fps, `"killed_sources": []`. A stop or kill from a previous show is remembered on purpose: check why, then `c66 resume` / `c66 reauth <input>` |
| 15:10 | Open Master Control: `source ~/.bashrc && c66-console`, then the link it prints | Status strip: All clear |
| 15:10 | Second monitor: **Multiview** (top right of Master Control) opens the view-only wall: preview, programme, what viewers see after the delay, every input with tally and level, the running order and each destination | Red = on programme, green = on preview, "No signal" on any input not yet connected |
| 15:10 | Second operator opens the Emergency page on a phone | "Engine: reporting" |
| 15:12 | Master Control → Graphics → **On-air look**: 1 Dark, 2 Light or 3 Grid (the director's pick; remembered after a restart) | Cards on Preview change at once |
| 15:15 | Check Programme (Staff → Programme): both lanes, right times; Master Control mode **Auto** | Programme clock shows the evening |
| 15:20 | Check the safety delay and recording in Master Control | Delay 15 s; Recording on |
| 15:20 | If a second destination (Mixcloud) is set up: Master Control → Destinations. It starts **off**; switch it on only with the director's sign-off for it | Each destination's own state and Mb/s |
| 15:25 | `c66 level` | Every recorded set measured (LUFS and peak listed) |
| 17:00 | Live artists' connection window opens (two hours before) | Staff → Signups → Live tonight: "receiving" per artist |
| 17:00–18:15 | Connection tests; mark each soundcheck | Tracker "Connection tests" ticks itself when all pass |
| 18:30 | **Go / no-go** (director), below | Decision written in the tracker |
| 18:55 | Starting-soon slate on air | Programme monitor shows it, with the **Next set** card (first artist from the running order, or typed under Graphics → Next set) |
| 19:00 | First artist: put them on Preview (key 1–9), check picture and sound, **Take** (T) | "Take · …: confirmed by the engine" |
| during | Same for each change; the clock follows the schedule in Auto | Red tally on programme, green on preview |
| 22:35 | End screen; recording stops; **Stop all output** when the end screen has run | Strip: Output stopped |
| 22:45 | Stop the server: `gcloud compute instances stop club66-engine --zone=us-west1-b` | Costs stop |

### Go / no-go (18:30)

Go only if all are true:

- Master Control: All clear; 29+ fps; output connected to the right destination (bandwidth test until the director
  has signed off rights and safety for going public). With Mixcloud too: both on air under Destinations, and every
  visual and any partner credit cleared for both (the engine skips anything that isn't).
- Emergency page on a phone reports the engine, and the second operator knows Stop and Safe act on the first press.
- Every live artist: receiving, soundcheck passed. Every recorded set: sound and rights OK.
- Visuals: the library is ready; any guest VJ's imagery is cleared.
- Partner credit: off, or a placement verified for this destination.

No-go means: start on the station loop, fix, and re-check; or postpone, and tell artists through Programming.

## Changing the loop programme during a show

Master Control → **Loop library**. One row per clip, in name order. Each press shows "confirmed by the engine" in the
Last command line, and the row changes only when the engine has made the change. Nothing here can change a clip's
rights, approval or flash check, or make a blocked clip play. No shell edits during a show (Transmission Runbook §04).

| You want | Press | What happens |
|---|---|---|
| Longer or shorter turns | **Each clip −30 s / +30 s** (30 s to 5 min) | Applies now. If the clip on screen has already run longer than the new time, the next clip comes up within a second. |
| Take a clip out | **Out** on its row | Automation stops choosing it. If it is on screen, it finishes its turn (**Skip** moves on now); if it was next, a new next is chosen at the change. It stays cleared: **Cue** still plays it. The last cleared clip in rotation cannot be taken out. |
| Put it back | **In** | Back in rotation from the next change. |
| See a clip more | **2×** or **3×** | Comes up about twice (three times) as often as a clip like it. Six other clips always play before it repeats, so with fewer than about 10 clips in rotation the effect is small. |
| Reverse the last change | **Undo · …** (names the change) | Reverses the most recent change from any console, through the same checks. Press again for the one before. |
| Play one now | **Cue** on its row | On the visuals player at once; visuals switch to Manual (press **Auto** to hand back). |

Filled buttons are the exceptions (Out, 2×, 3×), so a glance down the list shows what was changed. Every change is in
**Changes** (time, who, before → after), in the operator log, and in the archive's segment log.

If an amber line says **rotation settings unreadable**: every cleared clip is in at 1× with the library's dwell, and
changes are refused until engineering repairs `rotation.json` on the server. The programme keeps running.

New loops go through the admission checks (format, duplicates, flash measurement, rights, approval), never straight
onto the server: **Add loops** in the library.

Flashing (decision D-016): a clip measured at 3 flashes a second or more can be approved and plays; its rate shows in
amber. The club66.tv event page carries the viewers' warning. If the programme itself flashes (booth or an artist's
camera), Master Control shows a warning and nothing is cut. For anything clearly harmful, **Kill** that source.

## When something goes wrong

First action within 10 seconds. The engine already does the automatic part (shown in the middle column).

| Symptom | The engine does | You do |
|---|---|---|
| Something unsafe on air | Nothing by itself | **Kill** that source (one press). What viewers haven't seen yet in the delay is replaced with the slate. If unsure, **Stop all output**. |
| An artist's signal drops | Falls back to the slate and silence within about 3 s | Cue them "connect"; meanwhile take the station loop or visuals |
| "Frozen picture" in the strip | Nothing (could be intended) | Keep the sound; put **visuals** on the picture |
| "No sound" in the strip | Nothing (could be intended silence) | Check the artist's level; take the station loop if it's a fault |
| One set much louder or quieter than the last | Recorded sets are set to −14 LUFS when taken; live inputs are levelled slowly (gain only, peaks kept under −1 dBFS) | If it still sounds off, **Level − / +** under the monitors (1 dB steps), or `c66 trim <input> <dB>` |
| "Not connected to Twitch" | Reconnects up to 10 times | After that, press **Reconnect**. The programme keeps running. |
| "Uplink behind" (destination pill shows Mb/s and backlog) | Nothing: the server's upload is not keeping up, frames queue | If it lasts over a minute: check the server's network; lower the video rate (`CLUB66_VIDEO_KBPS`) at the next break |
| Mixcloud (or another added destination) drops | Reconnects on its own; Twitch is untouched | Nothing, or **Reconnect** on its row under Destinations. To stop only that one: **Switch off** (two presses); Twitch keeps going |
| A guest VJ hears no music in their green room | Their page says why (not allowed, stopped, window closed, reconnecting) | Show night: their row must say "music monitor allowed"; if Master Control's **VJ music monitor** line says "Not running", restart MediaMTX (`sudo systemctl restart club66-mediamtx`). The programme is not affected. More: `smart-vj/vj-music-monitor.md`, Recovery |
| Music aligned to a VJ (staging only) sounds off the beat | Releases itself on Kill, Stop, a sound change or the picture leaving the VJ | **Off** in its row in Master Control: always safe |
| Master Control stops responding | — | Second operator: Emergency page. Then `c66-log` in Cloud Shell. |
| The engine crashed | systemd restarts it on the slate; a Stop stays stopped and a killed source stays killed | Check Master Control; take the next source again |
| Portal (sync.club66.tv) down | Nothing changes on air | Carry on; artists already connected keep their codes |
| Everything else fails | — | `gcloud compute ssh club66-engine --zone=us-west1-b --command="c66 stop"`; last resort: `gcloud compute instances stop club66-engine --zone=us-west1-b` |

Resume after a Stop is deliberately two presses, in Master Control or `c66 resume`, and always comes back on the slate.

## Rehearsal script (14–16 December)

Run against the real server with test inputs and the bandwidth-test destination. Record each result and time in the
tracker under "Rehearsal and go / no-go". Each step is also covered by an automated check (in brackets) so a failure
can be reproduced.

1. **Preview and Take.** Put the station loop on preview, check it, Take. Expect: "confirmed by the engine", red tally.
   (`tools/ux_console_check.py`)
2. **Independent buses.** Artist's sound with the visuals as picture; then a guest VJ's picture over the artist's sound.
   Expect: sound uninterrupted. (`tools/timeline_check.py`, `tools/live_check.py`)
3. **Kill.** Kill the VJ feed while it's on air. Expect: one press, slate on the picture, sound continues, VJ blocked
   until re-allowed. (`tools/live_check.py`)
4. **Delay dump.** With the 15 s delay, dump. Expect: viewers' next 15 s replaced by the slate. (`engine/tools/delay_check.py`)
5. **Stop from a phone.** Second operator presses Stop on the Emergency page. Expect: confirmed on the page within about
   2 s; Master Control shows Output stopped. Resume from Master Control (two presses). (`tools/ux_emergency.cjs`)
6. **Engine crash.** `gcloud compute ssh club66-engine --zone=us-west1-b --command="sudo systemctl kill -s KILL club66-engine"`
   while an artist is on air. Expect: back on the slate within about 10 s; nothing restored by itself; artist names kept.
   Repeat after a Kill and a Stop: both still in force after the restart. (`tools/restart_check.py`)
7. **Master Control lost.** Close the tunnel. Expect: the Emergency page still works; reopening the console shows the
   true state. (`tools/ux_console.cjs`)
8. **Artist drop.** Ask a test artist to quit OBS while on air. Expect: slate and silence within about 3 s, cue
   "connect", they reconnect and are taken again. (`engine/tools/gate1_check.py`)
9. **Soak.** On the show server, the night before: `python3 platform/tools/soak_check.py /tmp/soak 480 veryfast`
   (eight hours of show-like commands). Expect: 29+ fps throughout; memory trend under 60 MB/hour after warm-up, or
   at worst the +190 MB/hour measured in development (fine for one show; report it). (`tools/soak_check.py`)
10. **Full run.** 20 minutes of the running order on Auto, with one extension and one absent VJ. Expect: the clock
   follows; the other lane never moves. (`tools/timeline_check.py`)

Pass = every step as expected. Anything else goes in the tracker with an owner and a date before go / no-go.

## After the show

- T+1: Staff → Archive permissions; publish only sets cleared for it (Staff → Publishing).
- T+2: edition report in the tracker: what aired and when, incidents and how long they lasted, audience numbers,
  what to change next time.
