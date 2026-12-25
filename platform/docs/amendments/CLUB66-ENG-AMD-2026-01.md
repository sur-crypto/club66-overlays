# CLUB66 — Amendment 01: Event Studio in tabs, live content first on staff phones

CLUB66-ENG-AMD-2026-01 · V1.1 · Development amendment · Staff portal only (no engine, database or public change)

Owner: Eron Surdam (Director) · Drafted by: Adrian Laurent (Engineering) · Reviewed by: Sophia Weiss (independent
review; conditional approval, conditions met in V1.1, see section 8) · Recorded by: Pending (Marcus Adler) · Approved by:
Director, 20 December 2026 PT (21 December UTC), on condition the team agrees · Effective: in development from
20 December PT (Director's instruction); for release, when records signs and the release gates in section 6 pass ·
Plan: `docs/release/round-11-plan.md` · On Drive in 06_OPERATIONS, beside the addenda:
[V1.1](https://docs.google.com/document/d/12k-rB4YHlk6mgsXYsnp6u96ZVysvnw5sCweGPyRigCw/edit); previous version:
[V1, as reviewed](https://docs.google.com/document/d/1vQWOiQEYDlf0FHzADDWHODiPDpF_C08NzREGZ-lwSyw/edit)

Dates are Pacific (PT), the station's operating time, with UTC where a record was stamped in UTC.

## Revisions

| Version | Date (PT) | Change |
|---|---|---|
| V1 | 20 Dec 2026 | Filed after the Director's conditional approval |
| V1.1 | 20 Dec 2026 | Independent review (Sophia Weiss): section mapping confirmed (1.1); A3 keeps the other lane's "next" line and a countdown on the NEXT row; finished sets fold two minutes after they end; state buttons guarded against unsaved changes on every tab; checks 8–10 added (section 6); her answers recorded (section 8) |

## 1. What this amends

The specifications themselves are **not** changed: this amendment works inside the Experience addendum
(CLUB66-ADD-EXPERIENCE-2026-V1) and the Design addendum (CLUB66-ADD-DESIGN-2026-V1), as section 4 shows. It amends
three development decisions made in rounds 1, 2 and 5 of the December development batch
(`docs/release/dec20-development-batch.md`):

| # | Earlier decision | Round | Amended to |
|---|---|---|---|
| A1 | Event Studio is one page; on a phone each section folds under its heading (6,288 → 984 px). | 2 (20 Dec, the phone round; not a separately listed approval) | Event Studio is one tab page per part: Details, Artwork, Graphics, Signup, Continuity, History. No phone fold pattern. |
| A2 | One save bar for Event Studio's details, graphics and signup, on one page. | 5 (approved as an interface change) | The same save bar on each tab, for that tab's form. Its behaviour is unchanged: names what is unsaved, Ctrl/Cmd+S, asks before leaving, keeps input when a save fails. Every tab guards unsaved changes, and the state buttons above the tabs are stopped while a change is unsaved (V1.1). |
| A3 | Show night: both lanes, "now and next with countdowns" above the running order, at every width. | 1 (20 Dec) | On a phone, while the show is on: the clock moves into the title line; music's "next" line is not shown (NEXT is the row below the live set, and counts down on that row); the Visuals "next" line stays on the first screen and leads to its lane (V1.1); the picker folds to "Change show". At every width while the show is on, finished sets fold per lane, two minutes after they end (V1.1). Desktop otherwise unchanged. |

It also adds one thing the Experience addendum asks for and the portal lacked:

| # | Addition | Spec |
|---|---|---|
| B1 | The Graphics tab's preview updates as you type (card label, sub-line and its fill-ins, accent), as text only. | EXP 03: "template variables with live preview"; "Do not execute arbitrary untrusted HTML or scripts" |

And one ordering change on Today:

| # | Change |
|---|---|
| B2 | While something is on air, Today shows the On air element directly under its heading, before the "Next show" lines. |

### 1.1 The seven sections and the six tabs (independent review, clarification)

Nothing is dropped. The seven sections of the one-page Studio (its section bar: Details, Flyer, Poster, On air,
Graphics, Signup, History) become five tabs, and Continuity, which was a separate page reached by a button, becomes the
sixth. The state block (Draft / Approved / Published and its buttons) was above the sections and is now above the tabs.

| One-page section (before) | Tab (after) |
|---|---|
| Event details | Details |
| Flyer | Artwork |
| Lineup poster | Artwork |
| On-air preview | Graphics |
| Graphics package (with revisions) | Graphics |
| Signup | Signup |
| History | History |
| Continuity & Fallback (separate page) | Continuity |
| State and its buttons (above the sections) | Above the tabs, on every tab |

## 2. Why

Three rounds of polish left the independent staff score flat (70.5, 68.5, 70). The round-10 captures show two causes:

- **Event Studio** is 4,128 px tall at 1280, with seven sections.
- **Show night on a 390 × 844 phone** puts the on-air artist's cue buttons at 1,070 px and the next artist at 1,290 px.
  Neither is on the first screen during a show.

## 3. What does not change

- Every save and action posts to the same address and does the same thing. Only the page it returns to changes.
- `/staff/events/{slug}` stays the Studio's address (its Details tab). Old section anchors are sent to their tab.
- The cue rules and the cue buttons; Master Control; the Emergency page; the On air element's wording.
- Draft, approved and published states; who can approve, publish or take an event off club66.tv.
- The engine, the database, the public API and club66.tv.

## 4. Conformance to the specifications

| Spec clause | How this amendment meets it |
|---|---|
| EXP 03: extend the one event record; no second event database | No database change |
| EXP 03: separate draft from approved/published | The state and its buttons sit above the tabs on every tab, and act only on what is saved |
| EXP 03: versioned packages, rollback, audit trail | Graphics tab keeps revisions with take and roll back; History tab keeps the full log |
| EXP 03: template variables with live preview | B1 |
| EXP 03: no arbitrary HTML or scripts | The preview writes text only (no HTML is parsed); the server refuses `<` and `>` and any unknown fill-in, and accepts only the five palette accents |
| DES 03: operations as structured, practical tools | One part of the event per page, one form per tab |
| DES 05: tabular figures for clocks | The clock in Show night's title line uses tabular figures |
| DES 06: live execution view; music and visuals equally legible | Both lanes keep the same treatment; finished sets fold in each lane alike; the other lane's next stays on a phone's first screen |
| DES 08: WCAG 2.2 AA; keyboard; target sizes; no animation on critical controls | Tabs are links marked with `aria-current="page"` (no scripted tab widget); folds are native disclosure elements; 44 px targets on a phone; no animation |
| DES 08: interrupted sessions; useful error recovery | A failed save keeps what was typed and says why; leaving or pressing a state button with unsaved changes stops first |
| DES 09 / D-07: reusable components, no duplicate UI families | Reuses the artist pages' tab bar, the approved save bar and the one disclosure marker; removes the Studio's separate phone fold pattern |

## 5. Risks and rollback

| Risk | Control |
|---|---|
| A bookmark or redirect lands on the wrong part of the Studio | Anchor-to-tab mapping; the two signup actions return to the Signup tab; a browser check covers each old anchor |
| Show night's 5-second refresh closes a fold the operator opened | Fold state is carried across refreshes; a browser check runs two refreshes that replace the lane |
| Approve or Publish pressed with edits unsaved, publishing the saved version (review, Q1) | The state buttons are stopped while anything on the tab is unsaved, and say so; nothing typed is lost (check 8) |
| A set finishing moves rows under an operator's finger (review, Q2) | A finished set folds two minutes after it ends; a row or lane under the pointer or keyboard focus is never replaced (as before) |
| A change creeps into the engine, the database or public pages | Out of scope. If one becomes necessary, work stops and it comes back as a new amendment |

Rollback: revert the round-11 commits. There is no data or schema change to undo, and the old Studio address
still works.

## 6. Acceptance

Browser checks in the audit (`tools/design_audit_interact.cjs`), with a real test stream on air:

| # | Check |
|---|---|
| 1 | Every Studio tab under 1,600 px at 1280; nothing scrolls sideways at 390 |
| 2 | A forced failed save keeps what was typed and says why; leaving a tab with unsaved changes asks first; Ctrl+S saves |
| 3 | The Graphics preview follows what is typed, with the engine's fill-ins |
| 4 | Links to the old sections land on their tab |
| 5 | Show night at 390 × 844 during the show: the live artist's cue buttons on the first screen |
| 6 | Finished sets fold, and stay as left across two refreshes that replace the lane |
| 7 | Today at 390 during the show: On air within the first 300 px |
| 8 | (Review) Approve / Publish / Take off with a change unsaved is stopped, says why and keeps the input; leaving a tab asks and keeps the input if cancelled |
| 9 | (Review) Markup typed into the card (`<img src=x onerror=…>`) is shown as text and never runs; an accent outside the palette changes nothing |
| 10 | (Review) At 390 × 844: six tabs with 44 px targets, the chosen tab in view, a fade where more is hidden, the form on the first screen; with an 80-character event title the clock stays on its line and the cue buttons on the first screen; NEXT counts down on its row and the other lane's next is on the first screen |

Release gates: all ten checks pass; the full portal tests exit zero; the full audit is published whole; a fresh
independent post-build review.

## 7. Sign-off

| Role | Name | Decision | Date (PT) |
|---|---|---|---|
| Director | Eron Surdam | Approved, on condition the team agrees: "yeah as long as the team is onboard is you ok it and file proper docs? amendments etc?" Then: "and start the development". | 20 Dec 2026 |
| Engineering | Adrian Laurent | **Approved**, on the conditions in section 5: staff portal only, revert-only rollback, commits gated on the tests and the checks in section 6 | 20 Dec 2026 |
| Independent review | Sophia Weiss (Research & Intelligence) | **Conditional approval**: concurs with the architecture; 3 pre-release checks and 1 clarification. Her terms: once the section mapping is confirmed and checks 8–10 are in the plan, her sign-off is recorded as Approved, with release still gated on the checks, zero-exit tests and a fresh post-build review. Both conditions are met in V1.1 (1.1; section 6 and the plan), so it is recorded as **Approved on those terms**. | 20 Dec 2026 |
| Records | Marcus Adler | Pending | |

Building in development started on the Director's instruction. Nothing from it is released or deployed until records
signs and the release gates in section 6 pass; if the amendment is declined, the round-11 commits are reverted.

### Asked of records (Marcus Adler)

1. File this as CLUB66-ENG-AMD-2026-01, noting the time zone (dates here are PT), and mark the three earlier
   decisions in section 1 as amended by it.
2. Confirm that the formal runbook needs no change: Show night keeps the same controls in a different order on phones.

## 8. The independent review and engineering's answers

Sophia Weiss, review of 20 December 2026 PT (21 December UTC). Disposition: conditional approval.

| Point | Engineering's answer |
|---|---|
| Q1: tab architecture | Concurs; no change. |
| Q1: approval-state hazard | Confirmed and fixed. Approve, Publish, Make the next show and Take off are stopped while anything on the tab is unsaved, with "… uses what is saved. Save your changes first, or undo them." Building it also showed that Artwork and Continuity had no unsaved-changes guard at all: every tab has it now. Check 8. |
| Q1: seven sections, six tabs | Section 1.1: nothing dropped; the state block was above the sections. |
| Q1: six tabs at 390 px | One row that scrolls sideways (no wrap), 44 px targets, the chosen tab scrolled into view, a fade only at an edge with more beyond it. Check 10. |
| Q2: the other lane's "next" | NEXT now counts down on its own row. On a phone only music's "next" line goes; the Visuals line stays on the first screen and leads to the lane. A station loop between two sets is a row like any other: it is what NEXT marks, so nothing sits between the live row and NEXT. Check 10. |
| Q2: layout shift on the 5 s refresh | A finished set folds two minutes after it ends, not at the moment cues are pressed. A row or lane under the pointer or keyboard focus is never replaced (unchanged). The picker's fold is outside the refreshed part, so a refresh cannot close it. |
| Q2: clock beside the title | The clock sits beside the fixed heading "Show night", not the event's title, which keeps its own line and wraps whole. Check 10 serves an 80-character title (the Studio's limit) and measures both. |
| Q3: checks 8–10 | Added to section 6 and the plan. |
| Note: B2 (Today) | No change. |
| Note: time zone | Dates in this record are PT, with UTC where a record was stamped in UTC. |
