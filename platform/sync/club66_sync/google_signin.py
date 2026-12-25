"""Sign in with Google (Director, 21 Dec: "there should be a google sign in option too").

OpenID Connect, authorization-code flow with PKCE, for artists and staff. Off unless SYNC_GOOGLE_CLIENT_ID and
SYNC_GOOGLE_CLIENT_SECRET are set (the client is made in the station's Google Cloud project; the secret lives in Secret
Manager, like every other key). Google tells us one thing we keep: the account's verified email address. Everything
after that is the portal's own sign-in: an artist sees the signups made with that address; staff only if the address
is on the staff list.

The checks that matter are done by maintained code, not here: PyJWT (Ubuntu's python3-jwt, with python3-cryptography)
verifies the ID token's signature against Google's published keys and its issuer, audience and expiry. This module adds
what the flow needs around it: a state and a nonce per attempt, the PKCE verifier, and refusing anything unverified.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import urllib.parse
import urllib.request

from fastapi import Request
from fastapi.responses import RedirectResponse

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
CERTS = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
COOKIE = "c66_g"
TTL_S = 600


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def exchange_code(client_id: str, client_secret: str, code: str, verifier: str, redirect_uri: str) -> dict:
    """The authorization code for tokens, server to server (the browser never sees them)."""
    body = urllib.parse.urlencode({"code": code, "client_id": client_id, "client_secret": client_secret,
                                   "redirect_uri": redirect_uri, "grant_type": "authorization_code",
                                   "code_verifier": verifier}).encode()
    req = urllib.request.Request(TOKEN, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


_jwks = None


def google_key(id_token: str):
    """Google's public key for this token, from its published key set (PyJWT caches it)."""
    import jwt
    global _jwks
    if _jwks is None:
        _jwks = jwt.PyJWKClient(CERTS, cache_keys=True)
    return _jwks.get_signing_key_from_jwt(id_token).key


def verified_email(id_token: str, client_id: str, nonce: str, key_for=google_key) -> str | None:
    """The token's email if, and only if, the token is Google's, for us, current, for this attempt and the address
    is verified; otherwise None."""
    import jwt
    try:
        claims = jwt.decode(id_token, key_for(id_token), algorithms=["RS256"], audience=client_id,
                            options={"require": ["iss", "aud", "exp", "iat", "sub"]})
    except Exception:                                   # bad signature, wrong audience, expired, malformed
        return None
    if claims.get("iss") not in ISSUERS or not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        return None
    if claims.get("email_verified") is not True or not claims.get("email"):
        return None
    return str(claims["email"]).strip().lower()


def add_google_routes(app, h) -> None:
    """h: db, render, base_url, staff (set of staff emails), start_session(resp, c, kind, email), secure_cookies,
    client_id, client_secret; exchange and key_for can be replaced (tests)."""
    if not (h.client_id and h.client_secret):
        return
    redirect_uri = h.base_url.rstrip("/") + "/auth/google/callback"
    exchange = getattr(h, "exchange", None) or exchange_code
    key_for = getattr(h, "key_for", None) or google_key

    def refused(request: Request, staff: bool, line: str):
        return h.render(request, "message.html", 400, title="Not signed in", lines=[line],
                        action=("/login?staff_login=true" if staff else "/login", "Back to sign in"))

    @app.get("/auth/google")
    def google_start(request: Request, staff: int = 0, next: str = ""):
        state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = _b64(hashlib.sha256(verifier.encode()).digest())
        q = urllib.parse.urlencode({"client_id": h.client_id, "redirect_uri": redirect_uri, "response_type": "code",
                                    "scope": "openid email", "state": state, "nonce": nonce,
                                    "code_challenge": challenge, "code_challenge_method": "S256",
                                    "prompt": "select_account"})
        resp = RedirectResponse(f"{AUTH}?{q}", status_code=303)
        # Lax: the cookie comes back on Google's top-level redirect to us, and on nothing cross-site that posts.
        # Only back to a signup form, keeping a VJ's nomination (round-6 review: it was dropped).
        back = next if re.fullmatch(r"/join/[a-z0-9-]{1,80}(\?as=vj(&n=[0-9a-f-]{36})?)?", next or "") else ""
        resp.set_cookie(COOKIE, "|".join((state, nonce, verifier, "staff" if staff else "artist", back)), max_age=TTL_S,
                        httponly=True, samesite="lax", secure=h.secure_cookies, path="/auth/google")
        return resp

    @app.get("/auth/google/callback")
    def google_callback(request: Request, state: str = "", code: str = "", error: str = ""):
        parts = (request.cookies.get(COOKIE) or "").split("|")
        staff = len(parts) == 5 and parts[3] == "staff"
        if error:
            return refused(request, staff, "Google sign-in was cancelled. You can try again, or use an email link.")
        if len(parts) != 5 or not state or not code or not secrets.compare_digest(parts[0], state):
            return refused(request, staff, "That sign-in attempt has expired. Please start again.")
        try:
            tokens = exchange(h.client_id, h.client_secret, code, parts[2], redirect_uri)
        except Exception:
            return refused(request, staff, "Google did not answer. Please try again, or use an email link.")
        email = verified_email(tokens.get("id_token") or "", h.client_id, parts[1], key_for)
        if not email:
            return refused(request, staff, "Google could not confirm an email address for that account.")
        with h.db() as c:
            if staff:
                if email not in {x.strip().lower() for x in h.staff}:
                    return refused(request, True, f"{email} is not on the CLUB66 staff list. Use your staff account.")
                resp = RedirectResponse("/staff/today", status_code=303)
                h.start_session(resp, c, "staff", email)
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                          (email, f"staff:{email}", "signed in with Google"))
            else:
                # Google has proven the address: confirm any signup still waiting for its email link (round-5 review:
                # Google sign-in left them unconfirmed), sign in, and go back to the signup form if that is where they
                # came from; an address with no signup goes to the sessions open for signup.
                for reg in c.execute("SELECT r.*, e.title, e.starts_at, e.slug FROM event_registration r JOIN event e ON e.id = r.event_id "
                                     "WHERE lower(r.email) = %s AND r.verified_at IS NULL AND r.status NOT IN ('withdrawn', 'declined')",
                                     (email,)).fetchall():
                    h.confirm_signup(c, reg)
                known = c.execute("SELECT 1 FROM event_registration WHERE lower(email) = %s LIMIT 1", (email,)).fetchone()
                resp = RedirectResponse(parts[4] or ("/me" if known else "/join?signed_in=1"), status_code=303)
                h.start_session(resp, c, "artist", email)
        resp.delete_cookie(COOKIE, path="/auth/google")
        return resp
