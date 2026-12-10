# Staff-coordinated artist intake — isolated development draft
User direction 2026-12-10: Add Artist without an email; staff coordinate the contribution.
This branch is not the pinned December 18 release. No live schema changes or deployment approved.

- Blank email automatically selects staff coordination; an explicit selection works with a real email too.
- Staff review/confirmation, programme scheduling, existing staff upload/tracklist/rights checks and private connection settings are available; no fake email, artist session, auto booking or implicit archive/publication consent.
- Attach a real email later, with case-insensitive duplicate protection; verification remains artist-controlled. No name-based merging. Same-name no-email duplicates are refused within the event; two distinct acts sharing a name require distinct actual contact or staff reconciliation.
- Existing public verification and role checks stay in place. No mail without a recipient; unverified staff contacts receive only explicit verification mail. Staff-directed notices remain separate.
- Private connection settings require an allowed Director/programming/broadcast role and assigned input; do not share outside the assigned artist.
- No new rights override. Staff upload requires evidence and technical/rights review; live archive/publish remain off until appropriate permission is recorded.
- Migration 023 changes the email nullability and verification constraint: NOT rollback-compatible with the old application once staff-coordinated rows exist. Before any release, independently test migration on restored backup, staff access, portal/engine parity and rollback. Do not run an older portal against unverified staff-coordinated records without a reviewed data-preserving remediation plan. A fresh reviewed pinned candidate is required if adopted for Dec 18.
