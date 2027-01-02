"""La fiscalité d'une rente (art. 158, 6 du CGI) : la fraction imposable est figée à l'entrée en
jouissance. Une rente de PER issue de versements déduits a deux assiettes : l'impôt sur la rente
moins 10 %, les prélèvements sociaux sur la seule fraction.
"""
import pytest

from calculateurs_charlie.fiscalite.rente_viagere import (
    fraction_imposable_rvto,
    imposer_rente,
    millesimes_abattement_pension,
)


def test_les_quatre_paliers_de_l_article_158_6_aux_bornes_du_texte():
    assert fraction_imposable_rvto(49) == 70.0
    assert fraction_imposable_rvto(50) == 50.0
    assert fraction_imposable_rvto(59) == 50.0
    assert fraction_imposable_rvto(60) == 40.0
    assert fraction_imposable_rvto(69) == 40.0
    assert fraction_imposable_rvto(70) == 30.0
    assert fraction_imposable_rvto(95) == 30.0
    assert fraction_imposable_rvto(None) is None
    assert fraction_imposable_rvto(-1) is None


def test_une_rente_a_titre_onereux_n_impose_que_sa_fraction():
    r = imposer_rente(
        rente_annuelle=30_000,
        origine="capital_prive",
        age_entree_en_jouissance=65,
        tmi_pct=30.0,
        annee_versement=2025,
    )
    assert r is not None
    assert r.regime == "titre_onereux"
    assert r.fraction_imposable_pct == 40.0
    assert r.base_impot == pytest.approx(12_000, abs=1)
    assert r.base_prelevements_sociaux == pytest.approx(12_000, abs=1)
    assert r.abattement_pension == 0.0
    assert r.impot_revenu == pytest.approx(3_600, abs=1)


def test_le_taux_social_d_une_rente_a_titre_onereux_est_celui_du_patrimoine():
    recent = imposer_rente(
        rente_annuelle=30_000,
        origine="capital_prive",
        age_entree_en_jouissance=65,
        tmi_pct=30.0,
        annee_versement=2025,
    )
    ancien = imposer_rente(
        rente_annuelle=30_000,
        origine="capital_prive",
        age_entree_en_jouissance=65,
        tmi_pct=30.0,
        annee_versement=2024,
    )
    assert recent is not None and ancien is not None
    assert recent.taux_ps_pct == 18.6
    assert ancien.taux_ps_pct == 17.2


def test_la_rente_d_un_per_deduit_a_deux_assiettes():
    r = imposer_rente(
        rente_annuelle=30_000,
        origine="per_versements_deduits",
        age_entree_en_jouissance=65,
        tmi_pct=30.0,
        annee_versement=2025,
    )
    assert r is not None
    assert r.regime == "pension"
    assert r.abattement_pension == pytest.approx(3_000, abs=1)
    assert r.base_impot == pytest.approx(27_000, abs=1)
    assert r.base_prelevements_sociaux == pytest.approx(12_000, abs=1)
    assert r.base_impot != r.base_prelevements_sociaux


def test_un_per_deduit_laisse_moins_qu_un_capital_prive_a_rente_egale():
    onereux = imposer_rente(
        rente_annuelle=30_000,
        origine="capital_prive",
        age_entree_en_jouissance=65,
        tmi_pct=30.0,
        annee_versement=2025,
    )
    per = imposer_rente(
        rente_annuelle=30_000,
        origine="per_versements_deduits",
        age_entree_en_jouissance=65,
        tmi_pct=30.0,
        annee_versement=2025,
    )
    assert onereux is not None and per is not None
    assert per.rente_annuelle_nette < onereux.rente_annuelle_nette
    assert onereux.rente_mensuelle_nette - per.rente_mensuelle_nette > 200


def test_l_abattement_de_dix_pour_cent_respecte_son_plafond_et_son_plancher():
    grosse = imposer_rente(
        rente_annuelle=80_000,
        origine="per_versements_deduits",
        age_entree_en_jouissance=65,
        tmi_pct=41.0,
        annee_versement=2025,
    )
    petite = imposer_rente(
        rente_annuelle=3_000,
        origine="per_versements_deduits",
        age_entree_en_jouissance=65,
        tmi_pct=11.0,
        annee_versement=2025,
    )
    assert grosse is not None and petite is not None
    assert grosse.abattement_pension == pytest.approx(4_439, abs=1)
    assert petite.abattement_pension == pytest.approx(454, abs=1)


def test_l_abattement_des_revenus_2026_est_plafonne_a_1_000_euros():
    """Loi n° 2026-1330, art. 7 : 80 000 € de rente, 79 000 € imposés. Minimum : 464 €."""
    commun = dict(origine="per_versements_deduits", age_entree_en_jouissance=65, tmi_pct=30.0, annee_versement=2026)
    grosse = imposer_rente(rente_annuelle=80_000, **commun)
    assert (grosse.abattement_pension, grosse.impot_revenu) == (1_000.0, 23_700.0)
    assert imposer_rente(rente_annuelle=3_000, **commun).abattement_pension == 464.0


def test_l_abattement_ne_depasse_jamais_la_rente_elle_meme():
    r = imposer_rente(
        rente_annuelle=200,
        origine="per_versements_deduits",
        age_entree_en_jouissance=65,
        tmi_pct=11.0,
        annee_versement=2025,
    )
    assert r is not None
    assert r.abattement_pension == pytest.approx(200, abs=0.01)
    assert r.base_impot == pytest.approx(0.0, abs=0.01)


def test_un_millesime_sans_abattement_charge_refuse_le_regime_pension():
    assert millesimes_abattement_pension() == (2025, 2026)
    assert (
        imposer_rente(
            rente_annuelle=30_000,
            origine="capital_prive",
            age_entree_en_jouissance=65,
            tmi_pct=30.0,
            annee_versement=2024,
        )
        is not None
    )
    assert (
        imposer_rente(
            rente_annuelle=30_000,
            origine="per_versements_deduits",
            age_entree_en_jouissance=65,
            tmi_pct=30.0,
            annee_versement=2024,
        )
        is None
    )


def test_une_origine_inconnue_ou_une_entree_absente_refuse():
    commun = dict(
        rente_annuelle=30_000,
        age_entree_en_jouissance=65,
        tmi_pct=30.0,
        annee_versement=2025,
    )
    assert imposer_rente(**{**commun, "origine": "assurance_vie"}) is None
    assert imposer_rente(**{**commun, "origine": None}) is None
    assert imposer_rente(**{**commun, "origine": "capital_prive", "tmi_pct": None}) is None
    assert (
        imposer_rente(
            **{**commun, "origine": "capital_prive", "age_entree_en_jouissance": None}
        )
        is None
    )
    assert (
        imposer_rente(**{**commun, "origine": "capital_prive", "rente_annuelle": None})
        is None
    )


from calculateurs_charlie.fiscalite.rente_viagere import (
    PALIERS_RVTO,
    rente_par_conversion,
    simuler_rente_viagere,
)

_FOYER = dict(revenu_imposable=40_000, nombre_parts=2.0, situation="couple", annee_revenus=2024)


def test_la_rente_viagere_refait_l_impot_du_foyer_avec_et_sans_elle():
    r = simuler_rente_viagere(rente_annuelle=12_000, age_entree_en_jouissance=67, **_FOYER)
    assert r.fraction_imposable_pct == 40.0
    assert r.part_imposable == 4_800
    assert (r.impot_sans_rente, r.impot_avec_rente, r.impot_sur_rente) == (1_248, 2_015, 767)
    assert (r.taux_ps_pct, r.prelevements_sociaux) == (17.2, 826)
    assert (r.rente_annuelle_nette, r.rente_mensuelle_nette) == (10_407, 867)
    assert r.par_conversion is False


def test_la_decote_rend_l_impot_de_la_rente_plus_lourd_que_la_tranche_marginale():
    r = simuler_rente_viagere(rente_annuelle=12_000, age_entree_en_jouissance=67, **_FOYER)
    assert r.tmi_avec_rente_pct == 11.0
    assert r.impot_sur_rente > r.part_imposable * 11 / 100


def test_le_taux_social_des_revenus_2025_est_celui_du_patrimoine():
    r = simuler_rente_viagere(
        rente_annuelle=12_000, age_entree_en_jouissance=67, **{**_FOYER, "annee_revenus": 2025}
    )
    assert r.taux_ps_pct == 18.6
    assert r.prelevements_sociaux == 893


def test_la_refaction_outre_mer_passe_par_le_moteur_d_impot():
    metropole = simuler_rente_viagere(rente_annuelle=12_000, age_entree_en_jouissance=67, **_FOYER)
    martinique = simuler_rente_viagere(
        rente_annuelle=12_000, age_entree_en_jouissance=67,
        domicile="guadeloupe_martinique_reunion", **_FOYER,
    )
    assert martinique.domicile == "guadeloupe_martinique_reunion"
    assert martinique.refaction_avec_rente > 0
    assert martinique.impot_sur_rente < metropole.impot_sur_rente
    assert martinique.prelevements_sociaux == metropole.prelevements_sociaux


def test_la_part_imposable_suit_l_age_au_premier_versement():
    for age, fraction in ((45, 70.0), (50, 50.0), (60, 40.0), (69, 40.0), (70, 30.0)):
        r = simuler_rente_viagere(rente_annuelle=10_000, age_entree_en_jouissance=age, **_FOYER)
        assert r.fraction_imposable_pct == fraction, age
        assert r.part_imposable == 10_000 * fraction / 100
    assert [f for _, f in PALIERS_RVTO] == [70.0, 50.0, 40.0, 30.0]


def test_la_conversion_multiplie_le_capital_par_le_taux_saisi_et_rien_d_autre():
    assert rente_par_conversion(300_000, 4.0) == 12_000
    assert rente_par_conversion(300_000, None) is None
    assert rente_par_conversion(300_000, 0) is None
    assert rente_par_conversion(None, 4.0) is None
    saisie = simuler_rente_viagere(rente_annuelle=12_000, age_entree_en_jouissance=67, **_FOYER)
    convertie = simuler_rente_viagere(
        rente_annuelle=None, capital=300_000, taux_conversion_pct=4.0,
        age_entree_en_jouissance=67, **_FOYER,
    )
    assert convertie.par_conversion is True
    assert (convertie.capital_converti, convertie.taux_conversion_pct) == (300_000, 4.0)
    assert convertie.rente_annuelle_nette == saisie.rente_annuelle_nette


def test_la_rente_saisie_l_emporte_sur_la_conversion():
    r = simuler_rente_viagere(
        rente_annuelle=10_000, capital=300_000, taux_conversion_pct=4.0,
        age_entree_en_jouissance=67, **_FOYER,
    )
    assert r.rente_annuelle_brute == 10_000
    assert r.par_conversion is False and r.capital_converti is None


def test_une_entree_manquante_ou_un_millesime_non_charge_refuse():
    base = dict(rente_annuelle=12_000, age_entree_en_jouissance=67, **_FOYER)
    assert simuler_rente_viagere(**{**base, "rente_annuelle": None}) is None
    assert simuler_rente_viagere(**{**base, "rente_annuelle": 0}) is None
    assert simuler_rente_viagere(**{**base, "age_entree_en_jouissance": None}) is None
    assert simuler_rente_viagere(**{**base, "revenu_imposable": None}) is None
    assert simuler_rente_viagere(**{**base, "situation": None}) is None
    assert simuler_rente_viagere(**{**base, "annee_revenus": 2015}) is None


# BOI-RSA-PENS-30-20-20260521, § 70 : entre époux, l'âge de l'AÎNÉ à l'entrée en jouissance,
# pendant la vie des deux et après le décès de l'un ; pour un bénéficiaire successif autre que le
# conjoint, son âge au premier arrérage ; entre époux, cette seconde solution quand elle est plus
# favorable.

_REVERSIBLE = dict(rente_annuelle=10_000, age_entree_en_jouissance=66, **_FOYER)


def test_entre_epoux_l_age_de_l_aine_fixe_la_part_du_titulaire_et_du_survivant():
    r = simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=60, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=71,
    )
    assert (r.age_retenu, r.fraction_imposable_pct) == (71, 30.0)
    assert r.part_imposable == 3_000
    rv = r.reversion
    assert rv.rente_reversion_brute == 6_000
    assert (rv.fraction_reversion_pct, rv.regle_fraction_reversion) == (30.0, "aine")
    assert rv.part_imposable_reversion == 1_800
    assert rv.prelevements_sociaux_reversion == 310


def test_un_conjoint_plus_jeune_ne_change_pas_l_age_retenu():
    seule = simuler_rente_viagere(**_REVERSIBLE)
    r = simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=100, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=58,
    )
    assert r.age_retenu == 66 and r.fraction_imposable_pct == seule.fraction_imposable_pct


def test_la_seconde_solution_joue_entre_epoux_quand_elle_est_plus_favorable():
    r = simuler_rente_viagere(
        **{**_REVERSIBLE, "age_entree_en_jouissance": 62}, taux_reversion_pct=60,
        lien_reversataire="conjoint", age_conjoint_entree_en_jouissance=60,
        age_reversataire_a_la_reversion=74,
    )
    assert r.fraction_imposable_pct == 40.0
    assert (r.reversion.fraction_reversion_pct, r.reversion.regle_fraction_reversion) == (
        30.0, "nouveau_beneficiaire",
    )
    r = simuler_rente_viagere(
        **{**_REVERSIBLE, "age_entree_en_jouissance": 62}, taux_reversion_pct=60,
        lien_reversataire="conjoint", age_conjoint_entree_en_jouissance=45,
        age_reversataire_a_la_reversion=48,
    )
    assert (r.reversion.fraction_reversion_pct, r.reversion.regle_fraction_reversion) == (40.0, "aine")


def test_un_beneficiaire_autre_que_le_conjoint_prend_son_age_a_la_reversion():
    r = simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=100, lien_reversataire="ligne_directe",
        age_reversataire_a_la_reversion=45,
    )
    assert r.fraction_imposable_pct == 40.0 and r.age_retenu == 66
    assert r.reversion.fraction_reversion_pct == 70.0
    assert r.reversion.part_imposable_reversion == 7_000
    pacs = simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=100, lien_reversataire="partenaire_pacs",
        age_reversataire_a_la_reversion=72,
    )
    assert pacs.age_retenu == 66 and pacs.reversion.fraction_reversion_pct == 30.0


def test_les_droits_au_deces_suivent_le_lien():
    def droits(lien):
        r = simuler_rente_viagere(
            **_REVERSIBLE, taux_reversion_pct=60, lien_reversataire=lien,
            age_conjoint_entree_en_jouissance=60, age_reversataire_a_la_reversion=70,
        )
        return r.reversion.droits_au_deces, r.reversion.fondement_droits

    assert droits("conjoint") == ("exoneree", "art. 796-0 bis du CGI")
    assert droits("partenaire_pacs") == ("exoneree", "art. 796-0 bis du CGI")
    assert droits("ligne_directe") == ("exoneree", "art. 793, 1, 5° du CGI")
    assert droits("autre")[0] == "taxable"


def test_le_cout_de_la_reversion_est_l_ecart_entre_deux_rentes_de_l_assureur():
    r = simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=60, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=64, rente_sans_reversion=11_500,
    )
    assert (r.reversion.cout_annuel_reversion, r.reversion.cout_reversion_pct) == (1_500, 13.0)
    assert simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=60, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=64, rente_sans_reversion=9_000,
    ) is None


def test_le_beneficiaire_est_impose_seul_sur_une_part_quand_son_revenu_est_saisi():
    r = simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=60, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=71, revenu_imposable_reversataire=20_000,
    )
    rv = r.reversion
    from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

    seul = calculer_impot_revenu(
        revenu_imposable=20_000, nombre_parts=1.0, annee_revenus=2024, situation="celibataire"
    )
    avec = calculer_impot_revenu(
        revenu_imposable=21_800, nombre_parts=1.0, annee_revenus=2024, situation="celibataire"
    )
    assert (rv.impot_reversataire_sans, rv.impot_reversataire_avec) == (seul.impot_du, avec.impot_du)
    assert rv.reversion_nette_annuelle == 6_000 - rv.impot_sur_reversion - rv.prelevements_sociaux_reversion
    sans_revenu = simuler_rente_viagere(
        **_REVERSIBLE, taux_reversion_pct=60, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=71,
    )
    assert sans_revenu.reversion.impot_sur_reversion is None
    assert sans_revenu.reversion.reversion_nette_annuelle is None


def test_une_reversion_incomplete_ou_hors_bornes_refuse():
    base = dict(**_REVERSIBLE, taux_reversion_pct=60)
    assert simuler_rente_viagere(**base) is None
    assert simuler_rente_viagere(**base, lien_reversataire="conjoint") is None
    assert simuler_rente_viagere(**base, lien_reversataire="ligne_directe") is None
    assert simuler_rente_viagere(**base, lien_reversataire="cousin") is None
    assert simuler_rente_viagere(
        **{**base, "taux_reversion_pct": 120}, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=60,
    ) is None
    assert simuler_rente_viagere(**{**base, "taux_reversion_pct": 0}).reversion is None


def test_une_rente_a_titre_onereux_supporte_18_6_pour_cent():
    """Art. L136-6, I, b et L136-8 CSS ; LFSS pour 2026, art. 12."""
    for annee in (2025, 2026):
        imposee = imposer_rente(
            rente_annuelle=10_000,
            origine="capital_prive",
            age_entree_en_jouissance=70,
            tmi_pct=11.0,
            annee_versement=annee,
        )
        assert imposee is not None and imposee.taux_ps_pct == 18.6
        assert imposee.prelevements_sociaux == 558
    simulee = simuler_rente_viagere(
        rente_annuelle=10_000, age_entree_en_jouissance=70, **{**_FOYER, "annee_revenus": 2025}
    )
    assert simulee is not None and simulee.taux_ps_pct == 18.6
    assert simulee.prelevements_sociaux == 558


from calculateurs_charlie.fiscalite.rente_viagere import capital_par_conversion


@pytest.mark.parametrize("capital, taux", [(300_000, 4.0), (187_500, 3.2), (1_000, 5.75), (250_000, 4.5)])
def test_aller_retour_capital_rente_capital_au_meme_taux(capital, taux):
    rente = rente_par_conversion(capital, taux)
    assert capital_par_conversion(rente, taux) == pytest.approx(capital, abs=1e-6)


def test_le_capital_necessaire_refuse_une_entree_absente_ou_non_positive():
    assert capital_par_conversion(12_000, 4.0) == 300_000
    assert capital_par_conversion(None, 4.0) is None
    assert capital_par_conversion(12_000, None) is None
    assert capital_par_conversion(0, 4.0) is None
    assert capital_par_conversion(12_000, 0) is None


def test_la_rente_visee_rend_le_capital_et_la_meme_fiscalite_que_le_sens_direct():
    direct = simuler_rente_viagere(
        rente_annuelle=None, capital=300_000, taux_conversion_pct=4.0,
        age_entree_en_jouissance=67, **_FOYER,
    )
    inverse = simuler_rente_viagere(
        rente_annuelle=None, rente_visee=12_000, taux_conversion_pct=4.0,
        age_entree_en_jouissance=67, **_FOYER,
    )
    assert inverse.capital_necessaire is True and direct.capital_necessaire is False
    assert inverse.capital_converti == pytest.approx(300_000)
    assert inverse.rente_annuelle_brute == 12_000
    assert (inverse.impot_sur_rente, inverse.prelevements_sociaux, inverse.rente_annuelle_nette) == (
        direct.impot_sur_rente, direct.prelevements_sociaux, direct.rente_annuelle_nette,
    )


def test_la_rente_visee_avec_reversion_prend_le_taux_avec_reversion():
    r = simuler_rente_viagere(
        rente_annuelle=None, rente_visee=9_000, taux_conversion_pct=3.6,
        age_entree_en_jouissance=66, taux_reversion_pct=60, lien_reversataire="conjoint",
        age_conjoint_entree_en_jouissance=64, **_FOYER,
    )
    assert r.capital_converti == pytest.approx(250_000)
    assert r.reversion is not None and r.reversion.rente_reversion_brute == 5_400


def test_une_rente_saisie_ou_un_capital_saisi_l_emporte_sur_la_rente_visee():
    r = simuler_rente_viagere(
        rente_annuelle=None, capital=300_000, rente_visee=20_000, taux_conversion_pct=4.0,
        age_entree_en_jouissance=67, **_FOYER,
    )
    assert r.capital_necessaire is False and r.rente_annuelle_brute == 12_000
