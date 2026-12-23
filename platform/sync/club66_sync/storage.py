"""Private storage for artist submissions (brief 05): resumable, direct from the artist's browser.

The portal never carries the file. It opens a resumable upload session for one named object
and hands the session URL to the artist's browser, which sends the file in chunks straight
to storage and can resume after a dropped connection. The portal then checks what arrived.

GCSStorage   Google Cloud Storage, authenticated as the server's own service account
             (metadata server token: no keys on disk). Bucket is private, uniform access.
LocalStorage Same protocol on the portal itself, for development and tests.

Protocol (Google's resumable upload, which LocalStorage mirrors):
  PUT <session> Content-Range: bytes <first>-<last>/<total>   -> 308 + Range: bytes=0-<n>, or 200 when complete
  PUT <session> Content-Range: bytes */<total> (empty)        -> status query, same answers
"""

from __future__ import annotations

import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CHUNK = 8 * 1024 * 1024        # multiple of 256 KiB, as Google requires for all but the last chunk


class StorageError(Exception):
    pass


class GCSStorage:
    kind = "gcs"
    METADATA = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
    API = "https://storage.googleapis.com"

    def __init__(self, bucket: str, origin: str):
        self.bucket, self.origin = bucket, origin.rstrip("/")
        self._token, self._expires = "", 0.0
        self.upload_hosts = ["https://storage.googleapis.com"]

    def _auth(self) -> str:
        if time.time() > self._expires - 60:
            req = urllib.request.Request(self.METADATA, headers={"Metadata-Flavor": "Google"})
            with urllib.request.urlopen(req, timeout=5) as r:
                d = json.loads(r.read())
            self._token, self._expires = d["access_token"], time.time() + int(d.get("expires_in", 300))
        return self._token

    def start_upload(self, name: str, content_type: str, size: int, metadata: dict[str, str]) -> str:
        q = urllib.parse.urlencode({"uploadType": "resumable", "name": name})
        body = json.dumps({"name": name, "contentType": content_type, "metadata": metadata}).encode()
        req = urllib.request.Request(
            f"{self.API}/upload/storage/v1/b/{self.bucket}/o?{q}", data=body, method="POST",
            headers={"Authorization": "Bearer " + self._auth(), "Content-Type": "application/json; charset=UTF-8",
                     "X-Upload-Content-Type": content_type, "X-Upload-Content-Length": str(size),
                     # The browser that uploads is on this origin; Google applies CORS to the session for it.
                     "Origin": self.origin})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                url = r.headers.get("Location")
        except urllib.error.HTTPError as e:
            raise StorageError(f"could not start upload: HTTP {e.code} {e.read()[:200]!r}") from None
        if not url:
            raise StorageError("storage did not return an upload session")
        return url

    def stat(self, name: str) -> dict | None:
        req = urllib.request.Request(
            f"{self.API}/storage/v1/b/{self.bucket}/o/{urllib.parse.quote(name, safe='')}",
            headers={"Authorization": "Bearer " + self._auth()})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise StorageError(f"could not check upload: HTTP {e.code}") from None
        return {"size": int(d["size"]), "md5": d.get("md5Hash"), "crc32c": d.get("crc32c"),
                "content_type": d.get("contentType")}

    def delete(self, name: str) -> bool:
        """Remove an object (deletion on request). True when gone, including when it was already gone."""
        req = urllib.request.Request(
            f"{self.API}/storage/v1/b/{self.bucket}/o/{urllib.parse.quote(name, safe='')}", method="DELETE",
            headers={"Authorization": "Bearer " + self._auth()})
        try:
            with urllib.request.urlopen(req, timeout=15):
                return True
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return True
            raise StorageError(f"could not delete: HTTP {e.code}") from None

    def _bucket_object(self, name: str) -> tuple[str, str]:
        if name.startswith("gs://"):
            bucket, _, obj = name[5:].partition("/")
            return bucket, obj
        return self.bucket, name

    def open_stream(self, name: str):
        """A readable stream of an object (this bucket, or a gs:// path in another private bucket)."""
        bucket, obj = self._bucket_object(name)
        req = urllib.request.Request(f"{self.API}/storage/v1/b/{bucket}/o/{urllib.parse.quote(obj, safe='')}?alt=media",
                                     headers={"Authorization": "Bearer " + self._auth()})
        return urllib.request.urlopen(req, timeout=60)

    def open_range(self, name: str, start: int, end: int):
        """Bytes start..end (inclusive) of an object, as a stream: for listening with seeking, without a copy."""
        bucket, obj = self._bucket_object(name)
        req = urllib.request.Request(f"{self.API}/storage/v1/b/{bucket}/o/{urllib.parse.quote(obj, safe='')}?alt=media",
                                     headers={"Authorization": "Bearer " + self._auth(), "Range": f"bytes={start}-{end}"})
        return urllib.request.urlopen(req, timeout=60)

    def size_of(self, name: str) -> int:
        bucket, obj = self._bucket_object(name)
        req = urllib.request.Request(f"{self.API}/storage/v1/b/{bucket}/o/{urllib.parse.quote(obj, safe='')}",
                                     headers={"Authorization": "Bearer " + self._auth()})
        with urllib.request.urlopen(req, timeout=15) as r:
            return int(json.loads(r.read())["size"])

    def reader(self, name: str) -> tuple[str, str]:
        """URL and short-lived bearer token for reading the object in place (ffprobe/ffmpeg)."""
        return (f"{self.API}/storage/v1/b/{self.bucket}/o/{urllib.parse.quote(name, safe='')}?alt=media",
                self._auth())

    def list_objects(self, prefix: str, limit: int = 1000) -> list[dict]:
        """Objects under a gs://bucket/prefix (Publishing's list of cut sets). Needs list access to that bucket."""
        bucket, pre = self._bucket_object(prefix)
        q = urllib.parse.urlencode({"prefix": pre, "maxResults": str(limit), "fields": "items(name,size,updated)"})
        req = urllib.request.Request(f"{self.API}/storage/v1/b/{bucket}/o?{q}", headers={"Authorization": "Bearer " + self._auth()})
        with urllib.request.urlopen(req, timeout=15) as r:
            items = json.loads(r.read()).get("items") or []
        return [{"name": f"gs://{bucket}/{i['name']}", "size": int(i.get("size") or 0)} for i in items]

    def staff_url(self, name: str) -> str:
        # Opens with the staff member's own Google sign-in (project owners/viewers); never public.
        return f"https://storage.cloud.google.com/{self.bucket}/{urllib.parse.quote(name)}"


class _Limited:
    """A file read up to n bytes (LocalStorage.open_range), closed with the stream."""
    def __init__(self, f, n: int):
        self.f, self.left = f, n
    def read(self, size: int = -1) -> bytes:
        if self.left <= 0:
            return b""
        b = self.f.read(self.left if size < 0 else min(size, self.left)); self.left -= len(b); return b
    def close(self):
        self.f.close()
    def __enter__(self):
        return self
    def __exit__(self, *a):
        self.close()


class LocalStorage:
    """Files under `root`; sessions are served by the portal at /dev-upload/<token>."""
    kind = "local"

    def __init__(self, root: Path, base_url: str):
        self.root = Path(root)
        self.base_url = base_url.rstrip("/")
        self.sessions: dict[str, dict] = {}
        self.upload_hosts: list[str] = []

    def path(self, name: str) -> Path:
        p = (self.root / name).resolve()
        if self.root.resolve() not in p.parents:
            raise StorageError("bad object name")
        return p

    def start_upload(self, name: str, content_type: str, size: int, metadata: dict[str, str]) -> str:
        tok = secrets.token_urlsafe(24)
        self.sessions[tok] = {"name": name, "size": size, "content_type": content_type}
        part = self.path(name).with_suffix(self.path(name).suffix + ".part")
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(b"")
        return f"{self.base_url}/dev-upload/{tok}"

    def receive(self, tok: str, content_range: str, body: bytes) -> tuple[int, dict]:
        """Apply one PUT of the resumable protocol; returns (status, headers)."""
        s = self.sessions.get(tok)
        if s is None:
            return 404, {}
        final = self.path(s["name"])
        part = final.with_suffix(final.suffix + ".part")
        have = part.stat().st_size if part.exists() else final.stat().st_size
        if final.exists() and not part.exists():
            return 200, {}
        rng, _, total = content_range.replace("bytes ", "").partition("/")
        if rng != "*":
            first, _, last = rng.partition("-")
            first, last = int(first), int(last)
            if first != have or last - first + 1 != len(body) or int(total) != s["size"]:
                return 400, {}
            with part.open("ab") as f:
                f.write(body)
            have += len(body)
        if have == s["size"]:
            part.rename(final)
            return 200, {}
        return 308, ({"Range": f"bytes=0-{have - 1}"} if have else {})

    def stat(self, name: str) -> dict | None:
        p = self.path(name)
        if not p.exists():
            return None
        import base64
        import hashlib
        return {"size": p.stat().st_size, "md5": base64.b64encode(hashlib.md5(p.read_bytes()).digest()).decode(),
                "crc32c": None, "content_type": None}

    def open_stream(self, name: str):
        return self.path(name).open("rb")

    def open_range(self, name: str, start: int, end: int):
        f = self.path(name).open("rb"); f.seek(start)
        return _Limited(f, end - start + 1)

    def size_of(self, name: str) -> int:
        return self.path(name).stat().st_size

    def reader(self, name: str) -> tuple[str, None]:
        return str(self.path(name)), None

    def delete(self, name: str) -> bool:
        self.path(name).unlink(missing_ok=True)
        return True

    def list_objects(self, prefix: str, limit: int = 1000) -> list[dict]:
        """As GCSStorage.list_objects, for files kept under root (development and the design audit)."""
        base = self.path(prefix.rsplit("/", 1)[0] + "/") if "/" in prefix else self.root
        if not base.is_dir():
            return []
        out = []
        for f in sorted(base.rglob("*")):
            name = prefix.rsplit("/", 1)[0] + "/" + str(f.relative_to(base)) if "/" in prefix else str(f.relative_to(self.root))
            if f.is_file() and name.startswith(prefix):
                out.append({"name": name, "size": f.stat().st_size})
        return out[:limit]

    def staff_url(self, name: str) -> str:
        return f"{self.base_url}/staff/dev-file/{urllib.parse.quote(name)}"
