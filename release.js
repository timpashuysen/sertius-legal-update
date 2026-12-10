/* Release page logic; loaded by release.html. Kept out of the HTML so the app server can forbid inline scripts.
   Three stages: dev -> staging -> production (main). Reads dev/build.json, staging/build.json and
   ops/releases.json, and starts promote.yml (from dev or staging) and rollback.yml.
   Contract: ops/RELEASE.md and ops/release.py. The two ways of signing and starting are in the Auth object below. */
var REPO = "timpashuysen/sertius-legal-update";
var GH = "https://api.github.com/repos/" + REPO;
var SITE = "https://timpashuysen.github.io/sertius-legal-update/";
// Where each stage runs. The one place to change an address (production gets a sertius.be name later).
// app: the app server on Scaleway (sign-in, staff pages); site: the public site and its previews on GitHub Pages.
var ADDRESSES = {
  production: {app:"https://sertiusproduction9c690470-web.functions.fnc.fr-par.scw.cloud/", site:SITE},
  staging:    {app:"https://sertiusstaging207e4a71-web.functions.fnc.fr-par.scw.cloud/", site:SITE + "staging/"},
  dev:        {app:"https://sertiusdev941a1b4e-web.functions.fnc.fr-par.scw.cloud/", site:SITE + "dev/"}
};
var WF = {promote:"promote.yml", rollback:"rollback.yml"};
var POLL = window.SLU_POLL_MS || 5000, LAG = window.SLU_LAG_MS || 60000;
var K_TOKEN = "slu-release-token", K_BY = "slu-release-by";
var STAGES = ["dev", "staging"];                 // the stages that can be promoted, in order
var NEXT = {dev:"staging", staging:"production"};
var KNOWN_CHECKS = ["pipeline", "site", "database", "security", "review"];
var AUTO = "automatic check";                    // "by" of a rollback the system did after a failed live check

var L = {
 en:{h:"Releases", lead:"Every change goes through three stages. It is built and checked on dev, tried out on staging, and then put live in production. A change moves up one stage at a time, and only when all its checks pass. You can also go back to an earlier release.",
     today:"today", day1:"1 day ago", days:"{n} days ago",
     st:{dev:"Dev", staging:"Staging", production:"Production"},
     live:"Open the live site", relN:"Release {n}", stgN:"Staging {n}", noRel:"No release recorded yet", by:"by {b}", byAuto:"by the automatic check", nowLive:"Live now",
     kStg:"Dev → Staging", kProd:"Staging → Production", kRollback:"Rolled back to {r}", autoRb:"Automatic rollback",
     autoWhy:"The live site failed its check after the previous release, so the system put {r} back by itself.",
     lc:{passed:"Live check passed", failed:"Live check failed", pending:"Live check pending"}, lcRun:"See the live check",
     noBuild:{dev:"Dev has not been built yet.", staging:"Staging has not been built yet."}, built:"Version {s}, checked {w}",
     chk:{pipeline:"Collection and assessment", site:"Website", database:"Database", security:"Known vulnerabilities", review:"Code review"},
     passed:"passed", failed:"failed", notRun:"not run",
     preview:{dev:"Open the dev preview", staging:"Open the staging preview"}, runLink:"See the check run", addr:{app:"App server", site:"Public site"}, 
     tile:{ready:"Ready to promote", blocked:"Cannot be promoted", same:"Nothing waiting", none:"Not built yet"},
     revH:"Code review", rev:{pass:"No concerns", concerns:"Worth a look", block:"Blocked", not_run:"Review did not run"},
     findH:"Findings ({n})", sev:{high:"high", medium:"medium", low:"low"},
     waitH:"Changes waiting", one:"1 change", many:"{n} changes",
     same:{dev:"Dev is the same as staging. There is nothing to promote.", staging:"Staging is the same as production. There is nothing to put live."},
     affects:"Affects: {a}",
     area:{pipeline:"collection and assessment", site:"website", db:"database", runs:"automatic runs", ops:"release tools", server:"app server", other:"other files"},
     filesH:"Files ({n})", fs:{M:"changed", A:"added", D:"removed", R:"renamed"},
     noteL:"Note for the release log (optional)", promote:{dev:"Promote to staging", staging:"Promote to production"},
     whyCheck:"Promoting is not possible: the check “{c}” failed. It becomes possible again once all checks pass.",
     whyChecks:"Promoting is not possible: these checks failed: {c}. It becomes possible again once all checks pass.",
     whyFail:"Promoting is not possible: not all checks have passed. It becomes possible again once they do.",
     whyBlock:"Promoting is not possible: the code review blocked this change. See its findings above; a corrected change is checked again.",
     whyNoRev:"Promoting is not possible: the code review did not run. It is tried again with the next check.",
     whyRO:"Read only: connect this browser above to promote or roll back.", whyBusy:"A release is running. Wait until it has finished.",
     whySign:"Sign in to promote or roll back.", whyDenied:"You are not a release manager, so you can look but not promote or roll back.",
     cfP:{dev:"This moves {n} from dev version {s} to staging:", staging:"This puts {n} on the live site, from staging version {s}:"},
     cfData:{dev:"Production is not touched. Staging is checked again with these changes.", staging:"Data is not touched. The collection keeps running."},
     notesH:"Release notes (draft)", noNotes:"No release notes yet.", custH:"For customers", noCust:"No changes customers will notice.", techH:"Technical notes",
     yesP:{dev:"Yes, move it to staging", staging:"Yes, put it live"}, cancel:"Cancel", rb:"Roll back to this",
     cfR:"This puts the code of release {n} ({d}) back on the live site. Changes made after it are taken off; the data stays as it is. The rollback is recorded as a new release.",
     yesR:"Yes, roll back", logH:"Release log", fAll:"All", fProd:"Production only", openRun:"Open the run",
     connH:"Connect this browser", connWhy:"To promote or roll back from this page, make a fine-grained GitHub token for the repository {r} only, with the permission Actions: read and write, and paste it here; it stays in this browser only.",
     mkToken:"Make a token on GitHub", nameL:"Your name (shown in the release log)", tokenL:"GitHub token", connect:"Connect",
     connected:"Connected on this browser as {b}.", forget:"Forget", ro:"Read only.", needBoth:"Fill in your name and the token.",
     signedIn:"Signed in as {n}.", notSigned:"You are not signed in; this page is read only.", signIn:"Sign in",
     pTitle:{dev:"Promotion to staging", staging:"Promotion to production", any:"Promotion", rollback:"Rollback to {r}"},
     pStart:"Starting…", pQueued:"Waiting to start", pRun:"Running", pDone:"Done", pFail:"Failed", close:"Close",
     pDoneMsg:{staging:"The new version is live. The site and the figures on this page can take a minute or two to catch up; this page reloads them now and again in two minutes.",
               dev:"The changes are on staging. Staging is checked again now; its results appear on this page when that run has finished."},
     pFailMsg:"It stopped with an error. Open the run to see why.",
     pFailProd:"If the live site failed its check, production was put back to the previous release by itself: see the release log.",
     pLost:"GitHub has not shown the run yet. Reload this page in a few minutes to see whether it went through.",
     pSlow:"GitHub limits how often this page may ask. Checking again in a minute.",
     e401gh:"GitHub did not accept the token. It may have expired: connect again.",
     e403gh:"The token may not start runs in this repository. It needs the permission Actions: read and write for this repository.",
     e401srv:"Your session has ended. Sign in again.", e403srv:"You are not a release manager.",
     eNet:"The request could not be sent. Check the connection and try again.", eOther:"The request was refused ({c}). {m}",
     loadFail:"The release information could not be loaded.", asOf:"Read: {t}.", reload:"Reload"},
 nl:{h:"Releases", lead:"Elke wijziging doorloopt drie stappen. Ze wordt gebouwd en gecontroleerd op dev, uitgeprobeerd op staging en daarna live gezet in productie. Een wijziging gaat telkens één stap verder, en alleen als al haar controles geslaagd zijn. U kunt ook terugkeren naar een eerdere versie.",
     today:"vandaag", day1:"1 dag geleden", days:"{n} dagen geleden",
     st:{dev:"Dev", staging:"Staging", production:"Productie"},
     live:"Open de live site", relN:"Versie {n}", stgN:"Staging {n}", noRel:"Nog geen versie vastgelegd", by:"door {b}", byAuto:"door de automatische controle", nowLive:"Nu live",
     kStg:"Dev → Staging", kProd:"Staging → Productie", kRollback:"Teruggezet naar {r}", autoRb:"Automatisch teruggezet",
     autoWhy:"De live site doorstond haar controle niet na de vorige versie, dus heeft het systeem {r} zelf teruggezet.",
     lc:{passed:"Livecontrole geslaagd", failed:"Livecontrole mislukt", pending:"Livecontrole volgt nog"}, lcRun:"Bekijk de livecontrole",
     noBuild:{dev:"Dev is nog niet gebouwd.", staging:"Staging is nog niet gebouwd."}, built:"Versie {s}, gecontroleerd {w}",
     chk:{pipeline:"Verzameling en beoordeling", site:"Website", database:"Databank", security:"Bekende kwetsbaarheden", review:"Codenazicht"},
     passed:"geslaagd", failed:"mislukt", notRun:"niet uitgevoerd",
     preview:{dev:"Open de voorvertoning van dev", staging:"Open de voorvertoning van staging"}, runLink:"Bekijk de controlerun", addr:{app:"Appserver", site:"Publieke site"}, 
     tile:{ready:"Klaar om door te zetten", blocked:"Kan niet door", same:"Niets dat wacht", none:"Nog niet gebouwd"},
     revH:"Codenazicht", rev:{pass:"Geen bedenkingen", concerns:"Het bekijken waard", block:"Geblokkeerd", not_run:"Nazicht niet uitgevoerd"},
     findH:"Bevindingen ({n})", sev:{high:"hoog", medium:"middel", low:"laag"},
     waitH:"Wijzigingen die wachten", one:"1 wijziging", many:"{n} wijzigingen",
     same:{dev:"Dev is gelijk aan staging. Er is niets om door te zetten.", staging:"Staging is gelijk aan productie. Er is niets om live te zetten."},
     affects:"Raakt aan: {a}",
     area:{pipeline:"verzameling en beoordeling", site:"website", db:"databank", runs:"automatische runs", ops:"releasehulpmiddelen", server:"app-server", other:"andere bestanden"},
     filesH:"Bestanden ({n})", fs:{M:"gewijzigd", A:"toegevoegd", D:"verwijderd", R:"hernoemd"},
     noteL:"Notitie voor het releaselogboek (optioneel)", promote:{dev:"Naar staging zetten", staging:"Naar productie zetten"},
     whyCheck:"Doorzetten kan niet: de controle ‘{c}’ is mislukt. Het kan opnieuw zodra alle controles geslaagd zijn.",
     whyChecks:"Doorzetten kan niet: deze controles zijn mislukt: {c}. Het kan opnieuw zodra alle controles geslaagd zijn.",
     whyFail:"Doorzetten kan niet: niet alle controles zijn geslaagd. Het kan opnieuw zodra ze dat wel zijn.",
     whyBlock:"Doorzetten kan niet: het codenazicht heeft deze wijziging geblokkeerd. Zie de bevindingen hierboven; een verbeterde wijziging wordt opnieuw gecontroleerd.",
     whyNoRev:"Doorzetten kan niet: het codenazicht is niet uitgevoerd. Het wordt bij de volgende controle opnieuw geprobeerd.",
     whyRO:"Alleen lezen: verbind deze browser hierboven om door of terug te zetten.", whyBusy:"Er loopt een release. Wacht tot die klaar is.",
     whySign:"Meld u aan om door of terug te zetten.", whyDenied:"U bent geen releasebeheerder: u kunt kijken, maar niet door of terug zetten.",
     cfP:{dev:"Hiermee gaan {n} van devversie {s} naar staging:", staging:"Hiermee komen {n} op de live site, uit stagingversie {s}:"},
     cfData:{dev:"Productie blijft onaangeroerd. Staging wordt met deze wijzigingen opnieuw gecontroleerd.", staging:"De gegevens blijven onaangeroerd. De verzameling loopt gewoon door."},
     notesH:"Releasenota's (ontwerp)", noNotes:"Nog geen releasenota's.", custH:"Voor klanten", noCust:"Geen wijzigingen die klanten zullen merken.", techH:"Technische nota's",
     yesP:{dev:"Ja, zet het naar staging", staging:"Ja, zet het live"}, cancel:"Annuleren", rb:"Hiernaar terugzetten",
     cfR:"Hiermee komt de code van versie {n} ({d}) weer op de live site. Latere wijzigingen worden weggenomen; de gegevens blijven zoals ze zijn. Het terugzetten wordt vastgelegd als een nieuwe versie.",
     yesR:"Ja, zet terug", logH:"Releaselogboek", fAll:"Alles", fProd:"Alleen productie", openRun:"Open de run",
     connH:"Deze browser verbinden", connWhy:"Om vanaf deze pagina door of terug te zetten, maakt u een fine-grained GitHub-token voor alleen de repository {r}, met de toestemming Actions: read and write, en plakt u het hier; het blijft alleen in deze browser.",
     mkToken:"Maak een token op GitHub", nameL:"Uw naam (komt in het releaselogboek)", tokenL:"GitHub-token", connect:"Verbinden",
     connected:"Verbonden in deze browser als {b}.", forget:"Vergeten", ro:"Alleen lezen.", needBoth:"Vul uw naam en het token in.",
     signedIn:"Aangemeld als {n}.", notSigned:"U bent niet aangemeld; deze pagina is alleen te lezen.", signIn:"Aanmelden",
     pTitle:{dev:"Naar staging", staging:"Naar productie", any:"Doorzetten", rollback:"Terugzetten naar {r}"},
     pStart:"Wordt gestart…", pQueued:"Wacht om te starten", pRun:"Bezig", pDone:"Klaar", pFail:"Mislukt", close:"Sluiten",
     pDoneMsg:{staging:"De nieuwe versie is live. De site en de gegevens op deze pagina kunnen een minuut of twee achterlopen; deze pagina laadt ze nu en over twee minuten opnieuw.",
               dev:"De wijzigingen staan op staging. Staging wordt nu opnieuw gecontroleerd; de resultaten verschijnen op deze pagina zodra die run klaar is."},
     pFailMsg:"Het is gestopt met een fout. Open de run om te zien waarom.",
     pFailProd:"Als de live site haar controle niet doorstond, is productie vanzelf teruggezet naar de vorige versie: zie het releaselogboek.",
     pLost:"GitHub toont de run nog niet. Laad deze pagina over enkele minuten opnieuw om te zien of het gelukt is.",
     pSlow:"GitHub beperkt hoe vaak deze pagina mag vragen. Over een minuut opnieuw.",
     e401gh:"GitHub aanvaardde het token niet. Misschien is het verlopen: verbind opnieuw.",
     e403gh:"Het token mag geen runs starten in deze repository. Het heeft de toestemming Actions: read and write voor deze repository nodig.",
     e401srv:"Uw sessie is afgelopen. Meld u opnieuw aan.", e403srv:"U bent geen releasebeheerder.",
     eNet:"Het verzoek kon niet worden verstuurd. Controleer de verbinding en probeer opnieuw.", eOther:"Het verzoek werd geweigerd ({c}). {m}",
     loadFail:"De gegevens over de releases konden niet worden geladen.", asOf:"Gelezen: {t}.", reload:"Opnieuw laden"},
 fr:{h:"Mises en production", lead:"Chaque modification passe par trois étapes. Elle est construite et contrôlée en développement, essayée en préproduction (staging), puis mise en ligne en production. Une modification avance d'une étape à la fois, et seulement lorsque tous ses contrôles sont réussis. Vous pouvez aussi revenir à une version antérieure.",
     today:"aujourd'hui", day1:"il y a 1 jour", days:"il y a {n} jours",
     st:{dev:"Développement", staging:"Préproduction", production:"Production"},
     live:"Ouvrir le site en ligne", relN:"Version {n}", stgN:"Préproduction {n}", noRel:"Aucune version enregistrée pour l'instant", by:"par {b}", byAuto:"par le contrôle automatique", nowLive:"En ligne",
     kStg:"Développement → Préproduction", kProd:"Préproduction → Production", kRollback:"Retour à {r}", autoRb:"Retour automatique",
     autoWhy:"Le site en ligne a échoué à son contrôle après la version précédente ; le système a donc remis {r} en ligne de lui-même.",
     lc:{passed:"Contrôle en ligne réussi", failed:"Contrôle en ligne échoué", pending:"Contrôle en ligne en attente"}, lcRun:"Voir le contrôle en ligne",
     noBuild:{dev:"Le développement n'a pas encore été construit.", staging:"La préproduction n'a pas encore été construite."}, built:"Version {s}, contrôlée {w}",
     chk:{pipeline:"Collecte et évaluation", site:"Site web", database:"Base de données", security:"Vulnérabilités connues", review:"Revue du code"},
     passed:"réussi", failed:"échoué", notRun:"non exécuté",
     preview:{dev:"Ouvrir l'aperçu du développement", staging:"Ouvrir l'aperçu de la préproduction"}, runLink:"Voir l'exécution des contrôles", addr:{app:"Serveur d'application", site:"Site public"}, 
     tile:{ready:"Prêt à avancer", blocked:"Ne peut pas avancer", same:"Rien en attente", none:"Pas encore construit"},
     revH:"Revue du code", rev:{pass:"Aucune remarque", concerns:"À examiner", block:"Bloqué", not_run:"Revue non exécutée"},
     findH:"Constats ({n})", sev:{high:"élevé", medium:"moyen", low:"faible"},
     waitH:"Modifications en attente", one:"1 modification", many:"{n} modifications",
     same:{dev:"Le développement est identique à la préproduction. Il n'y a rien à faire avancer.", staging:"La préproduction est identique à la production. Il n'y a rien à mettre en ligne."},
     affects:"Concerne : {a}",
     area:{pipeline:"collecte et évaluation", site:"site web", db:"base de données", runs:"exécutions automatiques", ops:"outils de mise en production", server:"serveur d'application", other:"autres fichiers"},
     filesH:"Fichiers ({n})", fs:{M:"modifié", A:"ajouté", D:"supprimé", R:"renommé"},
     noteL:"Note pour le journal des versions (facultatif)", promote:{dev:"Passer en préproduction", staging:"Mettre en production"},
     whyCheck:"Impossible d'avancer : le contrôle « {c} » a échoué. Ce sera de nouveau possible lorsque tous les contrôles seront réussis.",
     whyChecks:"Impossible d'avancer : ces contrôles ont échoué : {c}. Ce sera de nouveau possible lorsque tous les contrôles seront réussis.",
     whyFail:"Impossible d'avancer : tous les contrôles n'ont pas réussi. Ce sera de nouveau possible lorsqu'ils le seront.",
     whyBlock:"Impossible d'avancer : la revue du code a bloqué cette modification. Voir ses constats ci-dessus ; une modification corrigée sera contrôlée à nouveau.",
     whyNoRev:"Impossible d'avancer : la revue du code n'a pas pu être exécutée. Elle sera relancée au prochain contrôle.",
     whyRO:"Lecture seule : connectez ce navigateur ci-dessus pour faire avancer une version ou revenir en arrière.", whyBusy:"Une mise en production est en cours. Attendez qu'elle soit terminée.",
     whySign:"Connectez-vous pour faire avancer une version ou revenir en arrière.", whyDenied:"Vous n'êtes pas gestionnaire des mises en production : vous pouvez consulter, mais pas faire avancer une version ni revenir en arrière.",
     cfP:{dev:"Ceci fait passer {n} de la version de développement {s} en préproduction :", staging:"Ceci met en ligne {n}, issues de la version {s} de la préproduction :"},
     cfData:{dev:"La production n'est pas touchée. La préproduction est contrôlée à nouveau avec ces modifications.", staging:"Les données ne sont pas touchées. La collecte continue."},
     notesH:"Notes de version (projet)", noNotes:"Pas encore de notes de version.", custH:"Pour les clients", noCust:"Aucun changement visible pour les clients.", techH:"Notes techniques",
     yesP:{dev:"Oui, passer en préproduction", staging:"Oui, mettre en ligne"}, cancel:"Annuler", rb:"Revenir à cette version",
     cfR:"Ceci remet en ligne le code de la version {n} ({d}). Les modifications ultérieures sont retirées ; les données restent telles quelles. Le retour est enregistré comme une nouvelle version.",
     yesR:"Oui, revenir", logH:"Journal des versions", fAll:"Tout", fProd:"Production seulement", openRun:"Ouvrir l'exécution",
     connH:"Connecter ce navigateur", connWhy:"Pour faire avancer une version ou revenir en arrière depuis cette page, créez un jeton GitHub à granularité fine pour le seul dépôt {r}, avec la permission Actions : read and write, et collez-le ici ; il reste uniquement dans ce navigateur.",
     mkToken:"Créer un jeton sur GitHub", nameL:"Votre nom (figure dans le journal des versions)", tokenL:"Jeton GitHub", connect:"Connecter",
     connected:"Connecté dans ce navigateur en tant que {b}.", forget:"Oublier", ro:"Lecture seule.", needBoth:"Indiquez votre nom et le jeton.",
     signedIn:"Connecté en tant que {n}.", notSigned:"Vous n'êtes pas connecté ; cette page est en lecture seule.", signIn:"Se connecter",
     pTitle:{dev:"Passage en préproduction", staging:"Mise en production", any:"Passage à l'étape suivante", rollback:"Retour à {r}"},
     pStart:"Démarrage…", pQueued:"En attente de démarrage", pRun:"En cours", pDone:"Terminé", pFail:"Échoué", close:"Fermer",
     pDoneMsg:{staging:"La nouvelle version est en ligne. Le site et les données de cette page peuvent avoir une minute ou deux de retard ; cette page les recharge maintenant et dans deux minutes.",
               dev:"Les modifications sont en préproduction. Celle-ci est contrôlée à nouveau ; les résultats apparaîtront sur cette page à la fin de cette exécution."},
     pFailMsg:"L'opération s'est arrêtée sur une erreur. Ouvrez l'exécution pour en voir la raison.",
     pFailProd:"Si le site en ligne a échoué à son contrôle, la production est revenue d'elle-même à la version précédente : voir le journal des versions.",
     pLost:"GitHub n'affiche pas encore l'exécution. Rechargez cette page dans quelques minutes pour voir si elle a abouti.",
     pSlow:"GitHub limite la fréquence des demandes de cette page. Nouvel essai dans une minute.",
     e401gh:"GitHub n'a pas accepté le jeton. Il a peut-être expiré : connectez-vous à nouveau.",
     e403gh:"Le jeton ne peut pas lancer d'exécutions dans ce dépôt. Il lui faut la permission Actions : read and write pour ce dépôt.",
     e401srv:"Votre session a pris fin. Connectez-vous à nouveau.", e403srv:"Vous n'êtes pas gestionnaire des mises en production.",
     eNet:"La demande n'a pas pu être envoyée. Vérifiez la connexion et réessayez.", eOther:"La demande a été refusée ({c}). {m}",
     loadFail:"Les informations sur les mises en production n'ont pas pu être chargées.", asOf:"Lu : {t}.", reload:"Recharger"}
};

var state = {lang:"en", builds:{dev:null, staging:null}, releases:[], stagingLog:[], logFilter:"all", loaded:false, failed:false, readAt:null,
             confirm:null, note:"", rbnote:"", job:null, err:"", connOpen:false, promoted:{}};
try { var sl = localStorage.getItem("slu-lang"); if (L[sl]) state.lang = sl; } catch (e) {}
function T(){ return L[state.lang]; }
function esc(s){ return String(s == null ? "" : s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }
function safeUrl(u){ return /^https?:\/\//i.test(u || "") ? u : "#"; }
function fmt(s, o){ return String(s).replace(/\{(\w+)\}/g, function(m, k){ return o[k] == null ? "" : o[k]; }); }
function store(k, v){ try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} }
function read(k){ try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
function arr(x){ return Array.isArray(x) ? x : []; }
function addrBlock(st){
  var t = T(), a = ADDRESSES[st] || {};
  var row = function(k){ return a[k] ? '<li><span class="ak">'+esc(t.addr[k])+'</span>'+ext(a[k], a[k].replace(/^https:\/\//, "").replace(/\/$/, ""))+'</li>' : ''; };
  return '<ul class="addr" data-stage="'+st+'">'+row("app")+row("site")+'</ul>';
}
function ext(u, label){ return '<a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(label)+'</a>'; }

// Dates: d/m/yy, "today", "1 day ago", "n days ago" within a week; times in Belgian time
function bday(d){ return new Date(d).toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"}); }
function dmy(d){ var p = String(d).slice(0,10).split("-"); return p.length < 3 ? "" : parseInt(p[2],10)+"/"+parseInt(p[1],10)+"/"+p[0].slice(2); }
function okDate(iso){ return !!iso && !isNaN(new Date(iso).getTime()); }
function when(iso){
  if (!okDate(iso)) return "";
  var t = T(), day = bday(iso), n = Math.round((new Date(bday(Date.now())+"T00:00:00Z") - new Date(day+"T00:00:00Z")) / 86400000);
  var hm = new Date(iso).toLocaleTimeString("en-GB", {hour:"2-digit", minute:"2-digit", timeZone:"Europe/Brussels"});
  return (n <= 0 ? t.today : n === 1 ? t.day1 : n < 7 ? fmt(t.days, {n:n}) : dmy(day)) + ", " + hm;
}
function num(r){ var m = /(\d+)$/.exec(String((r && (r.number || r.id)) || "")); return m ? m[1] : ""; }
function relName(id){ var m = /(\d+)$/.exec(String(id || "")); return m ? fmt(T().relN, {n:m[1]}) : String(id || ""); }
function entryName(r){ return isStagingEntry(r) ? fmt(T().stgN, {n:num(r)}) : relName(r.number || r.id); }
function isStagingEntry(r){ return r.stage === "staging" || /^staging-/.test(String(r.id || "")); }
function changes(n){ return n === 1 ? T().one : fmt(T().many, {n:n}); }
function short(b){ return b.short || String(b.sha || "").slice(0,7); }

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
  // on the app server the previews live on the public site, so the links are absolute
  links: function(){ var b = this.mode === "server" ? SITE : ""; return {live:b || "./", dev:b + "dev/", staging:b + "staging/"}; },
  ghHeaders: function(){ var h = {Accept:"application/vnd.github+json"}, k = this.token(); if (k) h.Authorization = "Bearer " + k; return h; },
  load: function(){
    if (this.mode === "server")
      return getJSON("./state").then(function(s){ s = s || {}; var b = s.builds || {}; return {dev:b.dev || null, staging:b.staging || null, releases:s.releases || null}; });
    return Promise.all([getJSON("dev/build.json"), getJSON("staging/build.json"), getJSON("ops/releases.json")])
      .then(function(a){ return {dev:a[0], staging:a[1], releases:a[2]}; });
  },
  // kind: "promote" | "rollback"; p: {from, sha} or {release}, plus note. Resolves {ok} or {ok:false, msg}.
  start: function(kind, p){
    var t = T(), self = this;
    if (this.mode === "server"){
      var body = kind === "promote" ? {from:p.from, sha:p.sha, note:p.note} : {release:p.release, note:p.note};
      return fetch("./" + kind, {method:"POST", credentials:"same-origin", headers:{"Content-Type":"application/json", Accept:"application/json"}, body:JSON.stringify(body)})
        .then(function(r){
          if (r.ok) return {ok:true};
          if (r.status === 403){ self.denied = true; return {ok:false, msg:t.e403srv}; }
          if (r.status === 401){ if (self.me) self.me.signed_in = false; return {ok:false, msg:t.e401srv}; }
          return r.json().catch(function(){ return {}; }).then(function(j){ return {ok:false, msg:fmt(t.eOther, {c:r.status, m:j.error || j.message || ""})}; });
        }, function(){ return {ok:false, msg:t.eNet}; });
    }
    var inputs = kind === "promote" ? {from:p.from, sha:p.sha, by:this.by(), note:p.note} : {release:p.release, by:this.by(), note:p.note};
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
    STAGES.forEach(function(st){ var b = s[st]; state.builds[st] = b && typeof b === "object" && b.sha ? b : null; });
    var rel = s.releases && typeof s.releases === "object" ? s.releases : {};
    state.releases = arr(rel.releases).filter(function(r){ return r && typeof r === "object"; });
    state.stagingLog = arr(rel.staging).filter(function(r){ return r && typeof r === "object"; });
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
    if (j.status === "success"){
      if (j.kind === "promote" && j.sha && j.from) state.promoted[j.from] = j.sha;
      loadState(); setTimeout(loadState, LAG); setTimeout(loadState, 2 * LAG);
    } else if (j.status === "failure"){ loadState(); setTimeout(loadState, LAG); }  // an automatic rollback may be in the log
    else if (j.status === "lost") drawAll();
    else setTimeout(poll, Auth.token() ? POLL : POLL * 3);
  }).catch(function(e){
    if (state.job !== j) return;
    j.slow = !!e.limit; drawProg(); setTimeout(poll, e.limit ? POLL * 12 : POLL * 3);
  });
}
function begin(kind, p){
  state.confirm = null; state.err = "";
  var j = state.job = {kind:kind, from:p.from || "", target:p.release || "", sha:p.sha || "", status:"starting", known:{}, t0:Date.now(), id:null, url:""};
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
      state.job = {kind:kind, from:"", target:"", status:r.status === "in_progress" ? "in_progress" : "queued", known:{}, t0:Date.now(), id:r.id, url:r.html_url};
      drawAll(); setTimeout(poll, POLL);
    }, function(){});
  });
}

/* ---- What a stage holds and whether it may move up ---- */
function area(path){
  if (/^pipeline\//.test(path)) return "pipeline";
  if (/^site\//.test(path) || /^[^\/]+\.(html|js)$/.test(path)) return "site";
  if (/^db\//.test(path)) return "db";
  if (/^\.github\//.test(path)) return "runs";
  if (/^ops\//.test(path)) return "ops";
  if (/^server\//.test(path)) return "server";
  return "other";
}
function nextLog(st){ return st === "dev" ? state.stagingLog : state.releases; }
function nothingWaiting(st){
  var b = state.builds[st], top = nextLog(st)[0];
  if (!b) return true;
  var src = top && (top.source_sha || (st === "dev" ? top.dev_sha : top.staging_sha));
  return !arr(b.commits).length || !!(src && src === b.sha) || state.promoted[st] === b.sha;
}
function checkKeys(c){
  var keys = KNOWN_CHECKS.filter(function(k){ return k in c; });
  Object.keys(c).forEach(function(k){ if (keys.indexOf(k) < 0) keys.push(k); });
  return keys;
}
function checkLabel(k){ var l = T().chk[k]; return l || String(k).replace(/[_-]+/g, " ").replace(/^./, function(x){ return x.toUpperCase(); }); }
// Why this stage cannot move up because of its own checks; "" when it can.
function stageBlock(st){
  var t = T(), b = state.builds[st], c = (b && b.checks) || {}, rv = b && b.review;
  if (rv && rv.verdict === "block") return t.whyBlock;
  var bad = checkKeys(c).filter(function(k){ return c[k] === "failed"; });
  if (bad.length === 1 && bad[0] === "review" && (!rv || rv.verdict === "not_run")) return t.whyNoRev;
  if (bad.length === 1) return fmt(t.whyCheck, {c:checkLabel(bad[0])});
  if (bad.length) return fmt(t.whyChecks, {c:bad.map(checkLabel).join(", ")});
  return b && b.passed === true ? "" : t.whyFail;
}
function whyNot(){
  var t = T();
  if (busy()) return t.whyBusy;
  if (Auth.mode === "server") return !(Auth.me && Auth.me.signed_in) ? t.whySign : Auth.denied ? t.whyDenied : "";
  return Auth.canAct() ? "" : t.whyRO;
}
function liveCheck(r){ var lc = r && r.live_check; return lc && (lc.status === "passed" || lc.status === "failed") ? lc.status : "pending"; }
function lcChip(r){ var s = liveCheck(r); return '<span class="v lc '+(s === "passed" ? "v-ok" : s === "failed" ? "v-bad" : "v-wait")+'" data-lc="'+s+'">'+esc(T().lc[s])+'</span>'; }
// A rollback starts no live check, so it has a badge only once a check was recorded for it
function hasLc(r, newest){ return !!(r && (r.live_check || (newest && r.kind !== "rollback"))); }
function isAuto(r){ return r.kind === "rollback" && r.by === AUTO; }
function byLine(r){ return isAuto(r) ? T().byAuto : r.by ? fmt(T().by, {b:r.by}) : ""; }

/* ---- Release notes: markdown bullets as a plain, escaped list ---- */
function inline(s){ return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>"); }
function bullets(md){
  var items = [];
  String(md || "").split(/\r?\n/).forEach(function(l){
    var m = /^\s*(?:[-*•+]|\d+[.)])\s+(.*)$/.exec(l);
    if (m) items.push(m[1]);
    else if (l.trim()){ if (items.length) items[items.length - 1] += " " + l.trim(); else items.push(l.trim()); }
  });
  return '<ul class="notes">'+items.map(function(i){ return '<li>'+inline(i)+'</li>'; }).join("")+'</ul>';
}
function customer(n){ var c = n && n.customer; return c && typeof c === "object" ? (c[state.lang] || c.en || "") : ""; }
// open: customer notes shown at once (confirm) or folded (log)
function notesBlock(n, folded){
  var t = T();
  if (!n || typeof n !== "object") return folded ? "" : '<p class="meta notes-none">'+esc(t.noNotes)+'</p>';
  var c = customer(n), h = "";
  var cust = c ? bullets(c) : '<p class="meta">'+esc(t.noCust)+'</p>';
  if (folded) h += c ? '<details class="cust"><summary>'+esc(t.custH)+'</summary>'+cust+'</details>' : '';
  else h += '<div class="cust"><p class="sub">'+esc(t.custH)+'</p>'+cust+'</div>';
  if (n.technical) h += '<details class="tech"><summary>'+esc(t.techH)+'</summary>'+bullets(n.technical)+'</details>';
  return h;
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
  var m = map[j.status] || map.starting;
  var title = j.kind === "rollback" ? fmt(t.pTitle.rollback, {r:relName(j.target)}) : t.pTitle[j.from] || t.pTitle.any;
  var msg = j.status === "success" ? (j.kind === "promote" && j.from === "dev" ? t.pDoneMsg.dev : t.pDoneMsg.staging)
          : j.status === "failure" ? t.pFailMsg + (j.kind === "promote" && j.from !== "dev" ? " " + t.pFailProd : "")
          : j.status === "lost" ? t.pLost : j.slow ? t.pSlow : "";
  el.innerHTML = '<div class="prog '+m[0]+'"><b>'+esc(title)+'</b><span class="v '+m[2]+'">'+esc(m[1])+'</span>'+
    (j.url ? ext(safeUrl(j.url), t.openRun) : '')+
    (busy() ? '' : '<button type="button" class="linkbtn" data-act="close-job" style="margin-left:auto">'+esc(t.close)+'</button>')+
    (msg ? '<p>'+esc(msg)+'</p>' : '')+'</div>';
}
// The pipeline at a glance: Dev -> Staging -> Production
function viewFlow(){
  var t = T(), arrow = '<span class="arrow" aria-hidden="true">→</span>';
  function tile(st){
    var b = state.builds[st], s, cls;
    if (!b){ s = t.tile.none; cls = "v-off"; }
    else if (nothingWaiting(st)){ s = t.tile.same; cls = "v-off"; }
    else if (stageBlock(st)){ s = t.tile.blocked; cls = "v-bad"; }
    else { s = t.tile.ready + " · " + changes(arr(b.commits).length); cls = "v-ok"; }
    return '<a class="tile" href="#'+(st === "staging" ? "stg" : "dev")+'"><span class="st">'+esc(t.st[st])+'</span><span class="ver">'+esc(b ? short(b) : "–")+'</span><span class="v '+cls+'">'+esc(s)+'</span></a>';
  }
  var cur = state.releases[0];
  var prod = '<a class="tile" href="#prod"><span class="st">'+esc(t.st.production)+'</span><span class="ver">'+esc(cur ? relName(cur.number || cur.id) : "–")+'</span>'+
    (cur ? (hasLc(cur, true) ? lcChip(cur) : '') : '<span class="v v-off">'+esc(t.noRel)+'</span>')+'</a>';
  return '<nav class="flow" aria-label="'+esc(t.st.dev+" → "+t.st.staging+" → "+t.st.production)+'">'+tile("dev")+arrow+tile("staging")+arrow+prod+'</nav>';
}
function viewReview(rv){
  if (!rv || typeof rv !== "object") return "";
  var t = T(), v = t.rev[rv.verdict] ? rv.verdict : "not_run";
  var cls = {pass:"v-ok", concerns:"v-wait", block:"v-bad", not_run:"v-off"}[v], f = arr(rv.findings);
  return '<div class="review" data-verdict="'+v+'"><div class="top"><b>'+esc(t.revH)+'</b><span class="v '+cls+'">'+esc(t.rev[v])+'</span></div>'+
    (rv.summary ? '<p>'+esc(rv.summary)+'</p>' : '')+
    (f.length ? '<details class="findings"><summary>'+esc(fmt(t.findH, {n:f.length}))+'</summary><ul class="list files">'+f.map(function(x){
      var s = String(x.severity || "").toLowerCase();
      return '<li><span class="v sev '+(s === "high" ? "v-bad" : s === "medium" ? "v-wait" : "v-off")+'">'+esc(t.sev[s] || s || "–")+'</span> '+
        (x.file ? '<code>'+esc(x.file)+'</code> ' : '')+'<span class="ft">'+esc(x.text)+'</span></li>'; }).join("")+'</ul></details>' : '')+'</div>';
}
function viewStage(st){
  var t = T(), b = state.builds[st], lk = Auth.links(), id = st === "staging" ? "stg" : "dev";
  var h = '<section class="card stage" id="'+id+'"><h2>'+esc(t.st[st])+' <span class="next">→ '+esc(t.st[NEXT[st]])+'</span></h2>';
  if (!b) return h + '<p class="empty">'+esc(t.noBuild[st])+'</p>'+addrBlock(st)+'</section>';
  var c = b.checks && typeof b.checks === "object" ? b.checks : {};
  h += '<p class="meta">'+esc(fmt(t.built, {s:short(b), w:when(b.built_at)}))+'</p>';
  var keys = checkKeys(c);
  if (keys.length) h += '<ul class="checks">'+keys.map(function(k){
    var v = c[k], cls = v === "passed" ? "v-ok" : v === "failed" ? "v-bad" : "v-off";
    return '<li data-check="'+esc(k)+'">'+esc(checkLabel(k))+'<span class="v '+cls+'">'+esc(v === "passed" ? t.passed : v === "failed" ? t.failed : t.notRun)+'</span></li>';
  }).join("")+'</ul>';
  h += '<p class="links">'+ext(lk[st], t.preview[st])+(b.run_url ? ext(safeUrl(b.run_url), t.runLink) : '')+'</p>'+addrBlock(st);
  if (nothingWaiting(st)) return h + '<p class="same">'+esc(t.same[st])+'</p></section>';
  var commits = arr(b.commits), files = arr(b.files), areas = [];
  h += viewReview(b.review);
  files.forEach(function(f){ var a = area(String(f.path || "")); if (areas.indexOf(a) < 0) areas.push(a); });
  h += '<h3>'+esc(t.waitH)+' · '+esc(changes(commits.length))+'</h3>';
  if (areas.length) h += '<p class="meta">'+esc(fmt(t.affects, {a:areas.map(function(a){ return t.area[a]; }).join(", ")}))+'</p>';
  h += '<ul class="list">'+commits.map(function(m){
    return '<li>'+esc(m.message)+'<span class="m">'+esc([m.author, when(m.date), m.short].filter(Boolean).join(" · "))+'</span></li>'; }).join("")+'</ul>';
  if (files.length) h += '<details><summary>'+esc(fmt(t.filesH, {n:files.length}))+'</summary><ul class="list files">'+files.map(function(f){
    return '<li><span class="fs">'+esc(t.fs[f.status] || f.status)+'</span><code>'+esc(f.path)+'</code></li>'; }).join("")+'</ul></details>';
  // Promote
  h += '<div class="act">';
  var why = stageBlock(st) || whyNot();
  if (state.confirm === "promote:" + st && !why){
    h += '<div class="confirm" id="cf-'+st+'"><p>'+esc(fmt(t.cfP[st], {n:changes(commits.length), s:short(b)}))+'</p><ul>'+
      commits.map(function(m){ return '<li>'+esc(m.message)+'</li>'; }).join("")+'</ul>'+
      '<div class="rn"><p class="sub">'+esc(t.notesH)+'</p>'+notesBlock(b.notes, false)+'</div>'+
      '<p>'+esc(t.cfData[st])+'</p>'+
      '<label for="note" class="meta">'+esc(t.noteL)+'</label><input id="note" type="text" maxlength="500" value="'+esc(state.note)+'">'+
      '<div class="row"><button type="button" class="btn" data-act="do-promote" data-from="'+st+'">'+esc(t.yesP[st])+'</button><button type="button" class="btn ghost" data-act="cancel">'+esc(t.cancel)+'</button></div></div>';
  } else {
    h += '<button type="button" class="btn" id="promote-'+st+'" data-act="promote" data-from="'+st+'"'+(why ? ' disabled aria-describedby="why-'+st+'"' : '')+'>'+esc(t.promote[st])+'</button>'+
      (why ? '<p class="why" id="why-'+st+'">'+esc(why)+'</p>' : '');
  }
  return h + '</div></section>';
}
function viewProd(){
  var t = T(), cur = state.releases[0], lk = Auth.links(), h = '<section class="card stage" id="prod"><h2>'+esc(t.st.production)+'</h2>';
  if (!cur) h += '<p class="empty">'+esc(t.noRel)+'</p>';
  else {
    h += '<div class="top"><p class="big">'+esc(relName(cur.number || cur.id))+'</p>'+(hasLc(cur, true) ? lcChip(cur) : '')+'</div>'+
      '<p class="meta">'+esc([when(cur.at), byLine(cur)].filter(Boolean).join(" · "))+
      (cur.kind === "rollback" ? ' · '+esc(fmt(t.kRollback, {r:relName(cur.restores)})) : '')+'</p>';
    if (isAuto(cur)) h += '<p class="auto">'+esc(fmt(t.autoWhy, {r:relName(cur.restores)}))+'</p>';
    if (cur.note) h += '<p class="note">'+esc(cur.note)+'</p>';
    var lc = cur.live_check;
    if (lc && lc.status === "failed" && lc.detail) h += '<p class="note">'+esc(lc.detail)+'</p>';
  }
  return h + '<p class="links">'+ext(lk.live, t.live)+(cur && cur.live_check && cur.live_check.run_url ? ext(safeUrl(cur.live_check.run_url), t.lcRun) : '')+'</p>'+addrBlock("production")+'</section>';
}
function viewLog(){
  var t = T(), why = whyNot(), items = [];
  state.releases.forEach(function(r, i){ items.push({r:r, prod:true, i:i}); });
  if (state.logFilter !== "prod") state.stagingLog.forEach(function(r, i){ items.push({r:r, prod:false, i:i}); });
  items.sort(function(a, b){
    var ta = okDate(a.r.at) ? new Date(a.r.at).getTime() : 0, tb = okDate(b.r.at) ? new Date(b.r.at).getTime() : 0;
    return tb - ta || (a.prod === b.prod ? a.i - b.i : a.prod ? -1 : 1);
  });
  var h = '<section class="card" id="log"><div class="top"><h2>'+esc(t.logH)+'</h2>'+
    '<div class="filter" role="group" aria-label="'+esc(t.logH)+'">'+[["all", t.fAll], ["prod", t.fProd]].map(function(f){
      return '<button type="button" data-act="filter" data-f="'+f[0]+'" aria-pressed="'+(state.logFilter === f[0])+'">'+esc(f[1])+'</button>'; }).join("")+'</div></div>';
  if (!items.length) return h + '<p class="empty">'+esc(t.noRel)+'</p></section>';
  h += '<ul class="list hist">'+items.map(function(it){
    var r = it.r, cm = arr(r.commits), rb = r.kind === "rollback", auto = isAuto(r), cf = it.prod && state.confirm === "rb:" + r.id && !why;
    var label = rb ? fmt(t.kRollback, {r:relName(r.restores)}) : it.prod ? t.kProd : t.kStg;
    var x = '<li data-entry="'+esc(r.id)+'"'+(it.prod ? ' data-release="'+esc(r.id)+'"' : '')+' class="'+(it.prod ? 'e-prod' : 'e-stg')+'"><div class="top"><b>'+esc(entryName(r))+'</b>'+
      '<span class="v kind '+(auto ? 'v-bad' : rb ? 'v-wait' : it.prod ? 'v-run' : 'v-off')+'">'+esc(auto ? t.autoRb + " · " + label : label)+'</span>'+
      (it.prod && hasLc(r, it.i === 0) ? lcChip(r) : '')+
      (it.prod && it.i === 0 ? '<span class="v v-ok">'+esc(t.nowLive)+'</span>' : '')+
      (it.prod && it.i > 0 && !cf ? '<button type="button" class="btn ghost small rb" data-act="rollback" data-id="'+esc(r.id)+'"'+(why ? ' disabled title="'+esc(why)+'"' : '')+'>'+esc(t.rb)+'</button>' : '')+'</div>'+
      '<span class="m">'+esc([when(r.at), byLine(r)].filter(Boolean).join(" · "))+
      (r.run_url ? ' · '+ext(safeUrl(r.run_url), t.openRun) : '')+'</span>'+
      (auto ? '<p class="auto">'+esc(fmt(t.autoWhy, {r:relName(r.restores)}))+'</p>' : '')+
      (r.note ? '<p class="note">'+esc(r.note)+'</p>' : '')+
      (r.live_check && r.live_check.status === "failed" && r.live_check.detail ? '<p class="note lcd">'+esc(r.live_check.detail)+
        (r.live_check.run_url ? ' · '+ext(safeUrl(r.live_check.run_url), t.lcRun) : '')+'</p>' : '')+
      '<div class="folds">'+notesBlock(r.notes, true)+
      (cm.length ? '<details><summary>'+esc(changes(cm.length))+'</summary><ul class="list files">'+cm.map(function(m){
        return '<li><span class="fs">'+esc(m.short || "")+'</span>'+esc(m.message)+'</li>'; }).join("")+'</ul></details>' : '')+'</div>';
    if (cf) x += '<div class="confirm" id="cf-rollback"><p>'+esc(fmt(t.cfR, {n:num(r), d:okDate(r.at) ? dmy(bday(r.at)) : ""}))+'</p>'+
      '<label for="rbnote" class="meta">'+esc(t.noteL)+'</label><input id="rbnote" type="text" maxlength="500" value="'+esc(state.rbnote)+'">'+
      '<div class="row"><button type="button" class="btn" data-act="do-rollback" data-id="'+esc(r.id)+'">'+esc(t.yesR)+'</button><button type="button" class="btn ghost" data-act="cancel">'+esc(t.cancel)+'</button></div></div>';
    return x + '</li>';
  }).join("")+'</ul>';
  if (why && state.releases.length > 1) h += '<p class="why">'+esc(why)+'</p>';
  return h + '</section>';
}
function drawAll(){
  var t = T(); chrome(); drawAcct(); drawProg();
  document.getElementById("err").innerHTML = state.err ? '<div class="err">'+esc(state.err)+'</div>' : "";
  var out = document.getElementById("out");
  if (!state.loaded){ out.innerHTML = ""; return; }
  if (state.failed){ out.innerHTML = '<div class="err">'+esc(t.loadFail)+' <button type="button" class="linkbtn" data-act="reload">'+esc(t.reload)+'</button></div>'; return; }
  out.innerHTML = '<p class="asof"><span>'+esc(fmt(t.asOf, {t:when(state.readAt)}))+'</span><button type="button" class="linkbtn" data-act="reload">'+esc(t.reload)+'</button></p>'+
    viewFlow() + viewStage("dev") + viewStage("staging") + viewProd() + viewLog();
}

document.addEventListener("click", function(e){
  var b = e.target.closest ? e.target.closest("button") : null; if (!b || b.disabled) return;
  var a = b.dataset.act, from = b.dataset.from;
  if (b.dataset.lang){ state.lang = b.dataset.lang; store("slu-lang", state.lang); drawAll(); return; }
  if (a === "promote" && NEXT[from]){ state.confirm = "promote:" + from; state.note = ""; state.err = ""; drawAll(); var y = document.querySelector('[data-act="do-promote"]'); if (y) y.focus(); }
  else if (a === "rollback"){ state.confirm = "rb:" + b.dataset.id; state.rbnote = ""; state.err = ""; drawAll(); var z = document.getElementById("rbnote"); if (z) z.focus(); }
  else if (a === "cancel"){ state.confirm = null; drawAll(); }
  else if (a === "do-promote" && state.builds[from]){ b.disabled = true; begin("promote", {from:from, sha:state.builds[from].sha, note:state.note}); }
  else if (a === "do-rollback"){ b.disabled = true; begin("rollback", {release:b.dataset.id, note:state.rbnote}); }
  else if (a === "filter"){ state.logFilter = b.dataset.f === "prod" ? "prod" : "all"; drawAll(); }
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
