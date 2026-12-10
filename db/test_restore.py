"""Checks that the database holds everything the pipeline keeps in data/: rebuilds the files from the
database into a temporary folder and compares them with data/, file by file and text by text.

    DATABASE_URL=... python db/load.py && DATABASE_URL=... python db/test_restore.py

Run it right after a load, on the same files. Writes nothing to the database.
"""
import json, os, pathlib, sys, tempfile

import psycopg

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from restore import restore  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
FILES = ("inbox.json", "assessments.json", "digest.json", "state.json", "wallex-ids.json", "digest-state.json",
         "rvs-index.json", "rvvb-index.json", "ruling-groups.json", "sources.json", "editorial.json",
         "editorial-claude.json", "status.json", "processing.json")


def first_difference(a, b, path=""):
    if type(a) is not type(b):
        return "%s: %r is not %r" % (path or "/", a, b)
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return "%s/%s: only in %s" % (path, k, "the files" if k in a else "the database")
            d = first_difference(a[k], b[k], path + "/" + str(k))
            if d:
                return d
    elif isinstance(a, list):
        if len(a) != len(b):
            return "%s: %d items in the files, %d from the database" % (path or "/", len(a), len(b))
        for n, (x, y) in enumerate(zip(a, b)):
            d = first_difference(x, y, "%s[%d]" % (path, n))
            if d:
                return d
    elif a != b:
        return "%s: %r is not %r" % (path or "/", str(a)[:80], str(b)[:80])
    return None


def main():
    url = os.environ.get("DATABASE_URL") or sys.exit("DATABASE_URL is not set")
    ok = True
    with tempfile.TemporaryDirectory() as tmp, psycopg.connect(url) as con, con.cursor() as cur:
        restore(cur, tmp)
        out = pathlib.Path(tmp)
        for name in FILES:
            if not (DATA / name).exists():
                continue
            if not (out / name).exists():
                print("FAIL %s not rebuilt" % name)
                ok = False
                continue
            d = first_difference(json.loads((DATA / name).read_text("utf-8")), json.loads((out / name).read_text("utf-8")))
            print(("ok   %s rebuilt identically" % name) if not d else ("FAIL %s differs at %s" % (name, d)))
            ok = ok and not d
        # every stored text of an item in the collector's list comes back byte for byte
        inbox = json.loads((DATA / "inbox.json").read_text("utf-8"))
        ids = {i["id"] for i in (inbox if isinstance(inbox, list) else inbox["items"])}
        import re
        want = {re.sub(r"[^A-Za-z0-9]+", "_", i) + ".txt" for i in ids}
        files = {p.name for p in (DATA / "text").glob("*.txt")} & want
        got = {p.name for p in (out / "text").glob("*.txt")}
        bad = [f for f in files if f not in got or (DATA / "text" / f).read_bytes() != (out / "text" / f).read_bytes()]
        extra = got - files
        print(("ok   " if not bad and not extra else "FAIL ") + "%d texts rebuilt byte for byte" % len(files)
              + ("; differ or missing: %s" % bad[:5] if bad else "") + ("; not on file: %s" % sorted(extra)[:5] if extra else ""))
        ok = ok and not bad and not extra
    print("ALL OK" if ok else "SOMETHING DIFFERS")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
