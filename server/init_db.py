"""Creates or updates the tables before the server starts, when SX_INIT_SCHEMA is set (the hosted environments).

    python -m server.init_db

Runs db/schema.sql, which is written to be run again on an existing database ("if not exists" throughout).
The hosted database is only reachable from Scaleway's private network, so the server's container does this.

Two database accounts in the hosted environments (infra/scaleway/main.tf):
- SX_SCHEMA_DATABASE_URL: sx_owner, which owns the tables. Used here only; the Dockerfile removes it from the
  environment before the web server starts.
- DATABASE_URL: sx_app, the web server, rows only. This step grants it what it needs on sx_owner's tables,
  now and for tables made later (default privileges), and lets it past row level security, which db/schema.sql
  switches on without policies (so that only the owner sees rows).
Without SX_SCHEMA_DATABASE_URL (a local database with one account) DATABASE_URL is used and nothing is granted.

Exits non-zero with one plain line when the database refuses; the container then does not start and the
deploy reports it.
"""
import os, pathlib, re, sys

SCHEMA = pathlib.Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def grant_app(con, user):
    """Rows only for the web server's account: no creating, changing or dropping tables."""
    from psycopg import sql
    who = sql.Identifier(user)
    for stmt in (
        "grant usage on schema public to {}",
        "grant select, insert, update, delete on all tables in schema public to {}",
        "grant usage, select, update on all sequences in schema public to {}",
        "alter default privileges in schema public grant select, insert, update, delete on tables to {}",
        "alter default privileges in schema public grant usage, select, update on sequences to {}",
    ):
        con.execute(sql.SQL(stmt).format(who))
    rows = con.execute(
        "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'public' and c.relkind = 'r' and c.relrowsecurity and pg_get_userbyid(c.relowner) = current_user "
        "and not exists (select 1 from pg_policy p where p.polrelid = c.oid and p.polname = 'sx_app_rows')").fetchall()
    for (table,) in rows:
        con.execute(sql.SQL("create policy sx_app_rows on {} for all to {} using (true) with check (true)")
                    .format(sql.Identifier(table), who))
    return len(rows)


def main():
    url = os.environ.get("SX_SCHEMA_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not os.environ.get("SX_INIT_SCHEMA") or not url:
        return 0
    app_user = os.environ.get("SX_DB_APP_USER", "") if os.environ.get("SX_SCHEMA_DATABASE_URL") else ""
    if app_user and not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", app_user):
        print("SX_DB_APP_USER is not a plain account name.", file=sys.stderr)
        return 1
    import psycopg
    try:
        with psycopg.connect(url, connect_timeout=20) as con:
            con.execute(SCHEMA.read_text("utf-8"))
            policies = grant_app(con, app_user) if app_user else 0
    except Exception as e:  # noqa: BLE001
        print("The database schema could not be applied: %s" % str(e).splitlines()[0][:300], file=sys.stderr)
        return 1
    print("database schema up to date" + (" (web server account granted rows only; %d new row policies)" % policies if app_user else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
