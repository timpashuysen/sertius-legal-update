"""Writes the compliance log from the database to files the site can offer for download.

    DATABASE_URL=... python db/export.py

  data/compliance/compliance-log-<year>.csv   every publication of the year with the verdict in force
  data/compliance/compliance-summary.csv      totals per month and topic
"""
import csv, os, pathlib, sys

import psycopg

OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "compliance"
LOG = """select published_on, level, source, kind, publication_id, title, url, verdict, array_to_string(topics, ' ') as topics,
                reason, confidence, basis, decided_by, test_version, ruling_version, provision, second_look, assessed_on, entry_id
         from compliance_log where published_on >= %s and published_on < %s order by published_on desc, publication_id"""
SUMMARY = "select month, coalesce(topic, '(none)') as topic, relevant, not_relevant, excluded from compliance_summary order by month desc, topic"


def write(path, cur):
    rows = cur.fetchall()
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([c.name for c in cur.description])
        w.writerows(rows)
    return len(rows)


def main():
    url = os.environ.get("DATABASE_URL") or sys.exit("DATABASE_URL is not set")
    OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    with psycopg.connect(url) as con, con.cursor() as cur:
        cur.execute("select distinct extract(year from published_on)::int from publication order by 1")
        for (year,) in cur.fetchall():
            cur.execute(LOG, ("%d-01-01" % year, "%d-01-01" % (year + 1)))
            out["compliance-log-%d.csv" % year] = write(OUT / ("compliance-log-%d.csv" % year), cur)
        cur.execute(SUMMARY)
        out["compliance-summary.csv"] = write(OUT / "compliance-summary.csv", cur)
    print(out)


if __name__ == "__main__":
    main()
