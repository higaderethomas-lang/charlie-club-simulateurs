"""Les routes qui rassemblent : tout un client, une phrase, les exemples officiels."""

import pytest

from test_routes import BUFFETT, INCONNU, api  # noqa: F401

FICHE = {**BUFFETT, "champs": {
    "date_naissance": {"valeur": "1960-08-30", "statut": "saisie"},
    "revenu_salaires": {"valeur": 120000, "statut": "saisie"},
}}


def test_tout_le_preremplissage_en_une_fois(api):  # noqa: F811
    client = api.post("/clients", json=FICHE).json()["id"]
    tout = api.get(f"/clients/{client}/preremplissage").json()
    assert "per_deduction" in tout
    for cle, entree in tout.items():
        assert api.get(f"/clients/{client}/preremplissage/{cle}").json() == entree


def test_une_fiche_modifiee_change_le_preremplissage(api):  # noqa: F811
    fiche = api.post("/clients", json=FICHE).json()
    adresse = f"/clients/{fiche['id']}"
    avant = api.get(f"{adresse}/preremplissage").json()
    fiche["champs"]["revenu_salaires"]["valeur"] = 90000
    assert api.put(adresse, json=fiche).status_code == 200
    assert api.get(f"{adresse}/preremplissage").json() != avant


def test_le_preremplissage_d_un_client_inconnu_se_refuse(api):  # noqa: F811
    assert api.get(f"/clients/{INCONNU}/preremplissage").status_code == 404


def test_une_phrase_complete_se_lance(api):  # noqa: F811
    lu = api.post("/comprendre", json={"phrase": "Crédit de 300 000 € sur 20 ans à 3,4 %"}).json()
    assert (lu["calculateur"], lu["lancable"], lu["manquants"]) == ("credit", True, [])
    assert lu["parametres"]["capital"] == 300000
    calcul = api.post("/calculateurs/credit", json={"parametres": lu["parametres"]}).json()
    assert calcul["kpis"][0]["valeur"].startswith("1\u202f724")


@pytest.mark.parametrize("phrase", ["", "bonjour", "?" * 500])
def test_une_phrase_sans_calcul_ne_designe_rien(api, phrase):  # noqa: F811
    assert api.post("/comprendre", json={"phrase": phrase}).json()["calculateur"] is None


def test_une_phrase_trop_longue_se_refuse(api):  # noqa: F811
    assert api.post("/comprendre", json={"phrase": "a" * 501}).status_code == 422


def test_les_exemples_officiels_se_refont(api):  # noqa: F811
    exemples = api.get("/verifications").json()
    assert len(exemples) > 60
    accords = [all(c["accord"] for c in e["chiffres"]) for e in exemples]
    # Chaque écart restant porte son explication.
    assert all(e["note"] for e, ok in zip(exemples, accords) if not ok)
    assert exemples[0]["chiffres"][0]["publie"].endswith("\u00a0€")
