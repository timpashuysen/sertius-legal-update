"""Offline tests of ops/release.py on throwaway git repositories (a bare origin and two clones).

    python -m unittest discover -s ops -p "test_*.py"
"""
import json, os, pathlib, subprocess, sys, tempfile, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import release as R  # noqa: E402


def sh(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise AssertionError("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout.strip()


def write(root, path, text):
    p = pathlib.Path(root) / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def commit(root, msg, **files):
    for path, text in files.items():
        write(root, path.replace("__", "/"), text)
    sh(root, "add", "-A")
    sh(root, "commit", "-q", "-m", msg)


class ReleaseOps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = pathlib.Path(self.tmp.name)
        self.origin, self.prod, self.dev = t / "origin.git", t / "prod", t / "dev"
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.prod)], check=True, capture_output=True)
        sh(self.prod, "checkout", "-q", "-b", "main")
        commit(self.prod, "start", **{"pipeline__test_ok.py": "import unittest\nclass T(unittest.TestCase):\n def test(self): pass\n",
                                      "pipeline__assess.py": "V=1\n", "data__a.json": "1\n", "index.html": "<html>v1</html>\n"})
        sh(self.prod, "push", "-q", "origin", "main", "main:staging", "main:dev")
        subprocess.run(["git", "clone", "-q", "-b", "staging", str(self.origin), str(self.dev)], check=True, capture_output=True)
        R.ROOT = self.prod
        self._review = R.review
        R.review = lambda rng, listed: {"verdict": "pass", "summary": "fine", "findings": [], "model": "m", "at": "t"}

    def test_blocking_review_blocks_promotion(self):
        R.review = lambda rng, listed: {"verdict": "block", "summary": "leaks a key", "findings": [], "model": "m", "at": "t"}
        sha = self.dev_change("v2", **{"pipeline__assess.py": "V=2\n"})
        self.staging_checked()
        b = json.loads(self.origin_file("staging/build.json"))
        self.assertEqual((b["checks"]["review"], b["passed"], b["review"]["summary"]), ("failed", False, "leaks a key"))
        with self.assertRaisesRegex(R.Stop, "not passed"):
            R.promote("staging", sha, "Tim", "", "u", False)

    def test_review_and_notes_written_once_per_commit(self):
        calls = []
        R.review = lambda rng, listed: calls.append(1) or {"verdict": "pass", "summary": "s", "findings": [], "model": "m", "at": "t"}
        self.dev_change("v2", **{"pipeline__assess.py": "V=2\n"})
        self.staging_checked()
        self.staging_checked()
        self.assertEqual(len(calls), 1)

    def test_large_change_reviewed_in_parts_without_cutting(self):
        big = "".join("line %d of the sign-in server\n" % i for i in range(3000))
        self.dev_change("big", **{"server__auth.py": big, "server__admin.py": big, "pipeline__assess.py": "V=2\n"})
        sh(self.prod, "fetch", "-q", "origin")
        rng = "origin/main...origin/staging"
        parts = R.review_parts(rng, limit=60000)
        joined = "".join(parts)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 60000 + 200 for p in parts))
        for name in ("server/auth.py", "server/admin.py", "pipeline/assess.py", "line 2999 of"):
            self.assertIn(name, joined)
        seen = []
        os.environ["ANTHROPIC_API_KEY"], ask = "test", R.ask_json
        verdicts = iter(["pass", "block", "concerns", "pass", "pass", "pass"])
        R.ask_json = lambda llm, cap, model, system, user, schema, effort: seen.append(user) or {
            "verdict": next(verdicts), "summary": "s%d" % len(seen),
            "findings": [{"severity": "low" if len(seen) == 1 else "high", "file": "f", "text": "t"}]}
        old_part, R.REVIEW_PART = R.REVIEW_PART, 60000
        claude, R.claude = R.claude, lambda: type(sys)("llm")
        try:
            out = self._review(rng, [])
        finally:
            R.ask_json, R.REVIEW_PART, R.claude = ask, old_part, claude
            del os.environ["ANTHROPIC_API_KEY"]
        self.assertEqual(len(seen), len(parts))
        self.assertEqual((out["verdict"], out["parts"], out["findings"][0]["severity"]), ("block", len(parts), "high"))
        self.assertIn("Reviewed in %d parts" % len(parts), out["summary"])

    def test_tests_run_without_credentials(self):
        os.environ.update(ANTHROPIC_API_KEY="k", AWS_SECRET_ACCESS_KEY="a", LLM_ROUTE="bedrock-eu")
        try:
            env = R.offline_env()
        finally:
            for k in ("ANTHROPIC_API_KEY", "AWS_SECRET_ACCESS_KEY", "LLM_ROUTE"):
                del os.environ[k]
        self.assertFalse({"ANTHROPIC_API_KEY", "AWS_SECRET_ACCESS_KEY", "LLM_ROUTE"} & set(env))
        self.assertIn("PATH", env)

    def tearDown(self):
        R.review = self._review
        self.tmp.cleanup()

    # helpers ------------------------------------------------------
    def dev_change(self, msg, **files):
        sh(self.dev, "pull", "-q", "--ff-only", "origin", "staging")
        commit(self.dev, msg, **files)
        sh(self.dev, "push", "-q", "origin", "staging")
        return sh(self.dev, "rev-parse", "HEAD")

    def staging_checked(self, result="passed"):
        """What staging.yml does: report on staging and commit build.json to main."""
        sh(self.prod, "fetch", "-q", "origin")
        sh(self.prod, "checkout", "-q", "-B", "main", "origin/main")
        R.report("staging", "pipeline=%s,site=passed,database=passed" % result, "https://run/1")
        sh(self.prod, "add", "staging")
        sh(self.prod, "commit", "-q", "-m", "staging build")
        sh(self.prod, "push", "-q", "origin", "main")

    def pipeline_data(self, text):
        commit(self.prod, "data", **{"data__a.json": text})
        sh(self.prod, "push", "-q", "origin", "HEAD:main")

    def origin_file(self, path, ref="main"):
        return subprocess.run(["git", "show", "%s:%s" % (ref, path)], cwd=self.origin, capture_output=True, text=True).stdout

    def releases(self, kind="releases"):
        return json.loads(self.origin_file("ops/releases.json"))[kind]

    def dev_push(self, msg, **files):
        d = pathlib.Path(self.tmp.name) / "devbranch"
        if not d.exists():
            subprocess.run(["git", "clone", "-q", "-b", "dev", str(self.origin), str(d)], check=True, capture_output=True)
        sh(d, "pull", "-q", "--ff-only", "origin", "dev")
        commit(d, msg, **files)
        sh(d, "push", "-q", "origin", "dev")
        return sh(d, "rev-parse", "HEAD")

    def checked(self, stage, result="passed"):
        sh(self.prod, "fetch", "-q", "origin")
        sh(self.prod, "checkout", "-q", "-B", "main", "origin/main")
        R.report(stage, "pipeline=%s,site=passed,database=passed" % result, "https://run/1")
        sh(self.prod, "add", stage)
        sh(self.prod, "commit", "-q", "-m", stage + " build")
        sh(self.prod, "push", "-q", "origin", "main")

    def test_dev_to_staging_to_production_with_notes(self):
        notes = {"technical": "- assess: V=2", "customer": {"en": "Better", "nl": "Beter", "fr": "Mieux"}, "model": "m"}
        real, R.release_notes = R.release_notes, lambda *a, **k: notes
        try:
            sha = self.dev_push("v2 on dev", **{"pipeline__assess.py": "V=2\n"})
            self.checked("dev")
            b = json.loads(self.origin_file("dev/build.json"))
            self.assertEqual((b["stage"], b["next"], [c["message"] for c in b["commits"]]), ("dev", "staging", ["v2 on dev"]))
            with self.assertRaisesRegex(R.Stop, "Dev is now at"):
                R.promote("dev", "1" * 40, "Tim", "", "u", False)
            sid, _ = R.promote("dev", sha, "Tim", "try it", "u", False)
            self.assertEqual(sid, "staging-1")
            self.assertEqual(self.origin_file("pipeline/assess.py", "staging"), "V=2\n")
            self.assertEqual(self.origin_file("pipeline/assess.py"), "V=1\n")      # production untouched
            self.assertEqual(sh(self.origin, "rev-parse", "dev"), sh(self.origin, "rev-parse", "staging"))  # dev followed
            st = self.releases("staging")[0]
            self.assertEqual((st["from"], st["to"], st["stage"], st["by"], st["notes"]), ("dev", "staging", "staging", "Tim", notes))
            self.assertEqual(self.releases(), [])
            self.checked("staging")
            ssha = sh(self.origin, "rev-parse", "staging")
            tag, _ = R.promote("staging", ssha, "Tim", "", "u", False)
            self.assertEqual(tag, "release-1")
            r = self.releases()[0]
            self.assertEqual((r["stage"], r["notes"]["customer"]["fr"], [c["message"] for c in r["commits"]]), ("production", "Mieux", ["v2 on dev"]))
            self.assertEqual(self.origin_file("pipeline/assess.py"), "V=2\n")
            self.assertEqual(sh(self.origin, "rev-parse", "dev"), sh(self.origin, "rev-parse", "main"))
            self.assertEqual(len(self.releases("staging")), 1)
        finally:
            R.release_notes = real

    def test_clean_notes(self):
        self.assertIsNone(R.clean_notes({"technical": ""}))
        n = R.clean_notes({"technical": "x", "customer": {"en": "a", "nl": "", "fr": "c"}})
        self.assertEqual(n["customer"], None)
        self.assertEqual(R.clean_notes({"technical": "x", "customer": None})["technical"], "x")

    # tests --------------------------------------------------------
    def test_report_lists_only_code_changes(self):
        self.pipeline_data("2\n")
        self.dev_change("change assess", **{"pipeline__assess.py": "V=2\n"})
        self.staging_checked()
        b = json.loads((self.prod / "staging/build.json").read_text())
        self.assertTrue(b["passed"])
        self.assertEqual([c["message"] for c in b["commits"]], ["change assess"])
        self.assertEqual(b["files"], [{"path": "pipeline/assess.py", "status": "M"}])

    def test_promote_then_rollback(self):
        sha = self.dev_change("v2", **{"pipeline__assess.py": "V=2\n", "index.html": "<html>v2</html>\n"})
        self.staging_checked()
        self.pipeline_data("2\n")
        tag, changed = R.promote("staging", sha, "Tim", "first", "u", False)
        self.assertEqual(tag, "release-1")
        self.assertEqual(self.origin_file("pipeline/assess.py"), "V=2\n")
        self.assertEqual(self.origin_file("data/a.json"), "2\n")  # data from the pipeline kept
        self.assertEqual(self.releases()[0]["staging_sha"], sha)
        self.assertEqual(sh(self.origin, "rev-parse", "staging"), sh(self.origin, "rev-parse", "main"))  # staging followed
        self.assertEqual(R.areas(changed), ["pipeline", "site"])

        sha3 = self.dev_change("v3", **{"pipeline__assess.py": "V=3\n"})
        self.staging_checked()
        self.assertEqual(R.promote("staging", sha3, "Tim", "", "u", False)[0], "release-2")
        self.pipeline_data("3\n")

        tag, _ = R.rollback("release-1", "Tim", "v3 was wrong", "u", False)
        self.assertEqual(tag, "release-3")
        self.assertEqual(self.origin_file("pipeline/assess.py"), "V=2\n")
        self.assertEqual(self.origin_file("data/a.json"), "3\n")  # data is never rolled back
        self.assertTrue(self.origin_file("staging/build.json"))     # nor the staging record
        r = self.releases()
        self.assertEqual([x["id"] for x in r], ["release-3", "release-2", "release-1"])
        self.assertEqual(r[0]["restores"], "release-1")
        self.assertEqual(sh(self.origin, "rev-parse", "staging"), sh(self.origin, "rev-parse", "main"))

    def test_refusals(self):
        sha = self.dev_change("v2", **{"pipeline__assess.py": "V=2\n"})
        self.staging_checked("failed")
        with self.assertRaisesRegex(R.Stop, "not passed"):
            R.promote("staging", sha, "Tim", "", "u", False)
        self.staging_checked()
        with self.assertRaisesRegex(R.Stop, "Staging is now at"):
            R.promote("staging", "0" * 40, "Tim", "", "u", False)
        sha2 = self.dev_change("touch data", **{"data__a.json": "x\n"})
        self.staging_checked()
        with self.assertRaisesRegex(R.Stop, "data/"):
            R.promote("staging", sha2, "Tim", "", "u", False)

    def test_workflow_changes_need_the_app(self):
        sha = self.dev_change("wf", **{".github__workflows__x.yml": "on: push\n"})
        self.staging_checked()
        with self.assertRaisesRegex(R.Stop, "workflow files"):
            R.promote("staging", sha, "Tim", "", "u", False)
        self.assertEqual(R.promote("staging", sha, "Tim", "", "u", True)[0], "release-1")

    def test_rollback_refusals(self):
        sha = self.dev_change("v2", **{"pipeline__assess.py": "V=2\n"})
        self.staging_checked()
        R.promote("staging", sha, "Tim", "", "u", False)
        with self.assertRaisesRegex(R.Stop, "already the release"):
            R.rollback("release-1", "Tim", "", "u", False)
        with self.assertRaisesRegex(R.Stop, "not in the release history"):
            R.rollback("release-9", "Tim", "", "u", False)

    def test_retries_when_the_pipeline_pushes_in_between(self):
        sha = self.dev_change("v2", **{"pipeline__assess.py": "V=2\n"})
        self.staging_checked()
        other = pathlib.Path(self.tmp.name) / "other"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(other)], check=True, capture_output=True)
        real, calls = R.push_main, []

        def racing_push(tag):
            if not calls:
                commit(other, "data", **{"data__a.json": "race\n"})
                sh(other, "push", "-q", "origin", "main")
            calls.append(tag)
            return real(tag)

        R.push_main = racing_push
        try:
            R.promote("staging", sha, "Tim", "", "u", False)
        finally:
            R.push_main = real
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.origin_file("data/a.json"), "race\n")
        self.assertEqual(self.origin_file("pipeline/assess.py"), "V=2\n")
        self.assertEqual(len(self.releases()), 1)

    def test_preview_rewrites_paths(self):
        src = pathlib.Path(self.tmp.name) / "src"
        src.mkdir()
        subprocess.run(["git", "init", "-q", str(src)], check=True)
        write(src, "index.html", '<html><head></head><body class="x"><script>fetch("data/a.json");img("flags/"+f)</script></body></html>')
        commit(src, "s")
        R.preview(src, "staging")
        R.preview(src, "dev")
        self.assertIn("DEV", (self.prod / "dev/index.html").read_text())
        h = (self.prod / "staging/index.html").read_text()
        self.assertIn('fetch("../data/a.json")', h)
        self.assertIn('img("../flags/"', h)
        self.assertIn("noindex", h)
        self.assertIn("STAGING", h)


if __name__ == "__main__":
    unittest.main()
