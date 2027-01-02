"""LMNP longue durée : micro-BIC contre réel, avec un amortissement DÉCLARÉ.

Location MEUBLÉE de longue durée (le meublé de tourisme, remanié par la loi « Le Meur » de 2024, a
ses propres seuils mouvants : il est HORS de ce calculateur, et l'hypothèse le dit).

- MICRO-BIC (art. 50-0) : abattement de 50 %, recettes annuelles jusqu'au plafond du MILLÉSIME
  (révisé tous les trois ans : 77 700 EUR pour les recettes 2023-2025, 83 600 EUR pour 2026-2028)
  ; au-delà, le réel s'impose et le résultat le dit ;
- RÉEL : recettes moins charges déclarées moins AMORTISSEMENT DÉCLARÉ. Le plan d'amortissement
  (ventilation terrain/immeuble/ mobilier, durées par composant) relève de l'expert-comptable :
  l'annuité se déclare, souvent lue sur la liasse. L'amortissement ne peut pas CRÉER de déficit
  (art. 39 C) : il est tronqué à ce que le résultat avant amortissement permet, et le surplus est
  affiché comme reportable ;
- DEPUIS LES REVENUS 2027 (loi n° 2026-1330 du 30/12/2026, art. 17) : l'amortissement du logement
  lui-même est limité à 2,5 % de sa valeur et à 10 000 EUR par an et par foyer, et ce qui n'est pas
  déduit dans l'année est perdu. Le stock né avant 2027 se déduit jusqu'en 2036. Les résidences
  pour étudiants ou seniors et les établissements médicalisés gardent les anciennes règles.

Impôt à la TMI déclarée (diminuée de la réfaction outre-mer quand elle est déclarée non plafonnée,
`impot_revenu.impot_marginal`) + prélèvements sociaux à l'assiette « patrimoine » du millésime
(les BIC non professionnels sont des revenus du patrimoine, L136-6 : 18,6 % dès les revenus 2025,
rétroactivité de la LFSS 2026).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.impot_revenu import impot_marginal
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.fiscalite.revenus_fonciers import TMI_VALIDES
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

# Plafond micro-BIC de la location meublée de LONGUE durée, révisé tous les trois ans (art. 50-0,
# revalorisation triennale). Un millésime hors table refuse.
_PLAFONDS_MICRO_BIC: tuple[tuple[int, int, float], ...] = (
    (2019, 2019, 70_000.0),
    (2020, 2022, 72_600.0),
    (2023, 2025, 77_700.0),
    (2026, 2028, 83_600.0),
)
ABATTEMENT_MICRO_BIC_PCT = 50.0

# LE LOUEUR PROFESSIONNEL ET LA DURÉE :
# - statut professionnel quand les recettes du foyer dépassent 23 000 EUR ET les autres
#   revenus d'activité du foyer (art. 155, IV, 2, version du 21/02/2026) ; sinon non
#   professionnel, sans option ;
# - déficit du non-professionnel : imputable sur les seuls revenus de location meublée
#   non professionnelle des DIX années suivantes (art. 156, I, 1° ter) ; celui du
#   professionnel, sur le revenu global sans limite (BOI-BIC-CHAMP-40-20, § 350) ;
# - amortissement du non-professionnel : déductible dans la limite du loyer diminué des
#   autres charges, l'excédent reporté sur les exercices suivants sans limite de durée
#   écrite jusqu'aux revenus 2026 (art. 39 C, II), perdu depuis 2027 (voir plus bas) ;
# - plus-value professionnelle exonérée après cinq ans d'activité si les recettes
#   (moyenne des deux années civiles précédentes) n'excèdent pas 90 000 EUR,
#   partiellement jusqu'à 126 000 EUR : taux (126 000 - recettes) / 36 000 (art. 151
#   septies, version du 16/02/2025) ; à défaut, la plus-value à long terme d'un immeuble
#   bénéficie de l'abattement de 10 % par année au-delà de la cinquième (art. 151 septies
#   B, BOI-BIC-CHAMP-40-20, § 435).
SEUIL_RECETTES_LMP = 23_000.0
# L'AMORTISSEMENT DU LOGEMENT MEUBLÉ NON PROFESSIONNEL DEPUIS 2027 (art. 39 C, I, 2 et II, 3, issus
# de la loi n° 2026-1330 du 30/12/2026, art. 17 ; exercices clos à compter du 01/01/2027). Le meublé
# de tourisme (1,5 % et 5 000 EUR) est hors de ce module. Le mobilier n'est pas un « local » : la
# limite de taux et de montant ne le vise pas, mais sa part non déduite se perd aussi.
ANNEE_PLAFOND_AMORTISSEMENT = 2027
TAUX_MAX_AMORTISSEMENT_PCT = 2.5
PLAFOND_AMORTISSEMENT = 10_000.0
DERNIERE_ANNEE_STOCK_ANTERIEUR = 2036


def amortissement_admis(montant: float, annee: int, *, base: float | None = None, residence: bool = False) -> float:
    """Ce que la loi admet de l'amortissement annuel d'un logement meublé non professionnel.
    `base` : la valeur amortissable du logement ; sans elle, seul le plafond en euros joue."""
    if annee < ANNEE_PLAFOND_AMORTISSEMENT or residence:
        return montant
    admis = min(montant, PLAFOND_AMORTISSEMENT)
    return admis if base is None else min(admis, base * TAUX_MAX_AMORTISSEMENT_PCT / 100.0)
DUREE_REPORT_DEFICIT_LMNP_ANS = 10
_SEUIL_EXONERATION_TOTALE = 90_000.0
_SEUIL_EXONERATION_PARTIELLE = 126_000.0
_ANNEES_ACTIVITE_EXONERATION = 5


def exoneration_151_septies(*, recettes: float, annees_activite: int) -> float:
    """La part exonérée (0 à 1) de la plus-value professionnelle du loueur professionnel."""
    if annees_activite < _ANNEES_ACTIVITE_EXONERATION:
        return 0.0
    if recettes <= _SEUIL_EXONERATION_TOTALE:
        return 1.0
    if recettes < _SEUIL_EXONERATION_PARTIELLE:
        return (_SEUIL_EXONERATION_PARTIELLE - recettes) / (
            _SEUIL_EXONERATION_PARTIELLE - _SEUIL_EXONERATION_TOTALE
        )
    return 0.0


def abattement_151_septies_b(annees_detention: int) -> float:
    """L'abattement (0 à 1) de la plus-value à long terme d'un immeuble professionnel :
    10 % par année de détention au-delà de la cinquième."""
    return min(1.0, max(0, annees_detention - 5) * 0.10)


def plafond_micro_bic(annee: int | None) -> float | None:
    for debut, fin, plafond in _PLAFONDS_MICRO_BIC:
        if debut <= annee <= fin:
            return plafond
    return None


@dataclass(frozen=True)
class ResultatLmnp:
    recettes_annuelles: float
    charges_reelles: float
    amortissement_declare: float
    micro_possible: bool
    plafond_micro: float
    assiette_micro: float | None
    imposition_micro: float | None
    amortissement_impute: float
    amortissement_reportable: float
    assiette_reel: float
    imposition_reel: float
    regime_conseille: str  # "micro" | "reel" | "reel_seul"
    economie: float
    taux_ps_pct: float
    # Le taux de réfaction outre-mer appliqué à l'impôt (0 : aucune déclarée), et le
    # millésime où la réfaction déclarée n'est pas écrite (calcul à la tranche pleine).
    refaction_outre_mer_pct: float = 0.0
    refaction_ecartee: int | None = None
    # Depuis 2027 : ce que la limite a retiré à l'amortissement, ce qui se perd faute de résultat,
    # et le stock d'avant 2027 employé cette année.
    amortissement_ecarte: float = 0.0
    amortissement_perdu: float = 0.0
    stock_impute: float = 0.0
    plafond_2027: bool = False
    taux_controle: bool = False


def comparer_regimes_lmnp(
    *,
    recettes_annuelles: float | None,
    charges_reelles: float | None,
    amortissement_declare: float = 0.0,
    tmi_pct: float | None = None,
    annee_revenus: int | None = None,
    refaction_outre_mer: str | None = None,
    amortissement_mobilier: float = 0.0,
    valeur_hors_terrain: float | None = None,
    stock_anterieur: float = 0.0,
    residence_services: bool = False,
) -> ResultatLmnp | None:
    """Micro-BIC contre réel sur des montants déclarés, ou None.

    `refaction_outre_mer` : comme pour les revenus fonciers. `amortissement_mobilier` : la part du
    mobilier dans l'amortissement déclaré, hors limite. `valeur_hors_terrain` : la base des 2,5 %.
    `stock_anterieur` : les amortissements non déduits des exercices clos avant 2027."""
    if (
        recettes_annuelles is None
        or recettes_annuelles <= 0
        or charges_reelles is None
        or charges_reelles < 0
        or amortissement_declare < 0
        or not 0 <= amortissement_mobilier <= amortissement_declare
        or stock_anterieur < 0
        or (valeur_hors_terrain is not None and valeur_hors_terrain <= 0)
        or tmi_pct not in TMI_VALIDES
    ):
        return None
    taux_ps = taux_prelevements_sociaux(annee_revenus, "patrimoine")
    if taux_ps is None:
        return None
    plafond_micro = plafond_micro_bic(annee_revenus)
    if plafond_micro is None:
        return None

    im = impot_marginal(
        tmi_pct, refaction_outre_mer=refaction_outre_mer, annee_revenus=annee_revenus
    )
    if im is None:
        return None
    taux_total = (im.taux_pct + taux_ps) / 100.0

    resultat_avant_amortissement = max(0.0, recettes_annuelles - charges_reelles)
    nouvelle_regle = annee_revenus >= ANNEE_PLAFOND_AMORTISSEMENT and not residence_services
    admis = amortissement_mobilier + amortissement_admis(
        amortissement_declare - amortissement_mobilier, annee_revenus,
        base=valeur_hors_terrain, residence=residence_services,
    )
    # L'amortissement de l'année d'abord : depuis 2027, ce qui n'est pas déduit se perd. Le stock
    # d'avant 2027 prend ensuite ce qui reste du résultat.
    amortissement_impute = min(admis, resultat_avant_amortissement)
    non_deduit = admis - amortissement_impute
    stock_utilisable = not nouvelle_regle or annee_revenus <= DERNIERE_ANNEE_STOCK_ANTERIEUR
    stock_impute = (
        min(stock_anterieur, resultat_avant_amortissement - amortissement_impute) if stock_utilisable else 0.0
    )
    amortissement_perdu = non_deduit if nouvelle_regle else 0.0
    amortissement_reportable = (0.0 if nouvelle_regle else non_deduit) + (
        stock_anterieur - stock_impute if stock_utilisable else 0.0
    )
    assiette_reel = resultat_avant_amortissement - amortissement_impute - stock_impute
    imposition_reel = assiette_reel * taux_total

    micro_possible = recettes_annuelles <= plafond_micro
    assiette_micro = imposition_micro = None
    if micro_possible:
        assiette_micro = recettes_annuelles * (1.0 - ABATTEMENT_MICRO_BIC_PCT / 100.0)
        imposition_micro = assiette_micro * taux_total

    if not micro_possible:
        regime = "reel_seul"
    elif imposition_reel < imposition_micro:
        regime = "reel"
    else:
        regime = "micro"

    return ResultatLmnp(
        recettes_annuelles=recettes_annuelles,
        charges_reelles=charges_reelles,
        amortissement_declare=amortissement_declare,
        micro_possible=micro_possible,
        plafond_micro=plafond_micro,
        assiette_micro=None if assiette_micro is None else float(arrondi_half_up(assiette_micro, 0)),
        imposition_micro=None if imposition_micro is None else float(arrondi_half_up(imposition_micro, 0)),
        amortissement_impute=float(arrondi_half_up(amortissement_impute, 0)),
        amortissement_reportable=float(arrondi_half_up(amortissement_reportable, 0)),
        assiette_reel=float(arrondi_half_up(assiette_reel, 0)),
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
        amortissement_ecarte=float(arrondi_half_up(amortissement_declare - admis, 0)),
        amortissement_perdu=float(arrondi_half_up(amortissement_perdu, 0)),
        stock_impute=float(arrondi_half_up(stock_impute, 0)),
        plafond_2027=nouvelle_regle,
        taux_controle=valeur_hors_terrain is not None,
    )
