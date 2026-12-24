import pytest

from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS, info_calculateur
from calculateurs_charlie.boite_a_outils.comprehension import comprendre_phrase
from calculateurs_charlie.boite_a_outils.outils import refus_des_parametres

_CLES = [c.cle for c in CALCULATEURS]


@pytest.mark.parametrize("cle", _CLES)
def test_les_parametres_lus_de_l_exemple_de_la_carte_passent_le_schema(cle):
    info = info_calculateur(cle)
    comp = comprendre_phrase(info.exemple)
    assert comp.calculateur == cle
    assert comp.parametres, cle
    assert refus_des_parametres(cle, comp.parametres) is None


def test_la_validation_refuse_en_francais_et_dit_tout_d_un_coup():
    motif = refus_des_parametres(
        "impot_revenu",
        {
            "revenu_imposable": "95000",
            "enfants": 2.0,
            "parent_isole": 1,
            "situation": "marie",
            "inconnu": 3,
        },
    )
    assert motif is not None
    assert "inconnu" in motif and "hors du calculateur" in motif
    assert "« Revenu net imposable du foyer » attend un nombre" in motif
    assert "» attend un nombre entier" in motif
    assert "» attend oui ou non" in motif
    assert "« Situation du foyer » : choisissez l'une des réponses proposées" in motif
    assert "celibataire" not in motif and "parent_isole" not in motif


def test_la_validation_accepte_les_quatre_genres_et_refuse_le_non_fini():
    assert refus_des_parametres(
        "impot_revenu",
        {"revenu_imposable": 95_000, "nombre_parts": 2.5, "enfants": 2, "parent_isole": False, "situation": "couple"},
    ) is None
    assert refus_des_parametres("impot_revenu", {}) is None
    assert refus_des_parametres("impot_revenu", {"revenu_imposable": float("inf")}) is not None
    assert refus_des_parametres("impot_revenu", {"revenu_imposable": True}) is not None
    assert refus_des_parametres("impot_revenu", ["revenu_imposable"]) is not None
