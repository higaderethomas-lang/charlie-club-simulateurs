import pytest
from calculateurs_charlie.fiscalite.lmnp import comparer_regimes_lmnp


def test_l_amortissement_fait_gagner_le_reel():
    r = comparer_regimes_lmnp(
        recettes_annuelles=18_000,
        charges_reelles=6_000,
        amortissement_declare=7_000,
        tmi_pct=30.0,
        annee_revenus=2025,
    )
    assert r is not None
    assert r.taux_ps_pct == 18.6
    assert r.imposition_micro == 4_374.0
    assert r.imposition_reel == 2_430.0
    assert r.regime_conseille == "reel"
    assert r.economie == 1_944.0


def test_l_amortissement_ne_cree_jamais_de_deficit():
    r = comparer_regimes_lmnp(
        recettes_annuelles=10_000,
        charges_reelles=4_000,
        amortissement_declare=9_000,
        tmi_pct=30.0,
        annee_revenus=2025,
    )
    assert r is not None
    assert r.amortissement_impute == 6_000.0
    assert r.amortissement_reportable == 3_000.0
    assert r.assiette_reel == 0.0


def test_au_dela_de_77_700_le_micro_bic_n_existe_pas():
    r = comparer_regimes_lmnp(
        recettes_annuelles=80_000,
        charges_reelles=20_000,
        tmi_pct=30.0,
        annee_revenus=2025,
    )
    assert r is not None
    assert r.micro_possible is False
    assert r.plafond_micro == 77_700.0
    assert r.regime_conseille == "reel_seul"


def test_le_plafond_micro_bic_est_millesime():
    """Revalorisation triennale de l'art. 50-0 : 83 600 pour les recettes 2026-2028."""
    r = comparer_regimes_lmnp(
        recettes_annuelles=80_000,
        charges_reelles=20_000,
        tmi_pct=30.0,
        annee_revenus=2026,
    )
    assert r is not None
    assert r.micro_possible is True
    assert r.plafond_micro == 83_600.0
    assert (
        comparer_regimes_lmnp(
            recettes_annuelles=18_000, charges_reelles=6_000, tmi_pct=30.0,
            annee_revenus=2029,
        )
        is None
    )


def test_en_2024_les_ps_etaient_encore_a_17_2():
    r = comparer_regimes_lmnp(
        recettes_annuelles=18_000,
        charges_reelles=6_000,
        tmi_pct=30.0,
        annee_revenus=2024,
    )
    assert r is not None
    assert r.taux_ps_pct == 17.2


def test_les_refus():
    assert (
        comparer_regimes_lmnp(
            recettes_annuelles=None, charges_reelles=1_000, tmi_pct=30.0, annee_revenus=2025
        )
        is None
    )
    assert (
        comparer_regimes_lmnp(
            recettes_annuelles=18_000, charges_reelles=1_000, tmi_pct=30.0,
            annee_revenus=2025, amortissement_declare=-1,
        )
        is None
    )


def test_l_ecart_tombe_juste_sur_les_montants_imprimes():
    for recettes in range(10_000, 30_000, 137):
        for amortissement in (0, 3_333, 7_001):
            r = comparer_regimes_lmnp(
                recettes_annuelles=recettes, charges_reelles=recettes * 0.37,
                amortissement_declare=amortissement, tmi_pct=30.0, annee_revenus=2025,
            )
            assert r.economie == abs(r.imposition_micro - r.imposition_reel), (recettes, amortissement)


def test_l_exoneration_151_septies_et_l_abattement_151_septies_b():
    from calculateurs_charlie.fiscalite.lmnp import abattement_151_septies_b, exoneration_151_septies

    assert exoneration_151_septies(recettes=90_000, annees_activite=5) == 1.0
    assert exoneration_151_septies(recettes=108_000, annees_activite=6) == 0.5
    assert exoneration_151_septies(recettes=126_000, annees_activite=6) == 0.0
    assert exoneration_151_septies(recettes=30_000, annees_activite=4) == 0.0
    assert abattement_151_septies_b(5) == 0.0
    assert abattement_151_septies_b(8) == pytest.approx(0.3)
    assert abattement_151_septies_b(20) == 1.0


# --- Le plafond de 2027 (loi n° 2026-1330 du 30 décembre 2026, article 17)

_MEUBLE_2027 = dict(
    recettes_annuelles=24_000, charges_reelles=6_000, amortissement_declare=12_000, amortissement_mobilier=2_000,
    valeur_hors_terrain=340_000, tmi_pct=30.0, annee_revenus=2027,
)


def test_l_amortissement_du_logement_est_plafonne_depuis_2027():
    """340 000 x 2,5 % = 8 500 € admis sur 10 000, plus 2 000 € de mobilier : 18 000 - 10 500 = 7 500 €
    à 30 % et 18,6 %. 1 500 € ne sont jamais déduits."""
    r = comparer_regimes_lmnp(**_MEUBLE_2027)
    assert r.imposition_reel == pytest.approx(7_500 * 0.486, abs=1)
    assert r.amortissement_ecarte == 1_500


def test_rien_ne_change_en_2026_ni_dans_une_residence_de_services():
    """18 000 - 12 000 = 6 000 € à 48,6 %."""
    for autres in ({"annee_revenus": 2026}, {"residence_services": True}):
        assert comparer_regimes_lmnp(**{**_MEUBLE_2027, **autres}).imposition_reel == pytest.approx(6_000 * 0.486, abs=1)


def test_ce_qui_ne_sert_pas_dans_l_annee_est_perdu_sauf_le_stock_d_avant_2027():
    """Charges de 15 000 € : 9 000 € de résultat, 10 500 € admis, donc 1 500 € perdus. Puis 8 000 € admis et un stock
    de 5 000 € : 18 000 - 13 000 = 5 000 €."""
    assert comparer_regimes_lmnp(**{**_MEUBLE_2027, "charges_reelles": 15_000}).amortissement_perdu == 1_500
    r = comparer_regimes_lmnp(**{**_MEUBLE_2027, "amortissement_declare": 8_000, "amortissement_mobilier": 0, "stock_anterieur": 5_000})
    assert r.stock_impute == 5_000 and r.imposition_reel == pytest.approx(5_000 * 0.486, abs=1)
