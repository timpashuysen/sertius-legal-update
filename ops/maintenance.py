"""Software maintenance and security check. Run by .github/workflows/maintenance.yml; see ops/MAINTENANCE.md.

It looks at everything the app is built on and writes one plain report, data/maintenance.json, which the
status page shows:

- Python packages (every requirements*.txt, including what they pull in): known vulnerabilities from the
  OSV database, and whether a newer version exists on PyPI.
- GitHub Actions used by the workflows: whether a newer major version exists.
- Runtimes (Python, Node, PostgreSQL, the server's base image): end of support, from endoflife.date.
- The server image's operating system packages: vulnerabilities found by Trivy (summary file from the workflow).
- Code scanning (CodeQL): open findings.
- Update proposals (Dependabot pull requests to dev): minor and patch updates whose checks passed are
  merged into dev here, so they reach production only through the release page like any other change.
  Major updates and base image changes wait for a person.

    python ops/maintenance.py --pkgs pipeline=/tmp/pipeline.json --out data/maintenance.json [--merge]

Network calls fail soft: a source that cannot be reached becomes a line in "errors", never a crash.
"""
import argparse, datetime, glob, json, os, pathlib, re, sys, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = os.environ.get("GITHUB_REPOSITORY", "timpashuysen/sertius-legal-update")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
MERGE_TOKEN = os.environ.get("MERGE_TOKEN") or TOKEN
SERIOUS = {"CRITICAL", "HIGH"}
EOL_WARN_DAYS = 180
# Known end-of-support dates, used only when endoflife.date cannot be reached.
KNOWN_EOL = {("python", "3.11"): "2027-10-31", ("python", "3.12"): "2028-10-31", ("python", "3.13"): "2029-10-31",
             ("python", "3.14"): "2030-10-31", ("nodejs", "20"): "2026-04-30", ("nodejs", "22"): "2027-04-30",
             ("nodejs", "24"): "2028-04-30", ("postgresql", "16"): "2028-11-09", ("postgresql", "17"): "2029-11-08"}
UPDATE_BRANCH = "dev"                             # where update proposals land (.github/dependabot.yml)
REQUIRED_CHECK = "tests"                          # the job in pr-checks.yml
AUTO_ECOSYSTEMS = ("pip", "github_actions")       # docker base images always wait for a person


# ---------------------------------------------------------------- inventory (offline, from the files)

def read_requirements(path):
    """{name: spec} for the direct dependencies in one requirements file."""
    out = {}
    for line in pathlib.Path(path).read_text("utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(.*)", line)
        if m:
            out[norm(m.group(1))] = m.group(3).strip()
    return out


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_files(root=ROOT):
    files = []
    for p in sorted(glob.glob(str(root / "**" / "requirements*.txt"), recursive=True)):
        rel = pathlib.Path(p).relative_to(root).as_posix()
        if not any(part.startswith(".") or part in ("node_modules", "venv", "stg", "staging", "dev") for part in rel.split("/")[:-1]):
            files.append(rel)
    return files


def workflow_inventory(root=ROOT):
    """Actions (owner/repo -> set of refs), runtimes and service images used by the workflows."""
    actions, runtimes, images = {}, {}, set()
    for wf in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        text = wf.read_text("utf-8")
        for m in re.finditer(r"uses:\s*([\w.\-]+/[\w.\-]+)(?:/[\w./\-]*)?@([\w.\-]+)", text):
            actions.setdefault(m.group(1), set()).add(m.group(2))
        for key, prod in (("python-version", "python"), ("node-version", "nodejs")):
            for m in re.finditer(key + r":\s*[\"']?([\d.]+)", text):
                runtimes.setdefault(prod, set()).add(m.group(1))
        for m in re.finditer(r"^\s*image:\s*([\w./\-]+:[\w.\-]+)", text, re.M):
            images.add(m.group(1))
    for img in images:
        name, tag = img.rsplit(":", 1)
        if name.split("/")[-1] == "postgres":
            runtimes.setdefault("postgresql", set()).add(tag.split("-")[0])
    return actions, runtimes


def dockerfile_bases(root=ROOT):
    out = []
    for p in sorted(glob.glob(str(root / "**" / "Dockerfile*"), recursive=True)):
        rel = pathlib.Path(p).relative_to(root).as_posix()
        if rel.startswith(("stg/", "staging/", "dev/")):
            continue
        for m in re.finditer(r"^FROM\s+(\S+)", pathlib.Path(p).read_text("utf-8"), re.M):
            out.append({"file": rel, "image": m.group(1)})
    return out


def base_runtime(image):
    """python:3.12-slim -> ("python", "3.12"); anything else -> None."""
    m = re.match(r"(?:docker\.io/)?(?:library/)?(python|node|postgres)(?::([\d.]+))?", image)
    if not m or not m.group(2):
        return None
    prod = {"python": "python", "node": "nodejs", "postgres": "postgresql"}[m.group(1)]
    v = m.group(2).split(".")
    return prod, ".".join(v[:1] if prod in ("nodejs", "postgresql") else v[:2])


# ---------------------------------------------------------------- network helpers

class Net:
    def __init__(self):
        self.errors = []

    def get(self, url, token=None, data=None, method=None, what=None):
        headers = {"User-Agent": "sertius-maintenance-check", "Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
            headers["X-GitHub-Api-Version"] = "2022-11-28"
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            if what:
                self.errors.append(f"{what}: HTTP {e.code}")
            return None
        except Exception as e:  # network, timeout, bad JSON
            if what:
                self.errors.append(f"{what}: {type(e).__name__}")
            return None

    def gh(self, path, **kw):
        return self.get("https://api.github.com/" + path.lstrip("/"), token=kw.pop("token", TOKEN), **kw)


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def is_major_step(old, new):
    """Semantic versioning: below 1.0 a minor step counts as major."""
    a, b = vtuple(old), vtuple(new)
    if a[0] != b[0]:
        return True
    return a[0] == 0 and len(a) > 1 and len(b) > 1 and a[1] != b[1]


# ---------------------------------------------------------------- checks

def check_packages(pkg_lists, req_files, net, root=ROOT):
    """pkg_lists: {"pipeline": [{"name","version"},...]} from `pip list --format json` per requirements file."""
    direct = {}
    for f in req_files:
        where = pathlib.Path(f).parent.as_posix() or "."
        for n in read_requirements(root / f):
            direct.setdefault(n, set()).add(where if where != "." else "root")
    installed = {}
    for where, lst in pkg_lists.items():
        for p in lst:
            n = norm(p["name"])
            if n in ("pip", "setuptools", "wheel"):
                continue
            installed.setdefault((n, p["version"]), set()).add(where)
    keys = sorted(installed)
    vulns = {}
    if keys:
        res = net.get("https://api.osv.dev/v1/querybatch", what="vulnerability database (OSV)",
                      data={"queries": [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in keys]})
        if res is not None:
            for (n, v), r in zip(keys, res.get("results", [])):
                ids = [x["id"] for x in r.get("vulns", []) or []]
                if ids:
                    vulns[(n, v)] = dedupe([vuln_detail(i, n, net, v) for i in ids])
    out = []
    for (n, v) in keys:
        is_direct = n in direct
        if not is_direct and (n, v) not in vulns:
            continue
        latest = None
        if is_direct:
            info = net.get(f"https://pypi.org/pypi/{n}/json", what=f"PyPI {n}")
            latest = info and info.get("info", {}).get("version")
        vl = vulns.get((n, v), [])
        light = "r" if any(x["severity"] in SERIOUS and x["fixed"] for x in vl) else "a" if vl else "g"
        if light == "g" and latest and vtuple(latest) > vtuple(v) and is_major_step(v, latest):
            light = "a"
        out.append({"name": n, "version": v, "latest": latest, "direct": is_direct,
                    "where": sorted(installed[(n, v)]), "vulns": vl, "light": light,
                    "behind": bool(latest and vtuple(latest) > vtuple(v)),
                    "major_behind": bool(latest and vtuple(latest) > vtuple(v) and is_major_step(v, latest))})
    return out


def vuln_detail(vid, pkg, net, version="0"):
    d = net.get(f"https://api.osv.dev/v1/vulns/{vid}", what=f"details of {vid}") or {}
    sev = (d.get("database_specific") or {}).get("severity") or ""
    if not sev:
        for a in d.get("affected", []):
            sev = (a.get("ecosystem_specific") or {}).get("severity") or (a.get("database_specific") or {}).get("severity") or sev
    fixed = []
    for a in d.get("affected", []):
        if norm((a.get("package") or {}).get("name", "")) != pkg:
            continue
        for rg in a.get("ranges", []):
            if rg.get("type") != "ECOSYSTEM":
                continue   # GIT ranges hold commit ids, not versions
            fixed += [e["fixed"] for e in rg.get("events", []) if "fixed" in e]
    alias = next((x for x in d.get("aliases", []) if x.startswith("CVE-")), None)
    sev = str(sev).upper().replace("MODERATE", "MEDIUM") or "UNKNOWN"
    return {"id": vid, "aliases": sorted(d.get("aliases", [])), "cve": alias, "severity": sev, "summary": (d.get("summary") or "")[:160],
            "fixed": min((f for f in set(fixed) if vtuple(f) > vtuple(version)), key=vtuple, default=None)}


def dedupe(details):
    """One line per vulnerability: OSV lists the same one under several ids (PYSEC, GHSA, CVE)."""
    kept = []
    for d in sorted(details, key=lambda d: (d["severity"] == "UNKNOWN", not d["id"].startswith("GHSA"))):
        ids = {d["id"], *d.get("aliases", [])}
        if not any(ids & {k["id"], *k.get("aliases", [])} for k in kept):
            kept.append(d)
    for d in kept:
        d.pop("aliases", None)
    return kept


def check_actions(actions, net):
    out = []
    for name, refs in sorted(actions.items()):
        rel = net.gh(f"repos/{name}/releases/latest", what=f"latest release of {name}")
        latest = rel and rel.get("tag_name")
        cur = sorted(refs, key=vtuple)[0]
        light = "g"
        if latest and re.match(r"v?\d", cur) and vtuple(latest)[0] > vtuple(cur)[0]:
            light = "a"
        out.append({"name": name, "version": ", ".join(sorted(refs)), "latest": latest, "light": light})
    return out


def check_runtimes(runtimes, bases, net, today):
    want = {}
    for prod, vs in runtimes.items():
        for v in vs:
            want.setdefault((prod, v), set()).add("workflows")
    for b in bases:
        rt = base_runtime(b["image"])
        if rt:
            want.setdefault(rt, set()).add(b["file"])
    out = []
    for (prod, v) in sorted(want):
        cycle = v if prod == "python" else v.split(".")[0]
        d = net.get(f"https://endoflife.date/api/{prod}/{cycle}.json", what=f"end of support for {prod} {cycle}")
        eol = d.get("eol") if d else KNOWN_EOL.get((prod, cycle))
        latest = d.get("latest") if d else None
        light, days = "g", None
        if isinstance(eol, str):
            days = (datetime.date.fromisoformat(eol) - today).days
            light = "r" if days < 0 else "a" if days < EOL_WARN_DAYS else "g"
        elif eol is True:
            light = "r"
        out.append({"name": {"python": "Python", "nodejs": "Node.js", "postgresql": "PostgreSQL"}[prod], "version": v,
                    "where": sorted(want[(prod, v)]), "eol": eol if isinstance(eol, str) else None,
                    "ended": eol is True or (days is not None and days < 0), "days_left": days, "latest": latest, "light": light})
    return out


def check_image(trivy_path):
    """Summary of a Trivy JSON report: counts per severity for operating system packages."""
    if not trivy_path or not os.path.exists(trivy_path):
        return None
    try:
        rep = json.loads(pathlib.Path(trivy_path).read_text("utf-8"))
    except Exception:
        return {"error": "report unreadable", "light": "a"}
    counts, fixable, top = {}, 0, []
    for res in rep.get("Results", []) or []:
        for v in res.get("Vulnerabilities", []) or []:
            s = v.get("Severity", "UNKNOWN")
            counts[s] = counts.get(s, 0) + 1
            if v.get("FixedVersion"):
                fixable += 1
            if s in SERIOUS:
                top.append({"id": v.get("VulnerabilityID"), "package": v.get("PkgName"), "severity": s, "fixed": v.get("FixedVersion") or None})
    serious_fixable = [t for t in top if t["fixed"]]
    light = "r" if serious_fixable else "a" if top else "g"
    return {"image": rep.get("ArtifactName"), "counts": counts, "fixable": fixable, "serious": top[:10], "light": light}


def check_code_scanning(net):
    alerts = net.gh(f"repos/{REPO}/code-scanning/alerts?state=open&per_page=100", what="code scanning findings")
    if alerts is None:
        return {"available": False, "open": None, "light": "a"}
    by = {}
    for a in alerts:
        rule = a.get("rule") or {}
        s = (rule.get("security_severity_level") or rule.get("severity") or "note").upper()
        s = {"ERROR": "HIGH", "WARNING": "MEDIUM", "NOTE": "LOW"}.get(s, s)
        by[s] = by.get(s, 0) + 1
    light = "r" if any(by.get(s) for s in SERIOUS) else "a" if alerts else "g"
    # counts only: on a public repository the findings themselves are visible to maintainers alone
    return {"available": True, "open": len(alerts), "by_severity": by, "light": light}


# ---------------------------------------------------------------- update proposals

def classify_pr(pr):
    """(ecosystem, kind) of a Dependabot pull request; kind is "minor" (safe to merge into dev) or "major"."""
    head = pr.get("head", {}).get("ref", "")
    eco = head.split("/")[1] if head.startswith("dependabot/") and head.count("/") >= 2 else ""
    eco = eco.replace("-", "_")
    title = pr.get("title", "")
    if re.search(r"\bminor-and-patch\b", title):
        return eco, "minor"
    m = re.search(r"from (\S+) to (\S+)", title)
    if m:
        return eco, "major" if is_major_step(m.group(1), m.group(2)) else "minor"
    return eco, "major"   # anything unrecognised waits for a person


def own_action(title):
    """True for an update of one of GitHub's own actions (actions/..., github/...), the only ones whose major
    updates are merged into dev without a person."""
    names = re.findall(r"\b([\w.\-]+)/[\w.\-]+(?= from )", title)
    return bool(names) and all(n in ("actions", "github") for n in names)


def checks_state(sha, net):
    runs = net.gh(f"repos/{REPO}/commits/{sha}/check-runs?per_page=100", what="checks of an update")
    if runs is None:
        return "unknown"
    runs = runs.get("check_runs", [])
    if not any(r.get("name") == REQUIRED_CHECK for r in runs):
        return "pending"   # the tests from pr-checks.yml must have run, not only the other checks
    if any(r.get("status") != "completed" for r in runs):
        return "pending"
    if all(r.get("conclusion") in ("success", "skipped", "neutral") for r in runs):
        return "passed"
    return "failed"


def handle_updates(net, merge=False, today=None):
    prs = net.gh(f"repos/{REPO}/pulls?state=open&per_page=100", what="update proposals")
    if prs is None:
        return {"available": False, "waiting": [], "merged": []}
    waiting, merged = [], []
    for pr in prs:
        if (pr.get("user") or {}).get("login") != "dependabot[bot]":
            continue
        eco, kind = classify_pr(pr)
        item = {"number": pr["number"], "title": pr["title"], "ecosystem": eco, "kind": kind,
                "opened": pr.get("created_at"), "base": pr.get("base", {}).get("ref")}
        state = checks_state(pr["head"]["sha"], net)
        item["checks"] = state
        if kind == "major" and eco == "github_actions" and own_action(pr["title"]):
            kind = item["kind"] = "major-own-action"   # Tim, 10 Dec 2026: GitHub's own actions merge into dev even across majors
        ok = kind in ("minor", "major-own-action") and eco in AUTO_ECOSYSTEMS and item["base"] == UPDATE_BRANCH and state == "passed" and not pr.get("draft")
        touches_wf = eco == "github_actions"
        if ok and merge and not (touches_wf and MERGE_TOKEN == TOKEN):
            r = net.gh(f"repos/{REPO}/pulls/{pr['number']}/merge", token=MERGE_TOKEN, method="PUT",
                       data={"merge_method": "squash", "sha": pr["head"]["sha"]}, what=f"merging update #{pr['number']}")
            if r and r.get("merged"):
                merged.append(item)
                continue
        if kind == "major" or eco not in AUTO_ECOSYSTEMS:
            item["reason"] = "decision"
        elif state == "failed":
            item["reason"] = "checks_failed"
        elif touches_wf and MERGE_TOKEN == TOKEN:
            item["reason"] = "needs_release_app"
        else:
            item["reason"] = "in_progress"
        waiting.append(item)
    return {"available": True, "waiting": waiting, "merged": merged}


# ---------------------------------------------------------------- report

def dmy(iso):
    d = datetime.date.fromisoformat(iso[:10])
    return f"{d.day}/{d.month}/{d.strftime('%y')}"


ASK_DEV = {"en": "Ask the developer to apply the update, then promote it on the release page.",
           "nl": "Vraag de ontwikkelaar de update toe te passen en zet ze daarna door op de releasepagina.",
           "fr": "Demandez au développeur d'appliquer la mise à jour, puis publiez-la sur la page des versions."}


def issues(rep):
    """Plain-language findings, most urgent first: (light, text{en,nl,fr}, action{en,nl,fr})."""
    out = []
    pk = rep.get("packages", [])
    sv = sorted({p["name"] for p in pk for v in p["vulns"] if v["severity"] in SERIOUS and v["fixed"]})
    if sv:
        n = sum(1 for p in pk for v in p["vulns"] if v["severity"] in SERIOUS and v["fixed"])
        out.append(("r", {"en": f"{n} serious known " + ("vulnerability" if n == 1 else "vulnerabilities") + f" with a fix available ({', '.join(sv)}).",
                          "nl": f"{n} ernstige gekende " + ("kwetsbaarheid" if n == 1 else "kwetsbaarheden") + f" waarvoor een oplossing bestaat ({', '.join(sv)}).",
                          "fr": (f"{n} vulnérabilité connue grave pour laquelle" if n == 1 else f"{n} vulnérabilités connues graves pour lesquelles") + f" un correctif existe ({', '.join(sv)})."}, ASK_DEV))
    for r in rep.get("runtimes", []):
        if r["ended"]:
            out.append(("r", {"en": f"{r['name']} {r['version']} is no longer supported" + (f" (since {dmy(r['eol'])})." if r["eol"] else "."),
                              "nl": f"{r['name']} {r['version']} wordt niet meer ondersteund" + (f" (sinds {dmy(r['eol'])})." if r["eol"] else "."),
                              "fr": f"{r['name']} {r['version']} n'est plus pris en charge" + (f" (depuis le {dmy(r['eol'])})." if r["eol"] else ".")},
                        {"en": "Ask the developer to move to a supported version.",
                         "nl": "Vraag de ontwikkelaar over te stappen op een ondersteunde versie.",
                         "fr": "Demandez au développeur de passer à une version prise en charge."}))
    cs = rep.get("code_scanning") or {}
    if cs.get("light") == "r":
        n = sum(cs["by_severity"].get(x, 0) for x in SERIOUS)
        out.append(("r", {"en": f"The code scan reports {n} serious findings.", "nl": f"De codescan meldt {n} ernstige bevindingen.",
                          "fr": f"L'analyse du code signale {n} problèmes graves."},
                    {"en": "Ask the developer to fix them.", "nl": "Vraag de ontwikkelaar ze op te lossen.", "fr": "Demandez au développeur de les corriger."}))
    img = rep.get("image") or {}
    if img.get("light") == "r":
        out.append(("r", {"en": "The server image has serious vulnerabilities with a fix available.",
                          "nl": "Het serverimage heeft ernstige kwetsbaarheden waarvoor een oplossing bestaat.",
                          "fr": "L'image du serveur présente des vulnérabilités graves pour lesquelles un correctif existe."}, ASK_DEV))
    other = sum(1 for p in pk for v in p["vulns"] if not (v["severity"] in SERIOUS and v["fixed"]))
    if other:
        out.append(("a", {"en": f"{other} minor or not yet fixed known " + ("vulnerability." if other == 1 else "vulnerabilities."),
                          "nl": f"{other} minder ernstige of nog niet opgeloste gekende " + ("kwetsbaarheid." if other == 1 else "kwetsbaarheden."),
                          "fr": (f"{other} vulnérabilité connue mineure ou pas encore corrigée." if other == 1 else f"{other} vulnérabilités connues mineures ou pas encore corrigées.")},
                    {"en": "Nothing to do now; they are checked twice a day.", "nl": "Nu niets te doen; ze worden twee keer per dag nagekeken.",
                     "fr": "Rien à faire pour l'instant ; contrôle deux fois par jour."}))
    w = (rep.get("updates") or {}).get("waiting", [])
    dec = [x for x in w if x["reason"] in ("decision", "needs_release_app")]
    if dec:
        out.append(("a", {"en": f"{len(dec)} updates wait for a decision (major versions or base image).",
                          "nl": f"{len(dec)} updates wachten op een beslissing (hoofdversies of basisimage).",
                          "fr": f"{len(dec)} mises à jour attendent une décision (versions majeures ou image de base)."},
                    {"en": "Ask the developer to test and approve them.", "nl": "Vraag de ontwikkelaar ze te testen en goed te keuren.",
                     "fr": "Demandez au développeur de les tester et de les approuver."}))
    bad = [x for x in w if x["reason"] == "checks_failed"]
    if bad:
        out.append(("a", {"en": f"{len(bad)} updates failed their tests.", "nl": f"{len(bad)} updates slaagden niet voor de tests.",
                          "fr": f"{len(bad)} mises à jour ont échoué aux tests."},
                    {"en": "Ask the developer to look at them.", "nl": "Vraag de ontwikkelaar ernaar te kijken.", "fr": "Demandez au développeur de les examiner."}))
    for r in rep.get("runtimes", []):
        if not r["ended"] and r["light"] == "a":
            out.append(("a", {"en": f"Support for {r['name']} {r['version']} ends on {dmy(r['eol'])}.",
                              "nl": f"De ondersteuning van {r['name']} {r['version']} stopt op {dmy(r['eol'])}.",
                              "fr": f"La prise en charge de {r['name']} {r['version']} prend fin le {dmy(r['eol'])}."},
                        {"en": "Plan the move to a newer version.", "nl": "Plan de overstap naar een nieuwere versie.",
                         "fr": "Planifiez le passage à une version plus récente."}))
    old = [a["name"] for a in rep.get("actions", []) if a["light"] != "g"] + [p["name"] for p in pk if p.get("major_behind") and not p["vulns"]]
    if old:
        out.append(("a", {"en": f"{len(old)} components have a newer major version.", "nl": f"{len(old)} onderdelen hebben een nieuwere hoofdversie.",
                          "fr": f"{len(old)} composants ont une version majeure plus récente."},
                    {"en": "An update is proposed automatically; it waits for approval.", "nl": "Een update wordt automatisch voorgesteld en wacht op goedkeuring.",
                     "fr": "Une mise à jour est proposée automatiquement et attend une approbation."}))
    if cs.get("light") == "a" and cs.get("open"):
        out.append(("a", {"en": f"The code scan reports {cs['open']} minor findings.", "nl": f"De codescan meldt {cs['open']} kleine bevindingen.",
                          "fr": f"L'analyse du code signale {cs['open']} problèmes mineurs."},
                    {"en": "Ask the developer to look at them.", "nl": "Vraag de ontwikkelaar ernaar te kijken.", "fr": "Demandez au développeur de les examiner."}))
    if rep.get("errors") or (cs and not cs.get("available", True)):
        out.append(("a", {"en": "Part of the check could not run; it is tried again at the next check.",
                          "nl": "Een deel van de controle kon niet lopen; bij de volgende controle opnieuw.",
                          "fr": "Une partie du contrôle n'a pas pu s'exécuter ; nouvel essai au prochain contrôle."},
                    {"en": "Nothing to do unless this lasts more than two days.", "nl": "Niets te doen tenzij dit langer dan twee dagen duurt.",
                     "fr": "Rien à faire sauf si cela dure plus de deux jours."}))
    return out


def summarise(rep):
    found = issues(rep)
    light = "r" if any(i[0] == "r" for i in found) else "a" if found else "g"
    upd = rep.get("updates") or {}
    pk = rep.get("packages", [])
    if found:
        top = [i for i in found if i[0] == light][:2]
        text = {l: " ".join(i[1][l] for i in top) for l in ("en", "nl", "fr")}
        action = top[0][2]
    else:
        text = {"en": "All software is current; no known vulnerabilities.", "nl": "Alle software is bijgewerkt; geen gekende kwetsbaarheden.",
                "fr": "Tous les logiciels sont à jour ; aucune vulnérabilité connue."}
        action = None
    if upd.get("merged"):
        n = len(upd["merged"])
        text = {"en": text["en"] + f" {n} updates were added to dev.", "nl": text["nl"] + f" {n} updates toegevoegd aan dev.",
                "fr": text["fr"] + f" {n} mises à jour ajoutées au stade dev."}
    return {"light": light, "checked_at": rep["checked"], "text": text, "action": action,
            "findings": [{"light": i[0], "text": i[1], "action": i[2]} for i in found],
            "vulnerable": sum(len(p["vulns"]) for p in pk),
            "serious": sum(1 for p in pk for v in p["vulns"] if v["severity"] in SERIOUS and v["fixed"]),
            "runtimes_ending": sum(1 for r in rep.get("runtimes", []) if r["light"] != "g"),
            "waiting": len(upd.get("waiting", [])), "merged": len(upd.get("merged", []))}


PUBLIC_TEXT = {
    "g": {"en": "All software is up to date; no known vulnerabilities.", "nl": "Alle software is bijgewerkt; geen gekende kwetsbaarheden.",
          "fr": "Tous les logiciels sont à jour ; aucune vulnérabilité connue."},
    "a": {"en": "Routine maintenance is in progress.", "nl": "Gewoon onderhoud is bezig.", "fr": "Une maintenance de routine est en cours."},
    "r": {"en": "A security update is needed. The details are in the latest maintenance check's report.",
          "nl": "Er is een beveiligingsupdate nodig. De details staan in het rapport van de laatste onderhoudscontrole.",
          "fr": "Une mise à jour de sécurité est nécessaire. Les détails figurent dans le rapport du dernier contrôle de maintenance."},
}


PUBLIC_ACTION = {
    "a": {"en": "Nothing urgent: the developer takes it up in the normal course of work.",
          "nl": "Niets dringends: de ontwikkelaar neemt het op in het gewone werk.",
          "fr": "Rien d'urgent : le développeur s'en charge dans le cours normal du travail."},
    "r": {"en": "Ask the developer to apply the security update, then promote it on the release page.",
          "nl": "Vraag de ontwikkelaar de beveiligingsupdate toe te passen en zet ze daarna door op de releasepagina.",
          "fr": "Demandez au développeur d'appliquer la mise à jour de sécurité, puis publiez-la sur la page des versions."},
}


def public_report(rep):
    """What goes into the public repository and site: the light, a general sentence and what to do. No package
    names, findings or counts: this repository is public, and a list of open holes would only help an attacker.
    The full report is kept with the workflow run (--detail)."""
    s = rep["summary"]
    return {"checked": rep["checked"],
            "summary": {"light": s["light"], "checked_at": s["checked_at"], "text": PUBLIC_TEXT[s["light"]],
                        "action": PUBLIC_ACTION.get(s["light"]), "waiting": s["waiting"], "merged": s["merged"]}}


def build(args, net=None, today=None):
    net = net or Net()
    today = today or datetime.date.today()
    reqs = requirement_files()
    pkgs = {}
    for spec in args.pkgs or []:
        where, path = spec.split("=", 1)
        try:
            pkgs[where] = json.loads(pathlib.Path(path).read_text("utf-8"))
        except Exception:
            net.errors.append(f"package list for {where} missing")
    actions, runtimes = workflow_inventory()
    rep = {"checked": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
           "requirements": reqs,
           "packages": check_packages(pkgs, reqs, net),
           "actions": check_actions(actions, net),
           "runtimes": check_runtimes(runtimes, dockerfile_bases(), net, today),
           "image": check_image(args.trivy),
           "code_scanning": check_code_scanning(net),
           "updates": handle_updates(net, merge=args.merge)}
    rep["errors"] = net.errors
    rep["summary"] = summarise(rep)
    return rep


# ---------------------------------------------------------------- release gate

def gate(checkout, net=None):
    """Exit code for the stage check "security": 1 when a pinned or installed package has a HIGH or
    CRITICAL known vulnerability with a fix available. Unreachable database: warning, exit 0."""
    import importlib.metadata as md
    net = net or Net()
    root = pathlib.Path(checkout).resolve()
    pins = set()
    for f in requirement_files(root):
        for n, spec in read_requirements(root / f).items():
            m = re.fullmatch(r"==\s*([\w.]+)", spec)
            if m:
                pins.add((n, m.group(1)))
    for d in md.distributions():
        n = norm(d.metadata["Name"] or "")
        if n and n not in ("pip", "setuptools", "wheel"):
            pins.add((n, d.version))
    pins = sorted(pins)
    res = net.get("https://api.osv.dev/v1/querybatch", what="vulnerability database (OSV)",
                  data={"queries": [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in pins]})
    if res is None:
        print("warning: the vulnerability database could not be reached; not blocking (" + "; ".join(net.errors) + ")")
        return 0
    blocking = 0
    for (n, v), r in zip(pins, res.get("results", [])):
        for d in dedupe([vuln_detail(x["id"], n, net, v) for x in r.get("vulns", []) or []]):
            serious = d["severity"] in SERIOUS
            blocking += bool(serious and d["fixed"])
            print(f"{'BLOCKING' if serious and d['fixed'] else 'note'}: {n} {v}: {d['cve'] or d['id']} ({d['severity']})"
                  + (f", fixed in {d['fixed']}" if d["fixed"] else ", no fix yet") + (f": {d['summary']}" if d["summary"] else ""))
    if net.errors:
        print("warning: some vulnerability details could not be read, so their severity is unknown: " + "; ".join(net.errors[:5]))
    print(f"{len(pins)} packages checked, {blocking} blocking")
    return 1 if blocking else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pkgs", action="append", help="where=path to `pip list --format json` output")
    ap.add_argument("--trivy", help="Trivy JSON report of the server image")
    ap.add_argument("--merge", action="store_true", help="merge passing minor and patch updates into dev")
    ap.add_argument("--out", default=str(ROOT / "data" / "maintenance.json"))
    ap.add_argument("--detail", help="the full report (package names, findings): kept out of the public repository")
    ap.add_argument("--signal", help="also write the operations-page signal (ops/report_signal.py --from-json) here")
    ap.add_argument("--gate", metavar="CHECKOUT", help="release check only: exit 1 on a serious, fixable vulnerability")
    args = ap.parse_args(argv)
    if args.gate:
        return gate(args.gate)
    rep = build(args)
    if args.detail:
        pathlib.Path(args.detail).write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n", "utf-8")
    pub = public_report(rep)
    pathlib.Path(args.out).write_text(json.dumps(pub, indent=1, ensure_ascii=False) + "\n", "utf-8")
    s = rep["summary"]
    if args.signal:
        ps = pub["summary"]
        sig = {"id": "updates", "checked_at": ps["checked_at"], "light": {"g": "green", "a": "amber", "r": "red"}[ps["light"]],
               "text": ps["text"], "facts": {k: ps[k] for k in ("waiting", "merged")}}
        if ps["action"]:
            sig["action"] = ps["action"]
        pathlib.Path(args.signal).write_text(json.dumps(sig, ensure_ascii=False), "utf-8")
    print(json.dumps({k: s[k] for k in ("light", "vulnerable", "serious", "waiting", "merged")}))
    if rep["updates"]["merged"]:
        print("MERGED=" + ",".join(str(m["number"]) for m in rep["updates"]["merged"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
