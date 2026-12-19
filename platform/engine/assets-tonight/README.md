# Starting soon, seven artists (18 Dec)

MTHD is out (Director, 18 Dec), so Cori's opening line on the red Starting soon screen says "seven artists over seven
hours". Picture identical to `assets/starting-red.mp4` (frame difference 0.00 at 5, 60 and 150 s); only the voice
line differs. On the show engine it is served from a copy of the deployed assets folder
(`/var/lib/club66/assets-show`, engine flag `--assets`), so the pinned build's files stay untouched.

# Intermission without the voice (18 Dec)

The station loop runs continuously and is not restarted when it comes on air, so in 17-39 s gaps Cori's line could
start or stop mid-sentence (about 1 in 3 over the night). Director: option 1, the music bed only. Picture identical to
`assets/loop-red.mp4` (frame difference 0.00); the bed at -29.1 LUFS: the engine sets the station loop's gain from the standard
`loop.mp4` (+1.1 dB, voiced), so the bed airs at about -28 LUFS, as before. Served as `/var/lib/club66/assets-show/loop-red.mp4`.
