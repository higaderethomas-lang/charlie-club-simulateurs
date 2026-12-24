"""Les retraites en POINTS : complémentaire Agirc-Arrco des salariés, complémentaire des
indépendants (RCI), base des professions libérales (CNAVPL).

UNE MÊME MÉCANIQUE : pension = points x valeur de service du point x coefficient. Ce qui
change d'un régime à l'autre, c'est la valeur du point, la façon d'acquérir des points et
le coefficient d'un départ anticipé - chacun vit en table sourcée (`parametres`).

LES POINTS ACQUIS SE LISENT AU RELEVÉ, LES POINTS FUTURS SE PROJETTENT SOUS HYPOTHÈSE.
La projection Agirc-Arrco applique au salaire brut DÉCLARÉ le taux contractuel de chaque
tranche (taux générateur de points, pas le taux d'appel), divisé par le prix d'achat du
point de l'année : en euros constants, sans hausse de salaire ni revalorisation. Un
salaire inconnu ne projette rien, et le résultat le dit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.bareme_sam import PASS_ANNUEL


def valeur_point(table: tuple[tuple[date, float], ...], jour: date) -> tuple[date, float] | None:
    """La valeur de service en vigueur à `jour` : (date d'effet, valeur), ou None."""
    retenue = None
    for effet, valeur in table:
        if effet <= jour:
            retenue = (effet, valeur)
    return retenue


def points_agirc_arrco_par_an(salaire_brut: float | None, annee: int) -> float | None:
    """Les points qu'une année de salaire acquiert (tranche 1 jusqu'au PASS, tranche 2 de
    1 à 8 PASS), ou None (salaire inconnu, prix d'achat ou PASS non chargés)."""
    prix = P.PRIX_ACHAT_POINT_AGIRC_ARRCO.get(annee)
    pass_annuel = PASS_ANNUEL.get(annee)
    if salaire_brut is None or salaire_brut < 0 or prix is None or pass_annuel is None:
        return None
    t1 = min(salaire_brut, pass_annuel)
    t2 = min(max(salaire_brut - pass_annuel, 0.0), 7 * pass_annuel)
    cotisation = t1 * P.TAUX_CONTRACTUEL_T1_PCT / 100 + t2 * P.TAUX_CONTRACTUEL_T2_PCT / 100
    return cotisation / prix


def points_cnavpl_par_an(revenu: float | None, annee: int) -> float | None:
    """Les points CNAVPL qu'une année de revenu acquiert : tranche 1 au prorata du PASS
    (557 au plus), tranche 2 au prorata de 5 PASS dès le premier euro (25 au plus), à une
    décimale comme la caisse. None : revenu inconnu ou PASS non chargé."""
    pass_annuel = PASS_ANNUEL.get(annee)
    if revenu is None or revenu < 0 or pass_annuel is None:
        return None
    t1 = min(revenu, pass_annuel) / pass_annuel * P.CNAVPL_POINTS_MAX_T1
    plafond_t2 = P.CNAVPL_PLAFOND_T2_EN_PASS * pass_annuel
    t2 = min(revenu, plafond_t2) / plafond_t2 * P.CNAVPL_POINTS_MAX_T2
    return round(t1, 1) + round(t2, 1)


def coefficient_anticipation_agirc_arrco(trimestres_manquants: int, mois_avant_67: int) -> float:
    """Le coefficient d'un départ AVANT le taux plein du régime de base : la minoration
    définitive de l'Agirc-Arrco, par le moins défavorable du manque en trimestres et du
    manque en âge (table `COEFFICIENTS_ANTICIPATION_AGIRC_ARRCO`). 1 au taux plein.

    Le RCI applique le même barème (annexe 2 de son règlement, recoupée sur les valeurs
    que la circulaire Cnav n° 2026-07 imprime : 7 % pour 7 trimestres, 12 % pour 12,
    22 % pour 20)."""
    if trimestres_manquants <= 0 or mois_avant_67 <= 0:
        return 1.0
    manque = min(trimestres_manquants, -(-mois_avant_67 // 3))
    table = P.COEFFICIENTS_ANTICIPATION_AGIRC_ARRCO
    if manque in table:
        return table[manque]
    return table[max(table)]


@dataclass(frozen=True)
class PensionPoints:
    regime: str  # "agirc_arrco" | "rci" | "cnavpl"
    points_acquis: float | None
    points_projetes: float
    points_total: float | None
    valeur_point: float | None
    date_valeur_point: date | None
    coefficient: float
    majoration_enfants_pct: float
    majoration_enfants: float
    pension_annuelle_brute: float | None


def pension_en_points(
    *,
    regime: str,
    points_acquis: float | None,
    points_projetes: float = 0.0,
    jour: date,
    coefficient: float = 1.0,
    enfants: int | None = None,
) -> PensionPoints | None:
    """La pension annuelle brute d'un régime à points, ou None (régime inconnu, valeur du
    point non chargée). Sans points acquis, la pension reste None : la projection seule
    ne fait pas une carrière."""
    table = P.VALEURS_POINT.get(regime)
    if table is None:
        return None
    lu = valeur_point(table, jour)
    if lu is None:
        return None
    effet, valeur = lu
    total = None if points_acquis is None else points_acquis + max(points_projetes, 0.0)
    brute = None
    majoration_pct = 0.0
    majoration = 0.0
    if total is not None:
        brute = total * valeur * coefficient
        regle = P.MAJORATION_ENFANTS_POINTS.get(regime)
        if regle is not None and (enfants or 0) >= regle.enfants_min:
            majoration_pct = regle.pct
            assiette = (
                max(points_projetes, 0.0) * valeur * coefficient
                if regle.sur_points_projetes_seulement
                else brute
            )
            majoration = assiette * regle.pct / 100
            if regle.plafond_annuel is not None:
                majoration = min(majoration, regle.plafond_annuel)
            brute += majoration
    return PensionPoints(
        regime=regime,
        points_acquis=points_acquis,
        points_projetes=round(max(points_projetes, 0.0), 2),
        points_total=None if total is None else round(total, 2),
        valeur_point=valeur,
        date_valeur_point=effet,
        coefficient=coefficient,
        majoration_enfants_pct=majoration_pct,
        majoration_enfants=round(majoration, 2),
        pension_annuelle_brute=None if brute is None else round(brute, 2),
    )


# --- RCI : les points à venir ---


def points_rci_par_an(revenu: float | None, annee: int) -> float | None:
    """Les points RCI qu'une année de revenu acquiert : la cotisation (8,10 % jusqu'au
    PASS, 9,10 % de 1 à 4 PASS) divisée par le revenu de référence de l'année, arrondie
    à l'entier. None : revenu inconnu, PASS ou revenu de référence non chargés."""
    prix = P.PRIX_ACHAT_POINT_RCI.get(annee)
    pass_annuel = PASS_ANNUEL.get(annee)
    if revenu is None or revenu < 0 or prix is None or pass_annuel is None:
        return None
    t1 = min(revenu, pass_annuel)
    t2 = min(max(revenu - pass_annuel, 0.0), (P.RCI_PLAFOND_T2_EN_PASS - 1) * pass_annuel)
    cotisation = t1 * P.TAUX_RCI_T1_PCT / 100 + t2 * P.TAUX_RCI_T2_PCT / 100
    return float(round(cotisation / prix))


# --- Complémentaires des professions libérales ---


@dataclass(frozen=True)
class PointsSection:
    """Les points qu'une année de revenu acquiert dans une section, et s'ils sont
    COMPLETS : une part proportionnelle dont la caisse ne publie pas la règle (CARPIMKO,
    ASV de la CARMF) n'est pas comptée, et la projection est alors une borne basse."""

    points: float
    complets: bool


def points_section_par_an(regime: str, revenu: float | None, annee: int) -> PointsSection | None:
    """Les points d'une année d'activité libérale dans la section, ou None (revenu
    inconnu quand il compte, barème de l'année non chargé)."""
    pass_annuel = PASS_ANNUEL.get(annee)
    if regime == "carpimko":
        return PointsSection(P.CARPIMKO_POINTS_FORFAITAIRES, False)
    if regime == "carpimko_asv":
        return PointsSection(P.CARPIMKO_ASV_POINTS_FORFAITAIRES, False)
    if regime == "carmf_asv":
        return PointsSection(P.CARMF_ASV_POINTS_FORFAITAIRES, False)
    if revenu is None or revenu < 0:
        return None
    if regime == "cipav":
        prix = P.CIPAV_PRIX_ACHAT.get(annee)
        if prix is None or pass_annuel is None:
            return None
        t1 = min(revenu, pass_annuel)
        t2 = min(max(revenu - pass_annuel, 0.0), (P.CIPAV_PLAFOND_T2_EN_PASS - 1) * pass_annuel)
        cotisation = t1 * P.CIPAV_TAUX_T1_PCT / 100 + t2 * P.CIPAV_TAUX_T2_PCT / 100
        return PointsSection(round(cotisation / prix, 2), True)
    if regime == "carmf":
        par_point = P.CARMF_REVENU_PAR_POINT.get(annee)
        if par_point is None:
            return None
        return PointsSection(round(min(revenu / par_point, P.CARMF_POINTS_MAX), 2), True)
    if regime == "cavec":
        if annee != 2026:
            return None
        for plafond, points in P.CAVEC_CLASSES_2026:
            if plafond is None or revenu <= plafond:
                return PointsSection(float(points), True)
    return None


def coefficient_section(
    regime: str,
    *,
    age: tuple[int, int],
    mois_depuis: callable,
    taux_plein_base: bool,
    trimestres_manquants: int,
    mois_avant_67: int,
    trimestres_surcote: int = 0,
    avant_age_legal: bool = False,
) -> float | None:
    """Le coefficient de liquidation d'une complémentaire libérale au départ retenu.

    `mois_depuis(ans, mois)` : les mois entre l'anniversaire de cet âge et le départ
    (négatif : avant). Chaque caisse a sa règle (sources `P.SOURCE_SECTIONS`) :
    - CIPAV : taux plein avec celui de la base (ou à 67 ans), sinon 1,25 % de moins par
      trimestre manquant, le moins défavorable des deux manques ;
    - CARMF (complémentaire et ASV) : aucune minoration dès l'âge légal ; 1,25 % de plus
      par trimestre de report de 62 à 65 ans, 0,75 % de 65 à 70 ans ;
    - CARPIMKO complémentaire : décote et surcote de 1,25 % par trimestre comme la base
      (20 trimestres au plus) ; ASV : taux plein à 65 ans, 5 % de moins par année
      d'anticipation entamée ;
    - CAVEC : taux plein à 65 ans, minoration selon l'âge atteint (25 % à 60 ans à 5 % à
      64 ans), 1,25 % de plus par trimestre après 65 ans (25 % au plus).
    None : la caisse ne dit pas sa règle pour ce départ (un départ anticipé pour carrière
    longue avant l'âge légal, sauf à la CIPAV qui suit le taux plein de la base)."""
    if avant_age_legal and regime != "cipav":
        return None
    manque = min(trimestres_manquants, -(-mois_avant_67 // 3)) if mois_avant_67 > 0 else 0
    if regime == "cipav":
        if taux_plein_base or manque <= 0:
            return 1.0
        return 1 - P.CNAVPL_DECOTE_PCT_PAR_TRIMESTRE * min(manque, 20) / 100
    if regime in ("carmf", "carmf_asv"):
        apres_62 = max(0, mois_depuis(*P.CARMF_AGE_REFERENCE))
        jusqu_a_65 = min(apres_62, 36) // 3
        de_65_a_70 = min(max(apres_62 - 36, 0), 60) // 3
        return 1 + (
            jusqu_a_65 * P.CARMF_MAJORATION_PCT_JUSQU_A_65
            + de_65_a_70 * P.CARMF_MAJORATION_PCT_DE_65_A_70
        ) / 100
    if regime == "carpimko":
        if not taux_plein_base and manque > 0:
            return 1 - P.CARPIMKO_DECOTE_SURCOTE_PCT * min(manque, P.CARPIMKO_TRIMESTRES_MAX) / 100
        surcote = min(max(trimestres_surcote, 0), P.CARPIMKO_TRIMESTRES_MAX)
        return 1 + P.CARPIMKO_DECOTE_SURCOTE_PCT * surcote / 100
    if regime == "carpimko_asv":
        avant = -mois_depuis(P.CARPIMKO_ASV_AGE_TAUX_PLEIN, 0)
        if avant <= 0:
            return 1.0
        return 1 - P.CARPIMKO_ASV_DECOTE_PCT_PAR_AN * (-(-avant // 12)) / 100
    if regime == "cavec":
        apres_65 = mois_depuis(P.CAVEC_AGE_TAUX_PLEIN, 0)
        if apres_65 >= 0:
            majoration = min(
                (apres_65 // 3) * P.CAVEC_MAJORATION_PCT_PAR_TRIMESTRE, P.CAVEC_MAJORATION_MAX_PCT
            )
            return 1 + majoration / 100
        minoration = P.CAVEC_MINORATION_PCT.get(age[0])
        return None if minoration is None else 1 - minoration / 100
    return None


# --- Ircantec et RAFP, sur les points du relevé ---


@dataclass(frozen=True)
class PensionAdditionnelle:
    """L'Ircantec ou la RAFP d'un départ : ses points (ceux du relevé, aucun à venir n'est
    supposé), le coefficient appliqué, et la rente annuelle brute, ou None quand les points
    se versent en un capital unique (sous le seuil du régime)."""

    regime: str  # "ircantec" | "rafp"
    points: float
    valeur_point: float
    coefficient: float
    majoration_enfants_pct: float
    pension_annuelle_brute: float | None
    en_capital: bool


def coefficient_ircantec(
    *, taux_plein: bool, trimestres_manquants: int, mois_avant_67: int,
    trimestres_au_dela_avant_67: int, trimestres_apres_67: int,
) -> float:
    """Le coefficient de l'Ircantec à un départ (`parametres`, SOURCE_IRCANTEC) : sans le
    taux plein, la minoration de l'échelle commune à l'Agirc-Arrco, au moins défavorable de
    l'âge et des trimestres ; au taux plein, 0,625 % par trimestre au-delà de la durée
    requise avant 67 ans et 0,75 % par trimestre entier écoulé après 67 ans."""
    if not taux_plein:
        return coefficient_anticipation_agirc_arrco(trimestres_manquants, mois_avant_67)
    return round(
        1
        + P.IRCANTEC_MAJORATION_PCT_PAR_TRIMESTRE_AVANT_67 * max(0, trimestres_au_dela_avant_67) / 100
        + P.IRCANTEC_MAJORATION_PCT_PAR_TRIMESTRE_APRES_67 * max(0, trimestres_apres_67) / 100,
        5,
    )


def pension_ircantec(
    *, points: float | None, jour: date, coefficient: float, enfants: int | None
) -> PensionAdditionnelle | None:
    """L'allocation Ircantec des points du relevé, ou None (aucun point, valeur non chargée)."""
    lu = valeur_point(P.VALEURS_POINT["ircantec"], jour)
    if points is None or points <= 0 or lu is None:
        return None
    n = min(enfants or 0, max(P.IRCANTEC_MAJORATION_ENFANTS_PCT))
    majoration = P.IRCANTEC_MAJORATION_ENFANTS_PCT.get(n, 0.0)
    en_capital = points < P.IRCANTEC_POINTS_MIN_RENTE
    brute = None if en_capital else round(points * lu[1] * coefficient * (1 + majoration / 100), 2)
    return PensionAdditionnelle("ircantec", float(points), lu[1], coefficient, majoration, brute, en_capital)


def coefficient_rafp(age_ans: int) -> float:
    """Le coefficient de majoration de la RAFP à l'âge atteint à la liquidation : 1 à 62 ans
    et avant, 1,80 à 75 ans et au-delà."""
    table = P.RAFP_COEFFICIENT_MAJORATION
    return table[max(min(table), min(age_ans, max(table)))]


def pension_rafp(*, points: float | None, jour: date, age_ans: int) -> PensionAdditionnelle | None:
    """La rente RAFP des points du relevé, ou None (aucun point, valeur non chargée)."""
    lu = valeur_point(P.VALEURS_POINT["rafp"], jour)
    if points is None or points <= 0 or lu is None:
        return None
    coefficient = coefficient_rafp(age_ans)
    en_capital = points < P.RAFP_POINTS_MIN_RENTE
    brute = None if en_capital else round(points * lu[1] * coefficient, 2)
    return PensionAdditionnelle("rafp", float(points), lu[1], coefficient, 0.0, brute, en_capital)
