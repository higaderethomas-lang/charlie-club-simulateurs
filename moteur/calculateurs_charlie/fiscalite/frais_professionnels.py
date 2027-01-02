"""La déduction forfaitaire de 10 % pour frais professionnels, sur un revenu DÉCLARÉ.

Les traitements et salaires, et les rémunérations de gérant relevant de l'article 62 du
CGI, entrent au revenu imposable après une déduction pour frais professionnels. Sans
option pour les frais réels, elle vaut 10 % du revenu, avec un minimum et un maximum par
membre du foyer fiscal (art. 83, 3° du CGI).

Vérifié le 2026-09-29 (service-public.gouv.fr, fiche F1989 vérifiée le 15/04/2026, pour la
déclaration 2026 des revenus 2025) : minimum de 509 EUR, maximum de 14 555 EUR. Les années
précédentes : le plafond PER d'un salarié se calcule sur ses revenus de l'année PRÉCÉDENTE
(`per_deduction`), d'où ces millésimes, un an avant chaque barème de l'impôt chargé. Revenus
2024 : 504 et 14 426 EUR (impots.gouv.fr) ; 2023 : 495 et 14 171 EUR (BOI-BAREME-000035,
actualité du 07/03/2024) ; 2022 : 472 et 13 522 EUR ; 2021 : 448 et 12 829 EUR
(BOI-BAREME-000035, versions antérieures, relues sur legifiscal.fr).

UN MILLÉSIME ABSENT REND None, JAMAIS UNE EXTRAPOLATION : les bornes changent chaque
année avec la loi de finances. Le minimum ne peut pas créer un déficit : il est borné au
revenu lui-même.
"""

from __future__ import annotations

from dataclasses import dataclass

_TAUX_PCT = 10.0

# année des revenus -> (minimum, maximum), par membre du foyer fiscal
_BORNES: dict[int, tuple[float, float]] = {
    2021: (448.0, 12_829.0),
    2022: (472.0, 13_522.0),
    2023: (495.0, 14_171.0),
    2024: (504.0, 14_426.0),
    2025: (509.0, 14_555.0),
    # Service-public F1989, vérifiée le 01/01/2027 (revenus 2026).
    2026: (520.0, 14_875.0),
}


@dataclass(frozen=True)
class DeductionForfaitaire:
    revenu: float
    annee_revenus: int
    deduction: float
    revenu_net: float
    # Laquelle des deux bornes a joué : "minimum", "maximum", ou None (10 % tout court).
    borne: str | None


def millesimes_frais_professionnels() -> tuple[int, ...]:
    return tuple(sorted(_BORNES))


def deduire_frais_professionnels(
    *, revenu: float | None, annee_revenus: int | None
) -> DeductionForfaitaire | None:
    """Le revenu après déduction forfaitaire, ou None si le millésime n'est pas chargé."""
    if revenu is None or annee_revenus is None or revenu < 0:
        return None
    bornes = _BORNES.get(annee_revenus)
    if bornes is None:
        return None
    minimum, maximum = bornes
    brute = float(revenu) * _TAUX_PCT / 100.0
    borne = None
    deduction = brute
    if brute > maximum:
        deduction, borne = maximum, "maximum"
    elif brute < minimum:
        deduction, borne = min(minimum, float(revenu)), "minimum"
    deduction = round(deduction, 2)
    return DeductionForfaitaire(
        revenu=round(float(revenu), 2),
        annee_revenus=annee_revenus,
        deduction=deduction,
        revenu_net=round(float(revenu) - deduction, 2),
        borne=borne,
    )
