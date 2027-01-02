import pytest

from calculateurs_charlie.fiscalite.flat_tax import comparer_flat_tax_bareme


def test_des_dividendes_chez_un_foyer_a_tmi_30_choisissent_le_pfu():
    r = comparer_flat_tax_bareme(
        montant=20_000,
        nature="dividendes",
        revenu_imposable=60_000,
        nombre_parts=2,
        situation="couple",
        annee_revenus=2024,
    )
    assert r is not None
    assert r.ir_pfu == 2_560.0
    assert r.ir_bareme == 3_192.0
    assert r.option_conseillee == "pfu"
    assert r.ecart == 632.0
    assert r.prelevements_sociaux == 3_440.0
    assert r.csg_deductible == 1_360.0 and not r.csg_deductible_annee_suivante


def test_la_csg_deductible_de_l_annee_rejoue_le_simulateur_officiel():
    r = comparer_flat_tax_bareme(
        montant=10_000, nature="dividendes", revenu_imposable=45_000, nombre_parts=1,
        situation="celibataire", annee_revenus=2025,
    )
    assert r.ir_pfu == 1_280.0
    assert r.ir_bareme == 8_200.0 - 6_604.0
    assert r.csg_deductible == 680.0


def test_la_csg_d_une_plus_value_se_deduit_l_annee_suivante_et_se_chiffre_a_part():
    r = comparer_flat_tax_bareme(
        montant=20_000, nature="plus_value", revenu_imposable=60_000, nombre_parts=2,
        situation="couple", annee_revenus=2024,
    )
    assert r.ir_bareme == 6_000.0
    assert r.csg_deductible_annee_suivante
    assert r.economie_csg_annee_suivante == 408.0


def test_un_foyer_non_imposable_choisit_le_bareme():
    r = comparer_flat_tax_bareme(
        montant=5_000,
        nature="interets",
        revenu_imposable=10_000,
        nombre_parts=1,
        situation="celibataire",
        annee_revenus=2024,
    )
    assert r is not None
    assert r.ir_bareme == 0.0
    assert r.option_conseillee == "bareme"


def test_une_plus_value_n_a_pas_l_abattement_de_40():
    dividendes = comparer_flat_tax_bareme(
        montant=20_000,
        nature="dividendes",
        revenu_imposable=60_000,
        nombre_parts=2,
        situation="couple",
        annee_revenus=2024,
    )
    pv = comparer_flat_tax_bareme(
        montant=20_000,
        nature="plus_value",
        revenu_imposable=60_000,
        nombre_parts=2,
        situation="couple",
        annee_revenus=2024,
    )
    assert dividendes is not None and pv is not None
    assert pv.ir_bareme > dividendes.ir_bareme


def test_dividendes_de_2026_au_bareme_vote_et_aux_prelevements_de_18_6():
    """20 000 € de dividendes, couple à 60 000 €, 2 parts. PFU : 12,8 % + 18,6 %. Barème : 20 000
    moins 40 % et 6,8 % de CSG, soit 10 640 €, qui passent de 30 000 à 35 320 € par part : 230 € à
    11 % puis 5 090 € à 30 %, deux fois."""
    r = comparer_flat_tax_bareme(
        montant=20_000, nature="dividendes", revenu_imposable=60_000,
        nombre_parts=2, situation="couple", annee_revenus=2026,
    )
    assert r.total_pfu == 20_000 * 0.314
    assert r.ir_bareme == pytest.approx(2 * (230 * 0.11 + 5_090 * 0.30), abs=1)


def test_un_bareme_pas_encore_vote_refuse():
    assert (
        comparer_flat_tax_bareme(
            montant=20_000,
            nature="dividendes",
            revenu_imposable=60_000,
            nombre_parts=2,
            situation="couple",
            annee_revenus=2027,
        )
        is None
    )


def test_les_refus():
    assert (
        comparer_flat_tax_bareme(
            montant=20_000,
            nature="loyers",
            revenu_imposable=60_000,
            nombre_parts=2,
            situation="couple",
            annee_revenus=2024,
        )
        is None
    )
    assert (
        comparer_flat_tax_bareme(
            montant=0,
            nature="dividendes",
            revenu_imposable=60_000,
            nombre_parts=2,
            situation="couple",
            annee_revenus=2024,
        )
        is None
    )


def test_la_colonne_bareme_se_soustrait_ligne_a_ligne():
    import itertools

    from calculateurs_charlie.texte.formats_fr import arrondi_half_up

    for montant, nature, revenu, annee in itertools.product(
        [1000 + 37.3 * k for k in range(60)], ("dividendes", "interets"), (0, 30000.6, 61000), (2024, 2025)
    ):
        r = comparer_flat_tax_bareme(
            montant=montant, nature=nature, revenu_imposable=revenu, nombre_parts=2,
            situation="couple", annee_revenus=annee,
        )
        if r is None:
            continue
        assert r.base_pfu == arrondi_half_up(montant)
        assert r.base_bareme == r.base_pfu - r.abattement_dividendes - r.csg_deductible, (montant, nature)
