"""Tests of user and customer management and the own-profile view. Needs PostgreSQL:

    SX_TEST_DATABASE_URL=postgresql://... python -m unittest server.test_admin

Loads db/schema.sql into that database and removes its own rows afterwards.
"""
import hashlib
import os
import re
import secrets
import tempfile
import unittest
from datetime import timedelta

from starlette.testclient import TestClient

from server.app import create_app
from server.config import Settings
from server.store import now

PG = os.environ.get("SX_TEST_DATABASE_URL")
URL = "https://testserver"
TAG = "@admintest.example"


@unittest.skipUnless(PG, "set SX_TEST_DATABASE_URL")
class AdminApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        with open(os.path.join(os.path.dirname(__file__), "..", "db", "schema.sql")) as f:
            schema = f.read()
        with psycopg.connect(PG, autocommit=True) as con:
            con.execute(schema)
        from server.store import PgStore
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store = PgStore(PG)
        s = Settings(env="production", public_url=URL, secret=b"s" * 40, database_url=PG, site_dir=cls.tmp.name)
        cls.app = create_app(s, cls.store)

    @classmethod
    def tearDownClass(cls):
        cls.store.pool.close()
        cls.tmp.cleanup()

    def setUp(self):
        self.cleanup()
        self.org = self.sql1("insert into organisation (name) values ('AdminTest Chem') returning id")
        self.org2 = self.sql1("insert into organisation (name, personalised) values ('AdminTest Readonly', false) returning id")
        self.site = self.sql1("insert into site (organisation_id, name, profile) values (%s, 'Zwijndrecht', '{\"permits\": [\"VLAREM klasse 1\"]}') returning id", (self.org,))
        self.site2 = self.sql1("insert into site (organisation_id, name) values (%s, 'Antwerpen') returning id", (self.org,))

    def tearDown(self):
        self.cleanup()

    def cleanup(self):
        self.sql(f"delete from admin_event where person_id in (select id from person where email like '%%{TAG}')")
        self.sql(f"delete from person where email like '%%{TAG}'")
        self.sql("delete from organisation where name like 'AdminTest%%'")

    def sql(self, q, args=()):
        with self.store.pool.connection() as con:
            con.execute(q, args)

    def sql1(self, q, args=()):
        with self.store.pool.connection() as con:
            return con.execute(q, args).fetchone()[0]

    def as_(self, role, staff=None, **kw):
        """A client signed in as a new person with this role."""
        email = f"{role}-{secrets.token_hex(3)}{TAG}"
        cols = {"email": email, "role": role, **kw}
        pid = self.sql1(f"insert into person ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) returning id",
                        list(cols.values()))
        token = secrets.token_urlsafe(32)
        staff = role in ("superuser", "admin", "sertius") if staff is None else staff
        self.store.create_session(hashlib.sha256(token.encode()).digest(), pid, "microsoft", staff,
                                  now() + timedelta(hours=1), "test")
        c = TestClient(self.app, base_url=URL, follow_redirects=False, headers={"origin": URL})
        c.cookies.set("__Host-sx_session", token, domain="testserver.local", path="/")
        c.person_id = pid
        return c

    # ---------------------------------------------------------------- people
    def test_who_may_list_people(self):
        self.assertEqual(self.as_("admin").get("/staff/api/people").status_code, 200)
        self.assertEqual(self.as_("superuser").get("/staff/api/people").status_code, 200)
        for role, kw in (("sertius", {}), ("customer", {"organisation_id": self.org})):
            self.assertEqual(self.as_(role, **kw).get("/staff/api/people").status_code, 403, role)
        self.assertEqual(self.as_("admin", staff=False).get("/staff/api/people").status_code, 403)

    def test_admin_invites_customer_and_site_users(self):
        a = self.as_("admin")
        r = a.post("/staff/api/people", json={"email": f"An{TAG}", "role": "customer", "organisation_id": self.org})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["email"], f"an{TAG}")
        r = a.post("/staff/api/people", json={"email": f"site{TAG}", "role": "site", "site_id": self.site})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["organisation_id"], self.org)  # set from the site
        self.assertEqual(a.post("/staff/api/people", json={"email": f"an{TAG}", "role": "customer",
                                                           "organisation_id": self.org}).status_code, 409)
        self.assertEqual(a.post("/staff/api/people", json={"email": f"x{TAG}", "role": "site"}).status_code, 400)
        self.assertEqual(a.post("/staff/api/people", json={"email": f"x{TAG}", "role": "site", "site_id": self.site,
                                                           "organisation_id": self.org2}).status_code, 400)
        self.assertEqual(a.post("/staff/api/people", json={"email": "not-an-address", "role": "customer",
                                                           "organisation_id": self.org}).status_code, 400)
        events = a.get("/staff/api/events").json()
        self.assertTrue(any(e["action"] == "person.create" and e["detail"]["email"] == f"an{TAG}" for e in events))

    def test_admin_cannot_make_admins_superuser_can(self):
        a = self.as_("admin")
        self.assertEqual(a.post("/staff/api/people", json={"email": f"x{TAG}", "role": "admin"}).status_code, 403)
        self.assertEqual(a.post("/staff/api/people", json={"email": f"x{TAG}", "role": "superuser"}).status_code, 403)
        s = self.as_("superuser")
        self.assertEqual(s.post("/staff/api/people", json={"email": f"x{TAG}", "role": "admin"}).status_code, 201)

    def test_admin_cannot_touch_admins_or_self(self):
        a = self.as_("admin")
        other = self.as_("admin")
        self.assertEqual(a.patch(f"/staff/api/people/{other.person_id}", json={"revoked": True}).status_code, 403)
        self.assertEqual(a.patch(f"/staff/api/people/{a.person_id}", json={"role": "superuser"}).status_code, 403)

    def test_promoting_customer_to_admin_needs_superuser(self):
        c = self.as_("customer", organisation_id=self.org)
        a = self.as_("admin")
        self.assertEqual(a.patch(f"/staff/api/people/{c.person_id}", json={"role": "admin"}).status_code, 403)
        s = self.as_("superuser")
        r = s.patch(f"/staff/api/people/{c.person_id}", json={"role": "admin"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()["organisation_id"])

    def test_revoking_ends_sessions(self):
        c = self.as_("customer", organisation_id=self.org)
        self.assertTrue(c.get("/auth/me").json()["signed_in"])
        r = self.as_("admin").patch(f"/staff/api/people/{c.person_id}", json={"revoked": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(c.get("/auth/me").json()["signed_in"])

    def test_role_change_ends_sessions(self):
        c = self.as_("sertius")
        self.assertTrue(c.get("/auth/me").json()["is_staff"])
        self.as_("admin").patch(f"/staff/api/people/{c.person_id}", json={"role": "customer", "organisation_id": self.org})
        self.assertFalse(c.get("/auth/me").json()["signed_in"])

    def test_superuser_cannot_remove_self(self):
        s1, s2 = self.as_("superuser"), self.as_("superuser")
        self.assertEqual(s1.patch(f"/staff/api/people/{s1.person_id}", json={"revoked": True}).status_code, 403)
        self.assertEqual(s1.patch(f"/staff/api/people/{s2.person_id}", json={"role": "admin"}).status_code, 200)

    def test_cross_site_post_refused(self):
        a = self.as_("admin")
        r = a.post("/staff/api/people", json={"email": f"x{TAG}", "role": "customer", "organisation_id": self.org},
                   headers={"origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    # ---------------------------------------------------------------- customers and sites
    def test_customer_structure_is_for_admins(self):
        se = self.as_("sertius")
        self.assertEqual(se.get("/staff/api/organisations").status_code, 200)
        self.assertEqual(se.post("/staff/api/organisations", json={"name": "AdminTest New"}).status_code, 403)
        self.assertEqual(se.patch(f"/staff/api/organisations/{self.org}", json={"personalised": False}).status_code, 403)
        r = se.patch(f"/staff/api/organisations/{self.org}", json={"description": "Makes adhesives.", "profile": {"nace": ["20.52"]}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["profile"], {"nace": ["20.52"]})
        self.assertEqual(se.patch(f"/staff/api/sites/{self.site}", json={"description": "Seveso upper tier"}).status_code, 200)
        self.assertEqual(se.patch(f"/staff/api/sites/{self.site}", json={"name": "Renamed"}).status_code, 403)
        a = self.as_("admin")
        r = a.post("/staff/api/organisations", json={"name": "AdminTest New", "personalised": False, "levels": ["VL"]})
        self.assertEqual(r.status_code, 201, r.text)
        new = r.json()["id"]
        r = a.post(f"/staff/api/organisations/{new}/sites", json={"name": "Gent", "level": "VL"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(a.post("/staff/api/organisations", json={"name": "admintest new"}).status_code, 409)
        self.assertEqual(a.patch(f"/staff/api/organisations/{new}", json={"levels": ["XX"]}).status_code, 400)
        self.assertEqual(a.patch(f"/staff/api/organisations/{new}", json={"evil": 1}).status_code, 400)

    def test_customers_cannot_use_staff_api(self):
        c = self.as_("customer", organisation_id=self.org)
        self.assertEqual(c.get("/staff/api/organisations").status_code, 403)
        self.assertEqual(c.patch(f"/staff/api/sites/{self.site}", json={"description": "x"}).status_code, 403)

    # ---------------------------------------------------------------- the management page
    def test_management_page_is_for_staff(self):
        se = self.as_("sertius")
        for path in ("/staff/admin/", "/staff/admin/admin.js"):
            r = se.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertEqual(r.headers["cache-control"], "no-store")
            self.assertIn("script-src 'self'", r.headers["content-security-policy"])
        self.assertIn("text/html", se.get("/staff/admin/").headers["content-type"])
        self.assertIn("javascript", se.get("/staff/admin/admin.js").headers["content-type"])
        self.assertEqual(se.get("/staff/").headers["location"], "/staff/admin/")
        c = self.as_("customer", organisation_id=self.org)
        self.assertEqual(c.get("/staff/admin/").status_code, 403)
        self.assertEqual(c.get("/staff/admin/admin.js").status_code, 403)
        anon = TestClient(self.app, base_url=URL, follow_redirects=False)
        r = anon.get("/staff/admin/", headers={"accept": "text/html,application/xhtml+xml"})
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["location"].startswith("/auth/login?next=/staff/admin/"))
        self.assertEqual(anon.get("/staff/admin/admin.js").status_code, 401)

    # ---------------------------------------------------------------- own profile
    def test_customer_sees_own_organisation_and_all_sites(self):
        c = self.as_("customer", organisation_id=self.org)
        p = c.get("/api/me/profile").json()
        self.assertTrue(p["personalised"])
        self.assertEqual(p["organisation"]["id"], self.org)
        self.assertEqual({s["id"] for s in p["sites"]}, {self.site, self.site2})

    def test_site_user_sees_only_own_site(self):
        c = self.as_("site", site_id=self.site)
        p = c.get("/api/me/profile").json()
        self.assertEqual([s["id"] for s in p["sites"]], [self.site])
        self.assertEqual(p["sites"][0]["profile"], {"permits": ["VLAREM klasse 1"]})
        self.assertEqual(set(p["organisation"]), {"id", "name"})

    def test_read_only_customer_gets_no_personalisation(self):
        c = self.as_("customer", organisation_id=self.org2)
        p = c.get("/api/me/profile").json()
        self.assertFalse(p["personalised"])
        self.assertEqual(p["sites"], [])
        self.assertEqual(set(p["organisation"]), {"id", "name"})
        self.assertNotIn("read_personalisation", p["permissions"])


@unittest.skipUnless(PG, "set SX_TEST_DATABASE_URL")
class StaffLinks(AdminApi):
    """Footer links: each role sees exactly the pages it may open, and every page refuses the others."""

    def test_links_per_role(self):
        expect = {
            "superuser": {"people", "customers", "log", "release", "ops", "spending"},
            "admin": {"people", "customers", "log", "release", "ops", "spending"},
            "sertius": {"customers", "release"},
            "customer": set(),
        }
        for role, keys in expect.items():
            kw = {"organisation_id": self.org} if role == "customer" else {}
            d = self.as_(role, **kw).get("/api/me/links?lang=nl").json()
            self.assertEqual({l["key"] for l in d["links"]}, keys, role)
            if keys:
                self.assertEqual(d["label"], "Medewerkers")
        anon = TestClient(self.app, base_url=URL)
        self.assertEqual(anon.get("/api/me/links").json()["links"], [])
        self.assertEqual(self.as_("admin", staff=False).get("/api/me/links").json()["links"], [])

    def test_hidden_link_means_refused_page(self):
        from server.roles import STAFF_PAGES
        with open(os.path.join(self.tmp.name, "ops.html"), "w") as f:
            f.write("<h1>ops</h1>")
        for role, kw in (("sertius", {}), ("customer", {"organisation_id": self.org}), ("site", {"site_id": self.site})):
            c = self.as_(role, **kw)
            shown = {l["href"] for l in c.get("/api/me/links").json()["links"]}
            for key, path, perm in STAFF_PAGES:
                page = path.split("#")[0]
                r = c.get(page)
                if path in shown:
                    self.assertEqual(r.status_code, 200, f"{role} {path}")
                elif not any(p.split("#")[0] == page and p in shown for _, p, _ in STAFF_PAGES):
                    self.assertIn(r.status_code, (401, 403), f"{role} {page} should be refused, got {r.status_code}")
        su = self.as_("superuser")
        for key, path, perm in STAFF_PAGES:
            self.assertEqual(su.get(path.split("#")[0]).status_code, 200, path)

    def test_links_script(self):
        r = TestClient(self.app, base_url=URL).get("/staff/links.js")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("innerHTML", r.text)


@unittest.skipUnless(PG, "set SX_TEST_DATABASE_URL")
class PrivacyAndEmergency(AdminApi):
    """Reuses AdminApi's set-up; its own tests below."""

    def cleanup(self):
        self.sql(f"delete from login_event where email like '%%{TAG}' or person_id in (select id from person where email like '%%{TAG}' or email like 'erased-%%')")
        self.sql(f"delete from admin_event where target in (select 'person:' || id from person where email like '%%{TAG}' or email like 'erased-%%')")
        self.sql("delete from person where email like 'erased-%%@erased.invalid'")
        super().cleanup()

    def customer_with_history(self):
        c = self.as_("customer", organisation_id=self.org)
        email = self.sql1("select email::text from person where id = %s", (c.person_id,))
        self.sql("insert into person_identity (provider, subject, person_id, email_at_link) values ('google', %s, %s, %s)",
                 (f"g-{c.person_id}", c.person_id, email))
        self.sql("insert into login_event (provider, outcome, person_id, email, ip) values ('google', 'ok', %s, %s, '198.51.100.7')",
                 (c.person_id, email))
        self.sql("insert into subscription (person_id) values (%s)", (c.person_id,))
        return c, email

    def test_export(self):
        c, email = self.customer_with_history()
        a = self.as_("admin")
        r = a.get(f"/staff/api/people/{c.person_id}/export")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual(d["person"]["email"], email)
        self.assertEqual(d["sign_in_accounts"][0]["provider"], "google")
        self.assertEqual(d["sign_in_log"][0]["ip"], "198.51.100.7")
        self.assertEqual(len(d["subscription"]), 1)
        self.assertIn("attachment", r.headers["content-disposition"])
        self.assertTrue(self.sql1("select count(*) from admin_event where action = 'person.export' and target = %s",
                                  (f"person:{c.person_id}",)))
        self.assertEqual(self.as_("sertius").get(f"/staff/api/people/{c.person_id}/export").status_code, 403)
        mine = c.get("/api/me/export")
        self.assertEqual(mine.status_code, 200)
        self.assertEqual(mine.json()["person"]["id"], c.person_id)

    def test_erase(self):
        c, email = self.customer_with_history()
        a = self.as_("admin")
        a.post("/staff/api/people", json={"email": f"other{TAG}", "role": "customer", "organisation_id": self.org})
        self.assertEqual(a.post(f"/staff/api/people/{c.person_id}/erase", json={"confirm_email": "wrong@x.be"}).status_code, 400)
        r = a.post(f"/staff/api/people/{c.person_id}/erase", json={"confirm_email": email.upper()})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(c.get("/auth/me").json()["signed_in"])
        with self.store.pool.connection() as con:
            p = con.execute("select email::text, first_name, organisation_id, sign_in_revoked_at from person where id = %s",
                            (c.person_id,)).fetchone()
            self.assertEqual(p[0], f"erased-{c.person_id}@erased.invalid")
            self.assertIsNone(p[2])
            self.assertIsNotNone(p[3])
            self.assertEqual(con.execute("select count(*) from person_identity where person_id = %s", (c.person_id,)).fetchone()[0], 0)
            self.assertEqual(con.execute("select count(*) from subscription where person_id = %s", (c.person_id,)).fetchone()[0], 0)
            self.assertEqual(con.execute("select count(*) from login_event where email = %s::citext or ip = '198.51.100.7'",
                                         (email,)).fetchone()[0], 0)
            self.assertEqual(con.execute("select count(*) from admin_event where detail::text ilike %s", (f"%{email}%",)).fetchone()[0], 0)
            self.assertEqual(con.execute("select count(*) from admin_event where action = 'person.erase' and target = %s",
                                         (f"person:{c.person_id}",)).fetchone()[0], 1)

    def test_erase_rules(self):
        a = self.as_("admin")
        other_admin = self.as_("admin")
        email = self.sql1("select email::text from person where id = %s", (other_admin.person_id,))
        self.assertEqual(a.post(f"/staff/api/people/{other_admin.person_id}/erase", json={"confirm_email": email}).status_code, 403)
        self.assertEqual(self.as_("sertius").post(f"/staff/api/people/{a.person_id}/erase", json={"confirm_email": "x"}).status_code, 403)

    def test_access_health(self):
        self.sql("update person set sign_in_revoked_at = now() where role = 'superuser' and email not like %s", (f"%{TAG}",))
        se = self.as_("sertius")
        h = se.get("/staff/api/access-health").json()
        self.assertIn("no_superuser", h["warnings"])
        self.as_("superuser")
        self.assertIn("one_superuser", se.get("/staff/api/access-health").json()["warnings"])
        self.as_("superuser")
        h = se.get("/staff/api/access-health").json()
        self.assertEqual(h["superusers"], 2)
        self.assertNotIn("one_superuser", h["warnings"])
        self.assertEqual(self.as_("customer", organisation_id=self.org).get("/staff/api/access-health").status_code, 403)

    def test_logout_is_recorded(self):
        c = self.as_("customer", organisation_id=self.org)
        c.post("/auth/logout")
        self.assertEqual(self.sql1("select count(*) from login_event where person_id = %s and outcome = 'signed_out'",
                                   (c.person_id,)), 1)

    def test_retention(self):
        c, email = self.customer_with_history()
        self.sql("update login_event set at = now() - interval '13 months' where person_id = %s", (c.person_id,))
        self.sql("update auth_session set ended_at = now() - interval '100 days' where person_id = %s", (c.person_id,))
        result = self.sql1("select privacy_cleanup()")
        self.assertGreaterEqual(result["login_event"], 1)
        self.assertEqual(self.sql1("select count(*) from login_event where person_id = %s", (c.person_id,)), 0)
        self.assertEqual(self.sql1("select count(*) from auth_session where person_id = %s", (c.person_id,)), 0)

    def test_emergency_cli_and_link(self):
        import contextlib
        import io
        from server import emergency
        os.environ["DATABASE_URL"] = PG
        os.environ["SX_PUBLIC_URL"] = URL
        email = f"rescue{TAG}"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            emergency.main(["grant-superuser", email, "--reason", "test"])
        self.assertEqual(self.sql1("select role from person where email = %s", (email,)), "superuser")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            emergency.main(["link", email, "--reason", "test outage", "--minutes", "5"])
        url = [l for l in out.getvalue().splitlines() if "/auth/emergency/" in l][0].strip()
        path = url[len(URL):]
        c = TestClient(self.app, base_url=URL, follow_redirects=False)
        self.assertEqual(c.get(path).status_code, 200)            # opening it does not spend it
        self.assertFalse(c.get("/auth/me").json()["signed_in"])
        self.assertEqual(c.post(path, headers={"origin": "https://evil.example"}).status_code, 403)
        r = c.post(path, headers={"origin": URL})
        self.assertEqual(r.status_code, 303)
        me = c.get("/auth/me").json()
        self.assertEqual(me["role"], "superuser")
        self.assertIn("deploy", me["permissions"])
        self.assertIn("max-age=3600", r.headers["set-cookie"].lower())
        c2 = TestClient(self.app, base_url=URL, follow_redirects=False)
        self.assertEqual(c2.post(path, headers={"origin": URL}).status_code, 404)   # once only
        pid = self.sql1("select id from person where email = %s", (email,))
        self.assertTrue(self.sql1("select count(*) from admin_event where action = 'emergency.sign_in' and person_id = %s", (pid,)))
        with self.assertRaises(SystemExit):
            emergency.main(["link", f"nobody{TAG}", "--reason", "x"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            emergency.main(["end-sessions", email])
        self.assertFalse(c.get("/auth/me").json()["signed_in"])
        self.sql("delete from admin_event where person_id is null and action like 'emergency.%%'")
        self.sql("delete from login_event where provider = 'emergency'")

    def test_emergency_link_expired(self):
        import hashlib as h
        pid = self.as_("superuser").person_id
        tok = secrets.token_urlsafe(32)
        self.sql("insert into emergency_link (token_hash, person_id, expires_at, reason) values (%s, %s, now() - interval '1 minute', 'x')",
                 (h.sha256(tok.encode()).digest(), pid))
        c = TestClient(self.app, base_url=URL, follow_redirects=False)
        self.assertEqual(c.post(f"/auth/emergency/{tok}", headers={"origin": URL}).status_code, 404)


class ManagementPageScript(unittest.TestCase):
    """The page's own texts: every new string in three languages, and data never put in as HTML."""
    KEYS = ("h_no_superuser", "h_one_superuser", "h_superusers_never_signed_in", "h_hint_a", "h_hint_b",
            "download", "erase", "erased_person", "erase_title", "erase_what", "erase_keep", "erase_final",
            "erase_type", "erase_go", "erased_done", "a_person_export", "a_person_erase",
            "a_emergency_grant_superuser", "a_emergency_link", "a_emergency_sign_in", "a_emergency_end_sessions")

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(os.path.dirname(__file__), "static", "admin.js"), encoding="utf-8") as f:
            cls.js = f.read()

    def test_texts_in_three_languages(self):
        for key in self.KEYS:
            self.assertEqual(len(re.findall(rf"\b{key}: (\"|function)", self.js)), 3, key)

    def test_no_html_injection_and_no_ai(self):
        self.assertNotIn("innerHTML", self.js)
        self.assertNotIn("insertAdjacentHTML", self.js)
        self.assertNotRegex(self.js, r"\bAI\b|artificial|intelligence artificielle|kunstmatige")

    def test_uses_the_privacy_endpoints(self):
        for path in ("/staff/api/access-health", '"/staff/api/people/" + p.id + "/export"',
                     '"/staff/api/people/" + p.id + "/erase"', "confirm_email", "@erased\\.invalid"):
            self.assertIn(path, self.js)


if __name__ == "__main__":
    unittest.main()
