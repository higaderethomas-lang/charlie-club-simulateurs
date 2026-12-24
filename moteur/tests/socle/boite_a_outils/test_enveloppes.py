from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.calculs_epargne import RefusCalcul, calcul_enveloppes
from calculateurs_charlie.boite_a_outils.enveloppes import comparer_enveloppes

JOUR = date(2026, 10, 8)


def _lignes(**kw):
    r = comparer_enveloppes(annee=2026, jour_livrets=JOUR, **kw)
    return r, {l.cle: l for l in r.lignes}


def test_a_rendement_nul_aucune_enveloppe_de_marche_n_est_imposee():
    r, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=10, rendement_pct=0.0,
                   tmi_pct=30, tmi_retraite_pct=30, plafond_per=10_000)
    for cle in ("pea", "compte_titres", "assurance_vie"):
        assert l[cle].fiscalite_sortie == 0.0
        assert l[cle].net_terme == pytest.approx(10_000.0)
    assert l["per"].economie_entree == 3_000.0
    assert l["per"].net_terme == pytest.approx(7_000.0)


def test_pea_compte_titres_et_assurance_vie_sur_un_an_de_gains_connus():
    r, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=8, rendement_pct=10.0)
    assert l["pea"].capital_terme == pytest.approx(21_435.89, abs=0.01)
    assert l["pea"].fiscalite_sortie == pytest.approx(2_127.08, abs=0.01)
    assert l["compte_titres"].fiscalite_sortie == pytest.approx(3_590.87, abs=0.01)
    assert l["assurance_vie"].fiscalite_sortie == pytest.approx(2_480.0, abs=1.0)
    assert r.meilleure == "pea"


def test_le_pea_de_moins_de_cinq_ans_paie_aussi_l_impot():
    _, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=4, rendement_pct=5.0)
    gains = l["pea"].gains
    assert l["pea"].fiscalite_sortie == pytest.approx(gains * 0.314, abs=0.01)


def test_le_livret_a_prend_son_taux_reglemente_et_ne_recoit_que_son_plafond():
    """Livret A : 22 950 EUR au plus (art. R221-2 du code monétaire et financier)."""
    r, l = _lignes(capital_initial=30_000, versement_mensuel=0, duree_ans=1, rendement_pct=5.0)
    assert l["livret_a"].taux_pct == 1.7
    assert l["livret_a"].verse == 22_950.0
    assert l["livret_a"].hors_plafond == 7_050.0
    assert l["livret_a"].net_terme == pytest.approx(22_950 * 1.017, abs=0.01)
    assert any("Livret A" in a and "7\u202f050" in a for a in r.avertissements)


def test_le_pea_ne_recoit_que_150_000_et_ne_se_classe_pas_au_dela():
    """PEA : 150 000 EUR de versements au plus (art. L221-30 du code monétaire et financier)."""
    r, l = _lignes(capital_initial=160_000, versement_mensuel=0, duree_ans=10, rendement_pct=5.0,
                   tmi_pct=41, tmi_retraite_pct=41)
    assert l["pea"].verse == 150_000.0
    assert l["pea"].hors_plafond == 10_000.0
    assert l["pea"].capital_terme == pytest.approx(150_000 * 1.05 ** 10, abs=0.05)
    assert r.meilleure not in ("pea", "livret_a")
    assert l[r.meilleure].hors_plafond == 0.0
    assert any(a.startswith("PEA : ") and "10\u202f000" in a for a in r.avertissements)


def test_les_versements_mensuels_s_arretent_au_plafond_du_pea():
    r, l = _lignes(capital_initial=0, versement_mensuel=1_000, duree_ans=10, rendement_pct=0.0,
                   verse_pea=100_000)
    assert l["pea"].verse == 50_000.0
    assert l["pea"].hors_plafond == 70_000.0
    assert r.meilleure != "pea"


def test_un_livret_a_deja_plein_sort_de_la_comparaison():
    r, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=5, rendement_pct=3.0,
                   solde_livret_a=22_950)
    assert "livret_a" not in l
    assert any("déjà au plafond" in a and "Livret A" in a for a in r.avertissements)
    _, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=1, rendement_pct=3.0,
                   solde_livret_a=20_000)
    assert l["livret_a"].verse == 2_950.0


def test_sous_les_plafonds_toute_enveloppe_se_classe():
    r, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=8, rendement_pct=10.0)
    assert all(x.hors_plafond == 0 for x in l.values())
    assert r.meilleure == "pea"


def test_le_tableau_dit_le_verse_de_chaque_enveloppe():
    p = calcul_enveloppes(
        {"capital_initial": 160_000, "duree_ans": 10, "rendement_pct": 5, "solde_livret_a": 22_950},
        jour=JOUR,
    )
    lignes = {l[0]: l for l in p.tableau.lignes}
    assert "Livret A" not in lignes
    assert lignes["PEA"][1].replace("\u202f", " ").startswith("150 000")
    assert "PEA" not in p.kpis[1].libelle


def test_sans_tranche_le_per_ne_se_chiffre_pas_et_le_dit():
    r, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=10, rendement_pct=3.0)
    assert "per" not in l
    assert any("PER" in a for a in r.avertissements)


def test_le_calcul_nomme_ce_qui_manque():
    with pytest.raises(RefusCalcul) as e:
        calcul_enveloppes({"versement_mensuel": 300}, jour=JOUR)
    assert "durée" in e.value.motif and "rendement" in e.value.motif
    p = calcul_enveloppes(
        {"versement_mensuel": 300, "duree_ans": 15, "rendement_pct": 4, "tmi_pct": "30"}, jour=JOUR
    )
    assert p.tableau is not None and len(p.tableau.lignes) == 5


def test_le_per_ne_deduit_que_dans_le_plafond():
    r, l = _lignes(capital_initial=200_000, versement_mensuel=0, duree_ans=10, rendement_pct=4.0,
                   tmi_pct=41, tmi_retraite_pct=41)
    per = l["per"]
    assert per.economie_entree == pytest.approx(1_931.10, abs=0.01)
    gains = per.capital_terme - 200_000
    assert per.fiscalite_sortie == pytest.approx(4_710 * 0.41 + gains * (12.8 + 18.6) / 100, abs=0.02)
    assert any("195\u202f290" in a and "plancher légal" in a for a in r.avertissements)
    _, l = _lignes(capital_initial=200_000, versement_mensuel=0, duree_ans=10, rendement_pct=4.0,
                   tmi_pct=41, tmi_retraite_pct=41, plafond_per=30_000)
    assert l["per"].economie_entree == pytest.approx(12_300.0)


def test_le_plafond_joue_chaque_annee_sur_les_versements_mensuels():
    r, l = _lignes(capital_initial=0, versement_mensuel=1_000, duree_ans=5, rendement_pct=0.0,
                   tmi_pct=30, tmi_retraite_pct=30, plafond_per=10_000)
    assert l["per"].economie_entree == pytest.approx(50_000 * 0.30)
    assert l["per"].fiscalite_sortie == pytest.approx(50_000 * 0.30)
    assert any("10\u202f000" in a for a in r.avertissements)


def test_la_sortie_du_per_se_refait_sur_le_foyer_saisi():
    from calculateurs_charlie.fiscalite.impot_revenu import millesimes_impot
    from calculateurs_charlie.fiscalite.per_sortie import simuler_sortie_per

    _, l = _lignes(capital_initial=10_000, versement_mensuel=0, duree_ans=10, rendement_pct=3.0,
                   tmi_pct=30, tmi_retraite_pct=30, plafond_per=10_000,
                   revenu_imposable_sortie=30_000)
    attendu = simuler_sortie_per(
        capital=l["per"].capital_terme, versements_deduits=10_000, versements_non_deduits=0,
        revenu_imposable=30_000, nombre_parts=1, situation="celibataire",
        annee_revenus=max(millesimes_impot()),
    ).capital_total.imposition
    assert l["per"].fiscalite_sortie == pytest.approx(attendu, abs=0.01)
    assert "refaite sur le foyer" in l["per"].note


def test_le_comparateur_lit_le_plafond_du_calculateur_per_pas_le_plancher():
    r, _ = _lignes(capital_initial=0, versement_mensuel=1_000, duree_ans=15, rendement_pct=4.0,
                   tmi_pct=30, statut_per="salarie", revenus_professionnels=87_000)
    assert r.plafond_per_annuel == 7_830.0
    assert any("7 830" in a for a in r.avertissements)
    r, _ = _lignes(capital_initial=0, versement_mensuel=1_000, duree_ans=15, rendement_pct=4.0,
                   tmi_pct=30)
    assert r.plafond_per_annuel == 4_710.0
    r, _ = _lignes(capital_initial=0, versement_mensuel=1_000, duree_ans=15, rendement_pct=4.0,
                   tmi_pct=30, statut_per="salarie", revenus_professionnels=87_000, plafond_per=9_000)
    assert r.plafond_per_annuel == 9_000.0


@pytest.mark.parametrize("statut", ["salarie", "tns"])
@pytest.mark.parametrize("revenus", [20_000, 87_000, 250_000, 600_000])
def test_le_plafond_du_comparateur_est_celui_du_calculateur_per(statut, revenus):
    from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction

    annee = 2025
    per = calculer_per_deduction(
        versement=1_000, statut=statut, revenus_professionnels=revenus, revenu_imposable=60_000,
        nombre_parts=1, situation="celibataire", annee_revenus=annee,
        avant_frais_professionnels=statut == "salarie",
    )
    r = comparer_enveloppes(
        capital_initial=0, versement_mensuel=500, duree_ans=10, rendement_pct=3.0, annee=annee,
        jour_livrets=JOUR, tmi_pct=30, statut_per=statut, revenus_professionnels=revenus,
    )
    assert round(r.plafond_per_annuel) == per.plafond_annuel


def test_un_statut_inconnu_se_refuse_avec_son_motif():
    with pytest.raises(RefusCalcul, match="statut"):
        calcul_enveloppes(
            {"versement_mensuel": 100, "duree_ans": 10, "rendement_pct": 3, "statut": "autre"},
            jour=JOUR,
        )
