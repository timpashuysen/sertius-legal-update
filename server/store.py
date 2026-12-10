"""Where people, their sign-in identities, sessions and the sign-in log are kept.

PgStore is the real one (tables in db/schema.sql). MemoryStore has the same behaviour for tests and
for local work without a database.
"""
import itertools
import json
import threading
from datetime import datetime, timezone

PERSON_SELECT = (
    "select p.id, p.email::text, p.first_name, p.last_name, p.role, coalesce(p.organisation_id, s.organisation_id), "
    "p.site_id, p.sign_in_revoked_at, p.legal_reviewer, coalesce(o.personalised, false) "
    "from person p left join site s on s.id = p.site_id "
    "left join organisation o on o.id = coalesce(p.organisation_id, s.organisation_id) ")
PERSON_KEYS = ("id", "email", "first_name", "last_name", "role", "organisation_id", "site_id", "sign_in_revoked_at",
               "legal_reviewer", "personalised")


def _person(row):
    if not row:
        return None
    return dict(zip(PERSON_KEYS, row))


def now():
    return datetime.now(timezone.utc)


class PgStore:
    def __init__(self, url):
        from psycopg_pool import ConnectionPool
        self.pool = ConnectionPool(url, min_size=1, max_size=8, open=True, kwargs={"autocommit": True})

    def _one(self, sql, args=()):
        with self.pool.connection() as con:
            return con.execute(sql, args).fetchone()

    def _run(self, sql, args=()):
        with self.pool.connection() as con:
            con.execute(sql, args)

    def person_by_identity(self, provider, subject):
        return _person(self._one(
            PERSON_SELECT + "where p.id = (select person_id from person_identity where provider = %s and subject = %s)",
            (provider, subject)))

    def person_by_email(self, email):
        return _person(self._one(PERSON_SELECT + "where p.email = %s::citext", (email,)))

    def person_by_id(self, person_id):
        return _person(self._one(PERSON_SELECT + "where p.id = %s", (person_id,)))

    def set_role(self, person_id, role):
        self._run("update person set role = %s where id = %s", (role, person_id))

    def create_person(self, email, first_name, last_name, role):
        self._run(
            "insert into person (email, first_name, last_name, role) values (%s, %s, %s, %s) "
            "on conflict (email) do nothing", (email, first_name, last_name, role))
        return self.person_by_email(email)

    def fill_name(self, person_id, first_name, last_name):
        self._run("update person set first_name = %s, last_name = %s "
                  "where id = %s and first_name = '' and last_name = ''", (first_name, last_name, person_id))

    def has_identity(self, person_id):
        return self._one("select 1 from person_identity where person_id = %s limit 1", (person_id,)) is not None

    def link_identity(self, provider, subject, person_id, email, tenant_id):
        self._run(
            "insert into person_identity (provider, subject, person_id, email_at_link, tenant_id) "
            "values (%s, %s, %s, %s, %s) on conflict (provider, subject) do nothing",
            (provider, subject, person_id, email or None, tenant_id or None))

    def touch_identity(self, provider, subject):
        self._run("update person_identity set last_used_at = now() where provider = %s and subject = %s",
                  (provider, subject))

    def create_session(self, token_hash, person_id, provider, staff, expires_at, user_agent):
        self._run(
            "insert into auth_session (token_hash, person_id, provider, staff, expires_at, user_agent) "
            "values (%s, %s, %s, %s, %s, %s)",
            (token_hash, person_id, provider, staff, expires_at, (user_agent or "")[:300]))

    def get_session(self, token_hash):
        row = self._one(
            "update auth_session set last_seen_at = now() "
            "where token_hash = %s and ended_at is null and expires_at > now() "
            "returning person_id, provider, staff", (token_hash,))
        if not row:
            return None
        p = self.person_by_id(row[0])
        if not p or p["sign_in_revoked_at"]:
            return None
        p["provider"], p["staff_session"] = row[1], row[2]
        return p

    def end_session(self, token_hash):
        self._run("update auth_session set ended_at = now() where token_hash = %s and ended_at is null", (token_hash,))

    def use_emergency_link(self, token_hash):
        """Spend a one-time emergency link. Returns the person id, or None."""
        row = self._one("update emergency_link set used_at = now() where token_hash = %s and used_at is null "
                        "and expires_at > now() returning person_id, reason", (token_hash,))
        return row

    def emergency_event(self, person_id, reason):
        self._run("insert into admin_event (person_id, action, target, detail) values (%s, 'emergency.sign_in', %s, %s)",
                  (person_id, f"person:{person_id}", json.dumps({"reason": reason})))

    def log(self, provider, outcome, person_id=None, email=None, detail="", ip=None):
        self._run(
            "insert into login_event (provider, outcome, person_id, email, detail, ip) values (%s, %s, %s, %s, %s, %s)",
            (provider, outcome, person_id, email or None, (detail or "")[:500], ip))


class MemoryStore:
    def __init__(self):
        self.people, self.identities, self.sessions, self.events = {}, {}, {}, []
        self.ids = itertools.count(1)
        self.lock = threading.Lock()

    def add_person(self, email, role="customer", first_name="", last_name="", **extra):
        pid = next(self.ids)
        self.people[pid] = {"id": pid, "email": email, "first_name": first_name, "last_name": last_name,
                            "role": role, "organisation_id": None, "site_id": None, "sign_in_revoked_at": None,
                            "legal_reviewer": False, "personalised": False}
        self.people[pid].update(extra)
        return dict(self.people[pid])

    def person_by_id(self, person_id):
        p = self.people.get(person_id)
        return dict(p) if p else None

    def set_role(self, person_id, role):
        self.people[person_id]["role"] = role

    def person_by_identity(self, provider, subject):
        pid = self.identities.get((provider, subject))
        return dict(self.people[pid]) if pid else None

    def person_by_email(self, email):
        for p in self.people.values():
            if p["email"].lower() == (email or "").lower():
                return dict(p)
        return None

    def create_person(self, email, first_name, last_name, role):
        with self.lock:
            return self.person_by_email(email) or self.add_person(email, role, first_name, last_name)

    def fill_name(self, person_id, first_name, last_name):
        p = self.people[person_id]
        if not p["first_name"] and not p["last_name"]:
            p["first_name"], p["last_name"] = first_name, last_name

    def has_identity(self, person_id):
        return person_id in self.identities.values()

    def link_identity(self, provider, subject, person_id, email, tenant_id):
        self.identities.setdefault((provider, subject), person_id)

    def touch_identity(self, provider, subject):
        pass

    def create_session(self, token_hash, person_id, provider, staff, expires_at, user_agent):
        self.sessions[token_hash] = {"person_id": person_id, "provider": provider, "staff": staff,
                                     "expires_at": expires_at, "ended_at": None}

    def get_session(self, token_hash):
        s = self.sessions.get(token_hash)
        if not s or s["ended_at"] or s["expires_at"] <= now():
            return None
        p = dict(self.people[s["person_id"]])
        if p["sign_in_revoked_at"]:
            return None
        p["provider"], p["staff_session"] = s["provider"], s["staff"]
        return p

    def end_session(self, token_hash):
        if token_hash in self.sessions:
            self.sessions[token_hash]["ended_at"] = now()

    def use_emergency_link(self, token_hash):
        return None

    def emergency_event(self, person_id, reason):
        pass

    def log(self, provider, outcome, person_id=None, email=None, detail="", ip=None):
        self.events.append({"provider": provider, "outcome": outcome, "person_id": person_id,
                            "email": email, "detail": detail, "ip": ip})
