import pytest

from calculateurs_charlie.boite_a_outils.amortissement import (
    ResultatAmortissement,
    calculer_amortissement,
    lecture_amortissement,
)


def test_la_mensualite_se_calcule_au_centime():
    r = calculer_amortissement(capital=150_000, taux_annuel_pct=1.5, duree_mois=60)
    assert isinstance(r, ResultatAmortissement)
    assert r.mensualite_hors_assurance == pytest.approx(2_596.48, abs=0.01)


def test_le_solde_tombe_a_zero_et_la_derniere_echeance_ajuste_l_arrondi():
    r = calculer_amortissement(capital=200_000, taux_annuel_pct=3.0, duree_mois=240)
    assert r is not None
    assert r.echeancier[-1].capital_restant == 0.0
    assert r.derniere_echeance != pytest.approx(r.mensualite_hors_assurance, abs=0.001)
    assert r.derniere_echeance == pytest.approx(r.mensualite_hors_assurance, abs=5.0)


def test_le_cout_d_interets_est_la_somme_des_lignes():
    r = calculer_amortissement(capital=250_000, taux_annuel_pct=3.4, duree_mois=300)
    assert r is not None
    assert sum(l.interets for l in r.echeancier) == pytest.approx(r.cout_interets, abs=0.5)
    assert sum(l.capital_amorti for l in r.echeancier) == pytest.approx(250_000, abs=0.5)


def test_l_assurance_sur_capital_restant_coute_moins_que_sur_capital_initial():
    commun = dict(capital=300_000, taux_annuel_pct=3.4, duree_mois=300, taux_assurance_pct=0.3)
    fixe = calculer_amortissement(**commun, mode_assurance="capital_initial")
    degressive = calculer_amortissement(**commun, mode_assurance="capital_restant")
    assert fixe is not None and degressive is not None
    assert degressive.cout_assurance < fixe.cout_assurance
    assert degressive.premiere_assurance == pytest.approx(fixe.premiere_assurance, abs=0.01)


def test_le_differe_partiel_n_amortit_rien_et_coute_plus_cher():
    sans = calculer_amortissement(capital=200_000, taux_annuel_pct=3.0, duree_mois=240)
    avec = calculer_amortissement(
        capital=200_000, taux_annuel_pct=3.0, duree_mois=240, differe_mois=12
    )
    assert sans is not None and avec is not None
    assert avec.echeancier[0].capital_amorti == pytest.approx(0.0, abs=0.01)
    assert avec.echeancier[0].capital_restant == pytest.approx(200_000, abs=0.01)
    assert avec.cout_interets > sans.cout_interets


def test_l_indemnite_retient_le_plus_faible_des_deux_plafonds():
    r = calculer_amortissement(
        capital=200_000,
        taux_annuel_pct=3.0,
        duree_mois=240,
        mois_anticipe=60,
        montant_anticipe=50_000,
    )
    assert r is not None and r.anticipe is not None
    a = r.anticipe
    assert a.indemnite == pytest.approx(min(a.plafond_capital, a.plafond_interets), abs=0.01)
    assert a.plafond_interets == pytest.approx(750.0, abs=1.0)
    assert a.indemnite == pytest.approx(750.0, abs=1.0)


def test_raccourcir_la_duree_economise_plus_que_baisser_l_echeance():
    commun = dict(
        capital=200_000,
        taux_annuel_pct=3.0,
        duree_mois=240,
        mois_anticipe=60,
        montant_anticipe=50_000,
    )
    duree = calculer_amortissement(**commun, mode_anticipe="raccourcir_duree")
    echeance = calculer_amortissement(**commun, mode_anticipe="baisser_echeance")
    assert duree is not None and duree.anticipe is not None
    assert echeance is not None and echeance.anticipe is not None
    assert duree.anticipe.economie_interets > echeance.anticipe.economie_interets
    assert duree.anticipe.mois_gagnes > 0
    assert echeance.anticipe.mois_gagnes == 0
    assert echeance.anticipe.nouvelle_mensualite < duree.anticipe.nouvelle_mensualite


def test_le_taeg_depasse_le_taux_nominal_des_qu_il_y_a_frais_ou_assurance():
    nu = calculer_amortissement(capital=200_000, taux_annuel_pct=3.0, duree_mois=240)
    charge = calculer_amortissement(
        capital=200_000,
        taux_annuel_pct=3.0,
        duree_mois=240,
        taux_assurance_pct=0.3,
        frais_dossier=1_000,
        frais_garantie=2_000,
    )
    assert nu is not None and charge is not None
    assert nu.taeg_pct is not None and charge.taeg_pct is not None
    assert nu.taeg_pct == pytest.approx(3.04, abs=0.02)
    assert charge.taeg_pct > nu.taeg_pct + 0.4


def test_le_taux_d_effort_se_juge_sur_l_echeance_la_plus_lourde():
    r = calculer_amortissement(
        capital=300_000,
        taux_annuel_pct=3.5,
        duree_mois=240,
        differe_mois=24,
        revenus_mensuels=4_000,
    )
    assert r is not None and r.taux_effort_pct is not None
    echeance_max = max(l.total_verse for l in r.echeancier) / 12.0
    assert r.taux_effort_pct == pytest.approx(echeance_max / 4_000 * 100.0, abs=1.0)
    assert r.premiere_echeance < echeance_max


def test_la_grille_de_sensibilite_encadre_le_taux_saisi():
    r = calculer_amortissement(capital=300_000, taux_annuel_pct=3.5, duree_mois=300)
    assert r is not None
    assert 3.5 in r.taux_sensibilite
    assert len(r.taux_sensibilite) == 5
    durees = [ligne[0] for ligne in r.sensibilite]
    assert 25.0 in durees
    ligne = next(l for l in r.sensibilite if l[0] == 25.0)
    assert list(ligne[1]) == sorted(ligne[1])


def test_une_entree_absente_ou_absurde_refuse():
    assert calculer_amortissement(capital=None, taux_annuel_pct=3.0, duree_mois=240) is None
    assert calculer_amortissement(capital=100_000, taux_annuel_pct=None, duree_mois=240) is None
    assert calculer_amortissement(capital=100_000, taux_annuel_pct=3.0, duree_mois=0) is None
    assert calculer_amortissement(capital=-1, taux_annuel_pct=3.0, duree_mois=240) is None
    assert (
        calculer_amortissement(
            capital=100_000, taux_annuel_pct=3.0, duree_mois=240, mode_assurance="inconnu"
        )
        is None
    )


def test_un_remboursement_anticipe_hors_du_pret_ne_se_pose_pas():
    r = calculer_amortissement(
        capital=100_000,
        taux_annuel_pct=3.0,
        duree_mois=120,
        mois_anticipe=200,
        montant_anticipe=10_000,
    )
    assert r is not None
    assert r.anticipe is None


def test_la_lecture_ne_contient_que_des_nombres_du_calcul():
    r = calculer_amortissement(
        capital=300_000,
        taux_annuel_pct=3.4,
        duree_mois=300,
        taux_assurance_pct=0.3,
        frais_dossier=1_200,
        revenus_mensuels=5_000,
        mois_anticipe=60,
        montant_anticipe=30_000,
    )
    assert r is not None
    texte = " ".join(lecture_amortissement(r))
    assert "TAEG" in texte
    assert "indemnité" in texte
    assert "HCSF" in texte
    for interdit in ("\u2014", "\u2013", "\u00b7"):
        assert interdit not in texte


def test_la_tolerance_de_differe_porte_le_repere_hcsf_a_27_ans():
    conforme = calculer_amortissement(
        capital=300_000,
        taux_annuel_pct=3.5,
        duree_mois=300,
        differe_mois=24,
        revenus_mensuels=8_000,
    )
    assert conforme is not None
    assert conforme.taux_effort_pct is not None and conforme.taux_effort_pct < 35.0
    assert conforme.depasse_hcsf is False

    sans_differe = calculer_amortissement(
        capital=300_000,
        taux_annuel_pct=3.5,
        duree_mois=312,
        revenus_mensuels=8_000,
    )
    assert sans_differe is not None
    assert sans_differe.depasse_hcsf is True

    trop_long = calculer_amortissement(
        capital=300_000,
        taux_annuel_pct=3.5,
        duree_mois=300,
        differe_mois=36,
        revenus_mensuels=8_000,
    )
    assert trop_long is not None
    assert trop_long.depasse_hcsf is True

    effort = calculer_amortissement(
        capital=400_000,
        taux_annuel_pct=4.0,
        duree_mois=300,
        differe_mois=24,
        revenus_mensuels=4_000,
    )
    assert effort is not None
    assert effort.taux_effort_pct is not None and effort.taux_effort_pct > 35.0
    assert effort.depasse_hcsf is True


def test_l_avertissement_hcsf_nomme_le_repere_qui_s_applique():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_amortissement

    avec_differe = calculer_amortissement(
        capital=400_000,
        taux_annuel_pct=4.0,
        duree_mois=300,
        differe_mois=24,
        revenus_mensuels=4_000,
    )
    sans_differe = calculer_amortissement(
        capital=400_000,
        taux_annuel_pct=4.0,
        duree_mois=300,
        revenus_mensuels=4_000,
    )
    assert avec_differe is not None and sans_differe is not None
    texte_differe = " ".join(presenter_amortissement(avec_differe).avertissements)
    texte_sans = " ".join(presenter_amortissement(sans_differe).avertissements)
    assert "27 ans avec différé" in texte_differe
    assert "27 ans" not in texte_sans
    assert "25 ans" in texte_sans
