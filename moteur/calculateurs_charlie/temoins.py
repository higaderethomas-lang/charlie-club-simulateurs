"""Les témoins : des exemples chiffrés publiés par l'administration ou la profession, refaits ici.

Chaque témoin de `temoins.json` cite sa page. `verifier` relance le calcul et met le chiffre publié
en face du chiffre obtenu. Un témoin peut être en désaccord : sa note dit alors pourquoi.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from calculateurs_charlie.calcul import calculer

# Les règles changent chaque année : les exemples se refont toujours au jour où ils ont été relus.
# Un témoin plus récent porte le sien dans `jour`.
JOUR = date(2026, 12, 24)
_NOMBRE = re.compile(r"^[-+\u2212]?\s*\d+(?:\s\d{3})*(?:,\d+)?")


@dataclass(frozen=True)
class Temoin:
    calculateur: str
    titre: str
    enonce: str
    parametres: dict
    # Pour chaque chiffre publié : `libelle` (un chiffre clé, ou une ligne de tableau du résultat),
    # `valeur` et `tolerance`.
    attendus: list[dict]
    source: str
    url: str
    annee: int
    # Faux si le calculateur s'écarte de la page pour une raison connue, écrite dans `note`.
    accord: bool = True
    note: str = ""
    jour: str = JOUR.isoformat()


@dataclass(frozen=True)
class Chiffre:
    libelle: str
    publie: str
    obtenu: str
    accord: bool


@dataclass(frozen=True)
class Verification:
    temoin: Temoin
    chiffres: tuple[Chiffre, ...]


@lru_cache(maxsize=1)
def temoins() -> tuple[Temoin, ...]:
    texte = Path(__file__).with_name("temoins.json").read_text(encoding="utf-8")
    return tuple(Temoin(**t) for t in json.loads(texte))


def verifier(temoin: Temoin) -> Verification:
    rendu = _rendu(calculer(temoin.calculateur, temoin.parametres, jour=date.fromisoformat(temoin.jour)))
    return Verification(temoin, tuple(
        _comparer(a, rendu.get(a["libelle"], "Non calculé")) for a in temoin.attendus))


def _rendu(resultat: dict) -> dict[str, str]:
    """Les chiffres d'un résultat par libellé. Un chiffre clé passe avant une ligne de tableau."""
    lus: dict[str, str] = {}
    for tableau in (resultat.get("tableau"), *resultat.get("tableaux", ())):
        for libelle, *cellules in (tableau or {}).get("lignes", ()):
            nombres = [c for c in cellules if _NOMBRE.match(c)]
            if nombres:
                lus.setdefault(libelle, nombres[-1])
    return lus | {k["libelle"]: k["valeur"] for k in resultat.get("kpis", ())}


def _comparer(attendu: dict, obtenu: str) -> Chiffre:
    lu = _NOMBRE.match(obtenu)
    if not lu:
        return Chiffre(attendu["libelle"], _ecrire(attendu["valeur"], ""), obtenu, False)
    nombre = float(re.sub(r"\s", "", lu[0]).replace("\u2212", "-").replace(",", "."))
    # Un cheveu de marge : 0,1 n'a pas d'écriture exacte en binaire.
    accord = abs(nombre - attendu["valeur"]) <= attendu["tolerance"] + 1e-9
    return Chiffre(attendu["libelle"], _ecrire(attendu["valeur"], obtenu[lu.end():]), obtenu, accord)


def _ecrire(valeur: float, unite: str) -> str:
    decimales = 0 if float(valeur).is_integer() else 2
    return f"{valeur:,.{decimales}f}".replace(",", "\u00a0").replace(".", ",") + unite
