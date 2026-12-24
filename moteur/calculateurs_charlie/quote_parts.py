"""La quote-part d'un associé dans une société, et le total des parts."""

from __future__ import annotations


def champ_associe(ligne, cle: str):
    """Un champ d'une ligne d'associé ou de dirigeant, `dict` ou modèle."""
    if isinstance(ligne, dict):
        return ligne.get(cle)
    return getattr(ligne, cle, None)


def quote_part_associe(associe, total_parts: float) -> float | None:
    """La quote-part de l'associé, en pourcentage, ou None. Deux sources : le pourcentage écrit aux
    statuts, ou le nombre de parts rapporté au total.
    """
    brut = champ_associe(associe, "pourcentage")
    if brut is not None:
        try:
            return float(brut)
        except (TypeError, ValueError):
            pass
    parts = champ_associe(associe, "parts")
    if parts is None or not total_parts:
        return None
    try:
        return float(parts) * 100 / total_parts
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def total_parts(associes) -> float:
    total = 0.0
    for associe in associes or []:
        try:
            total += float(champ_associe(associe, "parts") or 0)
        except (TypeError, ValueError):
            continue
    return total
