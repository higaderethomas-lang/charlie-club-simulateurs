"""Prévoyance : l'arrêt de travail, l'invalidité, le décès."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.presentation import Presentation
from calculateurs_charlie.boite_a_outils.presentation_prevoyance import (
    diagnostiquer_depuis_le_formulaire,
    presenter_diagnostic_prevoyance,
)
from calculateurs_charlie.calcul.saisie import CalculRefuse, lire_entier
from calculateurs_charlie.horloge import aujourd_hui


def calcul_diagnostic_prevoyance(p: dict) -> Presentation:
    """Les revenus maintenus en cas d'arrêt, d'invalidité ou de décès. Aucun champ obligatoire."""
    jour = aujourd_hui()
    for cle, libelle in (
        ("enfants_a_charge", "Le nombre d'enfants"),
        ("enfants_moins_de_14_ans", "Le nombre d'enfants de moins de 14 ans"),
        ("anciennete_ans", "L'ancienneté"),
        ("trimestres_acquis", "Les trimestres acquis"),
        ("franchise_contrats_jours", "La franchise"),
        ("contrats_sans_montant", "Le nombre de contrats"),
    ):
        v = lire_entier(p, cle)
        if v is not None and v < 0:
            raise CalculRefuse(f"{libelle} ne peut pas être négatif.")
    annee = lire_entier(p, "annee_naissance")
    if annee is not None and not 1900 <= annee <= jour.year:
        raise CalculRefuse("L'année de naissance n'est pas lisible.")
    r = diagnostiquer_depuis_le_formulaire(p, jour)
    if r is None:
        raise CalculRefuse("Le statut choisi n'est pas couvert.")
    return presenter_diagnostic_prevoyance(r)
