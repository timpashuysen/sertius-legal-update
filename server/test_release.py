"""Offline tests for server/release.py. GitHub is a httpx.MockTransport; server.auth is a stub.

    python -m unittest server.test_release        (from the repository root)
"""

import json
import os
import sys
import types
import unittest
from unittest import mock

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.routing import Mount
from starlette.testclient import TestClient

# ---- stub server.auth before importing release
PEOPLE = {
    "super": {"id": 1, "email": "tim@example.com", "first_name": "Tim", "last_name": "P", "role": "superuser",
              "is_staff": True, "provider": "microsoft"},
    "admin": {"id": 2, "email": "ann@example.com", "first_name": "Ann", "last_name": "A", "role": "admin",
              "is_staff": True, "provider": "microsoft"},
}
CURRENT = {"who": "super"}


async def fake_require_staff(request):
    who = CURRENT["who"]
    if who == "anon":
        raise HTTPException(401, "not signed in")
    if who == "customer":
        raise HTTPException(403, "not staff")
    return dict(PEOPLE[who])


auth_stub = types.ModuleType("server.auth")
async def fake_require_permission(request, permission):
    person = await fake_require_staff(request)
    if permission == "view_release":       # any staff member, as in server/roles.py
        return person
    if permission != "deploy" or person["role"] != "superuser":
        raise HTTPException(403, "not allowed")
    return person


auth_stub.require_staff = fake_require_staff
auth_stub.require_permission = fake_require_permission
_real_auth = sys.modules.get("server.auth")
sys.modules["server.auth"] = auth_stub

from server import release  # noqa: E402

# Put things back for the other test modules in the same run: the real server.auth, and no release module
# bound to the stub (server.app imports its own).
import server as _server_pkg  # noqa: E402
if _real_auth is not None:
    sys.modules["server.auth"] = _real_auth
else:
    sys.modules.pop("server.auth", None)
sys.modules.pop("server.release", None)
if getattr(_server_pkg, "release", None) is release:
    del _server_pkg.release
import logging  # noqa: E402

logging.getLogger("sertius.release").setLevel(logging.CRITICAL)  # quiet; assertLogs lowers it where checked

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode()
PUB = KEY.public_key()
REPO = "acme/legal"
SHA = "a" * 40
OTHER = "b" * 40
DEV = "d" * 40


class FakeGitHub:
    def __init__(self):
        self.build = {"stage": "staging", "next": "production", "sha": SHA, "short": SHA[:7], "passed": True,
                      "commits": [{"sha": SHA}], "files": []}
        self.dev = {"stage": "dev", "next": "staging", "sha": DEV, "short": DEV[:7], "passed": True,
                    "commits": [{"sha": DEV}], "files": []}
        self.releases = {"releases": [{"id": "release-3"}, {"id": "release-2"}, {"id": "release-1"}],
                         "staging": [{"id": "staging-1", "stage": "staging"}]}
        self.calls = []
        self.token_mints = 0
        self.dispatches = []
        self.dispatch_status = 204

    def handler(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        p = req.url.path
        if p == f"/repos/{REPO}/installation":
            claims = jwt.decode(req.headers["authorization"].split()[1], PUB, algorithms=["RS256"])
            assert claims["iss"] == "42"
            return httpx.Response(200, json={"id": 7})
        if p == "/app/installations/7/access_tokens":
            jwt.decode(req.headers["authorization"].split()[1], PUB, algorithms=["RS256"])
            self.token_mints += 1
            return httpx.Response(201, json={"token": f"tok{self.token_mints}", "expires_at": "2099-01-01T00:00:00Z"})
        assert req.headers["authorization"] == f"Bearer tok{self.token_mints}", req.headers["authorization"]
        if p == f"/repos/{REPO}/contents/staging/build.json":
            assert req.url.params["ref"] == "main"
            return httpx.Response(404, json={"message": "Not Found"}) if self.build is None else httpx.Response(200, json=self.build)
        if p == f"/repos/{REPO}/contents/dev/build.json":
            assert req.url.params["ref"] == "main"
            return httpx.Response(404, json={"message": "Not Found"}) if self.dev is None else httpx.Response(200, json=self.dev)
        if p == f"/repos/{REPO}/contents/ops/releases.json":
            return httpx.Response(404, json={"message": "Not Found"}) if self.releases is None else httpx.Response(200, json=self.releases)
        if p.endswith("/dispatches"):
            self.dispatches.append((p.split("/")[-2], json.loads(req.content)))
            return httpx.Response(self.dispatch_status, json={"message": "boom"} if self.dispatch_status >= 400 else None)
        if p.endswith("/runs"):
            runs = [{"id": i, "status": "completed", "conclusion": "success", "html_url": f"u{i}",
                     "created_at": "2026-12-10T10:00:00Z", "extra": "x"} for i in range(8)]
            return httpx.Response(200, json={"workflow_runs": runs})
        return httpx.Response(404, json={"message": "unexpected " + p})


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        CURRENT["who"] = "super"
        self.gh = FakeGitHub()
        release.use_transport(httpx.MockTransport(self.gh.handler))
        self.env = mock.patch.dict(os.environ, {"SX_GITHUB_APP_ID": "42", "SX_GITHUB_APP_KEY": PEM, "SX_GITHUB_REPO": REPO})
        self.env.start()
        app = Starlette(routes=[Mount("/staff/release", routes=release.routes)])
        self.client = TestClient(app)

    def tearDown(self):
        self.env.stop()
        release.use_transport(None)

    def post(self, kind, body):
        return self.client.post(f"/staff/release/{kind}", json=body)

    # ---- page and reading
    def test_page_served_without_cache(self):
        r = self.client.get("/staff/release/")
        self.assertEqual(r.status_code, 200)
        self.assertIn('<script src="release.js">', r.text)
        self.assertNotIn("<script>", r.text)  # no inline script under the server's Content-Security-Policy
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertTrue(r.headers["content-type"].startswith("text/html"))
        js = self.client.get("/staff/release/release.js")
        self.assertEqual(js.status_code, 200)
        self.assertIn("Auth", js.text)
        self.assertTrue(js.headers["content-type"].startswith("application/javascript"))

    def test_state_for_any_staff(self):
        CURRENT["who"] = "admin"
        r = self.client.get("/staff/release/state")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["builds"]["staging"]["sha"], SHA)
        self.assertEqual(r.json()["builds"]["dev"]["sha"], DEV)
        self.assertEqual(r.json()["releases"]["releases"][0]["id"], "release-3")
        self.assertEqual(r.json()["releases"]["staging"][0]["id"], "staging-1")
        self.assertNotIn("build", r.json())

    def test_state_tolerates_missing_files(self):
        self.gh.build = None
        self.gh.dev = None
        self.gh.releases = None
        r = self.client.get("/staff/release/state")
        self.assertEqual(r.json(), {"builds": {"dev": None, "staging": None}, "releases": {"releases": [], "staging": []}})

    def test_state_fills_in_an_older_log(self):
        self.gh.releases = {"releases": [{"id": "release-1"}]}  # written before the dev stage existed
        self.gh.dev = None
        r = self.client.get("/staff/release/state").json()
        self.assertEqual(r["releases"], {"releases": [{"id": "release-1"}], "staging": []})
        self.assertIsNone(r["builds"]["dev"])
        self.assertEqual(r["builds"]["staging"]["sha"], SHA)

    def test_run_status(self):
        r = self.client.get("/staff/release/run-status?workflow=promote")
        self.assertEqual(r.status_code, 200)
        runs = r.json()["runs"]
        self.assertEqual(len(runs), 5)
        self.assertEqual(set(runs[0]), {"id", "status", "conclusion", "html_url", "created_at"})
        self.assertTrue(self.gh.calls[-1].url.path.endswith("/workflows/promote.yml/runs"))
        self.assertEqual(self.client.get("/staff/release/run-status?workflow=deploy").status_code, 400)

    # ---- sign-in passthrough
    def test_401_and_403_pass_through(self):
        for who, code in (("anon", 401), ("customer", 403)):
            CURRENT["who"] = who
            self.assertEqual(self.client.get("/staff/release/state").status_code, code)
            self.assertEqual(self.post("promote", {"sha": SHA}).status_code, code)
            self.assertEqual(self.post("rollback", {"release": "release-2"}).status_code, code)
        self.assertEqual(self.gh.dispatches, [])

    def test_non_superuser_cannot_act(self):
        CURRENT["who"] = "admin"
        for kind, body in (("promote", {"sha": SHA}), ("rollback", {"release": "release-2"})):
            r = self.post(kind, body)
            self.assertEqual(r.status_code, 403)
        self.assertEqual(self.gh.dispatches, [])

    def test_auth_module_missing_is_503(self):
        with mock.patch.object(release, "require_staff", None), mock.patch.object(release, "require_permission", None):
            self.assertEqual(self.client.get("/staff/release/state").status_code, 503)
            self.assertEqual(self.post("promote", {"sha": SHA}).status_code, 503)

    # ---- promote
    def test_promote_happy_path(self):
        with self.assertLogs("sertius.release", "INFO") as logs:
            r = self.post("promote", {"sha": SHA.upper(), "note": "  first release  ", "by": "Mallory"})
        self.assertIn("promote started: by=Tim P from=staging to=production sha=" + SHA, logs.output[0])
        self.assertEqual(r.status_code, 202)
        self.assertEqual(r.json(), {"started": True})
        self.assertEqual(self.gh.dispatches, [("promote.yml", {"ref": "main", "inputs": {
            "from": "staging", "sha": SHA, "by": "Tim P", "note": "first release"}})])

    def test_promote_staging_explicitly(self):
        r = self.post("promote", {"from": "staging", "sha": SHA})
        self.assertEqual(r.status_code, 202)
        self.assertEqual(self.gh.dispatches[0][1]["inputs"]["from"], "staging")

    def test_promote_dev_to_staging(self):
        with self.assertLogs("sertius.release", "INFO") as logs:
            r = self.post("promote", {"from": "dev", "sha": DEV, "note": "try it"})
        self.assertEqual(r.status_code, 202)
        self.assertIn("from=dev to=staging", logs.output[0])
        self.assertEqual(self.gh.dispatches, [("promote.yml", {"ref": "main", "inputs": {
            "from": "dev", "sha": DEV, "by": "Tim P", "note": "try it"}})])

    def test_promote_dev_checks_against_dev_build(self):
        # the staging sha is not the dev sha
        r = self.post("promote", {"from": "dev", "sha": SHA})
        self.assertEqual(r.status_code, 409)
        self.assertIn("Dev has changed", r.json()["error"])
        self.gh.dev["passed"] = False
        r = self.post("promote", {"from": "dev", "sha": DEV})
        self.assertEqual(r.status_code, 409)
        self.assertIn("checks on dev did not pass", r.json()["error"])
        self.gh.dev = None
        r = self.post("promote", {"from": "dev", "sha": DEV})
        self.assertEqual(r.status_code, 409)
        self.assertIn("no dev build", r.json()["error"])
        self.assertEqual(self.gh.dispatches, [])

    def test_promote_bad_from(self):
        for bad in ("production", "main", "", None, 3, ["dev"]):
            r = self.post("promote", {"from": bad, "sha": SHA})
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn("from must be dev or staging", r.json()["error"])
        self.assertEqual(self.gh.dispatches, [])

    def test_non_superuser_cannot_promote_dev(self):
        CURRENT["who"] = "admin"
        self.assertEqual(self.post("promote", {"from": "dev", "sha": DEV}).status_code, 403)
        self.assertEqual(self.gh.dispatches, [])

    def test_promote_wrong_sha(self):
        r = self.post("promote", {"sha": OTHER})
        self.assertEqual(r.status_code, 409)
        self.assertIn("changed", r.json()["error"])
        self.assertEqual(self.gh.dispatches, [])

    def test_promote_failed_checks(self):
        self.gh.build["passed"] = False
        r = self.post("promote", {"sha": SHA})
        self.assertEqual(r.status_code, 409)
        self.assertIn("did not pass", r.json()["error"])
        self.assertEqual(self.gh.dispatches, [])

    def test_promote_no_build(self):
        self.gh.build = None
        self.assertEqual(self.post("promote", {"sha": SHA}).status_code, 409)

    def test_promote_bad_sha_format(self):
        for bad in ("abc", "g" * 40, SHA + "\n", None, 123):
            self.assertEqual(self.post("promote", {"sha": bad}).status_code, 400, bad)

    def test_note_length(self):
        self.assertEqual(self.post("promote", {"sha": SHA, "note": "x" * 501}).status_code, 400)
        self.assertEqual(self.post("promote", {"sha": SHA, "note": 5}).status_code, 400)
        self.assertEqual(self.post("promote", {"sha": SHA, "note": "x" * 500 + "   "}).status_code, 202)

    def test_bad_json(self):
        r = self.client.post("/staff/release/promote", content=b"{nope", headers={"content-type": "application/json"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.post("promote", ["x"]).status_code, 400)

    def test_github_error_is_502(self):
        self.gh.dispatch_status = 422
        r = self.post("promote", {"sha": SHA})
        self.assertEqual(r.status_code, 502)
        self.assertIn("422", r.json()["error"])

    def test_github_unreachable_is_502(self):
        def down(req):
            raise httpx.ConnectError("down", request=req)
        release.use_transport(httpx.MockTransport(down))
        r = self.client.get("/staff/release/state")
        self.assertEqual(r.status_code, 502)
        self.assertIn("could not be reached", r.json()["error"])

    # ---- rollback
    def test_rollback_happy_path(self):
        CURRENT["who"] = "super"
        r = self.post("rollback", {"release": "release-2", "note": "bad data"})
        self.assertEqual(r.status_code, 202)
        self.assertEqual(self.gh.dispatches, [("rollback.yml", {"ref": "main", "inputs": {
            "release": "release-2", "by": "Tim P", "note": "bad data"}})])

    def test_rollback_validation(self):
        self.assertEqual(self.post("rollback", {"release": "release-9"}).status_code, 409)
        r = self.post("rollback", {"release": "release-3"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("current release", r.json()["error"])
        for bad in ("release-", "v2", "release-2; rm", "release-2\n", None):
            self.assertEqual(self.post("rollback", {"release": bad}).status_code, 400, bad)
        self.gh.releases = None
        self.assertEqual(self.post("rollback", {"release": "release-2"}).status_code, 409)
        self.assertEqual(self.gh.dispatches, [])

    # ---- GitHub App token
    def test_token_cached(self):
        for _ in range(3):
            self.assertEqual(self.client.get("/staff/release/state").status_code, 200)
        self.assertEqual(self.gh.token_mints, 1)
        installs = [c for c in self.gh.calls if c.url.path.endswith("/installation")]
        self.assertEqual(len(installs), 1)

    def test_token_renewed_near_expiry(self):
        self.client.get("/staff/release/state")
        app = release._app
        app._token_until = 0  # as if within five minutes of expiry
        self.client.get("/staff/release/state")
        self.assertEqual(self.gh.token_mints, 2)
        # the renewal point is five minutes before expires_at
        expires = 4070908800  # 2099-01-01T00:00:00Z
        self.assertEqual(release._app._token_until, expires - 300)

    def test_app_jwt_claims(self):
        app = release.GitHubApp("42", PEM, REPO, clock=lambda: 1_000_000)
        claims = jwt.decode(app._app_jwt(), PUB, algorithms=["RS256"], options={"verify_exp": False, "verify_iat": False})
        self.assertEqual(claims, {"iat": 1_000_000 - 60, "exp": 1_000_000 + 540, "iss": "42"})

    def test_key_from_file(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as f:
            f.write(PEM)
        try:
            with mock.patch.dict(os.environ, {"SX_GITHUB_APP_KEY": f.name}):
                self.assertEqual(self.client.get("/staff/release/state").status_code, 200)
        finally:
            os.unlink(f.name)

    # ---- configuration
    def test_missing_env_is_503(self):
        with mock.patch.dict(os.environ, {"SX_GITHUB_APP_ID": "", "SX_GITHUB_APP_KEY": ""}):
            r = self.client.get("/staff/release/state")
            self.assertEqual(r.status_code, 503)
            self.assertIn("SX_GITHUB_APP_ID and SX_GITHUB_APP_KEY are not set", r.json()["error"])
            r = self.post("promote", {"sha": SHA})
            self.assertEqual(r.status_code, 503)
        with mock.patch.dict(os.environ, {"SX_GITHUB_APP_KEY": ""}):
            self.assertIn("SX_GITHUB_APP_KEY is not set", self.client.get("/staff/release/state").json()["error"])
        with mock.patch.dict(os.environ, {"SX_GITHUB_APP_KEY": "not a key"}):
            r = self.client.get("/staff/release/state")
            self.assertEqual(r.status_code, 503)
            self.assertIn("not a valid private key", r.json()["error"])
        self.assertEqual(self.gh.dispatches, [])


if __name__ == "__main__":
    unittest.main()
