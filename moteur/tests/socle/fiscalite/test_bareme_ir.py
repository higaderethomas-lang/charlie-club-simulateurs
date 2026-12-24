"""Le taux marginal, vérifiable à la main sur l'article 197 du CGI."""

from calculateurs_charlie.fiscalite.bareme_ir import tranche_marginale


def test_les_cinq_tranches_du_bareme_2024():
    for revenu, attendu in (
        (11_497, 0.0),
        (11_498, 11.0),
        (29_315, 11.0),
        (29_316, 30.0),
        (83_823, 30.0),
        (83_824, 41.0),
        (180_294, 41.0),
        (180_295, 45.0),
    ):
        assert tranche_marginale(revenu, 1, 2024) == attendu, revenu


def test_le_quotient_familial_fait_baisser_la_tranche():
    assert tranche_marginale(90_000, 1, 2024) == 41.0
    assert tranche_marginale(90_000, 2, 2024) == 30.0
    assert tranche_marginale(90_000, 4, 2024) == 11.0


def test_sans_annee_sans_parts_ou_sans_revenu_on_ne_conclut_pas():
    assert tranche_marginale(50_000, 1, None) is None
    assert tranche_marginale(50_000, None, 2024) is None
    assert tranche_marginale(None, 1, 2024) is None


def test_un_foyer_non_imposable_rend_zero_et_non_rien():
    assert tranche_marginale(0, 1, 2024) == 0.0
    assert tranche_marginale(9_000, 1, 2024) == 0.0


def test_des_parts_ou_un_revenu_absurdes_ne_rendent_rien():
    assert tranche_marginale(50_000, 0, 2024) is None
    assert tranche_marginale(50_000, -1, 2024) is None
    assert tranche_marginale(-1, 1, 2024) is None
