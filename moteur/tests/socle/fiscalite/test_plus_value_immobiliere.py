from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere


def test_une_residence_secondaire_detenue_13_ans():
    r = calculer_plus_value_immobiliere(
        prix_achat=200_000,
        prix_vente=320_000,
        duree_detention_ans=13,
        annee_cession=2025,
    )
    assert r is not None
    assert r.prix_acquisition_corrige == 215_000.0
    assert r.plus_value_brute == 105_000.0
    assert r.abattement_ir_pct == 48.0
    assert r.abattement_ps_pct == 13.2
    assert r.impot_ir == 10_374.0
    assert r.surtaxe == 822.0
    assert r.prelevements_sociaux == 15_676.0
    assert r.imposition_totale == 26_872.0


def test_apres_22_ans_l_ir_est_exonere_pas_les_ps():
    r = calculer_plus_value_immobiliere(
        prix_achat=100_000,
        prix_vente=300_000,
        duree_detention_ans=25,
        annee_cession=2025,
        forfait_frais_acquisition=False,
    )
    assert r is not None
    assert r.abattement_ir_pct == 100.0
    assert r.impot_ir == 0.0
    assert r.surtaxe == 0.0
    assert r.prelevements_sociaux > 0


def test_apres_30_ans_tout_est_exonere():
    r = calculer_plus_value_immobiliere(
        prix_achat=100_000,
        prix_vente=300_000,
        duree_detention_ans=30,
        annee_cession=2025,
        forfait_frais_acquisition=False,
    )
    assert r is not None
    assert r.imposition_totale == 0.0


def test_le_forfait_travaux_exige_plus_de_cinq_ans():
    court = calculer_plus_value_immobiliere(
        prix_achat=200_000,
        prix_vente=250_000,
        duree_detention_ans=4,
        annee_cession=2025,
        forfait_travaux=True,
    )
    assert court is not None
    assert court.prix_acquisition_corrige == 215_000.0
    long = calculer_plus_value_immobiliere(
        prix_achat=200_000,
        prix_vente=250_000,
        duree_detention_ans=10,
        annee_cession=2025,
        forfait_travaux=True,
    )
    assert long is not None
    assert long.prix_acquisition_corrige == 245_000.0


def test_en_2026_la_pv_immobiliere_reste_a_17_2():
    r = calculer_plus_value_immobiliere(
        prix_achat=200_000,
        prix_vente=320_000,
        duree_detention_ans=13,
        annee_cession=2026,
    )
    assert r is not None
    assert r.taux_ps_pct == 17.2


def test_la_surtaxe_s_apprecie_par_cedant():
    """BOI-RFPI-TPVIE-20 : chaque membre du couple compare sa quote-part aux 50 000."""
    seul = calculer_plus_value_immobiliere(
        prix_achat=100_000,
        prix_vente=190_000,
        duree_detention_ans=4,
        annee_cession=2025,
        forfait_frais_acquisition=False,
    )
    couple = calculer_plus_value_immobiliere(
        prix_achat=100_000,
        prix_vente=190_000,
        duree_detention_ans=4,
        annee_cession=2025,
        forfait_frais_acquisition=False,
        nombre_cedants=2,
    )
    assert seul is not None and couple is not None
    assert seul.pv_imposable_ir == 90_000.0
    assert seul.surtaxe == 1_800.0
    assert couple.surtaxe == 0.0


def test_une_moins_value_rend_des_zeros():
    r = calculer_plus_value_immobiliere(
        prix_achat=300_000,
        prix_vente=250_000,
        duree_detention_ans=8,
        annee_cession=2025,
    )
    assert r is not None
    assert r.imposition_totale == 0.0
    assert r.net_vendeur == 250_000.0


def test_un_millesime_hors_table_refuse():
    assert (
        calculer_plus_value_immobiliere(
            prix_achat=200_000,
            prix_vente=320_000,
            duree_detention_ans=13,
            annee_cession=2018,
        )
        is None
    )


def test_les_amortissements_du_meuble_minorent_le_prix_d_acquisition():
    from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere

    r = calculer_plus_value_immobiliere(
        prix_achat=200_000, prix_vente=300_000, duree_detention_ans=10, annee_cession=2026,
        amortissements_deduits=40_000,
    )
    assert r.prix_acquisition_corrige == 175_000.0
    assert r.plus_value_brute == 125_000.0
    assert r.impot_ir == 16_625.0
    assert r.prelevements_sociaux == 19_726.0
    assert r.surtaxe == 1_750.0
    assert r.amortissements_reintegres == 40_000.0


def test_le_plus_favorable_des_frais_reels_et_du_forfait():
    from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere

    commun = dict(prix_achat=200_000, prix_vente=300_000, duree_detention_ans=8, annee_cession=2026)
    reels = calculer_plus_value_immobiliere(frais_acquisition_reels=18_000, travaux_reels=20_000, forfait_travaux=True, **commun)
    assert reels.frais_retenus == 18_000.0 and not reels.frais_au_forfait
    assert reels.travaux_retenus == 30_000.0 and reels.travaux_au_forfait
    exo = calculer_plus_value_immobiliere(exoneration="residence_principale", **commun)
    assert exo.imposition_totale == 0.0 and exo.plus_value_brute > 0
    assert calculer_plus_value_immobiliere(exoneration="inventee", **commun) is None
