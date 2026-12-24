"""Revenus fonciers : micro-foncier contre régime réel, sur des charges déclarées.

Location NUE. Deux régimes, une comparaison :
- MICRO-FONCIER (art. 32) : abattement forfaitaire de 30 %, réservé aux loyers annuels jusqu'à 15
  000 EUR ; au-delà, le régime n'existe pas et le résultat le dit ;
- RÉEL : loyers moins charges DÉCLARÉES (travaux, intérêts, taxe foncière, gestion...). Un
  excédent de charges est un DÉFICIT FONCIER : son imputation (10 700 EUR sur le revenu global,
  hors intérêts d'emprunt, report dix ans) est une mécanique de déclaration qui dépend du reste du
  foyer ; le déficit est AFFICHÉ, jamais ventilé ici.

L'impôt marginal se calcule à la TMI DÉCLARÉE (le calculateur d'impôt la donne), diminuée de la
réfaction outre-mer quand elle est déclarée non plafonnée (`impot_revenu.impot_marginal`), les
prélèvements sociaux au taux de l'assiette « revenus_fonciers » du millésime (17,2 % maintenu en
2026, dérogation LFSS).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.impot_revenu import impot_marginal
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

PLAFOND_MICRO_FONCIER = 15_000.0
ABATTEMENT_MICRO_PCT = 30.0

# LE DÉFICIT FONCIER SUR LA DURÉE (art. 156, I, 3°, relu le 2026-10-08, version du
# 01/07/2026 ; BOI-RFPI-BASE-30-20 du 16/09/2025) :
# - la part qui vient de dépenses AUTRES que les intérêts d'emprunt s'impute sur le
#   revenu global dans la limite de 10 700 EUR par an ; « le revenu brut est toujours
#   réputé compenser prioritairement les intérêts d'emprunt » (§ 330) ;
# - le reste (intérêts, excédent sur la limite) s'impute sur les revenus fonciers des
#   DIX années suivantes (§ 450) ;
# - la limite monte jusqu'à 21 400 EUR, à concurrence des dépenses de rénovation
#   énergétique qui font passer le logement d'une classe E, F ou G à A, B, C ou D, pour
#   les dépenses payées du 01/01/2023 au 31/12/2027 (prorogation de la loi de finances
#   2026, n° 2026-103, art. 47) ;
# - l'immeuble reste loué jusqu'au 31 décembre de la troisième année suivant
#   l'imputation (§ 340), sinon l'imputation est reprise.
PLAFOND_DEFICIT_GLOBAL = 10_700.0
PLAFOND_DEFICIT_RENOVATION = 21_400.0
ANNEES_DEFICIT_RENOVATION = range(2023, 2028)
DUREE_REPORT_DEFICIT_FONCIER_ANS = 10


def plafond_deficit_global(annee: int | None, *, depenses_renovation_energetique: float = 0.0) -> float:
    """La limite d'imputation d'un déficit foncier sur le revenu global de l'année :
    10 700 EUR, portée à concurrence des dépenses de rénovation énergétique éligibles
    jusqu'à 21 400 EUR les années où la mesure court."""
    if annee in ANNEES_DEFICIT_RENOVATION and depenses_renovation_energetique > 0:
        return min(PLAFOND_DEFICIT_RENOVATION, PLAFOND_DEFICIT_GLOBAL + depenses_renovation_energetique)
    return PLAFOND_DEFICIT_GLOBAL

TMI_VALIDES = (0.0, 11.0, 30.0, 41.0, 45.0)


@dataclass(frozen=True)
class ResultatFoncier:
    loyers_annuels: float
    charges_reelles: float
    micro_possible: bool
    assiette_micro: float | None
    imposition_micro: float | None
    assiette_reel: float
    deficit_foncier: float
    imposition_reel: float
    regime_conseille: str  # "micro" | "reel" | "reel_seul"
    economie: float
    taux_ps_pct: float
    # Le taux de réfaction outre-mer appliqué à l'impôt (0 : aucune déclarée), et le
    # millésime où la réfaction déclarée n'est pas écrite (calcul à la tranche pleine).
    refaction_outre_mer_pct: float = 0.0
    refaction_ecartee: int | None = None


def comparer_regimes_fonciers(
    *,
    loyers_annuels: float | None,
    charges_reelles: float | None,
    tmi_pct: float | None,
    annee_revenus: int | None,
    refaction_outre_mer: str | None = None,
) -> ResultatFoncier | None:
    """Micro contre réel sur des loyers et charges déclarés, ou None.

    `refaction_outre_mer` : le groupe de départements dont la réfaction joue encore sur l'euro
    marginal du foyer, vide (ou « aucune ») sinon. Un millésime où elle n'est pas écrite ne rend
    pas None : le calcul se fait à la tranche pleine et le résultat porte l'année écartée
    (`refaction_ecartee`). Un groupe hors liste rend None, comme un millésime de prélèvements
    sociaux absent."""
    if (
        loyers_annuels is None
        or loyers_annuels <= 0
        or charges_reelles is None
        or charges_reelles < 0
        or tmi_pct not in TMI_VALIDES
    ):
        return None
    taux_ps = taux_prelevements_sociaux(annee_revenus, "revenus_fonciers")
    if taux_ps is None:
        return None

    im = impot_marginal(
        tmi_pct, refaction_outre_mer=refaction_outre_mer, annee_revenus=annee_revenus
    )
    if im is None:
        return None
    taux_total = (im.taux_pct + taux_ps) / 100.0

    assiette_reel = max(0.0, loyers_annuels - charges_reelles)
    deficit = max(0.0, charges_reelles - loyers_annuels)
    imposition_reel = assiette_reel * taux_total

    micro_possible = loyers_annuels <= PLAFOND_MICRO_FONCIER
    assiette_micro = imposition_micro = None
    if micro_possible:
        assiette_micro = loyers_annuels * (1.0 - ABATTEMENT_MICRO_PCT / 100.0)
        imposition_micro = assiette_micro * taux_total

    if not micro_possible:
        regime = "reel_seul"
    elif imposition_reel < imposition_micro:
        regime = "reel"
    else:
        regime = "micro"

    return ResultatFoncier(
        loyers_annuels=loyers_annuels,
        charges_reelles=charges_reelles,
        micro_possible=micro_possible,
        assiette_micro=None if assiette_micro is None else float(arrondi_half_up(assiette_micro, 0)),
        imposition_micro=None if imposition_micro is None else float(arrondi_half_up(imposition_micro, 0)),
        assiette_reel=float(arrondi_half_up(assiette_reel, 0)),
        deficit_foncier=float(arrondi_half_up(deficit, 0)),
        imposition_reel=float(arrondi_half_up(imposition_reel, 0)),
        regime_conseille=regime,
        # L'écart se compte sur les montants arrondis affichés, pour que la soustraction se
        # vérifie à la main.
        economie=(
            0.0
            if imposition_micro is None or regime == "reel_seul"
            else abs(
                float(arrondi_half_up(imposition_micro, 0)) - float(arrondi_half_up(imposition_reel, 0))
            )
        ),
        taux_ps_pct=taux_ps,
        refaction_outre_mer_pct=im.refaction_pct,
        refaction_ecartee=im.refaction_ecartee,
    )
