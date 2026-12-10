"""Offline tests for ops/hosting.py: no Scaleway, no Docker, no OpenTofu needed."""
import base64, io, json, os, pathlib, subprocess, sys, tempfile, unittest, urllib.error
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hosting  # noqa: E402


class FakeResponse(io.BytesIO):
    def __init__(self, body=b"", status=200, headers=None):
        super().__init__(body)
        self.status, self.headers = status, headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeScaleway:
    """Answers the few Scaleway API calls hosting.py makes, from a dict of secrets and registry tags."""

    def __init__(self, secrets=None, tags=None):
        self.secrets = secrets or []          # [{"id","name","path","version_count","value"}]
        self.tags = tags or []                # [{"id","name","created_at"}]
        self.calls, self.deleted = [], []

    def __call__(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        self.calls.append((method, url, dict(req.header_items())))
        path, _, query = url.partition("?")
        q = dict(p.split("=", 1) for p in query.split("&") if p)
        if path.endswith("/secrets"):
            want = q.get("path", "").replace("%2F", "/")
            hits = [s for s in self.secrets if s["path"] == want and (not q.get("name") or s["name"] == q["name"])]
            return FakeResponse(json.dumps({"secrets": hits}).encode())
        if "/versions/latest_enabled/access" in path:
            sid = path.split("/secrets/")[1].split("/")[0]
            s = next(s for s in self.secrets if s["id"] == sid)
            return FakeResponse(json.dumps({"data": base64.b64encode(s["value"].encode()).decode()}).encode())
        if path.endswith("/namespaces"):
            return FakeResponse(json.dumps({"namespaces": [{"id": "ns1", "name": "sertius-dev"}]}).encode())
        if path.endswith("/images"):
            return FakeResponse(json.dumps({"images": [{"id": "img1", "name": "web"}]}).encode())
        if path.endswith("/images/img1/tags"):
            return FakeResponse(json.dumps({"tags": self.tags}).encode())
        if method == "DELETE" and "/tags/" in path:
            self.deleted.append(path.rsplit("/", 1)[1])
            return FakeResponse(b"{}")
        raise AssertionError("unexpected call " + url)


def secret(sid, name, path, value):
    return {"id": sid, "name": name, "path": path, "version_count": 1, "value": value}


class SecretsTest(unittest.TestCase):
    def test_reads_only_its_own_environment_and_folder(self):
        fake = FakeScaleway([
            secret("1", "SX_MICROSOFT_CLIENT_SECRET", "/sertius/staging", "ms"),
            secret("2", "SX_GOOGLE_CLIENT_SECRET", "/sertius/production", "prod-only"),
            secret("3", "DATABASE_URL", "/sertius/staging/generated", "postgresql://x"),
        ])
        api = hosting.Scaleway("key", "proj", opener=fake)
        self.assertEqual(api.app_secrets("staging"), {"SX_MICROSOFT_CLIENT_SECRET": "ms"})
        self.assertTrue(all(h.get("X-auth-token") == "key" for _, _, h in fake.calls))

    def test_secrets_without_a_version_are_skipped(self):
        s = secret("1", "SX_APPLE_KEY_ID", "/sertius/dev", "")
        s["version_count"] = 0
        api = hosting.Scaleway("key", "proj", opener=FakeScaleway([s]))
        self.assertEqual(api.app_secrets("dev"), {})

    def test_split_keeps_reserved_names_away_from_the_server(self):
        app, extra, ignored = hosting.secrets_for_server({
            "SX_MICROSOFT_CLIENT_ID": "id", "SX_SECRET": "mine", "DATABASE_URL": "x", "SX_ENV": "development",
            "SX_DEV_LOGIN": "1", "ALERT_EMAIL": " it@example.be ", "random": "y"})
        self.assertEqual(app, {"SX_MICROSOFT_CLIENT_ID": "id"})
        self.assertEqual(extra, {"alert_email": "it@example.be"})
        self.assertEqual(sorted(ignored), ["DATABASE_URL", "SX_DEV_LOGIN", "SX_ENV", "SX_SECRET", "random"])

    def test_generated_secret(self):
        fake = FakeScaleway([secret("9", "DATABASE_URL", "/sertius/production/generated", "postgresql://db")])
        api = hosting.Scaleway("key", "proj", opener=fake)
        self.assertEqual(api.generated_secret("production", "DATABASE_URL"), "postgresql://db")
        with self.assertRaises(hosting.Stop):
            api.generated_secret("dev", "DATABASE_URL")

    def test_api_errors_become_a_plain_reason(self):
        def refuse(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"message":"denied"}'))
        with self.assertRaises(hosting.Stop) as c:
            hosting.Scaleway("key", "proj", opener=refuse).app_secrets("dev")
        self.assertIn("403", str(c.exception))


class PruneTest(unittest.TestCase):
    def test_keeps_newest_and_the_live_one(self):
        tags = [{"id": "t%d" % i, "name": "v%d" % i, "created_at": "2026-12-%02dT00:00:00Z" % (i + 1)} for i in range(20)]
        fake = FakeScaleway(tags=tags)
        gone = hosting.Scaleway("key", "proj", opener=fake).prune_images("dev", keep=15, live_tag="v0")
        self.assertEqual(gone, 4)                       # v1..v4 go; v0 is old but live; v5..v19 are the newest 15
        self.assertEqual(sorted(fake.deleted), ["t1", "t2", "t3", "t4"])


class BuildContextTest(unittest.TestCase):
    def setUp(self):
        self.src = pathlib.Path(tempfile.mkdtemp())
        (self.src / "server").mkdir()
        (self.src / "server" / "app.py").write_text("x")
        (self.src / "server" / ".env").write_text("SECRET=1")
        (self.src / "data" / "text").mkdir(parents=True)
        (self.src / "data" / "text" / "a.txt").write_text("full text")
        (self.src / "data" / "compliance").mkdir()
        (self.src / "data" / "compliance" / "text").mkdir()
        (self.src / "data" / "digest.json").write_text("{}")
        (self.src / "flags").mkdir()
        (self.src / "db").mkdir()
        (self.src / "db" / "schema.sql").write_text("create table if not exists x (a int);")
        for n in hosting.SITE_FILES:
            (self.src / n).write_text("<html><head><title>T</title></head><body class=x><p>hi</p></body></html>")
        subprocess.run(["git", "init", "-q"], cwd=self.src)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"], cwd=self.src)

    def build(self, env):
        out = pathlib.Path(tempfile.mkdtemp()) / "ctx"
        return hosting.build_context(self.src, env, out)

    def test_dev_and_staging_carry_the_banner_production_does_not(self):
        for env, label in (("dev", "DEV"), ("staging", "STAGING")):
            h = (self.build(env) / "index.html").read_text()
            self.assertIn("NOT PRODUCTION", h)
            self.assertIn("<title>[%s] T" % label, h)
            self.assertIn("noindex", h)
        h = (self.build("production") / "index.html").read_text()
        self.assertNotIn("NOT PRODUCTION", h)

    def test_full_texts_and_local_env_files_stay_out(self):
        out = self.build("production")
        self.assertFalse((out / "data" / "text").exists())
        self.assertTrue((out / "data" / "compliance" / "text").exists())     # only the top-level data/text goes
        self.assertTrue((out / "data" / "digest.json").exists())
        self.assertFalse((out / "server" / ".env").exists())


    def test_the_schema_goes_in_for_the_start_up(self):
        self.assertTrue((self.build("dev") / "db" / "schema.sql").exists())

    def test_links_are_refused(self):
        os.symlink("../.git/config", self.src / "server" / "config.lnk")
        with self.assertRaises(hosting.Stop):
            self.build("production")


class StageReadyTest(unittest.TestCase):
    def write(self, checks):
        root = pathlib.Path(tempfile.mkdtemp())
        (root / "dev").mkdir()
        (root / "dev" / "build.json").write_text(json.dumps({"sha": "abc123", "short": "abc", "checks": checks}))
        return root

    def test_only_a_stage_whose_pipeline_and_site_passed(self):
        self.assertEqual(hosting.stage_ready("dev", self.write({"pipeline": "passed", "site": "passed", "review": "failed"})), "abc123")
        self.assertIsNone(hosting.stage_ready("dev", self.write({"pipeline": "failed", "site": "passed"})))
        self.assertIsNone(hosting.stage_ready("staging", self.write({})))


class MaskTest(unittest.TestCase):
    def test_every_line_of_a_secret_is_masked_in_a_run(self):
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), mock.patch("sys.stdout", new=io.StringIO()) as out:
            hosting.mask("-----BEGIN KEY-----\nabc\n-----END KEY-----")
        self.assertEqual(out.getvalue().count("::add-mask::"), 3)
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}), mock.patch("sys.stdout", new=io.StringIO()) as out:
            hosting.mask("x")
        self.assertEqual(out.getvalue(), "")


class WaitLiveTest(unittest.TestCase):
    def test_waits_for_the_expected_version(self):
        answers = [FakeResponse(b"ok", headers={"X-Sertius-Version": "old"}),
                   FakeResponse(b"ok", headers={"X-Sertius-Version": "new"})]
        got = hosting.wait_live("https://x", "new", wait=60, opener=lambda r, timeout: answers.pop(0), sleep=lambda s: None)
        self.assertEqual(got, "new")

    def test_gives_a_plain_reason_when_it_never_comes(self):
        with mock.patch("time.time", side_effect=[0, 0, 1000, 1000]):
            with self.assertRaises(hosting.Stop) as c:
                hosting.wait_live("https://x", "new", wait=60, sleep=lambda s: None,
                                  opener=lambda r, timeout: FakeResponse(b"ok", headers={"X-Sertius-Version": "old"}))
        self.assertIn("runs old", str(c.exception))


class TofuVarsTest(unittest.TestCase):
    def test_secrets_go_by_environment_and_settings_come_from_the_file(self):
        v = hosting.tofu_vars("production", "img", "lbl", {"SX_GOOGLE_CLIENT_SECRET": "s3cret"}, {"alert_email": "a@b"}, "https://c")
        self.assertEqual(json.loads(v["TF_VAR_app_secrets"]), {"SX_GOOGLE_CLIENT_SECRET": "s3cret"})
        self.assertEqual(v["TF_VAR_env"], "production")
        self.assertEqual(v["TF_VAR_alert_email"], "a@b")
        self.assertIn(v["TF_VAR_dns_ready"], ("true", "false"))
        self.assertIsInstance(json.loads(v["TF_VAR_app_settings"]), dict)

    def test_environments_file_has_all_three_and_no_secrets(self):
        e = hosting.environments()
        for env in hosting.ENVS:
            self.assertIn(env, e)
            self.assertEqual(set(e[env]) - {"hostname", "dns_ready", "db_public", "settings"}, set())
            for k in e[env]["settings"]:
                self.assertNotIn(k, hosting.RESERVED - {"SX_SITE_PUBLIC"})
                self.assertNotRegex(k, "SECRET|PASSWORD|KEY")

    def test_state_bucket_is_derived_from_the_project(self):
        with mock.patch.dict(os.environ, {"SCW_DEFAULT_PROJECT_ID": "1A2B3C4D-0000-1111-2222-333344445555"}, clear=False):
            os.environ.pop("SCW_STATE_BUCKET", None)
            self.assertEqual(hosting.state_bucket(), "sertius-state-1a2b3c4d0000")


class SupersededTest(unittest.TestCase):
    def git(self, cwd, *a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_data_changes_do_not_count_code_changes_do(self):
        origin = pathlib.Path(tempfile.mkdtemp())
        self.git(origin, "init", "-q", "-b", "main")
        (origin / "server").mkdir()
        (origin / "server" / "app.py").write_text("v1")
        (origin / "index.html").write_text("<html>")
        (origin / "data.json").write_text("1")
        self.git(origin, "add", "."), self.git(origin, "commit", "-q", "-m", "one")
        work = pathlib.Path(tempfile.mkdtemp()) / "w"
        self.git(origin.parent, "clone", "-q", str(origin), str(work))
        (origin / "data.json").write_text("2")
        self.git(origin, "commit", "-qam", "data")
        self.assertFalse(hosting.superseded(work, "main"))
        (origin / "server" / "app.py").write_text("v0")       # a rollback of the code
        self.git(origin, "commit", "-qam", "rollback")
        self.assertTrue(hosting.superseded(work, "main"))


class CommandTest(unittest.TestCase):
    def test_without_a_key_it_says_what_is_missing(self):
        clean = {k: v for k, v in os.environ.items() if not k.startswith("SCW_")}
        with mock.patch.dict(os.environ, clean, clear=True), mock.patch("sys.stdout", new=io.StringIO()) as out:
            self.assertEqual(hosting.main(["deploy", "--env", "dev"]), 1)
        self.assertIn("SCW_ACCESS_KEY", out.getvalue())
        self.assertIn("HOSTING.md", out.getvalue())

    def test_infra_sets_every_reserved_name_or_refuses_it(self):
        main_tf = (hosting.INFRA / "main.tf").read_text()
        for name in ("SX_ENV", "SX_PUBLIC_URL", "SX_SECRET", "SX_VERSION", "SX_SITE_PUBLIC", "DATABASE_URL"):
            self.assertIn(name, main_tf)
        self.assertNotIn("SX_DEV_LOGIN", main_tf)
        self.assertNotIn('FORWARDED_ALLOW_IPS = "*"', main_tf)

    def test_the_key_is_only_used_in_jobs_bound_to_the_scaleway_environment(self):
        wf = hosting.ROOT / ".github" / "workflows"
        for f in wf.glob("*.yml"):
            text = f.read_text()
            if "secrets.SCW_" in text:
                self.assertIn("environment: scaleway", text, f.name)
        self.assertNotIn("SCW_", (wf / "staging.yml").read_text())


if __name__ == "__main__":
    unittest.main()
