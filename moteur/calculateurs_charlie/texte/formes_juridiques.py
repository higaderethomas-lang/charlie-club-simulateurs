"""Les formes juridiques et leurs usages."""

from __future__ import annotations

from calculateurs_charlie.texte.normalisation import sans_diacritiques

FORMES_JURIDIQUES = frozenset({
    "sas", "sasu", "sarl", "eurl", "snc", "sca", "scs", "sem", "spfpl",
    "sci", "scp", "scm", "scic", "scop", "scea", "scpi", "earl", "gaec", "gie",
    "sel", "selarl", "selas", "selafa", "selca",
    "societe", "association", "mutuelle", "fondation", "syndicat", "groupement",
    "holding", "copropriete", "etablissement",
    "ltd", "gmbh", "inc", "plc", "llc", "llp", "bv", "nv", "ag",
    "spa", "srl", "ooo", "jsc", "ao", "pao", "ojsc", "cjsc",
})

FORMES_EN_TETE = frozenset({"sa"})

MOTS_DE_RAISON_SOCIALE = frozenset({
    "co",
    "company",
    "group",
    "groupe",
})

TOUTES_FORMES = FORMES_JURIDIQUES | FORMES_EN_TETE

_TITRES = {"m", "mr", "mme", "mlle", "monsieur", "madame", "mademoiselle"}

_LOCUTIONS_FORME = (
    "entreprise unipersonnelle",
    "exercice liberal",
    "responsabilite limitee",
    "actions simplifiee",
)


def formes_pour_retrait() -> frozenset[str]:
    """Tout ce qui se retire d'un nom, en MAJUSCULES, prêt pour le rapprochement."""
    return frozenset(
        forme.upper()
        for forme in (FORMES_JURIDIQUES | FORMES_EN_TETE | MOTS_DE_RAISON_SOCIALE)
    )


def mots(valeur: str | None) -> list[str]:
    """Mots alphanumériques d'un nom, en minuscules et sans accent, DANS L'ORDRE LU."""
    return [
        m for m in "".join(c if c.isalnum() else " " for c in sans_diacritiques(valeur).lower()).split() if m
    ]


def cle_nom(valeur: str | None) -> str:
    """Nom comparable : sans accent, sans ponctuation, minuscule, mots triés."""
    return " ".join(sorted(mots(valeur)))


def mots_signifiants(valeur: str | None) -> set[str]:
    """Les mots du nom, titres et civilités retirés."""
    return {m for m in cle_nom(valeur).split() if m not in _TITRES}


def nom_de_personne_morale(nom: str | None) -> bool:
    """Ce nom désigne-t-il une société (par opposition à une personne physique) ?"""
    lus = mots(nom)
    if not lus:
        return False
    if FORMES_JURIDIQUES & set(lus):
        return True
    if lus[0] in FORMES_EN_TETE:
        return True
    aplati = " ".join(lus)
    return any(locution in aplati for locution in _LOCUTIONS_FORME)


def nom_recoupe_denomination(nom: str | None, denomination: str | None) -> bool:
    """Ce nom désigne-t-il cette société ?"""
    lus = mots_signifiants(nom) - TOUTES_FORMES
    lus_societe = mots_signifiants(denomination) - TOUTES_FORMES
    if not lus or not lus_societe:
        return False
    if nom_de_personne_morale(nom):
        return lus_societe <= lus or lus <= lus_societe
    return len(lus) >= 2 and lus == lus_societe and nom_de_personne_morale(denomination)


_SIGLES_DE_FORME = frozenset({
    "sarl", "sas", "sasu", "sa", "sci", "sc", "snc", "eurl", "scp", "scm", "gie", "earl",
    "gaec", "scea", "sca", "scs", "scop", "scic", "sccv", "spfpl",
    "sel", "selarl", "selurl", "selas", "selasu", "selafa", "selca",
})

_FORMES_DEVELOPPEES = tuple(
    sorted(
        (
            tuple(locution.split())
            for locution in (
                "societe a responsabilite limitee",
                "societe a responsabilite limitee unipersonnelle",
                "entreprise unipersonnelle a responsabilite limitee",
                "societe par actions simplifiee",
                "societe par actions simplifiee unipersonnelle",
                "societe anonyme",
                "societe civile",
                "societe civile immobiliere",
                "societe civile de moyens",
                "societe civile professionnelle",
                "societe civile de portefeuille",
                "societe civile d exploitation agricole",
                "societe civile de construction vente",
                "societe en nom collectif",
                "societe en commandite simple",
                "societe en commandite par actions",
                "societe d exercice liberal",
                "societe d exercice liberal a responsabilite limitee",
                "societe d exercice liberal par actions simplifiee",
                "societe d exercice liberal a forme anonyme",
                "groupement d interet economique",
                "exploitation agricole a responsabilite limitee",
                "groupement agricole d exploitation en commun",
            )
        ),
        key=len,
        reverse=True,
    )
)

_PONCTUATION_DE_BORD = "()[]{},;:-_/\"'«»"


def _jetons_de_forme(texte: str) -> list[tuple[int, int, str, bool]]:
    """(début, fin, forme comparable, pointé) de chaque mot du texte, dans l'ordre lu."""
    import re

    jetons = []
    for m in re.finditer(r"[^\s'’]+", texte):
        brut = m.group()
        norme = sans_diacritiques(brut).lower().replace(".", "").strip(_PONCTUATION_DE_BORD)
        jetons.append((m.start(), m.end(), norme, brut.rstrip(_PONCTUATION_DE_BORD).endswith(".")))
    return jetons


def _forme_au_bord(normes: list[str], pointes: list[bool]) -> int:
    """Combien de mots, lus depuis le début de `normes`, forment une forme juridique (0 sinon)."""
    for locution in _FORMES_DEVELOPPEES:
        if tuple(normes[: len(locution)]) == locution:
            return len(locution)
    if normes and normes[0] in _SIGLES_DE_FORME:
        return 1
    sigle, retenu = "", 0
    for i, (norme, pointe) in enumerate(zip(normes, pointes)):
        if len(norme) != 1 or not pointe:
            break
        sigle += norme
        if i >= 1 and sigle in _SIGLES_DE_FORME:
            retenu = i + 1
    return retenu


def retirer_forme_juridique(denomination: str | None) -> str:
    """La dénomination sans la forme juridique écrite en tête ou en queue."""
    texte = " ".join((denomination or "").split())
    jetons = _jetons_de_forme(texte)
    debut, fin = 0, len(jetons)
    change = True
    while change and debut < fin:
        change = False
        while debut < fin and not jetons[debut][2]:
            debut, change = debut + 1, True
        while fin > debut and not jetons[fin - 1][2]:
            fin, change = fin - 1, True
        normes = [j[2] for j in jetons[debut:fin]]
        pointes = [j[3] for j in jetons[debut:fin]]
        n = _forme_au_bord(normes, pointes)
        if 0 < n < len(normes):
            debut, change = debut + n, True
            continue
        n = _forme_en_queue(normes, pointes)
        if 0 < n < len(normes):
            fin, change = fin - n, True
    if debut >= fin:
        return texte
    reste = texte[jetons[debut][0] : jetons[fin - 1][1]]
    return reste.strip(" " + _PONCTUATION_DE_BORD.replace("'", "")) or texte


def _forme_en_queue(normes: list[str], pointes: list[bool]) -> int:
    """Combien de mots, en fin de `normes`, forment une forme juridique (0 sinon)."""
    for locution in _FORMES_DEVELOPPEES:
        if len(locution) <= len(normes) and tuple(normes[-len(locution):]) == locution:
            return len(locution)
    if normes and normes[-1] in _SIGLES_DE_FORME:
        return 1
    sigle, retenu = "", 0
    for i in range(len(normes) - 1, -1, -1):
        if len(normes[i]) != 1 or not pointes[i]:
            break
        sigle = normes[i] + sigle
        if len(normes) - i >= 2 and sigle in _SIGLES_DE_FORME:
            retenu = len(normes) - i
    return retenu


_LIBELLES_FORMES = {
    "societe a responsabilite limitee": "Société à responsabilité limitée",
    "entreprise unipersonnelle a responsabilite limitee": "Entreprise unipersonnelle à responsabilité limitée",
    "societe par actions simplifiee": "Société par actions simplifiée",
    "societe par actions simplifiee unipersonnelle": "Société par actions simplifiée unipersonnelle",
    "societe anonyme": "Société anonyme",
    "societe civile immobiliere": "Société civile immobilière",
    "societe civile de moyens": "Société civile de moyens",
    "societe civile professionnelle": "Société civile professionnelle",
    "societe civile de portefeuille": "Société civile de portefeuille",
    "societe d'exercice liberal a responsabilite limitee": "Société d'exercice libéral à responsabilité limitée",
    "societe d'exercice liberal par actions simplifiee": "Société d'exercice libéral par actions simplifiée",
    "societe d'exercice liberal a forme anonyme": "Société d'exercice libéral à forme anonyme",
    "societe en nom collectif": "Société en nom collectif",
    "societe en commandite par actions": "Société en commandite par actions",
    "societe civile d'exploitation agricole": "Société civile d'exploitation agricole",
    "entreprise agricole a responsabilite limitee": "Entreprise agricole à responsabilité limitée",
    "societe de participations financieres de professions liberales":
        "Société de participations financières de professions libérales",
    "entreprise individuelle": "Entreprise individuelle",
    "groupement d'interet economique": "Groupement d'intérêt économique",
}


def libelle_forme_juridique(valeur: str | None) -> str | None:
    """La forme juridique dans sa graphie correcte, ou la valeur telle quelle."""
    if not valeur or not str(valeur).strip():
        return valeur
    cle = " ".join(sans_diacritiques(str(valeur)).lower().replace("’", "'").split())
    return _LIBELLES_FORMES.get(cle, valeur)


_SIGLE_DES_LOCUTIONS = {
    ("societe", "a", "responsabilite", "limitee"): "sarl",
    ("societe", "a", "responsabilite", "limitee", "unipersonnelle"): "eurl",
    ("entreprise", "unipersonnelle", "a", "responsabilite", "limitee"): "eurl",
    ("societe", "par", "actions", "simplifiee"): "sas",
    ("societe", "par", "actions", "simplifiee", "unipersonnelle"): "sasu",
    ("societe", "anonyme"): "sa",
    ("societe", "civile"): "sc",
    ("societe", "civile", "immobiliere"): "sci",
    ("societe", "civile", "de", "moyens"): "scm",
    ("societe", "civile", "professionnelle"): "scp",
    ("societe", "civile", "de", "portefeuille"): "sc",
    ("societe", "civile", "d", "exploitation", "agricole"): "scea",
    ("societe", "civile", "de", "construction", "vente"): "sccv",
    ("societe", "en", "nom", "collectif"): "snc",
    ("societe", "en", "commandite", "simple"): "scs",
    ("societe", "en", "commandite", "par", "actions"): "sca",
    ("societe", "d", "exercice", "liberal"): "sel",
    ("societe", "d", "exercice", "liberal", "a", "responsabilite", "limitee"): "selarl",
    ("societe", "d", "exercice", "liberal", "par", "actions", "simplifiee"): "selas",
    ("societe", "d", "exercice", "liberal", "a", "forme", "anonyme"): "selafa",
    ("groupement", "d", "interet", "economique"): "gie",
    ("exploitation", "agricole", "a", "responsabilite", "limitee"): "earl",
    ("groupement", "agricole", "d", "exploitation", "en", "commun"): "gaec",
}

_FAMILLES_DE_FORMES = (
    frozenset({"sas", "sasu"}),
    frozenset({"sarl", "eurl"}),
    frozenset({"sc", "sci", "scm", "scp", "scea", "sccv"}),
    frozenset({"sel", "selarl", "selurl", "selas", "selasu", "selafa", "selca"}),
)


def _formes_lues(denomination: str) -> frozenset[str]:
    """Les formes juridiques écrites en tête ou en queue de la dénomination, en sigles."""
    texte = " ".join((denomination or "").split())
    reste = retirer_forme_juridique(texte)
    position = texte.find(reste) if reste and reste != texte else -1
    if position < 0:
        return frozenset()
    formes = set()
    for bout in (texte[:position], texte[position + len(reste):]):
        normes = tuple(j[2] for j in _jetons_de_forme(bout) if j[2])
        if not normes:
            continue
        colle = "".join(normes)
        formes.add(_SIGLE_DES_LOCUTIONS.get(normes) or (colle if colle in _SIGLES_DE_FORME else " ".join(normes)))
    return frozenset(formes)


def _formes_compatibles(a: str, b: str) -> bool:
    return a == b or any(a in famille and b in famille for famille in _FAMILLES_DE_FORMES)


def memes_denominations(a: str | None, b: str | None) -> bool:
    """Ces deux dénominations désignent-elles la même société, faute d'identifiant ?"""
    if not (a or "").strip() or not (b or "").strip():
        return False
    reste_a, reste_b = retirer_forme_juridique(a), retirer_forme_juridique(b)
    nom_a, nom_b = cle_nom(reste_a), cle_nom(reste_b)
    if not nom_a or (nom_a != nom_b and "".join(mots(reste_a)) != "".join(mots(reste_b))):
        return False
    formes_a, formes_b = _formes_lues(a), _formes_lues(b)
    if not formes_a or not formes_b:
        return True
    return any(_formes_compatibles(x, y) for x in formes_a for y in formes_b)
