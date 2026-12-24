import pytest


from calculateurs_charlie.fiscalite.assurance_vie_rachat import imposer_rachat_av, rachat_sous_abattement


def test_le_moteur_complet_rend_les_chiffres_du_moteur_simple():
    r = imposer_rachat_av(
        valeur_contrat=180_000, primes_versees=140_000, montant_rachat=30_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2025,
    )
    assert (r.produits, r.abattement, r.impot_forfaitaire, r.prelevements_sociaux, r.net_percu) == (
        6_667.0, 4_600.0, 155.0, 1_147.0, 28_698.0,
    )
    r = imposer_rachat_av(
        valeur_contrat=250_000, primes_versees=200_000, montant_rachat=50_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2025,
    )
    assert r.impot_forfaitaire == 538.0
    r = imposer_rachat_av(
        valeur_contrat=100_000, primes_versees=80_000, montant_rachat=10_000,
        duree_contrat="moins_de_4_ans", annee_rachat=2025, primes_avant_2017=80_000,
    )
    assert r.impot_forfaitaire == 700.0


def test_le_contrat_mixte_en_une_passe():
    r = imposer_rachat_av(
        valeur_contrat=200_000, primes_versees=150_000, montant_rachat=40_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026, primes_avant_2017=50_000,
    )
    assert r.produits == 10_000.0
    assert r.produits_avant_2017 == 3_333.0
    assert r.imposable_avant_2017 == 0.0
    assert r.imposable_taux_reduit == 5_400.0
    assert r.impot_forfaitaire == 405.0
    assert r.prelevements_sociaux == 1_720.0
    assert r.net_percu == 37_875.0


def test_les_primes_anciennes_entament_le_seuil_de_150_000():
    r = imposer_rachat_av(
        valeur_contrat=360_000, primes_versees=300_000, montant_rachat=60_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026, primes_avant_2017=100_000,
    )
    assert r.fraction_taux_reduit_pct == 25.0
    assert r.imposable_taux_reduit == 400.0
    assert r.imposable_taux_plein == 5_000.0
    assert r.impot_forfaitaire == 670.0


def test_les_prelevements_deja_payes_au_fil_de_l_eau_ne_se_paient_pas_deux_fois():
    r = imposer_rachat_av(
        valeur_contrat=100_000, primes_versees=80_000, montant_rachat=50_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026, produits_deja_soumis_ps=8_000,
    )
    assert r.produits_deja_soumis == 4_000.0
    assert r.base_prelevements_sociaux == 6_000.0
    assert r.prelevements_sociaux == 1_032.0


def test_l_option_pour_le_bareme_se_compare_sur_le_foyer():
    r = imposer_rachat_av(
        valeur_contrat=180_000, primes_versees=140_000, montant_rachat=30_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026,
        revenu_imposable=10_000, nombre_parts=1, situation="celibataire", annee_revenus=2025,
    )
    assert r.impot_bareme == 0.0
    assert r.option_conseillee == "bareme"
    assert r.imposition_retenue == r.prelevements_sociaux


def test_le_rachat_sous_l_abattement():
    assert rachat_sous_abattement(200_000, 150_000, 4_600) == pytest.approx(18_400)
    r = imposer_rachat_av(
        valeur_contrat=200_000, primes_versees=150_000, montant_rachat=18_400,
        duree_contrat="plus_de_8_ans", annee_rachat=2026,
    )
    assert r.impot_forfaitaire == 0.0
    assert rachat_sous_abattement(100_000, 120_000, 4_600) == 100_000


def test_l_abattement_deja_utilise_reduit_celui_du_rachat():
    r = imposer_rachat_av(
        valeur_contrat=180_000, primes_versees=140_000, montant_rachat=30_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026, abattement_deja_utilise=3_000,
    )
    assert r.abattement == 1_600.0


def test_le_moteur_complet_refuse_ce_qui_se_contredit():
    base = dict(valeur_contrat=100_000, primes_versees=80_000, montant_rachat=10_000,
                duree_contrat="plus_de_8_ans", annee_rachat=2026)
    assert imposer_rachat_av(**{**base, "montant_rachat": 120_000}) is None
    assert imposer_rachat_av(**{**base, "primes_avant_2017": 90_000}) is None
    assert imposer_rachat_av(**{**base, "primes_tous_contrats": 50_000}) is None
    assert imposer_rachat_av(**{**base, "duree_contrat": None}) is None
    assert imposer_rachat_av(**{**base, "annee_rachat": 2017}) is None


def test_l_exemple_du_bofip_230_avec_les_produits_du_releve():
    """BOI-RPPM-RCM-20-15, § 230 : 100 000 de primes avant le 27/09/2017, 250 000 après, 15 000 de
    produits attachés aux primes récentes : 15 000 x (150 000 - 100 000) / 250 000 = 3 000 à 7,5
    %, 12 000 à 12,8 %. Rachat total d'un contrat de 370 000 dont 5 000 de produits anciens
    (relevé de l'assureur) : l'abattement de 4 600 s'impute sur eux d'abord (§ 287), 400 restent
    au prélèvement libératoire de 7,5 % (30) ; 3 000 x 7,5 % + 12 000 x 12,8 % = 225 + 1 536.
    Impôt : 1 791.
    """
    r = imposer_rachat_av(
        valeur_contrat=370_000, primes_versees=350_000, montant_rachat=370_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026, primes_avant_2017=100_000,
        produits_avant_2017_contrat=5_000,
    )
    assert r.produits_apres_2017 == 15_000.0
    assert r.imposable_avant_2017 == 400.0
    assert r.imposable_taux_reduit == 3_000.0
    assert r.imposable_taux_plein == 12_000.0
    assert r.impot_forfaitaire == 1_791.0


def test_un_foyer_couple_a_l_abattement_de_l_imposition_commune():
    """Un foyer « couple » (mariage, Pacs) est en imposition commune, l'abattement est de 9 200 EUR
    (art. 125-0 A, I, 1° du CGI ; service-public F15274).
    """
    r = imposer_rachat_av(
        valeur_contrat=200_000, primes_versees=150_000, montant_rachat=40_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026, couple=False,
        revenu_imposable=60_000, nombre_parts=2, situation="couple", annee_revenus=2025,
    )
    assert r.abattement == 9_200.0
    assert r.impot_forfaitaire == 60.0
    seul = imposer_rachat_av(
        valeur_contrat=200_000, primes_versees=150_000, montant_rachat=40_000,
        duree_contrat="plus_de_8_ans", annee_rachat=2026, couple=False,
        revenu_imposable=30_000, nombre_parts=1, situation="celibataire", annee_revenus=2025,
    )
    assert seul.abattement == 4_600.0
    assert seul.impot_forfaitaire == 405.0
