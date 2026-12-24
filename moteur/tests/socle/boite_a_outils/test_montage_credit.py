import pytest

from calculateurs_charlie.boite_a_outils.amortissement import calculer_amortissement, derouler_pret
from calculateurs_charlie.boite_a_outils.montage_credit import (
    PretSecondaire,
    calculer_lissage,
    calculer_pret_relais,
)
from calculateurs_charlie.boite_a_outils.presentation_immobilier import presenter_lissage, presenter_relais
from calculateurs_charlie.boite_a_outils.ptz import calculer_ptz


def test_l_in_fine_paie_les_interets_puis_le_capital_au_terme():
    r = calculer_amortissement(capital=100_000, taux_annuel_pct=3.6, duree_mois=120, type_pret="in_fine")
    assert r.premiere_echeance == 300.0
    assert r.cout_interets == pytest.approx(36_000.0, abs=0.01)
    assert r.derniere_echeance == 100_300.0
    assert r.echeancier[0].capital_restant == 100_000.0 and r.echeancier[-1].capital_restant == 0.0
    r2 = calculer_amortissement(
        capital=100_000, taux_annuel_pct=3.6, duree_mois=120, type_pret="in_fine", revenus_mensuels=3_000
    )
    assert r2.taux_effort_pct == 10.0
    assert r.taeg_pct == pytest.approx(((1 + 0.003) ** 12 - 1) * 100, abs=0.01)


def test_le_differe_total_capitalise_les_interets():
    lignes = derouler_pret(
        capital=100_000, taux_annuel_pct=3.0, duree_mois=120, differe_mois=12, type_differe="total"
    )
    assert lignes[11][3] == pytest.approx(100_000 * 1.0025**12, abs=0.01)
    assert all(l[0] + l[1] + l[2] == pytest.approx(0.0, abs=1e-9) for l in lignes[:12])
    assert sum(l[1] for l in lignes) == pytest.approx(100_000, abs=0.05)
    r = calculer_amortissement(capital=100_000, taux_annuel_pct=3.0, duree_mois=120, differe_mois=12, type_differe="total")
    partiel = calculer_amortissement(capital=100_000, taux_annuel_pct=3.0, duree_mois=120, differe_mois=12)
    assert r.cout_interets > partiel.cout_interets


def test_le_lissage_rend_l_echeance_constante_de_la_formule_fermee():
    r = calculer_lissage(
        capital_principal=200_000, taux_principal_pct=3.5, duree_principal_mois=300,
        autres=(PretSecondaire(capital=50_000, taux_annuel_pct=0.0, duree_mois=180, differe_mois=60, type_differe="total"),),
        revenus_mensuels=5_000,
    )
    t = 0.035 / 12
    s = [0.0] * 60 + [50_000 / 180] * 180 + [0.0] * 60
    v = [(1 + t) ** -(m + 1) for m in range(300)]
    attendu = (200_000 + sum(x * w for x, w in zip(s, v))) / sum(v)
    assert r.echeance_lissee == pytest.approx(attendu, abs=0.01)
    assert r.lissage_complet
    assert [p.total for p in r.paliers] == [r.echeance_lissee] * 3
    assert r.taux_effort_pct == pytest.approx(attendu / 5_000 * 100, abs=0.1)
    assert presenter_lissage(r).tableau.lignes[0][0] == "Mois 1 à 60"


def test_le_relais_sort_du_taux_d_effort_hcsf_jusqu_a_80_pour_cent():
    """Bien estimé 300 000, 80 000 restant dus, quotité 70 % : relais de 210 000, 130 000
    disponibles ; quotité HCSF 130 000 / 220 000 = 59 % (art. 4 bis de la décision
    D-HCSF-2021-7 modifiée) : le relais sort du taux d'effort."""
    r = calculer_pret_relais(
        valeur_bien_vendu=300_000, prix_achat=450_000, capital_restant_du=80_000,
        taux_relais_pct=4.0, apport=20_000, frais_acquisition=35_000,
        taux_complementaire_pct=3.5, duree_complementaire_ans=20, revenus_mensuels=7_000,
    )
    assert (r.relais_brut, r.relais_disponible) == (210_000.0, 130_000.0)
    assert r.mensualite_relais == 700.0 and r.cout_relais == 8_400.0
    assert r.pret_complementaire == 485_000 - 20_000 - 130_000
    assert r.quotite_hcsf_pct == pytest.approx(59.1, abs=0.1)
    assert not r.relais_dans_effort_hcsf and r.effort_hcsf == r.effort_apres_relais
    haut = calculer_pret_relais(
        valeur_bien_vendu=300_000, prix_achat=450_000, quotite_pct=85, taux_relais_pct=4.0,
        frais_acquisition=35_000, taux_complementaire_pct=3.5, duree_complementaire_ans=20,
        revenus_mensuels=7_000,
    )
    assert haut.relais_dans_effort_hcsf and haut.effort_hcsf == haut.effort_pendant_relais
    franchise = calculer_pret_relais(
        valeur_bien_vendu=300_000, prix_achat=150_000, taux_relais_pct=4.0, mode_relais="franchise_totale",
        frais_acquisition=15_000,
    )
    assert franchise.a_rembourser_a_la_vente == pytest.approx(210_000 * (1 + 0.04 / 12) ** 12, abs=0.01)
    assert presenter_relais(r).kpis[0].valeur


def test_le_ptz_tranche_quotite_plafonds_et_zone():
    r = calculer_ptz(zone="a_abis", operation="neuf_collectif", personnes=2,
                     revenu_fiscal_reference=60_000, cout_operation=300_000, annee_offre=2026)
    assert (r.tranche, r.quotite_pct, r.cout_retenu, r.montant) == (4, 20.0, 225_000, 45_000.0)
    assert (r.differe_ans, r.remboursement_ans, r.mensualite_differe) == (0, 10, 375.0)
    r = calculer_ptz(zone="b1", operation="neuf_individuel", personnes=1,
                     revenu_fiscal_reference=10_000, cout_operation=450_000, annee_offre=2026)
    assert not r.eligible and r.ressources_retenues == 50_000.0
    r = calculer_ptz(zone="b1", operation="ancien_travaux", personnes=2,
                     revenu_fiscal_reference=20_000, cout_operation=150_000, annee_offre=2026)
    assert not r.eligible and "B2 et C" in r.motif
    assert not calculer_ptz(zone="c", operation="neuf_individuel", personnes=1, revenu_fiscal_reference=1,
                            cout_operation=100_000, annee_offre=2028).eligible


def test_le_pret_en_cours_au_dela_du_relais_reste_du_a_la_vente():
    r = calculer_pret_relais(
        valeur_bien_vendu=300_000, prix_achat=400_000, capital_restant_du=250_000, quotite_pct=70,
        taux_relais_pct=4, apport=0, frais_acquisition=30_000, taux_complementaire_pct=3.5,
        duree_complementaire_ans=20,
    )
    assert r.relais_disponible == 0 and r.crd_au_dela_du_relais == 40_000
    assert r.reste_a_la_vente == 50_000
    assert r.pret_complementaire == 430_000
    p = presenter_relais(r)
    assert any("40 000" in a for a in p.avertissements)
    assert not any("soldent le prêt en cours" in l for l in p.lecture)
