# Round 11 plan: Event Studio in tabs, live content first on staff phones

Engineering: Adrian Laurent · 21 December 2026 · for the Director's approval before building

Status: **approved by the Director on condition the team agrees** (21 Dec: "yeah as long as the team is onboard is
you ok it and file proper docs? amendments etc?"). Engineering approved. Filed as amendment
[CLUB66-ENG-AMD-2026-01](../amendments/CLUB66-ENG-AMD-2026-01.md) (decisions D-017, D-018). **Not built**: building
starts when independent review (Sophia Weiss) and records (Marcus Adler) sign the amendment. Everything stays in
development, as with rounds 1–10.

## Why these two

Three polish rounds have not moved the staff score (70.5, 68.5, 70). The round-10 review and the published captures
point to two structural causes:

| | Measured (round-10 audit captures) |
|---|---|
| Event Studio | One page, **4,128 px** tall at 1280: seven sections (details, flyer, poster, on-air preview, graphics, signup, history) and a separate Continuity page. On a phone it folds into a list of seven headings, a second pattern for the same page. |
| Show night on a phone (390 × 844) | The On air element starts at 460 px. The **on-air artist's cue buttons start at 1,070 px** and the next artist at 1,290 px, so neither is on the first screen. Above them: the title, a Master Control help link, the show picker (about 100 px), the clock and two "next" lines, and the automatic-cues block. Sets already finished stay above the live one, so by the third set the live row is further down still. |
| Today on a phone | On air starts at about 350 px, below the "Next show" lines, which repeat the same show while it is on air. |

Spec: Experience addendum 03 (one event record; draft separate from approved/published; versioned packages; preview;
audit trail; *template variables with live preview*), Design addendum 03 (operations: structured, role-aware, not
decorative), 06 (live execution view of both lanes), 08 (WCAG 2.2 AA; time-pressured operators; interrupted sessions).

## 1. Event Studio in tabs

**What changes.** One page per part of the event, reached by a tab bar, with the event's state and its actions above
the bar on every tab:

```
Staff · Event Studio
TWO YEARS                                   Fri 25 Dec · 7 PM Pacific · programme · signups · public page
● Published on club66.tv            [Make the next show]                         [Take off club66.tv]
Details | Artwork | Graphics | Signup | Continuity | History
───────────────────────────────────────────────────────────
(the tab's one form)                                                        [Save changes] (sticky when unsaved)
```

| Tab | URL | Holds | Its save |
|---|---|---|---|
| Details | `/staff/events/{slug}` (unchanged) | Title, subtitle, series, edition, times, public link, description, graphics choice | Details |
| Artwork | `/staff/events/{slug}/artwork` | Flyer (beside) lineup poster at 1280; stacked on a phone | Each keeps its own action buttons (Add flyer, Save and preview, Use as flyer) |
| Graphics | `/staff/events/{slug}/graphics` | On-air preview **beside** the package form; revisions (take / roll back) below | New revision |
| Signup | `/staff/events/{slug}/signup` | State, deadlines, set length, formats, the interested-people notice | Signup |
| Continuity | `/staff/events/{slug}/continuity` (exists) | Unchanged content, now inside the same tab bar | As now |
| History | `/staff/events/{slug}/history` | The full change log | — |

**Built from what exists.** The tab bar is the artist pages' `.atabs` component (links with `aria-current="page"`,
44 px targets, scrolls sideways on a phone), so there is one tab pattern on the portal and phones lose the separate
fold pattern. The save bar is the one the Director approved on 21 Dec, now one per tab: it names what is unsaved,
Ctrl/Cmd+S saves, leaving a tab with unsaved changes asks first, and a failed save keeps what was typed and says why.
No new library.

**One addition the spec asks for.** The Graphics preview updates as you type (card label, sub-line with its
`{title} {series} {edition} {date}` fill-ins, accent), with the engine's long-name shrink rule. Today it shows the saved
revision only. Text only, no HTML executed (addendum 03).

**Kept working.** Every save and action posts to the same address as now; only where it returns to changes (the tab it
came from). Old links with section anchors (`#registration`, `#graphics-h`, `#flyer-h`, `#poster-h`, `#onair`,
`#history`) are sent to the matching tab, so bookmarks keep working; the two signup actions that return to
`#registration` return to the Signup tab. Without scripts each
tab is a normal form with its own Save button.

**Expected size.** Each tab under about 1,600 px at 1280 (Details about 900, Artwork about 900 side by side, Graphics
about 1,000).

## 2. Live content first on staff phones

**Show night, while the show is on** (its window is open). Same page and controls, different order on a phone:

```
SHOW NIGHT · TWO YEARS                     8:17 PM Pacific
Fri 25 Dec · tonight's show · change
┌ ON AIR NOW ● KERRI CHANDLER ───────────────┐
│ picture … · sound …                        │
└────────────────────────────────────────────┘
Automatic cues on · Turn off
MUSIC   2 sets done ▸
 8:00–9:00 PM  ON AIR  Kerri Chandler   [cue buttons]
 9:00–10:00 PM NEXT    Aïsha Devi
VISUALS 1 set done ▸
 …
How to open Master Control
```

- **Show picker folds** to "tonight's show · change" when the show that is on is the one selected (the one disclosure
  marker; it opens the same picker). Other days it is shown as now.
- **The clock moves into the title line**, in tabular figures. The "Music next / Visuals next" lines go on a phone,
  because NEXT is now the row directly below the live one. They stay on a desktop.
- **Automatic cues is one line** with its button.
- **Finished sets fold** into "2 sets done", per lane, so each lane starts at what is on now. The fold stays as the
  user left it when the page refreshes itself every 5 s (the refresh already keeps rows someone is using).
- **"How to open Master Control" moves to the end.** Emergency is already in the menu and in the On air element.

Estimated positions at 390 × 844 (adding up today's element heights): On air at about 240 px, the live artist's cue
buttons ending at about 780 px, and the next artist starting just below. If the measured result misses the check
below, the On air element's picture/sound line folds on a phone during the show.

**Today, while something is on air**: the On air element moves directly under the heading (it already links to Show
night), and the "Next show" lines follow it. It starts at about 210 px instead of 350 px.

**Not changed**: desktop Show night layout (beyond the folded picker and done sets, which apply at every width for one
behaviour), the cue rules, what any button does, Master Control and Emergency.

## How it is checked

New browser checks in the audit (`tools/design_audit_interact.cjs`), run against the live-state fixture with a real
test stream on air:

1. Every Studio tab is under 1,600 px at 1280 and has no sideways scroll at 390.
2. A Studio tab with an unsaved change: the bar names it; leaving asks; Ctrl+S saves; a forced failed save keeps the
   typed value and shows "Not saved: …".
3. The Graphics preview changes as the card label is typed.
4. Old anchor links land on the right tab.
5. Show night at 390 × 844 during the show: the on-air artist's cue buttons are fully within the first screen.
6. Finished sets stay folded across two automatic refreshes.
7. Today at 390 during the show: On air starts within the first 300 px.

Added after the independent review (Sophia Weiss, 20 Dec PT; amendment V1.1, section 8):

8. Approve / Publish / Take off with a change unsaved is stopped, says why and keeps the input; leaving a tab asks and
   keeps the input if cancelled.
9. Markup typed into the card (`<img src=x onerror=…>`) is shown as text and never runs; an accent outside the palette
   changes nothing.
10. At 390 × 844: the six tabs have 44 px targets, the chosen tab is in view, a fade marks where more is hidden and the
    tab's form starts on the first screen; with an 80-character event title the clock stays on its line and the cue
    buttons on the first screen; NEXT counts down on its row and the other lane's next is on the first screen.

The seven sections and the six tabs: nothing is dropped (amendment V1.1, section 1.1). Details → Details; Flyer and
Lineup poster → Artwork; On-air preview and Graphics package → Graphics; Signup → Signup; History → History; the
separate Continuity page → Continuity; the state block stays above, on every tab.

Then the usual: full portal tests (rc 0 gates the commit), the full audit published whole, a new independent reviewer
scoring both sides, fixes for what they verify, and the record updated.

## Order and size

1. Event Studio tabs (routes, the template split into tabs, redirects, live preview, tests, audit captures for each tab).
2. Show night and Today on phones (template order, done-set fold that survives refresh, picker fold, checks).
3. Audit, independent review, fixes, report.

Each of 1 and 2 is about the size of one recent round. Neither touches the engine, the database or anything public.

## Needs your approval

1. **This plan**, as an interface change in development (no release, deployment or club66.tv change).
2. **Event Studio's sections become separate tab pages with new staff-only addresses** (`…/artwork`, `…/graphics`,
   `…/signup`, `…/history`). This replaces the phone folding added in round 2 (20 Dec), which was part of that
   round's changes rather than a separately listed approval.
3. **The Graphics preview updating as you type.** It is added because addendum 03 asks for it. It only shows text;
   nothing goes on air until a revision is approved, as now.
4. **Show night on a phone drops the "Music next / Visuals next" lines** while the show is on (NEXT is the row below).
   Revised after the independent review: only music's line goes; the Visuals line stays, and NEXT counts down on its
   row (amendment V1.1).

Nothing in this plan needs legal review: no public wording, data or retention changes.
