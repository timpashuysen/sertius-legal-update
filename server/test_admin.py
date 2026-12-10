"""Tests of user and customer management and the own-profile view. Needs PostgreSQL:

    SX_TEST_DATABASE_URL=postgresql://... python -m unittest server.test_admin

Loads db/schema.sql into that database and removes its own rows afterwards.
"""
import hashlib
import os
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


if __name__ == "__main__":
    unittest.main()
