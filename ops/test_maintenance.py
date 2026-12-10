"""Offline tests for ops/maintenance.py: inventory, classification, lights and texts, merging rules.
    python -m unittest discover -s ops -p "test_*.py"
"""
import datetime, json, pathlib, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import maintenance as m

TODAY = datetime.date(2026, 12, 10)


class FakeNet(m.Net):
    """Answers by URL fragment; anything unknown is an outage."""
    def __init__(self, answers):
        super().__init__()
        self.answers, self.calls = answers, []

    def get(self, url, token=None, data=None, method=None, what=None):
        self.calls.append((method or ("POST" if data else "GET"), url, data, token))
        for k, v in self.answers.items():
            if k in url:
                return v(data) if callable(v) else v
        if what:
            self.errors.append(what + ": HTTP 503")
        return None


def osv_vuln(vid, sev, fixed, aliases=(), pkg="pypdf"):
    return {"id": vid, "aliases": list(aliases), "summary": "bad PDF loops forever",
            "database_specific": {"severity": sev} if sev else {},
            "affected": [{"package": {"name": pkg, "ecosystem": "PyPI"}, "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}] + [{"fixed": f} for f in fixed]}]}]}


class Inventory(unittest.TestCase):
    def test_reads_requirements(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "requirements.txt"
            p.write_text("# pins\npypdf==7.3.1\npsycopg[binary]==3.3.10  # db\n-r other.txt\nPyJWT[crypto]>=2\n")
            self.assertEqual(m.read_requirements(p), {"pypdf": "==7.3.1", "psycopg": "==3.3.10", "pyjwt": ">=2"})

    def test_repository_inventory(self):
        actions, runtimes = m.workflow_inventory()
        self.assertIn("actions/checkout", actions)
        self.assertIn("python", runtimes)
        self.assertIn("postgresql", runtimes)
        self.assertIn("pipeline/requirements.txt", m.requirement_files())

    def test_base_runtime(self):
        self.assertEqual(m.base_runtime("python:3.12-slim"), ("python", "3.12"))
        self.assertEqual(m.base_runtime("postgres:16.4"), ("postgresql", "16"))
        self.assertIsNone(m.base_runtime("ubuntu:24.04"))


class Versions(unittest.TestCase):
    def test_major_steps(self):
        self.assertTrue(m.is_major_step("5.1.0", "7.3.1"))
        self.assertFalse(m.is_major_step("3.2.9", "3.3.10"))
        self.assertTrue(m.is_major_step("0.0.20", "0.1.0"))
        self.assertFalse(m.is_major_step("0.56.0", "0.56.1"))

    def test_classify_pull_requests(self):
        pr = lambda t, h: {"title": t, "head": {"ref": h}}
        self.assertEqual(m.classify_pr(pr("Bump pypdf from 7.3.1 to 7.4.0 in /pipeline", "dependabot/pip/pipeline/pypdf-7.4.0")), ("pip", "minor"))
        self.assertEqual(m.classify_pr(pr("Bump pypdf from 7.3.1 to 8.0.0 in /pipeline", "dependabot/pip/pipeline/pypdf-8.0.0")), ("pip", "major"))
        self.assertEqual(m.classify_pr(pr("Bump the minor-and-patch group in /server with 3 updates", "dependabot/pip/server/minor-and-patch-1")), ("pip", "minor"))
        self.assertEqual(m.classify_pr(pr("Bump actions/checkout from 4 to 6", "dependabot/github_actions/actions/checkout-6")), ("github_actions", "major"))
        self.assertEqual(m.classify_pr(pr("Something else", "dependabot/docker/server/python-3.14-slim")), ("docker", "major"))


class Packages(unittest.TestCase):
    def net(self, vulns):
        def batch(data):
            return {"results": [{"vulns": [{"id": v["id"]} for v in vulns]} if q["package"]["name"] == "pypdf" else {} for q in data["queries"]]}
        ans = {"querybatch": batch, "pypi.org/pypi/pypdf": {"info": {"version": "7.3.1"}}, "pypi.org/pypi/psycopg": {"info": {"version": "3.3.10"}}}
        for v in vulns:
            ans["/v1/vulns/" + v["id"]] = v
        return FakeNet(ans)

    def run_check(self, vulns, version="5.1.0"):
        lists = {"pipeline": [{"name": "pypdf", "version": version}, {"name": "psycopg", "version": "3.3.10"}, {"name": "pip", "version": "24"}]}
        return m.check_packages(lists, ["pipeline/requirements.txt"], self.net(vulns))

    def test_serious_fixable_is_red_and_aliases_count_once(self):
        v = [osv_vuln("GHSA-aaaa", "HIGH", ["6.0.0"], ["CVE-2025-1", "PYSEC-1"]), osv_vuln("PYSEC-1", None, ["6.0.0"], ["CVE-2025-1", "GHSA-aaaa"])]
        out = {p["name"]: p for p in self.run_check(v)}
        self.assertEqual(out["pypdf"]["light"], "r")
        self.assertEqual(len(out["pypdf"]["vulns"]), 1)
        self.assertEqual(out["pypdf"]["vulns"][0]["fixed"], "6.0.0")
        self.assertEqual(out["pypdf"]["vulns"][0]["cve"], "CVE-2025-1")
        self.assertEqual(out["psycopg"]["light"], "g")
        self.assertNotIn("pip", out)

    def test_moderate_is_amber(self):
        out = {p["name"]: p for p in self.run_check([osv_vuln("GHSA-b", "MODERATE", ["7.3.2"])], "7.3.1")}
        self.assertEqual(out["pypdf"]["light"], "a")
        self.assertEqual(out["pypdf"]["vulns"][0]["severity"], "MEDIUM")

    def test_osv_outage_is_an_error_not_a_crash(self):
        net = FakeNet({})
        out = m.check_packages({"pipeline": [{"name": "pypdf", "version": "7.3.1"}]}, ["pipeline/requirements.txt"], net)
        self.assertEqual(out[0]["light"], "g")
        self.assertTrue(any("OSV" in e for e in net.errors))


class Runtimes(unittest.TestCase):
    def test_end_of_support_lights(self):
        net = FakeNet({"nodejs/20.json": {"eol": "2026-04-30"}, "python/3.12.json": {"eol": "2028-10-31"}, "postgresql/16.json": {"eol": "2027-03-01"}})
        out = {r["name"]: r for r in m.check_runtimes({"nodejs": {"20"}, "python": {"3.12"}, "postgresql": {"16"}}, [{"file": "server/Dockerfile", "image": "python:3.12-slim"}], net, TODAY)}
        self.assertEqual(out["Node.js"]["light"], "r")
        self.assertTrue(out["Node.js"]["ended"])
        self.assertEqual(out["Python"]["light"], "g")
        self.assertEqual(out["Python"]["where"], ["server/Dockerfile", "workflows"])
        self.assertEqual(out["PostgreSQL"]["light"], "a")


class Updates(unittest.TestCase):
    def pr(self, n, title, head, base="dev"):
        return {"number": n, "title": title, "head": {"ref": head, "sha": "sha%d" % n}, "base": {"ref": base},
                "user": {"login": "dependabot[bot]"}, "created_at": "2026-12-09T00:00:00Z"}

    def test_merges_only_passing_minor_pip_updates_into_dev(self):
        prs = [self.pr(1, "Bump pypdf from 7.3.1 to 7.4.0 in /pipeline", "dependabot/pip/pipeline/pypdf-7.4.0"),
               self.pr(2, "Bump pypdf from 7.3.1 to 8.0.0 in /pipeline", "dependabot/pip/pipeline/pypdf-8.0.0"),
               self.pr(3, "Bump httpx from 0.29.0 to 0.29.1 in /server", "dependabot/pip/server/httpx-0.29.1"),
               self.pr(4, "Bump actions/cache from 4.1 to 4.2", "dependabot/github_actions/actions/cache-4.2"),
               self.pr(5, "Bump pypdf from 7.3.1 to 7.3.2 in /pipeline", "dependabot/pip/pipeline/pypdf-7.3.2", base="main"),
               {**self.pr(6, "Add a page", "feature"), "user": {"login": "timpashuysen"}}]
        checks = {"sha1": "success", "sha2": "success", "sha3": "failure", "sha4": "success", "sha5": "success"}
        ans = {"/pulls?state=open": prs, "/merge": {"merged": True}}
        for sha, c in checks.items():
            ans[f"/commits/{sha}/check-runs"] = {"check_runs": [{"name": "tests", "status": "completed", "conclusion": c}]}
        net = FakeNet(ans)
        with mock.patch.object(m, "MERGE_TOKEN", m.TOKEN):
            res = m.handle_updates(net, merge=True)
        self.assertEqual([x["number"] for x in res["merged"]], [1])
        why = {x["number"]: x["reason"] for x in res["waiting"]}
        self.assertEqual(why, {2: "decision", 3: "checks_failed", 4: "needs_release_app", 5: "in_progress"})
        merges = [c for c in net.calls if c[1].endswith("/merge")]
        self.assertEqual(len(merges), 1)
        self.assertEqual(merges[0][2], {"merge_method": "squash", "sha": "sha1"})

    def test_majors_of_githubs_own_actions_merge_others_wait(self):
        prs = [self.pr(1, "Update: Bump actions/checkout from 4 to 7", "dependabot/github_actions/dev/actions/checkout-7"),
               self.pr(2, "Update: Bump someone/tool from 1 to 2", "dependabot/github_actions/dev/someone/tool-2"),
               self.pr(3, "Update: Bump pypdf from 7.3.1 to 8.0.0 in /pipeline", "dependabot/pip/pipeline/pypdf-8.0.0")]
        net = FakeNet({"/pulls?state=open": prs, "/merge": {"merged": True},
                       "/check-runs": {"check_runs": [{"name": "tests", "status": "completed", "conclusion": "success"}]}})
        with mock.patch.object(m, "MERGE_TOKEN", "app-token"):
            res = m.handle_updates(net, merge=True)
        self.assertEqual([x["number"] for x in res["merged"]], [1])
        self.assertEqual({x["number"]: x["reason"] for x in res["waiting"]}, {2: "decision", 3: "decision"})
        self.assertTrue(m.own_action("Bump github/codeql-action from 3 to 4"))
        self.assertFalse(m.own_action("Bump actions/checkout and evil/x from 1 to 2"))

    def test_no_merge_before_the_tests_ran(self):
        net = FakeNet({"/pulls?state=open": [self.pr(1, "Bump pypdf from 7.3.1 to 7.4.0 in /pipeline", "dependabot/pip/pipeline/pypdf-7.4.0")],
                       "/check-runs": {"check_runs": [{"name": "analyze (python)", "status": "completed", "conclusion": "success"}]}, "/merge": {"merged": True}})
        res = m.handle_updates(net, merge=True)
        self.assertEqual(res["merged"], [])
        self.assertEqual(res["waiting"][0]["checks"], "pending")

    def test_no_merge_without_flag(self):
        net = FakeNet({"/pulls?state=open": [self.pr(1, "Bump pypdf from 7.3.1 to 7.4.0 in /pipeline", "dependabot/pip/pipeline/pypdf-7.4.0")],
                       "/check-runs": {"check_runs": [{"name": "tests", "status": "completed", "conclusion": "success"}]}})
        res = m.handle_updates(net, merge=False)
        self.assertEqual(res["merged"], [])
        self.assertFalse(any(c[1].endswith("/merge") for c in net.calls))


class Summary(unittest.TestCase):
    def test_green_and_red_texts_in_three_languages(self):
        rep = {"checked": "2026-12-10T05:00:00+00:00", "packages": [], "actions": [], "runtimes": [], "image": None,
               "code_scanning": {"available": True, "open": 0, "by_severity": {}, "light": "g"}, "updates": {"waiting": [], "merged": []}, "errors": []}
        s = m.summarise(rep)
        self.assertEqual(s["light"], "g")
        self.assertIsNone(s["action"])
        rep["runtimes"] = [{"name": "Node.js", "version": "20", "eol": "2026-04-30", "ended": True, "light": "r"}]
        rep["packages"] = [{"name": "pypdf", "version": "5.1.0", "vulns": [{"severity": "HIGH", "fixed": "6.0.0"}], "light": "r"}]
        s = m.summarise(rep)
        self.assertEqual(s["light"], "r")
        for l in ("en", "nl", "fr"):
            self.assertIn("pypdf", s["text"][l])
            self.assertIn("30/4/26", s["text"][l])
            self.assertTrue(s["action"][l])
        self.assertEqual(s["serious"], 1)

    def test_public_report_names_nothing(self):
        rep = {"checked": "2026-12-10T05:00:00+00:00", "packages": [{"name": "pypdf", "version": "5.1.0", "vulns": [{"severity": "HIGH", "fixed": "6.0.0", "id": "GHSA-x", "cve": "CVE-2025-1"}], "light": "r"}],
               "actions": [], "runtimes": [], "image": None, "code_scanning": None, "updates": {"waiting": [], "merged": []}, "errors": []}
        rep["summary"] = m.summarise(rep)
        pub = json.dumps(m.public_report(rep))
        for word in ("pypdf", "CVE", "GHSA", "5.1.0", "vulnerable", "serious"):
            self.assertNotIn(word, pub)
        self.assertEqual(m.public_report(rep)["summary"]["light"], "r")

    def test_code_scanning_counts_only(self):
        net = FakeNet({"code-scanning/alerts": [{"rule": {"security_severity_level": "high", "description": "SQL injection"},
                                                 "most_recent_instance": {"location": {"path": "server/admin.py"}}}]})
        cs = m.check_code_scanning(net)
        self.assertEqual((cs["open"], cs["light"], cs["by_severity"]), (1, "r", {"HIGH": 1}))
        self.assertNotIn("server/admin.py", json.dumps(cs))

    def test_trivy_summary(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "t.json"
            p.write_text(json.dumps({"ArtifactName": "sertius-web", "Results": [{"Vulnerabilities": [
                {"VulnerabilityID": "CVE-1", "PkgName": "openssl", "Severity": "HIGH", "FixedVersion": "3.0.2"},
                {"VulnerabilityID": "CVE-2", "PkgName": "zlib", "Severity": "LOW"}]}]}))
            img = m.check_image(str(p))
        self.assertEqual((img["light"], img["counts"], img["fixable"]), ("r", {"HIGH": 1, "LOW": 1}, 1))


class Gate(unittest.TestCase):
    def test_blocks_on_serious_fixable_and_passes_on_outage(self):
        v = osv_vuln("GHSA-aaaa", "CRITICAL", ["99.0.0"])
        def batch(data):
            return {"results": [{"vulns": [{"id": "GHSA-aaaa"}]} if q["package"]["name"] == "pypdf" else {} for q in data["queries"]]}
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "pipeline").mkdir()
            (pathlib.Path(d) / "pipeline" / "requirements.txt").write_text("pypdf==7.3.1\n")
            self.assertEqual(m.gate(d, FakeNet({"querybatch": batch, "/v1/vulns/GHSA-aaaa": v})), 1)
            self.assertEqual(m.gate(d, FakeNet({})), 0)
            self.assertEqual(m.gate(d, FakeNet({"querybatch": lambda data: {"results": [{} for _ in data["queries"]]}})), 0)


if __name__ == "__main__":
    unittest.main()
