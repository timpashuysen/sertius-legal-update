"""Database backups, and the proof that they can be restored.

    python db/backup.py backup         dump DATABASE_URL, store it, prune old dumps, report
    python db/backup.py restore-test   restore the newest dump into a scratch database, check it, report
    python db/backup.py status         only report (writes the operations signal)

Where dumps go: BACKUP_DIR (a folder), or, when BACKUP_S3_BUCKET is set, S3-compatible object storage
(BACKUP_S3_ENDPOINT, BACKUP_S3_REGION, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY; needs boto3). Keep them
with another provider or at least another region than the database itself.
Next to the dumps lives `manifest.json`: every backup (file, size, sha-256, row counts per table) and
every restore test. It is what the status is computed from, so it still works when the database is down.

The restore test needs a PostgreSQL where it may create a database: RESTORE_TEST_URL (in CI the
workflow's own throwaway server). It never touches the database that was backed up.

Retention: the newest 14 dumps, plus the first dump of each month for 12 months.

Each command ends by writing the operations signal `backups` (see the operations page): through
ops/report_signal.py when it exists, else as OPS_SIGNAL_DIR/backups.json, else printed. Red when the last good
backup is older than 36 hours, or the last restore test failed or is older than 40 days.
"""
import datetime as dt, hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEEP_RECENT, KEEP_MONTHS = 14, 12
RED_BACKUP_H, AMBER_BACKUP_H = 36, 26
RED_TEST_D, AMBER_TEST_D = 40, 32


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def parse(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


# ---------------------------------------------------------------- where dumps are kept
class Folder:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.path.mkdir(parents=True, exist_ok=True)

    def put(self, local, name):
        shutil.copy(local, self.path / name)

    def get(self, name, local):
        shutil.copy(self.path / name, local)

    def delete(self, name):
        (self.path / name).unlink(missing_ok=True)

    def read(self, name):
        p = self.path / name
        return p.read_text("utf-8") if p.exists() else None

    def write(self, name, text):
        (self.path / name).write_text(text, "utf-8")


class Bucket:
    def __init__(self, bucket):
        import boto3
        self.bucket = bucket
        self.prefix = os.environ.get("BACKUP_S3_PREFIX", "sertius/")
        self.s3 = boto3.client("s3", endpoint_url=os.environ.get("BACKUP_S3_ENDPOINT"),
                               region_name=os.environ.get("BACKUP_S3_REGION"))

    def put(self, local, name):
        self.s3.upload_file(str(local), self.bucket, self.prefix + name)

    def get(self, name, local):
        self.s3.download_file(self.bucket, self.prefix + name, str(local))

    def delete(self, name):
        self.s3.delete_object(Bucket=self.bucket, Key=self.prefix + name)

    def read(self, name):
        try:
            return self.s3.get_object(Bucket=self.bucket, Key=self.prefix + name)["Body"].read().decode("utf-8")
        except self.s3.exceptions.NoSuchKey:
            return None

    def write(self, name, text):
        self.s3.put_object(Bucket=self.bucket, Key=self.prefix + name, Body=text.encode("utf-8"))


def store():
    if os.environ.get("BACKUP_S3_BUCKET"):
        return Bucket(os.environ["BACKUP_S3_BUCKET"])
    return Folder(os.environ.get("BACKUP_DIR") or sys.exit("set BACKUP_DIR or BACKUP_S3_BUCKET"))


def manifest(st):
    text = st.read("manifest.json")
    return json.loads(text) if text else {"backups": [], "restore_tests": []}


def save_manifest(st, m):
    st.write("manifest.json", json.dumps(m, indent=1))


# ---------------------------------------------------------------- helpers
def counts(url=None, con=None):
    """Exact row count of every table in the public schema."""
    if con is None:
        with psycopg.connect(url) as con:
            return counts(con=con)
    tables = [r[0] for r in con.execute("select tablename from pg_tables where schemaname = 'public' order by 1")]
    return {t: con.execute(sql.SQL("select count(*) from {}").format(sql.Identifier(t))).fetchone()[0] for t in tables}


def libpq(url):
    """Connection string without the password, and an environment carrying it, for pg_dump and pg_restore:
    a password on the command line can be read by every process on the machine."""
    info = psycopg.conninfo.conninfo_to_dict(url)
    env = dict(os.environ)
    if info.get("password"):
        env["PGPASSWORD"] = str(info.pop("password"))
    return psycopg.conninfo.make_conninfo(**info), env


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def record(url, kind, ok, nbytes, detail):
    """Also log the event in the database itself, for the operations page (best effort)."""
    if not url:
        return
    try:
        with psycopg.connect(url, connect_timeout=10) as con:
            con.execute("insert into backup_run (kind, ok, bytes, detail) values (%s,%s,%s,%s)", (kind, ok, nbytes, Jsonb(detail)))
    except psycopg.Error as e:
        print("note: could not log in the database:", e.__class__.__name__)


def prune(st, m):
    """Keep the newest KEEP_RECENT good dumps and the first good dump of each of the last KEEP_MONTHS months."""
    good = sorted((b for b in m["backups"] if b["ok"]), key=lambda b: b["at"], reverse=True)
    keep = {b["file"] for b in good[:KEEP_RECENT]}
    months = {}
    for b in sorted(good, key=lambda b: b["at"]):
        months.setdefault(b["at"][:7], b["file"])
    keep |= {f for _, f in sorted(months.items(), reverse=True)[:KEEP_MONTHS]}
    for b in m["backups"]:
        if b["ok"] and b["file"] not in keep and not b.get("pruned"):
            st.delete(b["file"])
            b["pruned"] = now().isoformat()
    return m


# ---------------------------------------------------------------- commands
def backup():
    url = os.environ.get("DATABASE_URL") or sys.exit("DATABASE_URL is not set")
    st = store()
    m = manifest(st)
    env = os.environ.get("SX_ENV", "dev")
    at = now()
    name = "sertius-%s-%s.dump" % (env, at.strftime("%Y%m%dT%H%M%SZ"))
    entry = {"at": at.isoformat(), "file": name, "env": env, "ok": False}
    with tempfile.TemporaryDirectory() as tmp:
        local = pathlib.Path(tmp) / name
        try:
            # counts and dump see the same moment: the dump uses this transaction's snapshot
            # (autocommit, so this BEGIN is the transaction's own and its isolation level holds)
            with psycopg.connect(url, autocommit=True) as con:
                con.execute("begin isolation level repeatable read read only")
                snap = con.execute("select pg_export_snapshot()").fetchone()[0]
                entry["counts"] = counts(con=con)
                dsn, env = libpq(url)
                subprocess.run(["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--snapshot", snap, "--file", str(local),
                                "--dbname", dsn], check=True, capture_output=True, text=True, env=env)
                con.execute("rollback")
            entry.update(bytes=local.stat().st_size, sha256=sha256(local))
            st.put(local, name)
            entry["ok"] = True
        except subprocess.CalledProcessError as e:
            entry["error"] = (e.stderr or "")[-500:]
        except Exception as e:                       # noqa: BLE001 - recorded, and shown red on the operations page
            entry["error"] = "%s: %s" % (e.__class__.__name__, str(e)[:300])
    m["backups"].append(entry)
    save_manifest(st, prune(st, m))
    record(url, "backup", entry["ok"], entry.get("bytes"), {k: v for k, v in entry.items() if k != "counts"})
    print(json.dumps({k: v for k, v in entry.items() if k != "counts"}))
    signal(m)
    return entry["ok"]


def restore_test():
    target = os.environ.get("RESTORE_TEST_URL") or sys.exit("RESTORE_TEST_URL is not set (a server where a scratch database may be made)")
    st = store()
    m = manifest(st)
    good = [b for b in m["backups"] if b["ok"] and not b.get("pruned")]
    result = {"at": now().isoformat(), "ok": False}
    if not good:
        result["error"] = "no backup to test"
    else:
        b = max(good, key=lambda b: b["at"])
        result["file"] = b["file"]
        scratch = "sertius_restore_test_%d" % os.getpid()
        scratch_url = psycopg.conninfo.make_conninfo(target, dbname=scratch)
        with tempfile.TemporaryDirectory() as tmp:
            local = pathlib.Path(tmp) / b["file"]
            try:
                st.get(b["file"], local)
                if sha256(local) != b["sha256"]:
                    raise RuntimeError("the stored file is not the file that was backed up (checksum differs)")
                with psycopg.connect(target, autocommit=True) as admin:
                    admin.execute(sql.SQL("create database {}").format(sql.Identifier(scratch)))
                try:
                    dsn, env = libpq(scratch_url)
                    subprocess.run(["pg_restore", "--no-owner", "--no-acl", "--exit-on-error", "--dbname", dsn, str(local)],
                                   check=True, capture_output=True, text=True, env=env)
                    got = counts(scratch_url)
                    diff = {t: (n, got.get(t)) for t, n in b["counts"].items() if got.get(t) != n}
                    with psycopg.connect(scratch_url) as con:
                        checks = {}
                        if "assessment" in got and "publication" in got:
                            checks["one verdict in force per publication"] = con.execute(
                                "select (select count(*) from publication) = (select count(*) from assessment where is_current)").fetchone()[0]
                        if "compliance_log" in [r[0] for r in con.execute("select viewname from pg_views where schemaname='public'")]:
                            checks["compliance log readable"] = con.execute("select count(*) from compliance_log").fetchone()[0] >= 0
                    result.update(tables=len(got), rows=sum(got.values()), count_differences=diff, checks=checks,
                                  ok=not diff and all(checks.values()))
                    if diff:
                        result["error"] = "row counts differ from the backup in %d tables" % len(diff)
                    elif not all(checks.values()):
                        result["error"] = "failed: " + ", ".join(k for k, v in checks.items() if not v)
                finally:
                    with psycopg.connect(target, autocommit=True) as admin:
                        admin.execute(sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(scratch)))
            except subprocess.CalledProcessError as e:
                result["error"] = (e.stderr or "")[-500:]
            except Exception as e:                   # noqa: BLE001
                result["error"] = "%s: %s" % (e.__class__.__name__, str(e)[:300])
    m["restore_tests"].append(result)
    save_manifest(st, m)
    record(os.environ.get("DATABASE_URL"), "restore_test", result["ok"], None, result)
    print(json.dumps(result))
    signal(m)
    return result["ok"]


# ---------------------------------------------------------------- the operations signal
def assess(m, at=None):
    """The light, the texts and the facts for the operations page, from the manifest."""
    at = at or now()
    good = [b for b in m["backups"] if b["ok"]]
    last = max(good, key=lambda b: b["at"]) if good else None
    tests = sorted(m["restore_tests"], key=lambda t: t["at"])
    test = tests[-1] if tests else None
    age_h = (at - parse(last["at"])).total_seconds() / 3600 if last else None
    test_d = (at - parse(test["at"])).total_seconds() / 86400 if test else None
    facts = {"last_backup_at": last and last["at"], "last_backup_bytes": last and last.get("bytes"),
             "last_restore_test_at": test and test["at"], "restore_ok": test and test["ok"],
             "backups_kept": sum(1 for b in good if not b.get("pruned"))}
    if last is None or age_h > RED_BACKUP_H:
        return "red", T["no_backup"] if last is None else T["old_backup"], T["do_backup"], facts
    if test is None or not test["ok"] or test_d > RED_TEST_D:
        key = "no_test" if test is None else ("test_failed" if not test["ok"] else "old_test")
        return "red", T[key], T["do_test"], facts
    if age_h > AMBER_BACKUP_H or test_d > AMBER_TEST_D:
        return "amber", T["late"], T["do_watch"], facts
    return "green", T["fine"], None, facts


T = {
    "not_hosted": {"en": "No database is hosted yet, so there is nothing to back up.",
                   "nl": "Er is nog geen databank in gebruik, dus er is nog niets te back-uppen.",
                   "fr": "Aucune base de données n'est encore hébergée ; il n'y a donc rien à sauvegarder."},
    "do_nothing": {"en": "Nothing to do until the database is hosted.", "nl": "Niets te doen tot de databank gehost is.",
                   "fr": "Rien à faire tant que la base de données n'est pas hébergée."},
    "fine": {"en": "Database backed up today; the last restore test worked.",
             "nl": "Databank vandaag geback-upt; de laatste hersteltest is gelukt.",
             "fr": "Base de données sauvegardée aujourd'hui ; le dernier test de restauration a réussi."},
    "late": {"en": "Backups run, but the last one or the last restore test is later than planned.",
             "nl": "Back-ups lopen, maar de laatste of de laatste hersteltest is later dan gepland.",
             "fr": "Les sauvegardes tournent, mais la dernière ou le dernier test de restauration est en retard."},
    "no_backup": {"en": "There is no backup of the database yet.", "nl": "Er is nog geen back-up van de databank.",
                  "fr": "Il n'y a pas encore de sauvegarde de la base de données."},
    "old_backup": {"en": "The last good backup is more than a day and a half old.",
                   "nl": "De laatste geslaagde back-up is meer dan anderhalve dag oud.",
                   "fr": "La dernière sauvegarde réussie date de plus d'un jour et demi."},
    "no_test": {"en": "No backup has been restored as a test yet.", "nl": "Er is nog geen back-up op proef hersteld.",
                "fr": "Aucune sauvegarde n'a encore été restaurée à titre de test."},
    "test_failed": {"en": "The last test restore of a backup failed.", "nl": "Het laatste proefherstel van een back-up is mislukt.",
                    "fr": "La dernière restauration test d'une sauvegarde a échoué."},
    "old_test": {"en": "The last restore test is more than 40 days old.", "nl": "De laatste hersteltest is meer dan 40 dagen oud.",
                 "fr": "Le dernier test de restauration date de plus de 40 jours."},
    "do_backup": {"en": "Open the Backups run in GitHub Actions and run it again; if it fails twice, call the developer.",
                  "nl": "Open de run Backups in GitHub Actions en start hem opnieuw; mislukt hij twee keer, bel de ontwikkelaar.",
                  "fr": "Ouvrez l'exécution Backups dans GitHub Actions et relancez-la ; si elle échoue deux fois, appelez le développeur."},
    "do_test": {"en": "Run the Backups workflow with 'restore test' ticked; if it fails again, call the developer.",
                "nl": "Start de workflow Backups met 'restore test' aangevinkt; mislukt hij opnieuw, bel de ontwikkelaar.",
                "fr": "Lancez le workflow Backups avec 'restore test' coché ; s'il échoue encore, appelez le développeur."},
    "do_watch": {"en": "Nothing to do yet; check again tomorrow.", "nl": "Nog niets te doen; kijk morgen opnieuw.",
                 "fr": "Rien à faire pour l'instant ; revérifiez demain."},
}


def signal(m):
    light, text, action, facts = assess(m) if m is not None else ("amber", T["not_hosted"], T["do_nothing"], {})
    helper = ROOT / "ops" / "report_signal.py"
    if helper.exists() and not os.environ.get("OPS_SIGNAL_DIR"):
        cmd = [sys.executable, str(helper), "backups", "--light", light, "--en", text["en"], "--nl", text["nl"], "--fr", text["fr"]]
        if action:
            cmd += ["--do-en", action["en"], "--do-nl", action["nl"], "--do-fr", action["fr"]]
        for k, v in facts.items():
            if v is not None:
                cmd += ["--fact", "%s=%s" % (k, v)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        print("signal:", light, "(written)" if r.returncode == 0 else "(ops/report_signal.py failed: %s)" % r.stderr[-200:])
        return
    doc = {"id": "backups", "checked_at": now().isoformat().replace("+00:00", "Z"), "light": light, "text": text,
           "facts": facts}
    if action:
        doc["action"] = action
    if os.environ.get("OPS_SIGNAL_DIR"):
        d = pathlib.Path(os.environ["OPS_SIGNAL_DIR"])
        d.mkdir(parents=True, exist_ok=True)
        (d / "backups.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    print("signal:", json.dumps(doc, ensure_ascii=False))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "backup":
        sys.exit(0 if backup() else 1)
    if cmd == "restore-test":
        sys.exit(0 if restore_test() else 1)
    if cmd == "status":
        signal(manifest(store()))
        return
    if cmd == "not-hosted":
        signal(None)
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
