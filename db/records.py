"""How a record of the pipeline's files maps to database columns, in both directions.

Each kind of record has `to_db` (record -> column values) and `from_db` (column values -> record).
`split` compares the round trip with the original and returns what the columns do not reproduce
exactly; that goes into the row's `extra` column, and `join` puts it back. So the files can always be
rebuilt from the database without loss, also when a record carries a field the columns do not know.
"""
import datetime as dt
import email.utils


def day(s):
    """A date from 'YYYY-MM-DD' or an RFC 2822 date; None when it is neither."""
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        try:
            return email.utils.parsedate_to_datetime(s).date()
        except (TypeError, ValueError):
            return None


def iso(d):
    return d.isoformat() if d else None


def split(rec, cols, from_db):
    """What of `rec` the columns `cols` do not give back: {'_absent': [...], field: original, ...}."""
    back = from_db(cols)
    extra = {k: v for k, v in rec.items() if k not in back or back[k] != v}
    absent = sorted(k for k in back if k not in rec)
    if absent:
        extra["_absent"] = absent
    return extra


def join(cols, extra, from_db):
    rec = from_db(cols)
    extra = dict(extra or {})
    for k in extra.pop("_absent", []):
        rec.pop(k, None)
    rec.update(extra)
    return rec


# ---------------------------------------------------------------- verdicts (data/assessments.json items)
ASSESSMENT_COLS = ("verdict", "decided_by", "basis", "test_version", "ruling_version", "topics", "reason", "confidence",
                   "ground", "provision", "second_look", "assessed_on")


def assessment_to_db(a, today=None):
    by = a.get("by", "")
    basis = "rule" if by == "rule" else ("full text" if a.get("basis") == "full text" else "title")
    return {"verdict": a["verdict"], "decided_by": by, "basis": basis, "test_version": a.get("v", 0),
            "ruling_version": a.get("rv"), "topics": a.get("topics", []), "reason": a.get("reason", ""),
            "confidence": a.get("confidence"), "ground": a.get("ground") or None, "provision": a.get("provision") or None,
            "second_look": a.get("second_look") or None, "assessed_on": day(a.get("at")) or today or dt.date.today()}


def assessment_from_db(c):
    return {"v": c["test_version"], "verdict": c["verdict"], "by": c["decided_by"], "reason": c["reason"],
            "at": iso(c["assessed_on"]), "topics": list(c["topics"]), "confidence": c["confidence"],
            "rv": c["ruling_version"], "basis": c["basis"], "ground": c["ground"], "provision": c["provision"],
            "second_look": c["second_look"]}


def assessment_sig(c):
    """What makes a verdict a different verdict: a change in these adds a row to the log."""
    return (c["verdict"], c["decided_by"], c["test_version"], c["ruling_version"], c["reason"], c["second_look"] or "",
            tuple(sorted(c["topics"])), c["confidence"], c["ground"], c["provision"])


# ---------------------------------------------------------------- entries (data/digest.json items)
ENTRY_COLS = ("entry_date", "levels", "kind", "status", "topics", "scope", "adopted_on", "published_on", "in_force_on",
              "written_by", "written_on")


def entry_to_db(e):
    d = e.get("dates") or {}
    cols = {"id": e["id"], "entry_date": day(e["d"]), "levels": e.get("j", []), "kind": e.get("t") or "law", "status": e.get("s") or "",
            "topics": e.get("k") or [], "scope": e.get("scope"), "adopted_on": day(d.get("adopted")),
            "published_on": day(d.get("published")), "in_force_on": day(d.get("in_force")), "written_by": e.get("by"),
            "written_on": day(e.get("written"))}
    texts = {}
    for lang, v in (("en", (e.get("h"), e.get("a"), e.get("b"))), ("nl", (e.get("nl") or [None] * 3)[:3]),
                    ("fr", (e.get("fr") or [None] * 3)[:3])):
        v = list(v) + [None] * (3 - len(v))
        if v[0]:
            texts[lang] = (v[0], v[1] or "", v[2] or "")
    links = [(u[0], u[1]) for u in e.get("u", []) if len(u) >= 2]
    cols["texts"], cols["links"] = texts, links
    return cols


def entry_from_db(c):
    t = c["texts"]
    en = t.get("en") or (None, None, None)
    rec = {"id": c["id"], "d": iso(c["entry_date"]), "j": list(c["levels"]), "t": c["kind"], "s": c["status"], "k": list(c["topics"]),
           "h": en[0], "a": en[1], "b": en[2],
           "nl": list(t["nl"]) if "nl" in t else None, "fr": list(t["fr"]) if "fr" in t else None,
           "u": [[l, u] for l, u in c["links"]], "scope": c["scope"], "by": c["written_by"]}
    return rec
