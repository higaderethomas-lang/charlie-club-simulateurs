import pytest

from calculateurs_charlie.fiscalite.impot_revenu import imposition_commune_du_foyer
from calculateurs_charlie.schemas.fiche_client import FicheClient


def _fiche(situation, statut="extrait") -> FicheClient:
    fiche = FicheClient()
    champ = fiche.situation_familiale.situation_matrimoniale
    champ.valeur = situation
    if situation is not None:
        champ.statut = statut
    return fiche


@pytest.mark.parametrize(
    ("situation", "attendu"),
    [
        ("Marié(e)", True),
        ("Pacsé(e)", True),
        ("Célibataire", False),
        ("Union libre", False),
        ("Veuf(ve)", False),
        (None, None),
    ],
)
def test_trois_etats(situation, attendu):
    assert imposition_commune_du_foyer(_fiche(situation)) is attendu


def test_un_defaut_ou_un_conflit_ne_se_suppose_pas():
    assert imposition_commune_du_foyer(_fiche("Marié(e)", statut="defaut")) is None
    fiche = _fiche("Marié(e)")
    fiche.situation_familiale.situation_matrimoniale.valeurs_en_conflit = ["Célibataire"]
    assert imposition_commune_du_foyer(fiche) is None
