# CLUB66 — Rehearsal, 11 December 13:00 PST: one-operator plan (R01–R12)

Adapts Marcus Adler's Rehearsal Script V0.4 (CLUB66-OPS-REHEARSAL-2026-12-18) to the Director's decision that one
person runs the show (Eron), with engineering (Adrian) as technical backup. The cases, PASS criteria and evidence rules
are V0.4's; only roles and methods change. About 2½ hours. Eron at Master Control (Mac; phone for the Emergency page).
Adrian: engine host, synthetic "artist" sender, timestamps and evidence (show-watch.sh, `c66 audit`, recordings).
Independent safety observer: none on the day; Sophia reviews the evidence afterwards.

Candidate: e66ae4c6ccf9703d7c465f5da30a4f0c0b109669 if the morning server checks pass (fades 600 ms, new slate and
rotating standby loop, Mixcloud configured and OFF); otherwise e4073fe (cuts). Twitch in bandwidth-test mode
throughout; nothing public. Delay 15 s. Disposable event "REHEARSAL — not public" in Event Studio, never published.

| Case | Eron | Adrian | PASS (V0.4, short) |
|---|---|---|---|
| Setup (12:30) | Mac linked; Master Control open (Mac + phone); 2 test MP3 sets + a visual loop in the rehearsal event | server on; candidate verified (`c66 state`); speaker feed open; watch running; fault-script smoke check (Sophia): `rehearsal-faults.sh status`, then `portal-off 15`, confirm it restores itself and SSH stays up | version/settings as expected |
| R01 Baseline | Take set A; let the running order move to set B; check preview vs programme, post-delay monitor | records timings; speaker feed: VLC on any device hears the room ~0.5–2 s ahead of the 15 s broadcast | scheduled sound/picture/credits match; preview never goes on air; room feed plays |
| R02 Manual standby | Manual; preview standby; Take; hold across a boundary; back to Auto | records set positions (D-01: the set keeps running off air) | no automatic standby take; Auto returns to the current slot |
| R03 No-show | a slot whose artist never connects; you notice before the boundary and keep continuity | — | no false "aired"; alert visible |
| R04 Dropped picture | Take Adrian's live test artist | `test-artist.py` in Cloud Shell (the artist's own portal settings, internet SRT); `p` stops its picture, link stays up | sound continues; picture falls back; ~5 s; retake works |
| R05 Dropped sound | — | `s` stops the test artist's sound, link stays up | safe sound fallback; picture stays; alert |
| R06 Kill and Dump | Kill the test artist while its segment is in the 15 s hold; then Dump; then the phone Emergency page (Safe) | checks the recording: no killed frames out; room feed silenced at once by Kill/Silence | killed content never in the delayed output; Dump replaces the held span with the slate |
| R07 Stop and restart | Stop (console, then phone); try Take / Auto | restarts the engine service while stopped | stays stopped through the restart; room silent; Resume restores no source |
| R08 Portal unreachable | keep operating | `rehearsal-faults.sh portal-off 180` (engine side only; the live portal is untouched; restores itself); afterwards `rehearsal-faults.sh status` = no rules, no timers, into the evidence | programme continues; controls work; reconciles after |
| R10 Real-internet artist | Take the test artist within 5 s of it connecting | `q` then restarts `test-artist.py` mid-set | no false cutaway; real loss falls back; reconnect is operator-directed |
| R11 Destination loss | — | `rehearsal-faults.sh twitch-off 240` (10 bounded reconnects take ~3 min; restores itself, then Reconnect); closes the room receiver; afterwards `status` = no rules, no timers, into the evidence | bounded retries; Reconnect works; programme unaffected by the room path |
| R12 Staff workflow | in the portal: add a test artist (with an email), confirm a slot, upload a file; check rejections | — | identity/rights gates hold; no automatic standby (use an email entry: a no-email entry would block a portal rollback) |
| R09 Closeout | End screen, Stop | archive decodes; evidence bundle; Twitch stays private; delete `~/c66-rehearsal/test-artist.url`; rehearsal event never published; park or keep for the show prep | all cases recorded PASS/FAIL/BLOCKED/NOT RUN |

Fades (D-04): during R01/R02 confirm the ~1.1 s dip-to-black looks right. Mixcloud: stays OFF (a Mixcloud test would be
public; decide separately). Any FAIL: stop, record, fix or roll back; never mark an unrun case PASS.

Tools (Cloud Shell): `platform/infra/gcp/test-artist.py` (apt packages in its header; the artist's SRT address goes in
`~/c66-rehearsal/test-artist.url`, chmod 600, never shown) and `platform/infra/gcp/rehearsal-faults.sh` (refuses
unless Twitch is in bandwidth-test mode; every block restores itself; `restore` lifts it at once).

Sophia's conditions (audit §22): the fault script is rehearsal-only and never used on show night (it refuses once
TWITCH_BANDWIDTH_TEST=0). Autonomous Stop stays on HOLD: in this rehearsal engineering alerts and acts only on Eron's word.
