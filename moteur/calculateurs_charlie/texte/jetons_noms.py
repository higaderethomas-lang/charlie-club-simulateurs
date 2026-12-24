"""Un nom -> des mots comparables : translittération, normalisation, jetons."""

from __future__ import annotations

import unicodedata

from calculateurs_charlie.texte.formes_juridiques import formes_pour_retrait

_PARTICULES = frozenset({
    "DE", "DU", "DES", "D", "LA", "LE", "LES", "L", "AU", "AUX",
    "VAN", "VON", "DER", "DEN", "DA", "DI", "DO", "DOS", "DEL", "DELLA", "DE'",
})

_FORMES_JURIDIQUES = formes_pour_retrait()

_CYRILLIQUE = {
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Е": "E", "Ё": "E",
    "Ж": "ZH", "З": "Z", "И": "I", "Й": "I", "К": "K", "Л": "L", "М": "M",
    "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T", "У": "U",
    "Ф": "F", "Х": "KH", "Ц": "TS", "Ч": "CH", "Ш": "SH", "Щ": "SHCH",
    "Ъ": "", "Ы": "Y", "Ь": "", "Э": "E", "Ю": "IU", "Я": "IA",
    "Є": "IE", "І": "I", "Ї": "I", "Ґ": "G", "Ў": "U",
}


def translitterer(texte: str) -> str:
    """Cyrillique -> latin, caractere par caractere."""
    if not texte:
        return ""
    return "".join(_CYRILLIQUE.get(c, c) for c in texte.upper())


def normaliser(texte: str) -> str:
    """Casse, accents, tirets, apostrophes, ponctuation : tout devient des mots ASCII."""
    if not texte:
        return ""
    latin = translitterer(str(texte))
    decompose = unicodedata.normalize("NFKD", latin)
    sans_accents = "".join(c for c in decompose if not unicodedata.combining(c))
    return "".join(c if c.isalnum() else " " for c in sans_accents.upper())


def jetons(texte: str, retirer_formes: bool = False) -> tuple[str, ...]:
    """Mots signifiants d'un nom : sans particules, sans jeton d'une seule lettre."""
    sortie = []
    for mot in normaliser(texte).split():
        if len(mot) < 2 or mot in _PARTICULES:
            continue
        if retirer_formes and mot in _FORMES_JURIDIQUES:
            continue
        sortie.append(mot)
    return tuple(sortie)
