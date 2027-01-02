"""L'impôt sur les sociétés, sur un bénéfice DÉCLARÉ.

Deux taux (art. 219 du CGI) : le taux normal, et le taux réduit des petites et moyennes
entreprises sur la première tranche du bénéfice. Le taux réduit a TROIS CONDITIONS, et aucune ne
se lit dans un bénéfice : chiffre d'affaires hors taxes de 10 millions d'euros au plus, capital
entièrement libéré, détenu de manière continue à 75 % au moins par des personnes physiques. Elles
se déclarent.

Vérifié le 2026-09-29 (BOI-IS-LIQ-20-10, BOI-IS-LIQ-20-20, fiche F23575 du site
entreprendre.service-public.gouv.fr vérifiée le 17/02/2026) : taux normal de 25 %, taux réduit de
15 % jusqu'à 42 500 EUR de bénéfice par période de douze mois, pour les exercices clos à compter
du 31/12/2022. Un exercice d'une autre durée se proratise : le moteur raisonne sur douze mois et
le dit.
"""

from __future__ import annotations

from dataclasses import dataclass

# 2027 : la loi de finances n° 2026-1330 du 30/12/2026 ne modifie pas l'art. 219 (lue le 2027-01-02).
# année de clôture de l'exercice -> (taux normal %, taux réduit %, plafond du taux réduit)
_BAREMES: dict[int, tuple[float, float, float]] = {
    annee: (25.0, 15.0, 42_500.0) for annee in (2023, 2024, 2025, 2026, 2027)
}


@dataclass(frozen=True)
class ResultatImpotSocietes:
    benefice: float
    annee: int
    taux_reduit_applique: bool
    part_au_taux_reduit: float
    part_au_taux_normal: float
    impot: float
    taux_moyen_pct: float


def millesimes_impot_societes() -> tuple[int, ...]:
    return tuple(sorted(_BAREMES))


def calculer_impot_societes(
    *, benefice: float | None, annee: int | None, taux_reduit: bool = True
) -> ResultatImpotSocietes | None:
    """L'impôt d'un exercice de douze mois, ou None si le millésime n'est pas chargé.

    Un bénéfice nul ou négatif ne doit rien : le déficit se reporte, il ne se calcule
    pas ici.
    """
    if benefice is None or annee is None:
        return None
    bareme = _BAREMES.get(annee)
    if bareme is None:
        return None
    normal, reduit, plafond = bareme
    assiette = max(0.0, float(benefice))
    part_reduite = min(assiette, plafond) if taux_reduit else 0.0
    part_normale = assiette - part_reduite
    impot = part_reduite * reduit / 100.0 + part_normale * normal / 100.0
    return ResultatImpotSocietes(
        benefice=round(float(benefice), 2),
        annee=annee,
        taux_reduit_applique=taux_reduit and assiette > 0,
        part_au_taux_reduit=round(part_reduite, 2),
        part_au_taux_normal=round(part_normale, 2),
        impot=round(impot, 2),
        taux_moyen_pct=round(impot / assiette * 100.0, 2) if assiette > 0 else 0.0,
    )
