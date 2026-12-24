import pytest

from calculateurs_charlie.boite_a_outils.assurance_vie import projeter_assurance_vie
from calculateurs_charlie.boite_a_outils.presentation_epargne import presenter_assurance_vie


def test_le_fonds_en_euros_paie_ses_prelevements_sociaux_chaque_annee():
    r = projeter_assurance_vie(
        valeur_initiale=100_000, duree_ans=2, annee_depart=2026,
        rendement_fonds_euros_pct=3.0,
    )
    assert r.lignes[0].prelevements_sociaux_fil_de_l_eau == pytest.approx(516.0, abs=0.01)
    assert r.lignes[0].valeur == pytest.approx(102_484.0, abs=0.01)
    assert r.valeur_finale == pytest.approx(105_029.70, abs=0.02)
    assert r.rachat_total.produits == 5_030.0
    assert r.rachat_total.prelevements_sociaux == 0.0
    assert r.rachat_total.impot_forfaitaire == 644.0
    assert r.rachat_total.net_percu == 104_386.0


def test_les_unites_de_compte_paient_leurs_prelevements_a_la_sortie():
    r = projeter_assurance_vie(
        valeur_initiale=100_000, duree_ans=1, annee_depart=2026,
        rendement_unites_compte_pct=5.0, part_unites_compte_pct=100,
        frais_gestion_unites_compte_pct=1.0,
    )
    assert r.valeur_finale == pytest.approx(103_950.0, abs=0.01)
    assert r.total_prelevements_fil_de_l_eau == 0.0
    assert r.rachat_total.impot_forfaitaire == 506.0
    assert r.rachat_total.prelevements_sociaux == 679.0
    assert r.rachat_total.net_percu == 102_765.0


def test_les_frais_d_entree_d_un_contrat_neuf_se_paient_sur_le_versement_initial():
    r = projeter_assurance_vie(
        valeur_initiale=100_000, duree_ans=1, annee_depart=2026, frais_entree_pct=3.0,
    )
    assert r.valeur_finale == pytest.approx(97_000.0)
    assert r.lignes[0].frais_entree == pytest.approx(3_000.0)
    r = projeter_assurance_vie(
        valeur_initiale=100_000, primes_initiales=90_000, anciennete_initiale_ans=5,
        duree_ans=1, annee_depart=2026, frais_entree_pct=3.0,
    )
    assert r.valeur_finale == pytest.approx(100_000.0)


def test_le_rachat_optimise_ne_coute_aucun_impot_sur_le_revenu():
    r = projeter_assurance_vie(
        valeur_initiale=300_000, primes_initiales=200_000, anciennete_initiale_ans=10,
        duree_ans=3, annee_depart=2026, rendement_unites_compte_pct=4.0,
        part_unites_compte_pct=100, mode_rachat="optimise_abattement",
    )
    for ligne in r.lignes:
        assert ligne.rachat_brut > 0
        assert ligne.fiscalite_rachat == pytest.approx(791.0, abs=1.0)


def test_avant_huit_ans_aucun_rachat_optimise():
    r = projeter_assurance_vie(
        valeur_initiale=100_000, duree_ans=5, annee_depart=2026,
        rendement_fonds_euros_pct=2.0, mode_rachat="optimise_abattement",
    )
    assert r.total_rachats_bruts == 0.0
    lecture = " ".join(presenter_assurance_vie(r).lecture)
    assert "huit ans" in lecture


def test_le_reequilibrage_paie_ses_frais_d_arbitrage():
    r = projeter_assurance_vie(
        valeur_initiale=100_000, duree_ans=1, annee_depart=2026,
        rendement_fonds_euros_pct=0.0, rendement_unites_compte_pct=10.0,
        part_unites_compte_pct=50, reequilibrage_annuel=True, frais_arbitrage_pct=1.0,
    )
    assert r.lignes[0].frais_arbitrage == pytest.approx(25.0, abs=0.01)
    assert r.lignes[0].valeur_unites_compte == pytest.approx(r.lignes[0].valeur_fonds_euros, abs=0.01)


def test_la_sortie_en_rente_passe_par_le_moteur_de_la_rente_viagere():
    r = projeter_assurance_vie(
        valeur_initiale=200_000, duree_ans=1, annee_depart=2026,
        taux_conversion_pct=4.0, age_au_terme=65, revenu_imposable=30_000,
        situation="couple", nombre_parts=2, annee_revenus=2025,
    )
    assert r.rente_annuelle_brute == pytest.approx(8_000.0)
    assert r.rente.fraction_imposable_pct == 40.0
    assert r.rente.part_imposable == 3_200.0


def test_les_refus():
    assert projeter_assurance_vie(valeur_initiale=None, duree_ans=5, annee_depart=2026) is None
    assert projeter_assurance_vie(valeur_initiale=1_000, duree_ans=5, annee_depart=2017) is None
    assert projeter_assurance_vie(
        valeur_initiale=1_000, duree_ans=5, annee_depart=2026, part_unites_compte_pct=120
    ) is None
    assert projeter_assurance_vie(
        valeur_initiale=1_000, duree_ans=5, annee_depart=2026, mode_rachat="montant_fixe"
    ) is None


def test_le_denouement_en_rente_paie_les_prelevements_des_unites_de_compte():
    """100 000 en unités de compte à 5 %, un an : 105 000, dont 5 000 de produits jamais soumis. Au
    dénouement en rente : 17,2 % de 5 000 = 860 (art. L136-7, II, 3° du code de la sécurité
    sociale), pas d'impôt sur le revenu (art. 125-0 A, I). Capital converti 104 140 ; rente au
    taux de 4 % : 4 165,60.
    """
    r = projeter_assurance_vie(
        valeur_initiale=100_000, duree_ans=1, annee_depart=2026,
        rendement_unites_compte_pct=5.0, part_unites_compte_pct=100, taux_conversion_pct=4.0,
    )
    assert r.prelevements_a_la_conversion == pytest.approx(860.0, abs=0.01)
    assert r.capital_converti == pytest.approx(104_140.0, abs=0.01)
    assert r.rente_annuelle_brute == pytest.approx(4_165.60, abs=0.01)


def test_un_foyer_couple_rachete_sous_l_abattement_de_l_imposition_commune():
    """Contrat de 200 000 dont 150 000 de primes, huit ans : 25 % de produits, 36 800 rachetés sous
    l'abattement (18 400 pour une personne seule) ; les 1 582 (791) sont les prélèvements sociaux,
    17,2 % des 9 200 (4 600) de produits.
    """
    base = dict(valeur_initiale=200_000, primes_initiales=150_000, anciennete_initiale_ans=8,
                duree_ans=1, annee_depart=2026, mode_rachat="optimise_abattement")
    couple = projeter_assurance_vie(**base, couple=False, situation="couple")
    assert couple.lignes[0].rachat_brut == 36_800.0
    assert couple.lignes[0].fiscalite_rachat == 1_582.0
    seul = projeter_assurance_vie(**base, situation="celibataire")
    assert seul.lignes[0].rachat_brut == 18_400.0
