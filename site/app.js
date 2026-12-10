
(function(){ var c={}; ITEMS.forEach(function(it){ var k=it.d.replace(/-/g,""); c[k]=(c[k]||0)+1; it.id="item-"+k+"-"+c[k]; }); })();

var L = {
en:{months:["January","February","March","April","May","June","July","August","September","October","November","December"],
 topics:{"soil":["Soil","Soil investigation and remediation, soil legislation, excavated earth, PFAS, brownfields."],"environmental-law":["Environmental law","Permitting procedure, spatial planning, enforcement, appeals and constitutional review."],"environmental-safety":["Environmental safety","Major-accident risk, hazardous substances, industrial emissions rules."],"permitting":["Environment and permitting","Impact assessment, water, nature and biodiversity, air, noise, BAT and BREF."],"energy-climate":["Energy and climate","Energy efficiency, renewable energy, emissions trading and climate rules for installations and buildings."],"circular-products":["Circular economy and products","Producer responsibility, packaging, batteries, ecodesign and product rules."]},
 jur:{EU:"European Union",BE:"Belgium (federal courts)",VL:"Flanders",BRU:"Brussels",WAL:"Wallonia"},
 types:{law:"Legislation",prop:"Proposal",case:"Case law",guide:"Policy and guidance"},
 lens:{micro:"Micro",short:"Short",long:"Long"}, status:{},
 search:"Search", topic:"Topic", all:"All topics", allBlurb:"Legislation, proposals and case law across the six Sertius subject areas.", length:"Length", level:"Level", type:"Type", period:"Period",
 h1:"What changed in environmental law, and what it means for you.", lead:"A running digest of legislation, proposals and case law at EU, Belgian, Flemish, Brussels and Walloon level.", since:"{n} items since 1 January 2026",
 cardT:"Get the digest by email", cardP:"Pick your topics and levels, micro, short or long, daily or weekly.", subscribe:"Subscribe",
 shown:"{n} of {t} items shown, newest first", none:"No items match these filters.", clear:"Clear filters", more:"Read more and see sources", back:"Back to the digest", sources:"Sources", srcNote:"",
 latest:"Latest", aboutL:"About", foot:"Sertius Legal Update is published for information and is not legal advice. Every item links to its sources.", preview:"Preview",
 subP:"Tell us who you are and what you want to follow. You can change your choices at any time.", iam:"I am", staff:"Sertius staff", client:"A client or contact", first:"First name", name:"Name", monthly:"Monthly", company:"Company", email:"Email", contact:"Sertius may contact me about its services",
 topicsL:"Topics", levels:"Levels", lMicro:"Micro: headlines only", lShort:"Short: two or three lines per item", lLong:"Long: full summary with sources", freq:"Frequency", weekly:"Weekly", daily:"Daily", lang:"Language", save:"Save my preferences",
 thanks:"Thank you, {name}. Your choices are saved on this device. Email delivery is not switched on yet, so nothing has been sent.",
 aboutH:"About the Sertius Legal Update",
 about:[["","Environmental rules in Belgium are made at several levels at once. The Sertius Legal Update follows the changes that matter for soil, environmental law, environmental safety and permitting, and summarises each one so you can judge quickly whether it touches your site, project or file."],
  ["What we cover","New and amended legislation, proposals on their way through government and parliament, policy and guidance, and court rulings. The archive starts on 1 January 2026 and grows with every edition."],
  ["How to read an item","Each item shows the level it comes from, whether it is legislation, a proposal, case law or guidance, and where it stands. Choose micro for headlines, short for the essentials, or long for the full summary with links to the sources."],
  ["Questions about what a change means for you?","The digest gives general information. For advice on a specific situation, contact your Sertius consultant or reach us through sertius.be."]],
 srcH:"Sources we follow",
 src:[["European Union","EUR-Lex, the European Commission, Council and Parliament, and the Court of Justice."],["Belgium","The Constitutional Court."],["Flanders","Flemish Government decisions and the Raad voor Vergunningsbetwistingen."],["Brussels","The Brussels-Capital Region, Bruxelles Environnement and the Brussels Parliament."],["Wallonia","Wallex and the Union des Villes et Communes de Wallonie."],["Professional commentary","Analyses by Belgian law firms and legal publishers, linked where we rely on them."]]},
nl:{months:["januari","februari","maart","april","mei","juni","juli","augustus","september","oktober","november","december"],
 topics:{"soil":["Bodem","Bodemonderzoek en -sanering, bodemwetgeving, grondverzet, PFAS, brownfields."],"environmental-law":["Omgevingsrecht","Vergunningsprocedure, ruimtelijke ordening, handhaving, beroepen en grondwettigheidstoetsing."],"environmental-safety":["Omgevingsveiligheid","Risico's op zware ongevallen, gevaarlijke stoffen, regels voor industriële emissies."],"permitting":["Omgeving en vergunningen","Milieueffectrapportage, water, natuur en biodiversiteit, lucht, geluid, BBT en BREF."],"energy-climate":["Energie en klimaat","Energie-efficiëntie, hernieuwbare energie, emissiehandel en klimaatregels voor installaties en gebouwen."],"circular-products":["Circulaire economie en producten","Producentenverantwoordelijkheid, verpakkingen, batterijen, ecodesign en productregels."]},
 jur:{EU:"Europese Unie",BE:"België (federale rechtscolleges)",VL:"Vlaanderen",BRU:"Brussel",WAL:"Wallonië"},
 types:{law:"Wetgeving",prop:"Voorstel",case:"Rechtspraak",guide:"Beleid en richtlijnen"},
 lens:{micro:"Micro",short:"Kort",long:"Lang"},
 status:{"Consultation":"Raadpleging","Council position":"Standpunt Raad","Ruling":"Uitspraak","Pending":"Hangend","Proposal":"Voorstel","Deadline":"Termijn","Draft decree":"Ontwerpdecreet","Provisional agreement":"Voorlopig akkoord","Preliminary draft":"Voorontwerp","In force":"In werking","Adopted":"Aangenomen","Policy":"Beleid","In Parliament":"In het Parlement"},
 search:"Zoeken", topic:"Thema", all:"Alle thema's", allBlurb:"Wetgeving, voorstellen en rechtspraak binnen de zes domeinen van Sertius.", length:"Lengte", level:"Niveau", type:"Type", period:"Periode",
 h1:"Wat er veranderde in het omgevingsrecht, en wat dat voor u betekent.", lead:"Een doorlopend overzicht van wetgeving, voorstellen en rechtspraak op Europees, Belgisch, Vlaams, Brussels en Waals niveau.", since:"{n} items sinds 1 januari 2026",
 cardT:"Ontvang het overzicht per e-mail", cardP:"Kies uw thema's en niveaus, micro, kort of lang, dagelijks of wekelijks.", subscribe:"Inschrijven",
 shown:"{n} van {t} items getoond, nieuwste eerst", none:"Geen items voor deze filters.", clear:"Filters wissen", more:"Lees meer en bekijk de bronnen", back:"Terug naar het overzicht", sources:"Bronnen", srcNote:"",
 latest:"Laatste", aboutL:"Over", foot:"De Sertius Legal Update wordt ter informatie gepubliceerd en is geen juridisch advies. Elk item verwijst naar zijn bronnen.", preview:"Preview",
 subP:"Laat ons weten wie u bent en wat u wilt volgen. U kunt uw keuzes altijd aanpassen.", iam:"Ik ben", staff:"Medewerker van Sertius", client:"Klant of contact", first:"Voornaam", name:"Naam", monthly:"Maandelijks", company:"Bedrijf", email:"E-mail", contact:"Sertius mag mij contacteren over zijn diensten",
 topicsL:"Thema's", levels:"Niveaus", lMicro:"Micro: enkel titels", lShort:"Kort: twee of drie regels per item", lLong:"Lang: volledige samenvatting met bronnen", freq:"Frequentie", weekly:"Wekelijks", daily:"Dagelijks", lang:"Taal", save:"Mijn voorkeuren opslaan",
 thanks:"Dank u, {name}. Uw keuzes zijn op dit toestel opgeslagen. Verzending per e-mail is nog niet actief; er is dus niets verstuurd.",
 aboutH:"Over de Sertius Legal Update",
 about:[["","Omgevingsregels komen in België op verschillende niveaus tegelijk tot stand. De Sertius Legal Update volgt de wijzigingen die ertoe doen voor bodem, omgevingsrecht, omgevingsveiligheid en vergunningen, en vat ze samen zodat u snel kunt inschatten of ze uw site, project of dossier raken."],
  ["Wat we volgen","Nieuwe en gewijzigde wetgeving, voorstellen die onderweg zijn bij regering en parlement, beleid en richtlijnen, en rechtspraak. Het archief start op 1 januari 2026 en groeit met elke editie."],
  ["Hoe leest u een item","Elk item toont het niveau, of het om wetgeving, een voorstel, rechtspraak of beleid gaat, en de stand van zaken. Kies micro voor de titels, kort voor de essentie of lang voor de volledige samenvatting met links naar de bronnen."],
  ["Vragen over wat een wijziging voor u betekent?","Het overzicht geeft algemene informatie. Voor advies over een concrete situatie contacteert u uw Sertius-consultant of bereikt u ons via sertius.be."]],
 srcH:"Bronnen die we volgen",
 src:[["Europese Unie","EUR-Lex, de Europese Commissie, de Raad en het Parlement, en het Hof van Justitie."],["België","Het Grondwettelijk Hof."],["Vlaanderen","Beslissingen van de Vlaamse Regering en de Raad voor Vergunningsbetwistingen."],["Brussel","Het Brussels Hoofdstedelijk Gewest, Leefmilieu Brussel en het Brussels Parlement."],["Wallonië","Wallex en de Union des Villes et Communes de Wallonie."],["Vakcommentaar","Analyses van Belgische advocatenkantoren en juridische uitgevers, met link waar we erop steunen."]]},
fr:{months:["janvier","février","mars","avril","mai","juin","juillet","août","septembre","octobre","novembre","décembre"],
 topics:{"soil":["Sol","Études et assainissement des sols, législation sols, terres excavées, PFAS, friches."],"environmental-law":["Droit de l'environnement","Procédure de permis, aménagement du territoire, contrôle et sanctions, recours et contrôle constitutionnel."],"environmental-safety":["Sécurité environnementale","Risques d'accidents majeurs, substances dangereuses, règles sur les émissions industrielles."],"permitting":["Environnement et permis","Évaluation des incidences, eau, nature et biodiversité, air, bruit, MTD et BREF."],"energy-climate":["Énergie et climat","Efficacité énergétique, énergies renouvelables, échange de quotas d'émission et règles climatiques pour les installations et les bâtiments."],"circular-products":["Économie circulaire et produits","Responsabilité des producteurs, emballages, batteries, écoconception et règles relatives aux produits."]},
 jur:{EU:"Union européenne",BE:"Belgique (juridictions fédérales)",VL:"Flandre",BRU:"Bruxelles",WAL:"Wallonie"},
 types:{law:"Législation",prop:"Proposition",case:"Jurisprudence",guide:"Politique et lignes directrices"},
 lens:{micro:"Micro",short:"Court",long:"Long"},
 status:{"Consultation":"Consultation","Council position":"Position du Conseil","Ruling":"Décision","Pending":"En cours","Proposal":"Proposition","Deadline":"Échéance","Draft decree":"Projet de décret","Provisional agreement":"Accord provisoire","Preliminary draft":"Avant-projet","In force":"En vigueur","Adopted":"Adopté","Policy":"Politique","In Parliament":"Au Parlement"},
 search:"Recherche", topic:"Thème", all:"Tous les thèmes", allBlurb:"Législation, propositions et jurisprudence dans les six domaines suivis par Sertius.", length:"Longueur", level:"Niveau", type:"Type", period:"Période",
 h1:"Ce qui a changé en droit de l'environnement, et ce que cela signifie pour vous.", lead:"Un suivi continu de la législation, des propositions et de la jurisprudence aux niveaux européen, belge, flamand, bruxellois et wallon.", since:"{n} éléments depuis le 1er janvier 2026",
 cardT:"Recevez la veille par e-mail", cardP:"Choisissez vos thèmes et niveaux, micro, court ou long, chaque jour ou chaque semaine.", subscribe:"S'abonner",
 shown:"{n} éléments affichés sur {t}, les plus récents d'abord", none:"Aucun élément ne correspond à ces filtres.", clear:"Effacer les filtres", more:"Lire la suite et voir les sources", back:"Retour à la veille", sources:"Sources", srcNote:"",
 latest:"Actualités", aboutL:"À propos", foot:"La Sertius Legal Update est publiée à titre d'information et ne constitue pas un avis juridique. Chaque élément renvoie à ses sources.", preview:"Aperçu",
 subP:"Dites-nous qui vous êtes et ce que vous souhaitez suivre. Vous pouvez modifier vos choix à tout moment.", iam:"Je suis", staff:"Collaborateur de Sertius", client:"Client ou contact", first:"Prénom", name:"Nom", monthly:"Mensuelle", company:"Entreprise", email:"E-mail", contact:"Sertius peut me contacter au sujet de ses services",
 topicsL:"Thèmes", levels:"Niveaux", lMicro:"Micro: titres uniquement", lShort:"Court: deux ou trois lignes par élément", lLong:"Long: résumé complet avec sources", freq:"Fréquence", weekly:"Hebdomadaire", daily:"Quotidienne", lang:"Langue", save:"Enregistrer mes préférences",
 thanks:"Merci, {name}. Vos choix sont enregistrés sur cet appareil. L'envoi par e-mail n'est pas encore activé; rien n'a donc été envoyé.",
 aboutH:"À propos de la Sertius Legal Update",
 about:[["","En Belgique, les règles environnementales s'élaborent à plusieurs niveaux à la fois. La Sertius Legal Update suit les changements qui comptent pour les sols, le droit de l'environnement, la sécurité environnementale et les permis, et les résume pour que vous puissiez juger rapidement s'ils touchent votre site, votre projet ou votre dossier."],
  ["Ce que nous suivons","La législation nouvelle et modifiée, les propositions en cours d'examen au gouvernement et au parlement, les politiques et lignes directrices, et les décisions de justice. L'archive commence le 1er janvier 2026 et s'enrichit à chaque édition."],
  ["Comment lire un élément","Chaque élément indique son niveau, s'il s'agit de législation, d'une proposition, de jurisprudence ou de lignes directrices, et où il en est. Choisissez micro pour les titres, court pour l'essentiel ou long pour le résumé complet avec les liens vers les sources."],
  ["Des questions sur ce qu'un changement signifie pour vous ?","La veille donne une information générale. Pour un avis sur une situation précise, contactez votre consultant Sertius ou joignez-nous via sertius.be."]],
 srcH:"Les sources que nous suivons",
 src:[["Union européenne","EUR-Lex, la Commission européenne, le Conseil et le Parlement, et la Cour de justice."],["Belgique","La Cour constitutionnelle."],["Flandre","Les décisions du Gouvernement flamand et le Raad voor Vergunningsbetwistingen."],["Bruxelles","La Région de Bruxelles-Capitale, Bruxelles Environnement et le Parlement bruxellois."],["Wallonie","Wallex et l'Union des Villes et Communes de Wallonie."],["Commentaires professionnels","Analyses de cabinets d'avocats et d'éditeurs juridiques belges, avec lien lorsque nous nous y appuyons."]]}
};
var FLT = {en:"Search and filter", nl:"Zoeken en filteren", fr:"Rechercher et filtrer"};
function railOpen(){ return '<button class="railtoggle" type="button" data-fo="1" aria-expanded="'+(!!state.fo)+'">'+FLT[state.lang]+'<span aria-hidden="true">'+(state.fo?'−':'+')+'</span></button><div class="railbody'+(state.fo?' open':'')+'">'; }
var FLAG = {EU:"eu", BE:"be", VL:"vl", WAL:"wal", BRU:"bru"};
function flag(j){ var n = T().jur[j] || j; return FLAG[j] ? '<span class="flag"><img src="flags/'+FLAG[j]+'.svg" alt="'+esc(n)+'" title="'+esc(n)+'" width="24" height="16"></span>' : '<span class="tag jur">'+esc(n)+'</span>'; }
var EDSRC = null, EDIDX = null;
function edListHTML(){ var a = AB[state.lang]; if (!EDSRC) return "";
  return EDSRC.map(function(x){ var r = (EDIDX && EDIDX.sources && EDIDX.sources[x.url]) || null;
    var st = !r ? "" : (r.ok ? a.edChecked+" "+r.checked+" · "+r.matched+" "+a.edArt : a.edNot+(r.last_ok ? " · "+a.edChecked+" "+r.last_ok : ""));
    return '<div><b><a href="'+href(x.url)+'" target="_blank" rel="noopener">'+esc(x.name)+'</a></b><span>'+esc(st)+'</span></div>'; }).join(""); }
function loadSources(){ function upd(){ var e = document.getElementById("edlist"); if (e && e.innerHTML !== undefined) e.innerHTML = edListHTML(); }
  fetch("data/sources.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : null; }).then(function(d){ if (d && d.sources) { EDSRC = d.sources; upd(); } }).catch(function(){});
  fetch("data/editorial.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : null; }).then(function(d){ if (d) { EDIDX = d; upd(); } }).catch(function(){}); }
var QUAL = null;
var GL = {en:{also:"Same point of law applied in", n:"+{n} rulings on the same point"}, nl:{also:"Zelfde rechtspunt toegepast in", n:"+{n} uitspraken over hetzelfde rechtspunt"}, fr:{also:"Même point de droit appliqué dans", n:"+{n} décisions sur le même point"}};
function alsoHTML(it){ if (!it.also || !it.also.length) return ""; return '<h3>'+GL[state.lang].also+'</h3><ul>'+it.also.map(function(m){ return '<li><a href="'+href(m.url)+'" target="_blank" rel="noopener">'+esc(m.ref)+'</a> · '+fmt(m.d)+'</li>'; }).join("")+'</ul>'; }
function alsoTag(it){ return it.also && it.also.length ? '<p class="also">'+GL[state.lang].n.replace("{n}", it.also.length)+'</p>' : ""; }
// rulings that decide the same point of law are shown once: the leading ruling, with the others listed under it
function applyGroups(g){
  if (!g || !g.groups) return;
  var by = {}; ITEMS.forEach(function(it){ (it.inbox || []).forEach(function(id){ by[id] = it; }); });
  var drop = {};
  g.groups.forEach(function(gr){
    var have = (gr.members || []).filter(function(m){ return by[m.id]; });
    if (!have.length || (gr.members || []).length < 2) return;
    var lead = by[have[0].id];
    lead.also = gr.members.filter(function(m){ return m.id !== have[0].id; });
    have.slice(1).forEach(function(m){ if (by[m.id] !== lead) drop[by[m.id].id] = 1; });
  });
  for (var i = ITEMS.length - 1; i >= 0; i--) if (drop[ITEMS[i].id]) ITEMS.splice(i, 1);
}
var DL = {en:{scope:"Scope",adopted:"Adopted",published:"Published",in_force:"In force"}, nl:{scope:"Scope",adopted:"Afkondiging",published:"Publicatie",in_force:"Inwerkingtreding"}, fr:{scope:"Objet",adopted:"Promulgation",published:"Publication",in_force:"Entrée en vigueur"}};
function factsHTML(it){ var d = DL[state.lang], o = []; if (it.scope) o.push('<div><b>'+d.scope+'</b><span>'+esc(it.scope)+'</span></div>');
  ["adopted","published","in_force"].forEach(function(k){ if (it.dates && it.dates[k]) o.push('<div><b>'+d[k]+'</b><span>'+fmt(it.dates[k])+'</span></div>'); });
  return o.length ? '<div class="facts">'+o.join("")+'</div>' : ""; }
var LANGS = {en:"EN", nl:"NL", fr:"FR"};
var TECHL = [[],[["op.europa.eu/cellar","https://op.europa.eu/en/web/cellar"]],[["const-court.be","https://www.const-court.be"]],[["ejustice.just.fgov.be","https://www.ejustice.just.fgov.be/cgi/welcome.pl"],["etaamb.openjustice.be","https://etaamb.openjustice.be"]],[["codex.opendata.api.vlaanderen.be","https://codex.opendata.api.vlaanderen.be"]],[["wallex.wallonie.be","https://wallex.wallonie.be"]],[["dbrc.be","https://www.dbrc.be/legislation"]],[["raadvanstate.be","https://www.raadvanstate.be"]],[["hofvancassatie.be","https://www.cass.be"]],[]];
var AB = {"en": {"srcH": "Sources", "srcIntro": "Every entry is based on an official publication. We follow:", "src": [["European Union", "Legislation, proposals and case law from EUR-Lex, and press releases of the Council."], ["Belgium, federal", "The Belgisch Staatsblad for federal acts, every judgment of the Constitutional Court, the rulings of the Council of State, and the decisions the Court of Cassation publishes on its website."], ["Flanders", "The Vlaamse Codex, the Flemish government's legislation database, and the rulings of the Raad voor Vergunningsbetwistingen."], ["Brussels", "Ordinances and government orders as published in the Belgisch Staatsblad."], ["Wallonia", "Wallex, the Walloon Region's legislation database."], ["Editorial context", "Commentary by law firms and legal publishers, always marked separately from official sources."]], "filterH": "How we select", "filter": ["Period: publications dated from 1 January 2026.", "Intake: every publication of the sources above is taken in, without a subject filter.", "Excluded on type of document: appointments and staff matters, honours, administration of courts and notaries, collective labour agreements and translations.", "Assessment: every other publication is assessed individually against one written test: does it create, change, repeal or interpret rules that companies, project developers or authorities in Belgium must take into account in soil, environmental law, environmental safety, environment and permitting, energy and climate, or circular economy and products?", "Court rulings: assessed on the full text against a stricter test. A ruling is retained only when it annuls or suspends an instrument of general application, or settles a question on the meaning of a named provision.", "Record: every verdict, including not relevant, is logged with its reason and date.", "Basis: summaries are written from the official text. They are general information, not legal advice."], "gap": "Limitations: case law of the ordinary courts is not included. Of the Court of Cassation, only the decisions the Court publishes on its own website are followed. Publications of the Belgisch Staatsblad appear here some days after the gazette, because the index we read is published with a delay.", "techH": "Technical details", "tech": ["Collection runs automatically and takes titles, dates and references as published.", "EUR-Lex: the query service of the EU Publications Office, by date of the document.", "Constitutional Court: the judgment PDFs, by judgment number.", "Belgisch Staatsblad: the daily index in Dutch and French through Etaamb, an open-data index of the official gazette. Each item links to the gazette's permanent address by NUMAC number.", "Vlaamse Codex: the open-data service of the Flemish government.", "Wallex: the public record of each act, by act number.", "Raad voor Vergunningsbetwistingen: the public case-law list of the Flemish administrative courts service.", "Council of State: the rulings as published on the Council's website, by ruling number, read at night within the hours the Council sets for automated access.", "Court of Cassation: the list of decisions the Court publishes on its website.", "For each retained publication the official text is stored. Summaries in English, Dutch and French are written from it."], "edH": "Editorial sources", "edIntro": "These websites of law firms and legal publishers are indexed on every collection run. Only article titles and links are kept, and only where the title matches a subject area. They serve as editorial context next to the official source and are always marked as such; nothing is written from them.", "fdH": "The selection in detail", "fd": ["EUR-Lex: all regulations, directives and decisions, Commission proposals, and judgments of the Court of Justice and the General Court. Summaries of judgments are set aside as duplicates of the judgment.", "Belgisch Staatsblad: every publication of federal and Brussels authorities. Flemish and Walloon acts are assessed from the Vlaamse Codex and Wallex, so their copy in the Staatsblad is set aside as a duplicate.", "Constitutional Court, Vlaamse Codex, Wallex and the Court of Cassation's list: everything.", "Council of State, Raad voor Vergunningsbetwistingen and Handhavingscollege: every ruling except withdrawals and orders without reasoning on the merits.", "Retained under Soil: soil and groundwater quality, remediation, excavated earth, PFAS in soil.", "Retained under Environmental law: environmental and planning permits, spatial planning, enforcement, access to justice, environmental procedure.", "Retained under Environmental safety: Seveso and major accidents, dangerous substances, chemicals (REACH, CLP), industrial emissions, external safety.", "Retained under Environment and permitting: environmental impact assessment, water, air, noise, nature and biodiversity, nitrogen, waste, best available techniques, manure.", "Retained under Energy and climate: energy efficiency and renewable energy obligations, emissions trading, climate rules for installations and buildings.", "Retained under Circular economy and products: extended producer responsibility, packaging, batteries, ecodesign, product and material rules with an environmental purpose, critical raw materials.", "Not retained: tax, social security, justice, health care, education, defence, road traffic and vehicle rules, transport safety, animal health, food and feed, agricultural market measures, fisheries, trade and customs, financial services, individual subsidies, authorisations of individual products or active substances, and decisions about one named person, company, plot or site without general interest. Corrigenda to retained acts are retained.", "In doubt: when a title is too vague to decide, the publication is retained and decided on the full text.", "Court rulings, retained: the ruling annuls or suspends a law, decree, order, regulation, spatial plan or other instrument applied to many files; or the court settles a disputed or new question on the meaning of a named provision, refines or departs from earlier case law, or applies the answer to a preliminary question of the Constitutional Court or the Court of Justice.", "Court rulings, not retained: annulment or confirmation of one permit, refusal or enforcement decision for insufficient reasons, a careless assessment or misread facts; restatements of settled case law on reasons, care, standing or time limits; withdrawals and procedural endings; other fields of law.", "Court rulings, second reading: a ruling that passes is read a second time against the same test before it is retained.", "Court rulings, same point of law: rulings that decide the same point are shown once, under the leading ruling (the Council of State before the tribunal, then the earliest), with the others listed below it.", "Written entry: on reading the full text, a publication that does not change or clarify obligations is dropped, and that is logged as well."], "ed": "VRT NWS, The Brussels Times, McCann FitzGerald, Law Society of Ireland, Avosetta Group", "edCited": "Also cited on older items, not indexed:", "edChecked": "last read", "edNot": "not reachable", "edArt": "matching articles"}, "nl": {"srcH": "Bronnen", "srcIntro": "Elk item steunt op een officiële publicatie. We volgen:", "src": [["Europese Unie", "Wetgeving, voorstellen en rechtspraak uit EUR-Lex, en persberichten van de Raad."], ["België, federaal", "Het Belgisch Staatsblad voor federale akten, elk arrest van het Grondwettelijk Hof, de arresten van de Raad van State en de arresten die het Hof van Cassatie op zijn website bekendmaakt."], ["Vlaanderen", "De Vlaamse Codex, de wetgevingsdatabank van de Vlaamse overheid, en de arresten van de Raad voor Vergunningsbetwistingen."], ["Brussel", "Ordonnanties en regeringsbesluiten zoals gepubliceerd in het Belgisch Staatsblad."], ["Wallonië", "Wallex, de wetgevingsdatabank van het Waals Gewest."], ["Redactionele context", "Commentaar van advocatenkantoren en juridische uitgevers, steeds afzonderlijk van de officiële bronnen aangeduid."]], "filterH": "Hoe we selecteren", "filter": ["Periode: publicaties gedateerd vanaf 1 januari 2026.", "Instroom: elke publicatie van de bovenstaande bronnen wordt opgenomen, zonder filter op onderwerp.", "Geweerd op soort document: benoemingen en personeelszaken, eretekens, beheer van rechtbanken en notariaat, collectieve arbeidsovereenkomsten en vertalingen.", "Beoordeling: elke andere publicatie wordt afzonderlijk getoetst aan één geschreven toets: creëert, wijzigt, heft op of interpreteert ze regels waarmee bedrijven, projectontwikkelaars of overheden in België rekening moeten houden op het vlak van bodem, omgevingsrecht, omgevingsveiligheid, omgeving en vergunningen, energie en klimaat, of circulaire economie en producten?", "Rechtspraak: beoordeeld op de volledige tekst volgens een strengere toets. Een uitspraak wordt alleen behouden wanneer ze een instrument van algemene strekking vernietigt of schorst, of een vraag over de betekenis van een met name genoemde bepaling beslecht.", "Register: elk oordeel, ook niet relevant, wordt met reden en datum vastgelegd.", "Basis: samenvattingen worden geschreven op basis van de officiële tekst. Ze zijn algemene informatie en geen juridisch advies."], "gap": "Beperkingen: rechtspraak van de gewone hoven en rechtbanken is niet opgenomen. Van het Hof van Cassatie worden alleen de arresten gevolgd die het Hof op zijn eigen website bekendmaakt. Publicaties uit het Belgisch Staatsblad verschijnen hier enkele dagen na het Staatsblad, omdat de index die we lezen met vertraging wordt gepubliceerd.", "techH": "Technische details", "tech": ["De verzameling loopt automatisch en neemt titels, data en referenties over zoals gepubliceerd.", "EUR-Lex: de zoekdienst van het Publicatiebureau van de EU, op datum van het document.", "Grondwettelijk Hof: de pdf's van de arresten, op arrestnummer.", "Belgisch Staatsblad: de dagelijkse inhoudsopgave in het Nederlands en het Frans via Etaamb, een opendata-index van het Staatsblad. Elk item verwijst naar het permanente adres van het Staatsblad op NUMAC-nummer.", "Vlaamse Codex: de opendatadienst van de Vlaamse overheid.", "Wallex: de publieke fiche van elke akte, op aktenummer.", "Raad voor Vergunningsbetwistingen: de publieke rechtspraaklijst van de Dienst van de Bestuursrechtscolleges.", "Raad van State: de arresten zoals gepubliceerd op de website van de Raad, op arrestnummer, 's nachts gelezen binnen de uren die de Raad voor geautomatiseerde toegang bepaalt.", "Hof van Cassatie: de lijst van arresten die het Hof op zijn website bekendmaakt.", "Van elke behouden publicatie wordt de officiële tekst bewaard. Samenvattingen in het Engels, Nederlands en Frans worden op basis daarvan geschreven."], "edH": "Redactionele bronnen", "edIntro": "Deze websites van advocatenkantoren en juridische uitgevers worden bij elke verzamelronde geïndexeerd. Alleen titels en links van artikels worden bewaard, en alleen wanneer de titel bij een domein past. Ze dienen als redactionele context naast de officiële bron en worden steeds als zodanig aangeduid; er wordt niets op basis ervan geschreven.", "fdH": "De selectie in detail", "fd": ["EUR-Lex: alle verordeningen, richtlijnen en besluiten, voorstellen van de Commissie en arresten van het Hof van Justitie en het Gerecht. Samenvattingen van arresten worden als dubbel van het arrest terzijde gelegd.", "Belgisch Staatsblad: elke publicatie van federale en Brusselse overheden. Vlaamse en Waalse akten worden beoordeeld vanuit de Vlaamse Codex en Wallex; hun kopie in het Staatsblad wordt als dubbel terzijde gelegd.", "Grondwettelijk Hof, Vlaamse Codex, Wallex en de lijst van het Hof van Cassatie: alles.", "Raad van State, Raad voor Vergunningsbetwistingen en Handhavingscollege: elk arrest behalve afstanden en beschikkingen zonder motivering ten gronde.", "Behouden onder Bodem: bodem- en grondwaterkwaliteit, sanering, grondverzet, PFAS in de bodem.", "Behouden onder Omgevingsrecht: omgevings- en milieuvergunningen, ruimtelijke ordening, handhaving, toegang tot de rechter, milieuprocedure.", "Behouden onder Omgevingsveiligheid: Seveso en zware ongevallen, gevaarlijke stoffen, chemicaliën (REACH, CLP), industriële emissies, externe veiligheid.", "Behouden onder Omgeving en vergunningen: milieueffectrapportage, water, lucht, geluid, natuur en biodiversiteit, stikstof, afvalstoffen, beste beschikbare technieken, mest.", "Behouden onder Energie en klimaat: verplichtingen inzake energie-efficiëntie en hernieuwbare energie, emissiehandel, klimaatregels voor installaties en gebouwen.", "Behouden onder Circulaire economie en producten: uitgebreide producentenverantwoordelijkheid, verpakkingen, batterijen, ecodesign, product- en materiaalregels met een milieudoel, kritieke grondstoffen.", "Niet behouden: fiscaliteit, sociale zekerheid, justitie, gezondheidszorg, onderwijs, defensie, wegverkeer en voertuigregels, transportveiligheid, dierengezondheid, voeding en diervoeder, landbouwmarktmaatregelen, visserij, handel en douane, financiële diensten, individuele subsidies, toelatingen van afzonderlijke producten of werkzame stoffen, en beslissingen over één met name genoemde persoon, onderneming, perceel of site zonder algemeen belang. Errata bij behouden akten worden behouden.", "Bij twijfel: wanneer een titel te vaag is om te beslissen, wordt de publicatie behouden en op de volledige tekst beslist.", "Rechtspraak, behouden: de uitspraak vernietigt of schorst een wet, decreet, besluit, verordening, ruimtelijk plan of ander instrument dat op vele dossiers wordt toegepast; of de rechter beslecht een betwiste of nieuwe vraag over de betekenis van een met name genoemde bepaling, verfijnt of verlaat eerdere rechtspraak, of past het antwoord toe op een prejudiciële vraag aan het Grondwettelijk Hof of het Hof van Justitie.", "Rechtspraak, niet behouden: vernietiging of bevestiging van één vergunning, weigering of handhavingsbeslissing wegens gebrekkige motivering, onzorgvuldige beoordeling of verkeerd gelezen feiten; herhaling van vaste rechtspraak over motivering, zorgvuldigheid, belang of termijnen; afstanden en louter procedurele beëindigingen; andere rechtstakken.", "Rechtspraak, tweede lezing: een uitspraak die de toets doorstaat wordt een tweede keer aan dezelfde toets onderworpen voor ze wordt behouden.", "Rechtspraak, zelfde rechtspunt: uitspraken die hetzelfde punt beslechten worden één keer getoond, onder de leidende uitspraak (de Raad van State vóór de Raad voor Vergunningsbetwistingen, daarna de oudste), met de andere eronder vermeld.", "Geschreven item: een publicatie die bij lezing van de volledige tekst geen verplichtingen wijzigt of verduidelijkt, valt af; ook dat wordt vastgelegd."], "ed": "VRT NWS, The Brussels Times, McCann FitzGerald, Law Society of Ireland, Avosetta Group", "edCited": "Ook aangehaald bij oudere items, niet geïndexeerd:", "edChecked": "laatst gelezen", "edNot": "niet bereikbaar", "edArt": "passende artikels"}, "fr": {"srcH": "Sources", "srcIntro": "Chaque élément repose sur une publication officielle. Nous suivons :", "src": [["Union européenne", "Législation, propositions et jurisprudence d'EUR-Lex, et communiqués du Conseil."], ["Belgique, fédéral", "Le Moniteur belge pour les actes fédéraux, chaque arrêt de la Cour constitutionnelle, les arrêts du Conseil d'État et les arrêts que la Cour de cassation publie sur son site."], ["Flandre", "Le Vlaamse Codex, la base de données législative de l'autorité flamande, et les arrêts du Raad voor Vergunningsbetwistingen."], ["Bruxelles", "Les ordonnances et arrêtés du gouvernement tels que publiés au Moniteur belge."], ["Wallonie", "Wallex, la base de données législative de la Région wallonne."], ["Contexte éditorial", "Commentaires de cabinets d'avocats et d'éditeurs juridiques, toujours signalés séparément des sources officielles."]], "filterH": "Notre sélection", "filter": ["Période : publications datées à partir du 1er janvier 2026.", "Entrée : chaque publication des sources ci-dessus est reprise, sans filtre par sujet.", "Écartés selon le type de document : nominations et questions de personnel, distinctions, administration des tribunaux et du notariat, conventions collectives de travail et traductions.", "Évaluation : chaque autre publication est évaluée individuellement selon un seul test écrit : crée-t-elle, modifie-t-elle, abroge-t-elle ou interprète-t-elle des règles dont les entreprises, les porteurs de projets ou les autorités en Belgique doivent tenir compte en matière de sol, de droit de l'environnement, de sécurité environnementale, d'environnement et de permis, d'énergie et de climat, ou d'économie circulaire et de produits ?", "Jurisprudence : évaluée sur le texte intégral selon un test plus strict. Une décision n'est retenue que si elle annule ou suspend un instrument de portée générale, ou tranche une question sur le sens d'une disposition nommément désignée.", "Registre : chaque verdict, y compris non pertinent, est consigné avec son motif et sa date.", "Base : les résumés sont rédigés à partir du texte officiel. Ils constituent une information générale et non un avis juridique."], "gap": "Limites : la jurisprudence des cours et tribunaux ordinaires n'est pas reprise. Pour la Cour de cassation, seuls les arrêts que la Cour publie sur son propre site sont suivis. Les publications du Moniteur belge apparaissent ici quelques jours après le Moniteur, car l'index que nous lisons est publié avec retard.", "techH": "Détails techniques", "tech": ["La collecte tourne automatiquement et reprend les titres, dates et références tels que publiés.", "EUR-Lex : le service de requête de l'Office des publications de l'UE, par date du document.", "Cour constitutionnelle : les PDF des arrêts, par numéro d'arrêt.", "Moniteur belge : le sommaire quotidien en néerlandais et en français via Etaamb, un index en données ouvertes du Moniteur. Chaque élément renvoie à l'adresse permanente du Moniteur par numéro NUMAC.", "Vlaamse Codex : le service de données ouvertes de l'autorité flamande.", "Wallex : la fiche publique de chaque acte, par numéro d'acte.", "Raad voor Vergunningsbetwistingen : la liste publique de jurisprudence du service des juridictions administratives flamandes.", "Conseil d'État : les arrêts tels que publiés sur le site du Conseil, par numéro d'arrêt, lus la nuit dans les heures que le Conseil fixe pour l'accès automatisé.", "Cour de cassation : la liste des arrêts que la Cour publie sur son site.", "Pour chaque publication retenue, le texte officiel est conservé. Les résumés en anglais, néerlandais et français sont rédigés à partir de ce texte."], "edH": "Sources éditoriales", "edIntro": "Ces sites de cabinets d'avocats et d'éditeurs juridiques sont indexés à chaque collecte. Seuls les titres et les liens des articles sont conservés, et uniquement lorsque le titre correspond à un domaine. Ils servent de contexte éditorial à côté de la source officielle et sont toujours signalés comme tels ; rien n'est rédigé à partir d'eux.", "fdH": "La sélection en détail", "fd": ["EUR-Lex : tous les règlements, directives et décisions, les propositions de la Commission et les arrêts de la Cour de justice et du Tribunal. Les sommaires d'arrêts sont écartés comme doublons de l'arrêt.", "Moniteur belge : chaque publication des autorités fédérales et bruxelloises. Les actes flamands et wallons sont évalués à partir du Vlaamse Codex et de Wallex ; leur copie au Moniteur est écartée comme doublon.", "Cour constitutionnelle, Vlaamse Codex, Wallex et liste de la Cour de cassation : tout.", "Conseil d'État, Raad voor Vergunningsbetwistingen et Handhavingscollege : chaque arrêt, sauf les désistements et les ordonnances sans motivation sur le fond.", "Retenu sous Sol : qualité du sol et des eaux souterraines, assainissement, terres excavées, PFAS dans le sol.", "Retenu sous Droit de l'environnement : permis d'environnement et d'urbanisme, aménagement du territoire, contrôle et sanctions, accès à la justice, procédure environnementale.", "Retenu sous Sécurité environnementale : Seveso et accidents majeurs, substances dangereuses, produits chimiques (REACH, CLP), émissions industrielles, sécurité externe.", "Retenu sous Environnement et permis : évaluation des incidences, eau, air, bruit, nature et biodiversité, azote, déchets, meilleures techniques disponibles, effluents d'élevage.", "Retenu sous Énergie et climat : obligations d'efficacité énergétique et d'énergie renouvelable, échange de quotas d'émission, règles climatiques pour les installations et les bâtiments.", "Retenu sous Économie circulaire et produits : responsabilité élargie des producteurs, emballages, batteries, écoconception, règles sur les produits et matériaux à finalité environnementale, matières premières critiques.", "Non retenu : fiscalité, sécurité sociale, justice, soins de santé, enseignement, défense, circulation routière et règles sur les véhicules, sécurité des transports, santé animale, denrées alimentaires et aliments pour animaux, mesures de marché agricoles, pêche, commerce et douane, services financiers, subventions individuelles, autorisations de produits ou de substances actives individuels, et décisions relatives à une personne, une entreprise, une parcelle ou un site nommément désignés, sans intérêt général. Les errata d'actes retenus sont retenus.", "En cas de doute : lorsqu'un titre est trop vague pour décider, la publication est retenue et la décision est prise sur le texte intégral.", "Jurisprudence, retenue : la décision annule ou suspend une loi, un décret, un arrêté, un règlement, un plan d'aménagement ou un autre instrument appliqué à de nombreux dossiers ; ou le juge tranche une question contestée ou nouvelle sur le sens d'une disposition nommément désignée, affine ou abandonne une jurisprudence antérieure, ou applique la réponse à une question préjudicielle posée à la Cour constitutionnelle ou à la Cour de justice.", "Jurisprudence, non retenue : annulation ou confirmation d'un seul permis, refus ou décision de sanction pour motivation insuffisante, examen peu soigneux ou faits mal lus ; rappel d'une jurisprudence constante sur la motivation, le devoir de minutie, l'intérêt ou les délais ; désistements et fins purement procédurales ; autres branches du droit.", "Jurisprudence, seconde lecture : une décision qui satisfait au test est soumise une seconde fois au même test avant d'être retenue.", "Jurisprudence, même point de droit : les décisions qui tranchent le même point sont présentées une seule fois, sous la décision de référence (le Conseil d'État avant le Raad voor Vergunningsbetwistingen, puis la plus ancienne), les autres étant mentionnées en dessous.", "Élément rédigé : une publication qui, à la lecture du texte intégral, ne modifie ni ne précise des obligations est écartée ; cela aussi est consigné."], "ed": "VRT NWS, The Brussels Times, McCann FitzGerald, Law Society of Ireland, Avosetta Group", "edCited": "Également cités sur des éléments plus anciens, non indexés :", "edChecked": "dernière lecture", "edNot": "non joignable", "edArt": "articles correspondants"}};
var X = {
en:{off:"Official publications", offLead:"Collected every night from official sources and filed by keyword. Titles appear as published; the digest adds the summaries.", offH:"Official sources", comH:"Editorial context", comTag:"Editorial context", more:"Show more", upd:"Last collected", cnt:"{n} of {t} publications shown, newest first", src:{eurlex:"EUR-Lex", gwh:"Constitutional Court", codex:"Vlaamse Codex", council:"Council of the EU", staatsblad:"Belgisch Staatsblad", rvvb:"Raad voor Vergunningsbetwistingen", cass:"Hof van Cassatie"}},
nl:{off:"Officiële publicaties", offLead:"Elke nacht verzameld uit officiële bronnen en op trefwoord ingedeeld. Titels verschijnen zoals gepubliceerd; het overzicht voegt de samenvattingen toe.", offH:"Officiële bronnen", comH:"Redactionele context", comTag:"Redactionele context", more:"Meer tonen", upd:"Laatst verzameld", cnt:"{n} van {t} publicaties getoond, nieuwste eerst", src:{eurlex:"EUR-Lex", gwh:"Grondwettelijk Hof", codex:"Vlaamse Codex", council:"Raad van de EU", staatsblad:"Belgisch Staatsblad", rvvb:"Raad voor Vergunningsbetwistingen", cass:"Hof van Cassatie"}},
fr:{off:"Publications officielles", offLead:"Collectées chaque nuit auprès de sources officielles et classées par mots-clés. Les titres apparaissent tels que publiés; la veille y ajoute les résumés.", offH:"Sources officielles", comH:"Contexte éditorial", comTag:"Contexte éditorial", more:"Afficher plus", upd:"Dernière collecte", cnt:"{n} publications affichées sur {t}, les plus récentes d'abord", src:{eurlex:"EUR-Lex", gwh:"Cour constitutionnelle", codex:"Vlaamse Codex", council:"Conseil de l'UE", staatsblad:"Moniteur belge", rvvb:"Raad voor Vergunningsbetwistingen", cass:"Hof van Cassatie"}}
};
function XT(){ return X[state.lang]; }
var HAT = '<svg class="hat" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 1 9l11 6 9-4.9V17h2V9L12 3z"/><path d="M5 13.2V17c0 1.7 3.1 3 7 3s7-1.3 7-3v-3.8l-7 3.8-7-3.8z"/></svg>';
var FEED = [], feedMeta = null;
function isOfficial(u){ var h = ""; try { h = new URL(u).hostname; } catch(e){ return false; } return /(^|\.)europa\.eu$|(^|\.)const-court\.be$|(^|\.)fgov\.be$|(^|\.)vlaanderen\.be$|(^|\.)wallonie\.be$|(^|\.)environnement\.brussels$|(^|\.)be\.brussels$|(^|\.)dbrc\.be$|(^|\.)cass\.be$|(^|\.)courdecassation\.be$|(^|\.)raadvst-consetat\.be$/.test(h); }
function split(it){ var o=[], c=[]; it.u.forEach(function(u){ (isOfficial(u[1]) ? o : c).push(u); }); return {o:o, c:c}; }
function aOff(u){ return '<a class="off" href="'+href(u[1])+'" target="_blank" rel="noopener">'+esc(u[0])+'</a>'; }
function aCom(u){ return '<a class="com" href="'+href(u[1])+'" target="_blank" rel="noopener">'+HAT+esc(u[0])+'</a>'; }
var state = {q:"", topic:"", jur:{}, type:{}, year:{}, len:"short", lang:"en", f:{q:"", jur:{}, topic:{}, n:150}};
var saved = null;
try { saved = JSON.parse(localStorage.getItem("slu-prefs") || "null"); if (saved && L.en.lens[saved.len]) state.len = saved.len; var sl = localStorage.getItem("slu-lang"); if (L[sl]) state.lang = sl; } catch(e){ saved = null; }

function T(){ return L[state.lang]; }
function esc(s){ return String(s).replace(/[&<>"']/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); }
function href(u){ return /^https?:\/\//i.test(String(u||"")) ? esc(u) : "#"; }
function isTopic(id){ return !!L.en.topics[id]; }
function tx(it){ var r = state.lang !== "en" && TR[state.lang] && TR[state.lang][it.id]; return r ? {h:r[0], a:r[1], b:r[2]} : {h:it.h, a:it.a, b:it.b}; }
function st(s){ return T().status[s] || s; }
function route(){ var h = (location.hash || "").replace(/^#/, ""); return h || "latest"; }
function fmt(d){ var p=d.split("-"); return parseInt(p[2],10)+" "+T().months[parseInt(p[1],10)-1]+" "+p[0]; }
function mon(i){ var m = T().months[i]; return m.charAt(0).toUpperCase()+m.slice(1); }
function on(o){ return Object.keys(o).filter(function(k){return o[k];}); }

function matches(it){
  if (state.topic && it.k.indexOf(state.topic) < 0) return false;
  var js = on(state.jur); if (js.length && !it.j.some(function(j){ return js.indexOf(j) >= 0; })) return false;
  var ts = on(state.type); if (ts.length && ts.indexOf(it.t) < 0) return false;
  var ys = on(state.year); if (ys.length && ys.indexOf(it.d.slice(0,4)) < 0) return false;
  if (state.q){
    var x = tx(it), hay = (x.h+" "+x.a+" "+x.b+" "+st(it.s)+" "+it.j.map(function(j){return T().jur[j];}).join(" ")).toLowerCase();
    var words = state.q.toLowerCase().split(/\s+/).filter(Boolean);
    for (var w=0; w<words.length; w++) if (hay.indexOf(words[w]) < 0) return false;
  }
  return true;
}
function tags(it, full){
  return it.j.map(flag).join("")+
    (full ? '<span class="tag '+it.t+'">'+esc(T().types[it.t])+'</span><span class="tag">'+esc(st(it.s))+'</span>'+(split(it).c.length ? '<span class="tag comtag">'+HAT+esc(XT().comTag)+'</span>' : '') : '');
}
function srcLine(it){ var sp = split(it); return (sp.o.length ? '<div class="src">'+XT().offH+': '+sp.o.map(aOff).join("")+'</div>' : '')+(sp.c.length ? '<div class="src comrow">'+XT().comH+': '+sp.c.map(aCom).join("")+'</div>' : ''); }

function itemHTML(it){
  var p = it.d.split("-"), x = tx(it), m3 = mon(parseInt(p[1],10)-1).slice(0,3);
  if (state.len === "micro")
    return '<article class="item micro"><div class="date">'+parseInt(p[2],10)+' '+m3+' '+p[0]+'</div><div><span class="tags">'+tags(it,false)+'</span><h3><a href="#'+it.id+'">'+esc(x.h)+'</a></h3></div></article>';
  return '<article class="item"><div class="date"><b>'+parseInt(p[2],10)+'</b><span>'+m3+' '+p[0]+'</span></div><div>'+
    '<div class="tags">'+tags(it,true)+'</div><h3><a href="#'+it.id+'">'+esc(x.h)+'</a></h3><p>'+esc(x.a)+'</p>'+alsoTag(it)+
    (state.len === "long" ? '<div class="long"><p>'+esc(x.b)+'</p>'+srcLine(it)+'</div>'
      : '<div class="rowact"><a class="linkbtn" href="#'+it.id+'">'+T().more+'</a></div>')+
    '</div></article>';
}
var PAGE = 25, pageSig = "";
var PG = {en:{prev:"Previous", next:"Next", of:"Page {p} of {n}", nav:"Pages"}, nl:{prev:"Vorige", next:"Volgende", of:"Pagina {p} van {n}", nav:"Pagina's"}, fr:{prev:"Précédent", next:"Suivant", of:"Page {p} sur {n}", nav:"Pages"}};
function pagerHTML(page, pages){
  if (pages < 2) return "";
  var g = PG[state.lang], nums = [], i;
  for (i = 1; i <= pages; i++) if (i === 1 || i === pages || Math.abs(i - page) <= 1) nums.push(i);
  var mid = "", prev = 0;
  nums.forEach(function(k){
    if (prev && k - prev > 1) mid += '<span class="gap">…</span>';
    mid += '<button type="button" class="pg'+(k === page ? ' on' : '')+'" data-page="'+k+'"'+(k === page ? ' aria-current="page"' : '')+'>'+k+'</button>';
    prev = k;
  });
  return '<nav class="pager" aria-label="'+g.nav+'"><button type="button" class="pg wide" data-page="'+(page-1)+'"'+(page <= 1 ? ' disabled' : '')+'>‹ '+g.prev+'</button>'+mid+
    '<button type="button" class="pg wide" data-page="'+(page+1)+'"'+(page >= pages ? ' disabled' : '')+'>'+g.next+' ›</button>'+
    '<span class="pgof">'+g.of.replace("{p}", page).replace("{n}", pages)+'</span></nav>';
}
function listHTML(){
  var all = ITEMS.filter(matches), n = all.length, out = "", last = "";
  // a change of filter, topic or search goes back to the first page
  var sig = [state.topic, state.q, on(state.jur).join(","), on(state.type).join(","), on(state.year).join(",")].join("|");
  if (sig !== pageSig){ pageSig = sig; state.page = 1; }
  var pages = Math.max(1, Math.ceil(n / PAGE));
  state.page = Math.min(Math.max(1, state.page || 1), pages);
  all.slice((state.page - 1) * PAGE, state.page * PAGE).forEach(function(it){
    var m = it.d.slice(0,7);
    if (m !== last){ last = m; var p=m.split("-"); out += '<div class="month">'+mon(parseInt(p[1],10)-1)+' '+p[0]+'</div>'; }
    out += itemHTML(it);
  });
  if (!n) out = '<div class="empty">'+T().none+' <button class="linkbtn" id="clear" type="button">'+T().clear+'</button></div>';
  else out += pagerHTML(state.page, pages);
  return {html:out, n:n};
}
function total(){ return ITEMS.filter(function(it){ return !state.topic || it.k.indexOf(state.topic) >= 0; }).length; }
function shown(n){ return T().shown.replace("{n}", n).replace("{t}", total()); }

function railHTML(){
  function chips(obj, key){ return Object.keys(obj).map(function(k){ return '<button class="chip" type="button" data-'+key+'="'+k+'" aria-pressed="'+(state[key][k]?'true':'false')+'">'+esc(obj[k])+'</button>'; }).join(""); }
  var tchips = '<button class="chip" type="button" data-topic="latest" aria-pressed="'+(!state.topic)+'">'+T().all+'</button>'+
    Object.keys(T().topics).map(function(id){ return '<button class="chip" type="button" data-topic="'+id+'" aria-pressed="'+(state.topic===id)+'">'+esc(T().topics[id][0])+'</button>'; }).join("");
  return '<aside class="rail">'+railOpen()+
    '<div><h3><label for="q">'+T().search+'</label></h3><input class="search" id="q" type="search" value="'+esc(state.q)+'"></div>'+
    '<div><h3>'+T().topic+'</h3><div class="chips">'+tchips+'</div></div>'+
    '<div><h3>'+T().length+'</h3><div class="seg">'+Object.keys(T().lens).map(function(k){ return '<button type="button" data-len="'+k+'" aria-pressed="'+(state.len===k)+'">'+T().lens[k]+'</button>'; }).join("")+'</div></div>'+
    
    '<div><h3>'+T().level+'</h3><div class="chips">'+chips(T().jur,"jur")+'</div></div>'+
    '<div><h3>'+T().type+'</h3><div class="chips">'+chips(T().types,"type")+'</div></div>'+
    '</div></aside>';
}
function viewList(){
  var t = state.topic ? T().topics[state.topic] : null, res = listHTML();
  var head = '<div class="topichead"><div><h2>'+esc(t ? t[0] : T().all)+'</h2><p>'+esc(t ? t[1] : T().allBlurb)+'</p></div>'+(FEED.length ? '<a class="btn ghost" href="#official">'+XT().off+' ('+FEED.length+')</a>' : '')+'</div>';
  var hero = t ? "" : '<section class="hero"><div class="in"><div><h1>'+T().h1+'</h1><p>'+T().lead+'</p><div class="meta">'+T().since.replace("{n}", ITEMS.length)+'</div></div>'+
    '<div class="subcard"><b>'+T().cardT+'</b><span>'+T().cardP+'</span><a class="btn" href="#subscribe">'+T().subscribe+'</a></div></div></section>';
  return hero+'<main><div class="layout">'+railHTML()+'<section>'+head+'<p class="count" id="count">'+shown(res.n)+'</p><div id="list">'+res.html+'</div></section></div></main>';
}
function viewItem(it){
  var x = tx(it);
  return '<main><div class="panel detail"><a class="linkbtn" href="#'+(state.topic||"latest")+'">'+T().back+'</a>'+
  '<div class="tags">'+tags(it,true)+'</div><h2>'+esc(x.h)+'</h2><p class="when">'+fmt(it.d)+' · '+it.k.map(function(k){return esc(T().topics[k][0]);}).join(", ")+'</p>'+
  factsHTML(it)+'<p class="lead">'+esc(x.a)+'</p><p>'+esc(x.b)+'</p>'+alsoHTML(it)+(function(){ var sp = split(it); return (sp.o.length ? '<h3>'+XT().offH+'</h3><ul>'+sp.o.map(function(u){return '<li>'+aOff(u)+'</li>';}).join("")+'</ul>' : '')+(sp.c.length ? '<div class="combox"><h3>'+HAT+XT().comH+'</h3><div>'+sp.c.map(aCom).join("")+'</div></div>' : ''); })()+'</div></main>';
}
function ftitle(i){ var t = i.title || {}; return t[state.lang] || t.en || t.nl || t.fr || ""; }
function fmatch(i){
  var f = state.f, js = on(f.jur), ts = on(f.topic);
  if (js.length && js.indexOf(i.level) < 0) return false;
  if (ts.length && !i.k.some(function(k){ return ts.indexOf(k) >= 0; })) return false;
  if (f.q){ var hay = (ftitle(i)+" "+(i.ref||"")).toLowerCase(), w = f.q.toLowerCase().split(/\s+/).filter(Boolean); for (var x=0; x<w.length; x++) if (hay.indexOf(w[x]) < 0) return false; }
  return true;
}
function offList(){
  var m = FEED.filter(fmatch), out = m.slice(0, state.f.n).map(function(i){
    var p = i.d.split("-");
    return '<article class="item micro"><div class="date">'+parseInt(p[2],10)+' '+mon(parseInt(p[1],10)-1).slice(0,3)+' '+p[0]+'</div><div><span class="tags">'+flag(i.level)+'<span class="tag '+i.t+'">'+esc(XT().src[i.src]||i.src)+'</span></span><h3><a href="'+href(i.url)+'" target="_blank" rel="noopener">'+esc(ftitle(i))+'</a></h3></div></article>';
  }).join("");
  if (m.length > state.f.n) out += '<p><button class="btn ghost" type="button" data-more="1">'+XT().more+'</button></p>';
  if (!m.length) out = '<div class="empty">'+T().none+'</div>';
  return {html:out, n:Math.min(m.length, state.f.n), t:m.length};
}
function offCount(r){ return XT().cnt.replace("{n}", r.n).replace("{t}", r.t)+(feedMeta && feedMeta.updated ? " · "+XT().upd+" "+feedMeta.updated.slice(0,10) : ""); }
function viewOfficial(){
  var f = state.f, r = offList();
  function chips(obj, key){ return Object.keys(obj).map(function(k){ return '<button class="chip" type="button" data-f'+key+'="'+k+'" aria-pressed="'+(f[key][k]?'true':'false')+'">'+esc(obj[k])+'</button>'; }).join(""); }
  var tp = {}; Object.keys(T().topics).forEach(function(k){ tp[k] = T().topics[k][0]; });
  return '<main><div class="layout"><aside class="rail"><a class="linkbtn" href="#latest">'+T().back+'</a>'+railOpen()+
    '<div><h3><label for="fq">'+T().search+'</label></h3><input class="search" id="fq" type="search" value="'+esc(f.q)+'"></div>'+
    '<div><h3>'+T().topic+'</h3><div class="chips">'+chips(tp,"topic")+'</div></div>'+
    '<div><h3>'+T().level+'</h3><div class="chips">'+chips(T().jur,"jur")+'</div></div></div></aside>'+
    '<section><div class="topichead"><div><h2>'+XT().off+'</h2><p>'+XT().offLead+'</p></div></div><p class="count" id="ocount">'+offCount(r)+'</p><div id="olist">'+r.html+'</div></section></div></main>';
}
function refreshOff(){ var l = document.getElementById("olist"); if (!l) return render(); var r = offList(); l.innerHTML = r.html; document.getElementById("ocount").textContent = offCount(r); }
function loadDigest(){
  try { fetch("data/digest.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : null; }).then(function(d){
    if (!d || !d.items || !d.items.length) return;
    var have = {}; ITEMS.forEach(function(it){ have[it.id] = 1; });
    d.items.forEach(function(it){
      if (!it || !it.id || have[it.id] || !it.h || !it.d || !it.u || !it.u.length) return;
      if (it.id.indexOf("item-") !== 0) it.id = "item-" + it.id;
      it.j = it.j || []; it.k = (it.k || []).filter(isTopic); it.t = L.en.types[it.t] ? it.t : "guide"; it.s = it.s || "";
      if (it.nl) TR.nl[it.id] = it.nl; if (it.fr) TR.fr[it.id] = it.fr;
      ITEMS.push(it); have[it.id] = 1;
    });
    var gone = {}; d.items.forEach(function(it){ (it && it.replaces || []).forEach(function(id){ gone[id] = 1; }); });
    for (var i = ITEMS.length - 1; i >= 0; i--) if (gone[ITEMS[i].id]) ITEMS.splice(i, 1);
    ITEMS.sort(function(a, b){ return a.d < b.d ? 1 : a.d > b.d ? -1 : 0; });
    render();
    // once every publication in scope has a verdict, show only entries that rest on a relevant one
    fetch("data/qualified.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : null; }).then(function(q){
      if (!q || !q.active || !q.relevant) return;
      var ok = {}; q.relevant.forEach(function(id){ ok[id] = 1; });
      for (var i = ITEMS.length - 1; i >= 0; i--) { var it = ITEMS[i];
        if (!(it.inbox && it.inbox.some(function(id){ return ok[id]; }))) ITEMS.splice(i, 1); }
      QUAL = q; render();
      fetch("data/ruling-groups.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : null; }).then(function(g){ applyGroups(g); render(); }).catch(function(){});
    }).catch(function(){});
  }).catch(function(){}); } catch(e){}
}
function loadFeed(){
  try { fetch("data/feed.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : null; }).then(function(d){
    if (d && d.items && d.items.length){ FEED = d.items; feedMeta = d; var r = route(); if (r === "official" || r === "latest" || isTopic(r)) render(); }
  }).catch(function(){}); } catch(e){}
}

function viewSubscribe(){
  var p = saved || {}, t = T();
  function cb(name, val, label, def){ var c = p[name] ? p[name].indexOf(val)>=0 : def; return '<label><input type="checkbox" name="'+name+'" value="'+val+'"'+(c?' checked':'')+' id="'+name+'-'+val+'"> '+esc(label)+'</label>'; }
  function rb(name, val, label, c){ return '<label><input type="radio" name="'+name+'" value="'+val+'"'+(c?' checked':'')+' id="'+name+'-'+val+'"> '+esc(label)+'</label>'; }
  var ext = p.aud === "external", len = p.len || "short", fq = p.freq || "weekly";
  return '<main><div class="panel"><h2>'+t.subscribe+'</h2><p>'+t.subP+'</p><form class="sub" id="subform">'+
  '<fieldset><legend>'+t.iam+'</legend><div class="opts">'+rb("aud","internal",t.staff,!ext)+rb("aud","external",t.client,ext)+'</div></fieldset>'+
  '<div class="fields"><div class="field"><label for="first">'+t.first+'</label><input type="text" id="first" required autocomplete="given-name" value="'+esc(p.first||"")+'"></div>'+
    '<div class="field"><label for="name">'+t.name+'</label><input type="text" id="name" required autocomplete="family-name" value="'+esc(p.name||"")+'"></div>'+
    '<div class="field" id="companyField"'+(ext?'':' hidden')+'><label for="company">'+t.company+'</label><input type="text" id="company" autocomplete="organization"'+(ext?' required':'')+' value="'+esc(p.company||"")+'"></div>'+
    '<div class="field"><label for="email">'+t.email+'</label><input type="email" id="email" required autocomplete="email"></div>'+
    '<div class="opts" id="contactField"'+(ext?'':' hidden')+'><label><input type="checkbox" id="contact"'+(p.contact?' checked':'')+'> '+t.contact+'</label></div></div>'+
  '<fieldset><legend>'+t.topicsL+'</legend><div class="opts">'+Object.keys(t.topics).map(function(id){return cb("topics",id,t.topics[id][0],true);}).join("")+'</div></fieldset>'+
  '<fieldset><legend>'+t.levels+'</legend><div class="opts">'+Object.keys(t.jur).map(function(k){return cb("levels",k,t.jur[k],true);}).join("")+'</div></fieldset>'+
  '<fieldset><legend>'+t.length+'</legend><div class="opts">'+rb("len","micro",t.lMicro,len==="micro")+rb("len","short",t.lShort,len==="short")+rb("len","long",t.lLong,len==="long")+'</div></fieldset>'+
  '<fieldset><legend>'+t.freq+'</legend><div class="opts">'+rb("freq","weekly",t.weekly,fq==="weekly")+rb("freq","daily",t.daily,fq==="daily")+rb("freq","monthly",t.monthly,fq==="monthly")+'</div></fieldset>'+
  '<fieldset><legend>'+t.lang+'</legend><div class="opts">'+rb("dlang","en","English",state.lang==="en")+rb("dlang","nl","Nederlands",state.lang==="nl")+rb("dlang","fr","Français",state.lang==="fr")+'</div></fieldset>'+
  '<div><button class="btn" type="submit" disabled>'+t.save+'</button> <span class="preview inl">'+t.preview+'</span></div><div id="submsg" role="status"></div></form></div></main>';
}
// ---- status page: last run, each source, the processing steps, with a light per line
var ST = null, PROC = null, MAINT = null, STERR = false;
var SL = {
 en:{h:"Status", sw:"Software and security", swChk:"checked {d}", swStale:"Not checked for {n} days", swRow:"Software updates", swG:"All software is up to date.", swA:"Routine maintenance is in progress.", swR:"A security update is being prepared.", run:"Last collection run", ago:"{n} hours ago", agoM:"{n} minutes ago", src:"Sources", proc:"Processing", newest:"Newest publication", n26:"In 2026", ok:"Up to date", none:"Nothing new since {d}", stalled:"The index we read has published nothing since {d}", err:"Failed in the last run; it is tried again on the next", late:"No run for {n} hours", assess:"Assessment", write:"Summaries", waitA:"{n} publications waiting for a verdict", waitW:"{n} relevant publications waiting for a summary", done:"Nothing waiting", all:"{n} publications assessed", setaside:"{n} rulings could not be downloaded and are retried nightly", blocked:"The site refused the download", walking:"The list of rulings is being read again", texts:"Official texts", gaveup:"{n} official text(s) could not be downloaded", log:"Open the compliance log", sum:"Totals per month and topic (CSV)", dl:"Downloads", today:"today", day1:"1 day ago", days:"{n} days ago", quiet:"Nothing new for longer than usual", pubs:"Publications", tAssessed:"Publications assessed", tRelevant:"Found relevant", tIn2026:"in 2026", tIssues:"Points of attention", tSee:"see the coloured lines below", tNone:"everything is running", checked:"Last checked", in24:"Last 24 hours", cNew:"New", cAss:"Assessed", cRel:"Relevant", explain:"Every source is checked on every run; the Council of State only at night, when it allows automated reading. Newest publication is the date of the latest item the source has published.", wFail:"{n} could not be written in the last run", tFail:"{n} downloads failed in the last run and are retried", aErr:"The last assessment run reported an error", tPoints:"{n} points of attention below", errSince:"Failing since {d}, {t} ({n} runs in a row)", load:"Loading…", fail:"The status could not be loaded."},
 nl:{h:"Status", sw:"Software en beveiliging", swChk:"nagekeken {d}", swStale:"Al {n} dagen niet nagekeken", swRow:"Software-updates", swG:"Alle software is bijgewerkt.", swA:"Gewoon onderhoud is bezig.", swR:"Een beveiligingsupdate wordt voorbereid.", run:"Laatste verzamelronde", ago:"{n} uur geleden", agoM:"{n} minuten geleden", src:"Bronnen", proc:"Verwerking", newest:"Recentste publicatie", n26:"In 2026", ok:"Bijgewerkt", none:"Niets nieuws sinds {d}", stalled:"De index die we lezen heeft niets gepubliceerd sinds {d}", err:"Mislukt in de laatste ronde; wordt bij de volgende opnieuw geprobeerd", late:"Geen ronde sinds {n} uur", assess:"Beoordeling", write:"Samenvattingen", waitA:"{n} publicaties wachten op een oordeel", waitW:"{n} relevante publicaties wachten op een samenvatting", done:"Niets in de wachtrij", all:"{n} publicaties beoordeeld", setaside:"{n} arresten konden niet worden gedownload en worden elke nacht opnieuw geprobeerd", blocked:"De site weigerde de download", walking:"De lijst van uitspraken wordt opnieuw gelezen", texts:"Officiële teksten", gaveup:"{n} officiële tekst(en) konden niet worden gedownload", log:"Open het nalevingslogboek", sum:"Totalen per maand en domein (CSV)", dl:"Downloads", today:"vandaag", day1:"1 dag geleden", days:"{n} dagen geleden", quiet:"Langer dan gewoonlijk niets nieuws", pubs:"Publicaties", tAssessed:"Publicaties beoordeeld", tRelevant:"Relevant bevonden", tIn2026:"in 2026", tIssues:"Aandachtspunten", tSee:"zie de gekleurde regels hieronder", tNone:"alles loopt", checked:"Laatst gecontroleerd", in24:"Laatste 24 uur", cNew:"Nieuw", cAss:"Beoordeeld", cRel:"Relevant", explain:"Elke bron wordt bij elke ronde gecontroleerd; de Raad van State alleen 's nachts, wanneer geautomatiseerd lezen is toegestaan. Recentste publicatie is de datum van het laatste item dat de bron heeft gepubliceerd.", wFail:"{n} konden in de laatste ronde niet worden geschreven", tFail:"{n} downloads mislukten in de laatste ronde en worden opnieuw geprobeerd", aErr:"De laatste beoordelingsronde meldde een fout", tPoints:"{n} aandachtspunten hieronder", errSince:"Mislukt sinds {d}, {t} ({n} rondes na elkaar)", load:"Laden…", fail:"De status kon niet worden geladen."},
 fr:{h:"État", sw:"Logiciels et sécurité", swChk:"contrôlé {d}", swStale:"Pas de contrôle depuis {n} jours", swRow:"Mises à jour logicielles", swG:"Tous les logiciels sont à jour.", swA:"Une maintenance de routine est en cours.", swR:"Une mise à jour de sécurité est en préparation.", run:"Dernière collecte", ago:"il y a {n} heures", agoM:"il y a {n} minutes", src:"Sources", proc:"Traitement", newest:"Publication la plus récente", n26:"En 2026", ok:"À jour", none:"Rien de nouveau depuis le {d}", stalled:"L'index que nous lisons n'a rien publié depuis le {d}", err:"Échec lors de la dernière collecte ; nouvel essai à la suivante", late:"Aucune collecte depuis {n} heures", assess:"Évaluation", write:"Résumés", waitA:"{n} publications en attente d'un verdict", waitW:"{n} publications pertinentes en attente d'un résumé", done:"Rien en attente", all:"{n} publications évaluées", setaside:"{n} arrêts n'ont pas pu être téléchargés et sont réessayés chaque nuit", blocked:"Le site a refusé le téléchargement", walking:"La liste des décisions est relue", texts:"Textes officiels", gaveup:"{n} texte(s) officiel(s) n'ont pas pu être téléchargés", log:"Ouvrir le registre de conformité", sum:"Totaux par mois et domaine (CSV)", dl:"Téléchargements", today:"aujourd'hui", day1:"il y a 1 jour", days:"il y a {n} jours", quiet:"Rien de nouveau depuis plus longtemps que d'habitude", pubs:"Publications", tAssessed:"Publications évaluées", tRelevant:"Jugées pertinentes", tIn2026:"en 2026", tIssues:"Points d'attention", tSee:"voir les lignes colorées ci-dessous", tNone:"tout fonctionne", checked:"Dernière vérification", in24:"Dernières 24 heures", cNew:"Nouveau", cAss:"Évalué", cRel:"Pertinent", explain:"Chaque source est vérifiée à chaque collecte ; le Conseil d'État seulement la nuit, lorsque la lecture automatisée est autorisée. Publication la plus récente est la date du dernier élément publié par la source.", wFail:"{n} n'ont pas pu être rédigés lors de la dernière collecte", tFail:"{n} téléchargements ont échoué lors de la dernière collecte et sont réessayés", aErr:"La dernière évaluation a signalé une erreur", tPoints:"{n} points d'attention ci-dessous", errSince:"En échec depuis le {d}, {t} ({n} collectes de suite)", load:"Chargement…", fail:"L'état n'a pas pu être chargé."}
};
var SNAME = {eurlex:"EUR-Lex", staatsblad:"Belgisch Staatsblad / Moniteur belge", gwh:"Grondwettelijk Hof / Cour constitutionnelle", rvs:"Raad van State / Conseil d'État", cass:"Hof van Cassatie / Cour de cassation", codex:"Vlaamse Codex", rvvb:"Raad voor Vergunningsbetwistingen", wallex:"Wallex", council:"Council of the EU"};
var SDAYS = {eurlex:7, staatsblad:10, gwh:21, rvs:14, cass:60, codex:14, rvvb:45, wallex:45, council:60};   // days without anything new before a line turns amber
function loadStatus(){
  if (ST || STERR) return;
  Promise.all([fetch("data/status.json", {cache:"no-store"}).then(function(r){ return r.json(); }),
               fetch("data/processing.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : {}; }).catch(function(){ return {}; }),
               fetch("data/maintenance.json", {cache:"no-store"}).then(function(r){ return r.ok ? r.json() : null; }).catch(function(){ return null; })])
    .then(function(a){ ST = a[0]; PROC = a[1] || {}; MAINT = a[2]; if (route() === "status") render(); })
    .catch(function(){ STERR = true; if (route() === "status") render(); });
}
function dmy(d){ var p = String(d).slice(0,10).split("-"); return parseInt(p[2],10)+"/"+parseInt(p[1],10)+"/"+p[0].slice(2); }
function daysAgo(d, now){ var a = new Date(String(d).slice(0,10)+"T00:00:00Z").getTime(), t = new Date(new Date(now).toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"})+"T00:00:00Z").getTime(); return Math.max(0, Math.round((t - a) / 86400000)); }
function rel(d, now){ var n = daysAgo(d, now), L = SL[state.lang]; return n === 0 ? L.today : n === 1 ? L.day1 : L.days.replace("{n}", n); }
function statusLines(st, proc, now){
  var L = SL[state.lang], out = {run:null, src:[], proc:[]};
  function f(s, n, d){ return s.replace("{n}", n).replace("{d}", d ? dmy(d) : ""); }
  var hrs = Math.round(Math.max(0, now - new Date(st.ran).getTime()) / 3600000);
  var ranDay = new Date(st.ran).toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"});
  var ranTime = new Date(st.ran).toLocaleTimeString("en-GB", {hour:"2-digit", minute:"2-digit", timeZone:"Europe/Brussels"});
  out.run = {light: hrs < 6 ? "g" : hrs < 24 ? "a" : "r", name: L.run, when: rel(ranDay, now)+", "+ranTime, date: dmy(ranDay), note: hrs >= 6 ? f(L.late, hrs) : ""};
  ["eurlex","staatsblad","gwh","rvs","cass","codex","rvvb","wallex","council"].forEach(function(k){
    var s = (st.sources || {})[k]; if (!s) return;
    var newest = (st.newest || {})[k] || "", sm = s.summary || {};
    var age = newest ? daysAgo(newest, now) : 0;
    var light = "g", note = "";
    if (!s.ok){
      // one failed run is retried on the next and shows amber; a source failing run after run shows red, with the moment it began
      var n = s.failed_runs || 1, since = s.failing_since ? new Date(s.failing_since) : null;
      if (n > 1 && since){
        var sd = since.toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"}), stt = since.toLocaleTimeString("en-GB", {hour:"2-digit", minute:"2-digit", timeZone:"Europe/Brussels"});
        light = "r"; note = L.errSince.replace("{d}", dmy(sd)).replace("{t}", stt).replace("{n}", n);
      } else { light = "a"; note = L.err; }
    }
    else if (s.index_stalled_since){ light = "r"; note = f(L.stalled, 0, s.index_stalled_since); }
    else if (sm.blocked){ light = "r"; note = L.blocked; }
    else if (k === "rvs" && sm.skipped){ light = "a"; note = f(L.setaside, sm.skipped); }
    else if (k === "rvvb" && sm.finished === false){ light = "a"; note = L.walking; }
    else if (newest && age > SDAYS[k]){ light = "a"; note = L.quiet; }
    var chk = (k === "rvs" || k === "rvvb") && sm.updated ? sm.updated : st.ran;
    var chkDay = new Date(chk).toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"});
    var chkTime = new Date(chk).toLocaleTimeString("en-GB", {hour:"2-digit", minute:"2-digit", timeZone:"Europe/Brussels"});
    // counts over the last 24 hours, added up from the runs in that time
    var nw, as, rl, cut = now - 86400000;
    if (st.recent){ nw = 0; st.recent.forEach(function(r){ if (new Date(r.ran).getTime() >= cut) nw += (r["new"] || {})[k] || 0; }); }
    var rec = proc && proc.assessment && proc.assessment.recent;
    if (rec && k !== "council"){ as = 0; rl = 0; rec.forEach(function(r){ if (new Date(r.at).getTime() >= cut && r.by && r.by[k]){ as += r.by[k].assessed || 0; rl += r.by[k].relevant || 0; } }); }
    out.src.push({light:light, name:SNAME[k], newest:newest, date: newest ? dmy(newest) : "", checked: rel(chkDay, now), ctime: chkTime, n:(st.in_scope || {})[k], note:note, nw: nw, as: as, rl: rl});
  });
  var a = (proc && proc.assessment) || {}, w = (proc && proc.writer) || {}, t = st.texts || {};
  if (a.in_scope !== undefined) out.proc.push({light: (proc && proc.last_error) ? "r" : a.waiting ? "a" : "g", name: L.assess, note: (proc && proc.last_error) ? L.aErr : a.waiting ? f(L.waitA, a.waiting) : f(L.all, a.assessed)});
  if (w.waiting !== undefined) out.proc.push({light: w.waiting > 25 ? "r" : (w.waiting || w.failed) ? "a" : "g", name: L.write, note: [w.waiting ? f(L.waitW, w.waiting) : "", w.failed ? f(L.wFail, w.failed) : ""].filter(Boolean).join(". ") || L.done});
  if (t.given_up !== undefined) var tf = 0; Object.keys(t).forEach(function(k){ if (t[k] && t[k].failed) tf += t[k].failed; });
  out.proc.push({light: t.given_up > 10 ? "r" : (t.given_up || tf) ? "a" : "g", name: L.texts, note: [t.given_up ? f(L.gaveup, t.given_up) : "", tf ? f(L.tFail, tf) : ""].filter(Boolean).join(". ") || L.ok});
  out.assessed = a.assessed; out.relevant = a.relevant;
  out.issues = out.src.concat(out.proc, [out.run]).filter(function(x){ return x.light !== "g"; }).length;
  return out;
}
// software and security (ops/maintenance.py, twice a day): this public page shows the light and a general line
// only; which packages are affected is shown to staff on the operations page, never here
function softwareLine(m, now){
  var L = SL[state.lang], sm = m && m.summary;
  if (!sm || !{g:1, a:1, r:1}[sm.light]) return null;
  var at = sm.checked_at || m.checked; if (!at || isNaN(new Date(at).getTime())) return null;
  var day = new Date(at).toLocaleDateString("sv-SE", {timeZone:"Europe/Brussels"}), n = daysAgo(day, now);
  var light = sm.light, note = L["sw"+light.toUpperCase()];
  if (n > 2){ light = light === "r" ? "r" : "a"; note = L.swStale.replace("{n}", n)+". "+note; }
  return {light: light, name: L.swRow, note: note+" ("+L.swChk.replace("{d}", rel(day, now))+")"};
}
function viewStatus(){
  var L = SL[state.lang];
  if (STERR) return '<main><div class="panel"><h2>'+L.h+'</h2><p>'+L.fail+'</p></div></main>';
  if (!ST){ loadStatus(); return '<main><div class="panel"><h2>'+L.h+'</h2><p>'+L.load+'</p></div></main>'; }
  var s = statusLines(ST, PROC, Date.now());
  function dot(c){ return '<span class="lamp lamp-'+c+'" role="img" aria-label="'+({g:"OK",a:"!",r:"!!"})[c]+'"></span>'; }
  function num(n){ return n === undefined || n === null ? "–" : String(n).replace(/\B(?=(\d{3})+(?!\d))/g, state.lang === "en" ? "," : "."); }
  function tile(label, value, sub, lamp){ return '<div class="tile"><div class="tl">'+(lamp ? dot(lamp)+' ' : '')+esc(label)+'</div><div class="tv">'+esc(value)+'</div>'+(sub ? '<div class="ts">'+esc(sub)+'</div>' : '')+'</div>'; }
  function c(v){ return v === undefined || v === null ? '<span class="na">–</span>' : '<b'+(v ? '' : ' class="zero"')+'>'+num(v)+'</b>'; }
  function srow(x){ return '<li class="srow"><div class="s1">'+dot(x.light)+'</div><div class="s2"><b>'+esc(x.name)+'</b>'+(x.note ? '<span class="sn sn-'+x.light+'">'+esc(x.note)+'</span>' : '')+
    '<span class="smeta">'+esc(L.checked.toLowerCase())+' '+esc(x.checked)+' '+esc(x.ctime)+(x.date ? ' · '+esc(L.newest.toLowerCase())+' '+esc(x.date) : '')+'</span></div>'+
    '<div class="sc sk"><b>'+esc(x.checked)+'</b><span>'+esc(x.ctime)+'</span></div><div class="sc sk">'+(x.date ? '<b>'+esc(x.date)+'</b><span>'+esc(rel(x.newest, Date.now()))+'</span>' : '')+'</div></li>'; }
  function prow(x){ return '<li class="srow two"><div class="s1">'+dot(x.light)+'</div><div class="s2"><b>'+esc(x.name)+'</b></div><div class="s5">'+esc(x.note)+'</div></li>'; }
  var all = s.src.concat(s.proc, [s.run]), worst = all.some(function(x){ return x.light === "r"; }) ? "r" : all.some(function(x){ return x.light === "a"; }) ? "a" : "g";
  return '<main><div class="panel status"><h2>'+L.h+'</h2>'+
    '<div class="tiles three">'+tile(L.run, s.run.when, s.run.note || (s.issues ? L.tPoints.replace("{n}", s.issues) : L.tNone), worst)+tile(L.tAssessed, num(s.assessed), L.tIn2026)+tile(L.tRelevant, num(s.relevant), L.tIn2026)+'</div>'+
    '<h3>'+L.src+'</h3><p class="snote">'+L.explain+'</p><div class="shead"><span></span><span></span><span>'+L.checked+'</span><span>'+L.newest+'</span></div><ul class="srows">'+s.src.map(srow).join("")+'</ul>'+
    '<h3>'+L.proc+'</h3><ul class="srows">'+s.proc.map(prow).join("")+'</ul>'+
    (function(){ var sw = softwareLine(MAINT, Date.now()); return sw ? '<h3>'+L.sw+'</h3><ul class="srows">'+prow(sw)+'</ul>' : ''; })()+
    '<p class="sfoot"><a class="btn" href="compliance.html">'+L.log+'</a></p></div></main>';
}
function viewAbout(){
  var t = T();
  function sec(s){ return (s[0] ? '<h3>'+esc(s[0])+'</h3>' : '')+'<p>'+esc(s[1])+'</p>'; }
  return '<main><div class="panel"><h2>'+t.aboutH+'</h2>'+sec(t.about[0])+sec(t.about[1])+
  (function(){ var a = AB[state.lang]; function li(x){ return '<li>'+esc(x)+'</li>'; }
    return '<h3>'+a.srcH+'</h3><p>'+esc(a.srcIntro)+'</p><div class="srcgrid">'+a.src.map(function(x){return '<div><b>'+esc(x[0])+'</b><span>'+esc(x[1])+'</span></div>';}).join("")+'</div>'+
      '<h3>'+a.edH+'</h3><p>'+esc(a.edIntro)+'</p><div class="srcgrid" id="edlist">'+edListHTML()+'</div><p class="gap">'+esc(a.edCited)+' '+esc(a.ed)+'.</p>'+
      '<h3>'+a.filterH+'</h3><ol class="flt">'+a.filter.map(li).join("")+'</ol><p class="gap"><span class="preview inl">'+T().preview+'</span> '+esc(a.gap)+'</p>'+
      '<details class="tech"><summary>'+a.fdH+'</summary><ul>'+a.fd.map(li).join("")+'</ul></details><details class="tech"><summary>'+a.techH+'</summary><ul>'+a.tech.map(function(x,i){ return '<li>'+esc(x)+(TECHL[i]||[]).map(function(u){ return ' <a href="'+u[1]+'" target="_blank" rel="noopener">'+u[0]+'</a>'; }).join("")+'</li>'; }).join("")+'</ul></details>'; })()+
  sec(t.about[2])+sec(t.about[3])+'<p><a href="https://www.sertius.be/" target="_blank" rel="noopener">sertius.be</a></p></div></main>';
}
function chrome(){
  var t = T();
  document.documentElement.lang = state.lang;
  document.getElementById("langs").innerHTML = Object.keys(LANGS).map(function(k){ return '<button type="button" data-lang="'+k+'" aria-pressed="'+(state.lang===k)+'">'+LANGS[k]+'</button>'; }).join("");
  document.getElementById("preview").textContent = t.preview;
  document.getElementById("foot").innerHTML = '<a href="#latest">'+t.latest+'</a><a href="#subscribe">'+t.subscribe+'</a><a href="#official">'+XT().off+'</a><a href="#about">'+t.aboutL+'</a><a href="#status">'+SL[state.lang].h+'</a><a href="https://www.sertius.be/" target="_blank" rel="noopener">sertius.be</a>';
  document.getElementById("footnote").textContent = t.foot;
  staffLinks();
}
/* Links to the staff pages, for those allowed to open them. Only on the app server: the public copy on
   GitHub Pages has no sign-in, so there is nothing to ask and no links are shown. */
/* On GitHub Pages there is no sign-in: the release and operations pages there work with a GitHub token
   kept in this browser (release.html, "Connect this browser"). So the links show in a browser that holds
   that token, and nowhere else. */
var STAFF_PAGES_L = {en:{label:"Staff", release:"Releases", ops:"Operations"},
  nl:{label:"Medewerkers", release:"Releases", ops:"Werking"}, fr:{label:"Collaborateurs", release:"Versions", ops:"Fonctionnement"}};
function staffLinksPages(box){
  var tok = ""; try { tok = localStorage.getItem("slu-release-token") || ""; } catch (e) {}
  if (!tok) { box.hidden = true; return; }
  var seg = location.pathname.split("/")[1] || "", base = "/" + (seg ? seg + "/" : ""), w = STAFF_PAGES_L[state.lang] || STAFF_PAGES_L.en;
  staffLinksDraw(box, {label:w.label, links:[{href:base+"release.html", label:w.release}, {href:base+"ops.html", label:w.ops}]});
}
function staffLinksDraw(box, d){
  while (box.firstChild) box.removeChild(box.firstChild);
  if (!d.links || !d.links.length) { box.hidden = true; return; }
  var h = document.createElement("span"); h.textContent = d.label; box.appendChild(h);
  d.links.forEach(function(l){ var a = document.createElement("a"); a.href = l.href; a.textContent = l.label; box.appendChild(a); });
  box.hidden = false;
}
function staffLinks(){
  var box = document.getElementById("stafflinks");
  if (!box || location.protocol === "file:") return;
  if (/github\.io$/.test(location.hostname)) { staffLinksPages(box); return; }
  fetch("/api/me/links?lang="+state.lang, {credentials:"same-origin", cache:"no-store"})
    .then(function(r){ return r.ok ? r.json() : {links:[]}; })
    .then(function(d){ staffLinksDraw(box, d); })
    .catch(function(){ box.hidden = true; });
}
function render(){
  var r = route(), app = document.getElementById("app");
  chrome();
  var one = null; if (r.indexOf("item-") === 0) ITEMS.forEach(function(it){ if (it.id === r) one = it; });
  if (one) app.innerHTML = viewItem(one);
  else if (r==="subscribe") app.innerHTML = viewSubscribe();
  else if (r==="about") app.innerHTML = viewAbout();
  else if (r==="status") app.innerHTML = viewStatus();
  else if (r==="official") app.innerHTML = viewOfficial();
  else { state.topic = isTopic(r) ? r : ""; app.innerHTML = viewList(); }
}
function refreshList(){
  var l = document.getElementById("list"); if (!l) return render();
  var res = listHTML(); l.innerHTML = res.html;
  document.getElementById("count").textContent = shown(res.n);
}
document.addEventListener("click", function(e){
  var el = e.target.closest ? e.target.closest("button") : null; if (!el) return;
  var ds = el.dataset || {};
  if (ds.lang){ state.lang = ds.lang; try { localStorage.setItem("slu-lang", ds.lang); } catch(err){} render(); }
  else if (ds.topic){ if (route() !== ds.topic) location.hash = ds.topic; }
  else if (ds.jur || ds.type || ds.year){ var key = ds.jur ? "jur" : ds.type ? "type" : "year", v = ds[key]; state[key][v] = !state[key][v]; el.setAttribute("aria-pressed", state[key][v]); refreshList(); }
  else if (ds.len){ state.len = ds.len; render(); }
  else if (ds.fjur || ds.ftopic){ var fk = ds.fjur ? "jur" : "topic", fv = ds.fjur || ds.ftopic; state.f[fk][fv] = !state.f[fk][fv]; state.f.n = 150; el.setAttribute("aria-pressed", state.f[fk][fv]); refreshOff(); }
  else if (ds.more){ state.f.n += 150; refreshOff(); }
  else if (ds.page){ state.page = parseInt(ds.page, 10) || 1; refreshList(); var top = document.getElementById("count") || document.getElementById("list"); if (top && top.scrollIntoView) top.scrollIntoView({block:"start"}); }
  else if (el.id === "clear"){ state.q=""; state.jur={}; state.type={}; state.year={}; render(); }
});
document.addEventListener("input", function(e){ if (e.target.id === "q"){ state.q = e.target.value; refreshList(); } else if (e.target.id === "fq"){ state.f.q = e.target.value; state.f.n = 150; refreshOff(); } });
document.addEventListener("change", function(e){
  if (e.target.name !== "aud") return;
  var ext = e.target.value === "external";
  document.getElementById("companyField").hidden = !ext;
  document.getElementById("contactField").hidden = !ext;
  document.getElementById("company").required = ext;
});
document.addEventListener("submit", function(e){
  if (e.target.id !== "subform") return;
  e.preventDefault();
  var f = e.target, get = function(n){ return Array.prototype.slice.call(f.querySelectorAll('[name="'+n+'"]:checked')).map(function(x){return x.value;}); };
  var aud = get("aud")[0], ext = aud === "external";
  saved = {aud:aud, first:document.getElementById("first").value.trim(), name:document.getElementById("name").value.trim(), company: ext ? document.getElementById("company").value.trim() : "",
    contact: ext && document.getElementById("contact").checked, topics:get("topics"), levels:get("levels"), len:get("len")[0], freq:get("freq")[0], lang:get("dlang")[0]};
  state.len = saved.len;
  try { localStorage.setItem("slu-prefs", JSON.stringify(saved)); } catch(err){}
  document.getElementById("submsg").innerHTML = '<div class="note ok">'+esc(T().thanks.replace("{name}", saved.first || saved.name))+'</div>';
});
document.addEventListener("click", function(e){ var b = e.target.closest ? e.target.closest("[data-fo]") : null; if (!b) return;
  state.fo = !state.fo; var box = b.nextElementSibling; if (box) box.classList.toggle("open", state.fo);
  b.setAttribute("aria-expanded", String(state.fo)); b.lastChild.textContent = state.fo ? "−" : "+"; });
window.addEventListener("hashchange", function(){ render(); if (!isTopic(route()) && route()!=="latest") window.scrollTo(0,0); });
render();
loadFeed();
loadDigest();
loadSources();
