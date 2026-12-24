from datetime import date

import pytest

from calculateurs_charlie.retraite.complementaires import (
    coefficient_ircantec,
    coefficient_rafp,
    pension_ircantec,
    pension_rafp,
)
from calculateurs_charlie.retraite.diagnostic import diagnostiquer
from calculateurs_charlie.retraite.prelevements import taux_sur_pension
from calculateurs_charlie.retraite.projection_carriere import Periode, projeter

JOUR = date(2026, 10, 21)
INTERDITS = (chr(0x2014), chr(0x2013), chr(0xB7))


def _salarie(**kw):
    base = dict(
        naissance=date(1970, 3, 10), jour=JOUR, statut="salarie", trimestres_acquis=120,
        annee_trimestres=2025, sam=40_000, revenu_brut_annuel=55_000, revenu_net_annuel=43_000,
        points_agirc_arrco=8_000, enfants=2, rfr=60_000, nombre_parts=2.0,
        ages_entiers=True,
    )
    return diagnostiquer(**{**base, **kw})


def test_le_diagnostic_compare_les_departs_jusqu_a_69_ans():
    r = _salarie()
    ages = [s.age[0] for s in r.scenarios]
    assert ages[-2:] == [68, 69]
    assert [s.libelle for s in r.scenarios][-3:] == ["Taux plein automatique", "68 ans", "69 ans"]
    assert r.scenario_principal.libelle == "Taux plein automatique"


def test_chaque_annee_au_dela_du_taux_plein_ajoute_quatre_trimestres_de_surcote():
    r = _salarie(trimestres_acquis=140)
    auto, a68, a69 = r.scenarios[-3:]
    assert auto.trimestres_surcote > 0
    assert a68.trimestres_surcote == auto.trimestres_surcote + 4
    assert a69.trimestres_surcote == auto.trimestres_surcote + 8
    # 1,25 % de la base par trimestre (art. L351-1-2 CSS) : même salaire moyen, même taux.
    assert a69.base.surcote_pct == pytest.approx(1.25 * a69.trimestres_surcote)
    assert a69.base_brute / auto.base_brute == pytest.approx(
        (1 + a69.base.surcote_pct / 100) / (1 + auto.base.surcote_pct / 100), rel=1e-6
    )
    assert a69.net_annuel > a68.net_annuel > auto.net_annuel


def test_sans_ages_entiers_les_reperes_seuls():
    r = _salarie(ages_entiers=False)
    assert r.scenarios[-1].libelle == "Taux plein automatique"


def test_la_carriere_declaree_va_jusqu_a_69_ans_sauf_le_fonctionnaire():
    taux = taux_sur_pension(rfr=None, nombre_parts=None, annee=2026, territoire="metropole")
    commun = dict(naissance=date(1970, 3, 10), jour=JOUR, annee_bareme=2026, taux=taux)
    salarie = projeter(periodes=[Periode("salarie", date(1993, 9, 1), None, 20_000, 55_000)], age_max=69, **commun)
    assert [x.age[0] for x in salarie.departs][-2:] == [68, 69]
    assert salarie.departs[-1].surcote_trimestres > salarie.departs[-2].surcote_trimestres
    defaut = projeter(periodes=[Periode("salarie", date(1993, 9, 1), None, 20_000, 55_000)], **commun)
    assert max(x.age[0] for x in defaut.departs) == 67
    # Le fonctionnaire sédentaire s'arrête à sa limite d'âge de 67 ans (art. L556-1 CGFP).
    fp = projeter(
        periodes=[Periode("fonctionnaire", date(1995, 9, 1), None, 18_000, 36_000, categorie="sedentaire")],
        age_max=69, **commun,
    )
    assert max(x.age[0] for x in fp.departs) == 67


def test_le_coefficient_ircantec():
    assert coefficient_ircantec(
        taux_plein=False, trimestres_manquants=8, mois_avant_67=30,
        trimestres_au_dela_avant_67=0, trimestres_apres_67=0,
    ) == 0.92
    assert coefficient_ircantec(
        taux_plein=True, trimestres_manquants=0, mois_avant_67=0,
        trimestres_au_dela_avant_67=4, trimestres_apres_67=8,
    ) == pytest.approx(1 + 0.025 + 0.06)


def test_l_ircantec_et_la_rafp_a_la_main():
    i = pension_ircantec(points=2_000, jour=JOUR, coefficient=1.0, enfants=4)
    assert i.pension_annuelle_brute == pytest.approx(2_000 * 0.56053 * 1.15, abs=0.01)
    assert pension_ircantec(points=250, jour=JOUR, coefficient=1.0, enfants=0).en_capital
    r = pension_rafp(points=6_000, jour=JOUR, age_ans=67)
    assert r.pension_annuelle_brute == pytest.approx(6_000 * 0.05671 * 1.22, abs=0.01)
    assert pension_rafp(points=5_000, jour=JOUR, age_ans=67).pension_annuelle_brute is None
    assert (coefficient_rafp(60), coefficient_rafp(69), coefficient_rafp(80)) == (1.0, 1.33, 1.80)


def test_le_diagnostic_compte_l_ircantec_et_la_rafp_du_releve():
    sans = _salarie()
    avec = _salarie(points_ircantec=2_000, points_rafp=6_000)
    for s0, s1 in zip(sans.scenarios, avec.scenarios):
        attendu = s1.ircantec.pension_annuelle_brute + s1.rafp.pension_annuelle_brute
        assert s1.complementaire_brute - s0.complementaire_brute == pytest.approx(attendu, abs=0.02)
        assert s1.net_annuel - s0.net_annuel == pytest.approx(attendu * (1 - 0.101), abs=0.05)
    a69 = avec.scenarios[-1]
    assert a69.rafp.coefficient == 1.33
    assert a69.ircantec.coefficient > 1


def test_sans_points_agirc_arrco_l_ircantec_fait_une_borne_basse():
    r = _salarie(points_agirc_arrco=None, points_ircantec=2_000)
    p = r.scenario_principal
    assert p.complementaire_brute == pytest.approx(p.ircantec.pension_annuelle_brute, abs=0.01)
    assert p.complementaire_borne_basse


def test_sous_le_seuil_un_capital_dit_hors_de_la_pension():
    r = _salarie(points_rafp=3_000)
    p = r.scenario_principal
    assert p.rafp.en_capital and p.rafp.pension_annuelle_brute is None
    assert p.complementaire_brute == _salarie().scenario_principal.complementaire_brute
    phrase = next(x for x in r.precisions if x.startswith("RAFP"))
    assert "capital unique" in phrase and "5 125" in phrase
    assert not any(c in phrase for c in INTERDITS)
