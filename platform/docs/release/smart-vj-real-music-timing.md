# Smart VJ: beat-grid timing on real music (19–20 December 2026)

The last engineering item before Sophia's review of the Smart VJ booth (open items, "real-music timing on the mixes").
Until now the grid had been checked only on click tracks.

## Method
- Music: the seven TWO YEARS sets as broadcast on 18 Dec, mono at 22.05 kHz.
- Grid: built from each whole set by the booth's own tool (`beatsync.py grid`, branch `feature/smart-vj-booth` at
  `847c73e`).
- Measurement: `engine/tools/vj_grid_music_check.py` (28ed0bf), over three 5-minute windows per set (early, middle,
  late). It compares each grid beat with full-spectrum percussive onsets, which the grid does not use (the grid
  snaps to low-end rises).
- Detector accuracy, on a synthetic track with known beats: it reads +3.6 ms, p95 4.7 ms. A grid deliberately 30 ms
  late reads 26.2 ms.
- Limits (Smart VJ addendum): phase error ≤ 50 ms median and ≤ 100 ms p95.

## Results: all seven pass

| Set | Tempo | Phase median \|e\| | Phase p95 \|e\| | Signed median | Coverage | Steadiness median / p95 |
|---|---|---|---|---|---|---|
| 01 If U Moustache | 92.3 BPM | 21.5 ms | 89.1 ms | −10.1 ms | 68% | 27.2 / 125.6 ms |
| 02 Hurricane Richard | 129.2 BPM | 17.2 ms | 62.2 ms | −14.1 ms | 88% | 12.3 / 45.8 ms |
| 03 Jackie C | 129.2 BPM | 38.9 ms | 91.8 ms | −32.1 ms | 91% | 13.8 / 56.0 ms |
| 04 Elmasan + Smpl | 129.2 BPM | 39.3 ms | 93.1 ms | −26.3 ms | 88% | 14.9 / 56.9 ms |
| 05 Principleasure | 117.5 BPM | 16.2 ms | 77.4 ms | −14.9 ms | 87% | 11.9 / 52.2 ms |
| 06 Rubnoise | 103.4 BPM | 23.0 ms | 65.9 ms | −7.9 ms | 89% | 32.2 / 111.3 ms |
| 07 Paradisexclub | 123.1 BPM | 15.7 ms | 76.5 ms | −11.9 ms | 83% | 11.8 / 72.5 ms |

Coverage: the share of measured beats with a percussive onset within ±100 ms. Beatless passages have none.

## Findings
- **A consistent lean:** every grid sits 8–32 ms after the full-spectrum onset (signed medians, before the
  detector's +3.6 ms). The grid follows the kick's low end, and a kick's high-frequency click arrives before its bass.
  - A test that moved the grid to the start of the low-end rise changed set 03 by only 2 ms (−32.1 → −30.0), so the
    lean comes from the music, not from where the grid snaps.
  - The grid is unchanged. If the picture should land on the click rather than the bass, the booth's existing
    picture-offset calibration can absorb a further −15 ms. That is a decision for Sophia and the Director.
- **Margins:**
  - sets 03 and 04 are closest to the median limit (39 ms against 50);
  - sets 01, 03 and 04 are closest to p95 (89–93 ms against 100).
- **Steadiness:** sets 01 (92 BPM, broken beats) and 06 have the least steady grids (p95 126 and 111 ms). Those are
  passages where the tracker follows a changing groove; phase still passes there.

## Status
The real-music timing item is closed. Next: Sophia's review of the booth.
