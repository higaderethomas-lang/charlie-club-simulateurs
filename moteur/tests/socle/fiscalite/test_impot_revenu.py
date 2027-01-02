"""L'impôt au barème, posé à la main sur l'article 197 du CGI, millésime 2024."""
from calculateurs_charlie.fiscalite.impot_revenu import (
    calculer_impot_revenu,
    millesimes_impot,
    nombre_de_parts,
    tranche_marginale_du_foyer,
)


def test_un_celibataire_a_30_000_euros_revenus_2024():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    assert r is not None
    assert r.impot_du == 2_165.0
    assert r.decote == 0.0
    assert r.tmi_pct == 30.0


def test_la_decote_joue_sur_un_petit_impot():
    r = calculer_impot_revenu(
        revenu_imposable=20_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    assert r is not None
    assert r.impot_brut == 935.0
    assert r.decote == 466.0
    assert r.impot_du == 469.0


def test_le_plafonnement_du_quotient_tronque_l_avantage():
    r = calculer_impot_revenu(
        revenu_imposable=200_000, nombre_parts=3, annee_revenus=2024, situation="couple"
    )
    assert r is not None
    assert r.plafonnement_quotient > 0
    assert r.impot_du == 46_308.0


def test_sans_plafonnement_quand_l_avantage_tient_sous_le_plafond():
    r = calculer_impot_revenu(
        revenu_imposable=60_000, nombre_parts=3, annee_revenus=2024, situation="couple"
    )
    assert r is not None
    assert r.plafonnement_quotient == 0.0


def test_le_bareme_des_revenus_2026():
    """Loi n° 2026-1330, art. 2. Une part, 50 000 € : 18 375 € à 11 % puis 19 770 € à 30 %."""
    seul = calculer_impot_revenu(revenu_imposable=50_000, nombre_parts=1, annee_revenus=2026, situation="celibataire")
    assert seul.impot_du == round(18_375 * 0.11 + 19_770 * 0.30)
    # Trois parts, 60 000 € : 24 435 € à 11 %, puis la décote du couple.
    couple = calculer_impot_revenu(revenu_imposable=60_000, nombre_parts=3, annee_revenus=2026, situation="couple")
    assert (couple.impot_brut, couple.decote, couple.impot_du) == (2_688.0, 297.0, 2_391.0)


def test_le_millesime_2026_est_charge_et_2027_refuse():
    assert 2026 in millesimes_impot()
    assert (
        calculer_impot_revenu(
            revenu_imposable=50_000, nombre_parts=1, annee_revenus=2027,
            situation="celibataire",
        )
        is None
    )


def test_les_entrees_absentes_ou_incoherentes_refusent():
    assert (
        calculer_impot_revenu(
            revenu_imposable=None, nombre_parts=1, annee_revenus=2024,
            situation="celibataire",
        )
        is None
    )
    assert (
        calculer_impot_revenu(
            revenu_imposable=50_000, nombre_parts=1, annee_revenus=2024, situation="pacse"
        )
        is None
    )
    assert (
        calculer_impot_revenu(
            revenu_imposable=50_000, nombre_parts=1, annee_revenus=2024, situation="couple"
        )
        is None
    )


def test_le_nombre_de_parts_du_cas_courant():
    assert nombre_de_parts(situation="celibataire", enfants=0) == 1.0
    assert nombre_de_parts(situation="couple", enfants=0) == 2.0
    assert nombre_de_parts(situation="couple", enfants=2) == 3.0
    # À partir du troisième enfant, une part entière (art. 194).
    assert nombre_de_parts(situation="couple", enfants=3) == 4.0
    assert nombre_de_parts(situation="veuf", enfants=1) is None
    assert nombre_de_parts(situation="couple", enfants=-1) is None


def test_un_champ_enfants_vide_vaut_zero_enfant():
    assert nombre_de_parts(situation="couple", enfants=None) == 2.0
    assert nombre_de_parts(situation="celibataire", enfants=None) == 1.0
    assert nombre_de_parts(situation=None, enfants=None) is None
    assert nombre_de_parts(situation="", enfants=0) is None


# Réfaction des départements d'outre-mer (art. 197, I, 3 du CGI).


def test_la_martinique_retire_30_pour_cent_avant_la_decote():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
        situation="celibataire", domicile="guadeloupe_martinique_reunion",
    )
    assert r is not None
    assert r.impot_brut == 2_165.0
    assert r.refaction_outre_mer == 650.0
    assert r.decote == 203.0
    assert r.impot_du == 1_312.0
    assert r.tmi_pct == 30.0


def test_la_refaction_est_plafonnee():
    r = calculer_impot_revenu(
        revenu_imposable=150_000, nombre_parts=1, annee_revenus=2024,
        situation="celibataire", domicile="guadeloupe_martinique_reunion",
    )
    assert r is not None
    assert r.refaction_outre_mer == 2_450.0
    assert r.impot_du == 42_995.0


def test_la_guyane_retire_40_pour_cent_apres_le_plafonnement_du_quotient():
    r = calculer_impot_revenu(
        revenu_imposable=85_500, nombre_parts=3, annee_revenus=2024,
        situation="couple", domicile="guyane_mayotte",
    )
    assert r is not None
    assert r.plafonnement_quotient > 0
    assert r.impot_brut == 8_399.0
    assert r.refaction_outre_mer == 3_360.0
    assert r.decote == 0.0
    assert r.impot_du == 5_039.0


def test_le_plafond_de_la_guyane_n_est_pas_celui_de_la_martinique():
    commun = dict(
        revenu_imposable=150_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    guyane = calculer_impot_revenu(domicile="guyane_mayotte", **commun)
    assert guyane.refaction_outre_mer == 4_050.0


def test_sans_domicile_le_foyer_est_en_metropole():
    commun = dict(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    sans = calculer_impot_revenu(**commun)
    metropole = calculer_impot_revenu(domicile="metropole", **commun)
    assert sans == metropole
    assert sans.refaction_outre_mer == 0.0
    assert sans.impot_du == 2_165.0


def test_un_domicile_hors_liste_est_refuse_pas_range_en_metropole():
    assert (
        calculer_impot_revenu(
            revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
            situation="celibataire", domicile="polynesie",
        )
        is None
    )


def test_la_tranche_marginale_ne_depend_pas_du_domicile():
    commun = dict(
        revenu_imposable=95_000, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    assert (
        calculer_impot_revenu(domicile="guadeloupe_martinique_reunion", **commun).tmi_pct
        == calculer_impot_revenu(**commun).tmi_pct
    )


def test_une_reduction_s_impute_dans_la_limite_de_l_impot():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
        situation="celibataire", reductions=3_000,
    )
    assert r.impot_du == 2_165.0
    assert r.reductions_declarees == 3_000.0
    assert r.reductions_imputees == 2_165.0
    assert r.impot_net == 0.0
    assert r.solde == 0.0


def test_un_credit_d_impot_est_restituable():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
        situation="celibataire", reductions=2_000, credits=1_000,
    )
    assert r.impot_apres_reductions == 165.0
    assert r.impot_net == -835.0
    assert r.solde == -835.0


def test_le_prelevement_deja_verse_donne_le_solde():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
        situation="celibataire", reductions=500, prelevement_verse=1_400,
    )
    assert r.impot_net == 1_665.0
    assert r.solde == 265.0


def test_un_impot_sous_le_seuil_n_est_pas_mis_en_recouvrement():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
        situation="celibataire", reductions=2_120,
    )
    assert r.impot_apres_reductions == 45.0
    assert r.non_recouvre is True
    assert r.impot_net == 0.0


def test_un_montant_negatif_est_refuse():
    commun = dict(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    assert calculer_impot_revenu(reductions=-1, **commun) is None
    assert calculer_impot_revenu(credits=-1, **commun) is None
    assert calculer_impot_revenu(prelevement_verse=-1, **commun) is None


def test_sans_rien_declarer_l_impot_net_est_l_impot_au_bareme():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    assert r.impot_net == r.impot_du == r.solde


def test_sous_plafonnement_la_tranche_marginale_est_celle_des_parts_de_base():
    r = calculer_impot_revenu(
        revenu_imposable=86_400, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    assert r is not None
    assert r.plafonnement_quotient > 0
    assert r.impot_du == 8_514.0
    assert r.tmi_pct == 30.0
    deduit = calculer_impot_revenu(
        revenu_imposable=85_400, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    assert r.impot_du - deduit.impot_du == 1_000 * r.tmi_pct / 100


def test_sans_plafonnement_la_tranche_reste_celle_du_quotient():
    r = calculer_impot_revenu(
        revenu_imposable=60_000, nombre_parts=3, annee_revenus=2024, situation="couple"
    )
    assert r is not None
    assert r.plafonnement_quotient == 0.0
    assert r.tmi_pct == 11.0


def test_la_tranche_du_foyer_sans_situation_reste_celle_du_quotient():
    commun = dict(revenu_imposable=86_400, nombre_parts=3, annee_revenus=2025)
    assert tranche_marginale_du_foyer(situation=None, enfants=2, **commun) == 11.0
    assert tranche_marginale_du_foyer(situation="couple", enfants=2, **commun) == 30.0


def test_des_parts_que_la_fiche_n_explique_pas_gardent_la_tranche_du_quotient():
    assert tranche_marginale_du_foyer(
        revenu_imposable=43_500, nombre_parts=2, annee_revenus=2025,
        situation="celibataire", enfants=1,
    ) == 11.0
    assert tranche_marginale_du_foyer(
        revenu_imposable=120_000, nombre_parts=3, annee_revenus=2024,
        situation="celibataire", enfants=2,
    ) == 30.0


def test_les_tranches_du_bareme_s_additionnent_aux_droits_simples():
    r = calculer_impot_revenu(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    assert [(t.taux_pct, t.revenu) for t in r.tranches] == [
        (0.0, 11_497.0), (11.0, 17_818.0), (30.0, 685.0),
    ]
    assert [t.impot for t in r.tranches] == [0.0, 1_960.0, 205.0]
    assert sum(t.impot for t in r.tranches) == r.impot_brut == 2_165.0


def test_sous_plafonnement_les_tranches_plus_le_plafonnement_font_les_droits():
    r = calculer_impot_revenu(
        revenu_imposable=92_000, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    assert r.plafonnement_quotient > 0
    assert sum(t.impot for t in r.tranches) + r.plafonnement_quotient == r.impot_brut
    assert sum(t.revenu for t in r.tranches) == 92_000.0


def test_un_revenu_nul_n_a_aucune_tranche():
    r = calculer_impot_revenu(
        revenu_imposable=0, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    assert r.tranches == ()


def test_le_parent_isole_passe_par_sa_composition():
    """Le premier enfant d'un parent isolé a son plafond propre, 4 262 EUR (art. 197, I, 2 du CGI,
    deuxième alinéa).
    """
    from calculateurs_charlie.fiscalite.quotient_familial import Composition, droits_simples, quotient_familial

    compo = Composition("celibataire", enfants=1, parent_isole=True)
    qf = quotient_familial(compo, 2025)
    for rni, attendu in ((60_000, 6_842.0), (80_000, 12_842.0), (120_000, 28_739.0)):
        r = calculer_impot_revenu(revenu_imposable=rni, nombre_parts=None, annee_revenus=2025,
                                  situation=None, composition=compo)
        assert r.impot_du == attendu == droits_simples(rni, qf, 2025).droits
        assert r.nombre_parts == 2.0
        ordinaire = calculer_impot_revenu(revenu_imposable=rni, nombre_parts=2.0,
                                          annee_revenus=2025, situation="celibataire")
        assert ordinaire.impot_du - r.impot_du == 648.0


def test_la_composition_porte_la_reduction_complementaire_et_refuse_des_parts_contraires():
    from calculateurs_charlie.fiscalite.quotient_familial import Composition, droits_simples, quotient_familial

    compo = Composition("couple", declarants_invalides=1)
    ds = droits_simples(150_000, quotient_familial(compo, 2025), 2025)
    assert ds.reduction_complementaire > 0
    r = calculer_impot_revenu(revenu_imposable=150_000, nombre_parts=2.5, annee_revenus=2025,
                              situation="couple", composition=compo)
    assert r.impot_du == ds.apres_complement
    assert calculer_impot_revenu(revenu_imposable=150_000, nombre_parts=3.0, annee_revenus=2025,
                                 situation="couple", composition=compo) is None
