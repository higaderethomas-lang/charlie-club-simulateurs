"""Fonctions de texte et de nombres."""
import unicodedata


def sans_diacritiques_ni_ligatures(texte: str) -> str:
    """Retire les accents ET replie les formes de compatibilite (NFKD + filtre des caracteres
    combinants) : « ﬁ » -> « fi », « x² » -> « x2 », casse et espaces intacts.
    """
    return "".join(
        c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c)
    )
