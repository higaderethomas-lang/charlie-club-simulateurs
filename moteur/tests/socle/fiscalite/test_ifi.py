"""IFI : seuil, barème, décote, assiette, passif, dons, plafonnement. Les cas « bofip » sont les
exemples chiffrés des commentaires administratifs.
"""
from calculateurs_charlie.fiscalite.ifi import PARAMETRES, calculer_ifi, millesimes_ifi


def test_sous_le_seuil_pas_d_ifi():
    r = calculer_ifi(patrimoine_net_taxable=1_250_000)
    assert r is not None
    assert r.imposable is False
    assert r.impot_du == 0.0


def test_le_bareme_s_applique_des_800_000_une_fois_le_seuil_franchi():
    r = calculer_ifi(patrimoine_net_taxable=2_400_000)
    assert r is not None
    assert r.impot_du == 10_200.0
    assert r.decote == 0.0
    assert r.taux_moyen_pct == 0.43


def test_la_decote_entre_1_3_et_1_4_m():
    r = calculer_ifi(patrimoine_net_taxable=1_350_000)
    assert r is not None
    assert r.impot_avant_decote == 2_850.0
    assert r.decote == 625.0
    assert r.impot_du == 2_225.0


def test_au_seuil_exact_pas_d_ifi():
    r = calculer_ifi(patrimoine_net_taxable=1_300_000)
    assert r is not None
    assert r.imposable is False
    assert r.impot_du == 0.0
    r = calculer_ifi(patrimoine_net_taxable=1_300_001)
    assert r.imposable is True
    assert r.decote == 1_250.0


def test_les_refus():
    assert calculer_ifi(patrimoine_net_taxable=None) is None
    assert calculer_ifi(patrimoine_net_taxable=-1) is None


def test_la_residence_principale_est_abattue_de_30_pour_cent():
    r = calculer_ifi(residence_principale=1_000_000, autres_biens=900_000, dettes=200_000)
    assert r.compose is True
    assert r.abattement_residence_principale == 300_000.0
    assert r.ifi_theorique_deduit == 3_200.0
    assert r.patrimoine_net_taxable == 1_396_800.0
    assert r.decote == 40.0
    assert r.impot_du == 3_138.0


def test_l_exemple_du_bofip_sur_la_decote():
    """BOI-PAT-IFI-40-10 : 1 374 000 de net taxable, barème 3 018, décote 325, IFI 2 693."""
    r = calculer_ifi(patrimoine_net_taxable=1_374_000)
    assert r.impot_avant_decote == 3_018.0
    assert r.decote == 325.0
    assert r.impot_du == 2_693.0


def test_les_autres_biens_ne_sont_pas_abattus():
    r = calculer_ifi(autres_biens=2_400_000)
    assert r.abattement_residence_principale == 0.0
    assert r.patrimoine_net_taxable == 2_389_800.0
    assert r.impot_du == 10_129.0


def test_des_dettes_superieures_aux_biens_ne_font_pas_un_patrimoine_negatif():
    r = calculer_ifi(residence_principale=500_000, dettes=900_000)
    assert r.patrimoine_net_taxable == 0.0
    assert r.imposable is False


def test_le_plafonnement_rabat_l_ifi_a_75_pour_cent_des_revenus():
    r = calculer_ifi(
        patrimoine_net_taxable=2_400_000,
        revenus_annee_precedente=60_000, impots_annee_precedente=40_000,
    )
    assert r.impot_avant_plafonnement == 10_200.0
    assert r.plafonnement_calcule is True
    assert r.plafonnement == 5_200.0
    assert r.impot_du == 5_000.0


def test_le_plafonnement_ne_rend_jamais_plus_que_l_ifi():
    r = calculer_ifi(
        patrimoine_net_taxable=2_400_000,
        revenus_annee_precedente=20_000, impots_annee_precedente=40_000,
    )
    assert r.plafonnement == 10_200.0
    assert r.impot_du == 0.0


def test_sous_le_plafond_rien_ne_change():
    r = calculer_ifi(
        patrimoine_net_taxable=2_400_000,
        revenus_annee_precedente=200_000, impots_annee_precedente=40_000,
    )
    assert r.plafonnement_calcule is True
    assert r.plafonnement == 0.0
    assert r.impot_du == 10_200.0


def test_sans_revenus_le_plafonnement_n_est_pas_calcule():
    r = calculer_ifi(patrimoine_net_taxable=2_400_000, impots_annee_precedente=40_000)
    assert r.plafonnement_calcule is False
    assert r.impot_du == r.impot_avant_plafonnement == 10_200.0


def test_net_declare_et_composantes_ensemble_se_refusent():
    assert calculer_ifi(patrimoine_net_taxable=2_000_000, autres_biens=500_000) is None
    assert calculer_ifi(patrimoine_net_taxable=2_000_000, dettes=100_000) is None
    assert calculer_ifi(residence_principale=-1) is None
    assert calculer_ifi(autres_biens=2_000_000, revenus_annee_precedente=-1) is None
    assert calculer_ifi() is None


def test_bofip_plafonnement_exemple_1_sans_plafonnement():
    """BOI-PAT-IFI-40-30-10 § 220 : 5 000 000 net, IFI théorique de 35 690 déduit, IFI
    35 333 ; impôts 17 392 + 35 333 = 52 725 sous 60 000 (75 % de 80 000)."""
    r = calculer_ifi(
        autres_biens=5_000_000, revenus_annee_precedente=80_000, impots_annee_precedente=17_392
    )
    assert r.ifi_theorique_deduit == 35_690.0
    assert r.patrimoine_net_taxable == 4_964_310.0
    assert r.plafonnement == 0.0
    assert r.impot_du == 35_333.0


def test_bofip_plafonnement_exemple_2_plafonne():
    """BOI-PAT-IFI-40-30-10 § 230 : 9 000 000 net, IFI théorique 85 690, IFI 84 619 ;
    5 144 + 84 619 = 89 763 contre 56 250 : plafonnement 33 513, IFI dû 51 106."""
    r = calculer_ifi(
        autres_biens=9_000_000, revenus_annee_precedente=75_000, impots_annee_precedente=5_144
    )
    assert r.ifi_theorique_deduit == 85_690.0
    assert r.impot_avant_plafonnement == 84_619.0
    assert r.plafonnement == 33_513.0
    assert r.impot_du == 51_106.0


def test_bofip_ifi_deduit_et_impot_etranger():
    """BOI-PAT-IFI-20-40-10 § 80 : 8 000 000, IFI théorique 73 190 moins 5 000 d'impôt
    étranger = 68 190 déduits ; base 7 931 810, IFI exigible 72 338, à payer 67 338."""
    r = calculer_ifi(autres_biens=8_000_000, impots_etrangers=5_000)
    assert r.ifi_theorique_deduit == 68_190.0
    assert r.patrimoine_net_taxable == 7_931_810.0
    assert r.impot_avant_plafonnement == 72_338.0
    assert r.imputation_etrangere == 5_000.0
    assert r.impot_du == 67_338.0
    assert any("art. 980" in a for a in r.avertissements)


def test_bofip_limitation_des_dettes_au_dela_de_5_millions():
    """BOI-PAT-IFI-20-40-10 § 300 : 6 000 000 de biens, 5 500 000 de dettes. Plafond 3 600 000 (60
    %), plus 50 % des 1 900 000 au-delà : 4 550 000 déductibles.
    """
    r = calculer_ifi(autres_biens=6_000_000, dettes=5_500_000)
    assert r.dettes_avant_limitation == 5_500_000.0
    assert r.limitation_dettes == 950_000.0
    assert r.dettes - r.ifi_theorique_deduit == 4_550_000.0
    libre = calculer_ifi(autres_biens=6_000_000, dettes=5_500_000, dettes_hors_objectif_fiscal=True)
    assert libre.limitation_dettes == 0.0
    assert calculer_ifi(autres_biens=4_900_000, dettes=4_000_000).limitation_dettes == 0.0


def test_bofip_pret_in_fine_fictivement_amorti():
    """BOI-PAT-IFI-20-40-20 § 30 : 1 000 000 sur 15 ans, versé le 30/06/2018. IFI 2019 (aucune année
    pleine) : 1 000 000 ; IFI 2020 (une) : 933 333 ; IFI 2033 (14) : 66 667.
    """
    for ecoule, deduit in ((0, 1_000_000.0), (1, 933_333.0), (14, 66_667.0)):
        r = calculer_ifi(
            autres_biens=3_000_000, pret_in_fine_montant=1_000_000, pret_in_fine_duree_ans=15,
            pret_in_fine_ecoule_ans=ecoule,
        )
        ligne = next(d for d in r.passif if d.cle == "pret_in_fine")
        assert ligne.deduit == deduit
    assert calculer_ifi(autres_biens=3_000_000, pret_in_fine_montant=1_000_000) is None


def test_bofip_biens_ruraux_trois_quarts_puis_moitie():
    """BOI-PAT-IFI-30-20 § 230 : 100 000 donnent 25 000 taxables ; 500 000 donnent 25 474 + 199 052 =
    224 526. Le seuil vaut à part pour les parts de GFA (§ 210).
    """
    assert calculer_ifi(biens_ruraux_bail_long=100_000).actif_imposable == 25_000.0
    assert calculer_ifi(biens_ruraux_bail_long=500_000).actif_imposable == 224_526.0
    deux = calculer_ifi(biens_ruraux_bail_long=500_000, parts_gfa=500_000)
    assert deux.actif_imposable == 2 * 224_526.0


def test_ifi_theorique_deduit_au_chiffre_de_reference():
    r = calculer_ifi(
        residence_principale=400_000, autres_biens=1_212_600, scpi_opci=3_080, dettes=7_980
    )
    assert r.actif_imposable == 1_495_680.0
    assert r.exonerations == 120_000.0
    assert r.ifi_theorique_deduit == 3_814.0
    assert r.patrimoine_net_taxable == 1_483_886.0
    assert r.impot_avant_decote == 3_787.0
    assert r.decote == 0.0
    assert r.impot_du == 3_787.0
    assert r.taux_marginal_pct == 0.70


def test_la_fraction_immobiliere_des_parts_et_sa_borne_haute():
    r = calculer_ifi(autres_biens=1_500_000, scpi_opci=200_000, scpi_opci_coefficient_pct=85)
    scpi = next(a for a in r.actif if a.cle == "scpi_opci")
    assert scpi.taxable == 170_000.0
    assert r.avertissements == ()
    sans = calculer_ifi(autres_biens=1_500_000, parts_societes=200_000)
    assert next(a for a in sans.actif if a.cle == "parts_societes").taxable == 200_000.0
    assert any("borne haute" in a for a in sans.avertissements)
    assert calculer_ifi(scpi_opci=100_000, scpi_opci_coefficient_pct=120) is None


def test_les_exonerations_bois_et_biens_professionnels():
    r = calculer_ifi(autres_biens=1_000_000, bois_forets=400_000, biens_professionnels=900_000)
    bois = next(a for a in r.actif if a.cle == "bois_forets")
    assert (bois.exoneration, bois.taxable) == (300_000.0, 100_000.0)
    pro = next(a for a in r.actif if a.cle == "biens_professionnels")
    assert pro.taxable == 0.0
    assert r.actif_brut == 2_300_000.0
    assert r.actif_imposable == 1_100_000.0
    assert r.imposable is False


def test_le_demembrement_de_l_article_968_suit_le_bareme_669():
    """Usufruit légal d'un conjoint de 72 ans (30 %) sur 3 000 000 : 900 000 taxables ;
    le nu-propriétaire, pour le même bien, 70 %."""
    us = calculer_ifi(
        demembrement_968_pleine_propriete=3_000_000, demembrement_968_droit="usufruit",
        age_usufruitier_968=72,
    )
    assert us.actif_imposable == 900_000.0
    np = calculer_ifi(
        demembrement_968_pleine_propriete=3_000_000, demembrement_968_droit="nue_propriete",
        age_usufruitier_968=72,
    )
    assert np.actif_imposable == 2_100_000.0
    assert calculer_ifi(demembrement_968_pleine_propriete=3_000_000) is None


def test_le_pret_du_cercle_familial_ne_se_deduit_que_justifie():
    sans = calculer_ifi(autres_biens=2_000_000, pret_familial=300_000)
    assert sans.dettes_avant_limitation == 0.0
    assert any("cercle familial" in a for a in sans.avertissements)
    avec = calculer_ifi(autres_biens=2_000_000, pret_familial=300_000, pret_familial_normal=True)
    assert avec.dettes_avant_limitation == 300_000.0


def test_la_reduction_pour_dons_passe_avant_le_plafonnement():
    """Art. 978 puis 979 du CGI (BOI-PAT-IFI-40-20-20 § 90, 40-30-10 § 40)."""
    r = calculer_ifi(
        patrimoine_net_taxable=2_400_000, dons=4_000,
        revenus_annee_precedente=60_000, impots_annee_precedente=40_000,
    )
    assert r.reduction_dons == 3_000.0
    assert r.impot_avant_plafonnement == 7_200.0
    assert r.plafonnement == 2_200.0
    assert r.impot_du == 5_000.0


def test_la_reduction_pour_dons_est_plafonnee():
    """BOI-PAT-IFI-40-20-20 : 80 000 de dons donnent 60 000, ramenés à 50 000 ; jamais
    plus que l'impôt."""
    r = calculer_ifi(patrimoine_net_taxable=9_000_000, dons=80_000)
    assert r.reduction_dons == 50_000.0
    petit = calculer_ifi(patrimoine_net_taxable=2_400_000, dons=80_000)
    assert petit.reduction_dons == 10_200.0
    assert petit.impot_du == 0.0


def test_le_non_resident_n_a_pas_de_plafonnement():
    r = calculer_ifi(
        patrimoine_net_taxable=2_400_000, revenus_annee_precedente=20_000,
        impots_annee_precedente=40_000, non_resident=True,
    )
    assert r.plafonnement_calcule is False
    assert r.impot_du == 10_200.0
    assert any("Schumacker" in a for a in r.avertissements)


def test_un_millesime_absent_ne_s_extrapole_pas():
    assert millesimes_ifi()[0] == 2018 and millesimes_ifi()[-1] == 2027
    assert calculer_ifi(patrimoine_net_taxable=2_400_000, annee=2028) is None
    assert calculer_ifi(patrimoine_net_taxable=2_400_000, annee=2026).millesime == 2026
    assert calculer_ifi(patrimoine_net_taxable=2_400_000).millesime == max(PARAMETRES)


def test_le_net_declare_ne_se_mele_ni_aux_biens_ni_au_passif():
    assert calculer_ifi(patrimoine_net_taxable=2_000_000, bois_forets=1) is None
    assert calculer_ifi(patrimoine_net_taxable=2_000_000, pret_familial=1) is None
    assert calculer_ifi(dettes=100_000) is None
