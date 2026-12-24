"""Les nombres des lectures, écrits comme partout ailleurs dans le paquet.
"""

from __future__ import annotations

from calculateurs_charlie.texte.formats_fr import _groupe_milliers, entier_half_up, pct

_NBSP = " "  # espace insécable avant le symbole euro, comme Intl fr-FR


def eur(n: float | None) -> str:
    """Montant en euros arrondi à l'entier : « 12 500 € », « - » si absent."""
    if n is None:
        return "-"
    arrondi = entier_half_up(n)
    signe = "-" if arrondi < 0 else ""
    return f"{signe}{_groupe_milliers(str(abs(arrondi)))}{_NBSP}€"


def pct_fr(n: float | None) -> str:
    """Pourcentage écrit en français ; délègue à `formats_fr.pct`."""
    return pct(n)


def ans_fr(n: float) -> str:
    """« 25 ans », « 8,5 ans », « 1 an » : une durée sans « .0 » parasite."""
    # Le pluriel commence à deux : « 1 an », « 1,5 an », « 2 ans ».
    mot = "an" if abs(float(n)) < 2 else "ans"
    if float(n) == int(n):
        return f"{int(n)}{_NBSP}{mot}"
    texte = f"{n:.1f}".replace(".", ",")
    return f"{texte}{_NBSP}{mot}"
