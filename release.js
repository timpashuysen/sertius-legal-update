/* Release page logic; loaded by release.html. Kept out of the HTML so the app server can forbid inline scripts. */
/* Release page. Reads the staging build and the release history, and starts promote.yml / rollback.yml.
   Contract: ops/RELEASE.md. The two ways of signing and starting are in the Auth object below. */
var REPO = "timpashuysen/sertius-legal-update";
var GH = "https://api.github.com/repos/" + REPO;
var SITE = "https://timpashuysen.github.io/sertius-legal-update/";
var WF = {promote:"promote.yml", rollback:"rollback.yml"};
var POLL = window.SLU_POLL_MS || 5000, LAG = window.SLU_LAG_MS || 60000;
var K_TOKEN = "slu-release-token", K_BY = "slu-release-by";

var L = {
 en:{h:"Releases", lead:"Changes to the site and to the collection are tried out on staging first. When all checks pass, you put them live here. You can also go back to an earlier release.",
     today:"today", day1:"1 day ago", days:"{n} days ago",
     prod:"Production", live:"Open the live site", relN:"Release {n}", noRel:"No release recorded yet", by:"by {b}", nowLive:"Live now",
     kPromote:"Put live", kRollback:"Rolled back to {r}",
     stg:"Staging", noBuild:"Staging has not been built yet", built:"Version {s}, checked {w}",
     chk:{pipeline:"Collection and assessment", site:"Website", database:"Database"}, passed:"passed", failed:"failed", notRun:"not run",
     preview:"Open the staging preview", runLink:"See the check run", waitH:"Changes waiting", one:"1 change", many:"{n} changes",
     same:"Staging is the same as production. There is nothing to put live.", affects:"Affects: {a}",
     area:{pipeline:"collection and assessment", site:"website", db:"database", runs:"automatic runs", ops:"release tools", server:"app server", other:"other files"},
     filesH:"Files ({n})", fs:{M:"changed", A:"added", D:"removed", R:"renamed"},
     noteL:"Note for the history (optional)", promote:"Promote to production",
     whyFail:"Promoting is not possible: a check failed on staging. It becomes possible again once staging passes all checks.",
     whyRO:"Read only: connect this browser above to promote or roll back.", whyBusy:"A release is running. Wait until it has finished.",
     whySign:"Sign in to promote or roll back.", whyDenied:"You are not a release manager, so you can look but not promote or roll back.",
     cfP:"This puts {n} on the live site, from staging version {s}:", cfData:"Data is not touched. The collection keeps running.", cfNote:"Note: {t}",
     yesP:"Yes, put it live", cancel:"Cancel", rb:"Roll back to this",
     cfR:"This puts the code of release {n} ({d}) back on the live site. Changes made after it are taken off; the data stays as it is. The rollback is recorded as a new release.",
     yesR:"Yes, roll back", histH:"History", openRun:"Open the run",
     connH:"Connect this browser", connWhy:"To promote or roll back from this page, make a fine-grained GitHub token for the repository {r} only, with the permission Actions: read and write, and paste it here; it stays in this browser only.",
     mkToken:"Make a token on GitHub", nameL:"Your name (shown in the history)", tokenL:"GitHub token", connect:"Connect",
     connected:"Connected on this browser as {b}.", forget:"Forget", ro:"Read only.", needBoth:"Fill in your name and the token.",
     signedIn:"Signed in as {n}.", notSigned:"You are not signed in; this page is read only.", signIn:"Sign in",
     pTitle:{promote:"Promotion to production", rollback:"Rollback to {r}"},
     pStart:"Starting…", pQueued:"Waiting to start", pRun:"Running", pDone:"Done", pFail:"Failed", close:"Close",
     pDoneMsg:"The new version is live. The site and the figures on this page can take a minute or two to catch up; this page reloads them now and again in two minutes.",
     pFailMsg:"It stopped with an error. Open the run to see why.",
     pLost:"GitHub has not shown the run yet. Reload this page in a few minutes to see whether it went through.",
     pSlow:"GitHub limits how often this page may ask. Checking again in a minute.",
     e401gh:"GitHub did not accept the token. It may have expired: connect again.",
     e403gh:"The token may not start runs in this repository. It needs the permission Actions: read and write for this repository.",
     e401srv:"Your session has ended. Sign in again.", e403srv:"You are not a release manager.",
     eNet:"The request could not be sent. Check the connection and try again.", eOther:"The request was refused ({c}). {m}",
     loadFail:"The release information could not be loaded.", asOf:"Read: {t}.", reload:"Reload"},
 nl:{h:"Releases", lead:"Wijzigingen aan de site en aan de verzameling worden eerst op staging uitgeprobeerd. Zodra alle controles geslaagd zijn, zet u ze hier live. U kunt ook terugkeren naar een eerdere versie.",
     today:"vandaag", day1:"1 dag geleden", days:"{n} dagen geleden",
     prod:"Productie", live:"Open de live site", relN:"Versie {n}", noRel:"Nog geen versie vastgelegd", by:"door {b}", nowLive:"Nu live",
     kPromote:"Live gezet", kRollback:"Teruggezet naar {r}",
     stg:"Staging", noBuild:"Staging is nog niet gebouwd", built:"Versie {s}, gecontroleerd {w}",
     chk:{pipeline:"Verzameling en beoordeling", site:"Website", database:"Databank"}, passed:"geslaagd", failed:"mislukt", notRun:"niet uitgevoerd",
     preview:"Open de voorvertoning van staging", runLink:"Bekijk de controlerun", waitH:"Wijzigingen die wachten", one:"1 wijziging", many:"{n} wijzigingen",
     same:"Staging is gelijk aan productie. Er is niets om live te zetten.", affects:"Raakt aan: {a}",
     area:{pipeline:"verzameling en beoordeling", site:"website", db:"databank", runs:"automatische runs", ops:"releasehulpmiddelen", server:"app-server", other:"andere bestanden"},
     filesH:"Bestanden ({n})", fs:{M:"gewijzigd", A:"toegevoegd", D:"verwijderd", R:"hernoemd"},
     noteL:"Notitie voor de geschiedenis (optioneel)", promote:"Naar productie zetten",
     whyFail:"Live zetten kan niet: een controle op staging is mislukt. Het kan opnieuw zodra staging alle controles doorstaat.",
     whyRO:"Alleen lezen: verbind deze browser hierboven om live of terug te zetten.", whyBusy:"Er loopt een release. Wacht tot die klaar is.",
     whySign:"Meld u aan om live of terug te zetten.", whyDenied:"U bent geen releasebeheerder: u kunt kijken, maar niet live of terug zetten.",
     cfP:"Hiermee komen {n} op de live site, uit stagingversie {s}:", cfData:"De gegevens blijven onaangeroerd. De verzameling loopt gewoon door.", cfNote:"Notitie: {t}",
     yesP:"Ja, zet het live", cancel:"Annuleren", rb:"Hiernaar terugzetten",
     cfR:"Hiermee komt de code van versie {n} ({d}) weer op de live site. Latere wijzigingen worden weggenomen; de gegevens blijven zoals ze zijn. Het terugzetten wordt vastgelegd als een nieuwe versie.",
     yesR:"Ja, zet terug", histH:"Geschiedenis", openRun:"Open de run",
     connH:"Deze browser verbinden", connWhy:"Om vanaf deze pagina live of terug te zetten, maakt u een fine-grained GitHub-token voor alleen de repository {r}, met de toestemming Actions: read and write, en plakt u het hier; het blijft alleen in deze browser.",
     mkToken:"Maak een token op GitHub", nameL:"Uw naam (komt in de geschiedenis)", tokenL:"GitHub-token", connect:"Verbinden",
     connected:"Verbonden in deze browser als {b}.", forget:"Vergeten", ro:"Alleen lezen.", needBoth:"Vul uw naam en het token in.",
     signedIn:"Aangemeld als {n}.", notSigned:"U bent niet aangemeld; deze pagina is alleen te lezen.", signIn:"Aanmelden",
     pTitle:{promote:"Naar productie", rollback:"Terugzetten naar {r}"},
     pStart:"Wordt gestart…", pQueued:"Wacht om te starten", pRun:"Bezig", pDone:"Klaar", pFail:"Mislukt", close:"Sluiten",
     pDoneMsg:"De nieuwe versie is live. De site en de gegevens op deze pagina kunnen een minuut of twee achterlopen; deze pagina laadt ze nu en over twee minuten opnieuw.",
     pFailMsg:"Het is gestopt met een fout. Open de run om te zien waarom.",
     pLost:"GitHub toont de run nog niet. Laad deze pagina over enkele minuten opnieuw om te zien of het gelukt is.",
     pSlow:"GitHub beperkt hoe vaak deze pagina mag vragen. Over een minuut opnieuw.",
     e401gh:"GitHub aanvaardde het token niet. Misschien is het verlopen: verbind opnieuw.",
     e403gh:"Het token mag geen runs starten in deze repository. Het heeft de toestemming Actions: read and write voor deze repository nodig.",
     e401srv:"Uw sessie is afgelopen. Meld u opnieuw aan.", e403srv:"U bent geen releasebeheerder.",
     eNet:"Het verzoek kon niet worden verstuurd. Controleer de verbinding en probeer opnieuw.", eOther:"Het verzoek werd geweigerd ({c}). {m}",
     loadFail:"De gegevens over de releases konden niet worden geladen.", asOf:"Gelezen: {t}.", reload:"Opnieuw laden"},
 fr:{h:"Mises en production", lead:"Les modifications du site et de la collecte sont d'abord essayées en préproduction (staging). Lorsque tous les contrôles sont réussis, vous les mettez en ligne ici. Vous pouvez aussi revenir à une version antérieure.",
     today:"aujourd'hui", day1:"il y a 1 jour", days:"il y a {n} jours",
     prod:"Production", live:"Ouvrir le site en ligne", relN:"Version {n}", noRel:"Aucune version enregistrée pour l'instant", by:"par {b}", nowLive:"En ligne",
     kPromote:"Mise en ligne", kRollback:"Retour à {r}",
     stg:"Préproduction", noBuild:"La préproduction n'a pas encore été construite", built:"Version {s}, contrôlée {w}",
     chk:{pipeline:"Collecte et évaluation", site:"Site web", database:"Base de données"}, passed:"réussi", failed:"échoué", notRun:"non exécuté",
     preview:"Ouvrir l'aperçu de la préproduction", runLink:"Voir l'exécution des contrôles", waitH:"Modifications en attente", one:"1 modification", many:"{n} modifications",
     same:"La préproduction est identique à la production. Il n'y a rien à mettre en ligne.", affects:"Concerne : {a}",
     area:{pipeline:"collecte et évaluation", site:"site web", db:"base de données", runs:"exécutions automatiques", ops:"outils de mise en production", server:"serveur d'application", other:"autres fichiers"},
     filesH:"Fichiers ({n})", fs:{M:"modifié", A:"ajouté", D:"supprimé", R:"renommé"},
     noteL:"Note pour l'historique (facultatif)", promote:"Mettre en production",
     whyFail:"La mise en production n'est pas possible : un contrôle a échoué en préproduction. Elle le redevient dès que la préproduction réussit tous les contrôles.",
     whyRO:"Lecture seule : connectez ce navigateur ci-dessus pour mettre en production ou revenir en arrière.", whyBusy:"Une mise en production est en cours. Attendez qu'elle soit terminée.",
     whySign:"Connectez-vous pour mettre en production ou revenir en arrière.", whyDenied:"Vous n'êtes pas gestionnaire des mises en production : vous pouvez consulter, mais pas mettre en production ni revenir en arrière.",
     cfP:"Ceci met en ligne {n}, issues de la version {s} de la préproduction :", cfData:"Les données ne sont pas touchées. La collecte continue.", cfNote:"Note : {t}",
     yesP:"Oui, mettre en ligne", cancel:"Annuler", rb:"Revenir à cette version",
     cfR:"Ceci remet en ligne le code de la version {n} ({d}). Les modifications ultérieures sont retirées ; les données restent telles quelles. Le retour est enregistré comme une nouvelle version.",
     yesR:"Oui, revenir", histH:"Historique", openRun:"Ouvrir l'exécution",
     connH:"Connecter ce navigateur", connWhy:"Pour mettre en production ou revenir en arrière depuis cette page, créez un jeton GitHub à granularité fine pour le seul dépôt {r}, avec la permission Actions : read and write, et collez-le ici ; il reste uniquement dans ce navigateur.",
     mkToken:"Créer un jeton sur GitHub", nameL:"Votre nom (figure dans l'historique)", tokenL:"Jeton GitHub", connect:"Connecter",
     connected:"Connecté dans ce navigateur en tant que {b}.", forget:"Oublier", ro:"Lecture seule.", needBoth:"Indiquez votre nom et le jeton.",
     signedIn:"Connecté en tant que {n}.", notSigned:"Vous n'êtes pas connecté ; cette page est en lecture seule.", signIn:"Se connecter",
     pTitle:{promote:"Mise en production", rollback:"Retour à {r}"},
     pStart:"Démarrage…", pQueued:"En attente de démarrage", pRun:"En cours", pDone:"Terminé", pFail:"Échoué", close:"Fermer",
     pDoneMsg:"La nouvelle version est en ligne. Le site et les données de cette page peuvent avoir une minute ou deux de retard ; cette page les recharge maintenant et dans deux minutes.",
     pFailMsg:"L'opération s'est arrêtée sur une erreur. Ouvrez l'exécution pour en voir la raison.",
     pLost:"GitHub n'affiche pas encore l'exécution. Rechargez cette page dans quelques minutes pour voir si elle a abouti.",
     pSlow:"GitHub limite la fréquence des demandes de cette page. Nouvel essai dans une minute.",
     e401gh:"GitHub n'a pas accepté le jeton. Il a peut-être expiré : connectez-vous à nouveau.",
     e403gh:"Le jeton ne peut pas lancer d'exécutions dans ce dépôt. Il lui faut la permission Actions : read and write pour ce dépôt.",
     e401srv:"Votre session a pris fin. Connectez-vous à nouveau.", e403srv:"Vous n'êtes pas gestionnaire des mises en production.",
     eNet:"La demande n'a pas pu être envoyée. Vérifiez la connexion et réessayez.", eOther:"La demande a été refusée ({c}). {m}",
     loadFail:"Les informations sur les mises en production n'ont pas pu être chargées.", asOf:"Lu : {t}.", reload:"Recharger"}
};

var state = {lang:"en", build:null, releases:[], loaded:false, failed:false, readAt:null, confirm:null, note:"", rbnote:"", job:null, err:"", connOpen:false};
try { var sl = localStorage.getItem("slu-lang"); if (L[sl]) state.lang = sl; } catch (e) {}
function T(){ return L[state.lang]; }
function esc(s){ return String(s == null ? "" : s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }
function safeUrl(u){ return /^https?:\/\//i.test(u || "") ? u : "#"; }
function fmt(s, o){ return String(s).replace(/\{(\w+)\}/g, function(m, k){ return o[k] == null ? "" : o[k]; }); }
function store(k, v){ try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} }
function read(k){ try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }

// Dates: d/m/yy, "today", "1 day ago", "n days ago" within a week; times in Belgian time
function bday(d){ return new Date(d).toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"}); }
function dmy(d){ var p = String(d).slice(0,10).split("-"); return p.length < 3 ? "" : parseInt(p[2],10)+"/"+parseInt(p[1],10)+"/"+p[0].slice(2); }
function when(iso){
  if (!iso || isNaN(new Date(iso).getTime())) return "";
  var t = T(), day = bday(iso), n = Math.round((new Date(bday(Date.now())+"T00:00:00Z") - new Date(day+"T00:00:00Z")) / 86400000);
  var hm = new Date(iso).toLocaleTimeString("en-GB", {hour:"2-digit", minute:"2-digit", timeZone:"Europe/Brussels"});
  return (n <= 0 ? t.today : n === 1 ? t.day1 : n < 7 ? fmt(t.days, {n:n}) : dmy(day)) + ", " + hm;
}
function relName(id){ var m = /(\d+)$/.exec(String(id || "")); return m ? fmt(T().relN, {n:m[1]}) : String(id || ""); }
function changes(n){ return n === 1 ? T().one : fmt(T().many, {n:n}); }

/* ---- Authorization adapter: swap or extend here ---- */
var Auth = {
  mode: "github", me: null, denied: false,
  detect: function(){
    var self = this;
    if (/\.github\.io$/i.test(location.hostname) || location.protocol === "file:") return Promise.resolve(self.mode);
    return fetch("/auth/me", {credentials:"same-origin", cache:"no-store", headers:{Accept:"application/json"}})
      .then(function(r){ return r.ok ? r.json() : null; })
      .then(function(j){ if (j && typeof j === "object" && "signed_in" in j){ self.mode = "server"; self.me = j; } return self.mode; })
      .catch(function(){ return self.mode; });
  },
  token: function(){ return this.mode === "github" ? read(K_TOKEN) : ""; },
  by: function(){ return this.mode === "server" ? ((this.me && (this.me.name || this.me.email)) || "") : read(K_BY); },
  canAct: function(){ return this.mode === "server" ? !!(this.me && this.me.signed_in) && !this.denied : !!(this.token() && this.by()); },
  loginUrl: function(){ return "/auth/login?next=" + encodeURIComponent(location.pathname); },
  links: function(){ return this.mode === "server" ? {live:SITE, preview:SITE+"staging/"} : {live:"./", preview:"staging/"}; },
  ghHeaders: function(){ var h = {Accept:"application/vnd.github+json"}, k = this.token(); if (k) h.Authorization = "Bearer " + k; return h; },
  load: function(){
    if (this.mode === "server")
      return getJSON("./state").then(function(s){ s = s || {}; return {build:s.build || null, releases:s.releases || null}; });
    return Promise.all([getJSON("staging/build.json"), getJSON("ops/releases.json")]).then(function(a){ return {build:a[0], releases:a[1]}; });
  },
  // kind: "promote" | "rollback"; p: {sha} or {release}, plus note. Resolves {ok} or {ok:false, msg}.
  start: function(kind, p){
    var t = T(), self = this;
    if (this.mode === "server"){
      var body = kind === "promote" ? {sha:p.sha, note:p.note} : {release:p.release, note:p.note};
      return fetch("./" + kind, {method:"POST", credentials:"same-origin", headers:{"Content-Type":"application/json", Accept:"application/json"}, body:JSON.stringify(body)})
        .then(function(r){
          if (r.ok) return {ok:true};
          if (r.status === 403){ self.denied = true; return {ok:false, msg:t.e403srv}; }
          if (r.status === 401){ if (self.me) self.me.signed_in = false; return {ok:false, msg:t.e401srv}; }
          return r.json().catch(function(){ return {}; }).then(function(j){ return {ok:false, msg:fmt(t.eOther, {c:r.status, m:j.error || j.message || ""})}; });
        }, function(){ return {ok:false, msg:t.eNet}; });
    }
    var inputs = kind === "promote" ? {sha:p.sha, by:this.by(), note:p.note} : {release:p.release, by:this.by(), note:p.note};
    var h = this.ghHeaders(); h["Content-Type"] = "application/json";
    return fetch(GH + "/actions/workflows/" + WF[kind] + "/dispatches", {method:"POST", headers:h, body:JSON.stringify({ref:"main", inputs:inputs})})
      .then(function(r){
        if (r.ok) return {ok:true};
        if (r.status === 401) return {ok:false, msg:t.e401gh};
        if (r.status === 403 || r.status === 404) return {ok:false, msg:t.e403gh};
        return r.json().catch(function(){ return {}; }).then(function(j){ return {ok:false, msg:fmt(t.eOther, {c:r.status, m:j.message || ""})}; });
      }, function(){ return {ok:false, msg:t.eNet}; });
  }
};

function getJSON(url){
  return fetch(url + (url.indexOf("?") < 0 ? "?" : "&") + "t=" + Date.now(), {cache:"no-store", credentials:"same-origin"})
    .then(function(r){ if (r.status === 404) return null; if (!r.ok) throw new Error(r.status); return r.json(); });
}
function loadState(){
  return Auth.load().then(function(s){
    state.build = s.build && s.build.sha ? s.build : null;
    state.releases = (s.releases && s.releases.releases) || [];
    state.loaded = true; state.failed = false; state.readAt = new Date().toISOString();
  }).catch(function(){ state.failed = true; state.loaded = true; }).then(drawAll);
}

/* ---- Runs on GitHub: progress after a click ---- */
function listRuns(kind){
  // on the app server the page may only talk to its own origin (Content-Security-Policy)
  if (Auth.mode === "server")
    return fetch("./run-status?workflow=" + kind + "&t=" + Date.now(), {credentials:"same-origin", cache:"no-store", headers:{Accept:"application/json"}})
      .then(function(r){ if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function(j){ return j.runs || []; });
  return fetch(GH + "/actions/workflows/" + WF[kind] + "/runs?per_page=5&t=" + Date.now(), {headers:Auth.ghHeaders(), cache:"no-store"})
    .then(function(r){ if (r.status === 403 || r.status === 429){ var e = new Error("limit"); e.limit = true; throw e; } if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function(j){ return j.workflow_runs || []; });
}
function busy(){ var j = state.job; return !!(j && (j.status === "starting" || j.status === "queued" || j.status === "in_progress")); }
function poll(){
  var j = state.job; if (!j || !busy()) return;
  listRuns(j.kind).then(function(runs){
    if (state.job !== j) return;
    j.slow = false;
    var run = null;
    runs.forEach(function(r){
      if (run) return;
      if (j.id ? r.id === j.id : (!j.known[r.id] && new Date(r.created_at).getTime() >= j.t0 - 120000)) run = r;
    });
    if (run){
      j.id = run.id; j.url = run.html_url;
      j.status = run.status !== "completed" ? (run.status === "in_progress" ? "in_progress" : "queued") : (run.conclusion === "success" ? "success" : "failure");
    } else if (Date.now() - j.t0 > 180000) j.status = "lost";
    drawProg();
    if (j.status === "success"){ if (j.kind === "promote" && j.sha) state.promotedSha = j.sha; loadState(); setTimeout(loadState, LAG); setTimeout(loadState, 2 * LAG); }
    else if (j.status === "failure" || j.status === "lost") drawAll();
    else setTimeout(poll, Auth.token() ? POLL : POLL * 3);
  }).catch(function(e){
    if (state.job !== j) return;
    j.slow = !!e.limit; drawProg(); setTimeout(poll, e.limit ? POLL * 12 : POLL * 3);
  });
}
function begin(kind, p){
  state.confirm = null; state.err = "";
  var j = state.job = {kind:kind, target:p.release || "", sha:p.sha || "", status:"starting", known:{}, t0:Date.now(), id:null, url:""};
  drawAll();
  var pg = document.getElementById("prog"); if (pg.scrollIntoView) pg.scrollIntoView({block:"center", behavior:"smooth"});
  listRuns(kind).then(function(runs){ runs.forEach(function(r){ j.known[r.id] = 1; }); }, function(){})
    .then(function(){ return Auth.start(kind, p); })
    .then(function(res){
      if (state.job !== j) return;
      if (!res.ok){ state.job = null; state.err = res.msg; drawAll(); return; }
      state.note = ""; state.rbnote = "";
      setTimeout(poll, Math.min(POLL, 3000));
    });
}
// On opening the page: if a promotion or rollback is already running, follow it
function attachRunning(){
  ["promote", "rollback"].forEach(function(kind){
    listRuns(kind).then(function(runs){
      var r = runs.filter(function(x){ return x.status !== "completed"; })[0];
      if (!r || state.job) return;
      state.job = {kind:kind, target:"", status:r.status === "in_progress" ? "in_progress" : "queued", known:{}, t0:Date.now(), id:r.id, url:r.html_url};
      drawAll(); setTimeout(poll, POLL);
    }, function(){});
  });
}

/* ---- Drawing ---- */
function chrome(){
  var t = T(); document.documentElement.lang = state.lang; document.title = t.h + " · Sertius Legal Update";
  document.getElementById("h").textContent = t.h; document.getElementById("lead").textContent = t.lead;
  document.getElementById("brand").setAttribute("href", Auth.links().live);
  document.getElementById("langs").innerHTML = ["en","nl","fr"].map(function(l){ return '<button type="button" data-lang="'+l+'" aria-pressed="'+(l === state.lang)+'">'+l.toUpperCase()+'</button>'; }).join("");
}
function drawAcct(){
  var t = T(), h = "";
  if (Auth.mode === "server"){
    var me = Auth.me || {};
    h = me.signed_in ? '<span>'+esc(fmt(t.signedIn, {n:me.name || me.email || ""}))+'</span>'+(Auth.denied ? '<span>'+esc(t.whyDenied)+'</span>' : '')
                     : '<span>'+esc(t.notSigned)+'</span><a href="'+esc(Auth.loginUrl())+'">'+esc(t.signIn)+'</a>';
  } else if (Auth.token() && Auth.by() && !state.connOpen){
    h = '<span>'+esc(fmt(t.connected, {b:Auth.by()}))+'</span><button type="button" class="linkbtn" data-act="forget">'+esc(t.forget)+'</button>';
  } else if (!state.connOpen){
    h = '<span>'+esc(t.ro)+'</span><button type="button" class="linkbtn" data-act="open-conn">'+esc(t.connH)+'</button>';
  } else {
    h = '<p>'+esc(fmt(t.connWhy, {r:REPO}))+' <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">'+esc(t.mkToken)+'</a></p>'+
      '<form id="conn" autocomplete="off"><div><label for="cby">'+esc(t.nameL)+'</label><input id="cby" type="text" value="'+esc(Auth.by())+'"></div>'+
      '<div><label for="ctok">'+esc(t.tokenL)+'</label><input id="ctok" type="password" spellcheck="false"></div>'+
      '<div style="display:flex;gap:8px"><button type="submit" class="btn">'+esc(t.connect)+'</button><button type="button" class="btn ghost" data-act="close-conn">'+esc(t.cancel)+'</button></div></form>'+
      (state.connErr ? '<p class="why">'+esc(state.connErr)+'</p>' : '');
  }
  document.getElementById("acct").innerHTML = '<div class="acct">'+h+'</div>';
}
function drawProg(){
  var t = T(), j = state.job, el = document.getElementById("prog");
  if (!j){ el.innerHTML = ""; return; }
  var map = {starting:["run", t.pStart, "v-run"], queued:["run", t.pQueued, "v-wait"], in_progress:["run", t.pRun, "v-run"], success:["ok", t.pDone, "v-ok"], failure:["bad", t.pFail, "v-bad"], lost:["", t.pRun, "v-wait"]};
  var m = map[j.status] || map.starting, title = fmt(t.pTitle[j.kind], {r:relName(j.target)});
  var msg = j.status === "success" ? t.pDoneMsg : j.status === "failure" ? t.pFailMsg : j.status === "lost" ? t.pLost : j.slow ? t.pSlow : "";
  el.innerHTML = '<div class="prog '+m[0]+'"><b>'+esc(title)+'</b><span class="v '+m[2]+'">'+esc(m[1])+'</span>'+
    (j.url ? '<a href="'+esc(safeUrl(j.url))+'" target="_blank" rel="noopener">'+esc(t.openRun)+'</a>' : '')+
    (busy() ? '' : '<button type="button" class="linkbtn" data-act="close-job" style="margin-left:auto">'+esc(t.close)+'</button>')+
    (msg ? '<p>'+esc(msg)+'</p>' : '')+'</div>';
}
function area(path){
  if (/^pipeline\//.test(path)) return "pipeline";
  if (/^site\//.test(path) || /^[^\/]+\.html$/.test(path)) return "site";
  if (/^db\//.test(path)) return "db";
  if (/^\.github\//.test(path)) return "runs";
  if (/^ops\//.test(path)) return "ops";
  if (/^server\//.test(path)) return "server";
  return "other";
}
function checksFailed(b){
  if (!b.passed) return true;
  var c = b.checks || {};
  return ["pipeline","site","database"].some(function(k){ return c[k] !== "passed"; });
}
function nothingWaiting(b){
  var cur = state.releases[0];
  return !(b.commits && b.commits.length) || !!(cur && cur.staging_sha && cur.staging_sha === b.sha) || state.promotedSha === b.sha;
}
function whyNot(){
  var t = T();
  if (busy()) return t.whyBusy;
  if (Auth.mode === "server") return !(Auth.me && Auth.me.signed_in) ? t.whySign : Auth.denied ? t.whyDenied : "";
  return Auth.canAct() ? "" : t.whyRO;
}
function viewProd(){
  var t = T(), cur = state.releases[0], lk = Auth.links(), h = '<section class="card" id="prod"><h2>'+esc(t.prod)+'</h2>';
  if (!cur) h += '<p class="empty">'+esc(t.noRel)+'</p>';
  else h += '<p class="big">'+esc(relName(cur.number || cur.id))+'</p><p class="meta">'+esc([when(cur.at), cur.by ? fmt(t.by, {b:cur.by}) : ""].filter(Boolean).join(" · "))+
    (cur.kind === "rollback" ? ' · '+esc(fmt(t.kRollback, {r:relName(cur.restores)})) : '')+'</p>'+(cur.note ? '<p class="note">'+esc(cur.note)+'</p>' : '');
  return h + '<p class="links"><a href="'+esc(lk.live)+'" target="_blank" rel="noopener">'+esc(t.live)+'</a></p></section>';
}
function viewStaging(){
  var t = T(), b = state.build, lk = Auth.links(), h = '<section class="card" id="stg"><h2>'+esc(t.stg)+'</h2>';
  if (!b) return h + '<p class="empty">'+esc(t.noBuild)+'</p></section>';
  var c = b.checks || {};
  h += '<p class="meta">'+esc(fmt(t.built, {s:b.short || String(b.sha).slice(0,7), w:when(b.built_at)}))+'</p>';
  h += '<ul class="checks">'+["pipeline","site","database"].map(function(k){
    var v = c[k], cls = v === "passed" ? "v-ok" : v === "failed" ? "v-bad" : "v-off";
    return '<li>'+esc(t.chk[k])+'<span class="v '+cls+'">'+esc(v === "passed" ? t.passed : v === "failed" ? t.failed : t.notRun)+'</span></li>';
  }).join("")+'</ul>';
  h += '<p class="links"><a href="'+esc(lk.preview)+'" target="_blank" rel="noopener">'+esc(t.preview)+'</a>'+(b.run_url ? '<a href="'+esc(safeUrl(b.run_url))+'" target="_blank" rel="noopener">'+esc(t.runLink)+'</a>' : '')+'</p>';
  if (nothingWaiting(b)) return h + '<p class="same">'+esc(t.same)+'</p></section>';
  var commits = b.commits || [], files = b.files || [], areas = [];
  files.forEach(function(f){ var a = area(f.path); if (areas.indexOf(a) < 0) areas.push(a); });
  h += '<h3>'+esc(t.waitH)+' · '+esc(changes(commits.length))+'</h3>';
  if (areas.length) h += '<p class="meta">'+esc(fmt(t.affects, {a:areas.map(function(a){ return t.area[a]; }).join(", ")}))+'</p>';
  h += '<ul class="list">'+commits.map(function(m){
    return '<li>'+esc(m.message)+'<span class="m">'+esc([m.author, when(m.date), m.short].filter(Boolean).join(" · "))+'</span></li>'; }).join("")+'</ul>';
  if (files.length) h += '<details><summary>'+esc(fmt(t.filesH, {n:files.length}))+'</summary><ul class="list files">'+files.map(function(f){
    return '<li><span class="fs">'+esc(t.fs[f.status] || f.status)+'</span><code>'+esc(f.path)+'</code></li>'; }).join("")+'</ul></details>';
  // Promote
  h += '<div class="act" id="promote-area">';
  var failed = checksFailed(b), why = failed ? t.whyFail : whyNot();
  if (state.confirm === "promote" && !why){
    h += '<div class="confirm" id="cf-promote"><p>'+esc(fmt(t.cfP, {n:changes(commits.length), s:b.short || String(b.sha).slice(0,7)}))+'</p><ul>'+
      commits.map(function(m){ return '<li>'+esc(m.message)+'</li>'; }).join("")+'</ul><p>'+esc(t.cfData)+'</p>'+
      (state.note ? '<p>'+esc(fmt(t.cfNote, {t:state.note}))+'</p>' : '')+
      '<div class="row"><button type="button" class="btn" data-act="do-promote">'+esc(t.yesP)+'</button><button type="button" class="btn ghost" data-act="cancel">'+esc(t.cancel)+'</button></div></div>';
  } else {
    h += '<div class="row"><div><label for="note">'+esc(t.noteL)+'</label><input id="note" type="text" maxlength="300" value="'+esc(state.note)+'"'+(why ? ' disabled' : '')+'></div>'+
      '<button type="button" class="btn" id="promote" data-act="promote"'+(why ? ' disabled' : '')+'>'+esc(t.promote)+'</button></div>'+
      (why ? '<p class="why" id="why">'+esc(why)+'</p>' : '');
  }
  return h + '</div></section>';
}
function viewHistory(){
  var t = T(), rs = state.releases, h = '<section class="card" id="hist"><h2>'+esc(t.histH)+'</h2>';
  if (!rs.length) return h + '<p class="empty">'+esc(t.noRel)+'</p></section>';
  var why = whyNot();
  h += '<ul class="list hist">'+rs.map(function(r, i){
    var cf = state.confirm === "rb:" + r.id && !why, cm = r.commits || [];
    var x = '<li data-release="'+esc(r.id)+'"><div class="top"><b>'+esc(relName(r.number || r.id))+'</b>'+
      '<span class="v '+(r.kind === "rollback" ? 'v-wait' : 'v-off')+'">'+esc(r.kind === "rollback" ? fmt(t.kRollback, {r:relName(r.restores)}) : t.kPromote)+'</span>'+
      (i === 0 ? '<span class="v v-ok">'+esc(t.nowLive)+'</span>' : '')+
      (i > 0 && !cf ? '<button type="button" class="btn ghost small rb" data-act="rollback" data-id="'+esc(r.id)+'"'+(why ? ' disabled title="'+esc(why)+'"' : '')+'>'+esc(t.rb)+'</button>' : '')+'</div>'+
      '<span class="m">'+esc([when(r.at), r.by ? fmt(t.by, {b:r.by}) : ""].filter(Boolean).join(" · "))+
      (r.run_url ? ' · <a href="'+esc(safeUrl(r.run_url))+'" target="_blank" rel="noopener">'+esc(t.openRun)+'</a>' : '')+'</span>'+
      (r.note ? '<p class="note">'+esc(r.note)+'</p>' : '')+
      (cm.length ? '<details><summary>'+esc(changes(cm.length))+'</summary><ul class="list files">'+cm.map(function(m){
        return '<li><span class="fs">'+esc(m.short || "")+'</span>'+esc(m.message)+'</li>'; }).join("")+'</ul></details>' : '');
    if (cf) x += '<div class="confirm" id="cf-rollback"><p>'+esc(fmt(t.cfR, {n:String(r.number || r.id), d:dmy(bday(r.at))}))+'</p>'+
      '<label for="rbnote" class="meta">'+esc(t.noteL)+'</label><input id="rbnote" type="text" maxlength="300" value="'+esc(state.rbnote)+'">'+
      '<div class="row"><button type="button" class="btn" data-act="do-rollback" data-id="'+esc(r.id)+'">'+esc(t.yesR)+'</button><button type="button" class="btn ghost" data-act="cancel">'+esc(t.cancel)+'</button></div></div>';
    return x + '</li>';
  }).join("")+'</ul>';
  if (why && rs.length > 1) h += '<p class="why">'+esc(why)+'</p>';
  return h + '</section>';
}
function drawAll(){
  var t = T(); chrome(); drawAcct(); drawProg();
  document.getElementById("err").innerHTML = state.err ? '<div class="err">'+esc(state.err)+'</div>' : "";
  var out = document.getElementById("out");
  if (!state.loaded){ out.innerHTML = ""; return; }
  if (state.failed){ out.innerHTML = '<div class="err">'+esc(t.loadFail)+' <button type="button" class="linkbtn" data-act="reload">'+esc(t.reload)+'</button></div>'; return; }
  out.innerHTML = '<p class="asof"><span>'+esc(fmt(t.asOf, {t:when(state.readAt)}))+'</span><button type="button" class="linkbtn" data-act="reload">'+esc(t.reload)+'</button></p>'+
    viewProd() + viewStaging() + viewHistory();
}

document.addEventListener("click", function(e){
  var b = e.target.closest ? e.target.closest("button") : null; if (!b || b.disabled) return;
  var a = b.dataset.act;
  if (b.dataset.lang){ state.lang = b.dataset.lang; store("slu-lang", state.lang); drawAll(); return; }
  if (a === "promote"){ state.confirm = "promote"; state.err = ""; drawAll(); var y = document.querySelector('[data-act="do-promote"]'); if (y) y.focus(); }
  else if (a === "rollback"){ state.confirm = "rb:" + b.dataset.id; state.rbnote = ""; state.err = ""; drawAll(); var z = document.getElementById("rbnote"); if (z) z.focus(); }
  else if (a === "cancel"){ state.confirm = null; drawAll(); }
  else if (a === "do-promote" && state.build){ b.disabled = true; begin("promote", {sha:state.build.sha, note:state.note}); }
  else if (a === "do-rollback"){ b.disabled = true; begin("rollback", {release:b.dataset.id, note:state.rbnote}); }
  else if (a === "open-conn"){ state.connOpen = true; state.connErr = ""; drawAll(); var c = document.getElementById(Auth.by() ? "ctok" : "cby"); if (c) c.focus(); }
  else if (a === "close-conn"){ state.connOpen = false; drawAll(); }
  else if (a === "forget"){ store(K_TOKEN, null); state.confirm = null; drawAll(); }
  else if (a === "close-job"){ state.job = null; drawAll(); }
  else if (a === "reload"){ state.err = ""; loadState(); }
});
document.addEventListener("submit", function(e){
  if (e.target.id !== "conn") return;
  e.preventDefault();
  var by = document.getElementById("cby").value.trim(), tok = document.getElementById("ctok").value.trim();
  if (!by || !tok){ state.connErr = T().needBoth; drawAll(); return; }
  store(K_BY, by); store(K_TOKEN, tok); state.connOpen = false; state.connErr = ""; drawAll();
});
document.addEventListener("input", function(e){ if (e.target.id === "note") state.note = e.target.value; else if (e.target.id === "rbnote") state.rbnote = e.target.value; });

drawAll();
Auth.detect().then(function(){ drawAll(); return loadState(); }).then(attachRunning);
