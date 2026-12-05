#!/usr/bin/env python3
"""Email and DNS for the Artist Sync portal, run by bootstrap-sync.sh in Cloud Shell.

    python3 setup-mail-dns.py --ip <server address> [--domain club66.tv] [--force]

1. Asks (hidden) for a Resend API key with Full access. Used for setup only, never stored.
2. Adds the domain to Resend, or finds it.
3. Creates a send-only Resend key restricted to that domain and stores it in Secret Manager
   as resend-api-key (the server reads it from there; it is never printed).
4. Asks (hidden, optional) for a Netlify personal access token and writes the records into
   Netlify DNS: A sync -> server, plus Resend's SPF/DKIM/MX records. Without a token, or if
   Netlify refuses, it prints the records to add by hand.
5. Asks Resend to verify the domain and reports the status.
6. Offers to delete every other Resend key (including the one typed in step 1), so the only
   key left is the send-only one the server holds.

Secrets travel only between this process, the HTTPS APIs and gcloud's stdin: never in
arguments, environment, files or output. Re-running is safe: existing records are kept,
and the stored key is only replaced with --force.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

RESEND = os.environ.get("RESEND_API", "https://api.resend.com")
NETLIFY = os.environ.get("NETLIFY_API", "https://api.netlify.com/api/v1")
UA = "club66-sync-setup/1.0"
SECRET = "resend-api-key"
SERVER_KEY_NAME = "club66-sync-server"
SETUP_KEY_NAME = "club66-setup"


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.status = status


def call(base, token, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method, headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")
            if e.code == 429 and attempt < 3:        # Resend allows a couple of requests a second
                time.sleep(1.5 * (attempt + 1))
                continue
            raise ApiError(e.code, text) from None
    raise ApiError(429, "rate limited")


def resend(token, method, path, body=None):
    out = call(RESEND, token, method, path, body)
    time.sleep(0.6)
    return out


def ask_secret(prompt: str, pattern_prefix: str | None = None, optional=False) -> str:
    for _ in range(3):
        v = "".join(getpass.getpass(prompt).split())
        if not v and optional:
            return ""
        if v and (pattern_prefix is None or v.startswith(pattern_prefix)):
            return v
        print("That doesn't look right; try again." if v else "Nothing entered; try again.")
    sys.exit("No key entered.")


def secret_exists() -> bool:
    return subprocess.run(["gcloud", "secrets", "describe", SECRET], capture_output=True).returncode == 0


def store_secret(value: str) -> None:
    cmd = (["gcloud", "secrets", "versions", "add", SECRET, "--data-file=-"] if secret_exists() else
           ["gcloud", "secrets", "create", SECRET, "--replication-policy=automatic", "--data-file=-"])
    subprocess.run(cmd, input=value.encode(), check=True, capture_output=True)


def fqdn(name: str, domain: str) -> str:
    name = (name or "").rstrip(".")
    if name in ("", "@", domain):
        return domain
    return name if name.endswith("." + domain) else f"{name}.{domain}"


def wanted_records(ip: str, domain: str, resend_records: list[dict]) -> list[dict]:
    recs = [{"type": "A", "hostname": f"sync.{domain}", "value": ip, "ttl": 3600}]
    for r in resend_records:
        rec = {"type": r["type"].upper(), "hostname": fqdn(r.get("name", ""), domain), "value": r["value"],
               "ttl": 3600}
        if rec["type"] == "MX":
            rec["priority"] = int(r.get("priority") or 10)
        recs.append(rec)
    return recs


def print_records(recs):
    print("\nAdd these DNS records (Netlify > Domains > club66.tv > DNS settings > Add new record):")
    print(f"  {'Type':5} {'Name':34} {'Priority':8} Value")
    for r in recs:
        print(f"  {r['type']:5} {r['hostname']:34} {str(r.get('priority', '')):8} {r['value']}")


def netlify_apply(token: str, domain: str, recs: list[dict]) -> bool:
    try:
        zones = call(NETLIFY, token, "GET", "/dns_zones")
    except ApiError as e:
        print(f"Netlify refused the token ({e.status}); add the records by hand.")
        return False
    zone = next((z for z in zones if z.get("name") == domain), None)
    if not zone:
        print(f"No Netlify DNS zone for {domain} on this account; add the records wherever its DNS is managed.")
        return False
    existing = call(NETLIFY, token, "GET", f"/dns_zones/{zone['id']}/dns_records")
    norm = lambda v: str(v).strip().strip('"').rstrip(".").lower()
    ok = True
    for r in recs:
        same = [x for x in existing if x.get("type") == r["type"] and norm(x.get("hostname")) == norm(r["hostname"])]
        if any(norm(x.get("value")) == norm(r["value"]) for x in same):
            print(f"  kept     {r['type']:4} {r['hostname']}")
            continue
        if r["type"] == "A" and same:
            # The portal's own address record: replace an old value rather than add a second address.
            for x in same:
                call(NETLIFY, token, "DELETE", f"/dns_zones/{zone['id']}/dns_records/{x['id']}")
        try:
            call(NETLIFY, token, "POST", f"/dns_zones/{zone['id']}/dns_records", r)
            print(f"  added    {r['type']:4} {r['hostname']}")
        except ApiError as e:
            ok = False
            print(f"  FAILED   {r['type']:4} {r['hostname']}: {e}")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", required=True)
    ap.add_argument("--domain", default="club66.tv")
    ap.add_argument("--force", action="store_true", help="replace the stored send-only key")
    a = ap.parse_args()

    resend_records: list[dict] = []
    domain_id = None
    setup_key = ""
    if secret_exists() and not a.force:
        print(f"{SECRET}: already in Secret Manager (run with --force to replace it).")
    else:
        print(f"Resend: resend.com > API Keys > Create API key, Name: {SETUP_KEY_NAME}, Permission: Full access.")
        print("It is used only for this setup and deleted at the end; the server gets its own send-only key.")
        setup_key = ask_secret("Paste the Resend key ONCE, then Enter (nothing will show): ", "re_")
        try:
            domains = resend(setup_key, "GET", "/domains").get("data", [])
        except ApiError as e:
            sys.exit("Resend refused that key" + (" (it needs Full access)" if e.status in (401, 403) else "")
                     + f": {e}")
        dom = next((d for d in domains if d.get("name") == a.domain), None)
        if dom is None:
            dom = resend(setup_key, "POST", "/domains", {"name": a.domain})
            print(f"Resend: added {a.domain}")
        else:
            print(f"Resend: {a.domain} already added ({dom.get('status')})")
        domain_id = dom["id"]
        detail = resend(setup_key, "GET", f"/domains/{domain_id}")
        resend_records = detail.get("records") or dom.get("records") or []
        new_key = resend(setup_key, "POST", "/api-keys",
                         {"name": SERVER_KEY_NAME, "permission": "sending_access", "domain_id": domain_id})
        store_secret(new_key["token"])
        server_key_id = new_key["id"]
        del new_key
        print(f"Secret Manager: {SECRET} holds a send-only key for {a.domain}")

    recs = wanted_records(a.ip, a.domain, resend_records)
    print("\nNetlify: to add the DNS records automatically, paste a personal access token")
    print("(app.netlify.com > User settings > Applications > New access token; delete it afterwards).")
    nl = ask_secret("Netlify token, or just Enter to add the records yourself (hidden): ", optional=True)
    done = netlify_apply(nl, a.domain, recs) if nl else False
    nl = ""
    if not done:
        print_records(recs)

    if setup_key:
        try:
            resend(setup_key, "POST", f"/domains/{domain_id}/verify")
            status = resend(setup_key, "GET", f"/domains/{domain_id}").get("status")
            print(f"\nResend domain status: {status}. Verification can take a few minutes after DNS is live;"
                  " Resend keeps checking on its own.")
        except ApiError as e:
            print(f"\nResend verification not started yet ({e}); it retries on its own once DNS is live.")
        keys = [k for k in resend(setup_key, "GET", "/api-keys").get("data", []) if k["id"] != server_key_id]
        if keys:
            print("\nOther Resend keys on this account (including the one you just pasted):")
            for k in keys:
                print(f"  {k.get('name') or '(no name)':32} created {k.get('created_at', '')[:16]}")
            answer = input(f"Delete these {len(keys)} key(s) so only the server's send-only key remains? [Y/n] ")
            if answer.strip().lower() in ("", "y", "yes"):
                # The setup key goes last: it is the one making these calls.
                left = []
                for k in sorted(keys, key=lambda k: k.get("name") == SETUP_KEY_NAME):
                    try:
                        resend(setup_key, "DELETE", f"/api-keys/{k['id']}")
                        print(f"  deleted {k.get('name') or k['id']}")
                    except ApiError:
                        left.append(k.get("name") or k["id"])
                if left:
                    print("  Still to delete by hand in Resend > API Keys: " + ", ".join(left))
            else:
                print("Kept. Delete the setup key in Resend > API Keys when you're done.")
        setup_key = ""


if __name__ == "__main__":
    main()
