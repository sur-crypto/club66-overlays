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
| 18 | Director approves one direction across all surfaces (D-01); signs off the deployed design (D-09) | PENDING | The Director picks the card look (Line, Glass or Type). Master Control and portal not yet restyled to it. |
| 19 | Design changes must not change routing, rights, safety or healthy output (DD §08, UX §06) | PASS | Default-off behaviours; exclusions for stop, kill, slate and emergency; tests: 48 engine + 3 portal. A new candidate must pass sizing before air. |

## Open items from this audit

1. Glass versus DD §05: Sophia's ruling, then the Director's.
2. ~~One date format~~: 18.12.2026 (Director, 11 Dec).
3. ~~Measured contrast~~: done; Type is limited to dark footage.
4. b2b and multi-artist card layout (engineering, after the show unless the running order needs it on the 18th).
5. Safe-zone and timing sheet (engineering).
6. Social and Mixcloud templates; Master Control and portal restyle to the chosen direction (after the show).
