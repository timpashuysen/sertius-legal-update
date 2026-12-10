"""Tests release.html in a real browser (Playwright, Chromium), with the data files and the GitHub API mocked.
Run from anywhere:

    pip install playwright        # once; uses the Chromium already on the machine, see browser() below
    python site/test_release.py

Checks, in English, Dutch and French: no "undefined" or "NaN" on the page, no console errors, Promote
disabled when a check failed and when nothing waits, read-only without a token, missing files. Then the
promote and rollback flows send the right request bodies and follow the run to the end, a refused token
shows an error, and the server mode (behind /auth/me) posts to ./promote and handles a 403.
"""
import functools, glob, http.server, json, os, pathlib, shutil, socketserver, sys, threading
from datetime import datetime, timedelta, timezone

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
NOW = datetime.now(timezone.utc)
SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def iso(**delta):
    return (NOW - timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%SZ")


def build(**over):
    b = {"sha": SHA, "short": SHA[:7], "built_at": iso(minutes=40), "passed": True,
         "checks": {"pipeline": "passed", "site": "passed", "database": "passed"},
         "run_url": "https://github.com/x/y/actions/runs/1", "base": "f" * 40,
         "commits": [{"sha": "1" * 40, "short": "1111111", "message": "Status page: show the database check", "author": "Tim", "date": iso(hours=3)},
                     {"sha": "2" * 40, "short": "2222222", "message": "Assessment: read annexes of rulings", "author": "Tim", "date": iso(days=2)}],
         "files": [{"path": "pipeline/assess.py", "status": "M"}, {"path": "site/app.js", "status": "M"},
                   {"path": "db/schema.sql", "status": "A"}, {"path": "old.txt", "status": "D"}]}
    b.update(over)
    return b


def releases(n=3):
    rs = []
    for k in range(n, 0, -1):
        r = {"id": "release-%d" % k, "number": k, "kind": "promote", "sha": str(k) * 40, "staging_sha": str(k) * 40,
             "at": iso(days=(n - k) * 3 + 1), "by": "Tim", "note": "Note %d" % k,
             "commits": [{"short": "abc%04d" % k, "message": "Change %d" % k}], "run_url": "https://github.com/x/y/actions/runs/%d" % k}
        rs.append(r)
    if n >= 2:
        rs[0]["kind"], rs[0]["restores"] = "rollback", "release-1"
        rs[0].pop("staging_sha")
    return {"releases": rs}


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
        for exe in sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux64/chrome"), reverse=True) + [shutil.which("google-chrome") or ""]:
            if exe and os.path.exists(exe):
                return p.chromium.launch(executable_path=exe)
        raise


class Mock:
    """Routes for one page: data files, the GitHub API, and optionally the app server."""

    def __init__(self, build=None, releases=None, dispatch_status=204):
        self.build, self.releases, self.dispatch_status = build, releases, dispatch_status
        self.dispatched, self.server_posts, self.runs, self.gets = [], [], {"promote.yml": [], "rollback.yml": []}, 0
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
                        r["conclusion"] = "success"
        return {"total_count": len(self.runs[wf]), "workflow_runs": [{k: v for k, v in r.items() if k != "_n"} for r in self.runs[wf]]}

    def install(self, page):
        page.route("**/staging/build.json*", lambda r: self.json(r, self.build))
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
            page.route("**/staff/release/state*", lambda r: self.json(r, {"build": self.build, "releases": self.releases}))

            def post(r):
                self.server_posts.append({"path": r.request.url.split("/staff/release/")[1], "body": json.loads(r.request.post_data)})
                if self.server["post_status"] < 300:   # the app server starts the workflow; GitHub then lists the run
                    self.new_run(self.server_posts[-1]["path"] + ".yml")
                self.json(r, {"ok": True} if self.server["post_status"] < 300 else {"error": "no"}, self.server["post_status"])
            page.route("**/staff/release/promote", post)
            page.route("**/staff/release/rollback", post)
        else:
            page.route("**/auth/me", lambda r: r.fulfill(status=404, body=""))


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


def clean(page, errors, name):
    body = page.inner_text("body")
    check("undefined" not in body and "NaN" not in body, name + ": no undefined or NaN")
    check(not errors, name + ": no console errors" + ("" if not errors else " " + repr(errors[:3])))


def main():
    httpd, base = serve()
    with sync_playwright() as p:
        b = browser(p)
        for lang in ("en", "nl", "fr"):
            # main state: something waits, checks passed, connected
            ctx, page, errors = open_page(b, base, Mock(build(), releases()), lang)
            t = texts(page)
            clean(page, errors, lang + " main")
            check(page.is_enabled("#promote"), lang + " main: Promote enabled")
            check(t["waitH"] in page.inner_text("#stg"), lang + " main: changes waiting shown")
            check(page.locator("button[data-act=rollback]").count() == 2, lang + " main: roll back offered on the two older releases")
            check(page.locator("#hist .v-ok").count() == 1, lang + " main: newest marked live")
            page.click("#promote")
            check(page.is_visible("#cf-promote") and t["cfData"] in page.inner_text("#cf-promote"), lang + " main: promote asks inline")
            clean(page, errors, lang + " confirm")
            page.click("[data-act=cancel]")
            page.click("button[data-act=rollback][data-id='release-2']")
            check(page.is_visible("#cf-rollback"), lang + " main: rollback asks inline")
            clean(page, errors, lang + " rollback confirm")
            ctx.close()

            # a check failed
            ctx, page, errors = open_page(b, base, Mock(build(passed=False, checks={"pipeline": "passed", "site": "failed", "database": "passed"}), releases()), lang)
            check(page.is_disabled("#promote") and page.inner_text("#why") == texts(page)["whyFail"], lang + " failed check: Promote disabled with reason")
            clean(page, errors, lang + " failed check")
            ctx.close()

            # nothing waits: empty commit list, and staging already promoted
            for name, bd in (("empty", build(commits=[], files=[])), ("promoted", build())):
                rs = releases()
                if name == "promoted":
                    rs["releases"][0]["staging_sha"] = SHA
                ctx, page, errors = open_page(b, base, Mock(bd, rs), lang)
                check(page.locator("#promote").count() == 0 and texts(page)["same"] in page.inner_text("#stg"), lang + " nothing waits (%s): no Promote, says same as production" % name)
                clean(page, errors, lang + " nothing waits " + name)
                ctx.close()

            # read only
            ctx, page, errors = open_page(b, base, Mock(build(), releases()), lang, token=False)
            t = texts(page)
            check(page.is_disabled("#promote") and page.inner_text("#why") == t["whyRO"], lang + " read only: Promote disabled")
            check(page.locator("button[data-act=rollback]:disabled").count() == 2, lang + " read only: roll back disabled")
            page.click("[data-act=open-conn]")
            check(page.is_visible("#ctok") and "personal-access-tokens/new" in page.inner_html("#acct"), lang + " read only: connect panel with token link")
            clean(page, errors, lang + " read only")
            ctx.close()

            # nothing there yet
            ctx, page, errors = open_page(b, base, Mock(None, None), lang)
            t = texts(page)
            check(t["noBuild"] in page.inner_text("#stg") and t["noRel"] in page.inner_text("#prod"), lang + " missing files: says so")
            clean(page, errors, lang + " missing files")
            ctx.close()

        # promote flow (GitHub mode)
        m = Mock(build(), releases())
        m.after_dispatch = lambda wf: setattr(m, "releases", {"releases": [dict(releases(4)["releases"][1], id="release-4", number=4, kind="promote", staging_sha=SHA)] + releases()["releases"]})
        ctx, page, errors = open_page(b, base, m, "en")
        page.fill("#note", "December fixes")
        page.click("#promote")
        page.click("[data-act=do-promote]")
        page.wait_for_function("document.getElementById('prog').innerText.indexOf(T().pRun) >= 0 || document.getElementById('prog').innerText.indexOf(T().pQueued) >= 0")
        page.wait_for_function("document.getElementById('prog').innerText.indexOf(T().pDone) >= 0", timeout=15000)
        d = m.dispatched[0] if m.dispatched else {}
        check(d.get("workflow") == "promote.yml" and d.get("body") == {"ref": "main", "inputs": {"sha": SHA, "by": "Tim", "note": "December fixes"}}, "promote: dispatch body " + json.dumps(d.get("body")))
        check(d.get("auth") == "Bearer tok123", "promote: sends the token")
        check("runs/new" in page.inner_html("#prog"), "promote: links the new run, not the old one")
        page.wait_for_function("document.getElementById('prod').innerText.indexOf('Release 4') >= 0", timeout=5000)
        check(True, "promote: reloads the files when done")
        clean(page, errors, "promote flow")
        ctx.close()

        # rollback flow
        m = Mock(build(), releases())
        ctx, page, errors = open_page(b, base, m, "nl")
        page.click("button[data-act=rollback][data-id='release-2']")
        page.fill("#rbnote", "Terug")
        page.click("[data-act=do-rollback]")
        page.wait_for_function("document.getElementById('prog').innerText.indexOf(T().pDone) >= 0", timeout=15000)
        d = m.dispatched[0] if m.dispatched else {}
        check(d.get("workflow") == "rollback.yml" and d.get("body") == {"ref": "main", "inputs": {"release": "release-2", "by": "Tim", "note": "Terug"}}, "rollback: dispatch body " + json.dumps(d.get("body")))
        clean(page, errors, "rollback flow")
        ctx.close()

        # a refused token
        m = Mock(build(), releases(), dispatch_status=401)
        ctx, page, errors = open_page(b, base, m, "fr")
        page.click("#promote")
        page.click("[data-act=do-promote]")
        page.wait_for_selector("#err .err")
        check(page.inner_text("#err") == texts(page)["e401gh"] and page.is_enabled("#promote"), "refused token: says so, Promote available again")
        errors[:] = [e for e in errors if "401" not in e]
        clean(page, errors, "refused token")
        ctx.close()

        # server mode
        m = Mock(build(), releases())
        m.server = {"me": {"signed_in": True, "email": "tim@example.com", "name": "Tim P", "role": "staff", "is_staff": True}, "post_status": 202}
        ctx, page, errors = open_page(b, base, m, "en", token=False, path="staff/release/")
        check("Signed in as Tim P" in page.inner_text("#acct"), "server: signed in as")
        check(page.is_enabled("#promote"), "server: Promote enabled without a token")
        check(page.get_attribute("#stg a", "href") == "https://timpashuysen.github.io/sertius-legal-update/staging/", "server: preview link is absolute")
        page.fill("#note", "Via server")
        page.click("#promote")
        page.click("[data-act=do-promote]")
        page.wait_for_function("document.getElementById('prog').innerText.indexOf(T().pDone) >= 0", timeout=15000)
        check(m.server_posts == [{"path": "promote", "body": {"sha": SHA, "note": "Via server"}}], "server: POST ./promote body " + json.dumps(m.server_posts))
        check(not m.dispatched, "server: no GitHub dispatch from the browser")
        page.click("button[data-act=rollback][data-id='release-1']")
        page.click("[data-act=do-rollback]")
        page.wait_for_function("document.getElementById('prog').innerText.indexOf(T().pDone) >= 0", timeout=15000)
        check(m.server_posts[-1] == {"path": "rollback", "body": {"release": "release-1", "note": ""}}, "server: POST ./rollback body")
        clean(page, errors, "server mode")
        ctx.close()

        m = Mock(build(), releases())
        m.server = {"me": {"signed_in": True, "email": "x@example.com", "name": "X", "role": "staff", "is_staff": True}, "post_status": 403}
        ctx, page, errors = open_page(b, base, m, "en", token=False, path="staff/release/")
        page.click("#promote")
        page.click("[data-act=do-promote]")
        page.wait_for_selector("#err .err")
        t = texts(page)
        check(page.inner_text("#err") == t["e403srv"] and page.is_disabled("#promote") and page.inner_text("#why") == t["whyDenied"], "server 403: not a release manager")
        errors[:] = [e for e in errors if "403" not in e]
        clean(page, errors, "server 403")
        ctx.close()

        m = Mock(build(), releases())
        m.server = {"me": {"signed_in": False}, "post_status": 202}
        ctx, page, errors = open_page(b, base, m, "en", token=False, path="staff/release/")
        check(page.is_disabled("#promote") and "/auth/login" in page.inner_html("#acct"), "server signed out: read only with sign-in link")
        clean(page, errors, "server signed out")
        ctx.close()

        # screenshots for a person to look at
        if os.environ.get("RELEASE_SHOTS"):
            for name, scale, width in (("release-en.png", 2, 1200), ("release-mobile.png", 2, 390)):
                ctx, page, errors = open_page(b, base, Mock(build(), releases()), "en", scale=scale, width=width)
                page.screenshot(path=os.path.join(os.environ["RELEASE_SHOTS"], name), full_page=True)
                ctx.close()
        b.close()
    httpd.shutdown()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
