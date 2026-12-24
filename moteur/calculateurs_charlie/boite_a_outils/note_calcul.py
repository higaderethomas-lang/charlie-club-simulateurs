"""L'unité d'un champ du catalogue, et son groupement par milliers : elle se lit sur la clé et le
genre du champ.
"""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.catalogue import ChampInfo

# L'UNITÉ D'UN NOMBRE SE LIT À SA CLÉ. Tout ce qui n'est ni un taux, ni une durée, ni un
# compte, ni une année est un montant en euros : c'est le cas de presque tous les champs.
_COMPTES = (
    "enfants", "nombre_parts", "personnes_foyer", "nombre_cedants", "parts_cedees",
    "parts_totales", "heritiers_meme_part", "donataires_meme_part",
    # Le diagnostic retraite : des points, pas des euros.
    "points_agirc_arrco", "points_rci", "points_cnavpl",
    "points_retraite_complementaire",
    # Le diagnostic de prévoyance : des points et une classe, pas des euros.
    "points_prevoyance", "classe_prevoyance",
    "enfants_moins_de_14_ans",
)
_AGES = ("age_",)
_MOIS = ("differe_mois", "mois_anticipe", "mois_depart_envisage", "duree_relais_mois", "pret_2_differe_mois", "pret_3_differe_mois")


def unite_du_champ(champ: ChampInfo) -> str:
    """« euros », « pourcent », « ans », « mois », « age », « annee » ou « nombre »."""
    cle = champ.cle
    # `_pct` peut être suivi de la personne : `recu_variation_france_pct_client`.
    if "_pct" in cle:
        return "pourcent"
    if cle in _MOIS:
        return "mois"
    if cle.startswith(_AGES):
        return "age"
    if cle.startswith("annee") or cle.endswith("_annee") or cle.endswith("_annee_fin"):
        return "annee"
    # Une année de naissance est une année, pas un compte. Le mois de naissance reste un compte.
    if "naissance" in cle and not cle.startswith("mois_"):
        return "annee"
    if cle in _COMPTES:
        return "nombre"
    if cle.endswith("_ans"):
        return "ans"
    # Un champ `entier` qui n'est ni une durée, ni un âge, ni une année est un compte, jamais un
    # montant.
    if champ.genre == "entier":
        return "nombre"
    return "euros"


# LES SEULS COMPTES QUI SE GROUPENT PAR MILLIERS : des points de retraite, des parts
# sociales, où « 12 345 » se lit mieux que « 12345 ». Un nombre de parts fiscales, de
# trimestres, d'enfants reste nu.
_COMPTES_GROUPES_PREFIXES = ("points_",)
_COMPTES_GROUPES = frozenset({"parts_cedees", "parts_totales"})


def groupe_par_milliers(champ: ChampInfo) -> bool:
    """La saisie et l'affichage du champ groupent-ils par milliers ?

    Un montant oui, un grand compte (points, parts sociales) oui ; une année, un âge, une durée,
    un mois, un taux, un nombre de parts fiscales ou de trimestres, jamais.
    """
    if champ.genre not in ("nombre", "entier"):
        return False
    unite = unite_du_champ(champ)
    if unite == "euros":
        return True
    if unite == "nombre":
        return champ.cle.startswith(_COMPTES_GROUPES_PREFIXES) or champ.cle in _COMPTES_GROUPES
    return False
