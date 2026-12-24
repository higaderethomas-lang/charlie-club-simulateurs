import pytest

from calculateurs_charlie.fiscalite.cession_titres import (
    ABATTEMENT_FIXE_DIRIGEANT,
    ResultatCessionTitres,
    calculer_cession_titres,
    millesimes_cession,
)

_CAS = dict(
    prix_cession=3_500_000.0,
    prix_acquisition=0.0,
    titres_acquis_avant_2018=True,
    duree_detention_ans=10,
    revenu_imposable=120_000.0,
    nombre_parts=2.0,
    situation="couple",
    annee_cession=2025,
)


def test_la_base_au_bareme_est_la_plus_value_moins_l_abattement():
    r = calculer_cession_titres(**_CAS)
    assert isinstance(r, ResultatCessionTitres)
    assert r.bareme.taux_abattement_pct == 65.0
    assert r.bareme.abattement_duree == pytest.approx(2_275_000, abs=1)
    assert r.bareme.base_imposable == pytest.approx(1_225_000, abs=1)


def test_le_prelevement_forfaitaire_n_ouvre_aucun_abattement_de_duree():
    r = calculer_cession_titres(**_CAS)
    assert r is not None
    assert r.pfu.abattement_duree == 0.0
    assert r.pfu.base_imposable == pytest.approx(3_500_000, abs=1)


def test_les_titres_acquis_apres_2018_n_ouvrent_jamais_l_abattement():
    r = calculer_cession_titres(**{**_CAS, "titres_acquis_avant_2018": False, "duree_detention_ans": 12})
    assert r is not None
    assert r.bareme.taux_abattement_pct == 0.0
    assert r.bareme.base_imposable == pytest.approx(3_500_000, abs=1)
    assert any("01/01/2018" in a for a in r.avertissements)


def test_les_prelevements_sociaux_ignorent_tous_les_abattements():
    """Art. L136-6 CSS : ni durée, ni abattement fixe ne réduisent l'assiette."""
    r = calculer_cession_titres(**_CAS)
    assert r is not None
    assert r.assiette_ps == pytest.approx(3_500_000, abs=1)
    attendu = 3_500_000 * r.taux_ps_pct / 100.0
    assert r.pfu.prelevements_sociaux == pytest.approx(attendu, abs=1)
    assert r.bareme.prelevements_sociaux == r.pfu.prelevements_sociaux


def test_un_abattement_fixe_qui_annule_l_impot_laisse_les_prelevements_entiers():
    """Exemple du BOFiP : 450 000 abattus en entier, prélèvements sur 450 000."""
    r = calculer_cession_titres(
        prix_cession=450_000.0,
        prix_acquisition=0.0,
        dirigeant_retraite=True,
        revenu_imposable=40_000.0,
        nombre_parts=1.0,
        situation="celibataire",
        annee_cession=2025,
    )
    assert r is not None
    assert r.pfu.base_imposable == 0.0
    assert r.pfu.impot_revenu == 0.0
    assert r.assiette_ps == pytest.approx(450_000, abs=1)
    assert r.pfu.prelevements_sociaux > 80_000


def test_le_taux_des_plus_values_mobilieres_est_celui_du_patrimoine():
    """18,6 % dès les revenus 2025 (art. 12 LFSS 2026)."""
    r = calculer_cession_titres(**_CAS)
    assert r is not None
    assert r.taux_ps_pct == 18.6
    ancien = calculer_cession_titres(**{**_CAS, "annee_cession": 2024})
    assert ancien is not None
    assert ancien.taux_ps_pct == 17.2


def test_les_moins_values_s_imputent_avant_l_abattement():
    sans = calculer_cession_titres(**_CAS)
    avec = calculer_cession_titres(**{**_CAS, "moins_values_imputables": 500_000.0})
    assert sans is not None and avec is not None
    assert avec.gain_net == pytest.approx(3_000_000, abs=1)
    assert avec.bareme.abattement_duree == pytest.approx(1_950_000, abs=1)
    assert avec.bareme.base_imposable == pytest.approx(1_050_000, abs=1)
    assert avec.assiette_ps == pytest.approx(3_000_000, abs=1)


def test_l_abattement_fixe_et_l_abattement_de_duree_ne_se_cumulent_pas():
    r = calculer_cession_titres(**{**_CAS, "dirigeant_retraite": True})
    assert r is not None
    assert r.abattement_fixe_retenu is False
    assert r.bareme.abattement_fixe == 0.0
    assert r.bareme.abattement_duree > 0
    assert any("ne se cumulent pas" in a for a in r.avertissements)

    petit = calculer_cession_titres(
        prix_cession=300_000.0,
        prix_acquisition=100_000.0,
        dirigeant_retraite=True,
        revenu_imposable=50_000.0,
        nombre_parts=1.0,
        situation="celibataire",
        annee_cession=2025,
    )
    assert petit is not None
    assert petit.abattement_fixe_retenu is True
    assert petit.bareme.abattement_fixe == pytest.approx(200_000, abs=1)


def test_l_exclusivite_des_abattements_ne_vaut_qu_a_l_option_bareme():
    commun = dict(
        prix_cession=1_000_000.0,
        prix_acquisition=0.0,
        revenu_imposable=60_000.0,
        nombre_parts=2.0,
        situation="couple",
        annee_cession=2025,
        dirigeant_retraite=True,
        titres_acquis_avant_2018=True,
    )
    long = calculer_cession_titres(**commun, duree_detention_ans=10)
    assert long is not None
    assert long.abattement_fixe_retenu is False
    assert long.bareme.abattement_fixe == 0.0
    assert long.bareme.abattement_duree == pytest.approx(650_000, abs=1)
    assert long.pfu.abattement_fixe == pytest.approx(500_000, abs=1)
    assert long.pfu.base_imposable == pytest.approx(500_000, abs=1)
    assert long.pfu.impot_revenu == pytest.approx(64_000, abs=1)
    assert long.option_conseillee == "pfu"

    court = calculer_cession_titres(**commun, duree_detention_ans=0)
    assert court is not None
    assert long.pfu.total_preleve == court.pfu.total_preleve


def test_l_abattement_fixe_deja_consomme_se_retranche_du_plafond():
    r = calculer_cession_titres(
        prix_cession=900_000.0,
        prix_acquisition=0.0,
        dirigeant_retraite=True,
        abattement_fixe_deja_consomme=300_000.0,
        revenu_imposable=50_000.0,
        nombre_parts=1.0,
        situation="celibataire",
        annee_cession=2025,
    )
    assert r is not None
    assert r.bareme.abattement_fixe == pytest.approx(
        ABATTEMENT_FIXE_DIRIGEANT - 300_000, abs=1
    )


def test_l_imposition_minimale_efface_l_ecart_entre_les_deux_options():
    """Le revenu fiscal de référence réintègre l'abattement de durée (brochure IR 2026, p. 335) :
    il est de 3 620 000 € dans les deux options. CEHR d'un couple : 3 % de 500 000 € et 4 % de
    2 620 000 €, soit 119 800 €. La CDHR porte ensuite chacune au même minimum de 20 %."""
    r = calculer_cession_titres(**_CAS)
    assert r is not None
    assert r.pfu.cehr == r.bareme.cehr == 119_800
    assert r.pfu.impot_revenu < r.bareme.impot_revenu
    assert r.pfu.cdhr > r.bareme.cdhr > 0
    assert r.pfu.total_preleve == pytest.approx(r.bareme.total_preleve, abs=2)
    assert r.option_conseillee == "indifferent"
    assert any("différentielle" in a for a in r.avertissements)


def test_l_abattement_fixe_du_dirigeant_ne_reduit_pas_la_cehr():
    """660 000 € de plus-value, abattement de 500 000 €, aucun autre revenu : la CEHR d'une
    personne seule est de 3 % de 250 000 € et 4 % de 160 000 €. La CDHR, elle, exclut
    l'abattement fixe : 20 % de 160 000 € ne dépassent pas l'impôt et la CEHR déjà dus."""
    r = calculer_cession_titres(
        prix_cession=660_000.0, prix_acquisition=0.0, dirigeant_retraite=True,
        revenu_imposable=0.0, nombre_parts=1.0, situation="celibataire", annee_cession=2025,
    )
    assert r is not None
    assert (r.pfu.impot_revenu, r.pfu.cehr, r.pfu.cdhr) == (20_480, 13_900, 0)


def test_une_plus_value_exceptionnelle_n_entre_que_pour_un_quart():
    ordinaire = calculer_cession_titres(**_CAS)
    exceptionnelle = calculer_cession_titres(
        **{**_CAS, "plus_value_exceptionnelle": True}
    )
    assert ordinaire is not None and exceptionnelle is not None
    assert exceptionnelle.pfu.cdhr < ordinaire.pfu.cdhr
    assert exceptionnelle.pfu.cehr == ordinaire.pfu.cehr


def test_la_csg_deductible_n_existe_qu_a_l_option_bareme():
    r = calculer_cession_titres(**_CAS)
    assert r is not None
    assert r.pfu.csg_deductible == 0.0
    assert r.bareme.csg_deductible == pytest.approx(3_500_000 * 0.068, abs=1)
    assert r.bareme.economie_csg_deductible > 0
    assert r.bareme.total_preleve == pytest.approx(
        r.bareme.impot_revenu
        + r.bareme.cehr
        + r.bareme.cdhr
        + r.bareme.prelevements_sociaux,
        abs=2,
    )


def test_la_plus_value_nette_et_le_produit_encaisse_ne_sont_pas_le_meme_chiffre():
    r = calculer_cession_titres(
        **{**_CAS, "prix_acquisition": 1_000_000.0, "frais_cession": 50_000.0}
    )
    assert r is not None
    assert r.plus_value_brute == pytest.approx(2_450_000, abs=1)
    assert r.bareme.produit_net_de_cession == pytest.approx(
        3_500_000 - 50_000 - r.bareme.total_preleve, abs=2
    )
    assert r.bareme.plus_value_nette == pytest.approx(
        r.gain_net - r.bareme.total_preleve, abs=2
    )
    ecart = r.bareme.produit_net_de_cession - r.bareme.plus_value_nette
    assert ecart == pytest.approx(1_000_000, abs=2)

    sans_prix = calculer_cession_titres(**_CAS)
    assert sans_prix is not None
    assert sans_prix.bareme.produit_net_de_cession == pytest.approx(
        sans_prix.bareme.plus_value_nette, abs=1
    )


def test_les_droits_d_enregistrement_suivent_la_nature_des_titres():
    parts = calculer_cession_titres(**{**_CAS, "parts_cedees": 500, "parts_totales": 500})
    actions = calculer_cession_titres(**{**_CAS, "nature_titres": "actions"})
    spi = calculer_cession_titres(
        **{**_CAS, "nature_titres": "preponderance_immobiliere"}
    )
    assert parts is not None and actions is not None and spi is not None
    assert parts.taux_droits_pct == 3.0
    assert parts.droits_enregistrement == pytest.approx((3_500_000 - 23_000) * 0.03, abs=1)
    assert actions.taux_droits_pct == 0.1
    assert actions.abattement_droits == 0.0
    assert spi.taux_droits_pct == 5.0
    assert spi.abattement_droits == 0.0


def test_l_abattement_des_droits_est_au_prorata_des_parts_cedees():
    """Exemple du BOFiP : 200 parts sur 500 n'ouvrent que 9 200 EUR."""
    r = calculer_cession_titres(
        prix_cession=60_000.0,
        prix_acquisition=10_000.0,
        revenu_imposable=50_000.0,
        nombre_parts=1.0,
        situation="celibataire",
        annee_cession=2025,
        parts_cedees=200,
        parts_totales=500,
    )
    assert r is not None
    assert r.abattement_droits == pytest.approx(9_200, abs=1)
    assert r.droits_enregistrement == pytest.approx(1_524, abs=1)


def test_une_moins_value_ne_s_impose_pas_et_le_refus_le_dit():
    r = calculer_cession_titres(
        prix_cession=100_000.0,
        prix_acquisition=150_000.0,
        revenu_imposable=50_000.0,
        nombre_parts=1.0,
        situation="celibataire",
        annee_cession=2025,
    )
    assert r is None


def test_un_millesime_incomplet_refuse_plutot_que_d_extrapoler():
    connus = millesimes_cession()
    assert 2025 in connus
    assert 2022 not in connus
    assert calculer_cession_titres(**{**_CAS, "annee_cession": 2022}) is None


def test_une_entree_absente_ou_absurde_refuse():
    assert calculer_cession_titres(**{**_CAS, "prix_cession": None}) is None
    assert calculer_cession_titres(**{**_CAS, "situation": None}) is None
    assert calculer_cession_titres(**{**_CAS, "revenu_imposable": None}) is None
    assert calculer_cession_titres(**{**_CAS, "nature_titres": "inconnu"}) is None
    assert calculer_cession_titres(**{**_CAS, "frais_cession": -1.0}) is None


def test_la_nature_des_titres_sort_avec_le_taux_qu_elle_commande():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_cession_titres

    for nature, mot in (
        ("parts_sociales", "sur des parts sociales"),
        ("actions", "sur des actions"),
        ("preponderance_immobiliere", "sur des titres à prépondérance immobilière"),
    ):
        r = calculer_cession_titres(**_CAS, nature_titres=nature)
        assert r.nature_titres == nature
        texte = " ".join(presenter_cession_titres(r).lecture)
        if r.droits_enregistrement > 0:
            assert mot in texte, f"{nature} : la nature retenue doit se lire avec le taux"


def test_le_defaut_de_nature_reste_les_parts_sociales_et_se_dit():
    r = calculer_cession_titres(**_CAS)
    assert r.nature_titres == "parts_sociales"
    assert r.taux_droits_pct == 3.0
