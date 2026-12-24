"""Ce qu'un journal peut garder d'une erreur : jamais son message, qui peut citer un client."""

from __future__ import annotations

from pathlib import Path


def type_et_lieu(erreur: BaseException) -> str:
    """« TypeError, credit.py ligne 42 » : assez pour retrouver l'erreur, rien de la saisie."""
    trace = erreur.__traceback__
    if trace is None:
        return type(erreur).__name__
    while trace.tb_next:
        trace = trace.tb_next
    fichier = Path(trace.tb_frame.f_code.co_filename).name
    return f"{type(erreur).__name__}, {fichier} ligne {trace.tb_lineno}"
