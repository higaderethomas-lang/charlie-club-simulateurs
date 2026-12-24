import pytest

from calculateurs_charlie.boite_a_outils.rente import (
    AGE_CIBLE_DEFAUT,
    ResultatRente,
    calculer_rente,
    lecture_rente,
)


def test_le_capital_est_epuise_exactement_a_l_age_cible():
    r = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    assert isinstance(r, ResultatRente)
    assert r.duree_ans == 23
    assert r.projection[-1].age == 87
    assert r.projection[-1].capital_fin == 0.0
    assert r.total_percu > 500_000


def test_un_rendement_nul_rend_la_division_simple():
    r = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=0.0
    )
    assert r is not None
    assert r.rente_mensuelle == pytest.approx(500_000 / 23 / 12, abs=0.01)
    assert r.total_percu == pytest.approx(500_000, abs=1.0)


def test_l_indexation_part_plus_bas_et_finit_plus_haut():
    plate = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    indexee = calculer_rente(
        capital=500_000,
        age_depart=65,
        age_cible=88,
        taux_rendement_pct=3.0,
        indexation_pct=2.0,
    )
    assert plate is not None and indexee is not None
    assert indexee.rente_mensuelle < plate.rente_mensuelle
    assert indexee.derniere_rente_mensuelle > plate.rente_mensuelle
    assert indexee.projection[-1].capital_fin == 0.0


def test_le_mode_revenu_seul_preserve_le_capital_et_sert_moins():
    epuisement = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    revenu = calculer_rente(
        capital=500_000,
        age_depart=65,
        age_cible=88,
        taux_rendement_pct=3.0,
        mode="revenu_seul",
    )
    assert epuisement is not None and revenu is not None
    assert revenu.capital_transmis == 500_000
    assert epuisement.capital_transmis == 0.0
    assert revenu.rente_mensuelle < epuisement.rente_mensuelle
    assert revenu.taux_conversion_pct == pytest.approx(3.0, abs=0.01)


def test_le_taux_de_conversion_se_compare_a_un_devis_d_assureur():
    r = calculer_rente(
        capital=100_000, age_depart=65, age_cible=88, taux_rendement_pct=2.0
    )
    assert r is not None
    assert r.taux_conversion_pct == pytest.approx(
        r.rente_annuelle / 100_000 * 100.0, abs=0.01
    )
    assert r.taux_conversion_pct > 4.0


def test_un_age_cible_avant_l_age_de_depart_refuse():
    assert (
        calculer_rente(
            capital=500_000, age_depart=70, age_cible=65, taux_rendement_pct=3.0
        )
        is None
    )
    assert (
        calculer_rente(
            capital=500_000, age_depart=88, age_cible=88, taux_rendement_pct=3.0
        )
        is None
    )


def test_une_entree_absente_ou_absurde_refuse():
    assert calculer_rente(capital=None, age_depart=65, taux_rendement_pct=3.0) is None
    assert calculer_rente(capital=500_000, age_depart=None, taux_rendement_pct=3.0) is None
    assert calculer_rente(capital=500_000, age_depart=65, taux_rendement_pct=None) is None
    assert calculer_rente(capital=0, age_depart=65, taux_rendement_pct=3.0) is None
    assert (
        calculer_rente(
            capital=500_000, age_depart=65, taux_rendement_pct=3.0, mode="inconnu"
        )
        is None
    )


def test_l_age_cible_a_une_valeur_par_defaut():
    r = calculer_rente(capital=300_000, age_depart=62, taux_rendement_pct=2.5)
    assert r is not None
    assert r.age_cible == AGE_CIBLE_DEFAUT == 88
    assert r.duree_ans == 26


def test_la_lecture_nomme_la_viagere_sans_la_calculer():
    r = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    assert r is not None
    texte = " ".join(lecture_rente(r))
    assert "viagère" in texte
    assert "épuisé" in texte
    for interdit in ("\u2014", "\u2013", "\u00b7"):
        assert interdit not in texte


def test_la_probabilite_de_survie_dit_que_l_age_cible_n_est_pas_prudent():
    r = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    assert r is not None
    assert r.survie_hommes_pct == pytest.approx(40.8, abs=0.2)
    assert r.survie_femmes_pct == pytest.approx(58.4, abs=0.2)
    assert r.survie_femmes_pct > 50.0
    texte = " ".join(lecture_rente(r))
    assert "INSEE" in texte


def test_un_age_cible_plus_tardif_baisse_la_chance_d_y_survivre():
    court = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    long = calculer_rente(
        capital=500_000, age_depart=65, age_cible=95, taux_rendement_pct=3.0
    )
    assert court is not None and long is not None
    assert long.survie_femmes_pct < court.survie_femmes_pct
    assert long.rente_mensuelle < court.rente_mensuelle


def test_un_age_hors_table_insee_ne_s_interpole_pas():
    r = calculer_rente(
        capital=500_000, age_depart=66, age_cible=88, taux_rendement_pct=3.0
    )
    assert r is not None
    assert r.survie_hommes_pct is None
    assert r.survie_femmes_pct is None
    assert r.rente_mensuelle > 0


def test_la_fiscalite_reste_absente_tant_que_l_origine_n_est_pas_declaree():
    r = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    assert r is not None
    assert r.fiscalite is None
    partielle = calculer_rente(
        capital=500_000,
        age_depart=65,
        age_cible=88,
        taux_rendement_pct=3.0,
        origine_capital="capital_prive",
        tmi_pct=30.0,
    )
    assert partielle is not None
    assert partielle.fiscalite is None


def test_la_fiscalite_porte_sur_la_premiere_rente_et_l_age_de_depart():
    r = calculer_rente(
        capital=500_000,
        age_depart=65,
        age_cible=88,
        taux_rendement_pct=3.0,
        origine_capital="capital_prive",
        tmi_pct=30.0,
        annee_versement=2025,
    )
    assert r is not None and r.fiscalite is not None
    assert r.fiscalite.rente_annuelle_brute == pytest.approx(r.rente_annuelle, abs=1)
    assert r.fiscalite.age_entree_en_jouissance == 65
    assert r.fiscalite.fraction_imposable_pct == 40.0
    assert r.fiscalite.rente_mensuelle_nette < r.rente_mensuelle


def test_le_mode_revenu_seul_porte_aussi_son_volet_fiscal():
    r = calculer_rente(
        capital=500_000,
        age_depart=65,
        age_cible=88,
        taux_rendement_pct=3.0,
        mode="revenu_seul",
        origine_capital="capital_prive",
        tmi_pct=30.0,
        annee_versement=2025,
    )
    assert r is not None and r.fiscalite is not None
    assert r.fiscalite.rente_annuelle_brute == pytest.approx(15_000, abs=1)
    texte = " ".join(lecture_rente(r))
    assert "nets par mois" in texte


def test_la_tuile_de_survie_porte_sa_legende():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_rente

    r = calculer_rente(
        capital=500_000, age_depart=65, age_cible=88, taux_rendement_pct=3.0
    )
    assert r is not None
    tuile = next(
        k for k in presenter_rente(r).kpis if k.libelle.startswith("Chance d'atteindre")
    )
    assert "homme" in tuile.valeur and "femme" in tuile.valeur
    assert "40,8" in tuile.valeur and "58,4" in tuile.valeur


@pytest.mark.parametrize("annee", [2027, 2030])
def test_une_annee_apres_le_dernier_millesime_garde_sa_fiscalite(annee):
    from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements, taux_prelevements_sociaux

    r = calculer_rente(
        capital=200_000, age_depart=65, taux_rendement_pct=3, origine_capital="capital_prive",
        tmi_pct=30, annee_versement=annee,
    )
    assert r.fiscalite is not None, r.motif_sans_fiscalite
    dernier = max(millesimes_prelevements())
    assert r.fiscalite.taux_ps_pct == taux_prelevements_sociaux(dernier, "patrimoine")
