/* Spending page; loaded by spending.html, served by server/spending.py at /staff/spending/.
   Reads ./data (the figures from server/billing.py) and shows them in English, Dutch or French.
   Kept out of the HTML so the app server can forbid inline scripts. Contract: ops/SPENDING.md. */
var DATA = window.SLU_SPENDING_URL || "data";
var LOC = {en:"en-GB", nl:"nl-BE", fr:"fr-BE"};

var L = {
 en:{h:"Spending",
     lead:"What the platforms behind the Legal Update cost, per month and for this month so far. Amounts are without VAT. Each figure says where it comes from: billed by the platform itself, or our own estimate.",
     load:"Loading…", nowK:"This month so far", nowS:"1 to {d} {m}", lastK:"Last month", yearK:"Last 12 months",
     inEur:"All platforms together, in euros.", partial:"Only the platforms that could be read are counted.",
     fx:"Dollar amounts are converted at the European Central Bank rate of {d}: 1 euro = {r} dollars.",
     noFx:"The exchange rate could not be read, so there is no total in euros; see each platform below.",
     platH:"Per platform", tableH:"Per month", month:"Month", total:"Total in euros", thisMonth:"so far", lastMonth:"last month: {a}",
     basis:{billed:"Billed", estimated:"Our estimate", not_connected:"Not connected", error:"Could not be read", fixed:"Fixed cost", plan:"Free plan"},
     name:{claude:"Claude API (Anthropic)", aws:"Amazon Web Services", scaleway:"Scaleway", github:"GitHub"},
     what:{claude:"The AI that assesses each publication and writes the entries.",
           aws:"Claude through the European route (Amazon Bedrock), once it is switched on.",
           scaleway:"Hosting of the app, the database and backups (dev, staging and production).",
           github:"Code, automatic runs and the public preview site."},
     note:{
       claude_billed:"From Anthropic's own cost report, up to the end of yesterday (UTC).",
       claude_billed_ws:"From Anthropic's own cost report for this project's workspace, up to the end of yesterday (UTC).",
       claude_est:"Counted by our own runs since {s}, at list price. The Claude calls of the code review are not in it. Billed figures appear once Anthropic's cost report is connected.",
       claude_est0:"Counted by our own runs, at list price. The Claude calls of the code review are not in it. Billed figures appear once Anthropic's cost report is connected.",
       claude_nc:"Not connected yet: the operations checks have not counted any run yet, and Anthropic's cost report is not connected.",
       aws_billed:"From AWS Cost Explorer, this month's figure is a running total.",
       aws_claude:"Of which Claude via the European route this month: {a}.",
       aws_nc:"Not connected yet. Needs a read-only AWS key for the cost overview.",
       scw_billed:"Closed months from the invoices, this month from the running consumption.",
       scw_nc:"Not connected yet. Needs a read-only Scaleway key for billing.",
       gh_billed:"Nothing is billed while the repository is public.",
       gh_value:"At list price this month's use would cost {a} ({n} minutes of automatic runs). That is roughly what going private would cost.",
       gh_nc:"Nothing is billed while the repository is public. Connect a read-only GitHub token to see the use at list price.",
       err:{auth:"The platform refused our read-only key. It may have expired or lost its rights.",
            unreachable:"The platform could not be reached. It is tried again at the next reading.",
            answer:"The platform gave an answer we did not expect. It is tried again at the next reading."},
       limit:"Monthly limit on the operations page: {l}. Used: {p}%."},
     read:"Figures read {w}. They are read again every 3 hours.", again:"Read again now", reading:"Reading…",
     ops:"Operations page", today:"today at {t}", yest:"yesterday at {t}",
     signIn:"Sign in to see the spending.", signInL:"Sign in", denied:"Only administrators can see the spending.",
     fail:"The figures could not be loaded. Try again in a few minutes.", none:"—"},
 nl:{h:"Uitgaven",
     lead:"Wat de platformen achter de Legal Update kosten, per maand en voor deze maand tot nu. Bedragen zijn zonder btw. Bij elk bedrag staat waar het vandaan komt: gefactureerd door het platform zelf, of onze eigen schatting.",
     load:"Laden…", nowK:"Deze maand tot nu", nowS:"1 tot {d} {m}", lastK:"Vorige maand", yearK:"Laatste 12 maanden",
     inEur:"Alle platformen samen, in euro.", partial:"Alleen de platformen die gelezen konden worden, tellen mee.",
     fx:"Bedragen in dollar zijn omgerekend tegen de koers van de Europese Centrale Bank van {d}: 1 euro = {r} dollar.",
     noFx:"De wisselkoers kon niet gelezen worden, dus er is geen totaal in euro; zie elk platform hieronder.",
     platH:"Per platform", tableH:"Per maand", month:"Maand", total:"Totaal in euro", thisMonth:"tot nu", lastMonth:"vorige maand: {a}",
     basis:{billed:"Gefactureerd", estimated:"Onze schatting", not_connected:"Niet gekoppeld", error:"Kon niet gelezen worden", fixed:"Vaste kost", plan:"Gratis abonnement"},
     name:{claude:"Claude API (Anthropic)", aws:"Amazon Web Services", scaleway:"Scaleway", github:"GitHub"},
     what:{claude:"De AI die elke publicatie beoordeelt en de berichten schrijft.",
           aws:"Claude via de Europese route (Amazon Bedrock), zodra die aangezet is.",
           scaleway:"Hosting van de app, de databank en de back-ups (dev, staging en productie).",
           github:"Code, automatische runs en de openbare voorvertoningssite."},
     note:{
       claude_billed:"Uit het kostenoverzicht van Anthropic zelf, tot het einde van gisteren (UTC).",
       claude_billed_ws:"Uit het kostenoverzicht van Anthropic zelf, voor de werkruimte van dit project, tot het einde van gisteren (UTC).",
       claude_est:"Geteld door onze eigen runs sinds {s}, tegen catalogusprijs. De Claude-oproepen van het codenazicht zitten er niet in. Gefactureerde bedragen verschijnen zodra het kostenoverzicht van Anthropic gekoppeld is.",
       claude_est0:"Geteld door onze eigen runs, tegen catalogusprijs. De Claude-oproepen van het codenazicht zitten er niet in. Gefactureerde bedragen verschijnen zodra het kostenoverzicht van Anthropic gekoppeld is.",
       claude_nc:"Nog niet gekoppeld: de beheercontroles hebben nog geen run geteld en het kostenoverzicht van Anthropic is niet gekoppeld.",
       aws_billed:"Uit AWS Cost Explorer; het bedrag van deze maand is een lopend totaal.",
       aws_claude:"Waarvan Claude via de Europese route deze maand: {a}.",
       aws_nc:"Nog niet gekoppeld. Vraagt een AWS-sleutel die enkel het kostenoverzicht mag lezen.",
       scw_billed:"Afgesloten maanden uit de facturen, deze maand uit het lopende verbruik.",
       scw_nc:"Nog niet gekoppeld. Vraagt een Scaleway-sleutel die enkel de facturatie mag lezen.",
       gh_billed:"Er wordt niets gefactureerd zolang de repository openbaar is.",
       gh_value:"Tegen catalogusprijs zou het gebruik van deze maand {a} kosten ({n} minuten automatische runs). Dat is ongeveer wat privé gaan zou kosten.",
       gh_nc:"Er wordt niets gefactureerd zolang de repository openbaar is. Koppel een GitHub-token met enkel leesrechten om het gebruik tegen catalogusprijs te zien.",
       err:{auth:"Het platform weigerde onze sleutel met leesrechten. Die is misschien verlopen of heeft zijn rechten verloren.",
            unreachable:"Het platform was niet bereikbaar. Het wordt bij de volgende lezing opnieuw geprobeerd.",
            answer:"Het platform gaf een onverwacht antwoord. Het wordt bij de volgende lezing opnieuw geprobeerd."},
       limit:"Maandgrens op de beheerpagina: {l}. Gebruikt: {p}%."},
     read:"Bedragen gelezen {w}. Ze worden om de 3 uur opnieuw gelezen.", again:"Nu opnieuw lezen", reading:"Bezig met lezen…",
     ops:"Beheerpagina", today:"vandaag om {t}", yest:"gisteren om {t}",
     signIn:"Meld u aan om de uitgaven te zien.", signInL:"Aanmelden", denied:"Alleen beheerders kunnen de uitgaven zien.",
     fail:"De bedragen konden niet geladen worden. Probeer het over enkele minuten opnieuw.", none:"—"},
 fr:{h:"Dépenses",
     lead:"Ce que coûtent les plateformes derrière la Legal Update, par mois et pour le mois en cours. Montants hors TVA. Chaque montant indique sa source : facturé par la plateforme elle-même, ou notre propre estimation.",
     load:"Chargement…", nowK:"Ce mois-ci jusqu'à présent", nowS:"du 1er au {d} {m}", lastK:"Mois dernier", yearK:"12 derniers mois",
     inEur:"Toutes les plateformes ensemble, en euros.", partial:"Seules les plateformes qui ont pu être lues sont comptées.",
     fx:"Les montants en dollars sont convertis au taux de la Banque centrale européenne du {d} : 1 euro = {r} dollars.",
     noFx:"Le taux de change n'a pas pu être lu ; il n'y a donc pas de total en euros. Voir chaque plateforme ci-dessous.",
     platH:"Par plateforme", tableH:"Par mois", month:"Mois", total:"Total en euros", thisMonth:"jusqu'à présent", lastMonth:"mois dernier : {a}",
     basis:{billed:"Facturé", estimated:"Notre estimation", not_connected:"Pas connecté", error:"Lecture impossible", fixed:"Coût fixe", plan:"Formule gratuite"},
     name:{claude:"API Claude (Anthropic)", aws:"Amazon Web Services", scaleway:"Scaleway", github:"GitHub"},
     what:{claude:"L'IA qui évalue chaque publication et rédige les entrées.",
           aws:"Claude par la voie européenne (Amazon Bedrock), dès qu'elle est activée.",
           scaleway:"Hébergement de l'application, de la base de données et des sauvegardes (dev, staging et production).",
           github:"Code, exécutions automatiques et site de prévisualisation public."},
     note:{
       claude_billed:"D'après le relevé de coûts d'Anthropic, jusqu'à la fin d'hier (UTC).",
       claude_billed_ws:"D'après le relevé de coûts d'Anthropic pour l'espace de travail de ce projet, jusqu'à la fin d'hier (UTC).",
       claude_est:"Compté par nos propres exécutions depuis le {s}, au prix catalogue. Les appels à Claude de la revue de code n'y figurent pas. Les montants facturés apparaissent dès que le relevé de coûts d'Anthropic est connecté.",
       claude_est0:"Compté par nos propres exécutions, au prix catalogue. Les appels à Claude de la revue de code n'y figurent pas. Les montants facturés apparaissent dès que le relevé de coûts d'Anthropic est connecté.",
       claude_nc:"Pas encore connecté : les contrôles d'exploitation n'ont encore compté aucune exécution et le relevé de coûts d'Anthropic n'est pas connecté.",
       aws_billed:"D'après AWS Cost Explorer ; le montant de ce mois est un total en cours.",
       aws_claude:"Dont Claude par la voie européenne ce mois-ci : {a}.",
       aws_nc:"Pas encore connecté. Nécessite une clé AWS qui ne peut que lire l'aperçu des coûts.",
       scw_billed:"Mois clôturés d'après les factures, ce mois-ci d'après la consommation en cours.",
       scw_nc:"Pas encore connecté. Nécessite une clé Scaleway qui ne peut que lire la facturation.",
       gh_billed:"Rien n'est facturé tant que le dépôt est public.",
       gh_value:"Au prix catalogue, l'utilisation de ce mois coûterait {a} ({n} minutes d'exécutions automatiques). C'est à peu près ce que coûterait le passage en privé.",
       gh_nc:"Rien n'est facturé tant que le dépôt est public. Connectez un jeton GitHub en lecture seule pour voir l'utilisation au prix catalogue.",
       err:{auth:"La plateforme a refusé notre clé en lecture seule. Elle a peut-être expiré ou perdu ses droits.",
            unreachable:"La plateforme n'a pas pu être jointe. Nouvel essai à la prochaine lecture.",
            answer:"La plateforme a donné une réponse inattendue. Nouvel essai à la prochaine lecture."},
       limit:"Limite mensuelle de la page d'exploitation : {l}. Utilisé : {p} %."},
     read:"Montants lus {w}. Ils sont relus toutes les 3 heures.", again:"Relire maintenant", reading:"Lecture…",
     ops:"Page d'exploitation", today:"aujourd'hui à {t}", yest:"hier à {t}",
     signIn:"Connectez-vous pour voir les dépenses.", signInL:"Se connecter", denied:"Seuls les administrateurs peuvent voir les dépenses.",
     fail:"Les montants n'ont pas pu être chargés. Réessayez dans quelques minutes.", none:"—"}
};

var state = {lang:"en", d:null, status:"loading", busy:false};
try { var sl = localStorage.getItem("slu-lang"); if (L[sl]) state.lang = sl; } catch (e) {}
function T(){ return L[state.lang]; }
function esc(s){ return String(s == null ? "" : s).replace(/[&<>"']/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); }
function f(s, o){ return String(s).replace(/\{(\w+)\}/g, function(_, k){ return o[k] == null ? "" : o[k]; }); }
function money(a, ccy){
  if (a == null || isNaN(a)) return T().none;
  try { return new Intl.NumberFormat(LOC[state.lang], {style:"currency", currency:ccy || "EUR", minimumFractionDigits:2, maximumFractionDigits:2}).format(a); }
  catch (e) { return (ccy || "EUR") + " " + Number(a).toFixed(2); }
}
function num(n){ return new Intl.NumberFormat(LOC[state.lang], {maximumFractionDigits:0}).format(n); }
function monthName(ym, long){
  var d = new Date(Date.UTC(+ym.slice(0,4), +ym.slice(5,7) - 1, 15));
  return new Intl.DateTimeFormat(LOC[state.lang], long ? {month:"long", year:"numeric", timeZone:"UTC"} : {month:"long", timeZone:"UTC"}).format(d);
}
function dmy(iso){ var p = String(iso).slice(0,10).split("-"); return +p[2] + "/" + +p[1] + "/" + p[0].slice(2); }
function when(iso){
  var t = new Date(iso); if (isNaN(t)) return "";
  var hm = new Intl.DateTimeFormat(LOC[state.lang], {hour:"2-digit", minute:"2-digit", timeZone:"Europe/Brussels"}).format(t);
  var day = function(x){ return new Intl.DateTimeFormat("en-CA", {timeZone:"Europe/Brussels"}).format(x); };
  var now = new Date(), y = new Date(now.getTime() - 864e5);
  if (day(t) === day(now)) return f(T().today, {t:hm});
  if (day(t) === day(y)) return f(T().yest, {t:hm});
  return dmy(day(t)) + " " + hm;
}

function load(refresh){
  state.busy = true; draw();
  return fetch(DATA + (refresh ? "?refresh=1" : ""), {credentials:"same-origin", cache:"no-store", headers:{Accept:"application/json"}})
    .then(function(r){
      if (r.status === 401) { state.status = "signin"; return null; }
      if (r.status === 403) { state.status = "denied"; return null; }
      if (!r.ok) { state.status = "fail"; return null; }
      return r.json().then(function(j){ state.d = j; state.status = "ok"; });
    })
    .catch(function(){ state.status = "fail"; })
    .then(function(){ state.busy = false; draw(); });
}

function note(p){
  var n = T().note, x = p.extra || {}, cur = state.d.month, out = [];
  if (p.state === "error") return [n.err[p.error] || n.err.answer];
  if (p.id === "claude"){
    if (p.state === "not_connected") return [n.claude_nc];
    if (p.basis === "billed") out.push(x.workspace ? n.claude_billed_ws : n.claude_billed);
    else out.push(x.since ? f(n.claude_est, {s:dmy(x.since)}) : n.claude_est0);
    var lim = state.d.claude_limit_usd && state.d.claude_limit_usd.month;
    if (lim) out.push(f(n.limit, {l:money(lim, "USD"), p:Math.round(100 * (p.months[cur] || 0) / lim)}));
  } else if (p.id === "aws"){
    if (p.state === "not_connected") return [n.aws_nc];
    out.push(n.aws_billed);
    if (x.claude && x.claude[cur]) out.push(f(n.aws_claude, {a:money(x.claude[cur], p.currency)}));
  } else if (p.id === "scaleway"){
    out.push(p.state === "not_connected" ? n.scw_nc : n.scw_billed);
  } else if (p.id === "github"){
    if (p.state === "not_connected") return [n.gh_nc];
    out.push(n.gh_billed);
    if (x.value && x.value[cur]) out.push(f(n.gh_value, {a:money(x.value[cur], p.currency), n:num((x.minutes || {})[cur] || 0)}));
  }
  return out;
}
function pname(p){
  if (p.id.indexOf("fixed:") === 0){ var nm = (p.extra || {}).name || {}; return nm[state.lang] || nm.en || p.id.slice(6); }
  return T().name[p.id] || p.id;
}
function badge(p){
  var k = p.state === "ok" ? p.basis : p.state;
  if (p.id === "github" && p.state === "not_connected") k = "plan";
  return '<span class="v b-'+esc(k)+'">'+esc(T().basis[k] || k)+'</span>';
}

function draw(){
  var t = T(), d = state.d;
  document.documentElement.lang = state.lang; document.title = t.h + " · Sertius Legal Update";
  document.getElementById("h").textContent = t.h;
  document.getElementById("lead").textContent = t.lead;
  document.getElementById("langs").innerHTML = ["en","nl","fr"].map(function(l){ return '<button type="button" data-lang="'+l+'" aria-pressed="'+(l === state.lang)+'">'+l.toUpperCase()+'</button>'; }).join("");
  var err = document.getElementById("err"), out = document.getElementById("out");
  err.textContent = state.status === "fail" ? t.fail : "";
  if (state.status === "signin"){ out.innerHTML = '<p class="info">'+esc(t.signIn)+' <a href="/auth/login?next=/staff/spending/">'+esc(t.signInL)+'</a></p>'; return; }
  if (state.status === "denied"){ out.innerHTML = '<p class="info">'+esc(t.denied)+'</p>'; return; }
  if (!d){ out.innerHTML = state.status === "loading" ? '<p class="info">'+esc(t.load)+'</p>' : ""; return; }

  var months = d.months || [], cur = d.month, prev = months[months.length - 2];
  var tot = d.totals_eur, year = 0;
  if (tot) months.forEach(function(m){ year += tot[m] || 0; });
  var h = "";
  h += '<div class="sum">' +
    '<div class="now"><p class="k">'+esc(t.nowK)+'</p><p class="n">'+esc(tot ? money(tot[cur], "EUR") : t.none)+'</p><p class="s">'+esc(f(t.nowS, {d:d.day, m:monthName(cur)}))+'</p></div>' +
    '<div><p class="k">'+esc(t.lastK)+'</p><p class="n">'+esc(tot && prev ? money(tot[prev], "EUR") : t.none)+'</p><p class="s">'+esc(prev ? monthName(prev, true) : "")+'</p></div>' +
    '<div><p class="k">'+esc(t.yearK)+'</p><p class="n">'+esc(tot ? money(year, "EUR") : t.none)+'</p><p class="s">'+esc(monthName(months[0], true)+" – "+monthName(cur, true))+'</p></div></div>';
  var plats = d.platforms || [];
  var partial = plats.some(function(p){ return p.state !== "ok"; });
  h += '<p class="small">'+esc(t.inEur)+(partial ? " "+esc(t.partial) : "")+" "+esc(d.fx ? f(t.fx, {d:dmy(d.fx.date), r:String(d.fx.usd_per_eur).replace(".", state.lang === "en" ? "." : ",")}) : (tot ? "" : t.noFx))+'</p>';

  h += '<h2 style="margin-top:22px">'+esc(t.platH)+'</h2><ul class="plats">';
  plats.forEach(function(p){
    var ok = p.state === "ok", now = p.months[cur], before = prev ? p.months[prev] : null;
    var lim = p.id === "claude" && d.claude_limit_usd && d.claude_limit_usd.month, meter = "";
    if (ok && lim){ var pc = 100 * (now || 0) / lim; meter = '<div class="meter'+(pc > 100 ? " over" : pc > 80 ? " hi" : "")+'" aria-hidden="true"><i style="width:'+Math.min(100, pc).toFixed(1)+'%"></i></div>'; }
    h += '<li><div><p class="pn">'+esc(pname(p))+' '+badge(p)+'</p>'+(t.what[p.id] ? '<p class="pf">'+esc(t.what[p.id])+'</p>' : '')+
      note(p).map(function(x){ return '<p class="pl">'+esc(x)+'</p>'; }).join("")+meter+'</div>'+
      '<div class="amt"><p class="n">'+esc(ok ? money(now, p.currency) : t.none)+'</p><p class="s">'+esc(ok ? t.thisMonth : "")+'</p>'+
      (ok && prev ? '<p class="s">'+esc(f(t.lastMonth, {a:money(before, p.currency)}))+'</p>' : '')+'</div></li>';
  });
  h += '</ul>';

  h += '<h2>'+esc(t.tableH)+'</h2><div class="tw"><table><thead><tr><th scope="col">'+esc(t.month)+'</th>'+
    plats.map(function(p){ return '<th scope="col">'+esc(pname(p))+'</th>'; }).join("")+(tot ? '<th scope="col" class="tot">'+esc(t.total)+'</th>' : '')+'</tr></thead><tbody>';
  months.slice().reverse().forEach(function(m){
    h += '<tr'+(m === cur ? ' class="cur"' : '')+'><td>'+esc(monthName(m, true))+(m === cur ? ' ('+esc(t.thisMonth)+')' : '')+'</td>'+
      plats.map(function(p){ return p.state === "ok" ? '<td>'+esc(money(p.months[m], p.currency))+'</td>' : '<td class="na">'+esc(t.none)+'</td>'; }).join("")+
      (tot ? '<td class="tot">'+esc(money(tot[m], "EUR"))+'</td>' : '')+'</tr>';
  });
  h += '</tbody></table></div>';
  h += '<p class="foot"><span>'+esc(f(t.read, {w:when(d.generated_at)}))+'</span>'+
    '<button type="button" class="linkbtn" id="again"'+(state.busy ? ' disabled' : '')+'>'+esc(state.busy ? t.reading : t.again)+'</button>'+
    '<a href="/staff/ops/">'+esc(t.ops)+'</a></p>';
  out.innerHTML = h;
}

document.addEventListener("click", function(e){
  var b = e.target.closest("button"); if (!b) return;
  if (b.dataset.lang){ state.lang = b.dataset.lang; try { localStorage.setItem("slu-lang", state.lang); } catch (x) {} draw(); return; }
  if (b.id === "again" && !state.busy) load(true);
});
draw();
load(false);
