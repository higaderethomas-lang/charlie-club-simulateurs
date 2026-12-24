"""Normalisation et comparaison des éléments d'identité."""

import re
import unicodedata

from calculateurs_charlie.texte.util_texte_nombres import sans_diacritiques_ni_ligatures


_RE_SEGMENTS_PRENOM = re.compile(r"([\s\-'])")
_SEPARATEURS_PRENOM = frozenset(" -'")


def capitaliser_prenom(valeur: str) -> str:
    """« GÉRALDINE » -> « Géraldine », « jean-CLAUDE » -> « Jean-Claude », « MARIE claire » -> «
    Marie Claire », « O'BRIEN » -> « O'Brien ».
    """
    return "".join(
        s if not s or s in _SEPARATEURS_PRENOM else s[:1].upper() + s[1:].lower()
        for s in _RE_SEGMENTS_PRENOM.split(valeur)
    )


PRENOMS_TETE_DE_COMPOSE = frozenset({
    "JEAN", "MARIE", "ANNE", "PIERRE", "PAUL", "JACQUES", "LOUIS", "CHARLES", "CLAUDE",
    "YVES", "FRANCOIS", "SOPHIE", "LOU", "ANA", "ANNA", "ROSE", "LEA", "LISE", "AUDE",
    "MARC", "LUC", "NOEL", "ERIC", "MATHILDE", "LILY", "EVE", "EMMA", "JEANNE", "MICHEL",
    "HENRI", "MARIA", "LAURE", "CLAIRE", "LOUISE",
})

PARTICULES_DANS_UN_PRENOM = frozenset({
    "DE", "DU", "DES", "LA", "LE", "LES", "DA", "DI", "DEL", "DELLA", "VAN", "VON", "EL",
    "AL", "BEN", "D", "L", "EP", "EPOUSE", "VVE", "VEUVE", "NEE",
})

_RE_MOT_DE_PRENOM = re.compile(r"[^\W\d_](?:[^\W\d_]|['’])*[^\W\d_]")


def _cle_prenom(mot: str) -> str:
    return sans_diacritiques_ni_ligatures(mot).upper()


def _espaces_du_prenom(valeur: str) -> str:
    """Espaces réduits à un seul, et le trait d'union recollé à ses deux segments."""
    return re.sub(r"\s*-\s*", "-", re.sub(r"\s+", " ", valeur)).strip()


def prenom_usuel(valeur: str | None) -> str | None:
    """Le prénom usuel, sans toucher à sa casse."""
    if not valeur:
        return None
    texte = _espaces_du_prenom(valeur)
    if "," in texte:
        segments = [s.strip() for s in texte.split(",")]
        return next((s for s in segments if s), None)
    mots = texte.split(" ")
    if not mots or not mots[0]:
        return None
    if len(mots) == 1 or "-" in texte:
        return mots[0]
    tete, second = mots[0], mots[1]
    if (
        _cle_prenom(tete) in PRENOMS_TETE_DE_COMPOSE
        and _RE_MOT_DE_PRENOM.fullmatch(second)
        and _cle_prenom(second) not in PARTICULES_DANS_UN_PRENOM
    ):
        return f"{tete} {second}"
    return tete


def premier_prenom_affichable(valeur: str | None) -> str | None:
    """Le prénom usuel d'une liste « GÉRALDINE, MARIE, ANDRÉE », capitalisé : « Géraldine »."""
    usuel = prenom_usuel(valeur)
    return capitaliser_prenom(usuel) if usuel else None


_ABREVIATIONS_VOIE = {
    "avenue": "av", "ave": "av", "aven": "av",
    "boulevard": "bd", "boul": "bd", "bld": "bd", "blvd": "bd",
    "saint": "st", "sainte": "ste", "place": "pl", "impasse": "imp", "imps": "imp",
    "chemin": "che", "chem": "che", "ch": "che", "allee": "all",
    "lotissement": "lot", "lots": "lot", "residence": "res", "resid": "res",
    "route": "rte", "rt": "rte", "hameau": "ham", "hammeau": "ham",
    "batiment": "bat", "bt": "bat", "appartement": "apt", "appt": "apt", "app": "apt",
    "escalier": "esc", "domaine": "dom", "grande": "gde", "grand": "gd",
    "fbg": "faubourg", "fg": "faubourg", "sq": "square", "crs": "cours",
    "docteur": "dr", "general": "gal", "marechal": "mal", "president": "pdt",
    "professeur": "pr",
}

CIVILITES_CONNECTEURS = {
    "m", "mr", "mme", "mlle", "monsieur", "madame", "et", "ou", "epoux", "epouse",
    "ep", "epse", "epx", "vve", "veuve", "veuf", "nee", "ne",
}


def _base_comparaison(texte: str | None) -> str:
    """Minuscules, sans accents, ponctuation -> espace, espaces normalises."""
    if not texte:
        return ""
    t = sans_diacritiques_ni_ligatures(str(texte)).lower()
    t = re.sub(r"[^\w\s]", " ", t)
    return " ".join(t.split())


def normaliser_adresse(adresse: str | None) -> str:
    """Forme canonique d'une adresse pour comparaison (voie abregee)."""
    return " ".join(_ABREVIATIONS_VOIE.get(mot, mot) for mot in _base_comparaison(adresse).split())


def voies_compatibles(a: str | None, b: str | None) -> bool:
    """Deux VOIES disent-elles le meme lieu, l'une plus longuement que l'autre ?"""
    mots_a = normaliser_adresse(a).split()
    mots_b = normaliser_adresse(b).split()
    if not mots_a or not mots_b:
        return False
    if mots_a == mots_b:
        return True
    numeros_a = {m for m in mots_a if any(c.isdigit() for c in m)}
    numeros_b = {m for m in mots_b if any(c.isdigit() for c in m)}
    if bool(numeros_a) != bool(numeros_b):
        return False
    voie_a, voie_b = _numero_de_voie(mots_a), _numero_de_voie(mots_b)
    if voie_a and voie_b and voie_a != voie_b:
        return False
    if mots_a[0][0].isdigit() and mots_b[0][0].isdigit() and _numero_en_tete(mots_a) != _numero_en_tete(mots_b):
        return False
    return set(mots_a) <= set(mots_b) or set(mots_b) <= set(mots_a)


_TYPES_DE_VOIE_NORMALISES = frozenset({
    "rue", "av", "bd", "che", "imp", "pl", "all", "rte", "quai", "cours", "square",
    "sentier", "sente", "voie", "chaussee", "passage", "ruelle", "cite", "faubourg", "villa",
    "promenade", "esplanade", "montee", "traverse", "parvis", "mail", "venelle", "clos",
    "ham", "lot", "res", "rond", "carrefour", "port", "lieu", "ld",
})
_SUFFIXES_DE_NUMERO = frozenset({"bis", "ter", "quater", "b", "c"})


def _numero_en_tete(mots: list[str]) -> str:
    """Le numero qui ouvre la voie, son suffixe colle (« 8 bis » -> « 8bis »)."""
    if len(mots) > 1 and mots[1] in _SUFFIXES_DE_NUMERO:
        return mots[0] + mots[1]
    return mots[0]


def _numero_de_voie(mots: list[str]) -> str | None:
    """Le numero qui precede le type de voie (« LOT LES PINS 12 IMP DES LILAS » -> « 12 »), son
    suffixe colle ; None sans numero devant un type de voie.
    """
    for i, mot in enumerate(mots):
        if not mot[0].isdigit():
            continue
        numero, j = mot, i + 1
        if j < len(mots) and mots[j] in _SUFFIXES_DE_NUMERO:
            numero, j = numero + mots[j], j + 1
        if j < len(mots) and mots[j] in _TYPES_DE_VOIE_NORMALISES:
            return numero
    return None


def voie_la_plus_complete(a: str | None, b: str | None) -> str | None:
    """De deux ecritures compatibles d'une meme voie, celle qui en dit le plus."""
    if not a or not b or not voies_compatibles(a, b):
        return None
    cle = lambda v: (len(set(normaliser_adresse(v).split())), len(_base_comparaison(v)))  # noqa: E731
    return b if cle(b) > cle(a) else a


_INTITULES_DE_CASE = frozenset({
    "nom", "noms", "prenom", "prenoms", "prenom(s)", "nom de famille", "nom de naissance",
    "nom d'usage", "nom d usage", "nom marital", "date de naissance", "lieu de naissance",
    "ne le", "nee le", "ne(e) le", "ne a", "nee a", "ne(e) a", "epoux", "epouse",
    "pere", "mere", "commune", "departement",
})


def est_intitule_de_case(valeur) -> bool:
    """« Nom », « Prénom(s) : », « Né(e) le » : l'intitule d'une case, pas ce qu'elle porte."""
    if not isinstance(valeur, str):
        return False
    forme = unicodedata.normalize("NFKD", valeur.replace("’", "'")).encode("ascii", "ignore").decode()
    return " ".join(forme.lower().strip(" :.-/").split()) in _INTITULES_DE_CASE


LONGUEUR_MAXIMALE_NOMINATIF = 60
MOTS_MAXIMUM_NOMINATIF = 8
_RE_SIGNE_DE_PHRASE = re.compile(r"[\d:;!?«»\"@€%=<>|_#*/\\\[\]{}]")
_RE_ELISION_DE_PHRASE = re.compile(r"(?:^|[\s,])(?:[nljcsmt]|qu)['’][a-zà-ÿ]")
_MOTS_DE_PHRASE = frozenset({
    "vous", "votre", "vos", "nous", "notre", "nos", "je", "tu", "il", "ils", "elles",
    "leur", "leurs", "cet", "cette", "ces", "ceci", "cela", "qui", "que", "quoi", "dont",
    "avez", "avons", "ont", "etes", "sont", "est", "etait", "etre", "avoir", "sera",
    "serez", "seront", "serait", "peut", "pouvez", "doit", "devez", "devrez", "faut",
    "payer", "payez", "rembourse", "remboursee", "remboursement", "beneficiez",
    "recevrez", "retrouvez", "consultez", "rien", "pas", "jamais", "aucun", "aucune",
    "nom", "noms", "prenom", "prenoms", "naissance", "declarant", "declarante",
    "contribuable", "adresse", "numero", "fiscal", "fiscale", "situation", "signature",
    "reference", "impot", "impots", "revenu", "revenus", "montant", "titre", "euros",
})
_MOTS_OUTILS = frozenset({
    "a", "au", "aux", "et", "ou", "pour", "par", "sur", "sous", "avec", "sans", "dans",
    "chez", "en", "ne", "se", "ce", "son", "sa", "ses", "un", "une", "mon", "ma", "mes",
    "ton", "ta", "tes", "si", "mais", "car", "donc", "vers", "entre", "selon", "depuis",
})
_PARTICULES_DE_NOM = frozenset({
    "de", "du", "des", "la", "le", "les", "d", "l", "da", "das", "do", "dos", "di", "del",
    "della", "van", "von", "der", "den", "ten", "ter", "y", "e", "el", "al", "ben", "bin",
    "ibn", "zu", "af", "st", "ste",
})


_RE_COMPLEMENT_D_ADRESSE_EN_TETE = re.compile(
    r"^(?:lieu dit|lieudit|residence|batiment|lotissement|hameau|appartement|appt|"
    r"escalier|immeuble|boite postale|zone artisanale|zone industrielle|"
    r"avenue|boulevard|bd|impasse|allee|square|faubourg|chaussee|esplanade|rond point)\s+\S"
)
_RE_VOIE_EN_TETE = re.compile(
    r"^(?:rue|place|chemin|route|cours|quai|passage|sentier|voie|promenade|montee|traverse|"
    r"av|rte|che|pl)\s+(?:de|du|des|d|la|le|les|l|aux|au)\s"
)
_FORMES_AMBIGUES_DANS_UN_NOM = frozenset({
    "sem", "sel", "ao", "ag", "bv", "nv", "inc", "spa", "sca", "scs", "pao", "ooo", "jsc",
    "etablissement", "earl",
})
_RE_EARL_EN_TETE = re.compile(r"^earl\s+(?:du|de|des|d|la|le|les|l)\s+\S")


def ligne_d_adresse(valeur) -> bool:
    """« LIEU DIT LES CHENES », « Résidence les Pins », « CHEMIN DES VIGNES » : une ligne d'adresse,
    jamais un nom de personne.
    """
    if not isinstance(valeur, str):
        return False
    forme = " ".join(re.sub(r"[^\w\s]", " ", sans_diacritiques_ni_ligatures(valeur).lower().replace("_", " ")).split())
    return bool(_RE_COMPLEMENT_D_ADRESSE_EN_TETE.match(forme) or _RE_VOIE_EN_TETE.match(forme + " "))


def raison_sociale(valeur) -> bool:
    """« SCI DU LAC », « Holding Graham », « SARL MUNGER » : une societe, pas une personne."""
    if not isinstance(valeur, str):
        return False
    from calculateurs_charlie.texte.formes_juridiques import FORMES_JURIDIQUES, mots

    formes = FORMES_JURIDIQUES - _FORMES_AMBIGUES_DANS_UN_NOM
    if formes & set(mots(valeur)):
        return True
    forme = " ".join(re.sub(r"[^\w\s]", " ", sans_diacritiques_ni_ligatures(valeur).lower()).split())
    return bool(_RE_EARL_EN_TETE.match(forme))


def nom_sans_ligne_d_adresse(valeur: str | None) -> str | None:
    """Le nom d'un titulaire lu sur une piece, sauf s'il est une ligne d'adresse."""
    return None if ligne_d_adresse(valeur) else valeur


def forme_non_nominative(valeur) -> str | None:
    """Pourquoi `valeur` ne peut être ni un nom ni des prénoms de personne ; None si elle le peut.
    """
    if not isinstance(valeur, str):
        return None
    v = " ".join(valeur.split())
    if not v:
        return None
    if est_intitule_de_case(v):
        return "intitulé de case"
    if ligne_d_adresse(v):
        return "ligne d'adresse"
    if raison_sociale(v):
        return "raison sociale"
    if len(v) > LONGUEUR_MAXIMALE_NOMINATIF:
        return "trop long pour un nom"
    if _RE_SIGNE_DE_PHRASE.search(v):
        return "chiffre ou ponctuation de phrase"
    mots = [m for m in re.split(r"[\s,]+", v) if m]
    if len(mots) > MOTS_MAXIMUM_NOMINATIF:
        return "trop de mots pour un nom"
    if _RE_ELISION_DE_PHRASE.search(v):
        return "élision d'une phrase"
    cles = [sans_diacritiques_ni_ligatures(m).lower().strip(".'’-") for m in mots]
    def en_capitales(m: str) -> bool:
        lettres = [c for c in m if c.isalpha()]
        return len(lettres) >= 2 and all(c.isupper() for c in lettres)

    juges = [c for m, c in zip(mots, cles) if len(mots) > 2 or not en_capitales(m)]
    if mot := next((c for c in juges if c in _MOTS_DE_PHRASE), None):
        return f"mot d'une phrase (« {mot} »)"
    minuscules = [
        c for m, c in zip(mots, cles) if m[:1].islower() and c not in _PARTICULES_DE_NOM
    ]
    if len(minuscules) >= 3 and any(c in _MOTS_OUTILS for c in minuscules):
        return "suite de mots en minuscules"
    if v.endswith(".") and len(mots) >= 3:
        return "phrase terminée par un point"
    return None


_RE_RANG_EN_TETE = re.compile(
    r"^\s*\d{1,2}(?:er|ere|ère|e|eme|ème|nd|nde)?[\s.):-]+(?=\S)", re.IGNORECASE
)
_RE_IMAGE_MARKDOWN = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MOTS_DE_LIBELLE_NOMINATIF = frozenset({
    "usual", "name", "names", "surname", "given",
    "titulaire", "titulaires", "compte", "comptes", "cheque", "cheques", "particulier",
    "particuliers", "intitule", "domiciliation", "souscripteur", "souscripteurs",
    "assure", "assures", "co-titulaire", "cotitulaire",
    "account", "holder", "holders", "owner", "owners",
})


def sans_rang_en_tete(valeur: str | None) -> str | None:
    """« 1er WARREN BUFFETT » -> « WARREN BUFFETT » ; le reste ressort tel quel."""
    if not isinstance(valeur, str):
        return valeur
    return _RE_RANG_EN_TETE.sub("", valeur).strip() or None


def libelle_pris_pour_un_nom(valeur) -> bool:
    """La valeur est-elle un libellé, une balise ou un intitulé de compte, pas un nom ?"""
    if not isinstance(valeur, str) or not valeur.strip():
        return False
    v = " ".join(valeur.split())
    if _RE_IMAGE_MARKDOWN.search(v) or est_intitule_de_case(v) or v.rstrip().endswith(":"):
        return True
    mots = [sans_diacritiques_ni_ligatures(m).lower().strip(".,'’()-/") for m in re.split(r"[\s/]+", v)]
    return any(m in _MOTS_DE_LIBELLE_NOMINATIF for m in mots)


_MOTS_DE_COLONNE_OU_DE_MONNAIE = frozenset({
    "euro", "euros", "eur", "cotis", "cotisation", "cotisations", "salarial", "salariale",
    "salariales", "salariaux", "patronal", "patronale", "patronales", "patronaux",
    "employeur", "employeurs", "salarie", "salaries", "part", "parts", "total", "totaux",
    "montant", "montants", "taux", "base", "brut", "net", "en", "a", "payer", "de", "du", "des",
    "et", "ou",
})


def entete_de_colonne_ou_monnaie(valeur) -> bool:
    """« Euros) », « Cotis. employeur », « 1 234,56 € » : jamais un nom, ni de personne ni de
    société.
    """
    if not isinstance(valeur, str) or not valeur.strip():
        return False
    v = valeur.strip()
    if not any(c.isalpha() for c in v) or "€" in v or v.count("(") != v.count(")"):
        return True
    mots = {sans_diacritiques_ni_ligatures(m).lower().strip(".,'’()-/:") for m in re.split(r"[\s/]+", v)} - {""}
    return bool(mots) and mots <= _MOTS_DE_COLONNE_OU_DE_MONNAIE


def nominatif_ou_rien(valeur):
    """Le nom ou les prénoms d'une personne, sinon None."""
    if not isinstance(valeur, str):
        return valeur
    v = sans_rang_en_tete(valeur)
    if (
        v is None or libelle_pris_pour_un_nom(v) or entete_de_colonne_ou_monnaie(v)
        or forme_non_nominative(v) is not None
    ):
        return None
    return v


_CHEZ_UN_TIERS = re.compile(
    r"^\s*(?:c\s*/\s*o\b|chez\s|a\s+l\s*'?\s*att(?:ention)?\b\.?|aux\s+bons\s+soins\b"
    r"|a\s+l\s*'?\s*intention\s+de\b)"
)


def domiciliation_chez_un_tiers(valeur) -> bool:
    """La ligne nomme-t-elle la personne CHEZ qui le courrier arrive (« C/O », « CHEZ », « À
    l'attention de », « Aux bons soins de ») ?
    """
    if not isinstance(valeur, str):
        return False
    forme = sans_diacritiques_ni_ligatures(valeur).lower().replace("\u2019", "'")
    return bool(_CHEZ_UN_TIERS.match(forme))


def titulaire_ou_rien(valeur):
    """Le titulaire, personne ou société, sinon None."""
    if not isinstance(valeur, str):
        return valeur
    v = sans_rang_en_tete(valeur)
    if (
        v is None or libelle_pris_pour_un_nom(v) or ligne_d_adresse(v)
        or entete_de_colonne_ou_monnaie(v) or domiciliation_chez_un_tiers(v)
    ):
        return None
    return v
_RE_MARQUEUR_ETRANGER_EN_FIN = re.compile(r"\s*\(\s*9{2,5}\s*\)\s*$")


def lieu_sans_marqueur_etranger(lieu: str | None) -> tuple[str, bool]:
    """« Alger (999) » -> (« Alger », True) ; tout autre lieu ressort inchange, False."""
    brut = (lieu or "").strip()
    nu = _RE_MARQUEUR_ETRANGER_EN_FIN.sub("", brut).strip()
    return (nu, True) if nu != brut else (brut, False)


MOTIF_CODE_POSTAL = r"(?:0[1-9]|[1-8]\d|9[0-8])\d{3}"
_RE_CODE_POSTAL = re.compile(rf"\b{MOTIF_CODE_POSTAL}\b")


def _code_postal_pivot(adresse: str):
    """Le code postal qui précède la commune, en fin d'adresse."""
    trouves = list(_RE_CODE_POSTAL.finditer(adresse))
    if not trouves:
        return None
    suivis = [m for m in trouves if re.match(r"\s*,?\s*[^\W\d_]", adresse[m.end():])]
    return (suivis or trouves)[-1]


_RE_DEPARTEMENT_PLAUSIBLE = re.compile(r"0[1-9]|[1-8]\d|9[0-5]|9[78]\d")


def code_postal_depuis_departement(departement: str | None) -> str | None:
    """Le code postal derive d'un numero de departement, complete par des zeros a droite."""
    if not departement:
        return None
    brut = str(departement).strip()
    if not _RE_DEPARTEMENT_PLAUSIBLE.fullmatch(brut):
        return None
    return brut.ljust(5, "0")


def departement_de_code_postal(code_postal: str | None) -> str | None:
    """« 74700 » -> « 74 », « 97240 » -> « 972 »."""
    if not code_postal:
        return None
    brut = str(code_postal).strip()
    if not re.fullmatch(r"\d{5}", brut):
        return None
    return brut[:3] if brut[:2] in {"97", "98"} else brut[:2]


_CP_NAISSANCE_ENTRE_PARENTHESES = re.compile(r"\((\d{5})\)")
_DEPT_NAISSANCE_ENTRE_PARENTHESES = re.compile(r"\((\d{2,3})\)")
_CP_NAISSANCE_FIN_DE_CHAINE = re.compile(rf"\b({MOTIF_CODE_POSTAL})\s*$")


def commune_et_code_postal_naissance(lieu: str | None) -> tuple[str, str] | None:
    """(commune, code postal) si le lieu de naissance en chaine libre porte un code."""
    brut = (lieu or "").strip()
    if not brut:
        return None
    cp: str | None = None
    trouve = _CP_NAISSANCE_ENTRE_PARENTHESES.search(brut)
    if trouve:
        cp = trouve.group(1)
    if cp is None:
        candidat = _DEPT_NAISSANCE_ENTRE_PARENTHESES.search(brut)
        if candidat:
            cp = code_postal_depuis_departement(candidat.group(1))
            trouve = candidat if cp else None
    if cp is None:
        trouve = _CP_NAISSANCE_FIN_DE_CHAINE.search(brut)
        if trouve:
            cp = trouve.group(1)
    if cp is None or trouve is None:
        return None
    commune = brut[: trouve.start()].strip().rstrip(",").strip()
    if not commune:
        return None
    reste = brut[trouve.end():].strip()
    if reste.startswith(","):
        commune = f"{commune}, {reste[1:].strip()}".rstrip(", ").strip()
    elif reste.startswith("("):
        commune = f"{commune} {reste}"
    return commune, cp


def code_postal_naissance_complet(commune: str | None, code_pose: str | None) -> str | None:
    """Complete un code postal de naissance ecrit en DEPARTEMENT (« 972 » -> « 97200 »)."""
    brut = (code_pose or "").strip()
    if not re.fullmatch(r"\d{2,3}", brut):
        return None
    derive = code_postal_depuis_departement(brut)
    if not derive:
        return None
    officiel = code_postal_de_commune(commune) if commune else None
    if officiel and departement_de_code_postal(officiel) == brut:
        return officiel
    return derive


def code_postal_naissance_contredit(lieu: str | None, code_pose: str | None) -> str | None:
    """Le code de la commune quand le code POSÉ tombe dans un autre département ; None sinon."""
    pose = departement_de_code_postal(str(code_pose or "").strip())
    officiel = code_postal_de_commune(lieu) if lieu and pose else None
    if not officiel or departement_de_code_postal(officiel) == pose:
        return None
    return officiel


def code_postal_naissance_resolu(lieu: str | None, code_pose: str | None) -> str | None:
    """Le code postal de naissance, toutes règles appliquées."""
    brut = (lieu or "").strip()
    range_ = commune_et_code_postal_naissance(brut)
    commune, cp = (range_[0], range_[1]) if range_ else (brut, None)
    pose = (code_pose or "").strip()
    if pose:
        return code_postal_naissance_complet(commune, pose) or pose
    if cp and cp not in brut:
        officiel = code_postal_de_commune(commune)
        if officiel and departement_de_code_postal(officiel) == departement_de_code_postal(cp):
            return officiel
    if cp is None and commune:
        return code_postal_de_commune(commune)
    return cp


_RE_PAYS_EN_LETTRES = re.compile(r"^[^\W\d_]+(?:[\s\-'’][^\W\d_]+)*$")


def lieu_naissance_imprime(commune: str | None, pays: str | None = None) -> str:
    """Le lieu de naissance : « Commune (Pays) »."""
    lieu = (lieu_naissance_canonique(commune) or "").strip()
    if not lieu:
        return ""
    pays = _sans_precision(" ".join(str(pays or "").split()))
    lieu = re.sub(r"\(([^()]*?)\s*\([^()]*\)\s*\)$", lambda m: f"({m.group(1).strip()})", lieu)
    if pays and not lieu.endswith(")"):
        return f"{lieu} ({pays})"
    return lieu


def _sans_precision(texte: str) -> str:
    """« France (Métropole) » -> « France » : la précision finale entre parenthèses part."""
    return re.sub(r"\s*\([^()]*\)\s*$", "", texte).strip()


def lieu_naissance_canonique(lieu: str | None) -> str | None:
    """« Thones, FRANCE » -> « Thones (FRANCE) » ; « Thones (FRANCE) » inchange."""
    if not lieu:
        return None
    brut = " ".join(str(lieu).split())
    if not brut or "," not in brut:
        return brut or None
    tete, _, queue = brut.rpartition(",")
    tete, queue = tete.strip().rstrip(",").strip(), queue.strip()
    if not tete or not _RE_PAYS_EN_LETTRES.fullmatch(queue):
        return brut
    if tete.casefold().endswith(f"({queue})".casefold()):
        return tete
    return f"{tete} ({queue})"


_FORMES_DE_LA_FRANCE = {"FRANCE", "FR", "FRA"}


def _commune_sans_pays(commune: str) -> tuple[str, str | None]:
    """(commune, pays) : le pays ecrit en queue, entre parentheses ou apres une virgule, detache de
    la commune.
    """
    brut = " ".join(commune.split())
    m = (
        re.search(r"\s*\(([^()]+(?:\([^()]*\))?)\)\s*$", brut)
        or re.search(r"\s*,\s*([^,]+)$", brut)
    )
    if not m:
        return brut, None
    candidat = m.group(1).strip()
    if not _RE_PAYS_EN_LETTRES.fullmatch(_sans_precision(candidat)):
        return brut, None
    reste = brut[: m.start()].strip()
    return (reste, candidat) if reste else (brut, None)


def commune_et_pays_naissance(lieu: str | None) -> tuple[str, str | None]:
    """(commune, pays) d'un lieu « Commune (Pays) » ou « Commune, Pays », casse intacte."""
    canonique = lieu_naissance_canonique(lieu)
    if not canonique:
        return "", None
    return _commune_sans_pays(canonique)


def _code_pays_naissance(pays: str | None) -> str | None:
    """Le code de la liste fermée des pays de naissance, ou None."""
    from calculateurs_charlie.texte.pays_naissance import code_pays_naissance

    if not pays:
        return None
    texte = " ".join(str(pays).split())
    return code_pays_naissance(_sans_precision(texte)) or code_pays_naissance(texte)


def pays_de_naissance_connu(pays: str | None) -> bool:
    """`pays` est-il un pays (et non un département, « Sarthe », ou un mot quelconque) ?"""
    return _code_pays_naissance(pays) is not None


def meme_pays_de_naissance(a: str | None, b: str | None) -> bool:
    """« France (Métropole) » et « FRANCE » disent le même pays ; deux inconnus, non."""
    code_a, code_b = _code_pays_naissance(a), _code_pays_naissance(b)
    return code_a is not None and code_a == code_b


def _forme_lieu_naissance(lieu) -> tuple[str, str | None] | None:
    """(commune, pays) sous leur forme de COMPARAISON, ou None si le lieu est vide."""
    if not isinstance(lieu, str):
        return None
    canonique = lieu_naissance_canonique(lieu)
    if not canonique:
        return None
    commune, pays = _commune_sans_pays(canonique)

    def plier(texte: str) -> str:
        return " ".join(re.sub(r"[-'’]", " ", sans_diacritiques_ni_ligatures(texte)).split()).casefold()

    commune = plier(commune)
    if not commune:
        return None
    if pays is not None:
        pays = _sans_precision(pays)
        pays = "france" if sans_diacritiques_ni_ligatures(pays).upper() in _FORMES_DE_LA_FRANCE else plier(pays)
    return commune, pays


def meme_lieu_naissance(a, b) -> bool:
    """« Rouen » et « ROUEN (FRANCE) » disent le meme lieu de naissance."""
    forme_a, forme_b = _forme_lieu_naissance(a), _forme_lieu_naissance(b)
    if forme_a is None or forme_b is None:
        return False
    (commune_a, pays_a), (commune_b, pays_b) = forme_a, forme_b
    if commune_a != commune_b:
        return False
    return pays_a is None or pays_b is None or pays_a == pays_b


def decouper_adresse(adresse: str | None) -> tuple[str | None, str | None, str | None]:
    """Découpe une adresse en clair en (voie, code postal, ville)."""
    if not adresse:
        return None, None, None
    m = _code_postal_pivot(adresse)
    if not m:
        return adresse.strip() or None, None, None
    voie = adresse[: m.start()].strip().strip(",").strip()
    ville = adresse[m.end() :].strip().strip(",").strip()
    if not voie:
        return adresse.strip(), None, None
    return voie, m.group(0), (ville or None)


_RE_PAYS_EN_QUEUE = re.compile(r"[\s,]+(?:france|fr)\s*$", re.IGNORECASE)

_MOTS_DE_LIAISON = frozenset({"de", "du", "des", "d", "la", "le", "les", "a", "au", "aux", "en", "sur"})


def _sans_pays(valeur: str) -> str:
    """La valeur sans le nom du pays en fin de chaine, jamais vidée."""
    propre = valeur.strip().strip(",").strip()
    candidat = _RE_PAYS_EN_QUEUE.sub("", propre).strip().strip(",").strip()
    if not candidat:
        return propre
    dernier = _base_comparaison(candidat).split()[-1:] or [""]
    return propre if dernier[0] in _MOTS_DE_LIAISON else candidat


def _sans_la_ville_en_queue(voie: str, ville_comparable: str) -> str | None:
    """La voie sans la ville collee a son bout, ou None si elle n'y est pas."""
    for n in range(1, len(voie) + 1):
        avant = voie[: len(voie) - n]
        if avant and avant[-1] not in " ,\n\t-":
            continue
        if _base_comparaison(voie[len(voie) - n :]) != ville_comparable:
            continue
        reste = avant.strip().strip(",").strip()
        dernier = _base_comparaison(reste).split()[-1:] or [""]
        if dernier[0] in _MOTS_DE_LIAISON:
            return None
        return reste
    return None


_RE_ARRONDISSEMENT_VILLE_PUIS_NUMERO = re.compile(
    r"\b(Paris|Lyon|Marseille)\b[\s,]*(\d{1,2})\s*(?:er|ère|re|e|ème|eme)?\s*arrondissement\b",
    re.IGNORECASE,
)
_RE_ARRONDISSEMENT_NUMERO_PUIS_VILLE = re.compile(
    r"\b(\d{1,2})\s*(?:er|ère|re|e|ème|eme)?\s*arrondissement\b[\s,]*(?:de\s+|d['’])?(Paris|Lyon|Marseille)\b",
    re.IGNORECASE,
)


def arrondissement_cite(texte: str | None) -> tuple[str, int, str] | None:
    """(ville, numéro, extrait) si `texte` cite un arrondissement de Paris, Lyon ou Marseille, sinon
    None.
    """
    if not texte:
        return None
    for motif, ordre in (
        (_RE_ARRONDISSEMENT_VILLE_PUIS_NUMERO, "ville_numero"),
        (_RE_ARRONDISSEMENT_NUMERO_PUIS_VILLE, "numero_ville"),
    ):
        m = motif.search(texte)
        if m:
            ville, numero = (m.group(1), m.group(2)) if ordre == "ville_numero" else (m.group(2), m.group(1))
            return ville.title(), int(numero), m.group(0)
    return None


def _sans_extrait(texte: str, extrait: str) -> str | None:
    """`texte` sans `extrait`, les virgules et espaces orphelins recollés."""
    nu = re.sub(re.escape(extrait), " ", texte, count=1, flags=re.IGNORECASE)
    nu = re.sub(r"\s*,\s*,\s*", ", ", nu)
    nu = re.sub(r"\s+", " ", nu).strip(" ,")
    return nu or None


def ranger_adresse(
    adresse: str | None, code_postal: str | None, ville: str | None
) -> tuple[str | None, str | None, str | None]:
    """Range la voie, le code postal et la ville à partir de ce que les trois portent."""
    if not code_postal:
        cite = arrondissement_cite(adresse) or (arrondissement_cite(ville) if ville else None)
        if cite is not None:
            ville_citee, numero, extrait = cite
            from calculateurs_charlie.texte.communes import trouver_commune

            trouvee = trouver_commune(f"{ville_citee} {numero}").commune
            if trouvee is not None and trouvee.code_postal:
                code_postal = trouvee.code_postal
                if not ville or ville.strip() == extrait.strip():
                    ville = trouvee.nom
                if adresse and extrait.lower() in adresse.lower():
                    adresse = _sans_extrait(adresse, extrait)

    voie, cp_trouve, ville_trouvee = decouper_adresse(adresse)
    cp = code_postal or cp_trouve
    lieu = ville or ville_trouvee

    if voie is None:
        return None, cp or None, (_sans_pays(lieu) if lieu else None)

    if cp_trouve is None and code_postal and code_postal.strip() in voie:
        pivot = code_postal.strip()
        position = voie.index(pivot)
        avant = voie[:position].strip().strip(",").strip()
        apres = voie[position + len(pivot) :].strip().strip(",").strip()
        if avant:
            voie = avant
            if not ville and apres:
                lieu = apres

    if lieu:
        comparable_lieu = _base_comparaison(lieu)
        if comparable_lieu:
            candidat = _sans_la_ville_en_queue(voie.strip().strip(",").strip(), comparable_lieu)
            if candidat:
                voie = candidat

    voie = _sans_pays(voie)
    return voie or None, (cp.strip() if cp else None), (_sans_pays(lieu) if lieu else None)


def normaliser_nom(nom: str | None) -> str:
    """Forme canonique d'un nom / prenom pour comparaison."""
    return _base_comparaison(nom)


_PARTICULES_SOUDEES = frozenset({
    "le", "la", "les", "de", "da", "du", "des", "d", "l", "di", "del", "della", "dos", "das",
    "do", "st", "ste", "ben", "bin", "van", "von", "der", "den", "ter", "ten", "mac", "mc",
})


def _mots_soudes(nom: str | None) -> set[str]:
    """Les mots d'un nom, chaque particule soudee au mot qui la suit (« SAINT PIERRE » -> « stpierre
    », « DE LA FONTAINE » -> « delafontaine »).
    """
    mots = [_ABREVIATIONS_VOIE.get(m, m) if m in ("saint", "sainte") else m
            for m in normaliser_nom(nom).split() if m not in CIVILITES_CONNECTEURS]
    soudes: list[str] = []
    en_attente = ""
    for mot in mots:
        if mot in _PARTICULES_SOUDEES:
            en_attente += mot
            continue
        soudes.append(en_attente + mot)
        en_attente = ""
    if en_attente:
        soudes.append(en_attente)
    return set(soudes)


def meme_nom(a: str | None, b: str | None) -> bool:
    """Deux ecritures d'un nom designent-elles le meme nom de la meme personne ?"""
    ta, tb = _mots_soudes(a), _mots_soudes(b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    petit = ta if len(ta) <= len(tb) else tb
    grand = tb if petit is ta else ta
    return petit <= grand and any(len(t) >= 3 for t in petit)
_LETTRE_DOUBLEE = re.compile(r"(\w)\1+")


def sans_lettre_doublee(mot: str) -> str:
    """La forme de comparaison d'un mot de nom, lettres doublées réduites."""
    return _LETTRE_DOUBLEE.sub(r"\1", mot)


_NATIONALITES = {
    ("FR", "FRA", "FRANCE", "FRANCAIS", "FRANCAISE"): "Française",
    ("BE", "BEL", "BELGIQUE", "BELGE"): "Belge",
    ("CH", "CHE", "SUISSE"): "Suisse",
    ("DE", "DEU", "ALLEMAGNE", "ALLEMAND", "ALLEMANDE"): "Allemande",
    ("IT", "ITA", "ITALIE", "ITALIEN", "ITALIENNE"): "Italienne",
    ("ES", "ESP", "ESPAGNE", "ESPAGNOL", "ESPAGNOLE"): "Espagnole",
    ("LU", "LUX", "LUXEMBOURG", "LUXEMBOURGEOIS", "LUXEMBOURGEOISE"): "Luxembourgeoise",
    ("MC", "MCO", "MONACO", "MONEGASQUE"): "Monégasque",
    ("AD", "AND", "ANDORRE", "ANDORRAN", "ANDORRANE"): "Andorrane",
    ("GB", "GBR", "UK", "ROYAUME-UNI", "BRITANNIQUE", "ANGLAIS", "ANGLAISE"): "Britannique",
    ("PT", "PRT", "PORTUGAL", "PORTUGAIS", "PORTUGAISE"): "Portugaise",
    ("NL", "NLD", "PAYS-BAS", "NEERLANDAIS", "NEERLANDAISE", "HOLLANDAIS"): "Néerlandaise",
    ("AT", "AUT", "AUTRICHE", "AUTRICHIEN", "AUTRICHIENNE"): "Autrichienne",
    ("IE", "IRL", "IRLANDE", "IRLANDAIS", "IRLANDAISE"): "Irlandaise",
    ("DK", "DNK", "DANEMARK", "DANOIS", "DANOISE"): "Danoise",
    ("SE", "SWE", "SUEDE", "SUEDOIS", "SUEDOISE"): "Suédoise",
    ("FI", "FIN", "FINLANDE", "FINLANDAIS", "FINLANDAISE"): "Finlandaise",
    ("NO", "NOR", "NORVEGE", "NORVEGIEN", "NORVEGIENNE"): "Norvégienne",
    ("IS", "ISL", "ISLANDE", "ISLANDAIS", "ISLANDAISE"): "Islandaise",
    ("PL", "POL", "POLOGNE", "POLONAIS", "POLONAISE"): "Polonaise",
    ("CZ", "CZE", "TCHEQUIE", "TCHEQUE"): "Tchèque",
    ("SK", "SVK", "SLOVAQUIE", "SLOVAQUE"): "Slovaque",
    ("HU", "HUN", "HONGRIE", "HONGROIS", "HONGROISE"): "Hongroise",
    ("RO", "ROU", "ROUMANIE", "ROUMAIN", "ROUMAINE"): "Roumaine",
    ("BG", "BGR", "BULGARIE", "BULGARE"): "Bulgare",
    ("GR", "GRC", "GRECE", "GREC", "GRECQUE"): "Grecque",
    ("HR", "HRV", "CROATIE", "CROATE"): "Croate",
    ("SI", "SVN", "SLOVENIE", "SLOVENE"): "Slovène",
    ("EE", "EST", "ESTONIE", "ESTONIEN", "ESTONIENNE"): "Estonienne",
    ("LV", "LVA", "LETTONIE", "LETTON", "LETTONE"): "Lettone",
    ("LT", "LTU", "LITUANIE", "LITUANIEN", "LITUANIENNE"): "Lituanienne",
    ("MT", "MLT", "MALTE", "MALTAIS", "MALTAISE"): "Maltaise",
    ("CY", "CYP", "CHYPRE", "CHYPRIOTE"): "Chypriote",
    ("US", "USA", "ETATS-UNIS", "AMERICAIN", "AMERICAINE"): "Américaine",
    ("CA", "CAN", "CANADA", "CANADIEN", "CANADIENNE"): "Canadienne",
    ("BR", "BRA", "BRESIL", "BRESILIEN", "BRESILIENNE"): "Brésilienne",
    ("MX", "MEX", "MEXIQUE", "MEXICAIN", "MEXICAINE"): "Mexicaine",
    ("AR", "ARG", "ARGENTINE", "ARGENTIN"): "Argentine",
    ("MA", "MAR", "MAROC", "MAROCAIN", "MAROCAINE"): "Marocaine",
    ("DZ", "DZA", "ALGERIE", "ALGERIEN", "ALGERIENNE"): "Algérienne",
    ("TN", "TUN", "TUNISIE", "TUNISIEN", "TUNISIENNE"): "Tunisienne",
    ("SN", "SEN", "SENEGAL", "SENEGALAIS", "SENEGALAISE"): "Sénégalaise",
    ("CI", "CIV", "COTE D'IVOIRE", "IVOIRIEN", "IVOIRIENNE"): "Ivoirienne",
    ("CM", "CMR", "CAMEROUN", "CAMEROUNAIS", "CAMEROUNAISE"): "Camerounaise",
    ("ML", "MLI", "MALI", "MALIEN", "MALIENNE"): "Malienne",
    ("MG", "MDG", "MADAGASCAR", "MALGACHE"): "Malgache",
    ("MU", "MUS", "MAURICE", "MAURICIEN", "MAURICIENNE"): "Mauricienne",
    ("EG", "EGY", "EGYPTE", "EGYPTIEN", "EGYPTIENNE"): "Égyptienne",
    ("LB", "LBN", "LIBAN", "LIBANAIS", "LIBANAISE"): "Libanaise",
    ("IL", "ISR", "ISRAEL", "ISRAELIEN", "ISRAELIENNE"): "Israélienne",
    ("TR", "TUR", "TURQUIE", "TURC", "TURQUE"): "Turque",
    ("ZA", "ZAF", "AFRIQUE DU SUD", "SUD-AFRICAIN", "SUD-AFRICAINE"): "Sud-africaine",
    ("RU", "RUS", "RUSSIE", "RUSSE"): "Russe",
    ("UA", "UKR", "UKRAINE", "UKRAINIEN", "UKRAINIENNE"): "Ukrainienne",
    ("RS", "SRB", "SERBIE", "SERBE"): "Serbe",
    ("CN", "CHN", "CHINE", "CHINOIS", "CHINOISE"): "Chinoise",
    ("JP", "JPN", "JAPON", "JAPONAIS", "JAPONAISE"): "Japonaise",
    ("KR", "KOR", "COREE DU SUD", "COREEN", "COREENNE"): "Coréenne",
    ("IN", "IND", "INDE", "INDIEN", "INDIENNE"): "Indienne",
    ("VN", "VNM", "VIETNAM", "VIETNAMIEN", "VIETNAMIENNE"): "Vietnamienne",
    ("TH", "THA", "THAILANDE", "THAILANDAIS", "THAILANDAISE"): "Thaïlandaise",
    ("AU", "AUS", "AUSTRALIE", "AUSTRALIEN", "AUSTRALIENNE"): "Australienne",
    ("NZ", "NZL", "NOUVELLE-ZELANDE", "NEO-ZELANDAIS", "NEO-ZELANDAISE"): "Néo-zélandaise",
}

_NATIONALITES_EN_ANGLAIS = {
    "Française": ("FRENCH",),
    "Belge": ("BELGIAN", "BELGIUM"),
    "Suisse": ("SWISS", "SWITZERLAND"),
    "Allemande": ("GERMAN", "GERMANY"),
    "Italienne": ("ITALIAN", "ITALY"),
    "Espagnole": ("SPANISH", "SPAIN"),
    "Luxembourgeoise": ("LUXEMBOURGISH", "LUXEMBOURGER"),
    "Monégasque": ("MONACAN",),
    "Andorrane": ("ANDORRAN",),
    "Britannique": ("BRITISH", "ENGLISH", "UNITED KINGDOM", "GREAT BRITAIN", "ENGLAND"),
    "Portugaise": ("PORTUGUESE",),
    "Néerlandaise": ("DUTCH", "NETHERLANDS"),
    "Autrichienne": ("AUSTRIAN", "AUSTRIA"),
    "Irlandaise": ("IRISH", "IRELAND"),
    "Danoise": ("DANISH", "DENMARK"),
    "Suédoise": ("SWEDISH", "SWEDEN"),
    "Finlandaise": ("FINNISH", "FINLAND"),
    "Norvégienne": ("NORWEGIAN", "NORWAY"),
    "Islandaise": ("ICELANDIC", "ICELAND"),
    "Polonaise": ("POLISH", "POLAND"),
    "Tchèque": ("CZECH", "CZECHIA", "CZECH REPUBLIC"),
    "Slovaque": ("SLOVAK", "SLOVAKIA"),
    "Hongroise": ("HUNGARIAN", "HUNGARY"),
    "Roumaine": ("ROMANIAN", "ROMANIA"),
    "Bulgare": ("BULGARIAN", "BULGARIA"),
    "Grecque": ("GREEK", "GREECE"),
    "Croate": ("CROATIAN", "CROATIA"),
    "Slovène": ("SLOVENIAN", "SLOVENIA"),
    "Estonienne": ("ESTONIAN", "ESTONIA"),
    "Lettone": ("LATVIAN", "LATVIA"),
    "Lituanienne": ("LITHUANIAN", "LITHUANIA"),
    "Maltaise": ("MALTESE",),
    "Chypriote": ("CYPRIOT", "CYPRUS"),
    "Américaine": ("AMERICAN", "UNITED STATES", "UNITED STATES OF AMERICA"),
    "Canadienne": ("CANADIAN",),
    "Brésilienne": ("BRAZILIAN", "BRAZIL"),
    "Mexicaine": ("MEXICAN", "MEXICO"),
    "Argentine": ("ARGENTINIAN", "ARGENTINEAN"),
    "Marocaine": ("MOROCCAN", "MOROCCO"),
    "Algérienne": ("ALGERIAN", "ALGERIA"),
    "Tunisienne": ("TUNISIAN", "TUNISIA"),
    "Sénégalaise": ("SENEGALESE",),
    "Ivoirienne": ("IVORIAN", "IVORY COAST"),
    "Camerounaise": ("CAMEROONIAN", "CAMEROON"),
    "Malienne": ("MALIAN",),
    "Malgache": ("MALAGASY",),
    "Mauricienne": ("MAURITIAN", "MAURITIUS"),
    "Égyptienne": ("EGYPTIAN", "EGYPT"),
    "Libanaise": ("LEBANESE", "LEBANON"),
    "Israélienne": ("ISRAELI",),
    "Turque": ("TURKISH", "TURKEY", "TURKIYE"),
    "Sud-africaine": ("SOUTH AFRICAN", "SOUTH AFRICA"),
    "Russe": ("RUSSIAN", "RUSSIA"),
    "Ukrainienne": ("UKRAINIAN",),
    "Serbe": ("SERBIAN", "SERBIA"),
    "Chinoise": ("CHINESE", "CHINA"),
    "Japonaise": ("JAPANESE", "JAPAN"),
    "Coréenne": ("KOREAN", "SOUTH KOREA"),
    "Indienne": ("INDIAN", "INDIA"),
    "Vietnamienne": ("VIETNAMESE",),
    "Thaïlandaise": ("THAI", "THAILAND"),
    "Australienne": ("AUSTRALIAN",),
    "Néo-zélandaise": ("NEW ZEALANDER", "NEW ZEALAND"),
}


def _cle_de_nationalite(forme: str) -> str:
    """Majuscules sans accents, ponctuation en espace : « États-Unis », « ETATS UNIS » et « Côte
    d'Ivoire » trouvent leur ligne quelle que soit la graphie.
    """
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", sans_diacritiques_ni_ligatures(forme).upper()).split())


_NATIONALITES_DANS_LEUR_LANGUE = {
    "Allemande": ("DEUTSCH", "DEUTSCHE", "DEUTSCHER", "DEUTSCHLAND", "BUNDESREPUBLIK DEUTSCHLAND"),
    "Britannique": ("BRITISH CITIZEN", "UNITED KINGDOM OF GREAT BRITAIN AND NORTHERN IRELAND"),
    "Italienne": ("ITALIANA", "ITALIANO", "ITALIA", "REPUBBLICA ITALIANA"),
    "Espagnole": ("ESPANOLA", "ESPANOL", "ESPANA", "REINO DE ESPANA"),
    "Belge": ("BELG", "BELGISCH", "BELGISCHE", "BELGIE", "BELGIEN", "ROYAUME DE BELGIQUE"),
    "Suisse": ("SCHWEIZ", "SCHWEIZER", "SCHWEIZERIN", "SCHWEIZERISCH", "SVIZZERA", "SVIZZERO", "SVIZRA"),
    "Portugaise": ("PORTUGUESA", "PORTUGUES", "REPUBLICA PORTUGUESA"),
    "Néerlandaise": ("NEDERLANDSE", "NEDERLANDER", "NEDERLAND", "KONINKRIJK DER NEDERLANDEN"),
    "Autrichienne": ("OSTERREICH", "OSTERREICHISCH", "OESTERREICH", "REPUBLIK OSTERREICH"),
    "Luxembourgeoise": ("LETZEBUERGESCH", "LUXEMBURGISCH"),
    "Irlandaise": ("EIREANNACH", "EIRE"),
    "Danoise": ("DANSK", "DANMARK"),
    "Suédoise": ("SVENSK", "SVERIGE"),
    "Finlandaise": ("SUOMI", "SUOMEN", "SUOMALAINEN"),
    "Norvégienne": ("NORSK", "NORGE"),
    "Polonaise": ("POLSKIE", "POLSKA", "RZECZPOSPOLITA POLSKA"),
    "Tchèque": ("CESKA REPUBLIKA", "CESKE", "CESKA"),
    "Roumaine": ("ROMANA", "ROMANESC"),
    "Grecque": ("HELLENIC", "ELLINIKI"),
    "Hongroise": ("MAGYAR",),
    "Croate": ("HRVATSKO", "HRVATSKA"),
    "Brésilienne": ("BRASILEIRA", "BRASILEIRO", "BRASIL"),
    "Turque": ("TURKIYE CUMHURIYETI",),
    "Russe": ("RUSSIAN FEDERATION",),
    "Marocaine": ("ROYAUME DU MAROC",),
    "Algérienne": ("ALGERIE",),
    "Tunisienne": ("TUNISIE",),
}

_NATIONALITE_PAR_FORME = {
    forme: libelle for formes, libelle in _NATIONALITES.items() for forme in formes
}
_NATIONALITE_PAR_CLE = {
    **{_cle_de_nationalite(forme): libelle for forme, libelle in _NATIONALITE_PAR_FORME.items()},
    **{
        _cle_de_nationalite(forme): libelle
        for libelle, formes in _NATIONALITES_EN_ANGLAIS.items() for forme in formes
    },
    **{
        _cle_de_nationalite(forme): libelle
        for libelle, formes in _NATIONALITES_DANS_LEUR_LANGUE.items() for forme in formes
    },
}


CODES_DE_NATIONALITE = frozenset(forme for forme in _NATIONALITE_PAR_FORME if len(forme) <= 3)


def nationalite_en_toutes_lettres(valeur: str | None) -> str | None:
    """« FRA », « FR », « FRANCE », « français » -> « Française »."""
    if not valeur:
        return valeur
    brut = " ".join(str(valeur).split())
    if not brut:
        return None
    return nationalite_connue(brut) or brut


def nationalite_connue(valeur) -> str | None:
    """Le libellé de nationalité que la valeur désigne, ou None."""
    if not valeur or not isinstance(valeur, str):
        return None
    brut = " ".join(valeur.split())
    return _NATIONALITE_PAR_FORME.get(sans_diacritiques_ni_ligatures(brut).upper()) or _NATIONALITE_PAR_CLE.get(
        _cle_de_nationalite(brut)
    )


_MOTS_DE_LIBELLE_PIECE = frozenset({
    "date", "naiss", "naissance", "birth", "sexe", "sex", "nom", "surname", "name",
    "names", "prenom", "prenoms", "given", "lieu", "place", "document", "expir",
    "expiration", "expiry", "taille", "height", "nationalite", "nationality",
    "delivrance", "issue", "adresse", "address", "signature",
    "data", "nascimento", "fecha", "nacimiento", "nascita", "sexo", "sesso", "apelido",
    "apelidos", "apellidos", "cognome", "validade", "caducidad", "scadenza", "nacionalidade",
    "nacionalidad", "cittadinanza",
})


def nationalite_plausible(valeur: str | None) -> str | None:
    """La valeur si elle a la FORME d'une nationalite, None sinon."""
    if valeur is None:
        return None
    brut = " ".join(str(valeur).split())
    if not brut or not re.fullmatch(r"[A-Za-zÀ-ÿ' ,/-]{2,40}", brut):
        return None
    mots = [m for m in re.split(r"[^a-z]+", sans_diacritiques_ni_ligatures(brut).lower()) if m]
    if not mots or len(mots) > 4 or any(m in _MOTS_DE_LIBELLE_PIECE for m in mots):
        return None
    return brut


_RE_ARRONDISSEMENT = re.compile(
    r"^(PARIS|LYON|MARSEILLE)\s+(\d{1,2})\s*(?:E|EME|ER|ERE)?$"
)


def _cle_commune(valeur: str) -> str:
    from calculateurs_charlie.texte.communes import cle_de_lieu

    return cle_de_lieu(valeur)


def code_postal_de_commune(commune: str | None) -> str | None:
    """« Sallanches » -> « 74700 »."""
    if not commune:
        return None
    commune, pays = _commune_sans_pays(str(commune))
    if pays and sans_diacritiques_ni_ligatures(pays).upper() not in _FORMES_DE_LA_FRANCE:
        return None
    from calculateurs_charlie.texte.communes import AMBIGUE, code_postal, lieu_de_naissance

    if not _cle_commune(commune):
        return None
    if lieu_de_naissance(commune).raison == AMBIGUE:
        return None
    return code_postal(commune)


_TELEPHONE_PREFIXE_SPECIAL = ("08",)


def telephone_de_particulier(valeur: str | None) -> str | None:
    """Le numéro s'il peut être celui d'un particulier, sinon None."""
    if not valeur:
        return None
    brut = str(valeur).strip()
    if re.search(r"[^\W\d_]", brut):
        m = re.search(r"\+?\(?\d[\d\s().\-]{5,}\d", brut)
        if not m:
            return None
        brut = m.group(0).strip()
    chiffres = re.sub(r"[^\d+]", "", brut)
    if not chiffres:
        return None
    if chiffres.startswith("00") and not chiffres.startswith("0033") and len(chiffres) > 10:
        chiffres = "+" + chiffres[2:]
    national = chiffres
    if national.startswith("+33"):
        reste = national[3:]
    elif national.startswith("0033"):
        reste = national[4:]
    else:
        reste = None
    if reste is not None:
        if reste.startswith("0") and len(reste) == 10:
            reste = reste[1:]
            brut = "+33" + reste
        national = "0" + reste
    if national.startswith("+"):
        return brut if 8 <= len(national) - 1 <= 15 else None
    if not national.startswith("0") or len(national) != 10:
        return None
    if national[:2] in _TELEPHONE_PREFIXE_SPECIAL or national.startswith("00"):
        return None
    return brut


_RE_EMAIL_LU = re.compile(r"[A-Za-z0-9._%+'\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
BOITES_DE_SERVICE = frozenset({
    "serviceclient", "serviceclients", "serviceclientele", "servicesclients", "clientele",
    "relationclient", "relationclientele", "relationclients", "noreply", "donotreply",
    "nepasrepondre", "nerepondpas", "contact", "contacts", "info", "infos", "information",
    "informations", "support", "assistance", "sav", "abonnement", "abonnements", "abonnes",
    "facturation", "facture", "factures", "service", "accueil", "courrier", "reclamation",
    "reclamations", "mediation", "mediateur", "notification", "notifications",
    "newsletter", "commercial", "gestion", "admin", "administratif", "comptabilite",
    "compta", "secretariat", "recouvrement", "depannage", "urgence", "hello", "bonjour",
    "webmaster", "postmaster", "mailer", "mailerdaemon", "espaceclient", "monespace",
    "satisfaction", "enquete", "enquetes",
})

def email_lu(valeur) -> str | None:
    """L'adresse mail si elle en a la forme, rangee (sans espace, sans « mailto: », sans ponctuation
    de fin), sinon None.
    """
    if not isinstance(valeur, str):
        return None
    texte = re.sub(r"\s+", "", valeur).strip("<>()[].,;:'\"")
    texte = re.sub(r"^mailto:", "", texte, flags=re.IGNORECASE)
    return texte if _RE_EMAIL_LU.fullmatch(texte) else None


def email_de_service(valeur) -> bool:
    """« serviceclient@edf.fr », « no-reply@... », « contact@... » : la boite d'un role."""
    propre = email_lu(valeur)
    if not propre:
        return False
    boite = re.sub(r"[._\-+]", "", propre.split("@", 1)[0].lower())
    boite = re.sub(r"\d+$", "", boite)
    return boite in BOITES_DE_SERVICE


def email_du_client(valeur) -> str | None:
    """L'adresse électronique si elle peut être celle d'un particulier, sinon None."""
    propre = email_lu(valeur)
    return None if propre is None or email_de_service(propre) else propre


_RE_ADRESSE_D_ENTREPRISE = re.compile(
    r"\b(?:cedex|tsa\s*\d{3,6}|cs\s*\d{3,6}|sip|dgfip|service\s+des\s+imp[oô]ts|"
    r"centre\s+des\s+finances\s+publiques|tr[ée]sorerie)\b",
    re.IGNORECASE,
)


def adresse_d_entreprise(valeur) -> bool:
    """L'adresse est-elle celle d'un service (CEDEX, TSA) ?"""
    return isinstance(valeur, str) and bool(_RE_ADRESSE_D_ENTREPRISE.search(valeur))


_FORMULE_DEVANT_L_ADRESSE = re.compile(
    r"\b(?:demeurant|domicili[ée]{1,2}e?s?|r[ée]sidant|habitant|situ[ée]{1,2}e?s?|sise?|logeant)"
    r"\s+(?:(?:au|aux|a|à|le)\s+)?(?=\d{1,4}\b)",
    re.IGNORECASE,
)
_FIN_DE_LA_VILLE = re.compile(
    r"(\b\d{5}\s+[^\d,.;:\n]+?)(?=\s*(?:[,.;:\n]|\s(?:atteste|certifie|d[ée]clare|depuis|pour)\b|$))",
    re.IGNORECASE,
)


def adresse_sans_sa_phrase(valeur: str | None) -> str | None:
    """L'adresse sans la formule qui l'annonce (« situé au », « demeurant »)."""
    if not isinstance(valeur, str):
        return valeur
    formule = _FORMULE_DEVANT_L_ADRESSE.search(valeur)
    if formule is None:
        return valeur
    reste = valeur[formule.end():]
    ville = _FIN_DE_LA_VILLE.search(reste)
    reste = reste[: ville.end()] if ville else reste
    return reste.strip().rstrip(" .;,:") or valeur


def adresse_de_domicile(valeur: str | None) -> str | None:
    """L'adresse d'un domicile, sinon None."""
    valeur = adresse_sans_sa_phrase(valeur)
    return None if adresse_d_entreprise(valeur) else valeur
