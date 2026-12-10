"""Rebuilds the pipeline's files from the database: the other direction of db/load.py.

    DATABASE_URL=... python db/restore.py [target folder, default data/]

Writes inbox.json with the stored texts (text/), assessments.json, digest.json, the collector's bookmarks
(state.json, wallex-ids.json, digest-state.json, rvs-index.json, rvvb-index.json), ruling-groups.json,
sources.json, editorial.json, editorial-claude.json, status.json and processing.json.

Not written, because the pipeline makes them again in every run: feed.json, qualified.json and the
compliance CSVs (db/export.py). Texts of a person's edits to an entry come from the database, so they
reach the site once the database is the record.

db/test_restore.py checks that load followed by restore gives back the same files.
"""
import json, os, pathlib, re, sys

import psycopg

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import records  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def state(cur, name):
    cur.execute("select body from pipeline_state where name = %s", (name,))
    r = cur.fetchone()
    return r[0] if r else None


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=0), "utf-8")


def restore(cur, out):
    out = pathlib.Path(out)
    (out / "text").mkdir(parents=True, exist_ok=True)
    done = {}

    # ---- inbox.json and the texts
    cur.execute("select c.id, c.record, coalesce(c.text, p.official_text) from collected_item c "
                "left join publication p on p.id = c.id order by c.position")
    items, texts = [], 0
    for pid, rec, text in cur:
        items.append(rec)
        if text is not None:
            with (out / "text" / (re.sub(r"[^A-Za-z0-9]+", "_", pid) + ".txt")).open("w", encoding="utf-8", newline="") as f:
                f.write(text)
            texts += 1
    meta = state(cur, "inbox.json") or {}
    dump(out / "inbox.json", items if meta.get("_list") else dict(meta, items=items))
    done["inbox.json"], done["text"] = len(items), texts

    # ---- assessments.json: the verdict in force of every publication
    cur.execute("select publication_id, " + ", ".join(records.ASSESSMENT_COLS) + ", extra from assessment where is_current "
                "order by publication_id")
    items = {}
    for r in cur.fetchall():
        items[r[0]] = records.join(dict(zip(records.ASSESSMENT_COLS, r[1:-1])), r[-1], records.assessment_from_db)
    doc = dict(state(cur, "assessments.json") or {})
    doc["items"] = items
    dump(out / "assessments.json", doc)
    done["assessments.json"] = len(items)

    # ---- digest.json
    cur.execute("select e.id, " + ", ".join("e." + c for c in records.ENTRY_COLS) + ", f.extra from entry e "
                "join entry_file f on f.entry_id = e.id where f.position is not null order by f.position")
    rows = cur.fetchall()
    cur.execute("select entry_id, lang, headline, summary, body from entry_text")
    texts = {}
    for eid, lang, h, a, b in cur.fetchall():
        texts.setdefault(eid, {})[lang] = (h, a, b)
    cur.execute("select entry_id, label, url from entry_link order by entry_id, position")
    links = {}
    for eid, label, url in cur.fetchall():
        links.setdefault(eid, []).append((label, url))
    entries = []
    for r in rows:
        c = dict(zip(("id",) + records.ENTRY_COLS, r[:-1]))
        c["texts"], c["links"] = texts.get(c["id"], {}), links.get(c["id"], [])
        entries.append(records.join(c, r[-1], records.entry_from_db))
    doc = dict(state(cur, "digest.json") or {})
    doc["items"] = entries
    dump(out / "digest.json", doc)
    done["digest.json"] = len(entries)

    # ---- documents kept whole, and the two court indexes
    cur.execute("select name, body from pipeline_state where name not in ('inbox.json','assessments.json','digest.json',"
                "'rvs-index.json','rvvb-index.json')")
    for name, body in cur.fetchall():
        dump(out / name, body)
        done[name] = 1
    for court, name, key in (("rvs", "rvs-index.json", "kept"), ("rvvb", "rvvb-index.json", "rulings")):
        doc = state(cur, name)
        if doc is None:
            continue
        cur.execute("select key, record from court_index where court = %s", (court,))
        doc = dict(doc)
        doc[key] = dict(cur.fetchall())
        dump(out / name, doc)
        done[name] = len(doc[key])
    return done


def main():
    url = os.environ.get("DATABASE_URL") or sys.exit("DATABASE_URL is not set")
    out = sys.argv[1] if len(sys.argv) > 1 else ROOT / "data"
    with psycopg.connect(url) as con, con.cursor() as cur:
        print(json.dumps(restore(cur, out)))


if __name__ == "__main__":
    main()
