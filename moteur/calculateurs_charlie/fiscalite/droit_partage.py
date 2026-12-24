"""Droit de partage (art. 746 du CGI) : un taux sur un actif net déclaré.

Le calcul d'accompagnement d'un divorce ou d'une indivision qui se dénoue. Deux taux, stables
depuis le 2022-01-01 :
- 1,10 % pour les partages consécutifs à un divorce, une rupture de PACS ou une séparation de
  corps (art. 746 al. 1, abaissé en deux temps par la loi 2019-1479, art. 108 ; vérifié sur
  Légifrance le 2026-10-08) ;
- 2,50 % pour les autres partages (art. 746 : successions, indivisions).

L'assiette (actif net partagé, soulte et dettes déduites) est DÉCLARÉE : la liquidation du régime
matrimonial relève du notaire.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.texte.formats_fr import arrondi_half_up

TAUX_DIVORCE_PCT = 1.10
TAUX_AUTRES_PCT = 2.50

NATURES = ("divorce_pacs", "autre")


@dataclass(frozen=True)
class ResultatDroitPartage:
    actif_net_partage: float
    nature: str
    taux_pct: float
    droit: float


def calculer_droit_partage(
    *,
    actif_net_partage: float | None,
    nature: str | None,
) -> ResultatDroitPartage | None:
    """Le droit de partage d'un actif net déclaré, ou None."""
    if actif_net_partage is None or actif_net_partage <= 0 or nature not in NATURES:
        return None
    taux = TAUX_DIVORCE_PCT if nature == "divorce_pacs" else TAUX_AUTRES_PCT
    return ResultatDroitPartage(
        actif_net_partage=actif_net_partage,
        nature=nature,
        taux_pct=taux,
        droit=float(arrondi_half_up(actif_net_partage * taux / 100.0, 0)),
    )
