"""Deux valeurs écrites différemment se contredisent-elles vraiment ?"""

from __future__ import annotations

import re

from calculateurs_charlie.texte.normalisation import sans_accents


_SANS_VALEUR = frozenset({
    "inconnu", "inconnue", "inconnus", "inconnues", "na", "n a", "nc", "nr", "nd", "neant",
    "sans objet", "ne sait pas", "nsp", "a preciser", "a confirmer", "a completer",
    "a definir", "a determiner", "null", "none", "nan", "vide", "indetermine", "indeterminee",
})

_SANS_VALEUR_A_L_ORAL = frozenset({"aucun", "aucune", "aucuns", "aucunes", "rien"})

_RE_SANS_VALEUR = re.compile(
    r"(?:non|pas|pas encore) (?:precis|renseign|communiq|indiq|specifi|connu|mentionn|evoqu"
    r"|determin|defini|disponible|applicable|aborde|dit|donne|fourni|transmis)\w*(?: .*)?"
)


def _forme(valeur) -> str:
    """Minuscules, sans accents, « (e) » retiré, ponctuation en espace, espaces resserrés."""
    texte = sans_accents(str(valeur))
    texte = re.sub(r"\((?:e|s|es|ne|le)\)", "", texte)
    texte = re.sub(r"[\W_]+", " ", texte)
    return " ".join(texte.split())


def meme_ecriture(a, b) -> bool:
    """La même valeur à la casse, aux accents, à la ponctuation et aux espaces près ; deux nombres
    égaux au centime.
    """
    if a is None or b is None:
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    na, nb = nombre(a), nombre(b)
    if na is not None and nb is not None:
        return abs(na - nb) < 0.01
    return _forme(a) == _forme(b)


def sans_valeur(valeur, *, orale: bool = True) -> bool:
    """La valeur est-elle VIDE de sens (« Non précisé », « Inconnu », « N/A », « - ») ?"""
    if valeur is None:
        return True
    if isinstance(valeur, (bool, int, float)):
        return False
    if isinstance(valeur, (list, tuple, set)):
        return all(sans_valeur(v, orale=orale) for v in valeur)
    if isinstance(valeur, dict):
        return False
    forme = _forme(valeur)
    if not forme:
        return True
    if forme in _SANS_VALEUR or _RE_SANS_VALEUR.fullmatch(forme):
        return True
    return orale and forme in _SANS_VALEUR_A_L_ORAL


TOLERANCE_MONTANT_ORAL = 0.10

_PAS_UN_MONTANT = re.compile(
    r"(?:^|_)(?:annee|annees|nombre|parts?|tmi|taux|taeg|age|duree|mois|date|pourcentage|pct|"
    r"quotite|rang|personnes|enfants|telephone|siren|siret|surface|confiance|occurrences|"
    r"exercice|rendement|note|score)(?:_|$)"
)
_UN_MONTANT = re.compile(
    r"montant|salaire|revenu|valeur|capital|loyer|impot|plafond|pension|charges|patrimoine|"
    r"epargne|budget|prix|cout|deficit|ifi|plus_value|prelevement|mensualite|versement|"
    r"encours|bic_bnc|recettes|reductions|chiffre_affaires|benefice|dividende|remuneration|"
    r"actif|passif|dette|frais|interets|abondement|cotisation|taxe|resultat|capitaux|"
    r"tresorerie|compte_courant|bilan|prime|rente|indemnit|garanti|solde|apport|_eur$"
)


def est_un_montant(chemin: str) -> bool:
    """Le champ (chemin pointé, `revenus.bic_bnc_ba`, ou nom d'attribut) est-il un montant ?"""
    morceaux = chemin.split(".")
    attribut = morceaux[-1]
    if _PAS_UN_MONTANT.search(attribut):
        return False
    return (len(morceaux) > 1 and morceaux[-2] == "revenus") or bool(_UN_MONTANT.search(attribut))


def nombre(valeur) -> float | None:
    """« 93000 », « 93 000 € », « 93000.0 », 93000 -> 93000.0 ; None si ce n'est pas un nombre."""
    if isinstance(valeur, bool) or valeur is None:
        return None
    if isinstance(valeur, (int, float)):
        return float(valeur)
    if not isinstance(valeur, str):
        return None
    texte = valeur.strip().lower()
    texte = re.sub(r"\s*(?:€|eur|euro|euros)$", "", texte)
    texte = re.sub(r"[\s  ]", "", texte)
    if re.fullmatch(r"-?\d+(?:[.,]\d+)?", texte):
        return float(texte.replace(",", "."))
    return None


def montants_proches(ecrit, dit, tolerance: float = TOLERANCE_MONTANT_ORAL, *, symetrique: bool = False) -> bool:
    """Le montant `dit` reste-t-il à `tolerance` près du montant `ecrit` ?"""
    a, b = nombre(ecrit), nombre(dit)
    if a is None or b is None:
        return False
    if a == b:
        return True
    reference = max(abs(a), abs(b)) if symetrique else abs(a)
    if reference == 0:
        return False
    return abs(a - b) <= tolerance * reference + 1e-9


TOLERANCE_MONTANT_ECRIT = 1.0


def montants_ecrits_egaux(a, b) -> bool:
    """Deux montants écrits à moins d'un euro l'un de l'autre : la même valeur."""
    na, nb = nombre(a), nombre(b)
    return na is not None and nb is not None and abs(na - nb) < TOLERANCE_MONTANT_ECRIT


_RE_ISO_HORODATE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ].*")
_RE_ANNEE_SEULE = re.compile(r"\d{4}")
_RE_ANNEE_MOIS = re.compile(r"(\d{4})-(\d{1,2})")
_RE_MOIS_ANNEE = re.compile(r"(\d{1,2})\s*[/.-]\s*(\d{4})")


def date_comparable(valeur) -> str | None:
    """La date en AAAA-MM-JJ, ou sa partie connue (« AAAA-MM », « AAAA ») ; None quand on ne sait pas
    la lire (rien ne se compare alors qu'à l'écriture près).
    """
    from datetime import date as _date

    from calculateurs_charlie.texte.normalisation import parser_date_fr

    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, _date):
        return valeur.isoformat()[:10]
    texte = " ".join(str(valeur).split())
    if not texte:
        return None
    horodate = _RE_ISO_HORODATE.fullmatch(texte)
    if horodate:
        texte = horodate.group(1)
    iso = parser_date_fr(texte)
    if iso:
        return iso
    if _RE_ANNEE_SEULE.fullmatch(texte):
        return texte
    partielle = _RE_ANNEE_MOIS.fullmatch(texte) or _RE_MOIS_ANNEE.fullmatch(texte)
    if partielle:
        annee, mois = (partielle.group(1), partielle.group(2)) if len(partielle.group(1)) == 4 \
            else (partielle.group(2), partielle.group(1))
        if 1 <= int(mois) <= 12:
            return f"{annee}-{int(mois):02d}"
    return None


def dates_compatibles(a, b) -> bool:
    """La même date écrite autrement, ou une date partielle qui est le DÉBUT de l'autre (« 1975-03 »
    et « 1975-03-12 ») ; deux jours différents restent deux dates.
    """
    da, db = date_comparable(a), date_comparable(b)
    if da is None or db is None:
        return False
    court, long = sorted((da, db), key=len)
    return court == long or long.startswith(court + "-")


def date_la_plus_precise(a, b):
    """De deux dates compatibles, la plus précise (le jour plutôt que le mois) ; `a` à précision
    égale ; None si elles diffèrent.
    """
    if not dates_compatibles(a, b):
        return None
    return b if len(date_comparable(b)) > len(date_comparable(a)) else a


def chiffres_de_telephone(valeur) -> str:
    """Les chiffres d'un numéro, sans indicatif ni séparateurs à comparer : les neuf derniers (« +33
    6 12 34 56 78 », « 0033612345678 », « 06.12.34.56.78 » -> « 612345678 »).
    """
    chiffres = "".join(c for c in str(valeur or "") if c.isdigit())
    return chiffres[-9:]


def telephones_equivalents(a, b) -> bool:
    """Le même numéro, écrit avec ou sans indicatif, espaces, points ou tirets."""
    ca, cb = chiffres_de_telephone(a), chiffres_de_telephone(b)
    return bool(ca) and ca == cb


def nationalites_equivalentes(a, b) -> bool:
    """La même nationalité, écrite autrement (« FRA », « français », « Française »)."""
    from calculateurs_charlie.texte.normalisation_kyc import nationalite_connue

    def ensemble(valeur) -> frozenset[str] | None:
        parties = [p.strip() for p in re.split(r"\s*(?:,|/|;|\bet\b)\s*", str(valeur or "")) if p.strip()]
        if len(parties) < 2:
            return None
        connues = [nationalite_connue(p) for p in parties]
        return frozenset(connues) if all(connues) else None

    ea, eb = ensemble(a), ensemble(b)
    if ea is not None or eb is not None:
        ea = ea if ea is not None else frozenset({nationalite_connue(a)})
        eb = eb if eb is not None else frozenset({nationalite_connue(b)})
        if None not in ea and None not in eb:
            return ea == eb
    ca, cb = nationalite_connue(a), nationalite_connue(b)
    if ca is not None and cb is not None:
        return ca == cb
    return textes_compatibles(a, b)


def codes_equivalents(a, b) -> bool:
    """Le même code aux espaces, tirets, points, casse et zéros de tête près."""
    ca = re.sub(r"[^0-9A-Z]", "", str(a).upper())[:64] if a is not None else ""
    cb = re.sub(r"[^0-9A-Z]", "", str(b).upper())[:64] if b is not None else ""
    return bool(ca) and bool(cb) and (ca.lstrip("0") or "0") == (cb.lstrip("0") or "0")


def cles_prenoms_compatibles(a: str, b: str) -> bool:
    """`prenoms_compatibles` sur deux clés déjà normalisées : l'une est le début, mot à mot, de
    l'autre.
    """
    from calculateurs_charlie.texte.normalisation_kyc import sans_lettre_doublee

    mots_a = [sans_lettre_doublee(m) for m in a.split()]
    mots_b = [sans_lettre_doublee(m) for m in b.split()]
    if not mots_a or not mots_b:
        return False
    court, long = sorted((mots_a, mots_b), key=len)
    return long[: len(court)] == court


def prenoms_compatibles(a, b) -> bool:
    """Deux listes de prénoms de la même personne : la plus courte est le début de la plus longue.
    """
    from calculateurs_charlie.texte.normalisation_kyc import normaliser_nom

    if not isinstance(a, str) or not isinstance(b, str):
        return False
    return cles_prenoms_compatibles(normaliser_nom(a), normaliser_nom(b))


_NEGATIONS = frozenset({"non", "pas", "sans", "ni", "aucun", "aucune", "hors", "ex", "ancien", "ancienne"})
_MOTS_VIDES = frozenset({
    "de", "du", "des", "la", "le", "les", "l", "d", "et", "en", "a", "au", "aux", "pour",
    "par", "sur", "un", "une", "dans", "chez", "avec", "ou",
})


def _mots_ordonnes(valeur) -> list[str]:
    """Les mots porteurs de sens, dans l'ordre, ramenés à leur racine (`pcs2020.racine`)."""
    from calculateurs_charlie.texte.pcs2020 import racine

    return [racine(m) for m in _forme(valeur).split() if m not in _MOTS_VIDES]


def _negations(valeur) -> frozenset[str]:
    return frozenset(m for m in _forme(valeur).split() if m in _NEGATIONS)


def _distance(a: str, b: str) -> int:
    """Distance d'édition (insertion, suppression, substitution)."""
    if a == b:
        return 0
    precedente = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        courante = [i]
        for j, cb in enumerate(b, 1):
            courante.append(min(precedente[j] + 1, courante[j - 1] + 1, precedente[j - 1] + (ca != cb)))
        precedente = courante
    return precedente[-1]


def _seuil(longueur: int) -> int:
    """L'écart toléré selon la longueur : rien sous 4 lettres, 1 jusqu'à 5, 2 jusqu'à 10."""
    if longueur <= 3:
        return 0
    if longueur <= 5:
        return 1
    if longueur <= 10:
        return 2
    return 3


def _proches(a: str, b: str) -> bool:
    return _distance(a, b) <= _seuil(max(len(a), len(b)))


def _sigle(mot: str) -> bool:
    return 2 <= len(mot) <= 6 and mot.isalpha()


def _sigle_de(sigle: str, mots: list[str]) -> bool:
    """`sigle` est-il fait des initiales d'une suite de mots de `mots` (« chu » : « centre
    hospitalier universitaire », « daf » : « directeur administratif et financier ») ?
    """
    initiales = "".join(m[0] for m in mots if m)
    return len(sigle) >= 2 and sigle in initiales and len(sigle) <= len(mots)


_VALEUR_COURTE = 20


def textes_compatibles(a, b) -> bool:
    """Deux textes libres disent-ils la même chose, l'un éventuellement plus longuement ?"""
    if a is None or b is None or isinstance(a, (bool, int, float)) or isinstance(b, (bool, int, float)):
        return False
    if meme_ecriture(a, b):
        return True
    if _negations(a) != _negations(b):
        return False
    fa, fb = _forme(a).replace(" ", ""), _forme(b).replace(" ", "")
    if not fa or not fb:
        return False
    if max(len(fa), len(fb)) <= _VALEUR_COURTE and _proches(fa, fb):
        return True
    ma, mb = _mots_ordonnes(a), _mots_ordonnes(b)
    if not ma or not mb:
        return False
    court, long = sorted((ma, mb), key=len)
    if court is long:
        long = mb if court is ma else ma
    longs = set(long)
    mots_longs_bruts = [m for m in _forme(b if court is ma else a).split() if m not in _MOTS_VIDES]
    for mot in court:
        if mot in longs:
            continue
        if len(mot) >= 5 and any(len(l) >= 5 and _distance(mot, l) <= 1 for l in longs):
            continue
        if _sigle(mot) and _sigle_de(mot, mots_longs_bruts):
            continue
        return False
    return True


def texte_le_plus_complet(a, b):
    """De deux textes compatibles, celui qui en dit le plus : plus de mots porteurs de sens, puis
    plus long, puis la forme accentuée.
    """
    def cle(v):
        return (len(_mots_ordonnes(v)), len(_forme(v)), sum(1 for c in str(v) if not c.isascii()))

    return b if cle(b) > cle(a) else a


_PARTICULES = frozenset({"de", "du", "des", "la", "le", "les", "d", "l", "et"})


def _mots_de_nom(valeur) -> list[str]:
    return [m for m in _forme(valeur).split() if m not in _PARTICULES]


def variante_orthographique(a, b) -> bool:
    """`a` et `b` sont-ils le même nom propre, à une faute de transcription près ?"""
    if a is None or b is None:
        return False
    fa, fb = _forme(a).replace(" ", ""), _forme(b).replace(" ", "")
    if not fa or not fb:
        return False
    if _proches(fa, fb):
        return True
    ma, mb = _mots_de_nom(a), _mots_de_nom(b)
    court, long = sorted((ma, mb), key=len)
    return bool(court) and all(any(_proches(x, y) for y in long) for x in court)


_ARTICLES_DE_VILLE = ("le ", "la ", "les ", "l ")


def _sans_cedex(valeur) -> str:
    return re.sub(r"\bcedex\b(?:\s*\d+)?", " ", str(valeur or ""), flags=re.IGNORECASE).strip()


def _forme_de_ville(valeur) -> str:
    forme = _forme(_sans_cedex(valeur))
    for article in _ARTICLES_DE_VILLE:
        if forme.startswith(article):
            forme = forme[len(article):]
            break
    mots = {"saint": "st", "sainte": "ste"}
    return " ".join(mots.get(m, m) for m in forme.split())


def _commune(valeur, code_postal=None):
    """La commune du référentiel que le texte désigne (`communes.trouver_commune`), ou None."""
    from calculateurs_charlie.texte.communes import commune_par_debut, trouver_commune

    try:
        trouvee = trouver_commune(_sans_cedex(valeur), departement_ou_code_postal=code_postal).commune
        if trouvee is None and code_postal:
            trouvee = commune_par_debut(_sans_cedex(valeur), code_postal)
        return trouvee
    except Exception:  # noqa: BLE001- un référentiel absent ne fait jamais tomber une comparaison
        return None


def villes_equivalentes(a, b, code_postal=None) -> bool:
    """« Rochelle » et « La Rochelle », « St-Denis » et « Saint-Denis », « PARIS CEDEX 12 » et «
    Paris » : la même commune.
    """
    if not a or not b:
        return False
    ca, cb = _commune(a, code_postal), _commune(b, code_postal)
    if ca is not None and cb is not None:
        return ca.code_insee_commune == cb.code_insee_commune
    fa, fb = _forme_de_ville(a), _forme_de_ville(b)
    return bool(fa) and fa == fb


def _completude_texte(valeur) -> tuple[int, int]:
    """Plus de lettres d'abord, puis plus de lettres accentuées (la forme soignée)."""
    texte = str(valeur)
    return len(_forme(texte)), sum(1 for c in texte if not c.isascii())


def ville_la_plus_complete(a, b, code_postal=None):
    """De deux écritures d'une même commune, son nom officiel quand le référentiel la reconnaît,
    sinon celle qui en dit le plus (article, accents) ; None si elles diffèrent.
    """
    if not villes_equivalentes(a, b, code_postal):
        return None
    officielle = _commune(a, code_postal) or _commune(b, code_postal)
    if officielle is not None and officielle.nom:
        return officielle.nom
    return b if _completude_texte(b) > _completude_texte(a) else a


_ARTICLES_ADRESSE = frozenset({"de", "du", "des", "la", "le", "les", "d", "l", "a", "au", "aux", "en"})

TYPES_DE_VOIE = frozenset({
    "allee", "all", "avenue", "av", "ave", "boulevard", "bd", "bld", "boul", "carrefour", "car",
    "chaussee", "chs", "chemin", "che", "ch", "chem", "cheminement", "chem", "cite", "cit",
    "clos", "corniche", "cor", "cote", "cours", "crs", "descente", "dsc", "digue", "dig",
    "domaine", "dom", "ecart", "esplanade", "esp", "faubourg", "fg", "fbg", "gare", "grande",
    "gde", "grand", "gd", "hameau", "ham", "halle", "impasse", "imp", "lieu", "dit", "ld",
    "lieudit", "lotissement", "lot", "mail", "marche", "mar", "montee", "mte", "parc", "parvis",
    "prv", "passage", "pas", "pass", "passerelle", "pas", "place", "pl", "placette", "plaine",
    "pln", "plateau", "plt", "pont", "port", "promenade", "prom", "quai", "qua", "quartier",
    "qu", "r", "rue", "ruelle", "rle", "residence", "res", "rocade", "roc", "rond", "point",
    "rpt", "route", "rte", "rt", "sente", "sen", "sentier", "sq", "square", "terrasse", "tsse",
    "traverse", "tra", "venelle", "vel", "villa", "vla", "village", "vge", "voie", "vc",
    "zone", "za", "zac", "zi", "zae", "batiment", "bat", "bt", "immeuble", "imm", "appartement",
    "apt", "appt", "app", "escalier", "esc", "etage", "et", "entree", "porte", "tour",
    "centre", "commercial", "cc", "bp", "cs", "tsa",
})
_TYPES_GENERIQUES = frozenset({"voie"})
_SUFFIXES_DE_NUMERO = frozenset({"bis", "ter", "quater", "b", "c"})


def _types_de_voie() -> frozenset[str]:
    from calculateurs_charlie.texte.normalisation_kyc import _TYPES_DE_VOIE_NORMALISES

    return _TYPES_DE_VOIE_NORMALISES | TYPES_DE_VOIE


def _mots_d_adresse(adresse) -> list[str]:
    from calculateurs_charlie.texte.normalisation_kyc import normaliser_adresse

    return normaliser_adresse(adresse).split()


def _numeros(mots: list[str]) -> set[str]:
    return {m for m in mots if any(c.isdigit() for c in m)}


def _distinctifs(mots: list[str]) -> set[str]:
    from calculateurs_charlie.texte.pcs2020 import racine

    types = _types_de_voie()
    return {
        racine(m) for m in mots
        if m not in types and m not in _ARTICLES_ADRESSE and m not in _SUFFIXES_DE_NUMERO
        and not any(c.isdigit() for c in m)
    }


def _voie_seule(adresse) -> str:
    """La VOIE d'une adresse, rangée au besoin."""
    from calculateurs_charlie.texte.normalisation_kyc import ranger_adresse

    return ranger_adresse(str(adresse), None, None)[0] or str(adresse)


def adresses_equivalentes(a, b) -> bool:
    """Deux VOIES disent-elles le même lieu, écrites autrement ?"""
    if not a or not b:
        return False
    a, b = _voie_seule(a), _voie_seule(b)
    from calculateurs_charlie.texte.normalisation_kyc import voies_compatibles

    if voies_compatibles(a, b):
        return True
    mots_a, mots_b = _mots_d_adresse(a), _mots_d_adresse(b)
    num_a, num_b = _numeros(mots_a), _numeros(mots_b)
    if num_a and num_b and not (num_a <= num_b or num_b <= num_a):
        return False
    dist_a, dist_b = _distinctifs(mots_a), _distinctifs(mots_b)
    if not dist_a or not dist_b:
        return False
    return dist_a <= dist_b or dist_b <= dist_a


_RE_NUMERO = re.compile(r"\b(\d+\s*(?:bis|ter|quater)?)\b", re.IGNORECASE)


def _type_specifique(mots: list[str]) -> bool:
    from calculateurs_charlie.texte.normalisation_kyc import _TYPES_DE_VOIE_NORMALISES

    return any(m in _TYPES_DE_VOIE_NORMALISES and m not in _TYPES_GENERIQUES for m in mots)


def adresse_la_plus_complete(a, b):
    """De deux écritures équivalentes d'une voie, celle qui en dit le plus ; None sinon."""
    if not adresses_equivalentes(a, b):
        return None
    a, b = _voie_seule(a), _voie_seule(b)
    mots_a, mots_b = _mots_d_adresse(a), _mots_d_adresse(b)
    num_a, num_b = _numeros(mots_a), _numeros(mots_b)
    if bool(num_a) != bool(num_b):
        avec, sans = (a, b) if num_a else (b, a)
        mots_avec, mots_sans = (mots_a, mots_b) if num_a else (mots_b, mots_a)
        trouve = _RE_NUMERO.search(str(avec))
        if trouve and _type_specifique(mots_sans) and not _type_specifique(mots_avec):
            return f"{' '.join(trouve.group(1).split())} {str(sans).strip()}"

    def cle(valeur, mots):
        return (bool(_numeros(mots)), len(_distinctifs(mots)), _type_specifique(mots), len(str(valeur)))

    return b if cle(b, mots_b) > cle(a, mots_a) else a


_FAMILLES_DE_METIERS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "sante": (
        ("medical", "medicale", "medicaux", "paramedical", "paramedicale", "sante", "soignant",
         "soins"),
        ("infirmi", "medecin", "docteur", "generaliste", "chirurgien", "kine", "masseur",
         "dentiste", "pharmacien", "sage femme", "maieuticien", "orthophon", "orthopti",
         "osteopath", "podolog", "pedicure", "psycholog", "psychiatr", "psychomotric",
         "ergotherap", "radiolog", "cardiolog", "pediatr", "dermatolog", "ophtalmolog",
         "gynecolog", "anesthesist", "dieteticien", "audioprothesist", "opticien", "biologist",
         "aide soignant", "ambulancier", "veterinaire", "manipulateur radio"),
    ),
    "droit": (
        ("juridique", "juridiques", "droit", "justice"),
        ("avocat", "notaire", "huissier", "commissaire de justice", "juriste",
         "mandataire judiciaire", "administrateur judiciaire", "greffier", "magistrat"),
    ),
    "chiffre": (
        ("comptabilite", "chiffre", "audit"),
        ("expert comptable", "commissaire aux comptes", "comptable", "auditeur"),
    ),
    "batiment": (
        ("batiment", "btp", "construction"),
        ("plombier", "electricien", "menuisier", "macon", "charpentier", "couvreur",
         "carreleur", "chauffagiste", "peintre en batiment", "platrier", "serrurier"),
    ),
    "commerce": (
        ("commerce", "negoce"),
        ("boulanger", "patissier", "boucher", "charcutier", "fleuriste", "restaurateur",
         "libraire", "epicier", "coiffeu", "estheticien", "caviste", "buraliste"),
    ),
    "enseignement": (
        ("enseignement", "education"),
        ("professeur", "enseignant", "instituteur", "maitre de conferences", "formateur"),
    ),
    "conception": (
        ("ingenierie", "conception", "bureau d etudes"),
        ("architecte", "ingenieur", "geometre"),
    ),
    "agriculture": (
        ("agricole", "agriculture"),
        ("agriculteur", "viticulteur", "eleveur", "maraicher", "arboriculteur", "cerealier"),
    ),
    "immobilier": (
        ("immobilier", "immobiliere"),
        ("agent immobilier", "promoteur", "marchand de biens", "administrateur de biens",
         "syndic"),
    ),
    "finance": (
        ("finance", "banque", "bancaire", "assurance"),
        ("banquier", "conseiller en gestion de patrimoine", "gestionnaire de patrimoine",
         "courtier", "agent general", "assureur", "analyste financier", "trader"),
    ),
}


def _contient(forme: str, marqueur: str) -> bool:
    return re.search(r"(?:^| )" + re.escape(marqueur), forme) is not None


def _secteur(valeur) -> tuple[set[str], set[str], str]:
    """(familles du secteur dit, familles des métiers nommés, le texte sans le secteur)."""
    forme = _forme(valeur)
    secteurs, familles = set(), set()
    for famille, (mots_secteur, mots_metier) in _FAMILLES_DE_METIERS.items():
        if any(_contient(forme, m) for m in mots_secteur):
            secteurs.add(famille)
        if any(_contient(forme, m) for m in mots_metier):
            familles.add(famille)
    sans = re.sub(r"\(?\bsecteur\b[^)]*\)?", " ", str(valeur), flags=re.IGNORECASE)
    for famille in secteurs:
        for m in _FAMILLES_DE_METIERS[famille][0]:
            sans = re.sub(rf"\b{m}\w*", " ", sans_accents(sans))
    return secteurs, familles, " ".join(sans.split())


def _categorie_de(valeur):
    """La catégorie que la valeur dit, secteur compris."""
    from calculateurs_charlie.texte.pcs2020 import categorie

    secteurs, familles, sans_secteur = _secteur(valeur)
    if familles:
        return None, secteurs
    cat = categorie(sans_secteur) if sans_secteur else None
    if cat is None and secteurs and not sans_secteur.strip():
        from calculateurs_charlie.texte.pcs2020 import Categorie

        cat = Categorie()
    return cat, secteurs


def professions_compatibles(a, b) -> bool:
    """Deux professions se contredisent-elles ?"""
    from calculateurs_charlie.texte.pcs2020 import categorie_admet, mode_dit, modes_compatibles

    if not a or not b:
        return False
    if meme_ecriture(a, b):
        return True
    cat_a, sect_a = _categorie_de(a)
    cat_b, sect_b = _categorie_de(b)
    if cat_a is not None and cat_b is not None:
        prefixes_ok = (not cat_a.prefixes or not cat_b.prefixes
                       or any(p.startswith(q) or q.startswith(p) for p in cat_a.prefixes for q in cat_b.prefixes))
        return modes_compatibles(cat_a.mode, cat_b.mode) and prefixes_ok and (
            not sect_a or not sect_b or bool(sect_a & sect_b)
        )
    if cat_a is not None or cat_b is not None:
        cat, secteurs, metier = (cat_a, sect_a, b) if cat_a is not None else (cat_b, sect_b, a)
        if secteurs:
            _, familles, _ = _secteur(metier)
            if familles and not familles & secteurs:
                return False
        return categorie_admet(cat, metier)
    if not modes_compatibles(mode_dit(a), mode_dit(b)):
        return False
    return textes_compatibles(a, b)


def profession_la_plus_precise(a, b):
    """De deux professions compatibles, le métier plutôt que la catégorie, la catégorie la plus
    précise, ou le métier le mieux dit ; None si elles se contredisent.
    """
    if not professions_compatibles(a, b):
        return None
    cat_a, sect_a = _categorie_de(a)
    cat_b, sect_b = _categorie_de(b)
    if (cat_a is None) != (cat_b is None):
        return a if cat_a is None else b
    if cat_a is not None and cat_b is not None:
        def exigence(cat, secteurs, v):
            return (bool(cat.prefixes), bool(secteurs), cat.mode is not None, len(_forme(v)))

        return b if exigence(cat_b, sect_b, b) > exigence(cat_a, sect_a, a) else a
    return texte_le_plus_complet(a, b)


MONTANT, NOMBRE, DATE, BOOLEEN, LISTE = "montant", "nombre", "date", "booleen", "liste"
ADRESSE, VILLE, PROFESSION, ETABLISSEMENT, NOM, PERSONNE, TEXTE = (
    "adresse", "ville", "profession", "etablissement", "nom", "personne", "texte",
)
TELEPHONE, NATIONALITE, EMAIL, CODE = "telephone", "nationalite", "email", "code"

_LISTES_FERMEES_HORS_VOCABULAIRE = frozenset({"regime_matrimonial"})
_RE_DATE_CHAMP = re.compile(r"(?:^|_)(?:date|jour|naissance_le|le)(?:_|$)")
_RE_DATE_VALEUR = re.compile(r"\d{4}-\d{2}(?:-\d{2})?(?:T.*)?|\d{1,2}/\d{1,2}/\d{2,4}")
_RE_TELEPHONE = re.compile(r"(?:^|_)(?:telephone|telephones|tel|mobile|portable)(?:_|$)")
_RE_NATIONALITE = re.compile(r"(?:^|_)(?:nationalite|nationalites)(?:_|$)")
_RE_EMAIL = re.compile(r"(?:^|_)(?:email|emails|mail|courriel)(?:_|$)")
_RE_CODE = re.compile(
    r"(?:^|_)(?:code|codes|cp|siren|siret|iban|bic|rib|nir|isin|numero|numeros|reference|"
    r"references|immatriculation)(?:_|$)"
)
_RE_PRENOMS = re.compile(r"(?:^|_)(?:prenom|prenoms)(?:_|$)")
_RE_ADRESSE = re.compile(r"(?:^|_)adresse(?:_|$)|(?:^|_)voie(?:_|$)|(?:^|_)siege(?:_|$)")
_RE_VILLE = re.compile(r"(?:^|_)(?:ville|commune|localite)(?:_|$)|^lieu_naissance$")
_RE_PROFESSION = re.compile(r"(?:^|_)(?:profession|metier|emploi|poste)(?:_|$)")
_RE_ETABLISSEMENT = re.compile(
    r"(?:^|_)(?:etablissement|assureur|preteur|banque|organisme|compagnie|gestionnaire|"
    r"courtier|depositaire|teneur|societe_de_gestion|mutuelle|caisse)(?:_|$)"
)
_RE_PERSONNE = re.compile(
    r"(?:^|_)(?:nom|noms|prenom|prenoms|beneficiaire|notaire|signataire|dirigeant|conjoint|"
    r"titulaire_nom)(?:_|$)"
)
_RE_NOM = re.compile(r"(?:^|_)(?:denomination|raison_sociale|employeur|enseigne|nom_commercial)(?:_|$)")


def _attribut(chemin: str) -> str:
    return chemin.rsplit(".", 1)[-1]


def _liste_fermee(attribut: str) -> bool:
    """Un champ à liste fermée ?"""
    from calculateurs_charlie.texte.interprete import nature_de
    from calculateurs_charlie.texte.vocabulaires import CHAMPS

    return attribut in CHAMPS or attribut in _LISTES_FERMEES_HORS_VOCABULAIRE or nature_de(attribut) is not None


def nature_du_champ(chemin: str, *valeurs) -> str:
    """La nature d'un champ : montant, nombre, date, oui/non, téléphone, etc."""
    attribut = _attribut(chemin)
    presentes = [v for v in valeurs if v is not None]
    if any(isinstance(v, bool) for v in presentes):
        return BOOLEEN
    if _RE_TELEPHONE.search(attribut):
        return TELEPHONE
    if _RE_DATE_CHAMP.search(attribut) or (
        presentes and all(isinstance(v, str) and _RE_DATE_VALEUR.fullmatch(v.strip()) for v in presentes)
    ):
        return DATE
    if presentes and all(nombre(v) is not None for v in presentes) and (
        any(isinstance(v, (int, float)) for v in presentes) or est_un_montant(chemin)
    ):
        return MONTANT if est_un_montant(chemin) else NOMBRE
    if _RE_NATIONALITE.search(attribut):
        return NATIONALITE
    if _RE_EMAIL.search(attribut):
        return EMAIL
    if _liste_fermee(attribut):
        return LISTE
    if _RE_CODE.search(attribut):
        return CODE
    if _RE_ADRESSE.search(attribut):
        return ADRESSE
    if _RE_VILLE.search(attribut):
        return VILLE
    if _RE_PROFESSION.search(attribut):
        return PROFESSION
    if _RE_ETABLISSEMENT.search(attribut):
        return ETABLISSEMENT
    if _RE_NOM.search(attribut):
        return NOM
    if _RE_PERSONNE.search(attribut):
        return PERSONNE
    return TEXTE


def _meme_reponse_de_liste(attribut: str, a, b) -> bool | None:
    """Deux réponses d'une liste fermée : la même si elles se rangent sur la même option ; None quand
    l'une ne se range pas (elle se compare alors comme un texte).
    """
    from calculateurs_charlie.texte.interprete import meme_option

    return meme_option(attribut, str(a), str(b))


def _compatibles_par_nature(nature: str, attribut: str, a, b, code_postal=None) -> bool:
    if nature == DATE:
        return dates_compatibles(a, b)
    if nature == TELEPHONE:
        return telephones_equivalents(a, b)
    if nature == EMAIL:
        from calculateurs_charlie.texte.normalisation import cle_email

        return cle_email(a) is not None and cle_email(a) == cle_email(b)
    if nature == CODE:
        return codes_equivalents(a, b)
    if nature in (MONTANT, NOMBRE, BOOLEEN):
        return False
    if nature == LISTE:
        meme = _meme_reponse_de_liste(attribut, a, b)
        return meme if meme is not None else textes_compatibles(a, b)
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    if nature == NATIONALITE:
        return nationalites_equivalentes(a, b)
    if nature == PERSONNE:
        if _RE_PRENOMS.search(attribut):
            return prenoms_compatibles(a, b)
        return meme_ecriture(a, b)
    if nature == ADRESSE:
        return adresses_equivalentes(a, b)
    if nature == VILLE:
        return villes_equivalentes(a, b, code_postal)
    if nature == PROFESSION:
        return professions_compatibles(a, b)
    if nature == ETABLISSEMENT:
        from calculateurs_charlie.texte.etablissements_financiers import etablissement, meme_etablissement

        if meme_etablissement(a, b):
            return True
        ea, eb = etablissement(a), etablissement(b)
        if ea is not None and eb is not None:
            return False
        return textes_compatibles(a, b)
    return textes_compatibles(a, b)


def parole_compatible(chemin: str, tenue, dite, *, tenue_ecrite: bool = True, code_postal=None) -> bool:
    """Une valeur dite est-elle compatible avec la valeur tenue ?"""
    if sans_valeur(dite):
        return True
    if tenue is None:
        return False
    nature = nature_du_champ(chemin, tenue, dite)
    if nature == MONTANT:
        return meme_ecriture(tenue, dite) or (tenue_ecrite and montants_proches(tenue, dite))
    if meme_ecriture(tenue, dite) and nature not in (LISTE,):
        return True
    if _compatibles_par_nature(nature, _attribut(chemin), tenue, dite, code_postal):
        return True
    return tenue_ecrite and nature in (PERSONNE, NOM, VILLE, ETABLISSEMENT) and variante_orthographique(tenue, dite)


def ecrits_compatibles(chemin: str, tenue, autre, *, code_postal=None) -> bool:
    """Deux valeurs écrites se contredisent-elles ?"""
    if sans_valeur(autre, orale=False):
        return True
    if tenue is None:
        return False
    nature = nature_du_champ(chemin, tenue, autre)
    if nature == MONTANT:
        return meme_ecriture(tenue, autre) or montants_ecrits_egaux(tenue, autre)
    if nature in (NOMBRE, BOOLEEN):
        return meme_ecriture(tenue, autre)
    if meme_ecriture(tenue, autre) and nature != LISTE:
        return True
    return _compatibles_par_nature(nature, _attribut(chemin), tenue, autre, code_postal)


def valeur_la_plus_complete(chemin: str, tenue, autre, *, code_postal=None):
    """De deux valeurs compatibles, la plus complète."""
    nature = nature_du_champ(chemin, tenue, autre)
    if nature == DATE:
        return date_la_plus_precise(tenue, autre) or tenue
    if nature == NATIONALITE:
        from calculateurs_charlie.texte.normalisation_kyc import nationalite_connue

        return (nationalites_equivalentes(tenue, autre) and nationalite_connue(tenue)) or tenue
    if nature in (MONTANT, NOMBRE, BOOLEEN, LISTE, TELEPHONE, EMAIL, CODE):
        return tenue
    if not isinstance(tenue, str) or not isinstance(autre, str):
        return tenue
    if nature == ADRESSE:
        return adresse_la_plus_complete(tenue, autre) or tenue
    if nature == VILLE:
        return ville_la_plus_complete(tenue, autre, code_postal) or tenue
    if nature == PROFESSION:
        return profession_la_plus_precise(tenue, autre) or tenue
    return texte_le_plus_complet(tenue, autre)


def la_parole_peut_preciser(chemin: str) -> bool:
    """Une parole compatible et plus complète peut-elle devenir la valeur ?"""
    return nature_du_champ(chemin) in (PROFESSION, ETABLISSEMENT, TEXTE)


def un_ecrit_peut_preciser(chemin: str) -> bool:
    """Un écrit compatible et plus complet peut-il remplacer la valeur tenue ?"""
    return nature_du_champ(chemin) not in (PERSONNE, LISTE, MONTANT, NOMBRE, BOOLEEN, TELEPHONE, EMAIL, CODE)
