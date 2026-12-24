"""Les cas du calculateur « rémunération du dirigeant », et le rejeu des réponses enregistrées du
moteur public. Tous les montants sont fictifs.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from calculateurs_charlie.boite_a_outils.dirigeant import GERANT_MAJORITAIRE, PRESIDENT_SAS

FICHIER = Path(__file__).parent / "fixtures" / "moteur_social_dirigeant.json"

_FOYER = {"nombre_parts": 2.0, "situation": "couple", "annee": 2025}
_MARTINIQUE = "guadeloupe_martinique_reunion"

CAS: dict[str, dict] = {
    "president_metropole": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 100_000.0, **_FOYER,
    },
    "president_martinique": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 100_000.0, "domicile": "guadeloupe_martinique_reunion", **_FOYER,
    },
    "president_sans_remuneration": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 0.0, **_FOYER,
    },
    "president_moitie_en_reserve": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 60_000.0, "part_distribuee_pct": 50.0, **_FOYER,
    },
    "president_avec_autres_revenus": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 100_000.0, "autres_revenus_imposables": 40_000.0, **_FOYER,
    },
    "president_remuneration_infime": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 250.0, **_FOYER,
    },
    "gerant_metropole": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 80_000.0, "base_dividendes": 50_000.0, **_FOYER,
    },
    "gerant_petit_capital": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 80_000.0, "base_dividendes": 1_000.0, **_FOYER,
    },
    "gerant_artisan": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 80_000.0, "base_dividendes": 50_000.0, "activite": "artisanale",
        **_FOYER,
    },
    "gerant_sans_remuneration": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 0.0, "base_dividendes": 50_000.0, **_FOYER,
    },
    **{
        f"gerant_martinique_{k}k": {
            "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
            "cout_remuneration": k * 1_000.0, "base_dividendes": 50_000.0,
            "part_distribuee_pct": 0.0, "domicile": _MARTINIQUE, **_FOYER,
        }
        for k in (30, 80, 120)
    },
    "gerant_martinique_troisieme_annee": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 80_000.0, "base_dividendes": 50_000.0,
        "part_distribuee_pct": 0.0, "domicile": _MARTINIQUE,
        "anciennete_activite": "troisieme_annee", **_FOYER,
    },
    "gerant_martinique_dividende": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 80_000.0, "base_dividendes": 50_000.0, "domicile": _MARTINIQUE,
        **_FOYER,
    },
    "president_quatre_trimestres": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 0.0, "trimestres_minimum": 4, **_FOYER,
    },
    "president_reserve_et_remuneration": {
        "statut": PRESIDENT_SAS, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 0.0, "reserve_minimum": 30_000.0,
        "remuneration_minimum": 40_000.0, **_FOYER,
    },
    "gerant_quatre_trimestres": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 0.0, "base_dividendes": 50_000.0, "trimestres_minimum": 4,
        **_FOYER,
    },
    "gerant_martinique_sans_remuneration": {
        "statut": GERANT_MAJORITAIRE, "resultat_avant_remuneration": 150_000.0,
        "cout_remuneration": 0.0, "base_dividendes": 50_000.0, "domicile": _MARTINIQUE,
        **_FOYER,
    },
}


def cle_de_demande(demande: dict) -> str:
    canon = json.dumps(demande, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()[:20]


def compacter(reponses: dict[str, dict]) -> dict:
    hypotheses: list[list[str]] = []
    compactes = {}
    for cle, reponse in reponses.items():
        manquantes = list(reponse.get("manquantes") or [])
        if manquantes not in hypotheses:
            hypotheses.append(manquantes)
        compactes[cle] = {
            "h": hypotheses.index(manquantes),
            "v": {
                nom: (None if valeur is None else round(valeur, 2))
                for nom, valeur in (reponse.get("valeurs") or {}).items()
            },
        }
    return {"hypotheses": hypotheses, "reponses": compactes}


class RejeuIncomplet(AssertionError):
    pass


def evaluateur_rejoue():
    contenu = json.loads(FICHIER.read_text(encoding="utf-8"))
    hypotheses, reponses = contenu["hypotheses"], contenu["reponses"]

    def evaluateur(demandes: list[dict]) -> list[dict]:
        sortie = []
        for demande in demandes:
            cle = cle_de_demande(demande)
            if cle not in reponses:
                raise RejeuIncomplet(
                    "demande absente des réponses enregistrées : les ajouter depuis le moteur URSSAF "
                    f"({json.dumps(demande, ensure_ascii=False)[:160]})"
                )
            sortie.append(
                {"valeurs": reponses[cle]["v"], "manquantes": hypotheses[reponses[cle]["h"]]}
            )
        return sortie

    return evaluateur
