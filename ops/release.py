"""Stage and release steps, run by the workflows (see ops/RELEASE.md). Standard library only.

Three stages, each a branch: dev -> staging -> main (production).

    python ops/release.py preview  --stage dev|staging --src DIR      preview of a stage under /<stage>/
    python ops/release.py report   --stage dev|staging --checks pipeline=passed,...   writes <stage>/build.json
    python ops/release.py promote  --from dev|staging --sha SHA --by NAME [--note TEXT] [--can-push-workflows]
    python ops/release.py rollback --release release-N --by NAME [--note TEXT] [--can-push-workflows]

Run from a checkout of main with full history and a remote "origin". promote and rollback commit and push
themselves (retrying when the pipeline pushed data in between), record the step in ops/releases.json with
release notes written by Claude when its credentials are set (see pipeline/llm.py), and print "changed=pipeline,site,..." last.
"""
import argparse, datetime, json, os, pathlib, re, subprocess, sys

ROOT = pathlib.Path.cwd()
RELEASES = "ops/releases.json"
NEXT = {"dev": "staging", "staging": "main"}          # where each stage is promoted to
BELOW = {"main": ["staging", "dev"], "staging": ["dev"]}
# never part of code: produced by the pipeline, by the stage workflow, or by these steps
NOT_CODE = ("data", "dev", "staging", RELEASES)
PATHSPEC = ["--", "."] + [":(exclude)%s" % p for p in NOT_CODE]
NOTES_MODEL = "claude-sonnet-5-5"
# Opus 5.5 and Sonnet 5.5 always think, and thinking counts against max_tokens: a small max_tokens left
# the first real reviews with an empty or cut-off reply. Structured outputs make the reply one valid object.
NOTES_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["technical", "customer_visible", "customer"],
                "properties": {"technical": {"type": "string"}, "customer_visible": {"type": "boolean"},
                               "customer": {"type": "object", "additionalProperties": False, "required": ["en", "nl", "fr"],
                                            "properties": {"en": {"type": "string"}, "nl": {"type": "string"}, "fr": {"type": "string"}}}}}
REVIEW_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["verdict", "summary", "findings"],
                 "properties": {"verdict": {"type": "string", "enum": ["pass", "concerns", "block"]},
                                "summary": {"type": "string"},
                                "findings": {"type": "array", "items": {
                                    "type": "object", "additionalProperties": False, "required": ["severity", "file", "text"],
                                    "properties": {"severity": {"type": "string", "enum": ["high", "medium", "low"]},
                                                   "file": {"type": "string"}, "text": {"type": "string"}}}}}}


def ask_json(llm, cap, model, system, user, schema, effort):
    c = llm.Client(cap_usd=cap)
    c.timeout = 600
    text = c.ask(model, system, user, max_tokens=16000,
                 output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}})
    if getattr(c, "last_stop", None) not in (None, "end_turn"):
        raise RuntimeError("the reply stopped early (%s)" % c.last_stop)
    return json.loads(text)


class Stop(Exception):
    """A refusal with a plain reason; the workflow shows it as an error."""


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        raise Stop("git %s failed: %s" % (" ".join(args[:2]), (r.stderr or r.stdout).strip()))
    return r.stdout.strip()


def ok(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).returncode == 0


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path, default):
    p = ROOT / path
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def write_json(path, obj):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", "utf-8")


def log_file():
    d = read_json(RELEASES, {})
    d.setdefault("releases", [])
    d.setdefault("staging", [])
    return d


def log_file_at(ref):
    r = subprocess.run(["git", "show", "%s:%s" % (ref, RELEASES)], cwd=ROOT, capture_output=True, text=True)
    d = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
    d.setdefault("releases", [])
    return d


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
                  else "site" if p.startswith("site/") or p.endswith(".html") or p.endswith(".js") else "other")
    return sorted(names)


# ---------------------------------------------------------------- release notes

NOTES_SYSTEM = """You write release notes for the Sertius Legal Update, a digest of Belgian and EU environmental \
legal changes for an environmental consultancy and its customers. You get the commits and the code diff of one \
release. Fill in the JSON object you are asked for.
technical: for the people who run the system. Markdown bullets, at most 8, each naming what changed and where \
(pipeline, site, database, workflows, server), and any risk or follow-up. Plain English, no marketing.
customer: for customers and Sertius staff who read the site. Only what they can see or notice: new pages, \
changed views, new sources, better coverage, fixes they would have hit. Short bullets in English, Dutch and \
French with the same content. Never mention AI, models, prompts, code, branches or workflows.
customer_visible: false if nothing changes for them; then the customer texts may be empty."""


def claude():
    """pipeline/llm.py when Claude credentials are set for its route (LLM_ROUTE), otherwise None."""
    try:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pipeline"))
        import llm
        return llm if llm.configured() else None
    except Exception as e:  # noqa: BLE001
        print("Claude not available: %s" % e, file=sys.stderr)
        return None


def release_notes(rng, listed, kind="promote", restores=None):
    """Claude-written notes, or None when there is no key or the call fails: a release never waits on notes."""
    llm = claude()
    if not llm:
        return None
    try:
        diff = git("diff", "--stat", rng, *PATHSPEC) + "\n\n" + git("diff", "-U2", rng, *PATHSPEC)
        head = ("This release rolls production back to %s; the diff shows what is undone.\n\n" % restores) if kind == "rollback" else ""
        user = head + "Commits:\n" + "\n".join("- %s (%s)" % (c["message"], c["author"]) for c in listed) + \
            "\n\nDiff (may be cut):\n" + diff[:60000]
        out = ask_json(llm, 1.0, NOTES_MODEL, NOTES_SYSTEM, user, NOTES_SCHEMA, "medium")
        if not out.get("customer_visible"):
            out["customer"] = None
        return clean_notes(out)
    except Exception as e:  # noqa: BLE001
        print("release notes not written: %s" % e, file=sys.stderr)
        return None


def clean_notes(out):
    tech = str((out or {}).get("technical") or "").strip()
    cust = (out or {}).get("customer")
    if isinstance(cust, dict):
        cust = {k: str(cust.get(k) or "").strip() for k in ("en", "nl", "fr")}
        if not all(cust.values()):
            cust = None
    else:
        cust = None
    return {"technical": tech, "customer": cust, "model": NOTES_MODEL} if tech else None


# ---------------------------------------------------------------- stages

BANNER = {"dev": ("#6d28d9", "DEV"), "staging": ("#c2410c", "STAGING")}
BANNER_HTML = ('<div role="note" style="background:%s;color:#fff;font:600 11.5px/20px Inter,system-ui,sans-serif;'
               'letter-spacing:.06em;text-align:center;width:100%%;height:20px;overflow:hidden">%s %s &middot; '
               'NOT PRODUCTION &middot; <a href="../" style="color:#fff">production site</a></div>')


def preview(src, stage):
    """The site of one stage under /<stage>/: that stage's code reading production data one level up."""
    src, out = pathlib.Path(src), ROOT / stage
    out.mkdir(parents=True, exist_ok=True)
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=src, capture_output=True, text=True).stdout.strip()
    colour, label = BANNER[stage]
    for name in ("index.html", "compliance.html"):
        if not (src / name).exists():
            continue
        h = (src / name).read_text("utf-8")
        h = re.sub(r"""(["'])(data|flags)/""", r"\1../\2/", h)
        h = h.replace("<head>", '<head>\n<meta name="robots" content="noindex,nofollow">', 1)
        h = re.sub(r"<title>", "<title>[%s] " % label, h, count=1)
        h = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + BANNER_HTML % (colour, label, sha), h, count=1)
        (out / name).write_text(h, "utf-8")
    print("%s preview written for %s" % (stage, sha))


REVIEW_MODEL = "claude-opus-5-5"
REVIEW_SYSTEM = """You review a code change to the Sertius Legal Update before it may move to the next stage. The \
system: Python scripts in GitHub Actions collect official legal publications and call the Claude API; a static \
one-file site in three languages; PostgreSQL schema and loaders; a small Starlette server with single sign-on. \
The repository is public. Look for: security problems (secrets in code or logs, injection, unsafe HTML, \
authorization gaps, unsafe workflow triggers or permissions, untrusted input reaching shell or SQL), bugs that \
would break the pipeline or the site, data loss, cost blow-ups on the Claude API, and missing translations. \
Ignore style. Fill in the JSON object you are asked for.
verdict block: only for a real security hole, likely data loss or a change that would break production.
concerns: worth a look but not blocking. pass: nothing of note.
summary: two or three plain sentences for a non-programmer who decides whether to promote. findings: at most 8."""


# Opus 5.5 reads 1M tokens; a part of 400,000 characters is about 100,000 tokens, so a part never needs
# cutting and the reply has room. A larger change is reviewed in several parts, file by file, so no file
# is skipped (the first reviews cut the sign-in server off at 150,000 characters).
REVIEW_PART = 400000
RANK = {"pass": 0, "concerns": 1, "block": 2, "not_run": 3}
SEV = {"high": 0, "medium": 1, "low": 2}


def review_parts(rng, limit=None):
    """The diff split into parts of at most `limit` characters, whole files where they fit."""
    limit = limit or REVIEW_PART
    parts, cur = [], ""
    for f in files(rng):
        d = git("diff", "-U4", "--no-renames", rng, "--", f["path"])
        if not d:
            continue
        pieces = [d[i:i + limit] for i in range(0, len(d), limit)]
        for i, piece in enumerate(pieces):
            if len(pieces) > 1:
                piece = "(%s, piece %d of %d)\n%s" % (f["path"], i + 1, len(pieces), piece)
            if cur and len(cur) + len(piece) > limit:
                parts.append(cur)
                cur = ""
            cur += piece + "\n"
    return parts + ([cur] if cur else [])


def review(rng, listed):
    """A Claude review of the whole change. None when there is no key; a 'not run' record when a call fails."""
    llm = claude()
    if not llm:
        return None
    try:
        stat = git("diff", "--stat", rng, *PATHSPEC)
        head = "Commits:\n" + "\n".join("- %s (%s)" % (c["message"], c["author"]) for c in listed) + \
            "\n\nFiles changed in the whole release:\n" + stat
        parts = review_parts(rng)
        outs = []
        for i, part in enumerate(parts):
            note = "" if len(parts) == 1 else (
                "\n\nThe change is large, so it is reviewed in %d parts. This is part %d; judge only the files in it, "
                "and do not flag files only because they are not shown here." % (len(parts), i + 1))
            outs.append(ask_json(llm, 3.0, REVIEW_MODEL, REVIEW_SYSTEM, head + note + "\n\nDiff:\n" + part, REVIEW_SCHEMA, "high"))
        return merge_reviews(outs)
    except Exception as e:  # noqa: BLE001
        print("review not run: %s" % e, file=sys.stderr)
        return {"verdict": "not_run", "summary": "The automatic review could not run: %s" % str(e)[:200], "findings": [],
                "model": REVIEW_MODEL, "at": now()}


def merge_reviews(outs):
    """One record from the parts: the strictest verdict, every summary, the most serious findings."""
    verdicts = [o.get("verdict") if o.get("verdict") in ("pass", "concerns", "block") else "concerns" for o in outs]
    findings = [{"severity": str(f.get("severity", "")), "file": str(f.get("file", "")), "text": str(f.get("text", ""))}
                for o in outs for f in (o.get("findings") or []) if isinstance(f, dict)]
    findings.sort(key=lambda f: SEV.get(f["severity"], 3))
    summaries = [str(o.get("summary") or "").strip() for o in outs]
    summary = summaries[0] if len(outs) == 1 else \
        "Reviewed in %d parts. " % len(outs) + " ".join("Part %d: %s" % (i + 1, s) for i, s in enumerate(summaries) if s)
    return {"verdict": max(verdicts, key=RANK.get) if verdicts else "pass", "summary": summary,
            "findings": findings[:12], "parts": len(outs), "model": REVIEW_MODEL, "at": now()}


def report(stage, checks, run_url):
    """Writes <stage>/build.json: checks, what waits for the next stage, the review and draft release notes.
    The review and the notes are written once per commit and reused while the stage stays at that commit."""
    nxt = NEXT[stage]
    st, base = git("rev-parse", "origin/" + stage), git("rev-parse", "origin/" + nxt)
    chk = dict(c.split("=", 1) for c in checks.split(",") if "=" in c)
    rng = "origin/%s...origin/%s" % (nxt, stage)
    listed, changed = commits("origin/%s..origin/%s" % (nxt, stage)), files(rng)
    mb = git("merge-base", "origin/" + nxt, "origin/" + stage)
    prev = build_of(stage)
    same = prev.get("sha") == st and prev.get("merge_base") == mb  # main moves with every data run; the change does not
    rev, notes = (prev.get("review"), prev.get("notes")) if same else (None, None)
    if listed or changed:
        if not rev or rev.get("verdict") == "not_run":
            rev = review(rng, listed)
        if not notes:
            notes = release_notes(rng, listed)
        chk["review"] = "passed" if rev and rev["verdict"] in ("pass", "concerns") else "failed"
    else:
        rev, notes = None, None
    write_json("%s/build.json" % stage, {
        "stage": stage, "next": "production" if nxt == "main" else nxt,
        "sha": st, "short": st[:7], "built_at": now(), "passed": bool(chk) and all(v == "passed" for v in chk.values()),
        "checks": chk, "run_url": run_url, "base": base, "merge_base": mb, "commits": listed, "files": changed,
        "review": rev, "notes": notes})
    print("%s/build.json: %s %s, checks %s" % (stage, stage, st[:7], chk))


# ---------------------------------------------------------------- promote and roll back


def push(refs):
    r = subprocess.run(["git", "push", "--atomic", "origin", *refs], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode == 0


def push_main(tag):  # one function, so the tests can simulate a race
    return push(["HEAD:refs/heads/main", "refs/tags/%s" % tag])


def next_number(kind="releases"):
    nums = [r.get("number", 0) for r in log_file()[kind]]
    if kind == "releases":
        nums += [int(t[8:]) for t in git("tag", "--list", "release-*").split() if t[8:].isdigit()]
    return max(nums + [0]) + 1


def guard_workflows(changed, can_push_workflows):
    wf = [p for p in changed if p.startswith(".github/workflows/")]
    if wf and not can_push_workflows:
        raise Stop("This change touches workflow files (%s). GitHub only lets the release app push those: "
                   "add the release app (RELEASE_APP_ID and RELEASE_APP_KEY, see ops/RELEASE.md) and try again."
                   % ", ".join(wf))


def fetch():
    for b in ("main", "staging", "dev"):
        git("fetch", "-q", "--tags", "origin", b, check=False)


def attempt(make, pusher, tries=5, branch="main"):
    """Builds the step on the newest branch and pushes; if someone pushed in between, starts over."""
    for i in range(tries):
        fetch()
        git("checkout", "-q", "-B", branch, "origin/" + branch)
        git("reset", "-q", "--hard", "origin/" + branch)
        result = make(first=(i == 0))
        if pusher(result):
            return result
        if branch == "main" and result[0]:
            git("tag", "-d", result[0], check=False)
        print("%s moved meanwhile; trying again on the newest %s" % (branch, branch), file=sys.stderr)
    raise Stop("Could not push to %s after %d tries." % (branch, tries))


SECRET_ENV = ("ANTHROPIC_", "AWS_", "BEDROCK_", "LLM_ROUTE", "DATABASE_URL", "GH_", "GITHUB_TOKEN", "SCW_")


def offline_env():
    """The environment without credentials: the tests are offline, as in the stage checks. With the Claude key
    in reach a test that means "no key" made real calls (release 1 was refused for that on 10 December 2026)."""
    return {k: v for k, v in os.environ.items() if not k.startswith(SECRET_ENV)}


def run_tests():
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "pipeline", "-p", "test_*.py"],
                       cwd=ROOT, capture_output=True, text=True, env=offline_env())
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:], file=sys.stderr)
        raise Stop("The offline tests fail on the merged code, so nothing was promoted.")


def record(kind, entry, message):
    """Adds an entry to ops/releases.json on the checked-out main and commits it."""
    data = log_file()
    data[kind].insert(0, entry)
    write_json(RELEASES, data)
    git("add", RELEASES)
    git("commit", "-q", "-m", message)


def follow(target):
    """Lower stages that hold nothing new move up, so their previews compare with what is now above them."""
    for lower in BELOW.get(target, []):
        if ok("rev-parse", "--verify", "-q", "origin/" + lower) and ok("merge-base", "--is-ancestor", "origin/" + lower, "HEAD"):
            subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/" + lower], cwd=ROOT, capture_output=True)


def build_of(stage):
    r = subprocess.run(["git", "show", "origin/main:%s/build.json" % stage], cwd=ROOT, capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}


def promote(source, sha, by, note, run_url, can_push_workflows, test=True):
    if source not in NEXT:
        raise Stop("Only dev and staging can be promoted.")
    sha, target = sha.strip().lower(), NEXT[source]
    to = "production" if target == "main" else target
    fetch()
    rng = "origin/%s...origin/%s" % (target, source)
    listed = commits("origin/%s..origin/%s" % (target, source))
    draft = build_of(source)
    # the notes the person read on the release page before confirming; written afresh only if missing
    notes = draft.get("notes") if draft.get("sha") == sha and draft.get("notes") else (release_notes(rng, listed) if listed else None)

    def check():
        head = git("rev-parse", "origin/" + source)
        if head != sha:
            raise Stop("%s is now at %s, not at %s which was reviewed. Reload the release page." % (source.capitalize(), head[:7], sha[:7]))
        build = build_of(source)
        if build.get("sha") != sha or build.get("passed") is not True:
            raise Stop("The %s checks have not passed for %s, so it cannot be promoted." % (source, sha[:7]))
        if git("diff", "--name-only", rng, "--", "data"):
            raise Stop("%s changed files under data/. Data is never promoted; remove those changes." % source.capitalize())
        changed = [f["path"] for f in files(rng)]
        if not changed and not commits("origin/%s..origin/%s" % (target, source)):
            raise Stop("%s has nothing that %s does not already have." % (source.capitalize(), to))
        guard_workflows(changed, can_push_workflows)
        return changed

    def merge(label, first):
        body = "\n".join(["%s: promote %s %s" % (label, source, sha[:7]), "", "By: %s" % by] + (["Note: %s" % note] if note else []))
        git("merge", "-q", "--no-ff", "-m", body, "origin/" + source)
        if test and first:
            run_tests()

    def entry(n, eid, rel_sha):
        return {"id": eid, "number": n, "kind": "promote", "stage": to, "from": source, "to": to,
                "sha": rel_sha, "source_sha": sha, ("staging_sha" if source == "staging" else "dev_sha"): sha,
                "at": now(), "by": by, "note": note,
                "commits": [{"short": c["short"], "message": c["message"], "author": c["author"]} for c in listed],
                "notes": notes, "run_url": run_url}

    if target == "main":
        def make(first):
            changed = check()
            n = next_number("releases")
            tag = "release-%d" % n
            merge("Release %d" % n, first)
            rel_sha = git("rev-parse", "HEAD")
            record("releases", entry(n, tag, rel_sha), "Record release %d" % n)
            git("tag", tag, rel_sha)
            return tag, changed

        tag, changed = attempt(make, lambda res: push_main(res[0]))
        follow("main")
        print("%s promoted staging %s" % (tag, sha[:7]))
        return tag, changed

    # dev -> staging: the merge goes to the staging branch, the log entry to main
    state = {}

    def make_staging(first):
        changed = check()
        merge("Staging change", first)
        state.update(sha=git("rev-parse", "HEAD"), changed=changed)
        return ("", changed)

    attempt(make_staging, lambda res: push(["HEAD:refs/heads/staging"]), branch="staging")
    follow("staging")

    def make_log(first):
        n = next_number("staging")
        state["id"] = "staging-%d" % n
        record("staging", entry(n, state["id"], state["sha"]), "Record staging %d" % n)
        return ("", [])

    attempt(make_log, lambda res: push(["HEAD:refs/heads/main"]))
    print("%s promoted dev %s" % (state["id"], sha[:7]))
    return state["id"], state["changed"]


def rollback(release, by, note, run_url, can_push_workflows):
    if not re.fullmatch(r"release-\d+", release or ""):
        raise Stop("A release is named like release-3.")
    fetch()
    found = next((r for r in log_file_at("origin/main")["releases"] if r["id"] == release), None)
    notes = release_notes("origin/main..%s" % found["sha"], [], "rollback", release) if found else None

    def make(first):
        rel = log_file()["releases"]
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
        n = next_number("releases")
        tag = "release-%d" % n
        git("restore", "--source", target, "--staged", "--worktree", *PATHSPEC[1:])
        body = "\n".join(["Release %d: roll back to %s" % (n, release), "", "By: %s" % by] + (["Note: %s" % note] if note else []))
        git("commit", "-q", "-m", body)
        rel_sha = git("rev-parse", "HEAD")
        record("releases", {"id": tag, "number": n, "kind": "rollback", "stage": "production", "from": "production",
                            "to": "production", "sha": rel_sha, "restores": release, "at": now(), "by": by, "note": note,
                            "commits": [], "notes": notes, "run_url": run_url}, "Record release %d" % n)
        git("tag", tag, rel_sha)
        return tag, changed

    tag, changed = attempt(make, lambda res: push_main(res[0]))
    # stages that held nothing new follow production again; otherwise they are left for the person to fix
    for lower in BELOW["main"]:
        if ok("rev-parse", "--verify", "-q", "origin/" + lower) and ok("merge-base", "--is-ancestor", "origin/" + lower, "HEAD~2"):
            subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/" + lower], cwd=ROOT, capture_output=True)
    print("%s rolled production back to %s" % (tag, release))
    return tag, changed


def record_check(release, status, detail, run_url):
    """Stores the result of the check on the live site in the release's entry ("live_check")."""
    def make(first):
        data = log_file()
        entry = next((r for r in data["releases"] if r["id"] == release), None)
        if not entry:
            raise Stop("%s is not in the release history." % release)
        entry["live_check"] = {"status": status, "at": now(), "detail": detail[:500], "run_url": run_url}
        write_json(RELEASES, data)
        git("add", RELEASES)
        git("commit", "-q", "-m", "Live check of %s: %s" % (release, status))
        return ("", [])

    attempt(make, lambda res: push(["HEAD:refs/heads/main"]))


def previous_release(release):
    rel = log_file_at("origin/main")["releases"]
    ids = [r["id"] for r in rel]
    return ids[ids.index(release) + 1] if release in ids and ids.index(release) + 1 < len(ids) else ""


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("step", choices=["preview", "report", "promote", "rollback", "record-check", "previous"])
    a.add_argument("--status", default=""), a.add_argument("--detail", default="")
    a.add_argument("--out", help="ignored; kept for the two-stage workflow still on older branches")
    a.add_argument("--stage", default="staging"), a.add_argument("--src"), a.add_argument("--checks", default="")
    a.add_argument("--from", dest="source", default="staging"), a.add_argument("--sha"), a.add_argument("--release")
    a.add_argument("--by", default=""), a.add_argument("--note", default="")
    a.add_argument("--run-url", default=os.environ.get("RUN_URL", ""))
    a.add_argument("--can-push-workflows", action="store_true")
    o = a.parse_args(argv)
    note, by = o.note.strip()[:500], (o.by.strip() or "unknown")[:200]
    try:
        if o.step == "preview":
            preview(o.src, o.stage)
        elif o.step == "report":
            report(o.stage, o.checks, o.run_url)
        elif o.step == "promote":
            _, changed = promote(o.source, o.sha or "", by, note, o.run_url, o.can_push_workflows)
            print("changed=" + ",".join(areas(changed)))
        elif o.step == "record-check":
            record_check(o.release, o.status, o.detail, o.run_url)
        elif o.step == "previous":
            fetch()
            print(previous_release(o.release))
        else:
            _, changed = rollback(o.release, by, note, o.run_url, o.can_push_workflows)
            print("changed=" + ",".join(areas(changed)))
    except Stop as e:
        print("::error::%s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
