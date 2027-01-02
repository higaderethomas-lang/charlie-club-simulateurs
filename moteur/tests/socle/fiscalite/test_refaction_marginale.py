import pytest

from calculateurs_charlie.boite_a_outils.investissement_locatif import (
    NU_REEL,
    simuler_investissement_locatif,
)
from calculateurs_charlie.boite_a_outils.presentation import presenter_foncier, presenter_rente
from calculateurs_charlie.boite_a_outils.rente import calculer_rente
from calculateurs_charlie.fiscalite.impot_revenu import (
    ImpotMarginal,
    MesureMarginale,
    impot_marginal,
    refaction_a_la_marge,
    taux_impot_marginal,
)
from calculateurs_charlie.fiscalite.lmnp import comparer_regimes_lmnp
from calculateurs_charlie.fiscalite.rente_viagere import imposer_rente
from calculateurs_charlie.fiscalite.revenus_fonciers import comparer_regimes_fonciers
from calculateurs_charlie.fiscalite.societe_civile import comparer_societe_civile

ANTILLES_REUNION = "guadeloupe_martinique_reunion"
GUYANE_MAYOTTE = "guyane_mayotte"


def _marge(revenu, parts, *, annee=2024, situation="celibataire", enfants=0, domicile=ANTILLES_REUNION):
    return refaction_a_la_marge(
        revenu_imposable=revenu, nombre_parts=parts, annee_revenus=annee,
        situation=situation, enfants=enfants, domicile=domicile,
    )


def test_sans_reduction_declaree_l_impot_marginal_est_la_tranche():
    assert taux_impot_marginal(30.0, refaction_outre_mer=None, annee_revenus=2024) == 30.0
    assert taux_impot_marginal(30.0, refaction_outre_mer="", annee_revenus=2024) == 30.0
    assert taux_impot_marginal(30.0, refaction_outre_mer="metropole", annee_revenus=2024) == 30.0
    assert taux_impot_marginal(41.0, refaction_outre_mer=None, annee_revenus=2031) == 41.0


def test_aucune_vaut_pas_de_reduction():
    assert taux_impot_marginal(30.0, refaction_outre_mer="aucune", annee_revenus=2024) == 30.0
    assert impot_marginal(30.0, refaction_outre_mer="aucune", annee_revenus=2026) == ImpotMarginal(30.0)
    commun = dict(loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2024)
    assert comparer_regimes_fonciers(**commun, refaction_outre_mer="aucune") == (
        comparer_regimes_fonciers(**commun)
    )


def test_la_reduction_retire_son_taux_de_chaque_euro_d_impot():
    assert taux_impot_marginal(30.0, refaction_outre_mer=ANTILLES_REUNION, annee_revenus=2024) == 21.0
    assert taux_impot_marginal(41.0, refaction_outre_mer=GUYANE_MAYOTTE, annee_revenus=2025) == 24.6
    assert taux_impot_marginal(0.0, refaction_outre_mer=ANTILLES_REUNION, annee_revenus=2024) == 0.0


def test_un_millesime_ou_un_groupe_inconnu_ne_se_devine_pas():
    assert taux_impot_marginal(30.0, refaction_outre_mer=ANTILLES_REUNION, annee_revenus=2027) is None
    assert taux_impot_marginal(30.0, refaction_outre_mer=ANTILLES_REUNION, annee_revenus=None) is None
    assert taux_impot_marginal(30.0, refaction_outre_mer="polynesie", annee_revenus=2024) is None


def test_le_calculateur_ecarte_la_reduction_d_un_millesime_non_ecrit_et_le_dit():
    assert impot_marginal(30.0, refaction_outre_mer=None, annee_revenus=2027) == ImpotMarginal(30.0)
    assert impot_marginal(30.0, refaction_outre_mer=ANTILLES_REUNION, annee_revenus=2024) == (
        ImpotMarginal(21.0, refaction_pct=30.0)
    )
    assert impot_marginal(30.0, refaction_outre_mer=ANTILLES_REUNION, annee_revenus=2027) == (
        ImpotMarginal(30.0, refaction_ecartee=2027)
    )
    assert impot_marginal(30.0, refaction_outre_mer="polynesie", annee_revenus=2024) is None


def test_martinique_sous_le_plafond():
    r = _marge(30_000, 1)
    assert r is not None
    assert (r.domicile, r.taux_pct, r.plafond, r.plafonnee) == (ANTILLES_REUNION, 30.0, 2_450.0, False)


def test_martinique_au_plafond():
    assert _marge(150_000, 1).plafonnee is True


def test_le_plafond_se_juge_a_l_euro_pres():
    assert _marge(50_000, 1).plafonnee is False
    assert _marge(50_010, 1).plafonnee is True


def test_guyane_apres_plafonnement_du_quotient():
    sous = _marge(85_500, 3, situation="couple", enfants=2, domicile=GUYANE_MAYOTTE)
    assert (sous.taux_pct, sous.plafond, sous.plafonnee) == (40.0, 4_050.0, False)
    au = _marge(120_000, 3, situation="couple", enfants=2, domicile=GUYANE_MAYOTTE)
    assert au.plafonnee is True


def test_la_metropole_et_un_domicile_hors_liste_ne_rendent_rien():
    assert _marge(30_000, 1, domicile="metropole") is None
    assert _marge(30_000, 1, domicile=None) is None
    assert _marge(30_000, 1, domicile="polynesie") is None


def test_un_millesime_non_ecrit_ou_une_entree_manquante_ne_conclut_pas():
    assert _marge(30_000, 1, annee=2021) is None
    assert _marge(30_000, 1, annee=2027) is None
    assert _marge(None, 1) is None
    assert _marge(30_000, None) is None


def test_des_parts_que_la_fiche_n_explique_pas_se_bornent():
    assert _marge(25_000, 2, enfants=1).plafonnee is False
    assert _marge(200_000, 2, enfants=1).plafonnee is True
    assert _marge(62_000, 2, enfants=1) is None


def test_une_situation_inconnue_a_une_part_se_tranche():
    r = _marge(30_000, 1, situation=None, enfants=None)
    assert r.plafonnee is False
    assert r.mesure == _marge(30_000, 1).mesure


def test_la_demi_part_de_personne_seule_a_son_plafond_propre():
    assert _marge(54_000, 1.5) is None
    assert _marge(55_000, 1.5) is None
    r = _marge(48_000, 1.5)
    assert (r.plafonnee, r.decote, r.mesure) == (False, False, None)
    assert r.tranche_diminuee_confirmee(30.0) is True
    assert _marge(62_000, 1.5).plafonnee is True


def test_dans_la_decote_la_mesure_dit_le_vrai_taux():
    couple = _marge(40_000, 2, situation="couple")
    assert (couple.plafonnee, couple.decote) == (False, True)
    assert couple.mesure == MesureMarginale(
        pas=1_000.0, impot_au_revenu=433.0, impot_au_pas=545.0, tranche_pct=11.0,
        decote=True, plafond_en_chemin=False, tranche_en_chemin=False,
    )
    assert round(couple.mesure.taux_pct, 1) == 11.2
    assert couple.tranche_diminuee_confirmee(11.0) is False
    seul = _marge(30_000, 1)
    assert (seul.mesure.impot_au_revenu, seul.mesure.impot_au_pas) == (1_312.0, 1_617.0)
    assert round(seul.mesure.taux_pct, 1) == 30.5
    assert seul.tranche_diminuee_confirmee(30.0) is False


def test_en_guyane_la_decote_ne_compense_pas_la_reduction_et_se_mesure_aussi():
    r = _marge(40_000, 2, situation="couple", domicile=GUYANE_MAYOTTE)
    assert (r.mesure.impot_au_revenu, r.mesure.impot_au_pas) == (161.0, 257.0)
    assert r.tranche_diminuee_confirmee(11.0) is False


def test_hors_decote_la_mesure_confirme_la_tranche_diminuee():
    r = _marge(75_000, 3, annee=2023, situation="couple", enfants=2)
    assert (r.plafonnee, r.decote) == (False, False)
    assert (r.mesure.impot_au_revenu, r.mesure.impot_au_pas) == (3_888.0, 4_098.0)
    assert r.tranche_diminuee_confirmee(30.0) is True
    assert r.tranche_diminuee_confirmee(None) is True
    assert r.tranche_diminuee_confirmee(11.0) is False


def test_un_plafond_atteint_sur_le_pas_ne_confirme_pas():
    r = _marge(50_000, 1)
    assert r.plafonnee is False
    assert r.mesure.plafond_en_chemin is True
    assert (r.mesure.impot_au_revenu, r.mesure.impot_au_pas) == (5_715.0, 6_015.0)
    assert r.tranche_diminuee_confirmee(30.0) is False


def test_sans_mesure_une_decote_possible_reste_inverifiable():
    r = _marge(25_000, 2, enfants=1)
    assert (r.plafonnee, r.decote, r.mesure) == (False, None, None)
    assert r.tranche_diminuee_confirmee(11.0) is False


def test_revenus_fonciers_la_reduction_porte_sur_l_impot_pas_sur_les_prelevements():
    commun = dict(loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2024)
    outre_mer = comparer_regimes_fonciers(**commun, refaction_outre_mer=ANTILLES_REUNION)
    metropole = comparer_regimes_fonciers(**commun)
    assert (outre_mer.imposition_reel, outre_mer.imposition_micro) == (2_674.0, 3_209.0)
    assert (metropole.imposition_reel, metropole.imposition_micro) == (3_304.0, 3_965.0)
    assert outre_mer.refaction_outre_mer_pct == 30.0
    assert metropole.refaction_outre_mer_pct == 0.0
    assert comparer_regimes_fonciers(**commun, refaction_outre_mer=None) == metropole


def test_revenus_fonciers_calcule_sans_reduction_sur_un_millesime_non_ecrit():
    commun = dict(loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2027)
    ecartee = comparer_regimes_fonciers(**commun, refaction_outre_mer=ANTILLES_REUNION)
    metropole = comparer_regimes_fonciers(**commun)
    assert (ecartee.imposition_reel, ecartee.imposition_micro) == (
        metropole.imposition_reel, metropole.imposition_micro,
    )
    assert (ecartee.refaction_outre_mer_pct, ecartee.refaction_ecartee) == (0.0, 2027)
    assert metropole.refaction_ecartee is None
    assert comparer_regimes_fonciers(**commun, refaction_outre_mer="polynesie") is None


def test_lmnp_en_guyane():
    r = comparer_regimes_lmnp(
        recettes_annuelles=18_000, charges_reelles=6_000, amortissement_declare=7_000,
        tmi_pct=30.0, annee_revenus=2024, refaction_outre_mer=GUYANE_MAYOTTE,
    )
    assert (r.imposition_reel, r.imposition_micro) == (1_760.0, 3_168.0)
    assert r.refaction_outre_mer_pct == 40.0


def test_societe_civile_la_reduction_va_aux_associes_pas_a_la_distribution():
    commun = dict(
        loyers_annuels=36_000, charges=6_000, interets=5_000, amortissement=10_000,
        tmi_pct=41.0, annee=2025,
    )
    outre_mer = comparer_societe_civile(**commun, refaction_outre_mer=ANTILLES_REUNION)
    metropole = comparer_societe_civile(**commun)
    assert outre_mer.impot_associes_ir == 11_475.0
    assert metropole.impot_associes_ir == 14_550.0
    assert outre_mer.impot_societes == metropole.impot_societes
    assert outre_mer.impot_distribution == metropole.impot_distribution
    assert outre_mer.refaction_outre_mer_pct == 30.0


def test_investissement_locatif_l_impot_de_la_premiere_annee():
    commun = dict(
        prix=200_000, loyer_mensuel=900, apport=36_000, taux_annuel_pct=3.5, duree_ans=20,
        frais_acquisition=16_000, charges_annuelles=1_500, tmi_pct=30.0, annee_debut=2024,
        horizon_ans=5,
    )
    outre_mer = simuler_investissement_locatif(**commun, refaction_outre_mer=ANTILLES_REUNION)
    metropole = simuler_investissement_locatif(**commun)
    om = next(s for s in outre_mer.scenarios if s.regime == NU_REEL).annees[0]
    me = next(s for s in metropole.scenarios if s.regime == NU_REEL).annees[0]
    assert om.base_imposable == me.base_imposable > 0
    assert om.impot_revenu + om.prelevements_sociaux == pytest.approx(om.base_imposable * 0.382, abs=1.5)
    assert me.impot_revenu + me.prelevements_sociaux == pytest.approx(me.base_imposable * 0.472, abs=1.5)
    assert om.tresorerie_apres_impot > me.tresorerie_apres_impot
    assert outre_mer.refaction_outre_mer_pct == 30.0


def test_rente_l_impot_seul_est_reduit():
    commun = dict(
        rente_annuelle=10_000, origine="capital_prive", age_entree_en_jouissance=65,
        tmi_pct=30.0, annee_versement=2025,
    )
    outre_mer = imposer_rente(**commun, refaction_outre_mer=ANTILLES_REUNION)
    metropole = imposer_rente(**commun)
    assert (outre_mer.impot_revenu, metropole.impot_revenu) == (840.0, 1_200.0)
    assert outre_mer.prelevements_sociaux == metropole.prelevements_sociaux == 744.0
    assert outre_mer.refaction_outre_mer_pct == 30.0


def test_la_rente_sans_annee_reste_brute_avec_ou_sans_reduction():
    commun = dict(
        capital=200_000, age_depart=65, taux_rendement_pct=3.0,
        origine_capital="capital_prive", tmi_pct=30.0,
    )
    assert calculer_rente(**commun, refaction_outre_mer=ANTILLES_REUNION).fiscalite is None
    assert calculer_rente(**commun).fiscalite is None


def test_la_note_dit_la_reduction_seulement_quand_elle_s_applique():
    commun = dict(loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2024)
    avec = presenter_foncier(comparer_regimes_fonciers(**commun, refaction_outre_mer=ANTILLES_REUNION))
    sans = presenter_foncier(comparer_regimes_fonciers(**commun))
    assert any("Réfaction outre-mer de 30" in h for h in avec.hypotheses)
    assert not any("Réfaction" in h for h in sans.hypotheses)
    assert len(avec.hypotheses) == len(sans.hypotheses) + 1


def test_la_note_dit_la_reduction_ecartee_faute_de_bareme():
    r = comparer_regimes_fonciers(
        loyers_annuels=12_000, charges_reelles=5_000, tmi_pct=30.0, annee_revenus=2027,
        refaction_outre_mer=GUYANE_MAYOTTE,
    )
    hypotheses = presenter_foncier(r).hypotheses
    assert (
        "Réfaction outre-mer non appliquée : le barème des revenus 2027 n'est pas encore "
        "chargé." in hypotheses
    )
    assert not any("Réfaction outre-mer de" in h for h in hypotheses)


def test_la_note_de_la_rente_dit_la_reduction_dans_son_volet_fiscal():
    r = calculer_rente(
        capital=200_000, age_depart=65, taux_rendement_pct=3.0,
        origine_capital="capital_prive", tmi_pct=30.0, annee_versement=2025,
        refaction_outre_mer=GUYANE_MAYOTTE,
    )
    assert any("Réfaction outre-mer de 40" in h for h in presenter_rente(r).hypotheses)
