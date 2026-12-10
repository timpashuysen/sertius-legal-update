# Spending page

`/staff/spending/` on the app server shows what each platform costs: this month so far, last month, the last
12 months, and a month-by-month table, per platform and in total in euros. Amounts are without VAT. Written for
someone without technical knowledge, in English, Dutch and French.

Only **superusers and admins** see it (permission `read_spending` in `server/roles.py`). The figures are never
written to the repository, to `ops-state` or to disk: the server reads them from each platform and keeps them in
memory. The page and its script hold no figures, so the page is not part of the public site at all.

| Platform | What it pays for | Billed figures from | Without a key |
|---|---|---|---|
| Claude API (Anthropic) | assessment, writing, grouping | not read: Anthropic's cost report needs an Admin API key, which can manage the whole organisation; it does not belong on a public-facing web server. Billed Claude figures come under AWS once the EU route is on | our own estimate: the Claude cost the pipeline counts per run (`costs.json` on `ops-state`, written by `ops/health.py`), at list price; the code review's calls are not in it |
| Amazon Web Services | Claude through the EU route (Bedrock), once switched on | Cost Explorer `GetCostAndUsage`, monthly, per service; Claude/Bedrock shown apart | "not connected" |
| Scaleway | hosting of dev, staging, production | closed months: invoices (`total_untaxed`); this month: running consumption | "not connected" |
| GitHub | code, Actions, Pages | billing usage report: `netAmount` is billed, `grossAmount` is shown as "what it would cost at list price" | "free plan": nothing is billed while the repository is public |
| Fixed costs | anything with a fixed monthly price | `fixed` in `server/billing.json` (name in three languages, currency, monthly, from, to) | |

Each platform is labelled **Billed**, **Our estimate**, **Not connected**, **Could not be read** (with the
reason: key refused, unreachable, unexpected answer) or **Fixed cost**. A platform that fails does not hide the
others. Totals in euros use the European Central Bank's reference rate of the day; without it there is no
euro total and each platform shows its own currency.

Figures are read again at most every 3 hours (`cache_minutes` in `server/billing.json`); "Read again now" works
once the figures are 15 minutes old. AWS charges 0.01 dollar per Cost Explorer request: one request per
reading, so at most about 2.50 dollars a month.

The Claude line shows the monthly limit of the operations page (`ops/monitor.json`, 150 dollars) with a bar.
Our Claude estimate counts every call, whichever route it took. In a month where AWS bills Claude (the EU
route), the estimate is still shown on its own line but left out of that month's total, so the same calls are
not counted twice; the line says so. A month that is partly direct and partly through AWS is therefore
slightly under-counted in the total.

No Anthropic key of any kind is on the web server. If Anthropic's billed figures are wanted later, read them
in a separate scheduled job that holds the Admin key and hands the server only the figures, or with a scoped
read-only analytics key if Anthropic offers one for Console organisations.

## Read-only access, per platform

All keys go in **Scaleway Secret Manager under `/sertius/production/`** (names = the variables below; the
server gets them as environment variables, see `ops/HOSTING.md`). Never in GitHub, never in this repository,
not on dev or staging.

| Variable | How to make it |
|---|---|
| `SX_SCW_BILLING_SECRET_KEY`, `SX_SCW_ORGANIZATION_ID` | Scaleway console > IAM: an application `billing-reader`, a policy giving it only the permission set **BillingReadOnly** on the organisation, then an API key for that application. |
| `SX_AWS_BILLING_KEY_ID`, `SX_AWS_BILLING_SECRET` | AWS IAM: a user `billing-reader` with one inline policy allowing only `ce:GetCostAndUsage` on `*`; an access key for it. Cost Explorer must be enabled once in the Billing console. |
| `SX_GITHUB_BILLING_TOKEN` | GitHub > Settings > Developer settings > Fine-grained tokens: account permission **Plan: read** only, no repository access. `SX_GITHUB_BILLING_USER` defaults to `timpashuysen`. |

The server needs outgoing access to api.scaleway.com, ce.us-east-1.amazonaws.com,
api.github.com, www.ecb.europa.eu and raw.githubusercontent.com.

## Files and tests

`server/billing.py` (readers, `python -m server.billing --demo`), `server/billing.json`, `server/spending.py`
(routes), `server/static/spending.html` and `spending.js`.

```
python -m unittest server.test_spending        # readers and routes, every platform mocked
python site/test_spending.py [--shots DIR]     # the page in three languages, in a real browser
```
