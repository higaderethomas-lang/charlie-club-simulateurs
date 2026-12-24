"""Tableau d'amortissement d'un prêt : l'échéancier réel, ligne par ligne.

`credit` donne la mensualité et la capacité par une formule fermée. Ce module déroule l'échéancier
mois par mois : l'échéance est arrondie au centime, ce qui fait dériver le capital restant dû et
impose d'ajuster la dernière échéance.

Sont pris en compte :
- l'assurance sur capital restant dû ou sur capital initial ;
- le différé partiel (intérêts seuls) ou total, et le prêt in fine ;
- le remboursement anticipé, avec son indemnité plafonnée par la loi, qui raccourcit la durée ou
  baisse l'échéance ;
- le TAEG actuariel, frais compris.

Les seules valeurs réglementaires sont les deux plafonds de l'indemnité de remboursement anticipé
et les repères du HCSF, en constantes nommées avec leur texte. Les taux d'intérêt sont des
hypothèses saisies.
"""

from __future__ import annotations

from dataclasses import dataclass

from datetime import date

from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.texte.formats_fr import euro_precis
from calculateurs_charlie.boite_a_outils.taux_usure import (
    ControleUsure,
    categorie_immobilier,
    controler_taeg,
)

# Indemnité de remboursement anticipé d'un prêt immobilier : le plus FAIBLE des
# deux plafonds, et ils n'ont PAS la même assiette (art. R313-25 du code de la
# consommation, version en vigueur depuis le 01/07/2016, NON renuméroté en
# R314-x ; vérifié au texte le 2026-09-19) : « ne peut excéder la valeur d'un
# semestre d'intérêt sur le capital REMBOURSÉ au taux moyen du prêt, sans
# pouvoir dépasser 3 % du capital RESTANT DÛ avant le remboursement ». Le
# contrat peut prévoir moins, jamais plus ; l'art. L313-48 en dispense en cas de
# vente suite à mutation professionnelle, de décès ou de cessation forcée
# d'activité. Confondre les deux assiettes est l'erreur la plus fréquente.
IRA_PLAFOND_CAPITAL_PCT = 3.0
IRA_PLAFOND_MOIS_INTERETS = 6

# Repères HCSF : ils signalent, ils ne refusent pas. Décision fondatrice D-HCSF-2021-7 du 29
# septembre 2021, applicable au 2026-01-01, modifiée par deux décisions de 2023 (29 juin et 18
# décembre, cette dernière en vigueur au 2024-01-01).
TAUX_EFFORT_MAX_HCSF_PCT = 35.0
DUREE_MAX_HCSF_ANS = 25
TOLERANCE_DIFFERE_HCSF_MOIS = 24

MODES_ASSURANCE = ("capital_initial", "capital_restant")
MODES_ANTICIPE = ("raccourcir_duree", "baisser_echeance")
# La forme du prêt : l'amortissable classique, ou l'in fine (intérêts seuls, tout le capital au
# terme). Et le différé : partiel (intérêts payés) ou total (intérêts capitalisés, seule
# l'assurance est payée).
TYPES_PRET = ("amortissable", "in_fine")
TYPES_DIFFERE = ("partiel", "total")


@dataclass(frozen=True)
class LigneEcheancier:
    """Une année du tableau : ce que l'emprunteur verse et ce qu'il doit encore."""

    annee: int
    interets: float
    capital_amorti: float
    assurance: float
    total_verse: float
    capital_restant: float


@dataclass(frozen=True)
class RemboursementAnticipe:
    """Le remboursement anticipé : l'indemnité, et ce qu'il fait gagner."""

    mois: int
    montant: float
    capital_restant_avant: float
    indemnite: float
    plafond_capital: float
    plafond_interets: float
    mode: str
    nouvelle_mensualite: float
    nouvelle_duree_mois: int
    mois_gagnes: int
    economie_interets: float


@dataclass(frozen=True)
class ResultatAmortissement:
    capital: float
    taux_annuel_pct: float
    duree_mois: int
    taux_assurance_pct: float
    mode_assurance: str
    differe_mois: int
    mensualite_hors_assurance: float
    premiere_assurance: float
    premiere_echeance: float
    derniere_echeance: float
    cout_interets: float
    cout_assurance: float
    frais_annexes: float
    cout_total: float
    total_rembourse: float
    taeg_pct: float | None
    echeancier: tuple[LigneEcheancier, ...]
    # None tant que les revenus ne sont pas déclarés.
    taux_effort_pct: float | None
    depasse_hcsf: bool | None
    anticipe: RemboursementAnticipe | None
    # Le même prêt à d'autres taux et d'autres durées.
    sensibilite: tuple[tuple[float, tuple[float, ...]], ...]
    taux_sensibilite: tuple[float, ...]
    type_pret: str = "amortissable"
    type_differe: str = "partiel"
    # Le TAEG contre le seuil de l'usure de sa catégorie ; None sans TAEG.
    usure: ControleUsure | None = None


def mensualite_annuite(capital: float, taux_annuel_pct: float, duree_mois: int) -> float:
    """L'annuité constante, non arrondie ; taux nul = amortissement linéaire."""
    if duree_mois <= 0:
        return 0.0
    if taux_annuel_pct == 0.0:
        return capital / duree_mois
    t = taux_annuel_pct / 100.0 / 12.0
    return capital * t / (1.0 - (1.0 + t) ** -duree_mois)


def _assurance_du_mois(
    *,
    capital_initial: float,
    capital_restant: float,
    taux_assurance_pct: float,
    mode_assurance: str,
) -> float:
    base = capital_initial if mode_assurance == "capital_initial" else capital_restant
    return base * taux_assurance_pct / 100.0 / 12.0


def _taeg(
    *,
    capital: float,
    frais_annexes: float,
    flux: list[float],
) -> float | None:
    """Le taux annuel qui égalise le capital NET reçu et les échéances actualisées.

    Convention de l'article R314-3 du code de la consommation ET DE SON ANNEXE (c'est l'annexe
    qui porte l'équation d'actualisation). La résolution est une dichotomie : la fonction est
    strictement décroissante en taux, donc le changement de signe suffit.

    NE PAS CONFONDRE AVEC LA MENSUALITÉ : elle se calcule au taux
    PROPORTIONNEL (annuel divisé par douze), le TAEG au taux ACTUARIEL. Deux
    conventions, deux formules, dans le même module.
    """
    net = capital - frais_annexes
    if net <= 0 or not flux:
        return None

    def valeur(taux: float) -> float:
        return sum(f / (1.0 + taux) ** ((k + 1) / 12.0) for k, f in enumerate(flux)) - net

    bas, haut = 0.0, 1.0
    if valeur(bas) < 0:
        # Les échéances ne remboursent même pas le capital : pas de TAEG à rendre.
        return None
    if valeur(haut) > 0:
        return None
    for _ in range(200):
        milieu = (bas + haut) / 2.0
        if valeur(milieu) > 0:
            bas = milieu
        else:
            haut = milieu
    return round((bas + haut) / 2.0 * 100.0, 2)


def _derouler(
    *,
    capital: float,
    taux_annuel_pct: float,
    duree_mois: int,
    taux_assurance_pct: float,
    mode_assurance: str,
    differe_mois: int,
    mensualite: float,
    differe_total: bool = False,
    in_fine: bool = False,
) -> tuple[list[tuple[float, float, float, float]], float]:
    """Le déroulé mois par mois : (intérêts, capital amorti, assurance, restant).

    L'échéance est ARRONDIE AU CENTIME, comme au contrat : c'est ce qui fait dériver le solde et
    impose d'ajuster la dernière. Rend aussi la dernière échéance réellement appelée.

    LE DIFFÉRÉ TOTAL CAPITALISE : pendant le différé, l'emprunteur ne paie que l'assurance, et les
    intérêts du mois s'ajoutent au capital dû. La ligne le dit par un capital amorti NÉGATIF
    (moins les intérêts capitalisés) : la somme intérêts + capital + assurance reste ce que
    l'emprunteur verse, et le capital amorti cumulé retombe sur le capital emprunté. L'IN FINE
    paie les intérêts chaque mois et tout le capital à la dernière échéance.
    """
    t = taux_annuel_pct / 100.0 / 12.0
    restant = capital
    mois_total = differe_mois + duree_mois
    lignes: list[tuple[float, float, float, float]] = []
    derniere = 0.0
    for mois in range(1, mois_total + 1):
        interet = restant * t
        assurance = _assurance_du_mois(
            capital_initial=capital,
            capital_restant=restant,
            taux_assurance_pct=taux_assurance_pct,
            mode_assurance=mode_assurance,
        )
        if in_fine:
            if mois == mois_total:
                amorti = restant
                echeance = round(restant + interet, 2)
            else:
                amorti = 0.0
                echeance = interet
        elif mois <= differe_mois and differe_total:
            # Différé TOTAL : rien que l'assurance ; les intérêts grossissent le capital.
            amorti = -interet
            echeance = 0.0
        elif mois <= differe_mois:
            # Différé PARTIEL : l'emprunteur paie les intérêts, le capital ne bouge pas.
            amorti = 0.0
            echeance = interet
        else:
            amorti = round(mensualite, 2) - interet
            echeance = round(mensualite, 2)
            if mois == mois_total or amorti >= restant:
                # Dernière échéance : elle solde, au centime près.
                amorti = restant
                echeance = round(restant + interet, 2)
        restant = max(0.0, restant - amorti)
        lignes.append((interet, amorti, assurance, restant))
        derniere = echeance + assurance
        if restant <= 0 and mois >= differe_mois + 1:
            break
    return lignes, round(derniere, 2)


def _grille_sensibilite(
    *,
    capital: float,
    taux_annuel_pct: float,
    duree_mois: int,
    taux_assurance_pct: float,
) -> tuple[tuple[float, ...], tuple[tuple[float, tuple[float, ...]], ...]]:
    """Le même capital à cinq taux et à quatre durées."""
    taux = tuple(
        round(taux_annuel_pct + ecart, 2)
        for ecart in (-1.0, -0.5, 0.0, 0.5, 1.0)
        if taux_annuel_pct + ecart >= 0
    )
    durees = sorted({120, 180, 240, 300, duree_mois})
    lignes = []
    for duree in durees:
        assurance_mois = capital * taux_assurance_pct / 100.0 / 12.0
        valeurs = tuple(
            round(mensualite_annuite(capital, tx, duree) + assurance_mois, 2)
            for tx in taux
        )
        lignes.append((duree / 12.0, valeurs))
    return taux, tuple(lignes)


def _appliquer_anticipe(
    *,
    capital: float,
    taux_annuel_pct: float,
    duree_mois: int,
    taux_assurance_pct: float,
    mode_assurance: str,
    differe_mois: int,
    mensualite: float,
    mois_anticipe: int,
    montant_anticipe: float,
    mode_anticipe: str,
    cout_interets_initial: float,
) -> tuple[RemboursementAnticipe, float] | None:
    """Le remboursement anticipé : son indemnité légale et ce qu'il fait gagner.

    L'indemnité est le plus faible des deux plafonds, jamais leur moyenne ni leur somme.
    """
    lignes, _ = _derouler(
        capital=capital,
        taux_annuel_pct=taux_annuel_pct,
        duree_mois=duree_mois,
        taux_assurance_pct=taux_assurance_pct,
        mode_assurance=mode_assurance,
        differe_mois=differe_mois,
        mensualite=mensualite,
    )
    if mois_anticipe < 1 or mois_anticipe > len(lignes):
        return None
    restant_avant = lignes[mois_anticipe - 1][3]
    if restant_avant <= 0:
        return None
    montant = min(montant_anticipe, restant_avant)
    if montant <= 0:
        return None

    plafond_capital = restant_avant * IRA_PLAFOND_CAPITAL_PCT / 100.0
    plafond_interets = montant * taux_annuel_pct / 100.0 / 12.0 * IRA_PLAFOND_MOIS_INTERETS
    indemnite = min(plafond_capital, plafond_interets)

    interets_avant = sum(l[0] for l in lignes[:mois_anticipe])
    restant_apres = restant_avant - montant
    mois_restants = (differe_mois + duree_mois) - mois_anticipe

    if restant_apres <= 0:
        nouvelle_mensualite = 0.0
        interets_apres = 0.0
        nouvelle_duree = mois_anticipe
    elif mode_anticipe == "baisser_echeance":
        # La durée ne bouge pas, l'échéance baisse.
        nouvelle_mensualite = mensualite_annuite(restant_apres, taux_annuel_pct, mois_restants)
        suite, _ = _derouler(
            capital=restant_apres,
            taux_annuel_pct=taux_annuel_pct,
            duree_mois=mois_restants,
            taux_assurance_pct=0.0,
            mode_assurance=mode_assurance,
            differe_mois=0,
            mensualite=nouvelle_mensualite,
        )
        interets_apres = sum(l[0] for l in suite)
        nouvelle_duree = mois_anticipe + mois_restants
    else:
        # L'échéance ne bouge pas, la durée raccourcit : c'est le mode qui fait gagner le plus
        # d'intérêts.
        nouvelle_mensualite = mensualite
        suite, _ = _derouler(
            capital=restant_apres,
            taux_annuel_pct=taux_annuel_pct,
            duree_mois=mois_restants,
            taux_assurance_pct=0.0,
            mode_assurance=mode_assurance,
            differe_mois=0,
            mensualite=mensualite,
        )
        interets_apres = sum(l[0] for l in suite)
        nouvelle_duree = mois_anticipe + len(suite)

    cout_interets_apres = interets_avant + interets_apres
    economie = cout_interets_initial - cout_interets_apres - indemnite

    return (
        RemboursementAnticipe(
            mois=mois_anticipe,
            montant=round(montant, 2),
            capital_restant_avant=round(restant_avant, 2),
            indemnite=round(indemnite, 2),
            plafond_capital=round(plafond_capital, 2),
            plafond_interets=round(plafond_interets, 2),
            mode=mode_anticipe,
            nouvelle_mensualite=round(nouvelle_mensualite, 2),
            nouvelle_duree_mois=nouvelle_duree,
            mois_gagnes=max(0, (differe_mois + duree_mois) - nouvelle_duree),
            economie_interets=round(economie, 2),
        ),
        cout_interets_apres,
    )


def mensualite_du_pret(
    *,
    capital: float,
    taux_annuel_pct: float,
    duree_mois: int,
    differe_mois: int = 0,
    type_pret: str = "amortissable",
    type_differe: str = "partiel",
) -> float:
    """L'échéance hors assurance, non arrondie, une fois le différé passé.

    In fine : les intérêts du mois, le capital au terme. Différé total : l'annuité sur le
    capital grossi des intérêts capitalisés pendant le différé."""
    t = taux_annuel_pct / 100.0 / 12.0
    if type_pret == "in_fine":
        return capital * t
    base = capital * (1.0 + t) ** differe_mois if type_differe == "total" else capital
    return mensualite_annuite(base, taux_annuel_pct, duree_mois)


def derouler_pret(
    *,
    capital: float,
    taux_annuel_pct: float,
    duree_mois: int,
    taux_assurance_pct: float = 0.0,
    mode_assurance: str = "capital_initial",
    differe_mois: int = 0,
    type_pret: str = "amortissable",
    type_differe: str = "partiel",
) -> list[tuple[float, float, float, float]]:
    """Le déroulé mois par mois d'un prêt, (intérêts, capital amorti, assurance, restant) :
    le même que l'échéancier, pour les calculs qui en lisent les années (investissement
    locatif, lissage)."""
    mensualite = mensualite_du_pret(
        capital=capital,
        taux_annuel_pct=taux_annuel_pct,
        duree_mois=duree_mois,
        differe_mois=differe_mois,
        type_pret=type_pret,
        type_differe=type_differe,
    )
    lignes, _ = _derouler(
        capital=capital,
        taux_annuel_pct=taux_annuel_pct,
        duree_mois=duree_mois,
        taux_assurance_pct=taux_assurance_pct,
        mode_assurance=mode_assurance,
        differe_mois=differe_mois,
        mensualite=mensualite,
        differe_total=type_differe == "total",
        in_fine=type_pret == "in_fine",
    )
    return lignes


def calculer_amortissement(
    *,
    capital: float | None,
    taux_annuel_pct: float | None,
    duree_mois: int | None,
    taux_assurance_pct: float = 0.0,
    mode_assurance: str = "capital_initial",
    differe_mois: int = 0,
    frais_dossier: float = 0.0,
    frais_garantie: float = 0.0,
    revenus_mensuels: float | None = None,
    mois_anticipe: int | None = None,
    montant_anticipe: float | None = None,
    mode_anticipe: str = "raccourcir_duree",
    type_pret: str = "amortissable",
    type_differe: str = "partiel",
    date_offre: date | None = None,
) -> ResultatAmortissement | None:
    """L'échéancier complet d'un prêt, ou None si une entrée manque."""
    if capital is None or taux_annuel_pct is None or duree_mois is None:
        return None
    if capital <= 0 or duree_mois <= 0 or taux_annuel_pct < 0 or taux_assurance_pct < 0:
        return None
    if mode_assurance not in MODES_ASSURANCE or mode_anticipe not in MODES_ANTICIPE:
        return None
    if differe_mois < 0 or frais_dossier < 0 or frais_garantie < 0:
        return None
    if type_pret not in TYPES_PRET or type_differe not in TYPES_DIFFERE:
        return None
    if type_pret == "in_fine":
        # Un in fine n'a pas de différé : il EST un différé d'amortissement de toute la
        # durée. Le compter en plus allongerait le prêt.
        differe_mois = 0

    mensualite = mensualite_du_pret(
        capital=capital,
        taux_annuel_pct=taux_annuel_pct,
        duree_mois=duree_mois,
        differe_mois=differe_mois,
        type_pret=type_pret,
        type_differe=type_differe,
    )
    lignes, derniere_echeance = _derouler(
        capital=capital,
        taux_annuel_pct=taux_annuel_pct,
        duree_mois=duree_mois,
        taux_assurance_pct=taux_assurance_pct,
        mode_assurance=mode_assurance,
        differe_mois=differe_mois,
        mensualite=mensualite,
        differe_total=type_differe == "total",
        in_fine=type_pret == "in_fine",
    )

    cout_interets = sum(l[0] for l in lignes)
    cout_assurance = sum(l[2] for l in lignes)
    frais_annexes = frais_dossier + frais_garantie

    anticipe: RemboursementAnticipe | None = None
    # Le remboursement anticipé se joue sur un amortissable à différé partiel : celui d'un
    # in fine ou d'un différé total change la nature du prêt, il ne se simule pas ici.
    anticipe_possible = type_pret == "amortissable" and type_differe == "partiel"
    if (
        anticipe_possible
        and mois_anticipe is not None
        and montant_anticipe is not None
        and montant_anticipe > 0
    ):
        applique = _appliquer_anticipe(
            capital=capital,
            taux_annuel_pct=taux_annuel_pct,
            duree_mois=duree_mois,
            taux_assurance_pct=taux_assurance_pct,
            mode_assurance=mode_assurance,
            differe_mois=differe_mois,
            mensualite=mensualite,
            mois_anticipe=mois_anticipe,
            montant_anticipe=montant_anticipe,
            mode_anticipe=mode_anticipe,
            cout_interets_initial=cout_interets,
        )
        if applique is not None:
            anticipe = applique[0]

    # L'échéancier annuel.
    par_annee: list[LigneEcheancier] = []
    for depart in range(0, len(lignes), 12):
        tranche = lignes[depart:depart + 12]
        par_annee.append(
            LigneEcheancier(
                annee=depart // 12 + 1,
                interets=round(sum(l[0] for l in tranche), 2),
                capital_amorti=round(sum(l[1] for l in tranche), 2),
                assurance=round(sum(l[2] for l in tranche), 2),
                total_verse=round(sum(l[0] + l[1] + l[2] for l in tranche), 2),
                capital_restant=round(tranche[-1][3], 2),
            )
        )

    flux = [l[0] + l[1] + l[2] for l in lignes]
    taeg = _taeg(capital=capital, frais_annexes=frais_annexes, flux=flux)

    premiere_assurance = lignes[0][2] if lignes else 0.0
    premiere_echeance = (lignes[0][0] + lignes[0][1] + lignes[0][2]) if lignes else 0.0

    taux_effort: float | None = None
    depasse: bool | None = None
    if revenus_mensuels is not None and revenus_mensuels > 0:
        # Le taux d'effort se juge sur l'échéance la PLUS LOURDE supportée, pas sur la première :
        # en différé, la première ment. In fine : le remboursement du capital au terme n'est pas
        # une échéance du budget (il est adossé à une épargne) ; l'effort se lit sur les mois
        # courants.
        courants = lignes[:-1] if type_pret == "in_fine" and len(lignes) > 1 else lignes
        echeance_max = max(l[0] + l[1] + l[2] for l in courants) if courants else 0.0
        taux_effort = round(echeance_max / revenus_mensuels * 100.0, 1)
        # La durée admise intègre la tolérance de différé, bornée à 24 mois : un
        # différé de trois ans ne fabrique pas une durée maximale de 28 ans.
        duree_admise_mois = DUREE_MAX_HCSF_ANS * 12 + min(
            differe_mois, TOLERANCE_DIFFERE_HCSF_MOIS
        )
        depasse = (
            taux_effort > TAUX_EFFORT_MAX_HCSF_PCT
            or (differe_mois + duree_mois) > duree_admise_mois
        )

    # La grille croise des annuités : un in fine n'en a pas (son échéance est l'intérêt).
    taux_grille, sensibilite = (
        _grille_sensibilite(
            capital=capital,
            taux_annuel_pct=taux_annuel_pct,
            duree_mois=duree_mois,
            taux_assurance_pct=taux_assurance_pct,
        )
        if type_pret == "amortissable"
        else ((), ())
    )

    return ResultatAmortissement(
        capital=round(capital, 2),
        taux_annuel_pct=taux_annuel_pct,
        duree_mois=duree_mois,
        taux_assurance_pct=taux_assurance_pct,
        mode_assurance=mode_assurance,
        differe_mois=differe_mois,
        mensualite_hors_assurance=round(mensualite, 2),
        premiere_assurance=round(premiere_assurance, 2),
        premiere_echeance=round(premiere_echeance, 2),
        derniere_echeance=derniere_echeance,
        cout_interets=round(cout_interets, 2),
        cout_assurance=round(cout_assurance, 2),
        frais_annexes=round(frais_annexes, 2),
        cout_total=round(cout_interets + cout_assurance + frais_annexes, 2),
        total_rembourse=round(capital + cout_interets + cout_assurance + frais_annexes, 2),
        taeg_pct=taeg,
        echeancier=tuple(par_annee),
        taux_effort_pct=taux_effort,
        depasse_hcsf=depasse,
        anticipe=anticipe,
        sensibilite=sensibilite,
        taux_sensibilite=taux_grille,
        type_pret=type_pret,
        type_differe=type_differe,
        # La catégorie se lit sur la durée totale, différé compris ; le prêt est à taux fixe.
        usure=controler_taeg(taeg, categorie_immobilier(differe_mois + duree_mois), date_offre),
    )


def lecture_amortissement(r: ResultatAmortissement) -> tuple[str, ...]:
    """Le tableau dit en phrases : chaque nombre sort du déroulé ci-dessus."""
    duree_ans = (r.differe_mois + r.duree_mois) / 12.0
    lignes = [
        (
            f"Pour {eur(r.capital)} sur {ans_fr(duree_ans)} à {pct_fr(r.taux_annuel_pct)}, "
            f"la mensualité est de {euro_precis(r.premiere_echeance)}"
            + (
                f", dont {euro_precis(r.premiere_assurance)} d'assurance."
                if r.premiere_assurance > 0
                else "."
            )
        ),
        (
            f"Le prêt coûte {eur(r.cout_total)} : {eur(r.cout_interets)} d'intérêts"
            + (f", {eur(r.cout_assurance)} d'assurance" if r.cout_assurance > 0 else "")
            + (f" et {eur(r.frais_annexes)} de frais" if r.frais_annexes > 0 else "")
            + f". Le client rembourse {eur(r.total_rembourse)} au total."
        ),
    ]
    if r.taeg_pct is not None:
        lignes.append(
            f"Le TAEG ressort à {pct_fr(r.taeg_pct)} : c'est le seul taux qui "
            "compare deux offres, parce qu'il intègre l'assurance et les frais."
        )
    if r.usure is not None and r.usure.depasse is False:
        lignes.append(r.usure.message)
    if r.mode_assurance == "capital_restant":
        lignes.append(
            "L'assurance est calculée sur le capital restant dû : elle décroît "
            f"de {eur(r.premiere_assurance)} le premier mois vers zéro au terme."
        )
    if r.type_pret == "in_fine":
        lignes.append(
            f"Prêt in fine : le client paie les intérêts chaque mois et rembourse les "
            f"{eur(r.capital)} en une fois, à la dernière mensualité de "
            f"{eur(r.derniere_echeance)}."
        )
    elif r.differe_mois > 0 and r.type_differe == "total":
        lignes.append(
            f"Les {r.differe_mois} premiers mois sont en différé total : le client ne "
            "paie que l'assurance, les intérêts s'ajoutent au capital dû, qui grossit "
            "avant de s'amortir."
        )
    elif r.differe_mois > 0:
        lignes.append(
            f"Les {r.differe_mois} premiers mois sont en différé partiel : le "
            "client paie les intérêts, le capital ne descend pas."
        )
    if r.anticipe is not None:
        a = r.anticipe
        plafond = (
            "3 % du capital restant dû"
            if a.plafond_capital <= a.plafond_interets
            else "six mois d'intérêts"
        )
        if a.mode == "raccourcir_duree":
            effet = (
                f"la durée tombe à {ans_fr(a.nouvelle_duree_mois / 12.0)}, "
                f"soit {a.mois_gagnes} mois de moins"
            )
        else:
            effet = f"la mensualité tombe à {eur(a.nouvelle_mensualite)}"
        lignes.append(
            f"Rembourser {eur(a.montant)} au mois {a.mois} coûte "
            f"{eur(a.indemnite)} d'indemnité (le plafond retenu est {plafond}) et "
            f"{effet} : {eur(a.economie_interets)} d'intérêts économisés, "
            "indemnité déduite."
        )
    if r.taux_effort_pct is not None:
        constat = (
            "au-dessus du repère HCSF de 35 %"
            if r.depasse_hcsf
            else "sous le repère HCSF de 35 %"
        )
        lignes.append(
            f"Le taux d'effort ressort à {pct_fr(r.taux_effort_pct)} des revenus, "
            f"{constat}."
        )
    return tuple(lignes)
