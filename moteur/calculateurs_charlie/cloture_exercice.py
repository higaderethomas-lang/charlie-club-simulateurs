"""La date de clôture d'exercice d'un professionnel : la lire, la dire. Les statuts fixent un jour et
un mois (« le 31 décembre de chaque année ») ; l'année ne fait pas partie de la donnée. La fiche
la range en « JJ/MM », et ce module dit quand elle revient.
"""

from __future__ import annotations

import calendar
import re

from calculateurs_charlie.texte.normalisation import sans_accents

_MOIS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)
_NUMERO_DU_MOIS = {sans_accents(nom): rang for rang, nom in enumerate(_MOIS, start=1)}
_JJ_MM = re.compile(r"^(\d{1,2})\s*[/.\-]\s*(\d{1,2})(?:\s*[/.\-]\s*(\d{2}|\d{4}))?$")
_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})")
_EN_MOTS = re.compile(r"^(\d{1,2})\s+([a-z]+)\.?(?:\s+(\d{4}))?$")
# « déc. », « sept », « janv. » : les abréviations d'un tableur ou d'un extrait, et
# elles SEULES. « jui » n'y est pas (juin ou juillet ?) : ce qui hésite ne se lit pas.
_ABREGES = {
    "janv": 1, "jan": 1, "fevr": 2, "fev": 2, "avr": 4, "juil": 7, "aou": 8,
    "sept": 9, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _valide(jour: int, mois: int) -> bool:
    """Le jour existe-t-il dans ce mois, une année bissextile au moins ? (29/02 oui)."""
    return 1 <= mois <= 12 and 1 <= jour <= calendar.monthrange(2024, mois)[1]


def normaliser(brut) -> str | None:
    """« JJ/MM », ou None quand rien ne se lit avec certitude. L'année, quand elle est écrite, est
    celle d'UN exercice : elle tombe. Ce qui ne se lit pas ne se devine pas (un « fin d'année »
    reste illisible).
    """
    if brut is None:
        return None
    texte = sans_accents(str(brut)).replace("1er", "1").strip(" .,;:")
    if not texte:
        return None
    jour = mois = None
    if (iso := _ISO.match(texte)) is not None:
        mois, jour = int(iso.group(2)), int(iso.group(3))
    elif (chiffres := _JJ_MM.match(texte)) is not None:
        jour, mois = int(chiffres.group(1)), int(chiffres.group(2))
    elif (mots := _EN_MOTS.match(texte)) is not None:
        nom = mots.group(2)
        numero = _NUMERO_DU_MOIS.get(nom) or _ABREGES.get(nom)
        if numero is not None:
            jour, mois = int(mots.group(1)), numero
    if jour is None or mois is None or not _valide(jour, mois):
        return None
    return f"{jour:02d}/{mois:02d}"
