import pytest

from calculateurs_charlie.boite_a_outils.calculs_epargne import (
    RefusCalcul,
    calcul_assurance_vie,
    calcul_epargne,
    calcul_per_sortie,
    calcul_rachat_av,
)


def test_le_rachat_sans_date_des_primes_suppose_le_cas_courant_et_le_dit():
    p = calcul_rachat_av(
        {"valeur_contrat": 180_000, "primes_versees": 140_000, "montant_rachat": 30_000,
         "duree_contrat": "plus_de_8_ans"},
        annee_du_jour=2026,
    )
    assert any("27/09/2017" in a for a in p.avertissements)
    assert any("2026" in a for a in p.avertissements)


def test_le_rachat_total_et_le_rachat_sous_l_abattement():
    base = {"valeur_contrat": 200_000, "primes_versees": 150_000, "duree_contrat": "plus_de_8_ans",
            "annee_rachat": 2026, "primes_apres_septembre_2017": True}
    total = calcul_rachat_av({**base, "mode": "total"}, annee_du_jour=2026)
    assert total.kpis[0].libelle == "Rachat total"
    opti = calcul_rachat_av({**base, "mode": "optimise_abattement"}, annee_du_jour=2026)
    assert "18" in opti.kpis[0].valeur and "400" in opti.kpis[0].valeur
    with pytest.raises(RefusCalcul):
        calcul_rachat_av({**base, "mode": "optimise_abattement", "duree_contrat": "moins_de_4_ans"},
                         annee_du_jour=2026)


def test_le_rachat_nomme_ce_qui_manque():
    with pytest.raises(RefusCalcul) as e:
        calcul_rachat_av({"montant_rachat": 10_000}, annee_du_jour=2026)
    assert "valeur de rachat" in e.value.motif and "ancienneté" in e.value.motif


def test_l_epargne_par_objectif():
    p = calcul_epargne({"taux_annuel_pct": 0, "duree_ans": 10, "objectif_capital": 24_000})
    assert p.kpis[0].libelle == "Versement mensuel nécessaire"


def test_l_assurance_vie_sans_rendement_previent():
    p = calcul_assurance_vie({"valeur_initiale": 50_000, "duree_ans": 5}, annee_du_jour=2026)
    assert any("rendement nul" in a for a in p.avertissements)


def test_la_sortie_du_per_projette_puis_sort():
    p = calcul_per_sortie({
        "valeur_per": 50_000, "versements_deduits": 40_000, "versement_annuel": 5_000,
        "duree_ans": 10, "rendement_pct": 3, "revenu_imposable": 40_000,
        "situation": "celibataire", "annee_revenus": 2025, "taux_conversion_pct": 4.5,
        "age_liquidation": 64,
    })
    titres = [t.titre for t in p.tableaux]
    assert "L'épargne jusqu'à la sortie" in titres
    assert "La sortie en rente viagère" in titres
    with pytest.raises(RefusCalcul) as e:
        calcul_per_sortie({"valeur_per": 50_000})
    assert "versements déduits" in e.value.motif and "revenu imposable" in e.value.motif


def test_un_capital_seul_se_projette_sans_versement():
    p = calcul_epargne({"capital_initial": 50_000, "taux_annuel_pct": 4, "duree_ans": 10})
    assert p.kpis


def test_un_foyer_couple_rachete_sous_l_abattement_de_l_imposition_commune():
    p = calcul_rachat_av(
        {"valeur_contrat": 200_000, "primes_versees": 150_000, "duree_contrat": "plus_de_8_ans",
         "annee_rachat": 2026, "primes_apres_septembre_2017": True, "couple": False,
         "situation": "couple", "mode": "optimise_abattement"},
        annee_du_jour=2026,
    )
    assert "36" in p.kpis[0].valeur and "800" in p.kpis[0].valeur


def test_les_primes_non_datees_ne_passent_pas_en_anciennes_en_silence():
    from calculateurs_charlie.boite_a_outils.calculs_epargne import HYPOTHESE_PRIMES_RECENTES, calcul_rachat_av

    base = {"valeur_contrat": 300_000, "primes_versees": 218_900, "montant_rachat": 50_000,
            "duree_contrat": "plus_de_8_ans", "annee_rachat": 2026}
    vide = calcul_rachat_av(dict(base), annee_du_jour=2026)
    assert HYPOTHESE_PRIMES_RECENTES in vide.hypotheses
    non = calcul_rachat_av({**base, "primes_apres_septembre_2017": "non"}, annee_du_jour=2026)
    assert non.kpis != vide.kpis and HYPOTHESE_PRIMES_RECENTES not in non.hypotheses
    oui = calcul_rachat_av({**base, "primes_apres_septembre_2017": "oui"}, annee_du_jour=2026)
    assert oui.kpis == calcul_rachat_av({**base, "primes_apres_septembre_2017": True}, annee_du_jour=2026).kpis
