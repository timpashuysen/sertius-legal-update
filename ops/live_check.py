"""Checks the live site after a release: is it serving the released page, and does that page work?

    python ops/live_check.py --sha RELEASE_COMMIT --site https://owner.github.io/repo/ [--wait 900]

Exits 0 when the site serves index.html exactly as in the release commit and the page shows its entries in a
real browser without script errors, and compliance.html loads its log. Exits 1 with one plain line otherwise.
Needs Playwright with Chromium (on GitHub's runners: pip install playwright && playwright install chromium).
"""
import argparse, subprocess, sys, time, urllib.request


def fetch(url):
    req = urllib.request.Request(url + ("&" if "?" in url else "?") + "t=%d" % time.time(), headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def wait_for_release(site, expected, wait):
    end = time.time() + wait
    while True:
        try:
            if fetch(site + "index.html") == expected:
                return True
        except Exception as e:  # noqa: BLE001
            print("site not reachable yet: %s" % e)
        if time.time() > end:
            return False
        time.sleep(20)


def browser_check(site):
    from playwright.sync_api import sync_playwright
    problems = []
    with sync_playwright() as p:
        import os
        exe = os.environ.get("CHROMIUM_PATH")
        b = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        page = b.new_page(locale="en-GB")
        page.on("pageerror", lambda e: problems.append("script error: %s" % e))
        page.goto(site + "?t=%d#latest" % time.time(), wait_until="load", timeout=60000)
        try:
            # the list says "N of N items shown" once the entries are loaded
            page.wait_for_function("""() => { const m = document.body.innerText.match(/(\\d+) of (\\d+) items/);
                                             return m && +m[2] > 0; }""", timeout=60000)
        except Exception:  # noqa: BLE001
            problems.append("the list of entries did not appear")
        c = b.new_page()
        c.on("pageerror", lambda e: problems.append("compliance page script error: %s" % e))
        r = c.goto(site + "compliance.html?t=%d" % time.time(), wait_until="load", timeout=60000)
        if not r or r.status != 200:
            problems.append("compliance.html answered %s" % (r.status if r else "nothing"))
        b.close()
    return problems


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--sha", required=True), a.add_argument("--site", required=True), a.add_argument("--wait", type=int, default=900)
    o = a.parse_args()
    site = o.site if o.site.endswith("/") else o.site + "/"
    expected = subprocess.run(["git", "show", "%s:index.html" % o.sha], capture_output=True, check=True).stdout
    if not wait_for_release(site, expected, o.wait):
        print("The live site did not start serving this release within %d minutes." % (o.wait // 60))
        return 1
    problems = browser_check(site)
    if problems:
        print("The live site does not work after this release: " + "; ".join(problems))
        return 1
    print("The live site serves this release and works.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
