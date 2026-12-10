"""Checks the database against a loaded copy of the data. Everything it adds is rolled back.

    DATABASE_URL=... python db/load.py && DATABASE_URL=... python db/test_db.py
"""
import os, sys

import psycopg

url = os.environ.get("DATABASE_URL") or sys.exit("DATABASE_URL is not set")
ok = True


def check(name, cond, detail=""):
    global ok
    ok = ok and bool(cond)
    print(("ok   " if cond else "FAIL ") + name + (("  " + str(detail)) if detail != "" else ""))


with psycopg.connect(url) as con, con.cursor() as cur:
    def one(sql, *args):
        cur.execute(sql, args)
        return cur.fetchone()[0]

    # --- the log is complete: one verdict in force per publication
    pubs = one("select count(*) from publication")
    check("every publication has exactly one verdict in force", one("select count(*) from assessment where is_current") == pubs, pubs)
    check("no publication has two verdicts in force",
          one("select count(*) from (select publication_id from assessment where is_current group by 1 having count(*) > 1) x") == 0)
    check("every published entry rests on a relevant publication",
          one("select count(*) from published_entry e join assessment a on a.publication_id = e.publication_id and a.is_current where a.verdict <> 'relevant'") == 0)
    check("every published entry has an English text and an official link",
          one("select count(*) from published_entry e where not exists (select 1 from entry_text t where t.entry_id = e.id and t.lang = 'en') "
              "or not exists (select 1 from entry_link l where l.entry_id = e.id and l.official)") == 0)
    check("in a group of rulings only the lead is published",
          one("select count(*) from published_entry e join ruling_group_member m on m.publication_id = e.publication_id where not m.is_lead "
              "and exists (select 1 from ruling_group_member l join entry le on le.publication_id = l.publication_id where l.group_id = m.group_id and l.is_lead)") == 0)

    # --- history: a changed verdict is added, the old one kept
    pid = one("select publication_id from assessment where is_current and verdict = 'not relevant' limit 1")
    cur.execute("update assessment set is_current = false where publication_id = %s and is_current", (pid,))
    cur.execute("insert into assessment (publication_id,verdict,decided_by,basis,test_version,reason,assessed_on) "
                "values (%s,'relevant','person:1','manual',4,'overruled by the legal department',current_date)", (pid,))
    check("a changed verdict keeps the earlier one in the log", one("select count(*) from assessment where publication_id = %s", pid) == 2)
    check("the log shows the new verdict", one("select verdict from compliance_log where publication_id = %s", pid) == "relevant")
    try:
        with con.transaction():
            cur.execute("insert into assessment (publication_id,verdict,decided_by,test_version,assessed_on) values (%s,'excluded','rule',4,current_date)", (pid,))
        check("a second verdict in force is refused", False)
    except psycopg.errors.UniqueViolation:
        check("a second verdict in force is refused", True)

    # --- organisations, subscribers, editions
    cur.execute("insert into organisation (name, topics, levels) values ('Test client', '{soil}', '{VL}') returning id")
    org = cur.fetchone()[0]
    cur.execute("insert into person (email, first_name, last_name, organisation_id) values ('An@Example.org','An','Peeters',%s) returning id", (org,))
    an = cur.fetchone()[0]
    cur.execute("insert into person (email, role, legal_reviewer) values ('legal@example.org','sertius',true) returning id")
    legal = cur.fetchone()[0]
    try:
        with con.transaction():
            cur.execute("insert into person (email) values ('an@example.org')")
        check("the same address in other capitals is refused", False)
    except psycopg.errors.UniqueViolation:
        check("the same address in other capitals is refused", True)
    cur.execute("insert into subscription (person_id, language, frequency, length, topics, levels) values (%s,'nl','weekly','short','{soil}','{VL}')", (an,))
    q = "select count(*) from edition_for(%s, '2026-01-01', '2026-12-31', %s)"
    check("an unconfirmed subscriber gets nothing", one(q, an, True) == 0)
    cur.execute("update subscription set confirmed_at = now() where person_id = %s", (an,))
    before = one(q, an, False)
    after = one(q, an, True)
    check("before the review deadline only reviewed entries go out", before == 0, before)
    check("after the deadline unreviewed entries go out as well", after > 0, after)
    check("the edition respects topic and level",
          one("select count(*) from edition_for(%s,'2026-01-01','2026-12-31',true) where not (topics && '{soil}' and levels && '{VL}')", an) == 0)
    check("the edition comes in the subscriber's language",
          one("select count(*) from edition_for(%s,'2026-01-01','2026-12-31',true) e join entry_text t on t.entry_id = e.entry_id and t.lang = 'nl' where e.headline = t.headline", an) == after)
    eid = one("select entry_id from edition_for(%s,'2026-01-01','2026-12-31',true) limit 1", an)
    cur.execute("update entry set review_status='approved', reviewed_by=%s, reviewed_at=now(), editorial_note='Check your permit conditions.' where id=%s", (legal, eid))
    cur.execute("insert into review_event (entry_id, person_id, action) values (%s,%s,'approve')", (eid, legal))
    check("an approved entry goes out before the deadline, with its note",
          one("select count(*) from edition_for(%s,'2026-01-01','2026-12-31',false) where entry_id = %s and editorial_note is not null", an, eid) == 1)
    cur.execute("update entry set review_status='rejected' where id=%s", (eid,))
    check("a rejected entry never goes out", one("select count(*) from edition_for(%s,'2026-01-01','2026-12-31',true) where entry_id = %s", an, eid) == 0)
    cur.execute("update subscription set unsubscribed_at = now() where person_id = %s", (an,))
    check("an unsubscribed person gets nothing", one(q, an, True) == 0)

    # --- the client's own compliance log
    cur.execute("select count(*), count(*) filter (where applies), count(*) filter (where verdict <> 'relevant') "
                "from client_compliance_log(%s, '2026-10-01', '2026-10-31')", (org,))
    total, applies, rejected = cur.fetchone()
    check("the client log lists every publication of the period", total == one("select count(*) from publication where published_on between '2026-10-01' and '2026-10-31'"), total)
    check("it marks what applies to the client and shows what was set aside", 0 < applies < total and rejected > 0, (applies, rejected))
    # --- customer > site > activity, the site's own selection, and a reviewed edition
    cur.execute("update organisation set description = 'US-owned, EU-based chemicals company in life sciences', sector = 'chemicals' where id = %s", (org,))
    cur.execute("insert into site (organisation_id, name, municipality, level, description) values (%s,'Plant North','Antwerp','VL','Three production lines; a fourth is planned') returning id", (org,))
    site = cur.fetchone()[0]
    cur.execute("insert into activity (site_id, name, kind, status) values (%s,'Line A','production','running'), (%s,'Line D','production','planned') returning id", (site, site))
    acts = [r[0] for r in cur.fetchall()]
    cur.execute("insert into person (email, first_name, site_id, organisation_id) values ('ehs@example.org','Bo',%s,%s) returning id", (site, org))
    bo = cur.fetchone()[0]
    cur.execute("insert into subscription (person_id, language, confirmed_at) values (%s,'en',now())", (bo,))
    cur.execute("select id from published_entry order by entry_date desc limit 4")
    e1, e2, e3, e4 = [r[0] for r in cur.fetchall()]
    cur.execute("insert into site_applicability (site_id, entry_id, applies, activity_ids, reason, decided_by) values "
                "(%s,%s,true,%s,'bears on the planned line','model'), (%s,%s,false,'{}','other sector','model')", (site, e1, [acts[1]], site, e2))
    sq = "select entry_id, handpicked, why from site_edition_for(%s, '2026-01-01', '2026-12-31', %s, true)"
    cur.execute(sq, (bo, None))
    rows = cur.fetchall()
    check("a site subscriber gets what applies to the site, with the reason", [r[0] for r in rows] == [e1] and rows[0][2] == "bears on the planned line", rows)
    cur.execute("insert into edition (frequency, period_start, period_end, site_id, review_status) values ('weekly','2026-11-23','2026-11-29',%s,'in review') returning id", (site,))
    ed = cur.fetchone()[0]
    cur.execute("insert into edition_text values (%s,'en','This week','A word from the legal department.',%s)", (ed, legal))
    cur.execute("insert into edition_entry (edition_id, entry_id, handpicked, position, note) values (%s,%s,true,1,'Read this first')", (ed, e3))
    cur.execute("insert into edition_entry (edition_id, entry_id, excluded) values (%s,%s,true)", (ed, e1))
    cur.execute(sq, (bo, ed))
    rows = cur.fetchall()
    check("a handpicked entry is added and an excluded one taken out", [r[0] for r in rows] == [e3] and rows[0][1] is True, rows)
    cur.execute("update site_applicability set is_current = false where site_id = %s and entry_id = %s", (site, e2))
    cur.execute("insert into site_applicability (site_id, entry_id, applies, reason, decided_by) values (%s,%s,true,'corrected by legal',%s)", (site, e2, "person:%d" % legal))
    check("a correction keeps the earlier decision in the site's log", one("select count(*) from site_applicability where site_id = %s and entry_id = %s", site, e2) == 2)
    cur.execute("select count(*), count(*) filter (where applies), count(*) filter (where applies is null) from site_compliance_log(%s, '2026-01-01', '2026-12-31')", (site,))
    total, yes, unassessed = cur.fetchone()
    check("the site log lists every entry: applies, does not apply, not yet assessed", yes == 2 and unassessed == total - 2 and total > 100, (total, yes, unassessed))
    check("a site-wide and a general edition can exist for the same week",
          one("with x as (insert into edition (frequency, period_start, period_end) values ('weekly','2026-11-23','2026-11-29') returning id) select count(*) from x") == 1)
    con.rollback()

# The database holds everything the pipeline keeps in files, loads again without duplicating, and backups
# work: the checks of db/schema_pipeline.sql and db/backup.py, run here so every workflow that runs this file
# runs them too.
import pathlib, subprocess  # noqa: E402
# test_migration.py makes a scratch database: only where this role may (CI, local), not on a hosted service.
with psycopg.connect(url) as con:
    may_create = con.execute("select rolcreatedb or rolsuper from pg_roles where rolname = current_user").fetchone()[0]
for extra_check in ("test_restore.py", "test_migration.py", "test_backup.py"):
    if extra_check == "test_migration.py" and not may_create:
        print("skip test_migration.py: this role may not create databases")
        continue
    r = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve().parent / extra_check)], capture_output=True, text=True)
    lines = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.startswith(("ok ", "FAIL", "Ran ", "OK", "FAILED"))]
    print("\n".join(lines))
    check(extra_check + " passed", r.returncode == 0)

print("ALL OK" if ok else "FAILURES")
sys.exit(0 if ok else 1)
