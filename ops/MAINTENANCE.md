# Software maintenance and security

Everything the app is built on is checked automatically. Nobody needs to open GitHub: the result is a
light with a general sentence on the public status page (`#status`, "Software and security"), in
`data/maintenance.json`, and as the "updates" signal on the operations page. None of these name packages,
findings or counts: the repository and site are public, and a list of open holes would only help an
attacker. The full report is kept with each run of the maintenance workflow as the artifact
`maintenance-detail` (30 days). Once the app server is hosted, the detail belongs on its staff pages.

## What runs

| What | Where | When |
|---|---|---|
| Update proposals for Python packages (`pipeline/`, `server/`), GitHub Actions and the server's base image | Dependabot, `.github/dependabot.yml` | packages daily, the rest weekly |
| Tests on every proposal and every pull request: pipeline, ops, site, database load, server, known vulnerabilities | `.github/workflows/pr-checks.yml` | on each pull request |
| Code scanning (CodeQL: Python, JavaScript, workflows; security-extended queries) | `.github/workflows/codeql.yml` | pushes to dev and staging, pull requests, weekly |
| The maintenance check | `.github/workflows/maintenance.yml` running `ops/maintenance.py` | 04:17 and 16:17 UTC, and after a release that changes dependencies |

The maintenance check looks at:

- **Python packages**, including everything they pull in: known vulnerabilities (OSV database, which
  includes GitHub's advisories) and newer versions on PyPI.
- **GitHub Actions** in the workflows: newer major versions.
- **Runtimes**: Python, Node.js, PostgreSQL and the server's base image, against their end-of-support
  dates (endoflife.date; a built-in table if that site cannot be reached).
- **The server image's operating system packages**: Trivy scan of the image built from `server/Dockerfile`.
- **Code scanning findings**: counts only. On a public repository the findings themselves are visible to
  the repository's maintainers alone, and the report must not leak them.
- **Update proposals**: see below.

## How updates reach production

```
Dependabot proposal ──▶ pull request to dev ──(pr-checks + CodeQL)──▶ maintenance check merges it into
     dev (minor and patch only) ──▶ dev build ──▶ release page: Promote ──▶ staging ──▶ Promote ──▶ main
```

- Minor and patch updates of Python packages and Actions are merged into **dev** automatically once
  every check on the proposal passed. They reach production only when someone promotes them on the
  release page, like any other change (dev → staging → production).
- Major updates of GitHub's own actions (`actions/...`, `github/...`) are merged into dev the same way
  (Tim's decision, 10 December 2026): their breaking changes concern self-hosted runners and proxies.
- **Other major updates and base image changes wait for a person.** They show as "updates wait for a decision".
- Proposals that change workflow files (Actions updates) can only be merged with the release app
  (`RELEASE_APP_ID` / `RELEASE_APP_KEY`, see ops/RELEASE.md). Without it they wait too.
- Dependabot *security* updates (which would go straight to main) are deliberately not switched on:
  the daily version updates cover them and keep the dev and staging route.

## Lights

- **Red**: a serious (high or critical) known vulnerability with a fix available; a runtime past its end
  of support; a serious code scanning finding; serious fixable vulnerabilities in the server image.
- **Amber**: other known vulnerabilities; updates waiting for a decision or with failed tests; a runtime
  ending within six months; a newer major version; minor code findings; part of the check could not run;
  no check for more than two days.
- **Green**: everything else. Outdated minor or patch versions stay green: they are on their way.

## Release gate

`python ops/maintenance.py --gate <checkout>` exits 1 when a pinned or installed package has a serious
known vulnerability with a fix. pr-checks runs it on every pull request; the dev and staging builds run it as
the check "security". If the vulnerability database cannot be reached it warns and does not block.

## Files

- `ops/maintenance.py`, `ops/test_maintenance.py` (offline tests)
- `pipeline/requirements.txt`: the pipeline's exact package versions, used by every workflow
- `data/maintenance.json`: the public summary (written by the workflow only): `summary.light`, `text` and
  `action` in en/nl/fr, `checked_at`, `waiting`, `merged`. The full report is the run artifact.
