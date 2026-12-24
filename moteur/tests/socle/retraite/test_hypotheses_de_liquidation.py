"""Incapacité permanente, compte professionnel de prévention (C2P), inaptitude et taux plein
automatique à 67 ans : art. L351-1-4, L351-1-5, L351-6-1, L351-7 et L351-8 CSS, L4163-7 du code du
travail.
"""

from datetime import date

from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.departs_anticipes import (
    hypotheses_de_liquidation,
    points_c2p_reserves,
    trimestres_c2p,
)
from calculateurs_charlie.retraite.diagnostic import diagnostiquer

JOUR = date(2026, 10, 29)
NE = date(1968, 3, 10)
INTERDITS = (chr(0x2014), chr(0x2013), chr(0xB7))


def _salarie(**kw):
    base = dict(
        naissance=NE, jour=JOUR, statut="salarie", trimestres_acquis=140,
        annee_trimestres=2025, sam=40_000, revenu_brut_annuel=52_000,
        revenu_net_annuel=40_000, points_agirc_arrco=8_000, rfr=50_000, nombre_parts=2,
    )
    return diagnostiquer(**{**base, **kw})


def _par_libelle(r):
    return {s.libelle: s for s in r.scenarios}


def test_taux_plein_automatique_a_67_ans_inchange_par_les_reformes():
    assert P.AGE_TAUX_PLEIN_AUTOMATIQUE == (67, 0)
    assert "L351-8" in P.SOURCE_TAUX_PLEIN_AUTOMATIQUE
    r = _salarie()
    assert r.date_taux_plein_automatique == date(2035, 4, 1)
    assert _par_libelle(r)["Taux plein automatique"].taux_plein


def test_rien_de_saisi_l_hypothese_l_ecrit():
    r = _salarie()
    assert [s.libelle for s in r.scenarios][0] == "Âge légal"
    assert any(
        h.startswith("Ni incapacité permanente, ni points du compte professionnel de prévention")
        for h in r.hypotheses_liquidation
    )
    assert not any("incapacité permanente : non calculée" in n.lower() for n in r.non_couvert)


def test_incapacite_de_20_pct_depart_a_60_ans_au_taux_plein():
    r = _salarie(taux_incapacite_pct=25)
    s = _par_libelle(r)["Incapacité permanente"]
    assert s.date_depart == date(2028, 4, 1) and s.age == (60, 0)
    assert s.taux_plein and s.decote_trimestres == 0
    assert s.base.taux.taux_pct == 50.0
    assert s.trimestres_tous_regimes < 172
    assert s.base_brute < 40_000 * 0.5
    assert r.scenario_principal.libelle == "Incapacité permanente"
    assert any("L351-1-4" in h for h in r.hypotheses_liquidation)


def test_incapacite_de_10_a_19_pct_deux_ans_avant_l_age_legal_sous_conditions():
    r = _salarie(taux_incapacite_pct=15)
    s = _par_libelle(r)["Incapacité permanente"]
    assert s.age == (61, 9) and s.date_depart == date(2030, 1, 1)
    assert s.taux_plein and s.decote_trimestres == 0
    phrase = next(h for h in r.hypotheses_liquidation if h.startswith("Incapacité permanente de 15 %"))
    assert "17 ans d'exposition" in phrase and "commission" in phrase


def test_incapacite_sous_10_pct_aucun_depart():
    r = _salarie(taux_incapacite_pct=8)
    assert "Incapacité permanente" not in _par_libelle(r)
    assert any("sous 10 %" in h for h in r.hypotheses_liquidation)


def test_incapacite_d_un_independant_non_retenue_et_dite():
    r = _salarie(statut="independant", points_agirc_arrco=None, points_rci=3_000, taux_incapacite_pct=30)
    assert "Incapacité permanente" not in _par_libelle(r)
    assert any("régime général des salariés" in h for h in r.hypotheses_liquidation)


def test_inaptitude_taux_plein_a_62_ans_et_apres():
    r = _salarie(inaptitude_reconnue=True)
    par = _par_libelle(r)
    s = par["Inaptitude au travail"]
    assert s.age == (62, 0) and s.date_depart == date(2030, 4, 1)
    assert s.taux_plein and s.base.taux.taux_pct == 50.0
    assert par["Âge légal"].taux_plein and par["Âge légal"].decote_trimestres == 0


def test_inaptitude_a_l_age_legal_de_62_ans_se_confond_avec_lui():
    r = _salarie(naissance=date(1961, 3, 10), trimestres_acquis=150, inaptitude_reconnue=True)
    assert all(s.taux_plein for s in r.scenarios)


def test_points_c2p_reserves_a_la_formation_selon_la_generation():
    assert points_c2p_reserves(date(1959, 6, 1)) == 0
    assert points_c2p_reserves(date(1961, 6, 1)) == 10
    assert points_c2p_reserves(date(1963, 6, 1)) == 20
    assert trimestres_c2p(45, NE) == 2
    assert trimestres_c2p(19, NE) == 0
    assert trimestres_c2p(500, NE) == 8


def test_c2p_avance_l_age_legal_et_majore_la_duree():
    sans = _salarie()
    avec = _salarie(points_c2p=100)
    s = _par_libelle(avec)["Compte professionnel de prévention"]
    assert s.age == (61, 9) and s.date_depart == date(2030, 1, 1)
    assert not s.taux_plein and s.decote_trimestres > 0
    legal_sans = _par_libelle(sans)["Âge légal"]
    legal_avec = _par_libelle(avec)["Âge légal"]
    assert legal_avec.trimestres_tous_regimes == legal_sans.trimestres_tous_regimes + 8
    assert legal_avec.decote_trimestres < legal_sans.decote_trimestres
    assert avec.trimestres_acquis == 140


def test_c2p_insuffisant_le_dit():
    r = _salarie(points_c2p=15)
    assert "Compte professionnel de prévention" not in _par_libelle(r)
    assert any("réservés à la formation" in h for h in r.hypotheses_liquidation)


def test_un_depart_envisage_avant_l_age_legal_s_ouvre_par_l_incapacite():
    r = _salarie(taux_incapacite_pct=20, age_depart_envisage=61)
    assert r.scenario_principal.libelle == "Départ envisagé"
    assert r.scenario_principal.taux_plein


def test_combinaison_le_premier_depart_au_taux_plein_prime():
    h = hypotheses_de_liquidation(
        naissance=NE, age_legal=(63, 9), statut="salarie",
        taux_incapacite_pct=20, points_c2p=60, inaptitude_reconnue=True,
    )
    assert [d.motif for d in h.departs] == ["incapacite", "inaptitude", "c2p"]
    assert h.taux_plein_des == date(2028, 4, 1)
    assert h.trimestres_c2p == 4


def test_typographie_des_phrases():
    h = hypotheses_de_liquidation(
        naissance=NE, age_legal=(63, 9), statut="salarie",
        taux_incapacite_pct=12.5, points_c2p=55, inaptitude_reconnue=True,
    )
    for phrase in h.hypotheses:
        assert not any(c in phrase for c in INTERDITS)


def _declaree(**kw):
    from calculateurs_charlie.retraite.projection_carriere import projeter_simulateur

    v = {
        "statut": "salarie", "annee_debut_activite": 1990, "revenu_debut_activite": 18_000,
        "revenu_brut_annuel": 52_000, "revenu_net_annuel": 40_000, **kw,
    }
    return projeter_simulateur(v, naissance=NE, jour=JOUR)


def test_carriere_declaree_inaptitude_taux_plein_a_62_ans():
    p = _declaree(inaptitude_reconnue=True)
    d = {x.libelle: x for x in p.departs}["Inaptitude au travail"]
    assert d.date_depart == date(2030, 4, 1) and d.taux_plein and d.decote_trimestres == 0
    assert any("Inaptitude au travail reconnue" in h for h in p.hypotheses)


def test_carriere_declaree_c2p_majore_la_duree():
    sans = _declaree()
    avec = _declaree(points_c2p=100)
    legal = lambda p: next(x for x in p.departs if x.libelle in ("Âge légal",))  # noqa: E731
    assert legal(avec).trimestres == legal(sans).trimestres + 8
    assert "Compte professionnel de prévention" in {x.libelle for x in avec.departs}


def test_carriere_declaree_rien_de_saisi_l_hypothese_l_ecrit():
    p = _declaree()
    assert any(h.startswith("Ni incapacité permanente") for h in p.hypotheses)


def test_carriere_declaree_d_un_fonctionnaire_non_retenue():
    p = _declaree(statut="fonctionnaire", traitement_indiciaire_annuel=36_000, taux_incapacite_pct=30)
    assert "Incapacité permanente" not in {x.libelle for x in p.departs}
    assert any("régime général des salariés" in h for h in p.hypotheses)


def test_le_simulateur_porte_les_trois_champs():
    from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur

    champs = {c.cle: c for c in info_calculateur("diagnostic_retraite").champs}
    assert champs["taux_incapacite_pct"].genre == "nombre"
    assert champs["points_c2p"].genre == "entier"
    assert champs["inaptitude_reconnue"].genre == "booleen"


def test_rath_tableau_de_la_caisse_par_generation():
    from calculateurs_charlie.retraite.departs_anticipes import conditions_rath

    assert conditions_rath(date(1961, 5, 1)) == ((59, 68),)
    assert conditions_rath(date(1964, 7, 1)) == ((58, 79), (59, 69))
    assert conditions_rath(date(1966, 1, 1))[0] == (56, 99)
    assert conditions_rath(date(1968, 3, 10))[0] == (55, 110)
    assert conditions_rath(date(1972, 12, 31))[0] == (55, 111)
    assert conditions_rath(date(1980, 1, 1)) == ((55, 112), (56, 102), (57, 92), (58, 82), (59, 72))


def test_rath_premier_age_atteint_en_continuant_de_cotiser():
    r = _salarie(handicap_50_pct=True, trimestres_cotises_handicap=68)
    s = _par_libelle(r)["Travailleur handicapé"]
    assert s.age == (59, 0) and s.date_depart == date(2027, 4, 1) and s.taux_plein


def test_rath_jeune_generation_des_55_ans():
    h = hypotheses_de_liquidation(
        naissance=date(1975, 6, 15), age_legal=(64, 0), statut="salarie",
        handicap_50_pct=True, trimestres_cotises_handicap=100, jour=JOUR,
    )
    premier = h.departs[0]
    assert premier.motif == "handicap" and premier.age == (55, 0) and premier.date_depart == date(2030, 7, 1)
    assert h.taux_plein_des == date(2030, 7, 1)


def test_rath_majore_la_pension_de_base_du_tiers_de_la_part_handicap():
    """Art. D351-1-5 II CSS : la pension de base est augmentée du tiers du quotient, sans dépasser
    celle d'une durée complète.
    """
    r = _salarie(handicap_50_pct=True, trimestres_cotises_handicap=68)
    base = _par_libelle(r)["Travailleur handicapé"].base
    regime = base.trimestres_regime
    nombre = round(70 / regime / 3, 2)
    assert abs(base.majoration_handicap - base.pension_calculee * nombre) <= 0.01
    assert base.majoration_handicap > 0
    assert _par_libelle(r)["Âge légal"].base.majoration_handicap == 0


def test_majoration_rath_plafonnee_a_la_duree_complete():
    from calculateurs_charlie.retraite.regime_general import facteur_rath

    assert facteur_rath(None, 100, 0.5) == 1.0
    assert facteur_rath(90, 90, 0.95) == min(1.33, 1 / 0.95)
    assert facteur_rath(30, 150, 150 / 172) == 1.07
    assert facteur_rath(120, 120, 120 / 172) == 1.33


def test_handicap_sans_assez_de_trimestres_taux_plein_a_62_ans():
    r = _salarie(handicap_50_pct=True, trimestres_cotises_handicap=60)
    par = _par_libelle(r)
    assert "Travailleur handicapé" not in par
    s = par["Handicap d'au moins 50 %"]
    assert s.age == (62, 0) and s.taux_plein
    assert any("insuffisants" in h for h in r.hypotheses_liquidation)


def test_handicap_d_une_profession_liberale_non_retenu_et_dit():
    h = hypotheses_de_liquidation(
        naissance=NE, age_legal=(63, 9), statut="profession_liberale", handicap_50_pct=True, jour=JOUR,
    )
    assert not h.departs and any("à voir avec la caisse" in x for x in h.hypotheses)


def test_le_simulateur_porte_les_champs_du_handicap():
    from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur

    champs = {c.cle: c for c in info_calculateur("diagnostic_retraite").champs}
    assert champs["handicap_50_pct"].genre == "booleen"
    assert champs["trimestres_cotises_handicap"].genre == "entier"


def test_derive_des_regimes_reduit_chaque_pension_d_ici_le_depart():
    from calculateurs_charlie.retraite.departs_anticipes import facteur_derive

    sans = _par_libelle(_salarie())["Taux plein automatique"]
    r = _salarie(derive_regimes_pct=1.0)
    avec = _par_libelle(r)["Taux plein automatique"]
    f = facteur_derive(1.0, JOUR, avec.date_depart)
    assert f == 0.99 ** (102 / 12)
    assert avec.base_brute == round(sans.base_brute * f, 2)
    assert avec.base.pension_annuelle_brute == avec.base_brute
    assert avec.complementaire.pension_annuelle_brute == round(sans.complementaire.pension_annuelle_brute * f, 2)
    assert avec.brut_annuel < sans.brut_annuel
    assert any("Dérive des régimes de 1 %" in h for h in r.hypotheses_liquidation)


def test_sans_derive_rien_ne_change():
    from calculateurs_charlie.retraite.departs_anticipes import facteur_derive

    assert facteur_derive(None, JOUR, date(2035, 1, 1)) == 1.0
    assert facteur_derive(0, JOUR, date(2035, 1, 1)) == 1.0
    assert facteur_derive(2, JOUR, date(2026, 10, 1)) == 1.0
    assert _salarie(derive_regimes_pct=0).scenarios == _salarie().scenarios
