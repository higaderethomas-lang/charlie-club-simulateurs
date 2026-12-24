"""Accorde les libellés « (e) » avec la civilité."""

from __future__ import annotations


_LISTE_FERMEE = {
    "m": "M.", "mr": "M.", "monsieur": "M.",
    "mme": "Mme", "madame": "Mme", "mlle": "Mme", "melle": "Mme", "mademoiselle": "Mme",
}


def civilite_de_la_liste(civilite) -> str | None:
    """« M. » ou « Mme » pour une civilité écrite autrement ; None sinon."""
    from calculateurs_charlie.texte.normalisation import sans_accents

    if isinstance(civilite, dict):
        civilite = civilite.get("civilite")
    cle = sans_accents(str(civilite or "")).rstrip(".").strip()
    return _LISTE_FERMEE.get(cle)
