"""Un calcul individuel prend toutes ses valeurs chez la même personne du couple."""

from __future__ import annotations

from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 12, 23)


def _c(valeur):
    return {"valeur": valeur, "statut": "valide"}


def _couple(statut_1="Retraité(e)", statut_2="Salarié(e)", *, revenus=None, sp1=None, sp2=None, **extra) -> FicheClient:
    return FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Warren"), "date_naissance": _c("1961-01-01")},
        "personne_2": {"prenoms": _c("Géraldine"), "date_naissance": _c("1970-01-01")},
        "situation_familiale": {"situation_matrimoniale": _c("Marié(e)")},
        "situation_professionnelle_1": {"statut": _c(statut_1), **(sp1 or {})},
        "situation_professionnelle_2": {"statut": _c(statut_2), **(sp2 or {})},
        "revenus": {"annee_reference": _c(2025), "salaires_personne_2": _c(60000.0), **(revenus or {})},
        **extra,
    })


def _nues(o) -> dict:
    return {k: v.valeur for k, v in o.valeurs.items()}


def test_les_plafonds_de_l_avis_suivent_le_souscripteur():
    plafond = {"plafond_epargne_retraite_personne_2": _c(5400.0)}
    p = preremplir(_couple(revenus=plafond), jour=JOUR)
    per, env = _nues(p["per_deduction"]), _nues(p["comparaison_enveloppes"])
    assert per["plafond_avis"] == env["plafond_per"] == 5400.0
    assert "plafond_conjoint" not in per
    assert "Géraldine" in p["per_deduction"].valeurs["statut"].note


def test_un_retraite_au_plafond_connu_reste_un_souscripteur_possible():
    plafonds = {"plafond_epargne_retraite": _c(3000.0), "plafond_epargne_retraite_personne_2": _c(5400.0)}
    lui, elle = (_nues(o) for o in preremplir(_couple(revenus=plafonds), jour=JOUR)["per_deduction"].objets)
    assert (lui["plafond_avis"], lui["plafond_conjoint"], lui["age_souscripteur"]) == (3000.0, 5400.0, 65)
    assert (elle["plafond_avis"], elle["plafond_conjoint"], elle["age_souscripteur"]) == (5400.0, 3000.0, 56)


def _livret(montant, titulaire):
    return {"type": "livret", "nature_avoir": "livret_a", "valeur": montant, "titulaire": titulaire}


@pytest.mark.parametrize("statut_1, soldes", [("Retraité(e)", [7000.0]), ("Salarié(e)", [20000.0, 7000.0])])
def test_l_epargne_deja_placee_est_celle_du_souscripteur(statut_1, soldes):
    fiche = _couple(statut_1, patrimoine_financier=[_livret(20000.0, "personne_1"), _livret(7000.0, "personne_2")])
    p = preremplir(fiche, jour=JOUR)["comparaison_enveloppes"]
    assert [_nues(o)["solde_livret_a"] for o in (p.objets or [p])] == soldes


def test_le_metier_du_conjoint_salarie_n_est_pas_celui_du_dirigeant():
    fiche = _couple("Chef d'entreprise", sp2={"profession": _c("infirmière")})
    p = preremplir(fiche, jour=JOUR)["comparaison_statuts_dirigeant"]
    assert "profession" not in p.valeurs
    assert p.valeurs["annee_naissance"].valeur == 1961


def test_une_situation_inconnue_ne_se_dit_pas_union_libre():
    fiche = _couple(revenus={"salaires_personne_2": _c(None)})
    fiche.situation_familiale.situation_matrimoniale.valeur = None
    fiche.personne_2.lien_avec_titulaire.valeur = "conjoint"
    lui = preremplir(fiche, jour=JOUR)["diagnostic_prevoyance"].objets[0]
    assert "marié ou pacsé" in lui.non_repris["revenu_net_conjoint"]
