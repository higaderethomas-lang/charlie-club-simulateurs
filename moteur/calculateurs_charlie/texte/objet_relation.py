"""La nature et l'objet de la relation d'affaires (art. L.561-5-1 CMF), en cases."""
from __future__ import annotations

import re

OBJETS_RELATION: tuple[str, ...] = (
    "Conseil en investissement et gestion de patrimoine",
    "Épargne de précaution",
    "Constitution d'une épargne",
    "Valorisation du capital",
    "Préparation de la retraite",
    "Transmission du patrimoine",
    "Revenus complémentaires",
    "Optimisation fiscale",
    "Protection de la famille",
    "Acquisition immobilière",
    "Financement d'un projet",
    "Diversification du patrimoine",
    "Placement d'un capital",
    "Gestion de trésorerie d'entreprise",
)

OBJET_RELATION_PAR_DEFAUT = OBJETS_RELATION[0]

_CASE_DU_THEME: dict[str, str] = {
    "preparer_retraite": "Préparation de la retraite",
    "precaution": "Épargne de précaution",
    "transmettre": "Transmission du patrimoine",
    "aider_enfants": "Financement d'un projet",
    "proteger_conjoint": "Protection de la famille",
    "proteger_famille": "Protection de la famille",
    "reduire_imposition": "Optimisation fiscale",
    "projet_immobilier": "Acquisition immobilière",
    "placer_tresorerie": "Placement d'un capital",
    "revenus_complementaires": "Revenus complémentaires",
    "constituer_capital": "Constitution d'une épargne",
}

_CASE_DU_THEME_SOCIETE: dict[str, str] = {"placer_tresorerie": "Gestion de trésorerie d'entreprise"}

_CASE_DE_L_INVESTISSEMENT: dict[str, str] = {
    "croissance": "Valorisation du capital",
    "revenus": "Revenus complémentaires",
}

_ORIGINES_D_UN_CAPITAL = frozenset({
    "Succession", "Donation", "Cession d'entreprise", "Vente immobilière",
    "Cession d'actifs financiers", "Indemnité (licenciement, assurance)", "Gains exceptionnels",
})

_SUITE = re.compile(r"^\s*[,;]\s*")


def _comparable(texte) -> str:
    from calculateurs_charlie.texte.objectifs_catalogue import forme_comparable

    return forme_comparable(str(texte or ""))


def case_de_la_liste(texte) -> str | None:
    """Le libellé de la liste que `texte` écrit (à la casse, aux accents près), ou None."""
    cible = _comparable(texte)
    return next((o for o in OBJETS_RELATION if _comparable(o) == cible), None) if cible else None


def cases_et_precision(texte) -> tuple[list[str], str | None]:
    """(les cases que le champ porte, dans l'ordre de la liste ; la précision qui les suit)."""
    entier = " ".join(str(texte or "").split())
    tete, deux_points, queue = entier.partition(":")
    reste = tete.strip() if deux_points else entier
    trouvees: set[str] = set()
    while reste:
        pris = None
        for libelle in sorted(OBJETS_RELATION, key=len, reverse=True):
            if _comparable(reste[: len(libelle)]) != _comparable(libelle):
                continue
            suite = reste[len(libelle):]
            if not suite.strip():
                pris, reste = libelle, ""
                break
            separateur = _SUITE.match(suite)
            if separateur:
                pris, reste = libelle, suite[separateur.end():].strip()
                break
        if pris is None:
            break
        trouvees.add(pris)
    if reste.strip():
        return [], (entier or None)
    cases = [o for o in OBJETS_RELATION if o in trouvees]
    return cases, ((queue.strip() or None) if deux_points else None)


def composer_objet(cases, precision=None) -> str | None:
    """Le texte du champ : les cases dans l'ordre de la liste, puis « : » et la précision."""
    retenues = set(cases or ())
    texte = ", ".join(o for o in OBJETS_RELATION if o in retenues)
    libre = " ".join(str(precision or "").split())
    if texte and libre:
        return f"{texte} : {libre}"
    return texte or libre or None


def en_cases_seulement(texte) -> bool:
    """Le champ n'est-il fait que de cases de la liste ?"""
    cases, precision = cases_et_precision(texte)
    return bool(cases) and precision is None


def _themes_d_un_objectif(libelle: str) -> list[str]:
    """Le thème d'un objectif."""
    from calculateurs_charlie.texte.interprete import OBJECTIFS, themes_de_la_table
    from calculateurs_charlie.texte.objectifs_catalogue import (
        ANCIENS_CODES,
        CATALOGUE_DEFAUT,
        CODES_DEFAUT,
        PREFIXE_AUTRE,
        code_objectif,
        libelle_du_catalogue,
    )

    brut = str(libelle or "").strip()
    if brut.startswith(PREFIXE_AUTRE):
        brut = brut[len(PREFIXE_AUTRE):].strip()
    if not brut:
        return []
    if brut in ANCIENS_CODES:
        return [ANCIENS_CODES[brut]]
    if brut in CODES_DEFAUT.values():
        return [brut]
    du_defaut = libelle_du_catalogue(brut, CATALOGUE_DEFAUT)
    if du_defaut is not None:
        return [CODES_DEFAUT[du_defaut]]
    trouves = themes_de_la_table(OBJECTIFS, brut)[:1]
    if not trouves and code_objectif(brut) in _CASE_DU_THEME:
        trouves = [code_objectif(brut)]
    return trouves


def cases_d_un_objectif(libelle: str, *, societe: bool = False) -> list[str]:
    """Les cases que cet objectif coche, ou []."""
    cases = []
    for theme in _themes_d_un_objectif(libelle):
        case = (_CASE_DU_THEME_SOCIETE.get(theme) if societe else None) or _CASE_DU_THEME.get(theme)
        if case and case not in cases:
            cases.append(case)
    return cases


def objets_deduits(fiche) -> list[str]:
    """Les cases que la fiche dit, dans l'ordre de la liste."""
    from calculateurs_charlie.texte.interprete import OBJECTIFS_INVESTISSEMENT, themes_de_la_table

    societe = getattr(fiche, "personne_morale", None) is not None
    rec = getattr(fiche, "recueil_declaratif", None)
    retenues: set[str] = set()
    detail = list(getattr(rec, "objectifs_detail", None) or [])
    libelles = [o.libelle for o in detail] or list(getattr(rec, "objectifs", None) or [])
    for rang, libelle in enumerate(libelles):
        cases = cases_d_un_objectif(libelle, societe=societe)
        if not cases and rang < len(detail):
            choisie = case_de_la_liste(getattr(detail[rang], "objet_relation", None))
            cases = [choisie] if choisie else []
        retenues.update(cases)
    for choix in ([] if retenues else getattr(rec, "objectifs_investissement", None) or []):
        mots = " ".join(str(x or "").replace("_", " ") for x in (getattr(choix, "code", None), getattr(choix, "libelle", None)))
        for theme in themes_de_la_table(OBJECTIFS_INVESTISSEMENT, mots):
            if theme in _CASE_DE_L_INVESTISSEMENT:
                retenues.add(_CASE_DE_L_INVESTISSEMENT[theme])
    if any(getattr(a, "type", None) == "per" for a in getattr(fiche, "patrimoine_financier", None) or []):
        retenues.add("Préparation de la retraite")
    origine = getattr(getattr(fiche, "lcbft", None), "origine_des_fonds", None)
    if origine is not None and getattr(origine, "statut", None) not in ("defaut", "manquant"):
        from calculateurs_charlie.texte.origine_des_fonds import origines_et_precision

        origines, _precision = origines_et_precision(getattr(origine, "valeur", None))
        if _ORIGINES_D_UN_CAPITAL & set(origines):
            retenues.add("Placement d'un capital")
    return [o for o in OBJETS_RELATION if o in retenues]


_SOURCES_DE_CHARLIE = frozenset({"derivation", "conversation"})


def tenu_par_charlie(champ) -> bool:
    """La valeur a-t-elle été posée automatiquement ?"""
    statut = getattr(champ, "statut", None)
    if statut in ("manquant", "defaut"):
        return True
    origine = getattr(getattr(champ, "source", None), "document_id", None)
    if statut == "extrait":
        return origine in _SOURCES_DE_CHARLIE
    if statut in ("corrige", "valide"):
        return (
            getattr(champ, "preuve", None) is not None
            and origine in _SOURCES_DE_CHARLIE
            and not en_cases_seulement(getattr(champ, "valeur", None))
        )
    return False
