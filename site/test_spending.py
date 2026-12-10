"""Tests the spending page (server/static/spending.html) in a real browser (Playwright, Chromium), with the
figures from server.billing.demo() and variations of it. Run from the repository root:

    python site/test_spending.py [--shots DIR]

Checks in English, Dutch and French: no "undefined", "NaN" or "{" placeholders, no console errors, every
platform with its label (billed, estimate, not connected, could not be read), the euro totals, the month
table, the Claude limit line; the sign-in and not-allowed messages; the error message when the figures cannot
be loaded; and that "Read again now" asks for a refresh.
"""
import copy, http.server, json, pathlib, socketserver, sys, threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import billing  # noqa: E402

STATIC = ROOT / "server" / "static"
STATE = {"status": 200, "body": None, "asked": []}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/staff/spending/data"):
            STATE["asked"].append(self.path)
            body = json.dumps(STATE["body"]).encode() if STATE["status"] == 200 else b'{"error":"x"}'
            self.send_response(STATE["status"]); self.send_header("Content-Type", "application/json")
        elif path == "/staff/links.js":
            body = (STATIC / "stafflinks.js").read_bytes()
            self.send_response(200); self.send_header("Content-Type", "application/javascript")
        elif path == "/api/me/links":
            body = json.dumps({"label": "Staff", "links": [{"key": "spending", "href": "/staff/spending/", "label": "Spending"},
                                                          {"key": "ops", "href": "/staff/ops/", "label": "Operations"}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
        elif path in ("/staff/spending/", "/staff/spending/spending.js"):
            f = "spending.html" if path.endswith("/") else "spending.js"
            body = (STATIC / f).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8" if f.endswith(".html") else "application/javascript")
        else:
            body = b""
            self.send_response(404)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)


def variants():
    full = billing.demo()
    fx = {"date": full["fx"]["date"], "USD": full["fx"]["usd_per_eur"]}
    now = billing.dt.datetime.now(billing.dt.timezone.utc)
    cur = full["month"]
    for p in full["platforms"]:        # the EU route is on this month: AWS bills Claude
        if p["id"] == "aws":
            p["months"][cur] = 4.18
            p["extra"]["claude"][cur] = 3.95
    full = billing.summarise(full["platforms"], full["months"], fx, now, billing.load_config())
    mixed = copy.deepcopy(full)
    for p in mixed["platforms"]:
        if p["id"] == "claude":
            p.update(basis="estimated", extra={"since": "2026-12-09"})
        if p["id"] == "aws":
            p.update(state="not_connected", basis=None)
        if p["id"] == "scaleway":
            p.update(state="error", error="auth")
        if p["id"] == "github":
            p.update(state="not_connected", basis="plan", extra={})
    mixed = billing.summarise(mixed["platforms"], mixed["months"], fx, now, billing.load_config())
    nofx = copy.deepcopy(mixed)
    nofx["fx"], nofx["totals_eur"] = None, None
    return {"full": full, "mixed": mixed, "nofx": nofx}


def main(argv):
    shots = pathlib.Path(argv[argv.index("--shots") + 1]) if "--shots" in argv else None
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/staff/spending/" % srv.server_address[1]
    fails = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    V = variants()
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch()
        except Exception:
            br = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        for lang in ("en", "nl", "fr"):
            for name, data in V.items():
                STATE.update(status=200, body=data)
                ctx = br.new_context(viewport={"width": 1180, "height": 900})
                ctx.add_init_script("localStorage.setItem('slu-lang', %r)" % lang)
                pg = ctx.new_page()
                errors = []
                pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url)
                pg.wait_for_selector("table")
                text = pg.inner_text("body")
                tag = "%s/%s" % (lang, name)
                for bad in ("undefined", "NaN", "{", "}", "null"):
                    check(bad not in text, "%s: %r on the page" % (tag, bad))
                check(not errors, "%s: console errors %s" % (tag, errors))
                check(pg.locator("ul.plats > li").count() == 4, tag + ": four platforms")
                check(pg.locator("tbody tr").count() == 12, tag + ": twelve months")
                pg.wait_for_selector("#stafflinks a")
                check(pg.locator("#stafflinks a[aria-current]").count() == 1, tag + ": staff footer marks this page")
                badges = pg.locator(".v").all_inner_texts()
                if name == "full":
                    check(len(set(badges)) == 2, tag + ": Claude our estimate, the rest billed")
                    check(pg.locator("ul.plats > li").first.locator(".pl").count() == 3, tag + ": Claude not counted twice line")
                    check("€" in pg.inner_text(".sum"), tag + ": euro totals")
                    check(pg.locator(".meter").count() == 1, tag + ": Claude limit meter")
                    check(pg.locator("th.tot").count() == 1, tag + ": total column")
                else:
                    check(len(set(badges)) == 4, tag + ": four different labels, got %s" % badges)
                if name == "nofx":
                    check(pg.locator("th.tot").count() == 0, tag + ": no euro total without a rate")
                if shots and name in ("full", "mixed"):
                    shots.mkdir(parents=True, exist_ok=True)
                    pg.screenshot(path=str(shots / ("spending-%s-%s.png" % (name, lang))), full_page=True)
                    if lang == "en" and name == "full":
                        pg.set_viewport_size({"width": 390, "height": 844})
                        pg.screenshot(path=str(shots / "spending-mobile.png"), full_page=True)
                ctx.close()
        # read again
        STATE.update(status=200, body=V["full"], asked=[])
        pg = br.new_page()
        pg.goto(url); pg.wait_for_selector("#again")
        pg.click("#again"); pg.wait_for_timeout(300)
        check(any("refresh=1" in a for a in STATE["asked"]), "read again asks for refresh=1")
        # signed out, not allowed, failure
        for status, want in ((401, "Sign in"), (403, "Only administrators"), (500, "could not be loaded")):
            STATE.update(status=status)
            pg = br.new_page()
            pg.goto(url); pg.wait_for_timeout(400)
            check(want in pg.inner_text("body"), "status %d shows %r" % (status, want))
            check(pg.locator("table").count() == 0, "status %d shows no figures" % status)
        br.close()
    srv.shutdown()
    if fails:
        print("FAILED:\n- " + "\n- ".join(fails))
        sys.exit(1)
    print("spending page: all checks passed (3 languages x 3 variants, read again, sign-in, refused, failure)")


if __name__ == "__main__":
    main(sys.argv[1:])
