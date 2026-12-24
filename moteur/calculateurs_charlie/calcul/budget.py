"""Budget et patrimoine : le budget du foyer, la projection."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.budget import calculer_budget, cles_de_la_grille
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_budget,
    presenter_projection,
)
from calculateurs_charlie.boite_a_outils.projection import projeter_depuis_formulaire
from calculateurs_charlie.calcul.saisie import CalculRefuse, lire_entier, lire_nombre
from calculateurs_charlie.horloge import aujourd_hui


def calcul_budget(p: dict) -> Presentation:
    """Le reste à vivre, la capacité d'épargne et le taux d'endettement du foyer."""
    montants = {cle: lire_nombre(p, cle) for cle in cles_de_la_grille()}
    r = calculer_budget(
        montants,
        personnes_foyer=lire_entier(p, "personnes_foyer"),
        epargne_disponible=lire_nombre(p, "epargne_disponible"),
        revenu_annuel_foyer=lire_nombre(p, "revenu_annuel_foyer"),
    )
    if r is None:
        raise CalculRefuse("Revenu du foyer manquant ou montant négatif : corrigez la saisie.")
    return presenter_budget(r)


def calcul_projection(p: dict) -> Presentation:
    """Le patrimoine et la trésorerie du foyer, année par année."""
    r, motif = projeter_depuis_formulaire(p, jour=aujourd_hui())
    if r is None:
        raise CalculRefuse(motif or "La projection n'a pas pu être calculée.")
    return presenter_projection(r)
