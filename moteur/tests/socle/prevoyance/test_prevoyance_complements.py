"""Accident du travail, affection de longue durée, fonctions publiques et sections libérales. Sources
: ameli.fr, service-public.gouv.fr, art. D622-7, D622-8 et D622-12 CSS, guide CNAVPL 2026, barèmes
2026 des caisses.
"""

from datetime import date

import pytest

from calculateurs_charlie.prevoyance import obligatoire as O
from calculateurs_charlie.prevoyance.diagnostic import diagnostiquer
from calculateurs_charlie.prevoyance.independants import bareme_cipav, points_cipav

OCTOBRE = date(2026, 10, 8)
NOVEMBRE = date(2026, 11, 15)
NET = 1 - 0.067


def _arret(r):
    return [(p.du_jour, p.au_jour, p.obligatoire_jour, p.employeur_jour) for p in r.arret.periodes]


def _rentes(r):
    return {x.libelle: x.montant for x in r.deces.rentes}


def test_les_indemnites_d_accident_du_travail_au_maximum_d_ameli():
    assert O.ij_accident_travail(200_000, 2026, OCTOBRE) == (240.49, 320.66, True)


def test_l_indemnite_d_accident_du_travail_ne_depasse_pas_le_salaire_net_forfaitaire():
    assert O.ij_accident_travail(36_000, 2026, OCTOBRE) == (59.17, 77.91, False)


def test_le_plafond_baisse_pour_un_accident_survenu_a_partir_du_1er_novembre_2026():
    assert O.ij_accident_travail(200_000, 2026, NOVEMBRE)[:2] == (65.17, 86.89)


def test_un_accident_du_travail_est_indemnise_des_le_1er_jour_et_complete_sans_carence():
    r = diagnostiquer(statut="salarie", cause_arret="accident_travail", jour=OCTOBRE,
                      revenu_brut_annuel=36_000, revenu_net_annuel=28_000, anciennete_ans=3)
    arret = _arret(r)
    assert arret[0][:3] == (1, 28, round(59.17 * NET, 2))
    assert arret[0][3] > 0
    assert any(p[0] == 29 and p[2] == round(77.91 * NET, 2) for p in arret)
    assert arret[-1][1] == 1095 and arret[-1][2] == round(77.91 * NET, 2)


def test_la_rente_d_incapacite_permanente_suit_le_taux_utile_et_les_tranches_de_salaire():
    assert O.salaire_utile_at(100_000, OCTOBRE) == 61_997.96
    assert O.taux_utile(60) == 40 and O.taux_utile(30) == 15 and O.taux_utile(100) == 100
    r = diagnostiquer(statut="salarie", cause_arret="accident_travail", jour=OCTOBRE,
                      revenu_brut_annuel=30_000, revenu_net_annuel=23_000, taux_incapacite_pct=60)
    assert r.invalidite.obligatoire_brute_annuelle == 12_000.0
    assert r.invalidite.obligatoire_nette_annuelle == 12_000.0
    sous_10 = diagnostiquer(statut="salarie", cause_arret="accident_travail", jour=OCTOBRE,
                            revenu_brut_annuel=30_000, taux_incapacite_pct=8)
    assert sous_10.invalidite.obligatoire_brute_annuelle is None


def test_les_rentes_aux_ayants_droit_d_un_accident_du_travail_plafonnees_a_85_pour_cent():
    commun = dict(statut="salarie", cause_arret="accident_travail", jour=OCTOBRE,
                  revenu_brut_annuel=30_000, revenu_net_annuel=23_000, revenu_net_conjoint=0,
                  annee_naissance_conjoint=1986, enfants_a_charge=2, age_plus_jeune_enfant=10)
    r = diagnostiquer(situation_couple="pacse", **commun)
    rentes = _rentes(r)
    assert rentes["Rente au conjoint (accident du travail)"] == 12_000 * 15
    assert rentes["Rentes d'orphelin (accident du travail)"] == 13_500 * 10
    assert r.deces.capitaux_total == 4_009.0


def test_l_affection_de_longue_duree_porte_les_indemnites_a_trois_ans():
    r = diagnostiquer(statut="salarie", cause_arret="affection_longue_duree", jour=OCTOBRE,
                      revenu_brut_annuel=24_000, revenu_net_annuel=18_700, anciennete_ans=0)
    assert (4, 1095) in [(p[0], p[1]) for p in _arret(r)]
    assert any("non exonérante" in n for n in r.arret.notes)


@pytest.mark.parametrize("fonction,reduit", [("etat", 60.0), ("territoriale", 50.0), ("hospitaliere", 50.0)])
def test_le_conge_de_longue_maladie_selon_la_fonction_publique(fonction, reduit):
    r = diagnostiquer(statut="fonctionnaire", fonction_publique=fonction, cause_arret="affection_longue_duree",
                      jour=OCTOBRE, revenu_net_annuel=36_500, revenu_brut_annuel=45_000)
    assert _arret(r) == [(1, 365, 100.0, 0), (366, 1095, reduit, 0)]


def test_l_accident_de_service_maintient_tout_le_traitement():
    r = diagnostiquer(statut="fonctionnaire", fonction_publique="hospitaliere", cause_arret="accident_travail",
                      jour=OCTOBRE, revenu_net_annuel=36_500, revenu_brut_annuel=45_000)
    assert _arret(r) == [(1, 1095, 100.0, 0)]


def test_la_retraite_pour_invalidite_au_prorata_des_trimestres_et_au_moins_50_pour_cent():
    requis = O.trimestres_requis(1980)
    court = diagnostiquer(statut="fonctionnaire", fonction_publique="territoriale", jour=OCTOBRE,
                          revenu_brut_annuel=40_000, traitement_indiciaire_brut_annuel=40_000,
                          trimestres_acquis=80, annee_naissance=1980)
    assert court.invalidite.obligatoire_brute_annuelle == 20_000.0
    long = diagnostiquer(statut="fonctionnaire", fonction_publique="territoriale", jour=OCTOBRE,
                         revenu_brut_annuel=40_000, traitement_indiciaire_brut_annuel=40_000,
                         trimestres_acquis=160, annee_naissance=1980)
    assert long.invalidite.obligatoire_brute_annuelle == round(40_000 * 0.75 * 160 / requis, 2)


def test_la_note_de_la_retraite_pour_invalidite_dit_les_taux_du_bareme(monkeypatch):
    from calculateurs_charlie.prevoyance import parametres as P

    monkeypatch.setattr(P, "MINIMUM_INVALIDITE_FP_PCT", 40.0)
    monkeypatch.setattr(P, "SEUIL_INVALIDITE_FP_MINIMUM_PCT", 66.0)
    r = diagnostiquer(statut="fonctionnaire", fonction_publique="territoriale", jour=OCTOBRE,
                      revenu_brut_annuel=40_000, traitement_indiciaire_brut_annuel=40_000)
    assert r.invalidite.obligatoire_brute_annuelle == 16_000.0
    note = next(n for n in r.invalidite.notes if n.startswith("Retraite pour invalidité :"))
    assert "75 % du traitement" in note
    assert "au moins 40 % du traitement pour une invalidité de 66 % et plus" in note
    assert "le minimum de 40 % est retenu" in note


def test_la_reversion_d_un_fonctionnaire_et_ses_pensions_d_orphelin():
    requis = O.trimestres_requis(1980)
    acquise = round(40_000 * 0.75 * 160 / requis, 2)
    r = diagnostiquer(statut="fonctionnaire", fonction_publique="etat", jour=OCTOBRE,
                      revenu_net_annuel=32_000, revenu_brut_annuel=40_000,
                      traitement_indiciaire_brut_annuel=40_000, trimestres_acquis=160,
                      annee_naissance=1980, situation_couple="marie", revenu_net_conjoint=0,
                      annee_naissance_conjoint=1982, enfants_a_charge=1, age_plus_jeune_enfant=15)
    rentes = _rentes(r)
    assert rentes["Réversion de la pension de fonctionnaire"] == pytest.approx(round(acquise * 0.5, 2) * 10, abs=0.05)
    assert rentes["Pensions d'orphelin de la fonction publique"] == pytest.approx(round(acquise * 0.1, 2) * 6, abs=0.05)
    assert "Allocation veuvage" not in rentes


def test_le_capital_deces_territorial_n_a_pas_de_minimum_et_celui_de_l_etat_triple_en_service():
    fpt = diagnostiquer(statut="fonctionnaire", fonction_publique="territoriale", jour=OCTOBRE,
                        revenu_brut_annuel=12_000, enfants_a_charge=2)
    assert fpt.deces.capitaux_total == round(12_000 + 2 * 884.33, 2)
    etat = diagnostiquer(statut="fonctionnaire", fonction_publique="etat", cause_arret="accident_travail",
                         jour=OCTOBRE, revenu_brut_annuel=40_000)
    assert etat.deces.capitaux_total == 120_000.0


def test_sans_fonction_publique_connue_les_regles_les_moins_favorables():
    r = diagnostiquer(statut="fonctionnaire", jour=OCTOBRE, revenu_brut_annuel=12_000)
    assert r.deces.capitaux_total == 12_000.0
    assert any("fonction publique" in m for m in r.manques)


def test_sous_le_seuil_de_d622_8_le_liberal_n_a_pas_d_indemnite_du_regime_commun():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="carmf", jour=OCTOBRE, revenu_brut_annuel=4_000)
    assert all(p.obligatoire_jour == 0 for p in r.arret.periodes if p.au_jour <= 90)


def test_la_classe_cavec_se_lit_au_revenu_ou_se_saisit():
    def capital(**k):
        return diagnostiquer(statut="profession_liberale", caisse_liberale="cavec", jour=OCTOBRE, **k).deces.capitaux[0]
    assert capital(revenu_brut_annuel=30_000).montant == 96_950.0
    assert capital(revenu_brut_annuel=30_000, classe_prevoyance=4).montant == 290_850.0
    basse = capital()
    assert basse.montant == 72_713.0 and basse.libelle.endswith("au moins")


def test_les_points_cipav_se_calculent_au_revenu_comme_les_exemples_de_la_caisse():
    pts = points_cipav(20_000)
    assert pts == 7_692.3
    b = bareme_cipav(pts, 48_060)
    assert (b.invalidite, b.capital, b.rente_conjoint) == (10_120.94, 30_362.82, 3_036.28)
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="cipav", jour=OCTOBRE, revenu_brut_annuel=20_000)
    assert r.deces.capitaux[0].montant == 30_362.82
    assert points_cipav(500_000) == 34_196


@pytest.mark.parametrize(
    "caisse,capital,invalidite",
    [
        ("carpv", 37_985.0, 13_375.0),
        ("cavom", 17_716.0, 8_268.0),
        ("cavp", 25_308.0, 16_872.0),
        ("cprn", 110_000.0, 26_400.0),
        ("carcdsf_dentiste", 19_605.0, 32_463.80),
        ("carcdsf_sage_femme", 15_128.0, 13_729.0),
        ("cnbf", 50_000.0, 9_577.0),
    ],
)
def test_les_six_sections_manquantes_au_bareme_2026(caisse, capital, invalidite):
    r = diagnostiquer(statut="profession_liberale", caisse_liberale=caisse, jour=OCTOBRE, revenu_brut_annuel=60_000)
    assert r.deces.capitaux[0].montant == capital
    assert r.invalidite.obligatoire_brute_annuelle == invalidite


def test_les_indemnites_des_sections_apres_le_90e_jour():
    dentiste = diagnostiquer(statut="profession_liberale", caisse_liberale="carcdsf_dentiste", jour=OCTOBRE, revenu_brut_annuel=60_000)
    assert (91, 1095, round(113.22 * NET, 2), 0) in _arret(dentiste)
    avocat = diagnostiquer(statut="profession_liberale", caisse_liberale="cnbf", jour=OCTOBRE, revenu_brut_annuel=60_000)
    assert all(p[2] == 0 for p in _arret(avocat) if p[1] <= 90)
    assert (91, 1095, round(90 * NET, 2), 0) in _arret(avocat)


def test_le_pharmacien_invalide_marie_avec_un_enfant():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="cavp", jour=OCTOBRE, revenu_brut_annuel=60_000,
                      situation_couple="marie", enfants_a_charge=1)
    assert r.invalidite.obligatoire_brute_annuelle == 16_872 + 8_436 + 16_872


def test_la_classe_carpv_saisie_et_la_rente_de_survie_ouverte_au_pacs():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="carpv", classe_prevoyance=3, jour=OCTOBRE,
                      revenu_brut_annuel=60_000, revenu_net_annuel=45_000, situation_couple="pacse",
                      revenu_net_conjoint=0, annee_naissance_conjoint=1990, enfants_a_charge=1, age_plus_jeune_enfant=20)
    assert r.deces.capitaux[0].montant == 113_955.0
    assert _rentes(r)["Rente au conjoint CARPV"] == 14_445.0 * 5


def test_les_rentes_d_orphelin_cessent_enfant_par_enfant():
    r = O.RenteSurvivant("Pensions d'orphelin", 3_000.0, "enfants", marie_seulement=False, age_fin=21)
    commun = dict(rentes=(r,), annee=2026, jour=OCTOBRE, situation_couple="marie",
                  annee_naissance_conjoint=1980, revenu_conjoint=30_000, enfants=3, duree=23,
                  age_plus_jeune_enfant=2)
    exact = O.rentes_survivants(**commun, ages_enfants=(2, 17, 19))
    assert dict(exact.totaux)["Pensions d'orphelin"] == 75_000
    assert exact.par_annee[0] == 9_000 and exact.par_annee[3] == 6_000 and exact.par_annee[5] == 3_000
    assert dict(O.rentes_survivants(**commun).totaux)["Pensions d'orphelin"] == 171_000


def test_les_sections_liberales_posent_l_age_de_fin_de_la_rente_d_orphelin():
    from calculateurs_charlie.prevoyance.independants import SECTIONS

    assert all(
        s.rente_enfant_age_fin is not None
        for s in SECTIONS.values() if any(b.rente_enfant for b in s.classes)
    )
    d = diagnostiquer(statut="profession_liberale", caisse_liberale="carpimko", jour=OCTOBRE,
                      annee_naissance=1980, revenu_net_annuel=50_000, revenu_brut_annuel=50_000,
                      situation_couple="marie", annee_naissance_conjoint=1982,
                      revenu_net_conjoint=20_000, enfants_a_charge=3, age_plus_jeune_enfant=2,
                      age_aine_enfant=20)
    rente = next(l for l in d.deces.rentes if l.libelle.startswith("Rentes d'orphelin CARPIMKO"))
    assert rente.montant == 7_560 * (23 + 5 + 5)
    assert any("âge de l'aîné" in h for h in d.hypotheses)
