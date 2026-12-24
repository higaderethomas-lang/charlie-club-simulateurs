"""Assurance-vie : la valorisation d'un contrat, ses rachats, sa sortie en rente.

Un contrat multisupport se projette année par année, sous des HYPOTHÈSES affichées :
- deux poches : le fonds en euros et les unités de compte, chacune avec son rendement (une
  hypothèse) et ses frais de gestion annuels (donnée du contrat) ;
- les frais d'entrée sur chaque versement, les frais d'arbitrage sur le montant arbitré quand le
  contrat se rééquilibre chaque année vers la répartition cible ;
- les prélèvements sociaux AU FIL DE L'EAU sur les intérêts du fonds en euros, prélevés chaque
  année par l'assureur (art. L136-7 du code de la sécurité sociale) : ils sortent du contrat et
  sont déduits de ce que le rachat doit encore ;
- des rachats partiels programmés : un montant brut par an, ou le rachat OPTIMISÉ sous
  l'abattement annuel de l'art. 125-0 A (le montant dont les produits égalent l'abattement
  disponible, 4 600 ou 9 200 EUR), seulement après huit ans ;
- au terme : la fiscalité d'un rachat total, par le moteur du rachat
  (`fiscalite.assurance_vie_rachat.imposer_rachat_av`), et la sortie en rente viagère, par le
  moteur de la rente (`fiscalite.rente_viagere.simuler_rente_viagere`) : ce module ne porte aucun
  taux d'impôt, il compose.

CONVENTIONS :
- capitalisation mensuelle au taux équivalent, versement en début de mois (comme
  `boite_a_outils.epargne`) ; les frais de gestion se prélèvent chaque mois au douzième équivalent
  ; les intérêts du fonds en euros s'inscrivent en fin d'année, les prélèvements sociaux aussi ;
  le rééquilibrage et le rachat se font en fin d'année, après eux ;
- un rachat se prend sur les deux poches au prorata de leur valeur ; sa part de produits est celle
  du contrat au jour du rachat (règle de proportion, art. 125-0 A) ;
- LÉGISLATION CONSTANTE : les taux de l'année de départ (prélèvements sociaux, impôt) valent pour
  toute la durée. C'est une hypothèse.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.assurance_vie_rachat import (
    ABATTEMENT_COUPLE,
    ABATTEMENT_SEUL,
    FiscaliteRachat,
    imposer_rachat_av,
    rachat_sous_abattement,
)
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.fiscalite.rente_viagere import ResultatRenteViagere, simuler_rente_viagere

MODES_RACHAT = ("aucun", "montant_fixe", "optimise_abattement")


@dataclass(frozen=True)
class LigneContrat:
    """Une année du contrat, vue en fin d'année, après rachat."""

    annee: int  # année du contrat (1 = la première année projetée)
    anciennete: int  # ancienneté du contrat en fin d'année
    versements: float
    frais_entree: float
    frais_gestion: float
    frais_arbitrage: float
    interets_fonds_euros: float
    prelevements_sociaux_fil_de_l_eau: float
    valeur_fonds_euros: float
    valeur_unites_compte: float
    valeur: float
    primes_nettes: float  # primes versées non encore remboursées par les rachats
    rachat_brut: float
    fiscalite_rachat: float  # impôt et prélèvements sociaux du rachat de l'année
    rachat_net: float
    verse_cumule: float = 0.0


@dataclass(frozen=True)
class ResultatAssuranceVie:
    duree_ans: int
    valeur_initiale: float
    part_unites_compte_pct: float
    rendement_fonds_euros_pct: float
    rendement_unites_compte_pct: float
    lignes: tuple[LigneContrat, ...]
    valeur_finale: float
    total_verse: float
    primes_nettes_finales: float
    plus_value_finale: float
    total_frais: float
    total_prelevements_fil_de_l_eau: float
    total_rachats_bruts: float
    total_rachats_nets: float
    mode_rachat: str
    taux_ps_pct: float
    annee_legislation: int
    anciennete_finale: int
    # La fiscalité d'un rachat total au terme (None si le contrat est vide au terme).
    rachat_total: FiscaliteRachat | None
    # La sortie en rente au terme : la rente brute au taux de conversion saisi, et sa
    # fiscalité au foyer quand il est déclaré.
    taux_conversion_pct: float | None = None
    rente_annuelle_brute: float | None = None
    rente: ResultatRenteViagere | None = None
    couple: bool = False
    # Les prélèvements sociaux dus au dénouement en rente, et le capital converti net.
    prelevements_a_la_conversion: float = 0.0
    capital_converti: float | None = None
    # UN CONTRAT EXISTANT : son total versé part des primes déjà versées (`primes_de_depart`),
    # pas de sa valeur ; la présentation le dit.
    contrat_existant: bool = False
    primes_de_depart: float = 0.0
    primes_supposees: bool = False


def _ps_legislation_constante(annee: int | None) -> tuple[float, int] | None:
    """(taux, millésime) des prélèvements sociaux de l'assurance-vie de l'année de départ, prolongés
    . Un millésime non chargé est refusé.
    """
    if annee is None:
        return None
    taux = taux_prelevements_sociaux(annee, "assurance_vie")
    return None if taux is None else (taux, annee)


def projeter_assurance_vie(
    *,
    valeur_initiale: float | None,
    duree_ans: int | None,
    annee_depart: int | None,
    rendement_fonds_euros_pct: float | None = None,
    rendement_unites_compte_pct: float | None = None,
    part_unites_compte_pct: float | None = None,
    primes_initiales: float | None = None,
    anciennete_initiale_ans: int | None = None,
    produits_deja_soumis_ps: float | None = None,
    versement_mensuel: float | None = None,
    frais_entree_pct: float | None = None,
    frais_gestion_fonds_euros_pct: float | None = None,
    frais_gestion_unites_compte_pct: float | None = None,
    frais_arbitrage_pct: float | None = None,
    reequilibrage_annuel: bool = False,
    mode_rachat: str | None = None,
    rachat_annuel: float | None = None,
    rachats_a_partir_de_annee: int | None = None,
    couple: bool = False,
    primes_avant_2017: float | None = None,
    taux_conversion_pct: float | None = None,
    age_au_terme: int | None = None,
    revenu_imposable: float | None = None,
    nombre_parts: float | None = None,
    situation: str | None = None,
    domicile: str | None = None,
    annee_revenus: int | None = None,
) -> ResultatAssuranceVie | None:
    """La projection du contrat, ou None si l'essentiel manque ou se contredit.

    `valeur_initiale` : le versement initial d'un contrat neuf, ou la valeur de rachat
    d'un contrat existant ; `primes_initiales` (ses primes nettes, défaut : la valeur, un
    contrat neuf n'a pas encore de produits), `anciennete_initiale_ans` (défaut 0) et
    `produits_deja_soumis_ps` (produits du fonds en euros déjà soumis au fil de l'eau)
    décrivent un contrat existant. Un rendement absent vaut zéro, et la lecture le dit.
    `primes_avant_2017` : la part des primes initiales versées avant le 27/09/2017 ; les
    versements projetés, eux, sont tous postérieurs.
    """
    if valeur_initiale is None or duree_ans is None or duree_ans <= 0:
        return None
    if valeur_initiale < 0:
        return None
    # Un foyer « couple » est en imposition commune : abattement de 9 200 EUR, même si la case
    # « couple » est restée décochée.
    couple = couple or situation == "couple"
    versement_mensuel = versement_mensuel or 0.0
    if versement_mensuel < 0 or (valeur_initiale == 0 and versement_mensuel == 0):
        return None
    ps = _ps_legislation_constante(annee_depart)
    if ps is None:
        return None
    taux_ps, annee_legislation = ps
    mode = mode_rachat or ("montant_fixe" if rachat_annuel else "aucun")
    if mode not in MODES_RACHAT:
        return None
    if mode == "montant_fixe" and (rachat_annuel is None or rachat_annuel <= 0):
        return None
    part_uc = (part_unites_compte_pct or 0.0) / 100.0
    fe = (frais_entree_pct or 0.0) / 100.0
    fge = (frais_gestion_fonds_euros_pct or 0.0) / 100.0
    fgu = (frais_gestion_unites_compte_pct or 0.0) / 100.0
    fa = (frais_arbitrage_pct or 0.0) / 100.0
    for f in (part_uc, fe, fge, fgu, fa):
        if not 0.0 <= f <= 1.0:
            return None
    if fe >= 1.0 or fge >= 1.0 or fgu >= 1.0:
        return None
    primes = valeur_initiale if primes_initiales is None else primes_initiales
    if primes < 0:
        return None
    avant_2017 = primes_avant_2017 or 0.0
    if avant_2017 < 0 or avant_2017 > primes:
        return None
    deja_soumis = produits_deja_soumis_ps or 0.0
    if deja_soumis < 0 or deja_soumis > max(0.0, valeur_initiale - primes):
        return None
    anciennete = anciennete_initiale_ans or 0
    if anciennete < 0:
        return None
    if taux_conversion_pct is not None and taux_conversion_pct <= 0:
        return None
    debut_rachats = rachats_a_partir_de_annee or 1

    r_e = (rendement_fonds_euros_pct or 0.0) / 100.0
    r_u = (rendement_unites_compte_pct or 0.0) / 100.0
    m_e = (1.0 + r_e) ** (1.0 / 12.0)
    m_u = (1.0 + r_u) ** (1.0 / 12.0)
    g_e = (1.0 - fge) ** (1.0 / 12.0)
    g_u = (1.0 - fgu) ** (1.0 / 12.0)

    # Un contrat EXISTANT garde sa valeur telle quelle (ses frais d'entrée sont déjà
    # payés) ; un contrat neuf paie les frais d'entrée sur son versement initial.
    neuf = primes_initiales is None and not anciennete
    frais_initiaux = valeur_initiale * fe if neuf else 0.0
    net = valeur_initiale - frais_initiaux
    euros = net * (1.0 - part_uc)
    uc = net * part_uc
    plafond = ABATTEMENT_COUPLE if couple else ABATTEMENT_SEUL
    primes_avant = avant_2017

    primes_de_depart = primes
    lignes: list[LigneContrat] = []
    # Le total versé part du capital de départ : le versement initial d'un contrat neuf,
    # les primes déjà versées d'un contrat existant (même convention que l'épargne).
    total_verse = primes
    tot_frais = frais_initiaux
    tot_ps = 0.0
    tot_rachats = 0.0
    tot_rachats_nets = 0.0
    for annee in range(1, duree_ans + 1):
        verse = 0.0
        f_entree = frais_initiaux if annee == 1 else 0.0
        f_gestion = 0.0
        interets = 0.0
        for _ in range(12):
            v = versement_mensuel
            verse += v
            f_entree += v * fe
            v_net = v * (1.0 - fe)
            # Le fonds en euros : ses intérêts courent au mois, s'inscrivent à l'année.
            avant_e = euros + v_net * (1.0 - part_uc)
            apres_e = avant_e * m_e
            preleve_e = apres_e * (1.0 - g_e)
            euros = apres_e - preleve_e
            interets += apres_e - avant_e - preleve_e
            avant_u = uc + v_net * part_uc
            apres_u = avant_u * m_u
            preleve_u = apres_u * (1.0 - g_u)
            uc = apres_u - preleve_u
            f_gestion += preleve_e + preleve_u
        primes += verse
        total_verse += verse
        anciennete += 1
        # Les prélèvements sociaux du fonds en euros, prélevés par l'assureur en fin
        # d'année sur les intérêts nets inscrits (jamais sur une perte).
        ps_annee = max(0.0, interets) * taux_ps / 100.0
        euros -= ps_annee
        deja_soumis += max(0.0, interets) - ps_annee
        # Le rééquilibrage vers la répartition cible : le montant arbitré paie ses frais.
        f_arb = 0.0
        if reequilibrage_annuel and 0.0 < part_uc < 1.0:
            total = euros + uc
            cible_uc = total * part_uc
            arbitre = abs(uc - cible_uc)
            f_arb = arbitre * fa
            total -= f_arb
            uc = total * part_uc
            euros = total - uc
        valeur = euros + uc

        # Le rachat de l'année.
        brut = 0.0
        fisc_annee = 0.0
        if annee >= debut_rachats and valeur > 0 and mode != "aucun":
            if mode == "montant_fixe":
                brut = min(rachat_annuel or 0.0, valeur)
            elif anciennete >= 8:
                brut = rachat_sous_abattement(valeur, primes, plafond) or 0.0
            if brut > 0:
                f = imposer_rachat_av(
                    valeur_contrat=valeur,
                    primes_versees=primes,
                    montant_rachat=brut,
                    anciennete_ans=anciennete,
                    couple=couple,
                    annee_rachat=annee_legislation,
                    primes_avant_2017=primes_avant,
                    produits_deja_soumis_ps=min(deja_soumis, max(0.0, valeur - primes)),
                )
                if f is None:
                    return None
                fisc_annee = f.imposition_retenue
                part = brut / valeur
                capital_rembourse = brut - f.produits
                primes_avant -= primes_avant * min(1.0, capital_rembourse / primes) if primes > 0 else 0.0
                primes = max(0.0, primes - capital_rembourse)
                deja_soumis -= deja_soumis * part
                euros -= euros * part
                uc -= uc * part
                valeur = euros + uc
        tot_frais += f_entree + f_gestion + f_arb
        tot_ps += ps_annee
        tot_rachats += brut
        tot_rachats_nets += brut - fisc_annee
        lignes.append(
            LigneContrat(
                annee=annee,
                anciennete=anciennete,
                versements=round(verse, 2),
                frais_entree=round(f_entree, 2),
                frais_gestion=round(f_gestion, 2),
                frais_arbitrage=round(f_arb, 2),
                interets_fonds_euros=round(interets, 2),
                prelevements_sociaux_fil_de_l_eau=round(ps_annee, 2),
                valeur_fonds_euros=round(euros, 2),
                valeur_unites_compte=round(uc, 2),
                valeur=round(valeur, 2),
                primes_nettes=round(primes, 2),
                rachat_brut=round(brut, 2),
                fiscalite_rachat=round(fisc_annee, 2),
                rachat_net=round(brut - fisc_annee, 2),
                verse_cumule=round(total_verse, 2),
            )
        )

    valeur = euros + uc
    rachat_total = None
    if valeur > 0:
        rachat_total = imposer_rachat_av(
            valeur_contrat=valeur,
            primes_versees=primes,
            montant_rachat=valeur,
            anciennete_ans=anciennete,
            couple=couple,
            annee_rachat=annee_legislation,
            primes_avant_2017=primes_avant,
            produits_deja_soumis_ps=min(deja_soumis, max(0.0, valeur - primes)),
            revenu_imposable=revenu_imposable,
            nombre_parts=nombre_parts,
            situation=situation,
            domicile=domicile,
            annee_revenus=annee_revenus,
        )

    rente_brute = None
    rente = None
    ps_conversion = 0.0
    capital_converti = None
    if taux_conversion_pct is not None and valeur > 0:
        # LE DÉNOUEMENT EN RENTE (art. 125-0 A, I du CGI ; art. L136-7, II, 3° du code de la
        # sécurité sociale) : les produits sont exonérés d'impôt sur le revenu, mais les
        # prélèvements sociaux sont dus au dénouement sur ceux qui ne les ont pas encore
        # supportés (les unités de compte, en pratique) ; le capital converti est net.
        non_soumis = max(0.0, (valeur - primes) - deja_soumis)
        ps_conversion = non_soumis * taux_ps / 100.0
        capital_converti = valeur - ps_conversion
        rente_brute = round(capital_converti * taux_conversion_pct / 100.0, 2)
        if age_au_terme is not None and revenu_imposable is not None and annee_revenus is not None:
            rente = simuler_rente_viagere(
                rente_annuelle=None,
                capital=capital_converti,
                taux_conversion_pct=taux_conversion_pct,
                age_entree_en_jouissance=age_au_terme,
                revenu_imposable=revenu_imposable,
                nombre_parts=nombre_parts,
                situation=situation,
                annee_revenus=annee_revenus,
                domicile=domicile,
            )

    return ResultatAssuranceVie(
        duree_ans=duree_ans,
        valeur_initiale=round(valeur_initiale, 2),
        part_unites_compte_pct=part_uc * 100.0,
        rendement_fonds_euros_pct=rendement_fonds_euros_pct or 0.0,
        rendement_unites_compte_pct=rendement_unites_compte_pct or 0.0,
        lignes=tuple(lignes),
        valeur_finale=round(valeur, 2),
        total_verse=round(total_verse, 2),
        primes_nettes_finales=round(primes, 2),
        plus_value_finale=round(valeur - primes, 2),
        total_frais=round(tot_frais, 2),
        total_prelevements_fil_de_l_eau=round(tot_ps, 2),
        total_rachats_bruts=round(tot_rachats, 2),
        total_rachats_nets=round(tot_rachats_nets, 2),
        mode_rachat=mode,
        taux_ps_pct=taux_ps,
        annee_legislation=annee_legislation,
        anciennete_finale=anciennete,
        rachat_total=rachat_total,
        taux_conversion_pct=taux_conversion_pct,
        rente_annuelle_brute=rente_brute,
        rente=rente,
        couple=couple,
        prelevements_a_la_conversion=round(ps_conversion, 2),
        capital_converti=None if capital_converti is None else round(capital_converti, 2),
        contrat_existant=not neuf,
        primes_de_depart=round(primes_de_depart, 2),
        primes_supposees=not neuf and primes_initiales is None,
    )
