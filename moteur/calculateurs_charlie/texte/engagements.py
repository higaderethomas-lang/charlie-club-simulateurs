"""Reconnaître un engagement (garantie, caution, somme bloquée ou nantie) parmi les dettes de la
fiche.
"""

from __future__ import annotations

import re


_MOTS_D_UN_ENGAGEMENT = re.compile(r"garanti|caution|bloqu|nanti")


def se_lit_comme_un_engagement(credit) -> bool:
    """Une dette de nature « autre », sans capital, dont le texte dit un engagement."""
    if (getattr(credit, "type", None) or "autre") != "autre":
        return False
    if getattr(credit, "capital_initial", None) is not None or getattr(credit, "capital_restant_du", None) is not None:
        return False
    texte = " ".join(str(getattr(credit, k, None) or "") for k in ("citation", "objet_financement", "preteur"))
    from calculateurs_charlie.texte.normalisation import sans_accents

    return bool(_MOTS_D_UN_ENGAGEMENT.search(sans_accents(texte).lower()))
