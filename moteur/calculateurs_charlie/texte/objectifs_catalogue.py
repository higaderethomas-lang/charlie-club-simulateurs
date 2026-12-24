"""Le catalogue des objectifs patrimoniaux."""

from __future__ import annotations
import unicodedata
from functools import lru_cache

CATALOGUE_DEFAUT: tuple[str, ...] = (
    "Préparer ma retraite",
    "Me constituer un capital",
    "Percevoir des revenus complémentaires",
    "Transmettre à mes proches",
    "Réduire mon imposition",
    "Protéger ma famille",
    "Financer un projet immobilier",
    "Placer une trésorerie disponible",
)

CODES_DEFAUT: dict[str, str] = {
    "Préparer ma retraite": "preparer_retraite",
    "Me constituer un capital": "constituer_capital",
    "Percevoir des revenus complémentaires": "revenus_complementaires",
    "Transmettre à mes proches": "transmettre",
    "Réduire mon imposition": "reduire_imposition",
    "Protéger ma famille": "proteger_famille",
    "Financer un projet immobilier": "projet_immobilier",
    "Placer une trésorerie disponible": "placer_tresorerie",
}

CODE_AUTRES = "autres"

ANCIENS_CODES: dict[str, str] = {
    "constitution_capital": "constituer_capital",
    "transmission": "transmettre",
    "fiscal": "reduire_imposition",
    "complement_retraite": "preparer_retraite",
}

HORIZONS_OBJECTIF: tuple[str, ...] = ("Moins de 3 ans", "De 3 à 8 ans", "Plus de 8 ans")

PREFIXE_AUTRE = "Autre : "

_CODES_DECLARES: dict[str, str] = {}


@lru_cache(maxsize=4096)
def forme_comparable(libelle: str | None) -> str:
    """La forme sous laquelle deux libellés se reconnaissent comme un seul objectif."""
    sans_accent = "".join(
        c for c in unicodedata.normalize("NFD", libelle or "") if unicodedata.category(c) != "Mn"
    )
    garde = "".join(c if c.isalnum() else " " for c in sans_accent.lower())
    return " ".join(garde.split())


def libelle_du_catalogue(texte: str | None, catalogue: tuple[str, ...] | list[str]) -> str | None:
    """Le libellé du catalogue que `texte` désigne, écrit comme le catalogue l'écrit ; None si aucun.
    """
    cle = forme_comparable(texte)
    if not cle:
        return None
    return next((libelle for libelle in catalogue if forme_comparable(libelle) == cle), None)


def code_objectif(libelle: str) -> str:
    """Le code d'un libellé du catalogue : celui de `CODES_DEFAUT`, sinon ses mots."""
    defaut = CODES_DEFAUT.get(libelle)
    if defaut is not None:
        return defaut
    cle = forme_comparable(libelle)
    return _CODES_DECLARES.get(cle) or cle.replace(" ", "_")


def codes_du_catalogue(catalogue: tuple[str, ...] | list[str]) -> dict[str, str]:
    """{code -> libellé} du catalogue, dans son ordre."""
    return {code_objectif(libelle): libelle for libelle in catalogue}


def libelle_d_un_code(texte, catalogue: tuple[str, ...] | list[str] = CATALOGUE_DEFAUT) -> str | None:
    """Le libellé que désigne un CODE d'objectif écrit à la place d'un libellé ; None sinon."""
    if not isinstance(texte, str):
        return None
    brut = texte.strip()
    if not brut or " " in brut or brut != brut.lower():
        return None
    code = ANCIENS_CODES.get(brut, brut)
    du_cabinet = codes_du_catalogue(catalogue).get(code)
    if du_cabinet:
        return du_cabinet
    return codes_du_catalogue(CATALOGUE_DEFAUT).get(code)
