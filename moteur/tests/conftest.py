"""Les tests ne parlent au moteur URSSAF de l'application que sous la marque `moteur_social`."""

import hashlib
import json
from pathlib import Path

import pytest

from calculateurs_charlie import moteur_social

MARQUE = "moteur_social"
ENREGISTREES = Path(__file__).parent / "fixtures" / "moteur_social_references.json"


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        f"{MARQUE}: interroge l'application lancée sur ce poste ; exclu sans `-m {MARQUE}`",
    )


def pytest_collection_modifyitems(config, items):
    if MARQUE in config.option.markexpr:
        return
    ecartes = [i for i in items if i.get_closest_marker(MARQUE)]
    if ecartes:
        config.hook.pytest_deselected(items=ecartes)
        items[:] = [i for i in items if not i.get_closest_marker(MARQUE)]


@pytest.fixture(autouse=True)
def sans_moteur_urssaf(request, monkeypatch):
    """Hors de la marque, l'adresse du moteur ne répond pas, même si l'application tourne."""
    if not request.node.get_closest_marker(MARQUE):
        monkeypatch.setenv("MOTEUR_SOCIAL_URL", "http://127.0.0.1:1/")


@pytest.fixture
def moteur_urssaf_rejoue(monkeypatch):
    """Le moteur URSSAF remplacé par ses réponses enregistrées, retrouvées par leur demande."""
    contenu = json.loads(ENREGISTREES.read_text(encoding="utf-8"))

    def rejouer(demandes: list[dict]) -> list[dict]:
        sortie = []
        for demande in demandes:
            canon = json.dumps(demande, ensure_ascii=False, sort_keys=True)
            cle = hashlib.sha256(canon.encode("utf-8")).hexdigest()[:20]
            assert cle in contenu["reponses"], f"réponse non enregistrée : {canon[:160]}"
            lue = contenu["reponses"][cle]
            sortie.append({"valeurs": lue["v"], "manquantes": contenu["hypotheses"][lue["h"]]})
        return sortie

    monkeypatch.setattr(moteur_social, "evaluer", rejouer)
