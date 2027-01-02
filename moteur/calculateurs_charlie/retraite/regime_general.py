"""La pension de base du régime général (salariés du privé, et indépendants alignés).

LA FORMULE (art. L351-1 et R351-27 du code de la sécurité sociale) :

    pension = SAM x taux x (trimestres au régime / trimestres requis) x (1 + surcote)

- SAM : salaire annuel moyen des 25 meilleures années, chaque salaire PLAFONNÉ au PASS de son
  année puis REVALORISÉ par le coefficient de l'année d'effet (`bareme_sam`) ;
- taux : 50 % (taux plein) dès que la durée requise est atteinte, ou à l'âge du taux plein
  automatique ; sinon 50 % moins 0,625 point par trimestre manquant, au plus 20 trimestres, le
  moins défavorable du manque en durée et du manque en âge ;
- prorata : les trimestres du régime, retenus dans la limite de la durée requise ;
- surcote : 1,25 % par trimestre cotisé au-delà de l'âge légal ET de la durée requise ;
- puis le minimum contributif (taux plein seulement, sous le plafond tous régimes) et la
  majoration de 10 % pour trois enfants.

CE QUE CE MODULE NE DEVINE PAS. Les salaires des 25 meilleures années sont rarement connus : sans
eux (ni le SAM déclaré), la pension n'a pas de montant, elle a une BORNE VRAIE
(`pension_maximale`, le SAM au plafond) et une formule. Les trimestres futurs sont une borne basse
(`dates.trimestres_civils_entre`). Les montants sont en euros du barème chargé (coefficients et
PASS de l'année d'effet), sans revalorisation future.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.bareme_sam import COEFFICIENTS_SALAIRES, PASS_ANNUEL


@dataclass(frozen=True)
class SalaireRetenu:
    annee: int
    salaire: float
    plafonne: float
    coefficient: float
    revalorise: float


@dataclass(frozen=True)
class ResultatSam:
    sam: float
    annee_effet: int
    annees_retenues: tuple[SalaireRetenu, ...]
    annees_ecartees: tuple[int, ...]  # années sans PASS ou sans coefficient chargés


def salaire_annuel_moyen(
    salaires: dict[int, float] | None,
    *,
    annee_effet: int,
    nombre_annees: int = P.ANNEES_SAM,
) -> ResultatSam | None:
    """Le SAM sur les `nombre_annees` meilleures années, ou None (aucune année lisible,
    ou coefficients de l'année d'effet non chargés). Une année future (au-delà du dernier
    coefficient) se revalorise à 1 : ses salaires sont dits en euros d'aujourd'hui."""
    coefs = COEFFICIENTS_SALAIRES.get(annee_effet)
    if not salaires or coefs is None:
        return None
    # Une année à venir se compte en euros de l'année d'effet : le plafond de cette année-là.
    dernier_pass = max(a for a in PASS_ANNUEL if a <= annee_effet)
    retenus: list[SalaireRetenu] = []
    ecartees: list[int] = []
    for annee, salaire in sorted(salaires.items()):
        if salaire is None or salaire < 0:
            continue
        if annee >= annee_effet:
            plafond = PASS_ANNUEL[dernier_pass]
            coefficient = 1.0
        else:
            plafond = PASS_ANNUEL.get(annee)
            coefficient = coefs.get(annee)
        if plafond is None or coefficient is None:
            ecartees.append(annee)
            continue
        plafonne = min(float(salaire), plafond)
        retenus.append(
            SalaireRetenu(annee, float(salaire), plafonne, coefficient, plafonne * coefficient)
        )
    if not retenus:
        return None
    meilleurs = sorted(retenus, key=lambda s: -s.revalorise)[:nombre_annees]
    sam = sum(s.revalorise for s in meilleurs) / len(meilleurs)
    return ResultatSam(
        sam=round(sam, 2),
        annee_effet=annee_effet,
        annees_retenues=tuple(sorted(meilleurs, key=lambda s: s.annee)),
        annees_ecartees=tuple(ecartees),
    )


@dataclass(frozen=True)
class Taux:
    taux_pct: float
    trimestres_decote: int
    manque_duree: int
    manque_age: int
    taux_plein: bool


def taux_de_liquidation(
    *,
    trimestres_tous_regimes: int,
    trimestres_requis: int,
    mois_avant_age_automatique: int,
) -> Taux:
    """Le taux : plein, ou décoté du moins défavorable des deux manques (art. R351-27).

    `mois_avant_age_automatique` : les mois qui séparent le départ de l'âge du taux plein
    automatique (0 ou négatif : atteint). Un manque en âge se compte en trimestres entiers
    arrondis au supérieur, comme le texte."""
    manque_duree = max(0, trimestres_requis - trimestres_tous_regimes)
    manque_age = max(0, math.ceil(mois_avant_age_automatique / 3))
    if manque_duree == 0 or manque_age == 0:
        return Taux(P.TAUX_PLEIN_PCT, 0, manque_duree, manque_age, True)
    n = min(manque_duree, manque_age, P.DECOTE_TRIMESTRES_MAX)
    taux = P.TAUX_PLEIN_PCT - P.DECOTE_POINTS_PAR_TRIMESTRE * n
    return Taux(round(taux, 4), n, manque_duree, manque_age, False)


@dataclass(frozen=True)
class MinimumContributif:
    annee: int
    montant_annuel: float
    majore: bool
    plafond_tous_regimes_annuel: float
    ecrete_de: float  # ce que le plafond tous régimes a retiré
    applique: bool


@dataclass(frozen=True)
class PensionRegimeGeneral:
    sam: float | None
    taux: Taux
    trimestres_regime: int
    trimestres_requis: int
    prorata: float
    trimestres_surcote: int
    surcote_pct: float
    pension_calculee: float | None  # avant minimum contributif et majoration
    minimum_contributif: MinimumContributif | None
    majoration_enfants_pct: float
    pension_annuelle_brute: float | None
    pension_maximale: float  # borne vraie : SAM au plafond du PASS de l'année d'effet
    annee_bareme: int
    # La majoration de la retraite anticipée des travailleurs handicapés (art. L351-1-3 et
    # D351-1-5 II CSS) : en euros par an, avant le minimum contributif et la majoration pour
    # enfants ; 0 hors RATH.
    majoration_handicap: float = 0.0


def _minimum_contributif(
    *,
    pension: float,
    taux_plein: bool,
    trimestres_regime: int,
    trimestres_cotises_regime: int | None,
    trimestres_cotises_tous_regimes: int | None,
    trimestres_requis: int,
    autres_pensions_annuelles: float,
    annee: int,
) -> MinimumContributif | None:
    """Le minimum contributif (art. L351-10), ou None s'il ne joue pas.

    Il ne joue qu'au taux plein. Sa part de base se proratise sur les trimestres du
    régime ; sa part majorée sur les trimestres COTISÉS, et seulement si l'assuré en
    compte au moins 120 tous régimes : inconnus, la majoration n'est pas accordée (borne
    basse, dite). Le total des pensions personnelles ne dépasse pas le plafond : au-delà,
    le minimum est écrêté, jamais la pension calculée."""
    bareme = P.MINIMUM_CONTRIBUTIF.get(annee)
    if not taux_plein or bareme is None or trimestres_requis <= 0:
        return None
    base = bareme.base_annuel * min(trimestres_regime, trimestres_requis) / trimestres_requis
    majore = False
    if (
        trimestres_cotises_tous_regimes is not None
        and trimestres_cotises_tous_regimes >= bareme.trimestres_cotises_pour_majoration
        and trimestres_cotises_regime is not None
    ):
        base += (bareme.majore_annuel - bareme.base_annuel) * (
            min(trimestres_cotises_regime, trimestres_requis) / trimestres_requis
        )
        majore = True
    if base <= pension:
        return None
    complement = base - pension
    depassement = max(0.0, pension + complement + autres_pensions_annuelles - bareme.plafond_annuel)
    ecrete = min(complement, depassement)
    return MinimumContributif(
        annee=annee,
        montant_annuel=round(base - ecrete, 2) if ecrete < complement else round(pension, 2),
        majore=majore,
        plafond_tous_regimes_annuel=bareme.plafond_annuel,
        ecrete_de=round(ecrete, 2),
        applique=ecrete < complement,
    )


def calculer_pension(
    *,
    sam: float | None,
    trimestres_tous_regimes: int,
    trimestres_regime: int,
    trimestres_requis: int,
    mois_avant_age_automatique: int,
    trimestres_surcote: int = 0,
    enfants: int | None = None,
    trimestres_cotises_regime: int | None = None,
    trimestres_cotises_tous_regimes: int | None = None,
    autres_pensions_annuelles: float = 0.0,
    annee_bareme: int,
    trimestres_handicap: int | None = None,
) -> PensionRegimeGeneral | None:
    """La pension annuelle brute de base, ou None (barème de l'année non chargé, durée
    requise inconnue). Sans SAM, la pension calculée reste None et la borne est rendue.
    `trimestres_handicap` : les trimestres cotisés dans le régime en situation de handicap
    d'un départ en retraite anticipée des travailleurs handicapés (`facteur_rath`)."""
    pass_annuel = PASS_ANNUEL.get(annee_bareme)
    if pass_annuel is None or trimestres_requis <= 0 or trimestres_tous_regimes < 0:
        return None
    taux = taux_de_liquidation(
        trimestres_tous_regimes=trimestres_tous_regimes,
        trimestres_requis=trimestres_requis,
        mois_avant_age_automatique=mois_avant_age_automatique,
    )
    prorata = min(max(trimestres_regime, 0), trimestres_requis) / trimestres_requis
    surcote_pct = P.SURCOTE_PCT_PAR_TRIMESTRE * max(0, trimestres_surcote)
    majoration = P.MAJORATION_ENFANTS_PCT if (enfants or 0) >= P.ENFANTS_POUR_MAJORATION else 0.0
    maximale = pass_annuel * taux.taux_pct / 100 * prorata * (1 + surcote_pct / 100)
    facteur = facteur_rath(trimestres_handicap, trimestres_regime, prorata)
    maximale *= facteur
    maximale *= 1 + majoration / 100

    if sam is None or sam < 0:
        return PensionRegimeGeneral(
            sam=None, taux=taux, trimestres_regime=trimestres_regime,
            trimestres_requis=trimestres_requis, prorata=prorata,
            trimestres_surcote=max(0, trimestres_surcote), surcote_pct=surcote_pct,
            pension_calculee=None, minimum_contributif=None,
            majoration_enfants_pct=majoration, pension_annuelle_brute=None,
            pension_maximale=round(maximale, 2), annee_bareme=annee_bareme,
        )
    sam_retenu = min(sam, pass_annuel)
    calculee = sam_retenu * taux.taux_pct / 100 * prorata * (1 + surcote_pct / 100)
    majoree = calculee * facteur
    mico = _minimum_contributif(
        pension=majoree,
        taux_plein=taux.taux_plein,
        trimestres_regime=trimestres_regime,
        trimestres_cotises_regime=trimestres_cotises_regime,
        trimestres_cotises_tous_regimes=trimestres_cotises_tous_regimes,
        trimestres_requis=trimestres_requis,
        autres_pensions_annuelles=autres_pensions_annuelles,
        annee=annee_bareme,
    )
    avant_majoration = mico.montant_annuel if mico is not None and mico.applique else majoree
    brute = avant_majoration * (1 + majoration / 100)
    return PensionRegimeGeneral(
        sam=round(sam_retenu, 2), taux=taux, trimestres_regime=trimestres_regime,
        trimestres_requis=trimestres_requis, prorata=prorata,
        trimestres_surcote=max(0, trimestres_surcote), surcote_pct=surcote_pct,
        pension_calculee=round(calculee, 2), minimum_contributif=mico,
        majoration_enfants_pct=majoration, pension_annuelle_brute=round(brute, 2),
        pension_maximale=round(maximale, 2), annee_bareme=annee_bareme,
        majoration_handicap=round(majoree - calculee, 2),
    )


def facteur_rath(trimestres_handicap: int | None, trimestres_regime: int, prorata: float) -> float:
    """Le facteur de la pension d'une retraite anticipée des travailleurs handicapés (art.
    D351-1-5 II CSS, relu sur Légifrance le 2026-10-29) : « la pension est augmentée à
    proportion d'un nombre égal au tiers du quotient formé par la durée d'assurance dans le
    régime accomplie alors que l'assuré justifiait du taux d'incapacité [...] et ayant donné
    lieu à cotisations à sa charge, d'une part, et la durée d'assurance accomplie dans le
    régime [...], d'autre part », ce nombre arrondi au centième ; sans porter la pension
    au-delà de celle d'une durée dans le régime égale à la durée requise (prorata de 1).
    1.0 hors RATH."""
    if not trimestres_handicap or trimestres_handicap <= 0 or trimestres_regime <= 0 or prorata <= 0:
        return 1.0
    nombre = round(min(trimestres_handicap, trimestres_regime) / trimestres_regime / 3, 2)
    return min(1 + nombre, 1 / prorata)


def generation_de(naissance: date) -> P.Generation | None:
    """L'âge légal et la durée requise de la génération, ou None hors table."""
    for g in P.GENERATIONS:
        if g.nes_du <= naissance <= g.nes_au:
            return g
    return None
