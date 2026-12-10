"""Emergency access, run on the host with the production DATABASE_URL. See server/EMERGENCY.md.

    python -m server.emergency status
    python -m server.emergency grant-superuser someone@sertius.be --reason "..."
    python -m server.emergency link someone@sertius.be --reason "..." [--minutes 15]
    python -m server.emergency end-sessions someone@sertius.be | --all
    python -m server.emergency cleanup

Every action is written to admin_event with action emergency.*. Being able to run this is the gate:
only people with access to the host and its secrets can.
"""
import argparse
import hashlib
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

import psycopg


def log(con, action, target, detail):
    con.execute("insert into admin_event (person_id, action, target, detail) values (null, %s, %s, %s)",
                (action, target, json.dumps(detail)))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m server.emergency")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("cleanup")
    g = sub.add_parser("grant-superuser")
    g.add_argument("email")
    g.add_argument("--reason", required=True)
    link = sub.add_parser("link")
    link.add_argument("email")
    link.add_argument("--reason", required=True)
    link.add_argument("--minutes", type=int, default=15)
    e = sub.add_parser("end-sessions")
    e.add_argument("email", nargs="?")
    e.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)

    url = os.environ.get("DATABASE_URL") or sys.exit("DATABASE_URL is not set")
    operator = os.environ.get("USER") or os.environ.get("USERNAME") or "unknown"
    with psycopg.connect(url) as con:
        if a.cmd == "status":
            rows = con.execute("select email::text, sign_in_revoked_at is null from person where role = 'superuser' "
                               "order by email").fetchall()
            print(f"superusers: {sum(1 for r in rows if r[1])} active")
            for email, active in rows:
                print(f"  {email}{'' if active else '  (access withdrawn)'}")
            n = con.execute("select count(*) from auth_session where ended_at is null and expires_at > now()").fetchone()[0]
            print(f"open sessions: {n}")
            if sum(1 for r in rows if r[1]) < 2:
                print("WARNING: fewer than two superusers. Production should never depend on one person.")
            return 0

        if a.cmd == "cleanup":
            print(con.execute("select privacy_cleanup()").fetchone()[0])
            return 0

        if a.cmd == "grant-superuser":
            email = a.email.strip().lower()
            row = con.execute("select id from person where email = %s::citext", (email,)).fetchone()
            if row:
                pid = row[0]
                con.execute("update person set role = 'superuser', organisation_id = null, site_id = null, "
                            "sign_in_revoked_at = null where id = %s", (pid,))
            else:
                pid = con.execute("insert into person (email, role) values (%s, 'superuser') returning id", (email,)).fetchone()[0]
            log(con, "emergency.grant_superuser", f"person:{pid}", {"email": email, "reason": a.reason, "operator": operator})
            print(f"{email} is superuser. They sign in with Microsoft from Sertius' tenant as usual,")
            print("or, if that is out, with a link: python -m server.emergency link", email, '--reason "..."')
            return 0

        if a.cmd == "link":
            email = a.email.strip().lower()
            row = con.execute("select id, role, sign_in_revoked_at from person where email = %s::citext", (email,)).fetchone()
            if not row or row[1] != "superuser" or row[2]:
                sys.exit(f"{email} is not an active superuser (grant-superuser first)")
            minutes = max(1, min(a.minutes, 60))
            token = secrets.token_urlsafe(32)
            con.execute("insert into emergency_link (token_hash, person_id, expires_at, reason) values (%s, %s, %s, %s)",
                        (hashlib.sha256(token.encode()).digest(), row[0],
                         datetime.now(timezone.utc) + timedelta(minutes=minutes), a.reason))
            log(con, "emergency.link", f"person:{row[0]}", {"reason": a.reason, "minutes": minutes, "operator": operator})
            base = (os.environ.get("SX_PUBLIC_URL") or "https://<the site>").rstrip("/")
            print(f"One-time link, valid {minutes} minutes, one hour of superuser access:")
            print(f"{base}/auth/emergency/{token}")
            print("Give it to that person only, by phone or in person; it is not stored and cannot be shown again.")
            return 0

        if a.cmd == "end-sessions":
            if a.all:
                n = con.execute("update auth_session set ended_at = now() where ended_at is null").rowcount
                log(con, "emergency.end_sessions", "all", {"sessions": n, "operator": operator})
            elif a.email:
                n = con.execute("update auth_session s set ended_at = now() from person p where p.id = s.person_id "
                                "and p.email = %s::citext and s.ended_at is null", (a.email,)).rowcount
                log(con, "emergency.end_sessions", f"email:{a.email.lower()}", {"sessions": n, "operator": operator})
            else:
                sys.exit("give an e-mail address or --all")
            print(f"{n} session(s) ended")
            return 0


if __name__ == "__main__":
    sys.exit(main())
