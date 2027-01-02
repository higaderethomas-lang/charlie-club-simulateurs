"""Barème de l'impôt sur le revenu, par millésime, et la tranche marginale du foyer. Ce module rend
la TRANCHE du barème dans laquelle tombe le quotient familial (revenu net imposable / nombre de
parts). C'est la définition du TMI : la décote, les réductions et les crédits d'impôt changent le
MONTANT de l'impôt, pas la tranche. LE PLAFONNEMENT DU QUOTIENT FAMILIAL, LUI, LA CHANGE : sous
plafonnement, l'impôt vaut celui des parts de base moins un avantage fixe, et l'euro suivant se
taxe à la tranche des parts de base. Ce cas se calcule dans
`impot_revenu.tranche_marginale_du_foyer`, qui a besoin de la situation et des enfants ; ce
module, qui ne les connaît pas, rend la tranche du quotient. Il ne calcule PAS l'impôt dû.

DEUX PIÈGES :

- **le RFR n'est pas l'assiette**. C'est le revenu net IMPOSABLE qui entre au barème. Les
  confondre gonfle le quotient et fait sauter une tranche à des foyers qui n'y sont pas ;
- **un millésime absent de la table ne se devine pas**. Les seuils sont revalorisés chaque année
  par la loi de finances ; les extrapoler produirait une tranche fausse et invérifiable.
  `tranche_marginale` rend alors None.

TENIR CETTE TABLE À JOUR. Une ligne par millésime de REVENUS (l'année des revenus, pas celle de
l'avis : un avis 2025 porte les revenus 2024). Source : article 197 du CGI, tel que la loi de
finances de l'année suivante le fixe.
"""

from __future__ import annotations

# Seuils SUPÉRIEURS de chaque tranche, en euros de quotient familial, et le taux qui
# s'y applique. Le dernier taux vaut au-delà du dernier seuil.
#
# Millésimes vérifiés au texte. Le suivant n'est PAS extrapolé : sans sa ligne ici, le
# TMI reste vide plutôt que faux.
BAREMES: dict[int, tuple[tuple[float | None, float], ...]] = {
    2022: ((10_777, 0.0), (27_478, 11.0), (78_570, 30.0), (168_994, 41.0), (None, 45.0)),
    2023: ((11_294, 0.0), (28_797, 11.0), (82_341, 30.0), (177_106, 41.0), (None, 45.0)),
    2024: ((11_497, 0.0), (29_315, 11.0), (83_823, 30.0), (180_294, 41.0), (None, 45.0)),
    # LF 2026 (loi 2026-103 du 19/02/2026), vérifié sur l'art. 197.
    2025: ((11_600, 0.0), (29_579, 11.0), (84_577, 30.0), (181_917, 41.0), (None, 45.0)),
    # LF 2027 (loi n° 2026-1330 du 30/12/2026, art. 2, JO du 31), lu au JO le 2027-01-02.
    2026: ((11_855, 0.0), (30_230, 11.0), (86_438, 30.0), (185_919, 41.0), (None, 45.0)),
}


def tranche_marginale(
    revenu_imposable: float | None,
    nombre_parts: float | None,
    annee_revenus: int | None,
) -> float | None:
    """Le TMI du foyer, en pourcentage, ou None si l'un des trois manque.

    Un revenu sans son année ne dit pas quel barème lui appliquer, et un foyer sans nombre de
    parts n'a pas de quotient familial. Un revenu imposable nul rend 0 %.
    """
    if revenu_imposable is None or nombre_parts is None or annee_revenus is None:
        return None
    bareme = BAREMES.get(annee_revenus)
    if bareme is None or nombre_parts <= 0 or revenu_imposable < 0:
        return None

    quotient = revenu_imposable / nombre_parts
    for plafond, taux in bareme:
        if plafond is None or quotient <= plafond:
            return taux
    return bareme[-1][1]
