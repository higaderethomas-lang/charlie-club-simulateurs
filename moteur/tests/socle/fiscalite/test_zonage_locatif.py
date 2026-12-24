from calculateurs_charlie.fiscalite.plafonds_loyers_pinel import coefficient_surface, plafond_loyer_mensuel
from calculateurs_charlie.fiscalite.zonage_locatif import (
    commune_action_coeur_de_ville,
    commune_hors_acv_et_ort,
    commune_ort,
    zone_abc_de_la_commune,
)


def test_zone_abc_de_communes_connues():
    assert zone_abc_de_la_commune("75056") == "a_bis"
    assert zone_abc_de_la_commune("01004") == "b1"
    assert zone_abc_de_la_commune("01001") == "c"


def test_zone_abc_code_absent_ou_inconnu():
    assert zone_abc_de_la_commune(None) is None
    assert zone_abc_de_la_commune("") is None
    assert zone_abc_de_la_commune("00000") is None


def test_commune_action_coeur_de_ville_confirmee_jamais_non_eligible():
    assert commune_action_coeur_de_ville("01004") is True
    assert commune_action_coeur_de_ville("01001") is False
    assert commune_action_coeur_de_ville(None) is False


def test_commune_ort_confirmee_jamais_non_eligible():
    assert commune_ort("01022") is True
    assert commune_action_coeur_de_ville("01022") is False
    assert commune_ort("01001") is False
    assert commune_ort(None) is False


def test_commune_hors_acv_et_ort_zone_confirmee_par_l_une_ou_l_autre():
    assert commune_hors_acv_et_ort("01004") is False
    assert commune_hors_acv_et_ort("01022") is False


def test_commune_hors_acv_et_ort_alerte_sur_aucune_des_deux_listes():
    assert commune_hors_acv_et_ort("01001") is True


def test_commune_hors_acv_et_ort_commune_fusionnee_resout_son_code_actuel():
    assert commune_ort("50001") is False
    assert commune_hors_acv_et_ort("50001") is False


def test_commune_hors_acv_et_ort_code_absent_ou_inconnu_jamais_une_alerte():
    assert commune_hors_acv_et_ort(None) is None
    assert commune_hors_acv_et_ort("") is None
    assert commune_hors_acv_et_ort("00000") is None


def test_coefficient_surface_formule_et_plafond():
    # BOI-IR-RICI-360-20-30 § 120 : 0,7 + 19 / S, arrondi au centième, plafonné à 1,2.
    assert coefficient_surface(100) == 0.89
    assert coefficient_surface(50) == 1.08
    assert coefficient_surface(10) == 1.2
    assert coefficient_surface(0) is None
    assert coefficient_surface(None) is None


def test_plafond_loyer_mensuel_zone_a_bis_2026_sur_100m2():
    plafond = plafond_loyer_mensuel("a_bis", 100, 2026)
    assert plafond == 19.71 * 0.89 * 100


def test_plafond_loyer_mensuel_zone_ou_annee_inconnues():
    assert plafond_loyer_mensuel(None, 100, 2026) is None
    assert plafond_loyer_mensuel("a_bis", 100, 2030) is None
    assert plafond_loyer_mensuel("a_bis", 0, 2026) is None
