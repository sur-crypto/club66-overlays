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
| Roles: Eron runs the show; Adrian technical backup; engineering-action rule v3 signed (audit §23) | done |
| Production-equivalent rehearsal R01–R12 (script V0.4) on the rehearsal server, with the named operators at Master Control; private speaker feed checks in R01/R06/R07/R11 | Broadcast Operator, with Adrian on call |
| Speaker feed: passphrase-only, port open during show hours; device chosen and tested in rehearsal R01 | Adrian (setup), Eron (device) |
| Merge path: PR #16 (tooling) into the release branch; PR #14 brought to the candidate or replaced | Eron |
| Show loops into the visual library: six Fosfora loops loaded 11 Dec (audit §33); the seven `club-continues-*` loops still to load (Drive for desktop timed out; load from a browser download) | Adrian |
| Design changes after the freeze (refined cards, card repeat, up next, partner credit): Director picks Line or Glass; Sophia reviews the package; a new candidate passes its gates before air | Eron / Sophia / Adrian |
| Show-day go/no-go and going public on Twitch (TWITCH_BANDWIDTH_TEST=0): rights and safety sign-off | Eron |
| TWO YEARS event record: end time says 23:00 PT (4 h) but the show is about 8 h; correct it in Event Studio (club66.tv shows it) | Eron |
| TWO YEARS graphics package in Event Studio: approve one (sub line e.g. 'TWO YEARS · club66.tv') so the cards do not fall back to the station default | Eron |
| ~~On-air station screens in e66ae4c carry 'FRIDAY SESSIONS'~~ Done: candidate 157fbc2 carries the TWO YEARS screens (audit §25–§27) | — |
| Twitch DJ Program: confirm the CLUB66 channel's enrolment and terms (music licensing for DJ streams) before going public | Eron |
| **MUST for the 18th: load the eight prerecorded sets onto the engine.** Tool built 11 Dec evening: `platform/infra/gcp/load-sets.sh plan|load|verify <event>` (running order → approved recordings or admitted renders; streamed to the engine with size/MD5 checked against storage and SHA-256 recorded; settings backed up; `--drop-mocks`; no restart; dry run unless `--apply`). Until then no portal-to-engine path existed. After Monday's intake: copy approved mixes (or beat-synced renders) to `/var/lib/club66/media` with checksums, add `--file <artist>=…` to the engine settings, restart before doors, verify the sources, point running-order slots at `file:<artist>`. Remove today's mock sets (audit §35) | Adrian |
| TWO YEARS running order is empty (0 music, 0 visual slots on 11 Dec). Fill it so the engine takes each artist on time; visuals rotate automatically across the approved pool (every 30 s, no repeats of recent clips) | Eron |
| California palms / coast / mountains (Drive 'California Atmospheres — REVIEW ONLY', batches 009–011): CC BY 2.0, credit required; admission review (rights, credits vs §22 no-on-screen-credit ruling, photosafe) before any air use | Adrian / Sophia |

## After the show
- Visuals per artist (Director, 11 Dec): never one fixed look per artist. Let the Director pre-choose several looks per artist (a set of collections or clips, varied across the set), tag the clips so automatic mode can match an artist's portal tags, and keep manual override in Master Control at any time. Today the running order's visual lane takes one source per slot and automatic mode rotates the whole approved pool.
- Confirmation assigns the programme slot (Director, 11 Dec evening): **built (challenger, not deployed)**. Confirm / Move slot on the staff artist panel takes a set length and "Place in the running order" (on by default for music): one transaction creates or moves the artist's music slot (recorded set plays `file:<set name>`, live plays its live input), refused with nothing saved and no email on an overlap, a duplicate file name, a started slot or a live artist without an input. Waitlist, decline and back to review take the artist out of the running order. The panel describes the slot and flags a confirmed time that differs from the running order.
- Staff edit of a registration's format (live / recorded): **built 11 Dec evening (challenger, not deployed)**. Edit artist now offers the formats of the same kind (music stays music, VJ stays VJ) that the event takes; refused while the contribution is in the running order; moving away from a live format releases its live connection; recorded in staff activity. Ships with the next portal candidate after exact-head CI and review.
- Visual synthesis (C66-Q-003, Lab 003, media-library pivot): deferred by the Director; offline open-source loops cleared instead (audit §22).
- Animated graphics layer: the engine plays pre-rendered transparent animations (stinger, animated cards, Director's own After Effects stingers and idents); trial in `platform/docs/design/package/`.
- Instagram: vertical clips (Reels) from the archive first; an Instagram Live trial (one hour, vertical layout) later. Limits: per-session stream key, a time limit of about 1 to 4 h, 9:16 framing, professional account, and Meta's music rules for recorded music (a set may be muted or ended).
- YouTube: no DJ licensing found (Content ID can block a live set); use it for cleared highlights, artists' originals, non-music programmes. Engine already supports it as the second destination (one slot, Mixcloud for now).
- Per-artist second line on the card (city or genre): a portal field.
- install.sh names a branch after the commit ID ("refname is ambiguous" warning): deploy detached instead.
- Staff intake: one-time expiring link for sharing connection settings; a required note of how rights and consent were obtained off-portal.
- P-01 lossless programme record; F-06 picture fades; A-10 Continuity page cosmetics.
- Keyless, least-privilege engineering access to the project (Director, 10 Dec).
