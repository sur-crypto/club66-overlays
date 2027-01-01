"""Remote visual sources and automated acquisition (Remote Visual Sources addendum V1).

    python -m club66_engine.acquire run    --library assets/visuals/library.json [--source nebmotion] [--budget-gb 20]
    python -m club66_engine.acquire status --library assets/visuals/library.json
    python -m club66_engine.acquire upload --library assets/visuals/library.json --job visuals/intake/<id>.json

One worker, one registry (``sources.json`` beside the library), the existing library manifest. No new media
database and no new router: acquired clips become entries in ``library.json`` that the engine's existing
eligibility rules and selector already handle. Nothing acquired plays until a person approves it (or a
standing grant that staff approved for that exact source and item mapping), and the engine's eligibility
still demands a present file with a matching checksum, a photosensitivity pass and live rights for the
destination.

Pipeline per item: authorised delivery URL -> HTTPS fetch with every redirect checked (approved hosts or
approved delivery domains only; no private, loopback, link-local or metadata addresses) -> size and time
limits -> safe archive expansion (no absolute or parent paths, member and size caps, videos only) ->
probe -> normalise (H.264, max 1920x1080, 30 fps, source audio removed) -> checksum and frame fingerprint
(dedupe) -> photosensitivity analysis -> preview -> library entry with grant evidence, provenance and credit.

Cache: a byte budget over acquired clips; least recently used unpinned clips are evicted (file removed,
entry kept as not cached, so it can be fetched again). Pinned: anything in a collection, marked pinned, or
the engine's current and next clip. CLUB66's own clips are never touched.

Uploads (show-night record, action 3): a loop the Director sends from Master Control (his own, or bought footage
with its licence) goes through the same probe -> normalise -> dedupe -> photosensitivity -> library entry, with the
creator, licence code and expiry the operator gave; it waits for review like any acquired clip. Its still is never
sent to the portal (licensed footage stays on the server); the portal sees its facts only. Uploads have no source
to fetch from again, so the cache budget never evicts them (nor anything else without a delivery URL).

Adapters: direct_https (an authorised file or zip), dropbox_folder (creator-shared folder, ?dl=1),
vimeo_download (creator-enabled original download), youtube_discovery (official Data API, metadata only,
never media), mediafire (no supported automated path: queued for one-time creator-approved acquisition).
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
LIMITS = {"max_download_bytes": 3 * 1024 ** 3, "max_members": 400, "max_unpacked_bytes": 6 * 1024 ** 3,
          "max_clip_s": 600, "connect_timeout_s": 20, "stall_timeout_s": 60, "normalise_timeout_s": 900}
UA = "CLUB66-acquisition/1 (+https://club66.tv; visuals@club66.tv)"


class Refused(Exception):
    """A fetch or file the rules do not allow. Recorded, never retried blindly."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# ------------------------------------------------------------------ network rules
def _host_ok(host: str, allowed: list[str]) -> bool:
    host = (host or "").lower().rstrip(".")
    return any(host == a or (a.startswith("*.") and host.endswith(a[1:])) for a in (x.split("/", 1)[0] for x in allowed))


def _url_ok(u: urllib.parse.ParseResult, allowed: list[str]) -> bool:
    """An approved delivery address. An entry is a host ("wzmedia.dot.ca.gov", "*.example.org") or a host and a path
    ("s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/"): a shared host (one that serves many owners, such as a cloud
    storage endpoint) is pinned to the operator's own path, so the allowlist cannot reach anyone else's files there."""
    host = (u.hostname or "").lower().rstrip(".")
    path = urllib.parse.unquote(u.path or "/")
    # No dot segments, no backslash, no ';' (some servers read "/prefix/..;/x" as a parent path).
    if "/../" in path + "/" or "/./" in path + "/" or "\\" in path or ";" in path or u.params:
        return False
    for a in allowed:
        h, _, prefix = a.partition("/")
        if not (host == h or (h.startswith("*.") and host.endswith(h[1:]))):
            continue
        if not prefix or path.startswith("/" + prefix if prefix.endswith("/") else "/" + prefix + "/"):
            return True
    return False


def _bad_ip(ip) -> bool:
    # Only globally routable addresses (this also refuses carrier-grade NAT 100.64.0.0/10 and other special ranges).
    return (not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
            or ip.is_unspecified or str(ip) in ("169.254.169.254", "fd00:ec2::254"))


def _public_ip(host: str, allow_loopback: bool) -> None:
    """Refuse private, loopback, link-local, multicast and cloud metadata addresses (also after DNS).
    Behind an egress proxy the proxy resolves names (and enforces its own allowlist): IP literals are still
    checked here, and the approved-host list always applies."""
    try:
        lit = ipaddress.ip_address(host)
    except ValueError:
        lit = None
    if lit is not None:
        if _bad_ip(lit) and not (allow_loopback and lit.is_loopback):
            raise Refused(f"{host} is not a public address")
        return
    if (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")) and not allow_loopback:
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise Refused(f"cannot resolve {host}: {e}")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if allow_loopback and ip.is_loopback:
            continue
        if _bad_ip(ip):
            raise Refused(f"{host} resolves to a non-public address")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(url: str, dest: Path, allowed: list[str], max_bytes: int, test_loopback: bool = False, log=print,
          deadline_s: float | None = None, abort=None) -> dict:
    """Download one authorised URL to dest, checking every hop. Returns facts about the transfer. deadline_s: the
    whole transfer, redirects included, must finish within it (a slow drip cannot hold it open); abort: a callable
    asked between reads, true to stop (the camera switch)."""
    hops = []
    until = time.monotonic() + deadline_s if deadline_s else None
    opener = urllib.request.build_opener(_NoRedirect)
    for _ in range(8):
        u = urllib.parse.urlparse(url)
        scheme_ok = u.scheme == "https" or (test_loopback and u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"))
        if not scheme_ok:
            raise Refused(f"not https: {url[:80]}")
        if not _host_ok(u.hostname, allowed):
            raise Refused(f"host {u.hostname} is not an approved delivery host for this source")
        if not _url_ok(u, allowed):
            raise Refused(f"{u.hostname}{u.path[:60]} is outside the path approved for this source on a shared host")
        _public_ip(u.hostname, test_loopback)
        hops.append(u.hostname)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            resp = opener.open(req, timeout=LIMITS["connect_timeout_s"])
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urllib.parse.urljoin(url, e.headers["Location"])
                continue
            raise Refused(f"HTTP {e.code} from {u.hostname}")
        size = int(resp.headers.get("Content-Length") or 0)
        if size and size > max_bytes:
            raise Refused(f"{size} bytes is over the {max_bytes} byte limit")
        got, h, last = 0, hashlib.sha256(), time.time()
        read = getattr(resp, "read1", None) or resp.read          # read1: at most one receive, so limits are checked often
        with dest.open("wb") as f:
            while True:
                if until is not None and time.monotonic() > until:
                    raise Refused(f"download took longer than {deadline_s:.0f} s")
                if abort is not None and abort():
                    raise Refused("stopped: camera feeds switched off")
                chunk = read(1 << 16)
                if not chunk:
                    break
                got += len(chunk)
                if got > max_bytes:
                    raise Refused(f"download passed the {max_bytes} byte limit")
                if time.time() - last > LIMITS["stall_timeout_s"]:
                    raise Refused("download stalled")
                last = time.time()
                h.update(chunk)
                f.write(chunk)
        if size and got != size:
            raise Refused(f"incomplete download: {got} of {size} bytes")
        return {"bytes": got, "sha256": h.hexdigest(), "hops": hops, "content_type": resp.headers.get("Content-Type", ""),
                "final_url": url, "last_modified": resp.headers.get("Last-Modified") or "", "etag": resp.headers.get("ETag") or ""}
    raise Refused("too many redirects")


# ------------------------------------------------------------------ files
def safe_videos(archive: Path, out: Path) -> tuple[list[Path], list[str]]:
    """Expand only video members of a zip into out, refusing unsafe paths and oversized archives."""
    refused, got = [], []
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        if len(infos) > LIMITS["max_members"]:
            raise Refused(f"archive has {len(infos)} members (limit {LIMITS['max_members']})")
        total = sum(i.file_size for i in infos)
        if total > LIMITS["max_unpacked_bytes"]:
            raise Refused("archive expands beyond the size limit")
        for i in infos:
            name = i.filename
            if i.is_dir():
                continue
            p = Path(name)
            if name.startswith(("/", "\\")) or ".." in p.parts or re.match(r"^[A-Za-z]:", name):
                refused.append(f"unsafe path {name}")
                continue
            if p.suffix.lower() not in VIDEO_EXT or p.name.startswith(("._", ".")) or "__MACOSX" in p.parts:
                refused.append(f"not a video: {name}")
                continue
            if i.compress_size and i.file_size / max(1, i.compress_size) > 200:
                refused.append(f"suspicious compression ratio: {name}")
                continue
            target = out / re.sub(r"[^A-Za-z0-9._-]+", "_", "_".join(p.parts))[-120:]
            with z.open(i) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            got.append(target)
    return got, refused


# Every ffmpeg and ffprobe run reads a local file and nothing else: a downloaded "clip" that is really a playlist
# (or any container that names other addresses) cannot make them fetch from the network (cameras, 24 Dec).
LOCAL_ONLY = ["-protocol_whitelist", "file"]


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", *LOCAL_ONLY, "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise Refused(f"unreadable media: {r.stderr.strip()[:120]}")
    d = json.loads(r.stdout)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    if not v:
        raise Refused("no picture")
    dur = float(d.get("format", {}).get("duration") or v.get("duration") or 0)
    if not 1 <= dur <= LIMITS["max_clip_s"]:
        raise Refused(f"duration {dur:.1f}s outside 1-{LIMITS['max_clip_s']}s")
    return {"width": int(v.get("width", 0)), "height": int(v.get("height", 0)), "codec": v.get("codec_name"),
            "duration_s": round(dur, 2), "had_audio": any(s.get("codec_type") == "audio" for s in d.get("streams", []))}


def normalise(src: Path, dst: Path, preset: str = "veryfast", sheet: Path | None = None, sheet_frames: int = 6,
              duration_s: float | None = None) -> None:
    """Engine-ready: H.264, fits 1920x1080 (never upscaled, padded to 16:9), 30 fps, source audio removed. With sheet:
    a contact sheet of sheet_frames frames spread over the whole clip, from the same decode (camera captures)."""
    vf = ("scale='min(1920,iw)':'min(1080,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,"
          "pad='max(iw,ceil(ih*16/9/2)*2)':'max(ih,ceil(iw*9/16/2)*2)':(ow-iw)/2:(oh-ih)/2:black,fps=30,format=yuv420p")
    n_threads = os.environ.get("C66_FFMPEG_THREADS", "")
    # The thread limit before the input caps the decoder and the filters; repeated with each output it caps that
    # output's encoder too (independent review, 24 Dec: before, only the decoder was limited).
    out_threads = ["-threads", n_threads] if n_threads.isdigit() else []
    threads = [*out_threads, "-filter_threads", n_threads] if n_threads.isdigit() else []
    enc = ["-c:v", "libx264", "-preset", preset, "-crf", "20", "-movflags", "+faststart", "-map_metadata", "-1", *out_threads]
    if sheet is not None and not duration_s:
        raise ValueError("a contact sheet needs the clip's duration")
    if sheet is not None:
        tile = "3x2" if sheet_frames <= 6 else "4x3"
        rate = max(0.0005, sheet_frames / max(1.0, duration_s or 1.0))
        graph = f"[0:v:0]{vf},split=2[v][s];[s]fps={rate:.6f},scale=320:-2,tile={tile}:padding=4:color=black[sh]"
        cmd = ["ffmpeg", "-v", "error", "-y", *threads, *LOCAL_ONLY, "-i", str(src), "-filter_complex", graph,
               "-map", "[v]", "-an", "-sn", "-dn", *enc, str(dst), "-map", "[sh]", "-frames:v", "1", "-update", "1",
               *out_threads, str(sheet)]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", *threads, *LOCAL_ONLY, "-i", str(src), "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", vf,
               *enc, str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=LIMITS["normalise_timeout_s"])
    if r.returncode:
        raise Refused(f"could not normalise: {r.stderr.strip()[-160:]}")


def fingerprint(path: Path) -> list[int]:
    """32x18 grey frame from the middle: catches the same clip re-encoded under another name."""
    d = probe(path)["duration_s"]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(d / 2), *LOCAL_ONLY, "-i", str(path), "-frames:v", "1", "-vf",
                          "scale=32:18,format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
    return list(raw[:576])


def same_picture(a: list[int], b: list[int]) -> bool:
    return len(a) == len(b) == 576 and sum(abs(x - y) for x, y in zip(a, b)) / 576 < 6


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def derive_tags(m: dict, info: dict) -> list[str]:
    """Safe descriptive tags from the picture itself (staff can correct them); never a genre mapping."""
    t = []
    t.append("high motion" if m["motion"] > 0.6 else "low motion" if m["motion"] < 0.2 else "medium motion")
    t.append("dark" if m["brightness"] < 0.2 else "bright" if m["brightness"] > 0.55 else "mid tone")
    t.append("seamless loop" if m["loop_seam"] < 0.03 else "one-shot")
    if m["flashes_per_s"] >= 1.5:
        t.append("flashing")
    return t


# ------------------------------------------------------------------ manifest
class Manifest:
    """library.json, read and written atomically (the engine reloads it when it changes)."""

    def __init__(self, path: Path):
        self.path = path
        self.doc = json.loads(path.read_text()) if path.exists() else {"assets": {}, "collections": {}}
        self.doc.setdefault("assets", {})

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.doc, indent=2, ensure_ascii=False))
        os.replace(tmp, self.path)

    def acquired(self) -> dict:
        return {k: v for k, v in self.doc["assets"].items() if v.get("provenance")}

    @staticmethod
    def update(path: Path, fn) -> dict:
        """Read-modify-write under an exclusive lock, on the file as it is now: the engine's intake, the acquisition
        worker and review decisions can run at the same time without one silently undoing another's change."""
        import fcntl
        with open(path.with_name(path.name + ".lock"), "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            man = Manifest(path)
            result = fn(man.doc)
            man.save()
            return result


def recheck_due(grant: dict, days: int) -> str:
    from datetime import timedelta
    try:
        checked = datetime.fromisoformat(str(grant.get("checked"))).replace(tzinfo=timezone.utc)
    except ValueError:
        checked = datetime.now(timezone.utc)
    return (checked + timedelta(days=days)).isoformat().replace("+00:00", "Z")


def audit(base: Path, rec: dict):
    with (base / "acquisition.jsonl").open("a") as f:
        f.write(json.dumps({"at": now_iso(), **rec}, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ worker
class Worker:
    def __init__(self, library: Path, sources: Path | None = None, budget_bytes: int = 20 * 1024 ** 3,
                 engine_state_url: str | None = None, test_loopback: bool = False, log=print):
        self.lib_path = library
        self.base = library.parent
        self.clips = self.base / "clips"
        self.clips.mkdir(parents=True, exist_ok=True)
        self.previews = self.base / "previews"
        self.previews.mkdir(exist_ok=True)
        self.sources_path = sources or self.base / "sources.json"
        self.registry = json.loads(self.sources_path.read_text())
        self.budget = budget_bytes
        self.engine_state_url = engine_state_url
        self.test_loopback = test_loopback
        self.log = log

    def save_registry(self):
        tmp = self.sources_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.registry, indent=2, ensure_ascii=False))
        os.replace(tmp, self.sources_path)

    # -- run
    def run(self, only: str | None = None) -> dict:
        report = {"acquired": 0, "duplicates": 0, "refused": [], "queued": [], "discovered": 0, "evicted": 0}
        for src in self.registry["sources"]:
            if only and src["id"] != only:
                continue
            if src["status"] not in ("approved_source", "discovery_only"):
                continue
            adapter = src.get("adapter")
            for item in src.get("items", []):
                if item.get("state") in ("done", "queued_manual", "pending") and not item.get("refresh"):
                    continue
                if item.get("near_live") or adapter == "still_sequence":
                    continue                      # the near-live worker's (cameras.py live), not a one-off run's
                try:
                    if adapter in ("hls_clip", "camera_still", "camera_file"):
                        from .cameras import cameras_switched_on, capture
                        if not cameras_switched_on(self.base):
                            report["refused"].append(f"{src['id']}:{item['id']}: camera feeds are switched off (not fetched)")
                            continue
                        n, d, _ = capture(self, src, item, abort=lambda: not cameras_switched_on(self.base))
                        report["acquired"] += n
                        report["duplicates"] += d
                        item["state"], item["last_ok"] = "done", now_iso()
                    elif adapter == "youtube_discovery":
                        report["discovered"] += self.youtube(src, item)
                    elif adapter == "mediafire":
                        item["state"] = "queued_manual"
                        item["note"] = ("MediaFire has no supported automated download path; queued for one-time "
                                        "creator-approved pack acquisition (put the pack in the intake folder)")
                        report["queued"].append(f"{src['id']}:{item['id']}")
                    elif adapter not in ("direct_https", "dropbox_folder", "vimeo_download"):
                        raise Refused(f"unknown adapter {adapter!r}")
                    else:
                        n, d = self.acquire_item(src, item)
                        report["acquired"] += n
                        report["duplicates"] += d
                        item["state"], item["last_ok"] = "done", now_iso()
                except Refused as e:
                    item["state"], item["error"] = "failed", str(e)
                    report["refused"].append(f"{src['id']}:{item['id']}: {e}")
                    audit(self.base, {"source": src["id"], "item": item["id"], "result": "refused", "why": str(e)})
                except (OSError, urllib.error.URLError, zipfile.BadZipFile, subprocess.TimeoutExpired) as e:
                    item["state"], item["error"] = "retry", f"{type(e).__name__}: {str(e)[:160]}"
                    item["retries"] = item.get("retries", 0) + 1
                    report["refused"].append(f"{src['id']}:{item['id']}: {item['error']}")
                    audit(self.base, {"source": src["id"], "item": item["id"], "result": "error", "why": item["error"]})
                self.save_registry()
        report["evicted"] = self.enforce_budget()
        return report

    def intake(self, source_id: str, item_id: str, path: Path) -> tuple[int, int]:
        """A creator-approved pack obtained once by staff (e.g. a MediaFire pack): the same checks and pipeline,
        no per-clip handling. The source and item must be in the registry."""
        src = next(s for s in self.registry["sources"] if s["id"] == source_id)
        item = next(i for i in src["items"] if i["id"] == item_id)
        if src["status"] != "approved_source":
            raise Refused(f"{source_id} is not an approved source")
        if src.get("adapter") in ("hls_clip", "camera_still", "camera_file", "still_sequence"):
            raise Refused("camera sources are captured by the camera adapters, never taken in by hand")
        facts = {"sha256": sha256(path), "bytes": path.stat().st_size, "hops": ["intake"]}
        with tempfile.TemporaryDirectory(prefix="c66acq") as td:
            files = safe_videos(path, Path(td))[0] if zipfile.is_zipfile(path) else [path]
            files = sorted(files)
            if item.get("sample") and len(files) > item["sample"]:
                step = len(files) / item["sample"]
                files = [files[int(i * step)] for i in range(item["sample"])]
            res = [self.add_clip(src, item, f, facts) for f in files]
        item["state"], item["last_ok"] = "done", now_iso()
        self.save_registry()
        return res.count("added"), res.count("duplicate")

    def delivery_url(self, src: dict, item: dict) -> str:
        url = item["url"]
        if src["adapter"] == "dropbox_folder":
            url = re.sub(r"([?&])dl=0", r"\1dl=1", url)
            if "dl=1" not in url:
                url += ("&" if "?" in url else "?") + "dl=1"
        return url

    def acquire_item(self, src: dict, item: dict) -> tuple[int, int]:
        allowed = src["delivery_hosts"]
        with tempfile.TemporaryDirectory(prefix="c66acq") as td:
            td = Path(td)
            dl = td / "download"
            facts = fetch(self.delivery_url(src, item), dl, allowed, item.get("max_bytes", LIMITS["max_download_bytes"]),
                          self.test_loopback, self.log)
            audit(self.base, {"source": src["id"], "item": item["id"], "result": "fetched", **facts})
            if zipfile.is_zipfile(dl):
                (td / "x").mkdir()
                files, refused = safe_videos(dl, td / "x")
                for r in refused:
                    audit(self.base, {"source": src["id"], "item": item["id"], "result": "skipped", "why": r})
            else:
                name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(urllib.parse.urlparse(item["url"]).path).name or item["id"])[-80:]
                files = [dl.rename(td / (name if Path(name).suffix else name + ".mp4"))]
            files = sorted(files)
            if item.get("include"):
                files = [f for f in files if any(fnmatch.fnmatch(f.name.lower(), p.lower()) for p in item["include"])]
            sample = item.get("sample")
            if sample and len(files) > sample:                    # a small, spread-out sample, not everything
                step = len(files) / sample
                files = [files[int(i * step)] for i in range(sample)]
            added = dups = 0
            for f in files:
                try:
                    r = self.add_clip(src, item, f, facts)
                except Refused as e:
                    audit(self.base, {"source": src["id"], "item": item["id"], "member": f.name, "result": "refused", "why": str(e)})
                    continue
                added += r == "added"
                dups += r == "duplicate"
        return added, dups

    def add_clip(self, src: dict, item: dict, f: Path, facts: dict, camera: dict | None = None) -> str:
        """One clip into the library. camera: a capture from a camera feed (cameras.py): its capture facts are
        recorded, the operator's credit is the credit, it never takes a standing approval (no approval of pictures
        nobody has seen), and the review gets a contact sheet of the whole capture, not one frame."""
        info = probe(f)
        man = Manifest(self.lib_path)
        raw_sha = sha256(f)
        for aid, a in man.acquired().items():
            if a["provenance"].get("source_sha256") == raw_sha:
                return "duplicate"
        slug = re.sub(r"[^a-z0-9]+", "-", (camera or {}).get("slug") or f.stem.lower()).strip("-")[:48] or "clip"
        # Work under temporary names; the id is chosen, and the files renamed to it, under the library lock (below), so
        # two workers adding at the same time can never pick the same id or overwrite each other's file.
        aid = f".tmp-{os.getpid()}-{time.monotonic_ns()}"
        out = self.clips / f"{aid}.mp4"
        sheet_tmp = self.previews / f"{aid}-sheet.jpg"
        try:
            return self._add_normalised(src, item, f, facts, camera, info, raw_sha, man, slug, aid, out, sheet_tmp)
        finally:
            for p_ in (out, sheet_tmp, self.previews / f"{aid}.jpg"):     # temporary names only; renamed ones are gone
                p_.unlink(missing_ok=True)

    def _add_normalised(self, src, item, f, facts, camera, info, raw_sha, man, slug, aid, out, sheet_tmp) -> str:
        if camera:
            # Camera captures: the faster x264 preset (deblocking kept; measured 4.4 s against 6.4 s of CPU for a 6 s
            # 720p clip) and the contact sheet from the same decode, so the refresh worker stays small beside the show.
            n_sheet = 6 if info["duration_s"] <= 60 else 12
            normalise(f, out, preset="superfast", sheet=sheet_tmp, sheet_frames=n_sheet, duration_s=info["duration_s"])
            made = probe(out)["duration_s"]
            if abs(made - info["duration_s"]) > 0.5:
                # The source's stated length was not the clip's: the sheet would miss part of it. Made again from the
                # clip itself, so the review always covers the whole capture.
                n_sheet = 6 if made <= 60 else 12
                r = subprocess.run(["ffmpeg", "-v", "error", "-y", *LOCAL_ONLY, "-i", str(out), "-vf",
                                    f"fps={max(0.0005, n_sheet / max(1.0, made)):.6f},scale=320:-2,tile={'3x2' if n_sheet == 6 else '4x3'}"
                                    ":padding=4:color=black", "-frames:v", "1", "-update", "1", str(sheet_tmp)],
                                   capture_output=True, timeout=180)
                if r.returncode:
                    raise Refused("could not make the contact sheet for review")
        else:
            normalise(f, out)
        fp = fingerprint(out)
        from .visuals import blacklisted_reason, load_blacklist
        why = blacklisted_reason(load_blacklist(self.lib_path.parent), sha=raw_sha, fp=fp)
        if why:                               # a blacklisted clip, re-rendered or re-sent, does not come back in
            out.unlink()
            audit(self.base, {"source": src["id"], "member": f.name, "result": "blacklisted", "why": why})
            return "blacklisted"
        for other, a in man.acquired().items():
            if camera and (a.get("camera") or {}).get("camera_id") != camera.get("camera_id"):
                continue                      # a camera's view is meant to look alike capture after capture
            if same_picture(fp, a.get("fingerprint") or []) and not (camera and camera.get("freshness") == "near-live"):
                out.unlink()
                audit(self.base, {"source": src["id"], "member": f.name, "result": "duplicate", "of": other})
                return "duplicate"
        from .photosafe import analyse, summary
        m = analyse(out)
        thumb = self.previews / f"{aid}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(info["duration_s"] / 2), *LOCAL_ONLY, "-i", str(out), "-frames:v", "1",
                        "-vf", "scale=320:-2", str(thumb)], capture_output=True, timeout=60)
        grant = src["grant"]
        standing = {} if camera else (src.get("standing_approval") or {})
        auto = bool(standing.get("approved_by") and item["id"] in standing.get("items", []))
        man.doc["assets"][aid] = {
            "file": f"clips/{aid}.mp4", "sha256": sha256(out),
            "title": ((camera or {}).get("title") or f.stem.replace("_", " "))[:80],
            "creator": src["creator"],
            "credit": (camera or {}).get("credit") or src.get("credit") or f"Visuals: {src['creator']}",
            "duration_s": round(probe(out)["duration_s"], 2),
            "descriptors": sorted(set(item.get("tags", []) + derive_tags(m, info))), "genres": [],
            "energy": round(min(1.0, 0.3 + m["motion"] * 0.7), 2), "motion": m["motion"],
            # Under 3 flashes per second in every area (WCAG 2.3.1 general flash); brightness recorded, not capped.
            "photosensitive_safe": m["flashes_per_s"] < 3.0, "photosensitive_check": summary(m),
            "flashes_per_s": m["flashes_per_s"],
            # A standing grant approves ordinary clips; a flashing one always waits for a person (D-016).
            "approved": auto and m["flashes_per_s"] < 3.0, "artists": [], "pinned": False, "cached": True,
            # The engine needs an expiry (fail closed). Open-ended creator grants are trusted until the source's next
            # rights recheck; if nobody re-verifies the grant by then, the clip stops being eligible.
            "rights": {"uses": grant["uses"], "destinations": grant["destinations"],
                       "expires": grant.get("expires") or recheck_due(grant, src.get("recheck_days", 180)),
                       "evidence": f"{grant['statement']} ({grant['url']}, checked {grant['checked']})",
                       "audio": "source audio removed; audio rights retained by their owners",
                       "credit_required": grant.get("credit_required", False)},
            "provenance": {"source": src["id"], "item": item["id"], "delivery": item["url"], "member": f.name,
                           "source_sha256": raw_sha, "download_sha256": facts["sha256"], "fetched_at": now_iso(),
                           "original": info, "approval": f"standing grant approved by {standing['approved_by']}"
                           if auto and m["flashes_per_s"] < 3.0 else "awaiting review"},
            "fingerprint": fp, "last_used": time.time()}
        entry = man.doc["assets"].pop(aid)
        if camera:
            entry["camera"] = {k: v for k, v in camera.items() if k != "slug"}
            entry["rights"]["credit_required"] = bool(grant.get("credit_required", True))
            entry["rights"]["process"] = "process" in (grant.get("transform") or [])
            entry["rights"]["commercial"] = grant.get("commercial") is True
            entry["provenance"]["capture"] = camera.get("capture_facts", {})
            entry["camera"].pop("capture_facts", None)
        def insert(doc):
            new, n = f"{src['id']}-{slug}", 2
            while new in doc["assets"] or (self.clips / f"{new}.mp4").exists():
                new, n = f"{src['id']}-{slug}-{n}", n + 1
            os.replace(out, self.clips / f"{new}.mp4")
            if thumb.exists():
                os.replace(thumb, self.previews / f"{new}.jpg")
            if sheet_tmp.exists():
                os.replace(sheet_tmp, self.previews / f"{new}-sheet.jpg")
            doc["assets"][new] = {**entry, "file": f"clips/{new}.mp4"}
            return new
        try:
            aid = Manifest.update(self.lib_path, insert)
        finally:
            for p_ in (out, thumb, sheet_tmp):
                if p_.name.startswith(".tmp-"):
                    p_.unlink(missing_ok=True)
        audit(self.base, {"source": src["id"], "item": item["id"], "member": f.name, "result": "added", "asset": aid,
                          "sha256": entry["sha256"], "photosensitive_safe": m["flashes_per_s"] < 3.0})
        self.last_added = aid
        return "added"

    # -- YouTube: discovery only, official API, metadata and preview links; never media
    def youtube(self, src: dict, item: dict) -> int:
        key = os.environ.get("YOUTUBE_API_KEY")
        if not key:
            raise Refused("YOUTUBE_API_KEY not configured (Secret Manager): discovery waits")
        api = item.get("api", "https://www.googleapis.com/youtube/v3")
        allowed = src["delivery_hosts"]
        def call(path, **q):
            q["key"] = key
            url = f"{api}/{path}?{urllib.parse.urlencode(q)}"
            u = urllib.parse.urlparse(url)
            if not _host_ok(u.hostname, allowed) or not _url_ok(u, allowed):
                raise Refused(f"{u.hostname} not approved")
            _public_ip(u.hostname, self.test_loopback)
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20) as r:
                return json.loads(r.read())
        ch = call("channels", part="contentDetails", id=item["channel_id"])
        uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        pl = call("playlistItems", part="snippet", playlistId=uploads, maxResults=min(50, item.get("max", 25)))
        disc_path = self.base / "discovery.json"
        disc = json.loads(disc_path.read_text()) if disc_path.exists() else {"candidates": {}}
        n = 0
        for it in pl.get("items", []):
            sn = it["snippet"]
            vid = sn.get("resourceId", {}).get("videoId")
            if not vid:
                continue
            key_ = f"youtube:{vid}"
            if key_ not in disc["candidates"]:
                n += 1
            disc["candidates"][key_] = {"source": src["id"], "title": sn.get("title", "")[:200], "published": sn.get("publishedAt"),
                                        "preview": f"https://www.youtube.com/watch?v={vid}", "playable": False,
                                        "note": "discovery only: no YouTube media is downloaded, cached or played",
                                        "refreshed_at": now_iso()}
        disc_path.write_text(json.dumps(disc, indent=2, ensure_ascii=False))
        audit(self.base, {"source": src["id"], "item": item["id"], "result": "discovered", "new": n})
        item["state"], item["last_ok"] = "done", now_iso()
        return n

    # -- cache
    def pinned(self) -> set[str]:
        man = Manifest(self.lib_path)
        pins = {i for c in man.doc.get("collections", {}).values() for i in c.get("items", [])}
        pins |= {aid for aid, a in man.doc["assets"].items() if a.get("pinned")}
        if self.engine_state_url:
            try:
                with urllib.request.urlopen(self.engine_state_url, timeout=3) as r:
                    v = json.loads(r.read()).get("visuals") or {}
                pins |= {(x.get("id") if isinstance(x, dict) else x) for x in (v.get("current"), v.get("next")) if x}
            except (OSError, ValueError):
                pins |= {aid for aid, a in man.acquired().items() if a.get("cached")}     # engine unknown: evict nothing
        return pins

    def enforce_budget(self) -> int:
        man = Manifest(self.lib_path)
        # Only clips that can be fetched again from their source: never uploads or loops loaded by hand.
        acq = {aid: a for aid, a in man.acquired().items() if a.get("cached") and (a.get("provenance") or {}).get("delivery")
               and (self.base / a["file"]).exists()}
        used = sum((self.base / a["file"]).stat().st_size for a in acq.values())
        if used <= self.budget:
            return 0
        pins, evicted = self.pinned(), 0
        for aid, a in sorted(acq.items(), key=lambda kv: kv[1].get("last_used", 0)):
            if used <= self.budget:
                break
            if aid in pins:
                continue
            p = self.base / a["file"]
            used -= p.stat().st_size
            p.unlink()
            Manifest.update(self.lib_path, lambda doc, aid=aid: doc["assets"].get(aid, {}).__setitem__("cached", False))
            evicted += 1
            audit(self.base, {"asset": aid, "result": "evicted", "why": "cache budget"})
        return evicted


def status(library: Path) -> dict:
    man = Manifest(library)
    acq = man.acquired()
    base = library.parent
    reg = json.loads((base / "sources.json").read_text())
    return {"sources": [{"id": s["id"], "creator": s["creator"], "status": s["status"], "adapter": s.get("adapter"),
                         "items": {i["id"]: i.get("state", "new") for i in s.get("items", [])}, "blocker": s.get("blocker")}
                        for s in reg["sources"]],
            "acquired": len(acq), "approved": sum(1 for a in acq.values() if a.get("approved")),
            "awaiting_review": sum(1 for a in acq.values() if not a.get("approved") and not a.get("rejected")),
            "cached_bytes": sum((base / a["file"]).stat().st_size for a in acq.values() if (base / a["file"]).exists())}


def _when(v) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def review(library: Path, aid: str, decision: str, actor: str, seen_sha256: str | None = None, via: str = "console") -> bool:
    """Approve or reject an acquired clip (operator review). Approval never bypasses eligibility rules. A camera
    capture is approved only from Master Control, by someone who played the whole capture there: the approval carries
    the checksum of what was played (seen_sha256), and must match the capture (no approval of pictures nobody has
    seen; a capture changed since cannot ride on an earlier look). Checked here, under the library lock."""
    if decision not in ("approve", "reject"):
        return False

    def apply(doc):
        a = doc["assets"].get(aid)
        if not a or not a.get("provenance"):
            return False
        if a.get("camera") and decision == "approve" and (via != "console" or not seen_sha256 or seen_sha256 != a.get("sha256")):
            return False
        a["approved"] = decision == "approve"
        a["rejected"] = decision == "reject"
        a["provenance"]["approval"] = f"{decision}d by {actor} at {now_iso()}"
        cam = a.get("camera") or {}
        if decision == "approve" and cam.get("freshness") == "near-live":
            # One near-live picture per camera: approving a capture retires the older ones of that camera in the
            # same write, so the pool changes from one to the other at once (atomic replacement).
            for oid, o in doc["assets"].items():
                oc = o.get("camera") or {}
                if oid == aid or oc.get("freshness") != "near-live" or oc.get("source") != cam.get("source") \
                        or oc.get("camera_id") != cam.get("camera_id"):
                    continue
                mine, theirs = _when(cam.get("captured_to")), _when(oc.get("captured_to"))
                if mine is None or theirs is None:
                    continue
                if theirs < mine:
                    o["superseded"] = True
                elif o.get("approved") and not o.get("superseded"):
                    a["superseded"] = True        # a newer capture of this camera is already the one on air
        return True
    if not Manifest.update(library, apply):
        return False
    audit(library.parent, {"asset": aid, "result": decision, "by": actor})
    return True


# ------------------------------------------------------------------ uploads from Master Control
UPLOAD_SOURCES = {"director": "Director's own", "envato": "Envato", "pexels": "Pexels", "other": "Other"}
UPLOAD_USES = ("live", "recording", "archive")
UPLOAD_MAX_BYTES = 2 * 1024 ** 3


def check_upload_meta(meta: dict, today: datetime | None = None) -> dict:
    """What the operator says about an uploaded loop, checked before a byte is stored. The rights facts are recorded
    as given (Envato: the true author and the item licence code, E15); a person still reviews the clip."""
    from datetime import timedelta
    if not isinstance(meta, dict):
        raise Refused("missing details")
    today = today or datetime.now(timezone.utc)
    src = str(meta.get("source", ""))
    if src not in UPLOAD_SOURCES:
        raise Refused("choose where the loop comes from")
    clean = lambda v, n: " ".join(str(v or "").split())[:n]
    creator, licence, url = clean(meta.get("creator"), 80), clean(meta.get("licence"), 80), clean(meta.get("source_url"), 300)
    if src == "director":
        creator = creator or "CLUB66"
    elif not creator:
        raise Refused("the creator (the footage's real author) is required")
    if src == "envato" and not licence:
        raise Refused("the Envato licence code is required")
    if url and not re.fullmatch(r"https://[^\s<>\"']+", url):
        raise Refused("the source page must be an https:// address")
    if src == "other" and not (licence or url):
        raise Refused("for other footage, give the licence or the page that grants it")
    try:
        expires = datetime.fromisoformat(str(meta.get("expires", ""))[:10]).replace(tzinfo=timezone.utc)
    except ValueError:
        raise Refused("give the date the rights end") from None
    if not today < expires <= today + timedelta(days=3660):
        raise Refused("the rights end date must be in the future (at most 10 years)")
    uses = [u for u in UPLOAD_USES if u in (meta.get("uses") or UPLOAD_USES)]
    if "live" not in uses:
        raise Refused("a loop for the programme needs live use")
    tags = sorted({t for t in (" ".join(str(x).lower().split())[:30] for x in (meta.get("tags") or [])[:8])
                   if re.fullmatch(r"[a-z0-9][a-z0-9 -]*", t)})
    title = clean(meta.get("title"), 80)
    evidence = {"director": f"Director's original loop for CLUB66 ({creator})",
                "envato": f"Envato licence {licence}: {creator}",
                "pexels": f"Pexels licence (pexels.com/license): {creator}",
                "other": f"{licence or 'licence at the source page'}: {creator}"}[src] + (f" · {url}" if url else "")
    return {"source": src, "creator": creator, "licence": licence, "source_url": url, "title": title, "tags": tags,
            "uses": uses, "expires": expires.strftime("%Y-%m-%dT00:00:00Z"), "evidence": evidence}


def admit_upload(library: Path, file: Path, meta: dict, actor: str, destinations: list[str], name: str = "",
                 progress=lambda state: None, flash_policy: str | None = None) -> dict:
    """An uploaded loop through the same admission as an acquired clip: probe, normalise, duplicate checks,
    photosensitivity, a library entry that waits for review. Returns what happened; raises Refused."""
    meta = check_upload_meta(meta)
    if flash_policy is None:
        from .visuals import flash_policy as engine_policy
        flash_policy = engine_policy()
    base = library.parent
    clips = base / "clips"
    clips.mkdir(exist_ok=True)
    progress("checking the file")
    info = probe(file)
    raw_sha = sha256(file)
    doc = Manifest(library).doc
    for aid, a in doc["assets"].items():
        if (a.get("provenance") or {}).get("source_sha256") == raw_sha:
            return {"result": "duplicate", "of": aid}
    stem = Path(name or file.name).stem
    slug = re.sub(r"[^a-z0-9]+", "-", (meta["title"] or stem).lower()).strip("-")[:40] or "loop"
    progress("converting to the engine's format")
    tmp = clips / f".upload-{os.getpid()}-{slug}.mp4"
    try:
        normalise(file, tmp)
        fp = fingerprint(tmp)
        from .visuals import blacklisted_reason, load_blacklist
        why = blacklisted_reason(load_blacklist(library.parent), sha=raw_sha, fp=fp)
        if why:                               # Director, 1 Jan 2027: a blacklisted loop cannot come back by upload
            return {"result": "blacklisted", "why": why}
        for aid, a in doc["assets"].items():
            if same_picture(fp, a.get("fingerprint") or []):
                return {"result": "duplicate", "of": aid}
        progress("measuring flashes")
        from .photosafe import analyse, summary
        m = analyse(tmp)
        safe = m["flashes_per_s"] < 3.0
        out_sha, dur = sha256(tmp), round(probe(tmp)["duration_s"], 2)
        entry = {
            "file": None, "sha256": out_sha, "title": meta["title"] or stem.replace("_", " ")[:80],
            "creator": meta["creator"], "credit": f"Visuals: {meta['creator']}" if meta["source"] == "director" else f"Footage: {meta['creator']}",
            "duration_s": dur, "descriptors": sorted(set(meta["tags"] + derive_tags(m, info))), "genres": [],
            "energy": round(min(1.0, 0.3 + m["motion"] * 0.7), 2), "motion": m["motion"],
            "photosensitive_safe": safe, "photosensitive_check": summary(m), "flashes_per_s": m["flashes_per_s"],
            "approved": False, "artists": [], "pinned": False, "cached": True,
            "rights": {"uses": meta["uses"], "destinations": destinations, "expires": meta["expires"],
                       "evidence": meta["evidence"]},
            "provenance": {"source": meta["source"], "kind": "upload", "item": Path(name or file.name).name[:120],
                           **({"licence": meta["licence"]} if meta["licence"] else {}),
                           **({"source_url": meta["source_url"]} if meta["source_url"] else {}),
                           "source_sha256": raw_sha, "uploaded_at": now_iso(), "uploaded_by": actor[:60], "original": info,
                           "approval": "awaiting review" if safe or flash_policy == "warn" else "not approvable: photosensitivity limit"},
            "fingerprint": fp, "last_used": time.time()}

        def insert(doc):
            aid, n = f"loop-{slug}", 2
            while aid in doc["assets"]:
                aid, n = f"loop-{slug}-{n}", n + 1
            os.replace(tmp, clips / f"{aid}.mp4")          # under the lock: the id and the file arrive together
            doc["assets"][aid] = {**entry, "file": f"clips/{aid}.mp4"}
            return aid
        aid = Manifest.update(library, insert)
    finally:
        tmp.unlink(missing_ok=True)
    audit(base, {"source": meta["source"], "member": entry["provenance"]["item"], "result": "uploaded", "asset": aid,
                 "by": actor[:60], "sha256": out_sha, "photosensitive_safe": safe})
    return {"result": "review" if safe or flash_policy == "warn" else "unsafe", "asset": aid, "flash": summary(m),
            "flashing": not safe, "flashes_per_s": m["flashes_per_s"], "seamless": m["loop_seam"] < 0.03, "duration_s": dur}


def run_upload_job(library: Path, job: Path) -> dict:
    """One job file written by the engine (quarantined upload + details): admit it, record the outcome in the job
    file, and always remove the quarantined upload."""
    j = json.loads(job.read_text())
    upload = job.with_suffix(".upload")

    def save(**kw):
        j.update(kw, updated=now_iso())
        t = job.with_suffix(".tmp")
        t.write_text(json.dumps(j))
        os.replace(t, job)
    try:
        r = admit_upload(library, upload, j["meta"], j.get("actor", "operator"), j["destinations"], j.get("name", ""),
                         progress=lambda st: save(state="running", step=st), flash_policy=j.get("flash_policy"))
        msg = {"review": "ready for review" + (f" · flashing {r['flashes_per_s']:.1f}/s: warning applies" if r.get("flashing") else ""),
               "unsafe": "recorded but can never play: " + r.get("flash", ""),
               "duplicate": "already in the library as " + str(r.get("of")),
               "blacklisted": "blacklisted: " + str(r.get("why"))}[r["result"]]
        save(state="refused" if r["result"] == "blacklisted" else r["result"], step=msg, asset=r.get("asset") or r.get("of"),
             seamless=r.get("seamless"), flashing=r.get("flashing"))
    except Refused as e:
        save(state="refused", step=str(e))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        save(state="failed", step=f"{type(e).__name__}: {str(e)[:160]}")
    finally:
        upload.unlink(missing_ok=True)
    return j


def remeasure(library: Path, apply: bool = False, log=print) -> list[dict]:
    """Measure every clip in the library again with the current analysis (worst one-second window over the whole
    clip, saturated red included; peer review, 20 Dec) and record the result: photosensitive_check, flashes_per_s
    and photosensitive_safe (under 3 flashes/s; CLUB66's own generated clips, which have no provenance, also keep
    their brightness cap). Approval, rights and files are untouched. Dry run unless apply; library.json is backed up
    first. Run between shows: it reads every clip in full."""
    from .photosafe import analyse, summary
    doc = Manifest(library).doc
    results, changes = {}, []
    for aid, a in sorted(doc["assets"].items()):
        f = library.parent / str(a.get("file", ""))
        if not a.get("file") or not f.exists():
            continue
        try:
            m = analyse(f)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            log(f"  {aid}: not measured ({e})")
            continue
        safe = m["flashes_per_s"] < 3.0 and (bool(a.get("provenance")) or m["peak"] <= 0.62)
        results[aid] = {"photosensitive_check": summary(m) + f" (re-measured {now_iso()[:10]})",
                        "flashes_per_s": m["flashes_per_s"], "photosensitive_safe": safe}
        was = a.get("photosensitive_safe") is True
        line = {"asset": aid, "before": a.get("photosensitive_check"), "flashes_per_s": m["flashes_per_s"],
                "mean_flashes_per_s": m["mean_flashes_per_s"], "safe_before": was, "safe_now": safe}
        changes.append(line)
        flag = "" if was == safe else ("  NOW OVER THE LIMIT" if was else "  now under the limit")
        log(f"  {aid}: {m['flashes_per_s']:.2f}/s worst second (whole-clip average {m['mean_flashes_per_s']:.2f}){flag}")
    if apply and results:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        shutil.copy2(library, library.with_name(f"{library.name}.bak-remeasure-{stamp}"))

        def put(d):
            for aid, r in results.items():
                if aid in d["assets"]:
                    d["assets"][aid].update(r)
        Manifest.update(library, put)
        audit(library.parent, {"result": "remeasured", "assets": len(results),
                               "now_over_limit": [c["asset"] for c in changes if c["safe_before"] and not c["safe_now"]]})
    return changes


def main(argv=None):
    p = argparse.ArgumentParser(description="CLUB66 remote visual acquisition")
    p.add_argument("command", choices=["run", "status", "intake", "upload", "remeasure"])
    p.add_argument("--apply", action="store_true", help="remeasure: write the new measurements (default: show them only)")
    p.add_argument("--job", help="upload: the job file the engine wrote beside the quarantined upload")
    p.add_argument("--item")
    p.add_argument("--file", help="intake: the creator-approved pack or clip")
    p.add_argument("--library", required=True)
    p.add_argument("--source")
    p.add_argument("--budget-gb", type=float, default=20)
    p.add_argument("--engine", default="http://127.0.0.1:8700/state", help="engine state URL (pins current and next)")
    p.add_argument("--test-loopback", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    lib = Path(a.library).resolve()
    if a.command == "status":
        print(json.dumps(status(lib), indent=2))
        return
    if a.command == "remeasure":
        ch = remeasure(lib, a.apply)
        print(f"{len(ch)} clips measured; {sum(1 for c in ch if c['safe_before'] and not c['safe_now'])} now over the limit; "
              + ("written" if a.apply else "dry run: add --apply"))
        return
    if a.command == "upload":
        print(json.dumps(run_upload_job(lib, Path(a.job))))
        return
    w = Worker(lib, budget_bytes=int(a.budget_gb * 1024 ** 3), engine_state_url=a.engine, test_loopback=a.test_loopback)
    if a.command == "intake":
        print(json.dumps(dict(zip(("added", "duplicates"), w.intake(a.source, a.item, Path(a.file))))))
        return
    print(json.dumps(w.run(a.source), indent=2))


if __name__ == "__main__":
    main()
