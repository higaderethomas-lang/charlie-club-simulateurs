"""Les clients fictifs, à ajouter d'un bouton pour essayer l'outil sans clé ni document."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from club_api import exemples
from club_api.elements import Element, totaux
from club_api.main import create_app

ADRESSE = "http://127.0.0.1:8765"
NOMS = {("Warren", "BUFFETT"), ("Benjamin", "GRAHAM"), ("Charlie", "MUNGER")}


@pytest.fixture
def api(tmp_path):
    return TestClient(create_app(racine=tmp_path), base_url=ADRESSE)


def test_les_exemples_se_listent_sans_rien_ajouter(api):
    lus = api.get("/exemples").json()
    assert {(e["prenom"], e["nom"]) for e in lus} == NOMS
    assert api.get("/clients").json()["clients"] == []


def test_un_exemple_ajoute_se_dit_fictif_partout(api):
    for exemple in api.get("/exemples").json():
        r = api.post(f"/exemples/{exemple['cle']}")
        assert r.status_code == 201
        fiche = r.json()
        assert api.get(f"/clients/{fiche['id']}").json() == fiche
        assert fiche["nom"] == exemple["nom"] and fiche["champs"]
        assert fiche["elements"] and fiche["objectifs"]
        for cle, montant in totaux([Element(**e) for e in fiche["elements"]]).items():
            assert fiche["champs"].get(cle, {}).get("valeur") == montant, cle  # le détail redonne les totaux
        for cle, valeur in fiche["champs"].items():
            assert valeur["source"].startswith("Exemple fictif"), cle
        repris = api.get(f"/clients/{fiche['id']}/preremplissage/budget").json()["valeurs"]
        assert repris and all("Exemple fictif" in v["origine"] for v in repris.values())


def test_le_meme_exemple_deux_fois_fait_deux_fiches(api):
    premiere, seconde = (api.post("/exemples/warren-buffett").json() for _ in range(2))
    assert premiere["id"] != seconde["id"]
    assert premiere["champs"] == seconde["champs"]
    assert len(api.get("/clients").json()["clients"]) == 2


@pytest.mark.parametrize("cle", ["inconnu", "..%2F..%2Fpackage", "warren-buffett.json"])
def test_un_exemple_inconnu_se_refuse(api, cle):
    r = api.post(f"/exemples/{cle}")
    assert r.status_code == 404 and r.json()["detail"]
    assert api.get("/clients").json()["clients"] == []


def test_un_autre_site_n_ajoute_pas_d_exemple(api):
    for methode, lien in (("GET", "/exemples"), ("POST", "/exemples/warren-buffett")):
        assert api.request(methode, lien, headers={"Origin": "https://exemple.fr"}).status_code == 403
    assert api.get("/clients").json()["clients"] == []


def test_sans_le_dossier_exemples_la_liste_est_vide(api, tmp_path, monkeypatch):
    monkeypatch.setattr(exemples, "DOSSIER", tmp_path / "absent")
    assert api.get("/exemples").json() == []
    assert api.post("/exemples/warren-buffett").status_code == 404


def test_un_exemple_abime_est_laisse_de_cote(api, tmp_path, monkeypatch):
    dossier = tmp_path / "exemples"
    dossier.mkdir()
    (dossier / "abime.json").write_text("{", encoding="utf-8")
    (dossier / "sans-nom.json").write_text(json.dumps({"champs": {}}), encoding="utf-8")
    monkeypatch.setattr(exemples, "DOSSIER", dossier)
    assert api.get("/exemples").json() == []
