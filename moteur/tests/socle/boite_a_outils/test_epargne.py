import pytest

from calculateurs_charlie.boite_a_outils.epargne import lecture_epargne, projeter_epargne


def test_un_capital_seul_fait_exactement_le_taux_annuel():
    r = projeter_epargne(
        capital_initial=10_000, versement_mensuel=0, taux_annuel_pct=4.0, duree_ans=1
    )
    assert r is not None
    assert r.capital_final == pytest.approx(10_400.0, abs=0.05)


def test_a_taux_nul_le_capital_est_la_somme_des_versements():
    r = projeter_epargne(
        capital_initial=0, versement_mensuel=100, taux_annuel_pct=0.0, duree_ans=2
    )
    assert r is not None
    assert r.capital_final == pytest.approx(2_400.0)
    assert r.gains == pytest.approx(0.0, abs=0.01)


def test_la_projection_porte_une_ligne_par_annee_et_cumule_juste():
    r = projeter_epargne(
        capital_initial=5_000, versement_mensuel=200, taux_annuel_pct=3.0, duree_ans=10
    )
    assert r is not None
    assert len(r.projection) == 10
    derniere = r.projection[-1]
    assert derniere.capital == pytest.approx(r.capital_final)
    assert derniere.verse_cumule == pytest.approx(5_000 + 200 * 120)
    assert derniere.gains_cumules == pytest.approx(r.gains)
    capitaux = [ligne.capital for ligne in r.projection]
    assert capitaux == sorted(capitaux)


def test_un_taux_negatif_est_une_hypothese_acceptee():
    r = projeter_epargne(
        capital_initial=10_000, versement_mensuel=0, taux_annuel_pct=-2.0, duree_ans=1
    )
    assert r is not None
    assert r.capital_final == pytest.approx(9_800.0, abs=0.05)
    assert r.gains < 0


def test_rien_plus_rien_ne_projette_rien():
    assert (
        projeter_epargne(
            capital_initial=0, versement_mensuel=0, taux_annuel_pct=3.0, duree_ans=10
        )
        is None
    )
    assert (
        projeter_epargne(
            capital_initial=None, versement_mensuel=100, taux_annuel_pct=3.0, duree_ans=10
        )
        is None
    )
    assert (
        projeter_epargne(
            capital_initial=1_000, versement_mensuel=100, taux_annuel_pct=3.0, duree_ans=0
        )
        is None
    )


def test_la_lecture_nomme_l_hypothese_et_reste_sans_cadratin():
    r = projeter_epargne(
        capital_initial=0, versement_mensuel=500, taux_annuel_pct=4.0, duree_ans=15
    )
    assert r is not None
    lignes = lecture_epargne(r)
    texte = " ".join(lignes)
    assert "hypothèse" in texte
    assert "fiscalité" in texte
    assert "\u2014" not in texte and "\u2013" not in texte and "\u00b7" not in texte


def test_l_objectif_donne_le_versement_qui_l_atteint_au_centime():
    r = projeter_epargne(
        capital_initial=10_000, versement_mensuel=None, taux_annuel_pct=4.0, duree_ans=15,
        objectif_capital=150_000,
    )
    assert r is not None and r.versement_calcule
    assert r.capital_final >= 150_000
    moins = projeter_epargne(
        capital_initial=10_000, versement_mensuel=r.versement_mensuel - 0.01,
        taux_annuel_pct=4.0, duree_ans=15,
    )
    assert moins.capital_final < 150_000


def test_l_objectif_a_taux_nul_se_verifie_a_la_main():
    r = projeter_epargne(
        capital_initial=0, versement_mensuel=None, taux_annuel_pct=0.0, duree_ans=10,
        objectif_capital=24_000,
    )
    assert r.versement_mensuel == 200.0


def test_un_capital_qui_atteint_seul_l_objectif_rend_un_versement_nul():
    r = projeter_epargne(
        capital_initial=200_000, versement_mensuel=None, taux_annuel_pct=3.0, duree_ans=10,
        objectif_capital=150_000,
    )
    assert r.versement_mensuel == 0.0


def test_les_frais_d_entree_et_de_gestion_se_retranchent():
    r = projeter_epargne(
        capital_initial=10_000, versement_mensuel=0, taux_annuel_pct=0.0, duree_ans=1,
        frais_entree_pct=2.0, frais_gestion_pct=1.0,
    )
    assert r.capital_final == pytest.approx(9_702.0, abs=0.01)
    assert r.frais_entree_total == pytest.approx(200.0)
    assert r.frais_gestion_total == pytest.approx(98.0, abs=0.01)


def test_l_inflation_dit_le_capital_en_euros_d_aujourd_hui():
    r = projeter_epargne(
        capital_initial=10_000, versement_mensuel=0, taux_annuel_pct=2.0, duree_ans=10,
        inflation_pct=2.0,
    )
    assert r.capital_final_reel == pytest.approx(10_000.0, abs=0.05)
    assert "d'aujourd'hui" in " ".join(lecture_epargne(r))


def test_des_frais_hors_bornes_refusent():
    assert projeter_epargne(
        capital_initial=1_000, versement_mensuel=0, taux_annuel_pct=2.0, duree_ans=5,
        frais_entree_pct=100.0,
    ) is None


from calculateurs_charlie.boite_a_outils.calculs_epargne import RefusCalcul, calcul_epargne


def _projeter(**kw):
    base = dict(capital_initial=None, versement_mensuel=None, taux_annuel_pct=None, duree_ans=None)
    return projeter_epargne(**{**base, **kw})


def test_le_capital_de_depart_se_calcule_et_atteint_l_objectif_au_centime():
    r = _projeter(inconnue="capital_initial", versement_mensuel=300, taux_annuel_pct=4,
                  duree_ans=10, objectif_capital=100_000)
    assert r.inconnue == "capital_initial"
    assert r.capital_final >= 100_000
    moins = _projeter(capital_initial=r.capital_initial - 0.01, versement_mensuel=300,
                      taux_annuel_pct=4, duree_ans=10)
    assert moins.capital_final < 100_000 + 0.01
    assert _projeter(inconnue="capital_initial", versement_mensuel=1_000, taux_annuel_pct=0,
                     duree_ans=10, objectif_capital=100_000).capital_initial == 0


def test_le_rendement_se_calcule_au_centieme_de_point_superieur():
    r = _projeter(inconnue="taux", capital_initial=10_000, versement_mensuel=300, duree_ans=10,
                  objectif_capital=100_000)
    assert r.capital_final >= 100_000
    moins = _projeter(capital_initial=10_000, versement_mensuel=300,
                      taux_annuel_pct=r.taux_annuel_pct - 0.01, duree_ans=10)
    assert moins.capital_final < 100_000
    assert _projeter(inconnue="taux", capital_initial=0, versement_mensuel=200, duree_ans=10,
                     objectif_capital=24_000).taux_annuel_pct == 0


def test_la_duree_se_calcule_au_mois_pres():
    r = _projeter(inconnue="duree", capital_initial=10_000, versement_mensuel=300,
                  taux_annuel_pct=4, objectif_capital=100_000)
    assert r.duree_mois == 194 and r.duree_ans == 17
    assert r.capital_final >= 100_000
    derniere = r.projection[-1]
    assert (derniere.annee, derniere.mois) == (17, 2)
    assert r.projection[-2].capital < 100_000
    assert any("16\u00a0ans et 2\u00a0mois" in l for l in lecture_epargne(r))
    assert _projeter(inconnue="duree", capital_initial=0, versement_mensuel=100,
                     taux_annuel_pct=0, objectif_capital=1_200).duree_mois == 12


def test_la_valeur_saisie_de_l_inconnue_est_ignoree():
    sans = _projeter(inconnue="taux", capital_initial=10_000, versement_mensuel=300,
                     duree_ans=10, objectif_capital=100_000)
    avec = _projeter(inconnue="taux", capital_initial=10_000, versement_mensuel=300,
                     taux_annuel_pct=2.0, duree_ans=10, objectif_capital=100_000)
    assert sans == avec


def test_une_inconnue_sans_objectif_ne_se_resout_pas():
    assert _projeter(inconnue="duree", capital_initial=10_000, taux_annuel_pct=4) is None


def test_le_calcul_met_la_grandeur_cherchee_en_tete_et_nomme_ce_qui_manque():
    p = calcul_epargne({"inconnue": "duree", "capital_initial": 10_000, "versement_mensuel": 300,
                        "taux_annuel_pct": 4, "objectif_capital": 100_000, "duree_ans": 3})
    assert p.kpis[0].libelle == "Durée nécessaire"
    assert p.kpis[0].valeur.startswith("16")
    assert any(ligne[0] == "17 (2 mois)" for ligne in p.tableau.lignes)
    p = calcul_epargne({"inconnue": "taux", "capital_initial": 10_000, "duree_ans": 10,
                        "objectif_capital": 20_000})
    assert p.kpis[0].libelle == "Rendement annuel nécessaire"
    p = calcul_epargne({"inconnue": "capital_initial", "versement_mensuel": 300,
                        "taux_annuel_pct": 4, "duree_ans": 10, "objectif_capital": 100_000})
    assert p.kpis[0].libelle == "Capital de départ nécessaire"
    with pytest.raises(RefusCalcul) as e:
        calcul_epargne({"inconnue": "taux", "capital_initial": 10_000, "duree_ans": 10})
    assert "capital à atteindre" in e.value.motif
    with pytest.raises(RefusCalcul) as e:
        calcul_epargne({"inconnue": "duree", "capital_initial": 200_000, "taux_annuel_pct": 4,
                        "objectif_capital": 100_000})
    assert "atteint déjà" in e.value.motif
    with pytest.raises(RefusCalcul) as e:
        calcul_epargne({"inconnue": "duree", "versement_mensuel": 10, "taux_annuel_pct": 0,
                        "objectif_capital": 1_000_000})
    assert "100 ans" in e.value.motif
    with pytest.raises(RefusCalcul) as e:
        calcul_epargne({"inconnue": "taux", "capital_initial": 1_000, "duree_ans": 1,
                        "objectif_capital": 1_000_000})
    assert "rendement nécessaire" in e.value.motif


def test_le_formulaire_cache_le_champ_de_la_grandeur_cherchee():
    from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur

    champs = {c.cle: c for c in info_calculateur("epargne").champs}
    assert champs["inconnue"].defaut == "capital_final"
    assert champs["capital_initial"].sauf == ("inconnue", "capital_initial")
    assert champs["versement_mensuel"].sauf == ("inconnue", "versement")
    assert champs["taux_annuel_pct"].sauf == ("inconnue", "taux")
    assert champs["duree_ans"].sauf == ("inconnue", "duree")
