"""Scheduled job in production (Scaleway Serverless Jobs): collects rulings of the Flemish permit tribunal.

dbrc.be refuses GitHub's servers, so this part of the collection cannot run in the GitHub workflow. This job
takes over from the scheduled Claude task that did it before. No AI is involved.

Each run:
1. reads data/rvvb-index.json from the repository's main branch (GitHub API, as the release app);
2. runs one slice of pipeline/rvvb_fetch.py on a copy of it in a folder of its own (one request to dbrc.be
   every 10 seconds, as the site's robots.txt asks);
3. if something changed, commits the index and any new ruling texts (data/text/rvvb_*.txt) to main in one
   commit. If main moved on meanwhile, it merges: the newest state of each ruling wins, and our list walk wins.

    python -m server.rvvb_job                 # what the Scaleway job runs
    python -m server.rvvb_job --dry-run       # collect, but only print what would be committed

Settings (environment):
    SX_GITHUB_APP_ID, SX_GITHUB_APP_KEY   the release app (Contents: write), from Secret Manager
    SX_GITHUB_REPO                       owner/name, default timpashuysen/sertius-legal-update
    RVVB_MINUTES                         length of one slice, default 50
The run fails (exit code 1) when the tribunal or GitHub cannot be reached, so Scaleway shows a failed run.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import sys
import tempfile
import time

import httpx
import jwt

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

API = "https://api.github.com"
DEFAULT_REPO = "timpashuysen/sertius-legal-update"
BRANCH = "main"
INDEX = "data/rvvb-index.json"
TEXT_PREFIX = "rvvb_"
TRIES = 5

_transport: httpx.BaseTransport | None = None   # tests put an httpx.MockTransport here


class JobError(Exception):
    pass


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S ") + msg, flush=True)


# ---------------------------------------------------------------- GitHub, as the release app

class GitHub:
    def __init__(self, app_id: str, key: str, repo: str):
        if "\\n" in key and "\n" not in key:
            key = key.replace("\\n", "\n")       # PEM pasted into a one-line variable
        self.repo = repo
        self.http = httpx.Client(base_url=API, timeout=60, transport=_transport,
                                 headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                                          "User-Agent": "sertius-rvvb-job"})
        now = int(time.time())
        try:
            token = jwt.encode({"iat": now - 60, "exp": now + 540, "iss": str(app_id)}, key, algorithm="RS256")
        except Exception as e:
            raise JobError("SX_GITHUB_APP_KEY is not a valid private key.") from e
        auth = {"Authorization": "Bearer " + token}
        inst = self.check(self.http.get(f"/repos/{repo}/installation", headers=auth), "finding the app installation")
        tok = self.check(self.http.post(f"/app/installations/{inst['id']}/access_tokens", headers=auth), "getting a token")
        self.http.headers["Authorization"] = "token " + tok["token"]

    @staticmethod
    def check(r: httpx.Response, what: str):
        if r.status_code >= 300:
            raise JobError(f"GitHub refused {what}: HTTP {r.status_code} {r.text[:200]}")
        return r.json() if r.content else {}

    def head(self) -> tuple[str, str]:
        ref = self.check(self.http.get(f"/repos/{self.repo}/git/ref/heads/{BRANCH}"), "reading main")
        sha = ref["object"]["sha"]
        commit = self.check(self.http.get(f"/repos/{self.repo}/git/commits/{sha}"), "reading main's commit")
        return sha, commit["tree"]["sha"]

    def read(self, path: str, ref: str) -> bytes | None:
        r = self.http.get(f"/repos/{self.repo}/contents/{path}", params={"ref": ref},
                          headers={"Accept": "application/vnd.github.raw"})
        if r.status_code == 404:
            return None
        if r.status_code >= 300:
            raise JobError(f"GitHub refused reading {path}: HTTP {r.status_code}")
        return r.content

    def commit(self, files: dict[str, bytes], message: str, parent: str, tree: str) -> str | None:
        """One commit with these files on top of parent. None when main moved on (the caller merges and retries)."""
        entries = []
        for path, data in sorted(files.items()):
            blob = self.check(self.http.post(f"/repos/{self.repo}/git/blobs", json={
                "content": base64.b64encode(data).decode(), "encoding": "base64"}), "storing " + path)
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        new_tree = self.check(self.http.post(f"/repos/{self.repo}/git/trees", json={"base_tree": tree, "tree": entries}),
                              "making the tree")
        c = self.check(self.http.post(f"/repos/{self.repo}/git/commits", json={
            "message": message, "tree": new_tree["sha"], "parents": [parent]}), "making the commit")
        r = self.http.patch(f"/repos/{self.repo}/git/refs/heads/{BRANCH}", json={"sha": c["sha"], "force": False})
        if r.status_code == 422:
            return None
        self.check(r, "moving main")
        return c["sha"]


# ---------------------------------------------------------------- the index

def stable(idx: dict) -> str:
    """The index without its run timestamp, to tell whether a run changed anything."""
    s = dict(idx)
    s["summary"] = {k: v for k, v in (idx.get("summary") or {}).items() if k != "updated"}
    return json.dumps(s, sort_keys=True, ensure_ascii=False)


def merge(theirs: dict, ours: dict, base: dict) -> dict:
    """main's index changed while we ran (the collector marks the list for a new walk; another writer may have
    read rulings). Rulings we changed take our state, the others keep main's; our list walk and summary win,
    unless main asked for a new walk that we did not start."""
    out = dict(theirs)
    rulings = dict(theirs.get("rulings") or {})
    base_r = base.get("rulings") or {}
    for name, r in (ours.get("rulings") or {}).items():
        if base_r.get(name) != r or name not in rulings:
            rulings[name] = r
    out["rulings"] = rulings
    t_list, b_list = theirs.get("list") or {}, base.get("list") or {}
    out["list"] = t_list if (t_list != b_list and not t_list.get("done")) else ours.get("list", t_list)
    rs = rulings.values()
    out["summary"] = dict(ours.get("summary") or {}, names=len(rulings), read=sum("kept" in r for r in rs),
                          kept=sum(r.get("kept", 0) for r in rs))
    if not out["list"].get("done"):
        out["summary"].update(list_done=False, finished=False)
    return out


def dump(idx: dict) -> bytes:
    return json.dumps(idx, ensure_ascii=False, indent=0).encode("utf-8")   # as rvvb_fetch.py writes it


# ---------------------------------------------------------------- one run

def run(gh: GitHub, minutes: float, dry_run: bool = False, fetch=None) -> dict:
    if fetch is None:
        import rvvb_fetch
        fetch = rvvb_fetch.run
    parent, tree = gh.head()
    raw = gh.read(INDEX, parent)
    base = json.loads(raw) if raw else {"rulings": {}}
    with tempfile.TemporaryDirectory() as tmp:
        data = pathlib.Path(tmp) / "data"
        (data / "text").mkdir(parents=True)
        (data / "rvvb-index.json").write_bytes(raw or dump(base))
        log("collecting for up to %.0f minutes from %s" % (minutes, parent[:10]))
        summary = fetch(minutes, data)
        log("summary: " + json.dumps(summary))
        ours = json.loads((data / "rvvb-index.json").read_text("utf-8"))
        texts = {"data/text/" + f.name: f.read_bytes() for f in sorted((data / "text").glob(TEXT_PREFIX + "*.txt"))}
    if stable(ours) == stable(base) and not texts:
        log("nothing new: no commit")
        return {"committed": None, "summary": summary, "texts": 0}
    msg = "RvVb collection (Scaleway): %s names, %s read, %s kept" % (summary.get("names"), summary.get("read"), summary.get("kept"))
    if dry_run:
        log("dry run: would commit %s and %d text(s)" % (INDEX, len(texts)))
        return {"committed": None, "summary": summary, "texts": len(texts), "dry_run": True}
    idx = ours
    for attempt in range(TRIES):
        files = dict(texts)
        files[INDEX] = dump(idx)
        sha = gh.commit(files, msg, parent, tree)
        if sha:
            log("committed %s: %s" % (sha[:10], msg))
            return {"committed": sha, "summary": idx.get("summary"), "texts": len(texts)}
        log("main moved on; merging and trying again")
        time.sleep(2 + 3 * attempt)
        parent, tree = gh.head()
        now = gh.read(INDEX, parent)
        idx = merge(json.loads(now) if now else {"rulings": {}}, ours, base)
    raise JobError("main kept moving; gave up after %d tries" % TRIES)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--minutes", type=float, default=float(os.environ.get("RVVB_MINUTES") or 50))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    app_id, key = os.environ.get("SX_GITHUB_APP_ID", "").strip(), os.environ.get("SX_GITHUB_APP_KEY", "").strip()
    repo = os.environ.get("SX_GITHUB_REPO", "").strip() or DEFAULT_REPO
    try:
        if not app_id or not key:
            raise JobError("SX_GITHUB_APP_ID and SX_GITHUB_APP_KEY must be set (Secret Manager, /sertius/production).")
        result = run(GitHub(app_id, key, repo), a.minutes, a.dry_run)
    except (JobError, OSError, httpx.HTTPError) as e:
        log("FAILED: %s" % e)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
