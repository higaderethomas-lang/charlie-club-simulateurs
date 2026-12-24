import pytest

from calculateurs_charlie.fiscalite.hauts_revenus import calculer_cdhr, calculer_cehr


def test_la_cehr_est_un_bareme_par_tranches():
    r = calculer_cehr(
        revenu_de_reference=600_000, situation="celibataire", annee_revenus=2025
    )
    assert r is not None
    attendu = 250_000 * 0.03 + 100_000 * 0.04
    assert r.montant == pytest.approx(attendu, abs=0.01)
    assert r.taux_moyen_pct < 2.0


def test_les_seuils_du_couple_sont_le_double():
    seul = calculer_cehr(
        revenu_de_reference=600_000, situation="celibataire", annee_revenus=2025
    )
    couple = calculer_cehr(
        revenu_de_reference=600_000, situation="couple", annee_revenus=2025
    )
    assert seul is not None and couple is not None
    assert couple.montant == pytest.approx(100_000 * 0.03, abs=0.01)
    assert couple.montant < seul.montant


def test_sous_le_seuil_la_cehr_est_nulle_et_c_est_une_reponse():
    r = calculer_cehr(
        revenu_de_reference=250_000, situation="celibataire", annee_revenus=2025
    )
    assert r is not None
    assert r.montant == 0.0


def test_la_cdhr_ne_se_declenche_pas_quand_l_impot_atteint_deja_vingt_pour_cent():
    r = calculer_cdhr(
        revenu_de_reference=1_000_000,
        situation="celibataire",
        impot_revenu=400_000,
        cehr=0.0,
        annee_revenus=2025,
    )
    assert r is not None
    assert r.montant == 0.0
    assert r.declenchee is False


def test_la_cdhr_rattrape_exactement_l_ecart_au_plancher():
    r = calculer_cdhr(
        revenu_de_reference=1_000_000,
        situation="celibataire",
        impot_revenu=128_000,
        cehr=20_000,
        annee_revenus=2025,
    )
    assert r is not None
    assert r.plancher_retenu == pytest.approx(200_000, abs=0.01)
    assert r.montant == pytest.approx(200_000 - 128_000 - 20_000, abs=0.01)


def test_la_decote_rend_la_contribution_continue_au_seuil():
    juste_au_dessus = calculer_cdhr(
        revenu_de_reference=250_100,
        situation="celibataire",
        impot_revenu=0.0,
        cehr=0.0,
        annee_revenus=2025,
    )
    assert juste_au_dessus is not None
    assert juste_au_dessus.montant == pytest.approx(82.5, abs=0.5)

    a_la_borne = calculer_cdhr(
        revenu_de_reference=330_000,
        situation="celibataire",
        impot_revenu=0.0,
        cehr=0.0,
        annee_revenus=2025,
    )
    assert a_la_borne is not None
    assert a_la_borne.decote == pytest.approx(0.0, abs=0.01)
    assert a_la_borne.plancher_retenu == pytest.approx(66_000, abs=0.01)

    au_dela = calculer_cdhr(
        revenu_de_reference=330_100,
        situation="celibataire",
        impot_revenu=0.0,
        cehr=0.0,
        annee_revenus=2025,
    )
    assert au_dela is not None
    assert au_dela.decote == 0.0
    assert au_dela.montant - a_la_borne.montant == pytest.approx(20.0, abs=0.5)


def test_les_prelevements_sociaux_ne_s_imputent_pas_sur_le_plancher():
    r = calculer_cdhr(
        revenu_de_reference=1_000_000,
        situation="celibataire",
        impot_revenu=128_000,
        cehr=20_000,
        annee_revenus=2025,
    )
    assert r is not None
    assert r.impots_imputes == pytest.approx(148_000, abs=0.01)
    assert r.montant > 0


def test_les_majorations_forfaitaires_reduisent_la_contribution():
    sans = calculer_cdhr(
        revenu_de_reference=1_000_000,
        situation="couple",
        impot_revenu=128_000,
        cehr=0.0,
        annee_revenus=2025,
    )
    avec = calculer_cdhr(
        revenu_de_reference=1_000_000,
        situation="couple",
        impot_revenu=128_000,
        cehr=0.0,
        personnes_a_charge=2,
        annee_revenus=2025,
    )
    assert sans is not None and avec is not None
    assert sans.majorations == pytest.approx(12_500, abs=0.01)
    assert avec.majorations == pytest.approx(15_500, abs=0.01)
    assert sans.montant - avec.montant == pytest.approx(3_000, abs=0.01)


def test_une_entree_absente_ou_absurde_refuse():
    assert calculer_cehr(revenu_de_reference=None, situation="couple", annee_revenus=2025) is None
    assert (
        calculer_cehr(revenu_de_reference=1.0, situation="seul", annee_revenus=2025)
        is None
    )
    assert (
        calculer_cdhr(
            revenu_de_reference=1_000_000,
            situation="couple",
            impot_revenu=None,
            cehr=0.0,
            annee_revenus=2025,
        )
        is None
    )
    assert (
        calculer_cdhr(
            revenu_de_reference=1_000_000,
            situation="couple",
            impot_revenu=0.0,
            cehr=0.0,
            personnes_a_charge=-1,
            annee_revenus=2025,
        )
        is None
    )
