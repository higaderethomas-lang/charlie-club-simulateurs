"""Les règles qui cherchent les pistes, un fichier par thème.

Une règle est une fonction décorée par `@regle`. Elle rend des pistes (`yield r.piste(...)`), ou dit
pourquoi elle n'en rend pas : `raise Manque(...)` s'il manque une réponse, `raise Non(...)` si le
client n'est pas concerné. Le décorateur porte le principe et sa référence.
"""

from . import dirigeant, epargne, immobilier, impots, pieges, protection, retraite, transmission  # noqa: F401
from .socle import REGLES  # noqa: F401
