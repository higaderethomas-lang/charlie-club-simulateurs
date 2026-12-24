"""Le client du moteur URSSAF : les cotisations d'un dirigeant, demandées à l'application du poste.

Les règles publiques de l'URSSAF s'exécutent en JavaScript, dans l'application. Ce qui circule
n'est pas nominatif : une rémunération, une forme d'exercice, une année. Une panne lève
`MoteurSocialIndisponible` ; aucun taux recopié ne prend le relais.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import urllib.error
import urllib.request

from calculateurs_charlie.boite_a_outils.dirigeant import MoteurSocialIndisponible

URL_PAR_DEFAUT = "http://127.0.0.1:3765/api/moteur-social"
DELAI_SECONDES = 20.0


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# Ni proxy ni redirection : l'appel ne va qu'à l'adresse demandée.
_OUVREUR = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SansRedirection)


def url_du_moteur() -> str:
    return (os.environ.get("MOTEUR_SOCIAL_URL") or URL_PAR_DEFAUT).strip()


def _nombre_ou_rien(valeur: object) -> bool:
    if valeur is None:
        return True
    try:
        return type(valeur) in (int, float) and math.isfinite(valeur)
    except OverflowError:  # un entier trop grand pour un flottant
        return False


def _lisible(demande: dict, reponse: object) -> bool:
    """Chaque sortie demandée est là, et chaque valeur est un nombre ou null."""
    if not isinstance(reponse, dict) or not isinstance(reponse.get("manquantes", []), list):
        return False
    valeurs = reponse.get("valeurs")
    return (
        isinstance(valeurs, dict)
        and all(nom in valeurs for nom in demande["sorties"])
        and all(_nombre_ou_rien(v) for v in valeurs.values())
    )


def evaluer(demandes: list[dict]) -> list[dict]:
    """Les réponses du moteur, une par demande, dans l'ordre."""
    # Hors du `try` : une demande impossible à écrire est un défaut du code, pas une panne.
    envoi = json.dumps({"demandes": demandes}, ensure_ascii=False).encode("utf-8")
    try:
        requete = urllib.request.Request(
            url_du_moteur(),
            data=envoi,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _OUVREUR.open(requete, timeout=DELAI_SECONDES) as reponse:
            statut, corps = reponse.status, reponse.read()
    except urllib.error.HTTPError as exc:
        exc.close()
        raise MoteurSocialIndisponible(f"Le moteur social a répondu {exc.code}.") from exc
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise MoteurSocialIndisponible(f"Moteur social injoignable : {type(exc).__name__}.") from exc
    if statut != 200:
        raise MoteurSocialIndisponible(f"Le moteur social a répondu {statut}.")
    try:
        reponses = json.loads(corps)["reponses"]
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise MoteurSocialIndisponible("Réponse du moteur social illisible.") from exc
    if (
        not isinstance(reponses, list)
        or len(reponses) != len(demandes)
        or not all(_lisible(d, r) for d, r in zip(demandes, reponses))
    ):
        raise MoteurSocialIndisponible("Réponse du moteur social illisible.")
    return reponses
