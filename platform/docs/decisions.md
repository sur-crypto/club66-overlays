# Decisions

Short records of choices made at inception. Change them with a new entry, not by editing old ones.

## D-001 Code lives in `club66-overlays/platform/`
The overlays repo is the only CLUB66 repo on GitHub, and the overlays are part of
the broadcast output. Platform code sits in `platform/` so overlay URLs at the
root do not move. Spec AT-10 requires a CLUB66-controlled repo; if the director
wants a dedicated `club66-broadcast` repo, move `platform/` there unchanged.

## D-002 Stack follows spec §10
Next.js/React, FastAPI, PostgreSQL 16, MediaMTX, GStreamer, FFmpeg, WebRTC
preview, S3-compatible storage, Docker on Linux. No custom transport.

## D-003 The engine is the authority on safety
Safety rules live in the media plane (`club66_engine`), not the API or UI, so
they hold when the control plane is down (§04, §09).

## D-004 Domain logic is pure and tested first
Engine rules, rights resolution, event lifecycle and the scheduler tick are pure
Python with no I/O. They are the parts where a bug puts the wrong thing on air,
so they are unit-tested before any UI exists.

## D-005 Fail closed everywhere
Unknown rights, unknown destination, unknown engine state or missing operator
resolve to blocked / safe output.

## D-006 UTC storage, local display
`timestamptz` and timezone-aware datetimes only; naive datetimes are rejected.
Display in America/Los_Angeles or the artist's IANA zone.

## D-007 Secrets never in the database or repo
Stream keys and destination keys are secret-manager references (`secret_ref`).
Invitation tokens are stored hashed.

## D-008 Media proof of concept before UI
Per §14, Gate I (media engine) must work before dashboard work expands.

## D-009 Artists choose contributions, not destinations
Per brief 02A, the signup records a contribution type (live audiovisual DJ set,
live audio-only set, prerecorded DJ mix, original productions, cleared
audiovisual performance). Distribution to Twitch, Mixcloud or elsewhere is
decided by CLUB66 from the rights matrix and never appears as an artist choice.
Migration 003 renames the earlier participation formats in place.

## D-010 Genre tags are free-form; a VJ nomination is only a nomination
Genre/style tags are the artist's own words (up to 8), used to inform visual
selection and never to filter bookings. Choosing "I'm bringing a VJ" stores a
name and optional email for staff; it creates no account, sends nothing to the
VJ and grants no ingest access. The VJ gets a separate verified invitation once
staff approve the pairing (addendum 06).

## D-011 Visuals: one player, eligibility first, automation subordinate
The visual programme is a single picture-only input (`visual:player`); clip
audio is discarded at the decoder, so it can never reach the music bus. Visual
mode, collection and hold are operator-only; automation may only advance clips
in Auto/Curated while not held, and an operator's cue latches Manual until the
mode is set back. Selection filters before it ranks: only approved,
checksum-verified, photosensitive-safe clips with live-use rights for this
destination that have not expired can be chosen, and the engine re-checks the
clip on air every half second (library edits are picked up automatically).
Unknown destinations get nothing. A visual-only kill purges the player and
blocks it until allowed again, without touching sound or other sources.

## D-012 Photosensitivity is measured
Generated clips are checked frame by frame for flashes (opposing brightness
changes of at least 10% of full range, per region of a 4x4 grid, under 3 per
second) and capped at about 55% brightness. A clip that fails is marked not
photosensitive-safe and cannot play. Third-party clips need a formal test
before approval; the flag is never set by hand without evidence.

## D-013 The network connection is not the programme
The programme pipeline (sources, compositor, encoder) never holds the network
connection. Its FLV output goes to a relay with its own small pipeline
(appsrc -> queue -> rtmp2sink) that connects asynchronously, judges health
from bytes actually sent, and on a drop or a 15-second stall rebuilds only
itself: 1, 2, 4 ... 30 s apart, at most 10 times in a row (forgotten after a
minute of good connection), then it waits for an operator. A new connection
starts with the stream headers and a keyframe. Stop closes the connection and
the latched stop keeps it closed across restarts until an authorized Resume.

## D-014 Per-artist stream codes, enforced by the engine
Each confirmed live artist's SRT stream ID is an HMAC of the engine-link secret,
the registration and a generation number: nothing reusable is stored, and a new
generation withdraws the old code. The engine's SRT listeners authenticate every
caller against the hashes and windows the portal sends (connection test, or 2 h
before the slot to 30 min after). The engine saves the last hashes and enforces
expiry by its own clock, so a portal outage never interrupts an allowed artist;
a withdrawn or expired code's connection is dropped. The shared passphrase still
encrypts the link. Without a portal link the engine behaves as before.

## D-015 Safety delay in the encoded domain, dump to a parallel safe encode
Raw 1080p frames for 20 s would need ~2 GB, so the delay holds the encoded FLV
tags instead. To dump without a gap, a second cheap encoder always encodes the
safe slate and silence (only when a delay is set); its tags for the dumped span
replace the programme's, starting at a safe keyframe with their own codec
headers and timestamps mapped onto the programme's. The programme resumes only
with frames encoded 0.8 s after the dump (frames already in the compositor are
the old picture), at a forced keyframe after its codec headers. Released
timestamps are kept strictly increasing per stream. All outputs (Twitch or
file) now go through one tap and output stage, with or without a delay.

## D-016 Flashing: warn, not block (Director, 20 December 2026; supersedes the blocking part of D-012)
The Director's decision: blocking strobes is excessive for music-led programming; a warning suffices, on the
club66.tv event page only ("it's only going on Twitch and Mixcloud live ... wherever minimal as needed").
CLUB66_FLASH_POLICY, default `warn`:
- Measurement stays everywhere: every clip is measured at admission, and the Visual Booth and the output monitor
  measure every frame. A clip with no measurement still never plays.
- Loops: a clip measured at 3 flashes/s or more may be approved and play. It is marked flashing (amber rate) in the
  loop library, Master Control's review and the portal's review. Nothing changes its approval automatically.
- Visual Booth (booth line): frames over the limit are sent, counted as warnings, and shown on the flash pill.
- Output monitor (booth line): when the programme flashes over the limit, Master Control shows a warning while it
  lasts (cleared after 15 s calm) and records it. Nothing is cut, the safety delay is not replaced, the booth is
  not latched.
- Viewers: club66.tv event page (`/live/<slug>`) says "Contains flashing lights and strobe effects." before Watch;
  the public API carries the same line (`photosensitivity`). Correction (standards peer review, 20 Dec): Twitch's
  seizure warning is a page in its legal and accessibility section, not something shown before a stream, and
  Twitch's content labels have no flashing label. Viewers who arrive on Twitch or Mixcloud directly, or join
  mid-show, do not see the event page; an on-stream notice is under review with the Director.
- Measurement (fixed 20 Dec, standards peer review): the rate is now the worst one-second window over the whole clip
  (it was a cell's flashes divided by the first 60 s, so a short burst averaged out), with saturated red counted on
  its own as in the booth's gate. Clips measured before are re-measured with `acquire remeasure`.
- Only the flash limit is relaxed: a clip never measured, or refused for anything else (CLUB66's brightness cap),
  stays refused; a standing grant never approves a flashing clip (engineering peer review, 20 Dec).
`block` keeps the earlier behaviour exactly (no clip at 3/s or more; booth withholds and latches; output monitor
cuts to the station loop and replaces the delay) and stays tested. The operator's Kill is unchanged and is the
answer to anything clearly harmful. Engineering note: this lowers protection for photosensitive viewers to a
warning; recorded at the Director's instruction for Sophia Weiss's review before any deployment.

- Director's decisions on the peer review (20 Dec, recorded in docs/design/flash-warning-peer-review.md): "wtc" was a
  typo for "etc" (no content notes); saturated red warns like any flashing (not stopped); no on-stream notice: "i
  prefer baked into the portal not on screen if the distribution channels already address this issue"; nothing added
  to the Twitch title or panel or the Mixcloud description. Engineering's note for that condition: the review found
  neither Twitch nor Mixcloud shows a flashing warning before or during a stream (Twitch's is a legal page), so the
  event page is the only viewer-facing warning; viewers arriving on Twitch or Mixcloud directly do not see one.

## D-017 Event Studio is one tab page per part (amendment CLUB66-ENG-AMD-2026-01, 21 December 2026)
Details, Artwork, Graphics, Signup, Continuity and History are separate staff pages under one tab bar (the artist
pages' component), with the event's state and its actions above the bar on every tab and the approved save bar per
tab. Amends the single page with phone folds (round 2) and the one page-wide save bar (round 5). The Graphics preview
updates as you type, text only (Experience addendum 03). No engine, database or public change. Approved by the
Director on condition the team agrees; engineering approved; effective when independent review (Sophia Weiss) and
records (Marcus Adler) sign the amendment.

## D-018 Live content first on staff phones (amendment CLUB66-ENG-AMD-2026-01, 21 December 2026)
While a show is on, Show night on a phone leads with the On air element and each lane's live set: the picker folds to
"tonight's show · change", the clock joins the title line, finished sets fold per lane (kept across the automatic
refresh), and the "Music next / Visuals next" lines are not shown (NEXT is the row below). Today shows On air first
while something is on air. The same controls do the same things; only their order changes. Amends round 1's "now and
next with countdowns" on phones. Same approval and conditions as D-017.

## D-019 Amendment 01 after its independent review (V1.1, 20 December 2026 PT)
Sophia Weiss's review (conditional approval) changes D-017 and D-018 as follows. Every Event Studio tab guards unsaved
changes, and the state buttons (Approve, Publish, Make the next show, Take off club66.tv) are stopped while anything on
the tab is unsaved: they act on what is saved. On a phone during the show only music's "next" line goes; the Visuals
line stays, and NEXT counts down on its own row. A finished set folds two minutes after it ends. Checks 8–10 added.
Her sign-off is recorded as approved on her stated terms; release still needs records (Marcus Adler) and the gates in
the amendment's section 6.

## D-020 Edits to a published event are held until published (20 December 2026 PT)
Raised by both round-11 independent reviews (Event Studio addendum 03: "separate draft from approved/published
state"); the Director said "fix". On a published event, changes to its public fields (title, subtitle, series,
edition, description, public link, start, end) are saved in `event.pending` (db/027) and are not public: club66.tv, the
public API, Today and Show night keep the published values. Event Studio shows "Unpublished changes" with "Publish
changes" and "Discard changes"; the Details form shows the held values. This replaces "a time or link change takes the
event back to draft", which took the whole public page down. Draft, approved and withdrawn events are edited directly,
as before. The graphics choice keeps its own approval. Built in development; db/027 runs with the next deployment.

## D-021 A published event's flyer is held like its details (20 December 2026 PT)
Round-11 fourth independent review: a new, poster-made or removed flyer went public at once while the Details fields
waited for "Publish changes". On a published event the flyer change is held in `pending_flyer` (db/027, extended; its
rollback drops the columns) and `pending->>'flyer'`; "Publish changes" applies it, "Discard changes" drops it, and the
Artwork tab shows the held flyer as "not public yet". Same approval as D-020.
