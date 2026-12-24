"""La classe énergie d'un bien, lue sur son DPE.
"""

from __future__ import annotations


def classe_dpe(valeur) -> str | None:
    """La classe énergie d'un DPE, une lettre de A à G : « classe d », « D » -> « D ». Ce
    qui n'en est pas une se tait (rien n'est deviné)."""
    texte = str(valeur or "").strip().upper()
    lettre = texte[-1:]
    return lettre if lettre and lettre in "ABCDEFG" else None
