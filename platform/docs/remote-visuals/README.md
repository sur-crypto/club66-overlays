# Remote visual sources and automated acquisition: delivery, 5 December 2026

Addendum: Remote Visual Sources & Automated Media Acquisition V1.

The work extends the existing visual library and engine; it adds no new media database or router:

- Worker: `engine/club66_engine/acquire.py`.
- Registry: `engine/assets/visuals/sources.json`.
- Review: Master Control (`/visuals/review`).
- Server commands: `c66 acquire`, `c66 acquire-status`, `c66 acquire-intake`.
- Test: `engine/tools/acquire_check.py`, 20/20 passing (`acquire_check.log`).

## Acceptance

| | Status | Evidence |
|---|---|---|
| RV-01 registry seeded, per-source permissions and states | **Done** | 8 sources (see below), each with its grant text, source URL, date checked, approved delivery hosts, and state |
| RV-02 automatic acquisition into the library, with preview, metadata, checksum, rights and credit | **Done with an authorised fixture; creator connectors blocked here** | Fixture: 7-file pack plus a single file gave 5 clips, with 2 duplicates caught (exact and re-encoded), and an unsafe path and a script refused. Neb Motion: the worker reached Dropbox and was stopped by this session's permission rules (see Blockers). |
| RV-03 prefetch, looping and next-clip transition; music unchanged, no restart | **Done** | Approved clips alternate on the visual bus; the audio bus stays on the music throughout; the engine never restarts |
| RV-04 failure, expiry, cache limits, no unsafe re-entry | **Done** | A corrupted clip is not re-entered. All acquired files removed → CLUB66 local visuals, sound untouched. Over budget → least recently used unpinned clip evicted; pinned and CLUB66 clips kept. Rights expire at the next recheck. |
| RV-05 YouTube discovery only | **Done (mocked API)** | Candidates in `discovery.json` with `playable: false`; no YouTube media is ever fetched. The real channel needs an API key. |
| RV-06 operator control, visibility, credits, rights filter, audit | **Done** | Master Control review list (screenshot); approve and reject recorded in `acquisition.jsonl`. Approving a strobe clip still never puts it on air. Visual, Gate I, timeline, studio and live regressions pass. |

## Source registry (as seeded)

| Source | State | Path | Notes |
|---|---|---|---|
| Beeple, VJ loops page | approved source | **MediaFire packs: no supported automation** | Grant quoted from the creator page on 5 Dec: CC, commercial and non-commercial "in ANY form", audio rights retained. The CC version is not stated. Sample: MANIFEST, four.color.process, Brainfeeder (4 each). One-time pack download, then `c66 acquire-intake beeple <item> <pack.zip>`. |
| Beeple, YouTube | discovery only | YouTube Data API | Needs `youtube-api-key` in Secret Manager |
| Beeple, Vimeo | pending | creator-enabled downloads | Needs a Vimeo API token to list them |
| Neb Motion | approved source | **Dropbox shared folders (working path)** | "Can be used for both commercial & non-commercial work. No credit is due." Abstract Tunnels Vol. 2 and 80s Retro Sunsets Vol. 1 (3 clips each). Abstract Geometry Vol. 1: 14 creator-enabled Vimeo downloads, pending. Abstract Tunnels Vol. 1: no link on the page today. |
| VJs TV Loops 01 | pending | email delivery | Needs your review of the included licence and the delivery link. Nothing was accepted or sent. |
| Mantissa | pending | none | The creator page returns 404 (5 Dec); CC0 only per a secondary source |
| Visibox / spaceage.tv, Seenic | pending | none | Licences to inspect |

## Counts

| | Count |
|---|---|
| Creator assets acquired | **6 Neb Motion clips** (5 Dec, at the director's request): Colosol Tunnel, Sci-Fi Corkscrew Tunnel, Hyper Space Tunnel, Birdwave, Retro Orbs, Retro Wave. All 1080p sources and all pass the flash check (0.20–2.00 flashes/s). 79 MB normalised, from 1.2 GB of packs. |
| Creator assets approved | 0 (awaiting review in Master Control) |
| Fixture assets acquired | 5 |
| Fixture assets approved in the test | 2 |

These are actual library entries, not catalogue counts.

## Licence found inside the Neb Motion packs (binding terms)

The packs contain "Neb Motion VJ Loop License Agreement.pdf" (sha256 `b4b4e226…`), and it supersedes the web page:

- free and royalty-free for commercial and non-commercial projects;
- never redistribute or resell the clips;
- **the files may not be made available online**;
- no authorship claim;
- the bundled music is personal use only, and is excluded.

So acquired clips never go into this public repository (`.gitignore` guard) or into any public bucket or share. Private storage only: the engine server, the private bucket, or an unshared Drive folder. Public archive of shows that include the loops is not addressed by the licence, so archive use stays off until confirmed.

## Safety findings fixed today

- **Flash counter undercounted flashes.** The flash counter (shared with the CLUB66 library builder) missed flashes in clips that start bright, scoring a 5 Hz full-field strobe at 0.00. It's fixed, and the strobe now scores 4.88 and is refused. All six CLUB66 clips were re-measured: all still pass, at 0.00 to 0.42 flashes/s against a limit of 3. Their stored evidence is updated.
- **Missing or corrupted files stayed playable.** The engine only re-checked clip files when the library manifest changed, so a deleted or corrupted file could keep being selected. Readiness is now re-checked every 5 seconds, re-hashing only changed files.

## Storage and network (estimates)

**Neb Motion:** each Dropbox pack is downloaded once as a whole folder zip, size unknown until fetched; roughly 0.5–2 GB if H.264. Only 3 clips per pack are kept.

**Beeple:** MANIFEST is 2 GB; four.color.process and Brainfeeder are smaller.

**Kept clips:** normalised clips (1080p, H.264, CRF 20, no audio) take about 2–8 MB per 10 s. The first sample of 18 clips is roughly 50–300 MB. The cache budget defaults to 20 GB; Drive or the private bucket can hold masters if needed.

## Blockers and what is needed

1. **Real creator downloads (resolved for Neb Motion on 5 Dec).** Network access was widened (with your approval), but this session's permission rules then refused the download itself twice. Options:
   - run `c66 acquire nebmotion` on the engine server after deploy; it has normal internet access, and this is the intended home of the worker;
   - or allow the download in this session's permission settings and I'll run it here.
2. **MediaFire (Beeple):** refuses automated clients (HTTP 403, 5 Dec); the worker does not disguise itself to get round that. A person downloads each pack once in a browser (MANIFEST, four.color.process, Brainfeeder), then runs `c66 acquire-intake beeple <item> <file.zip>` on the engine server. The same checks apply, and 4 clips are kept per pack.
3. **YouTube:** an API key in Secret Manager as `youtube-api-key` (discovery only).
4. **Vimeo:** an API token, to list creator-enabled downloads (Neb Motion Abstract Geometry, Beeple).
5. **VJs TV:** your review of the licence and the delivery link. **Mantissa:** the creator's current grant.

Every acquired clip waits for review in Master Control. A standing approval for a named source and items is possible, but only once staff record it in the registry.
