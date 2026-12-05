# Google Cloud setup — CLUB66 broadcast engine

Gets the Gate I engine running on Google Cloud and sending a **Twitch bandwidth
test** (Twitch receives and measures the stream, nobody can watch it). Going
public is a separate, deliberate step at the end.

About 45 minutes. Everything is typed into **Cloud Shell**, a terminal in the
browser, so nothing needs installing on your computer.

What you end up with:

| Piece | Name |
|---|---|
| Project | `club66-broadcast-…` |
| Server | `club66-engine`: 4 vCPU / 16 GB, Ubuntu 24.04, Oregon (`us-west1-b`) |
| Fixed public address | `club66-engine-ip` |
| Artist ports | UDP 9001 (artist A), 9002 (artist B), 9003–9004 (guest VJs A and B, picture only), SRT with passphrase |
| Secrets | `twitch-stream-key`, `club66-operator-token`, `club66-srt-passphrase` |
| Engine service | `club66-engine` (systemd), operated with `c66` |

The engine's control port is **not** open to the internet. You operate it from
the server itself (via SSH).

---

## Quick path: one command

After step 1 (account, free trial, Cloud Shell open), paste this into Cloud Shell:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sur-crypto/club66-overlays/claude/club66-broadcast-platform-npwhhj/platform/infra/gcp/bootstrap.sh)
```

It does steps 2–9 below by itself and asks only for the Twitch stream key, at a
hidden prompt. It takes 10–15 minutes and ends with a report in
`~/club66-setup-report.txt` (no secrets in it). It's safe to run again; anything
that already exists is reused. You still set the budget alert yourself (step 2).

---

## 1. Account and free trial

1. Sign in with the **CLUB66 Google account** (not a personal one, so it hands over cleanly).
2. Go to <https://cloud.google.com/free> → **Get started for free**. Enter the card; nothing is charged during the trial ($300 credit, 90 days).
3. Open <https://console.cloud.google.com> and click the **Cloud Shell** icon (`>_`, top right). A terminal opens at the bottom.

Paste each block below into Cloud Shell. Lines starting with `#` are comments.

## 2. Project

```bash
# Pick a unique id; change the suffix if the name is taken.
export PROJECT=club66-broadcast-$RANDOM
gcloud projects create "$PROJECT" --name="CLUB66 Broadcast"
gcloud config set project "$PROJECT"

# Attach the trial billing account.
gcloud billing projects link "$PROJECT" \
  --billing-account="$(gcloud billing accounts list --format='value(name.basename())' --limit=1)"

gcloud services enable compute.googleapis.com secretmanager.googleapis.com
echo "Project: $PROJECT   (write this down)"
```

If Cloud Shell restarts later, run `gcloud config set project <your project id>` again.

**Budget alert (do this now, in the browser):** Console → **Billing** →
**Budgets & alerts** → **Create budget** → amount **$50** → keep the 50/90/100% email
alerts. This only emails you; it does not stop anything.

## 3. Secrets

The stream key is typed at a hidden prompt, so it isn't shown on screen or saved
in shell history. Get it from Twitch: **Creator Dashboard → Settings → Stream →
Primary Stream key → Copy**.

```bash
read -rsp "Paste the Twitch stream key, then press Enter: " K; echo
printf '%s' "$K" | gcloud secrets create twitch-stream-key --replication-policy=automatic --data-file=-
unset K

# Random operator token and artist passphrase (hex, safe inside URLs).
openssl rand -hex 24 | tr -d '\n' | gcloud secrets create club66-operator-token --replication-policy=automatic --data-file=-
openssl rand -hex 12 | tr -d '\n' | gcloud secrets create club66-srt-passphrase --replication-policy=automatic --data-file=-
```

Never paste the stream key into chat, email, Drive or the repository. To replace it
later: `printf '%s' "$K" | gcloud secrets versions add twitch-stream-key --data-file=-`.

## 4. Server identity

The server gets its own account that can read those three secrets and nothing else.

```bash
gcloud iam service-accounts create club66-engine --display-name="CLUB66 engine"
export SA="club66-engine@${PROJECT}.iam.gserviceaccount.com"
for s in twitch-stream-key club66-operator-token club66-srt-passphrase; do
  gcloud secrets add-iam-policy-binding "$s" \
    --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor >/dev/null
done
```

## 5. Network

```bash
# Fixed public address, so artists' OBS settings never change.
gcloud compute addresses create club66-engine-ip --region=us-west1

# Artists' SRT streams. Only senders with the passphrase are accepted.
gcloud compute firewall-rules create club66-srt-ingest \
  --network=default --direction=INGRESS --action=allow \
  --rules=udp:9001-9004 --target-tags=club66-engine --source-ranges=0.0.0.0/0
```

SSH (port 22) is already allowed by the default network.

## 6. Server

```bash
gcloud compute instances create club66-engine \
  --zone=us-west1-b --machine-type=e2-standard-4 \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
  --boot-disk-size=30GB --boot-disk-type=pd-balanced \
  --address=club66-engine-ip --tags=club66-engine \
  --service-account="$SA" --scopes=cloud-platform
```

## 7. Install the engine

Connect to the server (first time: press Enter at the key prompts):

```bash
gcloud compute ssh club66-engine --zone=us-west1-b
```

You're now on the server (the prompt changes). Install:

```bash
sudo apt-get update -qq && sudo apt-get install -y -qq git
sudo git clone --branch claude/club66-broadcast-platform-npwhhj \
  https://github.com/sur-crypto/club66-overlays /opt/club66
sudo bash /opt/club66/platform/infra/gcp/install.sh
```

To update later: `sudo bash /opt/club66/platform/infra/gcp/install.sh`.

## 8. Prove the engine on this server

Runs the same automated Gate I check as in development (two simulated artists,
recorded file, failover, kill, latched stop), entirely on the server:

```bash
python3 /opt/club66/platform/engine/tools/gate1_check.py /tmp/gate1
```

Every line under **RESULTS** should say **PASS**. Note the `engine CPU` line;
it should be well under 400%.

## 9. Twitch bandwidth test (not public)

```bash
sudo systemctl enable --now club66-engine
journalctl -u club66-engine -n 20 --no-pager     # should say: Twitch output: BANDWIDTH TEST (not public)
c66 take station:loop                            # put the station loop on air
c66 state                                        # frames rising, sources healthy
```

Then open <https://inspector.twitch.tv>, sign in as the CLUB66 channel and open the
newest session. It should show about **4.6 Mbps**, **1920×1080 30 fps**, and a
steady bitrate graph with no disconnects. Leave it running 10–15 minutes.

If the connection fails, `journalctl -u club66-engine -f` shows why.

## 10. A real artist in OBS

Get the two values to give the artist (send the passphrase privately):

```bash
# in Cloud Shell, not on the server:
gcloud compute addresses describe club66-engine-ip --region=us-west1 --format='value(address)'
gcloud secrets versions access latest --secret=club66-srt-passphrase; echo
```

Artist's OBS (version 28 or newer):

- **Settings → Stream:** Service **Custom…**
  Server: `srt://<ADDRESS>:9001?mode=caller&latency=200000&passphrase=<PASSPHRASE>&pbkeylen=16`
  Stream Key: leave empty. (Artist B uses port **9002**; guest VJs use **9003** and **9004**, picture only: any sound they send is dropped.)
- **Settings → Output → Streaming:** encoder x264 or hardware, Rate control **CBR**,
  bitrate **4500–6000 Kbps**, **Keyframe interval 2 s**.
- **Settings → Audio:** sample rate **48 kHz**, stereo.
- **Settings → Video:** 1920×1080 or 1280×720, 30 fps.

When they press **Start Streaming**, on the server:

```bash
c66 state            # live/artist-a: video_age_s and audio_age_s stay under 0.5
c66 take live/artist-a
```

and check Twitch Inspector again. Useful commands during a set:

```bash
c66 video station:loop     # swap the picture, keep the music
c66 take live/artist-a     # back to the artist's camera
c66 kill live/artist-a     # take them off air and block them (c66 reauth to allow again)
c66 stop                   # STOP ALL OUTPUT (latched)   then: c66 resume
c66 audit                  # every command, who sent it, accepted or not
```

## 11. Media, overlays, station loop

Copy files up from Cloud Shell (upload them to Cloud Shell first via its **⋮ → Upload** menu):

```bash
gcloud compute scp set1.mp4 loop.mp4 lower-third.png club66-engine:/tmp/ --zone=us-west1-b
```

On the server:

```bash
sudo mv /tmp/{set1.mp4,loop.mp4,lower-third.png} /var/lib/club66/media/ && sudo chown club66: /var/lib/club66/media/*
sudo nano /etc/club66/engine.env
#   CLUB66_ENGINE_ARGS=--file set1=/var/lib/club66/media/set1.mp4 --station-loop /var/lib/club66/media/loop.mp4 --overlay /var/lib/club66/media/lower-third.png
sudo systemctl restart club66-engine
```

Overlay PNGs are rendered from the overlay pages with
`node platform/engine/tools/render_overlay.mjs <page.html> <out.png> --text "DJ Name=ILLE"`
on any machine that has Node and Playwright.

## Master Control console

From Cloud Shell (the setup script adds the shortcut):

```bash
source ~/.bashrc
c66-console        # opens an SSH tunnel and prints the Web Preview link
```

The console is served by the engine on 127.0.0.1 only and reached through the
tunnel, so only your signed-in Google account can open it. Graphics from the
command line: `c66 graphics`, `c66 gfx card:ille`, `c66 gfx bug`, `c66 gfx-off`.

## 12. Going public (not yet)

Only after the director signs off rights and safety (spec §14) and the Twitch
DJ Program position is confirmed:

```bash
sudo sed -i 's/^TWITCH_BANDWIDTH_TEST=1/TWITCH_BANDWIDTH_TEST=0/' /etc/club66/engine.env
sudo systemctl restart club66-engine     # log now says: Twitch output: LIVE (public)
```

The engine always restarts on the safe slate, so the channel goes live on the slate
until you `c66 take …`.

## 13. Keeping costs down

The server costs roughly **$3 a day while running**. The pilot only needs it on Fridays:

```bash
gcloud compute instances stop  club66-engine --zone=us-west1-b    # after the session
gcloud compute instances start club66-engine --zone=us-west1-b    # ~30 min before; engine starts by itself
```

While it's stopped you pay only for the disk and the reserved address (cents per day).
At 3–4 hours a week, the $300 trial lasts the full 90 days with most of it unused.

To delete everything:

```bash
gcloud compute instances delete club66-engine --zone=us-west1-b
gcloud compute addresses delete club66-engine-ip --region=us-west1
gcloud compute firewall-rules delete club66-srt-ingest
```

## Not yet covered (Gate II)

No safety delay; STOP leaves the Twitch connection open without data; no automatic
reconnect if Twitch drops; no private preview, so during a bandwidth test you can't
watch the output (use `c66 state` and Twitch Inspector). See `docs/gate-1.md`.
