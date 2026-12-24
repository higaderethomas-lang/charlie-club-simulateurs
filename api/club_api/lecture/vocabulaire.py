"""Les mots qui désignent chaque choix de la fiche dans un document.

Un extrait n'appuie un choix que s'il le nomme. Les mots s'écrivent sans accent et en minuscules,
comme le texte normalisé ; une espace vaut toute suite d'espaces ou un retour à la ligne.
"""

from __future__ import annotations

CHOIX: dict[str, dict[str, str]] = {
    "civilite": {
        "Mme": r"madame|mme|mlle|mademoiselle",
        "M.": r"monsieur|mr|m\.|(?<![0-9] )m(?= [a-z]{2})",
    },
    "situation_familiale": {
        "Célibataire": r"celibataires?",
        "Marié(e)": r"marie(?:e|s|es)?",
        "Pacsé(e)": r"pacse(?:e|s|es)?|pacs",
        "Union libre": r"unions? libres?|concubinage|concubine?s?|vie maritale",
        "Divorcé(e)": r"divorce(?:e|s|es)?",
        "Séparé(e)": r"separe(?:e|s|es)?",
        "Veuf(ve)": r"veufs?|veuves?",
    },
    "regime_matrimonial": {
        "Communauté réduite aux acquêts": r"communaute (?:legale )?reduite aux acquets",
        "Séparation de biens": r"separation de biens",
        "Séparation de biens avec société d'acquêts":
            r"separation de biens avec (?:une )?societe d'acquets",
        "Participation aux acquêts": r"participation aux acquets",
        "Participation aux acquêts franco-allemande": r"participation aux acquets franco-allemande",
        "Communauté universelle": r"communaute universelle",
        "Communauté universelle avec attribution intégrale au survivant":
            r"communaute universelle,? (?:avec|et) (?:clause d')?attribution integrale"
            r"(?: au (?:conjoint )?survivant)?",
        "Communauté de meubles et acquêts": r"communaute de meubles et (?:d')?acquets",
        "Régime étranger": r"regime (?:matrimonial )?etranger",
        "PACS - séparation des patrimoines": r"pacs - separation des patrimoines|"
                                             r"separation des patrimoines",
        "PACS - indivision": r"pacs - indivision|pacs (?:sous le regime de l'|en )indivision",
    },
    "statut_professionnel": {
        "Salarié(e)": r"salarie(?:e|s|es)?|en cdi|en cdd",
        "Fonctionnaire": r"fonctionnaires?|agent public",
        "Travailleur non salarié (TNS)":
            r"travailleurs? non[ -]salaries?(?: \(tns\))?|non[ -]salarie(?:e|s|es)?|tns",
        "Profession libérale": r"professions? liberales?|liberal|liberale",
        "Chef d'entreprise": r"chef(?:fe)?s? d'entreprise|dirigeante?s?",
        "Retraité(e)": r"retraite(?:e|s|es)?",
        "Étudiant(e)": r"etudiante?s?",
        "Sans activité professionnelle":
            r"sans activite(?: professionnelle)?|sans profession|sans emploi",
    },
    "profil_risque": {
        "prudent": r"prudente?|defensif",
        "equilibre": r"equilibree?",
        "dynamique": r"dynamique",
        "offensif": r"offensif|offensive|agressif",
    },
}
CHOIX["conjoint_statut_professionnel"] = CHOIX["statut_professionnel"]

# Sans accent (« MARIE », « RETRAITE »), ces mots peuvent être un prénom ou un nom commun. Ils ne
# comptent alors que si leur ligne, ou celle du dessus, parle bien du sujet.
MOTS_AMBIGUS = ("marie", "divorce", "separe", "retraite", "equilibre")
SUJETS = {
    "situation_familiale": r"situation|famil|matrimon|marital|etat civil|\best\b",
    "statut_professionnel": r"statut|profession|activite|\best\b",
    "conjoint_statut_professionnel": r"statut|profession|activite|\best\b",
    "profil_risque": r"profil|risque|gestion|investisseur",
    # Ceux-ci servent à reconnaître le titre d'une ligne de cases.
    "civilite": r"civilite|titre",
    "regime_matrimonial": r"regime|contrat",
    "tmi": r"tmi|tranche|marginal",
    "horizon_placement_ans": r"horizon|duree|placement",
    "nombre_enfants": r"enfants?",
    "enfants_a_charge": r"charge",
}

# Ce qui doit entourer un entier pour qu'il parle du champ : juste avant, ou juste après.
# Aucun autre chiffre ne s'intercale : dans « 3 enfants dont 1 à charge », chacun garde le sien.
_AVANT = r"[^0-9.;]{0,40}$"
_ENFANT = r"(?:enfants?|fils|filles?)\b"
ENTIERS: dict[str, tuple[str, str]] = {
    "nombre_enfants": (
        # « Enfant 1 » est un numéro d'ordre, pas un nombre d'enfants.
        r"\benfant(?:s\b|\(s\)| ?:)(?!\s+dont)" + _AVANT, r"\s?(?:[a-z]+\s){0,1}" + _ENFANT),
    "enfants_a_charge": (
        r"\bcharge\b" + _AVANT, r"\s?(?:[a-z]+\s){0,2}(?:a\s)?charge\b"),
    "annee_revenus": (r"\b(?:revenus?|salaires|percus)\b" + _AVANT, r"(?!)"),
    "horizon_placement_ans": (
        r"\b(?:horizon|duree|placements?|placer|investissements?|investir)\b" + _AVANT, r"(?!)"),
}
