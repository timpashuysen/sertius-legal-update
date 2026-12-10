"""Offline tests for the spending page: server/billing.py (reading each platform) and server/spending.py
(who may see it, caching). Every platform is an httpx.MockTransport; server.auth is a stub.

    python -m unittest server.test_spending        (from the repository root)
"""
import datetime as dt
import json
import sys
import tempfile
import types
import unittest
from urllib.parse import parse_qs

import httpx
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.routing import Mount
from starlette.testclient import TestClient

NOW = dt.datetime(2026, 12, 10, 18, 0, tzinfo=dt.timezone.utc)
ECB = """<?xml version="1.0"?><gesmes:Envelope><Cube><Cube time='2026-12-10'>
<Cube currency='USD' rate='1.0800'/><Cube currency='JPY' rate='160.1'/></Cube></Cube></gesmes:Envelope>"""


def J(obj, status=200):
    return httpx.Response(status, json=obj)


class Platforms:
    """A fake of every billing interface. Each attribute is what that platform answers."""

    def __init__(self):
        self.calls = []
        self.fail = {}

    def __call__(self, req):
        host, path, q = req.url.host, req.url.path, parse_qs(req.url.query.decode())
        self.calls.append((req.method, host, path, q))
        for k, status in self.fail.items():
            if k in host:
                return httpx.Response(status, text='{"__type":"UnrecognizedClientException"}' if status == 400 else "no")
        if host == "www.ecb.europa.eu":
            return httpx.Response(200, text=ECB)
        if host == "api.anthropic.com":
            assert req.headers["x-api-key"] == "admin-key"
            if "page" not in q:
                return J({"data": [
                    {"starting_at": "2026-11-29T00:00:00Z", "ending_at": "2026-11-30T00:00:00Z",
                     "results": [{"amount": "1251", "currency": "USD", "workspace_id": "wrk_1"},
                                 {"amount": "999", "currency": "USD", "workspace_id": None}]},
                ], "has_more": True, "next_page": "p2"})
            return J({"data": [
                {"starting_at": "2026-12-01T00:00:00Z", "ending_at": "2026-12-02T00:00:00Z",
                 "results": [{"amount": "300", "currency": "USD", "workspace_id": "wrk_1"}]},
                {"starting_at": "2026-12-09T00:00:00Z", "ending_at": "2026-12-10T00:00:00Z", "results": []},
            ], "has_more": False, "next_page": None})
        if host == "api.scaleway.com":
            assert req.headers["x-auth-token"] == "scw-secret"
            if path.endswith("/invoices"):
                return J({"invoices": [
                    {"billing_period": "2026-11", "total_untaxed": {"currency_code": "EUR", "units": 7, "nanos": 500000000}},
                    {"billing_period": "2026-12", "total_untaxed": {"currency_code": "EUR", "units": 99, "nanos": 0}},
                ], "total_count": 2})
            assert q["billing_period"] == ["2026-12"]
            return J({"consumptions": [
                {"value": {"currency_code": "EUR", "units": 3, "nanos": 250000000}, "category_name": "Compute"},
                {"value": {"currency_code": "EUR", "units": 0, "nanos": 750000000}, "category_name": "Storage"},
            ], "total_count": 2})
        if host == "ce.us-east-1.amazonaws.com":
            assert req.headers["x-amz-target"] == "AWSInsightsIndexService.GetCostAndUsage"
            assert req.headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20261210/us-east-1/ce/aws4_request")
            body = json.loads(req.content)
            assert body["TimePeriod"] == {"Start": "2026-01-01", "End": "2026-12-11"}
            return J({"ResultsByTime": [
                {"TimePeriod": {"Start": "2026-11-01", "End": "2026-12-01"}, "Groups": [
                    {"Keys": ["Amazon Simple Storage Service"], "Metrics": {"UnblendedCost": {"Amount": "0.02", "Unit": "USD"}}}]},
                {"TimePeriod": {"Start": "2026-12-01", "End": "2026-12-11"}, "Estimated": True, "Groups": [
                    {"Keys": ["Claude Sonnet 5.5 (Amazon Bedrock Edition)"], "Metrics": {"UnblendedCost": {"Amount": "3.95", "Unit": "USD"}}},
                    {"Keys": ["Tax"], "Metrics": {"UnblendedCost": {"Amount": "0.23", "Unit": "USD"}}}]},
            ]})
        if host == "api.github.com":
            assert req.headers["authorization"] == "Bearer gh-token"
            assert path == "/users/timpashuysen/settings/billing/usage"
            return J({"usageItems": [
                {"date": "2026-12-03", "product": "actions", "sku": "Actions Linux", "unitType": "minutes", "quantity": 1000,
                 "grossAmount": 6.0, "discountAmount": 6.0, "netAmount": 0.0},
                {"date": "2026-12-04", "product": "actions", "sku": "Actions Linux", "unitType": "minutes", "quantity": 500,
                 "grossAmount": 3.0, "discountAmount": 3.0, "netAmount": 0.0},
                {"date": "2026-11-20", "product": "git_lfs", "unitType": "gigabyte-hours", "quantity": 1,
                 "grossAmount": 0.5, "discountAmount": 0.0, "netAmount": 0.5},
            ]})
        if host == "raw.githubusercontent.com":
            return httpx.Response(404)
        raise AssertionError("unexpected request to " + str(req.url))


ENV = {"SX_ANTHROPIC_ADMIN_KEY": "admin-key", "SX_SCW_BILLING_SECRET_KEY": "scw-secret", "SX_SCW_ORGANIZATION_ID": "org-1",
       "SX_AWS_BILLING_KEY_ID": "AKIDEXAMPLE", "SX_AWS_BILLING_SECRET": "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
       "SX_GITHUB_BILLING_TOKEN": "gh-token"}
CFG = {"months": 12, "order": ["claude", "aws", "scaleway", "github"], "claude_limit_usd": {"day": 25, "month": 150}, "fixed": []}


from server import billing  # noqa: E402


def run(env=None, fake=None, cfg=None):
    fake = fake or Platforms()
    logs = []
    out = billing.collect(env=dict(ENV if env is None else env), cfg=cfg or CFG, now=NOW,
                          transport=httpx.MockTransport(fake), log=logs.append)
    return out, fake, logs


def plat(out, id):
    return next(p for p in out["platforms"] if p["id"] == id)


class Months(unittest.TestCase):
    def test_window(self):
        self.assertEqual(billing.months_back(dt.date(2026, 2, 3), 3), ["2025-12", "2026-01", "2026-02"])
        self.assertEqual(len(billing.months_back(dt.date(2026, 12, 31), 12)), 12)


class AllConnected(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out, cls.fake, cls.logs = run()

    def test_claude_billed_in_dollars_from_cents_over_pages(self):
        c = plat(self.out, "claude")
        self.assertEqual((c["state"], c["basis"], c["currency"]), ("ok", "billed", "USD"))
        self.assertEqual(c["months"]["2026-11"], 22.5)        # 1251 + 999 cents
        self.assertEqual(c["months"]["2026-12"], 3.0)
        self.assertEqual(c["through"], "2026-12-10T00:00:00Z")
        q = [x[3] for x in self.fake.calls if x[1] == "api.anthropic.com"]
        self.assertEqual(len(q), 2)
        self.assertEqual(q[0]["starting_at"], ["2026-01-01T00:00:00Z"])
        self.assertEqual(q[0]["ending_at"], ["2026-12-10T00:00:00Z"])
        self.assertEqual(q[1]["page"], ["p2"])

    def test_claude_one_workspace(self):
        out, fake, _ = run(env=dict(ENV, SX_ANTHROPIC_WORKSPACE_ID="wrk_1"))
        c = plat(out, "claude")
        self.assertEqual(c["months"]["2026-11"], 12.51)       # the default workspace's 999 cents left out
        self.assertTrue(c["extra"]["workspace"])
        self.assertEqual([x[3]["group_by[]"] for x in fake.calls if x[1] == "api.anthropic.com"][0], ["workspace_id"])

    def test_scaleway_invoices_and_this_month(self):
        s = plat(self.out, "scaleway")
        self.assertEqual((s["basis"], s["currency"]), ("billed", "EUR"))
        self.assertEqual(s["months"]["2026-11"], 7.5)
        self.assertEqual(s["months"]["2026-12"], 4.0)          # running consumption, not a (partial) invoice
        self.assertEqual(s["extra"]["invoiced"], ["2026-11"])

    def test_aws_per_month_and_claude_part(self):
        a = plat(self.out, "aws")
        self.assertEqual(a["months"]["2026-11"], 0.02)
        self.assertEqual(a["months"]["2026-12"], 4.18)
        self.assertEqual(a["extra"]["claude"], {"2026-12": 3.95})
        self.assertEqual(sum(1 for x in self.fake.calls if "amazonaws" in x[1]), 1)   # one paid request per reading

    def test_github_net_is_billed_gross_is_value(self):
        g = plat(self.out, "github")
        self.assertEqual(g["months"]["2026-12"], 0.0)
        self.assertEqual(g["months"]["2026-11"], 0.5)
        self.assertEqual(g["extra"]["value"]["2026-12"], 9.0)
        self.assertEqual(g["extra"]["minutes"]["2026-12"], 1500)

    def test_totals_in_euros(self):
        o = self.out
        self.assertEqual(o["fx"], {"date": "2026-12-10", "usd_per_eur": 1.08})
        # December: Claude 3 USD + AWS 4.18 USD + GitHub 0 USD -> 7.18/1.08 = 6.648 EUR, + Scaleway 4 EUR
        self.assertAlmostEqual(o["totals_eur"]["2026-12"], 10.65, places=2)
        self.assertEqual((o["month"], o["day"], o["connected"]), ("2026-12", 10, 4))
        self.assertEqual(o["claude_limit_usd"]["month"], 150)
        self.assertEqual(self.logs, [])

    def test_no_secret_in_the_result(self):
        text = json.dumps(self.out)
        for v in ENV.values():
            self.assertNotIn(v, text)


class Partly(unittest.TestCase):
    def test_nothing_connected(self):
        out, fake, _ = run(env={"SX_OPS_COSTS": "/nonexistent/costs.json"})
        self.assertEqual({p["id"]: p["state"] for p in out["platforms"]},
                         {"claude": "not_connected", "aws": "not_connected", "scaleway": "not_connected", "github": "not_connected"})
        self.assertEqual(out["connected"], 0)
        self.assertEqual({x[1] for x in fake.calls}, {"www.ecb.europa.eu"})   # no platform asked without a key

    def test_claude_estimate_from_our_own_runs(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"runs": {"run a": {"at": "2026-11-30T23:30:00Z", "usd": 1.0},     # 1 December in Brussels
                                "run b": {"at": "2026-12-05T10:00:00Z", "usd": 2.5},
                                "run c": {"at": "2026-10-02T10:00:00Z", "usd": 4.0}}}, f)
        out, _, _ = run(env={"SX_OPS_COSTS": f.name})
        c = plat(out, "claude")
        self.assertEqual((c["state"], c["basis"]), ("ok", "estimated"))
        self.assertEqual(c["months"]["2026-12"], 3.5)
        self.assertEqual(c["months"]["2026-11"], 0.0)
        self.assertEqual(c["extra"]["since"], "2026-10-02")

    def test_one_platform_failing_leaves_the_others(self):
        fake = Platforms()
        fake.fail = {"scaleway": 403}
        out, _, logs = run(fake=fake)
        s = plat(out, "scaleway")
        self.assertEqual((s["state"], s["error"]), ("error", "auth"))
        self.assertEqual(plat(out, "aws")["state"], "ok")
        self.assertTrue(any("scaleway" in m for m in logs))
        self.assertTrue(all("scw-secret" not in m for m in logs))

    def test_aws_refused_key_is_auth(self):
        fake = Platforms()
        fake.fail = {"amazonaws": 400}
        out, _, _ = run(fake=fake)
        self.assertEqual(plat(out, "aws")["error"], "auth")

    def test_unreachable(self):
        def handler(req):
            if req.url.host == "api.github.com":
                raise httpx.ConnectError("down")
            return Platforms()(req)
        out = billing.collect(env=dict(ENV), cfg=CFG, now=NOW, transport=httpx.MockTransport(handler))
        self.assertEqual(plat(out, "github")["error"], "unreachable")

    def test_no_exchange_rate_means_no_euro_total(self):
        fake = Platforms()
        fake.fail = {"ecb": 500}
        out, _, _ = run(fake=fake)
        self.assertIsNone(out["fx"])
        self.assertIsNone(out["totals_eur"])

    def test_fixed_costs(self):
        cfg = dict(CFG, fixed=[{"id": "seats", "name": {"en": "Claude Team seats"}, "currency": "EUR", "monthly": 25, "from": "2026-11"}])
        out, _, _ = run(cfg=cfg)
        p = plat(out, "fixed:seats")
        self.assertEqual((p["basis"], p["months"]["2026-10"], p["months"]["2026-12"]), ("fixed", 0.0, 25.0))


class Signature(unittest.TestCase):
    def test_sigv4_is_stable_and_scoped(self):
        h1 = billing.sigv4("POST", "ce.us-east-1.amazonaws.com", "us-east-1", "ce", b"{}", "AK", "SK", "T", NOW)
        h2 = billing.sigv4("POST", "ce.us-east-1.amazonaws.com", "us-east-1", "ce", b"{}", "AK", "SK", "T", NOW)
        h3 = billing.sigv4("POST", "ce.us-east-1.amazonaws.com", "us-east-1", "ce", b"{ }", "AK", "SK", "T", NOW)
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1["Authorization"], h3["Authorization"])
        self.assertEqual(h1["X-Amz-Date"], "20261210T180000Z")
        self.assertIn("SignedHeaders=content-type;host;x-amz-date;x-amz-target", h1["Authorization"])

    def test_sigv4_matches_aws_reference_key_derivation(self):
        # AWS's documented example of the signing key: secret wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY,
        # date 20120215, region us-east-1, service iam
        import hashlib, hmac
        def hm(k, m):
            return hmac.new(k, m.encode(), hashlib.sha256).digest()
        k = hm(hm(hm(hm(b"AWS4wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", "20120215"), "us-east-1"), "iam"), "aws4_request")
        self.assertEqual(k.hex(), "f4780e2d9f65fa895f9c67b32ce1baf0b0d8a43505a000a1a9e090d414db404d")


class Demo(unittest.TestCase):
    def test_demo_has_every_platform(self):
        d = billing.demo(NOW)
        self.assertEqual([p["id"] for p in d["platforms"]], ["claude", "aws", "scaleway", "github"])
        self.assertTrue(d["totals_eur"]["2026-12"] > 0)


# ---------------------------------------------------------------- the routes

PEOPLE = {"super": "superuser", "admin": "admin", "sertius": "sertius"}
CURRENT = {"who": "admin"}


async def fake_require_permission(request, permission):
    who = CURRENT["who"]
    if who == "anon":
        raise HTTPException(401, "not signed in")
    if permission != "read_spending" or PEOPLE.get(who) not in ("superuser", "admin"):
        raise HTTPException(403, "not allowed")
    return {"id": 1, "role": PEOPLE[who]}


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stub = types.ModuleType("server.auth")
        stub.require_permission = fake_require_permission
        cls.saved = sys.modules.get("server.auth")
        sys.modules["server.auth"] = stub
        import importlib
        from server import spending
        cls.spending = importlib.reload(spending)

    @classmethod
    def tearDownClass(cls):
        if cls.saved is not None:
            sys.modules["server.auth"] = cls.saved
        else:
            sys.modules.pop("server.auth", None)

    def setUp(self):
        s = self.spending
        self.reads = 0
        self.t = [1000.0]

        def collect():
            self.reads += 1
            return billing.demo(NOW)
        s._collect, s._clock = collect, (lambda: self.t[0])
        s._cache = s.Cache()
        CURRENT["who"] = "admin"
        self.c = TestClient(Starlette(routes=[Mount("/staff/spending", routes=s.routes)]))

    def test_page_and_script_hold_no_figures(self):
        r = self.c.get("/staff/spending/")
        self.assertEqual(r.status_code, 200)
        self.assertIn('<script src="spending.js">', r.text)
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual(self.c.get("/staff/spending/spending.js").status_code, 200)
        self.assertEqual(self.reads, 0)

    def test_who_may_see_the_figures(self):
        for who, code in (("anon", 401), ("sertius", 403), ("admin", 200), ("super", 200)):
            CURRENT["who"] = who
            self.assertEqual(self.c.get("/staff/spending/data").status_code, code, who)

    def test_figures_are_cached(self):
        self.c.get("/staff/spending/data")
        self.c.get("/staff/spending/data")
        self.assertEqual(self.reads, 1)
        self.t[0] += 60
        self.c.get("/staff/spending/data?refresh=1")          # too soon for another paid reading
        self.assertEqual(self.reads, 1)
        self.t[0] += 15 * 60
        self.c.get("/staff/spending/data?refresh=1")
        self.assertEqual(self.reads, 2)
        self.t[0] += 3 * 3600 + 1
        r = self.c.get("/staff/spending/data")
        self.assertEqual(self.reads, 3)
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual(r.json()["month"], "2026-12")

    def test_refused_people_cause_no_reading(self):
        CURRENT["who"] = "anon"
        self.c.get("/staff/spending/data?refresh=1")
        self.assertEqual(self.reads, 0)


if __name__ == "__main__":
    unittest.main()
