from calculateurs_charlie.fiscalite.societe_civile import comparer_societe_civile

COMMUN = dict(loyers_annuels=36_000, charges=6_000, interets=5_000, tmi_pct=41.0, annee=2026)


def test_les_deux_regimes_cote_a_cote():
    r = comparer_societe_civile(amortissement=10_000, **COMMUN)
    assert r.resultat_foncier == 25_000.0
    assert r.taux_ps_foncier_pct == 17.2
    assert r.impot_associes_ir == 14_550.0
    assert r.net_ir == 10_450.0
    assert r.resultat_fiscal_is == 15_000.0
    assert r.impot_societes == 2_250.0
    assert r.resultat_net_is == 12_750.0
    assert r.taux_pfu_pct == 31.4
    assert r.impot_distribution == 4_004.0
    assert r.net_is == 18_747.0
    assert r.regime_le_moins_impose == "is"
    assert r.ecart == 8_297.0


def test_les_dividendes_de_2025_sont_encore_a_30_pour_cent():
    r = comparer_societe_civile(amortissement=10_000, **{**COMMUN, "annee": 2025})
    assert r.taux_pfu_pct == 30.0


def test_sans_distribution_l_associe_ne_paie_rien_a_l_impot_sur_les_societes():
    r = comparer_societe_civile(amortissement=10_000, part_distribuee_pct=0, **COMMUN)
    assert r.distribution == 0.0
    assert r.impot_distribution == 0.0
    assert r.net_is == 22_750.0


def test_a_faible_tranche_l_impot_sur_le_revenu_coute_moins():
    r = comparer_societe_civile(**{**COMMUN, "tmi_pct": 0.0})
    assert r.impot_associes_ir == 4_300.0
    assert r.impot_societes == 3_750.0
    assert r.regime_le_moins_impose == "ir"


def test_un_deficit_se_dit_des_deux_cotes():
    r = comparer_societe_civile(
        loyers_annuels=20_000, charges=15_000, interets=9_000, amortissement=8_000,
        tmi_pct=30.0, annee=2026,
    )
    assert r.resultat_foncier == 0.0 and r.deficit_foncier == 4_000.0
    assert r.resultat_fiscal_is == 0.0 and r.deficit_is == 12_000.0
    assert r.impot_associes_ir == 0.0 and r.impot_societes == 0.0
    assert r.regime_le_moins_impose == "indifferent"


def test_les_refus():
    assert comparer_societe_civile(**{**COMMUN, "loyers_annuels": None}) is None
    assert comparer_societe_civile(**{**COMMUN, "charges": -1}) is None
    assert comparer_societe_civile(**{**COMMUN, "tmi_pct": 35.0}) is None
    assert comparer_societe_civile(**{**COMMUN, "annee": 2021}) is None
    assert comparer_societe_civile(part_distribuee_pct=120, **COMMUN) is None
    assert comparer_societe_civile(amortissement=-1, **COMMUN) is None


def test_quatre_modes_en_direct_et_parts_demembrees():
    """Parts démembrées : le résultat courant est imposé chez l'usufruitier (art. 8 du CGI)."""
    r = comparer_societe_civile(amortissement=10_000, frais_societe=1_000, tmi_usufruitier_pct=30.0, **COMMUN)
    assert r.impot_direct == 14_550.0 and r.net_direct == 10_450.0
    assert r.resultat_foncier == 24_000.0 and r.impot_associes_ir == 13_968.0 and r.net_ir == 10_032.0
    assert r.impot_usufruitier == 11_328.0 and r.net_demembre == 12_672.0


def test_sans_leur_donnee_les_deux_modes_de_plus_se_taisent():
    r = comparer_societe_civile(amortissement=10_000, **COMMUN)
    assert r.net_direct is None and r.net_demembre is None
    assert comparer_societe_civile(tmi_usufruitier_pct=35.0, **COMMUN) is None
    assert comparer_societe_civile(frais_societe=-1, **COMMUN) is None


def test_la_presentation_ajoute_une_colonne_par_mode_saisi():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_societe_civile

    deux = presenter_societe_civile(comparer_societe_civile(**COMMUN))
    assert deux.tableau.colonnes == ("Ligne", "Impôt sur le revenu", "Impôt sur les sociétés")
    quatre = presenter_societe_civile(
        comparer_societe_civile(frais_societe=1_000, tmi_usufruitier_pct=30.0, **COMMUN)
    )
    assert quatre.tableau.colonnes == (
        "Ligne", "En direct", "SCI à l'impôt sur le revenu", "SCI à l'impôt sur les sociétés",
        "SCI à l'IR, parts démembrées",
    )
    assert all(len(l) == 5 for l in quatre.tableau.lignes)
    assert len(quatre.graphiques[0].abscisses) == 4
    assert any("chez l'usufruitier" in x for x in quatre.lecture)
