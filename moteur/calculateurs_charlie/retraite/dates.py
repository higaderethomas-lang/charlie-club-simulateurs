"""Les dates d'une retraite : un âge atteint, le premier départ possible, les trimestres
qui restent à valider. Arithmétique calendaire seule, aucun barème.

UN ÂGE SE COMPTE EN ANS ET EN MOIS. L'âge légal d'une génération s'écrit « 62 ans et
9 mois » : il s'ajoute à la date de naissance mois par mois (un 31 janvier plus un mois
tombe le dernier jour de février), jamais en jours ni en fractions d'année.

LA PENSION PREND EFFET UN PREMIER DU MOIS (art. R351-37 du code de la sécurité sociale) :
au plus tôt le premier jour du mois qui suit l'âge atteint. Un assuré né le premier d'un
mois atteint son âge ce jour-là, et le premier départ possible est ce même jour.
"""

from __future__ import annotations

import calendar
from datetime import date


def ajouter_mois(jour: date, mois: int) -> date:
    """`jour` plus `mois` mois civils ; un jour qui n'existe pas dans le mois d'arrivée
    devient le dernier jour de ce mois."""
    total = jour.year * 12 + (jour.month - 1) + mois
    annee, mois_index = divmod(total, 12)
    dernier = calendar.monthrange(annee, mois_index + 1)[1]
    return date(annee, mois_index + 1, min(jour.day, dernier))


def date_d_age(naissance: date, ans: int, mois: int = 0) -> date:
    """Le jour où l'âge `ans` et `mois` est atteint."""
    return ajouter_mois(naissance, ans * 12 + mois)


def premier_du_mois_suivant(jour: date) -> date:
    """Le premier jour du mois qui suit `jour`, ou `jour` lui-même s'il est un premier."""
    if jour.day == 1:
        return jour
    return ajouter_mois(date(jour.year, jour.month, 1), 1)


def premier_depart(naissance: date, ans: int, mois: int = 0) -> date:
    """Le premier départ possible à cet âge : un premier du mois, l'âge atteint."""
    return premier_du_mois_suivant(date_d_age(naissance, ans, mois))


def age_a(naissance: date, jour: date) -> tuple[int, int]:
    """(ans, mois) révolus à `jour`."""
    mois = (jour.year - naissance.year) * 12 + (jour.month - naissance.month)
    if jour.day < naissance.day and not (
        # né un 31, le dernier jour d'un mois plus court compte le mois entier
        jour.day == calendar.monthrange(jour.year, jour.month)[1]
    ):
        mois -= 1
    return divmod(max(mois, 0), 12)


def mois_entre(debut: date, fin: date) -> int:
    """Mois civils entiers de `debut` à `fin` (deux premiers du mois en pratique)."""
    return (fin.year - debut.year) * 12 + (fin.month - debut.month)


def age_en_mots(ans: int, mois: int) -> str:
    """« 62 ans », « 62 ans et 9 mois »."""
    if mois == 0:
        return f"{ans} ans"
    return f"{ans} ans et {mois} mois"


def trimestres_civils_entre(debut: date, fin: date) -> int:
    """Les trimestres CIVILS entiers écoulés de `debut` (inclus) à `fin` (exclu).

    C'est la borne basse des trimestres qu'une activité continue valide : au régime
    général, un trimestre se valide par tranche de 150 heures de SMIC de salaire, quatre
    au plus par année civile ; un salaire au-dessus de 600 heures de SMIC par an valide
    ses quatre trimestres avant la fin de l'année. Compter les trimestres civils écoulés
    ne surestime donc jamais une année de départ."""
    if fin <= debut:
        return 0
    mois = mois_entre(date(debut.year, debut.month, 1), date(fin.year, fin.month, 1))
    return max(0, mois // 3)
