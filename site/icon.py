"""The page icon (favicon): Sertius' own nine-dot symbol, as used on sertius.be.

Source files in site/icons/:
  sertius-32.png   Sertius' favicon exactly as sertius.be serves it
  sertius-16.png   the same symbol from Sertius' 256 px web clip, scaled down
  sertius-180.png  the same, for phones (home screen, bookmarks)

The icons are written into every page as data: links, so they work unchanged at every address
the pages are served from (the public site, /dev/, /staging/, the app server under /staff/ and
/auth/) and need no extra files or routes. Run from the repository root:

    python site/icon.py           puts the current block into every page below
    python site/icon.py --check   only says whether every page has it

site/build.py then carries it from site/head.html into index.html; server/auth.py reads
server/static/icon.html for the sign-in pages.
"""
import base64, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
START, END = "<!-- icon -->", "<!-- /icon -->"
PAGES = ("site/head.html", "compliance.html", "release.html", "ops.html",
         "server/static/admin.html", "server/static/spending.html")
SNIPPET = "server/static/icon.html"


def data(name):
    return "data:image/png;base64," + base64.b64encode((HERE / "icons" / name).read_bytes()).decode()


def block():
    return (START + "\n"
            '<link rel="icon" type="image/png" sizes="32x32" href="%s">\n'
            '<link rel="icon" type="image/png" sizes="16x16" href="%s">\n'
            '<link rel="apple-touch-icon" sizes="180x180" href="%s">\n' % (
                data("sertius-32.png"), data("sertius-16.png"), data("sertius-180.png"))
            + END)


def apply(html, b):
    if START in html:
        return re.sub(re.escape(START) + ".*?" + re.escape(END), lambda _: b, html, flags=re.S)
    html = re.sub(r'<link rel="icon" href="data:,">\n?', "", html)
    return re.sub(r"(<title>.*?</title>\n?)", lambda m: m.group(1) + b + "\n", html, count=1, flags=re.S)


def main():
    b, stale = block(), []
    targets = {p: apply((ROOT / p).read_text("utf-8"), b) for p in PAGES}
    targets[SNIPPET] = b + "\n"
    for p, want in targets.items():
        f = ROOT / p
        if not f.exists() or f.read_text("utf-8") != want:
            stale.append(p)
            if "--check" not in sys.argv:
                f.write_text(want, "utf-8")
    if "--check" in sys.argv:
        print("page icon is up to date" if not stale else "page icon OUT OF DATE in: " + ", ".join(stale) + " (run python site/icon.py)")
        sys.exit(1 if stale else 0)
    print("page icon written to: " + (", ".join(stale) or "nothing changed"))


if __name__ == "__main__":
    main()
