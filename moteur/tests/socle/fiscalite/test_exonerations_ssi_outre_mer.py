"""L'exonération d'un indépendant établi outre-mer (CSS, art. L756-4, L756-5, D756-4, D756-6),
refaite à la main.

2025 : PASS 47 100 EUR. Cotisations concernées, aux taux d'outre-mer : maladie-maternité 8,5 %,
indemnités journalières 0,5 %, retraite de base 17,87 % (0,72 % au-delà du PASS), allocations
familiales 3,1 %, CSG-CRDS 9,7 %, soit 39,67 % sur un revenu sous le PASS. Sur le PASS entier : 47
100 x 39,67 % = 18 684,57 EUR ; la moitié, 9 342,285 EUR, est l'exonération au plafond de la
quatrième année et suivantes.
"""
import pytest

from calculateurs_charlie.fiscalite.exonerations_ssi_outre_mer import (
    DEGRESSIVE,
    NULLE,
    PLEINE,
    calculer_exoneration_outre_mer,
)

_AU_PASS_2025 = 47_100 * 0.3967 / 2


def test_sous_le_pass_la_moitie_des_cotisations_concernees():
    e = calculer_exoneration_outre_mer(22_200, 2025)
    assert e.regime == PLEINE and e.taux_pct == 50.0
    assert e.maladie_maternite == pytest.approx(943.50)
    assert e.indemnites_journalieres == pytest.approx(55.50)
    assert e.retraite_base == pytest.approx(1_983.57, abs=0.01)
    assert e.allocations_familiales == pytest.approx(344.10)
    assert e.csg_crds == pytest.approx(1_076.70)
    assert e.csg_crds_non_deductible == pytest.approx(22_200 * 0.029 / 2)
    assert e.total == pytest.approx(22_200 * 0.3967 / 2, abs=0.01)
    assert e.retraite_complementaire == 0.0


def test_entre_le_pass_et_150_pour_cent_l_exoneration_s_arrete_au_pass():
    for revenu in (47_100, 59_200, 70_649):
        e = calculer_exoneration_outre_mer(revenu, 2025)
        assert e.regime == PLEINE
        assert e.total == pytest.approx(_AU_PASS_2025, abs=0.01)


def test_de_150_a_250_pour_cent_la_formule_du_decret():
    e = calculer_exoneration_outre_mer(88_800, 2025)
    assert e.regime == DEGRESSIVE
    assert e.total == pytest.approx(_AU_PASS_2025 * (117_750 - 88_800) / 47_100, abs=0.01)
    assert e.total == pytest.approx(5_742.23, abs=0.01)
    assert calculer_exoneration_outre_mer(70_650, 2025).total == pytest.approx(_AU_PASS_2025, abs=0.01)


def test_a_250_pour_cent_du_pass_plus_rien():
    for revenu in (117_750, 150_000):
        e = calculer_exoneration_outre_mer(revenu, 2025)
        assert e.regime == NULLE and e.total == 0.0


def test_la_troisieme_annee_soixante_quinze_pour_cent():
    e = calculer_exoneration_outre_mer(59_200, 2025, "troisieme_annee")
    assert e.taux_pct == 75.0
    assert e.total == pytest.approx(47_100 * 0.3967 * 0.75, abs=0.01)


def test_sans_revenu_les_retraites_sont_exonerees_et_les_minimales_abattues():
    e = calculer_exoneration_outre_mer(0, 2025)
    assert e.retraites_faibles_revenus
    assert e.retraite_base == pytest.approx(955.33, abs=0.01)
    assert e.indemnites_journalieres == pytest.approx(47_100 * 0.4 * 0.005 / 2)
    assert e.total == pytest.approx(955.33 + 47.10, abs=0.01)


def test_sous_13_pour_cent_du_pass_le_dispositif_le_plus_favorable():
    e = calculer_exoneration_outre_mer(5_000, 2025)
    assert not e.maladie_faibles_revenus
    assert e.total == pytest.approx(212.50 + 47.10 + 477.67 + 77.50 + 242.50, abs=0.02)


def test_2026_au_pass_de_48_060():
    e = calculer_exoneration_outre_mer(59_200, 2026)
    assert e.total == pytest.approx(48_060 * 0.3967 / 2, abs=0.01)
