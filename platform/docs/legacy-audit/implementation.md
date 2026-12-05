# Implementation status: Public Experience & Event Studio, Partner Marks (5 December 2026)

Status means tested in code, not deployed. The portal and engine changes are on branch
`claude/club66-broadcast-platform-npwhhj` of `club66-overlays`. The club66.tv changes are on branches of `club66tv`;
only the artist-card security fix is on `main` (live).

| Requirement | Status | Evidence |
|---|---|---|
| EX-01 audit of the C66 Console and site | Done; the Console's location is open (director to confirm) | `README.md`, `security.md` |
| EX-02 create, duplicate and edit an event; distinct graphics without code changes | Built and tested | `test_event_studio_publishes_only_public_fields`, `test_graphics_packages_…`, `tools/studio_check.py` |
| EX-03 correct graphics live with no encoder restart or audio change; safe slate and stop independent | Built and tested | `studio_check`: approved correction applied live, same buses, no restart; cached across portal outage and engine restart |
| EX-04 independent music and VJ credits through a mid-set visual change | Built and tested | `timeline_check` (credit on, then cleared), `live_check` (live VJ credit), public `now.music` / `now.visual` |
| EX-05 approved metadata on site, share preview, portal and graphics; drafts never leak | Built and tested | Public API serves published events only; test asserts no emails, inputs or ingest data in responses |
| EX-06 stable share link before, during and after; replay private | Built, partly tested | `/live/<slug>` with server-rendered share metadata. Never offers a replay. Real share previews need the deployed domain. |
| EX-07 honest fallback, no false LIVE | Built and tested | Station state from engine reports (`test_station_state_…`). The club66.tv badge no longer starts as LIVE. |
| EX-08 opt-in reminder, calendar and unsubscribe; no viewer accounts | Built and tested | Double opt-in, `.ics`, one-click unsubscribe, reminders once (`test_subscribe_…`, `test_import_…`) |
| EX-09 permissions, caching, API outage, rollback, regression | Built and tested | Package cache and outage in `studio_check`; full regression run 5 Dec. Rollback: the club66.tv change is a branch; Netlify keeps previous deploys. |
| EX-10 accessible, responsive public controls | Tested at the current baseline | Design audit: 37 captures, 0 axe failures, no sideways scrolling. Full design pass pending. |
| PM-01 approved +S campaign, mark with clear disclosure, correct target | Built and tested with a test mark | The real +S vector, copy and destination await director approval |
| PM-02 website link without the broadcast layer, and the reverse; no in-video click claims | Built and tested | Surfaces are independent; the broadcast credit is labelled not clickable |
| PM-03 approved windows and surfaces only; expired, revoked and conflicting blocked | Built and tested | Eligibility rules; exclusivity refused at approval and hidden at runtime |
| PM-04 live suppress and emergency override, no restart, audited | Built and tested | `studio_check`: latched suppress and resume, emergency stop removes the credit, revoke, delivery log |
| PM-05 URL allowlist, asset sanitising, roles, no private data | Built and tested | `/go` redirects only to approved addresses; SVG allowlist (`test_svg_marks_are_sanitised`); director-only approvals |
| PM-06 delivery and click report with labelled denominators | Built and tested | CSV labels what each figure is and is not; test traffic excluded |
| PM-07 Mixcloud commercial permission, archive sponsor expiry, clean fallback | Not built | Needs Mixcloud's written permission terms; archive publishing has no sponsor layer, so it is clean by default |
| PM-08 placements in the design pass | Pending | The design pass |

**Still open:**
- **Club66.tv integration:** the club66tv branches `claude/security-archive-feeds` and `claude/station-integration` need your merge.
- **Deploy:** the server deploy needs your Cloud Shell run.
- **Live site wiring:** the site needs `/live/*` to reach the portal, which requires the portal to be live at sync.club66.tv.
- **Subscriber import:** the Netlify Forms export of `live-notify` (CSV) has to be imported at `/staff/audience`.
- **Director settings:** `SYNC_DIRECTOR_EMAILS` must be set.
- **adsurdam assets:** the real adsurdam +S mark, disclosure copy and destination.
- **Mixcloud:** written commercial permission (PM-07).
