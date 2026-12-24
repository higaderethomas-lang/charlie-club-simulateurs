from __future__ import annotations

import asyncio
import json
import logging
import stat
import threading
from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from calculateurs_charlie.boite_a_outils import CALCULATEURS
from calculateurs_charlie.boite_a_outils.presentation import Presentation
from club_api import main
from club_api.catalogue import catalogue
from club_api.fiche_v1 import CHAMPS_V1
from club_api.lecture.fournisseurs import Anthropic, LectureRefusee, Mistral
from club_api.lecture.texte import SANS_TEXTE, TAILLE_MAX
from club_api.main import SANS_CLE, create_app
from fixtures.pdf_fictifs import PDF_AVIS_BUFFETT, PDF_SCANNE_VIDE

ADRESSE = "http://127.0.0.1:8765"
ECRAN = "http://127.0.0.1:3765"
CLE = "cle-de-test-fictive"
JOUR = date(2026, 12, 23)
BUFFETT = {"nom": "BUFFETT", "prenom": "Warren"}
INCONNU = "0" * 32


class Factice:
    """Une IA de test : elle rend les valeurs données, ou lève l'erreur donnée."""

    def __init__(self, valeurs=None, erreur=None, pendant=None):
        self.valeurs, self.erreur, self.pendant = valeurs or {}, erreur, pendant
        self.demandes = []

    def __call__(self, nom, cle):
        self.demandes.append((nom, cle))
        return self

    def extraire(self, pages, consigne):
        if self.pendant:
            self.pendant()
        if self.erreur:
            raise self.erreur
        return json.dumps({c: {"valeur": v, "page": 1} for c, v in self.valeurs.items()})


def ouvrir(racine: Path, fabrique=None) -> TestClient:
    options = {"fournisseur_factory": fabrique} if fabrique else {}
    return TestClient(create_app(racine=racine, **options), base_url=ADRESSE)


@pytest.fixture
def api(tmp_path):
    return ouvrir(tmp_path)


def avec_ia(racine: Path, fabrique) -> TestClient:
    client = ouvrir(racine, fabrique)
    assert client.put("/reglages", json={"fournisseur": "mistral", "cle": CLE}).status_code == 200
    return client


def creer(client: TestClient, **champs) -> dict:
    r = client.post("/clients", json={**BUFFETT, "champs": champs})
    assert r.status_code == 201, r.text
    return r.json()


def deposer(client: TestClient, identifiant: str, octets=PDF_AVIS_BUFFETT, nom="avis.pdf"):
    return client.post(f"/clients/{identifiant}/documents", files={"fichier": (nom, octets)})


# --- Les calculateurs


def test_le_catalogue_est_celui_du_moteur(api):
    r = api.get("/calculateurs")
    assert r.status_code == 200
    assert [c["cle"] for c in r.json()] == [c.cle for c in CALCULATEURS]
    assert all(c["famille"] and c["requis"] and c["champs"] for c in r.json())
    assert set(r.json()[0]["champs"][0]) == {
        "cle", "libelle", "genre", "choix", "groupe", "defaut", "note_defaut", "defaut_au_dela",
        "aide", "si", "sauf", "groupement",
    }


def champ(cle: str, nom: str, jour: date = JOUR) -> dict:
    calculateur = next(c for c in catalogue(jour) if c.cle == cle)
    return next(c for c in calculateur.champs if c.cle == nom).model_dump()


@pytest.mark.parametrize(("cle", "nom", "defaut"), [
    ("impot_revenu", "annee_revenus", 2025),
    ("per_deduction", "annee_revenus", 2026),  # l'année du versement, plafond déjà connu
    ("diagnostic_ir", "annee_revenus", 2025),
    ("investissement_locatif", "annee_revenus", 2026),
    ("revenus_fonciers", "annee_revenus", 2025),
    ("societe_civile", "annee", 2025),
    ("remuneration_dirigeant", "annee", 2025),
    ("cession_titres", "annee_cession", 2025),  # le dernier barème connu de ce calcul
    ("plus_value_immobiliere", "annee_cession", 2026),
    ("rachat_assurance_vie", "annee_rachat", 2026),
    ("comparaison_enveloppes", "annee", 2026),
])
def test_l_annee_proposee_suit_le_jour(cle, nom, defaut):
    assert champ(cle, nom)["defaut"] == defaut
    assert champ(cle, nom)["note_defaut"] is None


def test_une_annee_hors_des_baremes_se_ramene_a_la_plus_proche():
    recente = champ("impot_revenu", "annee_revenus", date(2090, 1, 1))["defaut"]
    assert recente == champ("impot_revenu", "annee_revenus", date(1990, 1, 1))["defaut"]


def test_une_hypothese_de_marche_cite_sa_source():
    duree = champ("capacite_acquisition", "duree_ans")
    assert duree["defaut"] == 25 and "HCSF" in duree["note_defaut"]
    taux = champ("capacite_acquisition", "taux_annuel_pct")
    assert taux["defaut"] > 0 and "Journal officiel" in taux["note_defaut"]
    assert champ("capacite_acquisition", "taux_annuel_pct", date(1990, 1, 1))["defaut"] is None


def test_un_defaut_garde_son_genre():
    defauts = [c.defaut for k in catalogue(JOUR) for c in k.champs]
    assert any(d is True for d in defauts) and any(type(d) is int for d in defauts)


def test_les_conditions_d_affichage_nomment_un_champ_du_formulaire():
    vues = 0
    for calculateur in catalogue(JOUR):
        cles = {c.cle for c in calculateur.champs}
        assert set(calculateur.essentiels) <= cles
        for c in calculateur.champs:
            for lien in (c.si, c.sauf, c.defaut_au_dela):
                if lien:
                    vues += 1
                    assert lien.champ in cles
    assert vues


def test_calcul_rendu_par_le_moteur(api):
    r = api.post("/calculateurs/droit_partage", json={
        "parametres": {"actif_net_partage": 420000, "nature": "divorce_pacs"}})
    assert r.status_code == 200
    assert set(r.json()) == {"calculateur", *Presentation.__dataclass_fields__}
    assert r.json()["kpis"][0]["libelle"] == "Droit de partage"


def test_calcul_refus_rendu_en_200(api):
    r = api.post("/calculateurs/droit_partage", json={"parametres": {}})
    assert r.status_code == 200
    assert set(r.json()) == {"calculateur", "refus"} and "Il manque" in r.json()["refus"]
    r = api.post("/calculateurs/inconnu", json={"parametres": {}})
    assert (r.status_code, r.json()["refus"]) == (200, "Calculateur inconnu.")


def test_corps_mal_forme_explique_en_francais(api):
    r = api.post("/calculateurs/droit_partage", json={})
    assert (r.status_code, r.json()) == (422, {"detail": "« parametres » est obligatoire"})
    r = api.post("/calculateurs/droit_partage", content="{", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "JSON" in r.json()["detail"]
    assert api.get("/nulle-part").json()["detail"] == "Adresse inconnue : voir /docs"


# --- Les clients


def test_aller_retour_d_un_client(api):
    fiche = creer(api, revenu_salaires={"valeur": 120000, "statut": "saisie"})
    lien = f"/clients/{fiche['id']}"
    assert api.get(lien).json() == fiche
    assert api.get("/clients").json() == {"clients": [fiche], "illisibles": []}
    # L'identifiant du corps ne compte pas : c'est celui de l'adresse qui désigne le client.
    r = api.put(lien, json={**fiche, "id": INCONNU, "prenom": "Charlie", "nom": "MUNGER"})
    assert r.status_code == 200 and r.json()["id"] == fiche["id"] and r.json()["nom"] == "MUNGER"
    assert api.get(lien).json() == r.json()
    assert api.delete(lien).status_code == 204
    assert api.get(lien).status_code == 404


@pytest.mark.parametrize("identifiant", [INCONNU, "pas-un-identifiant"])
def test_client_inconnu_rend_404(api, identifiant):
    lien = f"/clients/{identifiant}"
    reponses = [
        api.get(lien), api.put(lien, json=BUFFETT), api.delete(lien),
        api.get(f"{lien}/preremplissage/budget"), deposer(api, identifiant),
    ]
    assert [(r.status_code, r.json()) for r in reponses] == [(404, {"detail": "Client introuvable"})] * 5


def test_valeur_invalide_rend_422_sans_la_recopier(api, caplog):
    caplog.set_level(logging.DEBUG)
    r = api.post("/clients", json={
        **BUFFETT, "champs": {"date_naissance": {"valeur": "GRAHAM-1894", "statut": "saisie"}}})
    assert r.status_code == 422
    assert "« Date de naissance » attend une date existante" in r.json()["detail"]
    r = api.post("/clients", json={**BUFFETT, "champs": {"tmi": {"valeur": "GRAHAM", "statut": "vu"}}})
    assert r.status_code == 422 and "statut" in r.json()["detail"]
    r = api.post("/clients", json={**BUFFETT, "nom": " "})
    assert r.status_code == 422 and "nom" in r.json()["detail"]
    assert api.post("/clients", json={**BUFFETT, "id": INCONNU}).status_code == 422
    assert "GRAHAM" not in r.text + caplog.text and "BUFFETT" not in caplog.text
    assert api.get("/clients").json()["clients"] == []


def test_fiche_abimee_reste_visible(api, tmp_path):
    fiche = creer(api)
    (tmp_path / "clients" / f"{fiche['id']}.json").write_text("{")
    assert api.get("/clients").json() == {"clients": [], "illisibles": [f"{fiche['id']}.json"]}
    r = api.get(f"/clients/{fiche['id']}")
    assert r.status_code == 500 and "abîmé" in r.json()["detail"]
    assert api.put(f"/clients/{fiche['id']}", json=BUFFETT).status_code == 500
    assert api.delete(f"/clients/{fiche['id']}").status_code == 204


def test_preremplissage(api):
    fiche = creer(api, date_naissance={"valeur": "1960-08-30", "statut": "saisie"})
    r = api.get(f"/clients/{fiche['id']}/preremplissage/per_deduction")
    valeur = r.json()["valeurs"]["age_souscripteur"]
    assert valeur["champs"] == ["date_naissance"] and valeur["origine"] == "Saisi à la main"
    assert "alerte" not in valeur and "objet_libelle" in r.json()
    assert api.get(f"/clients/{fiche['id']}/preremplissage/ifi").json() == {}


def test_champs_client_et_sante(api):
    assert [c["cle"] for c in api.get("/champs-client").json()] == list(CHAMPS_V1)
    assert api.get("/sante").json()["statut"] == "ok"


# --- Les documents


def test_document_sans_cle_rend_409_nomme(api):
    r = deposer(api, creer(api)["id"])
    assert r.status_code == 409 and r.json()["detail"] == "Aucune clé IA : ajoutez-la dans Réglages."
    assert SANS_CLE == r.json()["detail"]


def test_document_propose_ses_valeurs_et_les_enregistre(tmp_path):
    ia = Factice({"revenu_salaires": 120000})
    client = avec_ia(tmp_path, ia)
    fiche = creer(client)
    r = deposer(client, fiche["id"])
    assert r.status_code == 200, r.text
    corps = r.json()
    assert set(corps) == {"lecture", "fiche", "conflits"} and corps["conflits"] == []
    assert corps["lecture"]["valeurs"]["revenu_salaires"]["statut"] == "proposee"
    assert corps["fiche"]["champs"]["revenu_salaires"]["valeur"] == 120000
    assert client.get(f"/clients/{fiche['id']}").json() == corps["fiche"]
    assert ia.demandes[-1] == ("mistral", CLE)
    # Le document ne reste pas sur le disque.
    fichiers = {p.name for p in tmp_path.rglob("*") if p.is_file()}
    assert fichiers == {"reglages.json", f"{fiche['id']}.json"}


@pytest.mark.parametrize("statut", ["validee", "saisie"])
def test_document_ne_remplace_pas_une_valeur_validee(tmp_path, statut):
    client = avec_ia(tmp_path, Factice({"revenu_salaires": 120000}))
    gardee = {"valeur": 90000, "statut": statut, "source": None, "extrait": None}
    fiche = creer(client, revenu_salaires=gardee)
    corps = deposer(client, fiche["id"]).json()
    assert corps["fiche"]["champs"]["revenu_salaires"] == gardee
    [conflit] = corps["conflits"]
    assert conflit["cle"] == "revenu_salaires" and conflit["actuelle"] == gardee
    assert conflit["proposee"]["valeur"] == 120000
    assert client.get(f"/clients/{fiche['id']}").json()["champs"]["revenu_salaires"] == gardee


def test_document_d_accord_avec_la_fiche_ne_signale_rien(tmp_path):
    client = avec_ia(tmp_path, Factice({"revenu_salaires": 120000}))
    fiche = creer(client, revenu_salaires={"valeur": 120000, "statut": "validee"})
    corps = deposer(client, fiche["id"]).json()
    assert corps["conflits"] == []
    assert corps["fiche"]["champs"]["revenu_salaires"]["statut"] == "validee"


def test_document_remplit_un_champ_vide_ou_seulement_propose(tmp_path):
    client = avec_ia(tmp_path, Factice({"revenu_salaires": 120000}))
    for ancienne in ({"valeur": None, "statut": "saisie"}, {"valeur": 1, "statut": "proposee"}):
        fiche = creer(client, revenu_salaires=ancienne)
        corps = deposer(client, fiche["id"]).json()
        assert corps["fiche"]["champs"]["revenu_salaires"]["valeur"] == 120000
        # Un autre document disait autre chose : la valeur remplacée n'est pas perdue en silence.
        assert [c["actuelle"]["valeur"] for c in corps["conflits"]] == (
            [1] if ancienne["statut"] == "proposee" else [])


def test_l_extrait_suit_la_proposition_et_disparait_a_la_decision(tmp_path):
    class Citante(Factice):
        def extraire(self, pages, consigne):
            return json.dumps({"revenu_salaires": {
                "valeur": 120000, "page": 1, "extrait": "Salaires : 120 000 €"}})

    client = avec_ia(tmp_path, Citante())
    lien = f"/clients/{creer(client)['id']}"
    deposer(client, lien.rsplit("/", 1)[-1])
    fiche = client.get(lien).json()
    proposee = fiche["champs"]["revenu_salaires"]
    assert proposee["extrait"] == "Salaires : 120 000 €"
    # Même si l'écran l'oublie dans sa demande, l'extrait part avec la décision.
    fiche["champs"]["revenu_salaires"] = {**proposee, "statut": "validee"}
    assert client.put(lien, json=fiche).json()["champs"]["revenu_salaires"]["extrait"] is None
    assert "Salaires" not in next((tmp_path / "clients").glob("*.json")).read_text()


def test_un_extrait_trop_long_est_refuse(api):
    v = {"valeur": 1, "statut": "proposee", "extrait": "a" * 201}
    assert api.post("/clients", json={**BUFFETT, "champs": {"revenu_salaires": v}}).status_code == 422


def test_une_fiche_perimee_n_ecrase_pas_la_plus_recente(api):
    ancienne = creer(api)
    lien = f"/clients/{ancienne['id']}"
    r = api.put(lien, json={**ancienne, "prenom": "Charlie"})
    assert r.status_code == 200 and r.json()["revision"] > ancienne["revision"]
    refus = api.put(lien, json={**ancienne, "prenom": "Benjamin"})
    assert refus.status_code == 409 and "modifiée" in refus.json()["detail"]
    assert api.get(lien).json() == r.json()


def test_une_fiche_lue_avant_les_propositions_ne_les_efface_pas(tmp_path):
    client = avec_ia(tmp_path, Factice({"revenu_salaires": 120000}))
    ancienne = creer(client)
    deposer(client, ancienne["id"])
    lien = f"/clients/{ancienne['id']}"
    assert client.put(lien, json=ancienne).status_code == 409
    assert "revenu_salaires" in client.get(lien).json()["champs"]


def test_une_fiche_enregistree_sans_revision_se_lit_et_se_modifie(api, tmp_path):
    fiche = creer(api)
    chemin = tmp_path / "clients" / f"{fiche['id']}.json"
    contenu = json.loads(chemin.read_text())
    del contenu["revision"]
    chemin.write_text(json.dumps(contenu))
    lien = f"/clients/{fiche['id']}"
    lue = api.get(lien).json()
    assert lue["revision"] == 0
    assert api.put(lien, json=lue).json()["revision"] == 1


def test_un_document_ne_part_pas_chez_une_autre_ia_que_celle_annoncee(tmp_path):
    ia = Factice({"revenu_salaires": 120000})
    client = avec_ia(tmp_path, ia)
    client.put("/reglages", json={"fournisseur": "anthropic", "cle": CLE})
    lien = f"/clients/{creer(client)['id']}/documents"
    demandes = len(ia.demandes)
    fichier = {"fichier": ("avis.pdf", PDF_AVIS_BUFFETT)}
    refus = client.post(lien, files=fichier, data={"fournisseur": "mistral"})
    assert refus.status_code == 409 and "Anthropic" in refus.json()["detail"]
    assert len(ia.demandes) == demandes
    assert client.post(lien, files=fichier, data={"fournisseur": "anthropic"}).status_code == 200


def test_modification_faite_pendant_la_lecture_est_gardee(tmp_path):
    ia = Factice({"revenu_salaires": 120000})
    client = avec_ia(tmp_path, ia)
    lien = f"/clients/{creer(client)['id']}"
    tmi = {"valeur": "30", "statut": "saisie"}

    def modifier():
        assert client.put(lien, json={**BUFFETT, "champs": {"tmi": tmi}}).status_code == 200

    ia.pendant = modifier
    r = deposer(client, lien.rsplit("/", 1)[-1])
    assert r.status_code == 200
    assert client.get(lien).json()["champs"].keys() == {"tmi", "revenu_salaires"}


def test_client_supprime_pendant_la_lecture_ne_revient_pas(tmp_path):
    ia = Factice({"revenu_salaires": 120000})
    client = avec_ia(tmp_path, ia)
    lien = f"/clients/{creer(client)['id']}"
    ia.pendant = lambda: client.delete(lien)
    assert deposer(client, lien.rsplit("/", 1)[-1]).status_code == 404
    assert client.get("/clients").json()["clients"] == []


def test_une_ecriture_attend_la_fin_de_la_fusion(tmp_path, monkeypatch):
    """Une modification arrivée entre la relecture et l'écriture passe après, sans se perdre."""
    client = avec_ia(tmp_path, Factice({"revenu_salaires": 120000}))
    lien = f"/clients/{creer(client)['id']}"
    vraie, fils, finies = main.fusionner, [], []

    def fusion_lente(*args):
        def modifier():
            client.put(lien, json={"nom": "MUNGER", "prenom": "Charlie"})
            finies.append(True)

        fils.append(threading.Thread(target=modifier))
        fils[0].start()
        fils[0].join(0.3)
        assert not finies
        return vraie(*args)

    monkeypatch.setattr(main, "fusionner", fusion_lente)
    assert deposer(client, lien.rsplit("/", 1)[-1]).status_code == 200
    fils[0].join(5)
    assert client.get(lien).json()["nom"] == "MUNGER"


def test_document_sans_texte_rend_422(tmp_path):
    client = avec_ia(tmp_path, Factice())
    r = deposer(client, creer(client)["id"], PDF_SCANNE_VIDE)
    assert (r.status_code, r.json()["detail"]) == (422, SANS_TEXTE)


def test_panne_de_l_ia_rend_502(tmp_path):
    client = avec_ia(tmp_path, Factice(erreur=LectureRefusee("Mistral est en panne")))
    r = deposer(client, creer(client)["id"])
    assert (r.status_code, r.json()["detail"]) == (502, "Mistral est en panne")


def test_reponse_illisible_de_l_ia_rend_502(tmp_path):
    class Bavarde(Factice):
        def extraire(self, pages, consigne):
            return "Voici les valeurs"

    client = avec_ia(tmp_path, Bavarde())
    assert deposer(client, creer(client)["id"]).status_code == 502


@pytest.mark.parametrize("genre", [Mistral, Anthropic])
def test_cle_refusee_par_le_fournisseur_rend_409(tmp_path, genre):
    refus = httpx.MockTransport(lambda demande: httpx.Response(401))
    client = avec_ia(tmp_path, lambda nom, cle: genre(cle, transport=refus))
    r = deposer(client, creer(client)["id"])
    assert r.status_code == 409 and "Clé refusée" in r.json()["detail"]


def test_le_code_409_ne_tient_pas_au_texte_du_motif(tmp_path):
    """C'est l'attribut qui compte : ni le mot « Clé » en tête, ni son absence."""
    for motif, cle_refusee, code in (
        ("Accès refusé par Mistral", True, 409), ("Clé de lecture perdue par Mistral", False, 502),
    ):
        client = avec_ia(tmp_path, Factice(erreur=LectureRefusee(motif, cle_refusee=cle_refusee)))
        r = deposer(client, creer(client)["id"])
        assert (r.status_code, r.json()["detail"]) == (code, motif)


def test_document_trop_lourd_est_refuse(tmp_path):
    client = avec_ia(tmp_path, Factice())
    r = deposer(client, creer(client)["id"], b"0" * (TAILLE_MAX + 1))
    assert r.status_code == 413 and "20 Mo" in r.json()["detail"]


def test_un_envoi_trop_lourd_s_arrete_pendant_la_reception(tmp_path):
    """Le client de test lit tout l'envoi d'avance : l'application est appelée directement."""
    client = avec_ia(tmp_path, Factice())
    chemin = f"/clients/{creer(client)['id']}/documents"
    mega = 1024 * 1024
    entete = b'--x\r\nContent-Disposition: form-data; name="fichier"; filename="a.pdf"\r\n\r\n'
    morceaux = iter([entete, *[b"0" * mega] * 60])
    demandes, reponses = 0, []

    async def recevoir():
        nonlocal demandes
        demandes += 1
        return {"type": "http.request", "body": next(morceaux), "more_body": True}

    async def envoyer(message):
        reponses.append(message)

    asyncio.run(client.app({
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
        "scheme": "http", "path": chemin, "raw_path": chemin.encode(), "query_string": b"",
        "root_path": "", "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8765),
        "headers": [(b"host", b"127.0.0.1:8765"),
                    (b"content-type", b"multipart/form-data; boundary=x")],
    }, recevoir, envoyer))
    assert reponses[0]["status"] == 413
    # L'en-tête, 20 Mo acceptés, puis le morceau de trop : les 39 suivants ne sont jamais lus.
    assert demandes == TAILLE_MAX // mega + 2


def test_un_document_recu_ne_passe_pas_par_le_disque(tmp_path, monkeypatch):
    client = avec_ia(tmp_path, Factice({}))
    identifiant = creer(client)["id"]

    def interdit(*args, **kwargs):
        raise AssertionError("fichier temporaire créé")

    monkeypatch.setattr("tempfile.TemporaryFile", interdit)
    monkeypatch.setattr("tempfile.SpooledTemporaryFile.rollover", interdit)
    lourd = PDF_AVIS_BUFFETT + b"\n%" + b"0" * (3 * 1024 * 1024)
    assert deposer(client, identifiant, lourd).status_code == 200


# --- Les réglages


def test_reglages_ne_renvoient_jamais_la_cle(api, tmp_path):
    assert api.get("/reglages").json() == {
        "fournisseur": "mistral", "cle_posee": False,
        "cles_posees": {"mistral": False, "anthropic": False}, "cabinet": ""}
    r = api.put("/reglages", json={"fournisseur": "anthropic", "cle": CLE})
    attendu = {"fournisseur": "anthropic", "cle_posee": True,
               "cles_posees": {"mistral": False, "anthropic": True}, "cabinet": ""}
    assert r.json() == attendu and api.get("/reglages").json() == attendu
    assert CLE not in r.text and CLE[:6] not in r.text and CLE[-6:] not in r.text
    fichier = tmp_path / "reglages.json"
    assert stat.S_IMODE(fichier.stat().st_mode) == 0o600
    assert stat.S_IMODE(tmp_path.stat().st_mode) & 0o077 == 0


def test_nommer_le_cabinet_garde_les_cles_et_inversement(api):
    api.put("/reglages", json={"fournisseur": "mistral", "cle": CLE})
    r = api.put("/reglages/cabinet", json={"nom": "  Cabinet Exemple "})
    assert r.status_code == 200 and r.json()["cabinet"] == "Cabinet Exemple" and r.json()["cle_posee"]
    api.put("/reglages", json={"fournisseur": "anthropic"})
    assert api.delete("/reglages/cle/mistral").json()["cabinet"] == "Cabinet Exemple"
    assert api.put("/reglages/cabinet", json={"nom": "x" * 81}).status_code == 422
    assert api.put("/reglages/cabinet", json={"nom": ""}).json()["cabinet"] == ""


def test_changer_de_fournisseur_garde_les_deux_cles(api):
    api.put("/reglages", json={"fournisseur": "mistral", "cle": CLE})
    api.put("/reglages", json={"fournisseur": "anthropic", "cle": CLE})
    r = api.put("/reglages", json={"fournisseur": "mistral"})
    assert r.json()["cles_posees"] == {"mistral": True, "anthropic": True}
    r = api.delete("/reglages/cle/mistral")
    assert r.status_code == 200 and r.json()["cles_posees"] == {"mistral": False, "anthropic": True}
    assert r.json()["fournisseur"] == "mistral"
    assert api.delete("/reglages/cle/autre").status_code == 422


@pytest.mark.parametrize("cle", ["", "  ", "secret coupé", "x" * 501])
def test_cle_mal_copiee_refusee_sans_la_recopier(api, cle, caplog):
    caplog.set_level(logging.DEBUG)
    r = api.put("/reglages", json={"fournisseur": "mistral", "cle": cle})
    assert r.status_code == 422
    assert "secret" not in r.text + caplog.text and "xxx" not in r.text + caplog.text
    assert api.get("/reglages").json()["cle_posee"] is False


@pytest.mark.parametrize("contenu", ["{", "[]", '{"fournisseur": "autre"}', "\xff"])
def test_reglages_abimes_repartent_de_zero(api, tmp_path, contenu):
    (tmp_path / "reglages.json").write_text(contenu, encoding="latin-1")
    assert api.get("/reglages").json()["cle_posee"] is False
    assert api.put("/reglages", json={"fournisseur": "mistral", "cle": CLE}).json()["cle_posee"]


# --- L'accès, réservé au poste


ADRESSES = ["/calculateurs", "/clients", "/reglages", "/sante", "/docs", "/openapi.json",
            "/static-offline-docs/swagger-ui.css", "/nulle-part"]


@pytest.mark.parametrize("adresse", ADRESSES)
def test_autre_hote_ou_autre_site_refuse_partout(api, adresse):
    for entetes in (
        {"Host": "exemple.fr"}, {"Host": "exemple.fr:8765"}, {"Host": "127.0.0.1"},
        {"Host": "127.0.0.1:9000"}, {"Host": "127.0.0.1:8765.exemple.fr"}, {"Host": ""},
        {"Origin": "https://exemple.fr"}, {"Origin": "null"}, {"Origin": ""},
        {"Origin": "http://127.0.0.1:3000"}, {"Origin": "https://127.0.0.1:3765"},
        {"Origin": f"{ECRAN}.exemple.fr"},
    ):
        r = api.get(adresse, headers=entetes)
        assert r.status_code == 403, entetes
        assert "access-control-allow-origin" not in r.headers


def test_deux_entetes_ne_trompent_pas_la_garde(api):
    for nom, bonne, autre in (("Host", "127.0.0.1:8765", "exemple.fr"),
                              ("Origin", ECRAN, "https://exemple.fr")):
        for paire in ([bonne, autre], [autre, bonne]):
            r = api.get("/sante", headers=[(nom, v) for v in paire])
            assert r.status_code == 403


def test_un_envoi_d_un_autre_site_n_ecrit_rien(api):
    """Un formulaire caché part sans la vérification CORS du navigateur : la garde l'arrête."""
    fiche = creer(api)
    for methode, lien in (("POST", "/clients"), ("DELETE", f"/clients/{fiche['id']}"),
                          ("OPTIONS", "/clients")):
        r = api.request(methode, lien, content=json.dumps(BUFFETT), headers={
            "Origin": "https://exemple.fr", "Content-Type": "text/plain"})
        assert r.status_code == 403
    assert api.get("/clients").json()["clients"] == [fiche]


@pytest.mark.parametrize("origine", [ECRAN, "http://localhost:3765"])
def test_l_ecran_est_autorise(api, origine):
    r = api.get("/sante", headers={"Origin": origine})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == origine
    r = api.options(f"/clients/{INCONNU}", headers={
        "Origin": origine, "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 200 and "PUT" in r.headers["access-control-allow-methods"]


def test_une_erreur_imprevue_ne_montre_rien_du_client(tmp_path, monkeypatch, caplog):
    def panne(*args, **kwargs):
        raise RuntimeError("salaire de Warren BUFFETT")

    monkeypatch.setattr(main, "calculer_preremplissage", panne)
    client = ouvrir(tmp_path)
    r = client.get(f"/clients/{creer(client)['id']}/preremplissage/budget", headers={"Origin": ECRAN})
    assert r.status_code == 500 and r.headers["access-control-allow-origin"] == ECRAN
    assert "BUFFETT" not in r.text + caplog.text and "RuntimeError" in caplog.text


# --- La page de documentation


def test_la_documentation_se_lit_sans_internet(api):
    page = api.get("/docs")
    assert page.status_code == 200 and "https://" not in page.text
    for fichier in ("swagger-ui-bundle.js", "swagger-ui.css", "favicon.png"):
        assert f"/static-offline-docs/{fichier}" in page.text
        assert api.get(f"/static-offline-docs/{fichier}").status_code == 200
    # Le bouton « Execute » de la page envoie l'adresse de l'API comme origine.
    r = api.post("/calculateurs/droit_partage", json={"parametres": {}}, headers={"Origin": ADRESSE})
    assert r.status_code == 200


def test_chaque_route_est_decrite(api):
    schema = api.get("/openapi.json").json()
    for chemin, methodes in schema["paths"].items():
        for methode, route in methodes.items():
            nom = f"{methode} {chemin}"
            assert route.get("summary") and route.get("description") and route.get("tags"), nom
            bonnes = [r for code, r in route["responses"].items() if code.startswith("2")]
            assert bonnes, nom
            if "204" not in route["responses"]:
                assert bonnes[0]["content"]["application/json"]["schema"], nom
            corps = route.get("requestBody", {}).get("content", {}).get("application/json")
            if corps:
                modele = schema["components"]["schemas"][corps["schema"]["$ref"].rsplit("/", 1)[-1]]
                assert modele.get("examples"), nom
    assert "HTTPValidationError" not in schema["components"]["schemas"]


def test_les_exemples_de_la_documentation_fonctionnent(api):
    schemas = api.get("/openapi.json").json()["components"]["schemas"]
    exemple = schemas["DemandeDeCalcul"]["examples"][0]
    assert "refus" not in api.post("/calculateurs/droit_partage", json=exemple).json()
    fiche = api.post("/clients", json=schemas["NouveauClient"]["examples"][0])
    assert fiche.status_code == 201
    lien = f"/clients/{fiche.json()['id']}"
    assert api.put(lien, json=schemas["ClientModifie"]["examples"][0]).status_code == 200
    assert api.put("/reglages", json=schemas["NouveauxReglages"]["examples"][0]).status_code == 200
    assert api.put("/reglages/cabinet", json=schemas["NomDuCabinet"]["examples"][0]).status_code == 200
