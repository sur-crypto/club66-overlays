# CLUB66 — Amendment 01: Event Studio in tabs, live content first on staff phones

CLUB66-ENG-AMD-2026-01 · Development amendment · Staff portal only (no engine, database or public change)

Owner: Eron Surdam (Director) · Drafted by: Adrian Laurent (Engineering) · Reviewed by: Pending (Sophia Weiss) ·
Recorded by: Pending (Marcus Adler) · Approved by: Director, 21 December 2026, on condition the team agrees ·
Effective: in development from 21 Dec (Director's instruction); for release, when both pending sign-offs are recorded below · Plan: `docs/release/round-11-plan.md` · Drive copy for sign-off (spec folder, beside the addenda):
[CLUB66 — Amendment 01 — … — V1](https://docs.google.com/document/d/1vQWOiQEYDlf0FHzADDWHODiPDpF_C08NzREGZ-lwSyw/edit)

## 1. What this amends

The specifications themselves are **not** changed: this amendment works inside the Experience addendum
(CLUB66-ADD-EXPERIENCE-2026-V1) and the Design addendum (CLUB66-ADD-DESIGN-2026-V1), as section 4 shows. It amends
three development decisions made in rounds 1, 2 and 5 of the December development batch
(`docs/release/dec20-development-batch.md`):

| # | Earlier decision | Round | Amended to |
|---|---|---|---|
| A1 | Event Studio is one page; on a phone each section folds under its heading (6,288 → 984 px). | 2 (20 Dec, the phone round; not a separately listed approval) | Event Studio is one tab page per part: Details, Artwork, Graphics, Signup, Continuity, History. No phone fold pattern. |
| A2 | One save bar for Event Studio's details, graphics and signup, on one page. | 5 (21 Dec, approved as an interface change) | The same save bar on each tab, for that tab's form. Its behaviour is unchanged: names what is unsaved, Ctrl/Cmd+S, asks before leaving, keeps input when a save fails. |
| A3 | Show night: both lanes, "now and next with countdowns" above the running order, at every width. | 1 (20 Dec) | On a phone, while the show is on, the "Music next / Visuals next" lines are not shown (NEXT is the row below the live one); the clock moves into the title line; the picker folds to "tonight's show · change"; finished sets fold per lane. Desktop unchanged except the picker and finished-set folds. |

It also adds one thing the Experience addendum asks for and the portal lacked:

| # | Addition | Spec |
|---|---|---|
| B1 | The Graphics tab's preview updates as you type (card label, sub-line and its fill-ins, accent), as text only. | EXP 03: "template variables with live preview"; "Do not execute arbitrary untrusted HTML or scripts" |

And one ordering change on Today:

| # | Change |
|---|---|
| B2 | While something is on air, Today shows the On air element directly under its heading, before the "Next show" lines. |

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
| EXP 03: separate draft from approved/published | The state and its buttons sit above the tabs on every tab |
| EXP 03: versioned packages, rollback, audit trail | Graphics tab keeps revisions with take and roll back; History tab keeps the full log |
| EXP 03: template variables with live preview | B1 |
| EXP 03: no arbitrary HTML or scripts | The preview writes text only (no HTML is parsed) |
| DES 03: operations as structured, practical tools | One part of the event per page, one form per tab |
| DES 05: tabular figures for clocks | The clock in Show night's title line uses tabular figures |
| DES 06: live execution view; music and visuals equally legible | Both lanes keep the same treatment; finished sets fold in each lane alike |
| DES 08: WCAG 2.2 AA; keyboard; target sizes; no animation on critical controls | Tabs are links marked with `aria-current="page"` (no scripted tab widget); folds are native disclosure elements; 44 px targets on a phone; no animation |
| DES 08: interrupted sessions; useful error recovery | A failed save keeps what was typed and says why; leaving with unsaved changes asks first |
| DES 09 / D-07: reusable components, no duplicate UI families | Reuses the artist pages' tab bar, the approved save bar and the one disclosure marker; removes the Studio's separate phone fold pattern |

## 5. Risks and rollback

| Risk | Control |
|---|---|
| A bookmark or redirect lands on the wrong part of the Studio | Anchor-to-tab mapping; the two signup actions return to the Signup tab; a browser check covers each old anchor |
| Show night's 5-second refresh closes a fold the operator opened | Fold state is carried across refreshes; a browser check runs two refreshes |
| A change creeps into the engine, the database or public pages | Out of scope. If one becomes necessary, work stops and it comes back as a new amendment |

Rollback: revert the round-11 commits. There is no data or schema change to undo, and the old Studio address
still works.

## 6. Acceptance

The seven browser checks in the plan (tab height under 1,600 px at 1280; unsaved-change handling including a forced
failure; the live preview; old anchors; the live artist's cue buttons within the first 390 × 844 screen; folds across
two refreshes; On air within the first 300 px of Today). Then the full portal tests (a commit only on a zero exit code),
the full audit published whole, and a new independent reviewer.

## 7. Sign-off

| Role | Name | Decision | Date |
|---|---|---|---|
| Director | Eron Surdam | Approved, on condition the team agrees: "yeah as long as the team is onboard is you ok it and file proper docs? amendments etc?" | 21 Dec 2026 |
| Engineering | Adrian Laurent | **Approved**, on the conditions in section 5: staff portal only, revert-only rollback, commits gated on the tests and the seven checks | 21 Dec 2026 |
| Independent review | Sophia Weiss | Pending | |
| Records | Marcus Adler | Pending | |

**Building in development started on the Director's instruction, 21 December 2026 ("and start the development").**
Nothing from it is released or deployed until both pending sign-offs are recorded here; if either reviewer asks for
changes, they are made before release, and if the amendment is declined the round-11 commits are reverted.

### Asked of the independent reviewer (Sophia Weiss)

1. Does replacing Event Studio's single page with tab pages raise any concern for staff workflow, accessibility or
   the approval steps (draft, approved, published)?
2. Are the Show night phone changes safe for an operator under time pressure: the picker fold, finished-set folds,
   and dropping the "next" lines while the show is on?
3. Should any check be added to the seven in section 6?

### Asked of records (Marcus Adler)

1. File this as CLUB66-ENG-AMD-2026-01 and mark the three earlier decisions in section 1 as amended by it.
2. Confirm that the formal runbook needs no change: Show night keeps the same controls in a different order on phones.
