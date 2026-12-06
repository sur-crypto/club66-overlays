# UX-01: audit of the current build

CLUB66-ADD-UX-2026-V1, sections 04–08. Build: branch `claude/club66-broadcast-platform-npwhhj`; the exact commit is in the
git log entry that adds or changes this file. Reviewer: Claude (automated agent). **Every score here is a pre-review
baseline. None of it is human-validated.** The addendum says automated agents cannot certify user experience, so each
surface stays "human validation pending" until a director or independent reviewer runs the journeys in section 4.

Evidence lives in this repository:

- `docs/design-audit/report.md` and `results.json`: 52 captures (16 screens × 375, 390, 430, 768, 1280, 1440 and 1920 px
  where applicable). Each capture has axe-core WCAG 2.2 A/AA, a keyboard tab-through, a 200% zoom reflow, target sizes,
  text sizes, console errors, and a lab performance proxy.
- `docs/design-audit/shots/`: the screenshots, with real fixture data (long and non-Latin names, two VJs, every booking state).
- Browser tests (Chromium, Playwright):
  - `tools/ux_signup.cjs`: signup errors with and without JavaScript, VJ clearance, valid submit;
  - `tools/ux_emergency.cjs`: the independent emergency page on a phone (10 checks);
  - `tools/console_clock.cjs` via `tools/timeline_check.py`: Master Control clock against a real engine (15 checks);
  - `tools/review_check.py`: visuals approval, portal to engine.
- Functional suites: portal pytest (56) and engine pytest (44); end-to-end checks gate1, live, timeline, studio, acquire,
  review, signal, delay and archive.

What this build could not test, recorded so it isn't mistaken for a pass:

- **Browsers:** only Chromium is installed in the build container. WebKit/Safari and Firefox runs are outstanding (UX-08).
- **Screen readers:** no screen-reader session was run. Semantic names were checked by axe and by reading the markup;
  VoiceOver and NVDA passes are outstanding.
- **Hardware and field data:** no real phone or touch hardware was used; touch was emulated. Performance figures are a
  lab proxy, not field Core Web Vitals.
- **People:** no humans were tested. Task-completion targets (≥ 90% unassisted) are unmeasured.

## 1. Route map

### Artist Sync portal (`sync.club66.tv`, FastAPI + Jinja)

| Route | Role | Job | Entry, exit and failure |
|---|---|---|---|
| `GET/POST /join/{slug}` | Musician, VJ (`?as=vj`) | Register interest for one transmission | Enter from club66.tv, social or an invitation. Exit to "Check your email". Errors show as a summary at the top plus inline messages, with and without JS. Closed, 404 and rate-limit pages. |
| `GET /verify/{tok}` | Musician, VJ | Confirm email (registration is not booking) | Opens the verified page. An expired or used link gives a 400 page that says to sign up again. |
| `GET/POST /login`, `GET /session/{tok}`, `POST /logout` | Everyone | Passwordless sign-in | A magic link opens the session. An expired link gives a 400 page. |
| `GET /me` | Musician, VJ | See every registration with its status and next action | Exits to the green room, files and withdraw. |
| `GET /me/registrations/{rid}/submit`, `POST …/uploads`, `POST /me/uploads/{sid}/complete`, `POST …/tracklist` | Musician (recorded), VJ (reel) | Upload a recording, artwork and tracklist; give rights | Resumable direct-to-storage upload with progress. Automatic technical check with plain-language findings. Re-upload replaces. |
| `POST …/withdraw` | Musician, VJ | Withdraw | Back to `/me`. |
| `GET /me/registrations/{rid}/live` (+ `/status`, `/ack`, `/test-request`, `/permissions`) | Live musician, VJ | Green room: connection details, readiness, cues, archive and publish permissions | Status polls every 1.5 s. Cues need acknowledgement. Says plainly when the studio is offline. |
| `GET /staff` (`?view=` queue tabs) | Staff | Triage signups: confirm, move slot, waitlist, decline, invite VJ, file approvals | Tabs: to review, files to check, live tonight, confirmed, waiting, out, all. CSV export. |
| `GET/POST /staff/registrations/{rid}`, `…/invite-vj`, `…/live`, `/staff/submissions/{sid}` | Staff | Change booking, technical and rights decisions | Back to `/staff`. Confirmation emails go out once. |
| `GET /staff/programme` (+ `/state`, `POST /slots`, `POST /staff/events/next`) | Programming | Two-lane running order (music and visuals) on one clock | Inline slot editors; the next monthly show is created from the series. |
| `GET/POST /staff/events/{slug}`, `POST /staff/graphics` | Director, Programming | Event Studio: public record, publish/withdraw, graphics package and revision approval | On-air card preview. Changing the time or link sends it back to draft. |
| `GET /staff/archive` (+ `.json`) | Staff | Read per-set archive and publish permissions | Read only. |
| `GET /staff/publishing`, `/staff/deliveries/{did}` | Staff | Mixcloud deliveries, automated or operator-assisted | |
| `GET/POST /staff/visuals`, `/staff/visuals/preview/{aid}.jpg` | Visual director | Approve or reject acquired clips | Decisions queue until the engine confirms them. |
| `GET /staff/audience`, `POST /staff/audience/import` | Staff | Transmission-notification subscribers (consent only) | The import takes live-notify consent only. |
| `GET /staff/partners` (+ sponsor, campaign, placement, `report.csv`) | Partnerships, Director | Partner marks: campaigns, placements, delivery report | Off until a director approves and the placement is switched on. |
| `GET /staff/resources` | Crew | Crew links (replaces the client-side passcode page) | Staff session required. |
| `GET/POST /staff/emergency` (+ `/state`) | Any staff | Independent stop, safe, dump, without Master Control | Works through the portal when the tunnel is down. Terminal and cloud-console routes are written on the page. |
| `GET /live/{slug}` | Public | Share page: upcoming, live, ended, interrupted | Links back to club66.tv. |
| `/public/v1/*`, `/go/{pid}`, `/s/confirm`, `/s/unsubscribe` | Public, club66.tv | Station state, events, .ics, placements, subscribe and unsubscribe (RFC 8058) | JSON API. Unknown paths now get JSON from the API and a designed 404 page in a browser. |
| `/engine/*` | Engine | Telemetry link and archive permissions | Machine only, bearer token. |

### Engine (Master Control, loopback through an SSH tunnel)

`GET /` (console), `/state`, `/audit`, `/preview.jpg`, `/preview-delayed.jpg`, `/thumb/{id}`, `/visuals/review`,
`/visuals/preview/{id}`. Commands go to `POST /command` (idempotent, actor-stamped) plus `/output/*`, `/archive/*`,
`/source/{id}/cue`, `/sponsor/*` and `/visuals/review`.

### club66.tv (Netlify, legacy site retained)

The editorial site and archive keep their URLs. The live badge and station line come from `/public/v1/station`, and
`/live/*` is proxied to the portal. It is audited separately in `docs/legacy-audit/`.

## 2. Journeys per role

Each row: primary jobs → critical actions → the failure and recovery path that has to work.

- **Musician (phone first).**
  - Jobs: sign up → confirm email → see status → (recorded) upload, tracklist and rights → (live) green room, connection
    test, cues.
  - Critical actions: rights consent; withdraw.
  - Must recover from: bad form input (keeps what was typed, summary plus inline errors); expired link (says how to get
    a new one); dropped upload (resumes); a failed technical check (says what to change, and lets them replace the file).
- **VJ.**
  - Same spine as the musician, but picture only: reel, tools, imagery clearance; nominated by an artist or applying
    directly.
  - Must recover from: sending sound (dropped, and the page says so); being unscheduled (the programme falls back to
    CLUB66 visuals).
- **Staff / Programming.**
  - Jobs: triage the queue → confirm and slot → check files → plan two lanes → create next month's show.
  - Must handle: slot conflicts, overlap and absent VJ; edits must never move the other lane or touch active output.
- **Director.**
  - Jobs: publish the event record; approve graphics revisions; approve partner campaigns; sign off rights and safety
    before anything goes public.
- **Broadcast operator.**
  - Jobs: Master Control (sources, automation, graphics, delay, recording, visuals) and the independent emergency surface.
  - Must handle: lost output, a stale engine, a lost tunnel. Stop must always be reachable.
- **Visual director.** Review acquired clips (flash check, licence, preview) → approve or withdraw → collections.
- **Partnerships.** Sponsor → campaign → placement (website, broadcast, archive permissions) → delivery report.
- **Public viewer.** club66.tv → live badge or share page → watch, add to calendar, optional reminder, archive.

## 3. Benchmark-to-pattern matrix

| Benchmark | Pattern | CLUB66 adaptation | Status |
|---|---|---|---|
| GOV.UK / Material 3 forms | Error summary at the top, linked to each field; inline message; field keeps its input | `_forms.html` error summary is focused and scrolled into view; the server repeats it without JS; the title gets an "Error:" prefix; `aria-invalid` and `aria-describedby` | Built; browser-tested |
| Material 3 navigation | Persistent top navigation with the current place marked | Staff nav bar with `aria-current`; Emergency always on the right | Built; no role awareness yet |
| Apple HIG | Hierarchy and clarity; 44 pt targets | 44 px minimum for header and standalone links, file and date inputs; 50 px fields; 56 px choices | Built; audit shows 0 targets under 24 px |
| IBM Carbon data tables | Dense, stable columns, filters, batch actions | Staff signup table with queue tabs and counts | Partial: no search, sort, density control or batch actions |
| Linear | Keyboard-first queue, contextual quick edit, ownership | Queue tabs, inline slot edit | Missing: search, shortcuts, owner and due date, a tracker |
| ATEM / OBS | Separate preview and programme; tally; immediate feedback | Programme monitor ("what viewers receive"), post-delay monitor, meters, on-air pill from engine telemetry only | **Gap:** no preview bus; command feedback is a toast that disappears, not a lasting pending / confirmed / failed / stale state |
| Google Calendar | Shared time scale, playhead, keyboard alternatives to drag | Two-lane timeline on one clock with a playhead; slot editors as form fields (no drag needed) | Built; conflict messages are server-side only |
| Apple Music | Artwork-led collections and metadata | Visual review cards with preview stills, credits, licence | Partial: no search, filter or tags; no undo |
| Nielsen heuristics | Structured review | Applied per surface in section 5 | Done (agent review) |
| WCAG 2.2 AA | Automated and manual | axe on 52 captures (0 rules failed); keyboard walk, zoom, targets | Automated done; screen-reader pass pending |
| Core Web Vitals | LCP ≤ 2.5 s, CLS ≤ 0.1 | Lab proxy: highest LCP 0.80 s (throttled phone), highest CLS 0.091 (emergency, below the buttons) | Lab only; field data not instrumented |

## 4. Workflow baseline (to be measured with people)

| Journey | Steps today (agent walk) | Measured by machine | Human measure pending |
|---|---|---|---|
| Musician signup on a phone | 4 fields + format + submit → email → verify | Errors seen with and without JS; valid submit reaches "Check your email" | Completion rate, time, error count |
| Recorded upload | Choose file → progress → check result → rights → done | Resume after interruption (portal tests); check findings in plain words | Whether musicians understand the LUFS findings |
| Live readiness | Green room → copy server → OBS → connection test | live_check end to end with SRT | Completion without crew help |
| Staff confirm and slot | Queue tab → row → datetime → Move slot / confirm | Portal tests; one confirmation email | Time per signup at 30+ signups |
| Operator emergency on a phone | Staff → Emergency → one press | `ux_emergency.cjs`: Stop is above the fold, doesn't move while status updates, one press, feedback beside the buttons, stale command flagged at 10 s | Drill with the director |
| Visual approval | Visuals → preview → approve | review_check: the engine applies it and confirms | Reviewer speed with 50+ clips |

## 5. Baseline scorecard per surface (agent pre-review, human validation pending)

Scale per the addendum: 0 absent, 1 broken, 2 incomplete, 3 functional with notable friction, 4 strong and tested,
5 exemplary and evidenced. Points = score / 5 × weight. No score here is above 4: the addendum forbids self-awarded full
marks, and nothing has had human or screen-reader validation.

| Category (weight) | Artist Sync (musician + VJ) | Staff ops (signups, programme, studio, partners, visuals) | Master Control | Emergency surface | Public share page |
|---|---|---|---|---|---|
| Workflow efficiency (20) | 3 | 3 | 3 | 4 | 3 |
| Information architecture (15) | 4 | 3 | 3 | 4 | 3 |
| Visual hierarchy and type (15) | 3 | 3 | 3 | 4 | 3 |
| Interaction and state (15) | 4 | 3 | 2 | 4 | 3 |
| Accessibility (10) | 3 | 3 | 3 | 3 | 3 |
| Responsive (10) | 4 | 3 | 3 | 4 | 4 |
| Performance (10) | 3 | 3 | 3 | 3 | 3 |
| Brand consistency (5) | 3 | 3 | 3 | 3 | 3 |
| **Total / 100** | **68** | **60** | **57** | **76** | **63** |

Why the scores are what they are:

- **Accessibility is 3 everywhere.** The automated results are clean, but the manual screen-reader evidence the
  addendum requires doesn't exist yet.
- **Performance is 3.** The lab proxy is good, but there is no field data, no WebKit, and no measurement on a real
  device or network.
- **Brand is 3.** The original design concepts (Design Direction D-01..D-09) have not been presented or approved, so
  consistency is with an interim system.
- **Master Control interaction is 2.** There's no preview bus, and command state isn't kept on screen.

**No surface meets the 90-point threshold. Every surface has categories below 4/5.** That's the honest baseline.

Hard gates checked:

- **Actual on-air state.** It comes only from engine telemetry, with no optimistic on-air status (verified in
  live_check and the console's code paths).
- **Emergency reachable under failure.** The portal page works without the console, and the terminal routes are
  documented on that page.
- **No rights or permission bypass found.** Partner marks fail closed, visuals need approval plus the flash check, and
  the archive needs per-set consent.
- **No blocked essential task found by the agent.**
- **No open critical accessibility failure in automated checks.** The screen-reader pass is still pending.

## 6. Deficiencies, prioritised

**Fixed during this audit** (with the before and after evidence):

1. Keyboard audit was measuring wrongly (0 stops, false traps). Fixed: it now starts from a fresh load, compares
   elements by identity, and walks date fields part by part. Every page is reachable in tab order with no traps.
2. Unknown address returned FastAPI's JSON 404 to browsers (no title, no language). Fixed: a designed page with a way
   on; APIs keep JSON.
3. Header and standalone links, date and file inputs were under 24 px. Fixed: 44 px rows; 0 small targets on 52 captures.
4. Console name fields had no focus ring. Fixed.
5. Phone layout shift: console 0.40, green room up to 0.17. Fixed: 0.004 and ≤ 0.06.
6. The emergency Stop button moved down while status loaded, needed a second press, and gave no feedback next to the
   buttons. Fixed and browser-tested. The console's Kill is now a single press too; the addendum forbids confirmation
   friction on stop and kill.

**Open, highest first:**

| # | Surface | Problem | Benchmark | Plan |
|---|---|---|---|---|
| P1 | Master Control | No preview bus: the operator can't see the next source before taking it | ATEM / OBS | UX-04: preview/programme pair; Take; tally on source cards |
| P1 | Master Control | Command state lasts only as long as a toast (1.8 s, or 4.2 s if refused): no pending, confirmed, failed or stale record beside the control | Addendum 03 | UX-04: per-control state chip plus a command strip; stale after 3 s without engine confirmation |
| P1 | Master Control | Alert banners appear above the workspace and push panels down during telemetry changes | Addendum 03 "stable layout" | UX-04: a fixed alert region |
| P1 | All | No screen-reader, WebKit or Firefox evidence | WCAG 2.2, addendum 07 | UX-08: install those browsers in CI; VoiceOver and NVDA scripts for the critical journeys |
| P1 | All | Original design concepts not presented; brand system is interim | Design Direction D-01..D-09 | Three concepts, director picks, then implement |
| P2 | Staff ops | No search, filter, sort or batch actions; no owner, due date or tracker | Carbon / Linear | Search plus filters on signups and visuals; batch confirm and approve; tracker (team brief) |
| P2 | Staff ops | Not role-aware: everyone sees every tool | Addendum 03 | Roles: Director, Programming, Broadcast, Partnerships |
| P2 | Staff ops | Row emphasis: "Move slot" is the filled primary button on confirmed rows, where it isn't the main task | HIG hierarchy | Primary only for the next action in each state |
| P2 | Programming | Conflicts are reported only after saving; there's no undo | Google Calendar | Check conflicts before saving; undo for slot moves |
| P2 | Event Studio | Graphics have preview and approve, but no take or rollback on air from the studio | Addendum 03 | UX-03 |
| P2 | Visuals | No search, filters, tags or undo; no unavailable-vs-unlicensed distinction in the list | Apple Music / addendum 03 | UX-05 |
| P2 | Partners | Empty states ("No placements.") give no next step | Nielsen #10 | Empty states with the first action |
| P3 | Artist Sync | `/me` shows four actions with similar weight; the next action could be stronger | Addendum 03 "persistent next action" | UX-02 |
| P3 | Artist Sync | Expired-link pages return 400, so the browser logs a console error; 410 would describe it better | HTTP semantics | UX-02 |
| P3 | Public | Share page is minimal: no player controls, reminder or partner disclosure on the page yet | Addendum 03 public | UX-07 |
| P3 | All | Core Web Vitals not measured in the field | web.dev | Consent-aware field measurement |

## 7. Component and state inventory

| Component | Where | States covered | Missing |
|---|---|---|---|
| Field (text, email, url, select, textarea, date, datetime, file) | base.html | default, hover, focus, error (`aria-invalid` + message), read-only | disabled styling, pending |
| Choice (radio or checkbox card) | base.html | default, hover, focus, checked, error | disabled |
| Button (`.btn`, `.sm`, `.ghost`, `.danger`) | base.html, console | default, hover, focus, armed (two-press) | pending/loading on submit |
| Error summary | `_forms.html` | hidden, shown and focused, linked to fields; server and client | n/a |
| Notice, status pill (`.status s-*`) | base.html | confirmed, waiting, declined, etc. (dot plus words, not colour alone) | n/a |
| Staff nav bar | base.html | current page, scrolls sideways on phones | role filtering |
| Queue tabs | staff.html | count, current, empty | keyboard arrow navigation (they're links today) |
| Data table (signups) | staff.html | populated, empty | sort, filter, density, selection |
| Two-lane timeline | programme.html | blocks, playhead, current | conflict marker, drag (optional) |
| Media card (visual review) | visuals.html | preview, missing preview, approved, rejected, pending engine, flash fail | search, tags, bulk select |
| Live meter and readiness rows | live.html, console | connected, waiting, no signal, too hot or quiet, offline | n/a |
| Emergency control | emergency.html, console dock | idle, armed (dump only), sent, waiting, confirmed, refused, not picked up | n/a |
| Toast | console | ok, refused | lasting command state (P1) |
| Clock (programme) | console | current and next per lane, held in Manual | n/a |

Loading, empty, permission-denied, timeout, disconnected and stale patterns:

- Built: "engine not reporting" (visuals, emergency, green room, console banner); sign-in-required redirects; expired
  links; empty queues.
- Missing: a shared loading skeleton (pages render on the server, so it is rarely needed); a timeout message on
  fetch-driven panels beyond "not responding".
