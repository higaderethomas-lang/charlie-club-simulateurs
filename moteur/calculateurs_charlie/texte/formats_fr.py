"""Formats français : pourcentage, date longue, montant, arrondi au demi supérieur."""

import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import NamedTuple

_NNBSP = " "

_MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def _groupe_milliers(entier: str) -> str:
    """Insere U+202F tous les 3 chiffres depuis la droite (sans le signe)."""
    signe = ""
    if entier.startswith("-"):
        signe, entier = "-", entier[1:]
    parts = []
    while len(entier) > 3:
        parts.insert(0, entier[-3:])
        entier = entier[:-3]
    parts.insert(0, entier)
    return signe + _NNBSP.join(parts)


def pct(n, decimales: int = 3):
    """Pourcentage : nombre formate fr-FR suivi de ' %' (espace normal U+0020)."""
    if n is None:
        return "-"
    arrondi = Decimal(str(n)).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    arrondi = arrondi.normalize()
    entier, _, frac = format(arrondi, "f").partition(".")
    nombre = _groupe_milliers(entier)
    if frac:
        nombre += "," + frac
    return f"{nombre} %"


def entier_half_up(n) -> int:
    """Entier le plus proche, demi VERS LE HAUT."""
    return arrondi_half_up(n, 0)


def arrondi_half_up(n, decimales: int = 0):
    """Arrondi half-up a `decimales` chiffres."""
    exposant = Decimal(1).scaleb(-decimales)
    arrondi = Decimal(str(n)).quantize(exposant, rounding=ROUND_HALF_UP)
    return int(arrondi) if decimales <= 0 else float(arrondi)


_ANNEE_MOIS = re.compile(r"^(\d{4})-(\d{1,2})$")
_ANNEE = re.compile(r"^\d{4}$")
_DATE_FR = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$")


def _jour_fr(jour):
    """Quantieme a la francaise : le premier du mois s'ecrit « 1er », les autres non."""
    return "1er" if jour == 1 else str(jour)


def annees_revolues(depuis: date, jour: date) -> int:
    """Années calendaires révolues de `depuis` à `jour` : l'âge, l'ancienneté."""
    return jour.year - depuis.year - ((jour.month, jour.day) < (depuis.month, depuis.day))


class AgeDit(NamedTuple):
    """L'âge dit, vieilli à un jour : ses bornes (au moins, au plus) en années révolues."""

    au_moins: int
    au_plus: int


def _jour_dit(valeur) -> date | None:
    """Le jour où l'âge a été dit : un objet date, « AAAA-MM-JJ » (heure tolérée) ou « JJ/MM/AAAA » ;
    None sinon.
    """
    if isinstance(valeur, date):
        return valeur
    texte = str(valeur or "").strip()
    m = re.fullmatch(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})", texte)
    if m:
        texte = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    try:
        return date.fromisoformat(texte[:10])
    except ValueError:
        return None


def age_dit_vieilli(age_declare, age_declare_le, jour: date) -> AgeDit | None:
    """L'âge d'un enfant dit à une date, vieilli au `jour`."""
    age = age_declare
    if isinstance(age, str) and age.strip().isdigit():
        age = int(age.strip())
    if not isinstance(age, int) or isinstance(age, bool) or not 0 <= age < 130:
        return None
    dit_le = _jour_dit(age_declare_le)
    revolues = 0 if dit_le is None or dit_le > jour else annees_revolues(dit_le, jour)
    if revolues == 0:
        return AgeDit(age, age)
    return AgeDit(age + revolues, age + revolues + 1)


def date_de_fiche(valeur: str | None) -> date | None:
    """Une date de fiche (ISO, avec ou sans heure) en `date`, ou None."""
    if not valeur:
        return None
    if len(valeur) > 10 and valeur[4] == "-" and valeur[7] == "-":
        valeur = valeur[:10]
    try:
        return date.fromisoformat(valeur)
    except ValueError:
        return None


def date_fr(iso):
    """Date longue FR (ex. '9 février 2026')."""
    if not iso:
        return "-"
    texte = str(iso).strip()
    try:
        d = datetime.fromisoformat(texte)
    except ValueError:
        pass
    else:
        return f"{_jour_fr(d.day)} {_MOIS[d.month - 1]} {d.year}"
    partielle = _ANNEE_MOIS.match(texte)
    if partielle and 1 <= int(partielle.group(2)) <= 12:
        return f"{_MOIS[int(partielle.group(2)) - 1]} {partielle.group(1)}"
    if _ANNEE.match(texte):
        return texte
    francaise = _DATE_FR.match(texte)
    if francaise:
        jour, mois, an = (int(x) for x in francaise.groups())
        try:
            d = date(an, mois, jour)
        except ValueError:
            return "-"
        return f"{_jour_fr(d.day)} {_MOIS[d.month - 1]} {d.year}"
    return "-"


_NBSP = " "


def euro(n):
    """Montant en euros, arrondi a l'entier (maximumFractionDigits: 0)."""
    if n is None:
        return "-"
    arrondi = Decimal(str(n)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    signe = "-" if (arrondi.is_signed() and arrondi != 0) else ""
    entier = signe + str(abs(int(arrondi)))
    return f"{_groupe_milliers(entier)}{_NBSP}€"


def euro_precis(n):
    """Montant en euros AVEC ses centimes quand il en a : « 650 € », « 812,50 € »."""
    if n is None:
        return "-"
    montant = Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    signe = "-" if montant < 0 else ""
    entiere, _, decimales = f"{abs(montant):.2f}".partition(".")
    groupee = _groupe_milliers(entiere)
    texte = groupee if decimales == "00" else f"{groupee},{decimales}"
    return f"{signe}{texte}{_NBSP}€"


def date_courte(valeur) -> str:
    """Une date ISO en JJ/MM/AAAA ; toute autre chaîne est rendue telle quelle."""
    if not valeur:
        return ""
    if isinstance(valeur, date):
        return f"{valeur.day:02d}/{valeur.month:02d}/{valeur.year}"
    brut = str(valeur)[:10]
    if len(brut) == 10 and brut[4] == "-" and brut[7] == "-":
        return f"{brut[8:10]}/{brut[5:7]}/{brut[:4]}"
    return brut
