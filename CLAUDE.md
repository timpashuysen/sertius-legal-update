# Sertius Legal Update: working notes

Handover for anyone, person or Claude, who picks this repository up. Written 10 December 2026 from three weeks of work in one long conversation. It records how things are, why, and what is open. The owner's decisions are recorded here as they stood on that date; when the owner says otherwise in a conversation, the owner is right and this file should be updated.

## What this is

A legal-change digest for the Belgian environmental consultancy Sertius, built by Tim Pashuysen as a preview. Official publications are collected every couple of hours, each one gets a logged verdict (relevant or not), and relevant ones get a short entry in English, Dutch and French on a static site.

- Site: https://timpashuysen.github.io/sertius-legal-update/ (GitHub Pages from `main`, public, noindex)
- Status page: `#status` on the site. Compliance log: `compliance.html`. Operations page (staff): `ops.html`.
- Everything runs in GitHub Actions in this repository. Hosting on Scaleway (Paris) is chosen (10 December 2026) and defined in `infra/scaleway/`; it starts once the Scaleway key is in GitHub (`ops/HOSTING.md`). Until then there is no server and no hosted database.

## Layout

| Path | What |
|---|---|
| `pipeline/collect.py` | Collects every source except the two below. No AI. Writes `data/inbox.json`, `data/text/`, `data/status.json` |
| `pipeline/rvs_fetch.py` | Council of State rulings by number. Runs only 22:00 to 05:00 Belgian time, one request per 6 s: the Council's own policy for automated use |
| `pipeline/rvvb_fetch.py` | Flemish permit tribunal (dbrc.be). Not run by GitHub (the site refuses it) but by a scheduled Claude task; its replacement is the Scaleway job `server/rvvb_job.py` (production; switched on 10 December 2026 with `rvvb_job` in `infra/scaleway/environments.json`) |
| `pipeline/assess.py` | One verdict per publication through the Claude API. Rulings are read in full under a stricter test |
| `pipeline/write_entries.py` | Writes the entries from the official text, three languages |
| `pipeline/group_rulings.py` | Groups rulings that decide the same point of law |
| `pipeline/llm.py` | Small Claude API client with a spending cap per run |
| `pipeline/test_*.py` | Offline tests, run first in every workflow run |
| `db/` | PostgreSQL schema, loader, export, checks. See `db/README.md` |
| `site/` | Source of `index.html`. See below |
| `server/` | Web server for staging and production: sign-in (Microsoft, Google, Apple), roles, user and customer management. See `server/README.md` |
| `compliance.html` | The compliance log page. Hand-written, reads `data/compliance/*.csv` |
| `data/` | Everything the pipeline produces. Committed by the workflow, never by hand |
| `.github/workflows/collect.yml` | The whole pipeline in order, then commits `data/` |
| `.github/workflows/heartbeat.yml` | Starts `collect.yml` on time, because GitHub's own timer skips runs |
| `.github/workflows/add-source.yml` | Adds an editorial source from an issue. Never tested |
| `pipeline/requirements.txt` | The pipeline's exact package versions; every workflow installs from it |
| `ops/maintenance.py`, `.github/workflows/maintenance.yml` | Twice-daily software and security check, writes `data/maintenance.json`. See `ops/MAINTENANCE.md` |
| `.github/dependabot.yml`, `pr-checks.yml`, `codeql.yml` | Update proposals to dev, tests on every pull request, code scanning |
| `infra/scaleway/`, `ops/hosting.py` | Hosting on Scaleway Paris: dev, staging, production, each with container, database, secrets. Deploys from `hosting.yml` (after the dev/staging checks and each collection run), `promote.yml`, `rollback.yml`. See `ops/HOSTING.md` |
| `ops.html`, `ops/health.py`, `ops/monitor.json` | Operations page (traffic lights) and alerts; `.github/workflows/monitor.yml` writes to branch `ops-state`. See `ops/OPS.md` |
| `server/spending.py`, `server/billing.py` | Spending page `/staff/spending/` (superuser and admin): cost per platform per month, billed or estimated; read-only billing keys only in production's secret store. See `ops/SPENDING.md` |

Leftovers that are no longer used: `pipeline/DIGEST.md`, `pipeline/limits.json`, `pipeline/editorial_fetch.py`, `data/builtin.json`, `data/feed.json`, `data/digest-state.json`. `pipeline/NIGHT.md` is only a file to touch when a run has to be started by a push.

## Staging and releases

Three stages: work branch → `dev` → `staging` → `main` (production). Code goes to `dev` first, never
straight to `staging` or `main`. Every push to dev or staging is checked against production data, reviewed by
Claude for security and correctness, and previewed at `/dev/` and `/staging/` (with a coloured banner). Code
moves up only through the release page (`release.html`, later `/staff/release/` on the app server), which
starts `promote.yml` or `rollback.yml`; after a production release a live check rolls back by itself if the
site breaks. Details: `ops/RELEASE.md`. `dev/`, `staging/` and `ops/releases.json` on main are written by
those workflows only. Changes to `.github/workflows/` can only be promoted once the release app is set up.

## Working on the site

`index.html` is built. Edit the parts in `site/`, then:

```
python site/build.py        # writes index.html
python site/test_site.py    # renders every view in en, nl, fr with Node; fails on "undefined" or "NaN"
```

- `site/head.html` holds the HTML head, all CSS and the page header. `site/app.js` holds nearly everything else: interface texts in three languages (`L`, `AB` for the About page, `SL` for the status page, `PG`, `GL`), the views, filters, paging.
- Every text exists in English, Dutch and French. A new string means three strings.
- The site is one file with no dependencies beyond the Inter font. Keep it that way.
- To look at a page, render it with headless Chrome and read the screenshot. The test above does not check appearance.
- Dates on the status and compliance pages are d/m/yy, with "today", "1 day ago" for recent ones.

## Working on the pipeline

```
python -m unittest discover -s pipeline -p "test_*.py"
```

- A push that touches `pipeline/**` or a workflow file starts a run. Runs chain themselves while work remains.
- `data/` changes with every run. Always `git pull --rebase origin main` before committing, and do not edit data files by hand: the next run overwrites them or conflicts.
- The workflow checks out the newest `main`, not the commit that started it.
- Changing `VERSION` in `assess.py` re-assesses all ~9,000 publications. Changing `RULING_VERSION` re-reads every ruling that passed (about 20 dollars last time). Rulings stay off the site until re-read, so the site never mixes two ways of selecting.
- Package versions live in `pipeline/requirements.txt` only. Updates arrive as proposals to dev; minor and patch ones are merged there automatically when their checks pass (ops/MAINTENANCE.md).
- Spending caps per run: assessment 6 dollars, writing 6, grouping 1. Models: `claude-haiku-5-5` for titles and the first reading of rulings, `claude-sonnet-5-5` for the second reading, writing and grouping.
- Secrets: `ANTHROPIC_API_KEY` (repository secret; it has never been in a chat and must not be), variable `ANTHROPIC_WORKSPACE_ID`, optional secret `DATABASE_URL`.
- Claude route: repository variable `LLM_ROUTE` = `anthropic` (default, global) or `bedrock-eu` (Amazon Bedrock EU inference profiles, processing in the EU, 10% dearer; the owner chose this route on 10 December 2026). Bedrock needs secrets `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` and optionally variable `BEDROCK_REGION` (default `eu-central-1`). No automatic fallback between routes. `python pipeline/llm.py` makes one tiny call per model to prove a route. The scheduled Claude task for the tribunal is not on this route.

## Sign-in and roles

`server/` is the web server meant for staging and production (not yet hosted). Sertius employees sign in with Microsoft from Sertius' tenant and are added as role `sertius`; admin and superuser are given in the platform. Customers and site users sign in with Microsoft, Google or Apple, only after an admin added their address. Roles: superuser (deploys), admin (users, customers), sertius (reads all, edits customer content), customer (whole organisation), site (one site). Rights live only in `server/roles.py`. Keep two superusers; the emergency procedure is `server/EMERGENCY.md`. Personal data: export, erasure and retention in `server/privacy.py`. Tests: `python -m unittest server.test_server`, plus `server.test_admin` with `SX_TEST_DATABASE_URL`.

## Database

Built inside every run from the data files, checked (`db/test_db.py`), exported to `data/compliance/*.csv`, and dumped as a run artifact kept 90 days. Nothing persists between runs yet and it holds no personal data. Since 10 December 2026 it holds everything the pipeline keeps in `data/` (bookmarks, court indexes, every collected record and text, run status history), so `db/restore.py` can rebuild `data/` from it; every run checks that without loss. Backups and monthly restore tests: `db/backup.py`, `.github/workflows/backup.yml`. One database per environment, named by `SX_ENV`. Subscribers, sites and review need a hosted database; setting the secret `DATABASE_URL` makes the workflow load one. Locally: PostgreSQL 16, `pip install "psycopg[binary]"`, then `db/load.py` and `db/test_db.py`.

The schema already has customer > site > activity with descriptions, a per-site verdict table, editions with legal review, handpicked items and an editorial piece. The step that fills the per-site verdicts does not exist yet.

## Scheduled Claude tasks (in the owner's Claude account, not in this repository)

- **"Sertius RvVb backfill"**: hourly, cheapest model. Runs `pipeline/rvvb_fetch.py` when `data/rvvb-index.json` says there is work, and commits. The collector marks the tribunal's list for another walk about once a day. This task must stay on until its replacement, the Scaleway job `sertius-production-rvvb` (`server/rvvb_job.py`, every three hours, commits as the release app), has run successfully and the owner retires the task. Never run both for long: they would walk the list twice. The backfill itself finished on 10 December 2026 (3,570 names read, 883 kept); what remains is the daily pickup of new rulings. Its name and hourly schedule are historical.
- **dbrc.be terms**: robots.txt allows the list and the PDFs at one request per 10 s. The disclaimer ("Hergebruik van arresten") says rulings are for consultation only and commercial reuse, reproduction or publication needs the DBRC's prior written permission. The owner chose on 10 December 2026 to carry on without asking for now (preview treated as non-commercial); revisit before paying customers see tribunal rulings.
- **"Sertius legal digest"**: paused since 22 November, superseded by the API steps. Can be deleted.

## Sources and their quirks

- **EUR-Lex**: the Publications Office query service. Occasionally answers 502 for a run; it recovers.
- **Belgisch Staatsblad**: read through Etaamb (etaamb.openjustice.be), a third-party open-data index. **Broken since 23 November 2026**: Etaamb published nothing after that date and since 9 December does not answer at all. The gazette's own site forbids automated reading in robots.txt and closes connections from GitHub. No federal or Brussels publications after 23 November. See Open items.
- **Constitutional Court, Vlaamse Codex, Court of Cassation**: straightforward.
- **Wallex**: acts are found by walking forward from the highest known act number. Numbers that do not exist yet answer with errors, not "not found"; that is not an outage.
- **Council of State**: numbers past the newest ruling do not exist yet and sometimes time out. Numbers that fail are retried nightly (`skipped` in `data/rvs-index.json`).
- **Flemish tribunal**: publishes with a delay of several weeks.
- **Editorial sources** (`data/sources.json`): law-firm and publisher sites, titles and links only, shown as context and never used to write an entry.
- Not included: ordinary courts.

## Decisions by the owner

- Content rests on official sources only. Commentary is marked editorial context.
- Scope is 2026 for now. Every publication is assessed individually; keyword filtering is gone. The log of verdicts, including "not relevant", is a product in itself: clients' ISO systems want proof that items were evaluated.
- Court rulings are selected strictly: only those that annul or suspend something of general application, or settle the meaning of a named provision.
- The About page is written for lawyers, states the limitations that exist, and does not mention AI. (The public compliance CSV names the model per verdict; whether that column stays is undecided.)
- Processing runs on the Claude API, not on scheduled Claude tasks, wherever a server can do the work.
- Production hosting is to be self-contained and not tied to Sertius' own Microsoft 365 or Azure tenant. Until then the database lives in the workflow run.
- No Google Cloud. No letter to the Council of State for now.
- Reports to the owner: plain, brief, results first.

## Limits met while working from a Claude cloud session

- The session's shell reaches GitHub and package registries, plus a short list of sites the owner allowed (dbrc.be among them). Most source sites cannot be reached from it, so collector changes are tested by pushing and reading the next run.
- Starting a workflow through the API is refused; a push to `pipeline/NIGHT.md` starts one.
- Scheduled tasks can be created and listed, but changing or disabling an existing one has been refused; the owner does that.
- The gazette's site (ejustice.just.fgov.be) is refused by the web tools because of its robots.txt. Do not route around that.

## Open items

1. **Staatsblad route.** Options: ask Etaamb's maintainers; ask the Staatsblad service of FPS Justice for a sanctioned feed (best coming from Sertius); test from a production server once there is one. Whatever interim route is used is to be replaced by the production server.
2. **Hosting**: Scaleway Paris chosen by the owner on 10 December 2026; defined as code (`ops/HOSTING.md`). Waiting for the Scaleway account in Sertius' name, its API key in GitHub, and addresses under sertius.be (DNS at Telenet; mail is Microsoft 365).
3. **Per-site assessment step**: assess each relevant entry against the customer, site and activity descriptions and fill `site_applicability`. A hand-made example of the intended result exists as a private mock-up (customer profile for a real chemicals company); it is deliberately not in this public repository.
4. **Review screen** for the legal department: approve, edit or reject entries; editions with handpicked items and an editorial piece.
5. **Sign-up, confirmation, unsubscribe and sending.** Each mail is composed per person; the outside service only delivers.
6. **Legal sample review** of the verdicts by Sertius experts before the link circulates.
7. Smaller: the "not relevant" verdicts have never been sampled by a person; the add-source workflow is untested; the monthly-note format gap is on record in the Claude project, not built.

## Where else to look

The owner's Claude project "Sertius" holds three documents: decisions and status, the gap with Sertius' existing monthly note, and the production proposal. They are not in this repository.
