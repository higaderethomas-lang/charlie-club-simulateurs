"""Ce qu'est un produit selon son enveloppe, et sa fiscalité en une phrase. L'ordre des motifs compte
: le plus précis passe le premier.
"""

from __future__ import annotations

import re
from calculateurs_charlie.texte.normalisation import sans_diacritiques


def _plat(texte: str) -> str:
    plat = sans_diacritiques(texte).casefold()
    return " " + re.sub(r"[^a-z0-9]+", " ", plat).strip() + " "


FAMILLES: tuple[tuple[str, str, str], ...] = (
    ("capitalisation", r"\bcapitalisation\b", r"contrat de capitalisation"),
    ("assurance-vie", r"\bassurance vie\b", r"(?:contrat d )?assurance vie"),
    ("retraite", r"\bplan d epargne retraite\b|\bper\b|\bperin\b", r"plan d epargne retraite|\bper\b"),
    ("pea", r"\bplan d epargne en actions\b|\bpea\b", r"plan d epargne en actions|\bpea\b"),
    ("compte-titres", r"\bcomptes? titres?\b|\bcto\b", r"comptes? titres?"),
    ("scpi-nue-propriete", r"\bscpi\b.*\bnue propriete\b|\bnue propriete\b.*\bscpi\b", r"\bscpi\b"),
    ("scpi", r"\bscpi\b|\bsociete civile de placement immobilier\b", r"\bscpi\b"),
)


def famille_de_l_enveloppe(enveloppe: str | None) -> str | None:
    """La famille d'un produit (`FAMILLES`), ou None hors du vocabulaire."""
    plat = _plat(str(enveloppe or ""))
    for famille, motif, _ in FAMILLES:
        if re.search(motif, plat):
            return famille
    return None


# Un PER est bancaire (compte-titres, CMF, art. L. 224-1 et s.) ou assurantiel ; sans indice,
# assurantiel.
_PER_BANCAIRE = re.compile(r" (?:per|perin|plan d epargne retraite)(?: individuel)? (?:bancaire|comptes? titres?) ")
_PER_ASSURANTIEL = re.compile(r" (?:per|perin|plan d epargne retraite)(?: individuel)? assurantiel ")


def _textes_de(valeur, sortie: list[str]) -> list[str]:
    if isinstance(valeur, str):
        sortie.append(valeur)
    elif isinstance(valeur, dict):
        for v in valeur.values():
            _textes_de(v, sortie)
    elif isinstance(valeur, (list, tuple)):
        for v in valeur:
            _textes_de(v, sortie)
    return sortie


def per_bancaire(contrat: dict) -> bool:
    """Le contrat est-il un plan d'épargne retraite bancaire (compte-titres) ?"""
    if famille_de_l_enveloppe(contrat.get("enveloppe")) != "retraite" and famille_de_l_enveloppe(
        contrat.get("sous_classe")
    ) != "retraite":
        return False
    for source in (
        [contrat.get("enveloppe"), contrat.get("sous_classe"), contrat.get("contrat")],
        [contrat.get("assemblage_deck"), contrat.get("fiche_solution")],
    ):
        plat = _plat(" ".join(_textes_de(source, [])))
        bancaire, assurantiel = bool(_PER_BANCAIRE.search(plat)), bool(_PER_ASSURANTIEL.search(plat))
        if bancaire != assurantiel:
            return bancaire
        if bancaire and assurantiel:
            return False
    return False
