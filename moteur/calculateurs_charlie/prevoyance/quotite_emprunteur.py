"""À quelle personne du foyer un nom d'assuré ou d'emprunteur se rapporte.

Un nom va à la personne qu'il désigne (nom de famille, et le prénom quand les deux personnes du
foyer portent le même nom) ; un nom ambigu ou étranger au foyer rend une liste
vide.
"""

from __future__ import annotations

import re
import unicodedata

_MOTS = re.compile(r"[a-z]+(?:-[a-z]+)*")


def _norm(texte: str | None) -> str:
    t = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def _mots(texte: str | None) -> set[str]:
    return set(_MOTS.findall(_norm(texte)))


def _personne(fiche, rang: int):
    return fiche.personne_1 if rang == 1 else fiche.personne_2


def _valeur(champ) -> str:
    return (getattr(champ, "valeur", None) or "") if champ is not None else ""


def rangs_du_nom(fiche, texte: str | None) -> list[int]:
    """Les rangs (1, 2) des personnes du foyer que ce texte nomme. Deux personnes au même
    nom de famille : le prénom tranche ; sans prénom, aucune n'est retenue."""
    mots = _mots(texte)
    if not mots:
        return []
    trouves = []
    for rang in (1, 2):
        p = _personne(fiche, rang)
        if p is None:
            continue
        noms = [_norm(_valeur(p.nom_usage)), _norm(_valeur(p.nom_naissance))]
        if any(n and set(_MOTS.findall(n)) <= mots for n in noms if _MOTS.findall(n)):
            trouves.append(rang)
    if len(trouves) < 2:
        return trouves
    par_prenom = []
    for rang in trouves:
        prenoms = _MOTS.findall(_norm(_valeur(_personne(fiche, rang).prenoms)))
        if prenoms and prenoms[0] in mots:
            par_prenom.append(rang)
    return par_prenom if len(par_prenom) == 1 else []
