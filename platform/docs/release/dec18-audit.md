# CLUB66 — December 18 release candidate — Engineering audit

CLUB66-ENG-AUDIT-2026-12-10 · Draft for independent review · CLUB66 independent project (not SSG)

Owner: Eron Surdam · Drafted by: Adrian Laurent · Reviewed by: Pending (Sophia Weiss, comment-only) ·
Evidence verified by: Adrian Laurent (development environment only; not production, not a rehearsal) ·
Approved by: Pending · Approval date: Pending · Effective date: Pending

Approval rests on: the commits named in §1 are the exact code under review, and the production servers are
updated only from an approved, named revision.

Status: Tier A (launch-critical). This document authorizes nothing: no merge, deployment, external send or
spend. Production release requires Sophia Weiss's review and Eron Surdam's written authorization, recorded in
the CLUB66 Independent Project Assignment Queue.

## 1. What was examined

| Item | Revision |
|---|---|
| Development baseline (the deployment branch) | `claude/club66-broadcast-platform-npwhhj` @ 6309a15 |
| PR #14 consolidated operations candidate (Marcus Adler) | `feature/dec18-combined-operations-candidate` @ 5061a48 (57 commits, 31 files, +2013/−99 over 6309a15; includes PR #2, #4, #10, #12, #13, policy from #5, preflight from #11) |
| Engine corrections from this audit | 8ac66db, 00b209d on the deployment branch |
| Proposed release candidate (trial merge) | 5061a48 + 00b209d, merged without conflict |

Excluded by design, as in PR #14: PR #1 Smart VJ, PR #9 visual evaluation, PR #3 audience (and website #13).

## 2. Evidence (development environment, 10 December 2026)

| Check | PR #14 alone | Release candidate (trial merge) |
|---|---|---|
| Unit and control tests | 115 pass | 115 pass |
| Portal tests (real PostgreSQL) | 76 pass | 76 pass |
| GitHub Actions on 5061a48 | runs 48430446899, 48430404514: success | not yet run (needs the merged branch) |
| gate1 (two live SRT inputs, routing, loss fallback, kill, stop latch, 30 fps) | fails every run (F-01) | pass (and 3/3 on the deployment branch) |
| delay_check (safety delay, dump on kill) | — | pass |
| timeline_check (recorded programme rehearsal) | — | pass |
| Master Control UX (ux_console_check, 30+ checks incl. multiview) | — | pass |

None of this is production evidence. The deployed revisions on the engine and portal servers have not been
verified for this audit (last reported: portal 42f6749 on 6 December; engine unknown) — see D-05.

## 3. Findings

**F-01 (fixed, broadcast reliability) — false cutaway right after an artist connects.** SRT delivers the first
frames on connect, then holds delivery for its receive latency (1.5 s since 4 Dec) while the buffer fills. The
stale watchdog allowed 2.0 s, so an artist taken soon after connecting (or reconnecting mid-set) could be cut
to the station loop on a healthy link. Probe: first frames at 2.0 s, then none until 4.0 s. gate1 failed on
every run, including on commits from before this week. Fix 8ac66db: live inputs get their SRT latency as
watchdog grace. gate1 3/3 pass; fallback on a real loss measured 5.2–5.6 s (unchanged). Runbook wording
"within about 3 s" should read "within about 5 s" (D-04).

**F-02 (verified, no change) — scheduler and operator commands.** PR #14 asks how timeline ticks and operator
commands synchronize. Both go through `Worker.submit` under one lock, and the state machine refuses scheduler
on-air commands in Manual inside that lock (state.py: `ON_AIR` + `Origin.SCHEDULER` + `Mode.MANUAL`). A tick that
read Auto just before an operator chose Manual is therefore refused, never applied. PR #14's
generation counter (fresh idempotency keys after each Manual→Auto) is correct and removes a missed-transition
case of the old per-tick check.

**F-03 (decision recommended) — standby playback semantics.** PR #13 measured that a recorded primary keeps
playing off air while standby is on (3.1 → 7.1 → 10.1 s). Recommendation: keep this. The running order is
wall-clock; a returning primary resumes where the schedule is, so later slots keep their times. If an artist's
set must be heard from where it left off, the operator re-cues it (existing Cue), which also moves the slots
after it. Director decision D-01.

**F-04 (accepted for the pilot) — continuity policy is advisory.** `control/continuity.py` validates manual
standby eligibility and fails closed, but is not wired to playout. For 18 December standby is operator-taken
only (addendum §05), so nothing needs wiring before the show. Do not wire it before the 18th.

**F-05 (fixed, CPU) — visualizer cost.** 6309a15 rendered Chromatic Signal at 30 fps permanently. 00b209d renders
at full rate only while on air, on preview or fading in (2 fps otherwise).

**F-06 (open, held back) — picture fades.** Fade-through-black is implemented but OFF by default
(`CLUB66_FADE_MS=0`). With fades on, delay_check shows about 0.3 s of the previous source after the switch.
Not for 18 December unless fixed and re-tested. Owner: Adrian Laurent.

**F-07 (note) — migration numbering.** PR #14 adds 021, 022; 020 belongs to PR #3 (audience). Migrations are
tracked by name, so applying 020 later is safe. Back up the portal database before the first deploy of 021/022
(addendum §06 order: backup, migrate, deploy, smoke test).

**F-08 (process risk) — the deployment branch is the development branch.** Both install scripts deploy the head
of `claude/club66-broadcast-platform-npwhhj`. Running an update today deploys whatever is at its head. Proposed
control: after approval, the head of that branch is set to the exact approved commit (fast-forward), the
install output's "installed <sha>" is recorded against the approval, and no other push happens until the show
is over. Until approval: do not run the engine or portal update commands except for rehearsal.

**F-09 (simplification) — PR stack.** PR #2 → #4 → (#5, #10, #11) → #12 → #13 → #14 is seven reviews deep for
one release. Once the release candidate is approved, PR #14 (with the audit commits) is the single unit merged;
#2, #4, #10, #12, #13 close as included; #5 and #11 close as partially included (policy and preflight only), with
their remaining parts re-proposed after the show if still wanted.

## 4. Assignments (proposed; Nicolas Moreau to coordinate)

| ID | Owner | Action | Evidence expected |
|---|---|---|---|
| A-1 | Marcus Adler | Merge `claude/club66-broadcast-platform-npwhhj` @ 00b209d into PR #14; re-run the combined CI | run ID, green, exact SHA |
| A-2 | Marcus Adler | Rehearsal script for the production-equivalent server: manual standby take and return, artist no-show, dropped video / dropped audio, kill + dump, stop latch through restart, portal unavailable | recorded results with times |
| A-3 | Adrian Laurent | Fix F-06 (fades) off the release path; 8-hour soak on the show server size once deployed for rehearsal | soak.json, report |
| A-4 | Sophia Weiss | Independent comment-only review of this audit and the release candidate SHA | READY FOR APPROVAL / REVISE / HOLD |
| A-5 | Marcus Adler (parallel, off release) | Smart VJ (PR #1) and visual evaluation (PR #9) continue isolated; no merge to the release branch before 19 December | — |

## 5. Decisions for the Director

- **D-01** Standby semantics (F-03): primary keeps running off air (recommended), or pauses.
- **D-02** Release candidate: approve PR #14 + 00b209d as the 18 December candidate after Sophia's review.
- **D-03** Deployment freeze (F-08): approve the "exact SHA, then freeze" control.
- **D-04** Runbook: loss fallback "about 5 s"; picture fades off for the show.
- **D-05** Verify what is deployed now: run `gcloud compute ssh club66-sync --zone=us-west1-b --command="git -C /opt/club66 log -1 --format=%h"` and the same for `club66-engine`, and record the two revisions.

## 6. Update — 10 December (release stabilization)

**F-10 (test-harness defect, not runtime) — timeline rehearsal failures in CI run 48484858135 (on ac3eb94).** Three
failures, one cause. The first Master Control clock check (Chromium via Node) took 30.3 s on the runner (06:09:56 →
06:10:26) inside a schedule window of about 7 s; a warm launch takes 3 s (the second clock check). `at(t0, s)` does not
wait once its time has passed, so the next checks ran about 17 s late, against a later slot (CLUB66 Auto from +30 s):
"visual gap" saw `visual:player` and "manual lock" was set after the automatic slot had started. The clock probe printed
nothing and its stderr is not captured, so the first failure has no detail. The engine behaved correctly for the
times at which it was actually checked. Fix (A-8), without changing any acceptance criterion: start Chromium once before
`t0`; a check that runs more than 1 s after its scheduled time FAILS as "ran N s late (harness)" instead of testing
another slot; capture and print the probe's stderr.

**F-08 resolved — deployment control.** The install scripts already deploy an exact commit when given its full SHA
(tested). Procedure: `rehearsal-deployment.md`. Deployments use full SHAs only; the branch head no longer determines
what runs.

**Candidate status.** ac3eb94 = 9db8b8e + CI coverage (A-6) + this audit; no runtime change (verified by diff: only
`.github/workflows/dec18-combined-operations.yml` and this document). Final candidate = ac3eb94 + A-8 (test tool only),
once CI is green on it.

**Soak thresholds:** `soak-acceptance.md` (S1–S12), with one deliberate change from the proposed envelope (S6).

| ID | Owner | Action | Done when |
|---|---|---|---|
| A-8 | Marcus Adler | F-10 harness fix in `platform/tools/timeline_check.py` (+ `console_clock.cjs` stderr) | recorded-programme-rehearsal green on 3 consecutive CI runs; a temporary 20 s delay injected before the first clock check produces an explicit "ran late" FAIL (then removed) |
| A-9 | Marcus Adler | Soak tooling gaps listed in `soak-acceptance.md` | a 30-minute dry run on a development host produces every S1–S12 measurement |
| A-10 | Marcus Adler (after 18 Dec) | Continuity page: active menu item, empty space above notes, explain that standby needs the engine reporting | — |
| A-11 | Nicolas Moreau | Collect the Director decisions below with their evidence | decisions recorded in the CLUB66 queue |

Director decisions (A-11): D-01 standby semantics; D-02 candidate approval after Sophia's review; D-03 freeze and
pinned-SHA deployment (`rehearsal-deployment.md` §5); D-04 runbook wording; D-05 current deployed revisions (P1);
D-06 written rehearsal authorization naming the SHA, including deploying it to the live portal; D-07 show-size engine
server (cost); D-08 Mixcloud in or out for 18 December; D-09 the S6 soak criterion.

## 7. Release candidate for independent review — 10 December

**Candidate: `9fb75e8dfca82b588c2056ce756075dee86bfa7e`** (branch `claude/club66-broadcast-platform-npwhhj`; contains PR #14 at ac3eb94 in full).

Changes since the accepted code 9db8b8e: engine reports its running commit and effective settings in `/state`
(`config`, with `revision.py` and tests); `timeline_check.py` harness fix (A-8, F-10); soak instrument
(`soak_check.py`, A-9); one CI workflow running every job on push and manual runs (the four per-stack workflows it
supersedes removed); release documents. No change to playout, switching, safety controls, portal or database.

| Evidence on `9fb75e8dfca82b588c2056ce756075dee86bfa7e` | Result |
|---|---|
| CI, three consecutive full runs | 48513538094, 48513572084, 48513576002: control 118 tests, portal 76 tests, recorded + timeline rehearsal ALL PASS |
| gate1, delay_check, ux_console_check, output_check (development environment) | all pass |
| A-8 guard | 20 s injected before the first clock check fails with "ran 16.4 s late (harness)" |
| Soak instrument | 30-min dry run and 4-input functional run: all S1–S12 measures produced (results in `show-server-sizing.md`) |

Corrections to earlier evidence: earlier "green" push and manual runs on this branch had skipped the portal and
rehearsal jobs (pull-request-only conditions); fixed in 853fd6f/36227ac and re-proven above.

New findings: **F-11** duplicate video timestamps in the encoded output under CPU saturation (none with headroom),
guarded on the show server by S4 and caught by S10. **F-12** engine disk 30 GB cannot hold an 8-hour archive (≈17 GB);
resize to 100 GB (`show-server-sizing.md`).

Not yet evidenced (blocking go-live, not this review): show-server sizing runs and the 8-hour soak; rehearsal R01–R12
on the deployed candidate; current deployed revisions (D-05).

## 8. Director scope changes, 10 December

**In for 18 December — speaker feed (F-13):** a dedicated high-fidelity programme audio output for CLUB66's own
speakers, independent of the public broadcast. Private (not public, not an archive). The programme sound after levelling,
before the broadcast AAC encode, served as a private passphrase-protected SRT stream to a receiver at the speakers.
Taken before the safety delay so the room hears the show in near-real time; Silence, Kill and Stop act on it at once.
Built in its own pipeline so a speaker-side network problem cannot affect the programme. Off unless configured. Room
playback to an audience falls under venue licensing (Venue addendum §08).

**Postponed until after 18 December — P-01 lossless programme record:** a lossless (FLAC) recording of the programme
sound beside the archive.

## 9. Release candidate replaced — 10 December (Director scope: speaker feed)

**Candidate: `e4073fe21567756a3a3b32401c9360fa418b8069`**, replacing 9fb75e8. Independent review restarts on this commit.

Changes since 9fb75e8: the speaker feed (F-13, ca85264; `speaker.py`, programme tap, Master Control line, server
setup `speaker-feed.sh`, `speaker_check.py` in CI, feed included in the soak); the clock probe waits for the clock to
show the schedule rather than the page 'load' event (e4073fe; CI run 48597301020 timed out on 'load' on a saturated
runner); soak tool analysis mode and full-load inputs. Playout, switching, safety delay, portal and database
unchanged apart from the speaker tap, which exists only when the feed is configured.

Defect found and fixed during F-13 testing: the hand-off to the speaker pipeline synchronised to the clock and could
stall the programme at start-up (1 of 4 delay_check runs: 8 s stall, watchdog restart). Fixed (non-blocking
hand-off); after the fix with the feed on, delay_check 5/5, gate1 2/2, speaker_check pass; with it off, gate1 and
delay_check pass.

| Evidence on `e4073fe` | Result |
|---|---|
| CI, three consecutive full runs | 48600696847, 48600704599, 48600707689: unit 118, portal 76, recorded + timeline rehearsal, speaker feed (15 checks): all pass |
| Engine checks (same engine code at ca85264) | gate1, delay_check, speaker_check, ux_console_check: pass |

## 10. Reconciliation before deployment — 10 December (raised by Marcus Adler with A-12)

1. **PR #14's head (ac3eb94) is not the release candidate.** The candidate is `e4073fe21567756a3a3b32401c9360fa418b8069`
   on `claude/club66-broadcast-platform-npwhhj`. It contains all of PR #14's head (ac3eb94 is an ancestor; 15 commits
   on top: F-01, F-06 off by default, F-10/A-8, F-13 speaker feed, revision reporting, the single CI workflow). Commits
   after it on that branch are documents and tests only; engine, portal and control code are identical to e4073fe.
   Deployment pins the full SHA, so branch heads do not affect what is deployed. Before any merge, PR #14's branch
   must be brought to e4073fe, or the PR replaced by one from the candidate's branch: a merge-path decision for Eron
   through Nicolas. Engineering does not push to Marcus's branch.
2. **The deployment procedure named an E2 server.** `rehearsal-deployment.md` P5 now specifies n2-standard-8 with the
   100 GB disk, the stop/resize/start steps, the escalation rule to n2-standard-16 and rollback, matching
   `show-server-sizing.md` and Eron's approved direction. Documentation only; the candidate is unchanged.
3. **Precursor checks that the show server cannot run** (they need a database or a browser) were run by engineering on
   a clean checkout of e4073fe, 10 December: `live_check` exit 0, `timeline_check --pilot-rehearsal` exit 0 (ALL PASS),
   `ux_console_check` exit 0 (ALL PASS). The other five (gate1, delay, output, multi-output, speaker) run on the
   rehearsal server itself in `rehearsal.sh go`, each with its exit code in the evidence summary.

## 11. C66-Q-002-REHEARSAL status — 10 December, evening

| Item | Owner | Status |
|---|---|---|
| Rollback revisions recorded (portal `42f67495…`; engine read before deploy), portal backup fresh and complete, restore test, off-server copy checked from Cloud Shell | Eron (ran) / Adrian | done |
| Engine server n2-standard-8, 100 GB disk; e4073fe deployed and verified (portal and engine; bandwidth test; fades off) | Eron (ran) / Adrian | done |
| Precursor checks on n2-standard-8 (gate1, delay, output, multi-output, speaker) | Eron (ran) | 5/5 exit 0 |
| n2-standard-8 sizing | — | 10/12: S3 genuine CPU shortfall; S10 verifier artefact (Marcus isolated it) |
| Original sizing evidence preserved and SHA-256 verified (`/var/tmp/n2-standard-8-baseline-20261210T205649Z`, 2.3 GB, screening NO_MATCHES) | Marcus | done; off-server upload outstanding |
| PR #16 S10 correction: max PTS/DTS gaps within and across segments, 1 s limit, strict ms decode, invalid timestamps never pass; 19 regression tests; rehearsal.sh evidence handling and 12/12 gate | Adrian | commit 4ee9651 on f82a9f9; awaiting push approval, then Sophia |
| F-11 (duplicate DTS under load) | Adrian | **closed**: the 30-minute dry run reanalysed with the corrected verifier gives S10 PASS (0.17 s max gap, 0.064 s boundary steps, strict decode clean). It was the same rounding artefact. |
| Reanalyse original sizing on a copy; archive evidence off-server; reconcile spend; escalate to n2-standard-16; repeat checks and sizing (12/12); soak | Eron runs `rehearsal.sh`; Adrian reviews | after Sophia's review of PR #16 |

Budget note: the projection for n2-standard-16 through the show (28 more engine hours, disk to 31 December, rehearsal
egress) is about $32 on top of what has been spent (about $2 so far, estimated): close to the $35 limit. The script
stops before escalating if the reconciled projection exceeds the budget or credit. Parking the engine server whenever it
is idle keeps the margin; it has been streaming the bandwidth test since 18:31.

## 12. Independent review status, PR #16 at 4ee9651 — Sophia Weiss, 10 December (Director-supplied)

Disposition: **HOLD**, pending the verbatim diff and exact-head CI evidence in Drive (the reviewer cannot read GitHub).
Supplied the same evening: Drive file "CLUB66 — PR 16 — 4ee9651 verbatim diff and exact-head CI evidence
(Engineering)", `137vq4c9vqSxMWxRxcIXxn87NG-EQfL1f`, 54,671 bytes, SHA-256
`09e7ff21b6f494ab8afd653bc41221d0bc489a80434463993d2e0b0e65b9e53c`. It contains the CI run
48656857660 (workflow_dispatch at 4ee9651: control-tests 137 passed, portal-regression 76 passed,
recorded-programme-rehearsal ALL PASS ×3), the exact test commands and output, the scope check (0 deployed files differ
from e4073fe), and the full unified diff f82a9f9..4ee9651.

Rulings:
- **Off-server archival: UNBLOCKED.** Per-file upload with GCS MD5 verification or a single tar with SHA-256 are both
  accepted, provided every file of `/var/tmp/n2-standard-8-baseline-20261210T205649Z` and its `SHA256SUMS`
  (`fa3a92ae…addd90`) are uploaded intact, no unredacted settings or secrets are included, verification passes, and
  the gs:// URI, byte count and manifest digest are logged in CLUB66-ENG-PR16-2026-V1. `rehearsal.sh archive`
  meets these: screening first, per-file size and MD5 verification, `SHA256SUMS` uploaded with the folder.
  Object versioning on the bucket recommended, non-blocking.
- **Budget scope: Director to confirm.** December 1–10 project gross is $11.76 ($0 net after credits). The question is
  whether the $35 cap covers spend since the 10 December authorization (engineering's reconciliation: about $2 so far,
  about $34 projected through the show on n2-standard-16) or total December gross ($11.76 + the remaining plan
  would exceed $35). Either way the engine server is parked after sizing and after the soak.
- **Gates:** PR #16 acceptance HOLD until review of the Drive evidence; n2-standard-16 resize HOLD pending archival
  confirmation, 4ee9651 clearance and the budget-scope decision; 8-hour soak and production release HOLD, unchanged.

**Director decision, 10 December (budget scope):** the infrastructure budget is **$50 per show**, counted from that
show's authorization (for 18 December: from 2026-12-10T18:18Z) through the show. Engineering's reconciliation for this
show: about $2 spent, about $34 projected through the show on n2-standard-16, so within the limit. `rehearsal.sh` keeps its
stricter $35 stop at 4ee9651 (unchanged under review); if a projection falls between $35 and $50, the operator gets a
one-line override rather than a change to the reviewed script. The engine server is still parked when idle.

## 13. PR #15 staff-coordinated artist intake — engineering review and live portal deployment, 10 December

Director instruction: review for best practice and deploy so staff can enter and manage artists who have no email.

**Review (Adrian Laurent).** Sound design; accepted.
- Identity: no invented email or verification. A blank email makes the entry staff-coordinated (Programming or
  Director role required); staff vouch for the booking, not for the artist's identity.
- Access: the artist's own pages, withdrawal, uploads and live settings exclude a staff-coordinated entry until the
  artist verifies a real email; a person typing that email into the public form only receives a verification link.
- Consent: archive and publication permission stay with the artist (off until they verify and grant it); no rights
  override; staff-attested imagery clearance is logged as before.
- Mail: nothing is sent without a recipient; an unverified staff-coordinated contact receives only a verification email.
- Audit: every staff action is written to staff_activity. Verifying later keeps a confirmed booking confirmed.
- Engine: staff-coordinated artists' stream codes are served to the engine like any registration; the staff-only
  connection settings page (Director/Programming/Broadcast roles, not cached) is how staff pass settings on.
- Defect fixed: `migrate.sh` had lost its executable flag (no functional effect; the installer calls it with bash).
- Recommendations (after the show): a one-time, expiring link for sharing connection settings instead of copying them;
  a short required note of how rights and consent were obtained off-portal.

**Verification.** Candidate `c422f45ed6b5cfe0c6e5563336464c99726c5bf8` = e4073fe + PR #15 + the flag fix; engine code
unchanged. Portal tests 80 passed locally; exact-head CI run 48671903940: all three jobs passed. Migration 023 on a
restore of the live database (fresh backup 23:26 UTC): applied, counts unchanged, re-apply safe, rollback passes with no
staff-coordinated entries and is blocked once one exists; scratch database dropped.

**Deployed 23:28 UTC** to club66-sync with the pinned procedure: revision c422f45, migration 023 applied, health 200,
public signup page 200, staff area requires sign-in, registrations unchanged (2). Rollback target e4073fe, possible only
while no staff-coordinated entry exists (see `platform/docs/staff-coordinated-intake.md`); restore point
`club66-20261210T2326Z.sql.gz`. The engine stays on e4073fe; portal and engine revisions now differ by design.

## 14. Sizing accepted on n2-custom-10-40960; 8-hour soak started — 11 December, 00:13 UTC

- Quota: Google refused CPUS_ALL_REGIONS 12 -> 24 (automated, 10 Dec 22:33 UTC); n2-standard-16 cannot start in this
  project. Director approved a 10-vCPU custom N2 (n2-custom-10-40960, 40 GB).
- n2-custom-10-40960 with the old harness (live-encoding senders): checks 5/5; sizing 11/12, S3 0.9833 (host p95 95.2 %).
  Preserved as /var/tmp/c66-sizing-10-live-senders.
- Harness corrected (Director-approved; PR #16 af0d49766088c77cc87c94c4f42198c41c63995f): synthetic artist streams are
  encoded before the run at a real artist's 2.5 Mb/s and played over SRT without re-encoding. Thresholds unchanged.
- **Sizing with the corrected harness: 12/12.** S3 1.0 (min 29.6 fps); engine CPU p95 48.0 % of 10 vCPUs, host p95
  50.0 % (was 95.2 %: the difference was the harness's own encoders); S6 trend 150 MB/h, projected 3.4 GB at 12 h of
  40 GB; S8 4.78 Mb/s, 0 overruns, 0 reconnects; S9 -36 ms; S10 max gap 0.034 s, strict decode clean.
- **8-hour soak started 2026-12-11T00:13:47Z** on n2-custom-10-40960 (tools af0d497, application e4073fe); `finish`
  after 08:53 UTC. Spend about $2.50 so far, about $27 projected through the show against the $50 per-show limit.

## 15. Independent review of the handoff and updates 1–2 — Sophia Weiss, 10 December (Director-supplied)

| Track | Revision | Disposition |
|---|---|---|
| Live portal, PR #15 | c422f45ed6b5cfe0c6e5563336464c99726c5bf8 (engine e4073fe) | **ACCEPTED** (post-deploy verification) |
| PR #16 tooling and 10-vCPU sizing | af0d49766088c77cc87c94c4f42198c41c63995f on n2-custom-10-40960 | **Sizing 12/12 and method ACCEPTED**; final tooling clearance pending exact-head CI and diff |
| 8-hour soak, 18 December go/no-go | running | in progress; public transmission held |

Conditions answered 11 December, 00:55 UTC:
- Exact-head CI for af0d497: run 48685108178 (workflow_dispatch), all three jobs passed (control-tests 137, portal
  76, rehearsal ALL PASS ×3). Verbatim diff 4ee9651..af0d497 and CI in Drive: "CLUB66 — PR 16 — af0d497 verbatim diff
  and exact-head CI evidence (Engineering)", `1Vi-6foBP41PEVt-o_rNdXC87LsjNz9c3`, SHA-256 `9704f0be…ab146`.
- S6 watch (profiling trigger above 100 MB/h): the soak's RSS rose 1,054 -> 1,657 MB in the 30-minute warm-up; the trend
  since then is 87 MB/h (11 minutes of data at 00:55 UTC). The 8-hour verdict decides; above 100 MB/h, a heap profile is
  captured before go/no-go.
- Off-server archive of c66-sizing-10-live-senders, the 12/12 sizing bundle and the soak bundle: done by `finish`.
- Open for Marcus: append the 41fcaf59..c422f45 diff to CLUB66-ENG-PR15-2026-V1, noting that an e4073fe smoke test
  against a rolled-back scratch database was not separately run.

## 16. Director decisions D-01–D-09 and show parameters — Eron Surdam, 11 December (recorded by engineering)

| # | Decision |
|---|---|
| D-01 | Standby: the primary keeps running off air (wall-clock schedule); the operator re-cues a set to resume where it left off. |
| D-02 | Release candidate e4073fe (engine); portal c422f45 (e4073fe + PR #15, Sophia accepted). |
| D-03 | Exact reviewed SHA, then freeze after the final rehearsal. Exception: design and UX fixes the Director approves (each reviewed by Sophia before deployment). |
| D-04 | Runbook loss fallback "about 5 s" kept. **Picture fades ON for the show**: engineering fixes F-06 (about 0.3 s of the previous source visible), then a new engine candidate is re-tested (precursor checks including delay_check, 30-minute sizing) and reviewed before deployment, under D-03's exception. |
| D-05 | Deployed revisions recorded (P1): portal 42f67495…, engine 54ee1f91… before the rehearsal. |
| D-06 | Rehearsal deployment authorized (10 Dec), including the live portal. |
| D-07 | Engine server n2-custom-10-40960 with 100 GB disk; budget $50 per show from that show's authorization. |
| D-08 | **Mixcloud live alongside Twitch.** Requires: Mixcloud stream address stored in Secret Manager (`add-destination.sh`, entered by Eron in Cloud Shell, never in chat), SECOND_DESTINATION=mixcloud, a rehearsal test, and rights clearance for both platforms. It starts switched off; an operator turns it on. |
| D-09 | S6 approved: RSS trend ≤ 250 MB/h after warm-up and ≤ 50 % of RAM projected to 12 h; a memory profile if above 100 MB/h. |

Show parameters: start 19:00 PST 18 December (03:00 UTC 19 December), about 8 hours; safety delay 15 s; engine server
started about 2 hours before doors and parked after the show.
Still needed: the four named roles (Programming Lead, Broadcast Operator, Visuals Lead, Independent Emergency Backup);
the speakers' public IP for the private speaker feed; Mixcloud's stream address (stored by Eron).

**Show roles (Director, 11 December).** One person runs the show: **Eron Surdam** holds Programming Lead, Broadcast
Operator and Visuals Lead, with Master Control also open on a phone so Stop is always within reach.
**Technical backup: Adrian Laurent (engineering)**, through this engineering session with the Director's Mac linked:
continuous engine monitoring (output, frame rate, dead air, input loss, destination disconnects, server load), a
periodic output-frame check, immediate alerts to the Director, and Stop / Kill / Dump / standby / reconnect **on the
Director's instruction**. Limits stated to the Director: response in about a minute, not seconds; no audio or real-time
content judgement; blind if the Mac or session drops.
**Pending review (Sophia Weiss):** a proposed rule that engineering may press Stop without instruction for a clear
technical emergency (black or frozen output, or the wrong source stuck on air) when the Director has not answered
for 2 minutes; never for content. Until approved, engineering takes no broadcast action without the Director.
The show-night monitoring script is built and practised in the rehearsal.

**Speaker feed access (Director, 11 December).** The room's device and its address are not known yet. The feed is
therefore passphrase-only (AES-128, random passphrase in Secret Manager, given to the Director privately) instead of
locked to one IP, and its port is open only during show hours (opened about 2 hours before doors, closed after). Any
player that speaks SRT works (VLC on a computer or phone). The device is chosen and tested in rehearsal step R01.
`speaker-feed.sh` needs an option for this (firewall source 0.0.0.0/0, plus open/close commands); built before the
rehearsal.

**Visuals for 18 December (Director, 11 December).** Visual synthesis (C66-Q-003: SIGNAL/GLYPH Stage A/B, Lab 003,
and the media-library-first pivot with textmode.js / ossia score) is **deferred until after the show**: its gates
(dedicated GPU workstation, licence and package clearance, 1080p performance, encoded flash analysis, Stage C) cannot
close in time, and the addendum's own fallback applies. For the show the Director provides a few original ~15-second
loops (MP4 H.264, 1920×1080, 30 fps, seamless). Engineering ingests each into the existing visual library: checksum,
the automatic photosensitivity measurement (a failing clip is never played), credit and rights block, a show
collection, and the engine's library on the server. Content, not code: outside the D-03 freeze; shown in the rehearsal.

## 17. Rehearsal scheduled; show input; overnight park — 11 December

- **Production-equivalent rehearsal: Thursday 11 December, 13:00 PST (21:00 UTC)**, Eron at Master Control, Adrian on
  the technical watch. Engine: the fade/slate/loop candidate if Sophia clears it and it passes the engine checks and a
  30-minute sizing run in the morning; otherwise e4073fe, with a short follow-up for fades and the new graphics.
- **Show input (Director):** most or all artists send pre-recorded MP3 sets. Verified on the engine: recorded_check with
  an MP3 (320 kb/s) in place of the WAV, 13/13 PASS (sound-only set plays with the visuals as the picture, loudness
  levelled, plays once, kill/cue/retake behave). At a set's end the sound falls back to silence while the picture
  stays: the running order or the operator takes the next set (dead-air alert after 30 s). Portal upload checks
  already enforce MP3 ≥ 256 kb/s. Live SRT inputs remain available for any live artist.
- **Overnight:** the engine server powers itself off after the soak's `finished` marker (systemd-run unit
  c66-park-after-soak); results stay on its disk; `finish` runs in the morning (server started first).

## 18. F-06 picture fades fixed; review package to Sophia — 11 December, 03:05 UTC

Root cause found in four stages (in-flight frames; old buffer at the selector output; undefined opacity-curve spans;
videorate repeating the old frame). Final engine change (e7e5a98 + test 72ef007): fade-in from the new source's
first frame on its own selector input, curve always defined, 0.5 s settle; each change is a ~1.1 s dip to black.
delay_check with fades on: 10/10 PASS (one red run each, 1.0–1.1 s), fades off PASS. The delay_check length bound
now allows for the dip when fades are on; the strict one-run rule is unchanged. Fades stay OFF by default.
Review package (diffs, full test history including failures, assets): Drive "CLUB66 — Review package for Sophia:
picture fades (F-06), fallback slate, rotating standby loop", `1Cfhz5AHeLds7PSZKNWhEZZrFB-4OR4uC`. Show-night run
sheet (draft): Drive `1PySqsTTLG3QycfhVePXSPcQwS89t2HaDL-HbF87-1rc`, repo `show-night-run-sheet.md`.
Next on the exact candidate SHA: engine precursor checks and a 30-minute sizing run on the server (morning of 11 Dec).

## 19. Sophia Weiss review of the F-06 package — REVISE (minor), corrections made — 11 December

Disposition on 0040354: engine fix REVISE (two concurrency races), delay_check ACCEPT with a one-line tightening,
assets ACCEPT. Corrections in **ad8636861ba645a17fbc5f95b181f4f7a09790d0**:
- every opacity-curve change under `_fade_lock` (an emergency cut can no longer receive a concurrent fade-in);
- the first-frame probe acts only for the source currently being faded to (pad name check);
- delay_check upper bound `nominal + 0.6`.
Evidence at ad86368: exact-head CI run 48703234489 success (push); locally, delay_check with fades on 10/10 PASS
(one red run, 1.0–1.1 s each), fades off PASS (2.4 s); gate1, output_check (14), multi_output_check (21) and
speaker_check ×2 (16 each) with fades on: PASS.
Remaining before the rehearsal (Sophia's condition): on the 10-vCPU server with CLUB66_FADE_MS=600 at this exact SHA,
the precursor checks (delay, gate1, speaker, output, multi-output) and the 30-minute sizing run, 12/12. Otherwise the
rehearsal runs on e4073fe and the fade candidate follows.

**Sophia Weiss, 11 December (inspected in Drive):** F-06 corrections at ad8636861ba645a17fbc5f95b181f4f7a09790d0
**ACCEPTED — cleared for server checks and the 13:00 PST rehearsal**, subject to the server precursor checks (delay,
gate1, speaker, output, multi-output) and the 30-minute 12/12 sizing run on the 10-vCPU server at this SHA with
CLUB66_FADE_MS=600. Otherwise rehearse on e4073fe and roll ad86368 in afterwards. Production remains held pending the
8-hour soak sign-off, R01–R12, D-01–D-09 closure and the Director's go/no-go.

## 20. PR #16 merged; rehearsal candidate e66ae4c — 11 December, 03:30 UTC

Director approved merging PR #16 (rehearsal tooling) into the development branch: merge fd0c602. Candidate for the
rehearsal: **e66ae4c6ccf9703d7c465f5da30a4f0c0b109669** = engine, portal, database and control code identical to
ad86368 (Sophia-accepted F-06 corrections; portal as deployed at c422f45) + PR #16 tooling (Sophia-reviewed) +
rehearsal.sh CANDIDATE / FADE_MS / SECOND_DEST variables and a `new-candidate` command (earlier results kept under a
suffix; nothing deleted). Verified: 0 deployed-path files differ from ad86368. Simulated run (mock gcloud):
new-candidate then go deployed the candidate, verified fade 600 ms and Mixcloud set (off), repeated the 5 precursor
checks on n2-custom-10-40960 and the 30-minute sizing (12/12 required).
Morning sequence (Mac-linked engineering session, Cloud Shell): start the engine server; `finish` (soak verdicts,
archive, spend); then `CANDIDATE=e66ae4c… FADE_MS=600 SECOND_DEST=mixcloud rehearsal.sh new-candidate` and `go`.

## 21. S6 watch item: memory profile during the soak — 11 December, 03:45 UTC

At 3.3 h the soak was clean (fps min 29.6, 100 % ≥ 29; 0 reconnects; 0 refusals; no events) but the RSS trend
after warm-up had risen to 214 MB/h (87 MB/h at 0.7 h): under S6's 250 MB/h, above the 100 MB/h profiling trigger.
Read-only profile (engine-memory-profile.sh, 9 min, soak engine): +110 MB/h, of which native heap +65 MB/h and
anonymous mappings (malloc arenas, GStreamer buffers) +45 MB/h; libraries, stacks and threads (348) flat.
Code review: every Python-side history is bounded (audit 500, visual log 40, preview ring, delay queues pruned,
replaced spans 20, loudness deques, visuals history 50); no unbounded growth found. Working assessment: allocator
retention/fragmentation under GStreamer buffer churn, not a Python leak; to be confirmed by the 8-hour slope.
At the current rate the engine would hold about 4 GB after 12 h of 40 GB RAM (S6's 50 % limit is 20 GB).
If the final S6 trend exceeds the limit or keeps rising: test MALLOC_ARENA_MAX=2 / malloc trim in start-engine
(post-soak, separate review), and restart the engine before doors on show day as an operational mitigation.

**Correction to §21 (same night):** the allocator setting suggested there is already in place. Commit a8a7d96
runs the engine with `MALLOC_ARENA_MAX=2` (in club66-engine.service, and in the soak harness so the soak is
show-equivalent): that cut growth from about +1.3 GB/h to the remaining activity-linked native growth of about
190 MB/h recorded in c773730 as low risk for one show, to be confirmed by the 8-hour soak. Tonight's 110–214 MB/h is
that known residual. If the 8-hour S6 trend still exceeds the 100 MB/h trigger: the show-day mitigation is a planned
engine restart about an hour before doors (resets memory, ~20 s); further allocator work (malloc trim threshold or an
alternative allocator) is post-show.

## 22. Sophia Weiss rulings on Engineering Updates 3 and 4 — 11 December (before the 13:00 PST rehearsal)

**Rehearsal tools.**
- `test-artist.py` (ad73c09): CLEARED for rehearsal. In R09 closeout, remove the private SRT address file. The rehearsal event is never published.
- `rehearsal-faults.sh` (a61917c): CLEARED WITH CONDITIONS.
  1. At 12:30 setup, with TWITCH_BANDWIDTH_TEST=1 verified, run a live smoke check on the real engine server: `status`, then `portal-off 15`. Confirm the automatic restore fires, and that SSH and management traffic are untouched.
  2. After R08 and after R11, record `status` showing zero `c66-rehearsal` rules and zero pending restore timers in the evidence bundle.
  3. Never use it on show night. The script itself refuses to run once TWITCH_BANDWIDTH_TEST=0.
- Test sets A and B: cleared for rehearsal.
- Chromatic Signal: results noted. Using it on air on 18 December needs a short on-air load spell on the server first.

**Autonomous-Stop rule: HOLD.** For the rehearsal, engineering alerts only and acts only on the Director's word. Before 18 December, a written rule goes to Sophia for review and to the Director for sign-off. Drafted in `autonomous-stop-rule.md`. It must cover:
- objective, exhaustive triggers;
- an unreachability threshold and an audit trail;
- no autonomous Resume or Take.

**§22 deviation (open-source visual tools on the Director's Mac and engineering machine, with his promo footage):** WAIVED for offline show-library clips only, on three conditions:
1. The waiver does not clear any of these tools to run live on the engine server.
2. Every admitted clip goes through `load-loops.sh`, which re-runs server-side photosafe and records provenance.
3. The unsoftened promo master (4.19 flashes/s) stays out of the library. Only the 10-frame softened base (1.5 flashes/s) and its compliant derivatives may be loaded.

**Admission by tool:**

| Tool / clips | Ruling | Notes |
|---|---|---|
| textmode.js and filters | CLEARED | Font confirmed as the bundled default UrsaFont, CC0 per the package README. The render page sets no font, and its CSP blocks external fonts. |
| VIDVOX ISF via interactive-shader-format 2.8.1: fringe, mirror, slide | CLEARED | |
| frei0r: vertigo, baltan | CLEARED | GPL places no obligation on the rendered output. |
| Fosfora flowing loops: Aurora, Drift, Cymatics, Murmur, Genesis, Lumen | CLEARED | Accretion and Symbiosis were rendered after Update 4 and are not cleared until reviewed. |
| Fosfora phase-locked HUD loops: Astrolabe, Bezel, Fenestra, Reticle, Tessera | HELD | Unless the Director explicitly overrides. |
| projectM presets | HOLD, DO NOT LOAD | Evaluation only, on the engineering machine. |
| ISF Bad TV and Broken LCD | HOLD (unchanged) | |

**Credits.** No on-screen credits; the licence notices live in the `platform/visuals/*_offline/` READMEs. An optional description or archive colophon is the Director's call, for example: "Visual tooling: Fosfora, textmode.js, VIDVOX ISF, frei0r".

## 23. Sophia Weiss: §22 application confirmed; show-night action rule v2 CLEARED WITH CONDITIONS — 11 December

**§22 application.** CONFIRMED (dcd9335, a5852d8), covering:
- the rehearsal controls and R09 clean-up;
- the UrsaFont (CC0) confirmation;
- the show-library admissions.

**Action rule.** The Director redirected it (v2): a content emergency means Kill + Dump at once; technical trouble means keeping the programme running, never Stop. Waits: none for Reconnect or service start; 30 s for the standby loop or safe sound.

Sophia cleared the three Section B departures from "no autonomous Resume or Take":
- Reconnect;
- the standby loop;
- safe sound.

Resume and any take of an artist stay Director-only. Her three conditions are folded into v3 (`autonomous-stop-rule.md`):
1. No frame or screenshot is ever saved, stored or sent for a content emergency. The record is text only.
2. Section B never acts in Stop state, or against an intentional Director Kill, Stop or End screen.
3. One attempt only, then alert and stop.

Her non-blocking notes are also folded in:
- the detection-window caveat;
- the tidy-up;
- the sign-off line.

Director, same night: a live-artist strobe hazard is NOT added as a Section A trigger; engineering alerts and the Director decides. The rule is complete and awaits his signature.

**Status.** Not in force until the Director signs. Until then: alert only, and act only on the Director's word.

**Signed.** The Director signed the action rule v3 in the engineering chat ("signed, go ahead") at 2026-12-11T06:59Z. It is in force for the 18 December show only. The rehearsal posture is unchanged: alert only, and act on his word.

## 24. 8-hour soak result: NOT ACCEPTED (11/12), S9 BLOCKED, programme picture found frozen — 11 December

Engineering: Adrian Laurent. Source: `finish` 2026-12-11T08:44:18Z (tools af0d497, application e4073fe,
n2-custom-10-40960); evidence `gs://club66-broadcast-28540-archive/rehearsal-evidence/c66-soak` (23/23 files, size
and MD5 verified, credential screening NO_MATCHES); server parked 08:53Z.

| Criterion | Result | Value |
|---|---|---|
| S1 alive, no restart | PASS | no events |
| S2 refusals | PASS | none |
| S3 fps | PASS | 100 % ≥ 29 fps, min 29.6 |
| S4 CPU | PASS | engine p95 45.8 % of 10 vCPUs |
| S5 memory | PASS | peak 10.9 % |
| S6 RSS trend | PASS | 218 MB/h, 3,277 MB at end, projected 12 h 4,151 MB of 40,103 |
| S7 files/threads | PASS | 226→225, 349→348 |
| S8 output | PASS | 4.78 Mb/s every hour, backlog 0, 0 overruns, 0 reconnects |
| **S9 A/V offset** | **BLOCKED** | no flash/beep pairs in 6 of 8 segments |
| S10 timestamps/decode | PASS | 8 segments, max gap 0.051 s, across 0.033 s, strict decode clean |
| S11 storage | PASS | 50.9 % free |
| S12 settings unchanged | PASS | same revision and settings at start and end |

Spend (estimate from the audit log and list prices): 10.89 USD since authorization; projected 35.40 USD against the
50 USD budget; credit 288.64 USD covers it. The Billing console is authoritative and lags up to a day.

**Finding E-1 (open, potentially show-critical): the programme picture stops following takes.**
- Per segment, S9 pairs found in the first 600 s: seg000 17, seg002 2, every other segment 0.
- A full-hour re-measurement (same detection code, `SOAK_AV_WINDOW_S=3600`, streamed from the archive) found:
  - **seg000:** 30 pairs, median −23 ms, range −35 to +59 ms. Sync was within the limit while the picture moved. The
    last flash was at 31 min.
  - **seg004:** 0 flashes and 302 beeps in the whole hour.
- The recording shows the picture stuck while the log records the takes:
  - **Hour 4:** the intermission slate for at least 200 s, with "NOW PLAYING" cards composited over it. `apply()`
    never shows cards on `station:` buses, so the engine's state was not the slate.
  - **Hour 5:** the recorded test set's green frame (a frozen frame: no flashes) for the whole hour.
  - The station loop, visuals and live artist were taken every 3 min and never appeared. Cards and sound kept
    following the commands.
- Why S3/S8/S10 passed: they measure output frames and timing. The compositor kept producing 30 fps from the last
  frame of the stalled layer, so a frozen picture is invisible to every current criterion.
- **Reproduced** locally on e4073fe with the soak's own command cycle. Measured in the recorded output, the delay from
  a take to the picture changing grew from 0 s to about 9 s in 9 minutes (about 1 s per minute of uptime). Sound and
  cards followed at once.
- **Cause (found 11 December, by a timestamp probe on the compositor input):**
  - The programme's `input-selector` passes on a new segment at every switch.
  - The `videorate` after it (default `skip-to-first=false`) then generated duplicate frames for the whole gap back
    to the segment start before the new source's first frame: at 6 min uptime, 351 s of duplicates per switch.
  - The compositor had to work through that backlog, showing the previous picture, so the time a new picture took to
    appear grew with uptime. Hours in, the picture never caught up.
  - The fade code in e66ae4c (F-06) already worked around "videorate's repeats" without finding their cause.
- **Affects the rehearsal candidate e66ae4c** (same line).
- **Fix (branch):** `videorate skip-to-first=true` after the selector, a one-line change. Results:
  - Probe: frames reach the compositor within 40 ms of the clock after every switch (120/120 samples over 6 min of
    takes every 3 s).
  - Regression test `tests/test_picture_follows_take.py`: fails on the old line, passes on the fix.
  - Platform tests: 164 passed.
  - `recorded_check` and `delay_check` (fade 600) PASS; `gate1_check` (fade 0) PASS.
  - `gate1_check` with fade 600 fails on the old code too: it was never built for fades. Noted; not caused by the fix.
- **Development-host check of the fixed branch (ceb1f0f + fix), 8-minute soak, 4 vCPU container:**
  - S9 PASS in both segments (11 pairs each, −70 and −43 ms).
  - S13 PASS (max lag 0.075 s over 48 samples).
  - S1–S5, S7, S8, S10 and S12 PASS.
  - S6 and S11 fail as expected on a small container: an 8-minute run's RSS trend is all warm-up, and the container
    disk is small. Not evidence for the show server.
- **Detection added:**
  - The engine reports `programme.picture_lag_s`.
  - New soak criterion S13 (lag ≤ 0.5 s in every sample).
  - `rehearsal.sh` now requires 13/13.
- **Still required before any public use:**
  1. A new candidate with the fix (merge needs the Director's authorization).
  2. Sophia's review.
  3. Sizing and an 8-hour soak at 13/13.
- No change to the show server until then.
- **Rehearsal on e66ae4c (internal test only):**
  - Its picture lag grows by about 1 s per minute of engine uptime: takes show about 30 s late after 30 minutes.
  - A restart resets it.
  - Picture-timing items (R-series switching, fades) are not representative on e66ae4c.

**Errors met on the way to this soak (all logged in `~/c66-rehearsal.log`, recorded here in full):**

| # | When (UTC) | Error | Cause | Resolution |
|---|---|---|---|---|
| E-2 | 10 Dec 18:22 | `go` STOP: credit 288.64 USD "does not cover" 19.43 USD | credit entered as "applies to Compute Engine: no" | re-entered from the Billing page (applies: yes) |
| E-3 | 10 Dec 18:22 | `go` STOP: cannot read the portal revision | rehearsal.sh read server revisions without root | fixed in 21f216f (reads as root, shows the error) |
| E-4 | 10 Dec 18:24 | `go` STOP: backup or restore test failed | rehearsal.sh sourced sync.env to read the backup bucket | fixed in 4f5c9b8 |
| E-5 | 10 Dec 18:28 | backup off-server copy MISSING: HTTP 403, `club66-sync` service account lacks `storage.objects.get` on the backups bucket | the portal account is write-only on the bucket (by design) | check moved to Cloud Shell (78d7065); copy verified |
| E-6 | 10 Dec 19:19 | n2-standard-8 sizing 10/12: S3 CPU shortfall, S10 decode false | CPU; S10 a verifier artefact (§13) | reanalysis; escalation (§13–14) |
| E-7 | 10 Dec 23:19 | n2-custom-10-40960 sizing 11/12, S3 0.9833 | the harness encoded four live senders on the server | prepared senders (af0d497); 12/12 (§14) |
| E-8 | 11 Dec 08:18 | `finish` run before the soak ended | operator timing (engineering) | "still running"; the server parked itself at the end; `finish` repeated 08:44 |
| E-9 | 11 Dec 08:44 | S9 BLOCKED | E-1: videorate backlog after each switch | fixed on the branch; new candidate, review and soak pending |

## 25. Rehearsal candidate 157fbc2: E-1 fix and TWO YEARS station screens — 11 December

Director (11 December): "fix everything before today's rehearsal." Engineering: Adrian Laurent.

**Candidate 157fbc294138c7235412292fbcfce5d56bfcdbab**: two commits on e66ae4c, merged into the branch so it can be
fetched. Nothing else from the branch: no 2.0 cards, no card motion, no Up next, no card repeat.

| Commit | What | Why |
|---|---|---|
| 125aee2 | `videorate skip-to-first=true` after the programme source switch; `programme.picture_lag_s`; soak S13; `rehearsal.sh` 13/13; `tests/test_picture_follows_take.py` | E-1: picture lag grew with uptime and froze the picture (§24) |
| 157fbc2 | Station screens rebuilt from event 2026-12-18 (TWO YEARS, 18.12.2026 — 19:00 PT) in the Director-approved flyer design; default card line `club66.tv` | e66ae4c's screens and default card line said "FRIDAY SESSIONS". Separate commit so it can be dropped without touching the fix |

**Change made while checking:** the engine draws "Next set" bottom left over Starting soon, and it covered the date
line. The Starting soon line now sits bottom right; End and Intermission are unchanged. The Director has not seen
this placement yet.

**Verification on 157fbc2 (development host, 4 vCPU):**
- Platform tests: 138 passed.
- Precursor checks as the server runs them (fade 0): gate1, delay, output, multi_output, speaker all exit 0. Also
  delay and recorded-set at fade 600: exit 0.
- Flash safety (photosafe): starting 0.0, loop 0.14, end 0.0 flashes/s (limit < 3). Formats as before (1920×1080,
  30 fps, H.264 + AAC).
- 10-minute soak, S1–S13:
  - S13 PASS (max 0.08 s, 60 samples).
  - S9 PASS in both segments (14 and 12 pairs, −67 / −62 ms).
  - S1–S3, S5, S7, S8, S10, S12 PASS.
  - S4 (77.5 % of 4 vCPU), S6 (warm-up trend) and S11 (container disk) fail on this small host. The show server's
    sizing run is the measurement: e4073fe used 45–48 % of 10 vCPUs.

**Still needed before the rehearsal counts:**
1. Sophia's review (E-1 package sent; this candidate to follow).
2. On the server: `new-candidate` then `go` with this SHA. Precursor checks and 30-minute sizing must reach 13/13.
3. The 8-hour soak (13/13) tonight, before any public use.

**Operator note:** if the server's `/etc/club66/engine.env` sets `CLUB66_CARD_SUB`, it overrides the new default. The
settings step will show it; it must not say FRIDAY SESSIONS.

## 26. Sophia Weiss review of E-1 and the candidate plan — 11 December (before 13:00 PST)

Reviewed engineering's E-1 message (§24). Her review predates the follow-up describing 157fbc2.

**E-1 rulings:**
- **Root cause:** accepted.
- **Fix (`skip-to-first=true`):** accepted, with one verification point. e66ae4c's F-06 fade code (fade 600) worked
  around videorate's duplicates, so clean transitions (no hitch, double fade or frame drop) must be verified in the
  30-minute sizing run and in live operator switching at 13:00.
- **Evidence:** sufficient for candidate promotion, not for show-server acceptance. The 8-minute development-host
  soak is development verification only.
- **gate1_check at fade 600:** a non-blocking, pre-existing tooling limitation. Leave it untouched through the
  18 December freeze and keep it documented here.
- **S13 and `programme.picture_lag_s`:** accepted.
- **Added on her request:** a preflight in `rehearsal.sh` before checks, sizing and soak. It stops if any engine,
  probe, check, soak, gst-launch or SRT ffmpeg process remains after the engine service stops. Tested both ways.

**Candidate and rehearsal:**
- **Scope:** fix-only recommended (e66ae4c + E-1 fix + gauge + S13 + test), with zero design changes.
  - Engineering's candidate 157fbc2 also carries the TWO YEARS station screens and the neutral card line, built at
    the Director's instruction "fix everything before today's rehearsal".
  - The fix-only commit is 125aee2.
  - **Director's choice pending.**
- **Do not rehearse on unpatched e66ae4c** unless the merge is blocked.
- **Sequence:**
  1. Deploy.
  2. Verify a clean process table.
  3. 30-minute sizing (13/13) before the 12:30 PST smoke checks.
  4. Keep the smoke-check and post-fault posture.
  5. 13:00 rehearsal on the same commit.
  6. 8-hour soak (13/13) tonight on the same commit.
- **Budget:** before tonight's soak, confirm sizing + rehearsal + 8-hour soak stay within 50 USD; if not, flag the
  delta to the Director first.
- **Rehearsal credit: provisional, on three conditions:**
  1. Written Director authorization recorded before merge and deploy.
  2. Tonight's soak passes 13/13 on the exact same commit.
  3. No S9 or S13 regressions in the rehearsal, including live switching at fade 600.

  If the soak fails or needs a code change, operational items (intake, cues, Master Control workflows) keep credit;
  stability and switching sign-off move to the next commit.

**Director authorization, as recorded:** "fix everything before today's rehearsal" (11 December, written, in the
engineering session). Engineering acted on it: candidate 157fbc2 built, merged into the branch, and `go` started on
the rehearsal server at 16:11Z (bandwidth test; second destination off). Explicit confirmation of the candidate scope
is requested of the Director (see above).

**Design rulings (post-freeze; nothing in the candidate):**
- **Glass:** NOT APPROVED under DD §05 and the shadowless, borderless brand grammar. Hold or drop unless the Director
  grants a written exception.
- **Line without halo:** aligned for post-freeze review.
- **Line scrim 180:** rejected as a default (8/28 below 4.5:1, DD §08).
- **Card motion:** held for post-freeze review. The cuts in protective states and `--card-motion-ms 0` satisfy DD §08.

**Director authorization (11 December, written, engineering session), verbatim:** "I APPROVE THE PACKAGE. I OK WITH
DESIGN CHAGES ITS FOR YOUR TWO AND THE TEA TO REVIEW TODAY"

- Recorded as authorization of candidate **157fbc294138c7235412292fbcfce5d56bfcdbab** (E-1 fix and TWO YEARS
  station screens / neutral card line) for the merge already made, the deploy, the 13:00 rehearsal and tonight's
  8-hour soak, all on that exact commit.
- This is the Director's choice over Sophia's fix-only recommendation. The design content (station screens, Starting
  soon date line bottom right, card line) is reviewed today by engineering and the team (Sophia).

## 27. Sophia Weiss: design clearance for candidate 157fbc2 — 11 December

She logged the Director's authorization (§26) and pinned candidate 157fbc294138c7235412292fbcfce5d56bfcdbab.

| Item | Ruling |
|---|---|
| TWO YEARS station screens | **Cleared for today's run.** Built from the approved flyer and the event record; photosafe 0.0 / 0.14 / 0.0 |
| Default card line `club66.tv` | **Cleared.** Removes the stale "Club66 · Friday Sessions" series copy |
| Starting soon date line, bottom right | **Cleared; verify on air.** Confirm in sizing or at 13:00 that it stays inside 16:9 title-safe and collides with no other corner element |
| Scope boundary | **Confirmed.** 2.0 cards, card motion, Up next, card repeat and Glass stay out of this candidate |

The preflight process-table check and the manual check of the active run are noted. All earlier conditions (§26) hold
on 157fbc2.

**Engineering measurement for the date-line check (built asset):**
- The line spans x 1272–1822, y 911–950. Title-safe (90 %) is x 96–1824, y 54–1026: inside, with 2 px to spare on
  the right.
- The CLUB66 corner logo (x 1784–1884, y 945–1052) would graze the line's end, but the engine hides every graphic on
  `station:` buses (`over_programme`). The candidate's code is unchanged in this respect.
- To be confirmed on a frame from the server output.

**Server status:** 157fbc2 deployed; portal and engine verified on it (fade 600 ms, delay 15 s, bandwidth test, 30 fps,
second destination off). Precursor checks started 16:12Z; the 30-minute sizing follows.

**Status owed to Sophia after sizing:**
1. Sizing result (13/13) and peak `programme.picture_lag_s`.
2. Visual sign-off on the fade-600 transitions and on the Starting soon / `club66.tv` framing.
3. Spend projection against the 50 USD ceiling before tonight's 8-hour soak.

## 28. Marcus Adler reconciliation (§§24–27) — discrepancies and engineering answers — 11 December

Marcus recorded the disposition in Drive: Engineering Evidence & Review Record §§17–18 and the Independent Project
Assignment Queue. Public transmission is held.

**His chronology note is accepted as fact:** the Director's explicit authorization of candidate 157fbc2 (§26) is
recorded after the merge (f7d67a1) and the start of `go` (16:11Z). Engineering acted on the earlier written
instruction "fix everything before today's rehearsal".

| # | Discrepancy (Marcus) | Answer |
|---|---|---|
| 1 | Sizing forces fades off (S12), so fade 600 is not tested by it | **Confirmed.** New `platform/infra/gcp/fade-evidence.py` drives takes on the running engine service at its configured fade (rehearsal only; refuses outside bandwidth-test mode). It records per take the brightness about every 0.1 s (exactly one fade through black), `picture_lag_s` and fps, plus station-screen stills. Local run on 157fbc2's engine at fade 600: 7/7 takes, one dip each (≈ 0.6 s black), lag 0.04–0.07 s, 30 fps. To run on the show server after sizing and before 12:30 PST; Eron's live switching at 13:00 is the second half. |
| 2 | The preflight is not in 157fbc2's tooling | **Confirmed.** The tools used today are 157fbc2's own (the running `go`, started before the preflight existed); its process table was checked by hand. From tonight the tools revision is **f85a0c0312deb4f37bf40c7bb5b55791920f4228**: 157fbc2 plus tools only, with the engine code verified identical to 157fbc2. The candidate (application) SHA stays 157fbc2. |
| 3 | A repeat soak could be skipped by the old finished marker | **Confirmed, a real defect.** The e4073fe soak's `finished` marker would have made tonight's `go` report "already finished" and start nothing, and the archive path would have pointed at the old soak's. Fixed in f85a0c0: one soak per candidate (job `soak-<sha7>`, folder `/var/tmp/c66-soak-157fbc2`, archive `rehearsal-evidence/c66-soak-157fbc2`). The original soak (server folder `/var/tmp/c66-soak`, archive `rehearsal-evidence/c66-soak`) is untouched. The archive also uploads with `--no-clobber`. Side effect: today's running `go` (old tools) will not start a soak after sizing, so the server stays free for the rehearsal. |
| 4 | S13 ignored samples without a measurement | **Confirmed.** Fixed in f85a0c0: S13 counts missing samples and fails on any. Re-scored on the saved 10-minute run: 60 samples, 0 missing, max 0.08 s. |
| 5 | No exact-head CI for 157fbc2 | **Confirmed, and CI was red.** `control-tests` had failed on every branch head since GStreamer pipeline tests arrived (37121b6 onward): the runner had no GStreamer, so the tests errored at collection. It passed on e66ae4c. Fixed in f85a0c0: GStreamer and the system Python installed in the job. The branch head e66e316 now passes `control-tests` and `portal-regression`. Exact-head CI on 157fbc2 / f85a0c0 needs a git ref at that commit (CI runs on branch pushes). Pushing one needs the Director's permission. |

**Spend projection (engineering estimate, list prices):**
- About 22 USD by the end of tonight's soak, from 10.89 spent and about 18 more server hours.
- About 38 USD through the show (show 10 h, 4 h margin, disk to 31 December).
- Both against the 50 USD ceiling. `rehearsal.sh spend` is to be run before the soak; the Billing console is
  authoritative.

## 29. Exact-head CI for candidate 157fbc2 and tools f85a0c0 — 11 December

**Director's approval (written):** "Approved. Push the necessary Git refs for exact-head CI verification of 157fbc2 and
f85a0c0. Preserve the approved application revision, existing rehearsal schedule and all production release gates."

**Refs pushed (CI only; no PR, no merge, nothing deployed):**
- `rc/157fbc2` → 157fbc294138c7235412292fbcfce5d56bfcdbab
- `rc/157fbc2-tools-f85a0c0` → f85a0c0312deb4f37bf40c7bb5b55791920f4228

**Results.** The workflow `dec18-combined-operations` was dispatched by hand: its push trigger covers only the working
branch.

| Commit | Run | portal-regression | recorded-programme-rehearsal | control-tests |
|---|---|---|---|---|
| f85a0c0 (157fbc2 engine code, fixed CI) | 48826064140 | success | success | **success**: GStreamer 1.24.2, 138 passed |
| 157fbc2 (the candidate as pinned) | 48826148214 | success | success | **failure**: `Namespace Gst not available` while collecting `tests/test_picture_follows_take.py`. The runner had no GStreamer (§28 item 5); no test failed |

**Reading:**
- 157fbc2's own workflow cannot run its new pipeline test. f85a0c0 has the identical engine code and the fixed
  workflow, and passes every job.
- Exact-head evidence for the deployed application code: f85a0c0 green, plus 157fbc2's portal and recorded-programme
  jobs green.
- The application revision stays 157fbc2. The rehearsal schedule and every release gate are unchanged.

## 30. Incident E-10: replayed launch interrupted sizing; portal restart caused the Director's 502 — 11 December

**What happened:**
- **16:10Z** Engineering launched one command on the Director's Mac:
  `gcloud cloud-shell ssh --command='… start server; rehearsal.sh new-candidate; rehearsal.sh go'`.
  - The first run went as planned: new-candidate 16:11:00Z, go 16:11:04Z, checks 5/5, sizing started 16:16:40Z.
- **16:39:38Z** gcloud opened a new connection to Cloud Shell and **re-executed the whole command**:
  - new-candidate again at 16:39:49Z, then go again at 16:40:00Z.
  - Engineering did not intend this; the replay is consistent with gcloud reconnecting.
- **Effects of the replay:**
  1. new-candidate renamed the running sizing folder (to `c66-sizing-10-at-157fbc2`) and cleared the step state.
     The first sizing failed at 16:40:14Z, 23 of 30 minutes in (`statvfs … No such file or directory`).
  2. The replayed go re-installed the portal on the same revision (157fbc2; reflog 16:40:18Z) and restarted it at
     16:40:31Z.
     **The Director's POST `/staff/add-artist` at 16:40:33Z hit that 4-second restart window and got HTTP 502.**
     The portal was back at 16:40:35Z; no data was changed by the failed request.
  3. The engine telemetry POSTs in the same window also got 502 (retried automatically).
- **Unchanged:** the application revision (157fbc2 on portal and engine), settings and gates. The replayed go
  re-ran the precursor checks (started 16:41:03Z) and started a **new sizing at 16:45:17Z**, running alone: no
  process from the first run remains.

**Open risk:** the launcher on the Mac is still connected. If it reconnects again it may replay new-candidate and
interrupt this sizing too. Engineering's attempt to stop its own launcher was blocked by the session's safety check,
so the Director's decision is required.

**Lesson (for tonight's soak):** never chain `new-candidate` and `go` in one remote command. Run `go` detached inside
Cloud Shell (`nohup … &`), so a dropped connection cannot replay a state-changing step.

## 31. Checkpoints for Sophia: sizing 13/13, fade-600 evidence, framing, spend — 11 December, 17:21–17:35Z

**Sizing on the show server**: candidate 157fbc2, n2-custom-10-40960. The fresh run started 16:45:17Z, after the
E-10 replay (§30); it ran alone and was evaluated by `go`, resumed detached in Cloud Shell. **13/13 ACCEPTED:**

| Check | Result |
|---|---|
| S1 engine alive | PASS |
| S2 refusals | PASS (none) |
| S3 fps | PASS, min 29.9, 100 % ≥ 29 |
| S4 CPU | PASS, engine p95 47.7 % of 10 vCPU (host 49.3 %) |
| S5 memory | PASS, peak 6.2 % |
| S6 RSS trend | PASS, 202 MB/h, projected 12 h 3,833 MB |
| S7 files/threads | PASS, 221 → 221, 348 → 348 |
| S8 output | PASS, 4.78 Mb/s, 0 overruns, 0 reconnects |
| S9 A/V offset | PASS, 27 pairs, −45 ms |
| S10 timestamps | PASS, max gap 0.034 s, strict decode clean |
| S11 storage | PASS, 46.8 % free |
| S12 settings | PASS, 157fbc2, fade 0 |
| **S13 picture follows takes** | **PASS, max `picture_lag_s` 0.068 s, 180 samples** |

`go` completed. It started no soak (the old marker, §28 item 3), so the server is free for the rehearsal.

**Fade-600 evidence on the running show engine** (`fade-evidence.py`, 157fbc2, fade 600 ms, bandwidth test):
- 7/7 takes accepted, covering starting, loop and visuals in both directions.
- Exactly **one** fade through black per take; time at black 0.33–0.58 s. No double fade, no hold.
- `picture_lag_s` 0.038–0.069 s; fps 30.0–30.1.
- **PASS.** Evidence is in `/var/tmp/c66-fade600-157fbc2` on the server.

**Framing on air** (server output stills):
- **Starting soon:** TWO YEARS stacked; date line "18.12.2026 — 19:00 PT" bottom right, inside title-safe. Nothing in
  any corner: the corner logo is hidden on station screens.
- **Intermission:** TWO YEARS band running, "BACK SHORTLY".
- Card line `club66.tv`: in force (no `CLUB66_CARD_SUB` override on the server).
- **To confirm at 13:00:** the Next set card over Starting soon, once a next set is in the running order.

**Spend** (`rehearsal.sh spend`, list prices; the Billing console is authoritative):
- 12.06 USD spent since authorization.
- 24.40 USD for the remaining plan of 28 h (rehearsal, tonight's soak, the show), disk to 31 December, and rehearsal
  egress.
- **Projected 36.45 USD against the 50 USD ceiling: within.** Credit 288.64 USD covers it.

## 32. Sophia Weiss: cleared for the 12:30 smoke checks and the 13:00 rehearsal on 157fbc2 — 11 December

All three checkpoints (§31) logged and accepted.
- **Sizing 13/13:** accepted. Clears the pre-rehearsal gate.
- **Incident E-10 (§30):** logged. **The mitigation is mandatory from now on**:
  - `new-candidate` and `go` are never chained in one remote command;
  - `go` runs detached inside Cloud Shell.
  A dropped gcloud session must not be able to replay a portal re-install or cause another 502 on show night.
- **Fade 600:** cleared. 7/7 single fades through black, lag 0.038–0.069 s. The F-06 interaction risk is closed.
- **Framing:** cleared (Starting soon date line inside title-safe, Intermission band, `club66.tv` card line).
- **Budget:** cleared (12.06 USD spent, 36.45 USD projected, against 50).
- **Tonight's soak:** approved, detached on tools f85a0c0, 13/13 required. Passing converts today's provisional
  rehearsal credit to final.
- **Open for 13:00 PST:**
  1. Next set card placement over Starting soon once a next set is in the running order.
  2. Live operator switching at fade 600 with no S9/S13 regressions.
- **Report back after the rehearsal** with the two live checks and any anomalies, **before launching tonight's soak**.

## 33. Show loops loaded; palms review status; VJ inputs; staff entry note — 11 December, before the rehearsal

**Six Fosfora loops loaded** into the live visual library, under the Director's approval ("I ok everything", then
"yes" to loading now):
- **Checks before loading:** all six matched their admission SHA-256 (show-library-admissions.md). The loader was
  `load-loops.sh` from d6878909a3047ca1465bb91f45fe82d2efdcc516 (checksum verified), fetched into Cloud Shell
  without changing the tools checkout (still 157fbc2).
- **Backup:** `/var/lib/club66/visuals/library.json.pre-loops-20261211T180454Z`. Restoring that file undoes the load;
  the engine reloads it within seconds.
- **Server-side photosafe:** all under 3 flashes/s (max 1.97). Drift and Lumen show a visible jump at the loop point.
- **Result:** collection `show-loops` holds 6 loops. The engine reloaded the library by itself, with no restart or
  redeploy.
- **After the load:** revision 157fbc2, 30.0 fps, `picture_lag_s` 0.036 s. Automatic mode is already rotating the
  Fosfora loops (30 s dwell).
- **Not loaded:** the seven admitted `club-continues-*` loops. Drive for desktop on the Mac timed out on every file.
  To load later from a browser download.
- **Procedure note:** a remote script that calls `gcloud compute ssh` must give it `< /dev/null`. Without it, ssh
  swallows the rest of the script (it happened once here, harmlessly: only the backup step had run).

**California palms, coast and mountains** (Drive "Visual Library — California Atmospheres — REVIEW ONLY", zips
009–011; branch `ops/visual-california-atmospheres`):
- Wikimedia Commons clips under CC BY 2.0, marked `approved_source` with **credit required**.
- Each still needs the depiction/territory and destination review the manifest itself calls for.
- They are not in the admitted show library. Sophia's §22 rulings also say no on-screen credits, which CC BY
  attribution would have to reconcile.
- **Not loaded.** Route to the 18th: admission review (rights, credits, photosafe), then `load-loops.sh`.

**Visuals per artist (engine 157fbc2):**
- In automatic mode the engine ranks clips per artist by the artist's preferences and genre tags from the portal. Low
  confidence falls back to the default collection.
- The library's clips carry no genre or descriptor tags yet, so per-artist changes happen by hand: the operator picks
  the collection (Calm, Geometry, Show loops) in Master Control when the artist changes.
- Effects are baked into the loops (Fosfora, ISF, frei0r); the engine applies no live effects.

**VJ inputs:** the show engine has two guest-VJ SRT inputs (vj-a :9003, vj-b :9004), secured by the SRT passphrase. The
Director can act as a VJ from the Mac (OBS → SRT, the VJ settings from the portal) and put the VJ picture on air
under any artist's sound in Master Control.

**Staff entry:** the Director registered an artist as "live" by mistake. Staff edit (157fbc2) cannot change the
format, and declining and re-adding is blocked by the name. Director: keep it for the test. A one-row audited
correction can be made after the rehearsal if the entry is real.

## 34. Plan of record; MTHD registration corrected — 11 December, 10:45–11:30 PST

**Plan of record:** `dec18-plan.md` (Director, 11 December).
- A verified baseline (157fbc2) first, then fast-track improvements against it.
- Wednesday's challenger build competes with the baseline and does not replace it automatically.
- **Director: the dry run stays at 13:00 today; the soak follows tonight.**
- All eight TWO YEARS artists are prerecorded mixes.

**MTHD correction (Director-approved: "fix mthd"):**
- One guarded transaction on the portal database. It would have refused unless exactly one TWO YEARS registration
  named MTHD with format `live_audio_set` existed.
- Registration d8303b19-b8a3-4d55-ba19-30b9dd9b8801: format `live_audio_set` → `prerecorded_mix`, updated_at
  18:27:01Z. Status unchanged (confirmed).
- Recorded in `staff_activity`: actor "engineering (Director-approved, 11 Dec)", subject `registration:d8303b19-…`.
- No other rows touched; no programme slots exist yet.
- The staff edit page still cannot change a format; that is on the challenger list (plan, Operations).

## 35. Mock sets for today's dry run; finding: no path from uploaded mixes to the engine — 11 December, 11:00 PST

**Finding:**
- The show engine had **no recorded sets**: `CLUB66_ENGINE_ARGS` was empty and `/var/lib/club66/media` was empty.
- Recorded sets load only through `--file NAME=PATH` in the engine settings, followed by an engine restart.
- Nothing moves an artist's uploaded mix from the portal to the engine.
- No TWO YEARS uploads exist yet (0 rows).

With all eight artists prerecorded, **this is a must-have for the 18th**, not a challenger option. A tools-only step is
needed after Monday's intake: approved mixes, or their beat-synced renders, copied to the server with checksums;
`--file` entries named after each artist; an engine restart before doors; sources verified. Running-order slots then
point at `file:<artist>`.

**Done for today's mock (Director: "use 4 different clicks … one blip sequence per artist"):**
- Four 12-minute stand-in sets generated on the engine server:
  - `mock-a`: 118 BPM, low thud.
  - `mock-b`: 124 BPM, bright blip.
  - `mock-c`: 128 BPM, two-tone.
  - `mock-d`: 132 BPM, blip with off-beat tick.
- Loudness −21.7, −21.3, −13.8 and −19.7 LUFS: deliberately uneven, so the engine's −14 LUFS levelling can be heard
  on each take.
- Engine settings backed up (`/etc/club66/engine.env.pre-mocksets-*`); four `--file` entries added; engine restarted.
- Verified: sources `file:mock-a`…`file:mock-d` present; revision 157fbc2; fade 600 ms; bandwidth test on; 30.0 fps;
  `picture_lag_s` 0.035.
- **Remove these before the show:** restore the settings and load the real sets.

**Procedure notes (E-10 family):**
- Two attempts stopped safely: the media folder is readable only through sudo, and one file copy to the server
  failed silently.
- The working route pipes the script straight into `bash -s` on the server.

## 36. Dry run on 157fbc2 — 11 December 13:00–13:57 PST: results, findings, decisions

Engine 157fbc2, fades 600 ms, 15 s safety delay, Twitch in bandwidth-test mode throughout (nothing public). The
running order came from a disposable draft event, "REHEARSAL — not public" (`rehearsal-2026-12-11`, Director
approved). It held four music slots on the mock sets, each with a visual slot. The Director asked Engineering to
operate the steps; every command ran on the Director's machine with his approval. A read-only monitor sampled
`/state` every 5 s from 13:05 (1,066 samples, 2 missed during the R07 engine restarts).

| Case | Time (PT) | Result | Evidence |
|---|---|---|---|
| Smoke (Sophia) | 13:05 | **PASS** | Before: no rules. `portal-off 15` restored itself. After: no rules, no pending restores; SSH answers; 30 fps, lag 0.035 s. Late because the Cloud Shell tools copy (157fbc2) has no `rehearsal-faults.sh` (added on the development branch, a61917c); the script was supplied from there (sha256 328b13de5545…) |
| R01 mock, automatic changes | 13:00–13:44 | **PASS** | Changes at 13:11:04, 13:22:04 and 13:33:04 (5 s sampling); 13:00 by state at 13:05 |
| Sophia check 2: switching at fade 600 | 13:05–13:40 | **PASS (S13)** | Picture lag max 0.039 s, 0 samples over 0.5 s; fps 29.9–30.2. S9 (A/V offset) cannot be measured on the mocks (no sync markers): tonight's soak |
| Sophia check 1: Next set card over Starting soon (with R02) | 13:23 | **Renders; 2 findings; Director decision** | Manual, then Starting soon on air. The card read "NEXT SET · HURRICANE RICHARD · UP NEXT" (no time: the current slot was off air); no collision with the title or the date line. Picture saved |
| R02 manual standby | 13:23–13:24 | **PASS** | Auto at 13:24:19 returned to `file:mock-c`, which had kept playing off air (D-01) |
| R06 Kill and Dump | 13:40:49 | **PASS** | Kill `file:mock-d`: sound to safe, delay dumped automatically (dumps 1); `c66 dump` replaced 14.98 s (dumps 2); re-allowed; station loop |
| R06 phone Emergency page | — | NOT RUN | Needs the Director at the phone |
| R07 Stop and restart | 13:41:23 | **PASS** | Stop latched; a take while stopped did not change state; service restarted in 4 s and stayed stopped; Resume restored only the safe slate and silence; loop taken |
| R08 portal unreachable 180 s | 13:41:59 | **PASS** | Programme continued at 30 fps with the Twitch relay connected; afterwards no rules, no timers |
| R11 Twitch unreachable 240 s | 13:51:17 | **PARTIAL** | Relay retried (6 attempts), then reconnected within about 60 s to an ingest address outside the tool's block list (9 addresses); programme unaffected; afterwards no rules, no timers; `c66 reconnect` OK. Exhausting the 10 retries and the operator's Reconnect after that were not exercised: the tool blocks by IP and the ingest name rotates. Tool fix needed before relying on R11 |
| R09 close-out | 13:56:44 | **PASS** | End screen, then Stop (latched) |
| R03, R04, R05, R10, R12 | — | NOT RUN | No live artists on the 18th (R04, R05, R10); no-show (R03) and staff workflow (R12) not scheduled |

**Findings**

1. **The Next set card said "TYPE: LIVE" for a prerecorded set** (157fbc2 `playout.py`:1809 draws it as live
   always). Every TWO YEARS set is prerecorded. Fixed: d825605 (development) and c9293c0 (candidate line).
2. The card's left edge is at 4.2% of the width, just outside the 5% title-safe margin. Design note for Sophia.
3. Dead-air alerts while silent station screens are on air for more than 30 s (Starting soon, loop). Expected, but
   noisy for one operator. Decision needed: a sound bed for station screens, or no dead-air alert on them.
4. **E-10 recurred.** At 13:45:49 the Cloud Shell machine restarted and `gcloud cloud-shell ssh` re-ran the whole
   fault sequence from the start. R06, R07 and R08 therefore ran twice, with identical results, on the private test
   engine; every fault block lifts itself. Rule restated: a long sequence runs detached on the target host, never
   through a live Cloud Shell connection.
5. Each step from the Director's Mac waits for his approval on that machine; check 1 ran 8 minutes late for that
   reason. Long or timed steps go detached.

**Director's decisions (11 Dec)**

- No Next set card over Starting soon; it stays over the intermission loop (09f14af development, 231c666 candidate
  line).
- TWO YEARS end time 03:00 PT on 19 Dec, set on the event record (revision 5). Without it the event's graphics
  package would have dropped at 23:00 (`coalesce(ends_at, starts_at + 4 h)`), mid-show. The retry left one
  duplicate staff-activity line.
- Card fixes to go into the 18th build if they keep the 18th on track: candidate **231c666** = 157fbc2 + c9293c0 +
  231c666 (engine file and one test only). 143 tests pass locally. Exact-head CI and Sophia's review are pending;
  tonight's soak runs on whichever candidate Sophia clears.
- All library clips may be combined and modified in the VJ console (development).
- Monday's capacity test server and the drag-and-drop running order on the portal before Tuesday: approved.

## 37. Sophia's evening disposition — 11 December, about 20:30 PST

**Portal release 02cfb24: APPROVED (conditional)** for a portal-only deploy on Saturday. It supersedes 2504454 and
5eed3b5. Candidate `02cfb242f57b62457d63cc76277f738b8a910776`, CI run 48926690143 (attempt 1: speaker step failed
after the engine kill-and-restart; attempt 2: all three jobs green; accepted for portal scope).
- Conditions:
  - deploy only after the 231c666 soak finishes and is logged, and the Director gives the go;
  - portal only, pinned full SHA; the engine stays on 231c666;
  - post-deploy check on the live portal: drag-and-drop preview and save, the mismatch flag, staff activity.

**Engine HTTP stall / slow restart: mandatory investigation before Wednesday.**
- Background: two multi-minute `/state` outages in one evening (the GL booth at 720p; the post-SIGKILL restart in CI).
- Required:
  - stack and log capture during Monday's capacity test;
  - decide whether the restart hang can affect the production engine path (emergency restarts, R07);
  - watch the startup timing variance (2.25 s against the 2.0 s limit in runs 48896362366 and 48925738125).
- Diagnostics already in: 23f282a.

**Cleared or noted:**
- **Smart VJ d6d8ac7:** a good milestone. Merge stays on HOLD and production stays BLOCKED, pending Monday and the
  stall investigation.
- **load-sets.sh 538d3e6:** cleared for Tuesday once fetched into Cloud Shell at a pinned SHA with its checksum verified.
- **club66.tv:** a real iPhone Safari pass is required before the 18th. It must confirm that the React and Mixcloud
  console errors were test-environment artifacts.
- **Red look 7232c63:** cleared for Wednesday's challenger rehearsal. Re-check contrast over the admitted show loops on
  the server first.
- **R11 tool a2b548d:** approved for Wednesday's pinned fault run, with R03, R04, R05, R10, R12 and the phone
  Emergency page.
- **Station voice d02ce34:** levels accepted for Wednesday's review. Keep a synthetic-voice disclosure in the show
  description. **Director, 11 Dec ~20:45: no disclosure line.** A guarded edit was started and stopped by the
  Director mid-run; the public API afterwards still shows no description (nothing applied).
- **Loops held until after the soak:** correct. The pull-request cleanup is noted.

**Next checkpoint:** Saturday morning, the soak result (13/13) with its evidence, before the portal deploy.

**Investigation, evening 11 Dec (after the disposition):**
- **Not reproduced** in this container:
  - 8/8 kill-and-restart speaker runs passed (each restart back in about a minute);
  - 48/48 strobe rounds at 720p passed, across 4 engines;
  - fault-handler and gdb capture were armed for both.
- **Static review:**
  - glshader releases its lock before calling back into Python;
  - the engine's runtime property sets are on plugin-owned properties, and PyGObject releases the GIL for those;
  - the CI symptom (connect timeouts, not refusals) means the HTTP socket was listening but nothing accepted:
    the engine's Python side was frozen, not merely slow to start.
- **Capture for Monday** (VJ branch cfe8a31; staging only; show engine untouched):
  - `kill -USR1 <pid>` writes every Python thread's stack to the log while the engine keeps running (checked:
    30 fps before and after);
  - `tools/stall_watch.py` polls `/state` and, on a stall, saves gdb C stacks and sends that signal.
- **To decide:** whether the same two-line SIGUSR1 hook should go into the show engine as a Wednesday challenger item
  (diagnostics only, same gates).

## 38. 8-hour soak on 231c666: NOT ACCEPTED (12 Dec): OS auto-updates restarted it, then the disk filled

**Result:**
- No 13/13.
- Portal 02cfb24 **not deployed**: the Director's condition was "only if the soak is accepted".
- Engine server parked by 09:45 PT on 12 Dec. The raw evidence is kept on its disk.

**What happened** (server journal and soak files; all checks read-only):

| Time (UTC, 12 Dec) | PT | Event |
|---|---|---|
| 23:37 (11 Dec) | 15:37 Fri | Soak starts: 480 minutes plus warm-up. |
| 06:51:41 | 22:51 Fri | `apt-daily-upgrade` runs unattended-upgrades. |
| 06:51:52–53 | 22:51 Fri | needrestart restarts `multipathd` and **the soak's own service** (`c66-soak-231c666`), at 7 h 14 m. |
| 06:51:53 | 22:51 Fri | `run.sh` starts the whole soak again in the same folder. |
| 13:55 | 05:55 Sat | The second run stops at 7 h 03 m: `OSError: [Errno 28] No space left on device`. The disk is at 100 % (96 GB). |
| 13:55:56 | 05:55 Sat | `run.sh` restarts `club66-engine` as designed. It ran idle on a full disk until parked. |

**Notes on the evidence:**
- The first run's segments and `soak.json` were overwritten by the second run.
- What survives on the engine disk:
  - the first run's archive recording (15.5 GB);
  - the second run's 8 segments, archive and engine log;
  - a truncated `soak.json` whose last sample is at t = 25,380 s.
- The `finish` step was not run:
  - it found the job still running at 09:07 UTC;
  - its analysis and archive steps would write to a full disk.
- The disk filled because the new soak (43 GB) and the earlier soak's kept evidence (`/var/tmp/c66-soak`, 32 GB),
  plus four sizing folders (10.6 GB), were all on the one disk.

**Show-night risk (new, high):**
- Ubuntu's daily upgrade timer fires between 06:00 and 07:00 UTC. That is **22:00–23:00 PT, inside the
  19:00–03:00 show**.
- needrestart is installed and restarts services automatically when run by unattended-upgrades.
- If a library the engine uses is updated that night, it can restart `club66-engine` mid-show.
- The portal server is assumed to be the same image (not yet checked).
- Nothing was changed on either server; this needs the Director's go and Sophia's review.

**Proposed (not done; needs authorization):**
1. **Engine and portal servers, before Wednesday:**
   - needrestart set to list only (`$nrconf{restart} = 'l'`);
   - `apt-daily-upgrade.timer` disabled until after the show;
   - security updates applied by hand in a planned window (Monday), then a check that the engine still passes.
2. **Rehearsal tooling** (new tools ref, for Sophia's review):
   - a preflight that fails if automatic upgrades or restarts are on;
   - the soak refuses to start without room for a full run (about 2.1 GB/h of segments plus 2.1 GB/h of
     archive, so at least 40 GB free);
   - `run.sh` becomes one-shot: if the folder already holds a run, it exits instead of starting again;
   - `finish` reports a disk-full or restarted run plainly.
3. **Disk:** archive `/var/tmp/c66-soak` and `/var/tmp/c66-soak-231c666` to the evidence bucket, verify, then
   delete them on the server (deletion is a separate authorized step).
4. **Re-run the 8-hour soak on 231c666** after steps 1–3. That is about 9 engine hours.

**Portal 02cfb24:**
- It runs on the separate portal server and does not depend on the engine soak.
- Whether to deploy it before the re-run is the Director's call; Sophia's conditions still apply.

## 39. 12 Dec: update freeze, soak re-run started, portal 02cfb24 deployed

**Authorization.**
- Director: "you can do them now" (§38 steps 1–4) and "portal redeploy with sophia ok".
- Sophia, 12 Dec fast-track:
  - (a) re-run procedure APPROVED (conditional), and it counts toward 13/13;
  - (b) portal 02cfb24 APPROVED for an immediate, portal-only deploy.

**1. Update freeze** (tools ref c784c89, `rc/231c666-tools-c784c89`):
- `freeze-updates` ran at 18:31 UTC on both servers.
- Both report `frozen`: needrestart list-only, periodic apt 0, both apt timers disabled.

**2. Evidence and disk:**
- `c66-soak`: the bucket copy equals the server copy (34,263,146,225 bytes), so the server copy was deleted.
- `c66-soak-231c666`: archived, 24/24 files verified by size and MD5, then deleted on the server. The disk went from 100 % to 32 GB free, then to about 75 GB free.

**3. Engine OS updates** were applied by hand (needrestart list-only), then the server was rebooted:
- kernel 7.0.0-1021-gcp;
- engine active, 29.9 fps, revision 231c666, fade 600 ms, delay 15 s.

**4. Soak re-run `soak-231c666-r2`:**
- Started 19:03:54 UTC on **n2-custom-10-40960**; `finish` is due after 03:43 UTC (19:43 PT).
- Machine-type note for Sophia:
  - My fast-track message said n2-standard-8. That was wrong.
  - The re-run uses the same n2-custom-10-40960 as the sizing run and the 231c666 soak; this is the intended show-night machine.
  - CPU and RSS headroom will be read from this run's samples.

**5. Portal 02cfb24 deployed** (19:29–19:30 UTC):
- Previous revision: 231c666 (fetchable rollback target).
- Fresh backup `club66-20261212T1929Z.sql.gz`, 235,262 bytes, integrity ok.
- Running revision 02cfb242f57b62457d63cc76277f738b8a910776; health ok; service active; migrations up to date.
- **OS updates left unapplied, as required:**
  - the install script's `apt-get install` was held to installed versions with `APT::Get::Upgrade "false"` for the deploy only;
  - package list before and after the deploy: **0 differences**;
  - 13 upgrades still pending;
  - freeze unchanged.

**Post-deploy checks (read-only):**
- `POST /staff/programme/running-order` without a session returns 303 to the staff login, so the route is present and gated.
- Drag-and-drop row template and handler present; preview template present.
- Mismatch flag present in the staff page; `follow_running_order` is wired (programme.py).
- Staff activity log: 34 rows, readable.

**Finding: the TWO YEARS running order holds no artist slots.**
- The music lane has one planned slot: `station:starting`, Fri 19:00–20:00.
- All 8 confirmed artists have artist times from 19:00 to 02:00, but none has a slot.
- This is what the Director has been seeing on the staff page.
- Placing Hurricane Richard at 19:00 would be refused, because it overlaps the starting slot.
- Needs the Director:
  - what to do with the starting slot;
  - then the 8 placements (Confirm with "Place in the running order").

**Spend** (`rehearsal.sh spend`, list prices; Billing is authoritative):
- Spent so far: 32.30 USD:
  - n2-custom-10-40960, 37.73 h: 19.24 USD;
  - n2-standard-8, 3.70 h: 1.44 USD;
  - disk: 0.68 USD;
  - egress upper bound: 10.94 USD.
- Remaining plan: 24.03 USD.
- **Projected total 56.33 USD, which is OVER the 50 USD budget by 6.33 USD.** The credit (288.64 USD) covers it.
- Flagged to the Director, 12 Dec.

**Running order filled** (12 Dec, 11:55 PT, Director: "this is from the slot programme issue … i keep repeating this"; spend overrun "accepted"):
- Fresh backup `club66-20261212T1955Z.sql.gz`.
- `station:starting` (Fri 19:00–20:00) cancelled, with history and staff activity, so the show opens with Hurricane Richard at 19:00.
- The 8 confirmed artists were placed with the portal's own `place_music_slot`, the code the staff Confirm button runs. The dry run, rolled back, was clean before the commit.
- No artist emails were sent.
- Result, 60 min each, every slot matching its artist time:

| PT | Artist | Source |
|---|---|---|
| Fri 19:00 | Hurricane Richard | `file:hurricane-richard` |
| Fri 20:00 | If U Moustache | `file:if-u-moustache` |
| Fri 21:00 | Jackie C | `file:jackie-c` |
| Fri 22:00 | smpl. + Elmasan | `file:smpl-elmasan` |
| Fri 23:00 | Principleasure | `file:principleasure` |
| Sat 00:00 | PXCLB | `file:pxclb` |
| Sat 01:00 | Rubnoise | `file:rubnoise` |
| Sat 02:00 | MTHD | `file:mthd` |

- These file names are what `load-sets.sh` loads on Tuesday.
- The Director accepted the 6.33 USD overrun (credit covers it).
- **Starting soon added** (Director, 12 Dec, "30 minutes of starting soon at 6:30"):
  - `station:starting`, Fri 18:30–19:00 PT, added the way the Programme page adds a slot;
  - fresh backup `club66-20261212T2043Z.sql.gz` first;
  - staff activity logged.
  - The stream now goes live at 18:30. The sets run 19:00–03:00.

## 40. 12 Dec: portal 0f7b044 deployed (public page, poster template, programme template)

**Asks** (Director, 12 Dec):
- "take that mets out of the lineup", then "not even name no lineup". This is a presentation choice: the names go on the flyer. Nothing is secret, and the API still carries the programme.
- A show template "to inject the programme for new shows".
- The poster template came from a misread of that ask; the Director said "that's fine too".

**Sophia's fast-track review:** CONDITIONALLY CLEARED, portal only, pinned.

**Candidate.** 0f7b044701803a22be39af10c6eb834eb5424442 is 02cfb24 plus four commits:

| Commit | Change |
|---|---|
| 124878a | A station screen gets no "Live" label in the API |
| 78ce482 | No lineup on the public page |
| 1125342 | Event Studio lineup poster template, plus migration 024 (`event.poster_lineup text`, nullable) |
| f6edc2a | Programme template for new and existing shows |

**Pre-deploy conditions, all met:**
- CI 49027693899 green on all three jobs. It ran on the tools ref 52bcd9a, whose parent is 0f7b044.
- Portal tests: 100/100 locally.
- Rollback compatibility: 02cfb24's own suite passes 94/94 against a database with 024 applied, so a binary rollback to 02cfb24 needs no restore.

**Deploy** (21:29–21:30 UTC):
- Previous revision 02cfb24 (fetchable rollback target).
- Fresh backup `club66-20261212T2129Z.sql.gz` (236,240 bytes, intact).
- `024_event_poster.sql` applied.
- Running revision 0f7b044; health ok.
- Packages: 0 differences; 13 updates still pending; freeze unchanged before and after.
- Engine and soak untouched.

**Post-deploy checks:**
1. `/live/2026-12-18`: no lineup list. The "Now playing" block is present and `public/live.js` still fills it.
2. API: Starting soon has `format` None; Hurricane Richard shows "Recorded"; 9 music items.
3. TWO YEARS running order intact: 18:30 Starting soon, then the 8 artists 19:00–03:00.
4. Poster routes without a session: GET returns 403; POST returns 303 to the staff login. `poster_lineup` is NULL on all 3 events.
5. Programme template dry run, rolled back, from TWO YEARS into 2027-01-22 "CLUB66 Sessions":
   - would copy 1 slot (Starting soon), 0 artist slots;
   - a second copy is refused for the overlap;
   - nothing was written.
6. Staff activity log readable (44 rows).

**Audit closure:** `docs/release/evidence/portal-02cfb24..0f7b044.diff` holds the verbatim diff, including migration 024, and the green CI record (sha256 591c9c17…5fb32c). It is also filed in the Drive handoff folder.
- **Template copied into the January show** (Director, 12 Dec, "copy the template into the january show"):
  - fresh backup `club66-20261212T2215Z.sql.gz`;
  - 2027-01-22 "CLUB66 Sessions" now has Starting soon (Fri 18:30–19:00) and an 8-hour length (to 03:00), with 60-minute sets;
  - no artist slots;
  - staff activity logged.

## 41. 13 Dec: 8-hour soak re-run on 231c666 ACCEPTED (13/13)

**Run:** `soak-231c666-r2`.
- Candidate 231c666, tools c784c89 (identical to the candidate in deployed code; the go step checks this).
- Show machine n2-custom-10-40960: 10 vCPU, 40,103 MB RAM, 96 GB disk. This corrects the "n2-standard-8" in an earlier message (§39).
- Started 12 Dec 19:03:54 UTC. Finish ran 13 Dec 04:25 UTC. Exit 0.
- No `interrupted.txt` and no error lines, so the run is complete.
- The update freeze was verified at start. `start_job` refuses to start without it.
- Checked hourly through the run; every hourly check was clean.

**Verdicts:**

| | Criterion | Result |
|---|---|---|
| S1 | Engine alive, no crash or restart | PASS (0 events) |
| S2 | No unexpected command refusals | PASS (0) |
| S3 | ≥ 29 fps in ≥ 99 % of samples | PASS: 100 %, min 29.9, never below 25 |
| S4 | Engine CPU p95 ≤ 70 % of vCPUs | PASS: 46.7 % (host 48.3 %) |
| S5 | Host memory peak ≤ 80 % | PASS: 11.6 % |
| S6 | RSS trend ≤ 250 MB/h; 12 h projection ≤ 50 % of RAM | PASS: 224 MB/h; RSS at end 3,181 MB; 12 h projection 4,077 MB of 40,103 |
| S7 | fds and threads grow by ≤ 8 | PASS: 221 → 221 fds, 348 → 348 threads |
| S8 | Bitrate, backlog, overruns, reconnects | PASS: 4,780 kb/s median every hour, 0 overruns, 0 reconnects |
| S9 | A/V offset ≤ 80 ms per segment; drift ≤ 33 ms | PASS |
| S10 | No PTS/DTS gap > 1 s; strict decode | PASS: max gap 0.034 s, 8 segments |
| S11 | ≥ 20 % free and room for the archive | PASS: 44.4 % free (45.6 GB), archive needs 17.1 GB |
| S12 | Same revision and settings at start and end | PASS |
| S13 | Programme picture follows takes, lag ≤ 0.5 s | PASS: max 0.068 s, p99 0.053 s, 2,880 samples, 0 missing |

**Evidence:**
- `gs://club66-broadcast-28540-archive/rehearsal-evidence/c66-soak-231c666-r2`: 32 GB, 24/24 files verified by size and MD5.
- Credential screening: NO_MATCHES.
- The server copy is preserved. Deleting it needs a separate, authorized step.
- The finish step also archived and verified the older check and sizing folders that were still on the disk.
- Engine server parked at 04:33 UTC.

**Spend** (`rehearsal.sh spend`, 13 Dec 04:34 UTC):
- 39.39 USD spent since authorization.
- Projected total 63.30 USD against the 50 USD budget: OVER by 13.30. The 288.64 USD credit covers it.
- The projection still adds the full 28-hour remaining plan, so it is an upper bound.
- On 12 Dec the Director accepted a projection of 56.33 USD. On 13 Dec he accepted the new projection of 63.30 USD in writing ("yes accepted").

**Watch item:** the engine's memory grows at 224 MB/h, which is 90 % of the S6 limit. For an 8-hour show that is about 3.2 GB of 40 GB. The open-items list requires a read-only memory profile (`engine-memory-profile.sh`) before go/no-go whenever the trend is above 100 MB/h. Planned for Monday, with the engine stall investigation.

Engineering: Adrian Laurent

**Review (Sophia Weiss, C66-Q-002):** ACCEPTED. `soak-231c666-r2` is cleared as the 8-hour soak for 231c666 (tools c784c89), and the conditions on (a) are closed.

Still held, and needed before go/no-go and public transmission:
- Monday's read-only memory profile;
- the engine stall investigation;
- the remaining rehearsal and open items;
- the Director's go/no-go.

Her review listed the 63.30 USD projection as awaiting the Director. He had already accepted it in writing on 13 Dec ("yes accepted"), so that item is closed.

## 42. 13 Dec: engine stall cause found (GL Visual Booth deadlock); Monday tools ready

**Stall reproduced and captured.** The new capacity tool (`tools/vj_capacity.py`, VJ branch) was given a 2-minute trial in the development container (4 vCPU). Setup:
- GL booth at 640x360 on programme;
- a scene change every 2 s;
- `stall_watch.py` running.

Within about 30 s the engine stopped answering `/state` (16 s, captured).

The gdb and Python stacks show a deadlock, not a slow engine:
- The booth's `vtap` probe (`vj_bridge._gl_frame`) held the GIL inside `Buffer.map` (the gst-python override does not release the GIL).
- The frame came from `gldownload`, which passes GL memory on and downloads it only when the frame is mapped, on the GL thread.
- The GL thread was in glshader's `create-shader` handler (Python), waiting for the GIL.

**Scope:**
- Only the GL Visual Booth (development; production BLOCKED) has GL memory and a Python handler on the GL thread.
- The show engine 231c666 has neither, so this deadlock cannot reach it.
- The CI post-SIGKILL restart outage (speaker step) is a separate symptom on production code. It is tested on show-size hardware by `capacity-test.sh` (speaker_check x8, restart_check x5, gdb capture on a hang).

**Fix (VJ branch 847c73e; development only, same gates):**
- The booth's RGBA output is converted to RGBx by `videoconvert`, in C, right after `gldownload`.
- So every frame is in system memory before Python can map it. The channel order the flash gate reads is unchanged.
- With the fix, the same trial ran 3 minutes with no stall.
- `vj_glbooth_check`, `vj_gl_check` and `vj_live_check --engine` (GL 640x360, including the flash-gate trip) pass.

**Monday tools** (dev branch 7da0ee9):
- `capacity-test.sh`: separate show-size test server (no service account, no secrets, updates frozen); GL booth at 720p and 1080p for 20 min each with `stall_watch`; offset calibration x3; candidate speaker and restart checks.
- `memprofile-run.sh`: S6 follow-up on the show engine; a 100-minute soak-like run of 231c666 with the read-only memory profile over minutes 35–95; same guards as rehearsal jobs.

Both scripts are fetched into Cloud Shell and checksum-matched. Neither has started: starting servers waits for the Director's go.

Engineering: Adrian Laurent

## 43. 13 Dec: Monday's engineering items done early (memory profile, capacity and stall, offset, speaker and restart, manifest, loops, red-look contrast)

The Director approved starting the servers ("do it"). Each server start went through a permission prompt on the Director's Mac. Both 10-vCPU servers are parked (TERMINATED), and the update freeze is intact on both.

**1. Memory profile (S6 follow-up, show engine, candidate 231c666).**
- Run: a 100-minute soak-like run, profiled over 60 min from 09:33Z.
- RSS grew from 1537 to 1746 MB, i.e. +208 MB/h, in line with the soak's 224 MB/h:
  - native heap: +119 MB/h (697.9 MB at the end);
  - anonymous mappings: +89 MB/h (973.5 MB);
  - stacks and file-backed memory: +0;
  - threads: flat at 348.
- The growth is steady and linear. There is no thread leak.
- At this rate, a process started at 18:00 reaches about 3.6 GB by 03:30, against 40 GB on the server.
- Not a show risk. The cause (native allocations) stays a post-show investigation.
- Evidence: `rehearsal-evidence/c66-memprof-231c666`, 22 files, 7,208,926,784 bytes, verified by count and size.
- The engine then sat idle about 7.5 h while a permission prompt waited, which cost about 4 USD.

**2. Capacity and stall capture on show-size hardware.**
- Server: separate test server `club66-capacity` (n2-custom-10-40960, same image, no service account, updates frozen).
- Code: VJ branch 847c73e (with the GL deadlock fix, §42); candidate 231c666 for the speaker and restart checks.
- Each GL booth run lasted 20 min, with a scene change every 2 s, x264 veryfast at 4500 kb/s, and `stall_watch` throughout.

| GL booth | Programme fps min | Renderer fps min (p5) | Engine CPU p95 | RSS start → end | Stalls | Checks |
|---|---|---|---|---|---|---|
| 1280x720 | 29.7 | 28.5 (29.5) | 5.0 cores, 50.0 % | 1270 → 1338 MB | 0 (longest `/state` gap 2.0 s) | 8/8 PASS |
| 1920x1080 | 29.8 | 29.3 (29.8) | 6.6 cores, 66.2 % | 1486 → 1558 MB | 0 (longest gap 2.0 s) | 8/8 PASS |

- At 1080p, CPU is close to the 70 % limit. **Recommendation:** run Wednesday's challenger at 720p.
- The stall seen on 11 Dec is the GL deadlock (§42). With the fix it did not recur in 40 min on show-size hardware.
- **Restart hang (R07):** `restart_check` passed 5/5 (12/12 each) on 231c666, with no hang. The gdb guard captured nothing.
- **Audio-start variance:** `speaker_check` passed 8/8 (16/16 each); "room hears set A" measured 2.0 s in every run. The 2.25 s reading came from the smaller CI runner (CI log 48925738125).

**3. Picture-offset calibration (n2-custom-10).**

| Setting | Median \|offset\| (3 runs) | p95 | Mean signed | Result |
|---|---|---|---|---|
| 0 ms | 91.2 / 90.2 / 89.6 ms | 91.3 / 90.9 / 90.2 ms | +91.2 / +84.1 / +87.6 (picture late) | FAIL, as expected |
| −88 ms | 9.1 / 9.1 / 1.2 ms | 23.9 / 23.9 / 31.7 ms | −5.0 / −5.0 / −0.8 | 3/3 PASS |

- The SVJ-02 targets are median ≤ 50 ms and p95 ≤ 100 ms.
- The occasional 33 ms values are one frame at 30 fps.
- **Setting for show hardware:** `--smart-vj-grid-offset-ms -88`.

**Capacity evidence:** `rehearsal-evidence/c66-capacity-20261213T1803Z/`, verified by CRC32C and size. The files are `c66-capacity.tgz` (1,070,636,958 bytes), `summary.txt` and `offset-confirm-minus88.tgz`.
- The large file went up as a composite object, which has no MD5. `collect` therefore refused to verify, and left the test server running as designed.
- It was then verified by CRC32C, and the test server was stopped.
- `capacity-test.sh` now verifies by CRC32C and size.
- `club66-capacity` is stopped, not deleted. Deleting it needs the Director's authorization.

**4. Clip manifest (Visual Booth).**
- Built from the server library (`library.json`, 6 clips, all creator CLUB66). All 6 are eligible under the Director's decision of 11 Dec (audit 36).
- Files on the engine server: `/var/tmp/c66-vj/staging-clips.json` and `decisions.json`.

**5. Seven `club-continues-*` loops loaded** (show-loops collection; no restart or redeploy).
- The Director downloaded the loops from Drive. Copies were verified by SHA-256 from the Mac to Cloud Shell, and again before the load.
- These seven have no admission SHA-256. The loader records each file's SHA-256 in its provenance.
- Loader: `load-loops.sh` from d6878909a3047ca1465bb91f45fe82d2efdcc516, MD5 checked.
- Backup: `/var/lib/club66/visuals/library.json.pre-loops-20261213T210635Z` (sha256 ef83209e…b14d). After the load, `library.json` is 0b6731f4…8b5c.
- **Server photosafe:** all under 3 flashes/s. Every value equals the admission record: baltan 0.43, vertigo 0.79, textmode 1.00, mirror 1.21, fringe 1.29, slide 1.29, softened 1.50.
- All seven are 1280x720, 30 fps, 14.0 s.
- Seamless at the loop point: baltan and softened. Vertigo, fringe, mirror, slide and textmode show a visible jump.
- `show-loops` now holds 13 loops.
- Engine state on 231c666: 30.0 fps before and after; `picture_lag_s` 0.038 s before, 0.035 s after.

**6. Red look: contrast re-check over the 13 admitted show loops (on the engine server).**
- Card code: the approved red look 8205427 (red name, white small lines).
- Sampling: 4 points per loop, 52 frames. The ring is 4 px wide, starting 1 px out from the glyphs.

| Look | White small text (needs 4.5:1) | Red name, large (needs 3:1) |
|---|---|---|
| Red look (8205427) | worst 9.1:1, median 19.5:1, 0/52 below | worst 3.8:1, median 5.1:1, 0/52 below |
| Line (current) | worst 10.2:1, median 19.3:1, 0/52 below | live dot (non-text, 3:1): worst 2.5:1, 2/52 below (isf-mirror, fosfora-drift) |

- The red look **PASSES**.
- **Method correction:**
  - A first pass measured the superseded c048387 card, with the ring touching the glyphs. It read the red text at 2.3–2.8:1.
  - Calibration on solid backgrounds showed that the glyphs' own anti-aliased edges dominated that reading: about 3:1 for red and 5:1 for white even on pure black, where the true values are 5.4:1 and 21:1.
  - That pass is superseded.
  - `card_contrast_check.py` now starts the ring 1 px out. Its earlier passes stand, because the bias only made readings lower. Its earlier failures should be re-measured.
- The line look's red live dot dips below 3:1 on two bright frames. Design note for the Director; not a blocker.

**Spend:** about 46 USD (estimate; billing lags), within the accepted 63.30.

**Still open:**
- Director: the iPhone Safari check of club66.tv.
- Tuesday: `load-sets.sh`.
- Wednesday: rehearsal, with the GL booth at 720p and offset −88 ms.
- Sophia's review of this section before Wednesday.

Engineering: Adrian Laurent

**Independent review (Sophia Weiss, C66-Q-002, 13 Dec):** ACCEPTED. The Monday technical gates are cleared for Tuesday's load and Wednesday's rehearsal.
- 231c666 remains the show-engine baseline.
- Smart VJ 847c73e is cleared for Wednesday's challenger only, at 720p with offset −88 ms.
- Production for Smart VJ stays BLOCKED until the Wednesday rehearsal and a 13/13 challenger overnight soak.
- 18 December transmission: HOLD.

Watch items:
1. **Fresh engine start** shortly before the 18:00 window, so RSS growth starts from zero. Added to the show-day steps.
2. **Clip manifest:** the review assumed it was built from the show library before the 7 loops arrived. It was not:
   - It was built from the engine's bundled library (`/opt/club66/platform/engine/assets/visuals/library.json`, 6 clips).
   - That library is separate from the `show-loops` collection in `/var/lib/club66/visuals/library.json` (6 Fosfora loops before, 13 now).
   - The booth therefore never drew from `show-loops`. Adding the 13 show loops is a Director's choice. If wanted, regenerate the manifest on Tuesday while the engine is up for `load-sets.sh`.
3. **Five non-seamless loops** (vertigo, fringe, mirror, slide, textmode): the Director decides whether to keep them in rotation.
4. **Line look, red live dot:** below 3:1 on 2/52 frames. Design note; not a blocker.
5. **Deleting `club66-capacity`:** the Director's authorization, once no more off-server capacity checks are needed.

Remaining before go/no-go: the Director's iPhone Safari check; Tuesday `load-sets.sh`; Wednesday rehearsal (GL booth at 720p, −88 ms, remaining fault cases); freeze and go/no-go.

**Later, 13 Dec (Director):**
- **`club66-capacity` deleted**, with the Director's authorization. Its evidence was verified in the archive beforehand. The boot disk went with it. Remaining servers: `club66-engine` (TERMINATED) and `club66-sync`.
- **iPhone Safari:** the Director reports the club66.tv homepage looks fine on his iPhone. Still to confirm: the Mixcloud player plays on the phone (Sophia's console-error question).
- **California atmospheres:** the record in §33 is corrected. Batches 009–011 (branch `ops/visual-acquisition`, eacf03c) hold 10 clips under mixed licences, not all CC BY 2.0:
  - US public domain (no credit required): joshua-clouds, hidden-valley, san-jacinto, joshua-sky.
  - CC BY (credit required): palm-sunset (2.0), arena-cove (4.0), newport-surf (3.0), baldy (3.0, external review pending).
  - CC BY-SA 4.0 (credit, and share-alike on adaptations): borrego-palms, laguna-coast.
  - None is admitted. The 4 public-domain clips avoid the §22 no-on-screen-credit conflict; they still need the depiction/territory review and photosafe before admission.

## 44. 13 Dec: five `club-continues` loops made seamless (for re-admission); California public-domain clips prepared

**Seamless re-renders** (Director: "seamless").
- Each loop's last F seconds dissolve into its first F seconds.
- F is set per loop so the cut falls on a calm frame: the smallest natural frame change between 0.5 and 2 s. The new wrap is then an ordinary frame step.
- Encode: H.264 High, 1280x720, 30 fps, about 3 Mb/s, no audio, as the originals. Rendered on the Director's Mac (`~/c66-seamless/render.py`).
- Measurements used the engine's own `photosafe.py` (MD5 e1bd573a…, identical to the server's). "Played twice" means the clip back to back with itself, so the wrap is included.

| Loop | F | Length | Flashes/s (played twice) | loop_seam, was → now (< 0.03 = seamless) | Wrap vs median frame change | SHA-256 |
|---|---|---|---|---|---|---|
| frei0r-vertigo | 1.900 s | 12.10 s | 0.83 (was 0.79) | 0.048 → 0.003 | 0.2x | 9f8d0e2b…7970 |
| isf-fringe | 0.967 s | 13.03 s | 1.30 (was 1.29) | 0.031 → 0.013 | 1.2x | 9925c584…6a78 |
| isf-mirror | 0.567 s | 13.43 s | 1.27 (was 1.21) | 0.033 → 0.017 | 1.7x | 2bd7552f…f4c6 |
| isf-slide | 0.967 s | 13.03 s | 1.30 (was 1.29) | 0.030 → 0.013 | 1.2x | a0594428…59e4 |
| textmode | 1.867 s | 12.13 s | 1.07 (was 1.00) | 0.049 → 0.006 | 1.0x | 0e55b86d…b24e |

- All five are under 3 flashes/s, and seamless by both measures.
- I looked at the mid-dissolve frames; no artefacts.
- **Method note:** a first attempt with a fixed F = 1 s made four of the five worse (wrap 0.08–0.11). These loops pulse: the median frame change is about 0.01, but the 95th percentile is 0.07–0.10. A fixed cut landed on a pulse. Placing the cut on a calm frame fixed it.
- **Staged, not loaded:** Cloud Shell `~/c66-loops-seamless/` (SHA-256 checked), and on the Mac in `~/c66-seamless/out2/`.
- **Next:** Sophia re-admits. Then `load-loops.sh` replaces the five in `show-loops` (same file names; its server photosafe runs again). Planned for Tuesday, while the engine is up for `load-sets.sh`.

**California public-domain clips** (Director: "yes"): joshua-clouds and hidden-valley (batch 009), san-jacinto and joshua-sky (batch 011).
- A fresh fetch from Wikimedia here was refused with HTTP 429 (too many requests). It was not retried.
- The reviewed files are the Drive zips 009 and 011. The Director was asked to download them. On hold, because the Director sent Envato clips instead (below).

**Five Envato stock clips (Director, 13 Dec), prepared for admission.** Rights: Envato licence. Sophia needs the per-item licence certificates, and confirmation that no item is marked editorial use only.

Source files (all H.264, 1280x720, no audio):

| Clip | Source fps | Source length | Source SHA-256 |
|---|---|---|---|
| palms-driving | 30 | 28.7 s | 846696e2…19a7 |
| la-night-highway | 59.94 | 14.0 s | da30e47f…eb75 |
| night-in-la | 24 | 10.4 s | a949d6ca…b8 |
| la-freeway-timelapse | 24 | 7.4 s | 853b81f8…997f |
| la-aerial-downtown | 25 | 16.9 s | c68c8cc1…1d1c |

Preparation:
- Same as the club-continues loops: 1280x720, 30 fps, limited range, about 3 Mb/s, no audio.
- Seamless: the last F seconds dissolve into the first F seconds, with the cut on the calmest frame between 1 and 2 s.
- The time-lapse also needed softening: `tmix=frames=6`, the smallest step that gives margin under 3 flashes/s (the house method of the softened promo loop).
- Measured with the engine's own `photosafe.py`.

| Loop | Length | Flashes/s (source → loop, played twice) | Wrap vs median frame change | Prepared SHA-256 |
|---|---|---|---|---|
| envato-palms-driving-loop | 27.30 s | 0.94 → 0.92 | 0.045 vs 0.031 (within the p95 of 0.046) | 1ef54480…8934 |
| envato-la-night-highway-loop | 12.77 s | 0.00 → 0.00 | 0.004 vs 0.001 | 8dd256b2…51b |
| envato-night-in-la-loop | 9.03 s | 0.29 → 0.33 | 0.003 vs 0.002 | 4ad793d5…35bb |
| envato-la-freeway-timelapse-loop | 6.13 s | **5.90 (FAIL) → 1.63** after softening | 0.015 vs 0.017 | 01c190f0…c1b2 |
| envato-la-aerial-downtown-loop | 15.77 s | 0.00 → 0.00 | 0.003 vs 0.001 | 114f22ae…ac18 |

- **The source time-lapse is NOT safe to air.** Only the softened loop is proposed.
- Palms moves fast, so the loader's fixed seam test (< 0.03) will print "NO" for it. Its wrap is the size of an ordinary frame change.

**Three more Envato clips (Director, 13 Dec)**, prepared the same way:

| Loop | Source | Length | Flashes/s (source → loop) | Wrap vs median frame change | Source / prepared SHA-256 |
|---|---|---|---|---|---|
| envato-palm-springs-aerial-loop | 29.97 fps, 28.9 s | 27.87 s (F = 1.833 s) | 0.03 → 0.07 | 0.012 vs 0.005 (start and end views differ; a slight nudge, under the loader's 0.03) | 5df601a5…9074 / 5181aaba…a197 |
| envato-la-downtown-cinematic-loop | 23.976 fps, 13.5 s | 12.27 s | 0.00 → 0.00 | 0.003 vs 0.001 | 94b17ed1…0930 / 66b2fe7f…e7041 |
| envato-la-freeway-timelapse-2-loop | 24 fps, 10.5 s | 9.30 s, softened `tmix=frames=6` | **5.32 (FAIL) → 0.97** | 0.015 vs 0.017 | 74afb3e3…de8a / 2f5f27f9…cd16 |

- Red look over these three: white text worst 6.5:1, red name worst 3.4:1 (Palm Springs, bright). Both pass.
- Content: desert, golf course, mountains, downtown towers. No people, no plates. No logo is readable on the towers (checked at full size).
- The second source time-lapse is also NOT safe to air. Only the softened loop is proposed.

**Card contrast, first five** (approved red look 8205427, corrected 1 px-gap method, 20 frames):

| Look | White small text (needs 4.5:1) | Red name (needs 3:1) |
|---|---|---|
| Red look | worst 5.4:1, 0/20 below | worst 3.1:1 (palms, bright sky), 0/20 below |
| Line look | worst 7.1:1 | red live dot below 3:1 on 8/20 (aerial, time-lapse, palms); design note |

**Content review** (contact sheets):
- No watermarks; no readable number plates; no identifiable people.
- Night-in-la shows Griffith Observatory, with a few small silhouettes of people.
- la-aerial-downtown shows a bank's logo sign on a tower. A third-party brand on screen is a decision for the Director and Sophia (partner-marks policy).

**Handling:**
- These are bought stock clips. They are not in the repo or Drive. Working copies are in the engineering container's scratch space.
- The prepared files went back to the Director through the session itself (the channel they arrived by), for staging from the Mac to the engine.
- Not loaded. They load after Sophia's admission, with `load-loops.sh` (server photosafe again), on Tuesday.

Engineering: Adrian Laurent

**Director (13 Dec):** keep both visual paths for the 8 prerecorded mixes. Beat-synced pre-renders (Tuesday night; Sophia's admission Wednesday morning) stay the baseline, and the live Visual Booth stays the challenger.

**Independent review (Sophia Weiss, C66-Q-002, 13 Dec): 5 ADMIT, 7 CONDITIONAL ADMIT, 1 DROP.**
- **ADMIT:** the 5 seamless club-continues loops. Load them Tuesday with `load-loops.sh` (d6878909), with the `library.json` backup and server photosafe.
- **DROP:** `envato-la-aerial-downtown-loop` (FHBEUM3ZCP). Its readable bank trademark is not cleared by a stock licence; `envato-la-downtown-cinematic-loop` covers the same view with no signage.
- **CONDITIONAL ADMIT:** the other 7 Envato loops. They are technically cleared and held on three conditions:
  1. **Blocking:** the Director confirms in writing that he is the authorized subscriber or seat-holder on the SG StarGreetz Envato Elements account, with permission to use it for CLUB66's "Club66 Two Year". Otherwise, do not load them: re-license under a CLUB66 subscription, or use the public-domain California clips (batches 009 and 011).
  2. **Editorial use:** none of the 7 items is marked "editorial use only".
  3. **Scope:** these licences cover "Club66 Two Year" only. Keep the subscription active until after 18 Dec. Not for 2027 shows without new per-project licences.
- **Non-blocking:** pair each forrestbro licence code with its clip.
- If the Envato loops are loaded, regenerate the Visual Booth clip manifest so the challenger draws from the updated `show-loops`.

**Director (13 Dec): Envato dropped.** None of the 8 Envato loops will be loaded. The fallback is the four public-domain California clips: joshua-clouds and hidden-valley (batch 009), san-jacinto and joshua-sky (batch 011).
- No credit is required, so there is no conflict with the §22 no-on-screen-credit ruling.
- Source: the reviewed Drive zips 009 and 011, downloaded by the Director (the direct Wikimedia fetch was refused with HTTP 429).
- Preparation as before: depiction review, photosafe, seamless loop, card contrast. Then Sophia's admission, then the Tuesday load with the 5 seamless club loops.
- The Envato working copies were removed from the engineering scratch space. The licences remain on the Envato account, unused.

## 45. 13 Dec: California Visual Library, Selection 01 (Marcus): 8 Pexels candidates, intake status

Received: Marcus's brief, under spec CLUB66-SPEC-GEO-VISUAL-2026 V0.2 (draft; nothing approved).
- Palms 01–04: 15698549, 29821232, 17380073, 13565018.
- Pacific 05–06: 30158196, 30670672.
- Transit 07: 30065096.
- Terrain 08: 27903869.

**Automated access is blocked.**
- All 8 Pexels video pages return HTTP 403 to this environment, and again through an independent web fetch.
- Not worked around: no browser-header spoofing, and no API key, because the spec says no new accounts.
- The general Pexels licence page loaded (HTTP 200). Verbatim:
  - Allowed: "All photos and videos on Pexels are free to use."; "Attribution is not required."; "You can modify the photos and videos from Pexels."
  - Not allowed: "Identifiable people may not appear in a bad light or in a way that is offensive."; "Don't sell unaltered copies of a photo or video"; "Don't imply endorsement of your product by people or brands on the imagery."; "Don't redistribute or sell the photos and videos on other stock photo or wallpaper platforms."; "Don't use the photos or videos as part of your trade-mark, design-mark, trade-name, business name or service mark."
- Per-item evidence still needed (title, creator, page): not retrievable automatically.

**Proposed route (cost $0, no account):**
1. The Director downloads each clip in a browser at Full HD 1080p: enough for 1280x720 output with no upscaling.
2. He also captures each page (title, creator, "Free to use").
3. Intake through the existing workflow's local path (`acquire.Worker.intake`) into a fresh isolated library, with nothing approved: provenance, SHA-256, normalisation, photosafe, previews.
4. Treatments with the existing offline renderers only (`textmode_offline`, `isf_offline`, frei0r through ffmpeg; all present here). Clean versions are kept alongside.
5. Flash review beyond `photosafe.py`, as the spec requires: red flashes, luminance, affected area.
6. Manifest, licensing evidence and contact sheet filed to CLUB66 / 06_OPERATIONS.

Not part of Tuesday's load: this is a review batch. Tuesday, Wednesday and Thursday are unchanged.

Engineering: Adrian Laurent

**Director (13 Dec): keep the Wikimedia public-domain fallback** (an earlier note here misread the instruction as "skip"; corrected).
- Both tracks run:
  - The 4 public-domain California clips (batches 009/011): the Director downloads the two Drive zips. Then preparation, Sophia's admission, and the Tuesday load if admitted.
  - Pexels Selection 01: a review batch, as above.
- California footage on 18 Dec comes from the public-domain clips if they are admitted. The Pexels clips air only with Sophia's admission and the Director's approval before the freeze.

**Public-domain California fallback: prepared, for Sophia's admission (13 Dec).**

Source:
- Fetched directly from Wikimedia Commons on the Director's Mac (curl, a descriptive client name, no personal details, size caps from the batch registry). The Drive zips were not needed.
- Registry: `ops/visual-acquisition` eacf03c, batches 009/011. All four are US government works (public domain), so no credit is required.
- Sources: 1920x1080 VP9 with audio.

Preparation (`~/c66-california/prep.py` on the Mac):
- Downscaled to 1280x720 (no upscaling), 30 fps, H.264, muted.
- Seamless: dissolve at the calmest frame between 1 and 2 s.
- Measured with the engine's own `photosafe.py` (MD5 e1bd573a…), plus the spec's extra flash review: area of change (flash pairs counted only when at least 10 % of the frame changes by 0.1 or more in luminance) and saturated-red change.

| Loop | Source SHA-256 | Length | Flashes/s | Large-area flashes/s | Red change | Wrap vs median frame change | Loop SHA-256 |
|---|---|---|---|---|---|---|---|
| cal-joshua-clouds-loop | 0116552b…4a00 | 13.33 s | 0.30 | 0.00 (max area 8.5 %) | none | 0.012 vs 0.009 | f77fdd3d…30e8 |
| cal-hidden-valley-loop | cb3578e2…a8ac | 8.53 s | 0.00 | 0.00 | none | 0.006 vs 0.000 (static time-lapse) | 1ec71176…0225 |
| cal-san-jacinto-loop | 712f2bdc…ff97 | 8.83 s | 0.17 | 0.00 (max area 9.6 %) | none | 0.025 vs 0.021 | eccac6d2…8fdc |
| cal-joshua-sky-loop | 14770457…739d | 3.77 s | 0.27 | 0.00 | none | 0.005 vs 0.003 | 2768192f…aa1 |

- **Caught by the area check, which photosafe alone missed:** the Hidden Valley source ends in about 0.4 s of pure white frames (frame luma 1.0), a white flash that the loop dissolve was blending in (one frame step of 0.27). The source was cut at 10.1 s, before the white. The loop is rebuilt and clean: the largest step is 0.004 and the brightest frame is 0.36.
- **Content (contact sheet):** desert, Joshua trees, boulders, mountains, a night sky, and a distant valley town (San Jacinto) with nothing readable. No people, plates, logos or signage.
- **Staged:** Cloud Shell `~/c66-loops-pd/` (SHA-256 checked). Not loaded.
- **Card contrast** is measured on the engine server on Tuesday, before loading. Load only if the red look passes.

**Answers to Sophia's §45 checks (13 Dec).**

**1. Provenance.** All four come from Wikimedia Commons. Each file page states US public domain (US government official work, 17 U.S.C. § 105). The registry (eacf03c) records no restrictions. Contractor authorship cannot be verified beyond what the file page states.

| Loop | Creator (agency) | Wikimedia Commons file page | Source SHA-256 | Loop SHA-256 |
|---|---|---|---|---|
| cal-joshua-clouds-loop | NPS / Kristi Rugg | https://commons.wikimedia.org/wiki/File:Timelapse_Joshua_Tree_Clouds_and_Sunset_Near_West_Entrance.webm | 0116552b6efae1109d8131b3135c563a515edd13afbe4b71790ff487e22b4a00 | f77fdd3d66f6e47b444bbf20ba49854a86555a2fcb4bc5c62867614a054430e8 |
| cal-hidden-valley-loop | NPS / Jesmira Bonoan | https://commons.wikimedia.org/wiki/File:Sunset_Near_Hidden_Valley_timelapse_%2840734114682%29.webm | cb3578e23a4527d224040bba25df5a9c6231c3beb08c7d8ac7c5c2bc906ca8ac | 1ec71176046aefb96679670060a4cab05fad443f0d3072babf40b9dbc03f0225 |
| cal-san-jacinto-loop | Chad Douglas / BLM California | https://commons.wikimedia.org/wiki/File:Santa_Rosa_and_San_Jacinto_Mountains_National_Monument_%2829552839442%29.webm | 712f2bdce594386855b2517bafd6a0e5fc5ca983a85db7fb65d3592cfe52ff97 | eccac6d239e10a986e3e4e7cea95aac8acfb50ff7bd93509c4127b02a3a88fdc |
| cal-joshua-sky-loop | NPS / Hannah Schwalbe | https://commons.wikimedia.org/wiki/File:Clouds_over_Joshua_Tree_%2830585891255%29.webm | 14770457c7241d1ec3c9b34daae6fc597f3605ba01faefb267495913b18d739d | 2768192f5738e74585ce12b5e2a2f272bb90c89f6c65efeeaf8dc50244414aa1 |

**2. Flash and seam.** The results are in the table above (§45, "prepared").

**3. Loader metadata hygiene: fixed.** `load-loops.sh` at 023e1063d17f5a96c52654423d90bab53b776cec (MD5 54c8f6cd672af73c73295f7db7eda9c6) reads an optional `<loop>.provenance.json`.
- Each of these four loops has one, staged with it and SHA-256 checked. It records:
  - the real creator;
  - `credit: ""`, so there is no on-screen visual credit (none is required; consistent with §22);
  - source `wikimedia-commons`, the source URL, the licence and the source file's SHA-256;
  - evidence;
  - uses live/recording/archive plus composite/modify (public domain permits modification).
- Loops without the file (the Director's own) load exactly as before. Unknown fields refuse the loop.
- Tested locally: no file, a valid file, and a bad field.
- The Visual Booth still uses these only after the Director records a per-creator grant in its DECISIONS.json. The manifest's rule is unchanged.

**4. Contrast gate.** On Tuesday, the red-look card contrast is measured over these four on the engine server before loading, with the corrected method:
- white small lines ≥ 4.5:1;
- the 96 px red name ≥ 3:1.

Load only if both pass. Otherwise the four stay out and `show-loops` is unchanged.

**Independent review (Sophia Weiss, C66-Q-002): CONDITIONAL ADMIT, all four public-domain loops.**
- Checks 1–3: PASS (provenance, flash and seam, loader metadata with 023e106).
- Check 4 (server red-look contrast) is to be run Tuesday before loading. Load only if white ≥ 4.5:1 and red ≥ 3:1. Results are filed here.

Notes:
- The Visual Booth excludes these until the Director records per-creator grants in DECISIONS.json and the manifest is regenerated.
- `cal-joshua-sky-loop` is short (3.77 s); review its pacing at Wednesday's rehearsal.

**Tuesday load set** (engine up for `load-sets.sh`; `load-loops.sh` 023e106, MD5-checked, with a `library.json` backup):
1. The 5 seamless club-continues re-renders (ADMIT): replace their namesakes.
2. The 4 public-domain California loops, each with its `.provenance.json`: only after the server contrast gate passes.

**Director (14 Dec): "yes". The Visual Booth may combine and modify the four public-domain California clips.**

Per-creator grants, to be written into the booth's DECISIONS.json on Tuesday (with the engine up), then the manifest regenerated:
- "NPS / Kristi Rugg", "NPS / Jesmira Bonoan", "NPS / Hannah Schwalbe" and "Chad Douglas / BLM California".
- Each: `{"grant": ["composite", "modify"], "evidence": "US public domain (US government work, 17 U.S.C. 105); Director 14 Dec (audit 45)", "credit_mode": "metadata"}`.

The grants take effect only for loops actually loaded, that is, after the contrast gate passes.

**iPhone Safari check: CLOSED (Director, 14 Dec).** On the Director's iPhone, the club66.tv homepage displays correctly and a Mixcloud mix plays. That answers Sophia's question: the React and Mixcloud console errors were artifacts of the test environment.

**Selection 01 (Pexels), 14 Dec: 7 clean candidates prepared; review only.**
- The Director chose his own Pexels clips. They replace the IDs in Marcus's brief, which did not match the files supplied.
- Downloaded in the Director's browser (no account, $0).
- Prepared: 1280x720, 30 fps, muted, seamless, no upscaling.
- Flash checks: photosafe played twice, 0.00–0.47 flashes/s; no large-area flashes; no red flashes.
- Content: no people, plates or readable logos.

| Pexels ID | Content | Loop length | Prepared SHA-256 |
|---|---|---|---|
| 10803349 | Palms from below, park | 8.47 s | 8c10854a…81ae |
| 11317722 | Freeway at dusk with palms | 15.07 s | 4626abb5…a32c |
| 11471509 | Downtown skyline at night | 8.90 s | f1bbb1e3…414e |
| 12195015 | City aerial at dusk | 11.33 s | 37723bc0…261e |
| 14022691 | Night street, metro line | 8.70 s | f0d09f2d…fd9d |
| 14225291 | Palm silhouettes at dusk | 34.00 s | 5e4c299e…8e73 |
| 8197855 | Palm fronds, blue sky | 8.43 s | e658e3ff…e65a |

- **Dropped (Director):** 8090361, a street aerial with brand signs throughout (Jack in the Box, Carl's Jr., beer and liquor). A crop cannot remove them without upscaling.
- **Filed to CLUB66 / 06_OPERATIONS:**
  - the candidate manifest, in sources.json form, with the Pexels licence quoted, full source and prepared SHA-256s, and page URLs;
  - the contact sheet.
- Item creators are to be confirmed by the reviewer on each page (Pexels blocks this environment).
- The clips are not on Drive and not in the repo.
- Treatments (processed variants) are not yet made.

**Independent review (Sophia Weiss, C66-Q-002): CONDITIONAL ADMIT, all 7 Selection 01 Pexels loops, for the Tuesday load.** 8090361 stays dropped.

Conditions:
1. Each loop loads with a `.provenance.json` (`load-loops.sh` 023e106) holding the creator's name from its Pexels page, `credit: ""`, and composite/modify rights. The Director supplies the 7 names. Without a name, that loop does not load.
2. The server red-look contrast gate (white ≥ 4.5:1, red ≥ 3:1). Load only the loops that pass.

Notes:
- The reviewer notes that 11471509's downtown hyperlapse also circulates publicly under an unrelated "3:25 AM earthquake" description. Reference only; no action.
- The source file for 14225291 carries a creation time of 14 Dec 00:38 UTC and is 1280x720: a re-encode made when it was uploaded, not the Pexels original (which the file name says is 3840x2160, 60 fps). The content is the same and there was no upscaling. Recorded in its provenance.
- Staging: the prepared loops go to the Director (in session), then to his Mac's Downloads, then to Cloud Shell, with SHA-256 checked at each step.

**Sophia (13 Dec): Selection 01 provenance gate CLOSED.** Pexels does not expose creator names to automated access, and the Director declined manual collection.
- Each loop's creator record is "Pexels contributor" with its exact page URL. Accepted, since no attribution is required and none is shown.
- Provenance files (7) written on the Director's Mac in `~/c66-pexels/`:
  - creator "Pexels contributor", `credit: ""`, source `pexels`, source URL;
  - licence "Pexels Free License (Director-confirmed "Free to use", 13 Dec 2026)";
  - source file SHA-256;
  - uses live/recording/archive/composite/modify.
  - The loader records the loop's own SHA-256 itself.
- Remaining gate: the Tuesday server contrast check. Only loops that pass are loaded.
- The Visual Booth uses them only if the Director grants "Pexels contributor" (scoped to Selection 01) in DECISIONS.json.
- Effect versions (processed variants): after the show, unless the Director asks otherwise.

**Staging complete (14 Dec).** The 7 Selection 01 loops reached the engine route through a private Drive staging folder, at the Director's request.
- The Drive connector's upload limit is about 7 MB, so the 13 MB loop went in two byte parts, rejoined on the Mac.
- The Director downloaded the folder in the browser: the Mac's Drive app did not sync the new folder, and 06_OPERATIONS times out there.
- SHA-256 matched on the Mac and again in Cloud Shell: 14/14, the 7 loops and their 7 provenance files.
- Afterwards the Drive staging folder was moved to Trash and the leftover parts removed from Downloads.

Cloud Shell now holds the full Tuesday set, 16 loops, all checksum-verified:
- `~/c66-loops-seamless/`: 5, ADMIT.
- `~/c66-loops-pd/`: 4, CONDITIONAL on the contrast gate.
- `~/c66-loops-pexels/`: 7, CONDITIONAL on the contrast gate.

**Director (14 Dec): "yes". The Visual Booth may combine and modify the 7 Selection 01 Pexels clips.**
- Grant for DECISIONS.json (Tuesday, after the load): creator "Pexels contributor", scoped to Selection 01 (IDs 10803349, 11317722, 11471509, 12195015, 14022691, 14225291, 8197855).
- Entry: `{"grant": ["composite", "modify"], "evidence": "Pexels Free License (Director-confirmed Free to use, 13 Dec); Sophia provenance ruling 13 Dec; Director 14 Dec (audit 45)", "credit_mode": "metadata"}`.
- It applies only to loops actually loaded (those that pass the contrast gate).
- The manifest is regenerated after the grant.

**Tuesday tooling ready (14 Dec).**
- `tuesday-loops.sh` at 94af99fb86ee754bbab6e9ce7ce25e21e366594f (MD5 86919e5140d3f24a171b2df8b14d00ee), with `tools/loop_contrast_gate.py` at 26357ec.
- Two runs in Cloud Shell, engine up:
  1. `gate`: measures only.
  2. `load`: backup; the 5 admitted re-renders plus the gate-passing loops with provenance; the booth grants; a fresh booth clip list.
- Preview: the gate run here on the 7 Pexels loops passes all 7 (white text ≥ 8.9:1, red name ≥ 4.0:1). An all-white test clip fails, as it should.
- The four public-domain loops are measured on Tuesday on the server.

**Four more Pexels clips (Director, 15 Dec): kept out of the 18 Dec show (Director's decision).**
- Clips 14029900, 17254899 and 14049824 (daytime Mallorca/Ibiza marina, Ibiza old town, Palma aerials) and 14949216 (Tower Bridge, London, daytime, the backs of people's heads in the foreground).
- All four passed the flash checks (0.00–0.11 flashes/s; no large-area or red flashes), the seam test and the red-look contrast preview (white ≥ 7.1:1, red ≥ 3.7:1).
- Kept out because:
  - they are daytime footage in a night show;
  - the running order does not identify the Ibiza and UK acts, and the spec forbids inferring them;
  - per-artist tagging would need another loader change before the freeze.
- For January: artist-tagged regional loops (the library's `artists` field), preferably night footage.

## 46. 15 Dec: loops loaded; server contrast gate 11/11 PASS; Visual Booth clip list rebuilt

Run in Cloud Shell under the Director's go ("ok do it"). Each engine start went through a permission prompt.
- **First run (17:52Z):** the gate measured 11/11 PASS but could not save its report. Its folder was created as root; the tool ran as the user. Fail-safe: nothing was loaded and the engine was parked. Fixed in `tuesday-loops.sh` e4c884b (MD5 815f988a…): the report is written into the writable loops folder.
- **Second run (17:57Z), all checksums OK in Cloud Shell and on the server.**

**Server red-look contrast gate (loop_contrast_gate.py 26357ec): 11/11 PASS.**

| Loop | White small text (≥ 4.5) | Red name (≥ 3.0) |
|---|---|---|
| cal-hidden-valley | 18.9 | 5.1 |
| cal-joshua-clouds | 12.2 | 4.5 |
| cal-joshua-sky | 20.5 | 5.3 |
| cal-san-jacinto | 12.4 | 4.6 |
| pexels-10803349 | 8.9 | 4.0 |
| pexels-11317722 | 17.9 | 4.6 |
| pexels-11471509 | 19.0 | 5.0 |
| pexels-12195015 | 19.4 | 5.2 |
| pexels-14022691 | 16.0 | 4.4 |
| pexels-14225291 | 19.2 | 5.1 |
| pexels-8197855 | 10.7 | 4.1 |

**Load (`load-loops.sh` 023e106; backup `library.json.pre-tue-20261215T175821Z`).**
- 5 seamless club-continues re-renders replaced their namesakes. Server photosafe 0.83–1.30 flashes/s; all seamless.
- 11 loops added, each with its provenance file. Server photosafe 0.00–0.47 flashes/s; all seamless.
- **`show-loops`: 24 loops** (13 → 24).
- The engine reloaded the library by itself: 231c666 at 29.9 fps, `picture_lag_s` 0.037.

**Visual Booth.**
- The Director's 14 Dec grants were added to `decisions.json` (backup `.pre-tue`): the four public-domain creators and "Pexels contributor".
- A fresh clip list was built in `/var/tmp/c66-vj/staging-clips.json` (backup `.pre-tue`): **30 clips eligible**.
  - CLUB66: 19 (6 built-in, 13 show loops).
  - NPS / BLM: 4.
  - Pexels contributor: 7.
- Each clip was copied into the booth folder after matching its library SHA-256.
- Left out:
  - 6 Neb Motion clips: no rights decision, unchanged.
  - 6 duplicate ids of the built-in clips, also present in the live library: the built-in copy is kept.

**Engine parked** at 17:59Z (TERMINATED). Update freeze unchanged.

Sophia's §45 record closure (the server contrast measurements filed here) is complete.

**Schedule change:** the Director expects the 8 mixes on Wednesday 16, not Tuesday.

## 47. Wednesday 16 Dec rehearsal plan (prepared Tue 15 Dec, evening PT)

**Director's written approval (15 Dec):** "yes on the new feature rehearsal". Scope, as put to him: a temporary challenger build on the show server for Wednesday's rehearsal, then the show build 231c666 restored and verified.

**Part 1: production-equivalent rehearsal on 231c666** (the Director at Master Control):
- the remaining fault tests R03, R04, R05, R10, R11 (fixed tool a2b548d) and R12;
- the phone Emergency page.

**Part 2: new-feature rehearsal on the challenger 959f013.**
- What 959f013 is: 231c666 plus the red look (8205427) and the station voice (Cori). Only playout.py, cards.py and console.html differ, plus the station assets.
- Dependencies are unchanged.
- Tool: `challenger.sh` at 7a82804844d13c3bdc8a548d9ab9b6bd05d4fc9a (MD5 d35a1d8ac21c5f62f5d6c5bd54713a98).
  - It switches only the engine checkout and restarts the service.
  - `install.sh` is not used, because it refreshes and installs packages, which would break the update freeze.
  - A failed check puts 231c666 back at once.
- Checks during the rehearsal:
  - the red look switched from the console (cards, station screens);
  - Cori on the station screens;
  - fps and picture lag;
  - no regressions in the take path.

**Part 3:** `challenger.sh restore`. The engine is verified on 231c666 at 29 fps or more, then parked.

**The Visual Booth is not rehearsed on the show server.**
- Its build (847c73e) refuses any network, portal or non-recording output ("private local recording only", enforced in the code). It cannot go on air on the 18th, whatever the rehearsal shows.
- Its performance was proven on show-size hardware on 13 Dec (audit 43). It remains for January.

**Thursday decision (for the Director, with Sophia):**
- If the red look and/or Cori are wanted on the 18th, the show build changes from the soaked 231c666 to 959f013. That needs an 8-hour soak on Wednesday night (13/13) and Sophia's review before the freeze.
- Otherwise both stay off and 231c666 airs as soaked.

**Wednesday 8:00 AM PT checklist** (rehearsal script V0.4; the show build 231c666 first, then the challenger, then restore):

| # | Case | Who / how | Pass when |
|---|---|---|---|
| 0 | Set-up | Adrian: Mac reconnected; engine started (Director approves); `challenger.sh` and `fault_sender.py` (cf86a2a) in Cloud Shell; check `config.bandwidth_test` (Twitch test mode, needed for R11, never public) | engine on 231c666, ≥ 29 fps, bandwidth test on |
| 1 | R03 artist no-show | Director marks a test artist unavailable; no sender | missing input noticed before the boundary; no false "aired"; continuity or a manual standby take |
| 2 | R04 dropped picture | Adrian: `fault_sender.py` as a test artist (green-room URL), `picture off` | sound uninterrupted; picture falls back to continuity or slate; reconnect does not auto-restore |
| 3 | R05 dropped sound | `fault_sender.py`: `sound off` | safe audio fallback within about 5 s; picture continues; alert shown |
| 4 | Phone Emergency page | Director's phone, no console tunnel | Safe and Stop act on the first press; Master Control shows the true state; the room is silent |
| 5 | R10 real internet artist | Director on OBS from the Mac (home network) with a test artist's green-room credentials; quit and rejoin mid-set | no false cutaway; real loss falls back; the reconnect is operator-directed |
| 6 | R11 destination loss | Adrian: `rehearsal-faults.sh twitch-off` (a2b548d, auto-restores); then the speaker receiver disconnected | retries stop at the bound; Reconnect works; programme keeps ≥ 29 fps |
| 7 | R12 staff workflow | Director in the portal on a disposable test event | as V0.4 R12; exclusions recorded and accepted by the Director |
| 8 | Challenger | `challenger.sh deploy` (959f013): red look from the console, Cori on the station screens | the Director's judgement; ≥ 29 fps; no take-path regressions |
| 9 | Restore | `challenger.sh restore` (231c666); bandwidth-test setting returned to its pre-rehearsal value; engine parked unless a 959f013 soak is chosen | 231c666 at ≥ 29 fps |

Bring: the Mac (Claude running, for this session), the phone, Master Control open, and OBS on the Mac for R10 (to be confirmed: the Mac was asleep at prep).

## 48. Wednesday 16 Dec, rehearsal morning: Director's decisions and findings

**Decisions (Director, written in session):**
- "go for the VJ booth on Friday" (in substance; "yes … go now"). One combined challenger build: 231c666 + red look + Cori + 2.0 cards with motion + Visual Booth with an explicit broadcast switch (its output flash gate stays on) + a one-screen Master Control. Today's rehearsal, then an 8-hour soak tonight, then Sophia on Thursday. Fallback: 231c666 as soaked.
- **Default on-air look: Red.** No "Visuals" line unless a VJ is credited (a scheduled VJ slot, or a live picture-only VJ input on air).
- **No daytime footage:** 4 daytime loops taken out of `show-loops` (backup `library.json.pre-daytime-20261216T171045Z`). 20 remain.
- **Envato loops:** not used. The licence holder is the Director's brother's account, not CLUB66.

**Findings:**
1. **R03 no-show:** a Take of a not-connected input is accepted and airs the safe slate with silence until the artist connects. There is no refusal and no confirmation prompt. Proposed: a confirm step.
2. **Early-ending set:** about 5 s after the mix ends, the picture goes to the intermission screen with the next-set card, and the sound goes to silence (the safe audio fallback) until the next slot. Proposed for the challenger: the intermission bed (with Cori, if kept) instead of silence after a recorded set ends.
3. **Overrun:** the running order is on the clock, so the next set starts at its time and cuts the overrun. Manual mode holds the current set. Mix lengths are to be checked against slots when the mixes arrive.
4. **Master Control:** has no sound (meters only). Its preview is snapshots, so it looks jittery; the output measured 30 fps at about 4.9 Mb/s with 0 reconnects. The console is a long single page, so a one-screen layout (vMix/OBS/ATEM pattern, UX-01 benchmark) is planned for the challenger.
5. **2.0 cards and card motion** were deliberately out of 231c666 (Sophia's scope boundary, §32), which is why the old static cards show. They are in the development line.
6. **Process:** the test-artist set-up and the booth's path to Friday were not prepared before the rehearsal, which cost the morning (engineering's miss). `fault_sender.py` duplicated the existing `test-artist.py` and is retired.

## 49. Wednesday evening (16–17 Dec): combined build live, Mixcloud wired, mixes loaded, timing rule, soak started

Engineering: Adrian Laurent. Director's decisions in session.

- **Combined challenger deployed** (Director: "ok let's go"). `challenger-vj.sh` deploy 3 at 19:53Z: rc/challenger-vj
  6df17d7 live at 30 fps, look red, Visual Booth present with 3 clips of 20 s or less. Deploys 1 and 2 had failed
  and been restored: the startup refusal of an archive folder, then the booth refusing clips with an empty credit
  and a clip over 20 s. The booth's clip list now records the creator as the credit (metadata only), and the
  challenger's own ClipBank checks the clips on the server before any setting or code changes.
- **Defect found in the deploy script:** deploy 3 replaced `CLUB66_ENGINE_ARGS` and dropped the four mock sets.
  Fixed in 2dd2a82: the booth flags are merged and every other argument is kept. The sets were restored by hand.
- **Daytime footage:** the 4 daytime loops had been removed from the `show-loops` collection but stayed in the
  library's assets, and the selector still played San Jacinto. Removed from the assets as well (backup
  `library.json.pre-daytime-assets-20261216T195539Z`). The engine reloaded with 32 assets.
- **Mixcloud:** `SECOND_DESTINATION=mixcloud` set (backup `engine.env.pre-mixcloud-20261216T195339Z`). The stored
  `mixcloud-stream-url` secret was readable, so no key was entered. The destination starts OFF, and switching it on
  is public.
- **Mixes loaded for testing** from the Director's Drive (not through the portal; no rights or technical record):
  Principleasure 59:47, PXCLB 58:33, Rubnoise 65:29, under their running-order names, SHA-256 checked against
  the Mac. The Director is replacing PXCLB and Rubnoise. No artist has uploaded through the portal yet. The final
  files go through the portal and `load-sets.sh`.
- **Decision, set timing (Director):** every set plays in full. Each set starts at the next half-minute mark after
  the previous file ends, with at least 15 s of next-set card and intermission music; a slot ends where the next
  starts, so the clock never cuts a file. Tool: `tools/fit_timetable.py` (plan/apply), tests in
  `tests/test_fit_timetable.py`. It is applied once every final mix is loaded. To verify on Thursday: the artist
  card at an off-the-hour start, the intermission bed at a real file end, and the public timetable's display.
- **Soak started** at 03:03Z (17 Dec), `soak-6df17d7-booth`, 480 min. Tools 9a02ec2 on rc/challenger-vj: the
  engine code is unchanged from 6df17d7; `soak_check.py` gained SOAK_ENGINE_ARGS, SOAK_CARD_STYLE and SOAK_BOOTH, so
  the soak runs the show's booth settings, red look and 600 ms fades, with the booth on programme once per cycle.
  Disk: the server copy of `c66-soak-231c666-r2` was deleted (Director's authorization) after the bucket copy was
  confirmed (24 files, 34,265,358,765 bytes on both sides). At about 4 h: 30 fps, lag 0.04–0.07 s, 0
  reconnects, 0 overruns, 77 booth takes and no refusals. Watch items: engine CPU about 6.7–7.9 of 10 cores
  (limit 60 %), and engine RSS growing about 260 MB/h (2.3 GB to 3.2 GB).

## 50. Thursday 17 Dec: Booth soak cause, fixes and re-soak; no-Booth soak; looks by set; portal access

Engineering: Adrian Laurent. Director's decisions in session.

- **Booth soak 9/13, cause found.** The Booth did not fail. At 08:53:05 UTC (5 h 50 min) the output flash gate
  tripped (red flash 3.5/s in a cell, limit 3) during a fade from the red station loop into the soak's synthetic
  test video, which carries a one-frame white sync flash every 10 s. The Booth had been off air for 50 s. By design a
  trip latches the Booth black until an operator resets it; the soak had no operator, so every later Booth take was
  refused (S2). The held 15 s were replaced, so the flash never reached viewers. Offline, fades into and out of the
  red loop at 330 phases against test video, black and the dark loop: 0 trips. The red loops alone: 0 trips.
- **Fixes for the re-soak** (`soak-6df17d7-booth2`, about 17:00 PT to 01:10 Fri, unattended chain on the server):
  Booth at 960x540 (CPU, S4); the soak resets a latched Booth as an operator would and logs every lock with its
  reason (`soak_check.py` 30e23a9, SOAK_BOOTH_RESET); a deliberate test lock at 4 min proves the reset path; memory
  (S6): `GLIBC_TUNABLES=glibc.malloc.mmap_threshold=1048576`, so video-size buffers return to the system instead of
  fragmenting the heap (the 13 Dec profile: native heap and anonymous mappings grow with source switching). Engine
  code unchanged (6df17d7). The no-Booth soak's evidence is archived and verified before its server copy is deleted.
- **No-Booth soak** (`soak-6df17d7-nobooth`, from 16:37 UTC): at 4 h 20 min 30 fps, lag ≤ 0.06 s, 0 reconnects, 0
  refusals, 0 flash trips, CPU about 51 %, RSS trend about 215 MB/h (limit 250). Result at 00:47 UTC.
- **Sophia's condition 2 closed:** `archive.py` is unchanged between 231c666 and 6df17d7 and no archive or recording
  line was removed; the relaxed startup checks are new lines, each conditional on `--smart-vj`.
- **Decisions (Director):** each set plays in full, next set at the next half-minute with at least 15 s of card
  (`tools/fit_timetable.py`); looks by set: white for Hurricane Richard, If U Moustache, Jackie C and MTHD, red for
  smpl. + Elmasan, Principleasure, Rubnoise, PXCLB (`infra/gcp/look-timers.sh`, one-shot timers on the server; which
  white look is to be confirmed); Rubnoise moves before PXCLB (Director edits the running order); Envato is the
  Director's.
- **Portal file links (403):** the links open with the browser's Google account; the second Director account had
  no access. Director's authorization: `roles/storage.objectViewer` for that account on the uploads bucket only.
- **Staff-assisted rights approval** is refused when the approver uploaded the file (two-person rule, by design).
  Open: a second staff reviewer, or the Director's recorded decision to load through the engineering route.
- **Run sheet** rewritten for the show as it now stands (`show-night-run-sheet.md`).
- **Looks, final (Director, 17 Dec, later):** Red for the whole anniversary broadcast; Line is the default look for
  regular programming after the show. The per-set white/red plan above is withdrawn; `look-timers.sh` stays for
  future use and no timers are set for Friday.

## 51. Card test (18 Dec, early): sets and title cards correct; the gap between sets needed an intermission slot

- Local run of the show build (6df17d7) with a fitted two-set running order from its timeline file (Starting soon,
  Principleasure, Rubnoise; red look, 600 ms fades, 450 ms card motion), output recorded: Starting soon on air until
  the first set; each set taken on time by the running order with its red NOW PLAYING card for 20 s.
- **Finding:** when a set's file ended, the music went to the intermission bed but the picture stayed on the visual
  loops with no card. With a `station:loop` music slot in the gap, the picture went to the station screen ("TWO
  YEARS — BACK SHORTLY") with NEXT SET and a live countdown. `fit_timetable.py` now ends each set's slot 3 s after
  its file and writes an intermission slot to the next set (it replaces its own on a re-run); the public timetable
  already leaves station slots out. Tests updated.
- Soak tool faults found and fixed during the Booth re-soak starts: the booth Reset lacked the booth session
  (2da837e); recorded sets were taken as sound and picture instead of sound (17ce6920). `soak-6df17d7-booth4`
  started 01:33 UTC with the three Envato night loops in the Booth and the five cleared portal mixes in the cycle.
- Envato: the licensee's authorization relayed by the Director (17 Dec); the five night loops loaded into
  `show-loops` with provenance records (certificates of 13 Dec, audit 44): server photosafe max 1.63, all seamless.

## 52. Look of the night (Director, 18 Dec): footage only, card repeat, Up next, no corner logo

- **Set visuals: real footage only.** The programme in `library.json` now excludes the descriptor `abstract`, given to
  every loop that is not real footage (effect loops, Fosfora, the default test clips). Automatic visuals rotate the
  12 footage loops (5 Envato LA night, 5 Pexels California/city, 2 Joshua Tree night), 30 s each. Collection
  `footage` added. Backup `library.json.pre-footage-only-20261218T032412Z`. Director: "do all the footage, as long
  as it looks good"; keep it.
- **Cards** (engine settings, no code; backup `engine.env.pre-cards-20261218T051144Z`): card repeat every 15 min
  (`CLUB66_AUTO_CARD_EVERY_SECONDS=900`), Up next in the last 5 min of each set (`CLUB66_UPNEXT_WINDOW_SECONDS=300`,
  every 300 s), corner logo off. The event has no graphics package in the portal, so these station defaults apply.
  Director: "cinematic and uncluttered ... an independent television station rather than a branded livestream."
- **Twitch public at 08:00 PT** with Starting soon: one-shot timer `c66-golive` on the engine server; it refuses if
  a soak is still running or the engine is under 29 fps, and returns to bandwidth test if the switch fails.

## 53. Mix scan (18 Dec, early) and Principleasure's level

- Full scan of the five cleared uploads, streamed from storage and decoded end to end: no decode errors, no silent
  stretch of 5 s or more inside any set. If U Moustache WAV 59:10, -10.6 LUFS, +1.7 dBTP; Elmasan + Smpl FLAC 58:07,
  -11.8 LUFS, +0.8 dBTP; Principleasure MP3 320k 59:47, -19.3 LUFS, -0.9 dBTP; Rubnoise MP3 320k 65:29, -11.2 LUFS,
  0.0 dBTP, **last 35 s silent**; Paradisexclub (new file) WAV 58:13, -9.9 LUFS, +1.2 dBTP. The engine's levelling
  (gain only, -14 LUFS target, -1 dBTP ceiling) brings all to -14 LUFS except Principleasure, whose peaks cap it at
  about -19.4 LUFS.
- **Principleasure, levelled copy** (Director: gentle loudness matching, -1 dBTP ceiling, about 1-2 dB of gain
  reduction on the loudest peaks, auto release, preserve his dynamics, not a remaster; "do whatever's best"):
  +2.9 dB, `alimiter` at 4x oversampling (limit 0.87, attack 5 ms, release 50 ms, automatic release control, no
  auto level), TPDF dither to 16-bit FLAC. Result -16.4 LUFS, LRA 5.1 LU (unchanged from the original), true peak
  -1.2 dBTP, same length; on air about -16.2 LUFS, some 2 dB under the others. Full matching to -14 LUFS would need
  about 6 dB of limiting on his transients (his peak-to-loudness ratio is 18.4 dB against 11-12.6 for the others),
  so it was not done. File `principleasure.flac`, SHA-256 a2db14d0…37e5, loaded as an Engineering render through
  `load-sets.sh` (renders folder); the original upload is unchanged in the portal.
- **Rubnoise's silent tail is cut** (Director, 18 Dec): his set is timed to its last audible second, 3894.2 s of
  3929.3 s (silence detected from 3894.17 s to the end, at -55 dB), with `fit_timetable.py --audible
  rubnoise=3894.2`. His slot ends 3 s after that and the intermission card follows; only silence is cut.
- **End screen** (Director, 18 Dec: "at the end there should be the thank you for a bit"): `fit_timetable.py` writes
  a 5-minute `station:end` slot ("TWO YEARS · THANK YOU · 2024—", red, with Cori's closing line) after the last
  set, and prints its end; a one-shot timer then stops the output (`c66 stop`). Set with the fitted times.
- End screen lengthened to 10 minutes (Director, 18 Dec).
- **Jackie C** (uploaded Thu 23:28 PT, `DJ Jackie C - Club 66 - December 18, 2026.mp3`, MP3 320k): full scan clean,
  60:29, no silent stretch, -24.5 LUFS, true peak -5.9 dBTP, LRA 4.9 LU; the engine alone would reach only about
  -19.6 LUFS. Levelled copy by the same method as Principleasure: +8.0 dB, the same limiter (about 3 dB on the
  loudest peaks): -16.5 LUFS, LRA 4.9 LU (unchanged), true peak -1.2 dBTP, same length. `jackie-c.flac`, SHA-256
  22eabe65…d582c, on the engine server for the noon load. Rights: pending in the portal (second staff reviewer).

## 54. Booth off for the show; review package to Sophia (18 Dec, morning)

- `soak-6df17d7-booth4` (01:33-09:45 UTC): 616 Booth takes, 0 refusals, Reset path proven; FAIL S4 CPU p95 80.4 %,
  S6 RSS 302 MB/h (the glibc mmap-threshold setting did not help), S13 one 2.48 s stall (Booth video stale; the
  engine covered with the station loop), S1 by design of the tool (lock/reset events). Seven output flash-gate trips
  (red flash 3.5/s), each at a transition to or from the Booth. **Director: Booth off tonight.** The memory setting
  is not adopted. Post-show: GPU rendering for the Booth; its transitions against the flash gate.
- The five cleared sets were installed on the show engine after the soak (09:53 UTC; backup
  `engine.env.pre-sets-20261218T095309Z`; mocks removed; check OK, 29.9 fps).
- Review package for Sophia Weiss in Drive (CLUB66 folder): conditions 1 met, 2 closed, 3 met locally (server run
  after noon); the Booth result and decision; changes since her last review (soak tool, timetable tool, show
  settings, Envato, levelled copies, portal access, the Director's rights self-clearance, go-live timers).

## 55. Sophia Weiss's review of the 18 Dec package: build cleared; follow-ups

- **Disposition (Sophia, 18 Dec):** build 6df17d7 with the Booth off cleared for tonight; independent code review
  closed. Conditions 1 and 2 closed; 3 closes on the server card-gap run after the noon load. Remaining gates:
  noon intake and rights lock, the noon server run, a human at Master Control and the Director's explicit GO.
- **Rights, recorded accurately (amends audit 50):** the clearance of staff-assisted uploads from the Director's
  second staff account is a **Director single-person rights exception and risk acceptance**, not a two-person
  sign-off. The portal's check compares email addresses only. Written artist permission for every staff-assisted
  upload is to be confirmed by the Director and recorded here; Jackie C's clearance is still open.
- **Envato licensee authorization (archived, as relayed by the Director on 17 Dec):** "I, [Evan], hold the Envato
  Elements subscription SG StarGreetz. I licensed the five items below for my client CLUB66's "Club66 Two Year"
  broadcast on 18 December 2026 and authorize their use in it. My subscription was active when I passed them on."
  Items: 3TCEFLZDBQ, ZNEHVJ3MAL, DTGBU6M9PE, LCD2VWA6TZ, QULASV34DW (certificates of 13 Dec, audit 44).
- **Go-live made fail-closed:** the 18:29 timer now goes public only if the Director's GO is recorded on the
  server (`/var/lib/club66/director-go`); without it the stream stays private, and a late GO is honoured until
  19:30 PT. The run sheet opens with the 18:15 PT go/no-go checkpoint and the GO command.
- **Levelled copies:** the Director to spot-check the loudest passages of both copies before the noon lock; the
  originals stay untouched in the portal as the record; the renders' provenance is in audit 53.
- **Post-show:** replace the second-account rights workaround with a real second reviewer or an audited Director
  override in the portal; GPU rendering and transition flash handling for the Booth.
- **Effect loops back in the set rotation** (Director, 18 Dec, after the 08:00 test: "keep the effect loops in for
  good measure"): the 13 show effect loops (club-continues and Fosfora) lose the `abstract` tag; the set rotation is
  the 25 approved show loops. Still excluded: the engine's built-in test patterns (c66-*) and the unadmitted
  nebmotion clips. Backup `library.json.pre-effects-back-…`; the engine reloaded (37 assets).
- **08:00 test (public, 16:00:53-16:12:17 UTC):** Starting soon; Paradisexclub 3 min; Principleasure (levelled
  copy) 3 min; Starting soon; private again. All commands accepted; the Director watched on Twitch and deleted the
  past broadcast afterwards. Observed: a short black blink at each loop change (about 0.15 s: the next clip's
  first frame arrives after the old one stops); fix (preloading the next clip) is engine code, after the show.
- **Text loops out of the sets** (Director, 18 Dec, after a 25-loop preview): the seven club-continues loops ("THE
  CLUB CONTINUES." type over glitch effects, plus textmode and mirror) are tagged `abstract` again; they read as an
  intermission message mid-set and compete with the artist card. Set rotation: 12 footage + 6 Fosfora = 18 loops.
- Fosfora lumen (colour bokeh) also out of the sets (Director, 18 Dec): set rotation 17 loops.
- Also out (Director, 18 Dec, preview numbers 1 and 13): cal-hidden-valley (Joshua Tree at dusk) and pexels-14225291 (palms on the hills). Set rotation 15 loops: 5 Envato LA night, 4 Pexels night city, Joshua Tree night sky, 5 Fosfora.
- Freeway timelapse 1 also out (Director, 18 Dec: near-identical to timelapse 2; the shorter one, 6 s). Set rotation 14 loops: 4 Envato LA night, 4 Pexels night city, Joshua Tree night sky, 5 Fosfora. Library backup on the engine: library.json.pre-no-freeway-1-*.
- Sets loaded 19:24Z (MTHD still pending): Hurricane Richard (portal v1, approved; −16.0 LUFS, true peak −0.6, so levelled
  like Jackie C: +2 dB into a gentle limiter, giving −14.0 LUFS, peak −1.1, LRA 11.4 unchanged; `hurricane-richard.flac`
  SHA-256 555c6b84…b833d; 9 s silent tail from 3711.4 s), Jackie C (levelled copy, audit 53; rights approved), PXCLB
  version 3 (portal v3, approved; −10.5 LUFS, true peak +0.4; the engine's gain brings it to −14; MD5 810ad9d3…2bcb).
  One restart: engine 6df17d7, seven sets as inputs. PXCLB version 1 kept in `media/replaced-20261218T192416Z`;
  `engine.env.pre-sets2-20261218T192416Z`. Timetable fit after the noon MTHD decision:
  `--audible rubnoise=3894.2 --audible hurricane-richard=3711.4`.

## 56. Tonight's timetable written; server check (Sophia's condition 3)

- **MTHD held** (Director, 18 Dec: his file may still come; deadline 17:00 PT, latest 17:30): his slot is cancelled
  with a "held" history entry. As the last set he moves no one; if his file arrives, the slot goes back after PXCLB
  and the fit runs again. No public schedule is shown yet (Director), so the hold is not visible to viewers.
- **Opening swapped** (Director: "yes swap them and write it"): If U Moustache 19:00, Hurricane Richard second.
- **Fit applied** (`fit_timetable.py apply 2026-12-18 --audible rubnoise=3894.2 --audible hurricane-richard=3711.4`,
  Director's written OK after auto mode stopped the first attempt): 7 slots moved, 6 intermission slots, end screen
  02:10:38-02:20:38 PT. Starts (PT): If U Moustache 19:00:00, Hurricane Richard 19:59:30, Jackie C 21:02:00,
  Elmasan + Smpl 22:03:00, Principleasure 23:01:30, Rubnoise 00:02:00, Paradisexclub 01:07:30; gaps 20-43 s.
- **End timer:** `c66-golive-end` at 02:20:45 PT runs `c66-golive off` (back to the private bandwidth test).
  The 18:29 `c66-golive-show` timer still waits for the Director's GO.
- **Server check, read-only (12:00 PT):** the engine's `timeline.json` (written 20:00:13Z) holds the same 15 music
  slots as the portal: Starting soon 18:30, the seven sets, six intermissions, Thank you; MTHD absent. Card repeat
  900 s (20 s card), Up next window 300 s every 300 s, red look. The public API
  (`/public/v1/events/2026-12-18`) gives the same times.
- **Finding:** the public API lists the station rows too (Starting soon, six "Intermission" rows of 17-35 s, Thank
  you); the fit tool's note that the public timetable leaves them out is wrong. No public schedule page is shown
  tonight, so nothing is visible; the portal is frozen, so this waits for after the show (filter station sources
  from the public programme, or mark them).
- The cards' behaviour across a gap was proven locally (audit 51) and on the server's own output at the 08:00 test;
  the first live boundary is 19:59:13 PT, to be watched at Master Control.
- **Artist permission (Sophia's follow-up, audit 55):** the Director confirms written artist permission for every
  staff-assisted upload ("confirmed", 18 Dec, after noon). With Jackie C's rights approved (audit 55), the rights
  follow-ups are closed.
- **Cori test, both destinations** (Director: "a quick cori test to both", run early on his word): 20:13:56Z Twitch
  public and Mixcloud on (both connected), 20:14:03Z Starting soon with Cori's line, 20:18:19Z Mixcloud off, Twitch
  private, automation on. Director: "both are good". Script `/usr/local/sbin/c66-coritest`; the 13:00 timer removed.
- **Mixcloud tonight** (Director: "mixcloud on for tonight", set up after the test): `c66-mixcloud-on` from 18:29 PT
  waits until the engine reports Twitch public (so only after the GO), then switches Mixcloud on; not public by
  19:35 PT means Mixcloud stays off. `c66-mixcloud-off` at 02:20:40 PT, before the end timer makes Twitch private.
  Log `/var/tmp/c66-mixcloud.log`. Not yet put to Sophia (operation, not code).
- **TWO YEARS band in the sets** (Director, 18 Dec: "love it go"): the red intermission screen's running band as a
  silent 42 s set loop, CLUB66.TV in place of "Back shortly" (`assets/band/two-years-band.mp4`, SHA-256 5b8f88d4…,
  built by `tools/build_two_years_band.mjs`). Loaded with `load-loops.sh` as `show-two-years-band`: 0.00 flashes/s,
  peak 0.34; a footage-band-footage cut 0.18 flashes/s. Black and white versions kept for Line (peak 1.00, over the
  0.62 cap for our own clips). Local preview on the 6df17d7 engine: Up next and the artist card animate over it as
  over footage.
- **Fosfora cymatics out of the sets** (Director: "let's take this style off too", the particle "X" in the test VOD).
  Set rotation 14: 4 Envato LA night, 4 Pexels night city, Joshua Tree, freeway timelapse 2, Fosfora aurora, drift,
  genesis, murmur, and the TWO YEARS band. Backup `library.json.pre-no-cymatics-*`.
- **Artist card every 2 minutes** (Director, 18 Dec: "the artist card more frequently for the twitch generation,
  maybe 2 minutes"; replaces the 15 minutes of audit 55): `CLUB66_AUTO_CARD_EVERY_SECONDS=120` (20 s card), one
  engine restart 21:0xZ, private, red, 30 fps; backups `engine.env.pre-card8-*` and `pre-card2-*` (an 8-minute
  setting was applied first and replaced). The title (TWO YEARS band) stays in the rotation, about every 7 minutes;
  the stacked Starting-soon version is built (date and time raised clear of Up next) but not loaded.
- **Show recording tonight** (Director, 18 Dec: "oky"): the engine's archive (what viewers receive; per-set cuts and
  the upload to the archive bucket after the show) was not started by anything. `c66-archive-on` from 18:29 PT waits
  for Twitch public (only after the GO), then `c66 archive on`; `c66-archive-off` at 02:20:39 PT, before the end
  timer's restart (a restart resumes a running archive). Disk: 26 GB free, about 20 GB needed for 7 h 50 min at the
  measured 5.5 Mbit/s. The soaks recorded through the same archive. Log `/var/tmp/c66-archive-show.log`.
- Levels as the engine measured them (12:30 PT): If U Moustache, Hurricane Richard, Elmasan + Smpl, Rubnoise and
  PXCLB on air at −14.0 LUFS; Principleasure −16.2 and Jackie C −16.3 (levelled copies, Director: keep as is).
- **Director's GO recorded early** (Director, 18 Dec ~13:40 PT: "record my go"): `/var/lib/club66/director-go`
  written 21:40:09Z, so `c66-golive-show` takes Twitch public at 18:29 PT without a further check; Mixcloud and the
  recording follow it. The Director is on Master Control tonight (Mac tunnel; Cloud Shell Web Preview on the phone
  as the remote route, not yet tried). MTHD's cut-off is 17:30 PT: after that a set can only be added with a restart
  on air, so he is out if he misses it.
- **MTHD out** (Director, 18 Dec ~15:25 PT: "so mthd is out"): his slot stays held (cancelled since noon); the
  running order ends with Paradisexclub and the end screen, times unchanged. **Starting soon with Cori's seven-artist
  line** ("featuring seven artists over seven hours"; picture identical to the cleared screen, frame difference 0.00):
  served from a copy of the deployed assets folder, `/var/lib/club66/assets-show` (engine flag `--assets`), with only
  `starting-red.mp4` replaced (SHA-256 150b92d8…4fa6, `assets-tonight/starting-red-seven.mp4`); the pinned build's own
  files are untouched. One restart while private, 23:33Z: 6df17d7, 30 fps, red, seven sets, card every 120 s, next
  Starting soon. Backup `engine.env.pre-seven-*`. Revert after the show: remove `--assets` and restart.
- **Intermission without Cori's line** (Director, 18 Dec, option 1): the station loop runs continuously and is not
  restarted when it airs, so in the 17-39 s gaps her line could start or stop mid-sentence (about 1 in 3 over the
  night). `assets-show/loop-red.mp4` replaced by the same picture (frame difference 0.00) with the music bed only
  (`assets-tonight/loop-red-novoice.mp4`, SHA-256 65c26997…9443). Level: the engine sets the loop's gain from the
  standard `loop.mp4` (-28.5 LUFS, +1.1 dB), so the bed was built at -29.1 LUFS and airs at about -28 LUFS, as
  before (a first build at -37 LUFS would have aired about 8 dB quieter; replaced before air). Restarts while
  private at 00:17Z and 00:34Z: 6df17d7, 30 fps, red, seven sets, next Starting soon. Voiced copy kept at
  `/var/tmp/c66-render/loop-red-with-voice.mp4`. Cori stays on Starting soon (seven-artist line) and the end screen.

## 57. Show night, 18 Dec: what ran and what changed live

- **Timeline:** public 18:30:03 PT (Director's GO recorded 13:40); Starting soon with the seven-artist line; seven sets
  started on time (19:00, 19:59:30, 21:02, 22:03, 23:01:30, 00:02, 01:07:30), each file played in full, the
  intermission bed covering each early file end; "Thank you" 02:10:38; recording off 02:20:39, Mixcloud off 02:20:40,
  Twitch private 02:21:05. No alerts; engine warnings: one stale-video note during the go-public restart (still
  private). Twitch and Mixcloud connected all night (about 4.4-5.0 Mbit/s).
- **Live fixes during the show (Director's word each time, no restart):** Up next named "Intermission" once (19:54);
  the intermission and end slots' titles cleared in the portal at 19:58, so Up next names the next artist (verified
  20:57, 21:58, 22:56, 23:57). Loops 30 s -> 60 -> 90 -> 120 s. TWO YEARS band twice. Fosfora loops out (murmur, then
  aurora, drift, genesis). New Envato loops loaded (Club66 Two Year project; certificates to be recorded): night
  skies, LA skylines, beach waves, light trails, tunnels, red neon arch; each photosafe-checked (under 3 flashes/s;
  the two LA traffic clips failed at 5.6 and 3.2 and went in only slowed to 0.4x, 2.0 and 1.1), converted to
  1080p30, loop joins smoothed; new clips weighted double, abstracts single. Blue moon loop out.
- **Recording:** `programme-20261219-022935.flv` (16,875,007,119 bytes, 7 h 51 min) and its segments file copied to
  `gs://club66-broadcast-28540-archive/2026-12-18-two-years/` (sizes verified); the server copy kept until deletion is
  authorized. Per-set cuts (`c66 archive-cut`) pending artist archive permission.
- **Post-show (Sat 19 Dec, 09:40 PT):** GO retired (`/var/tmp/c66-director-go-2026-12-18`); default look Line;
  `--assets` removed (the build's own station screens next start); show server stopped (TERMINATED). Portal server runs.
- **Open:** speaker-feed check margin (CI 2.25 s vs 2 s); card scrim lighter (red look); card length 30 s default;
  intermission slots written without titles by `fit_timetable.py`; public API to leave out station rows; station
  loop restarts per take (so Cori can return to the intermission); Booth GPU and transitions; next-clip preload;
  Envato certificates for tonight's downloads; thaw updates.

## 58. Show-night record written; corrections to §57 — 20 December

Full record: `show-night-2026-12-18-record.md`. It covers how the loop programme works, every live change with its
time and instruction, visual airtime per set from the engine's own segment log, a clip register with licence
status, incidents, and what is met against the spec's record requirements. Companion: the visual airtime log CSV in
Drive. Corrections to §57:
- The slowed LA traffic clips loaded at 02:19:20, after "Thank you", and were on screen for 0 s.
- No engineering checks ran from 00:34 to 02:19 (session outage); the server's timers ran the show.

