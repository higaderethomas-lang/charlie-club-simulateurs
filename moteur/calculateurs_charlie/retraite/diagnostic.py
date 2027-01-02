"""LE DIAGNOSTIC RETRAITE : de la date de naissance et du relevé de carrière à la pension nette, à
plusieurs âges de départ, et l'épargne qui comble l'écart.

Il compose les briques du paquet : `dates` (âges et premiers départs), `regime_general` (base des
salariés et des indépendants alignés), `complementaires` (Agirc-Arrco, RCI, CNAVPL ; Ircantec et
RAFP sur les points du relevé), `prelevements` (CSG, CRDS, CASA d'une pension) et `parametres`
(les barèmes sourcés, par génération et par millésime).

CE QU'IL NE FAIT JAMAIS : inventer un chiffre. Chaque donnée absente rend sa part du résultat
absente, et la raison s'écrit dans `manques` :
- sans SAM ni salaires, la pension de base n'a pas de montant : elle a une BORNE VRAIE (le SAM au
  plafond, `pension_maximale`) ;
- sans points au relevé, la complémentaire n'a pas de montant ;
- sans revenu fiscal de référence, le net est la borne basse (taux normal de CSG) ;
- sans revenu actuel, ni taux de remplacement ni écart ni besoin d'épargne.

LES TRIMESTRES FUTURS SONT UNE BORNE BASSE : une activité continue jusqu'au départ, quatre
trimestres par année civile, et l'année du départ les trimestres civils écoulés. Un salaire
au-dessus de 600 heures de SMIC par an en valide davantage l'année du départ.

LES MONTANTS SONT EN EUROS DU BARÈME CHARGÉ (coefficients, PASS, valeurs de point de l'année de
calcul) : le pouvoir d'achat d'aujourd'hui, sans hypothèse d'inflation ni de revalorisation
future, comme le simulateur officiel.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date

from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.carriere_longue import ResultatCarriereLongue, carriere_longue
from calculateurs_charlie.retraite.departs_anticipes import (
    HypothesesLiquidation,
    facteur_derive,
    hypotheses_de_liquidation,
    phrase_derive,
)
from calculateurs_charlie.retraite.complementaires import (
    PensionAdditionnelle,
    PensionPoints,
    coefficient_anticipation_agirc_arrco,
    coefficient_ircantec,
    coefficient_section,
    pension_ircantec,
    pension_rafp,
    pension_en_points,
    points_agirc_arrco_par_an,
    points_cnavpl_par_an,
    points_rci_par_an,
    points_section_par_an,
)
from calculateurs_charlie.retraite.releve import DureesCarriereLongue
from calculateurs_charlie.retraite.dates import (
    ajouter_mois,
    age_a,
    age_en_mots,
    date_d_age,
    mois_entre,
    premier_depart,
    premier_du_mois_suivant,
    trimestres_civils_entre,
)
from calculateurs_charlie.retraite.prelevements import TauxPension, taux_sur_pension
from calculateurs_charlie.retraite.regime_general import (
    PensionRegimeGeneral,
    ResultatSam,
    calculer_pension,
    generation_de,
    salaire_annuel_moyen,
)
from calculateurs_charlie.retraite.bareme_sam import COEFFICIENTS_SALAIRES, PASS_ANNUEL

STATUTS = ("salarie", "independant", "profession_liberale")

LIBELLES_STATUT = {
    "salarie": "salarié du privé (régime général et Agirc-Arrco)",
    "independant": "artisan ou commerçant (régime général des indépendants et RCI)",
    "profession_liberale": "profession libérale réglementée (CNAVPL)",
}


@dataclass(frozen=True)
class Scenario:
    libelle: str
    date_depart: date
    age: tuple[int, int]
    trimestres_tous_regimes: int
    trimestres_regime: int
    trimestres_surcote: int
    base: PensionRegimeGeneral | None
    base_points: PensionPoints | None
    complementaire: PensionPoints | None
    base_brute: float | None
    base_borne: float | None  # la borne vraie quand la base n'a pas de montant
    complementaire_brute: float | None
    brut_annuel: float | None
    net_annuel: float | None
    taux_plein: bool
    decote_trimestres: int
    taux_remplacement_pct: float | None
    ecart_annuel: float | None
    # Le salaire annuel moyen de CE départ (les années à venir comprises), ou None.
    sam: float | None = None
    # La seconde complémentaire d'une section libérale (l'ASV de la CARMF, de la
    # CARPIMKO), comptée dans `complementaire_brute`.
    complementaire_2: PensionPoints | None = None
    # Une part des points à venir n'est pas comptée (règle proportionnelle non publiée,
    # coefficient inconnu pour ce départ) : la complémentaire est une borne basse.
    complementaire_borne_basse: bool = False
    # La borne de la base posée SANS les trimestres : taux plein, carrière complète, salaire au
    # plafond, surcote de chaque trimestre possible après l'âge légal.
    base_borne_sans_trimestres: bool = False
    # L'IRCANTEC ET LA RAFP DES POINTS DU RELEVÉ : comptées dans `complementaire_brute` quand
    # elles se versent en rente ; sous leur seuil, un capital unique, hors de la pension
    # annuelle (`en_capital`).
    ircantec: PensionAdditionnelle | None = None
    rafp: PensionAdditionnelle | None = None

    @property
    def net_mensuel(self) -> float | None:
        return None if self.net_annuel is None else round(self.net_annuel / 12, 2)

    @property
    def brut_mensuel(self) -> float | None:
        return None if self.brut_annuel is None else round(self.brut_annuel / 12, 2)


@dataclass(frozen=True)
class Reversion:
    base_annuelle: float | None
    base_taux_pct: float
    complementaire_annuelle: float | None
    complementaire_taux_pct: float
    conditions: tuple[str, ...]
    plafond_ressources_annuel: float | None
    ressources_conjoint: float | None
    base_reduite_par_plafond: bool


@dataclass(frozen=True)
class BesoinEpargne:
    ecart_annuel: float
    annees_a_couvrir: int
    rendement_pct: float
    capital_au_depart: float
    mois_d_epargne: int
    effort_mensuel: float | None


@dataclass(frozen=True)
class ResultatDiagnostic:
    statut: str
    naissance: date
    jour: date
    age_aujourd_hui: tuple[int, int]
    generation: P.Generation
    date_age_legal: date
    date_taux_plein_automatique: date
    date_duree_atteinte: date | None
    trimestres_acquis: int | None
    annee_trimestres: int | None
    trimestres_requis_releve: int | None
    activite_jusqu_au_depart: bool
    sam: float | None
    sam_origine: str | None  # "declare" | "salaires" | "estime"
    detail_sam: ResultatSam | None
    revenu_brut_annuel: float | None
    revenu_net_annuel: float | None
    scenarios: tuple[Scenario, ...]
    principal: int
    taux_csg: TauxPension | None
    annee_bareme: int
    reversion: Reversion | None
    besoin: BesoinEpargne | None
    pension_estimee_releve: float | None
    age_horizon: int = P.AGE_HORIZON_DEFAUT
    # LA BASE DE PROJECTION DES ANNÉES À VENIR : le revenu brut d'aujourd'hui (« revenu »),
    # sinon le dernier salaire plein du relevé revalorisé en euros du barème (« releve »), ou ce
    # salaire porté au plafond de la sécurité sociale (« releve_plafonne » : la part au-delà du
    # plafond n'est pas connue, les points de tranche 2 non plus, la complémentaire est une
    # borne basse).
    revenu_projection: float | None = None
    origine_projection: str | None = None
    annee_projection: int | None = None
    salaires_a_confirmer: tuple[int, ...] = field(default=())
    carriere_longue: ResultatCarriereLongue | None = None
    section: str | None = None
    manques: tuple[str, ...] = field(default=())
    # Les saisies qui ne se chiffrent pas (un départ hors table, par exemple).
    alertes: tuple[str, ...] = field(default=())
    non_couvert: tuple[str, ...] = field(default=())
    precisions: tuple[str, ...] = field(default=())
    # LES HYPOTHÈSES DE LIQUIDATION : incapacité permanente, C2P, inaptitude au travail ; ce que
    # le calcul en retient, ou l'hypothèse écrite quand rien n'est saisi (`departs_anticipes`).
    liquidation: HypothesesLiquidation | None = None

    @property
    def hypotheses_liquidation(self) -> tuple[str, ...]:
        return () if self.liquidation is None else self.liquidation.hypotheses

    @property
    def scenario_principal(self) -> Scenario:
        return self.scenarios[self.principal]


def annee_de_bareme(jour: date) -> int:
    """L'année des barèmes du calcul : celle du jour si ses coefficients sont chargés,
    sinon la plus récente chargée qui la précède (jamais une extrapolation)."""
    connues = sorted(a for a in COEFFICIENTS_SALAIRES if a in PASS_ANNUEL)
    avant = [a for a in connues if a <= jour.year]
    return max(avant) if avant else connues[0]


def _facteur_rente(rendement_pct: float, annees: int) -> float:
    """La valeur au départ d'un euro par an versé en début d'année pendant `annees`."""
    r = rendement_pct / 100
    if annees <= 0:
        return 0.0
    if r == 0:
        return float(annees)
    return (1 - (1 + r) ** -annees) / r * (1 + r)


def _facteur_epargne(rendement_pct: float, mois: int) -> float:
    """La valeur acquise d'un euro par mois versé en début de mois pendant `mois`, au taux
    mensuel équivalent (convention de `boite_a_outils.epargne`)."""
    if mois <= 0:
        return 0.0
    i = (1 + rendement_pct / 100) ** (1 / 12) - 1
    if i == 0:
        return float(mois)
    return ((1 + i) ** mois - 1) / i * (1 + i)


def besoin_d_epargne(
    *,
    ecart_annuel: float,
    age_depart: tuple[int, int],
    age_horizon: int,
    rendement_pct: float,
    mois_d_epargne: int,
) -> BesoinEpargne | None:
    """Le capital qui sert l'écart du départ à l'âge horizon, et l'effort mensuel qui le
    constitue d'ici au départ. Une formule fermée, aucune fiscalité supposée."""
    if ecart_annuel <= 0:
        return None
    annees = age_horizon - age_depart[0] - (1 if age_depart[1] else 0)
    if annees <= 0:
        return None
    capital = ecart_annuel * _facteur_rente(rendement_pct, annees)
    facteur = _facteur_epargne(rendement_pct, mois_d_epargne)
    return BesoinEpargne(
        ecart_annuel=round(ecart_annuel, 2),
        annees_a_couvrir=annees,
        rendement_pct=rendement_pct,
        capital_au_depart=round(capital, 2),
        mois_d_epargne=max(mois_d_epargne, 0),
        effort_mensuel=round(capital / facteur, 2) if facteur > 0 else None,
    )


def _base_de_projection(
    revenu_brut: float | None,
    salaires: dict[int, float] | None,
    trimestres_par_annee: dict[int, int] | None,
    annee_trimestres: int | None,
    annee_bareme: int,
) -> tuple[float | None, str | None, int | None]:
    """Le revenu annuel qui projette les années à venir : (montant, origine, année lue).

    Le revenu brut d'aujourd'hui d'abord (le bulletin). Sinon le dernier salaire du
    relevé, d'une année PLEINE (quatre trimestres) quand les trimestres se lisent, et
    récente (au plus un an avant la fin du relevé) : un salaire d'il y a dix ans ne dit
    rien d'aujourd'hui. Il est revalorisé en euros du barème par le coefficient de son
    année (les années à venir sont en euros constants, comme le reste). Porté au plafond
    de la sécurité sociale, il ne dit pas la part au-delà : origine « releve_plafonne »."""
    if revenu_brut is not None and revenu_brut > 0:
        return revenu_brut, "revenu", None
    if not salaires:
        return None, None, None
    candidates = sorted(
        (a for a, v in salaires.items() if v and v > 0 and a < annee_bareme), reverse=True
    )
    if trimestres_par_annee:
        pleines = [a for a in candidates if trimestres_par_annee.get(a) == 4]
        candidates = pleines or candidates
    if not candidates:
        return None, None, None
    annee = candidates[0]
    fin = annee_trimestres if annee_trimestres is not None else annee_bareme - 1
    coefficient = COEFFICIENTS_SALAIRES.get(annee_bareme, {}).get(annee)
    if annee < fin - 1 or coefficient is None:
        return None, None, None
    salaire = salaires[annee]
    plafond = PASS_ANNUEL.get(annee)
    origine = "releve_plafonne" if plafond is not None and salaire >= plafond - 1 else "releve"
    return round(salaire * coefficient, 2), origine, annee


def _points_fr(n: float) -> str:
    """« 5 125 » : un nombre de points, entier, l'espace fine des milliers."""
    return f"{round(n):,}".replace(",", " ")


def _territoire(domicile: str | None) -> str:
    return P.TERRITOIRE_CSG.get(domicile or "", "metropole")


def diagnostiquer(
    *,
    naissance: date,
    jour: date,
    statut: str | None = "salarie",
    trimestres_acquis: int | None = None,
    annee_trimestres: int | None = None,
    trimestres_regime: int | None = None,
    trimestres_cotises: int | None = None,
    trimestres_requis_releve: int | None = None,
    activite_jusqu_au_depart: bool = True,
    sam: float | None = None,
    salaires: dict[int, float] | None = None,
    salaires_a_confirmer: tuple[int, ...] = (),
    trimestres_par_annee: dict[int, int] | None = None,
    estimer_sam_par_revenu: bool = False,
    revenu_brut_annuel: float | None = None,
    revenu_net_annuel: float | None = None,
    points_agirc_arrco: float | None = None,
    points_rci: float | None = None,
    points_cnavpl: float | None = None,
    section: str | None = None,
    points_section: float | None = None,
    points_section_asv: float | None = None,
    points_ircantec: float | None = None,
    points_rafp: float | None = None,
    durees_carriere_longue: DureesCarriereLongue | None = None,
    enfants: int | None = None,
    age_depart_envisage: int | None = None,
    mois_depart_envisage: int = 0,
    rfr: float | None = None,
    nombre_parts: float | None = None,
    domicile: str | None = None,
    pension_estimee_releve: float | None = None,
    ressources_conjoint: float | None = None,
    age_horizon: int = P.AGE_HORIZON_DEFAUT,
    rendement_pct: float = 0.0,
    ages_entiers: bool = False,
    taux_incapacite_pct: float | None = None,
    points_c2p: float | None = None,
    inaptitude_reconnue: bool | None = None,
    handicap_50_pct: bool | None = None,
    trimestres_cotises_handicap: float | None = None,
    derive_regimes_pct: float | None = None,
) -> ResultatDiagnostic | None:
    """Le diagnostic, ou None : génération hors table, statut hors liste, ou naissance
    future. Toute autre donnée absente se dit dans `manques`.

    `taux_incapacite_pct`, `points_c2p`, `inaptitude_reconnue` : les hypothèses de liquidation
    (`departs_anticipes`) ; chacune ajoute son départ anticipé, les points du C2P majorent la
    durée, l'incapacité et l'inaptitude ouvrent le taux plein de droit à leur âge et après.
    `handicap_50_pct`, `trimestres_cotises_handicap` : le départ de 55 à 59 ans et le taux plein
    à 62 ans. `derive_regimes_pct` : la dérive des régimes (`facteur_derive`)."""
    statut = statut or "salarie"
    if statut not in STATUTS or naissance >= jour:
        return None
    gen = generation_de(naissance)
    if gen is None:
        return None
    annee_bareme = annee_de_bareme(jour)
    manques: list[str] = []
    alertes: list[str] = []
    precisions: list[str] = []
    non_couvert: list[str] = list(P.NON_COUVERT_COMMUN)
    non_couvert.extend(P.NON_COUVERT_PAR_STATUT.get(statut, ()))
    if section not in P.SECTIONS_LIBERALES or statut != "profession_liberale":
        section = None

    date_legal = premier_depart(naissance, *gen.age_legal)
    date_auto = premier_depart(naissance, *P.AGE_TAUX_PLEIN_AUTOMATIQUE)
    liquidation = hypotheses_de_liquidation(
        naissance=naissance, age_legal=gen.age_legal, statut=statut,
        taux_incapacite_pct=taux_incapacite_pct, points_c2p=points_c2p,
        inaptitude_reconnue=inaptitude_reconnue,
        handicap_50_pct=handicap_50_pct, trimestres_cotises_handicap=trimestres_cotises_handicap, jour=jour,
    )
    derive = derive_regimes_pct if derive_regimes_pct is not None and 0 < derive_regimes_pct < 100 else None
    if derive is not None:
        liquidation = replace(liquidation, hypotheses=liquidation.hypotheses + (phrase_derive(derive),))
    # Les trimestres du C2P majorent la durée tous régimes et celle du régime ; les
    # trimestres du relevé, eux, restent ceux du relevé au résultat.
    trimestres_releve = trimestres_acquis
    if liquidation.trimestres_c2p and trimestres_acquis is not None:
        trimestres_acquis += liquidation.trimestres_c2p
        if trimestres_regime is not None:
            trimestres_regime += liquidation.trimestres_c2p
    debut_projection = None
    if annee_trimestres is None and trimestres_acquis is not None:
        annee_trimestres = jour.year - 1
    if annee_trimestres is not None:
        debut_projection = date(annee_trimestres + 1, 1, 1)
    # Un relevé plus ancien que l'an dernier : les années qui le suivent, déjà écoulées, comptent
    # aussi en activité continue (en janvier, aucun relevé ne porte encore l'année qui vient de finir).
    if debut_projection is not None and debut_projection.year > jour.year:
        debut_projection = date(jour.year, 1, 1)
    if debut_projection is not None and debut_projection.year < jour.year and activite_jusqu_au_depart:
        ecoulees = range(debut_projection.year, jour.year)
        precisions.append(
            f"Le relevé s'arrête à la fin de {debut_projection.year - 1} : "
            + (f"l'année {ecoulees[0]} est supposée travaillée" if len(ecoulees) == 1
               else f"les années {ecoulees[0]} à {ecoulees[-1]} sont supposées travaillées")
            + " en entier, au revenu d'aujourd'hui."
        )

    if trimestres_acquis is None:
        manques.append(
            "les trimestres acquis (relevé de carrière) : la décote, le prorata et la date "
            "du taux plein par la durée ne se calculent pas, la pension de base n'a qu'une "
            "borne haute"
        )
    regime_acquis = trimestres_regime if trimestres_regime is not None else trimestres_acquis

    def projetes(acquis: int | None, depart: date) -> int | None:
        if acquis is None:
            return None
        if not activite_jusqu_au_depart or debut_projection is None:
            return acquis
        return acquis + trimestres_civils_entre(debut_projection, depart)

    # La date où la durée requise est atteinte, en activité continue.
    date_duree: date | None = None
    if trimestres_acquis is not None:
        if trimestres_acquis >= gen.trimestres_requis:
            date_duree = debut_projection or jour
        elif activite_jusqu_au_depart and debut_projection is not None:
            manquants = gen.trimestres_requis - trimestres_acquis
            date_duree = ajouter_mois(debut_projection, 3 * manquants)
    # La surcote déjà acquise.
    date_duree_surcote = date_duree
    if (
        trimestres_acquis is not None and trimestres_acquis > gen.trimestres_requis
        and activite_jusqu_au_depart and debut_projection is not None
    ):
        date_duree_surcote = ajouter_mois(
            debut_projection, -3 * (trimestres_acquis - gen.trimestres_requis)
        )

    # Le SAM : déclaré, sinon des salaires, sinon estimé sur demande.
    sam_origine: str | None = None
    detail_sam: ResultatSam | None = None
    if sam is not None and sam > 0:
        sam_origine = "declare"
    elif salaires:
        detail_sam = salaire_annuel_moyen(salaires, annee_effet=annee_bareme)
        if detail_sam is not None:
            sam, sam_origine = detail_sam.sam, "salaires"
    elif estimer_sam_par_revenu and revenu_brut_annuel is not None and revenu_brut_annuel > 0:
        sam = min(revenu_brut_annuel, PASS_ANNUEL[annee_bareme])
        sam_origine = "estime"
    if sam_origine is None:
        sam = None
        if statut != "profession_liberale":
            manques.append(
                "le salaire annuel moyen des 25 meilleures années (ou les salaires du "
                "relevé de carrière) : la pension de base est donnée par sa borne haute"
            )

    # `salaires_a_confirmer` dit le niveau de preuve des salaires.

    revenu_projection, origine_projection, annee_projection = _base_de_projection(
        revenu_brut_annuel, salaires, trimestres_par_annee, annee_trimestres, annee_bareme
    )

    taux_csg = taux_sur_pension(
        rfr=rfr, nombre_parts=nombre_parts, annee=jour.year, territoire=_territoire(domicile)
    )
    if taux_csg is not None and not taux_csg.rfr_connu:
        manques.append(
            "le revenu fiscal de référence et le nombre de parts : la CSG est prise au taux "
            "normal, le net est une borne basse"
        )

    # La carrière longue, quand le relevé porte les trimestres de chaque année.
    cl = carriere_longue(
        naissance=naissance, jour=jour, durees=durees_carriere_longue,
        trimestres_requis=gen.trimestres_requis, date_age_legal=date_legal,
        debut_projection=debut_projection, activite=activite_jusqu_au_depart,
    )
    if durees_carriere_longue is None and date_legal > jour:
        non_couvert.insert(0, P.NON_COUVERT_CARRIERE_LONGUE)
    date_cl = cl.date_depart if cl is not None and cl.ouverte else None

    # Les dates de départ à comparer, dans l'ordre du calendrier, sans doublon.
    candidates: list[tuple[str, date]] = [("Âge légal", date_legal)]
    if date_cl is not None:
        candidates.insert(0, ("Carrière longue", date_cl))
    # Les départs anticipés des hypothèses de liquidation, avant l'âge légal.
    for da in liquidation.departs:
        if da.date_depart < date_legal:
            candidates.append((da.libelle, da.date_depart))
    anticipations = [d for d in (date_cl, liquidation.date_la_plus_tot) if d is not None]
    date_anticipee = min(anticipations) if anticipations else None
    if date_duree is not None:
        taux_plein_duree = premier_du_mois_suivant(max(date_duree, date_legal))
        if date_legal < taux_plein_duree < date_auto:
            candidates.append(("Taux plein par la durée", taux_plein_duree))
    candidates.append(("Taux plein automatique", date_auto))
    # Chaque âge entier de l'âge légal à 69 ans, sur demande (`ages_entiers`) ; sinon les seuls
    # repères.
    for ans in range(gen.age_legal[0] + 1, P.AGE_MAX_COMPARE + 1) if ages_entiers else ():
        d_ans = premier_depart(naissance, ans, 0)
        if date_legal < d_ans and d_ans != date_auto:
            candidates.append((f"{ans} ans", d_ans))
    # Toute date passée est ramenée au premier départ possible, le premier du mois qui suit le
    # jour : « Départ au plus tôt ».
    plus_tot = premier_du_mois_suivant(jour)
    candidates = [
        ("Départ au plus tôt", plus_tot) if d < plus_tot else (libelle, d)
        for libelle, d in candidates
    ]
    envisage: date | None = None
    if age_depart_envisage is not None:
        envisage = premier_depart(naissance, age_depart_envisage, mois_depart_envisage or 0)
        if date_legal <= envisage < plus_tot:
            alertes.append(
                f"Le départ envisagé à {age_en_mots(age_depart_envisage, mois_depart_envisage or 0)} "
                "est passé : il est chiffré au départ le plus tôt."
            )
            envisage = plus_tot
        if envisage < date_legal and date_anticipee is not None and envisage >= date_anticipee:
            candidates.append(("Départ envisagé", envisage))
        elif envisage < date_legal:
            alertes.append(
                f"Départ à {age_en_mots(age_depart_envisage, mois_depart_envisage or 0)} "
                "avant l'âge légal : non chiffré."
            )
            envisage = None
        else:
            candidates.append(("Départ envisagé", envisage))
    vus: dict[date, str] = {}
    for libelle, d in candidates:
        if d in vus:
            if libelle == "Départ envisagé":
                vus[d] = f"{vus[d]} (départ envisagé)"
            continue
        vus[d] = libelle
    dates_triees = sorted(vus)

    scenarios: list[Scenario] = []
    for d in dates_triees:
        scenarios.append(
            _scenario(
                libelle=vus[d], depart=d, naissance=naissance, jour=jour, gen=gen,
                statut=statut, date_legal=date_legal, date_auto=date_auto,
                total=projetes(trimestres_acquis, d), regime=projetes(regime_acquis, d),
                cotises=projetes(trimestres_cotises, d), date_duree=date_duree_surcote,
                activite=activite_jusqu_au_depart, sam=sam, salaires=salaires,
                sam_origine=sam_origine, revenu_brut=revenu_brut_annuel,
                revenu_projection=revenu_projection,
                revenu_net=revenu_net_annuel, points_aa=points_agirc_arrco,
                points_rci=points_rci, points_cnavpl=points_cnavpl, enfants=enfants,
                taux_csg=taux_csg, annee_bareme=annee_bareme,
                debut_projection=debut_projection,
                anticipe=date_cl is not None and date_cl <= d < date_legal,
                taux_plein_de_droit=(
                    liquidation.taux_plein_des is not None and d >= liquidation.taux_plein_des
                ),
                section=section, points_section=points_section,
                points_section_asv=points_section_asv,
                points_ircantec=points_ircantec, points_rafp=points_rafp,
                trimestres_handicap=liquidation.trimestres_handicap_au(d, date_legal),
                derive=facteur_derive(derive, jour, d),
            )
        )

    if date_duree_surcote != date_duree and date_legal < plus_tot:
        precisions.append(
            "Surcote déjà acquise comptée depuis l'âge légal, en activité continue : la "
            "durée requise est datée au plus tard (quatre trimestres par an), une borne basse."
        )
    if envisage is not None:
        principal = dates_triees.index(envisage)
    else:
        principal = next(
            (i for i, s in enumerate(scenarios) if s.taux_plein), len(scenarios) - 1
        )

    if statut == "salarie" and points_agirc_arrco is None:
        manques.append("les points Agirc-Arrco (relevé de carrière) : la complémentaire n'est pas chiffrée")
    if statut == "independant" and points_rci is None:
        manques.append("les points de retraite complémentaire des indépendants (relevé) : la RCI n'est pas chiffrée")
    if statut == "profession_liberale" and points_cnavpl is None:
        manques.append("les points du régime de base des libéraux (relevé de la caisse) : la base n'est pas chiffrée")
    if statut == "profession_liberale" and section is None:
        manques.append(
            "la section professionnelle (CIPAV, CARMF, CARPIMKO, CAVEC) : la complémentaire "
            "n'est pas chiffrée"
        )
    elif section is not None and points_section is None:
        manques.append(
            f"les points de complémentaire {P.NOMS_REGIMES_POINTS[section]} (relevé de la "
            "caisse) : la complémentaire n'est pas chiffrée"
        )
    if revenu_net_annuel is None and revenu_brut_annuel is None:
        manques.append(
            "le revenu d'activité actuel : ni taux de remplacement, ni écart, ni besoin "
            "d'épargne"
        )

    p = scenarios[principal]
    for x, nom, seuil in ((p.ircantec, "Ircantec", P.IRCANTEC_POINTS_MIN_RENTE), (p.rafp, "RAFP", P.RAFP_POINTS_MIN_RENTE)):
        if x is not None and x.en_capital:
            precisions.append(
                f"{nom} : {_points_fr(x.points)} points au relevé, moins de {_points_fr(seuil)} : ils se "
                "versent en un capital unique au départ, hors de la pension mensuelle."
            )
    besoin = None
    if p.ecart_annuel is not None and p.ecart_annuel > 0:
        besoin = besoin_d_epargne(
            ecart_annuel=p.ecart_annuel,
            age_depart=p.age,
            age_horizon=age_horizon,
            rendement_pct=rendement_pct,
            mois_d_epargne=mois_entre(date(jour.year, jour.month, 1), p.date_depart),
        )

    return ResultatDiagnostic(
        statut=statut,
        naissance=naissance,
        jour=jour,
        age_aujourd_hui=age_a(naissance, jour),
        generation=gen,
        date_age_legal=date_legal,
        date_taux_plein_automatique=date_auto,
        date_duree_atteinte=date_duree,
        trimestres_acquis=trimestres_releve,
        annee_trimestres=annee_trimestres,
        trimestres_requis_releve=trimestres_requis_releve,
        activite_jusqu_au_depart=activite_jusqu_au_depart,
        sam=None if sam is None else round(sam, 2),
        sam_origine=sam_origine,
        detail_sam=detail_sam,
        revenu_brut_annuel=revenu_brut_annuel,
        revenu_net_annuel=revenu_net_annuel,
        scenarios=tuple(scenarios),
        principal=principal,
        taux_csg=taux_csg,
        annee_bareme=annee_bareme,
        reversion=_reversion(p, statut, ressources_conjoint, jour.year),
        besoin=besoin,
        pension_estimee_releve=pension_estimee_releve,
        age_horizon=age_horizon,
        revenu_projection=revenu_projection,
        origine_projection=origine_projection,
        annee_projection=annee_projection,
        salaires_a_confirmer=tuple(salaires_a_confirmer) if sam_origine == "salaires" else (),
        carriere_longue=cl,
        section=section,
        manques=tuple(manques),
        alertes=tuple(alertes),
        non_couvert=tuple(non_couvert),
        precisions=tuple(precisions),
        liquidation=liquidation,
    )


def _scenario(
    *,
    libelle: str,
    depart: date,
    naissance: date,
    jour: date,
    gen: P.Generation,
    statut: str,
    date_legal: date,
    date_auto: date,
    total: int | None,
    regime: int | None,
    cotises: int | None,
    date_duree: date | None,
    activite: bool,
    sam: float | None,
    salaires: dict[int, float] | None,
    sam_origine: str | None,
    revenu_brut: float | None,
    revenu_projection: float | None,
    revenu_net: float | None,
    points_aa: float | None,
    points_rci: float | None,
    points_cnavpl: float | None,
    enfants: int | None,
    taux_csg: TauxPension | None,
    annee_bareme: int,
    debut_projection: date | None,
    anticipe: bool = False,
    section: str | None = None,
    points_section: float | None = None,
    points_section_asv: float | None = None,
    points_ircantec: float | None = None,
    points_rafp: float | None = None,
    taux_plein_de_droit: bool = False,
    trimestres_handicap: int | None = None,
    derive: float = 1.0,
) -> Scenario:
    age = age_a(naissance, depart)
    mois_avant_auto = mois_entre(depart, date_auto)
    # Un départ anticipé pour carrière longue prend effet au TAUX PLEIN : ni décote, ni
    # minoration complémentaire (art. L351-1-1 CSS). Le manque en âge ne compte pas. De même
    # l'incapacité permanente (art. L351-1-4 II) et l'inaptitude (art. L351-8 CSS), à leur âge
    # et après ; la complémentaire suit la base.
    mois_avant_taux = 0 if anticipe or taux_plein_de_droit else mois_avant_auto
    a_venir = (
        trimestres_civils_entre(debut_projection, depart)
        if activite and debut_projection is not None else 0
    )
    total_connu = total if total is not None else 0
    regime_connu = regime if regime is not None else total_connu

    # La surcote : les trimestres cotisés après l'âge légal ET la durée atteinte. La
    # période débute au plus tard du premier jour du trimestre civil qui suit l'âge légal
    # et du premier jour du mois qui suit la durée atteinte (circulaire n° 2026-07, 4.2).
    surcote = 0
    surcote_avant_67 = 0
    if activite and date_duree is not None and total is not None:
        age_legal_atteint = date_d_age(naissance, *gen.age_legal)
        trimestre_suivant = date(
            age_legal_atteint.year + (1 if age_legal_atteint.month > 9 else 0),
            ((age_legal_atteint.month - 1) // 3 + 1) % 4 * 3 + 1,
            1,
        )
        seuil = max(trimestre_suivant, premier_du_mois_suivant(date_duree))
        surcote = trimestres_civils_entre(seuil, depart)
        surcote_avant_67 = trimestres_civils_entre(seuil, min(depart, date_auto))

    # Avec des salaires année par année, le SAM du départ compte les années d'ici là, au
    # salaire d'aujourd'hui (euros constants), depuis la première année que le relevé
    # ne porte pas : l'année du départ n'y entre pas (borne prudente, son salaire est
    # partiel).
    sam_du_depart = sam
    if sam_origine == "salaires" and salaires and revenu_projection and activite:
        debut = debut_projection.year if debut_projection is not None else jour.year
        futurs = {
            a: revenu_projection for a in range(debut, depart.year) if a not in salaires
        }
        recalcule = salaire_annuel_moyen({**salaires, **futurs}, annee_effet=annee_bareme)
        if recalcule is not None:
            sam_du_depart = recalcule.sam

    base: PensionRegimeGeneral | None = None
    base_points: PensionPoints | None = None
    complementaire: PensionPoints | None = None
    base_brute = base_borne = compl_brute = None
    taux_plein = total is not None and (total >= gen.trimestres_requis or mois_avant_taux <= 0)
    if total is None and mois_avant_taux <= 0:
        taux_plein = True
    complementaire_2: PensionPoints | None = None
    borne_basse = False
    borne_sans_trimestres = False
    decote = 0

    if statut in ("salarie", "independant"):
        if total is not None or mois_avant_taux <= 0:
            base = calculer_pension(
                sam=sam_du_depart,
                trimestres_tous_regimes=total_connu if total is not None else gen.trimestres_requis,
                trimestres_regime=regime_connu if total is not None else 0,
                trimestres_requis=gen.trimestres_requis,
                mois_avant_age_automatique=mois_avant_taux,
                trimestres_surcote=surcote,
                enfants=enfants,
                trimestres_cotises_regime=cotises,
                trimestres_cotises_tous_regimes=cotises,
                annee_bareme=annee_bareme,
                trimestres_handicap=trimestres_handicap,
            )
            if base is not None and total is None:
                base = None  # sans trimestres, le prorata est inconnu : pas de montant
        if base is not None:
            taux_plein = base.taux.taux_plein
            decote = base.taux.trimestres_decote
            base_brute = base.pension_annuelle_brute
            base_borne = base.pension_maximale if base_brute is None else None
        elif total is None:
            # LA BORNE SANS LE RELEVÉ. Les trimestres manquent, mais la pension de base ne
            # dépasse jamais le taux plein (50 %) d'un salaire annuel moyen au plafond, carrière
            # complète (prorata 1, art. R351-29 CSS), majorée de la surcote de chaque trimestre
            # civil qui peut suivre l'âge légal et de la majoration pour enfants quand leur
            # nombre est inconnu ou l'ouvre.
            base_borne = _borne_sans_trimestres(
                naissance=naissance, depart=depart, jour=jour, gen=gen, activite=activite,
                enfants=enfants, annee_bareme=annee_bareme,
            )
            borne_sans_trimestres = base_borne is not None
        # La complémentaire.
        manque_trim = 0 if total is None else max(0, gen.trimestres_requis - total)
        coef = coefficient_anticipation_agirc_arrco(manque_trim, mois_avant_taux)
        if statut == "salarie":
            projetes = 0.0
            if a_venir and revenu_projection is not None:
                par_an = points_agirc_arrco_par_an(revenu_projection, annee_bareme)
                if par_an is not None:
                    projetes = par_an * a_venir / 4
            complementaire = pension_en_points(
                regime="agirc_arrco", points_acquis=points_aa, points_projetes=projetes,
                jour=jour, coefficient=coef, enfants=enfants,
            )
        else:
            # LES POINTS RCI À VENIR : la cotisation de l'année sur le revenu projeté, divisée
            # par le revenu de référence (`points_rci_par_an`).
            projetes = 0.0
            if a_venir and revenu_projection is not None:
                par_an = points_rci_par_an(revenu_projection, annee_bareme)
                if par_an is not None:
                    projetes = par_an * a_venir / 4
            complementaire = pension_en_points(
                regime="rci", points_acquis=points_rci, points_projetes=projetes, jour=jour,
                coefficient=1.0 if taux_plein else coef,
            )
        compl_brute = None if complementaire is None else complementaire.pension_annuelle_brute
    else:  # profession libérale réglementée : la base CNAVPL en points
        # Décote par le moins défavorable des deux manques (durée tous régimes, âge de
        # 67 ans), 20 trimestres au plus ; surcote par trimestre cotisé au-delà.
        manque_age = -(-mois_avant_taux // 3) if mois_avant_taux > 0 else 0
        manque_duree = 0 if total is None else max(0, gen.trimestres_requis - total)
        n = min(manque_duree, manque_age, P.CNAVPL_DECOTE_TRIMESTRES_MAX)
        decote = n
        taux_plein = manque_age == 0 or (total is not None and manque_duree == 0)
        coef = 1 - P.CNAVPL_DECOTE_PCT_PAR_TRIMESTRE * n / 100
        coef += P.CNAVPL_SURCOTE_PCT_PAR_TRIMESTRE * surcote / 100
        projetes = 0.0
        if a_venir and revenu_projection is not None:
            par_an = points_cnavpl_par_an(revenu_projection, annee_bareme)
            if par_an is not None:
                projetes = par_an * a_venir / 4
        base_points = pension_en_points(
            regime="cnavpl", points_acquis=points_cnavpl, points_projetes=projetes, jour=jour,
            coefficient=coef, enfants=enfants,
        )
        # Sans trimestres, la décote d'un départ avant 67 ans ne se connaît pas.
        if base_points is not None and (total is not None or manque_age == 0):
            base_brute = base_points.pension_annuelle_brute
        else:
            base_points = None
        # LA COMPLÉMENTAIRE DE LA SECTION : ses points acquis (relevé de la caisse), ses points
        # à venir, et le coefficient de la caisse à ce départ.
        if section is not None and (total is not None or manque_age == 0):
            pensions = []
            for regime, acquis in (
                (section, points_section),
                (f"{section}_asv", points_section_asv),
            ):
                if regime not in P.VALEURS_POINT or (regime != section and acquis is None):
                    continue
                coef_s = coefficient_section(
                    regime, age=age,
                    mois_depuis=lambda ans, mois: mois_entre(date_d_age(naissance, ans, mois), depart),
                    taux_plein_base=taux_plein, trimestres_manquants=manque_duree,
                    mois_avant_67=mois_avant_taux, trimestres_surcote=surcote,
                    avant_age_legal=anticipe,
                )
                if coef_s is None:
                    borne_basse = True
                    continue
                projetes_s = 0.0
                if a_venir:
                    lu = points_section_par_an(regime, revenu_projection, annee_bareme)
                    if lu is None:
                        borne_basse = True
                    else:
                        projetes_s = lu.points * a_venir / 4
                        borne_basse = borne_basse or not lu.complets
                pensions.append(pension_en_points(
                    regime=regime, points_acquis=acquis, points_projetes=projetes_s,
                    jour=jour, coefficient=coef_s, enfants=enfants,
                ))
            pensions = [x for x in pensions if x is not None]
            if pensions:
                complementaire = pensions[0] if pensions[0].regime == section else None
                complementaire_2 = next((x for x in pensions if x.regime != section), None)
                montants = [
                    x.pension_annuelle_brute for x in (complementaire, complementaire_2)
                    if x is not None and x.pension_annuelle_brute is not None
                ]
                compl_brute = round(sum(montants), 2) if montants else None

    # LA DÉRIVE DES RÉGIMES : chaque pension du départ, détail compris.
    if derive != 1.0:
        base, base_points, complementaire, complementaire_2 = (
            _deriver(x, derive) for x in (base, base_points, complementaire, complementaire_2)
        )
        base_brute, base_borne, compl_brute = (
            None if x is None else round(x * derive, 2) for x in (base_brute, base_borne, compl_brute)
        )

    # L'IRCANTEC ET LA RAFP : les points que le relevé porte, sans points à venir supposés
    # (l'activité d'aujourd'hui se projette dans le régime du statut). Elles s'ajoutent à la
    # complémentaire ; sans les points du régime du statut, la somme ne compte pas tout : une
    # borne basse.
    manque_ircantec = 0 if total is None else max(0, gen.trimestres_requis - total)
    ircantec = pension_ircantec(
        points=points_ircantec, jour=jour, enfants=enfants,
        coefficient=coefficient_ircantec(
            taux_plein=taux_plein, trimestres_manquants=manque_ircantec,
            mois_avant_67=mois_avant_taux, trimestres_au_dela_avant_67=surcote_avant_67,
            trimestres_apres_67=max(0, mois_entre(date_auto, depart)) // 3,
        ),
    )
    rafp = pension_rafp(points=points_rafp, jour=jour, age_ans=age[0])
    if derive != 1.0:
        ircantec, rafp = _deriver(ircantec, derive), _deriver(rafp, derive)
    additionnelles = round(sum(
        x.pension_annuelle_brute for x in (ircantec, rafp)
        if x is not None and x.pension_annuelle_brute is not None
    ), 2)
    compl_regime = compl_brute
    if additionnelles:
        if compl_brute is None:
            borne_basse = True
        compl_brute = round((compl_brute or 0.0) + additionnelles, 2)

    brut = None
    if base_brute is not None:
        brut = base_brute + (compl_brute or 0.0)
    net = None
    if brut is not None and taux_csg is not None:
        net = base_brute * (1 - taux_csg.total_base_pct / 100)
        if compl_regime:
            pct = taux_csg.total_complementaire_pct if statut == "salarie" else taux_csg.total_base_pct
            net += compl_regime * (1 - pct / 100)
        # Ircantec et RAFP : au taux des complémentaires, cotisation maladie de 1 % comprise
        # (art. D242-8 CSS ; pour la RAFP, le net le plus bas des deux lectures).
        net += additionnelles * (1 - taux_csg.total_complementaire_pct / 100)
        net = round(net, 2)

    taux_remplacement = ecart = None
    if net is not None and revenu_net:
        taux_remplacement = round(net / revenu_net * 100, 1)
        ecart = round(revenu_net - net, 2)
    elif brut is not None and revenu_brut:
        taux_remplacement = round(brut / revenu_brut * 100, 1)

    return Scenario(
        libelle=libelle, date_depart=depart, age=age,
        trimestres_tous_regimes=total_connu, trimestres_regime=regime_connu,
        trimestres_surcote=surcote, base=base, base_points=base_points,
        complementaire=complementaire, base_brute=base_brute, base_borne=base_borne,
        complementaire_brute=compl_brute, brut_annuel=None if brut is None else round(brut, 2),
        net_annuel=net, taux_plein=taux_plein, decote_trimestres=decote,
        taux_remplacement_pct=taux_remplacement, ecart_annuel=ecart,
        sam=None if sam_du_depart is None else round(sam_du_depart, 2),
        complementaire_2=complementaire_2,
        complementaire_borne_basse=borne_basse,
        base_borne_sans_trimestres=borne_sans_trimestres,
        ircantec=ircantec,
        rafp=rafp,
    )


def _deriver(x, facteur: float):
    if x is None or getattr(x, "pension_annuelle_brute", None) is None:
        return x
    return replace(x, pension_annuelle_brute=round(x.pension_annuelle_brute * facteur, 2))


def _borne_sans_trimestres(
    *, naissance: date, depart: date, jour: date, gen: P.Generation, activite: bool,
    enfants: int | None, annee_bareme: int,
) -> float | None:
    """Le plus haut que la base puisse atteindre à ce départ quand les trimestres manquent
    (voir l'appel) : une borne VRAIE, jamais un montant estimé."""
    pass_annuel = PASS_ANNUEL.get(annee_bareme)
    if pass_annuel is None:
        return None
    # Les trimestres de surcote possibles : de l'âge légal à la fin de l'activité (le départ,
    # ou aujourd'hui sans activité d'ici là), et l'année où elle s'arrête compte pour ses
    # quatre trimestres (un salaire assez haut les valide tous avant la fin de l'année).
    legal = date_d_age(naissance, *gen.age_legal)
    trimestre_suivant = date(
        legal.year + (1 if legal.month > 9 else 0), ((legal.month - 1) // 3 + 1) % 4 * 3 + 1, 1
    )
    fin = depart if activite else min(depart, jour)
    if (fin.month, fin.day) != (1, 1):
        fin = date(fin.year + 1, 1, 1)
    surcote = trimestres_civils_entre(trimestre_suivant, fin)
    borne = pass_annuel * P.TAUX_PLEIN_PCT / 100 * (1 + P.SURCOTE_PCT_PAR_TRIMESTRE * surcote / 100)
    if enfants is None or enfants >= P.ENFANTS_POUR_MAJORATION:
        borne *= 1 + P.MAJORATION_ENFANTS_PCT / 100
    return round(borne, 2)


def _reversion(
    p: Scenario, statut: str, ressources_conjoint: float | None, annee: int
) -> Reversion | None:
    """La réversion indicative de la pension du scénario retenu : la part de base et la
    part complémentaire, chacune à son taux, avec ses conditions."""
    regles = P.REVERSION.get(statut)
    if regles is None:
        return None
    base_source = None
    if p.base is not None and p.base.pension_annuelle_brute is not None:
        # La réversion porte sur la pension SANS la majoration pour enfants du défunt : le
        # conjoint survivant a la sienne s'il en remplit les conditions.
        base_source = p.base.pension_annuelle_brute / (1 + p.base.majoration_enfants_pct / 100)
    elif p.base_points is not None and p.base_points.pension_annuelle_brute is not None:
        base_source = p.base_points.pension_annuelle_brute - p.base_points.majoration_enfants
    compl_source = None
    if p.complementaire is not None and p.complementaire.pension_annuelle_brute is not None:
        compl_source = p.complementaire.pension_annuelle_brute - p.complementaire.majoration_enfants
    if base_source is None and compl_source is None:
        return None
    base = None if base_source is None else base_source * regles.base_pct / 100
    plafond = P.dernier_publie(P.PLAFOND_RESSOURCES_REVERSION_RG, annee) if regles.base_sous_ressources else None
    reduite = False
    if base is not None and plafond is not None and ressources_conjoint is not None:
        depassement = max(0.0, ressources_conjoint + base - plafond)
        if depassement > 0:
            base = max(0.0, base - depassement)
            reduite = True
    maximum = P.dernier_publie(P.REVERSION_RG_MAXIMUM_ANNUEL, annee) if regles.base_sous_ressources else None
    if base is not None and maximum is not None and base > maximum:
        base = maximum
    compl = None if compl_source is None else compl_source * regles.complementaire_pct / 100
    return Reversion(
        base_annuelle=None if base is None else round(base, 2),
        base_taux_pct=regles.base_pct,
        complementaire_annuelle=None if compl is None else round(compl, 2),
        complementaire_taux_pct=regles.complementaire_pct,
        conditions=regles.conditions,
        plafond_ressources_annuel=plafond,
        ressources_conjoint=ressources_conjoint,
        base_reduite_par_plafond=reduite,
    )


def depart_retenu(date_dite, date_taux_plein=None, naissance=None) -> date | None:
    """LE DÉPART EN RETRAITE QUE LE CALCUL RETIENT, dans cet ordre : la date déclarée, la date du
    taux plein que son relevé de carrière porte, l'âge légal de sa génération
    (`reperes_de_generation`). None quand rien ne date le départ.

    UN REPÈRE N'EST PAS UNE INTENTION : ce départ arrête un flux « jusqu'au départ » du budget
    projeté, il ne s'écrit JAMAIS dans la case « départ envisagé » de la fiche.
    """

    def _jour(valeur) -> date | None:
        if isinstance(valeur, date):
            return valeur
        try:
            return date.fromisoformat(str(valeur or "")[:10])
        except ValueError:
            return None

    for valeur in (date_dite, date_taux_plein):
        if (jour := _jour(valeur)) is not None:
            return jour
    reperes = reperes_de_generation(_jour(naissance))
    return _jour((reperes or {}).get("date_age_legal"))


def reperes_de_generation(naissance: date | None) -> dict | None:
    """Les repères que la date de naissance suffit à établir : âge légal et premier départ, durée
    requise, taux plein automatique. Aucun montant ; None hors table ou sans date.
    """
    if naissance is None:
        return None
    gen = generation_de(naissance)
    if gen is None:
        return None
    return {
        "generation": gen.libelle,
        "age_legal": age_en_mots(*gen.age_legal),
        "date_age_legal": premier_depart(naissance, *gen.age_legal).isoformat(),
        "trimestres_requis": gen.trimestres_requis,
        "age_taux_plein_automatique": age_en_mots(*P.AGE_TAUX_PLEIN_AUTOMATIQUE),
        "date_taux_plein_automatique": premier_depart(
            naissance, *P.AGE_TAUX_PLEIN_AUTOMATIQUE
        ).isoformat(),
    }
