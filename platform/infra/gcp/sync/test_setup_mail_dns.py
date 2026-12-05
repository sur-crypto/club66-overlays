"""Tests setup-mail-dns.py against mock Resend and Netlify APIs and a fake gcloud.

    python3 -m pytest -q platform/infra/gcp/sync/test_setup_mail_dns.py
"""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SETUP_KEY, EXPOSED_KEY = "re_setupFullAccess123456", "re_exposedInChat123456"


class Mock:
    def __init__(self):
        self.keys = [{"id": "k-exposed", "name": "first key", "token": EXPOSED_KEY, "perm": "full_access"},
                     {"id": "k-setup", "name": "club66-setup", "token": SETUP_KEY, "perm": "full_access"}]
        self.domains = []
        self.zone = {"id": "z1", "name": "club66.tv"}
        self.records = [{"id": "r0", "type": "A", "hostname": "club66.tv", "value": "75.2.60.5"}]
        self.deleted_order = []
        self.verify_calls = 0


def serve(mock):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def handle_any(self, method):
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n)) if n else None
            tok = self.headers.get("Authorization", "")[7:]
            p = self.path
            if p.startswith("/resend"):
                p = p[len("/resend"):]
                key = next((k for k in mock.keys if k["token"] == tok), None)
                if key is None:
                    return self.reply(401, {"message": "invalid key"})
                if key["perm"] != "full_access":
                    return self.reply(401, {"message": "restricted"})
                if p == "/domains" and method == "GET":
                    return self.reply(200, {"data": [{k: v for k, v in d.items() if k != "records"} for d in mock.domains]})
                if p == "/domains" and method == "POST":
                    d = {"id": "d1", "name": body["name"], "status": "not_started", "records": [
                        {"record": "SPF", "name": "send", "type": "MX", "ttl": "Auto", "status": "not_started",
                         "value": "feedback-smtp.us-east-1.amazonses.com", "priority": 10},
                        {"record": "SPF", "name": "send", "type": "TXT", "ttl": "Auto", "status": "not_started",
                         "value": "v=spf1 include:amazonses.com ~all"},
                        {"record": "DKIM", "name": "resend._domainkey", "type": "TXT", "ttl": "Auto",
                         "status": "not_started", "value": "p=MIGfMA0GCSqGSIb3DQEB"}]}
                    mock.domains.append(d)
                    return self.reply(200, {k: v for k, v in d.items() if k != "records"})
                if p == "/domains/d1" and method == "GET":
                    return self.reply(200, mock.domains[0])
                if p == "/domains/d1/verify":
                    mock.verify_calls += 1
                    mock.domains[0]["status"] = "pending"
                    return self.reply(200, {"object": "domain", "id": "d1"})
                if p == "/api-keys" and method == "POST":
                    assert body["permission"] == "sending_access" and body["domain_id"] == "d1"
                    k = {"id": f"k-{len(mock.keys)}", "name": body["name"], "token": f"re_server{len(mock.keys)}xxxxxxxx",
                         "perm": "sending_access"}
                    mock.keys.append(k)
                    return self.reply(200, {"id": k["id"], "token": k["token"]})
                if p == "/api-keys" and method == "GET":
                    return self.reply(200, {"data": [{"id": k["id"], "name": k["name"], "created_at": "2026-12-05T09:00"}
                                                     for k in mock.keys]})
                if p.startswith("/api-keys/") and method == "DELETE":
                    kid = p.rsplit("/", 1)[1]
                    mock.keys = [k for k in mock.keys if k["id"] != kid]
                    mock.deleted_order.append(kid)
                    return self.reply(200, {})
                return self.reply(404, {"message": p})
            if p.startswith("/netlify"):
                p = p[len("/netlify"):]
                if tok != "nfp_token":
                    return self.reply(401, {"message": "bad token"})
                if p == "/dns_zones":
                    return self.reply(200, [mock.zone])
                if p == "/dns_zones/z1/dns_records" and method == "GET":
                    return self.reply(200, mock.records)
                if p == "/dns_zones/z1/dns_records" and method == "POST":
                    r = {"id": f"r{len(mock.records) + 10}", **body}
                    mock.records.append(r)
                    return self.reply(201, r)
                if p.startswith("/dns_zones/z1/dns_records/") and method == "DELETE":
                    rid = p.rsplit("/", 1)[1]
                    mock.records = [r for r in mock.records if r["id"] != rid]
                    return self.reply(204, {})
            return self.reply(404, {})

        def do_GET(self):
            self.handle_any("GET")

        def do_POST(self):
            self.handle_any("POST")

        def do_DELETE(self):
            self.handle_any("DELETE")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture()
def env(tmp_path):
    mock = Mock()
    srv = serve(mock)
    store = tmp_path / "secrets"
    store.mkdir()
    gcloud = tmp_path / "bin" / "gcloud"
    gcloud.parent.mkdir()
    gcloud.write_text(f"""#!/usr/bin/env bash
S={store}/resend-api-key
case "$1 $2" in
  "secrets describe") test -f "$S" ;;
  "secrets create") test ! -f "$S" && cat > "$S" ;;
  "secrets versions") test -f "$S" && cat > "$S" ;;
  *) exit 2 ;;
esac
""")
    gcloud.chmod(0o755)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    e = {**os.environ, "PATH": f"{gcloud.parent}:{os.environ['PATH']}",
         "RESEND_API": base + "/resend", "NETLIFY_API": base + "/netlify"}
    yield mock, store, e
    srv.shutdown()


def run(e, stdin, *args):
    return subprocess.run([sys.executable, str(HERE / "setup-mail-dns.py"), *args], input=stdin, text=True,
                          env=e, capture_output=True, timeout=60)


def test_full_setup_then_rerun(env):
    mock, store, e = env
    r = run(e, f"{SETUP_KEY}\nnfp_token\n\n", "--ip", "34.1.2.3")
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    # The server holds a new send-only key; neither typed key is stored or printed.
    stored = (store / "resend-api-key").read_text()
    assert stored.startswith("re_server") and SETUP_KEY not in out and stored not in out and "nfp_token" not in out
    # DNS: portal address plus Resend's three records, fully qualified.
    got = {(x["type"], x["hostname"], x["value"]) for x in mock.records}
    assert ("A", "sync.club66.tv", "34.1.2.3") in got
    assert ("MX", "send.club66.tv", "feedback-smtp.us-east-1.amazonses.com") in got
    assert ("TXT", "resend._domainkey.club66.tv", "p=MIGfMA0GCSqGSIb3DQEB") in got
    assert [x["priority"] for x in mock.records if x["type"] == "MX"] == [10]
    assert ("A", "club66.tv", "75.2.60.5") in got                       # the website's record is untouched
    assert mock.verify_calls == 1
    # Every other key is gone, the exposed one included; the setup key was deleted last.
    assert [k["name"] for k in mock.keys] == ["club66-sync-server"]
    assert mock.deleted_order == ["k-exposed", "k-setup"]

    # Re-run with a new server address: key kept, A record replaced, nothing duplicated.
    n = len(mock.records)
    r = run(e, "nfp_token\n", "--ip", "34.9.9.9")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (store / "resend-api-key").read_text() == stored
    a = [x for x in mock.records if x["type"] == "A" and x["hostname"] == "sync.club66.tv"]
    assert [x["value"] for x in a] == ["34.9.9.9"] and len(mock.records) == n


def test_without_netlify_prints_records(env):
    mock, store, e = env
    r = run(e, f"{SETUP_KEY}\n\nn\n", "--ip", "34.1.2.3")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "sync.club66.tv" in r.stdout and "resend._domainkey.club66.tv" in r.stdout
    assert len(mock.keys) == 3                                          # answered no: nothing deleted


def test_restricted_key_is_refused(env):
    mock, store, e = env
    mock.keys[0]["perm"] = "sending_access"
    r = run(e, f"{EXPOSED_KEY}\n", "--ip", "34.1.2.3")
    assert r.returncode != 0 and "Full access" in (r.stdout + r.stderr)
    assert not (store / "resend-api-key").exists()
