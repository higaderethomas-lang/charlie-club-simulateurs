"""Reconnaître un numéro de sécurité sociale (NIR), pour ne jamais l'enregistrer."""

from __future__ import annotations

import re

_CORPS = r"[1-478]\d{2}(?:0[1-9]|1[0-2]|[2-9]\d)(?:\d{2}|2[AB])\d{6}"
_FORME = re.compile(rf"^({_CORPS})(\d{{2}})$")


def _compact(valeur: str) -> str:
    return re.sub(r"[\s.\-]", "", valeur or "").upper()


def est_un_nir(valeur: str | None) -> bool:
    """Cette valeur est-elle un numéro de sécurité sociale (forme et clé) ?"""
    m = _FORME.match(_compact(valeur or ""))
    if not m:
        return False
    corps = m.group(1).replace("2A", "19").replace("2B", "18")
    return 97 - int(corps) % 97 == int(m.group(2))
