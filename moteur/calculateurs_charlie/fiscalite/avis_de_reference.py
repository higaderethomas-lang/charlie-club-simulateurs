"""L'avis d'imposition de l'année de référence, et l'avis d'un non-résident.

Des revenus sont complets quand l'avis de l'année de référence d'un résident est connu ;
`revenu_du_foyer.revenus_exhaustifs` lit cette règle. Le jour arrive en paramètre.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

#: Le jour à partir duquel l'avis des revenus de N-1 est présumé sorti (envois de la DGFiP
#: de fin juillet à fin août) : avant, l'avis des revenus de N-2 est encore celui de
#: l'année de référence.
MOIS_SORTIE_AVIS, JOUR_SORTIE_AVIS = 9, 1


def annees_de_reference(jour: date) -> tuple[int, ...]:
    annees = (jour.year - 1,)
    if (jour.month, jour.day) < (MOIS_SORTIE_AVIS, JOUR_SORTIE_AVIS):
        annees += (jour.year - 2,)
    return annees


#: LES MENTIONS D'UN AVIS DE NON-RÉSIDENT : la déclaration 2042-NR, le service des
#: impôts des non-résidents, le taux minimum d'imposition des non-résidents (CGI art. 197 A).
_MENTIONS_NON_RESIDENT = ("2042-nr", "2042 nr", "2042nr", "non-resident", "non resident",
                          "nonresident", "taux minimum")


def _texte(valeur) -> str:
    valeur = getattr(valeur, "valeur", valeur)
    if valeur is None or isinstance(valeur, bool):
        return ""
    sans = unicodedata.normalize("NFKD", str(valeur)).encode("ascii", "ignore").decode()
    return sans.lower().strip()


def _seulement_la_france(residences) -> bool:
    pays = [p for p in re.split(r"\s*(?:[,;/]|\bet\b)\s*", _texte(residences)) if p]
    return bool(pays) and all(p in ("france", "fr") for p in pays)


def avis_de_non_resident(revenus, residences_fiscales=None) -> bool:
    """L'avis est-il celui d'un NON-RÉSIDENT (ou peut-il l'être) ?

    Un avis de non-résident (2042-NR) ne porte que les revenus de SOURCE FRANÇAISE (CGI art. 4 A,
    al. 2) : il n'est jamais exhaustif des revenus du foyer. Deux signes, lus sans rien supposer :
    - l'avis le dit : `revenus.avis_non_resident` (un `ChampExtrait[bool]` que la lecture de
      l'avis pose, s'il existe) ou une mention de non-résident dans le formulaire ou la référence
      lus (`_MENTIONS_NON_RESIDENT`) ;
    - la résidence fiscale déclarée n'est pas la France seule (un pays étranger, une double
      résidence) : l'avis français ne peut alors pas tout dire. Une résidence inconnue ne prouve
      rien : l'avis d'un résident reste exhaustif.
    """
    if revenus is not None:
        if getattr(getattr(revenus, "avis_non_resident", None), "valeur", None) is True:
            return True
        for nom in ("formulaire_avis", "reference_avis", "type_avis"):
            texte = _texte(getattr(revenus, nom, None))
            if texte and any(m in texte for m in _MENTIONS_NON_RESIDENT):
                return True
    return bool(_texte(residences_fiscales)) and not _seulement_la_france(residences_fiscales)


def avis_de_l_annee_de_reference(revenus, jour: date, residences_fiscales=None) -> bool:
    """L'avis d'imposition est-il celui de l'année de référence, d'un résident ?

    Un avis est présent quand son agrégat est lu (revenu brut global, net imposable ou revenu
    fiscal de référence) ; son année est celle des revenus (`annee_reference`). Sans année lue, ou
    pour un non-résident (`avis_de_non_resident`, revenus de source française seulement), il n'est
    pas exhaustif.
    """
    if revenus is None or avis_de_non_resident(revenus, residences_fiscales):
        return False
    agregats = ("revenu_brut_global", "revenu_imposable", "revenu_fiscal_reference")
    if not any(getattr(getattr(revenus, nom, None), "valeur", None) is not None for nom in agregats):
        return False
    annee = getattr(getattr(revenus, "annee_reference", None), "valeur", None)
    try:
        annee = int(annee)
    except (TypeError, ValueError):
        return False
    return annee in annees_de_reference(jour)
