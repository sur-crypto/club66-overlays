# On-air graphics: standards checklist and audit (11 December)

Sources:
- Design Direction & Experience System V1 (§02, §05, §07, §08, §10);
- Product Experience & UX Acceptance Standards V1 (§04–§06);
- club66.tv style.css v0.66.083;
- the Director's brand rules of 11 December (`package/README.md`).

Audited: the branch head (refined cards, up next, partner credit, station screens, bumpers). The on-air candidate
e66ae4c is unchanged and still carries the original graphics.

## Checklist and result

| # | Standard (source) | Result | Evidence or gap |
|---|---|---|---|
| 1 | Approved CLUB66 wordmark and identity assets as source; no unapproved logo replacement (DD §02) | PASS | Original logo.png and corner bug; no new mark. The CSS 3D spin was withdrawn. |
| 2 | Typography consistent with club66.tv (Director) | PASS | Inter as the site's Helvetica Neue fallback, 400 caps, untracked titles, ~0.045em body, mono kickers and times. Helvetica Neue itself still needs the Monotype licence. |
| 3 | Restrained neutral foundation; semantic colour for meaningful states only (DD §05) | PASS | White on picture; red only for the live dot (on-air state, as the standard reserves). No red lines. |
| 4 | No generic gradient cards, gratuitous glass effects or ornamental motion (DD §05, UX §04) | PASS, with one question | No gradients on station surfaces. **Glass card: the Director wants it kept; whether a translucent panel counts as a "gratuitous glass effect" goes to Sophia.** |
| 5 | Music AND visual contributor credits (DD §07) | FIXED (was FAIL) | The refined cards had dropped "Visuals <VJ>". Restored as a "VISUALS <VJ>" line, with a test (5225b8a). |
| 6 | One- and multi-contributor layouts without implying incorrect collaborations (DD §07) | PARTIAL | Long names scale to fit (tested). No explicit b2b or two-artist layout yet; names come from the running order as entered. |
| 7 | Current and next credits (DD §07) | PASS | Now playing (bottom left); up next (bottom right, near the end of a set); "Next set" over station screens. |
| 8 | Starting soon, intermission, safe slate, closing (DD §07) | PASS (branch) | Refined station screens built from the event record (TWO YEARS · 18.12); the slate stays still. |
| 9 | Required disclosures; optional partner credit; sponsor-off and emergency versions (DD §07) | PASS | Disclosure always shown with the credit. The engine removes the credit in any emergency state, and the credit follows the operator's suppress latch. |
| 10 | Tabular figures for clocks, countdowns, timecodes; consistent date/time/timezone formats (DD §05) | PASS | Times in mono (tabular), "21:30 PT". Dates: 18.12.2026 everywhere (Director, 11 Dec): station screens, Event Studio {date}, engine log date. |
| 11 | Long-name handling, editorial capitalisation (DD §05) | PASS | Names scale down past a width limit; all caps by Director decision. |
| 12 | Legible over variable footage, at distance; safe areas (DD §05, §07) | PASS (Line, Glass) / FAIL (Type on bright footage) | Measured (`tools/card_contrast_check.py`, 7 admitted clips × 4 times, 90th-percentile surround): Line worst 4.7:1, Glass 4.5:1, all 28 samples ≥ 4.5:1 after strengthening scrim, panel and halo; Type worst 2.9:1, so use it over dark footage only. Trade-off: on very bright footage Line's scrim reads as a visible dark patch. |
| 13 | No flashing or unsafe luminance changes in station motion (DD §08) | PASS | photosafe on every clip: bumpers 1.0 / 0.12, station loops 0.0, package 1.15 (limit < 3). |
| 14 | Event data, never baked-in wording (Director) | PASS (branch) | Station screens read the portal's event record; card line from the approved Event Studio package; neutral defaults. |
| 15 | Editable source assets, engine-ready exports, documented timing and safe zones (DD §07) | PARTIAL | HTML sources and builders in the repo; timing in README. No Figma source; safe-zone sheet still to be written. |
| 16 | Square and vertical social formats, Mixcloud cover templates (DD §07) | NOT DONE | After the show. |
| 17 | Font, imagery and motion licensing (DD §05) | PASS / PENDING | Inter (OFL), JetBrains Mono (OFL); Helvetica Neue licence is the Director's decision; open-source tools cleared by Sophia (§22). |
| 18 | Director approves one direction across all surfaces (D-01); signs off the deployed design (D-09) | PARTIAL | Looks chosen: Red for the anniversary, Line otherwise (Director, 18–19 Dec). Master Control, Multiview and the portal now follow the site's type (20 Dec): caps tracked .06em, as club66.tv's 0.5–1px, instead of .14–.5em; no light weights. Event Studio's on-air card preview is unchanged. Design audit: accessibility results identical before and after. D-09 sign-off pending. |
| 19 | Design changes must not change routing, rights, safety or healthy output (DD §08, UX §06) | PASS | Default-off behaviours; exclusions for stop, kill, slate and emergency; tests: 48 engine + 3 portal. A new candidate must pass sizing before air. |

## Open items from this audit

1. Glass versus DD §05: Sophia's ruling, then the Director's.
2. ~~One date format~~: 18.12.2026 (Director, 11 Dec).
3. ~~Measured contrast~~: done; Type is limited to dark footage.
4. b2b and multi-artist card layout (engineering, after the show unless the running order needs it on the 18th).
5. Safe-zone and timing sheet (engineering).
6. Social and Mixcloud templates; Master Control and portal restyle to the chosen direction (after the show).

## Design error log (Director feedback, 10–11 December)

What went wrong in the design pass, and what changed because of it. Engineering: Adrian Laurent.

| # | Error | Director's note | Correction |
|---|---|---|---|
| G-1 | Big boxed cards | "I don't like such a big box" | Line / Glass / Type looks; compact panel only on Glass |
| G-2 | Red rule and red accents | "not in love with that red line" | Red only for the live dot |
| G-3 | Small type for phones | "bigger text because of phone watching" | Names 64–92 px |
| G-4 | Live/recorded meta line | "doesn't need that line" | Removed |
| G-5 | Hand-built 3D spin ident | "horrid" | Withdrawn; animated marks only from a proper tool or from the Director |
| G-6 | Code-generated bumper library | "bad and cheap" | Stopped; open-source tools admitted per tool (§22) |
| G-7 | Gradient behind station screens | "ugly", "too apple" | No gradients on CLUB66 surfaces (fine for artist visuals) |
| G-8 | Wide tracking and light weight, unlike the site | "match the current site" | Site type: Helvetica Neue (Inter fallback) 400 caps, untracked; mono kickers |
| G-9 | "FRIDAY SESSIONS" baked into screens | "it's called TWO YEARS" | Event data from the portal record |
| G-10 | "MUSIC · MOVING IMAGE" line | "no" | Dropped |
| G-11 | "Reverse it" read as colour inversion | meant hierarchy | Small mark, large type |
| G-12 | Working without a standards check | "are you half assing" | This checklist; every piece checked before it is shown |
| G-13 | Glass withdrawn on DD §05 without asking | "I kind of like the glass card, keep" | Restored; DD §05 fit put to Sophia |
| G-14 | Double dash in "THANK YOU — 2024—" | "looks weird" | Middle dot there only |
| G-15 | Visual credit dropped from 2.0 cards | (found by this audit) | Restored with a test |
| G-16 | Drop shadow showed as a box behind the small mark | (found in review) | Removed |
| G-17 | Heavy double halo behind card text | "way too strong", "align with our site" | Measured: the halos added ~0.1:1. The site has no text shadow. 2.0 now has no halo on Line and an edge only on Glass; both still pass 4.5:1 on all 28 samples. Lighter Line patch (180) offered: worst 4.2:1 |
| G-18 | 2.0 looks had no Master Control buttons; originals at risk of being replaced | "keep all the originals then a 2.0" | Master Control: "Original" row (1 Dark, 2 Light, 3 Grid) and "2.0" row (Line, Glass, Type); all kept |
| G-19 | Cards cut on and off | "animate them too" | Card motion for every look: 450 ms fade and 40 px slide in, fade out; cuts in stop, kill, slate, emergency and clean picture; `--card-motion-ms 0` restores cuts |
