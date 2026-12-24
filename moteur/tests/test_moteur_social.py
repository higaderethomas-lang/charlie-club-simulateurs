"""Le client du moteur URSSAF : ce qu'il envoie, ce qu'il rend, et chaque panne nommée."""

import json
import socket
import threading
import time
from contextlib import contextmanager
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from calculateurs_charlie import moteur_social
from calculateurs_charlie.boite_a_outils.dirigeant import MoteurSocialIndisponible
from calculateurs_charlie.calcul import calculer

REFERENCES = Path(__file__).parent / "references"
JOUR = date(2026, 12, 23)
DIRIGEANT = ["remuneration_dirigeant", "comparaison_statuts_dirigeant"]
MOTIF = "Moteur URSSAF indisponible : lancez l'application pour ce calculateur."
DEMANDES = [{"modele": "independant", "situation": {"date": "01/01/2026"}, "sorties": ["é"]}]
REPONSES = [{"valeurs": {"é": 12.5}, "manquantes": ["entreprise . TVA"]}]


def reference(cle: str) -> dict:
    return json.loads((REFERENCES / f"{cle}.json").read_text(encoding="utf-8"))


def en_json(resultat: dict) -> dict:
    return json.loads(json.dumps(resultat, ensure_ascii=False, allow_nan=False))


@contextmanager
def serveur(monkeypatch, corps: bytes, statut: int = 200, attente: float = 0, entetes: dict | None = None):
    """Un moteur de remplacement sur ce poste ; rend les requêtes reçues."""
    recues = []

    class Reponse(BaseHTTPRequestHandler):
        def do_POST(self):
            lu = self.rfile.read(int(self.headers["Content-Length"]))
            recues.append((self.path, dict(self.headers), json.loads(lu)))
            time.sleep(attente)
            try:
                self.send_response(statut)
                for nom, valeur in (entetes or {}).items():
                    self.send_header(nom, valeur)
                self.end_headers()
                self.wfile.write(corps)
            except OSError:
                pass  # le client a déjà raccroché

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Reponse)
    fil = threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True)
    fil.start()
    monkeypatch.setenv("MOTEUR_SOCIAL_URL", f"http://127.0.0.1:{http.server_port}/api/moteur-social")
    try:
        yield recues
    finally:
        http.shutdown()
        http.server_close()
        fil.join()


def en_octets(objet: object) -> bytes:
    return json.dumps(objet, ensure_ascii=False).encode("utf-8")


def test_adresse_par_defaut_et_par_l_environnement(monkeypatch):
    monkeypatch.delenv("MOTEUR_SOCIAL_URL")
    assert moteur_social.url_du_moteur() == "http://127.0.0.1:3765/api/moteur-social"
    monkeypatch.setenv("MOTEUR_SOCIAL_URL", " http://127.0.0.1:4000/x ")
    assert moteur_social.url_du_moteur() == "http://127.0.0.1:4000/x"


def test_les_demandes_partent_et_les_reponses_reviennent(monkeypatch):
    with serveur(monkeypatch, en_octets({"reponses": REPONSES, "versions": {}})) as recues:
        assert moteur_social.evaluer(DEMANDES) == REPONSES
    ((chemin, entetes, corps),) = recues
    assert chemin == "/api/moteur-social"
    assert corps == {"demandes": DEMANDES}
    assert entetes["Content-Type"] == "application/json"
    assert "Origin" not in entetes


def test_un_proxy_du_poste_ne_detourne_pas_l_appel(monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.setenv("no_proxy", "")
    with serveur(monkeypatch, en_octets({"reponses": REPONSES})):
        assert moteur_social.evaluer(DEMANDES) == REPONSES


def test_panne_rend_moteur_indisponible(monkeypatch):
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        port_libre = prise.getsockname()[1]
    monkeypatch.setenv("MOTEUR_SOCIAL_URL", f"http://127.0.0.1:{port_libre}/")
    with pytest.raises(MoteurSocialIndisponible, match="injoignable"):
        moteur_social.evaluer(DEMANDES)


def test_un_moteur_trop_lent_rend_moteur_indisponible(monkeypatch):
    assert moteur_social.DELAI_SECONDES == 20.0
    monkeypatch.setattr(moteur_social, "DELAI_SECONDES", 0.05)
    with serveur(monkeypatch, en_octets({"reponses": REPONSES}), attente=0.3):
        with pytest.raises(MoteurSocialIndisponible):
            moteur_social.evaluer(DEMANDES)


@pytest.mark.parametrize("adresse", ["pas une adresse", "http://", "http://127.0.0.1:port/", "file:///etc/hosts"])
def test_une_adresse_fausse_rend_moteur_indisponible(monkeypatch, adresse):
    monkeypatch.setenv("MOTEUR_SOCIAL_URL", adresse)
    with pytest.raises(MoteurSocialIndisponible):
        moteur_social.evaluer(DEMANDES)


@pytest.mark.parametrize("statut", [302, 403, 413, 422, 500])
def test_un_refus_rend_moteur_indisponible(monkeypatch, statut):
    with serveur(monkeypatch, en_octets({"reponses": REPONSES}), statut=statut):
        with pytest.raises(MoteurSocialIndisponible, match=str(statut)):
            moteur_social.evaluer(DEMANDES)


@pytest.mark.parametrize(
    "corps",
    [
        b"<html>",
        b"\xff\xfe\xfa",
        b"",
        b"[]",
        b"null",
        b"{}",
        b'{"reponses": {}}',
        b'{"reponses": []}',
        b'{"reponses": [null]}',
        b'{"reponses": [{"valeurs": [1]}]}',
        b'{"reponses": [{"valeurs": {"\xc3\xa9": 1}, "manquantes": 3}]}',
        b'{"reponses": [{"valeurs": {}}]}',
        b'{"reponses": [{"valeurs": {"autre": 1}}]}',
        b'{"reponses": [{"valeurs": {"\xc3\xa9": "12"}}]}',
        b'{"reponses": [{"valeurs": {"\xc3\xa9": true}}]}',
        b'{"reponses": [{"valeurs": {"\xc3\xa9": NaN}}]}',
        b'{"reponses": [{"valeurs": {"\xc3\xa9": 1' + b"0" * 400 + b"}}]}",
        b"[" * 200_000,
    ],
)
def test_reponse_illisible_rend_moteur_indisponible(monkeypatch, corps):
    with serveur(monkeypatch, corps):
        with pytest.raises(MoteurSocialIndisponible, match="illisible"):
            moteur_social.evaluer(DEMANDES)


def test_une_valeur_nulle_est_une_reponse(monkeypatch):
    """Le moteur rend null quand il ne conclut pas : le calcul l'écarte lui-même."""
    reponses = [{"valeurs": {"é": None}, "manquantes": []}]
    with serveur(monkeypatch, en_octets({"reponses": reponses})):
        assert moteur_social.evaluer(DEMANDES) == reponses


@pytest.mark.parametrize("statut", [301, 302, 303, 307, 308])
def test_une_redirection_n_est_pas_suivie(monkeypatch, statut):
    suivies = []

    class Ailleurs(BaseHTTPRequestHandler):
        def do_GET(self):
            suivies.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(en_octets({"reponses": REPONSES}))

        do_POST = do_GET

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Ailleurs) as ailleurs:
        threading.Thread(target=ailleurs.serve_forever, args=(0.01,), daemon=True).start()
        vers = {"Location": f"http://127.0.0.1:{ailleurs.server_port}/"}
        try:
            with serveur(monkeypatch, b"", statut=statut, entetes=vers):
                with pytest.raises(MoteurSocialIndisponible, match=str(statut)):
                    moteur_social.evaluer(DEMANDES)
        finally:
            ailleurs.shutdown()
    assert suivies == []


def test_une_demande_impossible_a_ecrire_est_un_defaut_du_code_pas_une_panne():
    en_boucle: dict = {"sorties": ["é"]}
    en_boucle["situation"] = en_boucle
    for demande, erreur in (({"sorties": [object()]}, TypeError), (en_boucle, ValueError)):
        with pytest.raises(erreur):
            moteur_social.evaluer([demande])


def test_une_reponse_tronquee_rend_moteur_indisponible(monkeypatch):
    with serveur(monkeypatch, b'{"reponses"', entetes={"Content-Length": "5000"}):
        with pytest.raises(MoteurSocialIndisponible):
            moteur_social.evaluer(DEMANDES)


@pytest.mark.parametrize("cle", DIRIGEANT)
def test_calculateur_dirigeant_sans_moteur_refuse_proprement(cle):
    resultat = calculer(cle, reference(cle)["parametres"], jour=JOUR)
    assert resultat == {"calculateur": cle, "refus": MOTIF}


@pytest.mark.moteur_social
@pytest.mark.parametrize("cle", DIRIGEANT)
def test_meme_resultat_que_la_reference_avec_l_application(cle):
    ref = reference(cle)
    assert en_json(calculer(cle, ref["parametres"], jour=JOUR)) == ref["attendu"]
