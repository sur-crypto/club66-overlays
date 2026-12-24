# Design audit (Design Direction addendum V1, sections 04 and 08; acceptance D-02 and D-05)

The audit runs as a tool, not as a document to maintain by hand:

    python3 platform/tools/design_audit.py <work dir> <axe.min.js>

It starts the real portal and engine with representative fixtures, captures every built route at phone, laptop and
large-desktop sizes, and runs axe-core (WCAG 2.2 A/AA) plus measurements the brief names. The fixtures cover long
and non-Latin names, sets from 25 to 95 minutes, two VJs, every booking state and the brief's two-lane programme.
`report.md` (route map, states, numbers) and `shots/` are regenerated on every run. This page records the judgement.

## Baseline to now (first pass, 5 December)

| Measure (30 captures) | Baseline | After foundation fixes |
|---|---|---|
| Axe rules failed | 3 (2 critical) | 0 |
| Elements failing contrast | 689 | 0 |
| Unlabelled form controls | 4 | 0 |
| Text smaller than 12 px, per operator screen | 74–125 | 0 |
| Controls without a visible focus style | Master Control 4 | 0 |

Fixed in the shared foundation (`templates/base.html` tokens, `console.html` tokens):
- Secondary text raised to 58% ink (4.5:1 or better on every panel). On-air red behind white text now uses
  `--red-fill` (5:1); the brighter red remains for lines and dots.
- Type floor: 12 px (`--t-xs`) with letter-spacing reduced from up to .3em to .16em, so capitals stay legible.
- One `:focus-visible` style everywhere; tabular figures for times, durations and levels.
- Labelled the green-room server field and the publishing select.
- Fixed a staff review defect where a failed file check showed a dangling "LUFS".
- Artist home: one aligned details list instead of two misaligned ones.
- Master Control: picture-only VJ inputs offer only Picture. The engine already refused Take and Sound for them.

## Findings for the design pass (judged from the captures, ordered by risk to the show)

1. **Master Control has no programme clock.** The two-lane timeline (current/next per lane, scheduled versus
   actual, held state) exists only on the staff programme page. The brief's live execution view belongs in Master
   Control, next to Programme. This is the largest gap against section 06.
2. **The staff signups page is one long table.** Live controls, cues, file review and booking all appear on
   every row, including rows with nothing live (about 2,700 px tall for 8 people). Confirmed rows still show
   Confirm/Waitlist/Decline. This needs task queues (to review, to confirm, live tonight) and row detail panels, per
   section 03 (operations workspace).
3. **The programme page has no execution states.** It needs an absent VJ, an extended slot, conflicts before
   save, and keyboard editing on the timeline itself. The lanes are equally legible today, but they are
   distinguished only by fill pattern; contributor and state coding are missing.
4. **Artist Sync has no "next action".** Artist home lists facts. It should lead with the one next step (send
   file by date, connection test, you're on at local time) and readiness (file approved, soundcheck passed).
5. **Status words versus colour:** signup states use a coloured dot plus a word (good). File checks and review use
   colour-coded text that also carries the word (good). Master Control source status relies on dot colour plus
   short text; recheck under the new tokens on a real control-room screen.
6. **Small screens:** no sideways scrolling anywhere. Master Control at phone width is usable for Stop and
   status only, which is acceptable; the independent emergency page is the phone surface.
7. **Targets under 24 px** are inline text links only (exempt under WCAG 2.5.8). Keep it that way when adding
   icon buttons.
8. **Identity:** the wordmark, overlay cards and station screens are consistent (Inter, tracked capitals, warm
   ink on black). No logo change is needed for the transmission. The three-direction exploration (section 05) starts
   from these assets, applied to the same views captured here.

Not yet captured: the public site (not built), the CRM, the media/visual library and sponsorship screens (not
built), the upload in progress and the connected/on-air green room (they need live media; covered functionally by
`live_check`). The capture route list grows as screens are built.

## 20 December: after the artist and staff UX reviews

63 captures. Axe 0; text under 12 px 4 (Event Studio's miniature on-air preview, deliberate); targets under 24 px 0;
focus not shown 0; console errors 0; no sideways scroll at any width or at 200% zoom; worst layout shift 0.023.
The report now names what causes sideways scrolling (elements, and text that runs out of its box, minus anything a
scrolling strip clips). Judgement and the fixes behind these numbers: `docs/ux/scorecard-3.md`.

Part 7 (same day): 63 captures, the same clean result (axe 0, small targets 0, focus not shown 0, console errors 0, no
sideways scroll or reflow failure, worst layout shift 0.023). Today and the artist homes were captured again after a
spacing fix (8 captures, same checks, all clean); their screenshots are from that run.

Development batch (Show night, artist and staff structure, privacy): 66 captures. Axe 0; text under 12 px 4 (Event
Studio's miniature on-air preview); targets under 24 px 0 after the Show night header fix (its 3 captures re-taken);
focus not shown 0; console errors 0; no sideways scroll or 200% reflow failure; worst layout shift 0.023.

Final for the development batch (after the final review's fixes): 66 captures; axe 0; text under 12 px 6 (Event
Studio's miniature preview); targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst
layout shift 0.023. The last 13 captures were re-taken after the time-format fix and merged in; no stale screenshots.

Round 2 (automation, conditional tabs, phone round): 66 captures; axe 0; text under 12 px 3 (Event Studio's miniature
preview); targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift
0.023. Folded sections and tab panels start folded from the first frame (the page head marks phones before drawing),
which removed a 0.358 jump on Event Studio and 0.038 on the signup detail found in this run.

After the round-2 review's fixes: one full run, published whole (report, data and screenshots from the same run):
66 captures; axe 0; text under 12 px 3 (Event Studio's miniature preview); targets 0; focus not shown 0; console errors
0; no sideways scroll or reflow failure; worst layout shift 0.023. The Files page's chooser is now a tab stop.

Round 3 (after the re-score that followed round 2): one full run, published whole, with the new interaction checks
(`interact.json`, `AUDIT_INTERACT=1`; `shots/show-row-pressed-1280.jpg` is a Show night row just after a keyboard press):
66 captures; axe 0; text under 12 px 3 (Event Studio's miniature preview); targets 0; focus not shown 0; console errors
0; no sideways scroll or reflow failure; worst layout shift 0.023; interaction checks 12 of 12.

Round 4: one full run, published whole: 66 captures; axe 0; text under 12 px 3 (Event Studio's miniature preview);
targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; interaction checks 15 of 15
(Show night, and the Tracker saving a status in place with focus kept).

Round 5: one full run, published whole, with live states captured for real. A test signal streams into the audit's own
engine over SRT with Kerri Chandler's own stream code; her soundcheck passes by itself; Master Control's command takes
her to air; every capture after that shows it (Show night, her green room, Today; Aïsha and Lumen stay unconnected).
`interact.json`: 20 checks in a real browser (Show night, the Tracker, Event Studio's save bar). `interact-after.json`:
3 checks after the captures, with `shots/join-errors-390.jpg` (a signup sent empty) and `shots/submit-uploading-390.jpg`
(an upload in progress on a slow connection). 70 captures; axe 0; text under 12 px 3 (Event Studio's miniature
preview); targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on
portal pages 0.01 (Master Control on a phone 0.097 with a live input on air: the engine's console, open).

After the round-5 review's fixes: one full run, published whole, live states as before. 70 captures; axe 0; targets 0;
focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.011;
browser checks 23 of 23.

After the round-6 review's fixes: one full run, published whole, live states as before. 70 captures; axe 0; targets 0;
focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.011;
browser checks 23 of 23.

After the round-7 review's fixes: one full run, published whole, live states as before. 70 captures; axe 0; targets 0;
focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.011;
browser checks 24 of 24 (new: a pressed Show night row is not replaced again; the press is on an artist not on air).

Round 8 (the five design decisions): one full run, published whole, live states as before. 70 captures; axe 0;
targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal
pages 0.011; browser checks 24 of 24.

After the round-8 review's fixes: one full run, published whole, live states as before. 70 captures; axe 0; targets 0;
focus not shown 0; console errors 0; no sideways scroll or reflow failure (a first run caught the new on-air light
pushing the phone menu off screen: fixed); worst layout shift on portal pages 0.012; browser checks 24 of 24.

After the round-9 review's fixes: one full run, published whole, live states as before. 70 captures; axe 0; targets 0;
focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.021;
browser checks 26 of 26 (new: every main staff menu item fully visible at 1280; the on-air light has all four borders).

After the round-10 review's fixes: one full run, published whole, live states as before. 70 captures; axe 0; targets 0;
focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.010;
browser checks 28 of 28 (new: on a phone "Sign out" keeps to one line and the on-air light reads "On air". The first
version of that check read `innerText`, which includes the clipped screen-reader name, and failed a header that drew
correctly: it now reads only drawn text and fails if the label is cut off).

Round 11 (amendment CLUB66-ENG-AMD-2026-01: Event Studio in tabs, live content first on staff phones): one full run,
published whole, live states as before. 80 captures (Event Studio's six tabs at 390 and 1280 are new); axe 0;
targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal
pages 0.018; browser checks 41 of 41 and 3 of 3 after the captures, including the amendment's ten (new extra shots:
show-live-first-390, the first screen of Show night on a phone during the show; show-fold-open-390). Earlier runs this
round found, and the fixes cleared: the Continuity tab at 1,700 px; Show night's cue buttons at 884 px with an
80-character title; the Artwork tab shifting 0.051 as the poster loaded; a 24 px target lost. Two faults in the checks
themselves were fixed: check 9 compared the card label with more than its 24-character field holds, and the Studio
restore step returned before its save finished (the next step's navigation cut it off).

After the round-11 independent review's fixes: one full run, published whole, live states as before; the show now has a
graphics package (r1 approved, r2 chosen and waiting), so the Graphics tab shows its revisions, Approve and who
approved. 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure;
worst layout shift on portal pages 0.018; browser checks 41 of 41 and 3 of 3 after the captures.

After the fixes to the round-11 re-score (D-020 held edits, Pacific day counts, Due now / On now with actual times,
Late on phones, file states, contrast, tab pattern, test dates and the rest): one full run, published whole, live states
as before. 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure;
worst layout shift on portal pages 0.018; browser checks 41 of 41 and 3 of 3 after the captures. New extra shot:
show-live-first-long-title-390 (the first screen with an 80-character title; show-live-first-390 now shows the real one).

After the fixes to the round-11 third review (live truth on every staff page, signed-out and stale states said, form
guards, history, join links, strip fades): one full run, published whole, live states as before. 80 captures; axe 0;
targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages
0.018; browser checks 43 of 43 (new: a signed-out Show night says it stopped updating; approving a revision with the
package form edited is stopped and keeps the edits) and 3 of 3 after the captures.

After the fixes to the round-11 fourth review (on-air row with no signal, undo in Event Studio, held flyer, deadlines in
the artist's own time, this round's three regressions): one full run, published whole, live states as before. 80
captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift
on portal pages 0.018; browser checks 44 of 44 (new: a change put back is not unsaved, and "Undo changes" restores the
form) and 3 of 3 after the captures.

Round 12 (open items from the round-11 reviews: Signups links under More, owner filter, Tracker's Edit, Show night name
wraps, set length for loops, check-email help, Publishing heading and smaller items): one full run, published whole,
live states as before. 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll or reflow
failure; worst layout shift on portal pages 0.012; browser checks 44 of 44 and 3 of 3 after the captures.

After the round-12 review's structural items (the page name as the heading on Signups, Programme and Event Studio with
the show on one line under it; Event Studio's show switcher; Signups' header on a phone; cut sets matched to the show
they were cut from) and two faults the full runs found (the Graphics preview moved the page by 0.033 on a phone as the
name shrank to fit; Event Studio's header links were under 24 px once the date left their line): one full run on
5f862fa, published whole, live states as before. The fixture now has November's cut sets in a local archive, so
Publishing is captured with its list (one artist allowed to publish, one not, one file matching no signup). 80 captures;
axe 0; targets under 24 px 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout
shift on portal pages 0.010; browser checks 44 of 44 and 3 of 3 after the captures. Text under 12 px only inside the
Graphics preview, which draws the on-air card at the frame's scale. The audit names the element holding a shifted text
node.

After the round-13 review's fixes (sets never seen on air no longer read "Done"; invited VJs told when the address
differs; the artist's show card drawn again whole when on air changes; Tracker's Close and phone rows; 16 px fields;
no false selection in Signups on a phone; symbols on Emergency's output line; and polish): one full run on 99a6640,
published whole, live states as before. The fixture stores deadlines as the end of a Pacific day, and its warm-up mix
has the start and end the engine saw. 80 captures; axe 0; targets under 24 px 0; focus not shown 0; console errors 0;
no sideways scroll or reflow failure; worst layout shift on portal pages 0.010; browser checks 45 of 45 (new: the
artist's card is drawn again when on air changes, said once, focus kept, not drawn again for the same answer) and 3 of
3 after the captures. A full run on df67503 had found this round's own inline-command style at 11.96 px on Archive and
Emergency; fixed in 99a6640.

After the round-14 review's fixes (search across the show; the Archive id said for what it is; a readable line of what
the preview card says; Approve on the revision it approves and the form on the newest revision; Show night's wrapped
lines aligned; deadlines in the artist's own time first; the On air links on one row; and polish): one full run on
e9a10ce, published whole, live states as before. 80 captures; axe 0; targets under 24 px 0; focus not shown 0; console
errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.011; browser checks 45 of 45 and
3 of 3 after the captures. Text under 12 px only inside the Graphics preview, which draws the on-air card at the
frame's scale; the line under it now gives the same words at 13 px.

After the round-15 review's fixes (the header's On air light refreshed on every staff page and marked when it stops
updating, Stopped and the safe slate in it too; Emergency says signed out; Show night's next set kept; an expired upload
session restarted; the revision row stacked on a phone; Today puts Stopped first): one full run on 5c8b3d2, published
whole, live states as before. 80 captures; axe 0; targets under 24 px 0; focus not shown 0; console errors 0; no
sideways scroll or reflow failure; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3 after
the captures.

After the round-16 review's fixes (a soundcheck passed by hand says so, to staff and to the artist, and records who;
one label per control in the Programme slot form; each file counted once; a disabled tile that looks it; the artist's
next step with its time and zones; symbols on Show night's connection states; Take it in Tracker): a full run on
10388ba found two of this round's own faults (Take it's accessible name did not contain its visible words; a note
beside Music next pushed the cue buttons past a phone's first screen with a long title), fixed in afaeb3e. One full run
on afaeb3e, published whole: 80 captures; axe 0; targets under 24 px 0; focus not shown 0; console errors 0; no sideways
scroll or reflow failure; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3 after the
captures. show-row-pressed-1280 now shows a soundcheck passed by hand as "passed by hand (producer)".

After the larger items the reviews kept naming (Director's go-ahead, 22 Dec): the shared styles as a cached file
(portal.css, versioned by its content, kept a year) and the page script as a deferred file (portal.js); the few lines
that run before first paint stay in the page; the artist's own time in the text face; Programme's template copy
folded and "make the next show" in one place (Event Studio). One full run on d168295, published whole. 80 captures;
axe 0; targets under 24 px 0; focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout
shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3. A note on the performance table: every capture loads
with an empty cache and no compression, so it shows a first visit at its slowest. Phone LCP median is now about 860 ms
(it was about 550 ms with every style inline): the style file is one more request the first time, then kept. In
production Caddy gzips it (37 KB to about 8 KB). Font preloads were tried and measured: they cost about 230 ms more and
were removed.

After the round-17 review's fixes (Event Studio says which graphics revision the engine will draw, by the engine's own
rule; one "to check" rule that lets a failed file leave the queue; deadline milestones never before the deadline; form
errors in amber; and polish): one full run on 769d1c8, published whole. 80 captures; axe 0; targets under 24 px 0;
focus not shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.010;
phone LCP median 832 ms with an empty cache; browser checks 45 of 45 and 3 of 3 after the captures.

After the Director's email rule (22 Dec: one final schedule email, not one per slot change) and a new link from "Check
your email": one full run, published whole, with one capture added: a real expired confirmation link ("verify-expired",
which offers a new link) beside the unknown one ("verify-unknown"). 81 captures; axe 0; targets under 24 px 0; focus not
shown 0; console errors 0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.010; phone LCP
median 876 ms with an empty cache; browser checks 45 of 45 and 3 of 3 after the captures.

After the round-18 review's fixes (one email rule for a change to an artist's time, shown on every form and kept by
every path; slot emails to confirmed artists only; amber for problems on Signups; and polish): one full run on b976386,
published whole. 81 captures; axe 0; targets under 24 px 0; focus not shown 0; console errors 0; no sideways scroll or
reflow failure; worst layout shift on portal pages 0.010; phone LCP median 892 ms with an empty cache; browser checks
45 of 45 and 3 of 3 after the captures.

After the round-18 review's remaining notes (Programme slots as one list, two-line names on the phone timeline, the
artist's time block in reading order): one full run on ded4706, published whole, for the round-19 review.

After the round-19 review's fixes (a confirmed artist's only slot is not cancelled from Programme; the final-schedule date
waits for signup to close and is a milestone; names on the phone timeline end in "…"; the VJ error link; and polish):
one full run on 0328a3a, published whole. 81 captures; axe 0; targets under 24 px 0; focus not shown 0; console errors
0; no sideways scroll or reflow failure; worst layout shift on portal pages 0.021 (Show night on a phone, as its live part
refreshed; under 0.1); phone LCP median 864 ms with an empty cache; browser checks 45 of 45 and 3 of 3.

After the round-20 review's fixes (final schedules after the line-up and in the artist's own time; the staff menu whole
on every staff page): one full run on 86903d5, published whole, with Crew resources now captured at 1280 too. The menu
check now runs on every staff page and found one more fault before publishing (Crew resources squeezed the menu to
500 px), fixed in 681d4c8. 82 captures; axe 0; targets under 24 px 0; focus not shown 0; console errors 0; no sideways
scroll or reflow failure; worst layout shift on portal pages 0.018 (Show night on a phone); phone LCP median 888 ms with
an empty cache; browser checks 45 of 45 and 3 of 3.

After the round-20 polish (the meter's zones, dated Show night rows) and a longer keyboard sweep (120 stops): one full
run on beaecba, published whole, for the round-21 review. Every portal page was tabbed through to its end, focus shown
at every stop (only Master Control, out of scope, has more than 120). 82 captures; axe 0; targets 0; focus not shown 0;
console errors 0; no sideways scroll; worst layout shift on portal pages 0.010; phone LCP median 852 ms with an empty
cache; browser checks 45 of 45 and 3 of 3.

After the round-21 review's fixes (a released booking is emailed; live state from the shared words; change emails in
the artist's own time; and polish): one full run on 5c78e0e, published whole. Two runs before it caught my own
regressions and were not published: the Show night title clock's new day pushed the phone cue row below the first
screen (4ce80a4), and the one-line Emergency commands needed keyboard access (5c78e0e). 82 captures; axe 0; targets 0;
focus not shown 0; every portal page tabbed to its end; console errors 0; no sideways scroll; worst layout shift 0.010;
phone LCP median 812 ms with an empty cache; browser checks 45 of 45 and 3 of 3.

After the last round-21 polish (Show night's "on air now" for the next artist already on air; Today's done milestones
open on a phone): one full run on 4fd5741, published whole, for the round-22 review. 82 captures; axe 0; targets 0;
focus not shown 0; every portal page tabbed to its end; console errors 0; worst layout shift 0.010; phone LCP median
812 ms; browser checks 45 of 45 and 3 of 3.

After the round-22 review's fixes (emails give the set as booked; slots belong to their show; off-day timing on a
phone): one full run on 044c8a6, published whole. The run before it caught my own regression (the off-day day and both
timings pushed the phone cue row to 880 px; fixed in 044c8a6). 82 captures; axe 0; targets 0; focus not shown 0; every
portal page tabbed to its end; console errors 0; worst layout shift 0.010; phone LCP median 812 ms; browser checks 45 of
45 and 3 of 3.

After the VJ music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1): one full run on ff8f949, published whole, the first with
MediaMTX (`AUDIT_MEDIAMTX`). The portal, MediaMTX and the engine run together:
- The engine publishes the programme music to MediaMTX, and MediaMTX asks the portal before every publish and read.
- A browser check opens Lumen's green room with her connection test window open and presses Join audio. The page said
  "Listening." through the real portal check; Leave stopped it (`shots/green-room-vj-monitor-390.jpg`).
- The engine's session check, running throughout, closed nothing while she was allowed.

Results: 82 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll; worst portal layout
shift 0.010 (Master Control's phone view 0.097, as before); phone LCP median 852 ms; browser checks 47 of 47 and 3 of 3.

After the music monitor's explicit right and staff Stop (0e08a6f): one full run, published whole.
- Lumen is allowed for the run and restored after.
- She joins, leaves, and joins again; then staff press **Stop their music** on her Live tab.
- Her green room said "Stopped by the producer." 6.7 s later, through the engine closing her session and the page
  asking why.
- The run before it caught a fault in the check itself (the Live tab not opened) that crashed the whole interaction
  run. The section now records a failure instead of crashing.

Results: 82 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll; worst portal layout
shift 0.010; phone LCP median 846 ms; browser checks 48 of 48 and 3 of 3.

After Mode C (recorded collaboration): one full run, published whole.
- Lumen's green room plays the short mix Nocturne shared with her and seeks to 0:15
  (`shots/green-room-vj-prepare-390.jpg`).
- The fixture adds a shared, approved test mix and a slot link for that check only, and takes them out before the
  captures.
- The 1.9 MB test file came in one private 206 response; requests for parts of the file are covered by the portal
  test.
- The capture was taken before the paired artist's name was set in the main text colour (a one-line style change
  after the run).

Results: 82 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll; worst portal layout
shift 0.010; phone LCP median 872 ms; browser checks 49 of 49 and 3 of 3.

After the independent review's fixes (b6442ba): one full run, published whole.
- The VJ green room's Leave now also closes the session at MediaMTX: a WHEP DELETE, answered 200, across origins.
- The run before it caught the DELETE sent after the connection had closed (404, since MediaMTX had already ended
  the session). It is now sent first.

Results: 82 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll; worst portal layout
shift 0.010; phone LCP median 854 ms; browser checks 50 of 50 and 3 of 3.

After Programme's live states (24 Dec): one full run, published whole.
- **New capture:** `programme-past`, November's show, with what aired against the plan: on time; 4 min late and 7 min
  over into the next set; ended 5 min early; did not air.
- **Found by the spot runs with the engine off, and fixed:** the slot form and the staff header (its light reading
  "Safe slate and silence") widened phone pages by 8 to 124 px. Fields now shrink to their column, the form is one
  column on phones, and the header menu shrinks, cutting the light's words with an ellipsis.

Results: 84 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll; worst portal layout
shift 0.010; phone LCP median 872 ms; browser checks 50 of 50 and 3 of 3.

Re-run after the independent review's fixes (same day). November's visuals slot now has no recorded end, as the last
slot of a lane can have, and the capture shows "end not seen". Results: 84 captures; axe 0; targets 0; focus 0;
console errors 0; no sideways scroll; layout shift 0.010; phone LCP median 884 ms; browser checks 50/50 and 3/3.
