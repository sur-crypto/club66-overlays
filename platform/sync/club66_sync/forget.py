"""Delete one person's data from the portal on request (privacy notice 05 / RIGHTS; privacy inventory, 20 Dec 2026).

    python3 -m club66_sync.forget --email someone@example.com            what would go (nothing is changed)
    python3 -m club66_sync.forget --email someone@example.com --apply    delete it

Run on the portal server, with the portal's own settings (SYNC_DATABASE_URL, and SYNC_SUBMISSIONS_BUCKET or
SYNC_LOCAL_STORAGE for their files). The database part is one transaction: all of it or none of it. Their files are
deleted from storage after the database commits; any that cannot be are listed to remove by hand.

What it removes: their signups for every show (and the staff notes, activity, sign-in links, sessions and email
records that belong to them), their uploaded files, their artist record, their interest-list and audience-list
entries; their name and email where another musician named them as their VJ. Programme slots that were theirs stay
(the running order of a past show) but lose the link to them and their name.

What it cannot remove, and lists: sets already published on Mixcloud (remove them there), and archive recordings
on the engine side (the whole-broadcast recording and any cut set, in the private archive bucket).
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def plan(c, email: str) -> dict:
    """What deleting this person's data would touch, without changing anything."""
    e = email.strip().lower()
    regs = c.execute("SELECT r.id, r.stage_name, e.title FROM event_registration r JOIN event e ON e.id = r.event_id "
                     "WHERE lower(r.email) = %s", (e,)).fetchall()
    rids = [r["id"] for r in regs]
    uploads = c.execute("SELECT id, object_name FROM upload WHERE registration_id = ANY(%s::uuid[])", (rids,)).fetchall() if rids else []
    published = c.execute("SELECT id, url, status FROM delivery WHERE registration_id = ANY(%s::uuid[]) AND url IS NOT NULL",
                          (rids,)).fetchall() if rids else []
    count = lambda sql, *a: c.execute(sql, a).fetchone()["n"]
    return {
        "email": e,
        "signups": [{"show": r["title"], "name": r["stage_name"]} for r in regs],
        "files": [u["object_name"] for u in uploads],
        "deliveries": count("SELECT count(*) AS n FROM delivery WHERE registration_id = ANY(%s::uuid[])", rids) if rids else 0,
        "programme_slots_unlinked": count("SELECT count(*) AS n FROM programme_slot WHERE registration_id = ANY(%s::uuid[])", rids) if rids else 0,
        "emails_sent": count("SELECT count(*) AS n FROM notification WHERE lower(to_email) = %s OR registration_id = ANY(%s::uuid[])", e, rids),
        "artist_record": count("SELECT count(*) AS n FROM artist WHERE lower(email) = %s", e),
        "interest_list": count("SELECT count(*) AS n FROM invite_interest WHERE lower(email) = %s", e),
        "audience_list": count("SELECT count(*) AS n FROM subscriber WHERE lower(email) = %s", e),
        "named_as_vj_by_others": count("SELECT count(*) AS n FROM event_registration WHERE lower(vj_email) = %s AND lower(email) <> %s", e, e),
        "by_hand": ([f"Mixcloud: remove {d['url']}" for d in published]
                    + ([f"Archive bucket: any cut set or whole-broadcast recording with {', '.join(sorted({r['stage_name'] for r in regs}))}"]
                       if regs else [])),
    }


def apply(c, email: str) -> dict:
    """Delete it, inside the caller's transaction. Returns the plan it carried out."""
    p = plan(c, email)
    e = p["email"]
    rids = [r["id"] for r in c.execute("SELECT id FROM event_registration WHERE lower(email) = %s", (e,)).fetchall()]
    subjects = [f"registration:{r}" for r in rids]
    if rids:
        c.execute("UPDATE event_registration SET nominated_by = NULL WHERE nominated_by = ANY(%s::uuid[])", (rids,))
        c.execute("UPDATE programme_slot SET registration_id = NULL, title = coalesce(nullif(title, ''), 'Removed on request') "
                  "WHERE registration_id = ANY(%s::uuid[])", (rids,))
        c.execute("DELETE FROM delivery WHERE registration_id = ANY(%s::uuid[])", (rids,))
        c.execute("DELETE FROM upload WHERE registration_id = ANY(%s::uuid[])", (rids,))
    c.execute("DELETE FROM notification WHERE lower(to_email) = %s OR registration_id = ANY(%s::uuid[])", (e, rids))
    c.execute("DELETE FROM email_token WHERE lower(email) = %s OR registration_id = ANY(%s::uuid[])", (e, rids))
    c.execute("DELETE FROM web_session WHERE lower(email) = %s", (e,))
    c.execute("DELETE FROM staff_activity WHERE subject = ANY(%s::text[]) OR lower(actor) = %s", (subjects, e))
    c.execute("UPDATE event_registration SET vj_name = NULL, vj_email = NULL WHERE lower(vj_email) = %s", (e,))
    c.execute("DELETE FROM event_registration WHERE lower(email) = %s", (e,))
    c.execute("DELETE FROM artist WHERE lower(email) = %s", (e,))
    c.execute("DELETE FROM invite_interest_sent WHERE interest_id IN (SELECT id FROM invite_interest WHERE lower(email) = %s)", (e,))
    c.execute("DELETE FROM invite_interest WHERE lower(email) = %s", (e,))
    c.execute("DELETE FROM subscriber_delivery WHERE subscriber_id IN (SELECT id FROM subscriber WHERE lower(email) = %s)", (e,))
    c.execute("DELETE FROM subscriber WHERE lower(email) = %s", (e,))
    return p


def remove_files(storage, names: list[str]) -> list[str]:
    """Delete stored files; returns the ones that could not be deleted."""
    left = []
    for n in names:
        try:
            storage.delete(n)
        except Exception:                       # noqa: BLE001 - every failure is listed for removal by hand
            left.append(n)
    return left


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--email", required=True)
    ap.add_argument("--apply", action="store_true", help="delete (without it, only show what would go)")
    a = ap.parse_args(argv)
    import psycopg
    from psycopg.rows import dict_row
    from .app import storage_from_env
    with psycopg.connect(os.environ["SYNC_DATABASE_URL"], row_factory=dict_row) as c:
        if not a.apply:
            print(json.dumps(plan(c, a.email), indent=2, default=str))
            print("\nNothing changed. Run again with --apply to delete.", file=sys.stderr)
            return 0
        with c.transaction():
            done = apply(c, a.email)
    storage = storage_from_env()
    left = remove_files(storage, done["files"]) if storage else done["files"]
    done["files_left_to_remove_by_hand"] = left
    print(json.dumps(done, indent=2, default=str))
    return 1 if left or done["by_hand"] else 0


if __name__ == "__main__":
    sys.exit(main())
