"""Crédit amortissable : mensualité, capacité d'emprunt, coût total.

Mathématique financière fermée, aucun barème : la formule de l'annuité constante. La seule
convention à connaître est celle de l'ASSURANCE : elle est calculée sur le capital INITIAL (le
mode le plus courant en assurance groupe), constante sur toute la durée. Une assurance sur capital
restant dû rendrait un coût plus faible ; le choix est dit dans les hypothèses.

Le taux d'effort HCSF (35 % assurance comprise, durée de 25 ans) n'est PAS un blocage ici. Le
dépassement se signale, le calcul se rend quand même.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.texte.formats_fr import euro_precis

# Repères HCSF (décision D-HCSF-2021-7, normes juridiquement contraignantes depuis
# le 2022-01-01) : ils servent au SIGNAL, pas au refus.
TAUX_EFFORT_MAX_HCSF_PCT = 35.0
DUREE_MAX_HCSF_ANS = 25


@dataclass(frozen=True)
class LigneAmortissement:
    """La photographie de fin d'année : de quoi peindre la courbe du capital."""

    annee: int
    capital_restant: float
    interets_verses_cumules: float


@dataclass(frozen=True)
class ResultatCredit:
    capital: float
    duree_mois: int
    taux_annuel_pct: float
    taux_assurance_pct: float
    mensualite_hors_assurance: float
    mensualite_assurance: float
    mensualite_totale: float
    cout_interets: float
    cout_assurance: float
    cout_total: float
    total_rembourse: float
    amortissement: tuple[LigneAmortissement, ...]
    # None tant que les revenus ne sont pas donnés.
    taux_effort_pct: float | None
    depasse_hcsf: bool | None


def _mensualite_annuite(capital: float, taux_annuel_pct: float, duree_mois: int) -> float:
    """L'annuité constante ; un taux nul rend l'amortissement linéaire, pas une division par zéro."""
    if taux_annuel_pct == 0.0:
        return capital / duree_mois
    t = taux_annuel_pct / 100.0 / 12.0
    return capital * t / (1.0 - (1.0 + t) ** -duree_mois)


def calculer_credit(
    *,
    capital: float | None,
    taux_annuel_pct: float | None,
    duree_mois: int | None,
    taux_assurance_pct: float = 0.0,
    revenus_mensuels: float | None = None,
) -> ResultatCredit | None:
    """La mensualité et le coût d'un capital emprunté, ou None si une entrée manque ou est absurde
    (montant négatif, durée nulle).
    """
    if capital is None or taux_annuel_pct is None or duree_mois is None:
        return None
    if capital <= 0 or duree_mois <= 0 or taux_annuel_pct < 0 or taux_assurance_pct < 0:
        return None

    mensualite = _mensualite_annuite(capital, taux_annuel_pct, duree_mois)
    mensualite_assurance = capital * taux_assurance_pct / 100.0 / 12.0
    mensualite_totale = mensualite + mensualite_assurance

    t = taux_annuel_pct / 100.0 / 12.0
    restant = capital
    interets_cumules = 0.0
    lignes: list[LigneAmortissement] = []
    for mois in range(1, duree_mois + 1):
        interet = restant * t
        interets_cumules += interet
        restant = max(0.0, restant - (mensualite - interet))
        if mois % 12 == 0 or mois == duree_mois:
            lignes.append(
                LigneAmortissement(
                    annee=(mois + 11) // 12,
                    capital_restant=round(restant, 2),
                    interets_verses_cumules=round(interets_cumules, 2),
                )
            )

    cout_assurance = mensualite_assurance * duree_mois
    cout_interets = mensualite * duree_mois - capital

    taux_effort: float | None = None
    depasse: bool | None = None
    if revenus_mensuels is not None and revenus_mensuels > 0:
        taux_effort = round(mensualite_totale / revenus_mensuels * 100.0, 1)
        depasse = (
            taux_effort > TAUX_EFFORT_MAX_HCSF_PCT
            or duree_mois > DUREE_MAX_HCSF_ANS * 12
        )

    return ResultatCredit(
        capital=round(capital, 2),
        duree_mois=duree_mois,
        taux_annuel_pct=taux_annuel_pct,
        taux_assurance_pct=taux_assurance_pct,
        mensualite_hors_assurance=round(mensualite, 2),
        mensualite_assurance=round(mensualite_assurance, 2),
        mensualite_totale=round(mensualite_totale, 2),
        cout_interets=round(cout_interets, 2),
        cout_assurance=round(cout_assurance, 2),
        cout_total=round(cout_interets + cout_assurance, 2),
        total_rembourse=round(mensualite_totale * duree_mois, 2),
        amortissement=tuple(lignes),
        taux_effort_pct=taux_effort,
        depasse_hcsf=depasse,
    )


def capacite_emprunt(
    *,
    mensualite_totale: float | None,
    taux_annuel_pct: float | None,
    duree_mois: int | None,
    taux_assurance_pct: float = 0.0,
) -> float | None:
    """Le capital qu'une mensualité (assurance comprise) permet d'emprunter.

    Inverse exact de `calculer_credit` : la mensualité rendue pour ce capital
    retombe sur l'entrée. L'assurance sur capital initial se retranche en part de
    mensualité constante, donc la formule reste fermée.
    """
    if mensualite_totale is None or taux_annuel_pct is None or duree_mois is None:
        return None
    if mensualite_totale <= 0 or duree_mois <= 0 or taux_annuel_pct < 0 or taux_assurance_pct < 0:
        return None
    part_assurance = taux_assurance_pct / 100.0 / 12.0
    if taux_annuel_pct == 0.0:
        return round(mensualite_totale / (1.0 / duree_mois + part_assurance), 2)
    t = taux_annuel_pct / 100.0 / 12.0
    facteur_annuite = t / (1.0 - (1.0 + t) ** -duree_mois)
    return round(mensualite_totale / (facteur_annuite + part_assurance), 2)


def lecture_credit(r: ResultatCredit) -> tuple[str, ...]:
    """Le résultat dit en phrases dont chaque nombre vient du calcul ci-dessus."""
    duree_ans = r.duree_mois / 12.0
    lignes = [
        (
            f"Pour {eur(r.capital)} sur {ans_fr(duree_ans)} à {pct_fr(r.taux_annuel_pct)}, "
            f"la mensualité est de {euro_precis(r.mensualite_totale)}"
            + (
                f", dont {euro_precis(r.mensualite_assurance)} d'assurance."
                if r.mensualite_assurance > 0
                else "."
            )
        ),
        (
            f"Le crédit coûte {eur(r.cout_total)} au total : "
            f"{eur(r.cout_interets)} d'intérêts"
            + (
                f" et {eur(r.cout_assurance)} d'assurance, "
                if r.cout_assurance > 0
                else ", "
            )
            + f"soit {pct_fr(round(r.cout_total / r.capital * 100.0, 1))} du capital emprunté."
        ),
    ]
    if r.taux_effort_pct is not None:
        constat = (
            "au-dessus du repère HCSF de 35 %"
            if r.depasse_hcsf
            else "sous le repère HCSF de 35 %"
        )
        lignes.append(
            f"Le taux d'effort ressort à {pct_fr(r.taux_effort_pct)} des revenus, {constat}."
        )
    return tuple(lignes)
