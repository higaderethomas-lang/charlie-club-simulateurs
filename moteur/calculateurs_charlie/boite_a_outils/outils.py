"""Valider les paramètres d'un calcul contre le catalogue, avant de calculer.

Quatre genres : nombre, entier, booléen, choix. Un entier écrit 2.0 est refusé.
"""

from __future__ import annotations

import math

from calculateurs_charlie.boite_a_outils.catalogue import CalculateurInfo, ChampInfo, info_calculateur

# Ce qu'un refus dit attendre, par genre.
_ATTENDU = {
    "nombre": "un nombre",
    "entier": "un nombre entier",
    "booleen": "oui ou non (true ou false)",
}


class CalculateurInconnu(KeyError):
    """Une clé hors du catalogue fermé."""


def _fiche(cle: str) -> CalculateurInfo:
    info = info_calculateur(cle)
    if info is None:
        raise CalculateurInconnu(f"Calculateur inconnu : {cle}.")
    return info


def _refus_du_champ(champ: ChampInfo, valeur: object) -> str | None:
    # Le motif s'affiche tel quel : le libellé du formulaire, jamais une clé ou un code.
    nom = f"« {champ.libelle} »"
    if champ.genre == "choix":
        if isinstance(valeur, str) and valeur in champ.choix:
            return None
        return f"{nom} : choisissez l'une des réponses proposées"
    if champ.genre == "booleen":
        ok = isinstance(valeur, bool)
    elif champ.genre == "entier":
        ok = isinstance(valeur, int) and not isinstance(valeur, bool)
    elif champ.genre == "nombre":
        ok = (
            isinstance(valeur, (int, float))
            and not isinstance(valeur, bool)
            # `isfinite` ne sait pas lire les plus grands entiers, toujours finis.
            and (isinstance(valeur, int) or math.isfinite(valeur))
        )
    else:
        return f"{nom} : genre inconnu ({champ.genre})"
    return None if ok else f"{nom} attend {_ATTENDU[champ.genre]}"


def refus_des_parametres(cle: str, parametres: object) -> str | None:
    """Le motif, en français, pour lequel ces paramètres ne passent pas le schéma du
    calculateur ; None s'ils le passent. Tous les écarts sont dits d'un coup.

    `CalculateurInconnu` sur une clé hors catalogue."""
    info = _fiche(cle)
    if not isinstance(parametres, dict):
        return "Les paramètres d'un calcul sont un objet, champ par champ."
    champs = {ch.cle: ch for ch in info.champs}
    motifs: list[str] = []
    inconnus = [str(k) for k in parametres if k not in champs]
    if inconnus:
        motifs.append(f"Paramètre hors du calculateur « {info.nom} » : {', '.join(sorted(inconnus))}")
    for k, valeur in parametres.items():
        champ = champs.get(k)
        if champ is None:
            continue
        motif = _refus_du_champ(champ, valeur)
        if motif:
            motifs.append(motif)
    return " ; ".join(motifs) + "." if motifs else None
