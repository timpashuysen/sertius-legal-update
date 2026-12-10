"""Builds index.html from the parts in this folder. Run from the repository root:

    python site/build.py          writes index.html
    python site/build.py --check  only says whether index.html is up to date

index.html is one self-contained file: head.html (HTML head, all CSS, the page header and the first
constants), then the scripts in order, then foot.html. Edit the parts, never index.html itself.
  bg.js      the hand-built items of November (no longer shown once the selection is active)
  tr-nl.js   Dutch texts for those items
  tr-fr.js   French texts for those items
  app.js     everything else: texts of the interface in three languages, views, filters, paging,
             status page, About page
compliance.html is a separate, hand-written page and is not built.
The page icon block in head.html (and in the hand-written pages) comes from site/icon.py; --check checks it too.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ORDER = ("bg.js", "tr-nl.js", "tr-fr.js", "app.js")


def build():
    head = (HERE / "head.html").read_text("utf-8")
    body = "".join((HERE / f).read_text("utf-8") for f in ORDER).rstrip("\n") + "\n"
    return head + body + (HERE / "foot.html").read_text("utf-8")


if __name__ == "__main__":
    out, target = build(), HERE.parent / "index.html"
    if "--check" in sys.argv:
        same = target.exists() and target.read_text("utf-8") == out
        print("index.html is up to date" if same else "index.html is OUT OF DATE: run python site/build.py")
        icon = __import__("subprocess").run([sys.executable, str(HERE / "icon.py"), "--check"])
        sys.exit(0 if same and icon.returncode == 0 else 1)
    target.write_text(out, "utf-8")
    print("index.html written, %d bytes" % len(out))
