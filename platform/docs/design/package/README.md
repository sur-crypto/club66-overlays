# CLUB66 broadcast graphics package — trial (11 December)

Director's brief: "Super Bowl level but club": broadcast-grade, animated, MTV-locator behaviour (shown at set start
and then regularly, not permanently), four corners (mark top-left, partner credit top-right, now playing
bottom-left, up next bottom-right).

- `package.html`: one 20 s timeline with the stinger (0–1.6 s: dark angled panels, a red rule, the CLUB66 mark;
  never a white full frame), the animated now-playing card (1.4–10 s) and the animated up next (12–19 s).
- `line-card.html`: the Line card on its own.
- `shoot.cjs`: deterministic capture (every CSS animation paused at t, transparent background) laid over a programme clip:
  `node shoot.cjs package.html <background.mp4> out.mp4 20`.

Trial over the ISF mirror loop: photosafe 1.15 flashes/s (the clip alone: 1.21), a pass.

The engine path is: render each artist's in/out animation from these pages as transparent frames before the show (as the slate and loops
are built), and have the engine play them on the card schedule. That is a new engine layer: post-freeze, with Director
approval, Sophia's review and a new candidate's gates. The Director can supply his own animations (After Effects,
1920x1080 with alpha, ProRes 4444 or PNG sequence) for stingers and idents.
