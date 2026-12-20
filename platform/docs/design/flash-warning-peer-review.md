# Flashing: peer review of D-016 and of an on-stream warning — 20 December 2026

| Field | Record |
|---|---|
| Asked by | Director, 20 Dec: "review that idea with peers"; "i'd like a warning when videos are playing during stream for example wtc" |
| Reviewed | D-016 as committed (main `ae53ec9`, booth line `9353eb8`) and a proposed on-stream notice |
| Reviewers | Three independent reviews, each given the code and the Director's words, not Engineering's conclusions: standards and risk; engineering; on-air design |
| Engineering | Adrian Laurent |
| Status | Defects fixed (main `e185097`, booth line `b12d0db`); the Director's four decisions in section 3; Sophia Weiss's review before any deployment |

## 1. What the reviews found, and what was done

| # | Finding | Review | Severity | Done |
|---|---|---|---|---|
| 1 | The flash rate was a cell's flashes divided by the first 60 s, so a short burst in a longer loop averaged out (6 s at 8 Hz in a 30 s loop read 1.63/s and was admitted as safe). No saturated-red check at admission. This weakened the old block as much as the warnings. | Standards | High | Fixed: worst one-second window over the whole clip, red counted on its own (the burst now reads 8.5/s; a red flicker that read 0 reads 4.0/s). `acquire remeasure` re-takes old measurements; CLUB66's six clips all still under the limit. |
| 2 | A standing grant auto-approved a flashing clip: under warn it would air without anyone seeing it. | Engineering | High | Fixed: a standing grant never approves a clip at 3/s or more. |
| 3 | "Measured" meant any text; the safe flag also carries CLUB66's brightness cap, so under warn a clip refused for brightness or never measured could play. | Engineering | Medium-high | Fixed: the rule reads the measured rate; warn relaxes only a rate at or over 3/s. One helper decides playback, Master Control's review and the portal's. |
| 4 | The booth's clip loader ignored the block policy; policy read in four places; ordering error found by the real-engine run. | Engineering | Medium | Fixed: one reader, set first, passed everywhere; Library defaults to block. |
| 5 | Warning callbacks piled up during a long strobe; records restarted every 15 s; an alert could not rise to critical. | Engineering | Low | Fixed and unit-tested. |
| 6 | D-016 said Twitch warns viewers. Its seizure warning is a legal page, not shown before streams; its content labels have no flashing label. | Standards | High | D-016 corrected. |
| 7 | The event-page warning misses viewers who arrive on Twitch or Mixcloud directly, or join mid-show. | Standards | High | Decision 3 and 4 below. |
| 8 | The policy relaxes our own library loops (pre-produced, editable) along with live cameras (not controllable). Standards bodies allow a warning instead of the limit only where keeping to it is not practicable. | Standards | Medium | Decision 2 below. |
| 9 | "wtc" read as World Trade Center footage is an untested assumption (W is next to E; "for example etc"; also Wu-Tang Clan). If it is 9/11 footage: Twitch bars graphic footage of terrorist violence even to denounce it; archive news footage needs rights; a caption is not a content warning. | Standards, design | High if so | Decision 1 below; content notes not built. |
| 10 | No live warning on a normal show engine (the output monitor runs only with the booth). | Engineering | Medium | Covered by the on-stream notice (decision 3) and its Master Control status line. |

Not changed: the booth thumbnail route logs a broken pipe when a browser closes mid-request (noise, pre-existing).

## 2. The on-stream notice both reviews converge on (not built yet)

- **What:** one line, `FLASHING LIGHTS`, in the site's type, white, no box or icon, static (no pulse). Top left, 96 px
  from the left and 64 px from the top: the only corner nothing uses, mirroring the partner credit at top right.
- **When, for loops:** the engine decides on every tick. It shows while a clip measured at 3/s or more is on air
  (output on, the visual player is the picture, no slate or emergency). Lead time comes from delaying the change, not
  from predicting the next clip: when automation is about to bring on a flashing clip, the notice goes up and the
  change happens 10 s later. It stays up while the clip is on screen (late joiners) and fades off when it leaves.
  An operator's Cue, Skip or Take happens at once, with the notice from that moment.
- **Live cameras and the booth:** not measured ahead of time; a manual "Flashing lights" notice in Graphics, on until
  turned off. Master Control suggests it when the programme is measured flashing.
- **Master Control:** one status line ("on air / up in 7 s / hidden by Clean picture / suppressed"), one Suppress
  switch recorded with who and when (reset at restart). No preview pane: the programme thumbnail already shows it.
- **Clean picture** hides it (it promises nothing overlaid) and Master Control says so in amber.
- **Log** on and off, so the show record has the airtime of flashing content.
- Cut from the first proposal: predicting the next clip, a timer for "the first part", per-clip content notes until
  decision 1, icons and colour.

## 3. Decisions for the Director

Answered 20 Dec: (1) "wtc" was a typo for "etc": no content notes. (2) Saturated red warns like any flashing.
(3) No on-stream notice: "i prefer baked into the portal not on screen if the distribution channels already address
this issue"; section 2 is not built. Engineering's note: per finding 6, Twitch and Mixcloud do not show a flashing
warning on a stream, so the club66.tv event page is the only viewer-facing warning. (4) Nothing added to Twitch or
Mixcloud. The questions as asked:

1. What "wtc" meant (content notes for sensitive footage are held until then).
2. Whether library loops keep "warn" (as decided) or go back to the limit with a per-clip override you approve, with
   live cameras on warn either way; and whether saturated-red flashing is always stopped (the standards review's
   recommendation; red flashing is the most triggering pattern).
3. The on-stream notice as in section 2, and whether a general "flashing lights" card also shows at the start of the
   show and about every 30 minutes (standards review: yes; design review: not needed if the notice follows the clips).
4. Whether the same line also goes in the Twitch stream title or About panel and the Mixcloud description (where
   viewers arrive). These change public channels and need your go-ahead.

## Sources the standards review cited

ITU-R BT.1702-3 (https://www.itu.int/rec/R-REC-BT.1702); WCAG 2.2 Understanding 2.3.1
(https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html); Twitch accessibility statement
(https://legal.twitch.com/legal/accessibility) and content classification labels
(https://blog.twitch.tv/2023/06/20/introducing-content-classification-labels); Ofcom Rule 2.12 as quoted by Epilepsy
Action (https://epilepsy.org.uk/?p=110779); Epilepsy Society guidance (April 2025); Epilepsy Foundation working group
2025 (https://pmc.ncbi.nlm.nih.gov/articles/PMC11995705); CMU on Ofcom and Sky Arts' Prodigy broadcast
(https://archive.completemusicupdate.com/?p=71254); Mixcloud on video (https://mixcloud.com/mixcloud/posts/why-mixcloud-doesnt-offer-on-demand-video-vod/);
reporting of Twitch's extremist-content rule (https://www.engadget.com/twitch-terrorist-extremist-content-policy-community-guidelines-171702957.html).
Ofcom, Twitch Safety Center, Mixcloud help and BBC pages refused direct fetches; those points rest on the excerpts and
secondary sources listed.
