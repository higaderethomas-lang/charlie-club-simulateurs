"""Plier un texte pour le comparer, et reconnaitre des en-tetes de colonnes."""

from __future__ import annotations

import unicodedata
from typing import Any


_LIGATURES = str.maketrans({"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE"})


def deplier(texte: Any) -> str:
    """Le texte sans accents ni ligatures (« Cœur » -> « Coeur », « Ægée » -> « AEgee »), casse,
    ponctuation et espaces intacts.
    """
    brut = unicodedata.normalize("NFD", str(texte or "").translate(_LIGATURES))
    return "".join(c for c in brut if unicodedata.category(c) != "Mn")


def plier_texte(texte: Any) -> str:
    """Minuscules, accents deplies, ponctuation en espaces, espaces resserres."""
    propre = "".join(c if c.isalnum() else " " for c in deplier(texte).lower())
    return " ".join(propre.split())
