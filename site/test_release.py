"""Tests release.html in a real browser (Playwright, Chromium), with the data files and the GitHub API mocked.
Run from anywhere:

    pip install playwright        # once; uses the Chromium already on the machine, see browser() below
    python site/test_release.py
    RELEASE_SHOTS=/tmp python site/test_release.py     # also writes release-en.png and release-mobile.png

Three stages: dev -> staging -> production. Checks, in English, Dutch and French: no "undefined" or "NaN"
on the page, no console errors, both promote buttons and the plain reasons they are disabled (a failed
check named, a blocked review, a review that did not run, read only), "same as the next stage" when
nothing waits, the confirm with the customer notes in the page language and the technical notes folded,
the release log merging production and staging entries with their labels, the automatic rollback and the
live-check badges, missing files. Then the flows: promote from dev and from staging and rollback send the
right request bodies and follow the run to the end, a failed promotion that rolled back by itself, a
refused token, and the server mode (behind /auth/me, under a report-only Content-Security-Policy).
"""
import urllib.parse
import functools, glob, http.server, json, os, pathlib, shutil, socketserver, sys, threading
from datetime import datetime, timedelta, timezone

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
NOW = datetime.now(timezone.utc)
SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"       # staging
DEV = "d4e5f60718293a4b5c6d7e8f9012345678a1b2c3"       # dev
LANGS = ("en", "nl", "fr")
CUSTOMER = {"en": "- The status page shows when the database was last checked.\n- Rulings now list their annexes.",
            "nl": "- De statuspagina toont wanneer de databank het laatst gecontroleerd werd.\n- Uitspraken vermelden nu hun bijlagen.",
            "fr": "- La page d'état indique quand la base de données a été contrôlée pour la dernière fois.\n- Les arrêts mentionnent désormais leurs annexes."}
TECH = "- **site**: status page reads `data/status.json` for the database check\n- pipeline: `assess.py` reads annexes of rulings;\n  costs about 2% more per run\n- No change to workflows"


def iso(**delta):
    return (NOW - timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%SZ")


def checks(**over):
    c = {"pipeline": "passed", "site": "passed", "database": "passed", "security": "passed", "review": "passed"}
    c.update(over)
    return c


def staging_build(**over):
    b = {"stage": "staging", "next": "production", "sha": SHA, "short": SHA[:7], "built_at": iso(minutes=40), "passed": True,
         "checks": checks(), "run_url": "https://github.com/x/y/actions/runs/1", "base": "f" * 40, "merge_base": "f" * 40,
         "commits": [{"sha": "1" * 40, "short": "1111111", "message": "Status page: show the database check", "author": "Tim", "date": iso(hours=3)},
                     {"sha": "2" * 40, "short": "2222222", "message": "Assessment: read annexes of rulings", "author": "Tim", "date": iso(days=2)}],
         "files": [{"path": "pipeline/assess.py", "status": "M"}, {"path": "site/app.js", "status": "M"},
                   {"path": "db/schema.sql", "status": "A"}, {"path": "old.txt", "status": "D"}],
         "review": {"verdict": "pass", "summary": "Two small, contained changes. Nothing of note.", "findings": [], "model": "m", "at": iso(minutes=38)},
         "notes": {"technical": TECH, "customer": dict(CUSTOMER), "model": "m"}}
    b.update(over)
    return b


def dev_build(**over):
    b = {"stage": "dev", "next": "staging", "sha": DEV, "short": DEV[:7], "built_at": iso(minutes=12), "passed": True,
         "checks": checks(), "run_url": "https://github.com/x/y/actions/runs/2", "base": SHA, "merge_base": SHA,
         "commits": [{"sha": "3" * 40, "short": "3333333", "message": "Release page: show the three stages", "author": "Tim", "date": iso(hours=1)}],
         "files": [{"path": "release.js", "status": "M"}, {"path": "release.html", "status": "M"}, {"path": "server/release.py", "status": "M"}],
         "review": {"verdict": "concerns", "summary": "The page change is sound. The server now accepts a stage name; it is checked, but worth a look.",
                    "findings": [{"severity": "medium", "file": "server/release.py", "text": "from is checked against a list; make sure null is refused."},
                                 {"severity": "low", "file": "release.js", "text": "A long note is cut at 300 characters in the page but 500 on the server."}],
                    "model": "m", "at": iso(minutes=10)},
         "notes": {"technical": "- site: release page shows dev, staging and production\n- server: /promote takes `from`", "customer": None, "model": "m"}}
    b.update(over)
    return b


def log():
    """A realistic release log: production entries (newest first) and dev -> staging entries."""
    rel = [
        {"id": "release-5", "number": 5, "kind": "promote", "stage": "production", "from": "staging", "to": "production",
         "sha": "5" * 40, "source_sha": "e" * 40, "staging_sha": "e" * 40, "at": iso(hours=2), "by": "Tim", "note": "Fixes after the failed release",
         "commits": [{"short": "abc0005", "message": "Collector: retry Wallex timeouts", "author": "Tim"}],
         "notes": {"technical": "- pipeline: Wallex timeouts retried", "customer": {"en": "- Fewer gaps in Walloon acts.", "nl": "- Minder gaten in Waalse besluiten.", "fr": "- Moins de lacunes dans les actes wallons."}, "model": "m"},
         "run_url": "https://github.com/x/y/actions/runs/55",
         "live_check": {"status": "passed", "at": iso(hours=2), "detail": "The live site serves 5555555 and works.", "run_url": "https://github.com/x/y/actions/runs/55"}},
        {"id": "release-4", "number": 4, "kind": "rollback", "stage": "production", "from": "production", "to": "production",
         "sha": "4" * 40, "restores": "release-2", "at": iso(days=1, hours=1), "by": "automatic check",
         "note": "The live site did not load the overview in time.", "commits": [], "notes": None, "run_url": "https://github.com/x/y/actions/runs/44"},
        {"id": "release-3", "number": 3, "kind": "promote", "stage": "production", "from": "staging", "to": "production",
         "sha": "3" * 40, "source_sha": "c" * 40, "at": iso(days=1, hours=2), "by": "Tim", "note": "",
         "commits": [{"short": "abc0003", "message": "Site: new overview", "author": "Tim"}], "notes": None, "run_url": "https://github.com/x/y/actions/runs/33",
         "live_check": {"status": "failed", "at": iso(days=1, hours=1), "detail": "The live site did not load the overview in time.", "run_url": "https://github.com/x/y/actions/runs/33"}},
        {"id": "release-2", "number": 2, "kind": "promote", "stage": "production", "from": "staging", "to": "production",
         "sha": "2" * 40, "staging_sha": "b" * 40, "at": iso(days=4), "by": "Tim", "note": "Note 2",
         "commits": [{"short": "abc0002", "message": "Change 2"}], "run_url": "https://github.com/x/y/actions/runs/22"},
        {"id": "release-1", "number": 1, "kind": "promote", "sha": "1" * 40, "staging_sha": "a" * 40, "at": iso(days=9), "by": "Tim", "note": "Note 1",
         "commits": [{"short": "abc0001", "message": "Change 1"}], "run_url": "https://github.com/x/y/actions/runs/11"},
    ]
    stg = [
        {"id": "staging-2", "number": 2, "kind": "promote", "stage": "staging", "from": "dev", "to": "staging",
         "sha": SHA, "source_sha": "9" * 40, "dev_sha": "9" * 40, "at": iso(hours=3), "by": "Tim", "note": "Database check on the status page",
         "commits": [{"short": "1111111", "message": "Status page: show the database check", "author": "Tim"}],
         "notes": {"technical": "- site: status page", "customer": {"en": "- Database check shown.", "nl": "- Databankcontrole getoond.", "fr": "- Contrôle de la base affiché."}, "model": "m"},
         "run_url": "https://github.com/x/y/actions/runs/66"},
        {"id": "staging-1", "number": 1, "kind": "promote", "stage": "staging", "from": "dev", "to": "staging",
         "sha": "8" * 40, "source_sha": "8" * 40, "at": iso(days=2), "by": "Tim", "note": "",
         "commits": [{"short": "2222222", "message": "Assessment: read annexes of rulings", "author": "Tim"}], "notes": None, "run_url": "https://github.com/x/y/actions/runs/67"},
    ]
    return {"releases": rel, "staging": stg}


# newest first, production and staging merged
LOG_ORDER = ["release-5", "staging-2", "release-4", "release-3", "staging-1", "release-2", "release-1"]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % httpd.server_address[1]


def browser(p):
    try:
        return p.chromium.launch()
    except Exception:
        # The installed Playwright may expect a newer browser build than the one on the machine
        exes = sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome"), reverse=True) + [shutil.which("google-chrome") or ""]
        for exe in exes:
            if exe and os.path.exists(exe):
                return p.chromium.launch(executable_path=exe)
        raise


class Mock:
    """Routes for one page: data files, the GitHub API, and optionally the app server."""

    def __init__(self, dev=None, staging=None, releases=None, dispatch_status=204):
        self.dev, self.staging, self.releases, self.dispatch_status = dev, staging, releases, dispatch_status
        self.dispatched, self.server_posts, self.runs = [], [], {"promote.yml": [], "rollback.yml": []}
        self.conclusion = "success"
        self.server = None          # {"me": {...}, "post_status": 202}
        self.after_dispatch = None  # called with the workflow name, to change the files the page reloads
        # an older completed run, which the page must not mistake for the new one
        for wf in self.runs:
            self.runs[wf].append({"id": 1 if wf == "promote.yml" else 2, "status": "completed", "conclusion": "success", "event": "workflow_dispatch",
                                  "created_at": iso(days=1), "html_url": "https://github.com/x/y/actions/runs/old"})

    def json(self, route, obj, status=200):
        if obj is None:
            route.fulfill(status=404, body="not found")
        else:
            route.fulfill(status=status, content_type="application/json", body=json.dumps(obj))

    def new_run(self, wf):
        self.runs[wf].insert(0, {"id": 900 + len(self.dispatched) + len(self.server_posts), "status": "queued", "conclusion": None, "event": "workflow_dispatch",
                                 "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "html_url": "https://github.com/x/y/actions/runs/new", "_n": 0})
        if self.after_dispatch:
            self.after_dispatch(wf)

    def github(self, route):
        req, url = route.request, route.request.url
        if req.method == "POST" and url.endswith("/dispatches"):
            wf = url.split("/workflows/")[1].split("/")[0]
            self.dispatched.append({"workflow": wf, "body": json.loads(req.post_data), "auth": req.headers.get("authorization", "")})
            if self.dispatch_status < 300:
                self.new_run(wf)
                route.fulfill(status=204, body="")
            else:
                self.json(route, {"message": "Bad credentials"}, self.dispatch_status)
            return
        if "/runs" in url:
            wf = url.split("/workflows/")[1].split("/")[0]
            self.json(route, self.step_runs(wf))
            return
        route.fulfill(status=404, body="")

    def step_runs(self, wf):
        for r in self.runs[wf]:          # every second look moves a new run one step: queued, in_progress, completed
            if "_n" in r and r["status"] != "completed":
                r["_n"] += 1
                if r["_n"] % 2 == 0:
                    r["status"] = "in_progress" if r["status"] == "queued" else "completed"
                    if r["status"] == "completed":
                        r["conclusion"] = self.conclusion
        return {"total_count": len(self.runs[wf]), "workflow_runs": [{k: v for k, v in r.items() if k != "_n"} for r in self.runs[wf]]}

    def install(self, page):
        page.route("**/dev/build.json*", lambda r: self.json(r, self.dev))
        page.route("**/staging/build.json*", lambda r: self.json(r, self.staging))
        page.route("**/ops/releases.json*", lambda r: self.json(r, self.releases))
        page.route("https://api.github.com/**", self.github)
        page.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, content_type="text/css", body=""))
        if self.server:
            html = (ROOT / "release.html").read_text("utf-8")
            js = (ROOT / "release.js").read_text("utf-8")
            # the app server's Content-Security-Policy, report-only so the test can still evaluate in the page:
            # a violation by the page shows as a console error and fails the test
            csp = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                   "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'")
            page.route("**/staff/release/", lambda r: r.fulfill(status=200, content_type="text/html", body=html,
                                                               headers={"Content-Security-Policy-Report-Only": csp}))
            page.route("**/staff/release/release.js", lambda r: r.fulfill(status=200, content_type="application/javascript", body=js))
            page.route("**/staff/release/run-status*", lambda r: self.json(r, {"runs": self.step_runs(
                r.request.url.split("workflow=")[1].split("&")[0] + ".yml")["workflow_runs"]}))
            page.route("**/auth/me", lambda r: self.json(r, self.server["me"]))
            page.route("**/staff/release/state*", lambda r: self.json(r, {
                "builds": {"dev": self.dev, "staging": self.staging},
                "releases": self.releases if self.releases is not None else {"releases": [], "staging": []}}))

            def post(r):
                self.server_posts.append({"path": r.request.url.split("/staff/release/")[1], "body": json.loads(r.request.post_data)})
                if self.server["post_status"] < 300:   # the app server starts the workflow; GitHub then lists the run
                    self.new_run(self.server_posts[-1]["path"] + ".yml")
                self.json(r, {"started": True} if self.server["post_status"] < 300 else {"error": "no"}, self.server["post_status"])
            page.route("**/staff/release/promote", post)
            page.route("**/staff/release/rollback", post)
        else:
            page.route("**/auth/me", lambda r: r.fulfill(status=404, body=""))


def full():
    return Mock(dev_build(), staging_build(), log())


FAILS = []


def check(cond, name):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def open_page(b, base, mock, lang="en", token=True, path="release.html", scale=1, width=1200):
    ctx = b.new_context(viewport={"width": width, "height": 900}, device_scale_factor=scale)
    init = "window.SLU_POLL_MS=80;window.SLU_LAG_MS=300;localStorage.setItem('slu-lang',%s);" % json.dumps(lang)
    if token:
        init += "localStorage.setItem('slu-release-token','tok123');localStorage.setItem('slu-release-by','Tim');"
    ctx.add_init_script(init)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def console(m):
        if "Content Security Policy" in m.text and "unsafe-eval" not in m.text:
            errors.append(m.text)  # report-only violations by the page (the test's own evaluate() needs eval)
            return
        if m.type != "error" or "unsafe-eval" in m.text:
            return
        # 404s the page expects: the server probe on GitHub Pages and files that do not exist yet
        if m.text.startswith("Failed to load resource") and "404" in m.text:
            u = (m.location or {}).get("url", "")
            if "/auth/me" in u or u.split("?")[0].endswith(".json"):
                return
        errors.append(m.text)
    page.on("console", console)
    mock.install(page)
    page.goto(base + path)
    page.wait_for_selector("#out section")
    return ctx, page, errors


def texts(page):
    return page.evaluate("T()")


def txt(page, sel):
    return page.text_content(sel) or ""   # not inner_text: some labels are upper-cased by CSS


def ev(page, js):
    return page.evaluate(js)


def clean(page, errors, name):
    body = page.inner_text("body")
    check("undefined" not in body and "NaN" not in body, name + ": no undefined or NaN")
    check(not errors, name + ": no console errors" + ("" if not errors else " " + repr(errors[:3])))


def wait_prog(page, key):
    page.wait_for_function("document.getElementById('prog').innerText.indexOf(T().%s) >= 0" % key, timeout=15000)


def per_language(b, base, lang):
    others = [l for l in LANGS if l != lang]

    # ---- the realistic state: both stages have something waiting and passed
    ctx, page, errors = open_page(b, base, full(), lang)
    t = texts(page)
    clean(page, errors, lang + " main")
    check(page.locator(".flow .tile").count() == 3 and [s.strip() for s in page.locator(".flow .tile .st").all_text_contents()] == [t["st"]["dev"], t["st"]["staging"], t["st"]["production"]],
          lang + " main: three stages in order")
    check(page.is_enabled("#promote-dev") and page.text_content("#promote-dev") == t["promote"]["dev"], lang + " main: Promote to staging enabled")
    check(page.is_enabled("#promote-staging") and page.text_content("#promote-staging") == t["promote"]["staging"], lang + " main: Promote to production enabled")
    check([x.strip() for x in page.locator("#dev .checks li").all_text_contents()] ==
          [t["chk"][k] + t["passed"] for k in ("pipeline", "site", "database", "security", "review")], lang + " main: every check with a plain label")
    check(t["rev"]["concerns"] in txt(page, "#dev .review") and "worth a look" in txt(page, "#dev .review"), lang + " main: dev review 'concerns' with summary")
    check(page.locator("#dev .review details.findings li").count() == 2 and not ev(page, "document.querySelector('#dev details.findings').open"), lang + " main: findings folded")
    check(t["rev"]["pass"] in txt(page, "#stg .review"), lang + " main: staging review 'no concerns'")
    check(fmt_aff(t, ["site", "server"]) in txt(page, "#dev"), lang + " main: plain Affects line")
    check(t["waitH"] in txt(page, "#stg") and page.locator("#stg > ul.list li").count() == 2, lang + " main: changes waiting on staging")
    check(page.get_attribute("#dev .links a", "href") == "dev/" and page.get_attribute("#stg .links a", "href") == "staging/", lang + " main: preview links")
    for sel, st in (("#dev", "sertiusdev"), ("#stg", "sertiusstaging"), ("#prod", "sertiusproduction")):
        hrefs = [page.get_attribute(sel + " .addr a:nth-of-type(1)", "href")] + page.eval_on_selector_all(sel + " .addr a", "as => as.map(a => a.href)")
        hosts = [urllib.parse.urlparse(h or "") for h in hrefs]
        check(any(u.scheme == "https" and (u.hostname or "").startswith(st) and (u.hostname or "").endswith(".scw.cloud") for u in hosts)
              and any((u.hostname or "") == "timpashuysen.github.io" for u in hosts)
              and t["addr"]["app"] in txt(page, sel + " .addr"), lang + " main: %s shows its app server and public site address" % sel)
    # production
    check("5" in txt(page, "#prod .big") and txt(page, "#prod [data-lc]") == t["lc"]["passed"], lang + " main: production release with live check passed")
    # release log
    order = page.eval_on_selector_all("#log li[data-entry]", "els => els.map(e => e.dataset.entry)")
    check(order == LOG_ORDER, lang + " log: production and staging merged, newest first " + repr(order))
    check(txt(page, "#log li[data-entry='staging-2'] .kind") == t["kStg"] and txt(page, "#log li[data-entry='release-5'] .kind") == t["kProd"],
          lang + " log: Dev -> Staging and Staging -> Production labels")
    auto = txt(page, "#log li[data-entry='release-4']")
    check(t["autoRb"] in auto and t["byAuto"] in auto and ev(page, "T().autoWhy.replace('{r}', T().relN.replace('{n}', '2'))") in auto,
          lang + " log: automatic rollback shown as such")
    check(page.locator("#log li[data-entry='release-4'] .kind.v-bad").count() == 1, lang + " log: automatic rollback marked red")
    check(txt(page, "#log li[data-entry='release-3'] [data-lc]") == t["lc"]["failed"] and txt(page, "#log li[data-entry='release-5'] [data-lc]") == t["lc"]["passed"],
          lang + " log: live-check badges")
    check(page.locator("#log li[data-entry='release-2'] [data-lc]").count() == 0 and page.locator("#log li.e-stg [data-lc]").count() == 0,
          lang + " log: no live-check badge where none ran")
    check(CUSTOMER_LOG[lang] in txt(page, "#log li[data-entry='release-5'] details.cust") and not ev(page, "document.querySelector(\"#log li[data-entry='release-5'] details.cust\").open"),
          lang + " log: customer notes in page language, folded")
    check(page.locator("#log li[data-entry='release-5'] details.tech").count() == 1, lang + " log: technical notes folded")
    check(page.locator("button[data-act=rollback]").count() == 4 and page.locator("#log li.e-stg button[data-act=rollback]").count() == 0,
          lang + " log: roll back offered on older production releases only")
    page.click("button[data-act=filter][data-f=prod]")
    check(page.locator("#log li.e-stg").count() == 0 and page.locator("#log li.e-prod").count() == 5, lang + " log: production only filter")
    page.click("button[data-act=filter][data-f=all]")
    check(page.locator("#log li.e-stg").count() == 2, lang + " log: all again")
    # confirm staging -> production
    page.click("#promote-staging")
    cf = txt(page, "#cf-staging")
    check(page.is_visible("#cf-staging") and t["cfData"]["staging"] in cf and t["custH"] in cf, lang + " confirm staging: asks inline with notes")
    check(CUSTOMER[lang].split("\n")[0][2:] in cf and not any(CUSTOMER[o].split("\n")[0][2:] in cf for o in others), lang + " confirm staging: customer notes in page language only")
    check(page.locator("#cf-staging ul.notes").first.locator("li").count() == 2, lang + " confirm staging: customer bullets as a list")
    check(not ev(page, "document.querySelector('#cf-staging details.tech').open") and page.locator("#cf-staging details.tech li").count() == 3,
          lang + " confirm staging: technical notes folded, bullets joined")
    check(page.locator("#cf-staging details.tech code").count() == 2 and page.locator("#cf-staging details.tech b").count() == 1, lang + " confirm staging: markdown code and bold")
    check(page.is_visible("#note"), lang + " confirm staging: note field")
    clean(page, errors, lang + " confirm staging")
    page.click("[data-act=cancel]")
    # confirm dev -> staging: no customer-visible change
    page.click("#promote-dev")
    cf = txt(page, "#cf-dev")
    check(page.is_visible("#cf-dev") and t["noCust"] in cf and t["cfData"]["dev"] in cf and page.locator("#cf-dev details.tech").count() == 1,
          lang + " confirm dev: 'no changes customers will notice' and technical fold-out")
    page.click("[data-act=cancel]")
    page.click("button[data-act=rollback][data-id='release-2']")
    check(page.is_visible("#cf-rollback"), lang + " rollback asks inline")
    clean(page, errors, lang + " rollback confirm")
    ctx.close()

    # ---- a check failed, named
    ctx, page, errors = open_page(b, base, Mock(dev_build(), staging_build(passed=False, checks=checks(site="failed")), log()), lang)
    t = texts(page)
    exp = ev(page, "T().whyCheck.replace('{c}', T().chk.site)")
    check(page.is_disabled("#promote-staging") and page.inner_text("#why-staging") == exp, lang + " failed check: Promote to production disabled, check named")
    check(page.is_enabled("#promote-dev"), lang + " failed check: dev unaffected")
    check(t["tile"]["blocked"] in txt(page, ".flow"), lang + " failed check: shown in the overview")
    clean(page, errors, lang + " failed check")
    ctx.close()

    ctx, page, errors = open_page(b, base, Mock(dev_build(passed=False, checks=dict(checks(pipeline="failed", database="failed"), lint="passed")), staging_build(), log()), lang)
    exp = ev(page, "T().whyChecks.replace('{c}', T().chk.pipeline + ', ' + T().chk.database)")
    check(page.is_disabled("#promote-dev") and page.inner_text("#why-dev") == exp, lang + " two failed checks: both named")
    check("Lint" in txt(page, "#dev .checks"), lang + " unknown check key shown")
    clean(page, errors, lang + " two failed checks")
    ctx.close()

    # ---- the review blocked it (even if the build says passed), and the review did not run
    blocked = dev_build(review=dict(dev_build()["review"], verdict="block", summary="A token is printed in the run log."))
    ctx, page, errors = open_page(b, base, Mock(blocked, staging_build(), log()), lang)
    t = texts(page)
    check(page.is_disabled("#promote-dev") and page.inner_text("#why-dev") == t["whyBlock"] and t["rev"]["block"] in txt(page, "#dev .review"),
          lang + " blocked review: Promote to staging disabled, says so")
    clean(page, errors, lang + " blocked review")
    ctx.close()
    norev = staging_build(passed=False, checks=checks(review="failed"), review={"verdict": "not_run", "summary": "The automatic review could not run.", "findings": []})
    ctx, page, errors = open_page(b, base, Mock(dev_build(), norev, log()), lang)
    t = texts(page)
    check(page.is_disabled("#promote-staging") and page.inner_text("#why-staging") == t["whyNoRev"] and t["rev"]["not_run"] in txt(page, "#stg .review"),
          lang + " review not run: disabled, says so")
    clean(page, errors, lang + " review not run")
    ctx.close()

    # ---- nothing waits: empty commit list, or the newest log entry came from this build
    lg = log()
    lg["staging"][0]["source_sha"] = DEV
    lg["releases"][0]["source_sha"] = SHA
    for name, m in (("empty", Mock(dev_build(commits=[], files=[], review=None, notes=None), staging_build(commits=[], files=[]), log())),
                    ("promoted", Mock(dev_build(), staging_build(), lg))):
        ctx, page, errors = open_page(b, base, m, lang)
        t = texts(page)
        check(page.locator("#promote-dev").count() == 0 and t["same"]["dev"] in txt(page, "#dev"), lang + " nothing waits on dev (%s): no button, same as staging" % name)
        check(page.locator("#promote-staging").count() == 0 and t["same"]["staging"] in txt(page, "#stg"), lang + " nothing waits on staging (%s): no button, same as production" % name)
        clean(page, errors, lang + " nothing waits " + name)
        ctx.close()

    # ---- no release notes yet
    ctx, page, errors = open_page(b, base, Mock(dev_build(), staging_build(notes=None), log()), lang)
    page.click("#promote-staging")
    check(texts(page)["noNotes"] in txt(page, "#cf-staging"), lang + " no notes: says so")
    clean(page, errors, lang + " no notes")
    ctx.close()

    # ---- read only
    ctx, page, errors = open_page(b, base, full(), lang, token=False)
    t = texts(page)
    check(page.is_disabled("#promote-dev") and page.is_disabled("#promote-staging") and page.inner_text("#why-staging") == t["whyRO"], lang + " read only: both disabled")
    check(page.locator("button[data-act=rollback]:disabled").count() == 4, lang + " read only: roll back disabled")
    page.click("[data-act=open-conn]")
    check(page.is_visible("#ctok") and "personal-access-tokens/new" in page.inner_html("#acct"), lang + " read only: connect panel with token link")
    clean(page, errors, lang + " read only")
    ctx.close()

    # ---- nothing there yet; and a log from before the dev stage existed
    ctx, page, errors = open_page(b, base, Mock(None, None, None), lang)
    t = texts(page)
    check(t["noBuild"]["dev"] in txt(page, "#dev") and t["noBuild"]["staging"] in txt(page, "#stg") and t["noRel"] in txt(page, "#prod") and t["noRel"] in txt(page, "#log"),
          lang + " missing files: says so")
    clean(page, errors, lang + " missing files")
    ctx.close()
    ctx, page, errors = open_page(b, base, Mock(None, staging_build(), {"releases": log()["releases"]}), lang)
    check(page.locator("#log li.e-prod").count() == 5 and page.is_enabled("#promote-staging"), lang + " older log without staging list, no dev build")
    clean(page, errors, lang + " older log")
    ctx.close()


CUSTOMER_LOG = {"en": "Fewer gaps in Walloon acts.", "nl": "Minder gaten in Waalse besluiten.", "fr": "Moins de lacunes dans les actes wallons."}


def fmt_aff(t, areas):
    return t["affects"].replace("{a}", ", ".join(t["area"][a] for a in areas))


def flows(b, base):
    # promote staging -> production (GitHub mode)
    m = full()

    def done(wf):
        lg = log()
        lg["releases"].insert(0, dict(lg["releases"][0], id="release-6", number=6, source_sha=SHA, at=iso(seconds=1), live_check={"status": "passed", "at": iso(), "detail": "", "run_url": ""}))
        m.releases = lg
    m.after_dispatch = done
    ctx, page, errors = open_page(b, base, m, "en")
    page.click("#promote-staging")
    page.fill("#note", "December fixes")
    page.click("[data-act=do-promote]")
    page.wait_for_function("document.getElementById('prog').innerText.indexOf(T().pRun) >= 0 || document.getElementById('prog').innerText.indexOf(T().pQueued) >= 0")
    check(texts(page)["pTitle"]["staging"] in page.inner_text("#prog"), "promote staging: progress titled")
    wait_prog(page, "pDone")
    d = m.dispatched[0] if m.dispatched else {}
    check(d.get("workflow") == "promote.yml" and d.get("body") == {"ref": "main", "inputs": {"from": "staging", "sha": SHA, "by": "Tim", "note": "December fixes"}},
          "promote staging: dispatch body " + json.dumps(d.get("body")))
    check(d.get("auth") == "Bearer tok123", "promote staging: sends the token")
    check("runs/new" in page.inner_html("#prog"), "promote staging: links the new run, not the old one")
    page.wait_for_function("document.getElementById('prod').innerText.indexOf('Release 6') >= 0", timeout=5000)
    check(page.locator("#promote-staging").count() == 0, "promote staging: reloads, staging now the same as production")
    clean(page, errors, "promote staging flow")
    ctx.close()

    # promote dev -> staging (GitHub mode)
    m = full()
    ctx, page, errors = open_page(b, base, m, "fr")
    page.click("#promote-dev")
    page.click("[data-act=do-promote]")
    wait_prog(page, "pDone")
    d = m.dispatched[0] if m.dispatched else {}
    check(d.get("body") == {"ref": "main", "inputs": {"from": "dev", "sha": DEV, "by": "Tim", "note": ""}}, "promote dev: dispatch body " + json.dumps(d.get("body")))
    t = texts(page)
    check(t["pTitle"]["dev"] in page.inner_text("#prog") and t["pDoneMsg"]["dev"] in page.inner_text("#prog"), "promote dev: progress and done message")
    page.wait_for_function("!document.getElementById('promote-dev')", timeout=5000)
    check(t["same"]["dev"] in txt(page, "#dev"), "promote dev: dev shown as the same as staging afterwards")
    clean(page, errors, "promote dev flow")
    ctx.close()

    # a promotion whose live check failed: the run fails, production went back by itself
    m = full()
    m.conclusion = "failure"

    def rolled(wf):
        lg = log()
        lg["releases"][:0] = [
            {"id": "release-7", "number": 7, "kind": "rollback", "stage": "production", "sha": "7" * 40, "restores": "release-5", "at": iso(seconds=1),
             "by": "automatic check", "note": "Overview did not load.", "commits": [], "notes": None, "run_url": "https://github.com/x/y/actions/runs/77"},
            {"id": "release-6", "number": 6, "kind": "promote", "stage": "production", "sha": "6" * 40, "source_sha": SHA, "at": iso(seconds=2), "by": "Tim",
             "note": "", "commits": [], "notes": None, "run_url": "https://github.com/x/y/actions/runs/77",
             "live_check": {"status": "failed", "at": iso(), "detail": "Overview did not load.", "run_url": "https://github.com/x/y/actions/runs/77"}}]
        m.releases = lg
    m.after_dispatch = rolled
    ctx, page, errors = open_page(b, base, m, "en")
    page.click("#promote-staging")
    page.click("[data-act=do-promote]")
    wait_prog(page, "pFail")
    t = texts(page)
    check(t["pFailProd"] in page.inner_text("#prog"), "failed promotion: says production may have gone back by itself")
    page.wait_for_function("document.getElementById('prod').innerText.indexOf('Release 7') >= 0", timeout=5000)
    check(t["autoWhy"].replace("{r}", "Release 5") in txt(page, "#prod") and t["byAuto"] in txt(page, "#prod"), "failed promotion: production card shows the automatic rollback")
    check(txt(page, "#log li[data-entry='release-6'] [data-lc]") == t["lc"]["failed"], "failed promotion: live check failed on the release")
    check(page.locator("#prod [data-lc]").count() == 0, "failed promotion: no pending badge on a rollback")
    clean(page, errors, "failed promotion")
    ctx.close()

    # rollback flow
    m = full()
    ctx, page, errors = open_page(b, base, m, "nl")
    page.click("button[data-act=rollback][data-id='release-2']")
    page.fill("#rbnote", "Terug")
    page.click("[data-act=do-rollback]")
    wait_prog(page, "pDone")
    d = m.dispatched[0] if m.dispatched else {}
    check(d.get("workflow") == "rollback.yml" and d.get("body") == {"ref": "main", "inputs": {"release": "release-2", "by": "Tim", "note": "Terug"}},
          "rollback: dispatch body " + json.dumps(d.get("body")))
    clean(page, errors, "rollback flow")
    ctx.close()

    # a refused token
    m = Mock(dev_build(), staging_build(), log(), dispatch_status=401)
    ctx, page, errors = open_page(b, base, m, "fr")
    page.click("#promote-staging")
    page.click("[data-act=do-promote]")
    page.wait_for_selector("#err .err")
    check(page.inner_text("#err") == texts(page)["e401gh"] and page.is_enabled("#promote-staging"), "refused token: says so, Promote available again")
    errors[:] = [e for e in errors if "401" not in e]
    clean(page, errors, "refused token")
    ctx.close()


def server_mode(b, base):
    for lang in LANGS:
        m = full()
        m.server = {"me": {"signed_in": True, "email": "tim@example.com", "name": "Tim P", "role": "staff", "is_staff": True}, "post_status": 202}
        ctx, page, errors = open_page(b, base, m, lang, token=False, path="staff/release/")
        t = texts(page)
        check(t["signedIn"].replace("{n}", "Tim P") in page.inner_text("#acct"), lang + " server: signed in as")
        check(page.is_enabled("#promote-dev") and page.is_enabled("#promote-staging"), lang + " server: both Promote buttons enabled without a token")
        check(page.get_attribute("#stg .links a", "href") == "https://timpashuysen.github.io/sertius-legal-update/staging/" and
              page.get_attribute("#dev .links a", "href") == "https://timpashuysen.github.io/sertius-legal-update/dev/", lang + " server: preview links are absolute")
        check(page.locator("#log li.e-stg").count() == 2, lang + " server: log has the staging entries")
        clean(page, errors, lang + " server mode")
        if lang != "en":
            ctx.close()
            continue
        page.click("#promote-staging")
        page.fill("#note", "Via server")
        page.click("[data-act=do-promote]")
        wait_prog(page, "pDone")
        check(m.server_posts == [{"path": "promote", "body": {"from": "staging", "sha": SHA, "note": "Via server"}}], "server: POST ./promote body " + json.dumps(m.server_posts))
        check(not m.dispatched, "server: no GitHub dispatch from the browser")
        page.click("[data-act=close-job]")
        page.click("#promote-dev")
        page.click("[data-act=do-promote]")
        wait_prog(page, "pDone")
        check(m.server_posts[-1] == {"path": "promote", "body": {"from": "dev", "sha": DEV, "note": ""}}, "server: POST ./promote from dev")
        page.click("[data-act=close-job]")
        page.click("button[data-act=rollback][data-id='release-1']")
        page.click("[data-act=do-rollback]")
        wait_prog(page, "pDone")
        check(m.server_posts[-1] == {"path": "rollback", "body": {"release": "release-1", "note": ""}}, "server: POST ./rollback body")
        clean(page, errors, "server mode flows")
        ctx.close()

    m = full()
    m.server = {"me": {"signed_in": True, "email": "x@example.com", "name": "X", "role": "staff", "is_staff": True}, "post_status": 403}
    ctx, page, errors = open_page(b, base, m, "en", token=False, path="staff/release/")
    page.click("#promote-dev")
    page.click("[data-act=do-promote]")
    page.wait_for_selector("#err .err")
    t = texts(page)
    check(page.inner_text("#err") == t["e403srv"] and page.is_disabled("#promote-dev") and page.is_disabled("#promote-staging") and page.inner_text("#why-staging") == t["whyDenied"],
          "server 403: not a release manager")
    errors[:] = [e for e in errors if "403" not in e]
    clean(page, errors, "server 403")
    ctx.close()

    m = full()
    m.server = {"me": {"signed_in": False}, "post_status": 202}
    ctx, page, errors = open_page(b, base, m, "en", token=False, path="staff/release/")
    check(page.is_disabled("#promote-staging") and page.is_disabled("#promote-dev") and "/auth/login" in page.inner_html("#acct"), "server signed out: read only with sign-in link")
    clean(page, errors, "server signed out")
    ctx.close()

    m = Mock(None, None, None)
    m.server = {"me": {"signed_in": True, "name": "Tim P"}, "post_status": 202}
    ctx, page, errors = open_page(b, base, m, "nl", token=False, path="staff/release/")
    check(texts(page)["noBuild"]["dev"] in txt(page, "#dev"), "server: missing builds")
    clean(page, errors, "server missing")
    ctx.close()


def main():
    httpd, base = serve()
    with sync_playwright() as p:
        b = browser(p)
        for lang in LANGS:
            per_language(b, base, lang)
        flows(b, base)
        server_mode(b, base)

        # screenshots for a person to look at
        if os.environ.get("RELEASE_SHOTS"):
            scale = int(os.environ.get("RELEASE_SHOTS_SCALE", "2"))
            for name, width in (("release-en.png", 1200), ("release-mobile.png", 390)):
                ctx, page, errors = open_page(b, base, full(), "en", scale=scale, width=width)
                page.screenshot(path=os.path.join(os.environ["RELEASE_SHOTS"], name), full_page=True)
                ctx.close()
        b.close()
    httpd.shutdown()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
