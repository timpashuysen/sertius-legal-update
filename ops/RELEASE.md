# Staging and promotion

Code reaches production in two steps: first the `staging` branch, then a promotion to `main`. Nobody
needs to open GitHub for the second step: the release page does it.

```
work branch ──merge──▶ staging ──(checks + preview)──▶ release page: Promote ──▶ main (production)
                                                      release page: Roll back ──▶ main = an earlier release
```

- **Production** is `main`. GitHub Pages publishes it; the pipeline runs on it and commits `data/` to it.
- **Staging** is the branch `staging`. It holds code only: `data/` on staging is never edited. Every push
  to staging runs `.github/workflows/staging.yml`: the offline pipeline tests, the site build check and
  site test, and the database load and checks, all against the newest production data. It then
  publishes a preview at `/staging/` on the same site (staging code, production data) and records the
  result in `staging/build.json`.
- **Promote** (`.github/workflows/promote.yml`) merges staging into main. It refuses when staging's checks
  did not pass for exactly the commit the person reviewed, or when staging changed anything under `data/`.
  It reruns the offline tests on the merged result, pushes, tags `release-N`, records the release in
  `ops/releases.json` and moves staging up to the new main.
- **Roll back** (`.github/workflows/rollback.yml`) puts the code of an earlier release back on main.
  Data is never rolled back. It is itself recorded as a new release.

## Files the release page reads (public, static, served by Pages from main)

`staging/build.json`, written by staging.yml:

```json
{
  "sha": "full staging commit", "short": "7 chars", "built_at": "ISO 8601 UTC",
  "passed": true,
  "checks": {"pipeline": "passed|failed", "site": "passed|failed", "database": "passed|failed"},
  "run_url": "https://github.com/.../actions/runs/...",
  "base": "main commit staging was compared with",
  "commits": [{"sha": "...", "short": "...", "message": "first line", "author": "...", "date": "ISO"}],
  "files": [{"path": "pipeline/assess.py", "status": "M|A|D|R"}]
}
```

`commits` and `files` are what staging has that production does not (`main...staging`, data excluded).
Empty lists mean there is nothing to promote.

`ops/releases.json`, written by promote.yml and rollback.yml, newest first:

```json
{"releases": [
  {"id": "release-3", "number": 3, "kind": "promote|rollback", "sha": "main commit of the release",
   "staging_sha": "staging commit promoted (promote only)", "restores": "release-1 (rollback only)",
   "at": "ISO 8601 UTC", "by": "name or email", "note": "free text",
   "commits": [{"short": "...", "message": "..."}], "run_url": "..."}
]}
```

## Starting a promotion or rollback

Both are `workflow_dispatch` workflows on main:

- `promote.yml`, inputs `sha` (the staging commit shown to the person), `by`, `note`
- `rollback.yml`, inputs `release` (for example `release-2`), `by`, `note`

Two ways to start them:

1. **Interim, today:** the release page at `/release.html` on the public site, with a GitHub fine-grained
   token for this repository (permission *Actions: read and write*) stored in that browser only.
2. **Production:** the same page served by the app server at `/staff/release/`. The person signs in with
   single sign-on; the server requires the permission `deploy` (role superuser only, see server/roles.py
   on the sign-in branch) and starts the workflow with a GitHub App. `by` is then the signed-in person's
   name, not typed. See `server/release.py` (env `SX_GITHUB_APP_ID`, `SX_GITHUB_APP_KEY`, `SX_GITHUB_REPO`).

## Credentials

- **Release app** (recommended, one-time setup): a GitHub App installed on this repository only, with
  permissions *Contents: read and write*, *Workflows: read and write*, *Actions: read and write*. Its id
  goes in the repository variable `RELEASE_APP_ID`, its private key in the secret `RELEASE_APP_KEY`. The
  workflows then push with it: it may change workflow files, and its pushes start the usual workflows.
  The app server uses the same app.
- Without the app the workflows push with the built-in `GITHUB_TOKEN`. That works for everything except
  releases that change files under `.github/workflows/`: those are refused with a plain reason. Pushes
  with the built-in token start no other workflow, so promote and rollback start the collection and the
  staging build themselves.
- `by` is a name only: `ops/releases.json` is public while the repository is.

## Tests

```
python -m unittest discover -s ops -p "test_*.py"   # promote, rollback, retries, refusals, on throwaway git repos
python -m unittest server.test_release              # server routes (needs starlette, httpx, PyJWT[crypto])
python site/test_release.py                         # the page in three languages (Playwright)
```
