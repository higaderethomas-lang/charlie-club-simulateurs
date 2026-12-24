from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.schemas.fiche_client import FicheClient

PROFIL_1 = dict(revenu_imposable=267_254, nombre_parts=3, annee_revenus=2025, situation="couple")


def test_profil_1_bareme_du_quotient_au_chiffre_de_reference():
    r = calculer_impot_revenu(**PROFIL_1)
    assert [(t.taux_pct, t.revenu) for t in r.tranches] == [
        (0.0, 34_800), (11.0, 53_937), (30.0, 164_994), (41.0, 13_523),
    ]
    assert sum(t.impot for t in r.tranches) == 60_976
    assert r.plafonnement_quotient == 12_585 and r.impot_brut == 73_561


def test_l_ifi_lit_la_valeur_datee_du_1er_janvier():
    f = FicheClient.model_validate({"patrimoine_immobilier": [{
        "nature": "residence_principale", "valeur_estimee": 2_000_000, "date_estimation": "2026-10-16",
        "date_acquisition": "2012-06-01", "montant_acquisition": 900_000,
        "valeurs_datees": [{"date": "2025-12-31", "valeur": 1_800_000, "source": "saisie"}],
    }]})
    p = preremplir(f, jour=date(2026, 10, 16))["ifi"]
    assert p.valeurs["residence_principale"].valeur == pytest.approx(1_800_000)
    assert "01/01/2026" in p.valeurs["residence_principale"].detail
    g = FicheClient.model_validate({"patrimoine_immobilier": [{
        "nature": "residence_principale", "valeur_estimee": 2_000_000,
        "date_acquisition": "2012-06-01", "montant_acquisition": 900_000,
    }]})
    assert preremplir(g, jour=date(2026, 10, 16))["ifi"].valeurs["residence_principale"].valeur == 2_000_000
