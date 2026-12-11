# CLUB66 broadcast graphics package — trial (11 December)

Director's brief: "Super Bowl level but club": broadcast-grade, animated, MTV-locator behaviour (shown at set start
and then regularly, not permanently), four corners (mark top-left, partner credit top-right, now playing
bottom-left, up next bottom-right).

- `package.html`: one 20 s timeline with the stinger (0–1.6 s: dark angled panels and the CLUB66 mark;
  never a white full frame), the animated now-playing card (1.4–10 s) and the animated up next (12–19 s).
- `line-card.html`: the Line card on its own.
- `shoot.cjs`: deterministic capture (every CSS animation paused at t, transparent background) laid over a programme clip:
  `node shoot.cjs package.html <background.mp4> out.mp4 20`.

Trial over the ISF mirror loop: photosafe 1.15 flashes/s (the clip alone: 1.21), a pass.

The engine path is: render each artist's in/out animation from these pages as transparent frames before the show (as the slate and loops
are built), and have the engine play them on the card schedule. That is a new engine layer: post-freeze, with Director
approval, Sophia's review and a new candidate's gates. The Director can supply his own animations (After Effects,
1920x1080 with alpha, ProRes 4444 or PNG sequence) for stingers and idents.

## Bumpers (8 s idents)

`bumper.html.tpl` (replace `@@LINE@@`): the mark lands, one tracked line in the CLUB66 identity type (club66.tv style.css v0.66.083: Helvetica Neue 400 caps, 0.045em; Inter on the server; 40 px, phone-legible), out; no red line (Director); over a cleared loop.
Made 11 December: "FRIDAY SESSIONS" over ISF mirror (photosafe 1.0), "MUSIC · MOVING IMAGE" over Chromatic Signal
(0.12), "CLUB66.TV" over frei0r vertigo (0.75). Original CLUB66 material built only from admitted clips (audit §22);
in Drive (CLUB66 folder) as club66-bumper-1/2/3; loaded like any loop through load-loops.sh.


## Spinning mark (90s style): withdrawn

The hand-built CSS version was not good enough (Director, 11 December). A spinning or orbiting mark comes from a
proper tool or from the Director's own animation, then goes through the usual flash check and loads like a loop.

## Brand rules from the Director (11 December)

- Typography: match club66.tv's current stylesheet (Helvetica Neue 400 caps, titles untracked, body ~0.045em, mono
  kickers and dates); Inter only where Helvetica Neue is not installed. All caps. Sized for phones.
- CLUB66's own surfaces (station screens, bumpers, cards): no soft colour gradients ("too Apple for our branding").
  Plain #050505, static, footage, texture or other graphic treatments are fine.
- Artists' visuals: gradients welcome (Chromatic Signal and similar are for the programme, not the station identity).
- No red lines; the small live dot is the only red.
- No hand-built 3D: animated marks come from a proper tool or from the Director.

## Bumper set (11 December, after the Director's notes)

- FRIDAY SESSIONS over the ISF mirror loop (photosafe 1.0).
- CLUB66.TV minimal and reversed: club66.tv's light theme, black mark and type on #F4F4F4, no footage (`bumper-club66tv-minimal.html`, photosafe 0.12).
- MUSIC · MOVING IMAGE dropped (Director).
- CLUB66.TV with the hierarchy reversed (Director): small mark (92 px), large CLUB66.TV (200 px, site title style) on #050505 (`bumper-club66tv-big-type.html`, photosafe 0.12). The light-theme version stays as an alternative.
