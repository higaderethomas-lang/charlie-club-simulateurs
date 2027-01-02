"""L'impôt du foyer au barème, sur une assiette DÉCLARÉE : jamais déterminée ici.

Ce module applique l'article 197 (barème, plafonnement du quotient familial, décote) à ce qu'on
lui déclare.

L'ORDRE DES OPÉRATIONS EST CELUI DU TEXTE (art. 197, I) : barème (1), plafonnement du quotient
familial (2), réfaction des départements d'outre-mer (3), décote (4). Viennent ensuite, hors de
l'article 197, les réductions d'impôt (imputées dans la limite de l'impôt, jamais restituées),
puis les crédits d'impôt et le prélèvement déjà versé (restituables). `impot_du` reste l'impôt
APRÈS décote et AVANT réductions : c'est lui qui donne le taux moyen, et c'est sur lui que les
calculateurs voisins (PER, flat tax, cession) mesurent un écart.

LES RÉDUCTIONS ET LES CRÉDITS SONT DES MONTANTS DÉCLARÉS. Dire si une dépense ouvre droit à une
réduction, à quel taux et sous quel plafond est une qualification, qui figure sur l'avis ; le
moteur l'impute. Le plafonnement global des avantages fiscaux (art. 200-0 A) n'est pas contrôlé
ici pour la même raison : il dépend de la nature de chaque avantage.

CE QUI N'EST PAS CALCULÉ, et se dit à l'écran plutôt que de se deviner : CEHR et CDHR (module
`hauts_revenus`), parent isolé (case T), revenus exceptionnels, RFR, plafonnement global des
avantages fiscaux.

Chaque millésime porte sa loi de finances. Un millésime absent rend None, jamais une extrapolation
(règle de `bareme_ir`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from calculateurs_charlie.fiscalite.bareme_ir import BAREMES, tranche_marginale
from calculateurs_charlie.fiscalite.quotient_familial import (
    Composition,
    QuotientFamilial,
    droits_simples,
    quotient_familial,
)
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

# Paramètres de l'article 197 hors barème, par millésime de REVENUS. Vérifiés au
# texte (Légifrance, versions datées) le 2026-09-11 :
# - décote (197 I.4.a) : base célibataire, base couple, taux de retrait 45,25 % ;
# - plafonnement du quotient familial (197 I.2) : avantage max par DEMI-part.
_DECOTE: dict[int, tuple[float, float]] = {
    2022: (833.0, 1_378.0),
    2023: (873.0, 1_444.0),
    2024: (889.0, 1_470.0),
    2025: (897.0, 1_483.0),
    2026: (915.0, 1_513.0),  # LF 2027, art. 2, lu au JO le 2027-01-02
}
_TAUX_DECOTE = 0.4525
_PLAFOND_DEMI_PART: dict[int, float] = {
    2022: 1_678.0,
    2023: 1_759.0,
    2024: 1_791.0,
    2025: 1_807.0,
    2026: 1_847.0,  # LF 2027, art. 2
}
# La demi-part des personnes seules sans enfant à charge qui ont élevé un enfant (art.
# 195, 1, a, b et e ; case L de la déclaration) a un plafond PROPRE, plus bas que
# l'ordinaire (197 I.2, troisième alinéa). Le moteur ne la calcule pas (la fiche ne la
# dit pas), mais une borne haute des droits doit la compter : son avantage plus petit
# laisse des droits plus hauts. Chaque millésime vérifié au texte le 2026-10-06 :
# BOFiP BOI-IR-LIQ-20-20-20 § 100, version datée de l'année d'imposition (« fixé à
# N € au titre de l'imposition des revenus de l'année X »), préfixe des URL :
# https://bofip.impots.gouv.fr/bofip/2494-PGP.html/identifiant=BOI-IR-LIQ-20-20-20-
_PLAFOND_DEMI_PART_VIVANT_SEUL: dict[int, float] = {
    2022: 1_002.0,  # version 20230626
    2023: 1_050.0,  # version 20240618
    2024: 1_069.0,  # version 20250414
    # version 20260407 ; même montant à l'art. 197 I.2 al. 3 du CGI en vigueur depuis
    # le 2026-02-21 : https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000051212954
    2025: 1_079.0,
    2026: 1_103.0,  # LF 2027, art. 2
}


# RÉFACTION D'IMPÔT DES DÉPARTEMENTS D'OUTRE-MER (art. 197, I, 3). Le taux et le
# plafond dépendent du département du DOMICILE FISCAL au 31 décembre de l'année des
# revenus : (taux en %, plafond en euros) par groupe de départements et par
# millésime de REVENUS. Les collectivités d'outre-mer (Saint-Martin,
# Saint-Barthélemy, Polynésie, Nouvelle-Calédonie...) ont leur fiscalité propre :
# elles ne sont pas ici, et ne se rangent sous aucune de ces trois clés.
DOMICILES = ("metropole", "guadeloupe_martinique_reunion", "guyane_mayotte")
# Ce qui, dans le champ « réfaction outre-mer » d'un calculateur à tranche déclarée, vaut
# « aucune réfaction » : la métropole, le choix explicite qui retire une réfaction préremplie
# (un foyer d'outre-mer dans la décote, un domicile changé), et le plafond déjà atteint - la
# réfaction est alors un montant fixe, l'euro suivant paie la tranche pleine.
SANS_REFACTION = ("metropole", "aucune", "plafond_atteint")
_REFACTION_OUTRE_MER: dict[int, dict[str, tuple[float, float]]] = {
    annee: {
        "guadeloupe_martinique_reunion": (30.0, 2_450.0),
        "guyane_mayotte": (40.0, 4_050.0),
    }
    # Revenus 2026 : la loi de finances pour 2027 ne touche pas au 3 du I de l'art. 197.
    for annee in (2022, 2023, 2024, 2025, 2026)
}

# LA SITUATION FISCALE DU FOYER, par famille de situation matrimoniale. Le mariage et le PACS
# imposent en commun ; le célibat, l'union libre (chaque concubin déclare seul) et la séparation
# imposent seul. LE VEUVAGE N'Y EST PAS, exprès : un veuf avec un enfant à charge garde le
# quotient d'un couple (art. 194 CGI), sans enfant celui d'un célibataire - la famille seule ne
# tranche pas, et une situation fausse fausserait le plafonnement.
SITUATION_FISCALE: dict[str, str] = {
    "mariage": "couple",
    "pacs": "couple",
    "celibataire": "celibataire",
    "union_libre": "celibataire",
    "separation": "celibataire",
}


def imposition_commune_du_foyer(fiche) -> bool | None:
    """Le foyer déclare-t-il ensemble l'année d'un rachat ? Trois états : marié(e) ou pacsé(e), oui ;
    célibataire, union libre, séparé(e), veuf(ve), non (chacun son avis, et un veuf déclare seul
    l'année du rachat) ; une situation inconnue ou que deux sources disputent, None : rien ne se
    suppose.

    L'abattement d'un rachat d'assurance-vie en dépend (4 600 ou 9 200 EUR, art. 125-0 A du CGI) ;
    la boîte à outils la lit (`preremplissage._imposition_commune`). Une valeur saisie n'est
    jamais écrasée.
    """
    from calculateurs_charlie.texte.vocabulaires import famille

    champ = fiche.situation_familiale.situation_matrimoniale
    # Une valeur par défaut, non confirmée, ne nourrit aucun calcul.
    if champ.statut in ("conflit", "manquant", "defaut") or getattr(champ, "valeurs_en_conflit", None):
        return None
    if not isinstance(champ.valeur, str):
        return None
    fam = famille("situation_matrimoniale", champ.valeur)
    if fam == "veuvage":
        return False
    situation = SITUATION_FISCALE.get(fam or "")
    return None if situation is None else situation == "couple"


# Seuil de mise en recouvrement (art. 1657, 1 bis) : un impôt inférieur à ce
# montant, avant imputation des crédits d'impôt, n'est pas mis en recouvrement.
SEUIL_RECOUVREMENT = 61.0


@dataclass(frozen=True)
class TrancheImpot:
    """Une tranche du barème atteinte par le foyer : le revenu qu'elle taxe, et l'impôt
    qu'elle produit, à l'échelle du FOYER (la tranche du quotient, multipliée par les
    parts)."""

    taux_pct: float
    revenu: float
    impot: float


@dataclass(frozen=True)
class ResultatImpotRevenu:
    revenu_imposable: float
    nombre_parts: float
    annee_revenus: int
    impot_brut: float
    decote: float
    plafonnement_quotient: float
    impot_du: float
    tmi_pct: float
    taux_moyen_pct: float
    # Ce qui suit vaut zéro (ou « metropole ») tant que rien n'est déclaré.
    domicile: str = "metropole"
    refaction_outre_mer: float = 0.0
    reductions_declarees: float = 0.0
    reductions_imputees: float = 0.0
    credits: float = 0.0
    prelevement_verse: float = 0.0
    # L'impôt après réductions, avant crédits : celui que le seuil de recouvrement
    # regarde.
    impot_apres_reductions: float = 0.0
    non_recouvre: bool = False
    # Après crédits d'impôt : négatif quand les crédits dépassent l'impôt (restitution).
    impot_net: float = 0.0
    # Ce qui reste à payer (positif) ou à recevoir (négatif) une fois le prélèvement
    # déjà versé retranché.
    solde: float = 0.0
    # LE BARÈME, TRANCHE PAR TRANCHE. Les tranches du quotient du foyer, avant plafonnement :
    # leurs impôts additionnés, plus le plafonnement, donnent les droits simples (`impot_brut`)
    # à l'euro près (cf. `_tranches_arrondies`).
    tranches: tuple[TrancheImpot, ...] = field(default=())
    # CE QU'ÉCONOMISE VRAIMENT UN EURO DÉDUIT. La tranche ne le dit plus quand la décote joue
    # (l'euro déduit économise la tranche x 1,4525) ou quand la réfaction outre-mer est sous son
    # plafond (la tranche x 0,7 ou x 0,6) : couple de Martinique à 40 000 EUR, tranche à 11 %, 1
    # 000 EUR déduits économisent 112 EUR ; couple de métropole dans la décote, 160 EUR. Mesuré
    # sur le moteur complet, impôt au revenu moins `PAS_DE_MESURE` ; None hors de ces deux cas
    # (la tranche dit vrai).
    taux_euro_deduit_pct: float | None = None


def nombre_de_parts(*, situation: str | None, enfants: int | None) -> float | None:
    """Le quotient familial du cas courant : une règle écrite, pas un jugement.

    Une demi-part pour chacun des deux premiers enfants à charge, une part entière à partir du
    troisième (art. 194). Les majorations particulières (parent isolé, invalidité, garde alternée)
    ne se devinent pas : le nombre de parts se saisit alors directement.
    La situation du foyer reste obligatoire : sans elle on ne connaît même pas les parts de base.
    """
    if situation not in ("celibataire", "couple"):
        return None
    a_charge = 0 if enfants is None else enfants
    if a_charge < 0:
        return None
    base = 1.0 if situation == "celibataire" else 2.0
    return base + 0.5 * min(a_charge, 2) + 1.0 * max(0, a_charge - 2)


def _impot_bareme(revenu: float, parts: float, bareme) -> float:
    """L'impôt par tranches sur le quotient, multiplié par les parts."""
    quotient = revenu / parts
    impot = 0.0
    plancher = 0.0
    for plafond, taux in bareme:
        haut = quotient if plafond is None else min(quotient, plafond)
        if haut > plancher:
            impot += (haut - plancher) * taux / 100.0
        if plafond is None or quotient <= plafond:
            break
        plancher = plafond
    return impot * parts


def _tranches(revenu: float, parts: float, bareme) -> list[tuple[float, float, float]]:
    """(taux, revenu taxé, impôt) de chaque tranche atteinte, à l'échelle du foyer."""
    quotient = revenu / parts
    lignes = []
    plancher = 0.0
    for plafond, taux in bareme:
        haut = quotient if plafond is None else min(quotient, plafond)
        if haut > plancher:
            tranche = (haut - plancher) * parts
            lignes.append((taux, tranche, tranche * taux / 100.0))
        if plafond is None or quotient <= plafond:
            break
        plancher = plafond
    return lignes


def _tranches_arrondies(
    lignes: list[tuple[float, float, float]], revenu: float, impot: float
) -> tuple[TrancheImpot, ...]:
    """Les tranches du foyer arrondies à l'euro ; `revenu` et `impot` sont les totaux à retrouver,
    déjà arrondis.
    """
    if not lignes:
        return ()
    revenus = [float(arrondi_half_up(r, 0)) for _, r, _ in lignes]
    impots = [float(arrondi_half_up(i, 0)) for _, _, i in lignes]
    revenus[-1] = revenu - sum(revenus[:-1])
    impots[-1] = impot - sum(impots[:-1])
    return tuple(
        TrancheImpot(taux_pct=taux, revenu=r, impot=i)
        for (taux, _, _), r, i in zip(lignes, revenus, impots)
    )


def calculer_impot_revenu(
    *,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    annee_revenus: int | None,
    situation: str | None,
    domicile: str | None = None,
    reductions: float | None = None,
    credits: float | None = None,
    prelevement_verse: float | None = None,
    composition: Composition | None = None,
    mesurer_euro_deduit: bool = True,
) -> ResultatImpotRevenu | None:
    """L'impôt au barème après plafonnement du quotient et décote, ou None.

    LE PLAFONNEMENT DU QUOTIENT PASSE PAR UN SEUL MOTEUR, `quotient_familial`.
    - `composition` donnée (les cases de la déclaration) : les parts, les plafonds de
      chaque demi-part et les réductions complémentaires viennent de
      `quotient_familial` ; `nombre_parts`, s'il est donné, doit être celui de la
      composition (sinon None : deux foyers différents) ; `situation` se déduit
      (le veuf a la décote d'une personne seule) ;
    - sans composition (per_sortie, rachat d'assurance-vie, rente, flat tax... : l'appelant
      ne connaît que des parts), COMPORTEMENT EXPLICITE : chaque demi-part au-delà des
      parts de base est une demi-part ORDINAIRE (enfant à charge, art. 194), plafonnée au
      plafond ordinaire du millésime, sans réduction complémentaire. Exact pour les
      enfants à charge ; pour la case T, L ou l'invalidité, passer la composition.

    `situation` sert deux fois : les parts de BASE du plafonnement (une pour un
    célibataire, deux pour un couple) et la base de décote. Sans elle, ni l'un ni
    l'autre ne se devinent.

    `domicile` absent vaut la métropole : c'est le cas courant, et la case n'a rien
    d'obligatoire. Un domicile HORS LISTE, lui, est un refus : le ranger en
    métropole en silence surtaxerait un foyer ultramarin.

    Réductions, crédits et prélèvement absents valent zéro : rien à imputer.
    """
    qf_compose: QuotientFamilial | None = None
    if composition is not None:
        qf_compose = quotient_familial(composition, annee_revenus)
        if qf_compose is None:
            return None
        if nombre_parts is not None and nombre_parts != qf_compose.parts:
            return None
        nombre_parts = qf_compose.parts
        situation = "couple" if composition.situation == "couple" else "celibataire"
    if (
        revenu_imposable is None
        or nombre_parts is None
        or annee_revenus is None
        or situation not in ("celibataire", "couple")
    ):
        return None
    domicile = domicile or "metropole"
    if domicile not in DOMICILES:
        return None
    reductions = 0.0 if reductions is None else float(reductions)
    credits = 0.0 if credits is None else float(credits)
    prelevement_verse = 0.0 if prelevement_verse is None else float(prelevement_verse)
    if reductions < 0 or credits < 0 or prelevement_verse < 0:
        return None
    bareme = BAREMES.get(annee_revenus)
    decote_params = _DECOTE.get(annee_revenus)
    plafond_demi_part = _PLAFOND_DEMI_PART.get(annee_revenus)
    if bareme is None or decote_params is None or plafond_demi_part is None:
        return None
    if revenu_imposable < 0 or nombre_parts <= 0:
        return None

    parts_base = 1.0 if situation == "celibataire" else 2.0
    if nombre_parts < parts_base:
        return None

    # Plafonnement du quotient familial (197 I.2), par `quotient_familial.droits_simples`
    # (voir la docstring) : sans composition, des demi-parts ordinaires. Le total des
    # plafonds s'arrondit à l'euro supérieur (un quart de part : 904 EUR, comme le
    # simulateur officiel ; `quotient_familial`).
    qf = qf_compose or QuotientFamilial(
        parts=nombre_parts,
        parts_base=parts_base,
        avantage_maximal=float(math.ceil(plafond_demi_part * (nombre_parts - parts_base) * 2.0 - 1e-9)),
        complement_maximal=0.0,
    )
    simples = droits_simples(revenu_imposable, qf, annee_revenus)
    plafonnement = simples.plafonnement

    # L'ARRONDI SE FAIT À CHAQUE ÉTAPE, COMME SUR L'AVIS. L'administration arrondit les droits à
    # l'euro, calcule la réfaction sur ces droits arrondis et l'arrondit, puis la décote sur le
    # reste et l'arrondit : l'impôt est la différence de nombres entiers. Arrondir une seule
    # fois à la fin donne un euro d'écart une fois sur trois (célibataire, 20 000 EUR, revenus
    # 2024 : 469 sur l'avis, 470 en arrondi final). Établi sur 43 cas joués au simulateur
    # officiel de l'impôt sur le revenu, millésimes 2022 à 2025, métropole et outre-mer. La
    # réduction complémentaire (invalidité, veuf avec enfants) s'impute sur les droits simples,
    # avant la réfaction et la décote (ordre de l'avis, `diagnostic_ir`).
    droits = simples.droits - simples.reduction_complementaire

    # Réfaction des départements d'outre-mer (197 I.3) : un pourcentage de l'impôt
    # issu du barème et du plafonnement, borné par un plafond. Elle passe AVANT la
    # décote, qui se calcule donc sur l'impôt déjà réduit.
    refaction = 0.0
    if domicile != "metropole":
        regles = _REFACTION_OUTRE_MER.get(annee_revenus)
        if regles is None or domicile not in regles:
            return None
        taux_refaction, plafond_refaction = regles[domicile]
        refaction = float(
            arrondi_half_up(min(droits * taux_refaction / 100.0, plafond_refaction), 0)
        )
    impot_apres_refaction = droits - refaction

    # Décote (197 I.4.a) : base - 45,25 % de l'impôt, tant que c'est positif.
    base_decote = decote_params[0] if situation == "celibataire" else decote_params[1]
    decote = max(0.0, base_decote - _TAUX_DECOTE * impot_apres_refaction)
    decote = float(arrondi_half_up(min(decote, impot_apres_refaction), 0))
    impot_du_arrondi = impot_apres_refaction - decote

    # LA TRANCHE MARGINALE EST CELLE OÙ SE TAXE L'EURO SUIVANT. Sous plafonnement du quotient,
    # l'impôt vaut celui des parts de BASE moins un avantage fixe : un euro de plus ou de moins
    # s'y taxe au taux des parts de base, pas à celui du quotient. Couple, deux enfants, 86 400
    # EUR (revenus 2025) : le quotient tombe dans la tranche à 11 %, mais 1 000 EUR déduits
    # économisent 300 EUR.
    parts_marginales = parts_base if simples.plafonne else nombre_parts
    tmi = tranche_marginale(revenu_imposable, parts_marginales, annee_revenus)
    taux_moyen = (
        (impot_du_arrondi / revenu_imposable * 100.0) if revenu_imposable > 0 else 0.0
    )

    # Réductions et crédits s'imputent sur cet impôt, celui que l'avis imprime.
    reductions_imputees = min(reductions, impot_du_arrondi)
    impot_apres_reductions = impot_du_arrondi - reductions_imputees
    non_recouvre = 0 < impot_apres_reductions < SEUIL_RECOUVREMENT
    if non_recouvre:
        impot_apres_reductions_retenu = 0.0
    else:
        impot_apres_reductions_retenu = impot_apres_reductions
    impot_net = impot_apres_reductions_retenu - credits
    solde = impot_net - prelevement_verse

    # L'euro déduit, mesuré (voir `ResultatImpotRevenu.taux_euro_deduit_pct`) : seulement
    # quand la décote ou une réfaction sous son plafond font mentir la tranche.
    taux_euro_deduit = None
    refaction_sous_plafond = refaction > 0 and droits * taux_refaction / 100.0 < plafond_refaction
    if mesurer_euro_deduit and (decote > 0 or refaction_sous_plafond) and revenu_imposable >= PAS_DE_MESURE:
        moins = calculer_impot_revenu(
            revenu_imposable=revenu_imposable - PAS_DE_MESURE,
            nombre_parts=None if composition is not None else nombre_parts,
            annee_revenus=annee_revenus,
            situation=situation,
            domicile=domicile,
            composition=composition,
            mesurer_euro_deduit=False,
        )
        if moins is not None:
            taux_euro_deduit = float(
                arrondi_half_up((impot_du_arrondi - moins.impot_du) / PAS_DE_MESURE * 100.0, 1)
            )

    return ResultatImpotRevenu(
        revenu_imposable=revenu_imposable,
        nombre_parts=nombre_parts,
        annee_revenus=annee_revenus,
        impot_brut=droits,
        decote=decote,
        plafonnement_quotient=float(arrondi_half_up(plafonnement, 0)),
        impot_du=impot_du_arrondi,
        tmi_pct=tmi if tmi is not None else 0.0,
        taux_moyen_pct=float(arrondi_half_up(taux_moyen, 1)),
        domicile=domicile,
        refaction_outre_mer=refaction,
        reductions_declarees=float(arrondi_half_up(reductions, 0)),
        reductions_imputees=float(arrondi_half_up(reductions_imputees, 0)),
        credits=float(arrondi_half_up(credits, 0)),
        prelevement_verse=float(arrondi_half_up(prelevement_verse, 0)),
        impot_apres_reductions=float(arrondi_half_up(impot_apres_reductions, 0)),
        non_recouvre=non_recouvre,
        impot_net=float(arrondi_half_up(impot_net, 0)),
        solde=float(arrondi_half_up(solde, 0)),
        tranches=_tranches_arrondies(
            _tranches(revenu_imposable, nombre_parts, bareme),
            float(arrondi_half_up(revenu_imposable, 0)),
            simples.droits - float(arrondi_half_up(plafonnement, 0)),
        ),
        taux_euro_deduit_pct=taux_euro_deduit,
    )


def tranche_marginale_du_foyer(
    *,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    annee_revenus: int | None,
    situation: str | None,
    enfants: int | None,
) -> float | None:
    """La tranche marginale du foyer, plafonnement du quotient compris, ou None.

    Le moteur ci-dessus ne sert que si la situation et les enfants à charge EXPLIQUENT les parts
    déclarées (`nombre_de_parts`) : sous plafonnement, c'est alors la tranche des parts de base.
    Sinon on rend la tranche du quotient (`bareme_ir`): des parts que la fiche n'explique pas
    viennent d'une demi-part que ce module ne calcule pas (parent isolé, invalidité, ancien
    combattant, aux plafonds propres), ou d'une situation qui a changé depuis l'avis. Appliquer le
    plafond ordinaire y fausserait la tranche.
    """
    attendues = nombre_de_parts(situation=situation, enfants=enfants)
    if (
        attendues is not None
        and attendues == nombre_parts
        and annee_revenus in millesimes_impot()
    ):
        r = calculer_impot_revenu(
            revenu_imposable=revenu_imposable,
            nombre_parts=nombre_parts,
            annee_revenus=annee_revenus,
            situation=situation,
        )
        if r is not None:
            return r.tmi_pct
    return tranche_marginale(revenu_imposable, nombre_parts, annee_revenus)


def tranches_marginales_possibles(
    *,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    annee_revenus: int | None,
    situation: str | None = None,
) -> frozenset[float]:
    """Les tranches marginales que le barème PEUT donner à ce foyer.

    Une tranche lue ailleurs n'a pas d'autorité contre le barème appliqué au revenu et aux parts
    de la même fiche - sauf si un régime du quotient que la fiche n'exclut pas la retrouve.

    Les régimes essayés sont ceux de `decomposer_bareme` : le quotient des parts déclarées sans
    plafonnement (une demi-part aux plafonds propres que ce module ne calcule pas), et le
    plafonnement ordinaire de chaque situation possible - la situation connue, sinon le couple
    (deux parts au moins) et la personne seule. Vide quand le barème ne s'applique pas (revenu,
    parts ou millésime absents) : rien ne se juge.
    """
    if situation in ("celibataire", "couple"):
        candidats: list[str | None] = [situation]
    else:
        parts = float(nombre_parts) if nombre_parts is not None else 0.0
        candidats = (["couple"] if parts >= 2.0 else []) + ["celibataire"]
    tranches = set()
    for regime in (None, *candidats):
        d = decomposer_bareme(
            revenu_imposable=revenu_imposable,
            nombre_parts=nombre_parts,
            annee_revenus=annee_revenus,
            situation=regime,
        )
        if d is not None:
            tranches.add(d.tmi_pct)
    return frozenset(tranches)


def millesimes_impot() -> tuple[int, ...]:
    """Les millésimes complets (barème + décote + plafonnement), dans l'ordre."""
    return tuple(
        sorted(set(BAREMES) & set(_DECOTE) & set(_PLAFOND_DEMI_PART))
    )


# --- LA TRANCHE MARGINALE D'UN FOYER D'OUTRE-MER ---
# Cinq calculateurs (revenus fonciers, LMNP, investissement locatif, société civile, rente) ne
# refont pas l'impôt du foyer : ils taxent le revenu qu'ils simulent à la tranche marginale
# DÉCLARÉE.
#
# DEUX NOTIONS, À NE PAS CONFONDRE :
# - LA TRANCHE MARGINALE reste celle du barème où tombe le dernier euro, plafonnement du quotient
#   compris (`tranche_marginale_du_foyer`). La réfaction (197 I.3) s'applique APRÈS le barème, à
#   l'impôt qui en résulte : elle ne déplace aucun seuil. Le foyer de Martinique à 30 % est dans
#   la tranche à 30 %, comme en métropole, et le champ du formulaire garde ce sens ;
# - L'IMPÔT MARGINAL, ce qu'un euro de plus coûte en impôt sur le revenu, en dépend. Tant que la
#   réfaction du foyer reste sous son plafond, elle retire son taux de chaque euro d'impôt :
#   l'euro suivant paie la tranche x 0,70 (x 0,60 en Guyane et à Mayotte). Une fois le plafond
#   atteint, la réfaction est un montant fixe : l'euro suivant paie la tranche pleine. Ce n'est
#   pas une règle ajoutée, c'est l'arithmétique du texte (« réduit de 30 %, dans la limite de 2
#   450 EUR »).
#
# LA TRANCHE SE DÉCLARE ; la réfaction se dit À PART, dans un champ qui ne vaut que si son plafond
# n'est pas atteint (le moteur le vérifie sur l'avis quand il le peut, `refaction_a_la_marge`), et
# le calculateur applique `impot_marginal`.
#
# Une réfaction demandée sur un millésime où elle n'est pas écrite ne refuse pas le calcul. Il se
# fait à la tranche pleine, et le résultat porte le millésime écarté (`refaction_ecartee`), que la
# note dit.
#
# LIMITES, dites plutôt que devinées :
# - le constat vaut À LA MARGE. Un revenu simulé assez grand pour porter la réfaction à son
#   plafond se taxe pour partie à la tranche pleine, comme il peut changer de tranche : les
#   calculateurs à tranche déclarée appliquent un taux constant, et le disent déjà (« le
#   calculateur d'impôt le vérifie ») ;
# - la DÉCOTE (197 I.4) n'entre pas dans le taux constant d'un calculateur, outre-mer comme en
#   métropole : c'est la convention de la tranche. Mais elle change ce que coûte l'euro suivant,
#   et beaucoup : dans sa zone, chaque euro d'impôt en retire 45,25 % de décote, et la tranche x
#   0,70 devient la tranche x 0,70 x 1,4525. D'où la MESURE ci-dessous : le préremplissage ne pose
#   la réfaction que quand l'impôt du foyer, recalculé par le moteur complet, confirme la tranche
#   diminuée ; sinon il dit le taux mesuré ;
# - les PRÉLÈVEMENTS SOCIAUX n'ont pas de réfaction, et le PRÉLÈVEMENT FORFAITAIRE UNIQUE (art.
#   200 A) ne passe pas par ce calcul : la réfaction vise l'impôt du barème.
#
# LA MESURE. Le taux de l'euro suivant ne se déduit pas d'une formule, il se MESURE : l'impôt du
# foyer au revenu de l'avis, puis `PAS_DE_MESURE` plus haut, sur `calculer_impot_revenu` (barème,
# plafonnement du quotient, réfaction, décote, arrondis de l'avis). La tranche diminuée est
# confirmée quand l'écart des deux impôts est celui qu'elle annonce, aux arrondis de l'avis près
# (`_ECART_D_ARRONDI`), et que la décote ne joue pas. Elle ne l'est pas dans la décote, quand la
# réfaction touche son plafond en chemin, ou quand la tranche change sur le pas : le taux mesuré
# se dit alors tel quel. Quand les parts ne s'expliquent pas, rien ne se mesure : les droits sont
# bornés, et une décote possible rend l'euro suivant invérifiable.

PAS_DE_MESURE = 1_000.0
# Les arrondis de l'avis (droits, réfaction et décote à l'euro, aux deux revenus) écartent
# la mesure de moins de deux euros du taux qu'elle vérifie ; trois laissent de la marge.
# La décote, elle, ajoute 45,25 % de la tranche diminuée : près de 30 EUR sur le pas dès
# la tranche à 11 % (en Guyane, 35 aux Antilles), dix fois l'écart toléré.
_ECART_D_ARRONDI = 3.0


def millesimes_refaction() -> tuple[int, ...]:
    """Les millésimes de revenus dont la réfaction outre-mer est écrite, dans l'ordre."""
    return tuple(sorted(_REFACTION_OUTRE_MER))


def taux_refaction(domicile: str | None, annee_revenus: int | None) -> tuple[float, float] | None:
    """(taux en %, plafond en euros) de la réfaction d'un groupe de départements, ou None
    pour la métropole, un domicile hors liste ou un millésime non écrit."""
    if annee_revenus is None:
        return None
    return _REFACTION_OUTRE_MER.get(annee_revenus, {}).get(domicile or "")


def taux_impot_marginal(
    tmi_pct: float, *, refaction_outre_mer: str | None, annee_revenus: int | None
) -> float | None:
    """Le taux d'impôt sur le revenu d'un euro de plus, pour un calculateur à tranche déclarée : la
    tranche, diminuée de la réfaction outre-mer quand elle est déclarée.

    `refaction_outre_mer` vide (« metropole », « aucune ») : la tranche elle-même ; c'est aussi le
    cas d'un foyer d'outre-mer dont la réfaction est déjà plafonnée. Un groupe de départements :
    la tranche x (100 - taux) / 100, au taux du millésime. None : groupe inconnu ou millésime non
    écrit, jamais une extrapolation.
    """
    if not refaction_outre_mer or refaction_outre_mer in SANS_REFACTION:
        return tmi_pct
    regle = taux_refaction(refaction_outre_mer, annee_revenus)
    if regle is None:
        return None
    return tmi_pct * (100.0 - regle[0]) / 100.0


@dataclass(frozen=True)
class ImpotMarginal:
    """Ce qu'un calculateur à tranche déclarée applique à un euro de plus, et pourquoi."""

    taux_pct: float
    # Le taux de réfaction retiré (0 : aucune déclarée, ou écartée).
    refaction_pct: float = 0.0
    # Le millésime de revenus où la réfaction déclarée n'est pas écrite : le calcul s'est
    # fait à la tranche pleine, et la note le dit. None sinon.
    refaction_ecartee: int | None = None


def impot_marginal(
    tmi_pct: float, *, refaction_outre_mer: str | None, annee_revenus: int | None
) -> ImpotMarginal | None:
    """`taux_impot_marginal`, sans refus de millésime : une réfaction demandée sur une année où elle
    n'est pas écrite laisse la tranche pleine et se dit écartée. None seulement pour un groupe
    hors liste.
    """
    if not refaction_outre_mer or refaction_outre_mer in SANS_REFACTION:
        return ImpotMarginal(taux_pct=tmi_pct)
    if refaction_outre_mer not in DOMICILES:
        return None
    regle = taux_refaction(refaction_outre_mer, annee_revenus)
    if regle is None:
        return ImpotMarginal(taux_pct=tmi_pct, refaction_ecartee=annee_revenus)
    return ImpotMarginal(
        taux_pct=tmi_pct * (100.0 - regle[0]) / 100.0, refaction_pct=regle[0]
    )


@dataclass(frozen=True)
class MesureMarginale:
    """L'impôt du foyer (`impot_du`, après décote) au revenu de l'avis et `pas` plus haut,
    sur le moteur complet, et ce que le moteur dit de ce qui se passe entre les deux."""

    pas: float
    impot_au_revenu: float
    impot_au_pas: float
    # La tranche du moteur au revenu de l'avis, plafonnement du quotient compris.
    tranche_pct: float
    # La décote joue au revenu de l'avis.
    decote: bool
    # La réfaction, sous son plafond au revenu de l'avis, l'atteint sur le pas.
    plafond_en_chemin: bool
    # La tranche (ou les parts qui la portent) change sur le pas.
    tranche_en_chemin: bool

    @property
    def taux_pct(self) -> float:
        return (self.impot_au_pas - self.impot_au_revenu) / self.pas * 100.0


@dataclass(frozen=True)
class RefactionMarginale:
    """La réfaction outre-mer d'un foyer, vue de l'euro suivant."""

    domicile: str
    taux_pct: float
    plafond: float
    # Vrai : les droits du foyer portent déjà la réfaction à son plafond, l'euro suivant
    # se taxe à la tranche pleine. Faux : la réfaction est encore sous son plafond.
    plafonnee: bool
    # La décote au revenu de l'avis : vrai, elle joue ; faux, elle ne joue pas ; None, on
    # ne sait pas le dire (droits seulement bornés).
    decote: bool | None = False
    mesure: MesureMarginale | None = None

    def tranche_diminuee_confirmee(self, tmi_pct: float | None) -> bool:
        """Vrai quand l'euro suivant paie bien la tranche diminuée de la réfaction, ce que
        le calculateur appliquera si le champ se pose. `tmi_pct` : la tranche que le
        calculateur recevra (None : celle du moteur).

        Faux au plafond, dans la décote, quand la décote ne peut pas être exclue, et
        quand la mesure s'écarte de la tranche x (100 - taux) / 100 au-delà des
        arrondis. Sans mesure (droits bornés), le plafond et la décote exclus sur tout le
        pas suffisent : c'est l'arithmétique du texte."""
        if self.plafonnee or self.decote is not False:
            return False
        if self.mesure is None:
            return True
        tranche = self.mesure.tranche_pct if tmi_pct is None else tmi_pct
        attendu = self.mesure.pas * tranche * (100.0 - self.taux_pct) / 10_000.0
        ecart = self.mesure.impot_au_pas - self.mesure.impot_au_revenu
        return abs(ecart - attendu) <= _ECART_D_ARRONDI


def _droits_sous_plafond(
    revenu: float, parts: float, parts_base: float, bareme, avantage_max: float
) -> float:
    """Les droits simples, arrondis comme l'avis, quand l'avantage des demi-parts
    au-delà des parts de base est borné par `avantage_max`."""
    sans = _impot_bareme(revenu, parts_base, bareme)
    avec = _impot_bareme(revenu, parts, bareme)
    return float(arrondi_half_up(sans - min(sans - avec, avantage_max), 0))


def refaction_a_la_marge(
    *,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    annee_revenus: int | None,
    situation: str | None,
    enfants: int | None,
    domicile: str | None,
) -> RefactionMarginale | None:
    """La réfaction outre-mer joue-t-elle encore sur l'euro suivant ? None si on ne sait
    pas le dire : métropole, entrée manquante, millésime non écrit, ou plafond indécidable.

    Le plafond se compare aux DROITS du foyer (barème et plafonnement du quotient,
    arrondis comme l'avis), ceux sur lesquels l'administration calcule la réfaction.

    Quand la situation et les enfants expliquent les parts, ou que le foyer n'a qu'une
    part (un célibataire sans demi-part, quoi que dise la fiche), ces droits sont exacts,
    et l'euro suivant se MESURE sur le moteur complet (`MesureMarginale`) : décote
    comprise.

    Sinon (demi-part de parent isolé, d'invalidité, de personne seule ayant élevé un
    enfant, aux plafonds propres ; situation inconnue, ou changée depuis l'avis), ils sont
    BORNÉS : au moins ceux du quotient sans plafonnement ; au plus ceux de la plus chère
    des deux impositions possibles, une demi-part au plafond de la personne seule (le
    plus bas) et les autres au plafond ordinaire. Borne basse au plafond : plafonnée.
    Borne haute sous le plafond sur tout le pas de la mesure : sous le plafond, et la
    décote se juge sur la borne basse avec la base de décote la plus haute ; possible,
    elle reste invérifiable (`decote` None). À cheval, on ne conclut pas.
    """
    regle = taux_refaction(domicile, annee_revenus)
    if regle is None or annee_revenus not in millesimes_impot():
        return None
    if revenu_imposable is None or nombre_parts is None:
        return None
    if revenu_imposable < 0 or nombre_parts <= 0:
        return None
    taux, plafond = regle

    def atteint(d: float) -> bool:
        return d * taux / 100.0 >= plafond

    def rendu(plafonnee: bool, **constat) -> RefactionMarginale:
        return RefactionMarginale(
            domicile=str(domicile), taux_pct=taux, plafond=plafond, plafonnee=plafonnee,
            **constat,
        )

    exacte = None
    if nombre_de_parts(situation=situation, enfants=enfants) == nombre_parts:
        exacte = str(situation)
    elif nombre_parts == 1.0:
        exacte = "celibataire"
    if exacte is not None:
        def impot(revenu: float) -> ResultatImpotRevenu | None:
            return calculer_impot_revenu(
                revenu_imposable=revenu,
                nombre_parts=nombre_parts,
                annee_revenus=annee_revenus,
                situation=exacte,
                domicile=domicile,
            )

        ici, plus_loin = impot(revenu_imposable), impot(revenu_imposable + PAS_DE_MESURE)
        if ici is None or plus_loin is None:
            return None
        plafonnee = atteint(ici.impot_brut)
        return rendu(
            plafonnee,
            decote=ici.decote > 0,
            mesure=MesureMarginale(
                pas=PAS_DE_MESURE,
                impot_au_revenu=ici.impot_du,
                impot_au_pas=plus_loin.impot_du,
                tranche_pct=ici.tmi_pct,
                decote=ici.decote > 0,
                plafond_en_chemin=not plafonnee and atteint(plus_loin.impot_brut),
                tranche_en_chemin=plus_loin.tmi_pct != ici.tmi_pct,
            ),
        )

    bareme = BAREMES[annee_revenus]
    bas = float(arrondi_half_up(_impot_bareme(revenu_imposable, nombre_parts, bareme), 0))
    if atteint(bas):
        return rendu(True)
    if nombre_parts < 1.0:
        return None
    # Les deux impositions, même quand la fiche dit la situation : des parts qu'elle
    # n'explique pas peuvent venir d'un avis d'avant un changement de situation.
    ordinaire = _PLAFOND_DEMI_PART[annee_revenus]
    seul = _PLAFOND_DEMI_PART_VIVANT_SEUL[annee_revenus]
    demi_seul = (nombre_parts - 1.0) * 2.0

    def haut(revenu: float) -> float:
        candidats = [
            _droits_sous_plafond(
                revenu, nombre_parts, 1.0, bareme,
                seul + ordinaire * (demi_seul - 1.0) if demi_seul >= 1.0 else ordinaire * demi_seul,
            )
        ]
        if nombre_parts >= 2.0:
            candidats.append(
                _droits_sous_plafond(
                    revenu, nombre_parts, 2.0, bareme, ordinaire * (nombre_parts - 2.0) * 2.0
                )
            )
        return max(candidats)

    if atteint(haut(revenu_imposable + PAS_DE_MESURE)):
        return None
    # La décote, jugée sur l'impôt le plus bas après réfaction et la base la plus haute
    # des impositions possibles : exclue là, elle l'est partout.
    base_celibataire, base_couple = _DECOTE[annee_revenus]
    base = base_couple if nombre_parts >= 2.0 else base_celibataire
    apres = bas - float(arrondi_half_up(bas * taux / 100.0, 0))
    return rendu(False, decote=None if base - _TAUX_DECOTE * apres > 0 else False)


# --- LA DÉCOMPOSITION DE L'IMPÔT PAR TRANCHE ---
#
# Tout se lit sur le barème appliqué au revenu imposable et aux parts DE L'AVIS : ce sont des
# entrées, jamais une assiette reconstruite.
#
# LA DÉCOMPOSITION SUIT LE TEXTE, PLAFONNEMENT COMPRIS. Sans plafonnement, le barème s'applique au
# quotient (revenu / parts) et l'impôt est multiplié par les parts. Sous plafonnement,
# l'administration calcule l'impôt des parts de BASE et en retire l'avantage maximal des
# demi-parts : la décomposition qui explique l'impôt (et la tranche marginale) est alors celle des
# parts de base. Décomposer sur les parts du foyer montrerait une tranche à 11 % au-dessus d'une
# tranche marginale à 30 %.
#
# LA MARGE AVANT LA TRANCHE SUIVANTE N'EST PAS « SEUIL x PARTS - REVENU ». Un foyer qui n'est pas
# encore plafonné peut le devenir avant que son quotient change de tranche, et l'euro suivant se
# taxe alors au taux des parts de base. Couple, deux enfants, 70 000 EUR (revenus 2025) : le
# quotient reste à 11 % jusqu'à 88 737 EUR, mais le plafonnement commence vers 71 460 EUR, et le
# taux passe à 30 %. La marge se cherche donc sur la règle elle-même (le taux marginal est une
# fonction croissante du revenu), pas sur le seul barème.


@dataclass(frozen=True)
class TrancheImposee:
    """Une tranche du barème, à l'échelle du FOYER (seuil par part x parts du barème)."""

    taux_pct: float
    plancher: float
    plafond: float | None
    # Revenu imposé dans la tranche, et l'impôt qu'il porte, à l'euro. L'arrondi de la
    # dernière tranche absorbe celui des autres : les lignes se somment exactement.
    base: float
    impot: float


@dataclass(frozen=True)
class DecompositionBareme:
    annee_revenus: int
    revenu_imposable: float
    nombre_parts: float
    # Les parts sur lesquelles le barème s'applique : celles du foyer, ou ses parts de
    # base quand le quotient familial est plafonné.
    parts_du_bareme: float
    plafonnement: bool
    # Les tranches atteintes, de la première à la tranche marginale.
    tranches: tuple[TrancheImposee, ...]
    # La somme des tranches, à l'euro : l'impôt des parts du barème.
    impot_tranches: float
    # Sous plafonnement, l'avantage des demi-parts RETENU (le plafond), qui vient en
    # moins ; 0 sinon. `impot_tranches - avantage_quotient` = droits simples de l'avis.
    avantage_quotient: float
    tmi_pct: float
    # Toutes les tranches du barème à l'échelle du foyer (plafond, taux) : la frise.
    seuils: tuple[tuple[float | None, float], ...]
    # Revenu imposable supplémentaire encore taxé à la tranche marginale, et le taux de
    # l'euro d'après. None dans la dernière tranche, ou quand le plafonnement n'a pas
    # pu être vérifié (situation inconnue et plus d'une part).
    marge_tranche_suivante: float | None
    taux_suivant: float | None
    # Vrai quand la règle du plafonnement a pu être appliquée (situation connue, ou une
    # seule part) : sinon la tranche est celle du quotient, et elle le dit.
    plafonnement_verifie: bool


def _repartir_a_l_euro(montants: list[float], total: float) -> list[float]:
    """Les montants arrondis à l'euro, le dernier absorbant l'écart d'arrondi : la
    somme imprimée est celle du total arrondi, comme sur un tableau d'avis."""
    if not montants:
        return []
    arrondis = [float(arrondi_half_up(m, 0)) for m in montants[:-1]]
    return arrondis + [float(arrondi_half_up(total, 0)) - sum(arrondis)]


def _taux_au_revenu(
    revenu: float, parts: float, parts_base: float | None, avantage_max: float | None, bareme
) -> float:
    """Le taux de l'euro marginal : celui des parts de base sous plafonnement, celui du
    quotient sinon. Croissant avec le revenu (l'avantage des demi-parts ne fait que
    croître), ce qui permet de chercher le prochain changement par dichotomie."""
    if parts_base is not None and avantage_max is not None and parts > parts_base:
        avantage = _impot_bareme(revenu, parts_base, bareme) - _impot_bareme(revenu, parts, bareme)
        if avantage > avantage_max:
            return _taux_du_quotient(revenu / parts_base, bareme)
    return _taux_du_quotient(revenu / parts, bareme)


def _taux_du_quotient(quotient: float, bareme) -> float:
    for plafond, taux in bareme:
        if plafond is None or quotient <= plafond:
            return taux
    return bareme[-1][1]


def decomposer_bareme(
    *,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    annee_revenus: int | None,
    situation: str | None = None,
) -> DecompositionBareme | None:
    """L'impôt des parts du barème, tranche par tranche, et la marge avant la suivante.

    `situation` (« celibataire » ou « couple ») donne les parts de base, donc le
    plafonnement du quotient familial, au plafond ORDINAIRE des demi-parts. Absente,
    le barème s'applique au quotient des parts déclarées, sans plafonnement : c'est
    aussi ce que l'appelant demande quand les parts de l'avis viennent d'une demi-part
    que ce module ne calcule pas (parent isolé, invalidité), aux plafonds propres.

    Ce que la décomposition ne contient pas, et que `calculer_impot_revenu` porte :
    réfaction outre-mer, décote, réductions et crédits. Elle s'arrête aux droits
    simples, là où le barème s'arrête.
    """
    if revenu_imposable is None or nombre_parts is None or annee_revenus is None:
        return None
    bareme = BAREMES.get(annee_revenus)
    if bareme is None or revenu_imposable < 0 or nombre_parts <= 0:
        return None
    revenu = float(revenu_imposable)
    parts = float(nombre_parts)

    parts_base: float | None = None
    avantage_max: float | None = None
    if situation in ("celibataire", "couple"):
        parts_base = 1.0 if situation == "celibataire" else 2.0
        plafond_demi_part = _PLAFOND_DEMI_PART.get(annee_revenus)
        if parts < parts_base or plafond_demi_part is None:
            return None
        avantage_max = plafond_demi_part * (parts - parts_base) * 2.0
    plafonnement_verifie = parts_base is not None or parts == 1.0

    plafonnement = False
    parts_du_bareme = parts
    if parts_base is not None and avantage_max is not None and parts > parts_base:
        avantage = _impot_bareme(revenu, parts_base, bareme) - _impot_bareme(revenu, parts, bareme)
        if avantage > avantage_max:
            plafonnement = True
            parts_du_bareme = parts_base

    quotient = revenu / parts_du_bareme
    atteintes: list[tuple[float, float | None, float, float]] = []
    plancher = 0.0
    for plafond, taux in bareme:
        haut = quotient if plafond is None else min(quotient, plafond)
        atteintes.append((taux, plafond, plancher, max(0.0, haut - plancher)))
        if plafond is None or quotient <= plafond:
            break
        plancher = plafond
    bases = _repartir_a_l_euro([b * parts_du_bareme for _, _, _, b in atteintes], revenu)
    total_exact = _impot_bareme(revenu, parts_du_bareme, bareme)
    impots = _repartir_a_l_euro(
        [b * parts_du_bareme * t / 100.0 for t, _, _, b in atteintes], total_exact
    )
    tranches = tuple(
        TrancheImposee(
            taux_pct=t,
            plancher=p0 * parts_du_bareme,
            plafond=None if p1 is None else p1 * parts_du_bareme,
            base=base,
            impot=impot,
        )
        for (t, p1, p0, _), base, impot in zip(atteintes, bases, impots)
    )
    tmi = tranches[-1].taux_pct

    marge: float | None = None
    taux_suivant: float | None = None
    if plafonnement_verifie and tranches[-1].plafond is not None:
        # Dichotomie à l'euro entre le revenu du foyer (taux marginal = tmi) et un
        # revenu qui est sûrement au-delà de la tranche marginale.
        dernier_seuil = max(p for p, _ in bareme if p is not None)
        bas, haut = revenu, dernier_seuil * parts + 1.0
        if _taux_au_revenu(haut, parts, parts_base, avantage_max, bareme) > tmi:
            while haut - bas > 1.0:
                milieu = float(int((bas + haut) / 2))
                if milieu <= bas:
                    milieu = bas + 1.0
                if _taux_au_revenu(milieu, parts, parts_base, avantage_max, bareme) > tmi:
                    haut = milieu
                else:
                    bas = milieu
            marge = float(int(bas - revenu))
            taux_suivant = _taux_au_revenu(haut, parts, parts_base, avantage_max, bareme)

    return DecompositionBareme(
        annee_revenus=annee_revenus,
        revenu_imposable=revenu,
        nombre_parts=parts,
        parts_du_bareme=parts_du_bareme,
        plafonnement=plafonnement,
        tranches=tranches,
        impot_tranches=float(arrondi_half_up(total_exact, 0)),
        avantage_quotient=avantage_max if plafonnement and avantage_max is not None else 0.0,
        tmi_pct=tmi,
        seuils=tuple(
            (None if p is None else p * parts_du_bareme, t) for p, t in bareme
        ),
        marge_tranche_suivante=marge,
        taux_suivant=taux_suivant,
        plafonnement_verifie=plafonnement_verifie,
    )
