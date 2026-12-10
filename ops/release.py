"""Staging and promotion steps, run by the workflows (see ops/RELEASE.md). Standard library only.

    python ops/release.py preview  --src DIR --out staging        staging preview from a staging checkout
    python ops/release.py report   --checks pipeline=passed,...  writes staging/build.json
    python ops/release.py promote  --sha SHA --by NAME [--note TEXT] [--can-push-workflows]
    python ops/release.py rollback --release release-N --by NAME [--note TEXT] [--can-push-workflows]

Run from a checkout of main with full history and a remote "origin". promote and rollback commit and
push to main themselves (retrying when the pipeline pushed data in between), tag the release, record it
in ops/releases.json and print the changed areas as "changed=pipeline,site,..." on the last line.
"""
import argparse, datetime, json, os, pathlib, re, subprocess, sys

ROOT = pathlib.Path.cwd()
RELEASES = "ops/releases.json"
BUILD = "staging/build.json"
# never part of code: produced by the pipeline, by the staging workflow, or by these steps
NOT_CODE = ("data", "staging", RELEASES)
PATHSPEC = ["--", "."] + [":(exclude)%s" % p for p in NOT_CODE]


class Stop(Exception):
    """A refusal with a plain reason; the workflow shows it as an error."""


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        raise Stop("git %s failed: %s" % (" ".join(args[:2]), (r.stderr or r.stdout).strip()))
    return r.stdout.strip()


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path, default):
    p = ROOT / path
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def write_json(path, obj):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", "utf-8")


def commits(rng):
    out = git("log", "--no-merges", "--format=%H%x1f%an%x1f%aI%x1f%s", rng, *PATHSPEC)
    rows = []
    for line in filter(None, out.splitlines()):
        sha, author, date, msg = line.split("\x1f", 3)
        rows.append({"sha": sha, "short": sha[:7], "message": msg, "author": author, "date": date})
    return rows


def files(rng):
    out = git("diff", "--name-status", "--no-renames", rng, *PATHSPEC)
    return [{"path": l.split("\t", 1)[1], "status": l.split("\t", 1)[0][0]} for l in out.splitlines() if "\t" in l]


def areas(paths):
    names = set()
    for p in paths:
        names.add("pipeline" if p.startswith("pipeline/") else "database" if p.startswith("db/")
                  else "workflows" if p.startswith(".github/") else "server" if p.startswith("server/")
                  else "site" if p.startswith("site/") or p.endswith(".html") else "other")
    return sorted(names)


# ---------------------------------------------------------------- staging


BANNER = ('<div style="position:sticky;top:0;z-index:9999;background:#b45309;color:#fff;font:600 13px/1.4 Inter,'
          'system-ui,sans-serif;padding:6px 12px;text-align:center">STAGING %s &middot; not production &middot; '
          '<a href="../" style="color:#fff">production site</a></div>')


def preview(src, out):
    """The staging site under /staging/: staging code reading production data one level up."""
    src, out = pathlib.Path(src), ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=src, capture_output=True, text=True).stdout.strip()
    for name in ("index.html", "compliance.html"):
        if not (src / name).exists():
            continue
        h = (src / name).read_text("utf-8")
        h = re.sub(r"""(["'])(data|flags)/""", r"\1../\2/", h)
        h = h.replace("<head>", '<head>\n<meta name="robots" content="noindex,nofollow">', 1)
        h = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + BANNER % sha, h, count=1)
        (out / name).write_text(h, "utf-8")
    print("preview written to %s for staging %s" % (out, sha))


def report(checks, run_url):
    st, mn = git("rev-parse", "origin/staging"), git("rev-parse", "origin/main")
    rng = "origin/main...origin/staging"
    chk = dict(c.split("=", 1) for c in checks.split(",") if "=" in c)
    write_json(BUILD, {
        "sha": st, "short": st[:7], "built_at": now(), "passed": bool(chk) and all(v == "passed" for v in chk.values()),
        "checks": chk, "run_url": run_url, "base": mn,
        "commits": commits("origin/main..origin/staging"), "files": files(rng)})
    print("build.json: staging %s, checks %s" % (st[:7], chk))


# ---------------------------------------------------------------- releases


def push_main(tag):
    r = subprocess.run(["git", "push", "--atomic", "origin", "HEAD:refs/heads/main", "refs/tags/%s" % tag],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode == 0


def record(entry, message):
    """Second commit of a release: its entry in ops/releases.json, with the sha of the release commit."""
    data = read_json(RELEASES, {"releases": []})
    data["releases"].insert(0, entry)
    write_json(RELEASES, data)
    git("add", RELEASES)
    git("commit", "-q", "-m", message)


def next_number():
    rel = read_json(RELEASES, {"releases": []})["releases"]
    tags = [int(t[8:]) for t in git("tag", "--list", "release-*").split() if t[8:].isdigit()]
    return max([r.get("number", 0) for r in rel] + tags + [0]) + 1


def guard_workflows(changed, can_push_workflows):
    wf = [p for p in changed if p.startswith(".github/workflows/")]
    if wf and not can_push_workflows:
        raise Stop("This release changes workflow files (%s). GitHub only lets the release app push those: "
                   "add the release app (RELEASE_APP_ID and RELEASE_APP_KEY, see ops/RELEASE.md) and try again."
                   % ", ".join(wf))


def attempt(make, tries=5):
    """Builds the release on the newest main and pushes; if the pipeline pushed in between, starts over."""
    for i in range(tries):
        git("fetch", "-q", "--tags", "origin", "main", "staging")
        git("checkout", "-q", "-B", "main", "origin/main")
        git("reset", "-q", "--hard", "origin/main")
        tag, changed = make(first=(i == 0))
        if push_main(tag):
            return tag, changed
        git("tag", "-d", tag, check=False)
        print("main moved while releasing; trying again on the newest main", file=sys.stderr)
    raise Stop("Could not push to main after %d tries." % tries)


def run_tests():
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "pipeline", "-p", "test_*.py"],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:], file=sys.stderr)
        raise Stop("The offline tests fail on the merged code, so nothing was promoted.")


def promote(sha, by, note, run_url, can_push_workflows, test=True):
    sha = sha.strip().lower()

    def make(first):
        staging = git("rev-parse", "origin/staging")
        if staging != sha:
            raise Stop("Staging is now at %s, not at %s which was reviewed. Reload the release page." % (staging[:7], sha[:7]))
        build = read_json(BUILD, {})
        if build.get("sha") != sha or build.get("passed") is not True:
            raise Stop("The staging checks have not passed for %s, so it cannot be promoted." % sha[:7])
        if git("diff", "--name-only", "origin/main...origin/staging", "--", "data"):
            raise Stop("Staging changed files under data/. Data is never promoted; remove those changes from staging.")
        changed = [f["path"] for f in files("origin/main...origin/staging")]
        if not changed and not commits("origin/main..origin/staging"):
            raise Stop("Staging has nothing that production does not already have.")
        guard_workflows(changed, can_push_workflows)
        n = next_number()
        tag = "release-%d" % n
        listed = commits("origin/main..origin/staging")
        body = "\n".join(["Release %d: promote staging %s" % (n, sha[:7]), "", "By: %s" % by] + (["Note: %s" % note] if note else []))
        git("merge", "-q", "--no-ff", "-m", body, "origin/staging")
        if test and first:
            run_tests()
        rel_sha = git("rev-parse", "HEAD")
        record({"id": tag, "number": n, "kind": "promote", "sha": rel_sha, "staging_sha": sha, "at": now(), "by": by,
                "note": note, "commits": [{"short": c["short"], "message": c["message"]} for c in listed],
                "run_url": run_url}, "Record release %d" % n)
        git("tag", tag, rel_sha)
        return tag, changed

    tag, changed = attempt(make)
    # staging follows production, so the next changes are compared with what is live (only a fast-forward)
    subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/staging"], cwd=ROOT, capture_output=True)
    print("%s promoted staging %s" % (tag, sha[:7]))
    return tag, changed


def rollback(release, by, note, run_url, can_push_workflows):
    if not re.fullmatch(r"release-\d+", release or ""):
        raise Stop("A release is named like release-3.")

    def make(first):
        rel = read_json(RELEASES, {"releases": []})["releases"]
        found = next((r for r in rel if r["id"] == release), None)
        if not found:
            raise Stop("%s is not in the release history." % release)
        if rel and rel[0]["id"] == release:
            raise Stop("%s is already the release in production." % release)
        target = found["sha"]
        changed = [f["path"] for f in files("HEAD..%s" % target)]  # two dots: plain tree difference
        if not changed:
            raise Stop("Production code is already the same as %s." % release)
        guard_workflows(changed, can_push_workflows)
        n = next_number()
        tag = "release-%d" % n
        git("restore", "--source", target, "--staged", "--worktree", *PATHSPEC[1:])
        body = "\n".join(["Release %d: roll back to %s" % (n, release), "", "By: %s" % by] + (["Note: %s" % note] if note else []))
        git("commit", "-q", "-m", body)
        rel_sha = git("rev-parse", "HEAD")
        record({"id": tag, "number": n, "kind": "rollback", "sha": rel_sha, "restores": release, "at": now(), "by": by,
                "note": note, "commits": [], "run_url": run_url}, "Record release %d" % n)
        git("tag", tag, rel_sha)
        return tag, changed

    tag, changed = attempt(make)
    # when staging held nothing new, it follows production again; otherwise it is left for the person to fix
    if subprocess.run(["git", "merge-base", "--is-ancestor", "origin/staging", "HEAD~2"], cwd=ROOT).returncode == 0:
        subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/staging"], cwd=ROOT, capture_output=True)
    print("%s rolled production back to %s" % (tag, release))
    return tag, changed


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("step", choices=["preview", "report", "promote", "rollback"])
    a.add_argument("--src"), a.add_argument("--out", default="staging"), a.add_argument("--checks", default="")
    a.add_argument("--sha"), a.add_argument("--release"), a.add_argument("--by", default="")
    a.add_argument("--note", default=""), a.add_argument("--run-url", default=os.environ.get("RUN_URL", ""))
    a.add_argument("--can-push-workflows", action="store_true")
    o = a.parse_args(argv)
    note, by = o.note.strip()[:500], (o.by.strip() or "unknown")[:200]
    try:
        if o.step == "preview":
            preview(o.src, o.out)
        elif o.step == "report":
            report(o.checks, o.run_url)
        else:
            fn = promote if o.step == "promote" else rollback
            _, changed = fn(o.sha if o.step == "promote" else o.release, by, note, o.run_url, o.can_push_workflows)
            print("changed=" + ",".join(areas(changed)))
    except Stop as e:
        print("::error::%s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
