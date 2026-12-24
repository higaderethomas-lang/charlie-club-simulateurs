"""Range une valeur dans un vocabulaire fermé."""
from __future__ import annotations

from calculateurs_charlie.texte.normalisation import sans_accents

_FAMILLES: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "situation_matrimoniale": (
        ("pacs", ("pacs",)),
        ("union_libre", ("union libre", "concubin")),
        ("celibataire", ("celibataire",)),
        ("veuvage", ("veu",)),
        ("separation", ("separe", "divorc")),
        ("mariage", ("mari", "epou")),
    ),
    "qualite_occupant": (
        ("heberge_avec_participation", ("participation", "onereux", "contre loyer", "contre un loyer")),
        ("proprietaire", ("proprietaire",)),
        ("locataire", ("locataire",)),
        ("heberge", ("heberg", "titre gratuit")),
    ),
}

_CONTRE_FAMILLES: dict[str, dict[str, tuple[str, ...]]] = {
    "qualite_occupant": {"proprietaire": ("locataire",), "locataire": ("proprietaire",)},
}

SITUATIONS_AVEC_REGIME = ("mariage", "pacs", "veuvage", "separation")

# Le régime légal d'une union en cours : communauté réduite aux acquêts pour un mariage (art. 1400
# C. civ.), séparation des patrimoines pour un PACS (art. 515-5).
REGIME_LEGAL_PAR_UNION = {
    "mariage": "Communauté réduite aux acquêts",
    "pacs": "PACS - séparation des patrimoines",
}


# Mariage sans contrat célébré avant le 1er février 1966 : communauté de meubles et acquêts (loi
# n° 65-570 du 13 juillet 1965). PACS conclu avant le 1er janvier 2007 : indivision (loi n°
# 2006-728 du 23 juin 2006).
REGIME_LEGAL_AVANT_1966 = "Communauté de meubles et acquêts"
REGIME_PACS_AVANT_2007 = "PACS - indivision"
_BASCULE_REGIME = {"mariage": (1966, 2, 1), "pacs": (2007, 1, 1)}
_REGIME_AVANT_BASCULE = {"mariage": REGIME_LEGAL_AVANT_1966, "pacs": REGIME_PACS_AVANT_2007}


def date_en_triplet(valeur) -> tuple[int, int, int] | None:
    """« 1964-06-20 », « 20/06/1964 » -> (1964, 6, 20) ; None sinon."""
    import re

    texte = str(valeur or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ].*)?", texte)
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", texte)
    if m:
        return int(m.group(3)), int(m.group(2)), int(m.group(1))
    return None


def regime_legal(famille_situation: str | None, date_union=None) -> str | None:
    """Le régime légal d'une union en cours, ou None."""
    famille_situation = famille_situation or ""
    bascule = _BASCULE_REGIME.get(famille_situation)
    jour = date_en_triplet(date_union)
    if bascule is not None and jour is not None and jour < bascule:
        return _REGIME_AVANT_BASCULE[famille_situation]
    return REGIME_LEGAL_PAR_UNION.get(famille_situation)


def famille(source: str, valeur) -> str | None:
    """La famille d'une réponse, ou None si rien n'est renseigné ou reconnu."""
    reduit = sans_accents(str(valeur if valeur is not None else ""))
    if not reduit:
        return None
    contre = _CONTRE_FAMILLES.get(source, {})
    for nom, fragments in _FAMILLES.get(source, ()):
        if any(f in reduit for f in fragments):
            if any(c in reduit for c in contre.get(nom, ())):
                return None
            return nom
    return None

LIENS_AVEC_TITULAIRE = (
    "Conjoint(e)",
    "Enfant",
    "Petit-enfant",
    "Parent",
    "Frère ou sœur",
    "Autre",
)


ORIGINES_DES_FONDS = (
    "Revenus d'activité",
    "Pensions de retraite",
    "Revenus fonciers (loyers)",
    "Épargne constituée",
    "Cession d'actifs financiers",
    "Vente immobilière",
    "Cession d'entreprise",
    "Succession",
    "Donation",
    "Indemnité (licenciement, assurance)",
    "Gains exceptionnels",
    "Rachat d'assurance-vie",
    "Remploi d'un autre placement",
    "Dividendes et revenus du capital",
    "Prime ou intéressement",
    "Capital ou rente de retraite",
    "Prêt ou crédit",
)

ORIGINES_DES_FONDS_SOCIETE = (
    "Résultats de l'activité",
    "Trésorerie de la société",
    "Cession d'actifs",
    "Apport des associés",
    "Emprunt",
    "Autre origine",
)

ORIGINES_DES_FONDS_TOUTES = ORIGINES_DES_FONDS + ORIGINES_DES_FONDS_SOCIETE

_EXACTS: dict[str, dict[str, str]] = {
    "civilite": {
        "m": "M.",
        "m.": "M.",
        "mr": "M.",
        "mr.": "M.",
        "mme": "Mme",
        "mme.": "Mme",
        "mlle": "Mme",
        "melle": "Mme",
        "ml": "Mme",
    },
}

_INDICES: dict[str, tuple[tuple[tuple[str, ...], str], ...]] = {
    "civilite": (
        (("madame",), "Mme"),
        (("mme",), "Mme"),
        (("mademoiselle",), "Mme"),
        (("monsieur",), "M."),
        (("mr",), "M."),
        (("m.",), "M."),
    ),
    "situation_matrimoniale": (
        (("pacs",), "Pacsé(e)"),
        (("union libre",), "Union libre"),
        (("concubin",), "Union libre"),
        (("veu",), "Veuf(ve)"),
        (("divorc",), "Divorcé(e)"),
        (("separ",), "Séparé(e)"),
        (("marie",), "Marié(e)"),
        (("celib",), "Célibataire"),
    ),
    "qualite_occupant": (
        (("proprietaire",), "Propriétaire"),
        (("locataire",), "Locataire"),
        (("heberg",), "Hébergé à titre gratuit"),
        (("titre gratuit",), "Hébergé à titre gratuit"),
    ),
    "csp": (
        (("agriculteur",), "Agriculteurs exploitants"),
        (("artisan",), "Artisans, commerçants et chefs d'entreprise"),
        (("commercant",), "Artisans, commerçants et chefs d'entreprise"),
        (("chef d'entreprise",), "Artisans, commerçants et chefs d'entreprise"),
        (("cadre",), "Cadres et professions intellectuelles supérieures"),
        (("intellectuelle",), "Cadres et professions intellectuelles supérieures"),
        (("liberal",), "Cadres et professions intellectuelles supérieures"),
        (("profession intermediaire",), "Professions intermédiaires"),
        (("employe",), "Employés"),
        (("ouvrier",), "Ouvriers"),
        (("retrait",), "Retraités"),
        (("sans activite",), "Autres personnes sans activité professionnelle"),
    ),
    "statut": (
        (("fonctionnaire",), "Fonctionnaire"),
        (("liberal",), "Profession libérale"),
        (("tns",), "Travailleur non salarié (TNS)"),
        (("non salarie",), "Travailleur non salarié (TNS)"),
        (("independant",), "Travailleur non salarié (TNS)"),
        (("dirigeant",), "Chef d'entreprise"),
        (("chef d'entreprise",), "Chef d'entreprise"),
        (("gerant",), "Chef d'entreprise"),
        (("retrait",), "Retraité(e)"),
        (("etudiant",), "Étudiant(e)"),
        (("sans activite",), "Sans activité professionnelle"),
        (("sans emploi",), "Sans activité professionnelle"),
        (("salarie",), "Salarié(e)"),
        (("cadre",), "Salarié(e)"),
        (("agent de maitrise",), "Salarié(e)"),
        (("employe",), "Salarié(e)"),
        (("ouvrier",), "Salarié(e)"),
    ),
    "capacite_juridique": (
        (("sauvegarde",), "Sauvegarde de justice"),
        (("curatelle",), "Curatelle"),
        (("tutelle",), "Tutelle"),
        (("habilitation",), "Habilitation familiale"),
        (("mandat", "protection"), "Mandat de protection future"),
        (("mineur",), "Mineur"),
        (("capable",), "Majeur capable"),
        (("majeur",), "Majeur capable"),
        (("aucune",), "Majeur capable"),
    ),
    "lien_avec_titulaire": (
        (("conjoint",), "Conjoint(e)"),
        (("epoux",), "Conjoint(e)"),
        (("epouse",), "Conjoint(e)"),
        (("mari",), "Conjoint(e)"),
        (("femme",), "Conjoint(e)"),
        (("concubin",), "Conjoint(e)"),
        (("pacs",), "Conjoint(e)"),
        (("compagn",), "Conjoint(e)"),
        (("petit", "fils"), "Petit-enfant"),
        (("petite", "fille"), "Petit-enfant"),
        (("petit", "enfant"), "Petit-enfant"),
        (("partenaire",), "Conjoint(e)"),
        (("partner",), "Conjoint(e)"),
        (("spouse",), "Conjoint(e)"),
        (("wife",), "Conjoint(e)"),
        (("husband",), "Conjoint(e)"),
        (("fils",), "Enfant"),
        (("fille",), "Enfant"),
        (("enfant",), "Enfant"),
        (("pere",), "Parent"),
        (("mere",), "Parent"),
        (("parent",), "Parent"),
        (("frere",), "Frère ou sœur"),
        (("soeur",), "Frère ou sœur"),
    ),
    "origine_des_fonds": (
        (("succession",), "Succession"),
        (("heritage",), "Succession"),
        (("donation",), "Donation"),
        (("vente immobiliere",), "Vente immobilière"),
        (("cession", "entreprise"), "Cession d'entreprise"),
        (("vente", "officine"), "Cession d'entreprise"),
        (("cession", "officine"), "Cession d'entreprise"),
        (("fonds de commerce",), "Cession d'entreprise"),
        (("parts sociales",), "Cession d'entreprise"),
        (("vente", "clientele"), "Cession d'entreprise"),
        (("cession", "clientele"), "Cession d'entreprise"),
        (("cession",), "Cession d'actifs financiers"),
        (("indemnit",), "Indemnité (licenciement, assurance)"),
        (("licenciement",), "Indemnité (licenciement, assurance)"),
        (("epargne",), "Épargne constituée"),
        (("pension",), "Pensions de retraite"),
        (("foncier",), "Revenus fonciers (loyers)"),
        (("loyer",), "Revenus fonciers (loyers)"),
        (("locatif",), "Revenus fonciers (loyers)"),
        (("salaire",), "Revenus d'activité"),
        (("revenus",), "Revenus d'activité"),
        (("gain",), "Gains exceptionnels"),
    ),
}

_PARENTE_INDIRECTE = ("ex-", "ex ", "beau", "belle", "petit", "arriere", "grand", "demi")

_CONTRE_INDICES: dict[str, dict[str, tuple[str, ...]]] = {
    "qualite_occupant": {
        "Propriétaire": ("locataire",),
        "Locataire": ("proprietaire",),
        "Hébergé à titre gratuit": ("participation", "onereux", "contre loyer", "contre un loyer"),
    },
    "origine_des_fonds": {
        "Pensions de retraite": ("alimentaire", "invalidite"),
    },
    "situation_matrimoniale": {
        "Séparé(e)": ("separation de biens", "separation des biens"),
    },
    "capacite_juridique": {
        "Majeur capable": ("proteg", "incapab", "sous protection"),
    },
    # La PCS de l'INSEE porte « Retraités » comme groupe à part entière : un artisan
    # retraité n'est plus rangé chez les artisans.
    "csp": {
        "Agriculteurs exploitants": ("retrait", "ancien", "ex-", "ex "),
        "Artisans, commerçants et chefs d'entreprise": ("retrait", "ancien", "ex-", "ex "),
        "Cadres et professions intellectuelles supérieures": ("retrait", "ancien", "ex-", "ex "),
        "Professions intermédiaires": ("retrait", "ancien", "ex-", "ex "),
        "Employés": ("retrait", "ancien", "ex-", "ex "),
        "Ouvriers": ("retrait", "ancien", "ex-", "ex "),
    },
    "statut": {
        "Chef d'entreprise": ("ancien", "ex-", "ex ", "futur", "retrait"),
        "Profession libérale": ("ancien", "ex-", "ex ", "futur"),
        "Fonctionnaire": ("ancien", "ex-", "ex ", "futur"),
        "Salarié(e)": ("ancien", "ex-", "ex ", "futur"),
        "Travailleur non salarié (TNS)": ("ancien", "ex-", "ex ", "futur"),
    },
    "lien_avec_titulaire": {
        "Petit-enfant": ("arriere",),
        "Conjoint(e)": (*_PARENTE_INDIRECTE, "affaire", "business", "commercial"),
        "Enfant": _PARENTE_INDIRECTE,
        "Parent": _PARENTE_INDIRECTE,
        "Frère ou sœur": _PARENTE_INDIRECTE,
    },
}

CHAMPS: tuple[str, ...] = tuple(_INDICES)


def valeurs_canoniques(champ: str) -> list[str]:
    """Les libellés retenus pour ce champ, dans l'ordre de la table, sans doublon."""
    vus: list[str] = []
    for _, canonique in _INDICES.get(champ, ()):
        if canonique not in vus:
            vus.append(canonique)
    return vus


def normaliser(champ: str, valeur: str | None) -> str | None:
    """Le libellé canonique de `valeur` pour ce `champ`, ou la valeur telle quelle."""
    if valeur is None:
        return None
    brut = valeur.strip()
    if not brut:
        return brut
    from calculateurs_charlie.texte.interprete import separer_les_negations

    affirme, nies = separer_les_negations(champ, brut)
    if not nies:
        return _normaliser_affirme(champ, brut)
    canonique = _normaliser_affirme(champ, affirme) if affirme.strip() else None
    return canonique if canonique and canonique != affirme and canonique not in nies else brut


def _normaliser_affirme(champ: str, brut: str) -> str:
    reduit = sans_accents(brut)
    exact = _EXACTS.get(champ, {}).get(reduit)
    if exact is not None:
        return exact
    contre = _CONTRE_INDICES.get(champ, {})
    for marqueurs, canonique in _INDICES.get(champ, ()):
        if not all(m in reduit for m in marqueurs):
            continue
        if any(interdit in reduit for interdit in contre.get(canonique, ())):
            continue
        return canonique
    from calculateurs_charlie.texte.interprete import complement_de_vocabulaire

    return complement_de_vocabulaire(champ, brut) or brut


_RANG_DES_LIENS = {
    " ".join(lien.split()).casefold(): rang
    for rang, lien in enumerate(LIENS_AVEC_TITULAIRE)
}
_RANG_INCONNU = len(_RANG_DES_LIENS)


def rang_du_lien(lien: str | None) -> int:
    """La place d'un proche dans la sous-liste, à partir de son lien."""
    if not isinstance(lien, str):
        return _RANG_INCONNU
    canonique = normaliser("lien_avec_titulaire", lien) or ""
    return _RANG_DES_LIENS.get(" ".join(canonique.split()).casefold(), _RANG_INCONNU)


_OUI = {"oui", "o", "yes", "y", "vrai", "true", "1", "x"}
_NON = {"non", "n", "no", "faux", "false", "0"}


def oui_non(valeur: str | bool | None) -> bool | None:
    """Lit oui ou non ; None sans réponse."""
    if valeur is None or isinstance(valeur, bool):
        return valeur
    reduit = sans_accents(str(valeur))
    if reduit in _OUI:
        return True
    if reduit in _NON:
        return False
    return None


LIBELLES_PROFIL = {
    "securitaire": "Sécuritaire",
    "prudent": "Prudent",
    "defensif": "Défensif",
    "equilibre": "Équilibré",
    "dynamique": "Dynamique",
    "offensif": "Offensif",
}
