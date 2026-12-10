"""Operations checks: one traffic light per area, each with a plain line and, when not green, what to do.

    python ops/health.py --state DIR [--root .] [--offline] [--no-alerts]

Reads the production files in --root (data/status.json, data/processing.json, data/ruling-groups.json,
staging/build.json, ops/releases.json, data/maintenance.json), the signals other jobs write in DIR/signals/
(see ops/report_signal.py), checks the live site, and asks GitHub for the latest collection runs. Writes:

- DIR/health.json   what ops.html shows: {"checked_at", "overall", "lights": [...]}
- DIR/costs.json    Claude API cost per collection run, for the cost light (until the database keeps it)
- DIR/alerts.json   which red lights have been alerted, so each problem mails once, a reminder weekly, and once
                    more when it is solved

Lights are green, amber, red, blue (waiting for you, not a problem) or grey (not set up yet). Every red light
sends an alert: a GitHub issue that mentions the owner (GitHub mails them; the issue closes itself when the light
turns back), or an email when SMTP is configured (env SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD,
ALERT_FROM, ALERT_TO). Settings: ops/monitor.json. Texts are public while the repository is: no secrets in them.
"""
import argparse, json, os, pathlib, smtplib, ssl, sys, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from zoneinfo import ZoneInfo

BXL = ZoneInfo("Europe/Brussels")
LANGS = ("en", "nl", "fr")
ORDER = ("site", "run", "sources", "costs", "release", "updates", "backups", "keys")
RANK = {"red": 4, "amber": 3, "blue": 2, "grey": 1, "green": 0}
UA = "sertius-monitor"

# ---- texts, three languages. {x} are filled in. Plain words: the reader is not technical.
T = {
 "title": {
  "site": {"en": "Website", "nl": "Website", "fr": "Site web"},
  "run": {"en": "Collection runs", "nl": "Verzamelrondes", "fr": "Collectes"},
  "sources": {"en": "Sources", "nl": "Bronnen", "fr": "Sources"},
  "costs": {"en": "Claude costs", "nl": "Claude-kosten", "fr": "Coûts Claude"},
  "release": {"en": "Releases", "nl": "Releases", "fr": "Mises en production"},
  "updates": {"en": "Software updates and security", "nl": "Software-updates en beveiliging", "fr": "Mises à jour et sécurité"},
  "backups": {"en": "Backups", "nl": "Back-ups", "fr": "Sauvegardes"},
  "keys": {"en": "Keys and passwords", "nl": "Sleutels en wachtwoorden", "fr": "Clés et mots de passe"},
 },
 "k_ok": {"en": "{n} keys in use. Next to renew: {name} on {d}.", "nl": "{n} sleutels in gebruik. Eerstvolgende vernieuwing: {name} op {d}.", "fr": "{n} clés utilisées. Prochain renouvellement : {name} le {d}."},
 "k_ok_none": {"en": "{n} keys in use; none of them expires.", "nl": "{n} sleutels in gebruik; geen enkele vervalt.", "fr": "{n} clés utilisées ; aucune n'expire."},
 "k_one": {"en": "{name}: expires on {d}.", "nl": "{name}: vervalt op {d}.", "fr": "{name} : expire le {d}."},
 "k_rot": {"en": "{name}: replace by {d}.", "nl": "{name}: vervangen tegen {d}.", "fr": "{name} : à remplacer d'ici le {d}."},
 "k_never": {"en": "{name}: does not expire.", "nl": "{name}: vervalt niet.", "fr": "{name} : n'expire pas."},
 "k_planned": {"en": "{name}: not created yet.", "nl": "{name}: nog niet aangemaakt.", "fr": "{name} : pas encore créée."},
 "k_soon": {"en": "{name} expires in {n} days, on {d}.", "nl": "{name} vervalt over {n} dagen, op {d}.", "fr": "{name} expire dans {n} jours, le {d}."},
 "k_gone": {"en": "{name} expired on {d}: what depends on it no longer works.", "nl": "{name} is vervallen op {d}: wat ervan afhangt, werkt niet meer.", "fr": "{name} a expiré le {d} : ce qui en dépend ne fonctionne plus."},
 "k_due": {"en": "{name} should be replaced by {d} ({n} days).", "nl": "{name} moet vervangen worden tegen {d} ({n} dagen).", "fr": "{name} doit être remplacée d'ici le {d} ({n} jours)."},
 "k_many": {"en": "{n} keys need renewing soon: {names}.", "nl": "{n} sleutels moeten binnenkort vernieuwd worden: {names}.", "fr": "{n} clés doivent bientôt être renouvelées : {names}."},
 "k_renew": {"en": "Renew this key, then update its date in ops/keys.json.", "nl": "Vernieuw deze sleutel en pas daarna de datum aan in ops/keys.json.", "fr": "Renouvelez cette clé, puis mettez à jour sa date dans ops/keys.json."},
 "k_many_do": {"en": "Open the list below; each key says how to renew it.", "nl": "Open de lijst hieronder; bij elke sleutel staat hoe u hem vernieuwt.", "fr": "Ouvrez la liste ci-dessous ; chaque clé indique comment la renouveler."},
 "site_ok": {"en": "The site answers normally.", "nl": "De site antwoordt normaal.", "fr": "Le site répond normalement."},
 "site_bad": {"en": "The site does not answer properly: {what}.", "nl": "De site antwoordt niet goed: {what}.", "fr": "Le site ne répond pas correctement : {what}."},
 "site_do": {"en": "Usually GitHub recovers within the hour. If it stays red, check githubstatus.com and ask for a fix.",
             "nl": "Meestal herstelt GitHub zich binnen het uur. Blijft het rood, kijk op githubstatus.com en vraag een herstelling.",
             "fr": "En général GitHub se rétablit dans l'heure. Si cela reste rouge, consultez githubstatus.com et demandez une correction."},
 "run_ok": {"en": "Last run {when}, finished without errors.", "nl": "Laatste ronde {when}, zonder fouten afgerond.", "fr": "Dernière collecte {when}, terminée sans erreur."},
 "run_late": {"en": "No collection run for {n} hours (last one {when}).", "nl": "Geen verzamelronde sinds {n} uur (laatste {when}).", "fr": "Aucune collecte depuis {n} heures (dernière {when})."},
 "run_late_do": {"en": "The automatic timer may have stopped. Ask for the collection to be restarted.",
                 "nl": "De automatische timer is misschien gestopt. Vraag om de verzameling opnieuw te starten.",
                 "fr": "Le minuteur automatique s'est peut-être arrêté. Demandez de relancer la collecte."},
 "run_fail1": {"en": "The last run failed ({when}). The next run usually recovers by itself.", "nl": "De laatste ronde is mislukt ({when}). De volgende herstelt dat meestal vanzelf.", "fr": "La dernière collecte a échoué ({when}). La suivante corrige généralement d'elle-même."},
 "run_fail1_do": {"en": "Nothing to do unless it turns red.", "nl": "Niets te doen, tenzij het rood wordt.", "fr": "Rien à faire, sauf si cela passe au rouge."},
 "run_failn": {"en": "The last {n} runs failed (latest {when}).", "nl": "De laatste {n} rondes zijn mislukt (laatste {when}).", "fr": "Les {n} dernières collectes ont échoué (dernière {when})."},
 "run_failn_do": {"en": "Ask for a fix; the link opens the failed run with the error.", "nl": "Vraag een herstelling; de link opent de mislukte ronde met de fout.", "fr": "Demandez une correction ; le lien ouvre la collecte en échec avec l'erreur."},
 "src_ok": {"en": "All {n} sources are up to date.", "nl": "Alle {n} bronnen zijn bijgewerkt.", "fr": "Les {n} sources sont à jour."},
 "src_some": {"en": "{n} of {t} sources need attention: {names}.", "nl": "{n} van {t} bronnen vragen aandacht: {names}.", "fr": "{n} sources sur {t} demandent attention : {names}."},
 "src_do_red": {"en": "A source that stays silent needs a fix or a new route. The status page shows the details per source.",
                "nl": "Een bron die stil blijft, heeft een herstelling of een nieuwe weg nodig. De statuspagina toont de details per bron.",
                "fr": "Une source qui reste muette demande une correction ou une nouvelle voie. La page d'état donne le détail par source."},
 "src_do_amber": {"en": "Nothing to do yet: these usually recover. It turns red if they do not.", "nl": "Nog niets te doen: dit herstelt meestal. Het wordt rood als dat niet gebeurt.", "fr": "Rien à faire pour l'instant : cela se rétablit en général. Cela passe au rouge sinon."},
 "s_fail": {"en": "{name}: failing since {since} ({n} runs in a row).", "nl": "{name}: mislukt sinds {since} ({n} rondes na elkaar).", "fr": "{name} : en échec depuis le {since} ({n} collectes de suite)."},
 "s_fail1": {"en": "{name}: failed in the last run; tried again on the next.", "nl": "{name}: mislukt in de laatste ronde; wordt opnieuw geprobeerd.", "fr": "{name} : échec lors de la dernière collecte ; nouvel essai à la suivante."},
 "s_stalled": {"en": "{name}: the index we read has published nothing since {since}.", "nl": "{name}: de index die we lezen publiceerde niets sinds {since}.", "fr": "{name} : l'index que nous lisons n'a rien publié depuis le {since}."},
 "s_blocked": {"en": "{name}: the site refused our download.", "nl": "{name}: de site weigerde onze download.", "fr": "{name} : le site a refusé notre téléchargement."},
 "s_quiet": {"en": "{name}: nothing new since {since}, longer than usual.", "nl": "{name}: niets nieuws sinds {since}, langer dan gewoonlijk.", "fr": "{name} : rien de nouveau depuis le {since}, plus longtemps que d'habitude."},
 "s_ok": {"en": "{name}: up to date, newest publication {since}.", "nl": "{name}: bijgewerkt, recentste publicatie {since}.", "fr": "{name} : à jour, publication la plus récente le {since}."},
 "cost_ok": {"en": "Today {d} dollars, this month {m} dollars. Limits: {ld} a day, {lm} a month.",
             "nl": "Vandaag {d} dollar, deze maand {m} dollar. Grenzen: {ld} per dag, {lm} per maand.",
             "fr": "Aujourd'hui {d} dollars, ce mois-ci {m} dollars. Limites : {ld} par jour, {lm} par mois."},
 "cost_near_do": {"en": "Nothing to do yet; it turns red when a limit is passed.", "nl": "Nog niets te doen; het wordt rood als een grens overschreden wordt.", "fr": "Rien à faire pour l'instant ; cela passe au rouge si une limite est dépassée."},
 "cost_over_do": {"en": "If you did not expect this (for example a planned re-reading of all rulings), ask why. Each run stays capped at 13 dollars.",
                  "nl": "Had u dit niet verwacht (bijvoorbeeld een geplande herlezing van alle uitspraken), vraag dan waarom. Elke ronde blijft begrensd op 13 dollar.",
                  "fr": "Si vous ne vous y attendiez pas (par exemple une relecture prévue de toutes les décisions), demandez pourquoi. Chaque collecte reste plafonnée à 13 dollars."},
 "rel_ok": {"en": "Production runs release {n}, put live {when}. Nothing is waiting.", "nl": "Productie draait versie {n}, live gezet {when}. Er wacht niets.", "fr": "La production tourne sur la version {n}, mise en ligne {when}. Rien n'attend."},
 "rel_none": {"en": "No release recorded yet. Nothing is waiting.", "nl": "Nog geen versie vastgelegd. Er wacht niets.", "fr": "Aucune version enregistrée. Rien n'attend."},
 "rel_wait": {"en": "{c} ready on staging, all checks passed.", "nl": "{c} klaar op staging, alle controles geslaagd.", "fr": "{c} prêt(s) sur staging, tous les contrôles réussis."},
 "rel_wait_do": {"en": "Look at the preview and put it live on the release page when you agree.", "nl": "Bekijk de voorvertoning en zet het live op de releasepagina als u akkoord gaat.", "fr": "Regardez l'aperçu et mettez en ligne depuis la page des versions si vous êtes d'accord."},
 "rel_fail": {"en": "The newest change on staging failed its checks, so it cannot go live. Production is not affected.", "nl": "De nieuwste wijziging op staging slaagde niet voor de controles en kan dus niet live. Productie is niet geraakt.", "fr": "Le dernier changement sur staging a échoué aux contrôles et ne peut pas être mis en ligne. La production n'est pas touchée."},
 "rel_fail_do": {"en": "Ask for the change to be fixed.", "nl": "Vraag dat de wijziging hersteld wordt.", "fr": "Demandez que le changement soit corrigé."},
 "rel_auto": {"en": "Release {n} was taken back automatically ({when}) because the check after going live failed. Production runs {r} again.",
              "nl": "Versie {n} werd automatisch teruggedraaid ({when}) omdat de controle na het live zetten mislukte. Productie draait opnieuw {r}.",
              "fr": "La version {n} a été retirée automatiquement ({when}) car le contrôle après la mise en ligne a échoué. La production tourne de nouveau sur {r}."},
 "rel_auto_do": {"en": "Ask for the change to be fixed before it is put live again.", "nl": "Vraag dat de wijziging hersteld wordt voor ze opnieuw live gaat.", "fr": "Demandez que le changement soit corrigé avant une nouvelle mise en ligne."},
 "one_change": {"en": "1 change", "nl": "1 wijziging", "fr": "1 changement"},
 "n_changes": {"en": "{n} changes", "nl": "{n} wijzigingen", "fr": "{n} changements"},
 "upd_counts": {"en": "{v} known vulnerabilities, {w} updates waiting.", "nl": "{v} bekende kwetsbaarheden, {w} updates wachten.", "fr": "{v} vulnérabilités connues, {w} mises à jour en attente."},
 "upd_do": {"en": "Look at the software and security section of the status page and ask for the updates to be applied.", "nl": "Bekijk het deel software en beveiliging op de statuspagina en vraag om de updates toe te passen.", "fr": "Consultez la partie logiciels et sécurité de la page d'état et demandez d'appliquer les mises à jour."},
 "notyet": {"en": "Not checked yet: this check is being set up.", "nl": "Nog niet gecontroleerd: deze controle wordt opgezet.", "fr": "Pas encore vérifié : ce contrôle est en cours de mise en place."},
 "bk_none": {"en": "The database is copied with every run and kept 90 days, but there is no daily backup with a restore test yet.",
             "nl": "De databank wordt bij elke ronde gekopieerd en 90 dagen bewaard, maar er is nog geen dagelijkse back-up met hersteltest.",
             "fr": "La base de données est copiée à chaque collecte et gardée 90 jours, mais il n'y a pas encore de sauvegarde quotidienne avec test de restauration."},
 "bk_none_do": {"en": "Nothing to do: the backup with a monthly restore test is being set up.", "nl": "Niets te doen: de back-up met maandelijkse hersteltest wordt opgezet.", "fr": "Rien à faire : la sauvegarde avec test de restauration mensuel est en cours de mise en place."},
 "stale": {"en": "Not checked since {when}: the check itself has stopped.", "nl": "Niet gecontroleerd sinds {when}: de controle zelf is gestopt.", "fr": "Pas vérifié depuis {when} : le contrôle lui-même s'est arrêté."},
 "stale_do": {"en": "Ask for this check to be restarted.", "nl": "Vraag om deze controle opnieuw te starten.", "fr": "Demandez de relancer ce contrôle."},
}

SNAME = {"eurlex": "EUR-Lex", "staatsblad": {"en": "Belgisch Staatsblad", "nl": "Belgisch Staatsblad", "fr": "Moniteur belge"},
         "gwh": {"en": "Constitutional Court", "nl": "Grondwettelijk Hof", "fr": "Cour constitutionnelle"},
         "rvs": {"en": "Council of State", "nl": "Raad van State", "fr": "Conseil d'État"},
         "cass": {"en": "Court of Cassation", "nl": "Hof van Cassatie", "fr": "Cour de cassation"},
         "codex": "Vlaamse Codex", "rvvb": "Raad voor Vergunningsbetwistingen", "wallex": "Wallex",
         "council": {"en": "Council of the EU", "nl": "Raad van de EU", "fr": "Conseil de l'UE"}}
SOURCES = ("eurlex", "staatsblad", "gwh", "rvs", "cass", "codex", "rvvb", "wallex", "council")


def sname(k, lang):
    n = SNAME.get(k, k)
    return n[lang] if isinstance(n, dict) else n


def tr(key, **kw):
    return {l: T[key][l].format(**{k: (v[l] if isinstance(v, dict) else v) for k, v in kw.items()}) for l in LANGS}


def parse(ts):
    if not ts:
        return None
    ts = str(ts)
    if len(ts) == 10:
        ts += "T00:00:00+00:00"
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def dmy(d):
    d = parse(d) if not isinstance(d, datetime) else d
    if len(str(d)) > 10 and d.tzinfo:
        d = d.astimezone(BXL)
    return "%d/%d/%s" % (d.day, d.month, str(d.year)[2:])


def when(ts):
    d = parse(ts).astimezone(BXL)
    return dmy(d) + " " + d.strftime("%H:%M")


def light(id, color, text, action=None, link=None, **extra):
    x = {"id": id, "light": color, "title": T["title"][id], "text": text}
    if action:
        x["action"] = action
    if link:
        x["link"] = link
    x.update(extra)
    return x


def read_json(p):
    try:
        return json.loads(pathlib.Path(p).read_text())
    except (OSError, ValueError):
        return None


# ---- each light. ctx: dict with the loaded files and network results; now: aware datetime.

def light_site(ctx, cfg, now):
    bad = [p for p in ctx.get("probes", []) if not p["ok"]]
    if not ctx.get("probes"):
        return light("site", "grey", T["notyet"])
    if not bad:
        return light("site", "green", T["site_ok"])
    what = "; ".join("%s (%s)" % (p["path"] or "/", p["why"]) for p in bad)
    return light("site", "red", tr("site_bad", what=what), T["site_do"], cfg["site_url"])


def light_run(ctx, cfg, now):
    st = ctx.get("status") or {}
    runs = [r for r in (ctx.get("runs") or []) if r.get("status") == "completed" and r.get("conclusion") != "cancelled"]
    ran = parse(st.get("ran"))
    if runs:
        last_end = parse(runs[0].get("updated_at"))
        ran = max(ran, last_end) if ran else last_end
    if not ran:
        return light("run", "grey", T["notyet"])
    hrs = (now - ran).total_seconds() / 3600
    fails = 0
    for r in runs:
        if r.get("conclusion") == "success":
            break
        fails += 1
    late = cfg["run_late_hours"]
    if fails >= cfg["run_failures_red"]:
        return light("run", "red", tr("run_failn", n=fails, when=when(runs[0]["updated_at"])), T["run_failn_do"], runs[0].get("html_url"))
    if hrs >= late["red"]:
        return light("run", "red", tr("run_late", n=int(hrs), when=when(ran)), T["run_late_do"])
    if fails == 1:
        return light("run", "amber", tr("run_fail1", when=when(runs[0]["updated_at"])), T["run_fail1_do"], runs[0].get("html_url"))
    if hrs >= late["amber"]:
        return light("run", "amber", tr("run_late", n=int(hrs), when=when(ran)), T["run_fail1_do"])
    return light("run", "green", tr("run_ok", when=when(ran)))


def source_lines(ctx, cfg, now):
    st = ctx.get("status") or {}
    out = []
    for k in SOURCES:
        s = (st.get("sources") or {}).get(k)
        if not s:
            continue
        name = {l: sname(k, l) for l in LANGS}
        newest = (st.get("newest") or {}).get(k)
        sm = s.get("summary") or {}
        color, text = "green", None
        if not s.get("ok", True):
            since = parse(s.get("failing_since"))
            n = s.get("failed_runs") or 1
            if since and n > 1:
                hrs = (now - since).total_seconds() / 3600
                color = "red" if hrs >= cfg["source_failing_hours_red"] else "amber"
                text = tr("s_fail", name=name, since=when(since), n=n)
            else:
                color, text = "amber", tr("s_fail1", name=name)
        if s.get("index_stalled_since") and color != "red":
            color, text = "red", tr("s_stalled", name=name, since=dmy(s["index_stalled_since"]))
        elif sm.get("blocked") and color == "green":
            color, text = "red", tr("s_blocked", name=name)
        elif newest and color == "green" and (now.astimezone(BXL).date() - parse(newest).date()).days > cfg["source_quiet_days"].get(k, 30):
            color, text = "amber", tr("s_quiet", name=name, since=dmy(newest))
        if color == "green":
            text = tr("s_ok", name=name, since=dmy(newest) if newest else "–")
        action = None
        known = (cfg.get("known_issues") or {}).get(k)
        if known and color != "green":
            text = {l: known[l][0] for l in LANGS}
            action = {l: known[l][1] for l in LANGS}
        out.append({"id": k, "light": color, "name": name, "text": text, "action": action})
    return out


def light_sources(ctx, cfg, now):
    lines = source_lines(ctx, cfg, now)
    if not lines:
        return light("sources", "grey", T["notyet"]), lines
    bad = [x for x in lines if x["light"] != "green"]
    if not bad:
        return light("sources", "green", tr("src_ok", n=len(lines)), details=lines), lines
    worst = max(bad, key=lambda x: RANK[x["light"]])["light"]
    names = {l: ", ".join(x["name"][l] for x in bad) for l in LANGS}
    text = tr("src_some", n=len(bad), t=len(lines), names=names)
    if len(bad) == 1:
        text = bad[0]["text"]
    action = bad[0]["action"] if len(bad) == 1 and bad[0]["action"] else T["src_do_red" if worst == "red" else "src_do_amber"]
    return light("sources", worst, text, action, cfg["site_url"] + "#status", details=lines), lines


def record_costs(ctx, costs, now):
    """Adds this run's Claude API cost to costs.json, once per run. Keys come from the files, so a step that did not
    run (and left last run's numbers) is not counted twice."""
    proc = ctx.get("processing") or {}
    groups = ctx.get("groups") or {}
    runs = costs.setdefault("runs", {})
    a = proc.get("assessment") or {}
    rec = a.get("recent") or []
    if rec:
        key = "run " + rec[-1]["at"]
        if key not in runs:
            usd = ((a.get("api") or {}).get("usd") or 0) + (((proc.get("writer") or {}).get("api") or {}).get("usd") or 0)
            runs[key] = {"at": rec[-1]["at"], "usd": round(usd, 4)}
    g = groups.get("api") or {}
    if g.get("usd"):
        key = "groups %s %s %s" % (groups.get("key"), groups.get("updated"), g.get("usd"))
        if key not in runs:
            runs[key] = {"at": str(groups.get("updated") or now.strftime("%Y-%m-%dT%H:%M:%SZ")), "usd": round(g["usd"], 4)}
    cut = now - timedelta(days=400)
    for k in [k for k, v in runs.items() if parse(v["at"]) < cut]:
        del runs[k]
    return costs


def light_costs(ctx, cfg, now, costs):
    runs = (costs or {}).get("runs") or {}
    if not runs and not ctx.get("processing"):
        return light("costs", "grey", T["notyet"])
    today = now.astimezone(BXL).date()
    d = m = 0.0
    for v in runs.values():
        t = parse(v["at"]).astimezone(BXL).date()
        if t == today:
            d += v["usd"]
        if (t.year, t.month) == (today.year, today.month):
            m += v["usd"]
    lim = cfg["cost_limit_usd"]
    text = tr("cost_ok", d="%.2f" % d, m="%.2f" % m, ld=lim["day"], lm=lim["month"])
    facts = {"today_usd": round(d, 2), "month_usd": round(m, 2)}
    if d > lim["day"] or m > lim["month"]:
        return light("costs", "red", text, T["cost_over_do"], facts=facts)
    if d > 0.8 * lim["day"] or m > 0.8 * lim["month"]:
        return light("costs", "amber", text, T["cost_near_do"], facts=facts)
    return light("costs", "green", text, facts=facts)


def light_release(ctx, cfg, now):
    b = ctx.get("build") or {}
    rel = ((ctx.get("releases") or {}).get("releases")) or []
    page = cfg["site_url"] + "release.html"
    if rel:
        r0 = rel[0]
        if r0.get("kind") == "rollback" and "automatic" in str(r0.get("by", "")).lower():
            return light("release", "red", tr("rel_auto", n=str(r0.get("number", "")), when=when(r0["at"]), r=str(r0.get("restores", ""))),
                         T["rel_auto_do"], r0.get("run_url") or page, alert_key="release " + str(r0.get("id")))
    if b and b.get("commits"):
        if b.get("passed"):
            n = len(b["commits"])
            c = T["one_change"] if n == 1 else tr("n_changes", n=n)
            return light("release", "blue", tr("rel_wait", c=c), T["rel_wait_do"], page)
        return light("release", "amber", T["rel_fail"], T["rel_fail_do"], b.get("run_url") or page)
    if rel:
        return light("release", "green", tr("rel_ok", n=str(rel[0].get("number", "")), when=when(rel[0]["at"])), link=page)
    return light("release", "green", T["rel_none"], link=page)


def stale(sig, cfg, now):
    t = parse(sig.get("checked_at"))
    return t is None or (now - t).total_seconds() > cfg["signal_stale_hours"] * 3600


def from_signal(id, sig, cfg, now):
    if stale(sig, cfg, now):
        return light(id, "red", tr("stale", when=when(sig["checked_at"]) if sig.get("checked_at") else "–"), T["stale_do"], facts=sig.get("facts"))
    x = light(id, sig["light"], sig["text"], sig.get("action") if sig["light"] != "green" else None, sig.get("link"))
    if sig.get("facts"):
        x["facts"] = sig["facts"]
    x["checked_at"] = sig.get("checked_at")
    return x


def light_updates(ctx, cfg, now):
    sig = (ctx.get("signals") or {}).get("updates")
    if sig:
        return from_signal("updates", sig, cfg, now)
    m = (ctx.get("maintenance") or {}).get("summary")
    if not m:
        return light("updates", "grey", T["notyet"])
    color = {"g": "green", "a": "amber", "r": "red"}.get(m.get("light"), "grey")
    if m.get("checked_at") and stale({"checked_at": m["checked_at"]}, cfg, now):
        return light("updates", "red", tr("stale", when=when(m["checked_at"])), T["stale_do"])
    text = m.get("text") if isinstance(m.get("text"), dict) else tr("upd_counts", v=m.get("vulnerable", 0), w=m.get("waiting", 0))
    action = m.get("action") if isinstance(m.get("action"), dict) else T["upd_do"]
    return light("updates", color, text, action if color != "green" else None, cfg["site_url"] + "#status")


def light_backups(ctx, cfg, now):
    sig = (ctx.get("signals") or {}).get("backups")
    if sig:
        return from_signal("backups", sig, cfg, now)
    return light("backups", "amber", T["bk_none"], T["bk_none_do"])


def key_lines(keys, now):
    """One line per key. Dates only: the registry (ops/keys.json) never holds a value."""
    keys = keys or {}
    today = now.astimezone(BXL).date()
    out = []
    for k in keys.get("keys", []):
        if not isinstance(k, dict) or not k.get("id") or not k.get("name"):
            continue   # an entry without id or name cannot be shown
        fill = {"name": k["name"], "where": k.get("where", "")}
        x = {"id": k["id"], "name": {l: k["name"] for l in LANGS}, "light": "green", "action": None, "where": k.get("where", ""), "who": k.get("who", "")}
        if k.get("status") == "planned":
            x.update(light="grey", text=tr("k_planned", **fill))
            out.append(x)
            continue
        due, kind = None, None
        if k.get("expires"):
            due, kind = parse(k["expires"]).date(), "exp"
        elif k.get("rotate_by"):
            due, kind = parse(k["rotate_by"]).date(), "rot"
        elif k.get("rotate_every_days") and k.get("created"):
            due, kind = parse(k["created"]).date() + timedelta(days=k["rotate_every_days"]), "rot"
        if not due:
            x["text"] = tr("k_never", **fill)
            out.append(x)
            continue
        left = (due - today).days
        x["due"], x["left"] = due.isoformat(), left
        d = dmy(due.isoformat())
        warn, red = k.get("warn_days", keys.get("warn_days", 30)), k.get("red_days", keys.get("red_days", 14))
        if left > warn:
            x["text"] = tr("k_one" if kind == "exp" else "k_rot", d=d, **fill)
        else:
            x["light"] = "red" if left <= red else "amber"
            x["text"] = tr("k_gone", d=d, **fill) if left < 0 and kind == "exp" else tr("k_soon" if kind == "exp" else "k_due", d=d, n=max(left, 0), **fill)
            renew = k.get("renew")
            x["action"] = renew if isinstance(renew, dict) and all(renew.get(l) for l in LANGS) else T["k_renew"]
        out.append(x)
    return out


def light_keys(ctx, cfg, now):
    lines = key_lines(ctx.get("keys"), now)
    live = [x for x in lines if x["light"] != "grey"]
    if not live:
        return light("keys", "grey", T["notyet"], details=lines)
    bad = sorted([x for x in live if x["light"] != "green"], key=lambda x: x["left"])
    if not bad:
        dated = sorted([x for x in live if "due" in x], key=lambda x: x["left"])
        text = tr("k_ok", n=len(live), name=dated[0]["name"], d=dmy(dated[0]["due"])) if dated else tr("k_ok_none", n=len(live))
        return light("keys", "green", text, details=lines)
    worst = max(bad, key=lambda x: RANK[x["light"]])["light"]
    if len(bad) == 1:
        return light("keys", worst, bad[0]["text"], bad[0]["action"], details=lines)
    return light("keys", worst, tr("k_many", n=len(bad), names={l: ", ".join(x["name"][l] for x in bad) for l in LANGS}), T["k_many_do"], details=lines)


def evaluate(ctx, cfg, now, costs):
    src, lines = light_sources(ctx, cfg, now)
    lights = [light_site(ctx, cfg, now), light_run(ctx, cfg, now), src, light_costs(ctx, cfg, now, costs),
              light_release(ctx, cfg, now), light_updates(ctx, cfg, now), light_backups(ctx, cfg, now), light_keys(ctx, cfg, now)]
    known = set(ORDER)
    for id, sig in sorted((ctx.get("signals") or {}).items()):   # signals for lights this file does not know yet
        if id not in known:
            T["title"].setdefault(id, {l: id.capitalize() for l in LANGS})
            lights.append(from_signal(id, sig, cfg, now))
    worst = max((x["light"] for x in lights), key=lambda c: RANK[c])
    return {"checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "overall": worst, "lights": lights}


# ---- alerts

def problems(health):
    """The red things that alert, each with a stable key. Sources alert one by one."""
    out = []
    for x in health["lights"]:
        if x["id"] == "sources":
            for s in x.get("details") or []:
                if s["light"] == "red":
                    out.append({"key": "source " + s["id"], "title": {l: T["title"]["sources"][l] + ": " + s["name"][l] for l in LANGS},
                                "text": s["text"], "action": s.get("action") or T["src_do_red"], "link": x.get("link")})
        elif x["id"] == "keys":
            for k in x.get("details") or []:
                if k["light"] == "red":
                    out.append({"key": "key " + k["id"], "title": {l: T["title"]["keys"][l] + ": " + k["name"][l] for l in LANGS},
                                "text": k["text"], "action": k.get("action") or {}, "link": None})
        elif x["light"] == "red":
            out.append({"key": x.get("alert_key") or x["id"], "title": x["title"], "text": x["text"], "action": x.get("action") or {}, "link": x.get("link")})
    return out


def plan_alerts(health, state, cfg, now):
    """Decides what to send. Returns (actions, new_state). Actions: ("open"|"remind"|"close", key, problem|None, prev)."""
    a = cfg["alerts"]
    state = json.loads(json.dumps(state or {}))
    open_ = state.setdefault("open", {})
    seen = state.setdefault("seen", {})
    acts, red = [], {}
    for p in problems(health):
        red[p["key"]] = p
    for k, p in red.items():
        seen[k] = seen.get(k, 0) + 1
        need = a["site_down_checks"] if k == "site" else 1
        if k in open_:
            last = parse(open_[k].get("last_sent"))
            if last and (now - last).days >= a["remind_days"]:
                acts.append(("remind", k, p, open_[k]))
        elif seen[k] >= need:
            acts.append(("open", k, p, None))
    for k in list(seen):
        if k not in red:
            del seen[k]
    for k in list(open_):
        if k not in red:
            acts.append(("close", k, None, open_[k]))
    return acts, state


def message(kind, p, prev, cfg, lang):
    page = cfg["site_url"] + "ops.html"
    if kind == "close":
        title = "Solved: " + prev.get("title", "")
        body = "This is back to normal. Nothing to do.\n\nOperations page: " + page
        return title, body
    title = ("Still red: " if kind == "remind" else "Alert: ") + p["title"][lang]
    lines = [p["text"][lang]]
    if p.get("action"):
        lines.append("What to do: " + p["action"][lang])
    if p.get("link"):
        lines.append("Details: " + p["link"])
    lines.append("Operations page: " + page)
    return title, "\n\n".join(lines)


class Issues:
    """Alerts as GitHub issues: GitHub mails the person mentioned; the issue closes when the light turns back."""
    def __init__(self, repo, token, mention):
        self.repo, self.token, self.mention = repo, token, mention

    def call(self, method, path, body=None):
        req = urllib.request.Request("https://api.github.com/repos/%s/%s" % (self.repo, path), method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")

    def send(self, kind, key, title, body, prev):
        if kind == "open":
            issue = {"title": title, "body": body + ("\n\n@" + self.mention if self.mention else ""), "labels": ["alert"]}
            try:
                r = self.call("POST", "issues", issue)
            except urllib.error.HTTPError:   # the label could not be made: send without it
                issue.pop("labels")
                r = self.call("POST", "issues", issue)
            return {"issue": r.get("number")}
        n = (prev or {}).get("issue")
        if not n:
            return {}
        self.call("POST", "issues/%s/comments" % n, {"body": body + ("\n\n@" + self.mention if self.mention and kind == "remind" else "")})
        if kind == "close":
            self.call("PATCH", "issues/%s" % n, {"state": "closed", "state_reason": "completed"})
        return {"issue": n}


class Mail:
    def __init__(self, env):
        self.env = env

    def send(self, kind, key, title, body, prev):
        e = self.env
        m = EmailMessage()
        m["Subject"], m["From"], m["To"] = "[Sertius Legal Update] " + title, e["ALERT_FROM"], e["ALERT_TO"]
        m.set_content(body)
        port = int(e.get("SMTP_PORT") or 587)
        cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
        with cls(e["SMTP_HOST"], port, timeout=30) as s:
            if port != 465:
                s.starttls(context=ssl.create_default_context())
            if e.get("SMTP_USER"):
                s.login(e["SMTP_USER"], e.get("SMTP_PASSWORD", ""))
            s.send_message(m)
        return {}


def channel(cfg, env):
    if env.get("SMTP_HOST") and env.get("ALERT_TO") and env.get("ALERT_FROM"):
        return Mail(env)
    if env.get("GITHUB_TOKEN") and env.get("GITHUB_REPOSITORY"):
        return Issues(env["GITHUB_REPOSITORY"], env["GITHUB_TOKEN"], cfg["alerts"].get("notify_github"))
    return None


def send_alerts(acts, state, cfg, now, ch, log=print):
    lang = cfg["alerts"].get("language", "en")
    for kind, key, p, prev in acts:
        title, body = message(kind, p, prev, cfg, lang)
        try:
            got = ch.send(kind, key, title, body, prev) if ch else {}
        except Exception as e:   # one failed send must not stop the others; it is tried again next check
            log("alert not sent (%s %s): %s" % (kind, key, e))
            continue
        log("alert %s: %s" % (kind, title))
        if kind == "close":
            state["open"].pop(key, None)
        else:
            entry = state["open"].get(key) or {"since": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "title": p["title"][lang]}
            entry["last_sent"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            entry.update(got)
            state["open"][key] = entry
    return state


# ---- network

def probe(url, expect=None, as_json=False, tries=3):
    why = ""
    for i in range(tries):
        try:
            req = urllib.request.Request(url + ("&" if "?" in url else "?") + "t=%d" % time.time(), headers={"User-Agent": UA, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read().decode("utf-8", "replace")
            if as_json:
                json.loads(body)
            if expect and expect not in body:
                why = "unexpected content"
            else:
                return True, ""
        except urllib.error.HTTPError as e:
            why = "HTTP %d" % e.code
        except ValueError:
            why = "unreadable data"
        except Exception as e:
            why = type(e).__name__
        time.sleep(5 * (i + 1))
    return False, why


def gh_runs(repo, token, workflow):
    req = urllib.request.Request("https://api.github.com/repos/%s/actions/workflows/%s/runs?branch=main&per_page=10" % (repo, workflow),
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": UA, **({"Authorization": "Bearer " + token} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return [{k: x.get(k) for k in ("status", "conclusion", "created_at", "updated_at", "html_url")} for x in json.loads(r.read())["workflow_runs"]]


def gather(root, state, cfg, env, offline=False):
    root, state = pathlib.Path(root), pathlib.Path(state)
    ctx = {"status": read_json(root / "data/status.json"), "processing": read_json(root / "data/processing.json"),
           "groups": read_json(root / "data/ruling-groups.json"), "build": read_json(root / "staging/build.json"),
           "releases": read_json(root / "ops/releases.json"), "maintenance": read_json(root / "data/maintenance.json"),
           "keys": read_json(root / "ops/keys.json"), "signals": {}}
    for f in sorted((state / "signals").glob("*.json")) if (state / "signals").is_dir() else []:
        s = read_json(f)
        if isinstance(s, dict) and s.get("light") in ("green", "amber", "red") and isinstance(s.get("text"), dict):
            ctx["signals"][f.stem] = s
    if not offline:
        ctx["probes"] = []
        for p in cfg["probes"]:
            ok, why = probe(cfg["site_url"] + p["path"], p.get("expect"), p.get("json"))
            ctx["probes"].append({"path": p["path"], "ok": ok, "why": why})
        if cfg.get("app_url"):
            ok, why = probe(cfg["app_url"].rstrip("/") + "/healthz")
            ctx["probes"].append({"path": cfg["app_url"], "ok": ok, "why": why})
        try:
            ctx["runs"] = gh_runs(env.get("GITHUB_REPOSITORY", "timpashuysen/sertius-legal-update"), env.get("GITHUB_TOKEN"), cfg["run_workflow"])
        except Exception as e:
            print("could not read the runs from GitHub: %s" % e)
    return ctx


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--state", required=True)
    p.add_argument("--config", default=None)
    p.add_argument("--offline", action="store_true", help="no site check, no GitHub")
    p.add_argument("--no-alerts", action="store_true")
    a = p.parse_args(argv)
    cfg = json.loads(pathlib.Path(a.config or pathlib.Path(a.root) / "ops/monitor.json").read_text())
    state = pathlib.Path(a.state)
    state.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    env = dict(os.environ)
    ctx = gather(a.root, state, cfg, env, a.offline)
    costs = record_costs(ctx, read_json(state / "costs.json") or {}, now)
    health = evaluate(ctx, cfg, now, costs)
    alerts = read_json(state / "alerts.json") or {}
    if not a.no_alerts:
        acts, alerts = plan_alerts(health, alerts, cfg, now)
        alerts = send_alerts(acts, alerts, cfg, now, channel(cfg, env))
    health["alerts_open"] = sorted(alerts.get("open", {}).keys())
    for name, obj in (("health.json", health), ("costs.json", costs), ("alerts.json", alerts)):
        (state / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    print("overall: %s; %s" % (health["overall"], ", ".join("%s %s" % (x["id"], x["light"]) for x in health["lights"])))


if __name__ == "__main__":
    main()
