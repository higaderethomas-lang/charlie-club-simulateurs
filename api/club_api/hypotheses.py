"""Ce que l'on suppose quand une valeur de la fiche sert à un calculateur.

Une valeur peut être exacte et ne pas convenir : le département du domicile n'est pas toujours celui
du bien acheté. L'écran affiche ces phrases sous le champ, pour que le conseiller les vérifie.
"""

from __future__ import annotations

_REVENU_ACTUEL = (
    "On suppose que le revenu déclaré est toujours celui d'aujourd'hui. Le montant imposable peut "
    "différer de la somme versée."
)
_MONTANT_ACTUEL = "On suppose que ce montant de l'avis d'imposition vaut toujours aujourd'hui."
_CAPITAUX_DECES = (
    "On ne compte que le régime obligatoire lié au statut : ajoutez les contrats de prévoyance."
)
_PERSONNES = (
    "On suppose que le foyer compte le client, son conjoint s'il en a un et les enfants à charge, "
    "personne d'autre."
)

_PAR_CHAMP = {
    "departement": "On suppose que le bien est dans le département du domicile : à changer sinon.",
    "domicile": "On suppose que l'adresse actuelle était déjà le domicile l'année des revenus.",
    "refaction_outre_mer": "On suppose que l'adresse actuelle était déjà le domicile l'année des revenus.",
    "lieu_notaire": "On suppose que le notaire exerce là où habite le client.",
    "enfants_eleves": "On suppose que tous les enfants du foyer sont ceux du client : à corriger sinon.",
    "mere": "On suppose que la cliente est la mère des enfants de la fiche.",
    "lien_reversataire": "On suppose que la rente serait reversée au conjoint ou au partenaire.",
    "duree_ans": "On suppose que le placement dure autant que l'horizon de la fiche.",
    "valeur_immobilier": "On suppose que ce total est la valeur des biens du foyer, avant de retirer les emprunts.",
    "capitaux_deces_client": _CAPITAUX_DECES,
    "capitaux_deces_conjoint": _CAPITAUX_DECES,
    "personnes": _PERSONNES,
    "personnes_foyer": _PERSONNES,
    "salaires": _REVENU_ACTUEL,
    "revenus_mensuels": _REVENU_ACTUEL,
    "revenus_annuels": _REVENU_ACTUEL,
    "revenu_net_annuel": _REVENU_ACTUEL,
    "revenu_net_conjoint": _REVENU_ACTUEL,
    "pensions_retraite": _REVENU_ACTUEL,
    "revenu_annuel_foyer": _REVENU_ACTUEL,
    "autres_revenus_activite": _REVENU_ACTUEL,
    "revenus_financiers": _MONTANT_ACTUEL,
    "impots_annuels": _MONTANT_ACTUEL,
    "revenu_brut_annuel": (
        "On suppose que le revenu déclaré est celui qui sert aux cotisations : à corriger avec "
        "l'attestation de la caisse de retraite."
    ),
}

# Le même nom de champ n'a pas partout le même sens.
_PAR_CALCULATEUR = {
    ("budget", "impot_revenu"): _MONTANT_ACTUEL,
    ("budget", "revenus_professionnels"): _REVENU_ACTUEL,
    ("diagnostic_ir", "revenus_fonciers"): (
        "On suppose un montant net de charges, celui de l'avis d'imposition et non les loyers."
    ),
}

# Une hypothèse qui ne vaut que pour l'une des façons d'obtenir la valeur, lue dans son détail.
_PAR_DETAIL = (
    ("âge légal", "On suppose un départ à l'âge légal de la génération du client."),
    ("calculé depuis les revenus", (
        "Revenu recalculé depuis les revenus de la fiche, en supposant qu'il n'y a ni autre revenu "
        "ni charge à déduire."
    )),
    ("sans enfant à charge", (
        "On suppose que la personne veuve est imposée comme une personne seule."
    )),
)

# Des notes du moteur déjà dites par une phrase d'ici, ou qui n'annoncent aucune hypothèse.
_CHAMPS_DEJA_DITS = frozenset({"departement", "enfants_communs"})
_NOTES_SANS_HYPOTHESE = ("Ils fixent", "domicile en métropole")


def hypothese_de(
    calculateur: str, champ: str, *, detail: str | None, note: str | None, champs: list[str]
) -> str | None:
    """L'hypothèse à montrer avec une valeur, ou None quand elle est simplement recopiée.

    `champs` : les champs de la fiche dont la valeur dépend.
    """
    phrases = []
    propre = _PAR_CALCULATEUR.get((calculateur, champ)) or _PAR_CHAMP.get(champ)
    if champ == "enfants_communs":
        propre = (
            "On suppose que tous les enfants sont ceux du couple : à déplacer s'ils sont d'une autre union."
            if note else "On suppose que tous les enfants de la fiche sont ceux du client."
        )
    if propre:
        phrases.append(propre)
    phrases.extend(phrase for indice, phrase in _PAR_DETAIL if indice in (detail or ""))
    if champ in ("enfants_communs", "enfants_eleves") and "nombre_enfants" not in champs:
        phrases.append("Seuls les enfants à charge sont comptés : ajoutez les autres.")
    if note and champ not in _CHAMPS_DEJA_DITS and not note.startswith(_NOTES_SANS_HYPOTHESE):
        phrases.append(note[:1].upper() + note[1:].rstrip(".") + ".")
    return " ".join(phrases) or None
