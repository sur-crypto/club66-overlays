# Graphics package: safe zones and timing (as built, 19 December)

These are the numbers the engine actually uses, from `engine/club66_engine/cards.py`, `playout.py` and
`engine/assets/manifest.json`. New graphics, including the Director's own After Effects idents, should fit them.
The frame is 1920 × 1080 at 30 fps, and every position is in programme pixels from the top-left corner.

## Safe zones

| Area | Rule |
|---|---|
| Title safe (all text) | 96 px in from the left, right and bottom edges. That keeps text clear of Twitch's player controls along the bottom. |
| Top | Text starts at least 64 px down (the partner credit sits at 64 px). |
| Corner mark | The CLUB66 bug is the only element allowed outside title safe: it is a mark, not text. |

## Where each layer sits

| Layer | Canvas (x, y, w × h) | Content placement |
|---|---|---|
| Artist card ("now playing", all looks) | 0, 660, 1400 × 420 | Text block 96 px from the left edge and 96 px from the bottom. The classic card is the exception: 80 px and 72 px. |
| Next set card | 0, 660, 1400 × 420 | As the artist card. |
| Up next | 520, 660, 1400 × 420 | Right-aligned: text ends 96 px from the right edge and 96 px from the bottom. |
| Partner credit | 440, 48, 1400 × 420 | Right-aligned: 80 px from the right edge, 64 px from the top. |
| CLUB66 bug | 1784, 945, 100 × 107 | Bottom right: 36 px from the right edge, 28 px from the bottom. |
| Station screens (starting, intermission, end) | Full frame | Built with their own safe margins. They replace the picture; no cards are shown over them. |

Card name: the longest name is scaled down to fit 1100 px of canvas width (before supersampling). Names never wrap.

## Legibility behind text

| Look | Shadow behind text | Measured worst case over 15 bright show frames |
|---|---|---|
| Line | Wide soft shadow, darkness 235 | — |
| Red | Tight shadow (`RED_SCRIM_SHAPE`), darkness 250 (Director, 19 Dec) | Red name 3.21:1 (needs 3:1); white lines 4.89:1 (needs 4.5:1) |

Lighter shadows fail: at darkness 210 the red name measured 2.40:1. See `docs/design/card-scrim-study/`.

## Timing

| What | Engine default | 18 Dec show | Setting |
|---|---|---|---|
| Card entrance | 450 ms fade with a 40 px slide in | same | `CLUB66_CARD_MOTION_MS` (0 = cut) |
| Card exit | 450 ms fade | same | same |
| Card on screen | 20 s (0–60) | 20 s; 30 s proposed for the next show | `CLUB66_AUTO_CARD_SECONDS`, or the event package's `auto_card_s` |
| Card repeat during a set | off | every 120 s | `auto_card_every_s` (0–1800) |
| Up next: window before the next set | off | last 300 s | `upnext_window_s` |
| Up next: repeat inside that window | every 240 s (minimum 30) | every 300 s | `upnext_every_s` |
| Picture crossfade between sources | off (cut) | off | `CLUB66_FADE_MS` (0–3000) |
| Station screen look change | only after 2 s off the programme | same | `STATION_HOLD_S` |
| Visual clip change | no black frame (relay, b90c133) | 1 black frame (fixed after the show) | — |

When graphics are shown:
- The artist card comes up when a set is taken, then repeats on schedule.
- Up next is never shown while output is stopped, over station screens or the slate, or while an artist card is up.

## Delivering your own animation

Supply stingers and idents at 1920 × 1080, 30 fps, with alpha: ProRes 4444 or a PNG sequence. Keep every text frame
inside title safe.

Every frame must pass photosafe (under 3 flashes per second, at every moment) before it is admitted.
