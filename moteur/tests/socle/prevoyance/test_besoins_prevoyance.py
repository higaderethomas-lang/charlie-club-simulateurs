from datetime import date

from calculateurs_charlie.prevoyance.diagnostic import diagnostiquer

JOUR = date(2026, 10, 8)
FOYER = dict(
    statut="salarie", jour=JOUR, annee_naissance=1982, anciennete_ans=8,
    revenu_net_annuel=42_000, revenu_brut_annuel=54_000, situation_couple="marie",
    revenu_net_conjoint=30_000, annee_naissance_conjoint=1984, enfants_a_charge=2,
    enfants_moins_de_14_ans=2, age_plus_jeune_enfant=6, capital_restant_du=180_000,
)


def test_le_niveau_de_vie_des_survivants_suit_l_echelle_de_l_insee():
    r = diagnostiquer(**FOYER)
    assert r.deces.revenu_cible_annuel == round(72_000 / 2.1 * 1.6, 2)
    assert r.deces.duree_ans == 19


def test_une_quotite_inconnue_donne_une_fourchette_jamais_une_couverture_supposee():
    r = diagnostiquer(**FOYER)
    assert r.deces.credits_a_rembourser == (0.0, 180_000.0)
    assert any("quotité" in m for m in r.manques)
    connue = diagnostiquer(**{**FOYER, "capital_assure_deces": 180_000})
    assert connue.deces.credits_a_rembourser == (0.0, 0.0)
    moitie = diagnostiquer(**{**FOYER, "capital_assure_deces": 90_000})
    assert moitie.deces.credits_a_rembourser == (90_000.0, 90_000.0)


def test_un_contrat_sans_montant_ne_compte_pour_rien_et_se_dit():
    r = diagnostiquer(**{**FOYER, "contrats_sans_montant": 1})
    sans = diagnostiquer(**FOYER)
    assert r.deces.capitaux_total == sans.deces.capitaux_total
    assert any("1 contrat de prévoyance" in m for m in r.manques)


def test_les_contrats_en_place_reduisent_l_ecart():
    sans = diagnostiquer(**{**FOYER, "capital_assure_deces": 180_000})
    avec = diagnostiquer(**{**FOYER, "capital_assure_deces": 180_000, "capital_deces_contrats": 100_000,
                            "rente_education_contrats": 6_000})
    assert avec.deces.ecart[0] < sans.deces.ecart[0] - 100_000
    p = next(x for x in avec.arret.periodes if x.du_jour == 4)
    contrat = diagnostiquer(**{**FOYER, "ij_contrats_jour": 50, "franchise_contrats_jours": 90})
    au_91 = next(x for x in contrat.arret.periodes if x.du_jour == 91)
    assert au_91.contrats_jour == 50 and p.contrats_jour == 0


def test_sans_enfant_aucune_duree_de_maintien_n_est_supposee():
    r = diagnostiquer(**{**FOYER, "enfants_a_charge": 0, "enfants_moins_de_14_ans": 0, "age_plus_jeune_enfant": None})
    assert r.deces.duree_ans == 0 and r.deces.perte_revenus is None
    assert any("Sans enfant à charge" in h for h in r.hypotheses)
    saisi = diagnostiquer(**{**FOYER, "enfants_a_charge": 0, "duree_maintien_ans": 5})
    assert saisi.deces.duree_ans == 5


def test_la_reversion_de_base_est_ecretee_par_les_ressources_du_conjoint():
    base = {**FOYER, "trimestres_acquis": 100, "duree_maintien_ans": 25, "annee_naissance_conjoint": 1975}
    riche = diagnostiquer(**base)
    assert "Réversion du régime de base" not in dict((x.libelle, x.montant) for x in riche.deces.rentes)
    sans = diagnostiquer(**{**base, "revenu_net_conjoint": 0})
    rentes = dict((x.libelle, x.montant) for x in sans.deces.rentes)
    assert rentes["Réversion du régime de base"] > 0


def test_le_frais_professionnels_d_un_independant_entrent_dans_le_besoin():
    r = diagnostiquer(statut="independant", jour=JOUR, revenu_net_annuel=48_000, revenu_brut_annuel=60_000,
                      frais_professionnels_annuels=12_000)
    assert r.arret.besoin_mensuel == 5_000


def test_l_invalidite_court_jusqu_a_l_age_legal():
    r = diagnostiquer(**FOYER)
    assert r.invalidite.annees_jusqu_a_la_retraite == 64 - 44
    assert r.invalidite.ecart_cumule == round(r.invalidite.ecart_annuel * 20, 2)


def test_rien_n_est_obligatoire():
    r = diagnostiquer(statut="salarie", jour=JOUR)
    assert r is not None and r.deces.capitaux_total == 4_009.0
    assert diagnostiquer(statut="inconnu", jour=JOUR) is None
