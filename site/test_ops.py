"""Tests ops.html (the operations page) in a real browser (Playwright, Chromium) with health.json made by
ops/health.py from fixtures. Run from anywhere:

    python site/test_ops.py [--shots DIR]

Checks in English, Dutch and French: no "undefined", "NaN" or "{" placeholders, no console errors, every light
shown with its state, the what-to-do line on red and amber lights only, the stale warning when the checks stopped,
and the error message when health.json cannot be loaded.
"""
import functools, http.server, json, pathlib, socketserver, sys, tempfile, threading
from datetime import datetime, timedelta, timezone

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops"))
import health  # noqa: E402

NOW = datetime.now(timezone.utc)


def iso(**d):
    return (NOW - timedelta(**d)).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_health(checked=None):
    cfg = json.loads((ROOT / "ops/monitor.json").read_text())
    st = {"ran": iso(minutes=30), "sources": {k: {"ok": True} for k in health.SOURCES}, "newest": {k: NOW.strftime("%Y-%m-%d") for k in health.SOURCES}}
    st["sources"]["staatsblad"] = {"ok": False, "failing_since": iso(days=1), "failed_runs": 30, "index_stalled_since": "2026-11-23"}
    ctx = {"status": st, "probes": [{"path": "", "ok": True, "why": ""}],
           "runs": [{"status": "completed", "conclusion": "success", "updated_at": iso(minutes=30), "html_url": "https://github.com/x/y/actions/runs/1"}],
           "build": {"passed": True, "commits": [{"short": "a"}], "run_url": "https://github.com/x"},
           "releases": {"releases": [{"id": "release-2", "number": 2, "kind": "promote", "by": "Tim", "at": iso(days=1)}]},
           "signals": {"updates": {"light": "green", "checked_at": iso(hours=2), "text": {"en": "No known vulnerabilities.", "nl": "Geen bekende kwetsbaarheden.", "fr": "Aucune vulnérabilité connue."}}}}
    h = health.evaluate(ctx, cfg, NOW, {"runs": {"a": {"at": iso(hours=1), "usd": 1.25}}})
    if checked:
        h["checked_at"] = checked
    return h


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(d):
    httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(d)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % httpd.server_address[1]


def browser(p):
    try:
        return p.chromium.launch()
    except Exception:
        return p.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--headless", "--no-sandbox"])


def main():
    shots = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else None
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "ops.html").write_text((ROOT / "ops.html").read_text())
        (tmp / "ops.js").write_text((ROOT / "ops.js").read_text())
        (tmp / "fresh.json").write_text(json.dumps(make_health()))
        (tmp / "stale.json").write_text(json.dumps(make_health(iso(hours=6))))
        httpd, base = serve(tmp)
        with sync_playwright() as p:
            b = browser(p)
            for case, src in (("fresh", "fresh.json"), ("stale", "stale.json"), ("missing", "missing.json")):
                for lang in ("en", "nl", "fr"):
                    pg = b.new_page(viewport={"width": 1100, "height": 900})
                    errs = []
                    pg.on("console", lambda m: m.type == "error" and "missing.json" not in m.text and "404" not in m.text and errs.append(m.text))
                    pg.on("pageerror", lambda e: errs.append(str(e)))
                    pg.route("**/fonts.googleapis.com/**", lambda r: r.fulfill(status=200, content_type="text/css", body=""))
                    pg.add_init_script("window.SLU_HEALTH_URL=%s; localStorage.setItem('slu-lang', %s);" % (json.dumps(base + src), json.dumps(lang)))
                    pg.goto(base + "ops.html")
                    pg.wait_for_function("!document.querySelector('#out .empty')", timeout=5000)
                    text = pg.inner_text("body")
                    where = "%s/%s" % (case, lang)
                    for bad in ("undefined", "NaN", "{n}", "{w}", "[object"):
                        if bad in text:
                            fails.append("%s: page shows %r" % (where, bad))
                    if errs:
                        fails.append("%s: console errors %s" % (where, errs))
                    if case == "missing":
                        if not pg.query_selector(".err"):
                            fails.append(where + ": no error message")
                    else:
                        n = len(pg.query_selector_all("ul.lights > li"))
                        want = len(health.ORDER) + (1 if case == "stale" else 0)
                        if n != want:
                            fails.append("%s: %d lights, expected %d" % (where, n, want))
                        reds = pg.query_selector_all("ul.lights > li .l-red")
                        if not reds:
                            fails.append(where + ": no red light (Staatsblad)")
                        if len(pg.query_selector_all("#l-sources .do")) != 1:
                            fails.append(where + ": sources light lacks its what-to-do line")
                        if pg.query_selector("#l-site .do") or pg.query_selector("#l-run .do"):
                            fails.append(where + ": a green light shows a what-to-do line")
                        if case == "stale" and not pg.query_selector("#l-monitor"):
                            fails.append(where + ": no stale warning")
                        if lang == "fr" and "Moniteur belge" not in text:
                            fails.append(where + ": source name not translated")
                    if shots and case != "missing" and lang in ("en", "nl"):
                        pg.screenshot(path="%s/ops-%s-%s.png" % (shots, case, lang), full_page=True)
                    pg.close()
            pg = b.new_page(viewport={"width": 390, "height": 844})
            pg.route("**/fonts.googleapis.com/**", lambda r: r.fulfill(status=200, content_type="text/css", body=""))
            pg.add_init_script("window.SLU_HEALTH_URL=%s;" % json.dumps(base + "fresh.json"))
            pg.goto(base + "ops.html")
            pg.wait_for_selector("ul.lights")
            if pg.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"):
                fails.append("mobile: page scrolls sideways")
            if shots:
                pg.screenshot(path="%s/ops-mobile.png" % shots, full_page=True)
            b.close()
        httpd.shutdown()
    if fails:
        print("\n".join(fails))
        sys.exit(1)
    print("ops.html: 3 cases x 3 languages and mobile OK")


if __name__ == "__main__":
    main()
