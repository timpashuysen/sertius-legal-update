"""Texts of the sign-in pages in English, Dutch and French."""

LANGS = ("en", "nl", "fr")
PROVIDER_LABEL = {"microsoft": "Microsoft", "google": "Google", "apple": "Apple"}

T = {
    "en": {
        "title": "Sign in",
        "lead": "Sign in to read the Legal Update for your organisation.",
        "continue": "Continue with {}",
        "staff": "Sertius staff: use Microsoft with your Sertius account.",
        "apple": "With Apple, choose “Share My Email”, otherwise we cannot recognise you.",
        "privacy": "We receive your name and e-mail address from the provider you choose, nothing else.",
        "none": "Sign-in is not available yet.",
        "staging": "Staging environment: for testing, not the published version.",
        "signout": "Sign out",
        "errors": {
            "not_invited": "This account has no access yet. Ask your contact at Sertius to add {email}.",
            "unverified": "The provider did not confirm the e-mail address of this account, so we cannot link it. Try another way to sign in, or contact Sertius.",
            "already_linked": "{email} is already linked to another sign-in account. Use that one, or ask Sertius to link this one.",
            "staff_use_microsoft": "Sertius staff sign in with Microsoft, using their Sertius account.",
            "revoked": "Access for this account has been withdrawn. Contact Sertius if this is a mistake.",
            "cancelled": "Sign-in was cancelled.",
            "expired": "The sign-in took too long or was started in another window. Please try again.",
            "failed": "Sign-in did not succeed. Please try again.",
            "signed_out": "You are signed out.",
        },
    },
    "nl": {
        "title": "Aanmelden",
        "lead": "Meld u aan om de Legal Update voor uw organisatie te lezen.",
        "continue": "Doorgaan met {}",
        "staff": "Medewerkers van Sertius: gebruik Microsoft met uw Sertius-account.",
        "apple": "Kies bij Apple voor “Deel mijn e-mailadres”, anders kunnen we u niet herkennen.",
        "privacy": "We ontvangen alleen uw naam en e-mailadres van de dienst die u kiest.",
        "none": "Aanmelden is nog niet beschikbaar.",
        "staging": "Testomgeving: om te testen, niet de gepubliceerde versie.",
        "signout": "Afmelden",
        "errors": {
            "not_invited": "Dit account heeft nog geen toegang. Vraag uw contactpersoon bij Sertius om {email} toe te voegen.",
            "unverified": "De dienst heeft het e-mailadres van dit account niet bevestigd, dus we kunnen het niet koppelen. Meld u op een andere manier aan of neem contact op met Sertius.",
            "already_linked": "{email} is al gekoppeld aan een ander aanmeldaccount. Gebruik dat account, of vraag Sertius om dit account te koppelen.",
            "staff_use_microsoft": "Medewerkers van Sertius melden zich aan met Microsoft, met hun Sertius-account.",
            "revoked": "De toegang voor dit account is ingetrokken. Neem contact op met Sertius als dit een vergissing is.",
            "cancelled": "Het aanmelden werd geannuleerd.",
            "expired": "Het aanmelden duurde te lang of werd in een ander venster gestart. Probeer het opnieuw.",
            "failed": "Het aanmelden is niet gelukt. Probeer het opnieuw.",
            "signed_out": "U bent afgemeld.",
        },
    },
    "fr": {
        "title": "Se connecter",
        "lead": "Connectez-vous pour lire la Legal Update de votre organisation.",
        "continue": "Continuer avec {}",
        "staff": "Collaborateurs de Sertius : utilisez Microsoft avec votre compte Sertius.",
        "apple": "Avec Apple, choisissez « Partager mon adresse e-mail », sinon nous ne pourrons pas vous reconnaître.",
        "privacy": "Nous recevons uniquement votre nom et votre adresse e-mail du service choisi.",
        "none": "La connexion n’est pas encore disponible.",
        "staging": "Environnement de test : pour les essais, pas la version publiée.",
        "signout": "Se déconnecter",
        "errors": {
            "not_invited": "Ce compte n’a pas encore accès. Demandez à votre contact chez Sertius d’ajouter {email}.",
            "unverified": "Le service n’a pas confirmé l’adresse e-mail de ce compte, nous ne pouvons donc pas le relier. Essayez un autre mode de connexion ou contactez Sertius.",
            "already_linked": "{email} est déjà lié à un autre compte de connexion. Utilisez celui-ci, ou demandez à Sertius de lier ce compte.",
            "staff_use_microsoft": "Les collaborateurs de Sertius se connectent avec Microsoft, avec leur compte Sertius.",
            "revoked": "L’accès de ce compte a été retiré. Contactez Sertius s’il s’agit d’une erreur.",
            "cancelled": "La connexion a été annulée.",
            "expired": "La connexion a pris trop de temps ou a été lancée dans une autre fenêtre. Veuillez réessayer.",
            "failed": "La connexion n’a pas abouti. Veuillez réessayer.",
            "signed_out": "Votre session est fermée.",
        },
    },
}

# footer links to the staff pages (server/roles.py STAFF_PAGES)
STAFF_LINKS = {
    "en": {"people": "People", "customers": "Customers", "log": "Change log", "release": "Releases",
           "ops": "Operations", "spending": "Spending", "label": "Staff"},
    "nl": {"people": "Personen", "customers": "Klanten", "log": "Wijzigingslogboek", "release": "Releases",
           "ops": "Werking", "spending": "Uitgaven", "label": "Medewerkers"},
    "fr": {"people": "Personnes", "customers": "Clients", "log": "Journal des modifications", "release": "Versions",
           "ops": "Fonctionnement", "spending": "Dépenses", "label": "Collaborateurs"},
}
