"""Démembrement fiscal (art. 669) : viager par l'âge, temporaire par la durée.

Deux modes, deux alinéas du même article :
- VIAGER (669 I) : la part de l'usufruit dépend de l'âge de l'usufruitier, par tranches de dix ans
  (table de `bareme_usufruit`, inchangée depuis 2003) ;
- TEMPORAIRE (669 II) : 23 % de la pleine propriété par période de dix ans, « sans fraction et
  sans égard à l'âge » : toute période ENTAMÉE compte entière. Pour une personne physique, la
  valeur ainsi obtenue ne peut pas dépasser celle de l'usufruit viager du même usufruitier : quand
  l'âge est donné, le plafond s'applique et le résultat le dit.

C'est le barème FISCAL. La valorisation ÉCONOMIQUE d'un usufruit (flux actualisés, quasi-usufruit,
créance de restitution) est hors de ce module.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from calculateurs_charlie.fiscalite.bareme_usufruit import part_usufruit_pct
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

_TAUX_TEMPORAIRE_PAR_DECENNIE = 23.0


@dataclass(frozen=True)
class ResultatDemembrement:
    valeur_pleine_propriete: float
    mode: str  # "viager" | "temporaire"
    usufruit_pct: float
    usufruit: float
    nue_propriete_pct: float
    nue_propriete: float
    plafonne_au_viager: bool


def calculer_demembrement(
    *,
    valeur_pleine_propriete: float | None,
    age_usufruitier: int | None = None,
    duree_fixe_ans: int | None = None,
) -> ResultatDemembrement | None:
    """La ventilation usufruit / nue-propriété, ou None.

    L'un des deux modes doit être renseigné. Les deux ensemble = temporaire plafonné au viager.
    """
    if valeur_pleine_propriete is None or valeur_pleine_propriete <= 0:
        return None
    if age_usufruitier is None and duree_fixe_ans is None:
        return None

    plafonne = False
    if duree_fixe_ans is not None:
        if duree_fixe_ans <= 0:
            return None
        decennies = math.ceil(duree_fixe_ans / 10.0)
        usufruit_pct = min(90.0, decennies * _TAUX_TEMPORAIRE_PAR_DECENNIE)
        mode = "temporaire"
        if age_usufruitier is not None:
            viager = part_usufruit_pct(age_usufruitier)
            if viager is not None and usufruit_pct > viager:
                usufruit_pct = viager
                plafonne = True
    else:
        viager = part_usufruit_pct(age_usufruitier)
        if viager is None:
            return None
        usufruit_pct = viager
        mode = "viager"

    usufruit = valeur_pleine_propriete * usufruit_pct / 100.0
    nue_propriete_pct = 100.0 - usufruit_pct
    return ResultatDemembrement(
        valeur_pleine_propriete=valeur_pleine_propriete,
        mode=mode,
        usufruit_pct=usufruit_pct,
        usufruit=float(arrondi_half_up(usufruit, 0)),
        nue_propriete_pct=nue_propriete_pct,
        nue_propriete=float(arrondi_half_up(valeur_pleine_propriete - usufruit, 0)),
        plafonne_au_viager=plafonne,
    )
