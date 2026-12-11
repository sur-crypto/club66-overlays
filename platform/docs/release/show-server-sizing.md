# CLUB66 — Show engine server: sizing recommendation

CLUB66-ENG-SIZING-2026-12 · Draft for independent review · CLUB66 independent project (not SSG)

Owner: Eron Surdam · Drafted by: Adrian Laurent · Reviewed by: Pending (Sophia Weiss) · Evidence verified by: Adrian
Laurent (development measurements below; no show-server measurement yet) · Approved by: Pending · Approval date:
Pending · Effective date: Pending

Approval rests on: the 8-hour soak (`soak-acceptance.md`, S1–S12) passes on the chosen configuration before 18 December.

Status: recommendation only. Provisioning, resizing and spend require Eron Surdam's written approval.

## 1. What the show needs (requirement, not the development container's limits)

Programme quality is fixed: 1920×1080 at 30 fps, video 4500 kb/s and audio 256 kb/s, x264 `veryfast`, a 15 s safety
delay with a ready-encoded safe stream, the visual library and station visualizer, artist cards, an archive
recording, and up to two live artists plus two guest VJs over SRT. Optionally there's a second destination (Mixcloud);
it reuses the same encode, so it adds network, not CPU.

## 2. Measured demand

30-minute show-equivalent dry run (one live SRT artist, two recorded sets, the full command cycle, RTMP output),
development container with 4 vCPU (Xeon 2.3 GHz):

| Measure | Result |
|---|---|
| Engine CPU | median 3.04, p95 3.29, max 3.41 cores |
| Host CPU (engine + test sender + receiver) | p95 96.6 % |
| Frame rate | 29+ fps in 86 % of samples, minimum 20.7 (fails S3) |
| Engine memory | 1.18 → 1.21 GB, trend +145 MB/h; host peak 10 % of 16 GB |
| Output | 4.78 Mb/s, backlog 0 s, 0 overruns, 0 reconnects |
| Files / threads | 161 → 162 / 207 → 208 |

The engine was CPU-starved: frames dropped while it sat at about 3.3 cores. Its unconstrained demand is higher. Under
saturation the encoded output also carried repeated video timestamps (F-11), which disappear with headroom.

Projection for the show's worst case: about 3.5 cores measured-plus-margin for this load, about 0.5–0.8 core per
additional live SRT input (one more artist, two VJs), and preview/visualizer peaks. That gives **about 5–6 cores at
peak**.

## 3. Options

Headroom = the S4 limit (host CPU p95 ≤ 70 %) against projected peak demand. Prices are approximate on-demand list
prices for us-west1, to be confirmed in the Google Cloud pricing calculator before approval. Billing is per second,
and only while the server runs.

| Configuration | vCPU / RAM | 70 % budget | vs ~5–6 cores peak | ≈ $/hour |
|---|---|---|---|---|
| e2-standard-4 (today) | 4 / 16 GB | 2.8 cores | insufficient (measured) | 0.13 |
| **n2-standard-8** | 8 / 32 GB | 5.6 cores | sufficient, little to spare at the worst case | 0.39 |
| e2-standard-8 | 8 / 32 GB | 5.6 cores | as above, with less consistent per-core speed | 0.27 |
| n2-standard-16 | 16 / 64 GB | 11.2 cores | ample (about 2× peak) | 0.78 |

A GCE vCPU is a hyperthread. 8 vCPU is 4 physical cores, and x264 gains less than 2× from hyperthreading, which is
why the worst case is close for 8 vCPU. E2 machines can run on varying CPU platforms with dynamic resource
management, while N2 gives consistent per-core performance, which matters more for real-time encoding than the
price difference.

Full-load functional check (four live inputs, archive on, 3 minutes, same container): every measure produced; the
engine received only about 2.7 cores because the four test senders took about 0.6 core each, and frame rate collapsed
(29+ fps in 6 % of samples). The engine's unconstrained full-load demand cannot be measured on a 4-vCPU machine.

## 4. Recommendation

0. **Sizing runs first:** 30 minutes at full load (`tools/soak_check.py <dir> 30`) on n2-standard-8, and on
   n2-standard-16 if S3 or S4 fails or engine CPU p95 is above 60 %. Each costs well under $1.
1. **n2-standard-8 (8 vCPU / 32 GB) as the show configuration**, provided the 8-hour soak passes S1–S12 with the
   full show load (two live inputs, two VJ inputs, archive on). If S3 or S4 fails, or CPU p95 is above 60 % (keeping
   a margin for real artists' higher-motion video), move to **n2-standard-16** and re-run the soak.
2. **Engine boot disk 30 GB → 100 GB (pd-balanced).** An 8-hour archive is about 17 GB (S11). That's about $7 per
   month more, billed while the disk exists, even with the server stopped.
3. Memory: 32 GB is ample. The +145 MB/h trend projects to about 3 GB at 12 h.

Approximate total for rehearsals and the show: about 30 server-hours (8-hour soak, three 4-hour rehearsals, an
8-hour show day). That's about $12 on n2-standard-8 or about $23 on n2-standard-16, plus about $2 of internet egress
per destination per show (≈17 GB at 4.8 Mb/s over 8 hours) and the disk.

## 5. Steps once approved (Cloud Shell; the server must be stopped to change its type)

```
gcloud compute instances stop club66-engine --zone=us-west1-b
gcloud compute instances set-machine-type club66-engine --zone=us-west1-b --machine-type=n2-standard-8
gcloud compute disks resize club66-engine --zone=us-west1-b --size=100GB
gcloud compute instances start club66-engine --zone=us-west1-b
```

Ubuntu grows the root filesystem to the new disk size at boot. Check with `df -h /`. Rollback: the same commands
with the previous type (e2-standard-4). A disk cannot be shrunk; this is the one irreversible step, and it only adds
storage.

## 6. Validation: the 8-hour soak on the chosen server

Deploy the release-candidate SHA per `rehearsal-deployment.md`, stop the engine service, then:

```
gcloud compute ssh club66-engine --zone=us-west1-b --command="sudo systemctl stop club66-engine && cd /opt/club66/platform && sudo nohup python3 tools/soak_check.py /var/lib/club66/soak 480 veryfast > /var/lib/club66/soak.log 2>&1 &"
```

Results are in `/var/lib/club66/soak/soak-report.txt` (S1–S12) with the raw series in `soak.json`. If the analysis is
interrupted, re-run it on the saved data with `tools/soak_check.py /var/lib/club66/soak analyse`. Restart the engine
service afterwards: `sudo systemctl start club66-engine`.

## 7. Outcome (11 December)

- n2-standard-8: 11/12 after the S10 verifier correction; S3 96.7 % (target 99 %).
- n2-standard-16: unavailable. The project's global vCPU quota is 12; Google's automated review refused 24.
- **n2-custom-10-40960 (10 vCPU, 40 GB), Director-approved:** with the corrected harness (artist streams encoded before
  the run, as on show day) sizing is **12/12**: S3 100 % (min 29.6 fps), engine CPU p95 48 %, host p95 50 %. With the
  old harness, which encoded four artist streams on the engine server, it was 11/12 (S3 98.3 %, host p95 95 %).
- About $0.51 an hour list price; plan through the show about $27 including spend so far, within the $50 per-show limit.
- 8-hour soak on this type started 11 December 00:13:47 UTC; its S1–S12 verdicts decide show readiness.
