"""Offline tests of the scheduled tribunal job (server/rvvb_job.py): a fake GitHub, a fake collector.

    python -m unittest server.test_rvvb_job
"""
import base64
import json
import pathlib
import unittest

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from server import rvvb_job

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


class FakeGitHub:
    """Just enough of GitHub's API: one branch, commits as whole file maps."""

    def __init__(self, files):
        self.commits = {"c0": dict(files)}
        self.main = "c0"
        self.blobs, self.trees, self.n = {}, {}, 0
        self.race = 0              # how many ref updates to refuse (someone else pushed)
        self.on_race = None
        self.seen = []

    def push_other(self, files):
        self.n += 1
        sha = "o%d" % self.n
        self.commits[sha] = dict(self.commits[self.main], **files)
        self.main = sha

    def __call__(self, req: httpx.Request) -> httpx.Response:
        p, m = req.url.path, req.method
        self.seen.append((m, p, req.headers.get("authorization", "")[:6]))
        if p.endswith("/installation"):
            return httpx.Response(200, json={"id": 7})
        if p.endswith("/access_tokens"):
            return httpx.Response(201, json={"token": "t", "expires_at": "2099-01-01T00:00:00Z"})
        if p.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": self.main}})
        if "/git/commits/" in p and m == "GET":
            return httpx.Response(200, json={"tree": {"sha": "tree-" + p.rsplit("/", 1)[1]}})
        if "/contents/" in p:
            path = p.split("/contents/", 1)[1]
            files = self.commits[req.url.params["ref"]]
            return httpx.Response(200, content=files[path]) if path in files else httpx.Response(404)
        body = json.loads(req.content or b"{}")
        if p.endswith("/git/blobs"):
            self.n += 1
            self.blobs["b%d" % self.n] = base64.b64decode(body["content"])
            return httpx.Response(201, json={"sha": "b%d" % self.n})
        if p.endswith("/git/trees"):
            base = self.commits[body["base_tree"][len("tree-"):]]
            self.n += 1
            self.trees["t%d" % self.n] = dict(base, **{e["path"]: self.blobs[e["sha"]] for e in body["tree"]})
            return httpx.Response(201, json={"sha": "t%d" % self.n})
        if p.endswith("/git/commits"):
            self.n += 1
            self.commits["c%d" % self.n] = self.trees[body["tree"]]
            self.commits["c%d" % self.n + "-parent"] = body["parents"][0]
            return httpx.Response(201, json={"sha": "c%d" % self.n})
        if p.endswith("/git/refs/heads/main"):
            if self.race:
                self.race -= 1
                if self.on_race:
                    self.on_race()
                return httpx.Response(422, json={"message": "Update is not a fast forward"})
            if self.commits[body["sha"] + "-parent"] != self.main:
                return httpx.Response(422, json={"message": "Update is not a fast forward"})
            self.main = body["sha"]
            return httpx.Response(200, json={})
        return httpx.Response(404)

    def file(self, path):
        return self.commits[self.main].get(path)


def index(rulings, done=True, walked=1000.0, finished=True):
    return {"rulings": rulings, "list": {"page": 999, "jump": 1, "done": done, "walk": 0, "walked_at": walked},
            "summary": {"names": len(rulings), "finished": finished, "list_done": done, "updated": "x"}}


class JobTest(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        patcher = mock.patch.object(rvvb_job.time, "sleep", lambda s: None)
        patcher.start()
        self.addCleanup(patcher.stop)
        start = index({"RVVB.A.2526.0001.pdf": {"url": "u1", "kept": 1, "d": "2026-01-05"}}, done=False, finished=False)
        self.gh = FakeGitHub({rvvb_job.INDEX: rvvb_job.dump(start)})
        rvvb_job._transport = httpx.MockTransport(self.gh)
        self.client = rvvb_job.GitHub("123", KEY, "o/r")

    def tearDown(self):
        rvvb_job._transport = None

    @staticmethod
    def collector(new=None, text=True):
        """Stands in for rvvb_fetch.run: finds one new ruling and writes its text."""
        def fetch(minutes, data):
            data = pathlib.Path(data)
            idx = json.loads((data / "rvvb-index.json").read_text("utf-8"))
            for n in (new or []):
                idx["rulings"][n] = {"url": "u-" + n, "kept": 1, "d": "2026-12-01"}
                if text:
                    (data / "text" / ("rvvb_" + n[:-4].replace(".", "_") + ".txt")).write_text("arrest " + n, "utf-8")
            idx["list"].update(done=True, walked_at=2000.0)
            idx["summary"] = {"names": len(idx["rulings"]), "read": len(idx["rulings"]), "kept": len(idx["rulings"]),
                              "list_done": True, "finished": True, "updated": "now"}
            (data / "rvvb-index.json").write_text(json.dumps(idx), "utf-8")
            return idx["summary"]
        return fetch

    def test_new_rulings_and_their_texts_go_to_main_in_one_commit(self):
        out = rvvb_job.run(self.client, 1, fetch=self.collector(["RVVB.A.2627.0002.pdf"]))
        self.assertEqual(out["texts"], 1)
        idx = json.loads(self.gh.file(rvvb_job.INDEX))
        self.assertIn("RVVB.A.2627.0002.pdf", idx["rulings"])
        self.assertEqual(self.gh.file("data/text/rvvb_RVVB_A_2627_0002.txt"), b"arrest RVVB.A.2627.0002.pdf")
        self.assertEqual(out["committed"], self.gh.main)

    def test_nothing_new_means_no_commit(self):
        start = index({"X.pdf": {"kept": 0}}, done=True, walked=5.0)
        self.gh.commits["c0"][rvvb_job.INDEX] = rvvb_job.dump(start)

        def fetch(minutes, data):
            idx = json.loads((pathlib.Path(data) / "rvvb-index.json").read_text())
            idx["summary"]["updated"] = "later"            # only the run time changes
            (pathlib.Path(data) / "rvvb-index.json").write_text(json.dumps(idx))
            return idx["summary"]
        out = rvvb_job.run(self.client, 1, fetch=fetch)
        self.assertIsNone(out["committed"])
        self.assertEqual(self.gh.main, "c0")

    def test_dry_run_commits_nothing(self):
        out = rvvb_job.run(self.client, 1, dry_run=True, fetch=self.collector(["RVVB.A.2627.0003.pdf"]))
        self.assertTrue(out["dry_run"])
        self.assertEqual(self.gh.main, "c0")

    def test_when_main_moves_on_both_changes_survive(self):
        # while we collect, the nightly run commits other data and someone else reads a ruling
        def other():
            idx = json.loads(self.gh.file(rvvb_job.INDEX))
            idx["rulings"]["RVVB.A.2627.0009.pdf"] = {"url": "u9", "kept": 0, "why": "before the scope date"}
            self.gh.push_other({rvvb_job.INDEX: rvvb_job.dump(idx), "data/inbox.json": b"{}"})
        self.gh.race, self.gh.on_race = 1, other
        out = rvvb_job.run(self.client, 1, fetch=self.collector(["RVVB.A.2627.0002.pdf"]))
        self.assertTrue(out["committed"])
        idx = json.loads(self.gh.file(rvvb_job.INDEX))
        self.assertIn("RVVB.A.2627.0002.pdf", idx["rulings"])      # ours
        self.assertIn("RVVB.A.2627.0009.pdf", idx["rulings"])      # theirs
        self.assertEqual(self.gh.file("data/inbox.json"), b"{}")     # their other file is kept
        self.assertEqual(idx["summary"]["names"], 3)

    def test_a_new_walk_asked_by_the_collector_meanwhile_is_kept(self):
        base = index({}, done=True, walked=1.0)
        theirs = index({}, done=False, walked=1.0, finished=False)
        ours = index({"N.pdf": {"kept": 1}}, done=True, walked=1.0)
        m = rvvb_job.merge(theirs, ours, base)
        self.assertFalse(m["list"]["done"])
        self.assertFalse(m["summary"]["finished"])
        self.assertIn("N.pdf", m["rulings"])

    def test_gives_up_when_main_never_holds_still(self):
        self.gh.race = 99
        with self.assertRaises(rvvb_job.JobError):
            rvvb_job.run(self.client, 1, fetch=self.collector(["RVVB.A.2627.0002.pdf"]))

    def test_calls_use_the_installation_token(self):
        rvvb_job.run(self.client, 1, fetch=self.collector(["RVVB.A.2627.0002.pdf"]))
        writes = [a for m, p, a in self.gh.seen if m in ("POST", "PATCH") and "/git/" in p]
        self.assertTrue(writes)
        self.assertTrue(all(a == "token " for a in writes))

    def test_missing_settings_fail_plainly(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"SX_GITHUB_APP_ID": "", "SX_GITHUB_APP_KEY": ""}):
            self.assertEqual(rvvb_job.main(["--dry-run"]), 1)


class FetchSliceTest(unittest.TestCase):
    def test_the_collector_works_in_the_folder_it_is_given(self):
        import tempfile
        import rvvb_fetch          # on the path through server.rvvb_job
        with tempfile.TemporaryDirectory() as d:
            data = pathlib.Path(d)
            (data / "text").mkdir()
            idx = index({"HHC.2526.0001.pdf": {"url": "u", "kept": 1}}, done=True, walked=9e12)
            (data / "rvvb-index.json").write_text(json.dumps(idx))
            s = rvvb_fetch.run(0.9, data)        # nothing to do: no request leaves
            self.assertTrue(s["finished"])
            self.assertEqual(json.loads((data / "rvvb-index.json").read_text())["summary"]["names"], 1)


if __name__ == "__main__":
    unittest.main()
