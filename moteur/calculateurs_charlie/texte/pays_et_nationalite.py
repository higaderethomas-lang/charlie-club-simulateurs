"""Pays, territoires et nationalités au propre."""

from __future__ import annotations

import re


_PAYS = {
    ("FR", "FRA", "FRANCE"): "France",
    ("BE", "BEL", "BELGIQUE"): "Belgique",
    ("CH", "CHE", "SUISSE"): "Suisse",
    ("LU", "LUX", "LUXEMBOURG"): "Luxembourg",
    ("MC", "MCO", "MONACO"): "Monaco",
    ("DE", "DEU", "ALLEMAGNE"): "Allemagne",
    ("IT", "ITA", "ITALIE"): "Italie",
    ("ES", "ESP", "ESPAGNE"): "Espagne",
    ("PT", "PRT", "PORTUGAL"): "Portugal",
    ("GB", "GBR", "UK", "ROYAUME-UNI"): "Royaume-Uni",
    ("NL", "NLD", "PAYS-BAS"): "Pays-Bas",
    ("AD", "AND", "ANDORRE"): "Andorre",
    ("US", "USA", "ETATS-UNIS"): "États-Unis",
    ("CA", "CAN", "CANADA"): "Canada",
    ("MA", "MAR", "MAROC"): "Maroc",
    ("DZ", "DZA", "ALGERIE"): "Algérie",
    ("TN", "TUN", "TUNISIE"): "Tunisie",
}
_PAR_CODE = {code: nom for codes, nom in _PAYS.items() for code in codes}


# Pour la résidence fiscale (CGI art. 4 B), un DROM est en France.
_DROM = frozenset({"MARTINIQUE", "GUADELOUPE", "GUYANE", "GUYANE FRANCAISE", "LA REUNION", "REUNION", "MAYOTTE"})
_RE_FRANCE_ET_PRECISION = re.compile(r"^FRANCE[\s,(/-]+(METROPOLE|METROPOLITAINE|CONTINENTALE|DOM|DROM|OUTRE[\s-]*MER|"
                                     r"MARTINIQUE|GUADELOUPE|GUYANE|LA REUNION|REUNION|MAYOTTE)\)?$")


def normaliser_pays(brut: str | None) -> str | None:
    """« FR » -> « France » ; « FRANCE » -> « France » ; « France métropole », « France Martinique »,
    « Martinique » -> « France » ; un code inconnu reste.
    """
    if not brut or not str(brut).strip():
        return brut
    import unicodedata

    texte = " ".join(str(brut).split())
    cle = "".join(
        c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c)
    ).upper()
    if cle in _DROM or _RE_FRANCE_ET_PRECISION.match(cle):
        return "France"
    return _PAR_CODE.get(cle, texte)


_TERRITOIRES_DE_NAISSANCE = {
    "METROPOLE": "Métropole", "METROPOLITAINE": "Métropole", "CONTINENTALE": "Métropole",
    "MARTINIQUE": "Martinique", "GUADELOUPE": "Guadeloupe", "GUYANE": "Guyane", "GUYANE FRANCAISE": "Guyane",
    "LA REUNION": "La Réunion", "REUNION": "La Réunion", "MAYOTTE": "Mayotte",
}


def pays_de_naissance_au_propre(brut: str | None) -> str | None:
    """Le pays de naissance dans la liste fermée."""
    if not brut or not str(brut).strip():
        return brut
    import unicodedata

    texte = " ".join(str(brut).split())
    cle = "".join(c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c)).upper()
    trouve = _RE_FRANCE_ET_PRECISION.match(cle)
    territoire = _TERRITOIRES_DE_NAISSANCE.get(trouve.group(1) if trouve else cle)
    if territoire:
        return f"France ({territoire})"
    return normaliser_pays(texte)


_PARASITES_DE_NATIONALITE = frozenset({"M", "F", "X", "OF", "DE", "DU", "LA"})


def nationalite_d_un_fragment(brut: str | None) -> str | None:
    """« M FRA » -> « Française » ; « OF FRANCE » -> « Française » ; None si ce n'est pas un fragment
    reconnu.
    """
    from calculateurs_charlie.texte.normalisation_kyc import nationalite_connue

    mots = str(brut or "").split()
    if len(mots) < 2 or mots[0].upper().strip(".") not in _PARASITES_DE_NATIONALITE:
        return None
    if nationalite_connue(" ".join(mots)) is not None:
        return None
    return nationalite_connue(" ".join(mots[1:]))
