from calculateurs_charlie.fiscalite.frais_notaire import calculer_frais_notaire


def test_un_achat_ancien_a_350_000_au_taux_usuel():
    r = calculer_frais_notaire(prix=350_000, type_bien="ancien")
    assert r is not None
    assert r.emoluments_ht == 3_194.0
    assert r.emoluments_ttc == 3_833.0
    assert r.droits_mutation == 22_115.0
    assert r.contribution_securite == 350.0
    assert r.total == 26_297.0
    assert r.taux_departemental_pct == 5.00


def test_un_departement_reste_a_l_ancien_taux_de_4_50():
    r = calculer_frais_notaire(prix=350_000, type_bien="ancien", taux_departemental_pct=4.5)
    assert r is not None
    assert r.droits_mutation == 20_323.0
    assert r.total == 24_506.0


def test_le_neuf_paie_la_tpf_reduite_sur_le_prix_hors_tva():
    """0,71498 % du prix HORS TVA (art. 1594 F quinquies A) : 350 000 TTC = 291 666,67 HT, droits 2
    085,36.
    """
    r = calculer_frais_notaire(prix=350_000, type_bien="neuf")
    assert r is not None
    assert r.droits_mutation == 2_085.0
    assert calculer_frais_notaire(prix=250_000, type_bien="neuf").droits_mutation == 1_490.0
    assert r.total < 10_000.0


def test_un_departement_qui_a_use_de_la_faculte_lf_2025():
    r = calculer_frais_notaire(prix=200_000, type_bien="ancien", taux_departemental_pct=5.0)
    assert r is not None
    assert r.droits_mutation == 12_637.0


def test_un_taux_hors_bornes_refuse_plutot_que_de_corriger():
    assert calculer_frais_notaire(prix=200_000, type_bien="ancien", taux_departemental_pct=7.0) is None
    assert calculer_frais_notaire(prix=200_000, type_bien="ancien", taux_departemental_pct=0.5) is None


def test_les_refus():
    assert calculer_frais_notaire(prix=None, type_bien="ancien") is None
    assert calculer_frais_notaire(prix=-1, type_bien="ancien") is None
    assert calculer_frais_notaire(prix=200_000, type_bien="viager") is None


from calculateurs_charlie.fiscalite.frais_notaire import departement_du_code_postal


def test_martinique_ancien_250_000_droits_majoration_tva_et_formalites():
    r = calculer_frais_notaire(prix=250_000, type_bien="ancien", departement="972", avec_formalites=True)
    assert r.droits_mutation == 15_796.0
    assert r.emoluments_ht == 2_969.0 and r.emoluments_ttc == 3_222.0
    assert r.formalites_ht == 1_054.0 and r.debours == 400.0
    assert r.total == 20_812.0
    primo = calculer_frais_notaire(prix=250_000, type_bien="ancien", departement="972", premiere_propriete=True)
    assert primo.droits_mutation == 14_517.0


def test_paris_ancien_250_000_avec_les_forfaits_du_notariat():
    r = calculer_frais_notaire(prix=250_000, type_bien="ancien", departement="75", avec_formalites=True)
    assert r.total == 20_340.0


def test_mayotte_et_la_guyane_sans_tva_sur_les_emoluments():
    r = calculer_frais_notaire(prix=100_000, type_bien="ancien", departement="976")
    assert r.majoration_outre_mer_pct == 36.0 and r.tva_emoluments_pct == 0.0
    assert r.emoluments_ttc == r.emoluments_ht


def test_un_terrain_suit_l_ancien_et_les_planchers_jouent():
    terrain = calculer_frais_notaire(prix=80_000, type_bien="terrain")
    ancien = calculer_frais_notaire(prix=80_000, type_bien="ancien")
    assert terrain.total == ancien.total
    petit = calculer_frais_notaire(prix=1_000, type_bien="ancien")
    assert petit.contribution_securite == 15.0
    assert petit.emoluments_ht == 90.0


def test_le_departement_se_lit_dans_le_code_postal():
    assert departement_du_code_postal("97200") == "972"
    assert departement_du_code_postal("01000") == "01"
    assert departement_du_code_postal("20000") == "2A"
    assert departement_du_code_postal("20200") == "2B"
    assert departement_du_code_postal("97133") is None
    assert calculer_frais_notaire(prix=100_000, type_bien="ancien", departement="99") is None
