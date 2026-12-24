from calculateurs_charlie.fiscalite.revenus_fonciers import comparer_regimes_fonciers


def test_le_reel_gagne_quand_les_charges_depassent_le_forfait():
    r = comparer_regimes_fonciers(
        loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2025
    )
    assert r is not None
    assert r.imposition_micro == 3_965.0
    assert r.imposition_reel == 3_304.0
    assert r.regime_conseille == "reel"
    assert r.economie == 661.0
    assert r.taux_ps_pct == 17.2


def test_le_micro_gagne_avec_peu_de_charges():
    r = comparer_regimes_fonciers(
        loyers_annuels=12_000, charges_reelles=1_000, tmi_pct=30.0, annee_revenus=2025
    )
    assert r is not None
    assert r.regime_conseille == "micro"


def test_au_dela_de_15_000_le_micro_n_existe_pas():
    r = comparer_regimes_fonciers(
        loyers_annuels=20_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2025
    )
    assert r is not None
    assert r.micro_possible is False
    assert r.regime_conseille == "reel_seul"
    assert r.imposition_micro is None


def test_le_deficit_foncier_est_affiche_jamais_ventile():
    r = comparer_regimes_fonciers(
        loyers_annuels=12_000, charges_reelles=15_000, tmi_pct=30.0, annee_revenus=2025
    )
    assert r is not None
    assert r.deficit_foncier == 3_000.0
    assert r.assiette_reel == 0.0
    assert r.imposition_reel == 0.0


def test_les_fonciers_restent_a_17_2_en_2026():
    r = comparer_regimes_fonciers(
        loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2026
    )
    assert r is not None
    assert r.taux_ps_pct == 17.2


def test_les_refus():
    assert (
        comparer_regimes_fonciers(
            loyers_annuels=None, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2025
        )
        is None
    )
    assert (
        comparer_regimes_fonciers(
            loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=25.0, annee_revenus=2025
        )
        is None
    )
    assert (
        comparer_regimes_fonciers(
            loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2018
        )
        is None
    )


def test_l_ecart_tombe_juste_sur_les_montants_imprimes():
    for loyers in range(3_000, 15_000, 97):
        r = comparer_regimes_fonciers(
            loyers_annuels=loyers, charges_reelles=loyers * 0.41, tmi_pct=30.0, annee_revenus=2025
        )
        assert r.economie == abs(r.imposition_micro - r.imposition_reel), loyers
