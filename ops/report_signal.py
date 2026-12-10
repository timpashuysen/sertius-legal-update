"""Write one signal for the operations page: a traffic light with a plain line in three languages.

    python ops/report_signal.py backups --light green --en "..." --nl "..." --fr "..." [--do-en ... --do-nl ... --do-fr ...]
                         [--link URL] [--fact key=value ...]
    python ops/report_signal.py updates --from-json /tmp/updates-signal.json

A signal is {"id", "checked_at", "light": green|amber|red, "text": {en,nl,fr}, "action": {en,nl,fr}, "link", "facts"}.
"action" says in one plain line what to do and is required unless the light is green.

Where it goes:
- with env OPS_SIGNAL_DIR set: <dir>/signals/<id>.json (a server, or a test);
- otherwise: the branch `ops-state` of this repository, file signals/<id>.json, committed and pushed with retries
  (needs a token with contents: write; in a workflow the checkout's own token is used).
ops/health.py reads it on its next check; the page shows it; a red signal sends an alert.
"""
import argparse, json, os, pathlib, re, subprocess, sys, tempfile, time
from datetime import datetime, timezone

LIGHTS = ("green", "amber", "red")
LANGS = ("en", "nl", "fr")
BRANCH = "ops-state"


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check(sig):
    """Returns the signal cleaned up, or raises ValueError with a plain reason."""
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", str(sig.get("id", ""))):
        raise ValueError("id must be lowercase letters, digits or dashes")
    if sig.get("light") not in LIGHTS:
        raise ValueError("light must be one of " + ", ".join(LIGHTS))
    out = {"id": sig["id"], "checked_at": sig.get("checked_at") or now_iso(), "light": sig["light"]}
    for part in ("text", "action"):
        v = sig.get(part) or {}
        if not isinstance(v, dict):
            raise ValueError(part + " must be an object with en, nl and fr")
        v = {k: str(v.get(k) or "").strip() for k in LANGS}
        if part == "text" and not all(v.values()):
            raise ValueError("text needs en, nl and fr")
        if part == "action" and sig["light"] != "green" and not all(v.values()):
            raise ValueError("a light that is not green needs an action in en, nl and fr")
        if any(v.values()):
            out[part] = v
    if sig.get("link"):
        if not str(sig["link"]).startswith("https://"):
            raise ValueError("link must start with https://")
        out["link"] = sig["link"]
    if sig.get("facts"):
        if not isinstance(sig["facts"], dict):
            raise ValueError("facts must be an object")
        out["facts"] = sig["facts"]
    return out


def git(*a, cwd=None):
    return subprocess.run(("git",) + a, cwd=cwd, check=True, capture_output=True, text=True).stdout


def push(sig, tries=5):
    """Commits signals/<id>.json on the ops-state branch, in a throwaway worktree, retrying when another writer won."""
    with tempfile.TemporaryDirectory() as tmp:
        wt = pathlib.Path(tmp) / "state"
        for i in range(tries):
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)], capture_output=True)
            if subprocess.run(["git", "fetch", "-q", "origin", BRANCH], capture_output=True).returncode == 0:
                git("worktree", "add", "-q", "--detach", str(wt), "FETCH_HEAD")
            else:  # first writer: start the branch empty
                git("worktree", "add", "-q", "--detach", str(wt))
                git("checkout", "-q", "--orphan", "ops-state-new", cwd=wt)
                git("rm", "-rq", "--cached", ".", cwd=wt)
                for p in wt.iterdir():
                    if p.name != ".git":
                        subprocess.run(["rm", "-rf", str(p)])
            f = wt / "signals" / (sig["id"] + ".json")
            f.parent.mkdir(exist_ok=True)
            f.write_text(json.dumps(sig, ensure_ascii=False, indent=1) + "\n")
            git("add", "signals", cwd=wt)
            if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=wt).returncode == 0:
                return
            git("-c", "user.name=sertius-monitor", "-c", "user.email=actions@users.noreply.github.com",
                "commit", "-q", "-m", "Signal " + sig["id"] + ": " + sig["light"], cwd=wt)
            if subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/" + BRANCH], cwd=wt, capture_output=True).returncode == 0:
                subprocess.run(["git", "worktree", "remove", "--force", str(wt)], capture_output=True)
                return
            time.sleep(2 + 3 * i)
        raise SystemExit("could not push the signal to " + BRANCH)


def write(sig):
    sig = check(sig)
    d = os.environ.get("OPS_SIGNAL_DIR")
    if d:
        f = pathlib.Path(d) / "signals" / (sig["id"] + ".json")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(sig, ensure_ascii=False, indent=1) + "\n")
    else:
        push(sig)
    return sig


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("id")
    p.add_argument("--from-json")
    p.add_argument("--light", choices=LIGHTS)
    for k in LANGS:
        p.add_argument("--" + k)
        p.add_argument("--do-" + k)
    p.add_argument("--link")
    p.add_argument("--fact", action="append", default=[])
    a = p.parse_args(argv)
    if a.from_json:
        sig = json.loads(pathlib.Path(a.from_json).read_text())
        sig["id"] = a.id
    else:
        facts = {}
        for kv in a.fact:
            k, _, v = kv.partition("=")
            try:
                facts[k] = json.loads(v)
            except ValueError:
                facts[k] = v
        sig = {"id": a.id, "light": a.light, "text": {k: getattr(a, k) for k in LANGS},
               "action": {k: getattr(a, "do_" + k) for k in LANGS}, "link": a.link, "facts": facts}
    try:
        sig = write(sig)
    except ValueError as e:
        sys.exit("signal refused: " + str(e))
    print("signal " + sig["id"] + ": " + sig["light"])


if __name__ == "__main__":
    main()
