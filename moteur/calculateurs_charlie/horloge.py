"""La date du jour des calculs, lue à un seul endroit.

Un calcul qui dépend du jour (un âge, un taux d'usure en vigueur, une ancienneté) accepte
en général un paramètre `jour`. Quand l'appelant ne le donne pas, il lit `aujourd_hui()`.
Pour rejouer un calcul à une date fixe, on installe une horloge le temps d'un bloc :

    with horloge_temporaire(lambda: date(2026, 1, 15)):
        ...
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date

# Une variable de contexte et non une variable globale : deux requêtes servies en même
# temps par une API peuvent calculer chacune à sa date.
_HORLOGE: ContextVar[Callable[[], date] | None] = ContextVar("horloge", default=None)


def aujourd_hui() -> date:
    """La date de l'horloge installée, ou celle de la machine."""
    horloge = _HORLOGE.get()
    return horloge() if horloge is not None else date.today()


@contextmanager
def horloge_temporaire(horloge: Callable[[], date] | None) -> Iterator[None]:
    """Installe une horloge le temps du bloc, puis remet la précédente. None : la machine."""
    jeton = _HORLOGE.set(horloge)
    try:
        yield
    finally:
        _HORLOGE.reset(jeton)
