"""Les charges déclarées au budget du foyer."""

from __future__ import annotations

# La pension versée à un enfant majeur est déductible dans une limite propre (CGI art. 156, II,
# 2°), les autres sans limite (`DEDUCTION_IR`).
NATURES_CHARGES: dict[str, tuple[str, str, str | None]] = {
    "train_de_vie": ("Train de vie", "generales", None),
    "alimentation": ("Alimentation", "generales", None),
    "logement": ("Énergie et charges du logement", "generales", None),
    "assurances": ("Assurances habitation et véhicules", "generales", None),
    "sante": ("Santé et mutuelle", "generales", None),
    "transport": ("Transports et véhicules", "generales", None),
    "loisirs": ("Loisirs et vacances", "generales", None),
    "etudes": ("Frais d'études", "generales", None),
    "pension_versee": ("Pension alimentaire versée", "generales", None),
    "pension_enfant_majeur": ("Pension versée à un enfant majeur", "generales", None),
    "remboursement_emprunt": ("Remboursement d'emprunt", "emprunts", None),
    "autre_charge": ("Autre charge", "generales", None),
    "emploi_domicile": ("Emploi à domicile", "reduction_impot", "emploi_domicile"),
    "garde_enfant": ("Garde d'enfant hors du domicile", "reduction_impot", "frais_garde"),
    "dons": ("Dons", "reduction_impot", "dons"),
    "dons_aide": ("Dons aux organismes d'aide", "reduction_impot", "dons_aide_releve"),
    "hebergement_dependance": ("Hébergement en établissement", "reduction_impot", "ehpad"),
    "epargne": ("Épargne programmée", "epargne", None),
}

DEDUCTION_IR: dict[str, str] = {
    "pension_enfant_majeur": "pensions_enfants_majeurs",
    "pension_versee": "autres_pensions_alimentaires",
}

# Revenus exonérés (CGI art. 81), absents de l'avis d'imposition et pourtant perçus.
NATURES_REVENUS: dict[str, tuple[str, str]] = {
    "prestations_familiales": ("Prestations familiales", "autres"),
    "aides_logement": ("Aides au logement", "autres"),
    "prime_activite": ("Prime d'activité", "autres"),
    "rente_exoneree": ("Rente exonérée (accident du travail, invalidité)", "pensions"),
    "revenu_exonere": ("Autre revenu exonéré", "autres"),
}

LIBELLES_CHARGES: tuple[str, ...] = (
    tuple(v[0] for v in NATURES_CHARGES.values()) + tuple(v[0] for v in NATURES_REVENUS.values())
)

_PAR_LIBELLE = {v[0].lower(): k for k, v in NATURES_CHARGES.items()}


def cle_de_charge(nature: str | None) -> str | None:
    """La clé d'une charge, depuis sa clé ou son libellé."""
    if not nature:
        return None
    if nature in NATURES_CHARGES:
        return nature
    return _PAR_LIBELLE.get(str(nature).strip().lower())
