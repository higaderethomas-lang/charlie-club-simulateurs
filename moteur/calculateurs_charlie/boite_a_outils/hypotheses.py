"""Les hypothèses de marché qu'un formulaire pose d'office, chacune avec sa source.

Ce qui se pose :
- un taux de crédit immobilier : le taux effectif moyen pratiqué de sa catégorie, lu dans l'avis
  du trimestre (`taux_usure.AVIS`). Un trimestre absent de la table ne pose rien ;
- la durée d'un calcul de capacité d'emprunt : les 25 ans du HCSF (décision D-HCSF-2021-7).

Un rendement, une revalorisation, une indexation ou un horizon ne se posent jamais : aucun texte
ne les fixe.
"""

from __future__ import annotations

from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import DUREE_MAX_HCSF_ANS
from calculateurs_charlie.boite_a_outils.taux_usure import IMMO_FIXE_20_PLUS, IMMO_RELAIS, seuil_usure

# Le taux de quel crédit, par champ : un prêt amortissable de 20 ans et plus (la durée que
# ces calculs supposent d'ordinaire, et celle que le HCSF borne), ou le relais.
_TAUX_DU_CHAMP: dict[tuple[str, str], str] = {
    ("capacite_acquisition", "taux_annuel_pct"): IMMO_FIXE_20_PLUS,
    ("investissement_locatif", "taux_annuel_pct"): IMMO_FIXE_20_PLUS,
    ("pret_relais", "taux_complementaire_pct"): IMMO_FIXE_20_PLUS,
    ("pret_relais", "taux_relais_pct"): IMMO_RELAIS,
}

_DUREE_HCSF = (("capacite_acquisition", "duree_ans"),)


def hypothese_du_champ(calcul: str, cle: str, jour: date) -> tuple[float | int, str] | None:
    """La valeur posée d'office et sa note, ou None : rien à poser pour ce champ ce jour-là."""
    categorie = _TAUX_DU_CHAMP.get((calcul, cle))
    if categorie is not None:
        seuil = seuil_usure(categorie, jour)
        if seuil is None:
            return None
        return seuil.taux_effectif_moyen_pct, f"taux moyen du marché publié au Journal officiel, {seuil.periode}"
    if (calcul, cle) in _DUREE_HCSF:
        return DUREE_MAX_HCSF_ANS, "durée maximale d'un prêt immobilier fixée par le HCSF"
    return None
