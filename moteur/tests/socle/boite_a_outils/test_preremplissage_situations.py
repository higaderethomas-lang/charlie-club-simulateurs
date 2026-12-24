from __future__ import annotations

from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 12)


def _c(valeur, statut="valide", **extra):
    return {"valeur": valeur, "statut": statut, **extra}


def _fiche(revenus: dict) -> FicheClient:
    return FicheClient.model_validate({
        "personne_1": {"date_naissance": _c("1990-04-02")},
        "situation_familiale": {"situation_matrimoniale": _c("Célibataire"), "personnes_a_charge": _c(0)},
        "revenus": revenus,
    })


def test_le_calcul_rapide_prend_le_revenu_que_le_diagnostic_tire_de_l_avis():
    sortie = preremplir(_fiche({
        "salaires_personne_1": _c(52_400.0),
        "revenu_fiscal_reference": _c(47_160.0),
        "annee_reference": _c(2024),
    }), jour=JOUR)
    revenu = sortie["impot_revenu"].valeurs["revenu_imposable"]
    assert revenu.valeur == 47_160
    assert "diagnostic" in (revenu.detail or "")
    assert "revenu_imposable" not in sortie["impot_revenu"].non_repris
    assert sortie["diagnostic_ir"].valeurs["salaires_1"].valeur == 52_400.0


def test_une_annee_que_le_diagnostic_n_a_pas_chargee_ne_s_extrapole_pas_aux_bornes():
    sortie = preremplir(_fiche({
        "salaires_personne_1": _c(200_000.0),
        "annee_reference": _c(2024),
    }), jour=JOUR)
    assert "revenu_imposable" not in sortie["impot_revenu"].valeurs


def test_le_revenu_de_l_avis_garde_la_main_sur_le_calcul():
    sortie = preremplir(_fiche({
        "salaires_personne_1": _c(52_400.0),
        "revenu_imposable": _c(45_000.0),
        "annee_reference": _c(2024),
    }), jour=JOUR)
    assert sortie["impot_revenu"].valeurs["revenu_imposable"].valeur == 45_000.0


def test_sans_revenu_a_l_avis_rien_ne_se_calcule():
    sortie = preremplir(_fiche({"annee_reference": _c(2024)}), jour=JOUR)
    assert "revenu_imposable" not in (sortie.get("impot_revenu").valeurs if sortie.get("impot_revenu") else {})
