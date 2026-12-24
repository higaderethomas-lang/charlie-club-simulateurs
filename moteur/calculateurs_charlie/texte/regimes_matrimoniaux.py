"""Les régimes matrimoniaux du droit français, et le rangement d'un texte dans cette liste.

Sources : art. 1400 et s. du code civil (communauté légale), 1536 et s. (séparation de biens) ;
séparation de biens avec société d'acquêts (art. 1387 et 1497) ; participation aux acquêts
franco-allemande (accord du 4 février 2010, décret n° 2013-488 du 10 juin 2013) ; attribution
intégrale de la communauté au survivant (art. 1524).
"""
from __future__ import annotations

from calculateurs_charlie.texte.vocabulaires import (
    REGIME_LEGAL_AVANT_1966,
    REGIME_LEGAL_PAR_UNION,
    REGIME_PACS_AVANT_2007,
)
from calculateurs_charlie.texte.normalisation import sans_accents

COMMUNAUTE_ACQUETS = REGIME_LEGAL_PAR_UNION["mariage"]
SEPARATION_BIENS = "Séparation de biens"
PARTICIPATION_ACQUETS = "Participation aux acquêts"
COMMUNAUTE_UNIVERSELLE = "Communauté universelle"
COMMUNAUTE_MEUBLES_ACQUETS = REGIME_LEGAL_AVANT_1966
PACS_SEPARATION = REGIME_LEGAL_PAR_UNION["pacs"]
PACS_INDIVISION = REGIME_PACS_AVANT_2007
SEPARATION_SOCIETE_ACQUETS = "Séparation de biens avec société d'acquêts"
PARTICIPATION_FRANCO_ALLEMANDE = "Participation aux acquêts franco-allemande"
COMMUNAUTE_UNIVERSELLE_ATTRIBUTION = "Communauté universelle avec attribution intégrale au survivant"
REGIME_ETRANGER = "Régime étranger"

REGIMES: tuple[str, ...] = (
    COMMUNAUTE_ACQUETS,
    SEPARATION_BIENS,
    SEPARATION_SOCIETE_ACQUETS,
    PARTICIPATION_ACQUETS,
    PARTICIPATION_FRANCO_ALLEMANDE,
    COMMUNAUTE_UNIVERSELLE,
    COMMUNAUTE_UNIVERSELLE_ATTRIBUTION,
    COMMUNAUTE_MEUBLES_ACQUETS,
    REGIME_ETRANGER,
    PACS_SEPARATION,
    PACS_INDIVISION,
)

_INDICES: tuple[tuple[tuple[str, ...], str], ...] = (
    # « Régime légal étranger » contient « légal » : l'étranger se lit d'abord.
    (("etranger",), REGIME_ETRANGER),
    (("societe", "acquet"), SEPARATION_SOCIETE_ACQUETS),
    (("meuble",), COMMUNAUTE_MEUBLES_ACQUETS),
    (("legal", "avant", "1966"), COMMUNAUTE_MEUBLES_ACQUETS),
    (("franco", "allemand"), PARTICIPATION_FRANCO_ALLEMANDE),
    (("participation", "allemand"), PARTICIPATION_FRANCO_ALLEMANDE),
    (("wahl",), PARTICIPATION_FRANCO_ALLEMANDE),
    (("participation",), PARTICIPATION_ACQUETS),
    (("universel", "attribution"), COMMUNAUTE_UNIVERSELLE_ATTRIBUTION),
    (("universel", "integral"), COMMUNAUTE_UNIVERSELLE_ATTRIBUTION),
    (("universel",), COMMUNAUTE_UNIVERSELLE),
    (("pacs", "indivision"), PACS_INDIVISION),
    (("pacs", "separation"), PACS_SEPARATION),
    (("separation",), SEPARATION_BIENS),
    (("acquet",), COMMUNAUTE_ACQUETS),
    (("communaute legale",), COMMUNAUTE_ACQUETS),
    (("legal",), COMMUNAUTE_ACQUETS),
)


# L'absence de contrat désigne un régime différent selon l'union : la communauté réduite aux
# acquêts pour un mariage (art. 1400 C. civ.), la séparation des patrimoines pour un PACS (art.
# 515-5).
_REGIME_LEGAL_PAR_UNION = REGIME_LEGAL_PAR_UNION
_SANS_CONTRAT = ("sans contrat", "sans convention")


def normaliser(valeur: str | None, situation: str | None = None) -> str | None:
    """Le libellé canonique du régime lu, ou la valeur telle quelle si on ne la reconnaît pas."""
    if valeur is None:
        return None
    brut = valeur.strip()
    if not brut:
        return brut
    reduit = sans_accents(brut)
    for marqueurs, canonique in _INDICES:
        if all(m in reduit for m in marqueurs):
            return canonique
    if any(m in reduit for m in _SANS_CONTRAT):
        from calculateurs_charlie.texte.vocabulaires import famille

        union = famille("situation_matrimoniale", situation) or famille("situation_matrimoniale", brut)
        legal = _REGIME_LEGAL_PAR_UNION.get(union or "")
        if legal is not None:
            return legal
    return brut
