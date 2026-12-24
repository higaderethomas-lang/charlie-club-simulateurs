"""La boîte à outils : les calculateurs et leur catalogue fermé.

Une clé absente du catalogue n'existe pas. Les barèmes vivent dans `fiscalite`, `retraite` et
`prevoyance` ; ce paquet porte la mathématique financière (crédit, épargne, projection), les
champs de chaque formulaire, la présentation d'un résultat et le préremplissage par la fiche
client.
"""

from calculateurs_charlie.boite_a_outils.catalogue import (
    CALCULATEURS,
    CalculateurInfo,
    ChampInfo,
    cles_calculateurs,
    info_calculateur,
)

__all__ = [
    "CALCULATEURS",
    "CalculateurInfo",
    "ChampInfo",
    "cles_calculateurs",
    "info_calculateur",
]
