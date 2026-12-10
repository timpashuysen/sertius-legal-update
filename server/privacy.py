"""Personal data: export, erasure, retention, and the check that production never hangs on one superuser.

- export: everything the platform holds on one person, as JSON (right of access)
- erase: removes a person's personal data and access. The person row stays, anonymised, because
  review records and the change log point to it; identities, sessions and subscription are deleted,
  and their e-mail and IP addresses are removed from the sign-in log and the change log.
- cleanup: the retention rules in db/schema.sql (privacy_cleanup), run daily by the server
- access_health: how many superusers can sign in; fewer than two is a warning
"""
import json
from datetime import datetime, timezone

from psycopg.types.json import Jsonb


def _rows(con, sql, args=()):
    cur = con.execute(sql, args)
    cols = [c.name for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _plain(v):
    return json.loads(json.dumps(v, default=lambda x: x.hex() if isinstance(x, (bytes, memoryview)) else str(x)))


def export_person(pool, person_id):
    with pool.connection() as con:
        person = _rows(con, """select p.id, p.email::text as email, p.first_name, p.last_name, p.role, p.legal_reviewer,
                                      o.name as organisation, s.name as site, p.created_at, p.sign_in_revoked_at
                               from person p left join organisation o on o.id = p.organisation_id
                               left join site s on s.id = p.site_id where p.id = %s""", (person_id,))
        if not person:
            return None
        email = person[0]["email"]
        target = f"person:{person_id}"
        out = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "person": person[0],
            "sign_in_accounts": _rows(con, "select provider, subject, email_at_link::text as email_at_link, tenant_id, "
                                           "linked_at, last_used_at from person_identity where person_id = %s", (person_id,)),
            "sessions": _rows(con, "select provider, staff, created_at, expires_at, last_seen_at, ended_at, user_agent "
                                   "from auth_session where person_id = %s order by created_at desc", (person_id,)),
            "sign_in_log": _rows(con, "select at, provider, outcome, email::text as email, host(ip) as ip from login_event "
                                      "where person_id = %s or email = %s::citext order by at desc", (person_id, email)),
            "subscription": _rows(con, "select language, frequency, length, topics, levels, consent_contact, consent_text, "
                                       "requested_at, confirmed_at, unsubscribed_at from subscription where person_id = %s",
                                  (person_id,)),
            "deliveries": _rows(con, "select edition_id, sent_at from delivery where person_id = %s", (person_id,))
            if _has_col(con, "delivery", "sent_at") else [],
            "changes_about_this_person": _rows(con, "select e.at, a.email::text as by, e.action, e.detail from admin_event e "
                                                    "left join person a on a.id = e.person_id where e.target = %s "
                                                    "order by e.at desc", (target,)),
            "changes_made_by_this_person": _rows(con, "select at, action, target, detail from admin_event "
                                                      "where person_id = %s order by at desc", (person_id,)),
            "reviews_by_this_person": _rows(con, "select entry_id, action, at from review_event where person_id = %s "
                                                 "order by at desc", (person_id,)) if _has_col(con, "review_event", "at") else [],
        }
    return _plain(out)


def _has_col(con, table, col):
    return con.execute("select 1 from information_schema.columns where table_name = %s and column_name = %s",
                       (table, col)).fetchone() is not None


def erase_person(con, person_id):
    """Run inside the caller's transaction. Returns False if there is no such person."""
    row = con.execute("select email::text from person where id = %s for update", (person_id,)).fetchone()
    if not row:
        return False
    email = row[0]
    con.execute("delete from person_identity where person_id = %s", (person_id,))
    con.execute("delete from auth_session where person_id = %s", (person_id,))
    con.execute("delete from emergency_link where person_id = %s", (person_id,))
    con.execute("delete from subscription where person_id = %s", (person_id,))
    con.execute("update login_event set email = null, ip = null, detail = null where person_id = %s or email = %s::citext",
                (person_id, email))
    # the change log keeps what was done, not the address it was done for
    con.execute("update admin_event set detail = detail - 'email' - 'first_name' - 'last_name' "
                "where target = %s or detail->>'email' ilike %s", (f"person:{person_id}", email))
    con.execute("update person set email = %s, first_name = '', last_name = '', organisation_id = null, site_id = null, "
                "role = 'customer', legal_reviewer = false, sign_in_revoked_at = coalesce(sign_in_revoked_at, now()) "
                "where id = %s", (f"erased-{person_id}@erased.invalid", person_id))
    return True


def cleanup(pool):
    with pool.connection() as con:
        return con.execute("select privacy_cleanup()").fetchone()[0]


def access_health(pool):
    with pool.connection() as con:
        rows = _rows(con, """select p.id, p.email::text as email,
                                    (select max(last_used_at) from person_identity i where i.person_id = p.id) as last_sign_in
                             from person p where p.role = 'superuser' and p.sign_in_revoked_at is null order by p.email""")
    warnings = []
    if len(rows) == 0:
        warnings.append("no_superuser")
    elif len(rows) == 1:
        warnings.append("one_superuser")
    if rows and not any(r["last_sign_in"] for r in rows):
        warnings.append("superusers_never_signed_in")
    return _plain({"superusers": len(rows), "superuser_emails": [r["email"] for r in rows],
                   "ok": not warnings, "warnings": warnings})


def log_event(con, actor_id, action, target, detail):
    con.execute("insert into admin_event (person_id, action, target, detail) values (%s, %s, %s, %s)",
                (actor_id, action, target, Jsonb(detail)))
