"""Cas chiffrés à la main. Sources : LFSS 2026 (loi 2025-1403, art. 12) ; Livret A 1,70 % (arrêté du
28/07/2026) ; rachat d'assurance-vie, art. 125-0 A et 200 A du CGI, BOI-RPPM-RCM-20-10-20-50.
"""

from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.budget import calculer_budget
from calculateurs_charlie.boite_a_outils.calculs_epargne import calcul_assurance_vie, calcul_rachat_av
from calculateurs_charlie.boite_a_outils.enveloppes import comparer_enveloppes
from calculateurs_charlie.boite_a_outils.epargne import projeter_epargne
from calculateurs_charlie.fiscalite.assurance_vie_rachat import imposer_rachat_av
from calculateurs_charlie.fiscalite.epargne_reglementee import livret_en_vigueur
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux


@pytest.mark.parametrize(
    "annee, assiette, taux",
    [
        (2026, "placement", 18.6),
        (2026, "patrimoine", 18.6),
        (2026, "assurance_vie", 17.2),
        (2026, "revenus_fonciers", 17.2),
        (2026, "pv_immobiliere", 17.2),
        (2025, "placement", 17.2),
        (2025, "patrimoine", 18.6),
        (2024, "patrimoine", 17.2),
    ],
)
def test_les_prelevements_sociaux_par_assiette_et_par_millesime(annee, assiette, taux):
    assert taux_prelevements_sociaux(annee, assiette) == taux


def test_les_livrets_au_1er_aout_2026():
    assert livret_en_vigueur("livret_a", date(2026, 10, 14)).taux_pct == 1.7
    assert livret_en_vigueur("lep", date(2026, 10, 14)).taux_pct == 2.5


_BUFFETT = dict(valeur_contrat=300_000, primes_versees=220_000, montant_rachat=50_000,
                annee_rachat=2026, duree_contrat="plus_de_8_ans", couple=True)


def test_rachat_d_un_couple_primes_recentes_au_dela_de_150_000():
    f = imposer_rachat_av(**_BUFFETT, primes_avant_2017=0)
    assert f.produits == pytest.approx(13_333.33, abs=1)
    # 150/220 des produits à 7,5 %, le reste à 12,8 % ; l'abattement de 9 200 EUR s'impute
    # d'abord sur la fraction à 7,5 % (BOI-RPPM-RCM-20-10-20-50, § 287-288).
    assert f.impot_forfaitaire == pytest.approx((13_333.33 - 9_200) * 0.128, abs=1)
    assert f.prelevements_sociaux == pytest.approx(13_333.33 * 0.172, abs=1)
    assert f.prelevement_a_la_source == pytest.approx(1_000, abs=1)


def test_rachat_d_un_couple_primes_d_avant_2017_au_liberatoire():
    f = imposer_rachat_av(**_BUFFETT, primes_avant_2017=220_000)
    assert f.impot_forfaitaire == pytest.approx((13_333.33 - 9_200) * 0.075, abs=1)


def test_rachat_d_un_contrat_de_cinq_ans_sans_abattement():
    f = imposer_rachat_av(valeur_contrat=120_000, primes_versees=100_000, montant_rachat=30_000,
                          annee_rachat=2026, duree_contrat="entre_4_et_8_ans", primes_avant_2017=0)
    assert f.produits == pytest.approx(5_000)
    assert f.abattement == 0
    assert f.impot_forfaitaire == pytest.approx(640)
    assert f.prelevements_sociaux == pytest.approx(860)


def test_le_seuil_de_150_000_se_juge_sur_tous_les_contrats():
    f = imposer_rachat_av(valeur_contrat=150_000, primes_versees=120_000, montant_rachat=50_000,
                          annee_rachat=2026, duree_contrat="plus_de_8_ans", primes_avant_2017=0,
                          primes_tous_contrats=200_000, primes_avant_2017_tous_contrats=100_000)
    assert f.impot_forfaitaire == pytest.approx((5_000 - 4_600) * 0.075 + 5_000 * 0.128, abs=0.01)


def test_primes_anciennes_la_voie_forfaitaire_est_le_liberatoire_pas_le_pfu():
    p = calcul_rachat_av(
        {**_BUFFETT, "primes_apres_septembre_2017": False, "revenu_imposable": 80_000,
         "situation": "couple", "enfants": 2},
        annee_du_jour=2026,
    )
    ligne = next(l for l in p.lecture if "Au barème du foyer" in l)
    assert "prélèvement libératoire de 7,5 %" in ligne
    assert "PFU" not in ligne


def test_l_annee_des_revenus_en_cours_ne_refuse_pas_le_calcul():
    p = calcul_assurance_vie(
        {"valeur_initiale": 200_000, "duree_ans": 10, "rendement_fonds_euros_pct": 3,
         "annee_depart": 2026, "taux_conversion_pct": 4, "age_au_terme": 65,
         "revenu_imposable": 50_000, "situation": "couple", "annee_revenus": 2099},
        annee_du_jour=2026,
    )
    assert any("pas encore publié" in a for a in p.avertissements)


def test_300_euros_par_mois_pendant_20_ans_a_4_pour_cent():
    r = projeter_epargne(capital_initial=0, versement_mensuel=300, taux_annuel_pct=4, duree_ans=20)
    m = 1.04 ** (1 / 12) - 1
    attendu = 300 * ((1 + m) ** 240 - 1) / m * (1 + m)
    assert r.capital_final == pytest.approx(attendu, abs=0.01)


def test_les_frais_d_entree_et_de_gestion_sont_preleves_comme_ils_se_disent():
    r = projeter_epargne(capital_initial=10_000, versement_mensuel=300, taux_annuel_pct=4,
                         duree_ans=20, frais_entree_pct=2, frais_gestion_pct=0.85)
    m = 1.04 ** (1 / 12) - 1
    g = (1 - 0.0085) ** (1 / 12)
    c = 9_800.0
    for _ in range(240):
        c = (c + 294) * (1 + m) * g
    assert r.capital_final == pytest.approx(c, abs=0.01)
    assert r.frais_entree_total == pytest.approx(0.02 * 82_000, abs=0.01)


def test_50_000_euros_sur_10_ans_a_tmi_30():
    r = comparer_enveloppes(capital_initial=50_000, versement_mensuel=0, duree_ans=10,
                            rendement_pct=5, annee=2026, jour_livrets=date(2026, 10, 14),
                            tmi_pct=30)
    lignes = {l.cle: l for l in r.lignes}
    gains = 50_000 * 1.05 ** 10 - 50_000
    assert lignes["pea"].fiscalite_sortie == pytest.approx(gains * 0.186, abs=0.05)
    assert lignes["compte_titres"].fiscalite_sortie == pytest.approx(gains * 0.314, abs=0.05)
    per = next(l for l in r.lignes if l.cle.startswith("per"))
    assert per.economie_entree == pytest.approx(4_710 * 0.30, abs=0.01)


def test_budget_d_un_foyer_avec_credit_immobilier():
    r = calculer_budget(
        {"salaires": 6_500, "revenus_fonciers": 900, "impot_revenu": 450, "taxe_fonciere": 150,
         "credit_residence_principale": 1_600, "credit_consommation": 250, "energie": 180,
         "assurance_habitation": 40, "alimentation": 900, "telecoms": 80, "sante": 120,
         "scolarite_garde": 300, "loisirs": 300, "vacances": 250, "carburant": 200,
         "assurance_auto": 80, "epargne_assurance_vie": 300, "epargne_livrets": 200},
        personnes_foyer=4, epargne_disponible=20_000,
    )
    assert r.reste_a_vivre == pytest.approx(7_400 - 3_250)
    assert r.capacite_epargne == pytest.approx(2_500)
    assert r.taux_endettement_pct == pytest.approx(25.0)
    assert r.disponible_residuel == pytest.approx(2_000)
