"""LA RETRAITE SANS RELEVÉ : la carrière déclarée, reconstituée régime par régime.

Sans relevé de carrière, le diagnostic (`diagnostic.diagnostiquer`) ne donne qu'une borne. Ce
module reconstitue la carrière déclarée (début d'activité, statuts successifs, revenus de début et
d'aujourd'hui, évolution, enfants) année par année et applique à chaque régime ses règles
publiques (`parametres`, chaque valeur avec son texte) :

- régime général et régimes alignés (salarié, artisan ou commerçant) : salaire annuel moyen des 25
  meilleures années plafonnées et revalorisées (`regime_general`), taux, décote, surcote,
  majoration pour enfants ;
- Agirc-Arrco et RCI, base CNAVPL et complémentaires libérales (CIPAV, CARMF, CARPIMKO, CAVEC) :
  points acquis chaque année aux règles d'acquisition du millésime chargé ;
- fonction publique : traitement indiciaire des six derniers mois x 75 % x services / durée
  requise, décote et surcote de 1,25 % par trimestre (`SOURCE_FONCTION_PUBLIQUE`) ; la RAFP quand
  les primes sont déclarées : chaque année depuis 2005, 10 % des primes bornées à 20 % du
  traitement, divisés par la valeur d'acquisition du barème chargé ; les primes gardent leur
  rapport au traitement d'aujourd'hui. Sans primes déclarées, aucune RAFP n'est supposée, et
  l'hypothèse le dit.

LA SURCOTE : les trimestres retenus sont ceux qui sont À LA FOIS postérieurs à l'âge légal ET
au-delà de la durée requise (art. L351-1-2 CSS, art. L14 III du code des pensions civiles et
militaires). Les montants sont des ESTIMATIONS sous des hypothèses écrites (`hypotheses`) : le
niveau de preuve est « estimé », jamais « lu ». Un relevé de carrière, quand il existe, prime : ce
module ne sert qu'en son absence.

LES MONTANTS SONT EN EUROS DU BARÈME CHARGÉ, comme le diagnostic : les revenus passés sont en
euros de leur année (le salaire moyen les revalorise par les coefficients officiels), les revenus
à venir en euros d'aujourd'hui, l'évolution déclarée s'entendant hors inflation. Les points d'une
année passée s'acquièrent aux règles du millésime chargé, sur le revenu de l'année ramené en euros
d'aujourd'hui par le plafond de la sécurité sociale (une approximation, dite).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date

from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.bareme_sam import PASS_ANNUEL
from calculateurs_charlie.retraite.departs_anticipes import (
    HypothesesLiquidation,
    facteur_derive,
    hypotheses_de_liquidation,
    phrase_derive,
)
from calculateurs_charlie.retraite.complementaires import (
    coefficient_anticipation_agirc_arrco,
    coefficient_section,
    pension_en_points,
    pension_rafp,
    points_agirc_arrco_par_an,
    points_cnavpl_par_an,
    points_rci_par_an,
    points_section_par_an,
    valeur_point,
)
from calculateurs_charlie.retraite.dates import (
    age_a,
    ajouter_mois,
    date_d_age,
    mois_entre,
    premier_depart,
    trimestres_civils_entre,
)
from calculateurs_charlie.retraite.prelevements import TauxPension
from calculateurs_charlie.retraite.regime_general import (
    calculer_pension,
    generation_de,
    salaire_annuel_moyen,
)

REGIMES = ("salarie", "independant", "profession_liberale", "fonctionnaire")
_ALIGNES = ("salarie", "independant")


@dataclass(frozen=True)
class Periode:
    """Une activité de la carrière déclarée. `fin` None : en cours jusqu'au départ.
    `revenu_debut` : brut annuel de la première année, en euros de cette année ;
    `revenu_fin` : brut annuel de la fin de la période, celui d'aujourd'hui pour la
    période en cours (le traitement indiciaire brut d'un fonctionnaire, hors primes)."""

    regime: str
    debut: date
    fin: date | None = None
    revenu_debut: float | None = None
    revenu_fin: float | None = None
    section: str | None = None
    categorie: str | None = None  # fonction publique : "sedentaire" | "active"
    # Fonction publique : primes et indemnités brutes annuelles d'aujourd'hui (RAFP).
    primes_annuelles: float | None = None


@dataclass(frozen=True)
class AnneeReconstituee:
    annee: int
    regime: str
    mois: int
    revenu: float | None  # brut de l'année, proratisé aux mois d'activité
    trimestres: int


@dataclass(frozen=True)
class LigneRegime:
    """La pension d'un régime au départ : ses points (régime à points), son coefficient
    (décote ou surcote), sa majoration pour enfants, ses montants annuels."""

    regime: str
    nature: str  # "base" | "complementaire"
    points: float | None
    valeur_point: float | None
    coefficient: float
    majoration_enfants_pct: float
    brut_annuel: float
    net_annuel: float
    reversion_pct: float
    reversion_brute_annuelle: float
    reversion_sous_ressources: bool


@dataclass(frozen=True)
class DepartProjete:
    libelle: str
    date_depart: date
    age: tuple[int, int]
    trimestres: int  # durée d'assurance tous régimes, majorations pour enfants comprises
    trimestres_cotises: int
    trimestres_requis: int
    taux_plein: bool
    decote_trimestres: int
    surcote_trimestres: int
    lignes: tuple[LigneRegime, ...]
    base_brute: float
    complementaire_brute: float
    brut_annuel: float
    net_annuel: float
    dernier_revenu_brut: float | None
    dernier_revenu_net: float | None
    taux_remplacement_pct: float | None
    formule_base: dict | None = None
    formule_fonction_publique: dict | None = None


@dataclass(frozen=True)
class ProjectionCarriere:
    naissance: date
    jour: date
    annee_bareme: int
    trimestres_requis: int
    date_age_legal: date
    date_taux_plein: date | None
    departs: tuple[DepartProjete, ...]
    principal: int
    annees: tuple[AnneeReconstituee, ...]
    mda_trimestres: int
    hypotheses: tuple[str, ...]
    alertes: tuple[str, ...] = field(default=())
    # Incapacité permanente, C2P, inaptitude.
    liquidation: HypothesesLiquidation | None = None

    @property
    def depart_principal(self) -> DepartProjete:
        return self.departs[self.principal]


# --- La reconstitution année par année ------------------------------------------------------


def _pass(annee: int, bareme: int) -> float:
    # Au-delà du barème, les montants sont en euros de son année : son plafond, pas le suivant.
    return PASS_ANNUEL[max(a for a in PASS_ANNUEL if a <= min(annee, bareme))]


def _cout_trimestre(annee: int, bareme: int) -> float:
    """Le revenu qui valide un trimestre (art. R351-9 CSS) : 150 heures de SMIC depuis 2014,
    200 avant ; le SMIC des années non chargées ramené par le plafond (voir `parametres`)."""
    heures = P.HEURES_SMIC_PAR_TRIMESTRE[2014] if annee >= 2014 else P.HEURES_SMIC_PAR_TRIMESTRE_AVANT_2014
    connues = {a: v for a, v in P.SMIC_HORAIRE_1ER_JANVIER.items() if a <= bareme}
    if annee in connues:
        smic = connues[annee]
    elif annee > max(connues):
        smic = connues[max(connues)]
    else:
        ref = max(connues)
        smic = connues[ref] * _pass(annee, bareme) / _pass(ref, bareme)
    return heures * smic


def _niveau(p: Periode, annee: int, jour: date, bareme: int, evolution_pct: float) -> float | None:
    """Le revenu brut annuel de la période l'année `annee` (avant proratisation)."""
    en_cours = p.fin is None or p.fin > jour
    if en_cours and annee >= jour.year:
        if p.revenu_fin is None:
            return None
        return p.revenu_fin * (1 + evolution_pct / 100) ** (annee - jour.year)
    y0 = p.debut.year
    y1 = jour.year if en_cours else p.fin.year
    r0, r1 = p.revenu_debut, p.revenu_fin
    if r0 is None and r1 is None:
        return None
    # Un seul bout connu : la carrière garde son rang par rapport au plafond de la
    # sécurité sociale (le plafond suit les salaires).
    if r0 is None:
        return r1 * _pass(annee, bareme) / _pass(y1, bareme)
    if r1 is None or y1 <= y0:
        return (r1 if r1 is not None and y1 <= y0 else r0 * _pass(annee, bareme) / _pass(y0, bareme))
    t = (annee - y0) / (y1 - y0)
    return r0 * (r1 / r0) ** t if r0 > 0 and r1 > 0 else r0 + (r1 - r0) * t


def _mois_dans(debut: date, fin: date, annee: int) -> int:
    """Les mois d'activité de [debut, fin[ dans l'année civile, mois entamé compté."""
    a = max(debut, date(annee, 1, 1))
    b = min(fin, date(annee + 1, 1, 1))
    if b <= a:
        return 0
    mois = (b.year - a.year) * 12 + b.month - a.month
    if b.day > 1:
        mois += 1
    return max(0, min(12, mois))


def reconstituer(
    periodes: list[Periode], *, depart: date, jour: date, bareme: int, evolution_pct: float = 0.0
) -> list[AnneeReconstituee]:
    """Chaque année de chaque période jusqu'au départ : mois, revenu, trimestres validés.

    Les trimestres d'une année se valident par le revenu (art. R351-9 CSS) ; l'année du
    départ, par les trimestres civils écoulés (borne prudente, comme le diagnostic) ; une
    année de fonction publique, par la durée de services (trimestres entiers)."""
    sortie: list[AnneeReconstituee] = []
    for p in periodes:
        fin = min(p.fin or depart, depart)
        if fin <= p.debut:
            continue
        for annee in range(p.debut.year, fin.year + 1):
            mois = _mois_dans(p.debut, fin, annee)
            if mois == 0:
                continue
            niveau = _niveau(p, annee, jour, bareme, evolution_pct)
            revenu = None if niveau is None else niveau * mois / 12
            if p.regime == "fonctionnaire" or annee == depart.year:
                trimestres = min(4, mois // 3)
            elif revenu is not None:
                trimestres = min(4, int(revenu // _cout_trimestre(annee, bareme)))
            else:
                trimestres = min(4, mois // 3)
            sortie.append(AnneeReconstituee(annee, p.regime, mois, None if revenu is None else round(revenu, 2), trimestres))
    return sortie


def _en_euros_du_bareme(niveau: float, annee: int, bareme: int) -> float:
    if annee >= bareme:
        return niveau
    return niveau * _pass(bareme, bareme) / _pass(annee, bareme)


# --- Les règles qui ne dépendent que des dates ---------------------------------------------


def _trimestre_suivant(jour: date) -> date:
    """Le premier jour du trimestre civil qui suit celui de `jour`."""
    debut_trim = (jour.month - 1) // 3 * 3 + 1
    d = date(jour.year, debut_trim, 1)
    return ajouter_mois(d, 3)


def _trimestres_d_activite(periodes: list[Periode], debut: date, fin: date) -> int:
    """Les trimestres civils entiers d'activité (toute période) entre deux dates."""
    total = 0
    for p in periodes:
        a = max(p.debut, debut)
        b = min(p.fin or fin, fin)
        if b > a:
            total += trimestres_civils_entre(a, b)
    return total


# --- La projection --------------------------------------------------------------------------


def projeter(
    *,
    naissance: date,
    jour: date,
    periodes: list[Periode],
    annee_bareme: int,
    taux: TauxPension | None,
    evolution_pct: float = 0.0,
    enfants: int | None = None,
    naissances_enfants: tuple[date, ...] = (),
    mere: bool = False,
    age_envisage: tuple[int, int] | None = None,
    revenu_net_actuel: float | None = None,
    revenu_brut_actuel: float | None = None,
    trimestres_rachetes: int = 0,
    rachat_taux_et_duree: bool = False,
    age_max: int = P.AGE_TAUX_PLEIN_AUTOMATIQUE[0],
    taux_incapacite_pct: float | None = None,
    points_c2p: float | None = None,
    inaptitude_reconnue: bool | None = None,
    handicap_50_pct: bool | None = None,
    trimestres_cotises_handicap: float | None = None,
    derive_regimes_pct: float | None = None,
) -> ProjectionCarriere | None:
    """La pension estimée à chaque âge de départ comparé, de l'âge légal à `age_max` (67 ans par
    défaut ; voir `P.AGE_MAX_COMPARE`), et au départ envisagé. None : génération hors table,
    aucune période exploitable. Un fonctionnaire en fonction ne se compare pas au-delà de sa
    limite d'âge (`P.FP_LIMITE_AGE_SEDENTAIRE`).

    `trimestres_rachetes` (versement pour la retraite, art. L351-14-1 CSS) : ils comptent dans la
    durée d'assurance (le taux) ; avec `rachat_taux_et_duree`, aussi dans les trimestres du régime
    général (le prorata). Voir `rachat_trimestres`.

    `taux_incapacite_pct`, `points_c2p`, `inaptitude_reconnue` : les hypothèses de liquidation de
    l'activité actuelle (`departs_anticipes`) ; les trimestres du C2P comptent dans la durée et
    dans le régime général, l'incapacité et l'inaptitude ouvrent le taux plein de droit à leur âge
    et après. Un fonctionnaire n'en relève pas (son invalidité a ses règles), la phrase le dit.
    `derive_regimes_pct` : la dérive des régimes (`departs_anticipes.facteur_derive`), sur chaque
    ligne de chaque départ.
    """
    gen = generation_de(naissance)
    periodes = sorted(
        (p for p in periodes if p.regime in REGIMES and p.debut < date(2100, 1, 1)),
        key=lambda p: p.debut,
    )
    if gen is None or not periodes or naissance >= jour:
        return None
    if all(p.revenu_debut is None and p.revenu_fin is None for p in periodes):
        return None
    fp = next((p for p in periodes if p.regime == "fonctionnaire"), None)
    active = fp is not None and fp.categorie == "active"
    age_legal = gen.age_legal
    if active:
        age_legal = (age_legal[0] - P.FP_ANNEES_AVANCE_ACTIVE, age_legal[1])
    date_legal = premier_depart(naissance, *age_legal)
    plus_tot = date(jour.year, jour.month, 1)
    plus_tot = ajouter_mois(plus_tot, 1)
    actuelle = next((p for p in reversed(periodes) if p.fin is None), periodes[-1])
    liquidation = hypotheses_de_liquidation(
        naissance=naissance, age_legal=gen.age_legal,
        statut="fonctionnaire" if fp is not None else actuelle.regime,
        taux_incapacite_pct=taux_incapacite_pct, points_c2p=points_c2p,
        inaptitude_reconnue=inaptitude_reconnue,
        handicap_50_pct=handicap_50_pct, trimestres_cotises_handicap=trimestres_cotises_handicap, jour=jour,
    )
    if derive_regimes_pct is not None and 0 < derive_regimes_pct < 100:
        liquidation = replace(liquidation, hypotheses=liquidation.hypotheses + (phrase_derive(derive_regimes_pct),))
    c2p = liquidation.trimestres_c2p

    # Les majorations pour enfants (durée d'assurance) : la mère seule (la civilité le dit).
    mda_rg = mda_fp = enfants_mda = 0
    if mere:
        n = enfants if enfants is not None else len(naissances_enfants)
        if any(p.regime != "fonctionnaire" for p in periodes):
            enfants_mda = n or 0
            mda_rg = P.MDA_RG_TRIMESTRES_PAR_ENFANT_MERE * enfants_mda
        elif fp is not None:
            mda_fp = P.MDA_FP_TRIMESTRES_PAR_ENFANT_DEPUIS_2004 * sum(
                1 for d in naissances_enfants if d >= date(2004, 1, 1) and d >= fp.debut
            )
    mda = mda_rg + mda_fp

    # Les âges comparés : l'âge légal, chaque année jusqu'à `age_max`, le taux plein par la
    # durée quand il tombe entre deux, et le départ envisagé.
    candidats: dict[date, str] = {}
    candidats[max(date_legal, plus_tot)] = "Âge légal" if date_legal >= plus_tot else "Départ au plus tôt"
    if any(p.regime == "fonctionnaire" and p.fin is None for p in periodes):
        age_max = min(age_max, P.FP_LIMITE_AGE_SEDENTAIRE[0])
    for ans in range(age_legal[0] + 1, max(age_max, P.AGE_TAUX_PLEIN_AUTOMATIQUE[0]) + 1):
        d = premier_depart(naissance, ans, 0)
        if d > date_legal and d >= plus_tot:
            candidats.setdefault(d, f"{ans} ans")
    # Les départs anticipés des hypothèses de liquidation, avant l'âge légal.
    for da in liquidation.departs:
        if plus_tot <= da.date_depart < date_legal:
            candidats.setdefault(da.date_depart, da.libelle)
    ouvert_des = min(date_legal, liquidation.date_la_plus_tot or date_legal)
    envisage = None
    if age_envisage is not None:
        envisage = premier_depart(naissance, *age_envisage)
        if envisage < ouvert_des or envisage < plus_tot:
            envisage = None
        else:
            candidats[envisage] = candidats.get(envisage, "Départ envisagé")

    def calcul(depart: date) -> DepartProjete:
        return _depart(
            depart=depart, naissance=naissance, jour=jour, periodes=periodes, gen=gen,
            age_legal=age_legal, date_legal=date_legal, active=active, bareme=annee_bareme,
            taux=taux, evolution_pct=evolution_pct, enfants=enfants, mda_rg=mda_rg, mda_fp=mda_fp,
            enfants_mda=enfants_mda,
            revenu_net_actuel=revenu_net_actuel, revenu_brut_actuel=revenu_brut_actuel,
            rachetes=max(0, trimestres_rachetes), rachat_duree=rachat_taux_et_duree,
            c2p=c2p,
            taux_plein_de_droit=(
                liquidation.taux_plein_des is not None and depart >= liquidation.taux_plein_des
            ),
            trimestres_handicap=liquidation.trimestres_handicap_au(depart, date_legal),
            derive=facteur_derive(derive_regimes_pct, jour, depart),
        )

    # La date du taux plein par la durée : le premier départ où la durée requise est
    # atteinte, cherchée de trimestre en trimestre entre l'âge légal et 67 ans.
    date_taux_plein = None
    date_67 = premier_depart(naissance, *(P.FP_AGE_ANNULATION_DECOTE["active"] if active else P.AGE_TAUX_PLEIN_AUTOMATIQUE))
    d = max(date_legal, plus_tot)
    while d < date_67:
        if _duree_au(d, periodes, jour, annee_bareme, evolution_pct) + mda + c2p + max(0, trimestres_rachetes) >= gen.trimestres_requis:
            date_taux_plein = d
            break
        d = ajouter_mois(d, 1)
    if date_taux_plein is not None and date_taux_plein not in candidats:
        candidats[date_taux_plein] = "Taux plein"

    dates = sorted(candidats)
    departs = []
    for dd in dates:
        r = calcul(dd)
        libelle = candidats[dd]
        departs.append(DepartProjete(**{**r.__dict__, "libelle": libelle}))
    if envisage is not None:
        principal = dates.index(envisage)
    else:
        principal = next((i for i, x in enumerate(departs) if x.taux_plein), len(departs) - 1)

    annees = reconstituer(periodes, depart=dates[principal], jour=jour, bareme=annee_bareme, evolution_pct=evolution_pct)
    return ProjectionCarriere(
        naissance=naissance, jour=jour, annee_bareme=annee_bareme,
        trimestres_requis=gen.trimestres_requis, date_age_legal=date_legal,
        date_taux_plein=date_taux_plein, departs=tuple(departs), principal=principal,
        annees=tuple(annees), mda_trimestres=mda,
        hypotheses=tuple(_hypotheses(periodes, evolution_pct, mda, mere, annee_bareme)) + liquidation.hypotheses,
        liquidation=liquidation,
    )


def _duree_au(depart: date, periodes, jour, bareme, evolution_pct) -> int:
    """La durée d'assurance tous régimes cotisée au départ : quatre trimestres au plus par
    année civile, tous régimes confondus (hors majorations pour enfants)."""
    par_an: dict[int, int] = {}
    for a in reconstituer(periodes, depart=depart, jour=jour, bareme=bareme, evolution_pct=evolution_pct):
        par_an[a.annee] = par_an.get(a.annee, 0) + a.trimestres
    return sum(min(4, t) for t in par_an.values())


def _depart(
    *, depart: date, naissance: date, jour: date, periodes: list[Periode], gen, age_legal,
    date_legal: date, active: bool, bareme: int, taux: TauxPension | None, evolution_pct: float,
    enfants: int | None, mda_rg: int, mda_fp: int, revenu_net_actuel: float | None,
    revenu_brut_actuel: float | None, rachetes: int = 0, rachat_duree: bool = False,
    c2p: int = 0, taux_plein_de_droit: bool = False, trimestres_handicap: int | None = None,
    derive: float = 1.0, enfants_mda: int = 0,
) -> DepartProjete:
    annees = reconstituer(periodes, depart=depart, jour=jour, bareme=bareme, evolution_pct=evolution_pct)
    requis = gen.trimestres_requis
    cotises = _duree_au(depart, periodes, jour, bareme, evolution_pct)
    mda = mda_rg + mda_fp
    duree = cotises + mda + rachetes + c2p
    age = age_a(naissance, depart)
    age_auto = P.FP_AGE_ANNULATION_DECOTE["active"] if active else P.AGE_TAUX_PLEIN_AUTOMATIQUE
    mois_avant_auto = mois_entre(depart, premier_depart(naissance, *age_auto))
    # Incapacité permanente ou inaptitude : le taux plein de droit, comme à 67 ans.
    if taux_plein_de_droit:
        mois_avant_auto = 0
    manque_age = max(0, math.ceil(mois_avant_auto / 3))
    manque_duree = max(0, requis - duree)
    taux_plein = manque_age == 0 or manque_duree == 0
    decote = 0 if taux_plein else min(manque_age, manque_duree, P.DECOTE_TRIMESTRES_MAX)

    # La surcote : trimestres après l'âge légal ET au-delà de la durée requise.
    legal_atteint = date_d_age(naissance, *age_legal)
    apres_legal = _trimestres_d_activite(periodes, _trimestre_suivant(legal_atteint), depart)
    surcote = min(apres_legal, max(0, duree - requis))
    # La surcote parentale (régime général et alignés) : l'année qui précède l'âge légal.
    surcote_parentale = 0
    if mda_rg and any(p.regime in _ALIGNES for p in periodes):
        an_avant = date_d_age(naissance, age_legal[0] - 1, age_legal[1])
        apres_63 = _trimestres_d_activite(periodes, _trimestre_suivant(an_avant), depart)
        if duree - apres_63 >= requis:
            surcote_parentale = min(
                P.SURCOTE_PARENTALE_TRIMESTRES_MAX,
                _trimestres_d_activite(periodes, _trimestre_suivant(an_avant), _trimestre_suivant(legal_atteint)),
            )

    lignes: list[LigneRegime] = []
    t_base = taux.total_base_pct if taux is not None else None
    t_compl = taux.total_complementaire_pct if taux is not None else None

    def net(montant: float, complementaire_salarie: bool = False) -> float:
        pct = (t_compl if complementaire_salarie else t_base) or 0.0
        return round(montant * (1 - pct / 100), 2)

    formule_base = formule_fp = None
    reversion_max = P.dernier_publie(P.REVERSION_RG_MAXIMUM_ANNUEL, jour.year)

    # 1. La base des régimes alignés (salariés, artisans et commerçants).
    alignees = [a for a in annees if a.regime in _ALIGNES]
    if alignees:
        salaires: dict[int, float] = {}
        trim_rg: dict[int, int] = {}
        for a in alignees:
            if a.revenu is not None:
                salaires[a.annee] = salaires.get(a.annee, 0.0) + a.revenu
            trim_rg[a.annee] = trim_rg.get(a.annee, 0) + a.trimestres
        regime_trim = sum(min(4, t) for t in trim_rg.values()) + mda_rg + (rachetes if rachat_duree else 0) + c2p
        sam = salaire_annuel_moyen(
            salaires, annee_effet=bareme, nombre_annees=P.annees_sam(depart, enfants_mda)
        ) if salaires else None
        pension = calculer_pension(
            sam=None if sam is None else sam.sam,
            trimestres_tous_regimes=duree, trimestres_regime=regime_trim,
            trimestres_requis=requis, mois_avant_age_automatique=mois_avant_auto,
            trimestres_surcote=surcote + surcote_parentale, enfants=enfants,
            trimestres_cotises_regime=regime_trim - mda_rg - (rachetes if rachat_duree else 0) - c2p,
            trimestres_cotises_tous_regimes=cotises,
            annee_bareme=bareme,
            trimestres_handicap=trimestres_handicap,
        )
        if pension is not None and pension.pension_annuelle_brute is not None:
            brut = pension.pension_annuelle_brute
            sans_majoration = brut / (1 + pension.majoration_enfants_pct / 100)
            rev = sans_majoration * P.REVERSION["salarie"].base_pct / 100
            if (enfants or 0) >= P.ENFANTS_POUR_MAJORATION:
                rev *= 1 + P.MAJORATION_ENFANTS_PCT / 100
            if reversion_max is not None:
                rev = min(rev, reversion_max)
            lignes.append(LigneRegime(
                "regime_general", "base", None, None,
                round(pension.taux.taux_pct / P.TAUX_PLEIN_PCT * (1 + pension.surcote_pct / 100), 4),
                pension.majoration_enfants_pct, brut, net(brut), P.REVERSION["salarie"].base_pct,
                round(rev, 2), True,
            ))
            formule_base = {
                "sam": pension.sam, "annees_sam": len(sam.annees_retenues) if sam else 0,
                # Au millième : 50 % x 1,0625 = 53,125 %.
                "taux_pct": round(pension.taux.taux_pct * (1 + pension.surcote_pct / 100), 3),
                "taux_liquidation_pct": pension.taux.taux_pct,
                "surcote_trimestres": pension.trimestres_surcote, "decote_trimestres": pension.taux.trimestres_decote,
                "trimestres_regime": regime_trim, "trimestres_retenus": min(regime_trim, requis),
                "trimestres_requis": requis, "majoration_enfants_pct": pension.majoration_enfants_pct,
                "pension_annuelle": brut,
            }

    # 2. La fonction publique.
    services_mois = sum(a.mois for a in annees if a.regime == "fonctionnaire")
    fp = next((p for p in periodes if p.regime == "fonctionnaire"), None)
    if fp is not None and services_mois and fp.revenu_fin is not None:
        fin_activite = min(fp.fin or depart, depart)
        derniere = (fin_activite.year if fin_activite.month > 1 or fin_activite.day > 1 else fin_activite.year - 1)
        traitement = _niveau(fp, derniere, jour, bareme, evolution_pct) or fp.revenu_fin
        # La majoration de l'art. L12 bis allonge la durée d'assurance, pas les services.
        services = services_mois // 3
        retenus = min(services, requis)
        # La surcote de la fonction publique compte les trimestres de services après
        # l'âge légal, au jour près (art. L14 III) ; la décote, le moins défavorable des
        # deux manques, l'âge d'annulation étant celui de la catégorie.
        apres_legal_fp = max(0, mois_entre(legal_atteint, depart)) // 3 if depart > legal_atteint else 0
        surcote_fp = min(apres_legal_fp, max(0, duree - requis), P.FP_SURCOTE_TRIMESTRES_MAX)
        decote_fp = 0 if taux_plein else min(manque_age, manque_duree, P.FP_DECOTE_TRIMESTRES_MAX)
        coef = 1 - P.FP_DECOTE_PCT_PAR_TRIMESTRE * decote_fp / 100 + P.FP_SURCOTE_PCT_PAR_TRIMESTRE * surcote_fp / 100
        majoration = 0.0
        if (enfants or 0) >= 3:
            majoration = P.FP_MAJORATION_TROIS_ENFANTS_PCT + P.FP_MAJORATION_PAR_ENFANT_AU_DELA_PCT * ((enfants or 0) - 3)
        theorique = traitement * P.FP_TAUX_PLEIN_PCT / 100 * retenus / requis
        brut = round(theorique * coef * (1 + majoration / 100), 2)
        lignes.append(LigneRegime(
            "fonction_publique", "base", None, None, round(coef, 4), majoration, brut, net(brut),
            P.FP_REVERSION_PCT, round(theorique * coef * P.FP_REVERSION_PCT / 100, 2), False,
        ))
        formule_fp = {
            "traitement": round(traitement, 2), "taux_pct": P.FP_TAUX_PLEIN_PCT,
            "services": services, "trimestres_retenus": retenus, "trimestres_requis": requis,
            "coefficient": round(coef, 4), "surcote_trimestres": surcote_fp,
            "decote_trimestres": decote_fp, "majoration_enfants_pct": majoration,
            "pension_annuelle": brut, "categorie": fp.categorie or "sedentaire",
        }
        decote = max(decote, decote_fp)
        surcote = max(surcote, surcote_fp)

    # 2 bis. La RAFP, sur les primes déclarées.
    points_rafp = _points_rafp(periodes, depart, jour, bareme, evolution_pct)
    rafp = pension_rafp(points=points_rafp, jour=jour, age_ans=age[0]) if points_rafp else None
    if rafp is not None and rafp.pension_annuelle_brute is not None:
        lignes.append(LigneRegime(
            "rafp", "complementaire", round(rafp.points, 2), rafp.valeur_point, rafp.coefficient, 0.0,
            rafp.pension_annuelle_brute, net(rafp.pension_annuelle_brute, True),
            P.RAFP_REVERSION_PCT, round(rafp.pension_annuelle_brute * P.RAFP_REVERSION_PCT / 100, 2), False,
        ))

    # 3. Les régimes à points : chaque année, sur le revenu en euros du barème.
    points: dict[str, list[float]] = {}
    for p in periodes:
        fin = min(p.fin or depart, depart)
        for annee in range(p.debut.year, fin.year + 1):
            mois = _mois_dans(p.debut, fin, annee)
            niveau = _niveau(p, annee, jour, bareme, evolution_pct) if mois else None
            if not mois or niveau is None:
                continue
            l26 = _en_euros_du_bareme(niveau, annee, bareme)
            prorata = mois / 12
            regimes_points: list[tuple[str, float | None]] = []
            if p.regime == "salarie":
                regimes_points.append(("agirc_arrco", points_agirc_arrco_par_an(l26, bareme)))
            elif p.regime == "independant":
                regimes_points.append(("rci", points_rci_par_an(l26, bareme)))
            elif p.regime == "profession_liberale":
                regimes_points.append(("cnavpl", points_cnavpl_par_an(l26, bareme)))
                if p.section in P.SECTIONS_LIBERALES:
                    lu = points_section_par_an(p.section, l26, bareme)
                    regimes_points.append((p.section, None if lu is None else lu.points))
            for regime, par_an in regimes_points:
                if par_an is None:
                    continue
                avant, depuis = points.setdefault(regime, [0.0, 0.0])
                if annee < 2012:
                    points[regime][0] = avant + par_an * prorata
                else:
                    points[regime][1] = depuis + par_an * prorata

    coef_aa = coefficient_anticipation_agirc_arrco(manque_duree, mois_avant_auto)
    ordre = ("cnavpl", "agirc_arrco", "rci", "cipav", "carmf", "carpimko", "cavec")
    for regime in ordre:
        if regime not in points:
            continue
        avant, depuis = points[regime]
        if regime == "agirc_arrco":
            coef = coef_aa
        elif regime == "rci":
            coef = 1.0 if taux_plein else coef_aa
        elif regime == "cnavpl":
            coef = 1 - P.CNAVPL_DECOTE_PCT_PAR_TRIMESTRE * decote / 100 + P.CNAVPL_SURCOTE_PCT_PAR_TRIMESTRE * surcote / 100
        else:
            coef = coefficient_section(
                regime, age=age,
                mois_depuis=lambda ans, mois: mois_entre(date_d_age(naissance, ans, mois), depart),
                taux_plein_base=taux_plein, trimestres_manquants=manque_duree,
                mois_avant_67=mois_avant_auto, trimestres_surcote=surcote,
            )
            if coef is None:
                continue
        # L'Agirc-Arrco majore les seuls points acquis depuis 2012 (`parametres`).
        pp = pension_en_points(
            regime=regime, points_acquis=round(avant, 2), points_projetes=depuis,
            jour=jour, coefficient=coef, enfants=enfants,
        )
        if pp is None or pp.pension_annuelle_brute is None:
            continue
        nature = "base" if regime == "cnavpl" else "complementaire"
        if regime == "cnavpl":
            rv_pct, sous_ressources = P.REVERSION["profession_liberale"].base_pct, True
        elif regime in ("agirc_arrco", "rci"):
            rv_pct, sous_ressources = 60.0, regime == "rci"
        else:
            rv_pct, sous_ressources = 60.0, False
        sans_majoration = pp.pension_annuelle_brute - pp.majoration_enfants
        majoration_pct = round(pp.majoration_enfants / sans_majoration * 100, 2) if sans_majoration else 0.0
        lignes.append(LigneRegime(
            regime, nature, pp.points_total, pp.valeur_point, round(coef, 4), majoration_pct,
            pp.pension_annuelle_brute, net(pp.pension_annuelle_brute, regime == "agirc_arrco"),
            rv_pct, round(sans_majoration * rv_pct / 100, 2), sous_ressources,
        ))

    # La dérive des régimes : chaque ligne, réversion comprise.
    if derive != 1.0:
        lignes = [
            replace(
                x, brut_annuel=round(x.brut_annuel * derive, 2), net_annuel=round(x.net_annuel * derive, 2),
                reversion_brute_annuelle=round(x.reversion_brute_annuelle * derive, 2),
            )
            for x in lignes
        ]
    base_brute = round(sum(x.brut_annuel for x in lignes if x.nature == "base"), 2)
    compl_brute = round(sum(x.brut_annuel for x in lignes if x.nature == "complementaire"), 2)
    brut = round(base_brute + compl_brute, 2)
    net_total = round(sum(x.net_annuel for x in lignes), 2)

    # Le dernier revenu : celui d'aujourd'hui porté par l'évolution jusqu'à l'année du départ.
    facteur = (1 + evolution_pct / 100) ** max(0, (depart.year if depart.month > 1 else depart.year - 1) - jour.year)
    dernier_net = None if revenu_net_actuel is None else round(revenu_net_actuel * facteur, 2)
    dernier_brut = None if revenu_brut_actuel is None else round(revenu_brut_actuel * facteur, 2)
    remplacement = None
    if dernier_net:
        remplacement = round(net_total / dernier_net * 100, 1)
    elif dernier_brut:
        remplacement = round(brut / dernier_brut * 100, 1)

    return DepartProjete(
        libelle="", date_depart=depart, age=age, trimestres=duree, trimestres_cotises=cotises,
        trimestres_requis=requis, taux_plein=taux_plein, decote_trimestres=decote,
        surcote_trimestres=surcote + surcote_parentale, lignes=tuple(lignes),
        base_brute=base_brute, complementaire_brute=compl_brute, brut_annuel=brut,
        net_annuel=net_total, dernier_revenu_brut=dernier_brut, dernier_revenu_net=dernier_net,
        taux_remplacement_pct=remplacement, formule_base=formule_base,
        formule_fonction_publique=formule_fp,
    )


def _points_rafp(periodes, depart: date, jour: date, bareme: int, evolution_pct: float) -> float | None:
    """Les points RAFP acquis au départ sur les primes déclarées, ou None sans primes.

    Chaque année de fonction publique depuis 2005 : primes = traitement de l'année x le
    rapport primes / traitement d'aujourd'hui, bornées à 20 % du traitement (décret
    n° 2004-569, art. 2), cotisation de 10 % (art. 3), divisée par la valeur d'acquisition
    du barème chargé (art. 5), au prorata des mois ; en euros du barème, comme les autres
    régimes à points."""
    lu = valeur_point(P.RAFP_VALEURS_ACQUISITION, date(bareme, 12, 31))
    total, compte = 0.0, False
    for p in periodes:
        if p.regime != "fonctionnaire" or not p.primes_annuelles or not p.revenu_fin or lu is None:
            continue
        compte = True
        part = min(p.primes_annuelles / p.revenu_fin, P.RAFP_PLAFOND_PRIMES_PCT_TRAITEMENT / 100)
        fin = min(p.fin or depart, depart)
        for annee in range(max(p.debut.year, P.RAFP_ANNEE_DEBUT), fin.year + 1):
            mois = _mois_dans(p.debut, fin, annee)
            niveau = _niveau(p, annee, jour, bareme, evolution_pct) if mois else None
            if not mois or niveau is None:
                continue
            assiette = _en_euros_du_bareme(niveau, annee, bareme) * part
            total += assiette * P.RAFP_TAUX_COTISATION_PCT / 100 / lu[1] * mois / 12
    return round(total, 2) if compte else None


def _hypotheses(periodes, evolution_pct: float, mda: int, mere: bool, bareme: int) -> list[str]:
    h = [
        "Carrière reconstituée sans relevé, de ce que le dossier déclare (début d'activité, "
        "statuts successifs, revenus) : une estimation, que le relevé de carrière remplace "
        "dès qu'il est déposé.",
        f"Trimestres : {P.SOURCE_VALIDATION_TRIMESTRES} ; l'année du départ, les trimestres "
        "civils écoulés ; une année de fonction publique, sa durée de services.",
        "Revenus passés : entre le revenu de début et celui de la fin de chaque période, une "
        "progression régulière ; un seul des deux connu, le même rang par rapport au plafond "
        "de la sécurité sociale.",
        (
            f"Revenus à venir : ceux d'aujourd'hui, en hausse de {evolution_pct:.1f} % par an "
            "hors inflation".replace(".", ",")
            if evolution_pct else "Revenus à venir : ceux d'aujourd'hui, en euros constants"
        ) + f", jusqu'au départ ; montants en euros {bareme}.",
        f"Points des années passées : règles d'acquisition {bareme}, sur le revenu de l'année "
        "ramené en euros d'aujourd'hui par le plafond de la sécurité sociale.",
    ]
    if any(p.regime == "fonctionnaire" for p in periodes):
        primes = any(p.regime == "fonctionnaire" and p.primes_annuelles for p in periodes)
        h.append(f"Fonction publique : {P.SOURCE_FONCTION_PUBLIQUE} ; traitement des six derniers mois "
                 "estimé au traitement indiciaire d'aujourd'hui porté par l'évolution"
                 + (
                     " ; retraite additionnelle (RAFP) sur les primes déclarées, dans le même "
                     f"rapport au traitement chaque année depuis 2005 : {P.SOURCE_RAFP_ACQUISITION} ; "
                     "sous " + f"{P.RAFP_POINTS_MIN_RENTE:,}".replace(",", " ") + " points, elle se verse en un capital, non compté."
                     if primes
                     else " ; primes non déclarées : retraite additionnelle (RAFP) non comptée."
                 ))
    if any(p.section in ("carmf", "carpimko") for p in periodes):
        h.append("Allocation supplémentaire vieillesse (ASV) des praticiens conventionnés : non "
                 "comptée, elle se lit sur le relevé de la caisse.")
    if mda:
        h.append(f"Majorations de durée pour enfants : {mda} trimestres ({P.SOURCE_MDA}).")
    elif not mere:
        h.append("Majorations de durée pour enfants : comptées pour la mère seule.")
    return h


def projeter_simulateur(v: dict, *, naissance: date, jour: date) -> ProjectionCarriere | None:
    """Le simulateur sans relevé : ses champs plats (activité actuelle, une activité antérieure) en
    périodes, puis `projeter`. `v` : les valeurs du formulaire, déjà typées (None pour un champ
    vide).
    """
    from calculateurs_charlie.retraite.diagnostic import _territoire, annee_de_bareme
    from calculateurs_charlie.retraite.prelevements import taux_sur_pension

    statut = v.get("statut") or "salarie"
    if v.get("annee_debut_activite") is None:
        return None
    debut = date(int(v["annee_debut_activite"]), int(v.get("mois_debut_activite") or 1), 1)
    actuel = v.get("traitement_indiciaire_annuel") if statut == "fonctionnaire" else v.get("revenu_brut_annuel")
    periodes = [Periode(
        statut, debut, None, v.get("revenu_debut_activite"), actuel,
        section=v.get("section_liberale") if statut == "profession_liberale" else None,
        categorie=(v.get("categorie_fonction_publique") or "sedentaire") if statut == "fonctionnaire" else None,
        primes_annuelles=v.get("primes_annuelles") if statut == "fonctionnaire" else None,
    )]
    if v.get("statut_anterieur") and v.get("annee_debut_anterieure") is not None:
        fin = v.get("annee_fin_anterieure")
        periodes.append(Periode(
            v["statut_anterieur"], date(int(v["annee_debut_anterieure"]), 1, 1),
            date(int(fin) + 1, 1, 1) if fin is not None else debut,
            v.get("revenu_debut_anterieur"), v.get("revenu_fin_anterieur"),
            section=v.get("section_anterieure"),
        ))
    bareme = annee_de_bareme(jour)
    taux = taux_sur_pension(
        rfr=v.get("revenu_fiscal_reference"), nombre_parts=v.get("nombre_parts"),
        annee=jour.year, territoire=_territoire(v.get("domicile")),
    )
    age = v.get("age_depart_envisage")
    return projeter(
        naissance=naissance, jour=jour, periodes=periodes, annee_bareme=bareme, taux=taux,
        evolution_pct=float(v.get("evolution_revenu_pct") or 0.0), enfants=v.get("enfants_eleves"),
        mere=bool(v.get("mere")),
        age_envisage=None if age is None else (int(age), int(v.get("mois_depart_envisage") or 0)),
        revenu_net_actuel=v.get("revenu_net_annuel"), revenu_brut_actuel=actuel,
        taux_incapacite_pct=v.get("taux_incapacite_pct"), points_c2p=v.get("points_c2p"),
        inaptitude_reconnue=v.get("inaptitude_reconnue"),
        handicap_50_pct=v.get("handicap_50_pct"), trimestres_cotises_handicap=v.get("trimestres_cotises_handicap"),
    )


def points_acquis_a_date(
    periodes: list[Periode], *, jour: date, bareme: int, evolution_pct: float = 0.0
) -> dict[str, float]:
    """Les points des régimes complémentaires ACQUIS au jour donné. Mêmes règles que `projeter` :
    chaque année passée de la carrière déclarée, sur le revenu de l'année ramené en euros du
    barème, l'année en cours au prorata des mois écoulés. {régime : points}."""
    points: dict[str, float] = {}
    for p in sorted((p for p in periodes if p.regime in REGIMES), key=lambda p: p.debut):
        fin = min(p.fin or jour, jour)
        if fin <= p.debut:
            continue
        for annee in range(p.debut.year, fin.year + 1):
            mois = _mois_dans(p.debut, fin, annee)
            niveau = _niveau(p, annee, jour, bareme, evolution_pct) if mois else None
            if not mois or niveau is None:
                continue
            l26 = _en_euros_du_bareme(niveau, annee, bareme)
            par_regime: list[tuple[str, float | None]] = []
            if p.regime == "salarie":
                par_regime.append(("agirc_arrco", points_agirc_arrco_par_an(l26, bareme)))
            elif p.regime == "independant":
                par_regime.append(("rci", points_rci_par_an(l26, bareme)))
            elif p.regime == "profession_liberale":
                par_regime.append(("cnavpl", points_cnavpl_par_an(l26, bareme)))
                if p.section in P.SECTIONS_LIBERALES:
                    lu = points_section_par_an(p.section, l26, bareme)
                    par_regime.append((p.section, None if lu is None else lu.points))
            for regime, par_an in par_regime:
                if par_an is not None:
                    points[regime] = points.get(regime, 0.0) + par_an * mois / 12
    return {r: round(v, 2) for r, v in points.items()}
