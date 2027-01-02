"""Transmission : succession, donation, démembrement, partage."""

from __future__ import annotations

from dataclasses import replace

from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_demembrement,
    presenter_donation,
    presenter_droit_partage,
    presenter_succession,
)
from calculateurs_charlie.boite_a_outils.presentation_succession import (
    presenter_diagnostic_succession,
)
from calculateurs_charlie.calcul.saisie import (
    CalculRefuse,
    lire_booleen,
    lire_entier,
    lire_nombre,
    lire_texte,
)
from calculateurs_charlie.fiscalite.demembrement import calculer_demembrement
from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire
from calculateurs_charlie.fiscalite.droit_partage import calculer_droit_partage
from calculateurs_charlie.fiscalite.droits_donation import calculer_donation
from calculateurs_charlie.fiscalite.droits_succession import calculer_succession
from calculateurs_charlie.horloge import aujourd_hui


def _pour_une_part(presentation: Presentation, qui: str) -> Presentation:
    """Un nombre de bénéficiaires nul : le calcul se fait pour une part et le dit."""
    note = f"{qui} à 0 : calcul fait pour une part."
    return replace(presentation, hypotheses=(note, *presentation.hypotheses))


def calcul_succession(p: dict) -> Presentation:
    """Les droits d'un héritier et son assurance-vie (articles 777, 779, 990 I et 757 B du CGI)."""
    heritiers = lire_entier(p, "heritiers_meme_part")
    une_part = heritiers is not None and heritiers < 1
    if une_part:
        heritiers = None
    r = calculer_succession(
        part_taxable=lire_nombre(p, "part_taxable"),
        lien=lire_texte(p, "lien"),
        handicap=lire_booleen(p, "handicap") or False,
        abattement_consomme=lire_nombre(p, "abattement_consomme") or 0.0,
        base_taxable_anterieure=lire_nombre(p, "base_taxable_anterieure") or 0.0,
        capitaux_avant_70=lire_nombre(p, "capitaux_avant_70") or 0.0,
        primes_apres_70=lire_nombre(p, "primes_apres_70") or 0.0,
        # Pas de zéro par défaut : zéro dit un abattement épuisé, absent le suppose entier.
        abattement_757b_disponible=lire_nombre(p, "abattement_757b_disponible"),
        # L'abattement de 30 500 euros est global : il se partage entre les bénéficiaires.
        beneficiaires_757b=heritiers or 1,
    )
    if r is None:
        raise CalculRefuse(
            "Il manque la part taxable (zéro accepté si l'assurance-vie porte "
            "tout) ou le lien avec le défunt."
        )
    if une_part:
        return _pour_une_part(presenter_succession(r), "Nombre d'héritiers")
    return presenter_succession(r, heritiers_meme_part=heritiers)


def calcul_diagnostic_succession(p: dict) -> Presentation:
    """Les deux décès d'un foyer, leurs droits et les scénarios comparés."""
    r = diagnostiquer_depuis_formulaire(p)
    if r is None:
        raise CalculRefuse(
            "Rien à transmettre : renseignez au moins un bien (communs, propres) ou un "
            "contrat d'assurance-vie."
        )
    return presenter_diagnostic_succession(r)


def calcul_donation(p: dict) -> Presentation:
    """Les droits de donation d'une part (articles 777, 779, 784 et 790 G du CGI)."""
    r = calculer_donation(
        montant=lire_nombre(p, "montant"),
        lien=lire_texte(p, "lien"),
        abattement_consomme=lire_nombre(p, "abattement_consomme") or 0.0,
        base_taxable_anterieure=lire_nombre(p, "base_taxable_anterieure") or 0.0,
        handicap=lire_booleen(p, "handicap") or False,
        don_familial_argent=lire_booleen(p, "don_familial_argent") or False,
        age_donateur=lire_entier(p, "age_donateur"),
        nue_propriete=lire_booleen(p, "nue_propriete") or False,
        don_logement=lire_booleen(p, "don_logement") or False,
        date_donation=aujourd_hui(),
        present_d_usage=lire_booleen(p, "present_d_usage") or False,
        nature=lire_texte(p, "nature_donation"),
        don_familial_consomme=lire_nombre(p, "don_familial_consomme") or 0.0,
        don_taux_unique=lire_booleen(p, "don_taux_unique") or False,
        versement_association=lire_booleen(p, "versement_association") or False,
    )
    if r is None:
        raise CalculRefuse("Il manque le montant donné ou le lien de parenté.")
    donataires = lire_entier(p, "donataires_meme_part")
    if donataires is not None and donataires < 1:
        return _pour_une_part(presenter_donation(r), "Nombre de donataires")
    return presenter_donation(r, donataires_meme_part=donataires)


def calcul_demembrement(p: dict) -> Presentation:
    """L'usufruit et la nue-propriété d'un bien (article 669 du CGI)."""
    r = calculer_demembrement(
        valeur_pleine_propriete=lire_nombre(p, "valeur_pleine_propriete"),
        age_usufruitier=lire_entier(p, "age_usufruitier"),
        duree_fixe_ans=lire_entier(p, "duree_fixe_ans"),
    )
    if r is None:
        raise CalculRefuse(
            "Il manque la valeur en pleine propriété, et l'âge de l'usufruitier OU la durée fixe."
        )
    return presenter_demembrement(r)


def calcul_droit_partage(p: dict) -> Presentation:
    """Le droit de partage (article 746 du CGI)."""
    r = calculer_droit_partage(
        actif_net_partage=lire_nombre(p, "actif_net_partage"),
        nature=lire_texte(p, "nature"),
    )
    if r is None:
        raise CalculRefuse(
            "Il manque l'actif net partagé ou la nature du partage (divorce/PACS ou autre)."
        )
    return presenter_droit_partage(r)
