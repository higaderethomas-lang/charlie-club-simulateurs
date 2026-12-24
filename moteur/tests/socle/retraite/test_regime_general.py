"""La pension de base du régime général contre les exemples OFFICIELS, recalculés.

Sources des cas : service-public.gouv.fr, fiche F21552 (vérifiée le 1er septembre 2026, assuré né
en 1964, 170 trimestres requis, revenu annuel moyen de 38 400 €) ; circulaire Cnav n° 2026-07 du 5
mars 2026 (âges et décote) ; circulaire Cnav n° 2026-01 (pension maximale) ; service-public,
actualité A15703 (minimum contributif).
"""

from datetime import date

import pytest
from calculateurs_charlie.retraite.bareme_sam import COEFFICIENTS_SALAIRES, PASS_ANNUEL
from calculateurs_charlie.retraite.dates import age_a, premier_depart
from calculateurs_charlie.retraite.regime_general import (
    calculer_pension,
    generation_de,
    salaire_annuel_moyen,
    taux_de_liquidation,
)


def _pension(**kw):
    defaut = dict(trimestres_requis=170, annee_bareme=2026, mois_avant_age_automatique=0)
    return calculer_pension(**{**defaut, **kw})


@pytest.mark.parametrize(
    ("tous", "regime", "mois_avant_67", "attendu"),
    [
        (170, 170, 24, 19_200.00),
        (170, 120, 24, 13_552.94),
        (158, 158, 0, 17_844.71),
        (158, 158, 24, 16_060.24),
        (158, 120, 24, 12_197.65),
    ],
)
def test_les_cinq_cas_de_service_public(tous, regime, mois_avant_67, attendu):
    p = _pension(
        sam=38_400, trimestres_tous_regimes=tous, trimestres_regime=regime,
        mois_avant_age_automatique=mois_avant_67,
    )
    assert p.pension_annuelle_brute == pytest.approx(attendu, abs=0.01)


def test_le_taux_a_65_ans_est_celui_du_moins_defavorable_des_deux_manques():
    t = taux_de_liquidation(trimestres_tous_regimes=158, trimestres_requis=170, mois_avant_age_automatique=24)
    assert (t.manque_duree, t.manque_age, t.trimestres_decote, t.taux_pct) == (12, 8, 8, 45.0)


def test_la_decote_de_la_circulaire_2026_07():
    """Né le 8 novembre 1961, départ au 1er avril 2024, 160 trimestres sur 169 : 9 manquent
    par la durée, 19 par l'âge (56 mois / 3 = 18,66, arrondi au supérieur) ; 44,375 %."""
    naissance = date(1961, 11, 8)
    gen = generation_de(naissance)
    assert gen.trimestres_requis == 169 and gen.age_legal == (62, 3)
    auto = premier_depart(naissance, 67)
    from calculateurs_charlie.retraite.dates import mois_entre

    mois = mois_entre(date(2024, 4, 1), auto)
    assert mois == 56
    t = taux_de_liquidation(trimestres_tous_regimes=160, trimestres_requis=169, mois_avant_age_automatique=mois)
    assert (t.manque_duree, t.manque_age, t.taux_pct) == (9, 19, 44.375)


@pytest.mark.parametrize(
    ("naissance", "depart", "requis"),
    [
        (date(1964, 5, 16), date(2027, 3, 1), 170),
        (date(1965, 2, 24), date(2027, 12, 1), 170),
        (date(1965, 7, 8), date(2028, 8, 1), 171),
    ],
)
def test_les_trois_exemples_de_la_suspension(naissance, depart, requis):
    gen = generation_de(naissance)
    assert premier_depart(naissance, *gen.age_legal) == depart
    assert gen.trimestres_requis == requis


def test_le_tableau_des_generations_apres_la_suspension():
    attendus = {
        date(1961, 8, 31): ((62, 0), 168),
        date(1961, 9, 1): ((62, 3), 169),
        date(1962, 6, 1): ((62, 6), 169),
        date(1963, 6, 1): ((62, 9), 170),
        date(1964, 6, 1): ((62, 9), 170),
        date(1965, 3, 31): ((62, 9), 170),
        date(1965, 4, 1): ((63, 0), 171),
        date(1966, 6, 1): ((63, 3), 172),
        date(1967, 6, 1): ((63, 6), 172),
        date(1968, 6, 1): ((63, 9), 172),
        date(1969, 1, 1): ((64, 0), 172),
        date(1990, 1, 1): ((64, 0), 172),
    }
    for naissance, (age, requis) in attendus.items():
        g = generation_de(naissance)
        assert (g.age_legal, g.trimestres_requis) == (age, requis), naissance
    assert generation_de(date(1950, 1, 1)) is None


def test_ne_le_premier_du_mois_part_le_jour_meme():
    assert premier_depart(date(1966, 3, 1), 63, 3) == date(2029, 6, 1)
    assert premier_depart(date(1966, 3, 2), 63, 3) == date(2029, 7, 1)
    assert premier_depart(date(1963, 5, 31), 62, 9) == date(2026, 3, 1)
    assert age_a(date(1966, 3, 2), date(2029, 7, 1)) == (63, 3)


def test_la_pension_maximale_est_la_moitie_du_pass():
    p = _pension(sam=None, trimestres_tous_regimes=172, trimestres_regime=172, trimestres_requis=172)
    assert p.pension_annuelle_brute is None
    assert p.pension_maximale == 24_030.0
    p = _pension(sam=80_000, trimestres_tous_regimes=172, trimestres_regime=172, trimestres_requis=172)
    assert p.pension_annuelle_brute == 24_030.0


def test_surcote_et_majoration_pour_trois_enfants():
    p = _pension(sam=40_000, trimestres_tous_regimes=178, trimestres_regime=178, trimestres_surcote=6, enfants=3)
    assert p.pension_annuelle_brute == pytest.approx(40_000 * 0.5 * 1.075 * 1.1, abs=0.01)


def test_le_minimum_contributif_de_service_public():
    p = _pension(
        sam=6_000, trimestres_tous_regimes=170, trimestres_regime=170,
        trimestres_cotises_regime=135, trimestres_cotises_tous_regimes=135,
    )
    assert p.minimum_contributif.applique and p.minimum_contributif.majore
    assert round(p.pension_annuelle_brute / 12, 2) == 873.54
    p = _pension(sam=6_000, trimestres_tous_regimes=140, trimestres_regime=140, trimestres_cotises_tous_regimes=100)
    assert not p.minimum_contributif.majore
    assert round(p.pension_annuelle_brute / 12, 2) == 622.83


def test_le_minimum_contributif_ne_joue_ni_sous_le_taux_plein_ni_au_dessus_du_plafond():
    p = _pension(sam=6_000, trimestres_tous_regimes=150, trimestres_regime=150, mois_avant_age_automatique=24)
    assert p.minimum_contributif is None
    p = _pension(
        sam=6_000, trimestres_tous_regimes=170, trimestres_regime=170,
        autres_pensions_annuelles=16_000,
    )
    assert p.minimum_contributif.applique is False
    assert p.pension_annuelle_brute == p.pension_calculee


def test_le_sam_plafonne_revalorise_et_garde_les_25_meilleures_annees():
    salaires = {annee: 30_000.0 for annee in range(1990, 2026)}
    salaires[2010] = 200_000.0
    r = salaire_annuel_moyen(salaires, annee_effet=2026)
    assert len(r.annees_retenues) == 25
    ligne_2010 = next(s for s in r.annees_retenues if s.annee == 2010)
    assert ligne_2010.plafonne == PASS_ANNUEL[2010]
    assert ligne_2010.revalorise == pytest.approx(PASS_ANNUEL[2010] * COEFFICIENTS_SALAIRES[2026][2010])
    attendu = sum(s.revalorise for s in r.annees_retenues) / 25
    assert r.sam == pytest.approx(attendu, abs=0.01)
    assert salaire_annuel_moyen(salaires, annee_effet=2031) is None


def test_les_coefficients_2026_sont_ceux_de_2025_fois_1_009():
    for annee, coef in COEFFICIENTS_SALAIRES[2025].items():
        assert COEFFICIENTS_SALAIRES[2026][annee] == pytest.approx(coef * 1.009, rel=2e-3), annee
    assert COEFFICIENTS_SALAIRES[2026][2025] == 1.009


def test_le_pass_du_bareme_retraite_est_celui_du_per():
    from calculateurs_charlie.fiscalite.per_deduction import PASS

    for annee, valeur in PASS.items():
        assert PASS_ANNUEL[annee] == valeur


def test_les_parents_comptent_24_ou_23_meilleures_annees():
    """Service-public F21552 : un enfant, 24 années ; deux et plus, 23 ; à partir de septembre 2026."""
    from datetime import date

    from calculateurs_charlie.retraite.parametres import annees_sam

    assert [annees_sam(date(2026, 9, 1), n) for n in (0, 1, 2, 5)] == [25, 24, 23, 23]
    assert annees_sam(date(2026, 8, 31), 2) == 25
