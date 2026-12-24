"""L'élision devant un nom."""

_VOYELLES = "aeiouyàâäéèêëîïôöùûü"


def commence_par_voyelle(nom: str) -> bool:
    return bool(nom) and nom[0].lower() in _VOYELLES


def de(nom):
    """« de » ou « d' » devant un nom propre."""
    nom = (nom or "").strip()
    if not nom:
        return ""
    if nom.startswith("le "):
        return f"du {nom[3:]}"
    if nom.startswith("les "):
        return f"des {nom[4:]}"
    return f"d'{nom}" if commence_par_voyelle(nom) else f"de {nom}"

import re as _re

_DE_DEVANT_VOYELLE = _re.compile(r"\b([Dd])e (?=[aeiouàâäéèêëîïôöùûüAEIOUÀÂÄÉÈÊËÎÏÔÖÙÛÜ])")


def avec_les_elisions(texte):
    """« Préfecture de Orléans » -> « Préfecture d'Orléans » ; le reste tel quel."""
    if not isinstance(texte, str) or not texte:
        return texte
    return _DE_DEVANT_VOYELLE.sub(lambda m: f"{m.group(1)}'", texte)
