# Database

PostgreSQL 15 or later. Three files:

- `schema.sql`: tables, views and functions. Can be run again on an existing database.
- `load.py`: copies the pipeline's files (`data/`) into the database. Run it after every pipeline run; it only adds what changed.
- `test_db.py`: checks a loaded database; everything it adds is rolled back.

```
pip install "psycopg[binary]"
export DATABASE_URL=postgresql://user:password@host:5432/dbname
python db/load.py
python db/test_db.py
```

Until a database is hosted somewhere, every run of the workflow builds it inside the run, checks it, writes the compliance log to `data/compliance/` (CSV, linked from the site's status page) and keeps a full dump with the run for 90 days (Actions, the run, "sertius-database"). That copy holds no personal data and does not persist between runs, so subscribers and review cannot live there. Once the repository has a secret named `DATABASE_URL`, the workflow also loads that hosted database.

- `export.py`: writes the compliance log files.

## What is in it

| Group | Tables |
|---|---|
| Pipeline output | `publication`, `assessment` (the compliance log, append-only), `entry`, `entry_text`, `entry_link`, `ruling_group`, `ruling_group_member`, `editorial_source`, `editorial_article`, `pipeline_run` |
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
