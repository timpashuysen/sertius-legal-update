# Database

PostgreSQL 15 or later. The files:

- `schema.sql`: tables, views and functions, including people, roles and sign-in. Can be run again on an existing database.
- `schema_pipeline.sql`: what the pipeline keeps between runs that `schema.sql` does not cover (see below). Run after `schema.sql`.
- `load.py`: runs both schema files and copies the pipeline's files (`data/`) into the database. Run it after every pipeline run; it only adds what changed. Never touches people, subscriptions or customers.
- `restore.py`: the other direction: rebuilds `data/` from the database.
- `records.py`: how a verdict or an entry in the files maps to columns, both ways, without loss.
- `test_db.py`: checks a loaded database; everything it adds is rolled back. Also runs `test_restore.py` (load then restore gives back identical files and texts), `test_migration.py` (a second load adds only what changed, keeps earlier verdicts, leaves people and edited entries alone) and `test_backup.py`.
- `backup.py`: backups and monthly restore tests, see below.

```
pip install "psycopg[binary]"
export DATABASE_URL=postgresql://user:password@host:5432/dbname
python db/load.py
python db/test_db.py
```

Until a database is hosted somewhere, every run of the workflow builds it inside the run, checks it, writes the compliance log to `data/compliance/` (CSV, linked from the site's status page) and keeps a full dump with the run for 90 days (Actions, the run, "sertius-database"). That copy holds no personal data and does not persist between runs, so subscribers and review cannot live there. Once the repository has a secret named `DATABASE_URL`, the workflow also loads that hosted database.

- `export.py`: writes the compliance log files.

## Everything the pipeline keeps is in the database

Until December 2026 the pipeline's record was the files in `data/`, and the database a copy rebuilt in every run. The
database now holds all of it, so the files can be rebuilt from it (`restore.py`, checked in every run by `test_restore.py`):

| File in `data/` | In the database |
|---|---|
| `inbox.json`, `text/` | `collected_item` (every collected record, in order) and `publication` (in scope, with the official text) |
| `assessments.json` | `assessment` (append-only: a different verdict adds a row), `assessment.extra`; the summaries in `pipeline_state` |
| `digest.json` | `entry`, `entry_text`, `entry_link`, `entry_file` (order and fields the columns do not hold) |
| `rvs-index.json`, `rvvb-index.json` | `court_index` (one row per ruling) and `pipeline_state` |
| `state.json`, `wallex-ids.json`, `digest-state.json`, `ruling-groups.json`, `sources.json`, `editorial.json`, `editorial-claude.json`, `processing.json` | `pipeline_state` (one row per file), plus the structured tables for groups and editorial context |
| `status.json` | `pipeline_state`, and `run_status`: one row per run, so the history is kept |
| `ops/releases.json` | `release` (git and the file stay the record) |

Not in the database because each run makes them again: `feed.json`, `qualified.json`, `data/compliance/*.csv`. Leftovers no longer used: `builtin.json`, and 1,531 texts in `data/text/` of items the collector has dropped.

## Environments

One PostgreSQL database per environment: dev, staging, production. Each gets its own `DATABASE_URL`, and `SX_ENV` set to its name wherever a kept database is loaded. The first load records the name in `db_environment`; a load with another name is refused, so a staging run can never write into production. Workflow runs without `SX_ENV` use a throwaway database and are not checked.

## Switching the record from the files to the database

Once a hosted database exists (secret `DATABASE_URL`) and has been loaded once, the workflow can treat it as the record: at the start of a run `python db/restore.py` writes `data/` from the database, the pipeline runs on the files as today, and `python db/load.py` writes the result back. Edits made in the database (legal review) then reach the site. Two lines in `collect.yml`; to be added when the database is hosted, not before.

## Backups

`backup.py backup` dumps the database (counts and dump from the same snapshot) to S3-compatible storage or a folder, with a `manifest.json` of every dump and test; it keeps the newest 14 dumps and one per month for a year. `backup.py restore-test` restores the newest dump into a scratch database, checks its checksum, the row count of every table and the compliance log, then drops it. Both write the operations light `backups` (green, amber or red, with what to do, in three languages) and a row in `backup_run`. `.github/workflows/backup.yml` runs the backup daily and the restore test on the first of the month; without a hosted database it only reports that there is nothing to back up. A dump holds personal data once people sign in: keep the bucket private, in the EU, with another provider or region than the database.

## What is in it

| Group | Tables |
|---|---|
| Pipeline output | `publication`, `assessment` (the compliance log, append-only), `entry`, `entry_text`, `entry_link`, `ruling_group`, `ruling_group_member`, `editorial_source`, `editorial_article`, `pipeline_run` |
| Pipeline state | `collected_item`, `entry_file`, `pipeline_state`, `court_index`, `run_status`, `release`, `backup_run`, `db_environment` |
| Customers and people | `organisation` (the customer, with a description), `site` (with a description and its region), `activity` (production lines, projects, remediation, with a status such as planned or phasing out), `person` (linked to a site; roles external, internal, legal), `subscription` (language, frequency, length, topics, levels, consent, double opt-in, unsubscribe) |
| Selection per site | `site_applicability`: for each entry and site, whether it applies, to which activities and why. Append-only, so it is the site's own compliance log |
| Editorial process | review fields on `entry`, `review_event` (audit trail), `edition` (general, per customer or per site; with or without legal review), `edition_text` (the editorial piece), `edition_entry` (handpicked or taken out, with a note and a place), `delivery` |

## Ready-made queries

- `select * from compliance_log where published_on between ... ` : every publication with the verdict in force, relevant or not.
- `select * from compliance_summary` : totals per month and topic.
- `select * from client_compliance_log(<organisation id>, '2026-10-01', '2026-10-31')` : the same log for one client, with a column saying whether each publication applies to it.
- `select * from edition_for(<person id>, <from>, <to>, <after deadline?>)` : the entries for one subscriber's edition, in their language, for their topics and levels. Before the review deadline only reviewed entries; after it, the rest as well.
- `select * from site_compliance_log(<site id>, <from>, <to>)` : every entry of the period for one site: applies, does not apply or not yet assessed, with the reason.
- `select * from site_edition_for(<person id>, <from>, <to>, <edition id>, <after deadline?>)` : the mail for a subscriber linked to a site: what applies to the site, plus handpicked items, minus what legal took out.
- `select * from published_entry` : what the site may show.

## Rules the database enforces

- One verdict in force per publication; a change adds a row and retires the old one.
- One e-mail address per person, whatever the capitals.
- A subscriber receives nothing before confirming and nothing after unsubscribing.
- A rejected entry is never published; an entry edited by a person is not overwritten by the pipeline.
- No table is readable with a public key (row level security, no policies).
