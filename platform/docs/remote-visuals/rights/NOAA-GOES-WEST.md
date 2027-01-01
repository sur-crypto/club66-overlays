# Rights record: NOAA GOES-West, Pacific Southwest sector

For Sophia Weiss to check and record. Prepared by engineering on 31 Dec 2026, after the Director's admission
("do it", 31 Dec). Nothing here is admitted until it is recorded below.

**Covers** the register entry `NOAA-GOES-WEST-PSW-TL` (CLUB66's own 24 h time-lapse), in
`docs/remote-visuals/la-camera-candidates.json`. The near-live still (`NOAA-GOES-WEST-PSW`) was withdrawn on
1 Jan 2027: no stills on air (Director).

## The source

- **Operator:** NOAA/NESDIS Center for Satellite Applications and Research (STAR), a US Government agency.
- **The picture:** GOES-18 (GOES-West), ABI, GeoColor composite, Pacific Southwest sector, 2400 x 2400 px, a new
  image every 5 minutes.
  - Address: `https://cdn.star.nesdis.noaa.gov/GOES18/ABI/SECTOR/psw/GEOCOLOR/2400x2400.jpg`.
  - The host is pinned to that sector's path.
- **Time:** taken from the server's Last-Modified header (checked present, 31 Dec).

## The evidence

1. **STAR's product disclaimer** (https://star.nesdis.noaa.gov/star/productdisclaimer.php, read 31 Dec 2026):
   "Users are free to use the images or information hosted on this site as they wish, as long as credit is given
   to the NOAA / NESDIS Center for Satellite Applications and Research."
2. **Status:** a work of the US Government; no copyright in the US (17 U.S.C. § 105).
3. **Not an official product:** STAR states that the images on its web servers, including the GOES Image Viewer,
   are not official NOAA products. We imply no NOAA endorsement.

## What we do with it, and why each is covered

| Use | Covered by |
|---|---|
| Show it live on Twitch, record it, archive it, and use it with partner credits on air (CLUB66 treated as commercial) | Item 1 ("as they wish"); item 2 |
| CLUB66's own time-lapse from the stills | Item 1; item 2 |
| **Crop** to 16:9 (x 0, y 0.34, w 1, h 0.5625), which takes off the NOAA emblem and caption strip | Item 1. The emblem is taken off so that nothing implies NOAA's endorsement (item 3) |
| Credit on screen: "NOAA/NESDIS STAR" with the time | Item 1's condition |

## Points for the reviewer

- **GeoColor's makers:** the GeoColor algorithm was developed with CIRA at Colorado State University. CIRA asks for
  "CSU/CIRA & NOAA" on CIRA's own media (https://satlib.cira.colostate.edu/credit-media). These images are STAR's,
  hosted on STAR's site, so STAR's terms apply. Whether to credit "NOAA/NESDIS STAR · GeoColor CSU/CIRA" is for you
  to decide.
- **People:** at a satellite's scale (a pixel is roughly a kilometre), no person can be identified.
- **City lights:** the night-time city lights are part of the GeoColor product as STAR publishes it.
- **Satellite changes:** if NOAA moves the West role to another satellite, the address changes and this record
  should be checked again.

## Proved in development (31 Dec)

- **Captures:** a live capture from NOAA, and a 24 h time-lapse from 145 frames. Both went through the real pipeline
  in a development copy of the library: cropped, flash-checked (still 0.0, time-lapse 1.5 flashes/s; both safe) and
  waiting for review.
- **Cost:** one capture uses 13.6 s of CPU, about 0.05 of a core at one capture every 5 minutes.
- **Checks:** engine suite 338 passed; camera check 40 of 40.

## Record

- Rights evidence recorded by: ________________ (Sophia Weiss)  Date: ________
- Decision: admit / hold / refuse. Credit wording: ________________
