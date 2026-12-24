"""Les constantes du Pinel lues sur la fiche d'un foyer : les dispositifs, la durée d'engagement.

La réduction se calcule dans `fiscalite.pinel`, le plafonnement global des niches (art. 200-0 A
du CGI) dans `fiscalite.reductions_credits`.
"""

from __future__ import annotations

DISPOSITIFS_PINEL = {"pinel": False, "pinel_plus": False, "pinel_outre_mer": True}
ENGAGEMENT_PAR_DEFAUT_ANS = 6
