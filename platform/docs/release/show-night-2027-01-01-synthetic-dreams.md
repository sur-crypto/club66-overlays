# SYNTHETIC DREAMS · PARADISEXCLUB · 1 Jan 2027 (record)

A one-off broadcast of the Director's new mix, PXCLB 2027 (38 min 32 s).

- **Description:** "An experiment in electronic music."
- **Destinations:** Twitch and Mixcloud, with the event on club66.tv.
- **Go-ahead:** the Director's, in writing, in the engineering session. Going public: "yes approve all, go live at 10pm",
  then "ok go". Mixcloud: "can you switch mixcloud on".
- **Not reviewed:** neither Sophia nor Marcus reviewed any of it beforehand.

## What went out

**Picture:** one rendered video, `hour.py` (engine/assets/oneoff/hny-2027/recipe).
- PERFORM's analog chain, played by the mix, over NOAA GOES-West/East, NASA SDO and NASA EPIC (public domain).
- A picture every 2 min, with a slow zoom and NORMAL / KICK / GLITCH sections. Credits are burned in.
- The red Sun (SDO 304) was replaced by the teal Sun (131): it flashed saturated red at every step of the ladder.
- 19 pieces, each measured; then the whole: max 1.5 flashes/s (limit 3).

**Engine:** the reviewed build, 6df17d7.
- A copy of the show's assets holds the New Year Spectrum screens (CLUB66 · 2027 · 01.01.2027 · HAPPY NEW YEAR).
- `--file paradisexclub` = the video, at 8 Mb/s, MD5 72d065a5774ac60448508db39aaabb4d.
- The artist card line reads "SYNTHETIC DREAMS · CLUB66.TV". Look: line.
- Settings before tonight: `/etc/club66/engine.env.bak-20270101-two-years`, plus a `before-public` copy.

**Sound:** the mix measured -14.9 LUFS, LRA 4.7 LU. The engine's file gain, +0.7 dB, brings it to -14 LUFS.

**club66.tv:** event `2027-01-01`, page `synthetic-dreams`, 22:00–22:50 PT.
- Made on the portal server with the studio's own flyer code, because Programme only makes the next monthly show.
- Approved and published on the Director's go. The card went through three versions (final: v3). The event's history
  records each step.
- Subscribers: none on the list, so no reminder went out.

## Timeline (PT)

| Time | Event |
|---|---|
| 20:16 | Show server started |
| 20:44–20:59 | Video uploaded (2,410,036,242 bytes, MD5 checked on the server) |
| 21:34 | Installed; engine restarted in private test mode |
| 21:37–21:38 | Private test: Starting soon, then the set for 40 s (Twitch bandwidth test, 4.85 Mb/s, no alerts); set cued back to its start |
| 21:46:55 | Twitch public (Director's GO); Starting soon on air |
| 21:53:36 | Mixcloud on (Director) |
| 22:00:00 | The set, from a timer |
| 22:10–22:11 | The Envato footage collection on the picture, about a minute; the Director took it off ("no envato") |
| 22:18:41–22:20:11 and 22:23:41–22:25:21 | The Chromatic Signal on the picture (engineering as live VJ, on the Director's word); then the Director asked for the set's own picture, and the remaining cuts were cancelled |
| 22:38:34 | End screen, from a timer |
| 22:49 | Close-down (Director: "close"): the End screen was on air; Mixcloud off, the engine stopped, the two-years settings restored (Twitch private), the show server parked; club66.tv reads "concluded" |

## For next time (the Director, tonight)

- **Effects:** gradual only. No beat-synced effects: no KICK sections, nothing on the kick.
- **The tear:** the big rip, rather than little waves, where a picture is bent. It must be kept short and held, so it
  doesn't strobe. In the story, 0.6 s tears flashed 9 times a second; 0.3 s tears held for two frames measured 1.5.
- **Envato footage:** liked, but not to be reused today.
- **The CLUB66 geometry studies (circles and pills):** to be rendered at HD length and admitted for a future show.
- **Instagram story:** `engine/assets/oneoff/hny-2027/story/` (clean, and fully bent with the rips).

## Still to do

- **Done at 22:49:** close-down and the settings restored. Tonight's settings are kept as
  `/etc/club66/engine.env.synthetic-dreams-20270101`, with the video and its assets copy in /var/lib/club66/media.
- **Reviews:** Sophia's review of the new tools (perform_music, hour.py) before they become part of a show's routine.
