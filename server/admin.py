"""User and customer management, and a person's own profile. JSON under /staff/api and /api.

Every change is written to admin_event (who, what, when), so the management of access is on record.
Rights come from server/roles.py:
- people: manage_users; giving or touching admin and superuser needs manage_admins
- organisations and sites: creating, renaming, the personalised switch: manage_customers;
  descriptions, profiles, topics and levels: edit_content (Sertius employees too)
- /api/me/profile: a customer sees its organisation and all its sites, a site user its own site
"""
import json
import os
import re

from psycopg.types.json import Jsonb
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from . import privacy, roles
from .auth import require_permission, require_person

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LEVELS = ("EU", "BE", "VL", "BRU", "WAL")
MAX_PROFILE = 20000
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def _bad(msg):
    raise HTTPException(400, msg)


async def _body(request):
    try:
        data = await request.json()
    except (ValueError, RecursionError):
        _bad("JSON expected")
    if not isinstance(data, dict):
        _bad("JSON object expected")
    return data


def _text(data, key, maxlen=200, required=False):
    v = data.get(key)
    if v is None:
        if required:
            _bad(f"{key} is required")
        return None
    if not isinstance(v, str) or len(v) > maxlen:
        _bad(f"{key}: text of at most {maxlen} characters")
    return v.strip()


def _int(data, key):
    v = data.get(key)
    if v is None:
        return None
    if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
        _bad(f"{key}: a positive whole number")
    return v


def _bool(data, key):
    v = data.get(key)
    if v is not None and not isinstance(v, bool):
        _bad(f"{key}: true or false")
    return v


def _list(data, key, allowed=None):
    v = data.get(key)
    if v is None:
        return None
    if not isinstance(v, list) or not all(isinstance(x, str) and len(x) < 60 for x in v) or len(v) > 50:
        _bad(f"{key}: a list of short texts")
    if allowed and any(x not in allowed for x in v):
        _bad(f"{key}: only {', '.join(allowed)}")
    return v


def _profile(data):
    v = data.get("profile")
    if not isinstance(v, dict) or len(json.dumps(v)) > MAX_PROFILE:
        _bad(f"profile: a JSON object of at most {MAX_PROFILE} characters")
    return Jsonb(v)


class Admin:
    def __init__(self, store):
        self.store = store

    # ------------------------------------------------------------------ database
    def q(self, sql, args=(), one=False):
        with self.store.pool.connection() as con:
            cur = con.execute(sql, args)
            if cur.description is None:
                return None
            cols = [c.name for c in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            return (rows[0] if rows else None) if one else rows

    def log(self, con, actor, action, target, detail):
        con.execute("insert into admin_event (person_id, action, target, detail) values (%s, %s, %s, %s)",
                    (actor["id"], action, target, Jsonb(detail)))

    # ------------------------------------------------------------------ people
    PEOPLE = """select p.id, p.email::text as email, p.first_name, p.last_name, p.role, p.organisation_id,
                       o.name as organisation, p.site_id, s.name as site, p.legal_reviewer,
                       p.sign_in_revoked_at, p.created_at,
                       (select max(last_used_at) from person_identity i where i.person_id = p.id) as last_sign_in,
                       (select array_agg(distinct provider) from person_identity i where i.person_id = p.id) as providers
                from person p left join organisation o on o.id = p.organisation_id left join site s on s.id = p.site_id """

    async def people(self, request):
        await require_permission(request, "manage_users")
        q = (request.query_params.get("q") or "").strip()[:100]
        org = request.query_params.get("organisation_id")
        where, args = ["true"], []
        if q:
            where.append("(p.email::text ilike %s or p.first_name ilike %s or p.last_name ilike %s)")
            args += [f"%{q}%"] * 3
        if org and org.isdigit():
            where.append("p.organisation_id = %s")
            args.append(int(org))
        rows = await run_in_threadpool(self.q, self.PEOPLE + "where " + " and ".join(where) + " order by p.email limit 500", args)
        return JSONResponse(_jsonable(rows))

    def _check_placement(self, role, organisation_id, site_id):
        if role == "site" and not site_id:
            _bad("a site user needs site_id")
        if role == "customer" and not organisation_id:
            _bad("a customer user needs organisation_id")
        if role in roles.STAFF and (organisation_id or site_id):
            _bad("Sertius roles do not belong to a customer")
        if site_id and not self.q("select 1 from site where id = %s", (site_id,), one=True):
            _bad("no such site")
        if organisation_id and not self.q("select 1 from organisation where id = %s", (organisation_id,), one=True):
            _bad("no such organisation")
        if site_id and organisation_id and not self.q(
                "select 1 from site where id = %s and organisation_id = %s", (site_id, organisation_id), one=True):
            _bad("the site belongs to another organisation")

    async def create_person(self, request):
        actor = await require_permission(request, "manage_users")
        d = await _body(request)
        email = (_text(d, "email", 254, required=True) or "").lower()
        if not EMAIL.match(email):
            _bad("email: not an e-mail address")
        role = _text(d, "role", 20, required=True)
        if not roles.can_assign(actor, role):
            raise HTTPException(403, f"you may not give the role {role}")
        org, site = _int(d, "organisation_id"), _int(d, "site_id")
        reviewer = bool(_bool(d, "legal_reviewer"))
        if reviewer and role not in roles.STAFF:
            _bad("only Sertius roles can review")
        first, last = _text(d, "first_name") or "", _text(d, "last_name") or ""

        def run():
            self._check_placement(role, org, site)
            with self.store.pool.connection() as con, con.transaction():
                row = con.execute(
                    "insert into person (email, first_name, last_name, role, organisation_id, site_id, legal_reviewer) "
                    "values (%s, %s, %s, %s, %s, %s, %s) on conflict (email) do nothing returning id",
                    (email, first, last, role, org, site, reviewer)).fetchone()
                if not row:
                    raise HTTPException(409, "this e-mail address already has an account")
                self.log(con, actor, "person.create", f"person:{row[0]}",
                         {"email": email, "role": role, "organisation_id": org, "site_id": site, "legal_reviewer": reviewer})
            return self.q(self.PEOPLE + "where p.id = %s", (row[0],), one=True)
        return JSONResponse(_jsonable(await run_in_threadpool(run)), status_code=201)

    async def update_person(self, request):
        actor = await require_permission(request, "manage_users")
        pid = int(request.path_params["id"])
        d = await _body(request)
        unknown = set(d) - {"role", "organisation_id", "site_id", "legal_reviewer", "revoked", "first_name", "last_name"}
        if unknown:
            _bad("unknown fields: " + ", ".join(sorted(unknown)))

        def run():
            target = self.q("select id, role, organisation_id, site_id, legal_reviewer, sign_in_revoked_at "
                            "from person where id = %s", (pid,), one=True)
            if not target:
                raise HTTPException(404, "no such person")
            if not roles.can_manage_person(actor, target):
                raise HTTPException(403, "you may not change this person")
            role = _text(d, "role", 20) or target["role"]
            if role != target["role"] and not roles.can_assign(actor, role):
                raise HTTPException(403, f"you may not give the role {role}")
            org = d["organisation_id"] if "organisation_id" in d else target["organisation_id"]
            site = d["site_id"] if "site_id" in d else target["site_id"]
            if role in roles.STAFF:
                org = site = None
            if role == "customer":
                site = None
            org, site = _int({"o": org}, "o"), _int({"s": site}, "s")
            if role == "site" and site:
                org = self.q("select organisation_id from site where id = %s", (site,), one=True)
                org = org["organisation_id"] if org else None
            self._check_placement(role, org, site)
            reviewer = _bool(d, "legal_reviewer")
            reviewer = target["legal_reviewer"] if reviewer is None else reviewer
            if role not in roles.STAFF:
                reviewer = False
            revoked = _bool(d, "revoked")
            with self.store.pool.connection() as con, con.transaction():
                if target["role"] == "superuser" and (role != "superuser" or revoked):
                    con.execute("select id from person where role = 'superuser' for update")  # one such change at a time
                    n = con.execute("select count(*) from person where role = 'superuser' and sign_in_revoked_at is null "
                                    "and id <> %s", (pid,)).fetchone()[0]
                    if n == 0:
                        raise HTTPException(409, "this is the last superuser")
                con.execute("update person set role = %s, organisation_id = %s, site_id = %s, legal_reviewer = %s, "
                            "first_name = coalesce(%s, first_name), last_name = coalesce(%s, last_name) where id = %s",
                            (role, org, site, reviewer, _text(d, "first_name"), _text(d, "last_name"), pid))
                if revoked is True:
                    con.execute("update person set sign_in_revoked_at = coalesce(sign_in_revoked_at, now()) where id = %s", (pid,))
                if revoked is False:
                    con.execute("update person set sign_in_revoked_at = null where id = %s", (pid,))
                if revoked is True or role != target["role"]:
                    # rights changed: close open sessions so nobody keeps old rights
                    con.execute("update auth_session set ended_at = now() where person_id = %s and ended_at is null", (pid,))
                self.log(con, actor, "person.update", f"person:{pid}", d)
            return self.q(self.PEOPLE + "where p.id = %s", (pid,), one=True)
        return JSONResponse(_jsonable(await run_in_threadpool(run)))

    # ------------------------------------------------------------------ organisations and sites
    ORG_FIELDS_STRUCT = {"name", "kind", "personalised"}
    ORG_FIELDS_CONTENT = {"description", "sector", "topics", "levels", "profile"}
    SITE_FIELDS_STRUCT = {"name", "status"}
    SITE_FIELDS_CONTENT = {"address", "municipality", "level", "description", "profile"}

    def _org_values(self, d):
        out = {}
        if "name" in d:
            out["name"] = _text(d, "name", 200, required=True)
            if not out["name"]:
                _bad("name is required")
        if "kind" in d:
            out["kind"] = _text(d, "kind", 20)
            if out["kind"] not in ("client", "prospect", "sertius"):
                _bad("kind: client, prospect or sertius")
        if "personalised" in d:
            out["personalised"] = _bool(d, "personalised")
        for k in ("description",):
            if k in d:
                out[k] = _text(d, k, 10000)
        if "sector" in d:
            out["sector"] = _text(d, "sector", 200)
        if "topics" in d:
            out["topics"] = _list(d, "topics")
        if "levels" in d:
            out["levels"] = _list(d, "levels", LEVELS)
        if "profile" in d:
            out["profile"] = _profile(d)
        return out

    def _site_values(self, d):
        out = {}
        if "name" in d:
            out["name"] = _text(d, "name", 200, required=True)
            if not out["name"]:
                _bad("name is required")
        if "status" in d:
            out["status"] = _text(d, "status", 20)
            if out["status"] not in ("active", "closing", "closed"):
                _bad("status: active, closing or closed")
        for k, n in (("address", 500), ("municipality", 200), ("description", 10000)):
            if k in d:
                out[k] = _text(d, k, n)
        if "level" in d:
            out["level"] = _text(d, "level", 5)
            if out["level"] not in ("VL", "BRU", "WAL", None):
                _bad("level: VL, BRU, WAL or null")
        if "profile" in d:
            out["profile"] = _profile(d)
        return out

    async def _require_fields(self, request, d, struct, content):
        unknown = set(d) - struct - content
        if unknown:
            _bad("unknown fields: " + ", ".join(sorted(unknown)))
        if set(d) & struct:
            return await require_permission(request, "manage_customers")
        return await require_permission(request, "edit_content")

    ORGS = """select o.id, o.name, o.kind, o.personalised, o.sector, o.description, o.topics, o.levels, o.profile,
                     o.described_at, o.created_at,
                     coalesce((select json_agg(json_build_object('id', s.id, 'name', s.name, 'municipality', s.municipality,
                        'level', s.level, 'status', s.status, 'address', s.address, 'description', s.description,
                        'profile', s.profile) order by s.name) from site s where s.organisation_id = o.id), '[]') as sites,
                     (select count(*) from person p where p.organisation_id = o.id) as people
              from organisation o """

    async def organisations(self, request):
        await require_permission(request, "read_all_customers")
        rows = await run_in_threadpool(self.q, self.ORGS + "order by o.name")
        return JSONResponse(_jsonable(rows))

    async def create_organisation(self, request):
        actor = await require_permission(request, "manage_customers")
        d = await _body(request)
        await self._require_fields(request, d, self.ORG_FIELDS_STRUCT, self.ORG_FIELDS_CONTENT)
        v = self._org_values(d)
        if not v.get("name"):
            _bad("name is required")

        def run():
            cols = list(v)
            with self.store.pool.connection() as con, con.transaction():
                if con.execute("select 1 from organisation where lower(name) = lower(%s)", (v["name"],)).fetchone():
                    raise HTTPException(409, "an organisation with this name exists")
                oid = con.execute(f"insert into organisation ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) "
                                  "returning id", [v[c] for c in cols]).fetchone()[0]
                self.log(con, actor, "organisation.create", f"organisation:{oid}", _loggable(d))
            return self.q(self.ORGS + "where o.id = %s", (oid,), one=True)
        return JSONResponse(_jsonable(await run_in_threadpool(run)), status_code=201)

    async def update_organisation(self, request):
        oid = int(request.path_params["id"])
        d = await _body(request)
        actor = await self._require_fields(request, d, self.ORG_FIELDS_STRUCT, self.ORG_FIELDS_CONTENT)
        v = self._org_values(d)
        if not v:
            _bad("nothing to change")

        def run():
            sets = ", ".join(f"{c} = %s" for c in v)
            if {"description", "profile", "sector"} & set(v):
                sets += ", described_at = now()"
            with self.store.pool.connection() as con, con.transaction():
                if not con.execute(f"update organisation set {sets} where id = %s returning id", [*v.values(), oid]).fetchone():
                    raise HTTPException(404, "no such organisation")
                self.log(con, actor, "organisation.update", f"organisation:{oid}", _loggable(d))
            return self.q(self.ORGS + "where o.id = %s", (oid,), one=True)
        return JSONResponse(_jsonable(await run_in_threadpool(run)))

    async def create_site(self, request):
        actor = await require_permission(request, "manage_customers")
        oid = int(request.path_params["id"])
        d = await _body(request)
        await self._require_fields(request, d, self.SITE_FIELDS_STRUCT, self.SITE_FIELDS_CONTENT)
        v = self._site_values(d)
        if not v.get("name"):
            _bad("name is required")

        def run():
            cols = ["organisation_id"] + list(v)
            with self.store.pool.connection() as con, con.transaction():
                if not con.execute("select 1 from organisation where id = %s", (oid,)).fetchone():
                    raise HTTPException(404, "no such organisation")
                if con.execute("select 1 from site where organisation_id = %s and name = %s", (oid, v["name"])).fetchone():
                    raise HTTPException(409, "this organisation already has a site with this name")
                sid = con.execute(f"insert into site ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) returning id",
                                  [oid, *v.values()]).fetchone()[0]
                self.log(con, actor, "site.create", f"site:{sid}", _loggable(d))
            return self.q("select * from site where id = %s", (sid,), one=True)
        return JSONResponse(_jsonable(await run_in_threadpool(run)), status_code=201)

    async def update_site(self, request):
        sid = int(request.path_params["id"])
        d = await _body(request)
        actor = await self._require_fields(request, d, self.SITE_FIELDS_STRUCT, self.SITE_FIELDS_CONTENT)
        v = self._site_values(d)
        if not v:
            _bad("nothing to change")

        def run():
            sets = ", ".join(f"{c} = %s" for c in v)
            if {"description", "profile"} & set(v):
                sets += ", described_at = now()"
            with self.store.pool.connection() as con, con.transaction():
                if not con.execute(f"update site set {sets} where id = %s returning id", [*v.values(), sid]).fetchone():
                    raise HTTPException(404, "no such site")
                self.log(con, actor, "site.update", f"site:{sid}", _loggable(d))
            return self.q("select * from site where id = %s", (sid,), one=True)
        return JSONResponse(_jsonable(await run_in_threadpool(run)))

    async def events(self, request):
        await require_permission(request, "manage_users")
        rows = await run_in_threadpool(self.q, """
            select e.at, p.email::text as by, e.action, e.target, e.detail from admin_event e
            left join person p on p.id = e.person_id order by e.at desc limit 200""")
        return JSONResponse(_jsonable(rows))

    # ------------------------------------------------------------------ personal data
    def _target_for(self, actor, pid):
        target = self.q("select id, role, email::text as email from person where id = %s", (pid,), one=True)
        if not target:
            raise HTTPException(404, "no such person")
        if not roles.can_manage_person(actor, target):
            raise HTTPException(403, "you may not handle this person's data")
        return target

    async def export_person(self, request):
        actor = await require_permission(request, "manage_users")
        pid = int(request.path_params["id"])

        def run():
            self._target_for(actor, pid)
            data = privacy.export_person(self.store.pool, pid)
            with self.store.pool.connection() as con:
                self.log(con, actor, "person.export", f"person:{pid}", {})
            return data
        data = await run_in_threadpool(run)
        return JSONResponse(data, headers={"Cache-Control": "no-store",
                                           "Content-Disposition": f'attachment; filename="person-{pid}.json"'})

    async def erase_person(self, request):
        actor = await require_permission(request, "manage_users")
        pid = int(request.path_params["id"])
        d = await _body(request)

        def run():
            target = self._target_for(actor, pid)
            if str(d.get("confirm_email", "")).strip().lower() != target["email"].lower():
                _bad("confirm_email must repeat the person's e-mail address")
            with self.store.pool.connection() as con, con.transaction():
                if target["role"] == "superuser":
                    con.execute("select id from person where role = 'superuser' for update")
                    n = con.execute("select count(*) from person where role = 'superuser' and sign_in_revoked_at is null "
                                    "and id <> %s", (pid,)).fetchone()[0]
                    if n == 0:
                        raise HTTPException(409, "this is the last superuser")
                privacy.erase_person(con, pid)
                self.log(con, actor, "person.erase", f"person:{pid}", {})
            return {"erased": pid}
        return JSONResponse(await run_in_threadpool(run))

    async def access_health(self, request):
        await require_permission(request, "read_all_customers")
        return JSONResponse(await run_in_threadpool(privacy.access_health, self.store.pool),
                            headers={"Cache-Control": "no-store"})

    async def my_export(self, request):
        person = await require_person(request)

        def run():
            data = privacy.export_person(self.store.pool, person["id"])
            with self.store.pool.connection() as con:
                self.log(con, person, "person.export", f"person:{person['id']}", {"by": "self"})
            return data
        return JSONResponse(await run_in_threadpool(run), headers={
            "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="my-data.json"'})

    # ------------------------------------------------------------------ a person's own profile
    async def my_profile(self, request):
        person = await require_person(request)
        role = person.get("effective_role")
        out = {"role": role, "permissions": person["permissions"], "personalised": False,
               "organisation": None, "sites": []}
        if role not in ("customer", "site") or not person.get("organisation_id"):
            return JSONResponse(out, headers={"Cache-Control": "no-store"})

        def run():
            org = self.q("select id, name, personalised, sector, description, topics, levels, profile "
                         "from organisation where id = %s", (person["organisation_id"],), one=True)
            sites = self.q("select id, organisation_id, name, municipality, level, status, description, profile "
                           "from site where organisation_id = %s order by name", (person["organisation_id"],))
            return org, sites
        org, sites = await run_in_threadpool(run)
        if not org:
            return JSONResponse(out, headers={"Cache-Control": "no-store"})
        out["personalised"] = "read_personalisation" in person["permissions"]
        out["organisation"] = {"id": org["id"], "name": org["name"]}
        if out["personalised"]:
            if role == "customer":    # a site user sees its own site's personalisation, not the organisation's
                out["organisation"] = org
            out["sites"] = [s for s in sites if roles.can_see_site(person, s["id"], s["organisation_id"])]
        return JSONResponse(_jsonable(out), headers={"Cache-Control": "no-store"})

    # ------------------------------------------------------------------ the management page itself
    async def page(self, request):
        await require_permission(request, "read_all_customers")
        return FileResponse(os.path.join(STATIC, "admin.html"), media_type="text/html; charset=utf-8",
                            headers={"Cache-Control": "no-store"})

    async def page_script(self, request):
        await require_permission(request, "read_all_customers")
        return FileResponse(os.path.join(STATIC, "admin.js"), media_type="text/javascript; charset=utf-8",
                            headers={"Cache-Control": "no-store"})

    def routes(self):
        return [
            Route("/staff/admin/", self.page, methods=["GET"]),
            Route("/staff/admin/admin.js", self.page_script, methods=["GET"]),
            Route("/staff/api/people", self.people, methods=["GET"]),
            Route("/staff/api/people", self.create_person, methods=["POST"]),
            Route("/staff/api/people/{id:int}", self.update_person, methods=["PATCH"]),
            Route("/staff/api/organisations", self.organisations, methods=["GET"]),
            Route("/staff/api/organisations", self.create_organisation, methods=["POST"]),
            Route("/staff/api/organisations/{id:int}", self.update_organisation, methods=["PATCH"]),
            Route("/staff/api/organisations/{id:int}/sites", self.create_site, methods=["POST"]),
            Route("/staff/api/sites/{id:int}", self.update_site, methods=["PATCH"]),
            Route("/staff/api/events", self.events, methods=["GET"]),
            Route("/staff/api/people/{id:int}/export", self.export_person, methods=["GET"]),
            Route("/staff/api/people/{id:int}/erase", self.erase_person, methods=["POST"]),
            Route("/staff/api/access-health", self.access_health, methods=["GET"]),
            Route("/api/me/export", self.my_export, methods=["GET"]),
            Route("/api/me/profile", self.my_profile, methods=["GET"]),
        ]


def _loggable(d):
    return {k: v for k, v in d.items()}


def _jsonable(v):
    return json.loads(json.dumps(v, default=str))
