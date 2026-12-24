"""Les périodes d'un arrêt de travail : des montants par jour qui changent à des jours
donnés, empilés source par source.

Arithmétique seule, aucun barème. Chaque source (le régime obligatoire, l'employeur, les
contrats) se décrit par des TRANCHES (du jour, au jour, montant par jour) ; le découpage
pose une borne partout où une source change, et chaque période dit ce que chacune verse.
Un jour se compte depuis le premier jour d'arrêt (jour 1).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Tranche:
    du_jour: int
    au_jour: int  # inclus
    par_jour: float

    def couvre(self, jour: int) -> bool:
        return self.du_jour <= jour <= self.au_jour


def montant_le_jour(tranches: tuple[Tranche, ...] | list[Tranche], jour: int) -> float:
    return sum(t.par_jour for t in tranches if t.couvre(jour))


def bornes(sources: list[list[Tranche]], horizon: int) -> list[tuple[int, int]]:
    """Les périodes [du, au] où aucune source ne change, du jour 1 à `horizon`."""
    debuts = {1}
    for tranches in sources:
        for t in tranches:
            if 1 <= t.du_jour <= horizon:
                debuts.add(t.du_jour)
            if 1 <= t.au_jour + 1 <= horizon:
                debuts.add(t.au_jour + 1)
    ordre = sorted(debuts)
    return [(d, (ordre[i + 1] - 1) if i + 1 < len(ordre) else horizon) for i, d in enumerate(ordre)]
