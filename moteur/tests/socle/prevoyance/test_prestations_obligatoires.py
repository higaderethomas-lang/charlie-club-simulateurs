"""Les prestations obligatoires, chiffrées sur les montants officiels de 2026. Sources : ameli.fr,
service-public.gouv.fr, CNAVPL (guide 2026, partie 3), cavec.fr, BOI-BIC-CHG-40-50-40-20
(Madelin).
"""

from datetime import date

import pytest

from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.prevoyance.diagnostic import diagnostiquer
from calculateurs_charlie.prevoyance.independants import madelin
from calculateurs_charlie.prevoyance.obligatoire import ij_regime_general_brute

OCTOBRE = date(2026, 10, 8)
MARS = date(2026, 3, 15)


def _arret(r):
    return [(p.du_jour, p.au_jour, p.obligatoire_jour, p.employeur_jour) for p in r.arret.periodes]


def test_l_indemnite_maximale_d_un_salarie_suit_le_smic_du_jour():
    assert ij_regime_general_brute(200_000, MARS) == (41.95, True)
    assert ij_regime_general_brute(200_000, OCTOBRE) == (42.97, True)


def test_l_indemnite_est_la_moitie_du_salaire_journalier_de_base():
    assert ij_regime_general_brute(24_000, OCTOBRE) == (32.88, False)


def test_trois_jours_de_carence_puis_360_indemnites_nettes_de_csg_et_crds():
    r = diagnostiquer(statut="dirigeant_assimile", jour=OCTOBRE, revenu_brut_annuel=24_000, revenu_net_annuel=18_700)
    nette = round(32.88 * (1 - 0.067), 2)
    assert _arret(r) == [(1, 3, 0, 0), (4, 363, nette, 0), (364, 1095, 0, 0)]
    _, au, _, _ = _arret(r)[1]
    assert au - 4 + 1 == 360


@pytest.mark.parametrize(
    "anciennete,jours",
    [(1, 30), (5, 30), (6, 40), (10, 40), (11, 50), (16, 60), (21, 70), (26, 80), (31, 90), (40, 90)],
)
def test_le_maintien_de_salaire_suit_l_anciennete(anciennete, jours):
    assert P.MAINTIEN_EMPLOYEUR.durees_pour(anciennete) == (jours, jours)
    r = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_brut_annuel=36_000,
                      revenu_net_annuel=28_000, anciennete_ans=anciennete)
    employeur = [(p.du_jour, p.au_jour) for p in r.arret.periodes if p.employeur_jour]
    assert employeur[0] == (8, 7 + jours)
    assert employeur[-1][1] == 7 + 2 * jours


def test_sans_un_an_d_anciennete_aucun_maintien():
    r = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_brut_annuel=36_000,
                      revenu_net_annuel=28_000, anciennete_ans=0)
    assert not any(p.employeur_jour for p in r.arret.periodes)


def test_le_maintien_complete_l_indemnite_jusqu_a_90_pour_cent_du_net():
    r = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_brut_annuel=36_500,
                      revenu_net_annuel=29_200, anciennete_ans=3)
    p = next(x for x in r.arret.periodes if x.du_jour == 8)
    assert p.obligatoire_jour + p.employeur_jour == pytest.approx(29_200 / 365 * 0.9, abs=0.02)


def test_le_mandataire_social_n_a_pas_de_maintien_ni_d_indemnite_sans_remuneration():
    r = diagnostiquer(statut="dirigeant_assimile", jour=OCTOBRE)
    assert r.arret.periodes[0].obligatoire_jour == 0
    assert any("dividendes seuls" in m for m in r.manques)


def test_la_pension_d_invalidite_est_bornee_par_les_montants_d_avril_2026():
    haut = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_moyen_invalidite=90_000)
    assert haut.invalidite.obligatoire_brute_annuelle == round(2_002.50 * 12, 2)
    assert haut.invalidite.obligatoire_partielle_annuelle == 1_201.50 * 12
    bas = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_moyen_invalidite=5_000)
    assert bas.invalidite.obligatoire_brute_annuelle == round(338.31 * 12, 2)
    moyen = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_moyen_invalidite=30_000)
    assert moyen.invalidite.obligatoire_brute_annuelle == 15_000


def test_sans_revenu_fiscal_la_pension_nette_est_au_taux_normal():
    r = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_moyen_invalidite=30_000)
    assert r.invalidite.obligatoire_nette_annuelle == round(15_000 * (1 - 0.091), 2)


def test_le_capital_deces_du_regime_general_vaut_4009_euros():
    r = diagnostiquer(statut="salarie", jour=OCTOBRE)
    assert [(c.libelle, c.montant) for c in r.deces.capitaux] == [("Capital décès de la sécurité sociale", 4_009.0)]


def test_l_allocation_veuvage_va_au_conjoint_marie_de_moins_de_55_ans_deux_ans():
    commun = dict(statut="salarie", jour=OCTOBRE, revenu_net_annuel=40_000, revenu_brut_annuel=50_000,
                  revenu_net_conjoint=0, annee_naissance_conjoint=1986, enfants_a_charge=1,
                  age_plus_jeune_enfant=20)
    marie = diagnostiquer(situation_couple="marie", **commun)
    assert dict((x.libelle, x.montant) for x in marie.deces.rentes)["Allocation veuvage"] == round(719.58 * 12 * 2, 2)
    pacse = diagnostiquer(situation_couple="pacse", **commun)
    assert "Allocation veuvage" not in dict((x.libelle, x.montant) for x in pacse.deces.rentes)
    assert any("seul le mariage" in n for n in pacse.deces.notes)


def test_la_reversion_agirc_arrco_est_sans_age_avec_deux_enfants():
    r = diagnostiquer(statut="salarie", jour=OCTOBRE, revenu_net_annuel=40_000, revenu_brut_annuel=50_000,
                      situation_couple="marie", revenu_net_conjoint=30_000, annee_naissance_conjoint=1985,
                      enfants_a_charge=2, age_plus_jeune_enfant=15, points_retraite_complementaire=5_000)
    rentes = dict((x.libelle, x.montant) for x in r.deces.rentes)
    assert rentes["Réversion Agirc-Arrco"] == round(5_000 * 1.4386 * 0.6 * 10, 2)


def test_le_fonctionnaire_a_90_pour_cent_trois_mois_puis_50():
    r = diagnostiquer(statut="fonctionnaire", fonction_publique="etat", jour=OCTOBRE,
                      revenu_net_annuel=36_500, revenu_brut_annuel=10_000)
    assert _arret(r)[:3] == [(1, 1, 0, 0), (2, 90, 90.0, 0), (91, 360, 50.0, 0)]
    assert r.deces.capitaux_total == 16_036.0


def test_l_artisan_touche_au_plus_65_84_euros_par_jour():
    r = diagnostiquer(statut="independant", jour=OCTOBRE, revenu_brut_annuel=120_000)
    assert r.arret.periodes[1].obligatoire_jour == round(65.84 * (1 - 0.067), 2)
    assert (r.arret.periodes[1].du_jour, r.arret.periodes[1].au_jour) == (4, 363)


def test_sous_4582_euros_l_artisan_n_a_pas_d_indemnite():
    r = diagnostiquer(statut="independant", jour=OCTOBRE, revenu_brut_annuel=4_000)
    assert all(p.obligatoire_jour == 0 for p in r.arret.periodes)


def test_le_deces_d_un_artisan_verse_20_pour_cent_du_plafond_et_5_par_orphelin():
    r = diagnostiquer(statut="independant", jour=OCTOBRE, revenu_brut_annuel=40_000, enfants_a_charge=2)
    assert [c.montant for c in r.deces.capitaux] == [9_612.0, 4_806.0]


def test_l_invalidite_totale_d_un_artisan_a_son_minimum_de_747_euros():
    r = diagnostiquer(statut="independant", jour=OCTOBRE, revenu_brut_annuel=10_000)
    assert r.invalidite.obligatoire_brute_annuelle == round(747.0 * 12, 2)


def test_le_liberal_touche_au_plus_197_51_euros_du_4e_au_90e_jour():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="cipav", jour=OCTOBRE, revenu_brut_annuel=300_000)
    assert _arret(r)[1] == (4, 90, round(197.51 * (1 - 0.067), 2), 0)
    assert _arret(r)[2][2] == 0


def test_la_cavec_relaie_a_130_euros_du_91e_au_1095e_jour():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="cavec", jour=OCTOBRE, revenu_brut_annuel=60_000)
    assert (91, 1095, round(130 * (1 - 0.067), 2), 0) in _arret(r)
    assert r.deces.capitaux[0].montant == 193_900.0


def test_la_carpimko_verse_54_432_euros_au_conjoint_avec_enfants():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="carpimko", jour=OCTOBRE,
                      revenu_brut_annuel=40_000, enfants_a_charge=2, situation_couple="marie")
    assert r.deces.capitaux[0].montant == 54_432.0
    seul = diagnostiquer(statut="profession_liberale", caisse_liberale="carpimko", jour=OCTOBRE,
                         revenu_brut_annuel=40_000, enfants_a_charge=2)
    assert seul.deces.capitaux[0].montant == 18_144.0
    assert r.invalidite.obligatoire_brute_annuelle == 20_160.0


def test_la_carmf_relaie_a_un_730e_du_revenu_et_verse_71_500_euros():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="carmf", jour=OCTOBRE, revenu_brut_annuel=100_000)
    assert r.arret.periodes[-1].obligatoire_jour == round(100_000 / 730 * (1 - 0.067), 2)
    assert r.deces.capitaux[0].montant == 71_500.0


def test_une_section_inconnue_garde_les_seules_indemnites_communes():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="autre_section", jour=OCTOBRE, revenu_brut_annuel=60_000)
    assert r.deces.capitaux == () and r.invalidite is None
    assert any("Section" in n for n in r.non_couvert)


def test_le_plafond_madelin_2026():
    assert madelin(None, 2026).plafond == 3_364.20 and madelin(None, 2026).plafond_au_moins
    assert madelin(60_000, 2026).plafond == 5_614.20
    assert madelin(217_872, 2026).plafond == 11_534.40
    assert madelin(500_000, 2026).plafond == 11_534.40


def test_l_indemnite_maximale_suit_le_smic_du_mois_qui_precede_l_arret():
    """42,97 EUR pour un arrêt de décembre 2026 (service-public F3053, Smic de juin) ; à partir de
    janvier, 1,4 x 1 897,35 x 3 / 91,25 / 2 = 43,67 EUR."""
    from calculateurs_charlie.prevoyance.obligatoire import ij_regime_general_brute

    assert ij_regime_general_brute(60_000, date(2026, 12, 24)) == (42.97, True)
    assert ij_regime_general_brute(60_000, date(2027, 1, 2)) == (43.67, True)
