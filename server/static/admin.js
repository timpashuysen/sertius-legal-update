/* Management pages for Sertius staff: people, customers and sites, change log.
   Talks to the JSON API under /staff/api (server/admin.py). Rights are decided by the server;
   this page only hides what the signed-in person may not do anyway.
   Data from the API is only ever put in the page with textContent, never as HTML. */
(function () {
  "use strict";

  var LANGS = ["en", "nl", "fr"];
  var LEVELS = ["EU", "BE", "VL", "BRU", "WAL"];
  var SITE_LEVELS = ["VL", "BRU", "WAL"];
  var RANK = { superuser: 3, admin: 2, sertius: 1, customer: 0, site: 0 };
  var STAFF = ["superuser", "admin", "sertius"];

  var T = {
    en: {
      title: "Management", pagetitle: "Management",
      lead_people: "Who may sign in, with which role, for which customer or site. Every change is recorded in the change log.",
      lead_customers: "Customers and their sites, and the descriptions that later decide what each one is shown.",
      lead_log: "Every change made on these pages: who, what and when. The newest 200.",
      v_people: "People", v_customers: "Customers", v_log: "Change log",
      signout: "Sign out", language: "Language",
      r_superuser: "Superuser", r_admin: "Administrator", r_sertius: "Sertius employee", r_customer: "Customer", r_site: "Site user",
      k_client: "Client", k_prospect: "Prospect", k_sertius: "Sertius itself",
      s_active: "Active", s_closing: "Closing", s_closed: "Closed",
      search_people: "Search by name or e-mail address", search_orgs: "Search customers",
      invite: "Invite someone", invite_title: "Invite someone",
      invite_note: "The person can sign in once added: Sertius employees with their Sertius Microsoft account, customers with Microsoft, Google or Apple using this e-mail address.",
      email: "E-mail address", first_name: "First name", last_name: "Last name", role: "Role",
      organisation: "Customer", site: "Site", choose: "Choose…", legal_reviewer: "Legal reviewer (may approve entries and editions)",
      reviewer_short: "Legal reviewer",
      add: "Add", save: "Save", cancel: "Cancel", edit: "Change", withdraw: "Withdraw access", restore: "Restore access",
      col_person: "Person", col_role: "Role", col_place: "Customer / site", col_reviewer: "Reviewer", col_status: "Access",
      col_last: "Last sign-in", col_with: "Signs in with", col_when: "When", col_by: "By", col_action: "What", col_target: "Concerns", col_detail: "Details",
      active: "Active", withdrawn: "Withdrawn", never: "Never", yes: "Yes", no: "No",
      people_count: function (n) { return n === 1 ? "1 person" : n + " people"; },
      people_more: "Only the first 500 are shown. Narrow the search.",
      no_people: "Nobody matches.", no_orgs: "No customers yet.", no_events: "Nothing recorded yet.",
      not_yours: "You may not change this person.",
      confirm_withdraw: function (e) { return "Withdraw access for " + e + "? Open sessions end at once."; },
      confirm_restore: function (e) { return "Restore access for " + e + "?"; },
      saved: "Saved.", invited: function (e) { return e + " has been added and can now sign in."; },
      new_org: "New customer", new_org_title: "New customer", name: "Name", kind: "Kind",
      personalised: "Personalised", personalised_long: "Personalised: the customer and its sites see their own selection",
      readonly_tag: "General edition only",
      structure: "Customer", content: "Description and profile", sites: "Sites", add_site: "Add a site",
      structure_note: "Name, kind and the personalised switch can only be changed by an administrator.",
      description: "Description", description_hint: "Who the customer is: ownership, sector, what it makes.",
      site_description_hint: "What happens on the site: activities, permits, particular situations.",
      sector: "Sector", topics: "Topics", topics_hint: "Separated by commas. Empty: all topics.",
      levels: "Levels", levels_hint: "None selected: all levels.",
      lv_EU: "EU", lv_BE: "Federal", lv_VL: "Flanders", lv_BRU: "Brussels", lv_WAL: "Wallonia",
      profile: "Profile (JSON)", profile_hint: "A JSON object, used for personalisation. Empty: {}.",
      profile_bad: "This is not a valid JSON object.",
      address: "Address", municipality: "Municipality", level: "Region", status: "Status", none: "None",
      site_count: function (n) { return n === 1 ? "1 site" : n + " sites"; },
      people_in: function (n) { return n === 1 ? "1 person" : n + " people"; },
      no_sites: "No sites yet.", pick_org: "Choose a customer on the left.",
      described: "Description last changed", created: "Added",
      a_person_create: "Person added", a_person_update: "Person changed",
      a_organisation_create: "Customer added", a_organisation_update: "Customer changed",
      a_site_create: "Site added", a_site_update: "Site changed",
      a_person_export: "Personal data downloaded", a_person_erase: "Personal data erased",
      a_emergency_grant_superuser: "Superuser appointed (emergency procedure)",
      a_emergency_link: "One-time sign-in link made (emergency procedure)",
      a_emergency_sign_in: "Signed in with a one-time link (emergency procedure)",
      a_emergency_end_sessions: "Sessions ended (emergency procedure)",
      by_host: "Emergency procedure, on the server", target_all: "Everyone",
      h_no_superuser: "No superuser can sign in. Nobody can appoint administrators or release a new version until one is appointed through the emergency procedure (EMERGENCY.md on the server).",
      h_one_superuser: "Only one superuser can sign in. Add a second, so production never depends on one person.",
      h_superusers_never_signed_in: "None of the superusers has signed in yet. Make sure at least one of them actually can.",
      h_hint_a: "You can do this under ", h_hint_b: ": invite someone with the role Superuser, or change the role of someone already listed.",
      download: "Download data", erase: "Erase", erased_person: "Erased person", erased_tag: "Erased",
      downloaded: function (f) { return "The data has been downloaded as " + f + "."; },
      erase_title: function (e) { return "Erase the personal data of " + e; },
      erase_what: "This removes the person's name and e-mail address, their sign-in accounts, open sessions and subscription, and their e-mail and IP addresses in the sign-in log and the change log.",
      erase_keep: "What remains is an anonymous record that this person existed and what they approved, so that past reviews stay traceable.",
      erase_final: "This cannot be undone. Download the data first if the person asked for a copy.",
      erase_type: "Type the person's e-mail address to confirm",
      erase_go: "Erase for good", erased_done: "The personal data has been erased.",
      refused: "Not done. The server answered: ", failed: "Not done: the server could not be reached.",
      today: "today", yesterday: "1 day ago", days_ago: function (n) { return n + " days ago"; },
      loading: "Loading…", nothing_allowed: "Your role gives no access to these pages."
    },
    nl: {
      title: "Beheer", pagetitle: "Beheer",
      lead_people: "Wie mag aanmelden, met welke rol, voor welke klant of vestiging. Elke wijziging komt in het wijzigingslogboek.",
      lead_customers: "Klanten en hun vestigingen, en de beschrijvingen die later bepalen wat elk te zien krijgt.",
      lead_log: "Elke wijziging op deze pagina's: wie, wat en wanneer. De laatste 200.",
      v_people: "Personen", v_customers: "Klanten", v_log: "Wijzigingslogboek",
      signout: "Afmelden", language: "Taal",
      r_superuser: "Superuser", r_admin: "Beheerder", r_sertius: "Sertius-medewerker", r_customer: "Klant", r_site: "Vestigingsgebruiker",
      k_client: "Klant", k_prospect: "Prospect", k_sertius: "Sertius zelf",
      s_active: "Actief", s_closing: "Wordt gesloten", s_closed: "Gesloten",
      search_people: "Zoeken op naam of e-mailadres", search_orgs: "Klanten zoeken",
      invite: "Iemand uitnodigen", invite_title: "Iemand uitnodigen",
      invite_note: "Na toevoegen kan de persoon aanmelden: Sertius-medewerkers met hun Microsoft-account van Sertius, klanten met Microsoft, Google of Apple op dit e-mailadres.",
      email: "E-mailadres", first_name: "Voornaam", last_name: "Achternaam", role: "Rol",
      organisation: "Klant", site: "Vestiging", choose: "Kies…", legal_reviewer: "Juridisch nalezer (mag items en edities goedkeuren)",
      reviewer_short: "Juridisch nalezer",
      add: "Toevoegen", save: "Bewaren", cancel: "Annuleren", edit: "Wijzigen", withdraw: "Toegang intrekken", restore: "Toegang herstellen",
      col_person: "Persoon", col_role: "Rol", col_place: "Klant / vestiging", col_reviewer: "Nalezer", col_status: "Toegang",
      col_last: "Laatst aangemeld", col_with: "Meldt aan met", col_when: "Wanneer", col_by: "Door", col_action: "Wat", col_target: "Betreft", col_detail: "Details",
      active: "Actief", withdrawn: "Ingetrokken", never: "Nooit", yes: "Ja", no: "Nee",
      people_count: function (n) { return n === 1 ? "1 persoon" : n + " personen"; },
      people_more: "Alleen de eerste 500 worden getoond. Verfijn de zoekopdracht.",
      no_people: "Niemand gevonden.", no_orgs: "Nog geen klanten.", no_events: "Nog niets vastgelegd.",
      not_yours: "U mag deze persoon niet wijzigen.",
      confirm_withdraw: function (e) { return "Toegang intrekken voor " + e + "? Open sessies eindigen meteen."; },
      confirm_restore: function (e) { return "Toegang herstellen voor " + e + "?"; },
      saved: "Bewaard.", invited: function (e) { return e + " is toegevoegd en kan nu aanmelden."; },
      new_org: "Nieuwe klant", new_org_title: "Nieuwe klant", name: "Naam", kind: "Soort",
      personalised: "Gepersonaliseerd", personalised_long: "Gepersonaliseerd: de klant en zijn vestigingen zien hun eigen selectie",
      readonly_tag: "Alleen algemene editie",
      structure: "Klant", content: "Beschrijving en profiel", sites: "Vestigingen", add_site: "Vestiging toevoegen",
      structure_note: "Naam, soort en personalisatie kan alleen een beheerder wijzigen.",
      description: "Beschrijving", description_hint: "Wie de klant is: eigendom, sector, wat hij maakt.",
      site_description_hint: "Wat er op de vestiging gebeurt: activiteiten, vergunningen, bijzondere situaties.",
      sector: "Sector", topics: "Onderwerpen", topics_hint: "Gescheiden door komma's. Leeg: alle onderwerpen.",
      levels: "Niveaus", levels_hint: "Niets gekozen: alle niveaus.",
      lv_EU: "EU", lv_BE: "Federaal", lv_VL: "Vlaanderen", lv_BRU: "Brussel", lv_WAL: "Wallonië",
      profile: "Profiel (JSON)", profile_hint: "Een JSON-object, gebruikt voor personalisatie. Leeg: {}.",
      profile_bad: "Dit is geen geldig JSON-object.",
      address: "Adres", municipality: "Gemeente", level: "Gewest", status: "Status", none: "Geen",
      site_count: function (n) { return n === 1 ? "1 vestiging" : n + " vestigingen"; },
      people_in: function (n) { return n === 1 ? "1 persoon" : n + " personen"; },
      no_sites: "Nog geen vestigingen.", pick_org: "Kies links een klant.",
      described: "Beschrijving laatst gewijzigd", created: "Toegevoegd",
      a_person_create: "Persoon toegevoegd", a_person_update: "Persoon gewijzigd",
      a_organisation_create: "Klant toegevoegd", a_organisation_update: "Klant gewijzigd",
      a_site_create: "Vestiging toegevoegd", a_site_update: "Vestiging gewijzigd",
      a_person_export: "Persoonsgegevens gedownload", a_person_erase: "Persoonsgegevens gewist",
      a_emergency_grant_superuser: "Superuser aangesteld (noodprocedure)",
      a_emergency_link: "Eenmalige aanmeldlink gemaakt (noodprocedure)",
      a_emergency_sign_in: "Aangemeld met een eenmalige link (noodprocedure)",
      a_emergency_end_sessions: "Sessies beëindigd (noodprocedure)",
      by_host: "Noodprocedure, op de server", target_all: "Iedereen",
      h_no_superuser: "Geen enkele superuser kan aanmelden. Niemand kan beheerders aanstellen of een nieuwe versie vrijgeven tot er een is aangesteld via de noodprocedure (EMERGENCY.md op de server).",
      h_one_superuser: "Slechts één superuser kan aanmelden. Voeg een tweede toe, zodat de productie nooit van één persoon afhangt.",
      h_superusers_never_signed_in: "Geen van de superusers heeft al aangemeld. Ga na of minstens één van hen dat ook echt kan.",
      h_hint_a: "Dat kan onder ", h_hint_b: ": nodig iemand uit met de rol Superuser, of wijzig de rol van iemand die al in de lijst staat.",
      download: "Gegevens downloaden", erase: "Wissen", erased_person: "Gewiste persoon", erased_tag: "Gewist",
      downloaded: function (f) { return "De gegevens zijn gedownload als " + f + "."; },
      erase_title: function (e) { return "De persoonsgegevens van " + e + " wissen"; },
      erase_what: "Dit verwijdert de naam en het e-mailadres van de persoon, de aanmeldaccounts, open sessies en het abonnement, en de e-mail- en IP-adressen in het aanmeldlogboek en het wijzigingslogboek.",
      erase_keep: "Wat overblijft is een anoniem gegeven dat deze persoon bestond en wat hij of zij heeft goedgekeurd, zodat eerdere nalezingen te volgen blijven.",
      erase_final: "Dit kan niet ongedaan worden gemaakt. Download eerst de gegevens als de persoon om een kopie heeft gevraagd.",
      erase_type: "Typ het e-mailadres van de persoon ter bevestiging",
      erase_go: "Definitief wissen", erased_done: "De persoonsgegevens zijn gewist.",
      refused: "Niet uitgevoerd. De server antwoordde: ", failed: "Niet uitgevoerd: de server was niet bereikbaar.",
      today: "vandaag", yesterday: "1 dag geleden", days_ago: function (n) { return n + " dagen geleden"; },
      loading: "Laden…", nothing_allowed: "Uw rol geeft geen toegang tot deze pagina's."
    },
    fr: {
      title: "Gestion", pagetitle: "Gestion",
      lead_people: "Qui peut se connecter, avec quel rôle, pour quel client ou quel site. Chaque modification est inscrite au journal des modifications.",
      lead_customers: "Les clients et leurs sites, et les descriptions qui détermineront ce que chacun verra.",
      lead_log: "Chaque modification faite sur ces pages : qui, quoi et quand. Les 200 dernières.",
      v_people: "Personnes", v_customers: "Clients", v_log: "Journal des modifications",
      signout: "Se déconnecter", language: "Langue",
      r_superuser: "Superutilisateur", r_admin: "Administrateur", r_sertius: "Collaborateur Sertius", r_customer: "Client", r_site: "Utilisateur de site",
      k_client: "Client", k_prospect: "Prospect", k_sertius: "Sertius même",
      s_active: "Actif", s_closing: "En fermeture", s_closed: "Fermé",
      search_people: "Rechercher par nom ou adresse e-mail", search_orgs: "Rechercher des clients",
      invite: "Inviter quelqu'un", invite_title: "Inviter quelqu'un",
      invite_note: "Une fois ajoutée, la personne peut se connecter : les collaborateurs Sertius avec leur compte Microsoft de Sertius, les clients avec Microsoft, Google ou Apple à cette adresse e-mail.",
      email: "Adresse e-mail", first_name: "Prénom", last_name: "Nom", role: "Rôle",
      organisation: "Client", site: "Site", choose: "Choisir…", legal_reviewer: "Relecteur juridique (peut approuver les articles et les éditions)",
      reviewer_short: "Relecteur juridique",
      add: "Ajouter", save: "Enregistrer", cancel: "Annuler", edit: "Modifier", withdraw: "Retirer l'accès", restore: "Rétablir l'accès",
      col_person: "Personne", col_role: "Rôle", col_place: "Client / site", col_reviewer: "Relecteur", col_status: "Accès",
      col_last: "Dernière connexion", col_with: "Se connecte avec", col_when: "Quand", col_by: "Par", col_action: "Quoi", col_target: "Concerne", col_detail: "Détails",
      active: "Actif", withdrawn: "Retiré", never: "Jamais", yes: "Oui", no: "Non",
      people_count: function (n) { return n === 1 ? "1 personne" : n + " personnes"; },
      people_more: "Seules les 500 premières sont affichées. Affinez la recherche.",
      no_people: "Personne ne correspond.", no_orgs: "Pas encore de clients.", no_events: "Rien d'inscrit pour l'instant.",
      not_yours: "Vous ne pouvez pas modifier cette personne.",
      confirm_withdraw: function (e) { return "Retirer l'accès de " + e + " ? Les sessions ouvertes prennent fin immédiatement."; },
      confirm_restore: function (e) { return "Rétablir l'accès de " + e + " ?"; },
      saved: "Enregistré.", invited: function (e) { return e + " a été ajouté et peut maintenant se connecter."; },
      new_org: "Nouveau client", new_org_title: "Nouveau client", name: "Nom", kind: "Type",
      personalised: "Personnalisé", personalised_long: "Personnalisé : le client et ses sites voient leur propre sélection",
      readonly_tag: "Édition générale seulement",
      structure: "Client", content: "Description et profil", sites: "Sites", add_site: "Ajouter un site",
      structure_note: "Le nom, le type et la personnalisation ne peuvent être modifiés que par un administrateur.",
      description: "Description", description_hint: "Qui est le client : actionnariat, secteur, ce qu'il fabrique.",
      site_description_hint: "Ce qui se passe sur le site : activités, permis, situations particulières.",
      sector: "Secteur", topics: "Thèmes", topics_hint: "Séparés par des virgules. Vide : tous les thèmes.",
      levels: "Niveaux", levels_hint: "Aucun choisi : tous les niveaux.",
      lv_EU: "UE", lv_BE: "Fédéral", lv_VL: "Flandre", lv_BRU: "Bruxelles", lv_WAL: "Wallonie",
      profile: "Profil (JSON)", profile_hint: "Un objet JSON, utilisé pour la personnalisation. Vide : {}.",
      profile_bad: "Ce n'est pas un objet JSON valide.",
      address: "Adresse", municipality: "Commune", level: "Région", status: "Statut", none: "Aucune",
      site_count: function (n) { return n === 1 ? "1 site" : n + " sites"; },
      people_in: function (n) { return n === 1 ? "1 personne" : n + " personnes"; },
      no_sites: "Pas encore de sites.", pick_org: "Choisissez un client à gauche.",
      described: "Description modifiée le", created: "Ajouté le",
      a_person_create: "Personne ajoutée", a_person_update: "Personne modifiée",
      a_organisation_create: "Client ajouté", a_organisation_update: "Client modifié",
      a_site_create: "Site ajouté", a_site_update: "Site modifié",
      a_person_export: "Données personnelles téléchargées", a_person_erase: "Données personnelles effacées",
      a_emergency_grant_superuser: "Superutilisateur désigné (procédure d'urgence)",
      a_emergency_link: "Lien de connexion unique créé (procédure d'urgence)",
      a_emergency_sign_in: "Connexion avec un lien unique (procédure d'urgence)",
      a_emergency_end_sessions: "Sessions clôturées (procédure d'urgence)",
      by_host: "Procédure d'urgence, sur le serveur", target_all: "Tout le monde",
      h_no_superuser: "Aucun superutilisateur ne peut se connecter. Personne ne peut nommer des administrateurs ni publier une nouvelle version tant qu'aucun n'a été désigné par la procédure d'urgence (EMERGENCY.md sur le serveur).",
      h_one_superuser: "Un seul superutilisateur peut se connecter. Ajoutez-en un deuxième, pour que la production ne dépende jamais d'une seule personne.",
      h_superusers_never_signed_in: "Aucun des superutilisateurs ne s'est encore connecté. Vérifiez qu'au moins l'un d'eux le peut réellement.",
      h_hint_a: "Cela se fait sous ", h_hint_b: " : invitez quelqu'un avec le rôle Superutilisateur, ou modifiez le rôle d'une personne déjà dans la liste.",
      download: "Télécharger les données", erase: "Effacer", erased_person: "Personne effacée", erased_tag: "Effacée",
      downloaded: function (f) { return "Les données ont été téléchargées sous le nom " + f + "."; },
      erase_title: function (e) { return "Effacer les données personnelles de " + e; },
      erase_what: "Ceci supprime le nom et l'adresse e-mail de la personne, ses comptes de connexion, ses sessions ouvertes et son abonnement, ainsi que ses adresses e-mail et IP dans le journal des connexions et le journal des modifications.",
      erase_keep: "Il reste une trace anonyme de l'existence de cette personne et de ce qu'elle a approuvé, afin que les relectures passées restent traçables.",
      erase_final: "Cette opération est irréversible. Téléchargez d'abord les données si la personne en a demandé une copie.",
      erase_type: "Tapez l'adresse e-mail de la personne pour confirmer",
      erase_go: "Effacer définitivement", erased_done: "Les données personnelles ont été effacées.",
      refused: "Non effectué. Le serveur a répondu : ", failed: "Non effectué : le serveur n'a pas pu être joint.",
      today: "aujourd'hui", yesterday: "il y a 1 jour", days_ago: function (n) { return "il y a " + n + " jours"; },
      loading: "Chargement…", nothing_allowed: "Votre rôle ne donne pas accès à ces pages."
    }
  };

  var PROVIDERS = { microsoft: "Microsoft", google: "Google", apple: "Apple", dev: "Dev" };

  // ------------------------------------------------------------------ state
  var S = {
    lang: pickLang(), me: null, perms: {}, view: null,
    people: [], peopleQuery: "", orgs: [], orgsLoaded: false, events: [],
    editing: null, erasing: null, inviting: false, orgId: null, newOrg: false, orgFilter: "", health: null
  };

  function pickLang() {
    var stored = null;
    try { stored = localStorage.getItem("sx_lang"); } catch (e) { /* private mode */ }
    if (LANGS.indexOf(stored) >= 0) return stored;
    var nav = (navigator.languages && navigator.languages[0]) || navigator.language || "en";
    var code = nav.slice(0, 2).toLowerCase();
    return LANGS.indexOf(code) >= 0 ? code : "en";
  }
  function t(key) { var v = T[S.lang][key]; return v === undefined ? T.en[key] : v; }
  function can(p) { return !!S.perms[p]; }

  // ------------------------------------------------------------------ building the page
  function el(tag, attrs) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === null || v === undefined || v === false) return;
        if (k === "text") node.textContent = v;
        else if (k === "class") node.className = v;
        else if (k.slice(0, 2) === "on") node.addEventListener(k.slice(2), v);
        else if (k === "value" || k === "checked" || k === "disabled" || k === "selected") node[k] = v;
        else node.setAttribute(k, v === true ? "" : String(v));
      });
    }
    for (var i = 2; i < arguments.length; i++) add(node, arguments[i]);
    return node;
  }
  function add(node, child) {
    if (child === null || child === undefined || child === false) return;
    if (Array.isArray(child)) { child.forEach(function (c) { add(node, c); }); return; }
    node.appendChild(typeof child === "string" || typeof child === "number" ? document.createTextNode(String(child)) : child);
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }
  function $(id) { return document.getElementById(id); }

  function field(label, input, hint) {
    return el("label", { class: "f" }, el("span", { text: label }), input, hint ? el("span", { class: "hint", text: hint }) : null);
  }
  function select(options, value, attrs) {
    var s = el("select", attrs || {});
    options.forEach(function (o) {
      if (o.group) {
        var g = el("optgroup", { label: o.group });
        o.options.forEach(function (x) { g.appendChild(el("option", { value: String(x.value), text: x.label, selected: String(x.value) === String(value) })); });
        s.appendChild(g);
      } else {
        s.appendChild(el("option", { value: String(o.value), text: o.label, selected: String(o.value) === String(value) }));
      }
    });
    return s;
  }

  // ------------------------------------------------------------------ dates
  function fmtDate(iso, withTime) {
    if (!iso) return "";
    var d = new Date(String(iso).replace(" ", "T"));
    if (isNaN(d.getTime())) return String(iso);
    var today = new Date(); today.setHours(0, 0, 0, 0);
    var day = new Date(d.getTime()); day.setHours(0, 0, 0, 0);
    var diff = Math.round((today - day) / 86400000);
    var time = withTime ? " " + pad(d.getHours()) + ":" + pad(d.getMinutes()) : "";
    if (diff === 0) return t("today") + time;
    if (diff === 1) return t("yesterday") + time;
    if (diff > 1 && diff < 7) return t("days_ago")(diff) + time;
    return d.getDate() + "/" + (d.getMonth() + 1) + "/" + String(d.getFullYear()).slice(2) + time;
  }
  function pad(n) { return n < 10 ? "0" + n : String(n); }

  // ------------------------------------------------------------------ messages
  function showMsg(text, ok) {
    var box = clear($("msg"));
    if (!text) return;
    box.appendChild(el("div", { class: "msg " + (ok ? "ok" : "err") },
      el("span", { text: text }),
      el("button", { type: "button", text: "×", "aria-label": "Close", onclick: function () { clear(box); } })));
    if (!ok) box.scrollIntoView({ block: "nearest" });
  }

  // ------------------------------------------------------------------ the API
  function api(method, path, body) {
    var opts = { method: method, headers: { "Accept": "application/json" }, cache: "no-store" };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(path, opts).then(function (r) {
      if (r.status === 401) {
        location.href = "/auth/login?next=" + encodeURIComponent("/staff/admin/");
        return new Promise(function () {});
      }
      if (!r.ok) {
        return r.text().then(function (txt) {
          var e = new Error(txt || String(r.status)); e.status = r.status; e.api = true; throw e;
        });
      }
      return r.json();
    });
  }
  function fail(e) {
    showMsg(e && e.api ? t("refused") + e.message : t("failed"));
  }

  // ------------------------------------------------------------------ header and navigation
  function views() {
    var v = [];
    if (can("manage_users")) v.push("people");
    if (can("read_all_customers")) v.push("customers");
    if (can("manage_users")) v.push("log");
    return v;
  }

  function renderChrome() {
    document.documentElement.lang = S.lang;
    document.title = t("pagetitle") + " · Sertius Legal Update";
    $("signout").textContent = t("signout");
    var langs = clear($("langs"));
    langs.setAttribute("aria-label", t("language"));
    LANGS.forEach(function (l) {
      langs.appendChild(el("button", { type: "button", "aria-pressed": l === S.lang ? "true" : "false", lang: l, text: l.toUpperCase(),
        onclick: function () { S.lang = l; try { localStorage.setItem("sx_lang", l); } catch (e) { /* ignore */ } render(); if (window.sxStaffLinks) window.sxStaffLinks(); } }));
    });
    var me = clear($("me"));
    if (S.me) {
      var name = [S.me.first_name, S.me.last_name].filter(Boolean).join(" ");
      me.appendChild(el("b", { text: name || S.me.email }));
      me.appendChild(document.createTextNode((name ? S.me.email + " · " : "") + t("r_" + S.me.role)));
    }
    var nav = clear($("nav"));
    views().forEach(function (v) {
      nav.appendChild(el("a", { href: "#" + v, text: t("v_" + v), "aria-current": S.view === v ? "page" : null }));
    });
    $("title").textContent = S.view ? t("v_" + S.view) : t("title");
    $("lead").textContent = S.view ? t("lead_" + S.view) : "";
  }

  function render() {
    renderChrome();
    renderHealth();
    var root = clear($("view"));
    if (!S.view) { root.appendChild(el("p", { class: "empty", text: t("nothing_allowed") })); return; }
    if (S.view === "people") renderPeople(root);
    else if (S.view === "customers") renderCustomers(root);
    else if (S.view === "log") renderLog(root);
  }

  function route() {
    var want = location.hash.replace("#", "");
    var v = views();
    S.view = v.indexOf(want) >= 0 ? want : (v[0] || null);
    showMsg("");
    loadHealth();
    load(S.view);
  }

  function load(view) {
    render();
    var jobs = [];
    if (view === "people" || view === "customers" || view === "log") jobs.push(loadOrgs());
    if (view === "people" || view === "log") jobs.push(loadPeople());
    if (view === "log") jobs.push(api("GET", "/staff/api/events").then(function (rows) { S.events = rows; }));
    Promise.all(jobs).then(render, function (e) { fail(e); render(); });
  }
  function loadOrgs() { return api("GET", "/staff/api/organisations").then(function (rows) { S.orgs = rows; S.orgsLoaded = true; }); }
  function loadPeople() {
    var q = S.peopleQuery ? "?q=" + encodeURIComponent(S.peopleQuery) : "";
    return api("GET", "/staff/api/people" + q).then(function (rows) { S.people = rows; });
  }

  // ------------------------------------------------------------------ access health (how many superusers can sign in)
  function loadHealth() {
    if (!can("read_all_customers")) return Promise.resolve();
    return api("GET", "/staff/api/access-health").then(function (h) { S.health = h; renderHealth(); },
      function () { /* the bar is a warning only; the views report their own errors */ });
  }
  function renderHealth() {
    var box = clear($("health"));
    var h = S.health;
    if (!h || h.ok || !h.warnings || !h.warnings.length) { box.hidden = true; return; }
    box.hidden = false;
    var list = el("div", { class: "health", role: "status" });
    h.warnings.forEach(function (w) {
      if (T.en["h_" + w] === undefined) return;
      var line = el("p", null, t("h_" + w));
      if (w === "one_superuser" && can("manage_admins")) {
        line.appendChild(el("span", { class: "hint" }, " " + t("h_hint_a"), el("a", { href: "#people", text: t("v_people") }), t("h_hint_b")));
      }
      list.appendChild(line);
    });
    if (list.firstChild) box.appendChild(list); else box.hidden = true;
  }

  // ------------------------------------------------------------------ people
  function isErased(p) { return /@erased\.invalid$/i.test(p.email || ""); }
  function assignableRoles() {
    var r = [];
    if (can("manage_admins")) r.push("superuser", "admin");
    if (can("manage_users")) r.push("sertius", "customer", "site");
    return r;
  }
  function mayManage(p) {
    if (!can("manage_users") || !S.me || p.id === S.me.id || isErased(p)) return false;
    if (can("manage_admins")) return true;
    return (RANK[p.role] || 0) < (RANK[S.me.role] || 0);
  }
  function orgOptions() {
    return [{ value: "", label: t("choose") }].concat(S.orgs.map(function (o) { return { value: o.id, label: o.name }; }));
  }
  function siteOptions() {
    var out = [{ value: "", label: t("choose") }];
    S.orgs.forEach(function (o) {
      if (o.sites && o.sites.length) {
        out.push({ group: o.name, options: o.sites.map(function (s) { return { value: s.id, label: s.name + (s.municipality ? " (" + s.municipality + ")" : "") }; }) });
      }
    });
    return out;
  }

  /* The fields that depend on the role: customer picker, site picker, or the reviewer box. */
  function placementFields(state) {
    var wrap = el("div", { class: "placement" });
    function draw() {
      clear(wrap);
      if (state.role === "customer") {
        wrap.appendChild(field(t("organisation"), select(orgOptions(), state.organisation_id || "", {
          required: true, onchange: function (e) { state.organisation_id = e.target.value ? Number(e.target.value) : null; } })));
      } else if (state.role === "site") {
        wrap.appendChild(field(t("site"), select(siteOptions(), state.site_id || "", {
          required: true, onchange: function (e) { state.site_id = e.target.value ? Number(e.target.value) : null; } })));
      } else {
        wrap.appendChild(el("label", { class: "c wide" },
          el("input", { type: "checkbox", checked: !!state.legal_reviewer, onchange: function (e) { state.legal_reviewer = e.target.checked; } }),
          t("legal_reviewer")));
      }
    }
    draw();
    return { node: wrap, redraw: draw };
  }

  function placementBody(state) {
    var body = { role: state.role };
    if (state.role === "customer") body.organisation_id = state.organisation_id || null;
    if (state.role === "site") body.site_id = state.site_id || null;
    body.legal_reviewer = STAFF.indexOf(state.role) >= 0 ? !!state.legal_reviewer : false;
    return body;
  }

  function roleSelect(state, roles, onchange) {
    return select(roles.map(function (r) { return { value: r, label: t("r_" + r) }; }), state.role, {
      required: true, onchange: function (e) { state.role = e.target.value; onchange(); } });
  }

  function renderInvite(root) {
    var roles = assignableRoles();
    var st = { role: roles.indexOf("customer") >= 0 ? "customer" : roles[0], organisation_id: null, site_id: null, legal_reviewer: false };
    var email = el("input", { type: "email", required: true, maxlength: 254, autocomplete: "off" });
    var first = el("input", { type: "text", maxlength: 200, autocomplete: "off" });
    var last = el("input", { type: "text", maxlength: 200, autocomplete: "off" });
    var place = placementFields(st);
    var form = el("form", { class: "panel", novalidate: false },
      el("h2", { text: t("invite_title") }),
      el("p", { class: "note", text: t("invite_note") }),
      el("div", { class: "grid" },
        field(t("email"), email), field(t("first_name"), first), field(t("last_name"), last),
        field(t("role"), roleSelect(st, roles, place.redraw)),
        place.node),
      el("div", { class: "formactions" },
        el("button", { class: "btn", type: "submit", text: t("add") }),
        el("button", { class: "btn ghost", type: "button", text: t("cancel"), onclick: function () { S.inviting = false; render(); } })));
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var body = placementBody(st);
      body.email = email.value.trim();
      body.first_name = first.value.trim();
      body.last_name = last.value.trim();
      api("POST", "/staff/api/people", body).then(function (p) {
        S.inviting = false;
        loadHealth();
        return loadPeople().then(function () { render(); showMsg(t("invited")(p.email), true); });
      }, fail);
    });
    root.appendChild(form);
    setTimeout(function () { email.focus(); }, 0);
  }

  function renderPeople(root) {
    var search = el("input", { class: "search", type: "search", placeholder: t("search_people"), "aria-label": t("search_people"), value: S.peopleQuery });
    var timer = null;
    search.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        S.peopleQuery = search.value.trim();
        loadPeople().then(function () { renderPeopleTable(tableWrap); count.textContent = countText(); }, fail);
      }, 250);
    });
    var count = el("span", { class: "count", text: countText() });
    root.appendChild(el("div", { class: "toolbar" }, search, count, el("span", { class: "grow" }),
      S.inviting ? null : el("button", { class: "btn", type: "button", text: t("invite"), onclick: function () { S.inviting = true; S.editing = null; render(); } })));
    if (S.inviting) renderInvite(root);
    var tableWrap = el("div", { class: "tablewrap" });
    root.appendChild(tableWrap);
    renderPeopleTable(tableWrap);
  }
  function countText() {
    return t("people_count")(S.people.length) + (S.people.length >= 500 ? ". " + t("people_more") : "");
  }

  function renderPeopleTable(wrap) {
    clear(wrap);
    if (!S.people.length) { wrap.appendChild(el("p", { class: "empty", text: t("no_people") })); return; }
    var tbody = el("tbody");
    var table = el("table", { class: "list" },
      el("thead", null, el("tr", null,
        ["col_person", "col_role", "col_place", "col_reviewer", "col_status", "col_last", "col_with"].map(function (k) { return el("th", { scope: "col", text: t(k) }); }),
        el("th", { scope: "col" }))),
      tbody);
    S.people.forEach(function (p) {
      var erased = isErased(p);
      var name = erased ? "" : [p.first_name, p.last_name].filter(Boolean).join(" ");
      var revoked = !!p.sign_in_revoked_at;
      var manage = mayManage(p);
      var place = erased ? "" : p.role === "site" ? [p.site || "", p.organisation ? el("span", { class: "sub", text: p.organisation }) : null]
        : p.role === "customer" ? p.organisation || "" : "";
      var actions = el("td", { class: "actions" });
      if (manage) {
        actions.appendChild(el("button", { class: "btn ghost small", type: "button", text: t("edit"),
          onclick: function () { S.editing = S.editing === p.id ? null : p.id; S.erasing = null; S.inviting = false; renderPeopleTable(wrap); } }));
        actions.appendChild(el("button", { class: revoked ? "btn ghost small" : "btn warn small", type: "button", text: revoked ? t("restore") : t("withdraw"),
          onclick: function () { setRevoked(p, !revoked, wrap); } }));
        actions.appendChild(el("br"));
        actions.appendChild(el("button", { class: "btn ghost small", type: "button", text: t("download"),
          onclick: function () { downloadPerson(p); } }));
        actions.appendChild(el("button", { class: "btn warn small", type: "button", text: t("erase"),
          "aria-expanded": S.erasing === p.id ? "true" : "false",
          onclick: function () { S.erasing = S.erasing === p.id ? null : p.id; S.editing = null; renderPeopleTable(wrap); } }));
      } else if (!erased) {
        actions.setAttribute("title", t("not_yours"));
      }
      tbody.appendChild(el("tr", { class: revoked ? "off" : null },
        erased ? el("td", { class: "name" }, el("b", { text: t("erased_person") }))
          : el("td", { class: "name" }, name ? el("b", { text: name }) : null, name ? el("span", { class: "sub", text: p.email }) : el("b", { text: p.email })),
        el("td", null, erased ? "" : el("span", { class: "tag r-" + p.role, text: t("r_" + p.role) })),
        el("td", null, place),
        el("td", null, p.legal_reviewer ? el("span", { class: "tag yes", text: t("yes") }) : ""),
        el("td", null, erased ? el("span", { class: "tag off", text: t("erased_tag") })
          : revoked ? el("span", { class: "tag off", text: t("withdrawn") }) : t("active")),
        el("td", null, p.last_sign_in ? fmtDate(p.last_sign_in, true) : el("span", { class: "muted", text: t("never") })),
        el("td", null, (p.providers || []).map(function (x) { return PROVIDERS[x] || x; }).join(", ")),
        actions));
      if (S.editing === p.id && manage) tbody.appendChild(editRow(p, wrap));
      if (S.erasing === p.id && manage) tbody.appendChild(eraseRow(p, wrap));
    });
    wrap.appendChild(table);
  }

  function editRow(p, wrap) {
    var roles = assignableRoles();
    if (roles.indexOf(p.role) < 0) roles = [p.role].concat(roles);  // keep the current role selectable
    var st = { role: p.role, organisation_id: p.organisation_id, site_id: p.site_id, legal_reviewer: p.legal_reviewer };
    var first = el("input", { type: "text", maxlength: 200, value: p.first_name || "" });
    var last = el("input", { type: "text", maxlength: 200, value: p.last_name || "" });
    var place = placementFields(st);
    var form = el("form", null,
      el("div", { class: "grid" },
        field(t("first_name"), first), field(t("last_name"), last),
        field(t("role"), roleSelect(st, roles, place.redraw)), place.node),
      el("div", { class: "formactions" },
        el("button", { class: "btn", type: "submit", text: t("save") }),
        el("button", { class: "btn ghost", type: "button", text: t("cancel"), onclick: function () { S.editing = null; renderPeopleTable(wrap); } })));
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var body = placementBody(st);
      body.first_name = first.value.trim();
      body.last_name = last.value.trim();
      api("PATCH", "/staff/api/people/" + p.id, body).then(function (row) {
        replacePerson(row); S.editing = null; renderPeopleTable(wrap); showMsg(t("saved"), true); loadHealth();
      }, fail);
    });
    return el("tr", { class: "editrow" }, el("td", { colspan: "8" }, form));
  }

  /* The export is fetched as JSON and handed to the browser as a file; nothing of it is put in the page. */
  function downloadPerson(p) {
    api("GET", "/staff/api/people/" + p.id + "/export").then(function (data) {
      var name = "person-" + p.id + ".json";
      var url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      var a = el("a", { href: url, download: name, hidden: true });
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
      showMsg(t("downloaded")(name), true);
    }, fail);
  }

  function eraseRow(p, wrap) {
    var typed = el("input", { type: "email", required: true, autocomplete: "off", spellcheck: "false", maxlength: 254 });
    var err = el("p", { class: "err", hidden: true, role: "alert" });
    var go = el("button", { class: "btn danger", type: "submit", text: t("erase_go") });
    var form = el("form", null,
      el("h3", { text: t("erase_title")(p.email) }),
      el("p", { text: t("erase_what") }),
      el("p", { text: t("erase_keep") }),
      el("p", null, el("b", { text: t("erase_final") })),
      el("div", { class: "grid" }, field(t("erase_type"), typed)),
      err,
      el("div", { class: "formactions" },
        go,
        el("button", { class: "btn ghost", type: "button", text: t("cancel"), onclick: function () { S.erasing = null; renderPeopleTable(wrap); } })));
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      err.hidden = true;
      go.disabled = true;
      api("POST", "/staff/api/people/" + p.id + "/erase", { confirm_email: typed.value.trim() }).then(function () {
        S.erasing = null;
        loadHealth();
        return loadPeople().then(function () { renderPeopleTable(wrap); showMsg(t("erased_done"), true); });
      }, function (e) {
        go.disabled = false;
        err.textContent = e && e.api ? t("refused") + e.message : t("failed");
        err.hidden = false;
      });
    });
    setTimeout(function () { typed.focus(); }, 0);
    return el("tr", { class: "eraserow" }, el("td", { colspan: "8" }, form));
  }

  function setRevoked(p, revoke, wrap) {
    if (!confirm((revoke ? t("confirm_withdraw") : t("confirm_restore"))(p.email))) return;
    api("PATCH", "/staff/api/people/" + p.id, { revoked: revoke }).then(function (row) {
      replacePerson(row); renderPeopleTable(wrap); showMsg(t("saved"), true); loadHealth();
    }, fail);
  }
  function replacePerson(row) {
    S.people = S.people.map(function (x) { return x.id === row.id ? row : x; });
  }

  // ------------------------------------------------------------------ customers and sites
  function renderCustomers(root) {
    var filter = el("input", { class: "search", type: "search", placeholder: t("search_orgs"), "aria-label": t("search_orgs"), value: S.orgFilter });
    var listWrap = el("nav", { class: "orglist", "aria-label": t("v_customers") });
    filter.addEventListener("input", function () { S.orgFilter = filter.value; drawList(); });
    root.appendChild(el("div", { class: "toolbar" }, filter,
      el("span", { class: "count", text: S.orgs.length ? String(S.orgs.length) : "" }), el("span", { class: "grow" }),
      can("manage_customers") ? el("button", { class: "btn", type: "button", text: t("new_org"),
        onclick: function () { S.newOrg = true; S.orgId = null; render(); } }) : null));
    var detail = el("div");
    root.appendChild(el("div", { class: "layout" }, listWrap, detail));

    function drawList() {
      clear(listWrap);
      var q = S.orgFilter.trim().toLowerCase();
      var shown = S.orgs.filter(function (o) { return !q || o.name.toLowerCase().indexOf(q) >= 0 || (o.sector || "").toLowerCase().indexOf(q) >= 0; });
      if (!shown.length) { listWrap.appendChild(el("p", { class: "empty", text: S.orgsLoaded ? t("no_orgs") : t("loading") })); return; }
      shown.forEach(function (o) {
        listWrap.appendChild(el("button", { type: "button", "aria-current": o.id === S.orgId ? "true" : "false",
          onclick: function () { S.orgId = o.id; S.newOrg = false; render(); } },
          o.name,
          el("span", { class: "sub", text: [t("k_" + o.kind), t("site_count")(o.sites.length), o.personalised ? null : t("readonly_tag")].filter(Boolean).join(" · ") })));
      });
    }
    drawList();

    if (S.newOrg && can("manage_customers")) { renderNewOrg(detail); return; }
    var org = S.orgs.filter(function (o) { return o.id === S.orgId; })[0];
    if (!org) { detail.appendChild(el("p", { class: "empty", text: S.orgs.length ? t("pick_org") : "" })); return; }
    renderOrg(detail, org);
  }

  function kindSelect(value, disabled) {
    return select(["client", "prospect", "sertius"].map(function (k) { return { value: k, label: t("k_" + k) }; }), value, { disabled: disabled });
  }

  function renderNewOrg(root) {
    var name = el("input", { type: "text", required: true, maxlength: 200 });
    var kind = kindSelect("client", false);
    var pers = el("input", { type: "checkbox", checked: true });
    var form = el("form", { class: "panel" },
      el("h2", { text: t("new_org_title") }),
      el("div", { class: "grid" }, field(t("name"), name), field(t("kind"), kind),
        el("label", { class: "c wide" }, pers, t("personalised_long"))),
      el("div", { class: "formactions" },
        el("button", { class: "btn", type: "submit", text: t("add") }),
        el("button", { class: "btn ghost", type: "button", text: t("cancel"), onclick: function () { S.newOrg = false; render(); } })));
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      api("POST", "/staff/api/organisations", { name: name.value.trim(), kind: kind.value, personalised: pers.checked }).then(function (o) {
        S.newOrg = false; S.orgId = o.id;
        return loadOrgs().then(function () { render(); showMsg(t("saved"), true); });
      }, fail);
    });
    root.appendChild(form);
    setTimeout(function () { name.focus(); }, 0);
  }

  function upsertOrg(o) {
    var found = false;
    S.orgs = S.orgs.map(function (x) { if (x.id === o.id) { found = true; return o; } return x; });
    if (!found) S.orgs.push(o);
    S.orgs.sort(function (a, b) { return a.name.localeCompare(b.name); });
  }

  /* A textarea for a JSON object, with a check before saving. Returns {node, value()} ; value() is undefined when invalid. */
  function profileField(profile, disabled) {
    var ta = el("textarea", { class: "code", spellcheck: "false", disabled: disabled,
      value: profile && Object.keys(profile).length ? JSON.stringify(profile, null, 2) : "" });
    var err = el("span", { class: "err", hidden: true, text: t("profile_bad") });
    var wrap = field(t("profile"), ta, t("profile_hint"));
    wrap.appendChild(err);
    wrap.classList.add("wide");
    function parse() {
      var txt = ta.value.trim();
      if (!txt) return {};
      try {
        var v = JSON.parse(txt);
        return v && typeof v === "object" && !Array.isArray(v) ? v : undefined;
      } catch (e) { return undefined; }
    }
    function check() {
      var ok = parse() !== undefined;
      wrap.classList.toggle("bad", !ok);
      err.hidden = ok;
      ta.setAttribute("aria-invalid", ok ? "false" : "true");
      return ok;
    }
    ta.addEventListener("input", check);
    return { node: wrap, value: function () { return check() ? parse() : undefined; }, focus: function () { ta.focus(); } };
  }

  function levelChips(selected, allowed, disabled) {
    var chosen = (selected || []).slice();
    var row = el("div", { class: "row" });
    allowed.forEach(function (lv) {
      var b = el("button", { type: "button", class: "chip", disabled: disabled, "aria-pressed": chosen.indexOf(lv) >= 0 ? "true" : "false", text: t("lv_" + lv),
        onclick: function () {
          var i = chosen.indexOf(lv);
          if (i >= 0) chosen.splice(i, 1); else chosen.push(lv);
          b.setAttribute("aria-pressed", i >= 0 ? "false" : "true");
        } });
      row.appendChild(b);
    });
    var fs = el("fieldset", { class: "levels wide" }, el("legend", { text: t("levels") }), row, el("span", { class: "hint", text: t("levels_hint") }));
    return { node: fs, value: function () { return allowed.filter(function (l) { return chosen.indexOf(l) >= 0; }); } };
  }

  function renderOrg(root, org) {
    var mc = can("manage_customers"), ec = can("edit_content");
    root.appendChild(el("div", { class: "orghead" },
      el("h2", { text: org.name }),
      el("span", { class: "tag", text: t("k_" + org.kind) }),
      el("span", { class: org.personalised ? "tag yes" : "tag no", text: org.personalised ? t("personalised") : t("readonly_tag") }),
      el("span", { class: "count", text: t("people_in")(Number(org.people) || 0) })));

    // structure: name, kind, personalised (administrators)
    var name = el("input", { type: "text", maxlength: 200, value: org.name, disabled: !mc, required: true });
    var kind = kindSelect(org.kind, !mc);
    var pers = el("input", { type: "checkbox", checked: !!org.personalised, disabled: !mc });
    var sform = el("form", { class: "panel" },
      el("h3", { text: t("structure") }),
      mc ? null : el("p", { class: "note", text: t("structure_note") }),
      el("div", { class: "grid" }, field(t("name"), name), field(t("kind"), kind),
        el("label", { class: "c wide" }, pers, t("personalised_long"))),
      mc ? el("div", { class: "formactions" }, el("button", { class: "btn", type: "submit", text: t("save") })) : null);
    sform.addEventListener("submit", function (ev) {
      ev.preventDefault();
      api("PATCH", "/staff/api/organisations/" + org.id, { name: name.value.trim(), kind: kind.value, personalised: pers.checked })
        .then(function (o) { upsertOrg(o); render(); showMsg(t("saved"), true); }, fail);
    });
    root.appendChild(sform);

    // content: description, sector, topics, levels, profile (all Sertius staff)
    var desc = el("textarea", { maxlength: 10000, disabled: !ec, value: org.description || "" });
    var sector = el("input", { type: "text", maxlength: 200, disabled: !ec, value: org.sector || "" });
    var topics = el("input", { type: "text", disabled: !ec, value: (org.topics || []).join(", ") });
    var levels = levelChips(org.levels, LEVELS, !ec);
    var prof = profileField(org.profile, !ec);
    var dfield = field(t("description"), desc, t("description_hint")); dfield.classList.add("wide");
    var cform = el("form", { class: "panel" },
      el("h3", { text: t("content") }),
      el("div", { class: "grid" }, dfield, field(t("sector"), sector), field(t("topics"), topics, t("topics_hint")), levels.node, prof.node),
      ec ? el("div", { class: "formactions" }, el("button", { class: "btn", type: "submit", text: t("save") }),
        org.described_at ? el("span", { class: "info", text: t("described") + ": " + fmtDate(org.described_at, true) }) : null) : null);
    cform.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var p = prof.value();
      if (p === undefined) { prof.focus(); return; }
      api("PATCH", "/staff/api/organisations/" + org.id, {
        description: desc.value.trim(), sector: sector.value.trim(),
        topics: splitList(topics.value), levels: levels.value(), profile: p
      }).then(function (o) { upsertOrg(o); render(); showMsg(t("saved"), true); }, fail);
    });
    root.appendChild(cform);

    // sites
    var sitesPanel = el("div", { class: "panel" }, el("h3", { text: t("sites") + " (" + org.sites.length + ")" }));
    if (!org.sites.length) sitesPanel.appendChild(el("p", { class: "note", text: t("no_sites") }));
    org.sites.forEach(function (s) { sitesPanel.appendChild(siteBlock(org, s)); });
    if (mc) sitesPanel.appendChild(newSiteForm(org));
    root.appendChild(sitesPanel);
  }

  function splitList(v) {
    return v.split(",").map(function (x) { return x.trim(); }).filter(Boolean);
  }

  var openSites = {};
  function siteBlock(org, s) {
    var mc = can("manage_customers"), ec = can("edit_content");
    var det = el("details", { class: "site", open: !!openSites[s.id] });
    det.addEventListener("toggle", function () { openSites[s.id] = det.open; });
    det.appendChild(el("summary", null, el("b", { text: s.name }),
      el("span", { text: [s.municipality, s.level ? t("lv_" + s.level) : null, s.status !== "active" ? t("s_" + s.status) : null].filter(Boolean).join(" · ") })));
    var name = el("input", { type: "text", maxlength: 200, value: s.name, disabled: !mc, required: true });
    var status = select(["active", "closing", "closed"].map(function (k) { return { value: k, label: t("s_" + k) }; }), s.status, { disabled: !mc });
    var address = el("input", { type: "text", maxlength: 500, value: s.address || "", disabled: !ec });
    var muni = el("input", { type: "text", maxlength: 200, value: s.municipality || "", disabled: !ec });
    var level = select([{ value: "", label: t("none") }].concat(SITE_LEVELS.map(function (l) { return { value: l, label: t("lv_" + l) }; })), s.level || "", { disabled: !ec });
    var desc = el("textarea", { maxlength: 10000, value: s.description || "", disabled: !ec });
    var prof = profileField(s.profile, !ec);
    var dfield = field(t("description"), desc, t("site_description_hint")); dfield.classList.add("wide");
    var form = el("form", { class: "body" },
      el("div", { class: "grid" }, field(t("name"), name), field(t("status"), status), field(t("address"), address),
        field(t("municipality"), muni), field(t("level"), level), dfield, prof.node),
      ec ? el("div", { class: "formactions" }, el("button", { class: "btn", type: "submit", text: t("save") })) : null);
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var p = prof.value();
      if (p === undefined) { prof.focus(); return; }
      var body = { address: address.value.trim(), municipality: muni.value.trim(), description: desc.value.trim(), profile: p };
      if (level.value) body.level = level.value;
      if (mc) { body.name = name.value.trim(); body.status = status.value; }
      api("PATCH", "/staff/api/sites/" + s.id, body).then(function (row) {
        org.sites = org.sites.map(function (x) { return x.id === row.id ? row : x; });
        org.sites.sort(function (a, b) { return a.name.localeCompare(b.name); });
        render(); showMsg(t("saved"), true);
      }, fail);
    });
    det.appendChild(form);
    return det;
  }

  function newSiteForm(org) {
    var name = el("input", { type: "text", maxlength: 200, required: true });
    var muni = el("input", { type: "text", maxlength: 200 });
    var level = select([{ value: "", label: t("none") }].concat(SITE_LEVELS.map(function (l) { return { value: l, label: t("lv_" + l) }; })), "");
    var form = el("form", { class: "newsite" },
      el("div", { class: "grid" }, field(t("name"), name), field(t("municipality"), muni), field(t("level"), level)),
      el("div", { class: "formactions" }, el("button", { class: "btn ghost", type: "submit", text: t("add_site") })));
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var body = { name: name.value.trim() };
      if (muni.value.trim()) body.municipality = muni.value.trim();
      if (level.value) body.level = level.value;
      api("POST", "/staff/api/organisations/" + org.id + "/sites", body).then(function (row) {
        openSites[row.id] = true;
        return loadOrgs().then(function () { render(); showMsg(t("saved"), true); });
      }, fail);
    });
    return form;
  }

  // ------------------------------------------------------------------ change log
  function targetLabel(target) {
    if (target === "all") return t("target_all");
    if (/^email:/.test(target || "")) return target.slice(6);
    var m = /^(person|organisation|site):(\d+)$/.exec(target || "");
    if (!m) return target || "";
    var id = Number(m[2]);
    if (m[1] === "person") {
      var p = S.people.filter(function (x) { return x.id === id; })[0];
      return p ? (isErased(p) ? t("erased_person") : p.email) : target;
    }
    if (m[1] === "organisation") {
      var o = S.orgs.filter(function (x) { return x.id === id; })[0];
      return o ? o.name : target;
    }
    for (var i = 0; i < S.orgs.length; i++) {
      var s = (S.orgs[i].sites || []).filter(function (x) { return x.id === id; })[0];
      if (s) return s.name + " (" + S.orgs[i].name + ")";
    }
    return target;
  }

  function renderLog(root) {
    if (!S.events.length) { root.appendChild(el("p", { class: "empty", text: t("no_events") })); return; }
    var tbody = el("tbody");
    S.events.forEach(function (e) {
      var key = "a_" + String(e.action || "").replace(".", "_");
      tbody.appendChild(el("tr", null,
        el("td", { class: "when" }, fmtDate(e.at, true)),
        el("td", null, e.by ? (/@erased\.invalid$/i.test(e.by) ? t("erased_person") : e.by)
          : /^emergency\./.test(e.action || "") ? t("by_host") : ""),
        el("td", null, T.en[key] ? t(key) : String(e.action || "")),
        el("td", null, targetLabel(e.target)),
        el("td", null, el("pre", { class: "detail", text: detailText(e.detail) }))));
    });
    root.appendChild(el("div", { class: "tablewrap" }, el("table", { class: "list" },
      el("thead", null, el("tr", null, ["col_when", "col_by", "col_action", "col_target", "col_detail"].map(function (k) { return el("th", { scope: "col", text: t(k) }); }))),
      tbody)));
  }
  function detailText(d) {
    if (!d || typeof d !== "object") return d === null || d === undefined ? "" : String(d);
    return Object.keys(d).map(function (k) {
      var v = d[k];
      return k + ": " + (typeof v === "object" && v !== null ? JSON.stringify(v) : String(v));
    }).join("\n");
  }

  // ------------------------------------------------------------------ start
  window.addEventListener("hashchange", route);
  render();
  api("GET", "/auth/me").then(function (me) {
    if (!me.signed_in) { location.href = "/auth/login?next=" + encodeURIComponent("/staff/admin/"); return; }
    S.me = me;
    S.perms = {};
    (me.permissions || []).forEach(function (p) { S.perms[p] = true; });
    route();
  }, fail);
})();
