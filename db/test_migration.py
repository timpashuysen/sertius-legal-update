"""Checks the loader as a migration into a database that is kept: in a scratch database next to
DATABASE_URL's (created and dropped here), it loads a copy of data/, changes the copy the way runs do,
and loads again.

    DATABASE_URL=postgresql://user:pw@host/anydb python db/test_migration.py

Needs the right to create databases (true in CI and locally; usually not on a hosted service).
"""
import json, os, pathlib, shutil, sys, tempfile

import psycopg
from psycopg import sql

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import load  # noqa: E402

base = os.environ.get("DATABASE_URL") or sys.exit("DATABASE_URL is not set")
ok = True


def check(name, cond, detail=""):
    global ok
    ok = ok and bool(cond)
    print(("ok   " if cond else "FAIL ") + name + (("  " + str(detail)) if detail != "" else ""))


name = "sertius_migration_test_%d" % os.getpid()
info = psycopg.conninfo.conninfo_to_dict(base)
url = psycopg.conninfo.make_conninfo(base, dbname=name)
with psycopg.connect(base, autocommit=True) as admin:
    admin.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
tmp = pathlib.Path(tempfile.mkdtemp())
try:
    data = tmp / "data"
    data.mkdir()
    for p in load.DATA.iterdir():
        if p.is_file():
            shutil.copy(p, data / p.name)
    (data / "text").symlink_to(load.DATA / "text")
    load.DATA = data
    os.environ["SX_ENV"] = "ci"

    first = load.main(url)
    check("first load copies every verdict", first["verdicts_added"] > 0, first["verdicts_added"])

    with psycopg.connect(url) as con:
        # a person and a reviewed entry, as the review screen and sign-in would leave them
        con.execute("insert into person (email) values ('keep@example.org')")
        eid = con.execute("select e.id from entry e join entry_file f on f.entry_id = e.id where f.position is not null "
                          "order by f.position limit 1").fetchone()[0]
        con.execute("update entry set review_status = 'edited' where id = %s", (eid,))
        con.execute("update entry_text set headline = 'Edited by legal' where entry_id = %s and lang = 'en'", (eid,))

    # the next run: one verdict changes, one gets a bookkeeping field, the entry's text is rewritten
    log = json.loads((data / "assessments.json").read_text("utf-8"))
    changed = next(k for k, a in log["items"].items() if a.get("verdict") == "not relevant")
    log["items"][changed].update(verdict="relevant", reason="changed in the test", v=log["items"][changed].get("v", 0) + 1)
    booked = next(k for k, a in log["items"].items() if a.get("verdict") == "relevant" and k != changed and "written" not in a)
    log["items"][booked]["written"] = "2026-12-10"
    (data / "assessments.json").write_text(json.dumps(log, ensure_ascii=False), "utf-8")
    dig = json.loads((data / "digest.json").read_text("utf-8"))
    for e in dig["items"]:
        if e["id"] == eid:
            e["h"] = "Rewritten by the pipeline"
    (data / "digest.json").write_text(json.dumps(dig, ensure_ascii=False), "utf-8")

    second = load.main(url)
    check("second load adds only the changed verdict", second["verdicts_added"] == 1, second["verdicts_added"])
    check("a bookkeeping change updates the verdict in force in place", second["verdicts_updated"] == 1, second["verdicts_updated"])
    check("nothing collected is copied again", second["collected_changed"] == 0, second["collected_changed"])
    with psycopg.connect(url) as con:
        rows = con.execute("select verdict, is_current from assessment where publication_id = %s order by id", (changed,)).fetchall()
        check("the earlier verdict stays in the log, retired", rows == [("not relevant", False), ("relevant", True)], rows)
        check("people are left alone", con.execute("select count(*) from person where email = 'keep@example.org'").fetchone()[0] == 1)
        h = con.execute("select headline from entry_text where entry_id = %s and lang = 'en'", (eid,)).fetchone()[0]
        check("an entry edited by a person keeps its text", h == "Edited by legal", h)

    os.environ["SX_ENV"] = "production"
    try:
        load.main(url)
        check("a load from another environment is refused", False)
    except SystemExit as e:
        check("a load from another environment is refused", "belongs to" in str(e), e)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(name)))

print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
