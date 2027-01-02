"""CEHR et CDHR : les deux contributions sur les hauts revenus.

Sur une plus-value de cession importante, elles s'ajoutent au PFU à 12,8 % et peuvent peser plus
que l'arbitrage entre PFU et barème.

- La CEHR (art. 223 sexies, inchangée depuis 2018) ajoute 3 puis 4 points au-delà de seuils de
  revenu fiscal de référence.
- La CDHR (art. 224, créée par la loi de finances pour 2025, prorogée par la loi de finances pour
  2026 jusqu'à l'année où le déficit passe sous 3 % du PIB) impose un plancher de 20 % : elle
  rattrape la différence entre 20 % du revenu et ce que l'impôt sur le revenu et la CEHR ont
  prélevé.

L'assiette est déclarée : reconstituer un revenu fiscal de référence (art. 1417, IV) demanderait
de qualifier chaque revenu du foyer.

Non calculés :
- le lissage de la CEHR (revenu de l'année supérieur à une fois et demie la moyenne des deux
  précédentes) ;
- les retraitements d'assiette propres à chaque millésime de la CDHR : ils portent sur la
  composition du revenu de référence, reçu déjà déclaré.
"""

from __future__ import annotations

from dataclasses import dataclass

# CEHR, art. 223 sexies CGI. Seuils et taux INCHANGÉS depuis les revenus 2018
# (dernière modification : loi 2017-1837 du 30/12/2017, art. 28 ; la loi de
# finances pour 2026 ne l'a pas touchée). Vérifié au texte le 2026-09-19.
# millésime -> (seuils célibataire, seuils couple) en (plancher, taux) cumulés.
_CEHR_TRANCHES_CELIBATAIRE = ((250_000.0, 3.0), (500_000.0, 4.0))
_CEHR_TRANCHES_COUPLE = ((500_000.0, 3.0), (1_000_000.0, 4.0))
# 2027 : la loi de finances n° 2026-1330 du 30/12/2026 ne modifie pas l'article (lue le 2027-01-02).
_MILLESIMES_CEHR = (2024, 2025, 2026, 2027)

# CDHR, art. 224 CGI. Taux plancher, seuils d'entrée, bornes de décote et majorations forfaitaires
# du terme d'imputation. Vérifié au texte le 2026-09-19 ; relu le 2026-10-08 au BOFiP
# BOI-IR-CDHR-10-20260630 (§ 80, 240, 360, 370 : mêmes valeurs, prorogation par la loi 2026-103,
# art. 2) et comparé au simulateur officiel des revenus 2025.
_CDHR_TAUX_PLANCHER_PCT = 20.0
_CDHR_SEUIL_CELIBATAIRE = 250_000.0
_CDHR_SEUIL_COUPLE = 500_000.0
_CDHR_DECOTE_PLAFOND_CELIBATAIRE = 330_000.0
_CDHR_DECOTE_PLAFOND_COUPLE = 660_000.0
_CDHR_TAUX_DECOTE = 0.825
_CDHR_MAJORATION_PAR_PERSONNE = 1_500.0
_CDHR_MAJORATION_COUPLE = 12_500.0
# La CDHR s'applique aux revenus 2025 et 2026. Deux versions de texte se
# succèdent ; leurs écarts portent sur les retraitements de l'assiette, que ce
# module reçoit déclarée, non sur la formule ci-dessus.
_MILLESIMES_CDHR = (2025, 2026)


@dataclass(frozen=True)
class ResultatCehr:
    revenu_de_reference: float
    situation: str
    montant: float
    taux_moyen_pct: float


@dataclass(frozen=True)
class ResultatCdhr:
    revenu_de_reference: float
    situation: str
    plancher_brut: float
    decote: float
    plancher_retenu: float
    impots_imputes: float
    majorations: float
    montant: float
    declenchee: bool


def millesimes_cehr() -> tuple[int, ...]:
    return _MILLESIMES_CEHR


def calculer_cehr(
    *,
    revenu_de_reference: float | None,
    situation: str | None,
    annee_revenus: int | None,
) -> ResultatCehr | None:
    """La contribution exceptionnelle sur un revenu de référence DÉCLARÉ.

    None si le millésime n'est pas chargé : un barème absent ne s'extrapole jamais.
    """
    if revenu_de_reference is None or situation not in ("celibataire", "couple"):
        return None
    if annee_revenus not in _MILLESIMES_CEHR:
        return None
    if revenu_de_reference < 0:
        return None

    tranches = (
        _CEHR_TRANCHES_CELIBATAIRE
        if situation == "celibataire"
        else _CEHR_TRANCHES_COUPLE
    )
    montant = 0.0
    for i, (plancher, taux) in enumerate(tranches):
        plafond = tranches[i + 1][0] if i + 1 < len(tranches) else None
        haut = revenu_de_reference if plafond is None else min(revenu_de_reference, plafond)
        if haut > plancher:
            montant += (haut - plancher) * taux / 100.0

    return ResultatCehr(
        revenu_de_reference=round(revenu_de_reference, 2),
        situation=situation,
        montant=round(montant, 2),
        taux_moyen_pct=(
            round(montant / revenu_de_reference * 100.0, 2)
            if revenu_de_reference > 0
            else 0.0
        ),
    )


def calculer_cdhr(
    *,
    revenu_de_reference: float | None,
    situation: str | None,
    impot_revenu: float | None,
    cehr: float | None,
    personnes_a_charge: int = 0,
    annee_revenus: int | None,
) -> ResultatCdhr | None:
    """Le plancher de 20 % de l'article 224, et ce qui l'a déjà payé.

    `impot_revenu` est l'impôt du foyer (barème ou prélèvement forfaitaire) et `cehr` la
    contribution exceptionnelle : ce sont les deux seuls impôts que le texte impute sur le
    plancher. LES PRÉLÈVEMENTS SOCIAUX N'EN FONT PAS PARTIE.
    """
    if revenu_de_reference is None or situation not in ("celibataire", "couple"):
        return None
    if impot_revenu is None or cehr is None or personnes_a_charge < 0:
        return None
    if annee_revenus not in _MILLESIMES_CDHR:
        return None
    if revenu_de_reference < 0:
        return None

    seuil = _CDHR_SEUIL_CELIBATAIRE if situation == "celibataire" else _CDHR_SEUIL_COUPLE
    borne_decote = (
        _CDHR_DECOTE_PLAFOND_CELIBATAIRE
        if situation == "celibataire"
        else _CDHR_DECOTE_PLAFOND_COUPLE
    )
    majorations = _CDHR_MAJORATION_PAR_PERSONNE * personnes_a_charge + (
        _CDHR_MAJORATION_COUPLE if situation == "couple" else 0.0
    )

    if revenu_de_reference <= seuil:
        # Sous le seuil, la contribution n'est pas due : le zéro rendu est une
        # RÉPONSE, pas une absence de calcul.
        return ResultatCdhr(
            revenu_de_reference=round(revenu_de_reference, 2),
            situation=situation,
            plancher_brut=0.0,
            decote=0.0,
            plancher_retenu=0.0,
            impots_imputes=round(impot_revenu + cehr, 2),
            majorations=round(majorations, 2),
            montant=0.0,
            declenchee=False,
        )

    plancher_brut = revenu_de_reference * _CDHR_TAUX_PLANCHER_PCT / 100.0
    decote = 0.0
    plancher = plancher_brut
    if revenu_de_reference <= borne_decote:
        # Art. 224, V : le plancher est diminué de son écart à 82,5 % du dépassement du seuil : il
        # est ramené au plus petit des deux, ce qui rend la contribution continue en franchissant
        # le seuil.
        cible = _CDHR_TAUX_DECOTE * (revenu_de_reference - seuil)
        decote = max(0.0, plancher_brut - cible)
        plancher = plancher_brut - decote

    impute = impot_revenu + cehr + majorations
    montant = max(0.0, plancher - impute)

    return ResultatCdhr(
        revenu_de_reference=round(revenu_de_reference, 2),
        situation=situation,
        plancher_brut=round(plancher_brut, 2),
        decote=round(decote, 2),
        plancher_retenu=round(plancher, 2),
        impots_imputes=round(impot_revenu + cehr, 2),
        majorations=round(majorations, 2),
        montant=round(montant, 2),
        declenchee=montant > 0,
    )
