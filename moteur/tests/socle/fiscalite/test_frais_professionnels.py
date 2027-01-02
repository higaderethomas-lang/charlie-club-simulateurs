from calculateurs_charlie.fiscalite.frais_professionnels import (
    deduire_frais_professionnels,
    millesimes_frais_professionnels,
)


def test_dix_pour_cent_entre_les_bornes():
    r = deduire_frais_professionnels(revenu=59_340.87, annee_revenus=2025)
    assert r.deduction == 5_934.09
    assert r.revenu_net == 53_406.78
    assert r.borne is None


def test_le_maximum_joue_au_dessus_de_145_550():
    r = deduire_frais_professionnels(revenu=300_000, annee_revenus=2025)
    assert r.deduction == 14_555.0
    assert r.revenu_net == 285_445.0
    assert r.borne == "maximum"


def test_le_minimum_joue_sous_5_090():
    r = deduire_frais_professionnels(revenu=3_000, annee_revenus=2025)
    assert r.deduction == 509.0
    assert r.revenu_net == 2_491.0
    assert r.borne == "minimum"


def test_le_minimum_ne_cree_pas_de_deficit():
    r = deduire_frais_professionnels(revenu=300, annee_revenus=2025)
    assert r.deduction == 300.0
    assert r.revenu_net == 0.0


def test_un_revenu_nul_ne_deduit_rien():
    r = deduire_frais_professionnels(revenu=0, annee_revenus=2025)
    assert r.deduction == 0.0 and r.revenu_net == 0.0


def test_un_millesime_absent_ne_s_extrapole_pas():
    assert millesimes_frais_professionnels() == (2021, 2022, 2023, 2024, 2025, 2026)
    assert deduire_frais_professionnels(revenu=50_000, annee_revenus=2027) is None
    assert deduire_frais_professionnels(revenu=50_000, annee_revenus=2020) is None


def test_les_bornes_des_revenus_2026():
    assert deduire_frais_professionnels(revenu=200_000, annee_revenus=2026).deduction == 14_875.0
    assert deduire_frais_professionnels(revenu=3_000, annee_revenus=2026).deduction == 520.0


def test_les_bornes_des_revenus_2024():
    assert deduire_frais_professionnels(revenu=200_000, annee_revenus=2024).deduction == 14_426.0
    assert deduire_frais_professionnels(revenu=3_000, annee_revenus=2024).deduction == 504.0


def test_une_entree_absente_ou_negative_rend_none():
    assert deduire_frais_professionnels(revenu=None, annee_revenus=2025) is None
    assert deduire_frais_professionnels(revenu=50_000, annee_revenus=None) is None
    assert deduire_frais_professionnels(revenu=-1, annee_revenus=2025) is None
