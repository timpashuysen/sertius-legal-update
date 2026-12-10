# Stages and releases

Code reaches production in three steps. Nobody needs to open GitHub for the promotions: the release page
does them.

```
work branch ──merge──▶ dev ──Promote──▶ staging ──Promote──▶ main (production)
                        │                 │                    │
                 checks, review,   checks, review,     live check after release;
                 preview /dev/     preview /staging/   rolls back by itself if it fails
```

- **Production** is `main`. GitHub Pages publishes it; the pipeline runs on it and commits `data/` to it.
- **Dev** and **staging** are branches with code only: `data/` on them is never edited. Every push to either
  runs `.github/workflows/staging.yml` for both stages, against the newest production data:
  - checks: `pipeline` (offline pipeline and release tests), `site` (build check and site test), `database`
    (load and checks), `security` (known vulnerabilities in packages, `ops/maintenance.py --gate`, owned by the
    software update thread) and `review`;
  - `review`: Claude (`claude-opus-5-5`) reviews the change for security and correctness, with a plain
    verdict: pass, concerns (shown, not blocking) or block (stops promotion);
  - draft release notes by Claude (`claude-sonnet-5-5`): technical, and for customers in en, nl and fr. The
    person sees them before confirming a promotion; the same notes go into the log;
  - a preview at `/dev/` or `/staging/` (that stage's code, production data) with a thin coloured banner
    (purple dev, orange staging) across the top of every page;
  - the result in `dev/build.json` or `staging/build.json` on main.
  Review and notes are written once per commit and reused while the stage stays at it.
  A stage that holds nothing new follows the stage above it (staging follows production, dev follows staging).
- **Promote** (`promote.yml`, input `from`): dev into staging, or staging into main. Refused unless every check
  passed for exactly the commit the person reviewed, and when the stage changed anything under `data/`. Reruns
  the offline tests on the merged result, pushes, records the step in `ops/releases.json`. A production
  release is tagged `release-N`; then the **live check** (`ops/live_check.py`) waits until the site serves the
  new page and opens it in a real browser. If it fails, production is rolled back to the previous release by
  itself (`by: "automatic check"`), and the result is kept as `live_check` on the release.
- **Roll back** (`rollback.yml`) puts the code of an earlier production release back. Data is never rolled
  back. It is itself recorded as a new release.

## Files (public, static, served by Pages from main)

`dev/build.json`, `staging/build.json`:

```json
{
  "stage": "dev", "next": "staging|production", "sha": "...", "short": "...", "built_at": "ISO 8601 UTC",
  "passed": true,
  "checks": {"pipeline": "passed|failed", "site": "...", "database": "...", "security": "...", "review": "..."},
  "run_url": "...", "base": "head of the next stage", "merge_base": "...",
  "commits": [{"sha", "short", "message", "author", "date"}], "files": [{"path", "status": "M|A|D"}],
  "review": null | {"verdict": "pass|concerns|block|not_run", "summary": "...", "findings": [{"severity", "file", "text"}], "model", "at"},
  "notes": null | {"technical": "markdown bullets", "customer": null | {"en", "nl", "fr"}, "model"}
}
```

`ops/releases.json`, newest first in each list:

```json
{"releases": [   // production
  {"id": "release-3", "number": 3, "kind": "promote|rollback", "stage": "production", "from": "staging",
   "to": "production", "sha": "main commit of the release", "source_sha": "staging commit promoted",
   "restores": "release-1 (rollback only)", "at": "ISO 8601 UTC", "by": "name", "note": "free text",
   "commits": [{"short", "message", "author"}], "notes": {...} | null, "run_url": "...",
   "live_check": {"status": "passed|failed", "at", "detail", "run_url"}}
 ],
 "staging": [    // dev -> staging, same fields, id "staging-N", stage "staging"
 ]}
```

`by` is a name only: these files are public while the repository is. `db/load.py` copies the log into the
table `release` (data thread); the file stays the record.

## Starting a promotion or rollback

`workflow_dispatch` on main: `promote.yml` with `from` (dev|staging), `sha`, `by`, `note`; `rollback.yml`
with `release`, `by`, `note`. Two ways:

1. **Interim, today:** `/release.html` on the public site, with a GitHub fine-grained token for this
   repository (permission *Actions: read and write*) kept in that browser only.
2. **Production:** the same page at `/staff/release/` on the app server (`server/release.py`). Single
   sign-on; actions need the permission `deploy` (superuser only); the server starts the workflow with a
   GitHub App (env `SX_GITHUB_APP_ID`, `SX_GITHUB_APP_KEY`, `SX_GITHUB_REPO`). `by` is the signed-in name.

## Credentials

- **Release app** (recommended, one-time setup): a GitHub App installed on this repository only, with
  *Contents*, *Workflows* and *Actions* read and write. Its id in the repository variable `RELEASE_APP_ID`,
  its private key in the secret `RELEASE_APP_KEY`. Then promotions may change workflow files and its pushes
  start the usual workflows. The app server uses the same app.
- Without it, the built-in `GITHUB_TOKEN` is used: promotions that change `.github/workflows/` are refused
  with a plain reason, and promote/rollback start the collection and the stage builds themselves.
- Claude credentials for the review and the notes: `ANTHROPIC_API_KEY` (already a secret), or on the EU route
  (`LLM_ROUTE=bedrock-eu`) `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`; see `pipeline/llm.py`. Without it the review cannot run and
  promotion stays blocked.

## Tests

```
python -m unittest discover -s ops -p "test_*.py"   # stages, promote, rollback, retries, refusals, review gate
python -m unittest server.test_release              # server routes (starlette, httpx, PyJWT[crypto])
python site/test_release.py                         # the page in three languages (Playwright)
```

## Addresses on the release page

Each stage card shows where that stage runs: the app server on Scaleway and the public site (GitHub Pages
and its `/dev/` and `/staging/` previews). The addresses live in one place, `ADDRESSES` at the top of
`release.js`; change them there (production moves to a sertius.be name later).
