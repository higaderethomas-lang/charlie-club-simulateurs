import pytest

from calculateurs_charlie.boite_a_outils.credit import (
    ResultatCredit,
    calculer_credit,
    capacite_emprunt,
    lecture_credit,
)


def test_la_capacite_est_l_inverse_exact_de_la_mensualite():
    r = calculer_credit(
        capital=300_000, taux_annuel_pct=3.4, duree_mois=300, taux_assurance_pct=0.3
    )
    assert isinstance(r, ResultatCredit)
    capacite = capacite_emprunt(
        mensualite_totale=r.mensualite_totale,
        taux_annuel_pct=3.4,
        duree_mois=300,
        taux_assurance_pct=0.3,
    )
    assert capacite == pytest.approx(300_000, abs=5)


def test_l_amortissement_finit_a_zero_et_les_interets_bouclent():
    r = calculer_credit(capital=200_000, taux_annuel_pct=3.0, duree_mois=240)
    assert r is not None
    assert r.amortissement[-1].capital_restant == pytest.approx(0.0, abs=1)
    assert r.amortissement[-1].interets_verses_cumules == pytest.approx(
        r.cout_interets, abs=1
    )
    assert len(r.amortissement) == 20


def test_un_taux_nul_amortit_lineairement_sans_division_par_zero():
    r = calculer_credit(capital=120_000, taux_annuel_pct=0.0, duree_mois=120)
    assert r is not None
    assert r.mensualite_hors_assurance == pytest.approx(1_000.0)
    assert r.cout_interets == pytest.approx(0.0, abs=0.01)


def test_l_assurance_sur_capital_initial_est_constante():
    r = calculer_credit(
        capital=300_000, taux_annuel_pct=3.4, duree_mois=300, taux_assurance_pct=0.3
    )
    assert r is not None
    assert r.mensualite_assurance == pytest.approx(75.0)
    assert r.cout_assurance == pytest.approx(75.0 * 300)


def test_le_taux_d_effort_ne_s_invente_pas_sans_revenus():
    r = calculer_credit(capital=100_000, taux_annuel_pct=3.0, duree_mois=240)
    assert r is not None
    assert r.taux_effort_pct is None
    assert r.depasse_hcsf is None


def test_le_taux_d_effort_signale_hcsf_sans_bloquer():
    r = calculer_credit(
        capital=400_000,
        taux_annuel_pct=4.0,
        duree_mois=300,
        revenus_mensuels=4_000,
    )
    assert r is not None
    assert r.taux_effort_pct is not None
    assert r.taux_effort_pct > 35.0
    assert r.depasse_hcsf is True
    assert r.mensualite_totale > 0


def test_une_entree_absente_ou_absurde_refuse():
    assert calculer_credit(capital=None, taux_annuel_pct=3.0, duree_mois=240) is None
    assert calculer_credit(capital=100_000, taux_annuel_pct=None, duree_mois=240) is None
    assert calculer_credit(capital=100_000, taux_annuel_pct=3.0, duree_mois=None) is None
    assert calculer_credit(capital=-1, taux_annuel_pct=3.0, duree_mois=240) is None
    assert calculer_credit(capital=100_000, taux_annuel_pct=3.0, duree_mois=0) is None
    assert capacite_emprunt(mensualite_totale=None, taux_annuel_pct=3.0, duree_mois=240) is None


def test_la_lecture_ne_contient_que_des_nombres_du_calcul():
    r = calculer_credit(
        capital=300_000,
        taux_annuel_pct=3.4,
        duree_mois=300,
        taux_assurance_pct=0.3,
        revenus_mensuels=5_000,
    )
    assert r is not None
    lignes = lecture_credit(r)
    assert len(lignes) == 3
    texte = " ".join(lignes)
    assert "mensualité" in texte
    assert "HCSF" in texte
    assert "\u2014" not in texte and "\u2013" not in texte and "\u00b7" not in texte
