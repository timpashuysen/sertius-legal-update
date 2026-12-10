"""Creates or updates the tables before the server starts, when SX_INIT_SCHEMA is set (the hosted environments).

    python -m server.init_db

Runs db/schema.sql, which is written to be run again on an existing database ("if not exists" throughout).
The hosted database is only reachable from Scaleway's private network, so the server itself does this.
Exits non-zero with one plain line when the database refuses; the container then does not start and the
deploy reports it.
"""
import os, pathlib, sys

SCHEMA = pathlib.Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def main():
    if not os.environ.get("SX_INIT_SCHEMA") or not os.environ.get("DATABASE_URL"):
        return 0
    import psycopg
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=20) as con:
            con.execute(SCHEMA.read_text("utf-8"))
    except Exception as e:  # noqa: BLE001
        print("The database schema could not be applied: %s" % str(e).splitlines()[0][:300], file=sys.stderr)
        return 1
    print("database schema up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
