# Hosting on Scaleway (Paris)

The web server (`server/`: site, sign-in, management, release page) runs on Scaleway in Paris, in three
environments: **dev**, **staging** and **production**. Each has its own container, its own PostgreSQL database
and its own secrets. Everything is described in `infra/scaleway/` (OpenTofu) and deployed by `ops/hosting.py`.
The GitHub Pages site and the pipeline keep running as they are; the hosted production is added next to them
and nothing is switched off until it has been tested.

## What runs where

| Per environment | Scaleway product | Notes |
|---|---|---|
| Web server | Serverless Container `web` in namespace `sertius-<env>` | production keeps 1 instance warm (1 vCPU, 2 GB), dev and staging sleep when idle; https only |
| Database | Managed PostgreSQL 16, `DB-DEV-S`, database `sertius` | private network only; encrypted at rest; Scaleway snapshots daily, kept 14 days (production) or 7, in Paris; the server creates or updates the tables at start (`server/init_db.py`, `db/schema.sql`); two accounts, see below |
| Private network | VPC private network `sertius-<env>` | the server reaches the database over it |
| Images | Container Registry namespace `sertius-<env>` (private) | the newest 15 builds are kept |
| Backups | Object Storage bucket `sertius-<env>-backups-…` (versioned) | for `db/backup.py`'s daily dumps |
| Generated secrets | Secret Manager, `/sertius/<env>/generated/` | `BACKUP_S3_BUCKET`; `DATABASE_URL` for jobs outside Scaleway once `db_public` is on |
| Tribunal job (production only, `rvvb_job` in `environments.json`) | Serverless Job `sertius-production-rvvb`, the web image with `python -m server.rvvb_job`, every 3 hours | collects the permit tribunal's rulings from dbrc.be (which refuses GitHub) and commits them to main as the release app; the app id and key come from GitHub (`RELEASE_APP_ID`, `RELEASE_APP_KEY`) through the deploy job into `/sertius/production/generated` |
| Alerts | Cockpit alert manager (production stack, whole project) | Scaleway's ready-made rules, mailed to `ALERT_EMAIL` |

Shared: one bucket `sertius-state-…` keeps OpenTofu's state (private, versioned, with a lock file).

Estimated cost for the three environments: EUR 65 to 90 a month (see the hosting overview).

## When a deploy happens

| Event | Environment | Workflow |
|---|---|---|
| The dev and staging checks finish | each stage whose pipeline and site checks passed (its code, production data) | `hosting.yml` |
| A promotion to production | production (job `scaleway`, after the release job) | `promote.yml` calls `hosting.yml` |
| A rollback | production (job `scaleway`) | `rollback.yml` calls `hosting.yml` |
| Every collection run on main | production, when what it serves changed (new data) | `hosting.yml` |
| By hand: Actions, "Hosting on Scaleway", Run workflow | any; `plan` shows what would change | `hosting.yml` |

A deploy is two jobs:

1. **build**, with no key and no secrets: build the image from the checkout (no `data/text`, which the site never
   reads; dev and staging get their coloured banner), start it once on the runner and ask `/healthz`, and hand
   the saved image on as a run artifact (kept one day).
2. **deploy**, in the GitHub environment `scaleway`: runs `main`'s own code only (`ops/hosting.py`,
   `infra/scaleway`). It loads the image, pushes it, applies `infra/scaleway` for that environment and waits
   until Scaleway serves the new build (the `X-Sertius-Version` header names it; for production the home page
   and compliance log must answer too). If the new build does not answer, the previous image goes back by
   itself and the run fails with the reason. The deploy job never builds or starts the image.

A build's label is `<commit>-<content>`: the content part is a fingerprint of everything in the image. After a
collection run production is skipped when that fingerprint is what already runs, and rebuilt when the served
data or code changed; the image carries `data/`, so new data needs a new image (about 2 minutes, and the
registry keeps 15). The skip also needs the same infrastructure: `infra_hash` (kept as an OpenTofu output) is a
fingerprint of `infra/scaleway`, this environment's entry in `environments.json` and the secret settings, so a
release that changes only those is applied. After each release to production and each rollback, `hosting.yml`
runs once more from main's new copy (the call from `promote.yml` runs the copy from before the release), so a
release that changes the deploy itself takes effect at once. A deploy whose branch moved on meanwhile (a rollback, a newer release) stands down instead
of undoing it. Deploys of one environment queue behind each other and are never cancelled half-way (OpenTofu
keeps a lock).

**While GitHub Pages is the production people use**, a release that fails on Scaleway does not roll back the
release: only the Scaleway server goes back to the image it ran before, and the `scaleway` job fails.

**Who holds the key.** The Scaleway key is in the GitHub environment `scaleway`, which only runs from `main`, and
only the deploy jobs use it. Code on `dev` and `staging` (including dependency updates merged there
automatically) is built and started only in the build job, which has no key and no write token, so a change on
those branches cannot reach Scaleway, production included. The release jobs of `promote.yml` and
`rollback.yml` (review, release notes, live check) do not have the key either: Scaleway is a separate job.
`ops/test_hosting.py` checks all of this.

Until the Scaleway key exists every one of these steps says "no key yet" and does nothing.

## Secrets: where each lives

GitHub holds only the key to Scaleway. Everything else is in Scaleway Secret Manager or made by OpenTofu, so it
stays in Paris and in Sertius' account. Nothing secret is ever in this repository.

**GitHub, environment `scaleway`** (Settings, Environments), deployment branches limited to `main`:

| Name | What |
|---|---|
| `SCW_ACCESS_KEY` | access key of the Scaleway API key for GitHub (below) |
| `SCW_SECRET_KEY` | its secret key |
| `SCW_PROJECT_ID` | the Scaleway project id |

**Scaleway Secret Manager**, one folder per environment: path `/sertius/dev`, `/sertius/staging`,
`/sertius/production`. The secret's name is the setting's name. A deploy reads every secret in that folder whose
name starts with `SX_`; the server sees them as environment variables. Add or change one, then deploy that
environment (or wait for the next deploy).

| Name | Needed for | From |
|---|---|---|
| `SX_MICROSOFT_CLIENT_ID`, `SX_MICROSOFT_CLIENT_SECRET` | Microsoft sign-in | our app registration in Entra (`server/README.md`) |
| `SX_STAFF_TENANT_ID` | recognising Sertius staff | Sertius' tenant id |
| `SX_GOOGLE_CLIENT_ID`, `SX_GOOGLE_CLIENT_SECRET` | Google sign-in | Google Auth Platform |
| `SX_APPLE_CLIENT_ID`, `SX_APPLE_TEAM_ID`, `SX_APPLE_KEY_ID`, `SX_APPLE_PRIVATE_KEY` | Apple sign-in | Apple Developer account |
| `SX_SUPERUSERS` | the first superusers (comma-separated e-mail addresses) | Tim |
| `SX_GITHUB_APP_ID`, `SX_GITHUB_APP_KEY`, `SX_GITHUB_REPO` | the release page on the server | the release app (`ops/RELEASE.md`) |
| `ALERT_EMAIL` (production folder only) | Scaleway's own alerts | an address of Sertius IT |

A provider without its secrets is simply not offered on the sign-in page. Each environment needs its own
registrations with Microsoft, Google and Apple, with return addresses on that environment's address.

**Made by OpenTofu, never typed by anyone**: the session key `SX_SECRET`, the database passwords,
`DATABASE_URL` and `SX_SCHEMA_DATABASE_URL`. Values read from Secret Manager are masked in the run logs. Settings that OpenTofu sets itself (`SX_ENV`, `SX_PUBLIC_URL`, `SX_SITE_PUBLIC`, `SX_SECRET`,
`SX_VERSION`, `DATABASE_URL`, `SX_SCHEMA_DATABASE_URL`, `SX_DB_APP_USER`, `SX_INIT_SCHEMA`) are ignored if someone puts them in Secret Manager. `SX_DEV_LOGIN` is never passed.

**Database accounts.** Neither is an admin of the database instance (`sx_admin`, made with the instance, is used
by nobody).

| Account | Can | Used by |
|---|---|---|
| `sx_owner` | create and change tables (Scaleway permission "all") | `server/init_db.py` at container start (`SX_SCHEMA_DATABASE_URL`; the Dockerfile removes it before the web server starts); jobs outside Scaleway that load whole tables (`DATABASE_URL` under `/generated`) |
| `sx_app` | read and write rows, nothing else | the web server (`DATABASE_URL`) |

`init_db` grants `sx_app` the tables `sx_owner` makes (now and later) and a row policy on each table where
`db/schema.sql` switches on row level security, which otherwise hides every row from anyone but the owner.

Jobs outside Scaleway read generated secrets with `python ops/hosting.py secret --env production --name DATABASE_URL`.
In a workflow that masks the value and puts it in the job's environment (`$DATABASE_URL` for the next steps)
instead of printing it.

## What Tim does once

1. **Scaleway account in Sertius' name** at console.scaleway.com (organisation type: business, Sertius' details
   and a company card). The data processing agreement is part of the contract accepted at sign-up.
2. **Project**: create a project `sertius-legal-update` and copy its id.
3. **API key for GitHub**: IAM, Applications, create `github-deploy`; give it a policy on that project only with
   `ContainersFullAccess`, `ContainerRegistryFullAccess`, `RelationalDatabasesFullAccess`,
   `ObjectStorageFullAccess`, `VPCFullAccess`, `PrivateNetworksFullAccess`, `IPAMFullAccess`,
   `SecretManagerFullAccess`, `ObservabilityFullAccess`. Then API keys, generate one for that application, with
   the project as its default Object Storage project.
4. **Paste three values into GitHub**: Settings, Environments, New environment `scaleway`; under
   "Deployment branches and tags" choose "Selected branches" and add `main`; then add the environment secrets
   `SCW_ACCESS_KEY`, `SCW_SECRET_KEY`, `SCW_PROJECT_ID`. Never in a chat.
5. Run "Hosting on Scaleway" once for production with action `deploy` (or wait for the next collection run).
   The first deploy of each environment creates its resources and takes about 15 minutes.

Later, when addresses are chosen: Sertius IT adds a CNAME per environment at Telenet pointing at the
`dns_target` that the deploy prints; then `hostname` and `dns_ready` are set in `infra/scaleway/environments.json`.

## Not done yet, on purpose

- **The database has no public endpoint.** Only the server reaches it, over the private network. The collection
  still writes to the database inside its own run. When the hosted database becomes the record (database
  thread), set `db_public` for that environment in `infra/scaleway/environments.json` **and** list in
  `db_public_cidrs` the address ranges that may reach it: the list is empty by default and `db_public` is
  refused while it is. `DATABASE_URL` (owner account) then appears under `/sertius/<env>/generated`. GitHub's
  machines have no fixed addresses, so the lasting fix is running the collection as Scaleway Serverless Jobs
  inside the private network.
- **Client addresses** in the sign-in log are Scaleway's edge, not the visitor: trusting `X-Forwarded-For` from
  any sender would let a visitor write any address there. Trusting only Scaleway's edge needs its address range.
- **The Claude API route** (direct or Bedrock EU) is chosen elsewhere; the web server does not call Claude.
- **Check on the first dev deploy**: that `sx_owner` (Scaleway permission "all", not an admin) may create the
  `citext` extension and the tables, and that `sx_app` then reads and writes rows only. Tested against plain
  PostgreSQL 16 with the same rights, not yet against Scaleway's.

## Tests

```
python -m unittest ops.test_hosting                 # secrets, image, labels, deploy and go-back, key isolation (offline)
cd infra/scaleway && tofu fmt -check && tofu init -backend=false && tofu validate
```
