# Gate I — media proof of concept

Status: **passes locally** (2026-12-04). Not yet run against Twitch: the
development container has no network route to Twitch ingest.

## What was proven

`engine/tools/gate1_check.py` runs the real engine (`club66_engine/playout.py`)
with two synthetic remote artists over SRT, one recorded file and a station loop.
Each source has its own colour and tone, so the recording is checked frame by
frame (picture) and by FFT (sound).

| Check | Spec | Result |
|---|---|---|
| Two remote live inputs connected at the same time | AT-01 | pass |
| Live → recorded → live switching, one continuous encode, 29.9 fps throughout | AT-02 | pass |
| Picture swapped to station loop mid-set; artist's music continues; loop's own audio never airs | AT-03 | pass |
| Artist connection dies on air → station loop picture and safe silence, 3.7 s after loss | AT-04 | pass |
| KILL needs authorization; killed source is torn down and refused until reauthorized | AT-05 (logic) | pass |
| STOP ALL latches; takes refused; unauthorized resume refused; resume restores nothing | AT-06 (logic) | pass |
| Output H.264 Main 1920×1080 30 fps, AAC 48 kHz stereo, 2.00 s keyframes | §10 | pass |
| CLUB66 lower-third overlay composited over programme video | §03 | pass |

Measured cost on a 4-core VM, 1080p30 x264 `veryfast` at 4,500 kbps plus four inputs:
**~1.3 cores** without an overlay, **~1.9 cores** with the lower-third overlay
(three full-frame layers are blended). The check passes in both configurations.

Also verified: RTMP output reaches a real RTMP server on the expected
`app/<key>?bandwidthtest=true` path (1080p30 H.264 ~4.6 Mbps, AAC 160 kbps), the
stream key never appears in any process's command line, and SRT senders without
the passphrase, or with a wrong one, are refused.

Run it:

```
sudo apt-get install gstreamer1.0-{tools,plugins-base,plugins-good,plugins-bad,plugins-ugly,libav,x} \
    python3-gi python3-gst-1.0 ffmpeg
pip install numpy
node engine/tools/render_overlay.mjs ../club66-lower-third.html /tmp/g1/lower-third.png --text "DJ Name=TEST"
python3 engine/tools/gate1_check.py /tmp/g1 /tmp/g1/lower-third.png   # overlay optional
```

## Running it for real

On Google Cloud follow [gcp-setup.md](gcp-setup.md); it wraps everything below in a
systemd service with secrets from Secret Manager. By hand:

```
export CLUB66_OPERATOR_TOKEN=...        # from the secret manager
export CLUB66_OUTPUT=...                # rtmps:// URL including the stream key, from the secret manager
export CLUB66_SRT_PASSPHRASE=...        # 10-79 chars; artists must use the same one
python3 -m club66_engine.playout \
    --srt artist-a=9001 --srt artist-b=9002 \
    --file set1=/media/set1.mp4 \
    --station-loop /media/station-loop.mp4 \
    --overlay /media/lower-third.png
```

The stream key is read from the environment so it never appears in shell
history, logs or this repository. Do not paste it into chat or Drive.

**First Twitch test without going public:** append `?bandwidthtest=true` to the
stream key in `CLUB66_OUTPUT`. Twitch accepts and measures the stream but does
not broadcast it. Twitch's RTMPS ingest is
`rtmps://ingest.global-contribute.live-video.net:443/app/<key>`.

Control (operator token required for safety commands):

```
curl localhost:8700/state
curl -X POST localhost:8700/command -H "Authorization: Bearer $CLUB66_OPERATOR_TOKEN" \
     -d '{"op":"take_source","source":"live/artist-a","actor":"eron"}'
```

Ops: `take_source`, `select_audio`, `select_video`, `mute_audio`, `cut_video`,
`kill_source`, `reauthorize_source`, `stop_all_output`, `resume`, `set_mode`, `sponsor_layer`.

## Artist OBS settings (SRT)

- Server: `srt://<engine-host>:<port>?mode=caller&latency=200000&passphrase=<PASSPHRASE>&pbkeylen=16`
- Keyframe interval **2 s**, H.264, AAC 48 kHz stereo, 720p or 1080p, 4–6 Mbps
- OBS already packetises SRT correctly. Two problems found while testing other
  senders, both of which make the engine discard the stream:
  - SPS/PPS must repeat with each keyframe, or a late-joining engine can't decode.
  - MPEG-TS must be sent in 1316-byte chunks (7×188); larger messages are dropped by SRT live mode.

## Known gaps (scheduled for Gate II)

- **No safety delay yet.** KILL tears down the source pipeline (discarding what it holds)
  but there is no 10–20 s delay buffer to purge; that buffer is Gate II, with AT-05 measured on timecoded material.
- **STOP drops data but keeps the destination connection open.** Gate II closes the connection and blocks reconnect.
- **No destination reconnect.** If Twitch drops the connection the engine logs an error; bounded reconnect is Gate II.
- **Silence detection** (level-based, longer threshold) is not done; fallback triggers on absent media only.
- **Overlay is a still frame** rendered from the HTML page; animations are frozen.
- **No separate emergency console or WebRTC preview yet.**
- **Ingest auth:** one shared SRT passphrase for all artists; the PoC listens for SRT directly. Production puts MediaMTX in front for
  per-artist expiring keys (`infra/mediamtx.yml`); downloading MediaMTX was blocked in the dev container.
