"""Le montage d'un financement : le lissage de plusieurs prêts, et le prêt relais.

Deux questions que l'échéancier d'un prêt seul ne règle pas.

LE LISSAGE. Deux prêts de durées et de différés différents font des échéances en escalier. Le
LISSAGE module l'échéance du prêt principal pour que le TOTAL reste constant : l'emprunteur paie
la même somme tant que le prêt principal court. La condition se résout en un nombre : l'échéance
totale P telle que les échéances du principal (P moins celles des autres prêts) remboursent
exactement son capital à son taux. Une échéance du principal ne descend jamais sous ses intérêts
du mois (pas d'amortissement négatif, que les banques refusent) : quand les autres prêts pèsent
trop, l'échéance totale dépasse P ce mois-là, et la lecture le dit (« lissage incomplet »).

LE RELAIS. Le PRÊT RELAIS avance une part de la valeur du bien à vendre, rembourse le prêt qui le
grève, et laisse le reste au financement du nouvel achat ; un prêt complémentaire boucle le plan.
Le relais se rembourse en une fois à la vente.

AUCUN TAUX PROPOSÉ ICI. Taux, durées et QUOTITÉ du relais sont des hypothèses saisies : aucune
règle légale ne fixe la quotité, c'est la pratique de la banque (le défaut affiché est une valeur
courante, modifiable, et la note le dit). Les frais d'acquisition du nouveau bien viennent de
`fiscalite.frais_notaire`, les échéances de `amortissement` (un seul déroulé pour tous les prêts).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import (
    DUREE_MAX_HCSF_ANS,
    TAUX_EFFORT_MAX_HCSF_PCT,
    TYPES_DIFFERE,
    _taeg,
    derouler_pret,
    mensualite_annuite,
)
from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.boite_a_outils.taux_usure import (
    ControleUsure,
    categorie_immobilier,
    controler_taeg,
)
from calculateurs_charlie.fiscalite.frais_notaire import calculer_frais_notaire

# --- Le lissage --------------------------------------------------------------------


@dataclass(frozen=True)
class PretSecondaire:
    """Un prêt à échéancier propre (prêt à taux zéro, prêt employeur, prêt aidé)."""

    capital: float
    taux_annuel_pct: float
    duree_mois: int
    differe_mois: int = 0
    type_differe: str = "partiel"
    libelle: str = ""


@dataclass(frozen=True)
class Palier:
    """Une période où l'échéance de chaque prêt est la même mois après mois."""

    du_mois: int
    au_mois: int
    principal: float
    autres: float
    total: float


@dataclass(frozen=True)
class ResultatLissage:
    capital_principal: float
    taux_principal_pct: float
    duree_principal_mois: int
    capital_autres: float
    echeance_lissee: float
    paliers: tuple[Palier, ...]
    # Sans lissage : le principal en annuité constante, les autres par-dessus.
    premiere_echeance_sans_lissage: float
    echeance_max_sans_lissage: float
    paliers_sans_lissage: tuple[Palier, ...]
    interets_principal_lisse: float
    interets_principal_sans_lissage: float
    surcout_lissage: float
    interets_autres: float
    lissage_complet: bool
    autres_au_dela_du_principal: bool
    taux_effort_pct: float | None
    depasse_hcsf: bool | None


def _echeances_secondaires(prets: tuple[PretSecondaire, ...], horizon: int) -> tuple[list[float], float]:
    """La somme des échéances (hors assurance) des autres prêts, mois par mois, et leurs
    intérêts totaux. Au-delà de l'horizon, les mois sont ajoutés tels quels."""
    total: list[float] = []
    interets = 0.0
    for p in prets:
        lignes = derouler_pret(
            capital=p.capital,
            taux_annuel_pct=p.taux_annuel_pct,
            duree_mois=p.duree_mois,
            differe_mois=p.differe_mois,
            type_differe=p.type_differe,
        )
        interets += sum(l[0] for l in lignes)
        for i, l in enumerate(lignes):
            verse = l[0] + l[1]
            if i >= len(total):
                total.append(0.0)
            total[i] += verse
    if len(total) < horizon:
        total += [0.0] * (horizon - len(total))
    return total, interets


def _principal_avec(
    capital: float, t: float, n: int, cible: float, autres: list[float], *, solder: bool
) -> tuple[float, list[float], float]:
    """(capital restant au terme, échéances du principal, intérêts) quand le TOTAL vise
    `cible` : l'échéance du principal est la cible moins les autres, jamais sous ses
    intérêts du mois. `solder` : la dernière échéance rembourse ce qui reste."""
    restant = capital
    echeances: list[float] = []
    interets = 0.0
    for m in range(n):
        interet = restant * t
        echeance = min(max(cible - autres[m], interet), restant + interet)
        if solder and m == n - 1:
            echeance = restant + interet
        interets += interet
        restant -= echeance - interet
        echeances.append(echeance)
    return restant, echeances, interets


def _paliers(principal: list[float], autres: list[float]) -> tuple[Palier, ...]:
    """Les mois consécutifs de même échéance, regroupés (au centime)."""
    paliers: list[Palier] = []
    n = max(len(principal), len(autres))
    debut = 0
    def cle(i: int) -> tuple[float, float]:
        p = principal[i] if i < len(principal) else 0.0
        a = autres[i] if i < len(autres) else 0.0
        return (p, a)

    def change(i: int, j: int) -> bool:
        # Un euro d'écart (l'ajustement de la dernière échéance d'un prêt) ne fait pas un
        # palier.
        return any(abs(x - y) >= 1.0 for x, y in zip(cle(i), cle(j)))

    for m in range(1, n + 1):
        if m == n or change(m, debut):
            p = principal[debut] if debut < len(principal) else 0.0
            a = autres[debut] if debut < len(autres) else 0.0
            paliers.append(
                Palier(
                    du_mois=debut + 1,
                    au_mois=m,
                    principal=round(p, 2),
                    autres=round(a, 2),
                    total=round(p + a, 2),
                )
            )
            debut = m
    # La dernière échéance du principal solde au centime : elle ne fait pas un palier.
    if len(paliers) >= 2 and paliers[-1].du_mois == paliers[-1].au_mois:
        dernier = paliers.pop()
        avant = paliers.pop()
        paliers.append(
            Palier(avant.du_mois, dernier.au_mois, avant.principal, avant.autres, avant.total)
        )
    return tuple(paliers)


def calculer_lissage(
    *,
    capital_principal: float | None,
    taux_principal_pct: float | None,
    duree_principal_mois: int | None,
    autres: tuple[PretSecondaire, ...] = (),
    revenus_mensuels: float | None = None,
) -> ResultatLissage | None:
    """L'échéance totale constante d'un financement à plusieurs prêts, ou None.

    Sans autre prêt, le lissage est l'annuité du principal : le résultat le montre."""
    if capital_principal is None or taux_principal_pct is None or duree_principal_mois is None:
        return None
    if capital_principal <= 0 or taux_principal_pct < 0 or duree_principal_mois <= 0:
        return None
    for p in autres:
        if (
            p.capital <= 0
            or p.taux_annuel_pct < 0
            or p.duree_mois <= 0
            or p.differe_mois < 0
            or p.type_differe not in TYPES_DIFFERE
        ):
            return None

    n = duree_principal_mois
    t = taux_principal_pct / 100.0 / 12.0
    flux_autres, interets_autres = _echeances_secondaires(autres, n)

    # La cible P : le capital restant au terme décroît avec P, une dichotomie suffit.
    bas, haut = 0.0, capital_principal * (1.0 + t) ** n + sum(flux_autres[:n]) + 1.0
    for _ in range(200):
        milieu = (bas + haut) / 2.0
        restant, _, _ = _principal_avec(capital_principal, t, n, milieu, flux_autres, solder=False)
        if restant > 0:
            bas = milieu
        else:
            haut = milieu
    cible = (bas + haut) / 2.0
    _, principal_lisse, interets_lisse = _principal_avec(
        capital_principal, t, n, cible, flux_autres, solder=True
    )

    # Sans lissage : l'annuité du principal, les autres par-dessus.
    sans = derouler_pret(capital=capital_principal, taux_annuel_pct=taux_principal_pct, duree_mois=n)
    principal_sans = [l[0] + l[1] for l in sans]
    # L'arrondi peut solder le prêt un mois trop tôt : les mois restants ne paient rien.
    principal_sans += [0.0] * (n - len(principal_sans))
    interets_sans = sum(l[0] for l in sans)

    totaux_lisses = [principal_lisse[m] + flux_autres[m] for m in range(n)]
    complet = all(abs(x - cible) < 0.5 for x in totaux_lisses[:-1]) if n > 1 else True
    totaux_sans = [principal_sans[m] + flux_autres[m] for m in range(n)]

    taux_effort = depasse = None
    if revenus_mensuels is not None and revenus_mensuels > 0:
        plus_lourde = max(totaux_lisses[:-1] or totaux_lisses)
        taux_effort = round(plus_lourde / revenus_mensuels * 100.0, 1)
        depasse = taux_effort > TAUX_EFFORT_MAX_HCSF_PCT or n > DUREE_MAX_HCSF_ANS * 12

    return ResultatLissage(
        capital_principal=round(capital_principal, 2),
        taux_principal_pct=taux_principal_pct,
        duree_principal_mois=n,
        capital_autres=round(sum(p.capital for p in autres), 2),
        echeance_lissee=round(cible, 2),
        paliers=_paliers(principal_lisse, flux_autres),
        premiere_echeance_sans_lissage=round(totaux_sans[0], 2),
        echeance_max_sans_lissage=round(max(totaux_sans[:-1] or totaux_sans), 2),
        paliers_sans_lissage=_paliers(principal_sans, flux_autres),
        interets_principal_lisse=round(interets_lisse, 2),
        interets_principal_sans_lissage=round(interets_sans, 2),
        surcout_lissage=round(interets_lisse - interets_sans, 2),
        interets_autres=round(interets_autres, 2),
        lissage_complet=complet,
        autres_au_dela_du_principal=len(flux_autres) > n,
        taux_effort_pct=taux_effort,
        depasse_hcsf=depasse,
    )


def lecture_lissage(r: ResultatLissage) -> tuple[str, ...]:
    lignes = [
        (
            f"Lissé, le financement coûte {eur(r.echeance_lissee)} par mois, tous prêts "
            f"confondus, pendant les {ans_fr(r.duree_principal_mois / 12.0)} du prêt "
            "principal (hors assurance)."
        ),
        (
            f"Sans lissage, le client paierait {eur(r.premiere_echeance_sans_lissage)} au "
            f"départ, et jusqu'à {eur(r.echeance_max_sans_lissage)} le mois le plus "
            "lourd."
        ),
    ]
    if r.surcout_lissage >= 1:
        lignes.append(
            f"Le lissage retarde l'amortissement du principal : {eur(r.surcout_lissage)} "
            "d'intérêts de plus sur sa durée, le prix d'une mensualité constante."
        )
    elif r.surcout_lissage <= -1:
        lignes.append(
            f"Le lissage avance l'amortissement du principal pendant le différé des autres "
            f"prêts : {eur(-r.surcout_lissage)} d'intérêts de moins sur sa durée."
        )
    if not r.lissage_complet:
        lignes.append(
            "Lissage incomplet : certains mois, les autres prêts dépassent à eux seuls "
            "la mensualité visée ; le principal y paie ses seuls intérêts et le total "
            "monte."
        )
    if r.autres_au_dela_du_principal:
        lignes.append(
            "Un autre prêt court au-delà du principal : après son terme, la mensualité "
            "n'est plus lissée."
        )
    if r.taux_effort_pct is not None:
        constat = "au-dessus du repère HCSF de 35 %" if r.depasse_hcsf else "sous le repère HCSF de 35 %"
        lignes.append(f"Le taux d'effort ressort à {pct_fr(r.taux_effort_pct)} des revenus, {constat}.")
    return tuple(lignes)


# --- Le prêt relais ----------------------------------------------------------------

# LA QUOTITÉ DU RELAIS N'EST PAS UNE RÈGLE (aucun texte ne la fixe) : c'est la part de la valeur
# du bien que la banque avance, selon sa politique et la qualité de l'estimation. 70 % est la
# valeur la plus courante d'un bien estimé par un professionnel, à remplacer par celle de la
# banque.
QUOTITE_RELAIS_USUELLE_PCT = 70.0
DUREE_RELAIS_USUELLE_MOIS = 12
MODES_RELAIS = ("interets_payes", "franchise_totale")
QUOTITE_RELAIS_HORS_EFFORT_HCSF_PCT = 80.0


@dataclass(frozen=True)
class ResultatRelais:
    valeur_bien_vendu: float
    quotite_pct: float
    relais_brut: float
    capital_restant_du_repris: float
    relais_disponible: float
    taux_relais_pct: float
    duree_relais_mois: int
    mode_relais: str
    mensualite_relais: float
    cout_relais: float
    a_rembourser_a_la_vente: float
    prix_achat: float
    frais_acquisition: float
    cout_achat: float
    apport: float
    pret_complementaire: float
    mensualite_complementaire: float
    taux_complementaire_pct: float | None
    duree_complementaire_mois: int | None
    reste_a_la_vente: float  # ce que la vente laisse une fois le relais soldé
    effort_pendant_relais: float | None
    effort_apres_relais: float | None
    depasse_hcsf: bool | None
    # Le taux d'effort au sens du HCSF (décision D-HCSF-2021-7, art. 4 bis, en vigueur au
    # 01/01/2024) : un relais dont la quotité (relais sur valeur du bien, nette du capital
    # restant dû) ne dépasse pas 80 % en est exclu ; au-delà, ses intérêts y entrent.
    quotite_hcsf_pct: float = 0.0
    relais_dans_effort_hcsf: bool = False
    effort_hcsf: float | None = None
    # Le TAEG du relais et celui du prêt complémentaire (hors frais de dossier et de garantie)
    # contre le seuil de l'usure de leur catégorie.
    usure_relais: ControleUsure | None = None
    usure_complementaire: ControleUsure | None = None
    crd_au_dela_du_relais: float = 0.0


def calculer_pret_relais(
    *,
    valeur_bien_vendu: float | None,
    prix_achat: float | None,
    capital_restant_du: float | None = None,
    quotite_pct: float | None = None,
    taux_relais_pct: float | None = None,
    duree_relais_mois: int | None = None,
    mode_relais: str | None = None,
    frais_acquisition: float | None = None,
    type_bien: str | None = None,
    taux_dmto_pct: float | None = None,
    departement: str | None = None,
    apport: float | None = None,
    taux_complementaire_pct: float | None = None,
    duree_complementaire_ans: int | None = None,
    taux_assurance_pct: float | None = None,
    revenus_mensuels: float | None = None,
    charges_credit_existantes: float | None = None,
    date_offre: date | None = None,
) -> ResultatRelais | None:
    """Le plan de financement d'un achat avant la vente, ou None si l'essentiel manque.

    Le prix de vente espéré n'entre pas : la banque avance sur la VALEUR estimée, et la
    vente rembourse le relais quel que soit son prix. Le reste à la vente se calcule sur
    cette même valeur, la lecture le dit. Le taux du relais est obligatoire : absent, il ne
    vaut pas zéro."""
    if valeur_bien_vendu is None or valeur_bien_vendu <= 0 or prix_achat is None or prix_achat <= 0:
        return None
    if taux_relais_pct is None:
        return None
    crd = 0.0 if capital_restant_du is None else float(capital_restant_du)
    quotite = QUOTITE_RELAIS_USUELLE_PCT if quotite_pct is None else float(quotite_pct)
    taux_relais = float(taux_relais_pct)
    duree = DUREE_RELAIS_USUELLE_MOIS if duree_relais_mois is None else int(duree_relais_mois)
    mode = mode_relais or "interets_payes"
    apport = 0.0 if apport is None else float(apport)
    assurance = 0.0 if taux_assurance_pct is None else float(taux_assurance_pct)
    existantes = 0.0 if charges_credit_existantes is None else float(charges_credit_existantes)
    if crd < 0 or not (0 < quotite <= 100) or taux_relais < 0 or duree <= 0 or apport < 0:
        return None
    if mode not in MODES_RELAIS or assurance < 0 or existantes < 0:
        return None
    type_bien = type_bien or "ancien"
    if frais_acquisition is None:
        frais = calculer_frais_notaire(
            prix=prix_achat,
            type_bien=type_bien,
            taux_departemental_pct=taux_dmto_pct,
            departement=departement,
            avec_formalites=True,
        )
        if frais is None:
            return None
        frais_acquisition = frais.total
    if frais_acquisition < 0:
        return None

    brut = valeur_bien_vendu * quotite / 100.0
    disponible = max(0.0, brut - crd)
    # Un capital restant dû au-delà du relais : le relais n'en solde qu'une part, le reste se
    # rembourse à la vente.
    au_dela = max(0.0, crd - brut)
    t = taux_relais / 100.0 / 12.0
    if mode == "interets_payes":
        mensualite_relais = brut * t
        cout = mensualite_relais * duree
        a_rembourser = brut
    else:
        mensualite_relais = 0.0
        a_rembourser = brut * (1.0 + t) ** duree
        cout = a_rembourser - brut

    cout_achat = prix_achat + frais_acquisition
    complementaire = max(0.0, cout_achat - apport - disponible)
    mensualite_comp = 0.0
    duree_comp_mois = None
    if complementaire > 0:
        if taux_complementaire_pct is None or duree_complementaire_ans is None or duree_complementaire_ans <= 0:
            return None
        duree_comp_mois = duree_complementaire_ans * 12
        mensualite_comp = mensualite_annuite(complementaire, taux_complementaire_pct, duree_comp_mois) + (
            complementaire * assurance / 100.0 / 12.0
        )

    net_du_bien = valeur_bien_vendu - crd
    quotite_hcsf = disponible / net_du_bien * 100.0 if net_du_bien > 0 else 100.0
    relais_compte = quotite_hcsf > QUOTITE_RELAIS_HORS_EFFORT_HCSF_PCT
    effort_pendant = effort_apres = effort_hcsf = None
    depasse = None
    if revenus_mensuels is not None and revenus_mensuels > 0:
        effort_pendant = round((mensualite_relais + mensualite_comp + existantes) / revenus_mensuels * 100.0, 1)
        effort_apres = round((mensualite_comp + existantes) / revenus_mensuels * 100.0, 1)
        effort_hcsf = effort_pendant if relais_compte else effort_apres
        depasse = effort_hcsf > TAUX_EFFORT_MAX_HCSF_PCT

    # Le TAEG du relais : intérêts payés chaque mois puis capital à la vente, ou tout à la
    # vente quand les intérêts sont capitalisés. Celui du complémentaire : une annuité à
    # assurance sur capital initial, sans frais.
    if mode == "interets_payes":
        flux_relais = [brut * t] * duree
        flux_relais[-1] += brut
    else:
        flux_relais = [0.0] * (duree - 1) + [a_rembourser]
    taeg_relais = _taeg(capital=brut, frais_annexes=0.0, flux=flux_relais) if brut > 0 else None
    usure_relais = controler_taeg(taeg_relais, categorie_immobilier(duree, relais=True), date_offre)
    usure_comp = None
    if complementaire > 0 and duree_comp_mois:
        flux_comp = [mensualite_comp] * duree_comp_mois
        taeg_comp = _taeg(capital=complementaire, frais_annexes=0.0, flux=flux_comp)
        usure_comp = controler_taeg(taeg_comp, categorie_immobilier(duree_comp_mois), date_offre)

    return ResultatRelais(
        valeur_bien_vendu=round(valeur_bien_vendu, 2),
        quotite_pct=quotite,
        relais_brut=round(brut, 2),
        capital_restant_du_repris=round(crd, 2),
        relais_disponible=round(disponible, 2),
        taux_relais_pct=taux_relais,
        duree_relais_mois=duree,
        mode_relais=mode,
        mensualite_relais=round(mensualite_relais, 2),
        cout_relais=round(cout, 2),
        a_rembourser_a_la_vente=round(a_rembourser, 2),
        prix_achat=round(prix_achat, 2),
        frais_acquisition=round(frais_acquisition, 2),
        cout_achat=round(cout_achat, 2),
        apport=round(apport, 2),
        pret_complementaire=round(complementaire, 2),
        mensualite_complementaire=round(mensualite_comp, 2),
        taux_complementaire_pct=taux_complementaire_pct,
        duree_complementaire_mois=duree_comp_mois,
        reste_a_la_vente=round(valeur_bien_vendu - a_rembourser - au_dela, 2),
        effort_pendant_relais=effort_pendant,
        effort_apres_relais=effort_apres,
        depasse_hcsf=depasse,
        quotite_hcsf_pct=round(quotite_hcsf, 1),
        relais_dans_effort_hcsf=relais_compte,
        effort_hcsf=effort_hcsf,
        usure_relais=usure_relais,
        usure_complementaire=usure_comp,
        crd_au_dela_du_relais=round(au_dela, 2),
    )


def lecture_relais(r: ResultatRelais) -> tuple[str, ...]:
    lignes = [
        (
            f"Sur un bien estimé {eur(r.valeur_bien_vendu)}, la banque avance "
            f"{pct_fr(r.quotite_pct)}, soit {eur(r.relais_brut)}"
            + (
                f" : il ne couvre pas le prêt en cours ({eur(r.capital_restant_du_repris)} "
                f"dus), {eur(r.crd_au_dela_du_relais)} restent à rembourser à la vente et rien "
                "ne finance l'achat."
                if r.crd_au_dela_du_relais > 0
                else f" ; {eur(r.capital_restant_du_repris)} soldent le prêt en cours, "
                f"{eur(r.relais_disponible)} financent l'achat."
                if r.capital_restant_du_repris > 0
                else ", tout entier disponible pour l'achat."
            )
        ),
        (
            f"L'achat coûte {eur(r.cout_achat)} frais compris : "
            + (f"{eur(r.apport)} d'apport, " if r.apport > 0 else "")
            + f"{eur(r.relais_disponible)} de relais"
            + (
                f" et {eur(r.pret_complementaire)} de prêt complémentaire, à "
                f"{eur(r.mensualite_complementaire)} par mois."
                if r.pret_complementaire > 0
                else ", sans prêt complémentaire."
            )
        ),
    ]
    if r.mode_relais == "interets_payes":
        lignes.append(
            f"Pendant {r.duree_relais_mois} mois, le relais coûte "
            f"{eur(r.mensualite_relais)} d'intérêts par mois ({eur(r.cout_relais)} au "
            f"total) ; la vente rembourse les {eur(r.a_rembourser_a_la_vente)}."
        )
    else:
        lignes.append(
            f"En franchise totale, rien n'est payé pendant {r.duree_relais_mois} mois : "
            f"les intérêts ({eur(r.cout_relais)}) s'ajoutent au capital, et la vente "
            f"rembourse {eur(r.a_rembourser_a_la_vente)}."
        )
    lignes.append(
        f"Vendu à sa valeur estimée, le bien laisse {eur(r.reste_a_la_vente)} une fois "
        + ("le relais et le reste du prêt en cours soldés." if r.crd_au_dela_du_relais > 0 else "le relais soldé.")
    )
    if r.effort_pendant_relais is not None and r.effort_apres_relais is not None:
        lignes.append(
            f"Taux d'effort : {pct_fr(r.effort_pendant_relais)} pendant le relais, "
            f"{pct_fr(r.effort_apres_relais)} une fois le bien vendu."
        )
        regle = (
            f"quotité de {pct_fr(r.quotite_hcsf_pct)}, au-delà de 80 % : ses intérêts entrent "
            "dans le taux d'effort HCSF"
            if r.relais_dans_effort_hcsf
            else f"quotité de {pct_fr(r.quotite_hcsf_pct)}, au plus 80 % : le relais sort du "
            "taux d'effort HCSF"
        )
        constat = "au-dessus du repère de 35 %" if r.depasse_hcsf else "sous le repère de 35 %"
        lignes.append(f"Au sens du HCSF ({regle}), l'effort est de {pct_fr(r.effort_hcsf)}, {constat}.")
    return tuple(lignes)
