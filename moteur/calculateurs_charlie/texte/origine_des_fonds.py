"""L'origine des fonds en texte : la lire en cases et précision, et la composer."""
from __future__ import annotations

import re

from calculateurs_charlie.texte.vocabulaires import ORIGINES_DES_FONDS_TOUTES

_SUITE_ORIGINE = re.compile(r"^(?:\s*[,;]\s*|\s+-\s+)")


def origines_et_precision(texte) -> tuple[list[str], str | None]:
    """(les origines de la liste que le champ porte, dans l'ordre de la liste ; la précision libre
    qui les suit, ou None).
    """
    from calculateurs_charlie.texte.objectifs_catalogue import forme_comparable

    entier = str(texte or "").strip()
    tete, deux_points, queue = entier.partition(":")
    reste = tete.strip() if deux_points else entier
    trouvees: set[str] = set()
    while reste:
        pris = None
        for libelle in sorted(ORIGINES_DES_FONDS_TOUTES, key=len, reverse=True):
            if forme_comparable(reste[: len(libelle)]) != forme_comparable(libelle):
                continue
            suite = reste[len(libelle):]
            if not suite.strip():
                pris, reste = libelle, ""
                break
            separateur = _SUITE_ORIGINE.match(suite)
            if separateur:
                pris, reste = libelle, suite[separateur.end():].strip()
                break
        if pris is None:
            break
        trouvees.add(pris)
    if deux_points:
        if reste.strip():
            return [], (entier or None)
        return [o for o in ORIGINES_DES_FONDS_TOUTES if o in trouvees], (queue.strip() or None)
    return [o for o in ORIGINES_DES_FONDS_TOUTES if o in trouvees], (reste.strip() or None)
