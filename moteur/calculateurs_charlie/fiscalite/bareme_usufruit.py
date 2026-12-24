"""Barème de l'usufruit et de la nue-propriété (art. 669 CGI), par âge.

Table inchangée depuis le 31/12/2003. Hors de ce module : décider SUR QUELLE assiette l'appliquer
(valorisation économique d'un usufruit, quasi-usufruit, réversion). La valeur en pleine propriété
est une entrée déclarée.
"""

from __future__ import annotations

# (âge maximal EXCLU en années révolues, part de l'usufruit en %). L'article dit
# « moins de N ans révolus » : 20 ans révolus = premier palier, 21 = deuxième.
_PALIERS: tuple[tuple[int, float], ...] = (
    (21, 90.0),
    (31, 80.0),
    (41, 70.0),
    (51, 60.0),
    (61, 50.0),
    (71, 40.0),
    (81, 30.0),
    (91, 20.0),
)
_AU_DELA = 10.0


def part_usufruit_pct(age_usufruitier: int | None) -> float | None:
    """La part de l'usufruit en % de la pleine propriété, ou None sans âge."""
    if age_usufruitier is None or age_usufruitier < 0:
        return None
    for age_max_exclu, part in _PALIERS:
        if age_usufruitier < age_max_exclu:
            return part
    return _AU_DELA


def part_nue_propriete_pct(age_usufruitier: int | None) -> float | None:
    """La part de la nue-propriété : le complément exact à 100."""
    usufruit = part_usufruit_pct(age_usufruitier)
    if usufruit is None:
        return None
    return 100.0 - usufruit
