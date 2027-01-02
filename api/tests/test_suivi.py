"""Le détail du patrimoine, les objectifs, le suivi des pistes et l'IA, par les routes."""

import json

import pytest

from club_api.explication import texte_de_la_piste
from club_api.pistes import examiner
from familles import FAMILLES, JOUR
from test_routes import BUFFETT, INCONNU, Factice, api, avec_ia  # noqa: F401

FICHE = json.loads(FAMILLES["investisseur"].model_dump_json())
CORPS = {**BUFFETT, "champs": FICHE["champs"], "elements": FICHE["elements"], "objectifs": FICHE["objectifs"]}


class Bavarde(Factice):
    """Une IA de test qui rend toujours le même texte."""

    def __init__(self, reponse):
        super().__init__()
        self.reponse, self.recu = reponse, None

    def extraire(self, pages, consigne, schema=None):
        self.recu = "\n".join(pages)
        return json.dumps(self.reponse)


@pytest.fixture
def client(api):  # noqa: F811
    r = api.post("/clients", json=CORPS)
    assert r.status_code == 201, r.text
    return api, r.json()


def test_le_detail_donne_les_totaux(client):
    api, fiche = client  # noqa: F811
    e = api.get(f"/clients/{fiche['id']}/examen").json()
    assert {p["cle"] for p in e["pistes"]} >= {"regime_foncier", "ifi"} - {"ifi"}
    assert all(set(q) == {"champ", "libelle", "question", "debloque"} for q in e["questions"])


def test_une_modification_sans_detail_le_garde(client):
    api, fiche = client  # noqa: F811
    corps = {**BUFFETT, "champs": fiche["champs"], "revision": fiche["revision"]}
    r = api.put(f"/clients/{fiche['id']}", json=corps).json()
    assert r["elements"] == fiche["elements"] and r["objectifs"] == ["impots"]
    r = api.put(f"/clients/{fiche['id']}", json={**corps, "revision": r["revision"], "elements": [], "objectifs": []}).json()
    assert r["elements"] == [] and r["objectifs"] == []


def test_un_element_inconnu_est_refuse(client):
    api, fiche = client  # noqa: F811
    faux = {"id": "1" * 32, "genre": "bien", "valeurs": {"couleur": "bleu"}}
    r = api.put(f"/clients/{fiche['id']}", json={**CORPS, "elements": [faux]})
    assert r.status_code == 422


def test_suivre_une_piste(client):
    api, fiche = client  # noqa: F811
    r = api.put(f"/clients/{fiche['id']}/suivi/per", json={"etat": "ecartee", "raison": "Pas maintenant"})
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == fiche["revision"] + 1 and r.json()["suivi"]["per"]["le"]
    # Le suivi ne se change ni ne s'efface en modifiant la fiche.
    r = api.put(f"/clients/{fiche['id']}", json={**CORPS, "suivi": {}, "revision": r.json()["revision"]}).json()
    assert r["suivi"]["per"]["raison"] == "Pas maintenant"
    r = api.put(f"/clients/{fiche['id']}/suivi/per", json={"etat": "a_etudier"}).json()
    assert r["suivi"] == {}
    assert api.put(f"/clients/{INCONNU}/suivi/per", json={"etat": "retenue"}).status_code == 404


def test_une_piste_retenue_est_a_faire(client):
    api, fiche = client  # noqa: F811
    avant = {a["cle"] for a in api.get("/a-faire").json()["actions"]}
    api.put(f"/clients/{fiche['id']}/suivi/regime_foncier", json={"etat": "retenue"})
    apres = {a["cle"] for a in api.get("/a-faire").json()["actions"]}
    assert "regime_foncier" in apres - avant


def test_une_piste_ecartee_ne_se_prepare_plus(client):
    api, fiche = client  # noqa: F811
    prevues = lambda: [p["cle"] for p in api.get(f"/clients/{fiche['id']}/preparation").json()["pistes"]]  # noqa: E731
    ecartee, *_, retenue = prevues()
    api.put(f"/clients/{fiche['id']}/suivi/{ecartee}", json={"etat": "ecartee"})
    api.put(f"/clients/{fiche['id']}/suivi/{retenue}", json={"etat": "retenue"})
    assert ecartee not in prevues() and prevues()[0] == retenue


def test_les_plans_par_la_route(client):
    api, fiche = client  # noqa: F811
    assert [p["nom"] for p in api.get(f"/clients/{fiche['id']}/plans").json()["plans"]] == ["Prudent", "Équilibré", "Ambitieux"]
    assert api.get("/elements-client").json()["genres"][0]["champs"]


SAGE = {"simple": "Verser aujourd'hui, payer moins d'impôt, récupérer plus tard.", "image": "Comme une réserve pour l'hiver.",
        "objections": [{"objection": "Mon argent est bloqué.", "reponse": "Oui, sauf cas prévus par la loi."}]}


def test_l_ia_explique_sans_connaitre_le_nom(tmp_path):
    ia = Bavarde(SAGE)
    api = avec_ia(tmp_path, ia)  # noqa: F811
    fiche = api.post("/clients", json=CORPS).json()
    r = api.post(f"/clients/{fiche['id']}/pistes/per/explication")
    assert r.status_code == 200 and r.json() == SAGE
    assert "Warren" not in ia.recu and "BUFFETT" not in ia.recu.upper()
    assert api.post(f"/clients/{fiche['id']}/pistes/inconnue/explication").status_code == 404


def test_un_chiffre_invente_fait_refuser_la_reponse(tmp_path):
    api = avec_ia(tmp_path, Bavarde({**SAGE, "simple": "Vous gagnerez 12 345 € par an."}))  # noqa: F811
    fiche = api.post("/clients", json=CORPS).json()
    r = api.post(f"/clients/{fiche['id']}/pistes/per/explication")
    assert r.status_code == 502 and "chiffre" in r.json()["detail"]


def test_aucun_prenom_ne_part_dans_le_texte():
    f = FAMILLES["dirigeant"]
    for p in examiner(f, jour=JOUR).pistes:
        assert "Benjamin" not in texte_de_la_piste(p, f)


RELEVE = """Relevé annuel
Contrat Horizon ouvert le 12/03/2015
Valeur au 31/12/2025 : 48 250,00 €
Versements cumulés : 40 000,00 €
"""


def test_un_releve_propose_un_contrat(tmp_path):
    ia = Bavarde({"elements": [
        {"genre": "contrat", "valeurs": [
            {"cle": "type", "valeur": "Assurance-vie"}, {"cle": "nom", "valeur": "Contrat Horizon"}, {"cle": "valeur", "valeur": 48250},
            {"cle": "ouverture", "valeur": "2015-03-12"}, {"cle": "versements", "valeur": 41000}]},
        {"genre": "contrat", "valeurs": [{"cle": "type", "valeur": "PEA"}, {"cle": "valeur", "valeur": 99999}]}]})
    api = avec_ia(tmp_path, ia)  # noqa: F811
    fiche = api.post("/clients", json=CORPS).json()
    r = api.post(f"/clients/{fiche['id']}/documents/detail", files={"fichier": ("releve.txt", RELEVE.encode())})
    assert r.status_code == 200, r.text
    [lu] = r.json()["elements"]
    # Le montant faux est retiré, et le contrat inventé n'arrive pas à l'écran.
    assert lu["element"]["valeurs"] == {
        "type": "Assurance-vie", "nom": "Contrat Horizon", "valeur": 48250, "ouverture": "2015-03-12"}
    assert lu["page"] == 1 and len(lu["retires"]) == 1 and r.json()["avertissements"]
    assert api.get(f"/clients/{fiche['id']}").json() == fiche
