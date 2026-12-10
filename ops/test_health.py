"""Offline tests for the operations checks (ops/health.py) and signals (ops/report_signal.py).

    python -m unittest discover -s ops -p "test_*.py"
"""
import json, os, pathlib, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import health, report_signal as sig_mod   # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "ops/monitor.json").read_text())
NOW = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)


def iso(**d):
    return (NOW - timedelta(**d)).strftime("%Y-%m-%dT%H:%M:%SZ")


def status(**sources):
    base = {k: {"ok": True} for k in health.SOURCES}
    base.update(sources)
    return {"ran": iso(minutes=40), "sources": base, "newest": {k: "2026-12-09" for k in health.SOURCES}}


def run(conclusion="success", **d):
    return {"status": "completed", "conclusion": conclusion, "updated_at": iso(**(d or {"minutes": 40})), "html_url": "https://github.com/x/y/actions/runs/1"}


def by_id(h):
    return {x["id"]: x for x in h["lights"]}


def evaluate(ctx, costs=None):
    ctx.setdefault("probes", [{"path": "", "ok": True, "why": ""}])
    return health.evaluate(ctx, CFG, NOW, costs or {})


class Texts(unittest.TestCase):
    def test_every_text_in_three_languages(self):
        for k, v in health.T.items():
            if k == "title":
                for t in v.values():
                    self.assertEqual(set(t), set(health.LANGS))
            else:
                self.assertEqual(set(v), set(health.LANGS), k)
        for k, v in CFG["known_issues"].items():
            self.assertEqual(set(v), set(health.LANGS))

    def test_all_lights_have_texts_in_three_languages(self):
        h = evaluate({"status": status(staatsblad={"ok": False, "failing_since": iso(days=1), "failed_runs": 30}), "runs": [run()]})
        self.assertEqual([x["id"] for x in h["lights"]], list(health.ORDER))
        for x in h["lights"]:
            for part in ("title", "text") + (("action",) if x["light"] in ("red", "amber") else ()):
                self.assertEqual(set(x[part]), set(health.LANGS), (x["id"], part))
                for l in health.LANGS:
                    self.assertTrue(x[part][l] and "{" not in x[part][l], (x["id"], part, l))


class Lights(unittest.TestCase):
    def test_site(self):
        self.assertEqual(by_id(evaluate({}))["site"]["light"], "green")
        x = by_id(evaluate({"probes": [{"path": "", "ok": True, "why": ""}, {"path": "data/status.json", "ok": False, "why": "HTTP 404"}]}))["site"]
        self.assertEqual(x["light"], "red")
        self.assertIn("HTTP 404", x["text"]["en"])
        self.assertEqual(by_id(evaluate({"probes": []}))["site"]["light"], "grey")

    def test_runs(self):
        st = status()
        self.assertEqual(by_id(evaluate({"status": st, "runs": [run()]}))["run"]["light"], "green")
        self.assertEqual(by_id(evaluate({"status": st, "runs": [run("failure"), run()]}))["run"]["light"], "amber")
        x = by_id(evaluate({"status": st, "runs": [run("failure"), run("failure"), run()]}))["run"]
        self.assertEqual(x["light"], "red")
        self.assertIn("2 runs", x["text"]["en"])
        self.assertTrue(x["link"].startswith("https://"))
        # a cancelled run is not a failure
        self.assertEqual(by_id(evaluate({"status": st, "runs": [run("cancelled"), run()]}))["run"]["light"], "green")
        st["ran"] = iso(hours=5)
        self.assertEqual(by_id(evaluate({"status": st, "runs": [run(hours=5)]}))["run"]["light"], "amber")
        st["ran"] = iso(hours=9)
        self.assertEqual(by_id(evaluate({"status": st, "runs": [run(hours=9)]}))["run"]["light"], "red")
        self.assertEqual(by_id(evaluate({}))["run"]["light"], "grey")

    def test_sources(self):
        x = by_id(evaluate({"status": status()}))["sources"]
        self.assertEqual(x["light"], "green")
        self.assertIn("All 9", x["text"]["en"])
        # one failed run: amber, retried
        x = by_id(evaluate({"status": status(eurlex={"ok": False, "failed_runs": 1})}))["sources"]
        self.assertEqual(x["light"], "amber")
        # failing for longer than 12 hours: red
        x = by_id(evaluate({"status": status(eurlex={"ok": False, "failed_runs": 7, "failing_since": iso(hours=13)})}))["sources"]
        self.assertEqual(x["light"], "red")
        self.assertIn("EUR-Lex", x["text"]["en"])
        # failing several runs but only for a few hours: amber
        self.assertEqual(by_id(evaluate({"status": status(eurlex={"ok": False, "failed_runs": 2, "failing_since": iso(hours=3)})}))["sources"]["light"], "amber")
        # quiet for longer than usual
        st = status()
        st["newest"]["eurlex"] = "2026-11-20"
        self.assertEqual(by_id(evaluate({"status": st}))["sources"]["light"], "amber")

    def test_staatsblad_known_issue(self):
        st = status(staatsblad={"ok": False, "failing_since": iso(days=1), "failed_runs": 30, "index_stalled_since": "2026-11-23"})
        x = by_id(evaluate({"status": st}))["sources"]
        self.assertEqual(x["light"], "red")
        self.assertIn("Etaamb", x["text"]["en"])
        self.assertIn("Moniteur belge", x["text"]["fr"])
        self.assertIn("decision", x["action"]["en"])
        self.assertEqual([d["id"] for d in x["details"] if d["light"] == "red"], ["staatsblad"])

    def test_release(self):
        b = {"passed": True, "commits": [{"short": "a"}, {"short": "b"}], "run_url": "https://github.com/x"}
        x = by_id(evaluate({"build": b}))["release"]
        self.assertEqual(x["light"], "blue")
        self.assertIn("2 changes", x["text"]["en"])
        b["passed"] = False
        self.assertEqual(by_id(evaluate({"build": b}))["release"]["light"], "amber")
        rel = {"releases": [{"id": "release-4", "number": 4, "kind": "rollback", "restores": "release-3", "by": "automatic check", "at": iso(hours=1)}]}
        x = by_id(evaluate({"build": {"commits": []}, "releases": rel}))["release"]
        self.assertEqual(x["light"], "red")
        rel["releases"][0].update(kind="promote", by="Tim")
        x = by_id(evaluate({"build": {"commits": []}, "releases": rel}))["release"]
        self.assertEqual(x["light"], "green")
        self.assertIn("release 4", x["text"]["en"])

    def test_signals(self):
        s = {"id": "backups", "light": "green", "checked_at": iso(hours=3), "text": {"en": "Backup ok", "nl": "Back-up ok", "fr": "Sauvegarde ok"}}
        x = by_id(evaluate({"signals": {"backups": s}}))["backups"]
        self.assertEqual((x["light"], x["text"]["en"]), ("green", "Backup ok"))
        s["checked_at"] = iso(days=3)
        x = by_id(evaluate({"signals": {"backups": s}}))["backups"]
        self.assertEqual(x["light"], "red")
        self.assertIn("stopped", x["text"]["en"])
        self.assertEqual(by_id(evaluate({}))["backups"]["light"], "amber")
        s2 = dict(s, id="mail", checked_at=iso(hours=1))
        self.assertEqual(by_id(evaluate({"signals": {"mail": s2}}))["mail"]["light"], "green")

    def test_updates_from_maintenance_file(self):
        self.assertEqual(by_id(evaluate({}))["updates"]["light"], "grey")
        x = by_id(evaluate({"maintenance": {"summary": {"light": "r", "vulnerable": 2, "waiting": 1, "checked_at": iso(hours=2)}}}))["updates"]
        self.assertEqual(x["light"], "red")
        self.assertIn("2 known", x["text"]["en"])
        x = by_id(evaluate({"maintenance": {"summary": {"light": "g", "checked_at": iso(days=4)}}}))["updates"]
        self.assertEqual(x["light"], "red")
        # a signal wins over the file
        s = {"light": "amber", "checked_at": iso(hours=1), "text": {"en": "a", "nl": "b", "fr": "c"}, "action": {"en": "a", "nl": "b", "fr": "c"}}
        self.assertEqual(by_id(evaluate({"signals": {"updates": s}, "maintenance": {"summary": {"light": "r"}}}))["updates"]["light"], "amber")


class Keys(unittest.TestCase):
    def reg(self, **k):
        base = {"id": "k1", "name": "Deploy key", "where": "GitHub", "expires": None,
                "renew": {"en": "Make a new one", "nl": "Maak een nieuwe", "fr": "Créez-en une"}}
        base.update(k)
        return {"warn_days": 30, "red_days": 14, "keys": [base]}

    def light(self, **k):
        return by_id(evaluate({"keys": self.reg(**k)}))["keys"]

    def test_registry_file(self):
        reg = json.loads((ROOT / "ops/keys.json").read_text())
        for k in reg["keys"]:
            for part in ("what", "renew"):
                self.assertIn(part, k, k["id"])
                self.assertEqual(set(k[part]), set(health.LANGS), k["id"])
            self.assertNotIn("value", k)
        x = by_id(evaluate({"keys": reg}))["keys"]
        self.assertIn(x["light"], ("green", "amber", "red"))

    def test_expiry(self):
        self.assertEqual(self.light(expires="2027-06-01")["light"], "green")
        x = self.light(expires="2027-01-05")       # 26 days ahead
        self.assertEqual((x["light"], x["action"]["en"]), ("amber", "Make a new one"))
        self.assertIn("26 days", x["text"]["en"])
        self.assertEqual(self.light(expires="2026-12-20")["light"], "red")
        x = self.light(expires="2026-12-01")
        self.assertEqual(x["light"], "red")
        self.assertIn("expired", x["text"]["en"])
        self.assertEqual(self.light(expires="2027-01-25", warn_days=60)["light"], "amber")

    def test_rotation_and_no_expiry(self):
        self.assertEqual(self.light(rotate_every_days=90, created="2026-10-01")["light"], "amber")
        self.assertEqual(self.light(rotate_by="2026-12-15")["light"], "red")
        x = self.light()
        self.assertEqual(x["light"], "green")
        self.assertIn("none of them expires", x["text"]["en"])
        self.assertEqual(self.light(status="planned", expires="2026-12-11")["light"], "grey")

    def test_missing_renew_steps_or_name(self):
        reg = self.reg(expires="2026-12-12")
        del reg["keys"][0]["renew"]
        reg["keys"].append({"id": "noname", "expires": "2026-12-12"})
        x = by_id(evaluate({"keys": reg}))["keys"]
        self.assertEqual(x["light"], "red")
        self.assertIn("ops/keys.json", x["action"]["en"])
        self.assertEqual([d["id"] for d in x["details"]], ["k1"])

    def test_alert_per_key(self):
        h = evaluate({"keys": self.reg(expires="2026-12-12")})
        acts, _ = health.plan_alerts(h, {}, CFG, NOW)
        self.assertEqual([a[1] for a in acts], ["key k1"])
        self.assertIn("Make a new one", health.message("open", acts[0][2], None, CFG, "en")[1])


class Costs(unittest.TestCase):
    def proc(self, at, a, w):
        return {"assessment": {"recent": [{"at": at}], "api": {"usd": a}}, "writer": {"api": {"usd": w}}}

    def test_each_run_counted_once(self):
        c = {}
        ctx = {"processing": self.proc(iso(hours=1), 2.0, 1.5), "groups": {"key": "k", "updated": "2026-12-10", "api": {"usd": 0.5}}}
        health.record_costs(ctx, c, NOW)
        health.record_costs(ctx, c, NOW)   # the same files again: nothing added
        self.assertEqual(round(sum(v["usd"] for v in c["runs"].values()), 2), 4.0)
        health.record_costs({"processing": self.proc(iso(minutes=10), 1.0, 0)}, c, NOW)
        self.assertEqual(round(sum(v["usd"] for v in c["runs"].values()), 2), 5.0)

    def test_limits(self):
        def light(usd, **ago):
            c = {"runs": {"a": {"at": iso(**ago), "usd": usd}}}
            return by_id(evaluate({"processing": {}}, c))["costs"]
        self.assertEqual(light(3, hours=1)["light"], "green")
        self.assertEqual(light(21, hours=1)["light"], "amber")
        x = light(26, hours=1)
        self.assertEqual(x["light"], "red")
        self.assertIn("26.00", x["text"]["en"])
        self.assertEqual(light(26, days=40)["light"], "green")   # last month


class Alerts(unittest.TestCase):
    def health(self, **colors):
        lights = []
        for id in health.ORDER:
            c = colors.get(id, "green")
            x = {"id": id, "light": c, "title": health.T["title"][id], "text": {l: id + " " + c for l in health.LANGS}}
            if c == "red":
                x["action"] = {l: "do it" for l in health.LANGS}
            lights.append(x)
        return {"lights": lights}

    def test_open_remind_close(self):
        acts, st = health.plan_alerts(self.health(run="red"), {}, CFG, NOW)
        self.assertEqual([(a[0], a[1]) for a in acts], [("open", "run")])
        sent = []

        class Fake:
            def send(self, kind, key, title, body, prev):
                sent.append((kind, title, body))
                return {"issue": 12}
        st = health.send_alerts(acts, st, CFG, NOW, Fake(), log=lambda *a: None)
        self.assertEqual(st["open"]["run"]["issue"], 12)
        self.assertIn("What to do: do it", sent[0][2])
        self.assertIn("ops.html", sent[0][2])
        # still red the next check: nothing sent
        acts, st = health.plan_alerts(self.health(run="red"), st, CFG, NOW + timedelta(hours=1))
        self.assertEqual(acts, [])
        # a week later: one reminder
        acts, st = health.plan_alerts(self.health(run="red"), st, CFG, NOW + timedelta(days=7, hours=1))
        self.assertEqual([a[0] for a in acts], ["remind"])
        # back to green: close
        acts, st = health.plan_alerts(self.health(), st, CFG, NOW + timedelta(days=8))
        self.assertEqual([(a[0], a[1]) for a in acts], [("close", "run")])
        st = health.send_alerts(acts, st, CFG, NOW, Fake(), log=lambda *a: None)
        self.assertEqual(st["open"], {})
        self.assertTrue(sent[-1][1].startswith("Solved"))

    def test_site_needs_two_checks(self):
        acts, st = health.plan_alerts(self.health(site="red"), {}, CFG, NOW)
        self.assertEqual(acts, [])
        acts, st = health.plan_alerts(self.health(site="red"), st, CFG, NOW)
        self.assertEqual([a[1] for a in acts], ["site"])
        # a blip that recovers forgets the count
        acts, st = health.plan_alerts(self.health(site="red"), {}, CFG, NOW)
        acts, st = health.plan_alerts(self.health(), st, CFG, NOW)
        acts, st = health.plan_alerts(self.health(site="red"), st, CFG, NOW)
        self.assertEqual(acts, [])

    def test_sources_alert_one_by_one(self):
        st = status(staatsblad={"ok": False, "failing_since": iso(days=1), "failed_runs": 30},
                    eurlex={"ok": False, "failing_since": iso(days=1), "failed_runs": 9})
        h = evaluate({"status": st})
        acts, _ = health.plan_alerts(h, {}, CFG, NOW)
        self.assertEqual(sorted(a[1] for a in acts), ["source eurlex", "source staatsblad"])

    def test_failed_send_is_retried(self):
        acts, st = health.plan_alerts(self.health(costs="red"), {}, CFG, NOW)

        class Broken:
            def send(self, *a):
                raise OSError("no network")
        st = health.send_alerts(acts, st, CFG, NOW, Broken(), log=lambda *a: None)
        self.assertEqual(st["open"], {})
        acts, st = health.plan_alerts(self.health(costs="red"), st, CFG, NOW)
        self.assertEqual([a[0] for a in acts], ["open"])

    def test_issue_channel(self):
        calls = []
        ch = health.Issues("x/y", "t", "timpashuysen")
        ch.call = lambda m, p, b=None: calls.append((m, p, b)) or {"number": 5}
        self.assertEqual(ch.send("open", "run", "Alert: X", "body", None), {"issue": 5})
        self.assertIn("@timpashuysen", calls[0][2]["body"])
        ch.send("close", "run", "Solved", "ok", {"issue": 5})
        self.assertEqual([c[:2] for c in calls[1:]], [("POST", "issues/5/comments"), ("PATCH", "issues/5")])

    def test_channel_choice(self):
        self.assertIsInstance(health.channel(CFG, {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "x/y"}), health.Issues)
        self.assertIsInstance(health.channel(CFG, {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "x/y", "SMTP_HOST": "h", "ALERT_TO": "a", "ALERT_FROM": "b"}), health.Mail)
        self.assertIsNone(health.channel(CFG, {}))


class Signals(unittest.TestCase):
    def test_check(self):
        ok = {"id": "backups", "light": "amber", "text": {"en": "a", "nl": "b", "fr": "c"}, "action": {"en": "a", "nl": "b", "fr": "c"}}
        out = sig_mod.check(ok)
        self.assertIn("checked_at", out)
        for bad in ({**ok, "id": "Bad id"}, {**ok, "light": "yellow"}, {**ok, "text": {"en": "a"}},
                    {**ok, "action": None}, {**ok, "link": "http://x"}):
            with self.assertRaises(ValueError):
                sig_mod.check(bad)
        self.assertNotIn("action", sig_mod.check({**ok, "light": "green", "action": None}))

    def test_write_to_folder_and_read_back(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["OPS_SIGNAL_DIR"] = d
            try:
                f = pathlib.Path(d) / "in.json"
                f.write_text(json.dumps({"light": "red", "text": {"en": "a", "nl": "b", "fr": "c"}, "action": {"en": "x", "nl": "y", "fr": "z"}, "facts": {"vulnerable": 1}}))
                sig_mod.main(["updates", "--from-json", str(f)])
                sig_mod.main(["backups", "--light", "green", "--en", "a", "--nl", "b", "--fr", "c", "--fact", "restore_ok=true"])
            finally:
                del os.environ["OPS_SIGNAL_DIR"]
            ctx = health.gather(ROOT, d, CFG, {}, offline=True)
            self.assertEqual(sorted(ctx["signals"]), ["backups", "updates"])
            self.assertIs(ctx["signals"]["backups"]["facts"]["restore_ok"], True)
            h = health.evaluate(ctx, CFG, datetime.now(timezone.utc), {})
            self.assertEqual(by_id(h)["updates"]["light"], "red")


if __name__ == "__main__":
    unittest.main()
