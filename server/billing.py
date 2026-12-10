"""Spending per platform, per month and for the current month so far: the figures behind the staff page
/staff/spending/ (server/spending.py, server/static/spending.html). See ops/SPENDING.md.

Every platform is read from its own billing interface when a read-only credential is set, and is then marked
"billed". Without one, a figure is either our own estimate (Claude, from the cost the pipeline counts per run)
or the platform is shown as "not connected". Nothing here writes anywhere: the result is only returned, so the
figures exist only on the app server, behind sign-in, never in this public repository.

    python -m server.billing --demo      # prints the page data made from made-up figures (no network)
    python -m server.billing             # reads the real platforms with the credentials in the environment

Credentials (environment; on the app server from Scaleway Secret Manager, production only):

    SX_ANTHROPIC_ADMIN_KEY      Anthropic Admin API key; reads the cost report (Claude API, billed)
    SX_ANTHROPIC_WORKSPACE_ID   optional: count only this workspace (default: the whole organisation)
    SX_SCW_BILLING_SECRET_KEY   secret key of a Scaleway API key whose policy has only BillingReadOnly
    SX_SCW_ORGANIZATION_ID      the Scaleway organisation
    SX_AWS_BILLING_KEY_ID       access key of an IAM user that may only call ce:GetCostAndUsage
    SX_AWS_BILLING_SECRET       its secret
    SX_GITHUB_BILLING_TOKEN     fine-grained GitHub token, account permission "Plan: read" only
    SX_GITHUB_BILLING_USER      the GitHub account that pays (default timpashuysen)
    SX_OPS_COSTS                where the pipeline's own Claude cost per run is (costs.json of ops/health.py):
                                a file path, or a URL; default the ops-state branch of this repository
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(__file__).with_name("billing.json")
MONITOR = ROOT / "ops" / "monitor.json"      # the Claude cost limits of the operations page, when present
BXL = ZoneInfo("Europe/Brussels")
TIMEOUT = httpx.Timeout(20.0, connect=8.0)
UA = "sertius-spending/1"
COSTS_URL = "https://raw.githubusercontent.com/timpashuysen/sertius-legal-update/ops-state/costs.json"
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


class Failed(Exception):
    """A platform that could not be read. code: auth (credential refused), unreachable, answer (unexpected answer)."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


def months_back(today, n):
    """The n calendar months up to and including today's month, oldest first, as 'YYYY-MM'."""
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append("%04d-%02d" % (y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def month_start(ym):
    return dt.date(int(ym[:4]), int(ym[5:7]), 1)


def add(months, ym, amount):
    if ym in months:
        months[ym] = round(months[ym] + amount, 6)


def get(client, url, what, **kw):
    try:
        r = client.get(url, **kw)
    except httpx.HTTPError as e:
        raise Failed("unreachable", "%s: %s" % (what, type(e).__name__))
    return answer(r, what)


def answer(r, what):
    if r.status_code in (401, 403):
        raise Failed("auth", "%s refused the credential (%s)" % (what, r.status_code))
    if r.status_code >= 400:
        raise Failed("answer", "%s answered %s" % (what, r.status_code))
    try:
        return r.json()
    except ValueError:
        raise Failed("answer", "%s did not answer JSON" % what)


def platform(id, **kw):
    p = {"id": id, "state": "ok", "basis": None, "currency": "USD", "months": {}, "through": None, "error": None, "extra": {}}
    p.update(kw)
    return p


# ---------------------------------------------------------------- Claude API (Anthropic)

def claude(env, client, window, now, costs_reader):
    """Billed figures from Anthropic's cost report when an Admin API key is set; otherwise the estimate the
    pipeline keeps per run (only the collection runs: the release review's Claude calls are not counted)."""
    key = env.get("SX_ANTHROPIC_ADMIN_KEY")
    months = {m: 0.0 for m in window}
    if key:
        ws = env.get("SX_ANTHROPIC_WORKSPACE_ID") or None
        start = month_start(window[0])
        end = now.astimezone(dt.timezone.utc).date()            # the report is daily, up to the last UTC midnight
        params = {"starting_at": start.isoformat() + "T00:00:00Z", "ending_at": end.isoformat() + "T00:00:00Z",
                  "bucket_width": "1d", "limit": 31}
        if ws:
            params["group_by[]"] = "workspace_id"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "User-Agent": UA}
        through = None
        for _ in range(40):                                     # 12 months of days is 12 pages
            j = get(client, "https://api.anthropic.com/v1/organizations/cost_report", "Anthropic", params=params, headers=headers)
            for b in j.get("data") or []:
                ym = str(b.get("starting_at", ""))[:7]
                for r in b.get("results") or []:
                    if ws and r.get("workspace_id") != ws:
                        continue
                    add(months, ym, float(r.get("amount") or 0) / 100.0)   # cents, as a decimal string
                through = max(through or "", str(b.get("ending_at") or ""))
            if not j.get("has_more") or not j.get("next_page"):
                break
            params = dict(params, page=j["next_page"])
        return platform("claude", basis="billed", months=months, through=through or None,
                        extra={"workspace": bool(ws)})
    runs = costs_reader()
    if runs is None:
        return platform("claude", state="not_connected", basis="estimated", months=months)
    first = None
    for r in runs.values():
        try:
            at = dt.datetime.fromisoformat(str(r["at"]).replace("Z", "+00:00")).astimezone(BXL)
        except (KeyError, ValueError):
            continue
        add(months, "%04d-%02d" % (at.year, at.month), float(r.get("usd") or 0))
        first = min(first or at, at)
    return platform("claude", basis="estimated", months=months, through=now.isoformat(),
                    extra={"since": first.date().isoformat() if first else None})


def costs_reader(env, client):
    """Returns the per-run costs from costs.json (ops/health.py), or None when there are none yet."""
    def read():
        src = env.get("SX_OPS_COSTS") or COSTS_URL
        try:
            if src.startswith("https://"):
                r = client.get(src, headers={"User-Agent": UA})
                if r.status_code != 200:
                    return None
                j = r.json()
            else:
                j = json.loads(Path(src).read_text())
        except (OSError, ValueError, httpx.HTTPError):
            return None
        runs = (j or {}).get("runs")
        return runs if isinstance(runs, dict) else None
    return read


# ---------------------------------------------------------------- Scaleway (hosting)

def money(m):
    """Scaleway Money: units + nanos."""
    if not isinstance(m, dict):
        return 0.0, None
    return float(m.get("units") or 0) + float(m.get("nanos") or 0) / 1e9, m.get("currency_code")


def scaleway(env, client, window, now):
    key, org = env.get("SX_SCW_BILLING_SECRET_KEY"), env.get("SX_SCW_ORGANIZATION_ID")
    months = {m: 0.0 for m in window}
    if not (key and org):
        return platform("scaleway", state="not_connected", currency="EUR", months=months)
    h = {"X-Auth-Token": key, "User-Agent": UA}
    base = "https://api.scaleway.com/billing/v2beta1"
    cur = window[-1]
    cur_ccy = "EUR"
    # closed months: the invoices, without VAT
    page, invoiced = 1, set()
    while page < 20:
        j = get(client, base + "/invoices", "Scaleway", headers=h, params={
            "organization_id": org, "billing_period_start_after": month_start(window[0]).isoformat() + "T00:00:00Z",
            "invoice_type": "periodic", "page": page, "page_size": 100})
        items = j.get("invoices") or []
        for inv in items:
            ym = str(inv.get("billing_period") or inv.get("start_date") or "")[:7]
            if ym == cur:
                continue
            v, c = money(inv.get("total_untaxed"))
            add(months, ym, v)
            invoiced.add(ym)
            cur_ccy = c or cur_ccy
        if len(items) < 100:
            break
        page += 1
    # this month so far: the running consumption
    page, total = 1, 0.0
    while page < 20:
        j = get(client, base + "/consumptions", "Scaleway", headers=h,
                params={"organization_id": org, "billing_period": cur, "page": page, "page_size": 100})
        items = j.get("consumptions") or []
        for c in items:
            v, ccy = money(c.get("value"))
            total += v
            cur_ccy = ccy or cur_ccy
        if len(items) < 100:
            break
        page += 1
    months[cur] = round(total, 6)
    return platform("scaleway", basis="billed", currency=cur_ccy, months=months, through=now.isoformat(),
                    extra={"invoiced": sorted(invoiced)})


# ---------------------------------------------------------------- AWS (Claude via Bedrock, EU route)

def sigv4(method, host, region, service, body, key_id, secret, target, now):
    """Signature Version 4 headers for one JSON request to an AWS API (no SDK needed for a single call)."""
    amz = now.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    day = amz[:8]
    ctype = "application/x-amz-json-1.1"
    payload = hashlib.sha256(body).hexdigest()
    canon_h = "content-type:%s\nhost:%s\nx-amz-date:%s\nx-amz-target:%s\n" % (ctype, host, amz, target)
    signed = "content-type;host;x-amz-date;x-amz-target"
    canon = "\n".join([method, "/", "", canon_h, signed, payload])
    scope = "%s/%s/%s/aws4_request" % (day, region, service)
    sts = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canon.encode()).hexdigest()])

    def hm(k, m):
        return hmac.new(k, m.encode(), hashlib.sha256).digest()
    k = hm(hm(hm(hm(("AWS4" + secret).encode(), day), region), service), "aws4_request")
    sig = hmac.new(k, sts.encode(), hashlib.sha256).hexdigest()
    return {"Content-Type": ctype, "X-Amz-Date": amz, "X-Amz-Target": target, "User-Agent": UA,
            "Authorization": "AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s" % (key_id, scope, signed, sig)}


def aws(env, client, window, now):
    """One Cost Explorer request per refresh (AWS charges 0.01 dollar per request): monthly cost per service."""
    kid, sec = env.get("SX_AWS_BILLING_KEY_ID"), env.get("SX_AWS_BILLING_SECRET")
    months = {m: 0.0 for m in window}
    if not (kid and sec):
        return platform("aws", state="not_connected", months=months)
    today = now.astimezone(dt.timezone.utc).date()
    body = json.dumps({"TimePeriod": {"Start": month_start(window[0]).isoformat(), "End": (today + dt.timedelta(days=1)).isoformat()},
                       "Granularity": "MONTHLY", "Metrics": ["UnblendedCost"],
                       "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}]}).encode()
    host = "ce.us-east-1.amazonaws.com"   # Cost Explorer has one endpoint, whatever region the services run in
    headers = sigv4("POST", host, "us-east-1", "ce", body, kid, sec, "AWSInsightsIndexService.GetCostAndUsage", now)
    try:
        r = client.post("https://%s/" % host, content=body, headers=headers)
    except httpx.HTTPError as e:
        raise Failed("unreachable", "AWS: %s" % type(e).__name__)
    if r.status_code == 400 and re.search(r"AccessDenied|UnrecognizedClient|InvalidSignature|SignatureDoesNotMatch", r.text):
        raise Failed("auth", "AWS refused the credential")
    j = answer(r, "AWS")
    ccy, bedrock = "USD", {}
    for res in j.get("ResultsByTime") or []:
        ym = str((res.get("TimePeriod") or {}).get("Start", ""))[:7]
        for g in res.get("Groups") or []:
            m = (g.get("Metrics") or {}).get("UnblendedCost") or {}
            v = float(m.get("Amount") or 0)
            ccy = m.get("Unit") or ccy
            add(months, ym, v)
            name = " ".join(g.get("Keys") or [])
            if "Bedrock" in name or "Claude" in name or "Anthropic" in name:
                bedrock[ym] = round(bedrock.get(ym, 0.0) + v, 6)
        if not res.get("Groups"):
            m = (res.get("Total") or {}).get("UnblendedCost") or {}
            add(months, ym, float(m.get("Amount") or 0))
    return platform("aws", basis="billed", currency=ccy, months=months, through=now.isoformat(),
                    extra={"claude": {k: v for k, v in bedrock.items() if k in months}})


# ---------------------------------------------------------------- GitHub

def github(env, client, window, now):
    """The repository is public, so GitHub bills nothing for it. With a token the page also shows what the
    same use would cost at list price ("value"), which is what going private would roughly cost."""
    token = env.get("SX_GITHUB_BILLING_TOKEN")
    user = env.get("SX_GITHUB_BILLING_USER") or "timpashuysen"
    months = {m: 0.0 for m in window}
    if not token:
        return platform("github", state="not_connected", basis="plan", months=months)
    gross = {m: 0.0 for m in window}
    minutes = {m: 0.0 for m in window}
    h = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
         "X-GitHub-Api-Version": "2022-11-28", "User-Agent": UA}
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user):
        raise Failed("answer", "GitHub user name is not valid")
    for year in sorted({m[:4] for m in window}):
        j = get(client, "https://api.github.com/users/%s/settings/billing/usage" % user, "GitHub", headers=h, params={"year": year})
        for it in j.get("usageItems") or []:
            ym = str(it.get("date") or "")[:7]
            add(months, ym, float(it.get("netAmount") or 0))
            add(gross, ym, float(it.get("grossAmount") or 0))
            if str(it.get("product", "")).lower() == "actions" and str(it.get("unitType", "")).lower() == "minutes":
                add(minutes, ym, float(it.get("quantity") or 0))
    return platform("github", basis="billed", months=months, through=now.isoformat(),
                    extra={"value": gross, "minutes": minutes})


# ---------------------------------------------------------------- fixed costs and exchange rate

def fixed(cfg, window):
    out = []
    for f in cfg.get("fixed") or []:
        months = {}
        for m in window:
            if m >= f.get("from", "0000-00") and (not f.get("to") or m <= f["to"]):
                months[m] = float(f.get("monthly") or 0)
            else:
                months[m] = 0.0
        out.append(platform("fixed:" + f["id"], basis="fixed", currency=f.get("currency", "EUR"), months=months,
                            extra={"name": f.get("name") or {}}))
    return out


def ecb_rates(client):
    """Euro reference rates of the European Central Bank: {"date": "YYYY-MM-DD", "USD": 1.05, ...} (1 EUR = x)."""
    try:
        r = client.get(ECB_URL, headers={"User-Agent": UA})
        if r.status_code != 200:
            return None
    except httpx.HTTPError:
        return None
    t = r.text
    day = re.search(r"time=['\"](\d{4}-\d{2}-\d{2})['\"]", t)
    rates = {c: float(v) for c, v in re.findall(r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([0-9.]+)['\"]", t)}
    if not day or "USD" not in rates:
        return None
    rates["date"] = day.group(1)
    return rates


def to_eur(amount, ccy, fx):
    if ccy == "EUR":
        return amount
    if fx and ccy in fx and fx[ccy]:
        return amount / fx[ccy]
    return None


# ---------------------------------------------------------------- the whole picture

def load_config():
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    try:
        cfg["claude_limit_usd"] = json.loads(MONITOR.read_text()).get("cost_limit_usd") or cfg.get("claude_limit_usd")
    except (OSError, ValueError):
        pass
    return cfg


def collect(env=None, cfg=None, now=None, transport=None, log=None):
    """Reads every platform (in parallel, each on its own) and returns the page data. A platform that fails
    shows as an error on the page; the others still show."""
    env = os.environ if env is None else env
    cfg = load_config() if cfg is None else cfg
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(BXL).date()
    window = months_back(today, int(cfg.get("months", 12)))
    with httpx.Client(timeout=TIMEOUT, transport=transport, follow_redirects=False) as client:
        jobs = {
            "claude": lambda: claude(env, client, window, now, costs_reader(env, client)),
            "aws": lambda: aws(env, client, window, now),
            "scaleway": lambda: scaleway(env, client, window, now),
            "github": lambda: github(env, client, window, now),
        }
        currency = {"claude": "USD", "aws": "USD", "scaleway": "EUR", "github": "USD"}
        results = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            futs = {pool.submit(fn): k for k, fn in jobs.items()}
            fx_fut = pool.submit(ecb_rates, client)
            for f in concurrent.futures.as_completed(futs):
                k = futs[f]
                try:
                    results[k] = f.result()
                except Failed as e:
                    if log:
                        log("spending: %s: %s" % (k, e.detail or e.code))
                    results[k] = platform(k, state="error", currency=currency[k], months={m: 0.0 for m in window}, error=e.code)
                except Exception as e:  # a bug in one reader must not take the page down
                    if log:
                        log("spending: %s: %s" % (k, type(e).__name__))
                    results[k] = platform(k, state="error", currency=currency[k], months={m: 0.0 for m in window}, error="answer")
            fx = fx_fut.result()
    plats = [results[k] for k in cfg.get("order", ["claude", "aws", "scaleway", "github"]) if k in results] + fixed(cfg, window)
    return summarise(plats, window, fx, now, cfg)


def summarise(plats, window, fx, now, cfg):
    totals, complete = {}, True
    for m in window:
        s = 0.0
        for p in plats:
            if p["state"] != "ok":
                continue
            e = to_eur(p["months"].get(m, 0.0), p["currency"], fx)
            if e is None:
                complete = False
                continue
            s += e
        totals[m] = round(s, 2)
    for p in plats:
        p["months"] = {k: round(v, 2) for k, v in p["months"].items()}
        for k in ("value", "minutes", "claude"):
            if isinstance(p["extra"].get(k), dict):
                p["extra"][k] = {m: round(v, 2) for m, v in p["extra"][k].items()}
    today = now.astimezone(BXL).date()
    return {
        "generated_at": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "month": window[-1], "day": today.day, "months": window,
        "platforms": plats,
        "fx": {"date": fx["date"], "usd_per_eur": fx["USD"]} if fx else None,
        "totals_eur": totals if fx or all(p["currency"] == "EUR" for p in plats if p["state"] == "ok") else None,
        "totals_complete": complete,
        "connected": sum(1 for p in plats if p["state"] == "ok" and p["basis"] in ("billed", "fixed")),
        "claude_limit_usd": cfg.get("claude_limit_usd"),
    }


# ---------------------------------------------------------------- demo data (tests, screenshots)

def demo(now=None):
    """Made-up figures in the shape collect() returns, for the page test and screenshots."""
    now = now or dt.datetime.now(dt.timezone.utc)
    window = months_back(now.astimezone(BXL).date(), 12)
    def series(vals):
        vals = list(vals)[-len(window):]
        vals = [0.0] * (len(window) - len(vals)) + vals
        return dict(zip(window, vals))
    plats = [
        platform("claude", basis="billed", months=series([0, 0, 0, 0, 0, 0, 0, 0, 3.10, 41.85, 62.40, 18.72]),
                 through=now.isoformat(), extra={"workspace": True}),
        platform("aws", basis="billed", months=series([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4.18]), through=now.isoformat(),
                 extra={"claude": series([0] * 11 + [3.95])}),
        platform("scaleway", basis="billed", currency="EUR", months=series([0] * 11 + [11.36]), through=now.isoformat(),
                 extra={"invoiced": []}),
        platform("github", basis="billed", months=series([0] * 12), through=now.isoformat(),
                 extra={"value": series([0, 0, 0, 0, 0, 0, 0, 0, 0, 188.4, 331.2, 112.5]),
                        "minutes": series([0, 0, 0, 0, 0, 0, 0, 0, 0, 31400, 55200, 18750])}),
    ]
    fx = {"date": now.date().isoformat(), "USD": 1.0812}
    return summarise(plats, window, fx, now, load_config())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--demo", action="store_true", help="made-up figures, no network")
    a = ap.parse_args(argv)
    out = demo() if a.demo else collect(log=lambda s: print(s, file=__import__("sys").stderr))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
