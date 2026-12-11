# CLUB66 — Controlled rehearsal deployment and rollback

CLUB66-ENG-DEPLOY-2026-12 · Draft for independent review · CLUB66 independent project (not SSG)

Owner: Eron Surdam · Drafted by: Adrian Laurent · Reviewed by: Pending (Sophia Weiss) · Evidence verified by: Adrian
Laurent (pinned-commit fetch tested 10 Dec in development; nothing executed on CLUB66 servers) · Approved by: Pending ·
Approval date: Pending · Effective date: Pending

Approval rests on: the servers are only ever updated to a full, named commit that has been reviewed, and every update
records the previous commit as its rollback target.

Status: Tier A procedure. Executing any step requires Eron Surdam's written rehearsal authorization naming the commit.

## 0. Where things stand (11 December, 01:00 UTC)

| Item | State |
|---|---|
| Engine server | **n2-custom-10-40960** (10 vCPU, 40 GB), 100 GB disk. n2-standard-16 cannot start: project quota CPUS_ALL_REGIONS is 12 and Google refused a raise (10 Dec). Director approved the 10-vCPU type. Pre-rehearsal type e2-standard-8. |
| Engine revision | e4073fe21567756a3a3b32401c9360fa418b8069 (rollback target 54ee1f918eee31069b24c2b1604454be349cb6f8) |
| Portal revision | **c422f45ed6b5cfe0c6e5563336464c99726c5bf8** = e4073fe + PR #15 staff-coordinated intake, deployed 10 Dec 23:28 UTC (rollback target e4073fe, see §4). Portal and engine revisions differ by design; PR #15 changes no engine code. |
| Rehearsal tools | PR #16 af0d49766088c77cc87c94c4f42198c41c63995f (`rehearsal.sh`; deployed code identical to e4073fe) |
| Sizing | 12/12 on n2-custom-10-40960 (engine CPU p95 48 %); 8-hour soak started 11 Dec 00:13:47 UTC |
| Budget | $50 per show from that show's authorization (Director); about $27 projected for 18 December |

Show day: start the engine server about 2 hours before doors (`gcloud compute instances start club66-engine
--zone=us-west1-b`), check `c66 state` shows the approved revision and settings, and park it after the show
(`rehearsal.sh park` or `gcloud compute instances stop`). A stopped server costs only its disk.

## 1. Principle: deploy commits, not branches

Both install scripts accept a full commit SHA in place of the branch name (`git fetch origin <sha>`, tested 10 Dec).
Every rehearsal and show deployment uses the full 40-character SHA, never a branch name, so later pushes to any branch
cannot change what is deployed. The install output's last line (`Installed <sha> on <sha>` / `installed <sha>`)
is the deployment record.

## 2. Before the first rehearsal deployment (once)

Every step below, plus the price and credit check, the precursor checks, the sizing run and the soak, is scripted in `platform/infra/gcp/rehearsal.sh`: `go` (about 75 minutes, ends by starting the 8-hour soak) and `finish` (after the soak: verdicts, evidence bundle, server parked). Each step verifies itself and stops with the reason on any failure; a failed deployment check rolls back to the P1 revisions first. It deploys only the pinned SHA, refuses to run if its own checkout differs from that SHA in any deployed code, is resumable after a disconnect, and logs to `~/c66-rehearsal/`. The live, timeline and console checks need a database or a browser the show server does not carry; engineering runs them on the pinned SHA.

| # | Step | Command (Cloud Shell, project `club66-broadcast-28540`) | Record |
|---|---|---|---|
| P1 | Current revisions = rollback targets | `gcloud compute ssh club66-sync --zone=us-west1-b --command="git -C /opt/club66 rev-parse HEAD"` and the same with `club66-engine` | both full SHAs |
| P2 | Fresh portal backup | `gcloud compute ssh club66-sync --zone=us-west1-b --command="sudo systemctl start club66-sync-backup && ls -t /var/backups \| head -1"` | backup file name |
| P3 | Restore test (into a scratch database, never the live one) | `gcloud compute ssh club66-sync --zone=us-west1-b --command="f=\$(ls -t /var/backups/club66-*.sql.gz \| head -1); sudo -u postgres createdb club66_restore_test && gunzip -c \$f \| sudo -u postgres psql -q club66_restore_test && sudo -u postgres psql -tAc 'SELECT count(*) FROM event' club66_restore_test && sudo -u postgres dropdb club66_restore_test"` | event count matches the live portal |
| P4 | Engine settings for rehearsal | on `club66-engine`: `/etc/club66/engine.env` has `TWITCH_BANDWIDTH_TEST=1`, `CLUB66_FADE_MS=0`, `SECOND_DESTINATION=` (empty unless Mixcloud is separately approved), `CLUB66_DELAY_SECONDS` as approved | copy of the file without secrets |
| P5 | Show-size engine server (done: n2-custom-10-40960, disk 100 GB; see §0. Original direction n2-standard-8, escalation n2-standard-16 not available under the project quota) | server stopped first: `gcloud compute instances stop club66-engine --zone=us-west1-b`, then `gcloud compute instances set-machine-type club66-engine --zone=us-west1-b --machine-type=n2-standard-8`, `gcloud compute disks resize club66-engine --zone=us-west1-b --size=100GB`, `gcloud compute instances start club66-engine --zone=us-west1-b`; check `df -h /` shows about 100 GB. Escalate to n2-standard-16 (same commands) only if the 30-minute sizing run fails S3 or S4 or engine CPU p95 exceeds 60 % (show-server-sizing.md §5–6). Rollback: the previous type, e2-standard-4; the disk cannot be shrunk | machine type, disk size |

## 3. Deploy the candidate (each rehearsal)

`SHA` = the full approved candidate commit.

1. Portal (migrations 021 and 022 are additive; signups keep working during the update):
   `gcloud compute ssh club66-sync --zone=us-west1-b --command="sudo bash /opt/club66/platform/infra/gcp/sync/install-sync.sh SHA"`
   Expect: `migrations up to date`, `portal health: ok`, `installed <first 7 of SHA>`.
2. Engine (start the server first if stopped):
   `gcloud compute ssh club66-engine --zone=us-west1-b --command="sudo bash /opt/club66/platform/infra/gcp/install.sh SHA && sudo systemctl daemon-reload && sudo systemctl restart club66-engine"`
   Expect: `Installed <first 7 of SHA> on SHA`.
3. Verify the effective configuration, not the defaults. `c66 state` must show:
   - `config.revision` equal to the full `SHA`, `config.fade_ms` 0, `config.bandwidth_test` true, `config.delay_s` as
     approved, `config.video_kbps` 4500, `config.audio_kbps` 256, `config.srt_latency_ms` 1500;
   - output `on`, about 30 fps, `killed_sources: []`, destination `Twitch · bandwidth test`.
   `c66 dests` shows Twitch only (Mixcloud off). The portal's revision (`sudo git -C /opt/club66 rev-parse HEAD` on
   `club66-sync`) equals its own approved SHA: since 10 Dec that is c422f45 for the portal, e4073fe for the engine.
4. Rehearsal event: in Event Studio, an event titled `REHEARSAL — not public`, never approved or published,
   registration unpublished; synthetic media only. Withdraw it after the rehearsal (the record stays for evidence).

## 4. Rollback

Triggers: a rehearsal case FAIL that the candidate caused, a failed health check after install, or Eron's instruction.
Rollback is a deployment of the previous recorded SHA (P1, or the last accepted rehearsal SHA), using §3 steps 1–3.

- Database: 021 and 022 only add a column set and two tables; the previous code ignores them. No restore is needed
  for a code rollback. Portal at c422f45 also has migration 023 (staff-coordinated intake): rolling the portal back to
  e4073fe is possible only while no staff-coordinated entry without a verified email exists; the reviewed rollback
  SQL fails closed otherwise (`platform/docs/staff-coordinated-intake.md`). Tested on a restore of the live database.
- Data restore only if data is damaged: stop the portal (`sudo systemctl stop club66-sync`), restore the P2 backup
  into a new database, verify, swap, restart. Do this only with Eron's instruction; record what was lost since the
  backup (signups after its time).
- Engine state (`/var/lib/club66`): a Stop or Kill latch survives a rollback on purpose. Clear it only with the
  normal authorized controls (`c66 resume`, `c66 reauth <input>`), never by deleting state files.

## 5. Freeze

After a rehearsal passes, that SHA is the show candidate. Until 19 December: no install on either server except that
SHA (re-install after a server rebuild) or an authorized rollback. Engine and portal must run the same SHA.

## 6. Evidence for each deployment

Date/time (UTC and PT); operator; previous and new full SHA for each server; P2 backup file; install output's last
three lines; effective `engine.env` (no secrets); `c66 state` and `c66 dests` output; any deviation from this
procedure and who authorized it.
