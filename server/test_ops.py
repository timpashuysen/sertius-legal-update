"""Tests for the operations page on the app server (server/ops.py and GET /staff/ops/ in server/app.py).

    python -m unittest server.test_ops        (from the repository root)
"""
import json
import os
import unittest

from starlette.testclient import TestClient

from server import ops
from server.test_server import STAFF_TID, URL, Base

HEALTH = {"checked_at": "2026-12-10T18:00:00Z", "overall": "green",
          "lights": [{"id": "site", "light": "green", "title": {"en": "Website"}, "text": {"en": "ok"}}]}


class OpsPage(Base):
    def setUp(self):
        super().setUp()
        d = self.tmp.name
        with open(os.path.join(d, "ops.html"), "w") as f:
            f.write('<h1>ops</h1><script src="ops.js"></script>')
        with open(os.path.join(d, "ops.js"), "w") as f:
            f.write("var x = 1;")
        self.health = os.path.join(d, "state-health.json")
        with open(self.health, "w") as f:
            json.dump(HEALTH, f)
        os.environ["SX_OPS_HEALTH"] = self.health
        ops._cache.update(at=0.0, body=None, src=None)

    def tearDown(self):
        os.environ.pop("SX_OPS_HEALTH", None)
        super().tearDown()

    def as_role(self, role):
        if role == "superuser":
            self.app = self.build(superusers=("tim@sertius.be",))
            self.client = TestClient(self.app, base_url=URL, follow_redirects=False)
            self.sign_in("microsoft", tid=STAFF_TID, oid="eeeeeeee-0000-0000-0000-000000000005", email="tim@sertius.be")
        else:
            self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-000000000001",
                         email=None, preferred_username="jan@sertius.be", name="Jan Peeters")
        self.assertEqual(self.me()["role"], role)

    def test_superuser_sees_page_script_and_health(self):
        self.as_role("superuser")
        self.assertEqual(self.client.get("/staff/ops/").status_code, 200)
        r = self.client.get("/staff/ops/ops.js")
        self.assertEqual((r.status_code, r.text), (200, "var x = 1;"))
        self.assertIn("javascript", r.headers["content-type"])
        r = self.client.get("/staff/ops/health.json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["lights"][0]["id"], "site")
        self.assertIn("no-store", r.headers["cache-control"])

    def test_others_are_refused(self):
        for path in ("/staff/ops/ops.js", "/staff/ops/health.json"):
            self.assertIn(self.client.get(path).status_code, (303, 401), path)   # not signed in
        self.as_role("sertius")
        for path in ("/staff/ops/", "/staff/ops/ops.js", "/staff/ops/health.json"):
            self.assertEqual(self.client.get(path).status_code, 403, path)

    def test_unreadable_health_is_503(self):
        with open(self.health, "w") as f:
            f.write("not json")
        self.as_role("superuser")
        self.assertEqual(self.client.get("/staff/ops/health.json").status_code, 503)


if __name__ == "__main__":
    unittest.main()
