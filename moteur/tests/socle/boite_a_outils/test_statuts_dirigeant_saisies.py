from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 17)


def _c(v):
    return {"valeur": v, "statut": "valide"}


def _foyer_dirigeant() -> FicheClient:
    return FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Ray"), "nom_naissance": _c("DALIO"), "nom_usage": _c("DALIO"),
                       "date_naissance": _c("1970-05-12")},
        "personne_2": {"prenoms": _c("Martine"), "nom_naissance": _c("DALIO"), "nom_usage": _c("DALIO"),
                       "date_naissance": _c("1972-09-03"), "lien_avec_titulaire": _c("Conjoint(e)")},
        "situation_familiale": {"situation_matrimoniale": _c("Marié(e)"), "nombre_enfants": _c(2)},
        "situation_professionnelle_1": {"statut": _c("Chef d'entreprise"), "employeur": _c("SARL DALIO"),
                                        "forme_entreprise": "SARL"},
        "situation_professionnelle_2": {"statut": _c("Salarié(e)"), "employeur": _c("SARL DALIO")},
        "revenus": {
            "annee_reference": _c(2025), "salaires_personne_1": _c(140000.0), "salaires_personne_2": _c(48000.0),
            "revenu_imposable": _c(157200.0), "nombre_parts": _c(2.5),
        },
        "societes": [{
            "denomination": "SARL DALIO", "forme": "SARL", "regime_fiscal": "IS", "capital_social": 50000,
            "statut": "valide",
            "associes": [
                {"nom": "DALIO", "prenom": "Ray", "pourcentage": 80},
                {"nom": "DALIO", "prenom": "Martine", "pourcentage": 20},
            ],
            "dirigeants": [{"nom": "DALIO", "prenom": "Ray", "qualite": "Gérant"}],
        }],
    })


def test_le_salaire_de_l_epouse_entre_aux_autres_revenus_du_foyer():
    statuts = preremplir(_foyer_dirigeant(), jour=JOUR)["comparaison_statuts_dirigeant"]
    assert "autres_revenus_imposables" not in statuts.non_repris
    assert statuts.valeurs["autres_revenus_imposables"].valeur == 31200
    assert statuts.valeurs["statut_actuel"].valeur == "gerant_majoritaire"


def test_le_cout_actuel_dit_la_remuneration_connue_sans_l_inventer():
    statuts = preremplir(_foyer_dirigeant(), jour=JOUR)["comparaison_statuts_dirigeant"]
    assert "cout_remuneration_actuel" not in statuts.valeurs
    assert "140" in statuts.non_repris["cout_remuneration_actuel"]
