# CLUB66 — 18 December: what is still open (11 December, 01:05 UTC)

Owner: Eron Surdam · Drafted by: Adrian Laurent · For: Eron, Nicolas Moreau, Sophia Weiss, Marcus Adler

## Done
- Release candidate e4073fe on the engine; portal c422f45 (e4073fe + staff-coordinated intake, Sophia accepted).
- Engine server n2-custom-10-40960, 100 GB disk; sizing 12/12; rollback revisions, backup and restore verified.
- Rehearsal tooling PR #16 at af0d497: exact-head CI green; Sophia accepted the method; final tooling sign-off with the soak.

## In progress
| Item | Owner | When |
|---|---|---|
| 8-hour soak (S1–S12, including the S6 memory trend) | runs on the server; `finish` by Adrian or Eron | ends ~08:53 UTC 11 Dec |
| Off-server archive of sizing and soak evidence, server parked, spend reconciled | `rehearsal.sh finish` | after the soak |
| Sophia's review of the soak verdicts | Sophia | after `finish` |
| If the S6 trend is above 100 MB/h: memory profile (`platform/infra/gcp/engine-memory-profile.sh`, read-only) | Adrian | before go/no-go |

## Needs a person or a decision
| Item | Owner |
|---|---|
| Director decisions D-01–D-09, including the confirmed window (19:00 PST), authorized destinations, safety delay, standby return, Mixcloud scope | Eron via Nicolas |
| Roles: Eron runs the show; Adrian technical backup (autonomous-Stop rule pending Sophia) | done / Sophia |
| Production-equivalent rehearsal R01–R12 (script V0.4) on the rehearsal server, with the named operators at Master Control; private speaker feed checks in R01/R06/R07/R11 | Broadcast Operator, with Adrian on call |
| Speaker feed: passphrase-only, port open during show hours; device chosen and tested in rehearsal R01 | Adrian (setup), Eron (device) |
| Merge path: PR #16 (tooling) into the release branch; PR #14 brought to the candidate or replaced | Eron |
| Show loops (~15 s, 1080p30 MP4) into the visual library: Eron delivers in Drive, Adrian ingests and tests | Eron / Adrian |
| Show-day go/no-go and going public on Twitch (TWITCH_BANDWIDTH_TEST=0): rights and safety sign-off | Eron |

## After the show
- Visual synthesis (C66-Q-003, Lab 003, media-library pivot): deferred by the Director; the show uses his own 15-second loops.
- install.sh names a branch after the commit ID ("refname is ambiguous" warning): deploy detached instead.
- Staff intake: one-time expiring link for sharing connection settings; a required note of how rights and consent were obtained off-portal.
- P-01 lossless programme record; F-06 picture fades; A-10 Continuity page cosmetics.
- Keyless, least-privilege engineering access to the project (Director, 10 Dec).
