from datetime import date

import pytest

from calculateurs_charlie.retraite.diagnostic import besoin_d_epargne, diagnostiquer
from calculateurs_charlie.boite_a_outils.presentation_retraite import presenter_diagnostic_retraite

JOUR = date(2026, 10, 8)
INTERDITS = (chr(0x2014), chr(0x2013), chr(0xB7))


def _salarie(**kw):
    base = dict(
        naissance=date(1966, 5, 10), jour=JOUR, statut="salarie", trimestres_acquis=150,
        annee_trimestres=2025, sam=38_000, revenu_brut_annuel=60_000, revenu_net_annuel=46_000,
        points_agirc_arrco=9_000, enfants=3, rfr=55_000, nombre_parts=2.5,
        domicile="guadeloupe_martinique_reunion", age_depart_envisage=64,
    )
    return diagnostiquer(**{**base, **kw})


def test_les_ages_de_depart_comparés_dans_l_ordre_du_calendrier():
    r = _salarie()
    libelles = [s.libelle for s in r.scenarios]
    assert libelles == ["Âge légal", "Départ envisagé", "Taux plein par la durée", "Taux plein automatique"]
    assert [s.date_depart for s in r.scenarios] == [
        date(2029, 9, 1), date(2030, 6, 1), date(2031, 7, 1), date(2033, 6, 1)
    ]
    assert r.scenario_principal.libelle == "Départ envisagé"
    assert [s.trimestres_tous_regimes for s in r.scenarios] == [164, 167, 172, 179]
    legal, envisage, plein, auto = r.scenarios
    assert legal.base.taux.taux_pct == 45.0
    assert envisage.base.taux.taux_pct == 46.875
    assert plein.base.taux.taux_plein and plein.trimestres_surcote == 0
    assert auto.trimestres_surcote == 7


def test_la_pension_au_taux_plein_se_recalcule_a_la_main():
    plein = _salarie().scenarios[2]
    assert plein.base_brute == pytest.approx(38_000 * 0.5 * 1.1, abs=0.01)
    par_an = (48_060 * 0.062 + (60_000 - 48_060) * 0.17) / 20.1877
    projetes = par_an * 22 / 4
    attendu = (9_000 + projetes) * 1.4386 + projetes * 1.4386 * 0.10
    assert plein.complementaire_brute == pytest.approx(attendu, abs=0.05)
    net = plein.base_brute * (1 - 0.091) + plein.complementaire_brute * (1 - 0.101)
    assert plein.net_annuel == pytest.approx(net, abs=0.05)
    assert plein.taux_remplacement_pct == pytest.approx(round(net / 46_000 * 100, 1))


def test_l_ecart_et_le_besoin_d_epargne_sans_rendement():
    r = _salarie()
    p = r.scenario_principal
    assert p.ecart_annuel == pytest.approx(46_000 - p.net_annuel, abs=0.01)
    b = r.besoin
    assert b.annees_a_couvrir == 26
    assert b.capital_au_depart == pytest.approx(p.ecart_annuel * 26, abs=0.05)
    assert b.mois_d_epargne == 44
    assert b.effort_mensuel == pytest.approx(b.capital_au_depart / 44, abs=0.05)


def test_le_besoin_d_epargne_avec_rendement():
    b = besoin_d_epargne(ecart_annuel=12_000, age_depart=(64, 0), age_horizon=90, rendement_pct=3, mois_d_epargne=120)
    r = 0.03
    capital = 12_000 * (1 - (1 + r) ** -26) / r * (1 + r)
    assert b.capital_au_depart == pytest.approx(capital, abs=0.01)
    i = 1.03 ** (1 / 12) - 1
    assert b.effort_mensuel == pytest.approx(capital / (((1 + i) ** 120 - 1) / i * (1 + i)), abs=0.01)
    assert besoin_d_epargne(ecart_annuel=-5, age_depart=(64, 0), age_horizon=90, rendement_pct=0, mois_d_epargne=10) is None


def test_la_reversion_indicative_et_son_plafond_de_ressources():
    r = _salarie()
    p = r.scenario_principal
    rv = r.reversion
    assert rv.base_annuelle == pytest.approx(p.base_brute / 1.1 * 0.54, abs=0.01)
    assert rv.complementaire_annuelle == pytest.approx(
        (p.complementaire_brute - p.complementaire.majoration_enfants) * 0.60, abs=0.01
    )
    r2 = _salarie(ressources_conjoint=20_000)
    assert r2.reversion.base_reduite_par_plafond
    assert r2.reversion.base_annuelle == pytest.approx(25_001.60 - 20_000, abs=0.01)


def test_ce_qui_manque_se_dit_et_rien_ne_s_invente():
    r = diagnostiquer(naissance=date(1970, 2, 14), jour=JOUR)
    assert r is not None
    s = r.scenario_principal
    assert s.base is None and s.brut_annuel is None and s.net_annuel is None
    assert r.besoin is None
    manques = " ".join(r.manques)
    for mot in ("trimestres acquis", "salaire annuel moyen", "points Agirc-Arrco", "revenu fiscal", "revenu d'activité"):
        assert mot in manques
    assert r.generation.age_legal == (64, 0)
    assert r.date_age_legal == date(2034, 3, 1)
    assert r.date_taux_plein_automatique == date(2037, 3, 1)


def test_sans_salaire_moyen_la_base_est_une_borne_vraie():
    r = _salarie(sam=None)
    s = r.scenario_principal
    assert s.base_brute is None and s.brut_annuel is None
    assert s.base_borne == pytest.approx(48_060 * 0.46875 * 167 / 172 * 1.1, abs=0.01)
    r = _salarie(sam=None, estimer_sam_par_revenu=True)
    assert r.sam_origine == "estime" and r.sam == 48_060


def test_un_depart_avant_l_age_legal_n_est_pas_chiffre_et_le_dit():
    r = _salarie(age_depart_envisage=60)
    assert all(s.libelle != "Départ envisagé" for s in r.scenarios)
    assert any("avant l'âge légal : non chiffré." in a for a in r.alertes)


def test_un_independant_et_un_liberal():
    r = diagnostiquer(
        naissance=date(1968, 9, 20), jour=JOUR, statut="independant", trimestres_acquis=130,
        sam=30_000, points_rci=4_000, rfr=30_000, nombre_parts=1,
    )
    s = r.scenarios[0]
    assert s.complementaire.regime == "rci" and s.complementaire.coefficient < 1
    assert s.complementaire_brute == pytest.approx(4_000 * 1.347 * s.complementaire.coefficient, abs=0.01)
    r = diagnostiquer(
        naissance=date(1968, 9, 20), jour=JOUR, statut="profession_liberale", trimestres_acquis=172,
        annee_trimestres=2025, points_cnavpl=10_000, revenu_brut_annuel=80_000,
    )
    s = r.scenarios[0]
    assert s.base_points is not None and s.base is None and s.taux_plein
    assert any("section" in n for n in r.non_couvert)


def test_hors_table_ou_naissance_future():
    assert diagnostiquer(naissance=date(1950, 1, 1), jour=JOUR) is None
    assert diagnostiquer(naissance=date(2030, 1, 1), jour=JOUR) is None
    assert diagnostiquer(naissance=date(1970, 1, 1), jour=JOUR, statut="fonctionnaire") is None


def test_la_presentation_dit_tout_et_sans_typographie_interdite():
    r = _salarie(trimestres_requis_releve=171, rendement_pct=2)
    p = presenter_diagnostic_retraite(r, jour_naissance_connu=False)
    kpis = {k.libelle: k.valeur for k in p.kpis}
    assert kpis["Départ retenu"].startswith("01/06/2030")
    assert "Pension nette par mois" in kpis and "Épargne mensuelle à constituer" in kpis
    lecture = " ".join(p.lecture)
    assert "62 ans" not in lecture
    assert "63 ans et 3 mois" in lecture and "172" in lecture
    assert "Le relevé indique 171 trimestres requis" in lecture
    assert "Guadeloupe, Martinique et La Réunion" in lecture
    assert p.tableau.titre == "Les âges de départ comparés" and len(p.tableau.lignes) == 4
    assert [t.titre for t in p.tableaux][1:] == [
        "Les paramètres de la génération",
        "La réversion au conjoint survivant, indicative (brut par an)",
    ]
    hypotheses = " ".join(p.hypotheses)
    assert "loi n° 2025-1403" in hypotheses and "né le 1er du mois" in hypotheses
    assert "ne constitue pas une prévision" in hypotheses
    assert len(p.graphiques) == 2
    textes = (*p.lecture, *p.hypotheses, *p.avertissements, *(k.libelle for k in p.kpis),
              *(k.valeur for k in p.kpis), p.tableau.titre,
              *(c for t in (p.tableau, *p.tableaux) for ligne in t.lignes for c in ligne))
    for texte in textes:
        for interdit in INTERDITS:
            assert interdit not in texte, texte


def test_la_presentation_d_un_diagnostic_vide_ne_casse_pas():
    r = diagnostiquer(naissance=date(1970, 2, 14), jour=JOUR)
    p = presenter_diagnostic_retraite(r)
    assert p.kpis[0].libelle == "Départ retenu"
    assert any(a.startswith("Il manque les trimestres acquis") for a in p.avertissements)


def test_au_dela_de_l_age_legal_aucun_depart_n_est_date_dans_le_passe():
    r = diagnostiquer(naissance=date(1961, 1, 10), jour=JOUR, trimestres_acquis=190,
                      annee_trimestres=2025, sam=45_000, points_agirc_arrco=10_000,
                      revenu_brut_annuel=60_000)
    assert all(s.date_depart >= date(2026, 11, 1) for s in r.scenarios)
    tot = r.scenarios[0]
    assert tot.libelle == "Départ au plus tôt" and tot.date_depart == date(2026, 11, 1)
    assert tot.trimestres_surcote == 14
    assert tot.base_brute == pytest.approx(22_500 * 1.175)
    assert r.scenarios[-1].trimestres_surcote == 19
    assert any("Surcote déjà acquise" in a for a in r.precisions)


def test_un_depart_envisage_deja_passe_se_chiffre_au_plus_tot():
    r = diagnostiquer(naissance=date(1961, 1, 10), jour=JOUR, trimestres_acquis=190,
                      annee_trimestres=2025, sam=45_000, age_depart_envisage=63)
    assert r.scenarios[r.principal].date_depart == date(2026, 11, 1)
    assert any("est passé" in a for a in r.alertes)


def test_sans_trimestres_la_base_a_sa_borne_vraie_et_le_tableau_la_montre():
    r = diagnostiquer(naissance=date(1970, 2, 14), jour=JOUR)
    s = next(x for x in r.scenarios if x.date_depart == date(2037, 3, 1))
    assert s.base is None and s.base_borne_sans_trimestres
    assert s.base_borne == pytest.approx(48_060 * 0.5 * (1 + 15 * 0.0125) * 1.1, abs=0.01)
    r2 = diagnostiquer(naissance=date(1970, 2, 14), jour=JOUR, enfants=1)
    s2 = next(x for x in r2.scenarios if x.date_depart == date(2037, 3, 1))
    assert s2.base_borne == pytest.approx(48_060 * 0.5 * (1 + 15 * 0.0125), abs=0.01)
    p = presenter_diagnostic_retraite(r)
    assert all(ligne[5].startswith("au plus") for ligne in p.tableau.lignes)
    kpis = {k.libelle: k.valeur for k in p.kpis}
    assert "Pension de base brute par mois, au plus" in kpis
    assert any("Sans les trimestres du relevé" in l for l in p.lecture)
    assert any("borne haute" in a for a in p.avertissements)


def test_le_depart_retenu_suit_la_date_dite_puis_le_releve_puis_l_age_legal():
    from calculateurs_charlie.retraite.diagnostic import depart_retenu, reperes_de_generation

    assert depart_retenu("2040-01-01", "2041-06-01", "1975-03-10") == date(2040, 1, 1)
    assert depart_retenu(None, "2041-06-01", "1975-03-10") == date(2041, 6, 1)
    legal = reperes_de_generation(date(1975, 3, 10))["date_age_legal"]
    assert depart_retenu(None, None, "1975-03-10") == date.fromisoformat(legal)
    assert depart_retenu(None, None, None) is None


def test_le_rachat_de_trimestres_ne_se_dit_pas_non_calcule():
    r = diagnostiquer(naissance=date(1970, 2, 14), jour=JOUR)
    phrases = [h for h in r.non_couvert if "rachat" in h.lower()]
    assert len(phrases) == 1
    assert "non calcul" not in phrases[0]
    assert "12 trimestres au plus" in phrases[0]
    assert "« Rachat de trimestres »" in phrases[0]
