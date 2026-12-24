"""Lire la saisie d'un calculateur, et refuser en nommant ce qui manque.

Un champ absent rend None, jamais zéro : zéro est une réponse.
"""

from __future__ import annotations

import math

from calculateurs_charlie.fiscalite.frais_notaire import normaliser_departement
from calculateurs_charlie.fiscalite.impot_revenu import (
    DOMICILES,
    SANS_REFACTION,
    millesimes_impot,
    nombre_de_parts,
)
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements


class CalculRefuse(Exception):
    """Le calcul refuse la saisie. `motif` se montre tel quel à l'utilisateur."""

    def __init__(self, motif: str) -> None:
        super().__init__(motif)
        self.motif = motif


def lire_nombre(p: dict, cle: str) -> float | None:
    """Un nombre fini, ou None : absent, d'un autre genre ou infini."""
    v = p.get(cle)
    # En Python un booléen est aussi un entier : une case cochée n'est pas le nombre 1.
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def lire_entier(p: dict, cle: str) -> int | None:
    """Un entier, ou None. 2.0 n'en est pas un."""
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def lire_booleen(p: dict, cle: str) -> bool | None:
    """Vrai, faux, ou None quand la case n'est pas renseignée."""
    v = p.get(cle)
    return v if isinstance(v, bool) else None


def lire_texte(p: dict, cle: str) -> str | None:
    """Un texte ou un choix de liste, ou None."""
    v = p.get(cle)
    return v if isinstance(v, str) else None


def liste_ou(valeurs) -> str:
    """« 2023, 2024 ou 2025 »."""
    mots = [str(v) for v in valeurs]
    return mots[0] if len(mots) == 1 else f"{', '.join(mots[:-1])} ou {mots[-1]}"


def enumerer(morceaux: list[str]) -> str:
    """« A, B et C »."""
    return morceaux[0] if len(morceaux) == 1 else ", ".join(morceaux[:-1]) + " et " + morceaux[-1]


def refus_nomme(manquants: list[str], sinon: str) -> CalculRefuse:
    """« Il manque A, B et C. », ou le motif `sinon` quand rien ne manque."""
    if not manquants:
        return CalculRefuse(sinon)
    return CalculRefuse(f"Il manque {enumerer(manquants)}.")


def champs_absents(p: dict, champs: tuple[tuple[str, str], ...]) -> list[str]:
    """Les libellés des champs vides, dans l'ordre donné."""
    return [
        libelle
        for cle, libelle in champs
        if lire_nombre(p, cle) is None and lire_entier(p, cle) is None and not lire_texte(p, cle)
    ]


def parts_du_foyer(p: dict) -> tuple[float | None, str | None]:
    """Le nombre de parts saisi, ou déduit de la situation et des enfants ; et la situation."""
    situation = lire_texte(p, "situation")
    parts = lire_nombre(p, "nombre_parts")
    if parts is None:
        parts = nombre_de_parts(situation=situation, enfants=lire_entier(p, "enfants"))
    return parts, situation


def parts_contredites(p: dict) -> str | None:
    """La note à afficher quand les parts saisies diffèrent de la règle courante.

    Les parts saisies priment : invalidité, garde alternée ou demi-part d'ancien combattant
    ne se déduisent pas de la situation et des enfants.
    """
    saisies = lire_nombre(p, "nombre_parts")
    enfants = lire_entier(p, "enfants")
    situation = lire_texte(p, "situation")
    if saisies is None or enfants is None or lire_booleen(p, "parent_isole"):
        return None
    derivees = nombre_de_parts(situation=situation, enfants=enfants)
    if derivees is None or abs(derivees - saisies) < 1e-9:
        return None
    lues, attendues = (f"{x:g}".replace(".", ",") for x in (saisies, derivees))
    # Un veuf avec enfant à charge garde le quotient d'un couple : une part de plus que la règle.
    if situation == "celibataire" and enfants > 0 and abs(saisies - derivees - 1) < 1e-9:
        return (
            f"Parts saisies ({lues}) au lieu de {attendues} : gardez-les pour un veuf avec enfant "
            "à charge, sinon videz le champ pour appliquer la situation."
        )
    return (
        f"Parts saisies ({lues}) au lieu de {attendues} : videz le champ pour appliquer "
        "la situation."
    )


def refus_du_foyer_fiscal(p: dict, parts: float | None, situation: str | None) -> CalculRefuse:
    """Le refus d'un calcul d'impôt : les parts trop basses, sinon les champs vides, nommés."""
    if situation in ("celibataire", "couple") and parts is not None and parts > 0:
        base = 1.0 if situation == "celibataire" else 2.0
        if parts < base:
            lues = str(parts).replace(".", ",").removesuffix(",0")
            return CalculRefuse(
                f"Parts saisies ({lues}) sous les 2 d'un couple : corrigez-les."
                if situation == "couple"
                else f"Parts saisies ({lues}) sous 1 : corrigez-les."
            )
    manquants = [
        libelle
        for libelle, absent in (
            ("le revenu net imposable", lire_nombre(p, "revenu_imposable") is None),
            (
                "la situation du foyer (célibataire ou couple)",
                situation not in ("celibataire", "couple"),
            ),
            ("le nombre de parts", parts is None),
        )
        if absent
    ]
    return refus_nomme(
        manquants,
        "Le calcul n'a pas abouti : vérifiez le revenu imposable, les parts et le domicile.",
    )


def millesime_impot(annee: int | None) -> int:
    """L'année des revenus si son barème est chargé, sinon un refus qui dit les années connues."""
    connus = millesimes_impot()
    if annee is None:
        raise CalculRefuse(f"Il manque l'année des revenus ({liste_ou(connus)}).")
    if annee not in connus:
        raise CalculRefuse(f"Barème {annee} non chargé : choisissez {liste_ou(connus)}.")
    return annee


def millesime_prelevements(annee: int | None, libelle: str) -> int:
    """L'année si ses prélèvements sociaux sont chargés, sinon un refus."""
    connus = millesimes_prelevements()
    if annee is None or annee not in connus:
        raise CalculRefuse(
            f"{libelle} doit porter un millésime chargé ({connus[0]} à {connus[-1]})."
        )
    return annee


def lire_refaction(p: dict) -> str | None:
    """La réfaction outre-mer (article 197 du CGI), None quand aucune n'est demandée."""
    refaction = lire_texte(p, "refaction_outre_mer")
    if not refaction or refaction in SANS_REFACTION:
        return None
    if refaction not in DOMICILES:
        raise CalculRefuse(
            "La réfaction outre-mer se choisit entre Guadeloupe, Martinique, La Réunion "
            "et Guyane, Mayotte."
        )
    return refaction


def lire_tmi(p: dict, cle: str = "tmi_pct") -> float | None:
    """La tranche marginale en nombre ; le formulaire l'envoie en texte (« 30 »)."""
    texte = lire_texte(p, cle)
    if texte is None:
        return lire_nombre(p, cle)
    try:
        return float(texte)
    except ValueError:
        return None


def tmi_obligatoire(p: dict) -> float:
    """La tranche marginale, obligatoire : 0, 11, 30, 41 ou 45."""
    brut = lire_texte(p, "tmi_pct")
    if brut is None and isinstance(p.get("tmi_pct"), (int, float)):
        brut = str(p["tmi_pct"])
    if brut not in ("0", "11", "30", "41", "45"):
        raise CalculRefuse(
            "La tranche marginale du foyer manque (0, 11, 30, 41 ou 45) : le "
            "calculateur d'impôt sur le revenu la donne."
        )
    return float(brut)


def tmi_facultative(p: dict) -> float | None:
    """La tranche marginale si elle est donnée ; sans elle, le calcul reste brut."""
    brut = lire_texte(p, "tmi_pct")
    if brut is None and isinstance(p.get("tmi_pct"), (int, float)):
        brut = str(p["tmi_pct"])
    return float(brut) if brut in ("0", "11", "30", "41", "45") else None


def lire_departement(p: dict) -> str | None:
    """Le code du département saisi en nombre (972, 1, 20 pour la Corse), ou un refus."""
    n = lire_entier(p, "departement")
    if n is None:
        return None
    code = "2A" if n == 20 else str(n)
    norme = normaliser_departement(code)
    if norme is None:
        raise CalculRefuse(
            f"Département {n} inconnu : un numéro de 1 à 95, ou 971 à 976 pour l'outre-mer."
        )
    return norme


def lire_code_insee(p: dict) -> str | None:
    """Le code INSEE sur cinq chiffres (01001). La Corse (2A, 2B) ne s'écrit pas en nombre."""
    n = lire_entier(p, "code_insee")
    return f"{n:05d}" if n is not None and 1_000 <= n <= 99_999 else None
