from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.budget import calculer_budget, cles_de_la_grille
from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.boite_a_outils.presentation import presenter_budget
from calculateurs_charlie.boite_a_outils.projection import lecture_projection, projeter_depuis_formulaire
from calculateurs_charlie.fiscalite.revenu_du_foyer import taux_d_endettement_pct
from calculateurs_charlie.schemas.fiche_client import FicheClient


def _lisible(texte: str) -> str:
    return texte.replace("\u202f", " ").replace("\xa0", " ")

JOUR = date(2026, 10, 4)


def _c(valeur, statut="valide"):
    return {"valeur": valeur, "statut": statut}


def _foyer(**remplacements) -> FicheClient:
    sections = {
        "personne_1": {"date_naissance": _c("1978-05-12")},
        "personne_2": {"date_naissance": _c("1980-02-03")},
        "situation_familiale": {
            "situation_matrimoniale": _c("Marié(e)"),
            "personnes_a_charge": _c(0),
        },
        "situation_professionnelle_1": {"statut": _c("Salarié(e)")},
        "situation_professionnelle_2": {"statut": _c("Salarié(e)")},
        "revenus": {
            "salaires_personne_1": _c(68000.0),
            "salaires_personne_2": _c(45000.0),
            "revenus_fonciers": _c(12000.0),
            "revenu_brut_global": _c(113700.0),
            "impot_net": _c(17164.0),
            "annee_reference": _c(2025),
        },
        "patrimoine_immobilier": [
            {"nature": "scpi", "valeur_estimee": 49050.0, "revenus_locatifs_annuels": 2940.0}
        ],
        "passif": [
            {
                "type": "immobilier",
                "capital_restant_du": 323871.0,
                "date_capital_restant_du": "2026-10-01",
                "mensualite": 2117.42,
                "mensualite_hors_assurance": 2029.92,
                "cout_assurance_mensuel": 87.5,
                "taux_nominal": 3.2,
                "date_debut": "2022-01-05",
                "date_fin": "2041-12-05",
            }
        ],
    }
    sections.update(remplacements)
    return FicheClient.model_validate(sections)


def _plat(texte: str) -> str:
    return texte.replace("\u202f", " ").replace("\xa0", " ")


def _budget_prerempli(fiche: FicheClient):
    valeurs = {c: v.valeur for c, v in preremplir(fiche, jour=JOUR)["budget"].valeurs.items()}
    return calculer_budget(
        {cle: valeurs.get(cle) for cle in cles_de_la_grille()},
        personnes_foyer=valeurs.get("personnes_foyer"),
        epargne_disponible=valeurs.get("epargne_disponible"),
        revenu_annuel_foyer=valeurs.get("revenu_annuel_foyer"),
    )


def test_le_taux_d_endettement_se_calcule_sur_le_revenu_annuel_du_foyer():
    budget = preremplir(_foyer(), jour=JOUR)["budget"]
    assiette = budget.valeurs["revenu_annuel_foyer"]
    assert assiette.valeur == 125000.0
    assert "somme des revenus détaillés" in assiette.detail and "bilan" in assiette.detail
    r = _budget_prerempli(_foyer())
    bilan = taux_d_endettement_pct(2117.42 * 12, 125000.0)
    assert r.taux_endettement_pct == round(bilan, 1) == 20.3
    assert r.assiette_du_foyer and r.assiette_endettement == 125000.0
    assert round(r.revenus * 12) == 115940
    p = presenter_budget(r)
    assert any("125 000" in _plat(h) and "Taux d'endettement" in h for h in p.hypotheses)
    assert any("20,3 %" in ligne and "revenu annuel du foyer" in ligne for ligne in p.lecture)


def test_sans_avis_les_postes_ne_font_pas_l_assiette_du_foyer():
    fiche = _foyer(
        revenus={"salaires_personne_1": _c(68000.0), "salaires_personne_2": _c(45000.0)}
    )
    budget = preremplir(fiche, jour=JOUR)["budget"]
    assert "revenu_annuel_foyer" not in budget.valeurs
    assert "l'avis d'imposition de l'année n'est pas au dossier" in budget.non_repris["revenu_annuel_foyer"]


def test_sans_revenu_du_foyer_le_taux_se_dit_sur_les_revenus_du_budget():
    r = calculer_budget({"salaires": 5000.0, "credit_consommation": 500.0})
    assert r.taux_endettement_pct == 10.0 and not r.assiette_du_foyer
    p = presenter_budget(r)
    assert any("revenus encaissés du budget" in h for h in p.hypotheses)
    assert any("10 % des revenus" in ligne for ligne in p.lecture)


@pytest.mark.parametrize("revenu", [0.0, -1.0])
def test_un_revenu_du_foyer_nul_ou_negatif_est_un_refus(revenu):
    assert calculer_budget({"salaires": 5000.0}, revenu_annuel_foyer=revenu) is None


def test_l_avis_d_un_concubin_ne_fait_pas_l_assiette_du_foyer():
    fiche = _foyer(situation_familiale={"situation_matrimoniale": _c("Union libre")})
    budget = preremplir(fiche, jour=JOUR)["budget"]
    assert "revenu_annuel_foyer" not in budget.valeurs
    assert "personne 1" in budget.non_repris["revenu_annuel_foyer"]


def test_les_salaires_de_l_avis_se_disent_nets_imposables():
    budget = preremplir(_foyer(), jour=JOUR)["budget"]
    assert budget.valeurs["salaires"].detail.startswith("salaires nets imposables")


def test_les_fonciers_de_l_avis_au_dela_des_loyers_des_biens_se_disent():
    sortie = preremplir(_foyer(), jour=JOUR)
    for cle, champ in (("budget", "revenus_fonciers"), ("projection_patrimoine", "revenus_annuels")):
        alerte = sortie[cle].valeurs[champ].alerte
        assert alerte is not None and "12 000 €" in _lisible(alerte) and "2 940 €" in _lisible(alerte), cle
        assert "manque peut-être" in alerte


def test_des_fonciers_que_les_loyers_couvrent_ne_disent_rien():
    fiche = _foyer()
    fiche.revenus.revenus_fonciers.valeur = 2000.0
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["budget"].valeurs["revenus_fonciers"].alerte is None
    assert sortie["projection_patrimoine"].valeurs["revenus_annuels"].alerte is None


def test_des_parts_de_societe_civile_expliquent_des_fonciers_sans_loyers_a_soi():
    fiche = _foyer(
        patrimoine_immobilier=[
            {"nature": "scpi", "valeur_estimee": 49050.0, "revenus_locatifs_annuels": 2940.0},
            {"nature": "parts_sci", "valeur_estimee": 200000.0},
        ]
    )
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["budget"].valeurs["revenus_fonciers"].alerte is None


def _projection_preremplie(fiche: FicheClient, **saisies):
    valeurs = {
        c: v.valeur for c, v in preremplir(fiche, jour=JOUR)["projection_patrimoine"].valeurs.items()
    }
    r, motif = projeter_depuis_formulaire({**valeurs, **saisies}, jour=JOUR)
    assert r is not None, motif
    return r


def test_la_projection_reprend_l_impot_du_budget_et_tait_le_train_de_vie():
    projection = preremplir(_foyer(), jour=JOUR)["projection_patrimoine"]
    impots = projection.valeurs["impots_annuels"]
    assert impots.valeur == 17164.0 and "impôt sur le revenu" in impots.detail
    assert "depenses_annuelles" not in projection.valeurs
    assert "train de vie" in projection.non_repris["depenses_annuelles"]


def test_sans_depenses_la_projection_ne_capitalise_pas_l_excedent():
    r = _projection_preremplie(_foyer())
    assert not r.depenses_renseignees
    assert any(h.startswith("Dépenses du foyer non connues") for h in r.hypotheses)
    premiere = r.annees[0]
    assert premiere.depenses == 17164.0
    assert premiere.excedent_non_place > 0
    assert r.fin.tresorerie == 0.0
    assert r.fin.patrimoine_net == round(49050.0 - r.fin.capital_restant_du, 2)
    assert any("n'est pas placé" in ligne for ligne in lecture_projection(r))


def test_une_depense_saisie_meme_nulle_est_une_reponse():
    r = _projection_preremplie(_foyer(), depenses_annuelles=0)
    assert r.depenses_renseignees
    assert not any(h.startswith("Dépenses non renseignées") for h in r.hypotheses)
    assert r.fin.tresorerie > 0 and all(a.excedent_non_place == 0 for a in r.annees)


def test_sans_depenses_un_deficit_reste_un_deficit():
    r, _ = projeter_depuis_formulaire(
        {"horizon_ans": 2, "revenus_annuels": 10000.0, "impots_annuels": 16000.0, "tresorerie": 20000.0},
        jour=JOUR,
    )
    assert r.annees[0].tresorerie == 14000.0 and r.annees[-1].tresorerie == 8000.0


def test_un_impot_que_le_budget_tait_se_tait_aussi_a_la_projection():
    fiche = _foyer(
        situation_familiale={"situation_matrimoniale": _c("Union libre")},
        situation_professionnelle_2={"statut": _c("Retraité(e)")},
    )
    sortie = preremplir(fiche, jour=JOUR)
    motif = sortie["budget"].non_repris["impot_revenu"]
    assert sortie["projection_patrimoine"].non_repris.get("impots_annuels") == motif


def test_les_charges_connues_se_disent_sous_les_depenses():
    fiche = _foyer(personne_1={"loyer_mensuel": 900.0})
    motif = preremplir(fiche, jour=JOUR)["projection_patrimoine"].non_repris["depenses_annuelles"]
    assert "10 800 €" in _lisible(motif) and "loyer" in motif


def test_les_echeances_de_la_projection_sont_celles_du_budget():
    projection = preremplir(_foyer(), jour=JOUR)["projection_patrimoine"]
    assert projection.valeurs["pret_1_mensualite"].valeur == 2029.92
    assert projection.valeurs["pret_1_assurance"].valeur == 87.5
    r = _projection_preremplie(_foyer())
    budget = _budget_prerempli(_foyer())
    assert r.annees[0].echeances_prets == round(budget.charges_credit * 12, 2) == 25409.04
    assert any("assurance comprise" in h for h in r.hypotheses)


def test_l_assurance_n_amortit_pas_le_capital():
    base = {"horizon_ans": 3, "pret_1_capital": 100000.0, "pret_1_taux_pct": 3.0,
            "pret_1_mensualite": 1000.0, "pret_1_annee_fin": 2040}
    sans, _ = projeter_depuis_formulaire(base, jour=JOUR)
    avec, _ = projeter_depuis_formulaire({**base, "pret_1_assurance": 50.0}, jour=JOUR)
    assert avec.fin.capital_restant_du == sans.fin.capital_restant_du
    assert avec.annees[0].echeances_prets == round(sans.annees[0].echeances_prets + 600.0, 2)


def test_une_part_d_assurance_inconnue_se_dit():
    fiche = _foyer(passif=[{
        "type": "immobilier", "capital_restant_du": 323871.0,
        "date_capital_restant_du": "2026-10-01", "mensualite": 2117.42,
        "taux_nominal": 3.2, "date_fin": "2041-12-05",
    }])
    projection = preremplir(fiche, jour=JOUR)["projection_patrimoine"]
    assert "pret_1_mensualite" not in projection.valeurs
    assert "hors assurance" in projection.non_repris["pret_1_assurance"]


def test_une_assurance_negative_est_refusee_avec_son_motif():
    r, motif = projeter_depuis_formulaire(
        {"horizon_ans": 3, "pret_1_capital": 1000.0, "pret_1_taux_pct": 1.0,
         "pret_1_annee_fin": 2030, "pret_1_assurance": -5.0},
        jour=JOUR,
    )
    assert r is None and "assurance" in motif


def test_l_horizon_par_defaut_se_dit_une_seule_fois():
    r = _projection_preremplie(_foyer())
    sur_l_horizon = [_plat(h) for h in r.hypotheses if "10\xa0ans" in h or "horizon" in h.lower()]
    assert len(sur_l_horizon) == 1
    assert sur_l_horizon[0].startswith("Projection sur 10 ans, de 2026 à 2036 (dix ans par défaut")
    assert r.hypotheses[0].startswith("Dépenses du foyer non connues")


def test_avec_le_revenu_imposable_la_projection_recalcule_l_impot_et_ne_le_reprend_pas():
    fiche = _foyer(revenus={
        "salaires_personne_1": _c(68000.0),
        "salaires_personne_2": _c(45000.0),
        "revenus_fonciers": _c(12000.0),
        "revenu_brut_global": _c(113700.0),
        "revenu_imposable": _c(101700.0),
        "impot_net": _c(17164.0),
        "annee_reference": _c(2025),
    })
    projection = preremplir(fiche, jour=JOUR)["projection_patrimoine"]
    assert projection.valeurs["revenu_imposable"].valeur == 101700.0
    assert projection.valeurs["situation"].valeur == "couple"
    assert "impots_annuels" not in projection.valeurs
    r = _projection_preremplie(fiche, depenses_annuelles=30000)
    assert r.impot_recalcule
    premiere = r.annees[0]
    assert premiere.impot_revenu > 0 and premiere.depenses == 30000.0
    assert premiere.solde_budget == round(
        premiere.revenus - premiere.depenses - premiere.impot_revenu
        - premiere.echeances_prets - premiere.versements, 2,
    )
