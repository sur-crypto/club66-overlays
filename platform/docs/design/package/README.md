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

`bumper.html.tpl` (replace `@@LINE@@`): the mark lands, one tracked line (44 px, phone-legible), out; no red line (Director); over a cleared loop.
Made 11 December: "FRIDAY SESSIONS" over ISF mirror (photosafe 1.0), "MUSIC · MOVING IMAGE" over Chromatic Signal
(0.12), "CLUB66.TV" over frei0r vertigo (0.75). Original CLUB66 material built only from admitted clips (audit §22);
in Drive (CLUB66 folder) as club66-bumper-1/2/3; loaded like any loop through load-loops.sh.

## Spinning mark ident (90s style)

`spin-ident.html`: the CLUB66 mark extruded (21 stacked layers, darker towards the back) turning on its vertical axis,
one turn every 4 s, with a floor shadow and CLUB66.TV in caps; drifting colour field behind. 8 s ident made 11 December:
photosafe 0.25 flashes/s. Capture with `../../../../tmp/... anim/shoot.cjs`-style tools (`shoot.cjs` here needs a background clip;
the page has its own background, so capture it directly). The same spin can later run as an occasional corner-bug turn
once the engine has an animation layer.
