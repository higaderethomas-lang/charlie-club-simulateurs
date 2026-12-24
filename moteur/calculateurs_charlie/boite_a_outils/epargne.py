"""Projection d'épargne : intérêts composés sur un versement régulier.

Mathématique fermée, aucun barème. Le taux est une hypothèse, que la lecture rappelle. Aucune
fiscalité n'est déduite : elle dépend de l'enveloppe (assurance-vie, PEA, CTO). Le calculateur des
enveloppes compare le net après fiscalité (`boite_a_outils.enveloppes`).

Convention de capitalisation : mensuelle, au taux équivalent, versement en début de mois. Une
convention différente change le résultat de quelques euros.

TROIS OPTIONS :
- LES FRAIS : un pourcentage prélevé sur chaque versement (frais d'entrée) et un pourcentage
  annuel de l'encours (frais de gestion), prélevé chaque mois au douzième équivalent. Ce sont des
  données du contrat, saisies ;
- L'OBJECTIF : un capital à atteindre au terme ; le versement mensuel NÉCESSAIRE se déduit (la
  valeur au terme est affine en le versement : deux projections suffisent, aucune itération). Un
  capital de départ qui l'atteint seul rend un versement nul ;
- L'INFLATION : une HYPOTHÈSE, comme le taux. Le capital se dit aussi en euros d'aujourd'hui,
  divisé par (1 + i)^années.

L'INCONNUE : quatre des cinq grandeurs saisies, la cinquième se calcule. Le capital au terme se
projette ; les quatre autres se résolvent contre un objectif de capital, sans approximation cachée
:
- le VERSEMENT MENSUEL et le CAPITAL DE DÉPART : la valeur au terme est affine en chacun d'eux,
  deux projections donnent la réponse exacte, arrondie au centime supérieur ;
- la DURÉE : le premier mois où le capital atteint l'objectif, cent ans au plus ;
- le RENDEMENT : la valeur au terme croît avec le taux dès qu'un euro est placé, la bissection sur
  [-50 %, 50 %] trouve le taux, arrondi au centième de point supérieur. Chaque réponse arrondie
  atteint l'objectif, jamais un centime en dessous.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr


# Ce que le calcul cherche : le capital au terme (la projection), ou l'une des quatre
# autres grandeurs, résolue contre l'objectif de capital.
CAPITAL_FINAL = "capital_final"
VERSEMENT = "versement"
CAPITAL_INITIAL = "capital_initial"
TAUX = "taux"
DUREE = "duree"
INCONNUES = (CAPITAL_FINAL, VERSEMENT, CAPITAL_INITIAL, TAUX, DUREE)
# Les bornes de la résolution.
DUREE_MAX_MOIS = 1200
TAUX_MIN_PCT = -50.0
TAUX_MAX_PCT = 50.0


@dataclass(frozen=True)
class LigneProjection:
    annee: int
    capital: float
    verse_cumule: float
    gains_cumules: float
    # Le capital en euros d'aujourd'hui, sous l'hypothèse d'inflation (None sans elle).
    capital_reel: float | None = None
    # Les mois écoulés dans cette année : 12, sauf la dernière d'une durée calculée.
    mois: int = 12


@dataclass(frozen=True)
class ResultatEpargne:
    capital_initial: float
    versement_mensuel: float
    taux_annuel_pct: float
    duree_ans: int
    capital_final: float
    total_verse: float
    gains: float
    projection: tuple[LigneProjection, ...]
    frais_entree_pct: float = 0.0
    frais_gestion_pct: float = 0.0
    frais_entree_total: float = 0.0
    frais_gestion_total: float = 0.0
    inflation_pct: float | None = None
    capital_final_reel: float | None = None
    # L'objectif saisi et le versement mensuel calculé pour l'atteindre (None sans objectif).
    objectif_capital: float | None = None
    versement_calcule: bool = False
    # Ce que le calcul a cherché (`INCONNUES`), et la durée en mois (celle d'une durée
    # calculée n'est pas un nombre entier d'années).
    inconnue: str = CAPITAL_FINAL
    duree_mois: int | None = None


def _derouler(
    capital_initial: float,
    versement_mensuel: float,
    taux_annuel_pct: float,
    duree_ans: int,
    frais_entree_pct: float,
    frais_gestion_pct: float,
    inflation_pct: float | None,
    *,
    mois: int | None = None,
) -> tuple[list[LigneProjection], float, float, float, float]:
    """(lignes, capital, versé, frais d'entrée, frais de gestion) d'une projection, sur
    `duree_ans` années pleines ou sur `mois` mois (une ligne par année entamée)."""
    total_mois = duree_ans * 12 if mois is None else mois
    taux_mensuel = (1.0 + taux_annuel_pct / 100.0) ** (1.0 / 12.0) - 1.0
    garde_gestion = (1.0 - frais_gestion_pct / 100.0) ** (1.0 / 12.0)
    net_entree = 1.0 - frais_entree_pct / 100.0
    capital = capital_initial * net_entree
    frais_entree = capital_initial - capital
    frais_gestion = 0.0
    verse = capital_initial
    lignes: list[LigneProjection] = []
    for m in range(1, total_mois + 1):
        capital = (capital + versement_mensuel * net_entree) * (1.0 + taux_mensuel)
        frais_entree += versement_mensuel * (1.0 - net_entree)
        preleve = capital * (1.0 - garde_gestion)
        capital -= preleve
        frais_gestion += preleve
        verse += versement_mensuel
        if m % 12 and m != total_mois:
            continue
        annee = math.ceil(m / 12)
        reel = None
        if inflation_pct is not None:
            reel = round(capital / (1.0 + inflation_pct / 100.0) ** (m / 12.0), 2)
        lignes.append(
            LigneProjection(
                annee=annee,
                capital=round(capital, 2),
                verse_cumule=round(verse, 2),
                gains_cumules=round(capital - verse, 2),
                capital_reel=reel,
                mois=m - 12 * (annee - 1),
            )
        )
    return lignes, capital, verse, frais_entree, frais_gestion


def _valeur(capital_initial: float, versement: float, taux: float, mois: int, fe: float, fg: float) -> float:
    """Le capital au bout de `mois` mois (la projection, sans ses lignes)."""
    return _derouler(capital_initial, versement, taux, 0, fe, fg, None, mois=mois)[1]


def _au_centime_superieur(x: float) -> float:
    return math.ceil(x * 100.0 - 1e-9) / 100.0


def versement_pour_objectif(
    *,
    objectif_capital: float,
    capital_initial: float,
    taux_annuel_pct: float,
    duree_ans: int,
    frais_entree_pct: float = 0.0,
    frais_gestion_pct: float = 0.0,
) -> float | None:
    """Le versement mensuel qui porte le capital à l'objectif au terme, ou None.

    La valeur au terme est AFFINE en le versement (V = A + B x v) : A est la projection
    du seul capital de départ, B celle d'un euro par mois. Zéro quand le capital de
    départ atteint l'objectif seul ; None quand un euro versé n'ajoute rien (frais
    d'entrée de 100 %)."""
    if objectif_capital is None or objectif_capital <= 0 or duree_ans <= 0:
        return None
    _, a, *_ = _derouler(capital_initial, 0.0, taux_annuel_pct, duree_ans, frais_entree_pct, frais_gestion_pct, None)
    _, b, *_ = _derouler(0.0, 1.0, taux_annuel_pct, duree_ans, frais_entree_pct, frais_gestion_pct, None)
    if objectif_capital <= a:
        return 0.0
    if b <= 0:
        return None
    return (objectif_capital - a) / b


def capital_initial_pour_objectif(
    *,
    objectif_capital: float,
    versement_mensuel: float,
    taux_annuel_pct: float,
    duree_ans: int,
    frais_entree_pct: float = 0.0,
    frais_gestion_pct: float = 0.0,
) -> float | None:
    """Le capital à placer au départ pour atteindre l'objectif au terme, ou None.

    Affine comme le versement : V = A + C x k, A la projection des seuls versements, C
    celle d'un euro placé au départ. Zéro quand les versements atteignent l'objectif
    seuls ; None quand un euro placé ne vaut plus rien au terme."""
    if objectif_capital is None or objectif_capital <= 0 or duree_ans <= 0:
        return None
    mois = duree_ans * 12
    a = _valeur(0.0, versement_mensuel, taux_annuel_pct, mois, frais_entree_pct, frais_gestion_pct)
    c = _valeur(1.0, 0.0, taux_annuel_pct, mois, frais_entree_pct, frais_gestion_pct)
    if objectif_capital <= a:
        return 0.0
    if c <= 0:
        return None
    return (objectif_capital - a) / c


def duree_pour_objectif(
    *,
    objectif_capital: float,
    capital_initial: float,
    versement_mensuel: float,
    taux_annuel_pct: float,
    frais_entree_pct: float = 0.0,
    frais_gestion_pct: float = 0.0,
) -> int | None:
    """Le nombre de mois au bout duquel le capital atteint l'objectif : 0 quand le capital
    de départ l'atteint déjà, None au-delà de `DUREE_MAX_MOIS`."""
    if objectif_capital is None or objectif_capital <= 0:
        return None
    if capital_initial * (1.0 - frais_entree_pct / 100.0) >= objectif_capital:
        return 0
    taux_mensuel = (1.0 + taux_annuel_pct / 100.0) ** (1.0 / 12.0) - 1.0
    garde_gestion = (1.0 - frais_gestion_pct / 100.0) ** (1.0 / 12.0)
    net_entree = 1.0 - frais_entree_pct / 100.0
    capital = capital_initial * net_entree
    for m in range(1, DUREE_MAX_MOIS + 1):
        capital = (capital + versement_mensuel * net_entree) * (1.0 + taux_mensuel) * garde_gestion
        if capital >= objectif_capital - 1e-9:
            return m
    return None


def taux_pour_objectif(
    *,
    objectif_capital: float,
    capital_initial: float,
    versement_mensuel: float,
    duree_ans: int,
    frais_entree_pct: float = 0.0,
    frais_gestion_pct: float = 0.0,
) -> float | None:
    """Le rendement annuel (en %) qui porte le capital à l'objectif au terme, ou None
    quand il sortirait de [`TAUX_MIN_PCT`, `TAUX_MAX_PCT`] ou que rien n'est placé.

    La valeur au terme CROÎT avec le taux quand le capital et les versements sont
    positifs : la bissection converge, sans point de départ à deviner."""
    if objectif_capital is None or objectif_capital <= 0 or duree_ans <= 0:
        return None
    if capital_initial < 0 or versement_mensuel < 0 or (capital_initial == 0 and versement_mensuel == 0):
        return None
    mois = duree_ans * 12

    def ecart(t: float) -> float:
        return _valeur(capital_initial, versement_mensuel, t, mois, frais_entree_pct, frais_gestion_pct) - objectif_capital

    bas, haut = TAUX_MIN_PCT, TAUX_MAX_PCT
    if ecart(bas) > 0 or ecart(haut) < 0:
        return None
    for _ in range(80):
        milieu = (bas + haut) / 2.0
        if ecart(milieu) >= 0:
            haut = milieu
        else:
            bas = milieu
    return haut


def duree_fr(mois: int) -> str:
    """« 12 ans et 5 mois », « 8 mois », « 3 ans »."""
    ans, reste = divmod(int(mois), 12)
    if ans and reste:
        return f"{ans_fr(float(ans))} et {reste}\u00a0mois"
    if ans:
        return ans_fr(float(ans))
    return f"{reste}\u00a0mois"


def projeter_epargne(
    *,
    capital_initial: float | None,
    versement_mensuel: float | None,
    taux_annuel_pct: float | None,
    duree_ans: int | None,
    frais_entree_pct: float | None = None,
    frais_gestion_pct: float | None = None,
    inflation_pct: float | None = None,
    objectif_capital: float | None = None,
    inconnue: str | None = None,
) -> ResultatEpargne | None:
    """Le capital atteint année par année, ou None si une entrée manque.

    Zéro est une entrée valable pour le capital initial comme pour le versement (mais pas pour les
    deux : rien plus rien ne projette rien). Un taux négatif est accepté.

    `objectif_capital` saisi SANS versement : le versement mensuel se calcule pour l'atteindre.
    Saisi AVEC un versement, il reste un repère : la lecture dit l'écart. Des frais hors de [0,
    100 %[ refusent ; une inflation de -100 % ou moins aussi.

    `inconnue` (`INCONNUES`) : la grandeur qui se calcule contre `objectif_capital`. Sa valeur
    saisie, s'il y en a une, est ignorée. Vide : le capital au terme.
    """
    inconnue = inconnue or CAPITAL_FINAL
    if inconnue not in INCONNUES:
        return None
    if inconnue != CAPITAL_FINAL:
        if objectif_capital is None or objectif_capital <= 0:
            return None
        if inconnue == VERSEMENT:
            versement_mensuel = None
        elif inconnue == CAPITAL_INITIAL:
            capital_initial = None
        elif inconnue == TAUX:
            taux_annuel_pct = None
        else:
            duree_ans = None
        return _resoudre(
            inconnue,
            capital_initial=capital_initial,
            versement_mensuel=versement_mensuel,
            taux_annuel_pct=taux_annuel_pct,
            duree_ans=duree_ans,
            frais_entree_pct=frais_entree_pct,
            frais_gestion_pct=frais_gestion_pct,
            inflation_pct=inflation_pct,
            objectif_capital=objectif_capital,
        )
    if capital_initial is None:
        capital_initial = 0.0 if objectif_capital is not None else None
    if capital_initial is None or taux_annuel_pct is None or duree_ans is None:
        return None
    fe = frais_entree_pct or 0.0
    fg = frais_gestion_pct or 0.0
    if not (0.0 <= fe < 100.0) or not (0.0 <= fg < 100.0):
        return None
    if inflation_pct is not None and inflation_pct <= -100.0:
        return None
    if capital_initial < 0 or duree_ans <= 0:
        return None
    if objectif_capital is not None and objectif_capital <= 0:
        return None
    calcule = False
    if versement_mensuel is None and objectif_capital is not None:
        versement_mensuel = versement_pour_objectif(
            objectif_capital=objectif_capital,
            capital_initial=capital_initial,
            taux_annuel_pct=taux_annuel_pct,
            duree_ans=duree_ans,
            frais_entree_pct=fe,
            frais_gestion_pct=fg,
        )
        if versement_mensuel is None:
            return None
        # Au centime supérieur : le versement arrondi atteint l'objectif, jamais un
        # centime en dessous.
        versement_mensuel = math.ceil(versement_mensuel * 100.0 - 1e-9) / 100.0
        calcule = True
    if versement_mensuel is None or versement_mensuel < 0:
        return None
    if capital_initial == 0 and versement_mensuel == 0:
        return None

    lignes, capital, verse, frais_entree, frais_gestion = _derouler(
        capital_initial, versement_mensuel, taux_annuel_pct, duree_ans, fe, fg, inflation_pct
    )
    return ResultatEpargne(
        capital_initial=round(capital_initial, 2),
        versement_mensuel=round(versement_mensuel, 2),
        taux_annuel_pct=taux_annuel_pct,
        duree_ans=duree_ans,
        capital_final=round(capital, 2),
        total_verse=round(verse, 2),
        gains=round(capital - verse, 2),
        projection=tuple(lignes),
        frais_entree_pct=fe,
        frais_gestion_pct=fg,
        frais_entree_total=round(frais_entree, 2),
        frais_gestion_total=round(frais_gestion, 2),
        inflation_pct=inflation_pct,
        capital_final_reel=lignes[-1].capital_reel if lignes else None,
        objectif_capital=objectif_capital,
        versement_calcule=calcule,
        inconnue=VERSEMENT if calcule else CAPITAL_FINAL,
        duree_mois=duree_ans * 12,
    )


def _resoudre(
    inconnue: str,
    *,
    capital_initial: float | None,
    versement_mensuel: float | None,
    taux_annuel_pct: float | None,
    duree_ans: int | None,
    frais_entree_pct: float | None,
    frais_gestion_pct: float | None,
    inflation_pct: float | None,
    objectif_capital: float,
) -> ResultatEpargne | None:
    """La grandeur `inconnue` résolue contre l'objectif, puis la projection qui la porte."""
    if inconnue == VERSEMENT:
        return projeter_epargne(
            capital_initial=capital_initial or 0.0, versement_mensuel=None,
            taux_annuel_pct=taux_annuel_pct, duree_ans=duree_ans,
            frais_entree_pct=frais_entree_pct, frais_gestion_pct=frais_gestion_pct,
            inflation_pct=inflation_pct, objectif_capital=objectif_capital,
        )
    fe = frais_entree_pct or 0.0
    fg = frais_gestion_pct or 0.0
    if not (0.0 <= fe < 100.0) or not (0.0 <= fg < 100.0):
        return None
    if inflation_pct is not None and inflation_pct <= -100.0:
        return None
    capital = 0.0 if capital_initial is None else capital_initial
    versement = 0.0 if versement_mensuel is None else versement_mensuel
    if capital < 0 or versement < 0:
        return None
    mois = None
    if inconnue == CAPITAL_INITIAL:
        if taux_annuel_pct is None or duree_ans is None or duree_ans <= 0:
            return None
        k = capital_initial_pour_objectif(
            objectif_capital=objectif_capital, versement_mensuel=versement,
            taux_annuel_pct=taux_annuel_pct, duree_ans=duree_ans,
            frais_entree_pct=fe, frais_gestion_pct=fg,
        )
        if k is None:
            return None
        capital = _au_centime_superieur(k)
    elif inconnue == TAUX:
        if duree_ans is None or duree_ans <= 0:
            return None
        t = taux_pour_objectif(
            objectif_capital=objectif_capital, capital_initial=capital,
            versement_mensuel=versement, duree_ans=duree_ans,
            frais_entree_pct=fe, frais_gestion_pct=fg,
        )
        if t is None:
            return None
        # Au centième de point supérieur : le taux arrondi atteint l'objectif.
        taux_annuel_pct = (math.ceil(t * 100.0 - 1e-9) / 100.0) + 0.0
    else:
        if taux_annuel_pct is None:
            return None
        mois = duree_pour_objectif(
            objectif_capital=objectif_capital, capital_initial=capital,
            versement_mensuel=versement, taux_annuel_pct=taux_annuel_pct,
            frais_entree_pct=fe, frais_gestion_pct=fg,
        )
        if not mois:
            return None
        duree_ans = math.ceil(mois / 12)
    if capital == 0 and versement == 0:
        return None
    lignes, final, verse, frais_entree, frais_gestion = _derouler(
        capital, versement, taux_annuel_pct, duree_ans, fe, fg, inflation_pct, mois=mois
    )
    return ResultatEpargne(
        capital_initial=round(capital, 2),
        versement_mensuel=round(versement, 2),
        taux_annuel_pct=taux_annuel_pct,
        duree_ans=duree_ans,
        capital_final=round(final, 2),
        total_verse=round(verse, 2),
        gains=round(final - verse, 2),
        projection=tuple(lignes),
        frais_entree_pct=fe,
        frais_gestion_pct=fg,
        frais_entree_total=round(frais_entree, 2),
        frais_gestion_total=round(frais_gestion, 2),
        inflation_pct=inflation_pct,
        capital_final_reel=lignes[-1].capital_reel if lignes else None,
        objectif_capital=objectif_capital,
        inconnue=inconnue,
        duree_mois=duree_ans * 12 if mois is None else mois,
    )


def _duree_du_resultat(r: ResultatEpargne) -> str:
    return duree_fr(r.duree_mois) if r.duree_mois else ans_fr(float(r.duree_ans))


def _effort(r: ResultatEpargne) -> str:
    """« un capital de départ de 10 000 € et 300 € par mois », ou l'un des deux."""
    parts = []
    if r.capital_initial > 0:
        parts.append(f"un capital de départ de {eur(r.capital_initial)}")
    if r.versement_mensuel > 0:
        parts.append(f"{eur(r.versement_mensuel)} par mois")
    return " et ".join(parts)


def lecture_epargne(r: ResultatEpargne) -> tuple[str, ...]:
    """Le résultat dit en phrases ; l'hypothèse de taux y est nommée comme telle."""
    lignes: list[str] = []
    duree = _duree_du_resultat(r)
    if r.versement_calcule and r.objectif_capital is not None:
        lignes.append(
            f"Pour atteindre {eur(r.objectif_capital)} en {duree}, il "
            f"faut verser {eur(r.versement_mensuel)} par mois"
            + (f" en plus d'un capital de départ de {eur(r.capital_initial)}" if r.capital_initial > 0 else "")
            + f", à l'hypothèse de {pct_fr(r.taux_annuel_pct)} par an."
        )
    elif r.inconnue == CAPITAL_INITIAL and r.objectif_capital is not None:
        lignes.append(
            f"Pour atteindre {eur(r.objectif_capital)} en {duree}, il faut placer "
            f"{eur(r.capital_initial)} au départ"
            + (f", puis verser {eur(r.versement_mensuel)} par mois" if r.versement_mensuel > 0 else "")
            + f", à l'hypothèse de {pct_fr(r.taux_annuel_pct)} par an."
        )
    elif r.inconnue == TAUX and r.objectif_capital is not None:
        lignes.append(
            f"Pour atteindre {eur(r.objectif_capital)} en {duree} avec {_effort(r)}, il faut "
            f"un rendement de {pct_fr(r.taux_annuel_pct)} par an"
            + (" avant les frais de gestion." if r.frais_gestion_pct > 0 else ".")
        )
    elif r.inconnue == DUREE and r.objectif_capital is not None:
        lignes.append(
            f"Avec {_effort(r)}, l'objectif de {eur(r.objectif_capital)} est atteint au bout "
            f"de {duree}, à l'hypothèse de {pct_fr(r.taux_annuel_pct)} par an."
        )
    lignes.append(
        ("Au rendement" if r.inconnue == TAUX else "À l'hypothèse")
        + f" de {pct_fr(r.taux_annuel_pct)} par an, l'épargne atteint "
        f"{eur(r.capital_final)} au bout de {duree}."
    )
    if r.objectif_capital is not None and r.inconnue == CAPITAL_FINAL:
        ecart = r.capital_final - r.objectif_capital
        lignes.append(
            f"L'objectif de {eur(r.objectif_capital)} est atteint, avec {eur(ecart)} de marge."
            if ecart >= 0
            else f"L'objectif de {eur(r.objectif_capital)} n'est pas atteint : il manque "
            f"{eur(-ecart)} au terme."
        )
    lignes.append(
        f"Sur ce capital, {eur(r.total_verse)} sont des versements et "
        f"{eur(r.gains)} des gains, avant toute fiscalité : elle dépend de "
        "l'enveloppe et se calcule au rachat."
    )
    if r.frais_entree_total > 0 or r.frais_gestion_total > 0:
        lignes.append(
            f"Les frais prélevés sur la durée : {eur(r.frais_entree_total)} sur les versements "
            f"et {eur(r.frais_gestion_total)} de gestion."
        )
    if r.inflation_pct is not None and r.capital_final_reel is not None:
        lignes.append(
            f"Avec une inflation de {pct_fr(r.inflation_pct)} par an (hypothèse), ce capital "
            f"vaut {eur(r.capital_final_reel)} d'aujourd'hui."
        )
    lignes.append(
        "Ce rendement est le niveau à viser, pas une promesse : un support qui le vise "
        "porte un risque de perte en capital."
        if r.inconnue == TAUX
        else "Le taux est une hypothèse de projection, pas une promesse : "
        "le même effort à un point de moins se lit dans la courbe."
    )
    return tuple(lignes)
