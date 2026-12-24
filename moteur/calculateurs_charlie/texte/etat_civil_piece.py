"""Nettoie une case d'état civil lue sur une pièce d'identité."""

from __future__ import annotations

import re
from datetime import date

from calculateurs_charlie.texte.util_texte_nombres import sans_diacritiques_ni_ligatures

_LIBELLES_EN_PLUSIEURS_MOTS: tuple[tuple[str, ...], ...] = tuple(
    tuple(libelle.split())
    for libelle in (
        "nom d'usage", "nom d usage", "nom de naissance", "nom de famille",
        "alternate name", "given names", "given name",
        "date de naissance", "date de naiss", "date of birth", "ne le", "nee le",
        "lieu de naissance", "place of birth",
        "no du document", "no document", "numero du document", "n du document",
        "document no", "document number",
        "no du passeport", "passport no", "no du titre", "numero du titre",
        "date d'expiration", "date d'expir", "date d expiration", "date d expir",
        "expiry date", "date of expiry", "date de fin de validite",
        "date de delivrance", "date of issue",
        "signature du titulaire", "holder's signature",
    )
)
_PLUS_LONG_LIBELLE = max(len(libelle) for libelle in _LIBELLES_EN_PLUSIEURS_MOTS)

_LIBELLES_EN_UN_MOT = frozenset({
    "sexe", "sex", "surname", "prenom", "prenoms", "nationalite", "nationality", "height",
})
_LIBELLES_SEULEMENT_ACCOMPAGNES = frozenset({"taille", "signature"})
_LIBELLES_DE_NOM = frozenset({"nom", "noms"})

_LETTRES_DE_SEXE = frozenset({"m", "f"})
_RE_LETTRE = re.compile(r"[^\W\d_]")
_RE_CHIFFRE = re.compile(r"\d")


def _cle(mot: str) -> str:
    """Forme de comparaison d'un mot : « Prénom(s) : » -> « prenom », « N° » -> « no »."""
    nu = sans_diacritiques_ni_ligatures(mot.replace("’", "'").replace("°", "o").replace("º", "o")).lower()
    nu = nu.replace("(s)", "").replace("(e)", "")
    return nu.strip(" \t:;.,/|*-_()")


def _marquer_les_libelles(mots: list[str], *, de_nom: bool) -> list[bool]:
    """Pour chaque mot : est-il un morceau de libelle, une barre ou un chiffre ?"""
    cles = [_cle(mot) for mot in mots]
    retire = [False] * len(mots)
    for i in range(len(mots)):
        for longueur in range(min(_PLUS_LONG_LIBELLE, len(mots) - i), 1, -1):
            if tuple(cles[i:i + longueur]) in _LIBELLES_EN_PLUSIEURS_MOTS:
                for k in range(i, i + longueur):
                    retire[k] = True
                break
    seuls = _LIBELLES_EN_UN_MOT | (_LIBELLES_DE_NOM if de_nom else frozenset())
    for i, (mot, cle) in enumerate(zip(mots, cles)):
        if cle in seuls:
            retire[i] = True
        elif not cle and not _RE_LETTRE.search(mot):
            retire[i] = True
        elif de_nom and _RE_CHIFFRE.search(mot):
            retire[i] = True
    for i, cle in enumerate(cles):
        if cle in _LIBELLES_SEULEMENT_ACCOMPAGNES and not retire[i]:
            voisins = [k for k in (i - 1, i + 1) if 0 <= k < len(mots)]
            if any(retire[k] or _RE_CHIFFRE.search(mots[k]) for k in voisins):
                retire[i] = True
    return retire


def _sans_libelle(segment: str, *, de_nom: bool) -> str:
    mots = segment.split()
    retire = _marquer_les_libelles(mots, de_nom=de_nom)
    gardes = [mot for mot, tombe in zip(mots, retire) if not tombe]
    return " ".join(gardes).strip(" \t:;/|*")


def _meme_texte(a: str | None, b: str | None) -> bool:
    def forme(v: str | None) -> str:
        return re.sub(r"\s*,\s*", ", ", " ".join((v or "").split())).strip(" ,")

    return forme(a) == forme(b)


def nom_sans_libelle(valeur: str | None) -> tuple[str | None, bool]:
    """(valeur nettoyee, quelque chose a-t-il ete retire ?)."""
    if valeur is None:
        return None, False
    brut = " ".join(str(valeur).split())
    if not brut:
        return None, False
    dates = [m for m in (motif.search(brut) for motif, _ in _DATES_ECRITES[:2]) if m]
    if dates:
        brut_entier, brut = brut, brut[:min(m.start() for m in dates)].strip()
        if not brut:
            return None, True
    else:
        brut_entier = brut
    segments = [_sans_libelle(s, de_nom=True) for s in brut.split(",")]
    segments = [s for s in segments if s]
    if segments:
        tete = segments[0].split()
        if len(tete) > 1 and _cle(tete[0]) in _LETTRES_DE_SEXE and len(tete[0].strip(".")) == 1:
            segments[0] = " ".join(tete[1:])
        queue = segments[-1].split()
        if len(queue) > 1 and _cle(queue[-1]) in _LETTRES_DE_SEXE and len(queue[-1].strip(".")) == 1:
            segments[-1] = " ".join(queue[:-1])
        elif len(segments) > 1 and len(queue) == 1 and _cle(queue[0]) in _LETTRES_DE_SEXE \
                and len(queue[0].strip(".")) == 1:
            segments.pop()
    propre = ", ".join(s for s in segments if s)
    if not _RE_LETTRE.search(propre) or len(re.sub(r"[\W\d_]", "", propre)) < 2:
        return None, True
    return propre, not _meme_texte(propre, brut_entier)


_DATES_ECRITES = (
    (re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)"), ("a", "m", "j")),
    (re.compile(r"(?<!\d)(\d{1,2})[\s./-](\d{1,2})[\s./-](\d{4})(?!\d)"), ("j", "m", "a")),
    (re.compile(r"(?<!\d)(\d{2})(\d{2})(\d{4})(?!\d)"), ("j", "m", "a")),
    (re.compile(r"(?<!\d)(\d{2})[\s./-](\d{2})[\s./-](\d{2})(?!\d)"), ("j", "m", "aa")),
    (re.compile(r"(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)"), ("j", "m", "aa")),
)

_MOIS_EN_LETTRES = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}
_RE_DATE_EN_LETTRES = re.compile(
    r"(?<!\d)(\d{1,2})(?:er)?\s+([A-Za-zÀ-ÿ]+)\.?\s+(\d{4})(?!\d)", re.IGNORECASE,
)

_RE_LIAISON_EN_TETE = re.compile(
    r"^(?:n[ée]e?(?:\s*\(e\))?\s+(?:le\s+)?)?(?:à|À)\s+(?=\S)", re.IGNORECASE,
)
_RE_LIAISON_EN_TETE_APRES_DATE = re.compile(r"^(?:a|le)\s+(?=\S)", re.IGNORECASE)
_RE_LIAISON_EN_QUEUE_APRES_DATE = re.compile(r"[\s,]+(?:le|a|à|du|en date du)$", re.IGNORECASE)


def _sans_liaison(texte: str, *, apres_une_date: bool) -> str:
    """Le lieu sans « à » ou « né à » en tête, ni « , le » en queue."""
    nu = texte.strip(" \t:;/|*,.-")
    nu = _RE_LIAISON_EN_TETE.sub("", nu)
    if apres_une_date:
        nu = _RE_LIAISON_EN_TETE_APRES_DATE.sub("", nu)
        nu = _RE_LIAISON_EN_QUEUE_APRES_DATE.sub("", nu)
    return nu.strip(" \t:;/|*,.-")


def _date_ecrite(texte: str) -> tuple[int, int, str | None] | None:
    """La premiere date ecrite dans `texte` : (debut, fin, date ISO ou None)."""
    trouvees: list[tuple[int, int, str | None]] = []
    for motif, ordre in _DATES_ECRITES:
        for m in motif.finditer(texte):
            parts = dict(zip(ordre, m.groups()))
            jour, mois = int(parts["j"]), int(parts["m"])
            if not (1 <= jour <= 31 and 1 <= mois <= 12):
                continue
            iso = None
            if "a" in parts:
                try:
                    iso = date(int(parts["a"]), mois, jour).isoformat()
                except ValueError:
                    continue
                if not 1850 <= int(parts["a"]) <= 2100:
                    continue
            trouvees.append((m.start(), m.end(), iso))
    for m in _RE_DATE_EN_LETTRES.finditer(texte):
        mois = _MOIS_EN_LETTRES.get(sans_diacritiques_ni_ligatures(m.group(2)).lower())
        if mois is None or not 1850 <= int(m.group(3)) <= 2100:
            continue
        try:
            iso = date(int(m.group(3)), mois, int(m.group(1))).isoformat()
        except ValueError:
            continue
        trouvees.append((m.start(), m.end(), iso))
    if not trouvees:
        return None
    return min(trouvees, key=lambda t: (t[0], -(t[1] - t[0])))


def _voisin_de_la_date(texte: str, codes_de_nationalite: frozenset[str]) -> bool:
    """Ce qui PRECEDE la date dans un lieu n'est-il que la case d'a cote ?"""
    mots = texte.split()
    return all(
        (_cle(mot) in _LETTRES_DE_SEXE and len(mot.strip(".")) == 1)
        or sans_diacritiques_ni_ligatures(mot).upper().strip(".,") in codes_de_nationalite
        for mot in mots
    )


def lieu_sans_date(
    valeur: str | None, codes_de_nationalite: frozenset[str] = frozenset(),
) -> tuple[str | None, str | None, bool]:
    """(lieu nettoye, date lue dans le lieu, quelque chose a-t-il ete retire ?)."""
    if valeur is None:
        return None, None, False
    brut = " ".join(str(valeur).split())
    if not brut:
        return None, None, False
    iso = None
    reste = brut
    trouvee = _date_ecrite(brut)
    if trouvee is not None:
        debut, fin, iso = trouvee
        avant = _sans_liaison(_sans_libelle(brut[:debut], de_nom=False), apres_une_date=True)
        apres = _sans_libelle(brut[fin:], de_nom=False)
        while (suivante := _date_ecrite(apres)) is not None:
            apres = _sans_libelle(apres[:suivante[0]] + " " + apres[suivante[1]:], de_nom=False)
        apres = _sans_liaison(apres, apres_une_date=True)
        if apres and avant and not _voisin_de_la_date(avant, codes_de_nationalite):
            return None, iso, True
        reste = apres or avant
        if not apres and avant and _voisin_de_la_date(avant, codes_de_nationalite):
            reste = ""
    else:
        reste = _sans_libelle(brut, de_nom=False)
    reste = _sans_liaison(reste, apres_une_date=False)
    if not _RE_LETTRE.search(reste):
        return None, iso, True
    return reste, iso, reste != brut


_PARTICULES_DE_LIEU = frozenset({
    "de", "du", "des", "d", "la", "le", "les", "l", "sur", "sous", "en", "et", "au", "aux",
    "a", "lès", "lez",
})
_RE_MORCEAUX_DE_LIEU = re.compile(r"([\s\-'’])")
_RE_LIEU_ET_PARENTHESE = re.compile(r"^(?P<commune>.*?)\s*\((?P<pays>[^()]*)\)\s*$")
_FORMES_DE_LA_FRANCE = frozenset({"FRANCE", "FR", "FRA"})


def _en_capitales(texte: str) -> bool:
    lettres = [c for c in texte if c.isalpha()]
    return bool(lettres) and all(c.isupper() for c in lettres)


_MOTS_EN_CAPITALES_DE_LIEU = frozenset({"cedex"})
_MOTS_EN_MINUSCULES_DE_LIEU = frozenset({"arrondissement"})
_RE_ORDINAL = re.compile(r"^(?:(?P<premier>1)(?P<genre>er|ere|ère|re)|(?P<rang>\d+)(?:e|eme|ème|ieme|ième))$")


def _ordinal(bas: str) -> str | None:
    m = _RE_ORDINAL.match(bas)
    if not m:
        return None
    if m.group("premier"):
        return "1er" if m.group("genre") == "er" else "1re"
    return f"{m.group('rang')}e"


def _casse_normale(texte: str) -> str:
    """« SAINT-JEAN-DE-LUZ » -> « Saint-Jean-de-Luz », « L'ISLE-ADAM » -> « L'Isle-Adam », « PARIS
    CEDEX 16 » -> « Paris CEDEX 16 », « LYON 3EME » -> « Lyon 3e ».
    """
    morceaux = _RE_MORCEAUX_DE_LIEU.split(texte)
    rendu: list[str] = []
    premier = True
    for morceau in morceaux:
        if not morceau or _RE_MORCEAUX_DE_LIEU.fullmatch(morceau):
            rendu.append(morceau)
            continue
        bas = morceau.lower()
        if bas in _MOTS_EN_CAPITALES_DE_LIEU:
            rendu.append(morceau.upper())
        elif (ordinal := _ordinal(bas)) is not None:
            rendu.append(ordinal)
        elif not premier and bas in _MOTS_EN_MINUSCULES_DE_LIEU:
            rendu.append(bas)
        elif premier:
            rendu.append(bas[:1].upper() + bas[1:])
        elif bas in _PARTICULES_DE_LIEU:
            rendu.append(bas)
        else:
            rendu.append(bas[:1].upper() + bas[1:])
        premier = False
    return "".join(rendu)


_TYPES_DE_VOIE_ABREGES = {
    "av": "avenue", "ave": "avenue", "avn": "avenue", "bd": "boulevard", "bld": "boulevard",
    "blvd": "boulevard", "boul": "boulevard", "r": "rue", "pl": "place", "imp": "impasse",
    "che": "chemin", "chem": "chemin", "ch": "chemin", "all": "allée", "rte": "route",
    "fg": "faubourg", "fbg": "faubourg", "sq": "square", "crs": "cours", "qu": "quai",
    "pass": "passage", "res": "résidence", "lot": "lotissement", "ham": "hameau",
    "prom": "promenade", "sen": "sentier",
}
_TYPES_DE_VOIE = frozenset({
    "rue", "avenue", "boulevard", "place", "impasse", "chemin", "allee", "route", "faubourg",
    "square", "cours", "quai", "passage", "residence", "lotissement", "hameau", "promenade",
    "sentier", "voie", "villa", "cite", "esplanade", "parvis", "sente", "venelle", "traverse",
    "montee", "mail", "ruelle", "clos", "rond-point",
})
_SIGLES_POSTAUX = frozenset({"bp", "cs", "tsa", "zi", "za", "zac", "zae", "cedex"})
_SAINTS = {"st": "Saint", "ste": "Sainte"}
_INDICES_DE_NUMERO = frozenset({"bis", "ter", "quater", "quinquies"})


def voie_en_casse_normale(voie: str | None) -> str | None:
    """Une voie en casse normale."""
    if not voie or not _en_capitales(voie):
        return voie
    mots = " ".join(str(voie).split()).split(" ")
    rendu: list[str] = []
    type_vu = False
    for i, mot in enumerate(mots):
        nu = mot.rstrip(".,;")
        fin = mot[len(nu):].replace(".", "")
        cle = sans_diacritiques_ni_ligatures(nu).lower()
        if not cle or _RE_CHIFFRE.search(cle):
            rendu.append(mot.lower() if _RE_CHIFFRE.search(cle) and re.fullmatch(r"\d+[a-z]?", cle) else mot)
            continue
        en_tete = not type_vu and all(_RE_CHIFFRE.search(m) or m.lower() in _INDICES_DE_NUMERO for m in mots[:i])
        if cle in _INDICES_DE_NUMERO and not type_vu:
            rendu.append(cle + fin)
            continue
        if en_tete and (cle in _TYPES_DE_VOIE_ABREGES or cle in _TYPES_DE_VOIE):
            type_vu = True
            plein = _TYPES_DE_VOIE_ABREGES.get(cle, nu.lower())
            rendu.append(plein[:1].upper() + plein[1:] + fin)
            continue
        if cle in _SIGLES_POSTAUX:
            rendu.append(nu.upper() + fin)
            continue
        if cle in _SAINTS:
            rendu.append(_SAINTS[cle] + fin)
            continue
        if i > 0 and cle in _PARTICULES_DE_LIEU:
            rendu.append(nu.lower() + fin)
            continue
        forme = _casse_normale(nu)
        elision = re.match(r"^([^\-'’]+)([\-'’])(.*)$", forme)
        if i > 0 and elision and sans_diacritiques_ni_ligatures(elision.group(1)).lower() in _PARTICULES_DE_LIEU:
            forme = elision.group(1).lower() + elision.group(2) + elision.group(3)
        rendu.append(forme + fin)
    texte = " ".join(rendu)
    return texte[:1].upper() + texte[1:] if texte[:1].isalpha() else texte


def lieu_en_casse_normale(lieu: str | None) -> str | None:
    """« LYON (FRANCE) » -> « Lyon (France) » ; « Thones (FRANCE) » -> « Thones (France) »."""
    if not lieu:
        return None
    brut = " ".join(str(lieu).split())
    if not brut:
        return None
    m = _RE_LIEU_ET_PARENTHESE.match(brut)
    commune, pays = (m.group("commune"), m.group("pays").strip()) if m else (brut, None)
    if _en_capitales(commune):
        commune = _casse_normale(commune)
    elif _en_minuscules(commune):
        etrangere = pays is not None and not _RE_CHIFFRE.search(pays) and (
            sans_diacritiques_ni_ligatures(pays).upper() not in _FORMES_DE_LA_FRANCE
        )
        commune = _casse_normale(commune.upper()) if etrangere else _commune_en_minuscules_au_propre(commune)
    if pays is None:
        return commune
    if not _RE_CHIFFRE.search(pays):
        if sans_diacritiques_ni_ligatures(pays).upper() in _FORMES_DE_LA_FRANCE:
            pays = "France"
        elif (_en_capitales(pays) or _en_minuscules(pays)) and len(pays) > 3:
            pays = _casse_normale(pays.upper())
    return f"{commune} ({pays})" if commune else f"({pays})"


def _en_minuscules(texte: str) -> bool:
    lettres = [c for c in texte if c.isalpha()]
    return bool(lettres) and all(c.islower() for c in lettres)


def _commune_en_minuscules_au_propre(commune: str) -> str:
    """Une commune écrite en minuscules, au propre."""
    from calculateurs_charlie.texte.communes import nom_de_lieu_au_propre

    return nom_de_lieu_au_propre(commune) or commune


def lieu_sans_minuscule_en_tete(lieu: str | None) -> str | None:
    """Le lieu tel quel, sauf une commune écrite tout en minuscules, qui se met au propre
    (`lieu_en_casse_normale`).
    """
    if not lieu:
        return lieu
    m = _RE_LIEU_ET_PARENTHESE.match(" ".join(str(lieu).split()))
    commune = m.group("commune") if m else str(lieu)
    return lieu_en_casse_normale(lieu) if _en_minuscules(commune) else lieu


def lieu_avec_la_france(lieu: str | None, *, piece_francaise: bool) -> str | None:
    """« Lyon » -> « Lyon (France) », sur une piece FRANCAISE et pour une commune connue."""
    if not lieu:
        return lieu
    brut = " ".join(str(lieu).split())
    if not piece_francaise or not brut or re.search(r"[(),]", brut):
        return brut or None
    from calculateurs_charlie.texte.communes import est_une_commune
    from calculateurs_charlie.texte.normalisation_kyc import (
        _RE_ARRONDISSEMENT,
        _cle_commune,
    )

    cle = _cle_commune(brut)
    connue = (
        cle in ("PARIS", "LYON", "MARSEILLE")
        or bool(_RE_ARRONDISSEMENT.match(cle))
        or est_une_commune(brut)
    )
    if not connue or (_RE_CHIFFRE.search(brut) and not _RE_ARRONDISSEMENT.match(cle)):
        return brut
    return f"{brut} (France)"
