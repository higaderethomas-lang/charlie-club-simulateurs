"""Normalisation et validation de valeurs lues."""

import re
import unicodedata
from datetime import date

_MOIS_FR = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5,
    "juin": 6, "juillet": 7, "août": 8, "aout": 8, "septembre": 9,
    "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}


def sans_diacritiques(texte) -> str:
    """Le texte sans ses accents ni signes diacritiques, casse et espaces intacts : la seule
    normalisation des accents ; chaque comparaison y ajoute sa casse et ses blancs.
    """
    decompose = unicodedata.normalize("NFD", str(texte or ""))
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn")


def sans_accents(valeur: str) -> str:
    """Forme comparable d'un texte : minuscules, sans diacritiques, espaces resserrés."""
    return re.sub(r"\s+", " ", sans_diacritiques(valeur.lower())).strip()


def cle_email(email) -> str | None:
    """De quoi comparer deux adresses, sans reecrire celle du fichier : casse et espaces plies."""
    propre = re.sub(r"\s+", "", str(email or "")).lower()
    return propre or None


def meme_valeur(a, b) -> bool:
    """Deux valeurs disent-elles la même chose ?"""
    if a is None or b is None:
        return a is b
    if a == b:
        return True
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.01
    ta, tb = sans_accents(str(a)), sans_accents(str(b))
    if not ta or not tb:
        return ta == tb
    if ta == tb:
        return True
    if len(ta) >= 4 and len(tb) >= 4 and (ta in tb or tb in ta):
        return True
    return False


def valider_iban(iban: str) -> bool:
    """Validation d'un IBAN par la clé de contrôle mod 97 (ISO 13616)."""
    iban = re.sub(r"\s", "", iban).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban):
        return False
    rearrange = iban[4:] + iban[:4]
    numerique = "".join(str(int(c, 36)) for c in rearrange)
    return int(numerique) % 97 == 1


_MOIS_ABREGES = {
    "janv": 1, "jan": 1, "fevr": 2, "fev": 2, "mar": 3, "avr": 4, "juil": 7, "sept": 9, "sep": 9,
    "oct": 10, "nov": 11, "dec": 12,
}
_RE_DATE_CHIFFREE = re.compile(r"(\d{1,2})\s*([/.-])\s*(\d{1,2})\s*\2\s*(\d{4})")
_RE_DATE_EN_LETTRES = re.compile(r"(\d{1,2})(?:er|e)?\s+([a-z]+)\.?\s+(\d{4})")


def _mois_en_lettres(mot: str) -> int | None:
    """« septembre », « sept », « Févr » -> le numéro du mois, sinon None."""
    cle = sans_diacritiques(mot).lower().rstrip(".")
    for nom, numero in _MOIS_FR.items():
        if sans_diacritiques(nom) == cle:
            return numero
    return _MOIS_ABREGES.get(cle)


def parser_date_fr(texte: str | None) -> str | None:
    """Convertit une date française en ISO AAAA-MM-JJ, ou None."""
    if not texte:
        return None
    texte = " ".join(str(texte).replace("\xa0", " ").replace("\u202f", " ").split()).lower()

    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texte)
    if m:
        return _iso_ou_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    m = _RE_DATE_CHIFFREE.fullmatch(texte)
    if m:
        return _iso_ou_none(int(m.group(4)), int(m.group(3)), int(m.group(1)))

    m = _RE_DATE_EN_LETTRES.fullmatch(sans_diacritiques(texte))
    if m and (mois := _mois_en_lettres(m.group(2))):
        return _iso_ou_none(int(m.group(3)), mois, int(m.group(1)))

    return None


def _iso_ou_none(annee: int, mois: int, jour: int) -> str | None:
    try:
        return date(annee, mois, jour).isoformat()
    except ValueError:
        return None


_RE_DATE_ANNEE_COURTE = re.compile(r"(\d{1,2})\s*([/.-])\s*(\d{1,2})\s*\2\s*(\d{2})")
_RE_DATE_EN_LETTRES_ANNEE_COURTE = re.compile(r"(\d{1,2})(?:er|e)?\s+([a-z]+)\.?\s+(\d{2})")
_ANNEE_MINIMALE = 1800
_ANNEE_MINIMALE_NAISSANCE = 1900
_HORIZON_EN_ANNEES = 100
_RE_ISO_EN_TETE = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[T ][\d:.+Z-]*)?")


def date_lue(valeur, role: str = "quelconque", aujourd_hui: date | None = None) -> str | None:
    """La date en AAAA-MM-JJ, plausible pour son rôle, sinon None."""
    if valeur is None:
        return None
    if isinstance(valeur, date):
        texte = valeur.isoformat()[:10]
    else:
        texte = " ".join(str(valeur).split())
    if not texte:
        return None
    m = _RE_ISO_EN_TETE.fullmatch(texte)
    if m:
        iso = _iso_ou_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso is None:
            return None
    else:
        iso = parser_date_fr(texte) or _annee_courte(texte, role, aujourd_hui or _aujourd_hui())
    if iso is None:
        dans_le_texte = _dates_dans_le_texte(texte)
        if dans_le_texte is not None:
            if len(dans_le_texte) != 1 or None in dans_le_texte:
                return None
            iso = dans_le_texte.pop()
    if iso is None:
        if _forme_annee_courte(texte):
            return None
        if re.search(r"\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{4}", texte) and len(texte) <= 12:
            return None
        if mois := _mois_seul(texte):
            if role == "naissance":
                return None
            annee, numero = mois
            reference = aujourd_hui or _aujourd_hui()
            if role in ("passee", "naissance") and (annee, numero) > (reference.year, reference.month):
                return None
            return f"{annee:04d}-{numero:02d}"
        if role != "quelconque":
            return None
        return texte if re.search(r"\d", texte) else None
    jour = date.fromisoformat(iso)
    reference = aujourd_hui or _aujourd_hui()
    if jour.year < _ANNEE_MINIMALE or jour.year > reference.year + _HORIZON_EN_ANNEES:
        return None
    if role in ("passee", "naissance") and jour > reference:
        return None
    if role == "naissance" and jour.year < _ANNEE_MINIMALE_NAISSANCE:
        return None
    return iso


def _dates_dans_le_texte(texte: str) -> set[str | None] | None:
    """Les dates complètes écrites DANS le texte (chiffrées ou en lettres), chacune en ISO ou None si
    elle est impossible ; None quand le texte n'en porte aucune.
    """
    t = sans_diacritiques(texte).lower()
    trouvees: set[str | None] = set()
    for m in _RE_DATE_CHIFFREE.finditer(t):
        trouvees.add(_iso_ou_none(int(m.group(4)), int(m.group(3)), int(m.group(1))))
    for m in _RE_DATE_EN_LETTRES.finditer(t):
        if mois := _mois_en_lettres(m.group(2)):
            trouvees.add(_iso_ou_none(int(m.group(3)), mois, int(m.group(1))))
    return trouvees or None


def _forme_annee_courte(texte: str) -> tuple[int, int, int] | None:
    """(jour, mois, aa) d'une date écrite avec une année sur deux chiffres, sinon None."""
    t = sans_diacritiques(" ".join(texte.split())).lower()
    m = _RE_DATE_ANNEE_COURTE.fullmatch(t)
    if m:
        return int(m.group(1)), int(m.group(3)), int(m.group(4))
    m = _RE_DATE_EN_LETTRES_ANNEE_COURTE.fullmatch(t)
    if m and (mois := _mois_en_lettres(m.group(2))):
        return int(m.group(1)), mois, int(m.group(3))
    return None


def _annee_courte(texte: str, role: str, reference: date) -> str | None:
    """« 12.03.85 » en AAAA-MM-JJ, le siècle choisi par le rôle."""
    forme = _forme_annee_courte(texte)
    if forme is None or role not in ("passee", "naissance", "echeance"):
        return None
    jour, mois, aa = forme
    candidats = [
        iso for siecle in (1900, 2000, 2100)
        if (iso := _iso_ou_none(siecle + aa, mois, jour)) is not None
    ]
    if role == "echeance":
        fenetre = [c for c in candidats if abs(date.fromisoformat(c).year - reference.year) <= 50]
        return min(fenetre, default=None)
    passes = [c for c in candidats if date.fromisoformat(c) <= reference]
    return max(passes, default=None)


def _mois_seul(texte: str) -> tuple[int, int] | None:
    """« juin 2025 », « Juin 2025 », « 06/2025 », « 2025-06 » -> (2025, 6), sinon None."""
    t = sans_diacritiques(texte).lower()
    m = re.fullmatch(r"([a-z]+)\.?\s+(\d{4})", t)
    if m and (numero := _mois_en_lettres(m.group(1))):
        return int(m.group(2)), numero
    m = re.fullmatch(r"(\d{1,2})\s*[/.-]\s*(\d{4})", t) or None
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(2)), int(m.group(1))
    m = re.fullmatch(r"(\d{4})-(\d{2})", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return int(m.group(1)), int(m.group(2))
    return None


def _aujourd_hui() -> date:
    from calculateurs_charlie.horloge import aujourd_hui

    return aujourd_hui()
