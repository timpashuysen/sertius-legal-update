/* Operations page. Shows health.json, written by ops/health.py (workflow monitor.yml) on the branch ops-state.
   On the app server the same page is served at /staff/ops/ next to its own health.json. See ops/OPS.md. */
var REPO = "timpashuysen/sertius-legal-update";
var SITE = "https://timpashuysen.github.io/sertius-legal-update/";
var SRC = window.SLU_HEALTH_URL || (/\/staff\//.test(location.pathname) ? "health.json" : "https://raw.githubusercontent.com/" + REPO + "/ops-state/health.json");
var STALE_MIN = 180;   // the checks run every 30 minutes and after every run; this long without one is a problem in itself

var L = {
 en:{h:"Operations", lead:"Everything that keeps the Legal Update running, on one page. Green is fine. Amber and blue need a look. Red needs action; you also get an email for it.",
     all:"Everything is running", some:["1 thing to look at","{n} things to look at"], bad:["1 problem needs attention","{n} problems need attention"], checked:"Checked {w}",
     st:{green:"OK", amber:"Look at this", red:"Needs action", blue:"Waiting for you", grey:"Not set up yet"},
     doL:"What to do:", details:"Details", srcAll:"All sources", keysAll:"All keys", where:"Stored in", who:"Renewed by",
     stale:"The checks have not run since {w}. The lights below may be out of date.", staleDo:"Ask for the operations checks to be restarted.",
     load:"Loading…", fail:"The checks could not be loaded. Try again in a few minutes; if it stays like this, ask for the operations checks to be restarted.",
     links:{status:"Status of the sources", release:"Releases", compliance:"Compliance log", site:"Live site", issues:"Open alerts"},
     alertsNote:"Alerts are sent as GitHub notifications for now, and are visible to anyone while the repository is public.",
     today:"today", day1:"1 day ago", days:"{n} days ago", reload:"Reload"},
 nl:{h:"Beheer", lead:"Alles wat de Legal Update draaiende houdt, op één pagina. Groen is in orde. Oranje en blauw verdienen een blik. Rood vraagt actie; daarvoor krijgt u ook een e-mail.",
     all:"Alles loopt", some:["1 punt om te bekijken","{n} punten om te bekijken"], bad:["1 probleem vraagt aandacht","{n} problemen vragen aandacht"], checked:"Gecontroleerd {w}",
     st:{green:"In orde", amber:"Bekijk dit", red:"Actie nodig", blue:"Wacht op u", grey:"Nog niet ingesteld"},
     doL:"Wat te doen:", details:"Details", srcAll:"Alle bronnen", keysAll:"Alle sleutels", where:"Bewaard in", who:"Vernieuwd door",
     stale:"De controles zijn niet meer gelopen sinds {w}. De lichten hieronder zijn mogelijk niet actueel.", staleDo:"Vraag om de beheercontroles opnieuw te starten.",
     load:"Laden…", fail:"De controles konden niet worden geladen. Probeer het over enkele minuten opnieuw; blijft het zo, vraag dan om de beheercontroles opnieuw te starten.",
     links:{status:"Status van de bronnen", release:"Releases", compliance:"Nalevingslogboek", site:"Live site", issues:"Open meldingen"},
     alertsNote:"Meldingen worden voorlopig als GitHub-notificaties verstuurd en zijn voor iedereen zichtbaar zolang de repository openbaar is.",
     today:"vandaag", day1:"1 dag geleden", days:"{n} dagen geleden", reload:"Herladen"},
 fr:{h:"Exploitation", lead:"Tout ce qui fait tourner la Legal Update, sur une seule page. Vert : tout va bien. Orange et bleu : à regarder. Rouge : une action est nécessaire ; vous recevez aussi un e-mail.",
     all:"Tout fonctionne", some:["1 point à regarder","{n} points à regarder"], bad:["1 problème demande attention","{n} problèmes demandent attention"], checked:"Vérifié {w}",
     st:{green:"OK", amber:"À regarder", red:"Action requise", blue:"Vous attend", grey:"Pas encore en place"},
     doL:"Que faire :", details:"Détails", srcAll:"Toutes les sources", keysAll:"Toutes les clés", where:"Conservée dans", who:"Renouvelée par",
     stale:"Les contrôles n'ont plus tourné depuis {w}. Les voyants ci-dessous ne sont peut-être plus à jour.", staleDo:"Demandez de relancer les contrôles d'exploitation.",
     load:"Chargement…", fail:"Les contrôles n'ont pas pu être chargés. Réessayez dans quelques minutes ; si cela persiste, demandez de relancer les contrôles d'exploitation.",
     links:{status:"État des sources", release:"Mises en production", compliance:"Registre de conformité", site:"Site en ligne", issues:"Alertes ouvertes"},
     alertsNote:"Les alertes sont envoyées pour l'instant comme notifications GitHub et sont visibles par tous tant que le dépôt est public.",
     today:"aujourd'hui", day1:"il y a 1 jour", days:"il y a {n} jours", reload:"Recharger"}
};
var LANGS = {en:"EN", nl:"NL", fr:"FR"};
var RANK = {red:4, amber:3, blue:2, grey:1, green:0};
var state = {lang:"en", h:null, failed:false};
try { var sl = localStorage.getItem("slu-lang"); if (L[sl]) state.lang = sl; } catch (e) {}
function T(){ return L[state.lang]; }
function esc(s){ return String(s == null ? "" : s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }
function safeUrl(u){ return /^https:\/\//i.test(u || "") ? u : ""; }
function fmt(s, o){ return String(s).replace(/\{(\w+)\}/g, function(m, k){ return o[k] == null ? "" : o[k]; }); }
function tx(o){ return o ? (o[state.lang] || o.en || "") : ""; }
function bday(d){ return new Date(d).toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"}); }
function dmy(d){ var p = String(d).slice(0,10).split("-"); return p.length < 3 ? "" : parseInt(p[2],10)+"/"+parseInt(p[1],10)+"/"+p[0].slice(2); }
function when(iso){
  if (!iso || isNaN(new Date(iso).getTime())) return "";
  var t = T(), day = bday(iso), n = Math.round((new Date(bday(Date.now())+"T00:00:00Z") - new Date(day+"T00:00:00Z")) / 86400000);
  var hm = new Date(iso).toLocaleTimeString("en-GB", {hour:"2-digit", minute:"2-digit", timeZone:"Europe/Brussels"});
  return (n <= 0 ? t.today : n === 1 ? t.day1 : n < 7 ? fmt(t.days, {n:n}) : dmy(day)) + ", " + hm;
}
function lamp(c){ return '<span class="lamp l-'+esc(c)+'" role="img" aria-label="'+esc(T().st[c] || c)+'"></span>'; }

function load(){
  fetch(SRC + (SRC.indexOf("?") < 0 ? "?" : "&") + "t=" + Date.now(), {cache:"no-store"})
    .then(function(r){ if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function(h){ state.h = h; state.failed = false; draw(); })
    .catch(function(){ state.failed = !state.h; draw(); });
}

function lightHTML(x){
  var t = T(), c = RANK[x.light] === undefined ? "grey" : x.light, link = safeUrl(x.link);
  var det = "";
  if (x.details && x.details.length){
    det = '<details'+(c === "green" ? '' : ' open')+'><summary>'+esc(x.id === "keys" ? t.keysAll : t.srcAll)+'</summary><ul class="det">'+x.details.map(function(s){
      var meta = [s.where ? t.where+": "+s.where : "", s.who ? t.who+": "+(typeof s.who === "object" ? tx(s.who) : s.who) : ""].filter(Boolean).join(" · ");
      return '<li>'+lamp(s.light)+'<span>'+esc(tx(s.text))+(meta ? '<span class="dm">'+esc(meta)+'</span>' : '')+
        (s.action && s.light !== "green" && s.light !== "grey" && tx(s.action) !== tx(x.action) ? '<span class="dd"><b>'+esc(t.doL)+'</b> '+esc(tx(s.action))+'</span>' : '')+'</span></li>'; }).join("")+'</ul></details>';
  }
  return '<li id="l-'+esc(x.id)+'">'+lamp(c)+'<div class="lt"><h2>'+esc(tx(x.title))+' <span class="st">'+esc(t.st[c])+'</span></h2>'+
    '<p>'+esc(tx(x.text))+'</p>'+
    (c !== "green" && x.action && tx(x.action) ? '<p class="do"><b>'+esc(t.doL)+'</b> '+esc(tx(x.action))+'</p>' : '')+
    (link ? '<a class="lk" href="'+esc(link)+'" target="_blank" rel="noopener">'+esc(t.details)+'</a>' : '')+det+'</div></li>';
}

function draw(){
  var t = T();
  document.documentElement.lang = state.lang;
  document.getElementById("langs").innerHTML = Object.keys(LANGS).map(function(k){ return '<button type="button" data-lang="'+k+'" aria-pressed="'+(state.lang===k)+'">'+LANGS[k]+'</button>'; }).join("");
  document.getElementById("h").textContent = t.h;
  document.getElementById("lead").textContent = t.lead;
  var out = document.getElementById("out");
  if (state.failed){ out.innerHTML = '<div class="err" role="alert">'+esc(t.fail)+'</div><button class="btn ghost" type="button" data-reload="1">'+esc(t.reload)+'</button>'; return; }
  if (!state.h){ out.innerHTML = '<p class="empty">'+esc(t.load)+'</p>'; return; }
  var h = state.h, lights = (h.lights || []).slice();
  var age = (Date.now() - new Date(h.checked_at).getTime()) / 60000;
  if (!(age < STALE_MIN)){
    var w = when(h.checked_at), m = {id:"monitor", light:"red", title:{}, text:{}, action:{}};
    Object.keys(L).forEach(function(k){ m.title[k] = L[k].h; m.text[k] = fmt(L[k].stale, {w:w}); m.action[k] = L[k].staleDo; });
    lights.unshift(m);
  }
  var worst = "green", nBad = 0, nLook = 0;
  lights.forEach(function(x){ if ((RANK[x.light] || 0) > RANK[worst]) worst = x.light; if (x.light === "red") nBad++; else if (x.light === "amber" || x.light === "blue") nLook++; });
  function pl(a, n){ return fmt(a[n === 1 ? 0 : 1], {n:n}); }
  var head = worst === "red" ? pl(t.bad, nBad) : (worst === "amber" || worst === "blue") ? pl(t.some, nLook) : t.all;
  var ow = worst === "grey" ? "green" : worst;
  out.innerHTML = '<div class="over o-'+ow+'" role="status">'+lamp(ow)+'<div><p class="big">'+esc(head)+'</p><p class="meta">'+esc(fmt(t.checked, {w:when(h.checked_at)}))+'</p></div></div>'+
    '<ul class="lights">'+lights.map(lightHTML).join("")+'</ul>'+
    '<p class="foot"><a href="'+SITE+'#status">'+esc(t.links.status)+'</a><a href="'+SITE+'release.html">'+esc(t.links.release)+'</a><a href="'+SITE+'compliance.html">'+esc(t.links.compliance)+'</a><a href="'+SITE+'">'+esc(t.links.site)+'</a>'+
    '<a href="https://github.com/'+REPO+'/issues?q=is%3Aopen+label%3Aalert" target="_blank" rel="noopener">'+esc(t.links.issues)+'</a></p>'+
    '<p class="small">'+esc(t.alertsNote)+'</p>';
}

document.addEventListener("click", function(e){
  var b = e.target.closest("button"); if (!b) return;
  if (b.dataset.lang){ state.lang = b.dataset.lang; try { localStorage.setItem("slu-lang", state.lang); } catch (x) {} draw(); }
  if (b.dataset.reload){ state.failed = false; // on the app server: the staff footer (which staff pages this person may open), from the server itself
if (/^\/staff\//.test(location.pathname)){ var sl = document.createElement("script"); sl.src = "/staff/links.js"; sl.defer = true; document.body.appendChild(sl); }
draw(); load(); }
});
// on the app server: the staff footer (which staff pages this person may open), from the server itself
if (/^\/staff\//.test(location.pathname)){ var sl = document.createElement("script"); sl.src = "/staff/links.js"; sl.defer = true; document.body.appendChild(sl); }
draw(); load();
setInterval(load, 5 * 60 * 1000);
