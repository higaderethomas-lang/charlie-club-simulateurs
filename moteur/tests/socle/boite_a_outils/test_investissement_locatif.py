import pytest

from calculateurs_charlie.boite_a_outils.amortissement import derouler_pret
from calculateurs_charlie.boite_a_outils.investissement_locatif import (
    LMNP_REEL,
    LMP,
    MEUBLE_MICRO,
    NU_MICRO,
    NU_REEL,
    SCI_IS,
    _tri,
    simuler_investissement_locatif,
)
from calculateurs_charlie.boite_a_outils.presentation_immobilier import presenter_investissement_locatif

COMPTANT = dict(
    prix=200_000, frais_acquisition=15_000, apport=215_000, loyer_mensuel=1_000,
    charges_annuelles=2_000, tmi_pct=30.0, annee_debut=2026, horizon_ans=10,
)


def _regime(r, cle):
    return next(s for s in r.scenarios if s.regime == cle)


def test_le_taux_de_rendement_interne_se_retrouve_sur_des_flux_simples():
    assert _tri([-100.0, 110.0]) == 10.0
    assert _tri([-1_000.0, 0.0, 1_210.0]) == 10.0
    assert _tri([-100.0, -10.0]) is None


def test_micro_foncier_abattement_de_30_pour_cent():
    r = simuler_investissement_locatif(**COMPTANT)
    a = _regime(r, NU_MICRO).annees[0]
    assert a.base_imposable == 8_400.0
    assert a.impot_revenu + a.prelevements_sociaux == pytest.approx(3_964.8, abs=1.0)
    assert a.tresorerie_apres_impot == pytest.approx(12_000 - 2_000 - 3_964.8, abs=1.0)


def test_le_micro_foncier_se_ferme_au_dela_de_15_000_euros():
    r = simuler_investissement_locatif(**{**COMPTANT, "loyer_mensuel": 1_300})
    s = _regime(r, NU_MICRO)
    assert not s.applicable and "micro-foncier" in s.motif


def test_deficit_foncier_10_700_sur_le_revenu_global_le_reste_reporte():
    r = simuler_investissement_locatif(**{**COMPTANT, "travaux": 25_000, "apport": 240_000})
    a1, a2, a3 = _regime(r, NU_REEL).annees[:3]
    assert a1.resultat_fiscal == -15_000.0
    assert a1.deficit_impute_revenu_global == 10_700.0
    assert a1.reports == 4_300.0
    assert a1.impot_revenu == -3_210.0 and a1.prelevements_sociaux == 0.0
    assert a2.base_imposable == 5_700.0
    assert a2.impot_revenu + a2.prelevements_sociaux == pytest.approx(5_700 * 0.472, abs=1.0)
    assert a2.reports == 0.0 and a3.base_imposable == 10_000.0


def test_la_renovation_energetique_porte_la_limite_a_21_400():
    r = simuler_investissement_locatif(
        **{**COMPTANT, "travaux": 25_000, "apport": 240_000, "renovation_energetique": True}
    )
    a1 = _regime(r, NU_REEL).annees[0]
    assert a1.deficit_impute_revenu_global == 15_000.0 and a1.reports == 0.0


def test_les_interets_ne_s_imputent_que_sur_les_revenus_fonciers():
    r = simuler_investissement_locatif(
        prix=400_000, frais_acquisition=15_000, apport=15_000, loyer_mensuel=1_000,
        charges_annuelles=2_000, taux_annuel_pct=5.0, duree_ans=25, tmi_pct=30.0,
        annee_debut=2026, horizon_ans=5,
    )
    pret = derouler_pret(capital=400_000, taux_annuel_pct=5.0, duree_mois=300)
    interets = sum(l[0] for l in pret[:12])
    a1 = _regime(r, NU_REEL).annees[0]
    assert a1.deficit_impute_revenu_global == 2_000.0
    assert a1.reports == pytest.approx(interets - 12_000, abs=1.0)


def test_micro_bic_abattement_de_50_pour_cent_et_prelevements_a_18_6():
    r = simuler_investissement_locatif(**COMPTANT)
    a = _regime(r, MEUBLE_MICRO).annees[0]
    assert a.base_imposable == 6_000.0
    assert a.impot_revenu == 1_800.0
    assert a.prelevements_sociaux == pytest.approx(6_000 * 0.186, abs=1.0)


def test_lmnp_l_amortissement_ne_cree_pas_de_deficit_et_se_reporte():
    r = simuler_investissement_locatif(**{**COMPTANT, "annee_debut": 2024})
    s = _regime(r, LMNP_REEL)
    a1, a2 = s.annees[:2]
    assert a1.resultat_fiscal == -5_000.0 and a1.amortissement_deduit == 0.0
    assert a1.reports == pytest.approx(5_000 + 5_369, abs=1.0)
    assert a2.amortissement_deduit == 10_000.0 and a2.base_imposable == 0.0
    assert a2.impot_revenu == 0.0
    assert a2.reports == pytest.approx(5_000 + 2 * 5_369 - 10_000, abs=1.0)


def test_lmnp_depuis_2027_l_amortissement_est_plafonne_et_le_stock_d_avant_s_impute():
    """Loi n° 2026-1330, art. 17. 200 000 € amortis par composants : 5 369 € par an, dont au plus
    2,5 % de la valeur hors terrain (170 000 €), soit 4 250 €. Le stock de 2026 passe après."""
    r = simuler_investissement_locatif(**COMPTANT)
    a1, a2, a3 = _regime(r, LMNP_REEL).annees[:3]
    assert a1.reports == pytest.approx(5_000 + 5_369, abs=1.0)
    assert a2.amortissement_deduit == pytest.approx(4_250 + 5_369, abs=1.0)
    # Il reste 381 €, absorbés par le déficit de 5 000 € de la première année ; son solde, 4 619 €,
    # passe sur 2028, où l'amortissement admis n'est plus que de 4 250 €.
    assert (a2.base_imposable, a2.reports) == (0.0, pytest.approx(4_619, abs=1.0))
    assert a3.amortissement_deduit == pytest.approx(4_250, abs=1.0)
    assert a3.base_imposable == pytest.approx(10_000 - 4_250 - 4_619, abs=1.0)


def test_lmnp_les_amortissements_deduits_majorent_la_plus_value():
    r = simuler_investissement_locatif(**{**COMPTANT, "revalorisation_bien_pct": 4.0})
    nu, lmnp = _regime(r, NU_REEL), _regime(r, LMNP_REEL)
    deduits = sum(a.amortissement_deduit for a in lmnp.annees)
    assert lmnp.sortie.plus_value == pytest.approx(nu.sortie.plus_value + deduits, abs=2.0)
    assert any("15 février 2025" in a for a in lmnp.avertissements)


def test_le_loueur_professionnel_exclut_le_non_professionnel():
    r = simuler_investissement_locatif(
        **{**COMPTANT, "loyer_mensuel": 2_500, "autres_revenus_activite": 20_000,
           "taux_cotisations_lmp_pct": 40.0}
    )
    assert _regime(r, LMP).applicable
    assert not _regime(r, LMNP_REEL).applicable and not _regime(r, MEUBLE_MICRO).applicable
    assert _regime(r, LMP).sortie.impot_plus_value == 0.0
    sans = simuler_investissement_locatif(**{**COMPTANT, "loyer_mensuel": 2_500})
    assert "ne sont pas connus" in _regime(sans, LMP).motif


def test_la_societe_a_l_is_calcule_sa_plus_value_sur_la_valeur_nette_comptable():
    r = simuler_investissement_locatif(**{**COMPTANT, "revalorisation_bien_pct": 2.0})
    s = _regime(r, SCI_IS)
    amortis = sum(a.amortissement_deduit for a in s.annees)
    assert s.sortie.plus_value == pytest.approx(s.sortie.prix_vente - (200_000 - amortis), abs=2.0)
    assert [a.impot_societes for a in s.annees[:3]] == [0.0, 0.0, 0.0]
    assert s.annees[3].impot_societes == pytest.approx((4_631 - 1_107) * 0.15, abs=1.0)
    assert s.annees[5].impot_societes == pytest.approx(4_631 * 0.15, abs=1.0)


def test_l_impot_au_bareme_du_foyer_quand_son_revenu_est_connu():
    from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

    r = simuler_investissement_locatif(
        **{**COMPTANT, "tmi_pct": None, "revenu_imposable": 60_000, "nombre_parts": 2.0,
           "situation": "couple"}
    )
    assert r.mode_impot == "bareme" and r.tmi_pct == 11.0
    avant = calculer_impot_revenu(revenu_imposable=60_000, nombre_parts=2, annee_revenus=2026, situation="couple")
    apres = calculer_impot_revenu(revenu_imposable=68_400, nombre_parts=2, annee_revenus=2026, situation="couple")
    assert _regime(r, NU_MICRO).annees[0].impot_revenu == apres.impot_du - avant.impot_du


def test_la_presentation_compare_et_dit_ses_hypotheses():
    r = simuler_investissement_locatif(
        prix=200_000, loyer_mensuel=900, loyer_mensuel_meuble=1_000, mobilier=8_000,
        apport=30_000, taux_annuel_pct=3.5, duree_ans=20, tmi_pct=30.0, annee_debut=2026,
        departement="972",
    )
    p = presenter_investissement_locatif(r)
    assert p.tableau.colonnes[0] == "Régime" and len(p.tableau.lignes) == 6
    assert any("Législation constante" in h for h in p.hypotheses)
    for texte in (*p.lecture, *p.hypotheses, *p.avertissements):
        assert not any(chr(c) in texte for c in (0x2014, 0x2013, 0xB7)), texte
        assert "simulateur" not in texte.lower()


def test_les_refus():
    assert simuler_investissement_locatif(**{**COMPTANT, "prix": None}) is None
    assert simuler_investissement_locatif(**{**COMPTANT, "tmi_pct": 35.0}) is None
    assert simuler_investissement_locatif(**{**COMPTANT, "tmi_pct": None}) is None
    assert simuler_investissement_locatif(**{**COMPTANT, "annee_debut": 2010}) is None
    assert simuler_investissement_locatif(**{**COMPTANT, "apport": 100_000}) is None
    assert simuler_investissement_locatif(**{**COMPTANT, "vacance_pct": 100}) is None


LOUEUR_PRO = {**COMPTANT, "loyer_mensuel": 2_500, "autres_revenus_activite": 20_000}


def test_le_loueur_professionnel_cotise_au_bareme_des_independants_par_defaut():
    from calculateurs_charlie.fiscalite.cotisations_ssi import calculer_cotisations_ssi

    r = simuler_investissement_locatif(**LOUEUR_PRO)
    assert (r.cotisations_lmp, r.millesime_ssi, r.zone_ssi) == ("bareme", 2026, "metropole")
    s = _regime(r, LMP)
    assert s.applicable and not any("non chiffrées" in a for a in s.avertissements)
    a2 = s.annees[1]
    brut = a2.loyers - a2.charges - a2.frais_financiers - a2.amortissement_deduit
    attendu = calculer_cotisations_ssi(brut, 2026)
    assert a2.cotisations_sociales == pytest.approx(attendu.total, abs=1.5)
    assert a2.resultat_fiscal == pytest.approx(brut - attendu.deductible, abs=1.5)
    assert a2.prelevements_sociaux == 0.0
    p = presenter_investissement_locatif(r)
    assert any("artisans et commerçants en métropole" in h for h in p.hypotheses)


def test_le_loueur_professionnel_doit_ses_cotisations_minimales_en_deficit():
    r = simuler_investissement_locatif(**{**LOUEUR_PRO, "travaux": 40_000, "apport": 255_000})
    a1 = _regime(r, LMP).annees[0]
    assert a1.cotisations_sociales >= 1_254.0


def test_le_taux_saisi_reste_une_surcharge_du_bareme():
    r = simuler_investissement_locatif(**{**LOUEUR_PRO, "taux_cotisations_lmp_pct": 40.0})
    assert r.cotisations_lmp == "taux_saisi"
    a2 = _regime(r, LMP).annees[1]
    assert a2.cotisations_sociales == pytest.approx(max(0.0, a2.resultat_fiscal) * 0.40, abs=1.0)


def test_outre_mer_majorant_et_mayotte_non_chiffre():
    om = simuler_investissement_locatif(**{**LOUEUR_PRO, "domicile": "guadeloupe_martinique_reunion"})
    assert om.zone_ssi == "outre_mer"
    assert any("majorant" in h for h in presenter_investissement_locatif(om).hypotheses)
    gm = simuler_investissement_locatif(**{**LOUEUR_PRO, "domicile": "guyane_mayotte"})
    assert gm.cotisations_lmp == "non_chiffrees"
    assert any("Mayotte" in a for a in _regime(gm, LMP).avertissements)


def _par_regime(r):
    return {s.regime: s for s in r.scenarios}


def test_le_micro_foncier_se_juge_sur_les_loyers_encaisses():
    """1 300 EUR par mois, 10 % de vacance : 14 040 EUR encaissés, sous les 15 000 EUR de l'art. 32.
    """
    r = simuler_investissement_locatif(
        prix=250_000, loyer_mensuel=1_300, vacance_pct=10, apport=50_000, taux_annuel_pct=3.5,
        duree_ans=20, tmi_pct=30, annee_debut=2026, horizon_ans=10,
    )
    s = _par_regime(r)
    assert s[NU_REEL].annees[0].loyers == 14_040
    assert s[NU_MICRO].applicable


def test_la_sci_a_l_is_vend_dans_un_seul_exercice():
    from calculateurs_charlie.fiscalite.impot_societes import calculer_impot_societes

    r = simuler_investissement_locatif(
        prix=300_000, loyer_mensuel=2_000, apport=60_000, taux_annuel_pct=3.5, duree_ans=20,
        tmi_pct=30, annee_debut=2026, horizon_ans=15, revalorisation_bien_pct=3,
    )
    sci = _par_regime(r)[SCI_IS]
    dernier = sci.annees[-1]
    is_pv = dict(sci.sortie.detail_impot)["Impôt sur les sociétés sur la plus-value"]
    ensemble = calculer_impot_societes(benefice=dernier.base_imposable + sci.sortie.plus_value, annee=2026).impot
    assert dernier.impot_societes + is_pv == pytest.approx(ensemble, abs=1)


def test_la_sci_a_l_is_qui_loue_nu_ne_deduit_ni_charges_ni_mobilier_de_meuble():
    commun = dict(prix=200_000, loyer_mensuel=900, loyer_mensuel_meuble=1_100, apport=50_000,
                  taux_annuel_pct=3.5, duree_ans=20, tmi_pct=30, annee_debut=2026, horizon_ans=10)
    avec = _par_regime(simuler_investissement_locatif(**commun, charges_meuble=1_500, mobilier=5_000))[SCI_IS]
    sans = _par_regime(simuler_investissement_locatif(**commun, charges_meuble=0, mobilier=5_000))[SCI_IS]
    assert avec.annees[0].loyers == 10_800
    assert avec.annees[0].charges == sans.annees[0].charges
    assert avec.annees[0].amortissement_deduit == sans.annees[0].amortissement_deduit
    nu = _par_regime(simuler_investissement_locatif(**commun, charges_meuble=0, mobilier=0))[SCI_IS]
    assert avec.annees[0].amortissement_deduit == nu.annees[0].amortissement_deduit


from calculateurs_charlie.boite_a_outils.investissement_locatif import (
    lecture_investissement_locatif,
)

_PINEL = dict(
    prix=250_000, loyer_mensuel=900, apport=30_000, taux_annuel_pct=3.5, duree_ans=20,
    annee_debut=2024, frais_acquisition=8_000, taxe_fonciere=1_000, tmi_pct=30,
)


def _impots(r, cle):
    return next(s for s in r.scenarios if s.regime == cle).impots_cumules


def test_la_reduction_pinel_s_impute_sur_les_seuls_regimes_nus():
    sans = simuler_investissement_locatif(**_PINEL)
    avec = simuler_investissement_locatif(**_PINEL, dispositif="pinel", pinel_engagement_ans=9)
    assert avec.pinel.taux_total_pct == 12.0 and avec.pinel.reduction_totale == 30_960.0
    for nu in ("nu_micro", "nu_reel"):
        assert _impots(sans, nu) - _impots(avec, nu) == pytest.approx(30_960.0, abs=1)
    for meuble in ("meuble_micro", "lmnp_reel"):
        assert _impots(sans, meuble) == _impots(avec, meuble)
    annees = next(s for s in avec.scenarios if s.regime == "nu_reel").annees
    assert [a.reduction_impot for a in annees[:10]] == [3_440.0] * 9 + [0.0]
    assert any("Pinel" in l for l in lecture_investissement_locatif(avec))


def test_la_surface_borne_la_base_au_metre_carre():
    r = simuler_investissement_locatif(**_PINEL, dispositif="pinel", surface_habitable=40)
    assert r.pinel.base == 220_000.0 and r.pinel.limite == "m2"


def test_une_revente_avant_l_engagement_reprend_la_reduction():
    r = simuler_investissement_locatif(**_PINEL, dispositif="pinel", horizon_ans=4)
    annees = next(s for s in r.scenarios if s.regime == "nu_reel").annees
    assert [a.reduction_impot for a in annees] == [3_870.0, 3_870.0, 3_870.0, -11_610.0]
    assert any("perd la réduction Pinel" in a for s in r.scenarios for a in s.avertissements)


def test_au_bareme_la_reduction_se_borne_a_l_impot_du_foyer():
    r = simuler_investissement_locatif(
        **{**_PINEL, "tmi_pct": None}, revenu_imposable=25_000, nombre_parts=2.0,
        situation="couple", dispositif="pinel",
    )
    annees = next(s for s in r.scenarios if s.regime == "nu_reel").annees
    assert all(a.reduction_impot < 3_870.0 for a in annees[:6])


def test_hors_de_ses_bornes_le_pinel_n_est_pas_applique_et_le_dit():
    r = simuler_investissement_locatif(**{**_PINEL, "annee_debut": 2025}, dispositif="pinel")
    assert r.pinel is None
    assert any("fermé aux investissements" in l for l in lecture_investissement_locatif(r))
    assert _impots(r, "nu_reel") == _impots(simuler_investissement_locatif(**{**_PINEL, "annee_debut": 2025}), "nu_reel")


_DENORMANDIE = {**_PINEL, "prix": 150_000, "annee_debut": 2026, "travaux": 60_000}


def test_le_denormandie_porte_les_travaux_dans_sa_base_aux_taux_d_avant_2023():
    r = simuler_investissement_locatif(**_DENORMANDIE, dispositif="denormandie", pinel_engagement_ans=9)
    assert r.pinel.base == 218_000.0
    assert r.pinel.taux_total_pct == 18.0 and r.pinel.reduction_totale == 39_240.0
    assert any(l.startswith("Le dispositif Denormandie") for l in lecture_investissement_locatif(r))


def test_le_denormandie_sans_25_pour_cent_de_travaux_n_est_pas_applique_et_le_dit():
    r = simuler_investissement_locatif(**{**_DENORMANDIE, "travaux": 20_000}, dispositif="denormandie")
    assert r.pinel is None
    assert any(l.startswith("Denormandie : non appliqué") and "25 %" in l for l in lecture_investissement_locatif(r))


def test_le_denormandie_est_ferme_apres_2028():
    r = simuler_investissement_locatif(**{**_DENORMANDIE, "annee_debut": 2029}, dispositif="denormandie_outre_mer")
    assert r.pinel is None
    assert any("31 décembre 2028" in l for l in lecture_investissement_locatif(r))


def test_une_seule_grille_d_amortissement_par_composants():
    from calculateurs_charlie.boite_a_outils import investissement_locatif as il
    from calculateurs_charlie.fiscalite import lmnp_amortissement as grille

    assert il.COMPOSANTS_USAGE == tuple((nom, part / 100.0, duree) for nom, part, duree in grille.COMPOSANTS)
    assert il.PART_TERRAIN_USAGE_PCT == grille.PART_TERRAIN_PCT
    assert il.DUREE_MOBILIER_USAGE_ANS == grille.DUREE_MOBILIER_ANS


POITIERS, BORDEAUX = "86194", "33063"


def _internes(r):
    from calculateurs_charlie.boite_a_outils.presentation_immobilier import presenter_investissement_locatif

    return presenter_investissement_locatif(r).internes


def test_denormandie_hors_acv_et_ort_alerte_sans_bloquer():
    r = simuler_investissement_locatif(
        **_DENORMANDIE, dispositif="denormandie", code_insee=BORDEAUX, surface_habitable=80,
    )
    assert r.pinel is not None
    assert len(r.controles_dispositif) == 1 and "ni Action cœur de ville ni ORT" in r.controles_dispositif[0]
    assert r.controles_dispositif[0] in _internes(r)


def test_denormandie_en_commune_eligible_sous_le_plafond_aucune_alerte():
    r = simuler_investissement_locatif(
        **_DENORMANDIE, dispositif="denormandie", code_insee=POITIERS, surface_habitable=80,
    )
    assert r.controles_dispositif == ()
    assert r.plafond_loyer_mensuel == pytest.approx(921.82, abs=0.01)


def test_loyer_au_dessus_du_plafond_de_la_zone():
    r = simuler_investissement_locatif(
        **_DENORMANDIE, dispositif="denormandie", code_insee=POITIERS, surface_habitable=50,
    )
    assert r.plafond_loyer_mensuel == pytest.approx(669.06, abs=0.01)
    assert any("669" in a and "plafond" in a for a in r.controles_dispositif)


def test_pinel_le_plafond_de_loyer_se_controle_mais_pas_la_liste_acv():
    r = simuler_investissement_locatif(**_PINEL, dispositif="pinel", code_insee=BORDEAUX, surface_habitable=50)
    assert r.pinel is not None
    assert len(r.controles_dispositif) == 1 and "plafond" in r.controles_dispositif[0]


def test_sans_commune_rien_ne_se_controle_et_l_hypothese_le_dit():
    from calculateurs_charlie.boite_a_outils.presentation_immobilier import presenter_investissement_locatif

    r = simuler_investissement_locatif(**_DENORMANDIE, dispositif="denormandie", surface_habitable=80)
    assert r.controles_dispositif == () and r.plafond_loyer_mensuel is None
    assert any("Plafonds de loyer et de ressources du locataire non vérifiés" in h for h in presenter_investissement_locatif(r).hypotheses)
    avec = simuler_investissement_locatif(**_DENORMANDIE, dispositif="denormandie", code_insee=POITIERS, surface_habitable=80)
    assert any("Plafond de loyer de la zone B1" in h for h in presenter_investissement_locatif(avec).hypotheses)


# Art. 199 novovicies, IV du CGI (zones A bis, A, B1 depuis 2018) ; BOI-BAREME-000017 § 160 :
# 12,21 EUR (DOM) et 14,46 EUR (Pacifique) en 2026.
SAINT_DENIS_REUNION, ABERGEMENT = "97411", "01001"


def test_pinel_en_zone_c_alerte_sans_bloquer():
    r = simuler_investissement_locatif(**_PINEL, dispositif="pinel", code_insee=ABERGEMENT, surface_habitable=80)
    assert r.pinel is not None and r.zone_abc == "c"
    assert any("hors des zones A bis, A et B1" in a for a in r.controles_dispositif)


def test_denormandie_en_zone_c_sans_alerte_de_zone():
    r = simuler_investissement_locatif(**_DENORMANDIE, dispositif="denormandie", code_insee=ABERGEMENT, surface_habitable=80)
    assert not any("hors des zones" in a for a in r.controles_dispositif)


def test_denormandie_outre_mer_plafond_du_territoire():
    r = simuler_investissement_locatif(
        **_DENORMANDIE, dispositif="denormandie_outre_mer", code_insee=SAINT_DENIS_REUNION, surface_habitable=50,
    )
    assert r.zone_abc == "dom"
    assert r.plafond_loyer_mensuel == pytest.approx(692.31, abs=0.01)
    assert any("692" in a and "outre-mer" in a for a in r.controles_dispositif)


def test_dispositif_outre_mer_sur_une_commune_de_metropole_le_dit():
    r = simuler_investissement_locatif(**_PINEL, dispositif="pinel_outre_mer", code_insee=POITIERS, surface_habitable=80)
    assert any("n'est pas d'outre-mer" in a for a in r.controles_dispositif)
    assert r.plafond_loyer_mensuel is None


def test_zone_outre_mer_au_code_insee():
    from calculateurs_charlie.fiscalite.plafonds_loyers_pinel import plafond_loyer_mensuel, zone_outre_mer_de_la_commune

    assert zone_outre_mer_de_la_commune("97411") == "dom"
    assert zone_outre_mer_de_la_commune("98735") == "pacifique"
    assert zone_outre_mer_de_la_commune("97701") is None
    assert zone_outre_mer_de_la_commune("86194") is None
    assert plafond_loyer_mensuel("dom", 50, 2024) == pytest.approx(629.10, abs=0.01)
    assert plafond_loyer_mensuel("dom", 50, 2023) is None


# Ressources du locataire : BOI-BAREME-000017 § 270 et § 280.


def test_plafond_de_ressources_au_bareme():
    from calculateurs_charlie.fiscalite.plafonds_loyers_pinel import plafond_ressources_locataire as plafond

    assert plafond("b1", False, 0, 2026) == 36_144
    assert plafond("c", True, 0, 2026) == 43_439
    assert plafond("a", True, 2, 2025) == 94_585
    assert plafond("a_bis", False, 1, 2024) == 85_175
    assert plafond("dom", False, 6, 2024) == 81_192 + 2 * 9_063
    assert plafond("pacifique", True, 0, 2026) == 46_803
    assert plafond("a", False, 0, 2023) is None
    assert plafond(None, False, 0, 2026) is None


def test_ressources_du_locataire_au_dessus_du_plafond_alertent_sans_bloquer():
    r = simuler_investissement_locatif(
        **_DENORMANDIE, dispositif="denormandie", code_insee=POITIERS, surface_habitable=80,
        ressources_locataire=50_000, locataire_en_couple=True,
    )
    assert r.pinel is not None
    assert any("48\u202f268" in a and "ressources du locataire" in a for a in r.controles_dispositif)


def test_ressources_du_locataire_sous_le_plafond_ou_absentes_aucune_alerte():
    base = dict(**_DENORMANDIE, dispositif="denormandie", code_insee=POITIERS, surface_habitable=80)
    sous = simuler_investissement_locatif(
        **base, ressources_locataire=50_000, locataire_en_couple=True, locataire_personnes_a_charge=1,
    )
    sans = simuler_investissement_locatif(**base)
    assert not any("ressources" in a for a in sous.controles_dispositif)
    assert not any("ressources" in a for a in sans.controles_dispositif)


def test_ressources_du_locataire_sans_commune_ne_se_controlent_pas():
    r = simuler_investissement_locatif(**_DENORMANDIE, dispositif="denormandie", ressources_locataire=500_000)
    assert r.controles_dispositif == ()
