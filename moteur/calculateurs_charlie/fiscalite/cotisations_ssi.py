"""Cotisations sociales d'un travailleur indépendant (artisan, commerçant) affilié à la SSI.

SERT AU LOUEUR EN MEUBLÉ PROFESSIONNEL. Ses recettes dépassent 23 000 EUR et ses autres
revenus d'activité (CGI, art. 155, IV) : il relève de la sécurité sociale des
indépendants (CSS, art. L613-1) et son bénéfice supporte les cotisations et contributions
des artisans et commerçants au lieu des prélèvements sociaux du patrimoine.

LE BARÈME DEPUIS LES REVENUS 2025 (réforme de l'assiette, LFSS 2024 art. 18, loi
n° 2023-1250 ; barèmes du décret n° 2024-688 du 5 juillet 2024), relu le 2026-10-08 sur
urssaf.fr (« Taux de cotisations - Artisan, commerçant et profession libérale non
réglementée », mise à jour du 27 février 2026 ; « Réforme de l'assiette sociale et du
barème des cotisations sociales », mise à jour du 7 mai 2026) et au code :
- UNE ASSIETTE UNIQUE pour les cotisations et la CSG-CRDS : le revenu brut (recettes moins
  charges, cotisations sociales NON déduites) diminué d'un abattement de 26 %, borné entre
  1,76 % et 130 % du PASS (CSS, art. D136-5, version du 07/07/2024) ;
- maladie-maternité : taux progressif selon l'assiette (CSS, art. D621-2) : 0 % sous 20 %
  du PASS, puis linéaire de 0 à 1,5 % (40 %), 4 % (60 %), 6,5 % (110 %), 7,7 % (200 %),
  8,5 % (300 %), appliqué dans la limite de 3 PASS ; 6,5 % au-delà (art. D621-1). En
  OUTRE-MER (hors Mayotte), 8,5 % sans progressivité dans la limite de 3 PASS ;
- indemnités journalières : 0,5 % dans la limite de 5 PASS, assiette minimale 40 % du PASS ;
- retraite de base : 17,87 % dans la limite du PASS, 0,72 % au-delà ; assiette minimale
  450 SMIC horaires (SMIC au 1er janvier de l'année) ;
- retraite complémentaire : 8,1 % dans la limite du PASS, 9,1 % de 1 à 4 PASS ;
- invalidité-décès : 1,3 % dans la limite du PASS, assiette minimale 11,5 % du PASS ;
- allocations familiales : 0 % sous 110 % du PASS, linéaire jusqu'à 3,1 % à 140 %, 3,1 %
  au-delà ; en outre-mer, 3,1 % sur toute l'assiette ;
- CSG-CRDS : 9,7 % de l'assiette, dont 6,8 % déductibles de l'impôt et 2,9 % non ;
- contribution à la formation professionnelle : 0,25 % du PASS (commerçant).

LE DÉFICIT. Une assiette nulle ou négative ne supprime pas tout : les cotisations
minimales restent dues (indemnités journalières, retraite de base, invalidité-décès,
formation professionnelle), soit 1 255 EUR en 2026 ; maladie, allocations familiales,
retraite complémentaire et CSG-CRDS tombent à zéro.

CE QUI N'EST PAS CALCULÉ, ET DIT PAR L'APPELANT :
- MAYOTTE, qui a son propre régime : refusé (None) ;
- les EXONÉRATIONS ET ABATTEMENTS PROPRES À L'OUTRE-MER (début d'activité, régime de
  croisière) : ils ne font que réduire, le montant rendu est donc un MAJORANT ;
- l'Acre, la première et la deuxième année d'activité (bases forfaitaires), le
  conjoint collaborateur, le cumul avec le RSA ou la prime d'activité.

CONTRÔLÉ contre le moteur public de l'URSSAF (`modele-ti`, règles de mon-entreprise)
sur des revenus de 0 à 250 000 EUR, métropole et outre-mer, 2025 et 2026
(tests/fiscalite/test_cotisations_ssi.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.per_deduction import PASS

ZONES = ("metropole", "outre_mer")

# Le SMIC horaire brut au 1er janvier, qui fixe l'assiette minimale de la retraite de base
# (450 heures) : 11,88 EUR depuis le 01/11/2024 (décret n° 2024-951 du 23 octobre 2024),
# 12,02 EUR au 01/01/2026 (décret n° 2025-1228 du 17 décembre 2025) ; relus le 2026-10-08
# (urssaf.fr : assiette minimale 2026 de 5 409 EUR = 450 x 12,02) ; 12,51 EUR au 01/01/2027, le
# montant du 01/12/2026 (décret n° 2026-1082) que rien ne change au 1er janvier.
_SMIC_HORAIRE_1ER_JANVIER: dict[int, float] = {2025: 11.88, 2026: 12.02, 2027: 12.51}

# Le barème réformé vaut pour les revenus 2025 et suivants ; un millésime n'existe que si
# son PASS et son SMIC du 1er janvier sont chargés. Pas d'extrapolation.
_MILLESIMES = tuple(sorted(a for a in _SMIC_HORAIRE_1ER_JANVIER if a in PASS and a >= 2025))

_ABATTEMENT_PCT = 26.0
_ABATTEMENT_PLANCHER_PASS = 0.0176
_ABATTEMENT_PLAFOND_PASS = 1.30

# Maladie-maternité (D621-2) : (seuil en PASS, taux en %) ; linéaire entre deux points.
_MALADIE_POINTS = ((0.2, 0.0), (0.4, 1.5), (0.6, 4.0), (1.1, 6.5), (2.0, 7.7), (3.0, 8.5))
_MALADIE_TAUX_OUTRE_MER = 8.5
_MALADIE_LIMITE_PASS = 3.0
_MALADIE_AU_DELA = 6.5

_IJ_TAUX = 0.5
_IJ_MIN_PASS, _IJ_MAX_PASS = 0.40, 5.0

_RB_TAUX_T1, _RB_TAUX_T2 = 17.87, 0.72
_RB_HEURES_SMIC = 450

_RCI_TAUX_T1, _RCI_TAUX_T2 = 8.1, 9.1
_RCI_MAX_PASS = 4.0

_ID_TAUX = 1.3
_ID_MIN_PASS = 0.115

_AF_POINTS = ((1.1, 0.0), (1.4, 3.1))
_AF_TAUX_OUTRE_MER = 3.1

_CSG_DEDUCTIBLE, _CSG_CRDS_NON_DEDUCTIBLE = 6.8, 2.9
_CFP_COMMERCANT = 0.25


@dataclass(frozen=True)
class CotisationsSsi:
    annee: int
    zone: str
    revenu_brut: float
    assiette: float
    maladie_maternite: float
    indemnites_journalieres: float
    retraite_base: float
    retraite_complementaire: float
    invalidite_deces: float
    allocations_familiales: float
    csg_crds: float
    csg_crds_non_deductible: float
    formation_professionnelle: float
    total: float
    # Ce que l'impôt sur le revenu déduit du bénéfice : tout, sauf la CSG non déductible
    # et la CRDS (CGI, art. 154 quinquies).
    deductible: float
    minimales: bool  # l'assiette est sous un plancher : une cotisation minimale joue


def millesimes_ssi() -> tuple[int, ...]:
    return _MILLESIMES


def _lineaire(x: float, points: tuple[tuple[float, float], ...]) -> float:
    """Le taux (en %) aux seuils `points` (en PASS), linéaire entre deux, plat aux bords."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, t0), (x1, t1) in zip(points, points[1:]):
        if x <= x1:
            return t0 + (t1 - t0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def assiette_sociale(revenu_brut: float, annee: int) -> float | None:
    """Le revenu brut abattu de 26 %, abattement borné à [1,76 % ; 130 %] du PASS."""
    p = PASS.get(annee)
    if p is None:
        return None
    if revenu_brut <= 0:
        return 0.0
    abattement = min(max(revenu_brut * _ABATTEMENT_PCT / 100.0, _ABATTEMENT_PLANCHER_PASS * p), _ABATTEMENT_PLAFOND_PASS * p)
    return max(0.0, revenu_brut - abattement)


def calculer_cotisations_ssi(
    revenu_brut: float,
    annee: int,
    zone: str = "metropole",
) -> CotisationsSsi | None:
    """Les cotisations et contributions annuelles d'un commerçant, ou None si le millésime
    n'est pas chargé ou la zone pas couverte (Mayotte)."""
    if annee not in _MILLESIMES or zone not in ZONES:
        return None
    a = assiette_sociale(revenu_brut, annee)
    assert a is not None
    return _sur_assiette(a, annee, zone, revenu_brut)


def cotisations_ssi_sur_assiette(
    assiette: float,
    annee: int,
    zone: str = "metropole",
) -> CotisationsSsi | None:
    """Les mêmes cotisations, depuis l'ASSIETTE déjà abattue (CSS, art. L136-3, III) :
    l'exonération propre à l'outre-mer se chiffre sur le revenu d'activité de l'article
    L131-6, qui est cette assiette (`exonerations_ssi_outre_mer`)."""
    if annee not in _MILLESIMES or zone not in ZONES:
        return None
    return _sur_assiette(max(0.0, assiette), annee, zone, None)


def _sur_assiette(a: float, annee: int, zone: str, revenu_brut: float | None) -> CotisationsSsi:
    p = PASS[annee]
    x = a / p
    outre_mer = zone == "outre_mer"

    # Les taux progressifs arrondis au centième de point, comme le moteur public de
    # l'URSSAF (le décret ne fixe pas d'arrondi ; l'écart est de quelques euros).
    taux_maladie = _MALADIE_TAUX_OUTRE_MER if outre_mer else round(_lineaire(x, _MALADIE_POINTS), 2)
    maladie = (
        taux_maladie * min(a, _MALADIE_LIMITE_PASS * p) + _MALADIE_AU_DELA * max(0.0, a - _MALADIE_LIMITE_PASS * p)
    ) / 100.0
    ij = _IJ_TAUX / 100.0 * min(max(a, _IJ_MIN_PASS * p), _IJ_MAX_PASS * p)
    rb_min = _RB_HEURES_SMIC * _SMIC_HORAIRE_1ER_JANVIER[annee]
    a_rb = max(a, rb_min)
    rb = (_RB_TAUX_T1 * min(a_rb, p) + _RB_TAUX_T2 * max(0.0, a_rb - p)) / 100.0
    rci = (_RCI_TAUX_T1 * min(a, p) + _RCI_TAUX_T2 * min(max(0.0, a - p), (_RCI_MAX_PASS - 1.0) * p)) / 100.0
    inv = _ID_TAUX / 100.0 * min(max(a, _ID_MIN_PASS * p), p)
    taux_af = _AF_TAUX_OUTRE_MER if outre_mer else round(_lineaire(x, _AF_POINTS), 2)
    af = taux_af / 100.0 * a
    csg = (_CSG_DEDUCTIBLE + _CSG_CRDS_NON_DEDUCTIBLE) / 100.0 * a
    csg_nd = _CSG_CRDS_NON_DEDUCTIBLE / 100.0 * a
    cfp = _CFP_COMMERCANT / 100.0 * p
    total = maladie + ij + rb + rci + inv + af + csg + cfp
    minimales = a < max(_IJ_MIN_PASS * p, rb_min, _ID_MIN_PASS * p)

    def r(v: float) -> float:
        return round(v, 2)

    return CotisationsSsi(
        annee=annee,
        zone=zone,
        revenu_brut=r(a if revenu_brut is None else revenu_brut),
        assiette=r(a),
        maladie_maternite=r(maladie),
        indemnites_journalieres=r(ij),
        retraite_base=r(rb),
        retraite_complementaire=r(rci),
        invalidite_deces=r(inv),
        allocations_familiales=r(af),
        csg_crds=r(csg),
        csg_crds_non_deductible=r(csg_nd),
        formation_professionnelle=r(cfp),
        total=r(total),
        deductible=r(total - csg_nd),
        minimales=minimales,
    )
