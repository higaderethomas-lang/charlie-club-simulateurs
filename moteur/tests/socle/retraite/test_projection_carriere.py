from datetime import date

import pytest
from calculateurs_charlie.retraite.prelevements import taux_sur_pension
from calculateurs_charlie.retraite.projection_carriere import Periode, projeter, reconstituer

JOUR = date(2026, 10, 16)
TAUX = taux_sur_pension(rfr=None, nombre_parts=None, annee=2026, territoire="metropole")
FRANC = 6.55957


def _projeter(**kw):
    return projeter(jour=JOUR, annee_bareme=2026, taux=TAUX, age_envisage=(67, 0), **kw)


def _proche(valeur, attendu, tolerance_pct):
    return abs(valeur - attendu) <= attendu * tolerance_pct / 100


def test_carriere_salariee_a_67_ans():
    pr = _projeter(
        naissance=date(1974, 3, 15), evolution_pct=3.0, enfants=3,
        periodes=[Periode("salarie", date(1997, 9, 1), None, 240_000 / FRANC, 230_000)],
    )
    d = pr.depart_principal
    assert (d.date_depart, d.trimestres, d.surcote_trimestres, d.decote_trimestres) == (date(2041, 4, 1), 177, 5, 0)
    base = next(x for x in d.lignes if x.regime == "regime_general")
    assert _proche(base.brut_annuel / 12, 2_322, 1)
    assert base.coefficient == pytest.approx(1.0625)
    aa = next(x for x in d.lignes if x.regime == "agirc_arrco")
    assert aa.majoration_enfants_pct == pytest.approx(2.9, abs=0.1)
    assert _proche(aa.brut_annuel / 12, 6_981, 2)
    assert _proche(d.net_annuel / 12, 8_387, 2)
    assert pr.date_taux_plein == date(2040, 1, 1)
    assert [x.trimestres for x in pr.departs if x.age in ((65, 0), (66, 0))] == [169, 173]


def test_majoration_pour_enfants_et_surcote_parentale():
    pr = _projeter(
        naissance=date(1976, 6, 20), evolution_pct=1.5, enfants=2, mere=True,
        periodes=[Periode("salarie", date(1999, 9, 1), None, 190_000 / FRANC, 110_000)],
    )
    d = pr.depart_principal
    assert (d.trimestres, d.surcote_trimestres) == (194, 16)
    assert d.formule_base["annees_sam"] == 23  # mère de deux enfants (service-public F21552)
    assert d.formule_base["taux_pct"] == pytest.approx(60.0)
    assert _proche(d.base_brute / 12, 2_395, 1)
    assert _proche(d.net_annuel / 12, 4_777, 1)


def test_carriere_salariee_puis_liberale():
    pr = _projeter(
        naissance=date(1981, 7, 8), evolution_pct=1.5, enfants=1,
        periodes=[
            Periode("salarie", date(2006, 11, 1), date(2012, 1, 1), 24_000, 38_000),
            Periode("profession_liberale", date(2012, 1, 1), None, 90_000, 150_000, section="carmf"),
        ],
    )
    d = pr.depart_principal
    assert d.trimestres == 168 and d.taux_plein
    f = d.formule_base
    assert (f["annees_sam"], f["trimestres_regime"]) == (6, 22)
    rg = next(x for x in d.lignes if x.regime == "regime_general")
    assert _proche(rg.brut_annuel / 12, 183, 5)
    cnavpl = next(x for x in d.lignes if x.regime == "cnavpl")
    assert _proche(cnavpl.points, 20_379, 4)
    carmf = next(x for x in d.lignes if x.regime == "carmf")
    assert carmf.coefficient == pytest.approx(1.21)


def test_carriere_de_fonctionnaire_sedentaire():
    pr = _projeter(
        naissance=date(1983, 11, 11), evolution_pct=1.5, enfants=1, mere=True,
        naissances_enfants=(date(2015, 2, 14),),
        periodes=[Periode("fonctionnaire", date(2005, 9, 1), None, 22_000, 42_000, categorie="sedentaire")],
    )
    d = pr.depart_principal
    f = d.formule_fonction_publique
    assert f["traitement"] == pytest.approx(60_039, abs=5)
    assert (f["services"], f["trimestres_retenus"], f["surcote_trimestres"]) == (181, 172, 10)
    assert d.brut_annuel == pytest.approx(50_658, abs=5)
    assert round(d.net_annuel / 12) == 3_837
    assert d.trimestres == 182
    par_age = {x.age: round(x.brut_annuel / 12) for x in pr.departs}
    assert par_age[(65, 0)] == pytest.approx(3_733, abs=3) and par_age[(66, 0)] == pytest.approx(3_974, abs=3)


def test_surcote_trimestres_a_la_fois_apres_l_age_legal_et_au_dela_de_la_duree():
    """Art. L14 III CPCMR et L351-1-2 CSS : 11 trimestres d'activité après l'âge légal, dont 10
    au-delà de la durée requise.
    """
    pr = _projeter(
        naissance=date(1983, 11, 11), enfants=1, mere=True, naissances_enfants=(date(2015, 2, 14),),
        periodes=[Periode("fonctionnaire", date(2005, 9, 1), None, 22_000, 42_000)],
    )
    d = pr.depart_principal
    assert d.trimestres - d.trimestres_requis == 10
    assert d.surcote_trimestres == 10


def test_categorie_active_part_cinq_ans_plus_tot():
    pr = projeter(
        naissance=date(1980, 5, 2), jour=JOUR, annee_bareme=2026, taux=TAUX,
        periodes=[Periode("fonctionnaire", date(2002, 9, 1), None, None, 36_000, categorie="active")],
    )
    assert pr.date_age_legal == date(2039, 6, 1)
    a62 = next(x for x in pr.departs if x.age == (62, 0))
    assert a62.decote_trimestres == 0


def test_validation_des_trimestres_par_le_revenu():
    """Deux mois de salaire validant deux trimestres (art. R351-9) : une année entamée
    se compte au revenu, pas aux trimestres civils."""
    annees = reconstituer(
        [Periode("salarie", date(2006, 11, 1), date(2012, 1, 1), 24_000, 38_000)],
        depart=date(2048, 8, 1), jour=JOUR, bareme=2026,
    )
    assert annees[0].annee == 2006 and annees[0].trimestres == 2
    assert sum(a.trimestres for a in annees) == 22


def test_sans_revenu_aucune_projection():
    assert _projeter(naissance=date(1980, 1, 1), periodes=[Periode("salarie", date(2000, 1, 1))]) is None


# Décret n° 2004-569, art. 2, 3 et 5 ; délibération n° 5 de l'ERAFP du 16 décembre 2025.


def _rafp(depart):
    return next((x for x in depart.lignes if x.regime == "rafp"), None)


def _fonctionnaire_2020(primes):
    return _projeter(
        naissance=date(1980, 5, 2),
        periodes=[Periode("fonctionnaire", date(2020, 1, 1), None, None, 40_000, primes_annuelles=primes)],
    )


def test_rafp_comptee_sur_les_primes_declarees():
    d = _fonctionnaire_2020(4_000).depart_principal
    r = _rafp(d)
    assert r is not None and r.nature == "complementaire"
    attendu = 400 / 1.4596 * (27 + 5 / 12)
    assert r.points == pytest.approx(attendu, rel=0.01)
    assert (r.valeur_point, r.coefficient) == (0.05671, 1.22)
    assert r.brut_annuel == pytest.approx(r.points * 0.05671 * 1.22, abs=0.05)
    assert r.reversion_pct == 50.0
    assert d.complementaire_brute == pytest.approx(r.brut_annuel, abs=0.01)


def test_rafp_primes_bornees_a_20_pour_cent_du_traitement():
    plafond = _rafp(_fonctionnaire_2020(8_000).depart_principal)
    au_dela = _rafp(_fonctionnaire_2020(12_000).depart_principal)
    assert au_dela.points == pytest.approx(plafond.points, rel=1e-6)


def test_sans_primes_declarees_la_rafp_n_est_pas_inventee():
    pr = _fonctionnaire_2020(None)
    assert _rafp(pr.depart_principal) is None
    assert any("primes non déclarées" in h for h in pr.hypotheses)


def test_rafp_sous_5125_points_versee_en_capital():
    pr = _fonctionnaire_2020(500)
    assert _rafp(pr.depart_principal) is None
    assert any("capital" in h and "5 125" in h for h in pr.hypotheses)


def test_le_simulateur_passe_les_primes():
    from calculateurs_charlie.retraite.projection_carriere import projeter_simulateur

    v = {
        "statut": "fonctionnaire", "annee_debut_activite": 2020, "traitement_indiciaire_annuel": 40_000.0,
        "primes_annuelles": 4_000.0, "age_depart_envisage": 67,
    }
    pr = projeter_simulateur(v, naissance=date(1980, 5, 2), jour=JOUR)
    assert _rafp(pr.depart_principal) is not None
