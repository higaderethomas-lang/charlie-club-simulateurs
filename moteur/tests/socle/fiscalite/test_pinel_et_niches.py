from datetime import date

import pytest
from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.fiscalite.ifi import calculer_ifi
from calculateurs_charlie.fiscalite.pinel import calculer_pinel
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 16)


def test_profil_2_pinel_outre_mer_au_chiffre_de_reference():
    r = calculer_pinel(
        date_investissement=date(2021, 3, 1), prix_de_revient=268_000, annee=2025, outre_mer=True,
    )
    assert r.taux_initial_pct == 23.0
    assert r.reduction_annee == 10_273
    assert (r.annee_debut, r.annee_fin) == (2021, 2026)


def test_pinel_plafonds_au_m2_et_a_300_000():
    r = calculer_pinel(
        date_investissement=date(2024, 5, 1), prix_de_revient=260_000, annee=2025,
        engagement_initial_ans=9, surface_habitable=40,
    )
    assert r.base == 220_000 and r.limite == "m2"
    assert r.taux_initial_pct == 12.0  # 2024, neuf ans (BOI-IR-RICI-360-30-10 § 211)
    assert r.reduction_annee == round(220_000 * 0.12 / 9)
    plafonne = calculer_pinel(
        date_investissement=date(2020, 5, 1), prix_de_revient=350_000, annee=2025,
        plafond_deja_utilise=100_000,
    )
    assert plafonne.base == 200_000 and plafonne.limite == "300 000"


def test_pinel_prorogations_et_millesimes():
    r = calculer_pinel(date_investissement=date(2016, 1, 10), prix_de_revient=300_000, annee=2023, prorogations=2)
    assert r.taux_total_pct == 21.0 and r.annee_fin == 2027
    assert r.reduction_annee == 6_000
    assert calculer_pinel(date_investissement=date(2023, 6, 1), prix_de_revient=200_000, annee=2025).taux_initial_pct == 10.5
    assert calculer_pinel(
        date_investissement=date(2023, 6, 1), prix_de_revient=200_000, annee=2025, pinel_plus=True,
    ).taux_initial_pct == 12.0
    vefa = calculer_pinel(
        date_investissement=date(2022, 3, 1), prix_de_revient=200_000, annee=2023, date_achevement=date(2024, 2, 1),
    )
    assert vefa.annee_debut == 2024 and vefa.reduction_annee == 0
    assert calculer_pinel(date_investissement=date(2025, 2, 1), prix_de_revient=200_000, annee=2025) is None
    assert calculer_pinel(date_investissement=date(2020, 2, 1), prix_de_revient=200_000, annee=2025, prorogations=2,
                          engagement_initial_ans=9) is None


def test_lmnp_la_grille_tient_dans_les_fourchettes_du_bofip():
    """BOI-ANNX-000115 (13/10/2014), colonne Logements : gros œuvre plus de 50 ans, 40 à 50 % ;
    façades et étanchéité 20 à 50 ans, 5 à 20 % ; installations générales et techniques 15 à 30
    ans, 20 à 30 % ; agencements 5 à 15 ans, 20 à 25 %."""
    from calculateurs_charlie.fiscalite.lmnp_amortissement import COMPOSANTS

    fourchettes = [((40, 50), (50, None)), ((5, 20), (20, 50)), ((20, 30), (15, 30)), ((20, 25), (5, 15))]
    assert len(COMPOSANTS) == len(fourchettes)
    for (_, part, duree), ((pmin, pmax), (dmin, dmax)) in zip(COMPOSANTS, fourchettes):
        assert pmin <= part <= pmax
        assert duree > dmin if dmax is None else dmin <= duree <= dmax
    assert sum(part for _, part, _ in COMPOSANTS) == 100.0


def test_profil_1_ifi_depuis_la_fiche_taxes_foncieres_au_passif():
    f = FicheClient.model_validate({
        "patrimoine_immobilier": [
            {"nature": "residence_principale", "valeur_estimee": 1_400_000, "date_acquisition": "2012-06-01"},
            {"nature": "locatif", "valeur_estimee": 450_000, "date_acquisition": "2015-03-01", "taxe_fonciere_annuelle": 1_800},
            {"nature": "locatif", "valeur_estimee": 220_000, "date_acquisition": "2019-09-01", "taxe_fonciere_annuelle": 900},
            {"nature": "parts_sci", "valeur_estimee": 600_000},
        ],
        "passif": [
            {"type": "immobilier", "capital_initial": 600_000, "date_debut": "2018-07-01", "date_fin": "2038-06-01", "taux_nominal": 1.6},
            {"type": "immobilier", "capital_initial": 300_000, "date_debut": "2015-04-01", "date_fin": "2035-03-01", "taux_nominal": 2.1},
        ],
    })
    p = preremplir(f, jour=JOUR)["ifi"]
    valeurs = {k: v.valeur for k, v in p.valeurs.items()}
    assert valeurs["dettes"] == pytest.approx(550_609, abs=1)
    assert "taxes foncières" in p.valeurs["dettes"].detail
    r = calculer_ifi(**valeurs)
    assert r.ifi_theorique_deduit == 5_296 and r.impot_du == 5_259


def test_profil_3_ifi_depuis_la_fiche_ecart_explique():
    f = FicheClient.model_validate({"patrimoine_immobilier": [
        {"nature": "residence_principale", "valeur_estimee": 1_500_000, "date_acquisition": "1990-05-10"},
        {"nature": "locatif", "valeur_estimee": 1_200_000, "mode_detention": "Usufruit", "taxe_fonciere_annuelle": 2_800},
        {"nature": "locatif", "valeur_estimee": 700_000, "date_acquisition": "2005-01-01"},
        {"nature": "locatif", "valeur_estimee": 500_000, "date_acquisition": "2010-01-01"},
    ]})
    valeurs = {k: v.valeur for k, v in preremplir(f, jour=JOUR)["ifi"].valeurs.items()}
    assert valeurs["autres_biens"] == 2_400_000 and valeurs["dettes"] == 2_800
    r = calculer_ifi(**valeurs)
    assert r.actif_imposable == 3_450_000
    assert (r.ifi_theorique_deduit, r.impot_du) == (20_162, 19_960)
