from calculateurs_charlie.fiscalite.impot_societes import calculer_impot_societes, millesimes_impot_societes


def test_sous_le_plafond_tout_est_au_taux_reduit():
    r = calculer_impot_societes(benefice=30_000, annee=2025)
    assert r.impot == 4_500.0
    assert r.part_au_taux_normal == 0.0
    assert r.taux_moyen_pct == 15.0


def test_au_dessus_du_plafond_le_surplus_est_au_taux_normal():
    r = calculer_impot_societes(benefice=100_000, annee=2025)
    assert r.part_au_taux_reduit == 42_500.0
    assert r.part_au_taux_normal == 57_500.0
    assert r.impot == 20_750.0


def test_sans_les_conditions_du_taux_reduit_tout_est_au_taux_normal():
    r = calculer_impot_societes(benefice=100_000, annee=2025, taux_reduit=False)
    assert r.impot == 25_000.0
    assert r.taux_reduit_applique is False


def test_un_deficit_ne_doit_rien():
    r = calculer_impot_societes(benefice=-12_000, annee=2025)
    assert r.impot == 0.0
    assert r.benefice == -12_000.0


def test_un_millesime_non_charge_est_refuse():
    assert calculer_impot_societes(benefice=10_000, annee=2021) is None
    assert calculer_impot_societes(benefice=10_000, annee=None) is None
    assert calculer_impot_societes(benefice=None, annee=2025) is None
    assert millesimes_impot_societes() == (2023, 2024, 2025, 2026, 2027)
