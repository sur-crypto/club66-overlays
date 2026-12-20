# Master Control source card: component review and redesign (20 December 2026)

A peer review of the source card, made independently from screenshots and code, then the redesign. Engineering:
Adrian Laurent.

## What the review found
1. **On air was weaker than preview.** On air had a 1 px red border at 70%; preview a 2 px green ring. The
   PICTURE/SOUND badges sat over the artwork, and the on-air slate's status still said "Ready".
2. **Take was a white fill on every card.** Everywhere else in the console, white fill means "selected" (AUTO,
   1 DARK), so the grid read as eleven selections.
3. **The port was the headline.** "Artist A (port 9321)" was the title, "NO ARTIST NAME YET" was louder still,
   and on a phone the title was truncated.
4. **Ragged rhythm.** Take and Kill sat at different heights on each card type, so there was no fixed path for
   the hand.
5. **Button grammar changed by type.** Picture was primary on some cards and secondary on others, Kill moved
   about, and a prose note stood where a button would be.
6. **State was small and scattered.** A 7 px dot, an empty reserved command line, and the key number in a chip
   over the picture.
7. **Preview had no visible affordance.**
8. **Phone.** Two columns of about 160 px cards: truncated titles and wrapping labels.

## The card now (top to bottom)
- **State strip:** the key number in mono, then the type ("LIVE · 9321", "PICTURE ONLY · 9323", "RECORDED",
  "STATION SCREEN", "SAFE SLATE"), then the state on the right.
  - On air: the whole strip is solid red and reads "ON AIR · PICTURE + SOUND", "· PICTURE" or "· SOUND", with a
    2 px red frame round the card.
  - Preview: a green "PREVIEW" tag and the green ring.
  - Killed: a red outline "KILLED" tag and a dimmed picture.
- **Picture,** with nothing drawn over it. On hover or focus it shows "PREVIEW · n", so the click target is
  discoverable.
- **Title:** the artist's name if set, otherwise the input's name without its port. Then one status line, where a
  command's progress replaces the health text while it lasts (no reserved empty line).
- **Main row:** all buttons outlined. Take is set apart by width and weight. A button **fills red while its route
  is on air from this card**, so the buttons double as tally. Picture-only feeds have one full-width Picture
  button; the strip already says "picture only".
- **Secondary row:** the same height on every card, so main rows line up across the grid. Cue on recorded sets;
  Kill always bottom right, with clear space above it.
- **Phone:** one card per row, the picture beside the title and state, and full-width rows below. Touch targets
  are 44 px.

## Unchanged
- The ground, the type, and red only for on air and danger.
- Green for preview.
- The picture as the preview target, and keys 1–9.
- Kill as an outline (it never competes with the filled Stop all output).
- First-press Kill and Stop; a second press to allow a killed source again.
- The 12 px floor.

## Checks
- Design audit, 63 captures: accessibility results identical to the baseline.
- Master Control UX checks: all pass. One run failed the three refusal-display checks, which read the global
  command line; three reruns and the previous version pass, so it is a timing flake and not this change.
- Engine unit tests: 219 pass.
