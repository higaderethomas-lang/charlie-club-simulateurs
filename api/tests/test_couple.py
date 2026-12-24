"""Un couple a deux personnes : un calcul prend tout chez la même, et dit laquelle."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from calculateurs_charlie.calcul import calculer
from calculateurs_charlie.horloge import horloge_temporaire
from club_api.fiche_v1 import FicheV1, ValeurFiche, nouvel_id, preremplissage
from club_api.main import create_app

JOUR = date(2026, 12, 23)

FOYER = {"situation_familiale": "Marié(e)", "annee_revenus": 2025, "nombre_parts": 2}
CLIENT_RETRAITE = {**FOYER, "statut_professionnel": "Retraité(e)", "revenu_pensions": 20000}
CONJOINT_SALARIE = {
    **CLIENT_RETRAITE,
    "conjoint_statut_professionnel": "Salarié(e)", "revenu_salaires_conjoint": 60000,
}


def fiche(**valeurs) -> FicheV1:
    return FicheV1(id=nouvel_id(), nom="BUFFETT", prenom="Warren", champs={
        cle: ValeurFiche(valeur=v, statut="saisie") for cle, v in valeurs.items()
    })


def reprise(calculateur: str, **valeurs) -> dict:
    return preremplissage(fiche(**valeurs), jour=JOUR)[calculateur]


def nues(*groupes: dict) -> dict:
    return {cle: v["valeur"] for g in groupes for cle, v in g.items()}


def calcul_per(valeurs: dict) -> dict:
    with horloge_temporaire(lambda: JOUR):
        sortie = calculer("per_deduction", {**valeurs, "versement": 5000})
    return {k["libelle"]: "".join(k["valeur"].split()) for k in sortie["kpis"]}


# --- Le PER


@pytest.mark.parametrize("naissance, conjoint, economie, plafond", [
    # Client de 75 ans, conjoint de 60 ans : le conjoint déduit 5 000 € à 30 %.
    # Son plafond : 10 % de 60 000 € moins 10 % de frais, soit 5 400 €.
    ("1951-03-01", "1966-03-01", "1500€", "5400€"),
    # Client de 62 ans, conjoint de 72 ans : à 70 ans, plus rien ne se déduit.
    ("1964-03-01", "1954-03-01", "0€", "0€"),
])
def test_le_per_du_conjoint_qui_travaille_prend_son_age(naissance, conjoint, economie, plafond):
    p = reprise("per_deduction", **CONJOINT_SALARIE, date_naissance=naissance,
                conjoint_date_naissance=conjoint)
    valeurs = nues(p["valeurs"])
    assert valeurs["age_souscripteur"] == JOUR.year - int(conjoint[:4])
    assert valeurs["age_conjoint"] == JOUR.year - int(naissance[:4])
    kpis = calcul_per(valeurs)
    assert (kpis["Économie d'impôt"], kpis["Plafond disponible"]) == (economie, plafond)


@pytest.mark.parametrize("calculateur", ["per_deduction", "comparaison_enveloppes"])
def test_l_ecran_nomme_le_souscripteur_retenu(calculateur):
    p = reprise(calculateur, **CONJOINT_SALARIE)
    assert "conjoint" in p["valeurs"]["statut"]["hypothese"]
    lui = {**FOYER, "statut_professionnel": "Salarié(e)", "revenu_salaires": 60000,
           "conjoint_statut_professionnel": "Retraité(e)"}
    assert "Warren" in reprise(calculateur, **lui)["valeurs"]["statut"]["hypothese"]


def test_une_personne_seule_n_a_pas_de_souscripteur_a_nommer():
    seul = {"situation_familiale": "Célibataire", "statut_professionnel": "Salarié(e)"}
    assert reprise("per_deduction", **seul)["valeurs"]["statut"]["hypothese"] is None


def test_deux_souscripteurs_possibles_ont_chacun_leur_age():
    p = reprise("per_deduction", **FOYER, date_naissance="1951-03-01", statut_professionnel="Salarié(e)",
                revenu_salaires=80000, conjoint_date_naissance="1966-03-01",
                conjoint_statut_professionnel="Salarié(e)", revenu_salaires_conjoint=60000)
    lui, conjoint = p["objets"]
    assert "age_souscripteur" not in p["valeurs"]
    assert nues(lui["valeurs"])["age_souscripteur"] == 75
    assert calcul_per(nues(p["valeurs"], lui["valeurs"]))["Économie d'impôt"] == "0€"
    assert nues(conjoint["valeurs"])["age_souscripteur"] == 60
    assert calcul_per(nues(p["valeurs"], conjoint["valeurs"]))["Plafond disponible"] == "5400€"


@pytest.mark.parametrize("client", [
    # Son statut ne dit pas son régime : le conjoint ne prend pas sa place en silence.
    {"statut_professionnel": "Chef d'entreprise"},
    # Un retraité qui a aussi un salaire peut verser sur un PER.
    {"statut_professionnel": "Retraité(e)", "revenu_salaires": 25000},
    {"revenu_salaires": 25000},
])
def test_un_client_qui_peut_verser_reste_propose(client):
    p = reprise("per_deduction", **FOYER, **client, conjoint_statut_professionnel="Salarié(e)",
                revenu_salaires_conjoint=60000)
    assert [o["libelle"].split(",")[0] for o in p["objets"]] == ["Warren", "Conjoint"]
    assert p["objets"][0]["non_repris"]["statut"]


# --- Le dirigeant


def test_l_annee_de_naissance_est_celle_du_conjoint_dirigeant():
    p = reprise("comparaison_statuts_dirigeant", **CLIENT_RETRAITE, date_naissance="1951-03-01",
                conjoint_date_naissance="1966-03-01", conjoint_statut_professionnel="Chef d'entreprise")
    naissance = p["valeurs"]["annee_naissance"]
    assert naissance["valeur"] == 1966
    assert "conjoint" in naissance["hypothese"]


def test_deux_dirigeants_l_annee_de_naissance_se_choisit():
    p = reprise("comparaison_statuts_dirigeant", **FOYER, date_naissance="1961-03-01",
                statut_professionnel="Chef d'entreprise", conjoint_date_naissance="1966-03-01",
                conjoint_statut_professionnel="Profession libérale")
    assert "annee_naissance" not in p["valeurs"]
    assert "dirigeant" in p["non_repris"]["annee_naissance"]


# --- La prévoyance


def prevoyance(**valeurs) -> list[dict]:
    return reprise("diagnostic_prevoyance", **valeurs)["objets"]


def test_la_pension_du_client_compte_quand_on_etudie_le_conjoint():
    _, conjoint = prevoyance(**CONJOINT_SALARIE, conjoint_date_naissance="1966-03-01")
    v = conjoint["valeurs"]["revenu_net_conjoint"]
    assert v["valeur"] == 20000
    assert "revenu_pensions" in v["champs"]
    assert "pension" in v["detail"]


def test_la_pension_du_client_reduit_le_besoin_de_la_famille():
    """Au décès du conjoint, un enfant à charge : 13 ans à couvrir, jusqu'à ses 25 ans.

    Échelle de l'Insee : 1,8 part avant, 1,3 après. Sans la pension : 60 000 / 1,8 x 1,3 = 43 333 € par
    an. Avec : 80 000 / 1,8 x 1,3, moins les 20 000 € que le client garde = 37 778 € par an.
    """
    famille = {**CONJOINT_SALARIE, "date_naissance": "1968-03-01", "conjoint_date_naissance": "1980-03-01",
               "nombre_enfants": 1, "enfants_a_charge": 1, "enfant_1_date_naissance": "2014-05-01"}
    _, conjoint = prevoyance(**famille)
    valeurs = nues(conjoint["valeurs"])

    def besoin(v: dict) -> str:
        with horloge_temporaire(lambda: JOUR):
            tableaux = calculer("diagnostic_prevoyance", v)["tableaux"]
        return next("".join(ligne[1].split()) for t in tableaux for ligne in t["lignes"] if ligne[0] == "Besoin en capital")

    sans = {k: v for k, v in valeurs.items() if k != "revenu_net_conjoint"}
    assert (besoin(sans), besoin(valeurs)) == ("auplus563333€", "auplus491111€")


def test_un_retraite_qui_travaille_compte_ses_deux_revenus():
    _, conjoint = prevoyance(**{**CONJOINT_SALARIE, "revenu_salaires": 5000})
    assert conjoint["valeurs"]["revenu_net_conjoint"]["valeur"] == 25000


def test_la_pension_du_client_absente_se_dit():
    sans = {k: v for k, v in CONJOINT_SALARIE.items() if k != "revenu_pensions"}
    _, conjoint = prevoyance(**sans)
    assert "revenu_net_conjoint" not in conjoint["valeurs"]
    assert "pension" in conjoint["non_repris"]["revenu_net_conjoint"]


def test_le_benefice_d_un_conjoint_independant_compte():
    lui, conjoint = prevoyance(**FOYER, statut_professionnel="Salarié(e)", revenu_salaires=40000,
                               conjoint_statut_professionnel="Profession libérale", revenu_independant=70000)
    assert conjoint["valeurs"]["revenu_net_annuel"]["valeur"] == 70000
    assert lui["valeurs"]["revenu_net_conjoint"]["valeur"] == 70000


@pytest.mark.parametrize("statut", ["Salarié(e)", "Retraité(e)", "Profession libérale", None])
def test_en_union_libre_le_revenu_du_partenaire_se_dit_absent(statut):
    valeurs = {**CONJOINT_SALARIE, "situation_familiale": "Union libre", "revenu_independant": 30000,
               "revenu_pensions_conjoint": 12000, "conjoint_date_naissance": "1966-03-01"}
    valeurs = {**valeurs, "conjoint_statut_professionnel": statut} if statut else {
        k: v for k, v in valeurs.items() if k != "conjoint_statut_professionnel"}
    lui, _ = prevoyance(**valeurs)
    assert "revenu_net_conjoint" not in lui["valeurs"]
    assert "sans mariage ni Pacs" in lui["non_repris"]["revenu_net_conjoint"]


def test_l_avis_du_client_ne_decrit_pas_son_concubin():
    lui, elle = prevoyance(**FOYER | {"situation_familiale": "Union libre"}, revenu_fiscal_reference=50000,
                           revenu_independant=30000, statut_professionnel="Salarié(e)", revenu_salaires=20000,
                           conjoint_statut_professionnel="Profession libérale")
    assert {"revenu_fiscal_reference", "nombre_parts"} <= set(lui["valeurs"])
    # Le bénéfice, les parts et le revenu fiscal sont ceux du client.
    for champ in ("revenu_fiscal_reference", "nombre_parts", "revenu_net_annuel"):
        assert champ not in elle["valeurs"]
        assert elle["non_repris"][champ]


def test_l_etude_du_concubin_dit_que_son_revenu_se_saisit():
    _, elle = prevoyance(**{**CONJOINT_SALARIE, "situation_familiale": "Union libre"})
    assert "sans mariage ni Pacs" in elle["non_repris"]["revenu_net_annuel"]


def test_l_api_transmet_ce_qui_manque_a_chaque_personne(tmp_path):
    api = TestClient(create_app(racine=tmp_path), base_url="http://127.0.0.1:8765")
    couple = fiche(**{**CONJOINT_SALARIE, "situation_familiale": "Union libre"})
    cree = api.post("/clients", json=couple.model_dump(include={"nom", "prenom", "champs"})).json()
    with horloge_temporaire(lambda: JOUR):
        recu = api.get(f"/clients/{cree['id']}/preremplissage/diagnostic_prevoyance").json()
    assert "sans mariage ni Pacs" in recu["objets"][0]["non_repris"]["revenu_net_conjoint"]
