"""L'épargne réglementée : le taux en vigueur à une date, et le plafond de versements.

Les taux du Livret A, du LDDS et du LEP sont fixés par arrêté du ministre de l'économie
(art. L221-5 et R221-1 et suivants du code monétaire et financier ; règlement n° 86-13
du Comité de la réglementation bancaire), publiés au JORF, sur proposition de la Banque
de France. Ce sont des DONNÉES datées, pas des hypothèses : la table dit le taux d'une
date d'effet à la suivante ; un taux à venir n'est pas connu, et le calculateur dit qu'il
suppose le taux du jour maintenu.

Les intérêts de ces livrets sont exonérés d'impôt sur le revenu et de prélèvements
sociaux (art. 157, 7°, 7° ter et 9° quater du CGI ; art. L136-7, II du code de la
sécurité sociale).

Une date antérieure à la première date chargée rend None : un taux ne se devine pas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

LIBELLES = {
    "livret_a": "Livret A",
    "ldds": "LDDS",
    "lep": "LEP",
}

# Plafond des versements (hors intérêts capitalisés) : service-public F2365, F2368, F2367,
# vérifiées le 01/08/2026 (art. R221-2 du code monétaire et financier pour le Livret A).
PLAFONDS = {
    "livret_a": 22_950.0,
    "ldds": 12_000.0,
    "lep": 10_000.0,
}

# Date d'effet -> taux annuel en %, par livret. SEULS LES TAUX RELUS AU TEXTE sont ici
# (2026-10-08) : une date antérieure à la première ligne rend None, jamais un taux
# supposé. Livret A et LDDS : arrêté du 28/07/2026 (JORFTEXT000054541376), du 01/08/2026
# au 31/01/2027. LEP : 2,50 % au 01/02/2026 (service-public, F2367), reconduit par l'arrêté
# du 29/07/2026 (JORFTEXT000054569438).
_TAUX: dict[str, tuple[tuple[date, float], ...]] = {
    "livret_a": ((date(2026, 8, 1), 1.7),),
    "ldds": ((date(2026, 8, 1), 1.7),),
    "lep": ((date(2026, 2, 1), 2.5), (date(2026, 8, 1), 2.5)),
}


@dataclass(frozen=True)
class LivretEnVigueur:
    cle: str
    libelle: str
    taux_pct: float
    depuis: date
    plafond: float


def livret_en_vigueur(cle: str, jour: date | None) -> LivretEnVigueur | None:
    """Le taux du livret en vigueur au jour dit, ou None (livret inconnu, date avant la
    table, jour absent)."""
    if cle not in _TAUX or jour is None:
        return None
    retenu = None
    for depuis, taux in _TAUX[cle]:
        if depuis <= jour:
            retenu = (depuis, taux)
    if retenu is None:
        return None
    return LivretEnVigueur(
        cle=cle, libelle=LIBELLES[cle], taux_pct=retenu[1], depuis=retenu[0], plafond=PLAFONDS[cle]
    )
