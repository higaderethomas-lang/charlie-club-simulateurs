"""Le nom d'un acteur financier : le normaliser et le reconnaître."""

from __future__ import annotations

import re

from calculateurs_charlie.texte.plis import plier_texte


def normaliser_nom(texte: str | None) -> str:
    """Le nom tel qu'on le compare : minuscules, sans accents ni ponctuation."""
    return plier_texte(texte)


_MOIS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre",
         "octobre", "novembre", "decembre")
_DATE_CHIFFREE = re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b")
_CIVILITES = frozenset({"monsieur", "madame", "mademoiselle", "messieurs", "mesdames", "m", "mme", "mlle",
                        "mr", "mrs", "ms"})
_MOTS_DE_PHRASE = frozenset({
    "votre", "vos", "vous", "nous", "notre", "nos", "pour", "debiter", "crediter", "autorisez", "valeur",
    "solde", "montant", "page", "date", "releve", "periode", "ci", "dessous", "dessus", "suivant", "suivants",
})
_ENTETES_DE_RIB = ("code etablissement", "code guichet", "code banque", "cle rib", "numero de compte",
                   "n de compte", "no de compte")
MOTS_D_UN_NOM_MAX = 8


def nom_d_acteur(libelle: str | None) -> bool:
    """Le libellé se lit-il comme le nom d'un acteur (assureur, banque, société de gestion,
    plateforme) ?
    """
    brut = " ".join(str(libelle or "").split())
    plie = normaliser_nom(brut)
    if not plie:
        return False
    mots = plie.split()
    if not any(sum(c.isalpha() for c in m) >= 2 for m in mots):
        from calculateurs_charlie.texte.etablissements_financiers import etablissement

        if etablissement(brut) is None:
            return False
    if len(mots) > MOTS_D_UN_NOM_MAX:
        return False
    if _DATE_CHIFFREE.search(brut) or any(
        m in _MOIS and i > 0 and mots[i - 1].isdigit() for i, m in enumerate(mots)
    ):
        return False
    if mots[0] in _CIVILITES or any(f" ou {c} " in f" {plie} " for c in _CIVILITES):
        return False
    if any(f" {e} " in f" {plie} " for e in _ENTETES_DE_RIB):
        return False
    return not (set(mots) & _MOTS_DE_PHRASE)
