"""Les cas de la comparaison des statuts du dirigeant, et le rejeu des réponses enregistrées du
moteur public. Tous les montants sont fictifs.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from cas_dirigeant import RejeuIncomplet, cle_de_demande

FICHIER_STATUTS = Path(__file__).parent / "fixtures" / "moteur_social_statuts_dirigeant.json"

JOUR = date(2026, 10, 16)
_COUPLE = {"nombre_parts": 2.0, "situation": "couple", "annee": 2025, "jour": JOUR}
_SEUL = {"nombre_parts": 1.0, "situation": "celibataire", "annee": 2025, "jour": JOUR}
_MARTINIQUE = "guadeloupe_martinique_reunion"

CAS_STATUTS: dict[str, dict] = {
    "commercant_metropole": {
        "resultat_avant_remuneration": 150_000.0, "profession": "commerciale",
        "base_dividendes": 50_000.0, **_COUPLE,
    },
    "commercant_benefice_precedent": {
        "resultat_avant_remuneration": 150_000.0, "profession": "commerciale",
        "base_dividendes": 50_000.0, "benefice_net_precedent": 60_000.0, **_COUPLE,
    },
    "commercant_sans_capital": {
        "resultat_avant_remuneration": 150_000.0, "profession": "commerciale", **_COUPLE,
    },
    "medecin_metropole": {
        "resultat_avant_remuneration": 180_000.0, "profession": "carmf",
        "base_dividendes": 10_000.0, **_COUPLE,
    },
    "medecin_secteur_2": {
        "resultat_avant_remuneration": 180_000.0, "profession": "carmf",
        "secteur_medecin": "secteur_2", "base_dividendes": 10_000.0, **_SEUL,
    },
    "avocat": {
        "resultat_avant_remuneration": 120_000.0, "profession": "cnbf",
        "base_dividendes": 5_000.0, **_SEUL,
    },
    "architecte_cipav": {
        "resultat_avant_remuneration": 100_000.0, "profession": "cipav",
        "base_dividendes": 5_000.0, **_SEUL,
    },
    "notaire": {
        "resultat_avant_remuneration": 200_000.0, "profession": "cprn",
        "base_dividendes": 20_000.0, **_COUPLE,
    },
    "infirmier_martinique": {
        "resultat_avant_remuneration": 90_000.0, "profession": "carpimko",
        "base_dividendes": 5_000.0, "domicile": _MARTINIQUE, **_SEUL,
    },
    "artisan_guyane": {
        "resultat_avant_remuneration": 90_000.0, "profession": "artisanale",
        "base_dividendes": 20_000.0, "domicile": "guyane_mayotte", **_SEUL,
    },
    "artisan_martinique": {
        "resultat_avant_remuneration": 90_000.0, "profession": "artisanale",
        "base_dividendes": 20_000.0, "domicile": _MARTINIQUE, **_SEUL,
    },
    "commercant_contraintes": {
        "resultat_avant_remuneration": 150_000.0, "profession": "commerciale",
        "base_dividendes": 50_000.0, "reserve_minimum": 20_000.0,
        "remuneration_minimum": 30_000.0, "trimestres_minimum": 4, **_COUPLE,
    },
    "medecin_actuel_carriere": {
        "resultat_avant_remuneration": 180_000.0, "profession": "carmf",
        "base_dividendes": 10_000.0, "statut_actuel": "gerant_majoritaire",
        "cout_remuneration_actuel": 150_000.0, "annee_naissance": 1981,
        "annee_debut_activite": 2007, "revenu_debut_activite": 30_000.0, "age_depart": 67,
        "evolution_revenu_pct": 1.5, "rendement_epargne_pct": 3.0, "enfants": 1, **_COUPLE,
    },
    "medecin_pension_minimum": {
        "resultat_avant_remuneration": 180_000.0, "profession": "carmf",
        "base_dividendes": 10_000.0, "statut_actuel": "gerant_majoritaire",
        "cout_remuneration_actuel": 150_000.0, "annee_naissance": 1981,
        "annee_debut_activite": 2007, "revenu_debut_activite": 30_000.0, "age_depart": 67,
        "evolution_revenu_pct": 1.5, "enfants": 1, "pension_minimum_mois": 3_550.0, **_COUPLE,
    },
    "parite_profil_1": {
        "resultat_avant_remuneration": 332_425.0, "profession": "commerciale",
        "base_dividendes": 1_000_000.0, "taux_reduit": False,
        "statut_actuel": "president_sas", "cout_remuneration_actuel": 332_425.0,
        "autres_revenus_imposables": 104_000.0, "annee_naissance": 1974,
        "annee_debut_activite": 1997, "revenu_debut_activite": 36_588.0, "age_depart": 67,
        "evolution_revenu_pct": 3.0, "rendement_epargne_pct": 3.0, "enfants": 2,
        "nombre_parts": 3.0, "situation": "couple", "annee": 2025, "jour": JOUR,
    },
}


def evaluateur_statuts_rejoue():
    contenu = json.loads(FICHIER_STATUTS.read_text(encoding="utf-8"))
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
