"""Les régimes à points et les prélèvements sur pension, contre les chiffres officiels.

Sources : service-public F15396 (points Agirc-Arrco acquis sur 75 500 € en 2026) ; CNAVPL, «
Comprendre sa retraite » (points sur 20 000 € et 80 000 € de revenus 2025) ; fiche pratique CIPAV
2026 (12 000 points de base x 0,6599 €) ; circulaire Cnav n° 2026-07 (RCI, 7 trimestres manquants
: 7 % d'abattement) ; instruction DSS du 11 décembre 2025 (seuils de CSG 2026, métropole et
outre-mer).
"""

from datetime import date

import pytest

from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.complementaires import (
    coefficient_anticipation_agirc_arrco,
    pension_en_points,
    points_agirc_arrco_par_an,
    points_cnavpl_par_an,
    valeur_point,
)
from calculateurs_charlie.retraite.prelevements import taux_sur_pension


def test_les_points_agirc_arrco_d_une_annee_de_salaire():
    assert points_agirc_arrco_par_an(75_500, 2026) == pytest.approx(378.67, abs=0.01)
    assert points_agirc_arrco_par_an(None, 2026) is None
    assert points_agirc_arrco_par_an(75_500, 2019) is None


def test_la_valeur_du_point_agirc_arrco_au_jour_du_calcul():
    assert valeur_point(P.VALEURS_POINT["agirc_arrco"], date(2026, 10, 8)) == (date(2025, 11, 1), 1.4386)
    assert valeur_point(P.VALEURS_POINT["agirc_arrco"], date(2024, 6, 1)) == (date(2023, 11, 1), 1.4159)
    p = pension_en_points(regime="agirc_arrco", points_acquis=10_000, jour=date(2026, 10, 8))
    assert p.pension_annuelle_brute == 14_386.0


def test_la_minoration_agirc_arrco_d_un_depart_avant_le_taux_plein():
    assert coefficient_anticipation_agirc_arrco(0, 24) == 1.0
    assert coefficient_anticipation_agirc_arrco(8, 0) == 1.0
    assert coefficient_anticipation_agirc_arrco(7, 54) == 0.93
    assert coefficient_anticipation_agirc_arrco(12, 60) == 0.88
    assert coefficient_anticipation_agirc_arrco(20, 60) == 0.78
    assert coefficient_anticipation_agirc_arrco(15, 30) == 0.90


def test_la_majoration_agirc_arrco_ne_porte_que_sur_les_points_projetes():
    p = pension_en_points(
        regime="agirc_arrco", points_acquis=10_000, points_projetes=1_000,
        jour=date(2026, 10, 8), enfants=3,
    )
    assert p.majoration_enfants == pytest.approx(1_000 * 1.4386 * 0.10, abs=0.01)
    assert p.pension_annuelle_brute == pytest.approx(11_000 * 1.4386 + p.majoration_enfants, abs=0.01)


def test_les_points_cnavpl_des_exemples_de_la_caisse():
    assert points_cnavpl_par_an(20_000, 2025) == 238.6
    assert points_cnavpl_par_an(80_000, 2025) == 565.5
    p = pension_en_points(regime="cnavpl", points_acquis=12_000, jour=date(2026, 3, 1))
    assert p.pension_annuelle_brute == pytest.approx(7_918.80, abs=0.01)


def test_les_points_rci_minores_de_la_circulaire():
    """73 points RCI x 93 % = 67,89 ; 1,347 € le point au 1er janvier 2026."""
    p = pension_en_points(regime="rci", points_acquis=73, jour=date(2026, 3, 1), coefficient=0.93)
    assert p.pension_annuelle_brute == pytest.approx(73 * 0.93 * 1.347, abs=0.01)


def test_le_taux_de_csg_d_une_pension_selon_le_revenu_fiscal():
    def niveau(rfr, parts=1, territoire="metropole"):
        return taux_sur_pension(rfr=rfr, nombre_parts=parts, annee=2026, territoire=territoire).niveau

    assert niveau(13_048) == "exoneration"
    assert niveau(13_049) == "reduit"
    assert niveau(17_058) == "median"
    assert niveau(26_471) == "median"
    assert niveau(26_472) == "normal"
    assert niveau(15_000, territoire="guadeloupe_martinique_reunion") == "exoneration"
    assert niveau(15_000) == "reduit"


def test_les_taux_globaux_et_la_borne_basse_sans_revenu_fiscal():
    t = taux_sur_pension(rfr=None, nombre_parts=None, annee=2026)
    assert (t.niveau, t.rfr_connu) == ("normal", False)
    assert round(t.total_base_pct, 2) == 9.1
    assert round(t.total_complementaire_pct, 2) == 10.1
    m = taux_sur_pension(rfr=20_000, nombre_parts=1, annee=2026)
    assert round(m.total_base_pct, 2) == 7.4
    r = taux_sur_pension(rfr=15_000, nombre_parts=1, annee=2026)
    assert round(r.total_base_pct, 2) == 4.3
    assert taux_sur_pension(rfr=15_000, nombre_parts=1, annee=2019) is None
