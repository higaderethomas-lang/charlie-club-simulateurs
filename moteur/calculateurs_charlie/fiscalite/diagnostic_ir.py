"""Le DIAGNOSTIC de l'impôt sur le revenu : des revenus déclarés à l'impôt net.

`impot_revenu` part du revenu net imposable de l'avis ; ce module remonte aux revenus déclarés.

Chaque revenu entre DÉJÀ QUALIFIÉ par la case où il est déclaré (salaire, pension, revenu foncier
net, bénéfice net). Le module applique les déductions et abattements que la loi attache à chaque
case (art. 83, 3° ; 158, 5, a ; 157 bis ; 158, 3, 2° ; 156, II), jamais une qualification.

L'ORDRE DE L'AVIS, vérifié ligne à ligne au simulateur officiel (simulateur-ir-ifi.impots.gouv.fr)
:
1. revenus catégoriels nets (déduction de 10 % ou frais réels par salarié, abattement de 10 % des
pensions par pensionné et plafonné par foyer, chaque déduction arrondie à l'euro), revenu brut
global, déficit foncier imputable ;
2. charges déductibles (pensions alimentaires, épargne retraite dans la limite du plafond, CSG
déductible), revenu net global, abattement des personnes âgées ou invalides, revenu net imposable
;
3. droits simples : barème, plafonnement du quotient familial (`quotient_familial`), système du
quotient pour les revenus exceptionnels (art. 163-0 A : un quart ajouté au revenu, la cotisation
supplémentaire multipliée par quatre) ; puis les réductions complémentaires du quotient (197, I,
2), la réfaction outre-mer (197, I, 3) et la décote (197, I, 4), qui s'appliquent à l'impôt des
revenus au quotient compris (BOFiP BOI-IR-LIQ-20-20-30-20260407 § 10) ;
4. réductions d'impôt, plafond propre des réductions outre-mer (199 undecies D, dans
`reductions_credits`), plafonnement global, contribution exceptionnelle sur les hauts revenus,
prélèvement forfaitaire de 12,8 % sur les revenus mobiliers qui n'ont pas opté pour le barème (les
réductions ne s'y imputent pas), contribution différentielle sur les hauts revenus, crédits
d'impôt.

LA CSG DÉDUCTIBLE DE L'OPTION POUR LE BARÈME (art. 154 quinquies, II ; brochure pratique de
l'impôt sur le revenu 2026, impots.gouv.fr, p. 226 et « Principales nouveautés » : « Le taux de
CSG déductible reste à 6,8 % » après la hausse de la LFSS 2026, art. 12 ; relu le 2026-10-08).
Sous l'option, la CSG est déductible pour 6,8 points :
- l'ANNÉE MÊME pour les revenus mobiliers prélevés à la source par l'établissement payeur (ligne
  2BH : dividendes, intérêts) ; vérifié au simulateur officiel le 2026-10-08 : 10 000 EUR de
  dividendes au barème, 680 EUR de « CSG déductible » ;
- l'ANNÉE SUIVANTE pour ce qui passe par le rôle (plus-values mobilières, revenus d'un payeur
  étranger) : la CSG de l'avis 2026 se déduit des revenus 2026 ; le diagnostic l'annonce et en
  estime l'effet au taux marginal du foyer. Sans l'option, aucune CSG des revenus mobiliers n'est
  déductible.

LA CONTRIBUTION DIFFÉRENTIELLE SUR LES HAUTS REVENUS (art. 224, créée par la loi 2025-127, art.
10, prorogée par la loi 2026-103, art. 2, jusqu'à l'année où le déficit public passe sous 3 % du
PIB ; BOFiP BOI-IR-CDHR-10-20260630, relu le 2026-10-08) : un impôt minimal de 20 % du revenu de
référence au-delà de 250 000 EUR (500 000 EUR pour un couple), avec sa décote,
`hauts_revenus.calculer_cdhr`. Ce module lui donne ses termes :
- le revenu de référence : le revenu fiscal de référence sans l'abattement de 40 % des dividendes
  (II, 2°), les revenus exceptionnels pour leur montant entier ;
- l'impôt imputé : l'impôt sur le revenu après réductions et crédits, le prélèvement de 12,8 %
  compris, MAJORÉ des réductions que l'art. 224, IV, A, 2° neutralise (outre-mer, souscriptions
  PME, FCPI, FIP, ESUS, Pinel), dans la limite de l'impôt dû avant elles ; la CEHR ; 1 500 EUR par
  personne à charge et 12 500 EUR pour un couple. Vérifié au simulateur officiel le 2026-10-08
  (dix foyers, dont la Martinique avec Girardin plafonné). Un acompte de 95 % se verse du 1er au
  15 décembre de l'année des revenus (BOI-IR-CDHR-30-20260630 § 40 à 50).

CE QUI N'EST PAS CALCULÉ, et se dit : le traitement des revenus exceptionnels propre à la
contribution différentielle (pour le quart, sur demande, BOI-IR-CDHR-20), les plus-values à
abattement pour durée de détention, les revenus de source étrangère, la mutualisation des plafonds
d'épargne retraite.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from calculateurs_charlie.fiscalite.frais_professionnels import _BORNES as _BORNES_SALAIRES
from calculateurs_charlie.fiscalite.hauts_revenus import ResultatCdhr, calculer_cdhr, calculer_cehr
from calculateurs_charlie.fiscalite.impot_revenu import (
    _DECOTE,
    _REFACTION_OUTRE_MER,
    _TAUX_DECOTE,
    DOMICILES,
    SEUIL_RECOUVREMENT,
)
from calculateurs_charlie.fiscalite.quotient_familial import (
    Composition,
    DroitsSimples,
    QuotientFamilial,
    droits_simples,
    millesimes_quotient,
    quotient_familial,
)
from calculateurs_charlie.fiscalite.revenus_fonciers import (
    ABATTEMENT_MICRO_PCT,
    PLAFOND_MICRO_FONCIER,
    PLAFOND_DEFICIT_GLOBAL,
    PLAFOND_DEFICIT_RENOVATION,
    plafond_deficit_global,
)
from calculateurs_charlie.fiscalite.reductions_credits import (
    Depenses,
    ResultatNiches,
    calculer_niches,
    millesimes_niches,
)
from calculateurs_charlie.fiscalite.rente_viagere import (
    abattement_pension,
    millesimes_abattement_pension,
    plafond_toutes_pensions,
)
from calculateurs_charlie.texte.formats_fr import arrondi_half_up, euro

# Abattement de 10 % des pensions (art. 158, 5, a) : minimum par pensionné, maximum par foyer.
# Revenus 2025 : LEGIARTI000054373673 (version en vigueur depuis le 2026-07-01, décret 2026-562
# pris en conséquence de la loi 2026-103, art. 4), relu le 2026-10-08. (plancher, plafond), lus
# dans `rente_viagere.abattement_pension`, la seule table.
_PENSIONS: dict[int, tuple[float, float]] = {
    annee: (plancher, plafond)
    for annee in millesimes_abattement_pension()
    for plafond, plancher in (abattement_pension(annee),)
}
# Pension alimentaire versée à un enfant majeur (art. 156, II, 2° renvoyant à l'art. 196
# B) : plafond par enfant. Revenus 2025 : LEGIARTI000053542632, relu le 2026-10-08.
# Revenus 2026 : loi de finances pour 2027, art. 2 ; service-public F2, vérifiée le 01/01/2027.
_PENSION_ENFANT_MAJEUR: dict[int, float] = {2025: 6_855.0, 2026: 7_006.0}
# Abattement des personnes de plus de 65 ans ou invalides (art. 157 bis) : (seuil de
# revenu net global, abattement) par personne. Revenus 2025 : LEGIARTI000054373677.
_ABATTEMENT_AGES: dict[int, tuple[tuple[float, float], ...]] = {
    2025: ((17_670.0, 2_822.0), (28_430.0, 1_411.0)),
    # Service-public F34328, vérifiée le 01/01/2027.
    2026: ((18_059.0, 2_884.0), (29_055.0, 1_442.0)),
}
# Abattement de 40 % des dividendes imposés au barème (art. 158, 3, 2°).
_ABATTEMENT_DIVIDENDES = 0.40
# Prélèvement forfaitaire unique, part impôt sur le revenu (art. 200 A, 1, A, 1°).
_PFU_IR = 0.128
# Part de la CSG déductible sous l'option pour le barème (art. 154 quinquies, II), en
# points : 6,8 points sur 9,2 jusqu'aux revenus 2024 ; « Le taux de CSG déductible reste
# à 6,8 % » malgré la CSG portée à 10,6 % par la LFSS 2026, art. 12 (brochure pratique de
# l'impôt sur le revenu 2026, Principales nouveautés, relue le 2026-10-08).
# Revenus 2026 : l'art. 154 quinquies n'est pas modifié par la loi de finances pour 2027.
_CSG_DEDUCTIBLE_POINTS: dict[int, float] = {2025: 6.8, 2026: 6.8}
# Les réductions que la contribution différentielle neutralise (art. 224, IV, A, 2° ;
# BOFiP BOI-IR-CDHR-10-20260630 § 270 à 290, relu le 2026-10-08) parmi les lignes de
# `reductions_credits`. Les dons n'y entrent qu'à compter des revenus 2026.
_CDHR_REDUCTIONS_2025 = frozenset({
    "fcpi", "fcpi_majore", "fip_outre_mer_corse", "pme", "esus", "pinel",
    "pinel_outre_mer", "girardin_industriel", "logement_social_outre_mer",
    "outre_mer_logement",
})
_CDHR_REDUCTIONS_NEUTRALISEES: dict[int, frozenset[str]] = {
    2025: _CDHR_REDUCTIONS_2025,
    2026: _CDHR_REDUCTIONS_2025 | {"dons", "dons_aide"},
}
# Acompte de la contribution différentielle : 95 % de la contribution estimée, versé du
# 1er au 15 décembre de l'année des revenus (loi 2025-127, art. 10, III ; BOFiP
# BOI-IR-CDHR-30-20260630 § 40 à 50, relu le 2026-10-08).
_CDHR_ACOMPTE = 0.95
# Système du quotient (art. 163-0 A).
_COEFFICIENT_QUOTIENT = 4.0
# Déficit foncier imputable sur le revenu global (art. 156, I, 3°) : au-delà, le texte reporte
# l'excédent sur les revenus fonciers des dix années suivantes.
# - dépenses de rénovation saisies (zéro compris) : limite exacte de l'année ;
# - dépenses non saisies : le champ est la case 4BC, que le foyer remplit lui-même après la limite
#   ; le déclaré passe jusqu'à la limite LÉGALE la plus haute de l'année (21 400 EUR les années de
#   la mesure, 10 700 sinon), signalé au-dessus de 10 700. Le simulateur officiel impute ainsi 15
#   000 EUR déclarés en 4BC ;
# - l'excédent n'est jamais perdu : il est dit reportable dix ans sur les revenus fonciers.
_DEFICIT_FONCIER_ORDINAIRE = PLAFOND_DEFICIT_GLOBAL


def millesimes_diagnostic() -> tuple[int, ...]:
    return tuple(
        sorted(
            set(millesimes_quotient()) & set(millesimes_niches()) & set(_PENSIONS)
            & set(_BORNES_SALAIRES) & set(_ABATTEMENT_AGES) & set(_DECOTE)
            & set(_CSG_DEDUCTIBLE_POINTS) & set(_CDHR_REDUCTIONS_NEUTRALISEES)
        )
    )


@dataclass(frozen=True)
class Declaration:
    """Ce qui est déclaré du foyer. Tout montant absent vaut zéro."""

    annee_revenus: int
    composition: Composition
    domicile: str = "metropole"
    salaires_1: float = 0.0
    frais_reels_1: float = 0.0
    salaires_2: float = 0.0
    frais_reels_2: float = 0.0
    pensions_1: float = 0.0
    pensions_2: float = 0.0
    # Ce qui, dans les deux montants ci-dessus, n'est pas une retraite (invalidité, pension
    # alimentaire perçue) : depuis les revenus 2026, seules les retraites ont le plafond de 1 000 EUR.
    pensions_hors_retraite: float = 0.0
    # Retraite perçue en 2025 et impôt sur les revenus 2025 inférieur à 61 EUR : ancien plafond.
    pensions_ancien_plafond: bool = False
    benefices: float = 0.0  # BIC, BNC, BA nets imposables
    revenus_fonciers: float = 0.0  # nets imposables
    # LES LOYERS BRUTS AU MICRO-FONCIER : le calcul retire l'abattement de 30 % (art. 32 du CGI,
    # 15 000 EUR de recettes au plus).
    loyers_micro_foncier: float = 0.0
    deficit_foncier: float = 0.0  # imputable sur le revenu global (case 4BC)
    # Dépenses de rénovation énergétique qui relèvent la limite du déficit foncier
    # (art. 156, I, 3°) ; None : non saisies (voir `_DEFICIT_FONCIER_ORDINAIRE`).
    depenses_renovation_energetique: float | None = None
    dividendes: float = 0.0
    autres_revenus_mobiliers: float = 0.0  # intérêts et autres produits de placement
    plus_values_mobilieres: float = 0.0  # nettes, imposables (par voie de rôle)
    option_bareme: bool = False
    # Revenus mobiliers versés sans prélèvements sociaux à la source (payeur étranger) :
    # leur CSG passe par le rôle et ne se déduit que l'année suivante.
    revenus_mobiliers_sans_ps_a_la_source: bool = False
    autres_revenus: float = 0.0
    revenus_exceptionnels: float = 0.0
    pensions_enfants_majeurs: float = 0.0
    enfants_majeurs_aides: int = 0
    autres_pensions_alimentaires: float = 0.0
    versements_per: float = 0.0
    plafond_per: float | None = None
    csg_deductible: float = 0.0
    autres_charges: float = 0.0
    # Les déclarants : année de naissance (l'abattement de l'art. 157 bis et la
    # majoration du plafond de l'emploi à domicile valent à 65 ans révolus au 31 décembre
    # de l'année des revenus, soit nés en 1960 au plus tard pour 2025 : vérifié au
    # simulateur officiel), invalidité ou ancien combattant (cases P, F, W, S), qui donne
    # une demi-part et l'abattement.
    naissance_1: int | None = None
    naissance_2: int | None = None
    invalide_1: bool = False
    invalide_2: bool = False
    depenses: Depenses = field(default_factory=Depenses)
    prelevement_verse: float = 0.0
    revenu_fiscal_reference: float | None = None


@dataclass(frozen=True)
class LigneRevenu:
    libelle: str
    brut: float
    deduction: float
    net: float
    detail: str = ""


@dataclass(frozen=True)
class ResultatDiagnostic:
    annee_revenus: int
    domicile: str
    situation: str
    quotient: QuotientFamilial
    revenus: tuple[LigneRevenu, ...]
    revenu_brut_global: float
    charges_deductibles: float
    per_deduit: float
    revenu_net_global: float
    abattement_ages: float
    revenu_net_imposable: float
    revenus_exceptionnels: float
    droits: DroitsSimples
    droits_quotient: float  # la part des revenus exceptionnels dans les droits simples
    droits_simples: float  # avec les revenus exceptionnels, avant compléments
    reduction_complementaire: float
    refaction_outre_mer: float
    decote: float
    impot_apres_decote: float
    niches: ResultatNiches
    plafonnement_niches: float
    cehr: float
    cdhr: float
    cdhr_detail: ResultatCdhr | None
    revenu_reference_cdhr: float
    acompte_cdhr: float
    csg_deductible_revenus_mobiliers: float  # déduite cette année (option barème)
    csg_deductible_annee_suivante: float  # se déduira des revenus de l'année suivante
    economie_csg_annee_suivante: float  # estimée au taux marginal du foyer
    revenu_fiscal_reference: float
    rfr_estime: bool
    pfu: float
    revenus_au_pfu: float
    impot_avant_credits: float
    non_recouvre: bool
    credits: float
    impot_net: float
    prelevement_verse: float
    solde: float
    tmi_pct: float
    taux_moyen_pct: float
    marge_tranche_suivante: float | None
    taux_suivant: float | None
    remarques: tuple[str, ...] = ()


def _e(x: float) -> float:
    return float(arrondi_half_up(x, 0))


def _pos(x: float | None) -> float:
    return max(0.0, float(x or 0.0))


def _salaires(brut: float, frais_reels: float, bornes) -> LigneRevenu | None:
    if brut <= 0:
        return None
    if frais_reels > 0:
        deduction = min(_e(frais_reels), brut)
        return LigneRevenu("Salaires", brut, deduction, brut - deduction, "frais réels")
    minimum, maximum = bornes
    dix = _e(brut * 0.10)
    deduction = min(max(dix, minimum), maximum, brut)
    detail = (
        "déduction forfaitaire au minimum" if dix < minimum
        else ("déduction forfaitaire plafonnée" if dix > maximum
              else "déduction forfaitaire de 10 %")
    )
    return LigneRevenu("Salaires", brut, deduction, brut - deduction, detail)


def _pensions(
    p1: float, p2: float, bornes, *, hors_retraite: float = 0.0, plafond_total: float | None = None,
    ancien_plafond: bool = False,
) -> list[LigneRevenu]:
    """L'abattement de 10 % : minimum par pensionné, puis plafond du foyer réparti
    au prorata (seul le total compte au revenu).

    `bornes` porte le plafond des retraites, `plafond_total` celui de toutes les pensions.
    `hors_retraite` se répartit entre les déclarants au prorata de leurs pensions."""
    minimum, maximum = bornes
    plafond_total = maximum if plafond_total is None else plafond_total
    abattements = []
    for p in (p1, p2):
        if p > 0:
            abattements.append(min(max(_e(p * 0.10), minimum), p))
        else:
            abattements.append(0.0)
    total = sum(abattements)
    if ancien_plafond or maximum >= plafond_total:
        maximum = plafond_total
    else:
        part = min(1.0, hors_retraite / (p1 + p2)) if p1 + p2 > 0 else 0.0
        maximum = min(plafond_total, min(maximum, total * (1 - part)) + total * part)
    if total > maximum + 0.5:
        abattements = [a * maximum / total for a in abattements]
        abattements[-1] = maximum - sum(abattements[:-1]) if abattements[-1] else abattements[-1]
    lignes = []
    for rang, (p, a) in enumerate(zip((p1, p2), abattements), start=1):
        if p > 0:
            a = _e(a)
            lignes.append(LigneRevenu(
                f"Pensions et retraites du déclarant {rang}", p, a, p - a,
                "abattement de 10 %" + (" plafonné" if total > maximum + 0.5 else ""),
            ))
    return lignes


def _droits(revenu: float, qf: QuotientFamilial, annee: int) -> DroitsSimples:
    return droits_simples(revenu, qf, annee)


def calculer_diagnostic(d: Declaration) -> ResultatDiagnostic | None:
    """Le diagnostic complet, ou None (millésime non écrit, domicile ou composition
    hors liste). Aucun champ n'est obligatoire au-delà de la situation et de l'année :
    un foyer sans revenu rend un impôt nul, qui est une réponse."""
    annee = d.annee_revenus
    if annee not in millesimes_diagnostic():
        return None
    domicile = d.domicile or "metropole"
    if domicile not in DOMICILES:
        return None
    couple = d.composition.situation == "couple"
    composition = d.composition
    if d.invalide_1 or d.invalide_2:
        composition = replace(
            composition, declarants_invalides=int(d.invalide_1) + int(d.invalide_2 and couple)
        )
    qf = quotient_familial(composition, annee)
    if qf is None:
        return None
    remarques: list[str] = list(qf.remarques)
    declarants = ((d.naissance_1, d.invalide_1), (d.naissance_2, d.invalide_2))[: 2 if couple else 1]
    seniors = sum(1 for n, _ in declarants if n is not None and annee - n >= 65)
    agees_ou_invalides = sum(
        1 for n, inv in declarants if inv or (n is not None and annee - n >= 65)
    )

    # 1. Les revenus catégoriels.
    revenus: list[LigneRevenu] = []
    for rang, (brut, frais) in enumerate(
        ((_pos(d.salaires_1), _pos(d.frais_reels_1)), (_pos(d.salaires_2), _pos(d.frais_reels_2))),
        start=1,
    ):
        l = _salaires(brut, frais, _BORNES_SALAIRES[annee])
        if l is not None:
            revenus.append(LigneRevenu(f"Salaires du déclarant {rang}", l.brut, l.deduction,
                                       l.net, l.detail))
    p1, p2 = _pos(d.pensions_1), _pos(d.pensions_2)
    plafond_total = plafond_toutes_pensions(annee)
    lignes_pensions = _pensions(
        p1, p2, _PENSIONS[annee], hors_retraite=_pos(d.pensions_hors_retraite),
        plafond_total=plafond_total, ancien_plafond=d.pensions_ancien_plafond,
    )
    revenus += lignes_pensions
    plafond_retraites = _PENSIONS[annee][1]
    if plafond_retraites < plafond_total and any("plafonné" in l.detail for l in lignes_pensions):
        if d.pensions_ancien_plafond:
            remarques.append(
                f"Abattement des pensions à l'ancien plafond de {euro(plafond_total)} : retraite "
                "perçue en 2025 et impôt sur les revenus 2025 inférieur à 61 € (loi de finances "
                "pour 2027, article 7)."
            )
        else:
            remarques.append(
                f"L'abattement de 10 % des retraites ne dépasse plus {euro(plafond_retraites)} par "
                "foyer depuis les revenus 2026 (loi de finances pour 2027, article 7). Une pension "
                "d'invalidité ou alimentaire y échappe, et le foyer qui touchait une retraite en "
                "2025 avec moins de 61 € d'impôt garde l'ancien plafond : deux champs le disent."
            )
    if d.benefices:
        revenus.append(LigneRevenu("Bénéfices (BIC, BNC, BA) nets", d.benefices, 0.0,
                                   d.benefices))
    if _pos(d.revenus_fonciers):
        revenus.append(LigneRevenu("Revenus fonciers nets", d.revenus_fonciers, 0.0,
                                   d.revenus_fonciers))
    micro = _pos(d.loyers_micro_foncier)
    if micro:
        abattement = _e(micro * ABATTEMENT_MICRO_PCT / 100.0)
        revenus.append(LigneRevenu("Loyers au micro-foncier", micro, abattement, micro - abattement,
                                   "abattement de 30 %"))
        if micro > PLAFOND_MICRO_FONCIER:
            remarques.append(
                f"Loyers de {euro(micro)} : au-delà de {euro(PLAFOND_MICRO_FONCIER)}, le "
                "micro-foncier ne s'applique pas, le régime réel s'impose (revenus fonciers "
                "nets à saisir)."
            )
        if _pos(d.revenus_fonciers) or _pos(d.deficit_foncier):
            remarques.append(
                "Micro-foncier et régime réel saisis ensemble : un foyer qui relève du réel "
                "pour un bien y déclare tous ses revenus fonciers."
            )
    dividendes, autres_rcm = _pos(d.dividendes), _pos(d.autres_revenus_mobiliers)
    plus_values = _pos(d.plus_values_mobilieres)
    revenus_au_pfu = 0.0
    csg_rcm = csg_n1 = 0.0
    if d.option_bareme:
        if dividendes:
            abat = _e(dividendes * _ABATTEMENT_DIVIDENDES)
            revenus.append(LigneRevenu("Dividendes (option pour le barème)", dividendes, abat,
                                       dividendes - abat, "abattement de 40 %"))
        if autres_rcm:
            revenus.append(LigneRevenu("Intérêts et produits de placement (barème)",
                                       autres_rcm, 0.0, autres_rcm))
        if plus_values:
            revenus.append(LigneRevenu("Plus-values mobilières (barème)", plus_values, 0.0,
                                       plus_values))
        # La CSG déductible, sur le montant brut (avant l'abattement de 40 %).
        points = _CSG_DEDUCTIBLE_POINTS[annee] / 100.0
        if d.revenus_mobiliers_sans_ps_a_la_source:
            csg_n1 = _e((dividendes + autres_rcm + plus_values) * points)
        else:
            csg_rcm = _e((dividendes + autres_rcm) * points)
            csg_n1 = _e(plus_values * points)
    else:
        revenus_au_pfu = dividendes + autres_rcm + plus_values
    if d.autres_revenus:
        revenus.append(LigneRevenu("Autres revenus imposables", d.autres_revenus, 0.0,
                                   d.autres_revenus))
    rbg = sum(l.net for l in revenus)
    deficit_declare = _pos(d.deficit_foncier)
    deficit = 0.0
    if deficit_declare:
        renovation = d.depenses_renovation_energetique
        if renovation is None:
            # Non saisies : la limite légale la plus haute de l'année (voir l'en-tête).
            plafond = plafond_deficit_global(annee, depenses_renovation_energetique=PLAFOND_DEFICIT_RENOVATION)
        else:
            plafond = plafond_deficit_global(annee, depenses_renovation_energetique=_pos(renovation))
        deficit = min(deficit_declare, plafond)
        if deficit_declare > plafond:
            remarques.append(
                f"Déficit foncier de {euro(deficit_declare)} : {euro(plafond)} s'imputent sur "
                f"le revenu global (limite de l'article 156, I, 3°), les "
                f"{euro(deficit_declare - plafond)} restants s'imputent sur les revenus "
                "fonciers des dix années suivantes."
            )
        if renovation is None and deficit > _DEFICIT_FONCIER_ORDINAIRE:
            remarques.append(
                f"Déficit foncier imputé au-delà de {euro(_DEFICIT_FONCIER_ORDINAIRE)} sans "
                "dépenses de rénovation énergétique saisies : la limite n'est portée à "
                f"{euro(PLAFOND_DEFICIT_RENOVATION)} qu'à concurrence de ces dépenses."
            )
        rbg -= deficit
    rbg = _e(rbg)

    # 2. Charges déductibles et revenu imposable.
    plafond_enfant = _PENSION_ENFANT_MAJEUR[annee]
    pensions_majeurs = _pos(d.pensions_enfants_majeurs)
    if pensions_majeurs:
        enfants = d.enfants_majeurs_aides if d.enfants_majeurs_aides and d.enfants_majeurs_aides > 0 else 1
        if not d.enfants_majeurs_aides:
            remarques.append("Pension à un enfant majeur sans nombre d'enfants : un enfant retenu.")
        pensions_majeurs = min(pensions_majeurs, plafond_enfant * enfants)
    per = _pos(d.versements_per)
    if per and d.plafond_per is not None:
        if per > d.plafond_per:
            remarques.append(
                f"Versements PER au-delà du plafond disponible : {euro(d.plafond_per)} déduits."
            )
        per = min(per, _pos(d.plafond_per))
    elif per:
        remarques.append("Versements PER déduits sans plafond saisi : vérifier le plafond de l'avis.")
    charges = pensions_majeurs + _pos(d.autres_pensions_alimentaires) + per + _pos(
        d.csg_deductible) + csg_rcm + _pos(d.autres_charges)
    rng = rbg - charges
    abattement = 0.0
    for seuil, montant in _ABATTEMENT_AGES[annee]:
        if rng <= seuil:
            abattement = montant * agees_ou_invalides
            break
    rni = _e(max(0.0, rng - abattement))
    abattement = min(abattement, max(0.0, rng))

    # 3. Droits simples, quotient, compléments, réfaction, décote.
    exceptionnels = _pos(d.revenus_exceptionnels)
    droits = _droits(rni, qf, annee)
    droits_quotient = 0.0
    if exceptionnels:
        avec_quart = _droits(rni + exceptionnels / _COEFFICIENT_QUOTIENT, qf, annee)
        droits_quotient = _COEFFICIENT_QUOTIENT * (avec_quart.droits - droits.droits)
    droits_totaux = droits.droits + droits_quotient
    complement = droits.reduction_complementaire
    impot = droits_totaux - complement
    refaction = 0.0
    if domicile != "metropole":
        taux, plafond = _REFACTION_OUTRE_MER[annee][domicile]
        refaction = _e(min(impot * taux / 100.0, plafond))
    impot -= refaction
    base_decote = _DECOTE[annee][1 if couple else 0]
    decote = _e(min(max(0.0, base_decote - _TAUX_DECOTE * impot), impot))
    impot_apres_decote = impot - decote

    # 4. Réductions, plafonnement, CEHR, PFU, crédits.
    enfants_maj = d.composition.enfants + 0.5 * d.composition.enfants_alternes
    niches = calculer_niches(
        d.depenses,
        annee_revenus=annee,
        impot_apres_decote=impot_apres_decote,
        revenu_imposable=rni,
        revenu_net_global=max(0.0, rng),
        couple=couple,
        enfants_a_charge=enfants_maj,
        personnes_plus_de_65_ans=seniors,
        revenu_plafond_outre_mer=max(0.0, rng) + exceptionnels,
    )
    if niches is None:
        return None
    remarques += niches.remarques
    impot_apres_reductions = impot_apres_decote - niches.reductions_imputees
    impot_apres_reductions += niches.excedent_plafonnement

    rfr_saisi = d.revenu_fiscal_reference
    rfr = (
        float(rfr_saisi) if rfr_saisi is not None and rfr_saisi > 0
        else rni + exceptionnels + revenus_au_pfu + per
        + (_e(dividendes * _ABATTEMENT_DIVIDENDES) if d.option_bareme else 0.0)
    )
    cehr = 0.0
    r_cehr = calculer_cehr(
        revenu_de_reference=rfr, situation="couple" if couple else "celibataire",
        annee_revenus=annee,
    )
    if r_cehr is not None:
        cehr = _e(r_cehr.montant)
    pfu = _e(revenus_au_pfu * _PFU_IR)

    # La contribution différentielle (art. 224) : 20 % du revenu de référence, moins
    # l'impôt déjà payé (réductions neutralisées réintégrées), la CEHR et les majorations.
    abattement_dividendes = _e(dividendes * _ABATTEMENT_DIVIDENDES) if d.option_bareme else 0.0
    rref = max(0.0, rfr - abattement_dividendes)
    impot_du = impot_apres_decote + pfu
    neutralisees = sum(
        l.impute for l in niches.lignes
        if not l.credit and l.cle in _CDHR_REDUCTIONS_NEUTRALISEES[annee]
    )
    impot_net_hors_contributions = impot_apres_reductions + pfu - niches.credits
    ir1 = max(0.0, min(impot_net_hors_contributions + neutralisees, impot_du))
    cdhr_detail = calculer_cdhr(
        revenu_de_reference=rref,
        situation="couple" if couple else "celibataire",
        impot_revenu=ir1,
        cehr=cehr,
        personnes_a_charge=d.composition.enfants + d.composition.enfants_alternes,
        annee_revenus=annee,
    )
    cdhr = _e(cdhr_detail.montant) if cdhr_detail is not None else 0.0
    if cdhr_detail is None and rref > 250_000:
        remarques.append(
            "Contribution différentielle sur les hauts revenus non calculée pour ce millésime."
        )
    acompte_cdhr = _e(cdhr * _CDHR_ACOMPTE)

    impot_avant_credits = impot_apres_reductions + cehr + pfu + cdhr
    non_recouvre = 0 < impot_avant_credits < SEUIL_RECOUVREMENT
    retenu = 0.0 if non_recouvre else impot_avant_credits
    impot_net = retenu - niches.credits
    solde = impot_net - _pos(d.prelevement_verse)

    # Tranche marginale, marge avant la suivante (sur le revenu ordinaire).
    tmi = droits.tranche_marginale
    marge, taux_suivant = _marge(rni, qf, annee, tmi)
    # La CSG des revenus passés par le rôle se déduira l'an prochain : son effet estimé
    # au taux marginal d'aujourd'hui (le barème de l'an prochain n'est pas connu).
    economie_n1 = _e(csg_n1 * tmi / 100.0)
    total_impose = rni + exceptionnels + revenus_au_pfu
    taux_moyen = (impot_avant_credits / total_impose * 100.0) if total_impose > 0 else 0.0

    return ResultatDiagnostic(
        annee_revenus=annee,
        domicile=domicile,
        situation=d.composition.situation,
        quotient=qf,
        revenus=tuple(revenus),
        revenu_brut_global=rbg,
        charges_deductibles=_e(charges),
        per_deduit=_e(per),
        revenu_net_global=_e(rng),
        abattement_ages=_e(abattement),
        revenu_net_imposable=rni,
        revenus_exceptionnels=exceptionnels,
        droits=droits,
        droits_quotient=_e(droits_quotient),
        droits_simples=_e(droits_totaux),
        reduction_complementaire=complement,
        refaction_outre_mer=refaction,
        decote=decote,
        impot_apres_decote=_e(impot_apres_decote),
        niches=niches,
        plafonnement_niches=niches.excedent_plafonnement,
        cehr=cehr,
        cdhr=cdhr,
        cdhr_detail=cdhr_detail,
        revenu_reference_cdhr=_e(rref),
        acompte_cdhr=acompte_cdhr,
        csg_deductible_revenus_mobiliers=csg_rcm,
        csg_deductible_annee_suivante=csg_n1,
        economie_csg_annee_suivante=economie_n1,
        revenu_fiscal_reference=_e(rfr),
        rfr_estime=not (rfr_saisi is not None and rfr_saisi > 0),
        pfu=pfu,
        revenus_au_pfu=revenus_au_pfu,
        impot_avant_credits=_e(impot_avant_credits),
        non_recouvre=non_recouvre,
        credits=niches.credits,
        impot_net=_e(impot_net),
        prelevement_verse=_e(_pos(d.prelevement_verse)),
        solde=_e(solde),
        tmi_pct=tmi,
        taux_moyen_pct=float(arrondi_half_up(taux_moyen, 1)),
        marge_tranche_suivante=marge,
        taux_suivant=taux_suivant,
        remarques=tuple(dict.fromkeys(remarques)),
    )


def _marge(rni: float, qf: QuotientFamilial, annee: int, tmi: float) -> tuple[float | None, float | None]:
    """Le revenu imposable qu'on peut encore ajouter avant que l'euro suivant change de
    taux (plafonnement du quotient compris), et ce taux. Le taux de l'euro marginal croît
    avec le revenu : une dichotomie à l'euro le trouve."""

    def taux(r: float) -> float:
        return droits_simples(r, qf, annee).tranche_marginale

    haut = max(rni, 1.0) * 2.0 + 400_000.0 * qf.parts
    if taux(haut) <= tmi:
        return None, None
    bas = rni
    while haut - bas > 1.0:
        milieu = float(int((bas + haut) / 2))
        if milieu <= bas:
            milieu = bas + 1.0
        if taux(milieu) > tmi:
            haut = milieu
        else:
            bas = milieu
    return float(int(bas - rni)), taux(haut)


@dataclass(frozen=True)
class EffetVersementPer:
    versement: float
    deductible: float
    impot_sans: float
    impot_avec: float
    economie: float
    effort_net: float


def effet_versement_per(d: Declaration, versement: float) -> EffetVersementPer | None:
    """Ce que rapporte un versement PER de plus : le diagnostic refait avec la
    déduction, dans la limite du plafond saisi (le reste du plafond, après les
    versements déjà déclarés)."""
    if versement is None or versement <= 0:
        return None
    sans = calculer_diagnostic(d)
    if sans is None:
        return None
    deja = _pos(d.versements_per)
    deductible = versement
    if d.plafond_per is not None:
        deductible = max(0.0, min(versement, _pos(d.plafond_per) - deja))
    avec_d = Declaration(**{**d.__dict__, "versements_per": deja + deductible})
    avec = calculer_diagnostic(avec_d)
    if avec is None:
        return None
    economie = sans.impot_net - avec.impot_net
    return EffetVersementPer(
        versement=versement,
        deductible=_e(deductible),
        impot_sans=sans.impot_net,
        impot_avec=avec.impot_net,
        economie=_e(economie),
        effort_net=_e(versement - economie),
    )
