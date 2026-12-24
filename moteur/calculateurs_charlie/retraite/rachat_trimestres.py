"""LE RACHAT DE TRIMESTRES.

L'assuré de 20 à 66 ans rachète au régime général, ou chez les artisans et commerçants (périodes
depuis 1973), des années d'études supérieures et des années civiles validées par moins de quatre
trimestres, douze trimestres au plus (art. L351-14-1 et D351-8 du code de la sécurité sociale,
art. D634-3-1 pour les indépendants). Deux options : le TAUX SEUL (les trimestres réduisent la
décote) ou le TAUX ET LA DURÉE (ils entrent aussi au prorata de la pension de base).

LE COÛT : le barème de l'arrêté du 21 octobre 2012, inchangé depuis, publié pour les demandes de
2026 par la circulaire Cnav n° 2026-04 du 5 février 2026, recopié ci-dessous ligne à ligne. Il
dépend de l'âge à la demande, de l'option et de la moyenne des salaires ou revenus des trois
dernières années, en trois tranches : jusqu'à 75 % du plafond de la sécurité sociale (montant
fixe), de 75 % à 100 % (un pourcentage de la moyenne), au-delà (montant fixe).

LE GAIN : la pension projetée sur la carrière (`projection_carriere`) avec et sans les trimestres
rachetés, au même départ ; LA RÉCUPÉRATION : le coût net d'impôt divisé par le gain net annuel ;
L'ÉCONOMIE D'IMPÔT : le versement est déductible du revenu imposable (art. 83, 1° quater et art.
154 bis du code général des impôts), l'impôt du foyer recalculé au barème sans et avec la
déduction (`fiscalite.impot_revenu`).

CE QUI N'EST PAS CHIFFRÉ ICI, et se dit : le rachat des caisses libérales (CNAVPL et sections,
barèmes propres à chaque caisse), celui de la fonction publique (barème du service des retraites
de l'État), le rachat des complémentaires.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.retraite.bareme_sam import PASS_ANNUEL
from calculateurs_charlie.retraite.parametres import millesime_publie

SOURCE_RACHAT = (
    "Art. L351-14-1 et D351-8 du code de la sécurité sociale ; barème de l'arrêté du "
    "21 octobre 2012, inchangé, publié pour les demandes de 2026 par la circulaire Cnav "
    "n° 2026-04 du 5 février 2026 (annexe)"
)
SOURCE_DEDUCTION = (
    "Versement déductible du revenu imposable (art. 83, 1° quater et 154 bis du code "
    "général des impôts)"
)
RACHAT_TRIMESTRES_MAX = 12
OPTIONS = ("taux_seul", "taux_duree")

# Âge à la demande -> (taux seul : tranche 1 en euros, tranche 2 en % de la moyenne,
# tranche 3 en euros ; taux et durée : idem). Circulaire Cnav n° 2026-04, annexe.
BAREME_2026: dict[int, tuple[float, float, float, float, float, float]] = {
    20: (1_055, 3.80, 1_407, 1_564, 5.63, 2_085),
    21: (1_076, 3.87, 1_434, 1_594, 5.74, 2_126),
    22: (1_097, 3.95, 1_462, 1_625, 5.85, 2_167),
    23: (1_118, 4.03, 1_491, 1_657, 5.96, 2_209),
    24: (1_168, 4.20, 1_557, 1_731, 6.23, 2_308),
    25: (1_219, 4.39, 1_625, 1_806, 6.50, 2_408),
    26: (1_271, 4.58, 1_694, 1_883, 6.78, 2_511),
    27: (1_324, 4.77, 1_765, 1_961, 7.06, 2_615),
    28: (1_377, 4.96, 1_836, 2_041, 7.35, 2_721),
    29: (1_432, 5.16, 1_909, 2_122, 7.64, 2_829),
    30: (1_487, 5.35, 1_983, 2_204, 7.93, 2_938),
    31: (1_543, 5.55, 2_057, 2_286, 8.23, 3_048),
    32: (1_599, 5.76, 2_132, 2_370, 8.53, 3_160),
    33: (1_656, 5.96, 2_208, 2_454, 8.84, 3_272),
    34: (1_713, 6.17, 2_284, 2_539, 9.14, 3_385),
    35: (1_771, 6.38, 2_361, 2_624, 9.45, 3_499),
    36: (1_828, 6.58, 2_438, 2_709, 9.76, 3_613),
    37: (1_886, 6.79, 2_515, 2_795, 10.06, 3_727),
    38: (1_945, 7.00, 2_593, 2_882, 10.38, 3_843),
    39: (2_005, 7.22, 2_673, 2_971, 10.70, 3_961),
    40: (2_065, 7.43, 2_753, 3_060, 11.02, 4_080),
    41: (2_126, 7.65, 2_834, 3_150, 11.34, 4_201),
    42: (2_187, 7.87, 2_915, 3_240, 11.67, 4_320),
    43: (2_247, 8.09, 2_995, 3_329, 11.99, 4_439),
    44: (2_306, 8.30, 3_075, 3_418, 12.30, 4_557),
    45: (2_366, 8.52, 3_154, 3_506, 12.62, 4_674),
    46: (2_426, 8.74, 3_235, 3_596, 12.95, 4_794),
    47: (2_488, 8.96, 3_317, 3_687, 13.27, 4_915),
    48: (2_549, 9.18, 3_398, 3_777, 13.60, 5_036),
    49: (2_610, 9.40, 3_479, 3_867, 13.92, 5_156),
    50: (2_672, 9.62, 3_563, 3_960, 14.26, 5_279),
    51: (2_734, 9.84, 3_646, 4_052, 14.59, 5_402),
    52: (2_796, 10.07, 3_728, 4_143, 14.92, 5_525),
    53: (2_857, 10.29, 3_810, 4_234, 15.25, 5_646),
    54: (2_919, 10.51, 3_891, 4_325, 15.57, 5_767),
    55: (2_980, 10.73, 3_973, 4_416, 15.90, 5_888),
    56: (3_041, 10.95, 4_055, 4_507, 16.23, 6_009),
    57: (3_103, 11.17, 4_138, 4_599, 16.56, 6_132),
    58: (3_162, 11.39, 4_216, 4_686, 16.87, 6_248),
    59: (3_220, 11.59, 4_294, 4_772, 17.18, 6_363),
    60: (3_275, 11.79, 4_367, 4_854, 17.48, 6_472),
    61: (3_329, 11.99, 4_439, 4_933, 17.76, 6_578),
    62: (3_383, 12.18, 4_510, 5_013, 18.05, 6_684),
    63: (3_298, 11.87, 4_397, 4_888, 17.60, 6_517),
    64: (3_214, 11.57, 4_285, 4_762, 17.15, 6_350),
    65: (3_129, 11.27, 4_172, 4_637, 16.70, 6_183),
    66: (3_044, 10.96, 4_059, 4_512, 16.24, 6_015),
}
# Millésime de la DEMANDE -> barème. Un millésime absent n'est jamais extrapolé : à défaut
# d'arrêté, le barème de l'année précédente demeure (art. D351-8 ; la circulaire de l'année
# le confirme, elle s'ajoute alors ici), et le calcul le dit (`millesime_du_rachat`).
BAREMES = {2026: BAREME_2026}


def millesime_du_rachat(annee: int) -> int | None:
    """Le millésime retenu pour une demande de `annee` : celui de l'année si son barème et son
    plafond de la sécurité sociale sont chargés, sinon le dernier publié qui la précède ; None
    avant le premier."""
    return millesime_publie(set(BAREMES) & set(PASS_ANNUEL), annee)


def note_millesime_rachat(retenu: int, annee: int) -> str | None:
    """La phrase qui dit le millésime retenu quand ce n'est pas celui de la demande."""
    if retenu == annee:
        return None
    return (
        f"Barème des demandes et plafond de la sécurité sociale de {retenu} appliqués, ceux "
        f"de {annee} ne sont pas encore publiés."
    )


@dataclass(frozen=True)
class CoutRachat:
    age: int
    option: str
    tranche: int  # 1, 2 ou 3
    revenu_moyen: float
    seuil_bas: float
    seuil_haut: float
    cout_par_trimestre: float
    # Le millésime du barème appliqué.
    annee: int | None = None


def cout_par_trimestre(*, age: int, revenu_moyen: float, option: str, annee: int) -> CoutRachat | None:
    """Le versement pour un trimestre, ou None (âge hors de 20 à 66 ans, barème ou plafond
    de l'année non chargés, option inconnue)."""
    bareme = BAREMES.get(annee)
    pass_annuel = PASS_ANNUEL.get(annee)
    if bareme is None or pass_annuel is None or option not in OPTIONS or age not in bareme:
        return None
    ligne = bareme[age][:3] if option == "taux_seul" else bareme[age][3:]
    bas, haut = round(pass_annuel * 0.75, 2), float(pass_annuel)
    revenu = max(0.0, float(revenu_moyen or 0.0))
    if revenu <= bas:
        tranche, cout = 1, ligne[0]
    elif revenu <= haut:
        tranche, cout = 2, revenu * ligne[1] / 100
    else:
        tranche, cout = 3, ligne[2]
    return CoutRachat(age, option, tranche, round(revenu, 2), bas, haut, round(float(cout), 2), annee)


@dataclass(frozen=True)
class ResultatRachat:
    cout: CoutRachat
    trimestres: int
    cout_total: float
    # Le gain (sans carrière qui se projette : None, le coût et l'économie restent).
    date_depart: date | None
    age_depart: tuple[int, int] | None
    pension_nette_sans: float | None
    pension_nette_avec: float | None
    pension_brute_sans: float | None
    pension_brute_avec: float | None
    gain_net_annuel: float | None
    gain_brut_annuel: float | None
    economie_impot: float | None
    cout_net: float
    annees_recuperation: float | None
    decote_sans: int | None
    decote_avec: int | None
    trimestres_sans: int | None
    trimestres_avec: int | None
    hypotheses: tuple[str, ...]


def simuler_rachat(
    *,
    trimestres: int,
    option: str,
    revenu_moyen: float,
    jour: date,
    naissance: date,
    projection_kwargs: dict,
    revenu_imposable: float | None = None,
    nombre_parts: float | None = None,
    situation: str | None = None,
    annee_revenus: int | None = None,
    domicile: str | None = None,
) -> ResultatRachat | None:
    """Le coût, le gain de pension au départ retenu, l'économie d'impôt et la durée de
    récupération d'un rachat. `projection_kwargs` : les arguments de
    `projection_carriere.projeter` (la carrière), sans les trimestres rachetés. None :
    rachat hors barème, ou carrière qui ne se projette pas."""
    from calculateurs_charlie.retraite.dates import age_a
    from calculateurs_charlie.retraite.projection_carriere import projeter

    n = max(0, min(int(trimestres), RACHAT_TRIMESTRES_MAX))
    if n == 0:
        return None
    retenu = millesime_du_rachat(jour.year)
    if retenu is None:
        return None
    cout = cout_par_trimestre(age=age_a(naissance, jour)[0], revenu_moyen=revenu_moyen, option=option, annee=retenu)
    if cout is None:
        return None
    total = round(cout.cout_par_trimestre * n, 2)
    economie = _economie_d_impot(total, revenu_imposable, nombre_parts, situation, annee_revenus, domicile)
    cout_net = round(total - (economie or 0.0), 2)
    # LE GAIN SUR LA CARRIÈRE QUI SE PROJETTE ; sans elle, le coût et l'économie se donnent
    # seuls (on ne bloque rien) et le gain se tait.
    d_sans = d_avec = None
    if projection_kwargs.get("periodes"):
        sans = projeter(naissance=naissance, jour=jour, **projection_kwargs)
        avec = projeter(
            naissance=naissance, jour=jour, trimestres_rachetes=n,
            rachat_taux_et_duree=option == "taux_duree", **projection_kwargs,
        )
        if sans is not None and avec is not None:
            d_sans = sans.depart_principal
            d_avec = next((x for x in avec.departs if x.date_depart == d_sans.date_depart), None)
            if d_avec is None:
                d_sans = None
    gain_net = None if d_sans is None else round(d_avec.net_annuel - d_sans.net_annuel, 2)
    recuperation = round(cout_net / gain_net, 1) if gain_net and gain_net > 0 else None
    hypotheses = [
        f"Coût : {SOURCE_RACHAT} ; âge à la demande, moyenne des salaires ou revenus des trois "
        "dernières années, option choisie.",
        f"Gain : la pension projetée sur la carrière déclarée, avec et sans les {n} trimestres, au "
        "même départ ; en euros d'aujourd'hui.",
        "Récupération : le coût net de l'économie d'impôt, divisé par le gain net annuel, sans "
        "revalorisation ni actualisation.",
        "Le rachat des caisses libérales, de la fonction publique et des complémentaires n'est pas "
        "chiffré ici : chaque caisse a son barème.",
    ]
    if economie is not None:
        hypotheses.append(f"Économie d'impôt : {SOURCE_DEDUCTION}, l'impôt du foyer recalculé au barème.")
    # Le millésime retenu, en tête quand ce n'est pas celui de la demande.
    note = note_millesime_rachat(retenu, jour.year)
    if note:
        hypotheses.insert(0, note)
    def de(x, attribut):
        return None if x is None else getattr(x, attribut)

    return ResultatRachat(
        cout=cout, trimestres=n, cout_total=total, date_depart=de(d_sans, "date_depart"),
        age_depart=de(d_sans, "age"), pension_nette_sans=de(d_sans, "net_annuel"),
        pension_nette_avec=de(d_avec, "net_annuel"), pension_brute_sans=de(d_sans, "brut_annuel"),
        pension_brute_avec=de(d_avec, "brut_annuel"), gain_net_annuel=gain_net,
        gain_brut_annuel=None if d_sans is None else round(d_avec.brut_annuel - d_sans.brut_annuel, 2),
        economie_impot=economie, cout_net=cout_net, annees_recuperation=recuperation,
        decote_sans=de(d_sans, "decote_trimestres"), decote_avec=de(d_avec, "decote_trimestres"),
        trimestres_sans=de(d_sans, "trimestres"), trimestres_avec=de(d_avec, "trimestres"),
        hypotheses=tuple(hypotheses),
    )


def _economie_d_impot(montant, revenu_imposable, parts, situation, annee, domicile) -> float | None:
    """L'impôt du foyer sans et avec la déduction du versement, au barème ; None quand le
    revenu imposable, les parts ou le millésime manquent."""
    from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu, millesimes_impot

    if revenu_imposable is None or parts is None:
        return None
    if annee is None or annee not in millesimes_impot():
        annee = max(millesimes_impot())
    commun = {"nombre_parts": parts, "annee_revenus": annee, "situation": situation or ("couple" if parts >= 2 else "celibataire"), "domicile": domicile}
    sans = calculer_impot_revenu(revenu_imposable=revenu_imposable, **commun)
    avec = calculer_impot_revenu(revenu_imposable=max(0.0, revenu_imposable - montant), **commun)
    if sans is None or avec is None:
        return None
    return round(max(0.0, sans.impot_du - avec.impot_du), 2)
