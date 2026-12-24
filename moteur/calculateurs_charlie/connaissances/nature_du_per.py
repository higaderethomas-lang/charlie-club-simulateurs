"""La nature d'un plan d'épargne retraite.

Un PER bancaire (compte-titres) n'a pas de clause bénéficiaire : au décès, l'épargne entre dans la
succession. Un PER assurantiel désigne ses bénéficiaires.
"""

from __future__ import annotations

import re
import unicodedata

NOM_DU_PER = r"(?:per|perin|peri|plan d epargne retraite)"
PER_BANCAIRE_DANS_LE_NOM = (
    rf" {NOM_DU_PER} (?:.* )?(?:bancaire|compte titres)|(?: bancaire| compte titres) (?:.* )?{NOM_DU_PER} "
)
_PER_BANCAIRE = re.compile(PER_BANCAIRE_DANS_LE_NOM)
_PER = re.compile(rf" {NOM_DU_PER} ")


def _plat(texte) -> str:
    plat = unicodedata.normalize("NFD", str(texte or ""))
    plat = "".join(c for c in plat if unicodedata.category(c) != "Mn").casefold()
    return " " + re.sub(r"[^a-z0-9]+", " ", plat).strip() + " "


def per_bancaire_par_le_nom(*textes) -> bool | None:
    """True : le nom dit un PER bancaire ; False : un PER sans ce mot ; None : pas un PER."""
    plat = _plat(" ".join(str(t) for t in textes if t))
    if _PER_BANCAIRE.search(plat):
        return True
    return False if _PER.search(plat) else None


def est_per_bancaire(contrat: dict | None) -> bool | None:
    """True : PER bancaire ; False : PER assurantiel ; None : pas un PER lu comme tel."""
    if not isinstance(contrat, dict):
        return None
    porte = contrat.get("per_bancaire")
    if isinstance(porte, bool):
        return porte
    from calculateurs_charlie.connaissances import enveloppes

    try:
        if enveloppes.per_bancaire(contrat):
            return True
    except Exception:  # noqa: BLE001- une lecture de nature ne fait rien tomber
        pass
    return per_bancaire_par_le_nom(contrat.get("enveloppe"), contrat.get("sous_classe"), contrat.get("contrat"))


def avoir_per_bancaire(avoir) -> bool:
    """Un PER de la fiche (`AvoirFinancier` de type « per ») est-il bancaire ?"""
    if getattr(avoir, "type", None) != "per":
        return False
    return est_per_bancaire({"enveloppe": "PER", "contrat": getattr(avoir, "intitule", None)}) is True
