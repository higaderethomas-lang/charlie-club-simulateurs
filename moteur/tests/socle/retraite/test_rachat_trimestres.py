"""Le rachat de trimestres : barème de la circulaire Cnav n° 2026-04 du 5 février 2026 (annexe)."""

from datetime import date

import pytest

from calculateurs_charlie.retraite.prelevements import taux_sur_pension
from calculateurs_charlie.retraite.projection_carriere import Periode
from calculateurs_charlie.retraite.rachat_trimestres import BAREME_2026, cout_par_trimestre, simuler_rachat

JOUR = date(2026, 10, 16)


@pytest.mark.parametrize("age, revenu, option, attendu, tranche", [
    (20, 30_000, "taux_seul", 1_055, 1),
    (40, 60_000, "taux_seul", 2_753, 3),
    (46, 40_000, "taux_seul", 40_000 * 0.0874, 2),
    (62, 60_000, "taux_duree", 6_684, 3),
    (66, 20_000, "taux_duree", 4_512, 1),
])
def test_le_cout_d_un_trimestre_suit_le_bareme_officiel(age, revenu, option, attendu, tranche):
    c = cout_par_trimestre(age=age, revenu_moyen=revenu, option=option, annee=2026)
    assert c.cout_par_trimestre == pytest.approx(attendu, abs=0.01) and c.tranche == tranche


def test_les_seuils_suivent_le_plafond_de_l_annee():
    c = cout_par_trimestre(age=30, revenu_moyen=36_045, option="taux_seul", annee=2026)
    assert (c.seuil_bas, c.seuil_haut, c.tranche) == (36_045, 48_060, 1)
    assert cout_par_trimestre(age=30, revenu_moyen=48_061, option="taux_seul", annee=2026).tranche == 3


def test_hors_bareme_rien_ne_se_chiffre():
    assert cout_par_trimestre(age=67, revenu_moyen=30_000, option="taux_seul", annee=2026) is None
    assert cout_par_trimestre(age=40, revenu_moyen=30_000, option="taux_seul", annee=2031) is None
    assert len(BAREME_2026) == 47


def test_le_rachat_reduit_la_decote_et_se_recupere():
    taux = taux_sur_pension(rfr=None, nombre_parts=None, annee=2026, territoire="metropole")
    kwargs = dict(
        periodes=[Periode("salarie", date(2005, 9, 1), None, 30_000, 60_000)],
        annee_bareme=2026, taux=taux, age_envisage=(64, 0),
    )
    seul = simuler_rachat(
        trimestres=8, option="taux_seul", revenu_moyen=60_000, jour=JOUR, naissance=date(1980, 5, 2),
        projection_kwargs=kwargs, revenu_imposable=80_000, nombre_parts=2, situation="couple", annee_revenus=2025,
    )
    duree = simuler_rachat(
        trimestres=8, option="taux_duree", revenu_moyen=60_000, jour=JOUR, naissance=date(1980, 5, 2),
        projection_kwargs=kwargs, revenu_imposable=80_000, nombre_parts=2, situation="couple", annee_revenus=2025,
    )
    assert seul.cout_total == 8 * 3_235 and duree.cout_total == 8 * 4_794
    assert seul.trimestres_avec == seul.trimestres_sans + 8
    assert seul.decote_avec < seul.decote_sans
    assert duree.gain_net_annuel > seul.gain_net_annuel > 0
    assert 0 < seul.economie_impot < seul.cout_total
    assert seul.annees_recuperation == pytest.approx(seul.cout_net / seul.gain_net_annuel, abs=0.1)
