"""Le zonage ABC d'une commune, et les listes Action cœur de ville et ORT, pour le Pinel et le
Denormandie (art. 199 novovicies du CGI).

Le Denormandie ne vaut que pour un logement situé dans une commune éligible et loué sous le
plafond de loyer de sa zone (art. 199 novovicies, 5° du B du I ; décret n° 2020-426 du 10 avril
2020). Les tables viennent de fichiers embarqués au paquet : fichier absent, table vide ; commune
absente de la table, « inconnue ».

1. LE ZONAGE ABC (art. D304-1 du code de la construction et de l'habitation) classe chaque commune
en zone Abis, A, B1, B2 ou C selon la tension du marché locatif ; il fixe le plafond de loyer au
m² (`plafonds_loyers_pinel.PLAFONDS_LOYER_M2`).

2. ACTION CŒUR DE VILLE (ACV) ET ORT sont les deux voies d'éligibilité du Denormandie
(BOI-IR-RICI-365-10, version en vigueur depuis le 28/03/2024, relue le 2026-10-26) : figurer à
l'annexe de l'arrêté du 26 mars 2019 (la liste ACV), ou avoir conclu une convention ORT. Une
commune hors des deux listes n'est pas dite inéligible, mais « à vérifier »
(`commune_hors_acv_et_ort`).

Source ACV : data.gouv.fr, « Programme Action cœur de ville (ACV) »
(https://www.data.gouv.fr/fr/datasets/programme-action-coeur-de-ville/), ressource du 2025-09-24,
244 communes dont les binômes, dans `donnees/communes_action_coeur_de_ville_2025-09-24.csv.gz`.
"""

from __future__ import annotations

import csv
import gzip
from importlib import resources

_FICHIER_ZONAGE = "zonage_abc_2026-06-26.csv.gz"
_FICHIER_ACV = "communes_action_coeur_de_ville_2025-09-24.csv.gz"
_FICHIER_ORT = "communes_ort_2026-10-26.csv.gz"

# Le zonage ABC écrit « Abis » ; le reste (ex. `boite_a_outils.ptz`) écrit les zones en
# minuscules avec un tiret bas ("a_abis") ou, pour le Pinel qui distingue A bis de A, "a_bis".
# Normalisé ici en "a_bis", "a", "b1", "b2", "c".
_ZONES = {"ABIS": "a_bis", "A": "a", "B1": "b1", "B2": "b2", "C": "c"}

_zonage: dict[str, str] | None = None
_acv: frozenset[str] | None = None
_ort: frozenset[str] | None = None


def _lire_gz(nom: str) -> list[list[str]]:
    try:
        ref = resources.files("calculateurs_charlie.fiscalite.donnees").joinpath(nom)
        with resources.as_file(ref) as chemin:
            if not chemin.exists():
                return []
            with gzip.open(chemin, "rt", encoding="utf-8", newline="") as f:
                return list(csv.reader(f))
    except (FileNotFoundError, OSError, ModuleNotFoundError):
        return []


def _charger_zonage() -> dict[str, str]:
    global _zonage
    if _zonage is None:
        table: dict[str, str] = {}
        lignes = _lire_gz(_FICHIER_ZONAGE)
        for code, zone in lignes[1:] if lignes else []:
            z = _ZONES.get(zone.strip().upper())
            if code and z:
                table[code.strip()] = z
        _zonage = table
    return _zonage


def _charger_acv() -> frozenset[str]:
    global _acv
    if _acv is None:
        lignes = _lire_gz(_FICHIER_ACV)
        _acv = frozenset(row[0].strip() for row in (lignes[1:] if lignes else []) if row and row[0].strip())
    return _acv


def _charger_ort() -> frozenset[str]:
    global _ort
    if _ort is None:
        lignes = _lire_gz(_FICHIER_ORT)
        _ort = frozenset(row[0].strip() for row in (lignes[1:] if lignes else []) if row and row[0].strip())
    return _ort


def zone_abc_de_la_commune(code_insee: str | None) -> str | None:
    """« a_bis », « a », « b1», « b2» ou « c » (art. D304-1 du CCH) ; `None` si le code est
    vide ou absent du zonage (couverture exhaustive en métropole : absent veut dire que le
    code est inconnu ou hors de métropole, jamais une zone à deviner)."""
    if not code_insee:
        return None
    return _charger_zonage().get(code_insee.strip())


def commune_action_coeur_de_ville(code_insee: str | None) -> bool:
    if not code_insee:
        return False
    return code_insee.strip() in _charger_acv()


def commune_ort(code_insee: str | None) -> bool:
    if not code_insee:
        return False
    return code_insee.strip() in _charger_ort()


def commune_hors_acv_et_ort(code_insee: str | None) -> bool | None:
    from calculateurs_charlie.texte.communes import commune_du_code_insee

    commune = commune_du_code_insee(code_insee)
    if commune is None:
        return None
    code = commune.code_insee_commune or commune.code_insee
    if commune_action_coeur_de_ville(code) or commune_ort(code):
        return False
    return True
