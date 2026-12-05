"""Outgoing email for Artist Sync: Resend in production, a folder in development.

Every message has a dedupe key recorded in the notification table, so a retry,
a double click or a resubmission never sends the same receipt twice.
"""

from __future__ import annotations

import html
import json
import logging
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

log = logging.getLogger("club66.sync.mail")


class Mailer:
    def __init__(self, sender: str, api_key: str | None = None, outbox: Path | None = None):
        self.sender = sender
        self.api_key = api_key
        self.outbox = outbox

    def send(self, to: str, subject: str, text: str, html_body: str, headers: dict | None = None) -> str:
        """Send one message; returns a provider id. Raises on failure. headers: e.g. List-Unsubscribe."""
        if self.outbox is not None or not self.api_key:
            box = self.outbox or Path("outbox")
            box.mkdir(parents=True, exist_ok=True)
            mid = f"dev-{time.time_ns()}"
            (box / f"{mid}.json").write_text(json.dumps(
                {"to": to, "from": self.sender, "subject": subject, "text": text, "html": html_body, "headers": headers or {}}, indent=2))
            return mid
        body = json.dumps({"from": self.sender, "to": [to], "subject": subject, "text": text,
                           "html": html_body, **({"headers": headers} if headers else {})}).encode()
        req = urllib.request.Request("https://api.resend.com/emails", data=body, method="POST", headers={
            "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
            "User-Agent": "club66-sync/1"})
        last = None
        for attempt in range(3):                       # bounded retry on transient errors
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    return json.loads(r.read()).get("id", "")
            except urllib.error.HTTPError as e:
                last = f"HTTP {e.code}: {e.read()[:300].decode(errors='replace')}"
                if e.code < 500 and e.code != 429:
                    break
            except OSError as e:
                last = str(e)
            time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(last or "send failed")


def message(title: str, paragraphs: list[str], button: tuple[str, str] | None = None,
            footer: str = "CLUB66 · club66.tv") -> tuple[str, str]:
    """Plain text and a restrained HTML version in the CLUB66 style. Paragraphs are plain text."""
    text = "\n\n".join([title, *paragraphs] + ([f"{button[0]}: {button[1]}"] if button else []) + [footer])
    p = "".join(f'<p style="margin:0 0 14px;line-height:1.55">{html.escape(x)}</p>' for x in paragraphs)
    b = ""
    if button:
        b = (f'<p style="margin:22px 0"><a href="{html.escape(button[1])}" style="display:inline-block;'
             f'background:#e9e4da;color:#0a0a0a;text-decoration:none;padding:12px 20px;font-size:12px;'
             f'letter-spacing:0.22em;text-transform:uppercase">{html.escape(button[0])}</a></p>'
             f'<p style="margin:0 0 14px;font-size:12px;color:#8a857c;word-break:break-all">{html.escape(button[1])}</p>')
    body = (f'<div style="background:#060606;padding:32px 0"><div style="max-width:520px;margin:0 auto;padding:0 24px;'
            f'font-family:Helvetica Neue,Helvetica,Arial,sans-serif;color:#e9e4da;font-size:15px">'
            f'<p style="font-size:11px;letter-spacing:0.42em;text-transform:uppercase;color:#8a857c;margin:0 0 24px">CLUB66</p>'
            f'<h1 style="font-size:20px;font-weight:400;letter-spacing:0.06em;margin:0 0 18px">{html.escape(title)}</h1>'
            f'{p}{b}<p style="margin:28px 0 0;font-size:11px;letter-spacing:0.2em;text-transform:uppercase;color:#5c5852">'
            f'{html.escape(footer)}</p></div></div>')
    return text, body


def from_env(outbox: str | None = None) -> Mailer:
    return Mailer(sender=os.environ.get("SYNC_MAIL_FROM", "CLUB66 <sync@club66.tv>"),
                  api_key=os.environ.get("RESEND_API_KEY"),
                  outbox=Path(outbox) if outbox else (Path(os.environ["SYNC_OUTBOX"]) if os.environ.get("SYNC_OUTBOX") else None))
