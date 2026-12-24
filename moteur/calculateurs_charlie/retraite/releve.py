"""Ce que le relevé de carrière apporte au diagnostic : les points par régime NOMMÉ.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from calculateurs_charlie.texte.normalisation import sans_accents


# --- La carrière année par année ---

# Les régimes de base ALIGNÉS : régime général, indépendants (SSI, ex-RSI), salariés
# agricoles. Depuis la liquidation unique (loi n° 2014-40, art. 43 ; assurés nés à partir
# de 1953), leurs salaires et revenus d'une même année s'additionnent avant le plafond
# pour faire un seul salaire annuel moyen (art. L173-1-2 CSS).
_BASE_ALIGNEE = (
    "regime general", "cnav", "assurance retraite", "carsat", "cgss", "securite sociale",
    "salarie", "ssi", "rsi", "independant", "artisan", "commercant", "msa salarie",
    "salaries agricoles",
)
# Tout ce qui n'est pas une base alignée : complémentaires, libéraux, fonction publique,
# exploitants agricoles. Leur ligne ne fait jamais un salaire du SAM.
_PAS_BASE_ALIGNEE = (
    "agirc", "arrco", "ircantec", "rci", "complementaire", "cnavpl", "cipav", "carmf",
    "carpimko", "cavec", "carcdsf", "cavp", "cavamac", "cprn", "cavom", "carpv", "cnbf",
    "fonction publique", "cnracl", "etat", "rafp", "exploitant", "non salarie agricole",
    "msa exploitant", "liberal",
)


def _mots(ligne) -> str:
    texte = sans_accents(" ".join(filter(None, (ligne.regime, ligne.nature)))).lower()
    return " ".join(re.findall(r"[a-z0-9]+", texte))


def _contient(mots: str, termes: tuple[str, ...]) -> bool:
    """Un terme de la liste, en mots entiers (« etat » n'est pas dans « intérimaire »)."""
    return any(re.search(rf"\b{re.escape(t)}s?\b", mots) for t in termes)


def ligne_de_base_alignee(ligne) -> bool | None:
    """La ligne relève-t-elle d'un régime de base aligné ? True, False, ou None quand
    rien ne le dit (ni régime ni nature lisibles)."""
    mots = _mots(ligne)
    if not mots.strip():
        return None
    if _contient(mots, _PAS_BASE_ALIGNEE):
        return False
    if _contient(mots, _BASE_ALIGNEE):
        return True
    # Une nature de période sans régime (« Chômage », « Maladie ») : une période du
    # régime de base, qui valide des trimestres sans porter de salaire.
    return None if ligne.regime else True


@dataclass(frozen=True)
class CarriereDuReleve:
    salaires: dict[int, float]  # année -> salaires et revenus des bases alignées
    trimestres: dict[int, int]  # année -> trimestres des bases alignées, 4 au plus
    a_confirmer: tuple[int, ...]  # années dont une valeur vient d'une lecture de modèle
    derniere_annee: int | None
    # Les trimestres de TOUTES les lignes (tout régime), 4 au plus par année : de quoi
    # voir si le tableau lu couvre la carrière que le total du relevé annonce.
    trimestres_du_tableau: int = 0

    def couvre(self, trimestres_acquis: int | None) -> bool:
        """Le tableau couvre-t-il la carrière ? Un tableau tronqué (une page sur deux,
        les dix dernières années seulement) ferait un salaire moyen FAUX, ni borne ni
        montant. Le total du relevé compte aussi des trimestres qui ne sont d'aucune
        année (majorations pour enfants : 8 au plus par enfant) : un quart d'écart est
        toléré. Sans trimestres par année, rien ne se mesure, le tableau est pris."""
        if trimestres_acquis is None or self.trimestres_du_tableau == 0:
            return True
        return self.trimestres_du_tableau >= 0.75 * trimestres_acquis


def carriere_du_releve(lignes) -> CarriereDuReleve | None:
    """Les salaires et trimestres de chaque année des régimes de base alignés, ou None
    (aucune ligne lisible). Les lignes d'une même année s'additionnent (deux
    employeurs, le régime général et les indépendants) ; les trimestres s'arrêtent à
    quatre par année civile (art. R351-9 CSS). Une ligne dont le régime ne se lit pas
    entre quand elle ne porte pas de points (un point est une complémentaire)."""
    salaires: dict[int, float] = {}
    trimestres: dict[int, int] = {}
    tous: dict[int, int] = {}
    a_confirmer: set[int] = set()
    vues: set[int] = set()
    for ligne in lignes or []:
        annee = getattr(ligne, "annee", None)
        if annee is None:
            continue
        if ligne.trimestres is not None and ligne.trimestres >= 0:
            tous[annee] = min(4, tous.get(annee, 0) + int(ligne.trimestres))
        base = ligne_de_base_alignee(ligne)
        if base is False or (base is None and ligne.points is not None):
            continue
        if ligne.revenu is None and ligne.trimestres is None:
            continue
        vues.add(annee)
        if ligne.revenu is not None and ligne.revenu >= 0:
            salaires[annee] = salaires.get(annee, 0.0) + float(ligne.revenu)
        if ligne.trimestres is not None and ligne.trimestres >= 0:
            trimestres[annee] = min(4, trimestres.get(annee, 0) + int(ligne.trimestres))
        if getattr(ligne, "a_confirmer", False):
            a_confirmer.add(annee)
    if not vues:
        return None
    return CarriereDuReleve(
        salaires={a: round(v, 2) for a, v in sorted(salaires.items())},
        trimestres=dict(sorted(trimestres.items())),
        a_confirmer=tuple(sorted(a_confirmer)),
        derniere_annee=max(vues),
        trimestres_du_tableau=sum(tous.values()),
    )


# --- Les trimestres de la carrière longue ---


@dataclass(frozen=True)
class DureesCarriereLongue:
    """Les trimestres d'une carrière comptés pour la carrière longue, par année :
    cotisés (une activité), réputés cotisés par catégorie, et les années dont une ligne
    ne se qualifie pas (ni cotisée, ni réputée, ni exclue : sa nature ne se lit pas)."""

    cotises: dict[int, int]
    reputes: dict[int, dict[str, int]]
    indetermines: tuple[int, ...]
