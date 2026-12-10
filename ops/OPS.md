# Operations page and alerts

One page, `ops.html`, shows a traffic light per area, each with one plain line and, when it is not green, one
line on what to do. Every red light also sends an alert. Written for someone without technical knowledge.

| Light | Green | Amber | Red (alerts) |
|---|---|---|---|
| Website | all probes in `ops/monitor.json` answer | | a probe fails (alert after 2 checks in a row) |
| Collection runs | last run fine | one failed run, or no run for 4 h | 2 failed runs in a row, or no run for 8 h |
| Sources | all up to date | failed once, or quiet longer than usual | failing more than 12 h, index stalled, or blocked (one alert per source) |
| Claude costs | under 80 % of the limits | over 80 % | over 25 dollars a day or 150 a month |
| Releases | nothing waiting (blue: a passed release waits for you) | staging checks failed | the last release was rolled back by the automatic check |
| Updates and security | signal `updates` (or `data/maintenance.json`) | as the signal says | as the signal says |
| Backups | signal `backups` | as the signal says (amber until the backup thread's signal exists) | as the signal says |
| Keys and passwords | nothing expires within 30 days | a key expires or is due for replacement within 30 days (per key `warn_days`) | 14 days or less, or expired (one alert per key) |

Any signal older than 48 hours turns red ("the check itself has stopped"). The page itself warns when
`health.json` is older than 3 hours. Limits, probes and the known Staatsblad problem live in `ops/monitor.json`.

## How it runs

- `.github/workflows/monitor.yml` runs `ops/health.py` every 30 minutes, after every collection, release,
  rollback and staging build, and when the heartbeat starts it. It writes `health.json`, `costs.json` and
  `alerts.json` to the branch **`ops-state`** (a separate branch, so it never races the pipeline's data commits
  on main and never starts a Pages build).
- `ops.html` reads `https://raw.githubusercontent.com/<repo>/ops-state/health.json` (cached up to 5 minutes by
  GitHub). Under `/staff/` on the app server it reads `health.json` next to itself instead.
- On the app server the page is `/staff/ops/` (superuser and admin, permission `read_operations`). Its script
  `ops.js` and `health.json` come from `server/ops.py`; `health.json` is read from `SX_OPS_HEALTH` (a file path,
  or an https URL; default the ops-state branch) at most once a minute. The page's script is a separate file
  (`ops.js`) because the server allows no inline scripts.
- `costs.json` keeps the Claude API cost of each run (from `data/processing.json` and `data/ruling-groups.json`)
  until the database keeps run costs (table `pipeline_run`).

## Keys and passwords

`ops/keys.json` lists every key and secret: name, where it is stored, what it is for, who renews it, the expiry
date (`expires`), or for keys that do not expire a replacement date (`rotate_by`, or `created` plus
`rotate_every_days`), and the renewal steps in three languages. **Names, places and dates only, never a value or
a key id.** `status: planned` means not created yet (grey, no alerts): set the date when the key is made. After
renewing a key, update its date here through dev. The list is visible on the public page while the operations
page is public; it moves behind sign-in with the page (`/staff/ops/`).

## Signals from other jobs

Other jobs report a light with `ops/report_signal.py` (`--from-json FILE` or flags). A signal is
`{"id", "checked_at", "light": green|amber|red, "text": {en,nl,fr}, "action": {en,nl,fr}, "link", "facts"}`,
stored as `signals/<id>.json` on `ops-state`, or under `$OPS_SIGNAL_DIR/signals/` on a server. Known ids:
`updates` (software update thread), `backups` (database thread). Unknown ids appear as extra lights.

## Alerts

- **Now:** a GitHub issue labelled `alert` that mentions the owner (`alerts.notify_github`); GitHub mails them.
  A reminder comment after 7 days while still red; the issue closes itself with a "Solved" comment when the light
  turns back. **Issues are public while the repository is**: alert texts carry no secrets or customer data.
- **Later:** set secrets `SMTP_HOST`, `SMTP_PORT` (587 or 465), `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_TO` and the
  variable `ALERT_FROM`; alerts then go by email instead, with no code change.

## Tests

```
python -m unittest discover -s ops -p "test_*.py"   # lights, costs, alerts, signals (offline)
python site/test_ops.py [--shots DIR]               # the page in three languages and on a phone (Playwright)
python ops/health.py --state /tmp/st --offline --no-alerts   # the lights for the current data, no network
```
