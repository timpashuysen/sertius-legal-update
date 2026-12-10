"""Loads the pipeline's files into the database. Safe to run after every pipeline run.

    DATABASE_URL=postgresql://user:password@host/dbname python db/load.py

What it does:
  - creates or updates the schema (db/schema.sql);
  - publications from data/inbox.json dated from the scope start, with their stored official text;
  - verdicts from data/assessments.json: a verdict that differs from the one in force is ADDED and the
    earlier one retired, so the log keeps its history;
  - entries from data/digest.json with their three languages and links. Text and review fields a
    person has changed in the database are left alone (entries reviewed as 'edited');
  - groups of rulings, editorial sources and articles, and the cost of the last run;
  - everything else the pipeline keeps between runs (db/schema_pipeline.sql): the collector's whole
    working list with texts, its bookmarks, the court indexes, the status of every run, and the
    release history. Together this is enough to rebuild data/ from the database (db/restore.py).
Nothing about people, subscribers or organisations is touched here.

SX_ENV (dev, staging, production, ci) names the database's environment. The first load with it set
records it; a later load with another SX_ENV is refused. Set it wherever a kept database is loaded.
"""
import hashlib, json, os, pathlib, re, sys

import psycopg
from psycopg.types.json import Jsonb

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import records  # noqa: E402
from records import day  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCOPE_START = "2026-01-01"

TOPICS = [("soil", "Soil", "Bodem", "Sol"),
          ("environmental-law", "Environmental law", "Omgevingsrecht", "Droit de l'environnement"),
          ("environmental-safety", "Environmental safety", "Omgevingsveiligheid", "Sécurité environnementale"),
          ("permitting", "Environment and permitting", "Omgeving en vergunningen", "Environnement et permis"),
          ("energy-climate", "Energy and climate", "Energie en klimaat", "Énergie et climat"),
          ("circular-products", "Circular economy and products", "Circulaire economie en producten", "Économie circulaire et produits")]
SOURCES = [("eurlex", "EUR-Lex", "EU", "https://eur-lex.europa.eu"),
           ("council", "Council of the EU", "EU", "https://www.consilium.europa.eu"),
           ("staatsblad", "Belgisch Staatsblad", None, "https://www.ejustice.just.fgov.be"),
           ("gwh", "Constitutional Court", "BE", "https://www.const-court.be"),
           ("rvs", "Council of State", "BE", "https://www.raadvanstate.be"),
           ("cass", "Court of Cassation", "BE", "https://www.cass.be"),
           ("codex", "Vlaamse Codex", "VL", "https://codex.vlaanderen.be"),
           ("rvvb", "Raad voor Vergunningsbetwistingen", "VL", "https://www.dbrc.be"),
           ("wallex", "Wallex", "WAL", "https://wallex.wallonie.be")]
OFFICIAL = re.compile(r"europa\.eu|fgov\.be|const-court\.be|raadvst-consetat\.be|raadvanstate\.be|cass\.be|courdecassation\.be|"
                      r"vlaanderen\.be|dbrc\.be|wallonie\.be|brussels|openjustice\.be|belgium\.be", re.I)


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def text_of(pid):
    p = DATA / "text" / (re.sub(r"[^A-Za-z0-9]+", "_", pid) + ".txt")
    if not p.exists():
        return None
    with p.open(encoding="utf-8", newline="") as f:      # exactly as stored, carriage returns included
        return f.read()


def text_file(pid):
    return DATA / "text" / (re.sub(r"[^A-Za-z0-9]+", "_", pid) + ".txt")


def sig_of(rec, text=None):
    h = hashlib.md5(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    h.update(b"\0" + (text or "").encode("utf-8"))
    return h.hexdigest()


# Files kept whole in pipeline_state; for the two court indexes the big dict is kept in court_index.
STATE_FILES = ("state.json", "wallex-ids.json", "digest-state.json", "ruling-groups.json", "sources.json", "editorial.json",
               "editorial-claude.json", "status.json", "processing.json")
COURT_FILES = (("rvs", "rvs-index.json", "kept"), ("rvvb", "rvvb-index.json", "rulings"))


def check_environment(cur):
    want = os.environ.get("SX_ENV")
    if not want:
        return                                  # unnamed: the throwaway database of a workflow run
    cur.execute("select name from db_environment")
    row = cur.fetchone()
    if row is None:
        cur.execute("insert into db_environment (name) values (%s)", (want,))
    elif row[0] != want:
        sys.exit("this database belongs to %r, not %r (SX_ENV): nothing loaded" % (row[0], want))


def put_state(cur, name, body):
    cur.execute("insert into pipeline_state (name, body) values (%s, %s) on conflict (name) do update set body = excluded.body, "
                "updated_at = now() where pipeline_state.body is distinct from excluded.body", (name, Jsonb(body)))


def main(url=None):
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set")
    raw_inbox = load("inbox.json", [])
    inbox_meta = {"_list": True} if isinstance(raw_inbox, list) else {k: v for k, v in raw_inbox.items() if k != "items"}
    collected = raw_inbox if isinstance(raw_inbox, list) else raw_inbox.get("items", [])
    inbox = [i for i in collected if i["d"] >= SCOPE_START]
    log = load("assessments.json", {"items": {}})
    digest = load("digest.json", {"items": []}).get("items", [])
    groups = load("ruling-groups.json", {"groups": []})
    out = {}
    with psycopg.connect(url) as con, con.cursor() as cur:
        cur.execute((ROOT / "db" / "schema.sql").read_text("utf-8"))
        cur.execute((ROOT / "db" / "schema_pipeline.sql").read_text("utf-8"))
        check_environment(cur)
        cur.executemany("insert into topic values (%s,%s,%s,%s,%s) on conflict (code) do update set name_en=excluded.name_en, "
                        "name_nl=excluded.name_nl, name_fr=excluded.name_fr, position=excluded.position",
                        [t + (n,) for n, t in enumerate(TOPICS)])
        cur.executemany("insert into source (code,name,level,url) values (%s,%s,%s,%s) on conflict (code) do update set "
                        "name=excluded.name, level=excluded.level, url=excluded.url", SOURCES)

        # ---- publications
        known = {s[0] for s in SOURCES}
        rows = []
        for i in inbox:
            if i["src"] not in known:
                continue
            t = i.get("title", {})
            extra = {k: i[k] for k in ("kind", "lab", "rule", "k") if i.get(k)}
            rows.append((i["id"], i["src"], i.get("level") or "BE", i.get("t") or "law", i["d"], t.get("nl"), t.get("fr"), t.get("en"),
                         i.get("url") or "", i.get("ref"), i.get("auth"), text_of(i["id"]), json.dumps(extra, ensure_ascii=False)))
        cur.executemany(
            "insert into publication (id,source_code,level,kind,published_on,title_nl,title_fr,title_en,url,reference,authority,official_text,extra) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (id) do update set level=excluded.level, kind=excluded.kind, "
            "published_on=excluded.published_on, title_nl=excluded.title_nl, title_fr=excluded.title_fr, title_en=excluded.title_en, "
            "url=excluded.url, reference=excluded.reference, authority=excluded.authority, "
            "official_text=coalesce(excluded.official_text, publication.official_text), extra=excluded.extra", rows)
        out["publications"] = len(rows)
        pubs = {r[0] for r in rows}

        # ---- verdicts: a different verdict is ADDED and the earlier one retired; bookkeeping fields of the
        # verdict in force (such as when its entry was written) are updated in place.
        cur.execute("select publication_id, " + ", ".join(records.ASSESSMENT_COLS) + ", extra from assessment where is_current")
        current = {r[0]: (dict(zip(records.ASSESSMENT_COLS, r[1:-1])), r[-1]) for r in cur.fetchall()}
        new, touched = [], []
        for pid, a in log.get("items", {}).items():
            if pid not in pubs or "verdict" not in a:
                continue
            cols = records.assessment_to_db(a)
            extra = records.split(a, cols, records.assessment_from_db)
            now = current.get(pid)
            if now and records.assessment_sig(now[0]) == records.assessment_sig(cols):
                if now[0] != cols or (now[1] or {}) != extra:
                    touched.append((cols["basis"], cols["assessed_on"], Jsonb(extra), pid))
                continue
            new.append((pid,) + tuple(cols[c] for c in records.ASSESSMENT_COLS) + (Jsonb(extra),))
        if new:
            cur.execute("update assessment set is_current = false where is_current and publication_id = any(%s)", ([n[0] for n in new],))
            cur.executemany("insert into assessment (publication_id," + ",".join(records.ASSESSMENT_COLS) + ",extra) values ("
                            + ",".join(["%s"] * (len(records.ASSESSMENT_COLS) + 2)) + ")", new)
        if touched:
            cur.executemany("update assessment set basis = %s, assessed_on = %s, extra = %s where is_current and publication_id = %s", touched)
        out["verdicts_added"] = len(new)
        out["verdicts_updated"] = len(touched)
        put_state(cur, "assessments.json", {k: v for k, v in log.items() if k != "items"})

        # ---- entries: every item of digest.json, in its order. Those a person has edited keep their text.
        raw_digest = load("digest.json", {"items": []})
        cur.execute("select id from entry where review_status = 'edited'")
        edited = {r[0] for r in cur.fetchall()}
        cur.execute("update entry_file set position = null where position is not null")
        n = 0
        for pos, e in enumerate(digest):
            pid = next((x for x in e.get("inbox", []) if x in pubs), None)
            c = records.entry_to_db(e)
            extra = records.split(e, c, records.entry_from_db)
            cur.execute(
                "insert into entry (id,publication_id,entry_date,levels,kind,status,topics,scope,adopted_on,published_on,in_force_on,"
                "written_by,written_on) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "on conflict (id) do update set publication_id=excluded.publication_id, "
                "entry_date=excluded.entry_date, levels=excluded.levels, kind=excluded.kind, status=excluded.status, topics=excluded.topics, "
                "scope=excluded.scope, adopted_on=excluded.adopted_on, published_on=excluded.published_on, in_force_on=excluded.in_force_on, "
                "written_by=excluded.written_by, written_on=excluded.written_on, updated_at=now() "
                "where entry.review_status <> 'edited'",
                (e["id"], pid) + tuple(c[k] for k in records.ENTRY_COLS))
            cur.execute("insert into entry_file (entry_id, position, extra) values (%s,%s,%s) on conflict (entry_id) do update set "
                        "position = excluded.position, extra = excluded.extra", (e["id"], pos, Jsonb(extra)))
            if e["id"] in edited:
                continue
            cur.execute("delete from entry_text where entry_id = %s", (e["id"],))
            cur.executemany("insert into entry_text values (%s,%s,%s,%s,%s)",
                            [(e["id"], lang) + v for lang, v in c["texts"].items()])
            cur.execute("delete from entry_link where entry_id = %s", (e["id"],))
            cur.executemany("insert into entry_link values (%s,%s,%s,%s,%s)",
                            [(e["id"], k, l, u, bool(OFFICIAL.search(u))) for k, (l, u) in enumerate(c["links"])])
            n += 1
        out["entries"] = n
        put_state(cur, "digest.json", {k: v for k, v in raw_digest.items() if k != "items"})

        # ---- groups of rulings: rebuilt from the file
        cur.execute("delete from ruling_group")
        g = 0
        for gr in groups.get("groups", []):
            members = [m for m in gr.get("members", []) if m["id"] in pubs]
            if len(members) < 2:
                continue
            cur.execute("insert into ruling_group (point) values (%s) returning id", (gr.get("point", ""),))
            gid = cur.fetchone()[0]
            cur.executemany("insert into ruling_group_member values (%s,%s,%s) on conflict do nothing",
                            [(gid, m["id"], k == 0) for k, m in enumerate(members)])
            g += 1
        out["ruling_groups"] = g

        # ---- editorial context
        ed = load("editorial.json", {})
        names = {}
        for s in load("sources.json", {}).get("sources", []):
            st = ed.get("sources", {}).get(s["url"], {})
            names[s["name"]] = s["url"]
            cur.execute("insert into editorial_source values (%s,%s,%s,%s,%s,%s) on conflict (url) do update set name=excluded.name, "
                        "last_checked=excluded.last_checked, reachable=excluded.reachable",
                        (s["url"], s["name"], s.get("by"), day(s.get("added")), day(st.get("checked")), st.get("ok")))
        arts = [(a["url"], names[a["source"]], a["title"], day(a.get("date")) or day(a.get("seen")), a.get("k", []))
                for a in ed.get("articles", []) if a.get("source") in names and a.get("url")]
        cur.executemany("insert into editorial_article values (%s,%s,%s,%s,%s) on conflict (url) do update set title=excluded.title, topics=excluded.topics", arts)
        out["editorial_articles"] = len(arts)

        # ---- cost of the last run, per step
        ran = load("status.json", {}).get("ran")
        if ran:
            for step, rep, items in (("assess", log.get("summary", {}), log.get("summary", {}).get("this_run")),
                                     ("write", log.get("writer", {}), log.get("writer", {}).get("this_run")),
                                     ("group", groups, None)):
                api = rep.get("api") or {}
                cur.execute("insert into pipeline_run (ran_at,step,items,api_calls,input_tokens,output_tokens,usd) values (%s,%s,%s,%s,%s,%s,%s) "
                            "on conflict (ran_at,step) do nothing",
                            (ran, step, items, api.get("calls"), api.get("input_tokens"), api.get("output_tokens"), api.get("usd")))
        # ---- the collector's whole working list, in scope or not, with the texts of items not in `publication`
        cur.execute("select id, position, sig from collected_item")
        have = {r[0]: r[1:] for r in cur.fetchall()}
        rows, seen = [], set()
        for pos, i in enumerate(collected):
            seen.add(i["id"])
            t = None if i["id"] in pubs else text_of(i["id"])
            sig = sig_of(i, t)
            if have.get(i["id"]) == (pos, sig):
                continue
            rows.append((i["id"], pos, Jsonb(i), t, sig))
        cur.executemany("insert into collected_item (id, position, record, text, sig) values (%s,%s,%s,%s,%s) on conflict (id) do update set "
                        "position = excluded.position, record = excluded.record, text = excluded.text, sig = excluded.sig, changed_at = now()", rows)
        gone = [k for k in have if k not in seen]
        if gone:
            cur.execute("delete from collected_item where id = any(%s)", (gone,))
        put_state(cur, "inbox.json", inbox_meta)
        out["collected_changed"], out["collected_removed"] = len(rows), len(gone)

        # ---- bookmarks and small documents
        for name in STATE_FILES:
            if (DATA / name).exists():
                put_state(cur, name, load(name, {}))
        for court, name, key in COURT_FILES:
            if not (DATA / name).exists():
                continue
            doc = load(name, {})
            big = doc.get(key, {})
            put_state(cur, name, {k: v for k, v in doc.items() if k != key})
            cur.execute("select key, sig from court_index where court = %s", (court,))
            have = dict(cur.fetchall())
            rows = [(court, k, Jsonb(v), sig_of(v)) for k, v in big.items() if have.get(k) != sig_of(v)]
            cur.executemany("insert into court_index (court, key, record, sig) values (%s,%s,%s,%s) on conflict (court, key) do update set "
                            "record = excluded.record, sig = excluded.sig, updated_at = now()", rows)
            gone = [k for k in have if k not in big]
            if gone:
                cur.execute("delete from court_index where court = %s and key = any(%s)", (court, gone))
            out[court + "_index"] = len(big)

        # ---- status of this run, kept for every run
        status = load("status.json", {})
        if status.get("ran"):
            cur.execute("insert into run_status (ran_at, body) values (%s, %s) on conflict (ran_at) do nothing", (status["ran"], Jsonb(status)))

        # ---- release history (written by the promote and rollback workflows)
        rel = ROOT / "ops" / "releases.json"
        if rel.exists():
            for r in json.loads(rel.read_text("utf-8")).get("releases", []):
                if not r.get("id"):
                    continue
                cur.execute("insert into release (id, number, kind, stage, sha, at, by, note, record) values (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                            "on conflict (id) do update set number=excluded.number, kind=excluded.kind, stage=excluded.stage, sha=excluded.sha, "
                            "at=excluded.at, by=excluded.by, note=excluded.note, record=excluded.record",
                            (r["id"], r.get("number"), r.get("kind"), r.get("stage"), r.get("sha"), r.get("at"), r.get("by"),
                             r.get("note"), Jsonb(r)))
        con.commit()
    print(json.dumps(out))
    return out


if __name__ == "__main__":
    main()
