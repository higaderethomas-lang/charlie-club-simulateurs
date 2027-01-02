"""Prélèvements sociaux sur les revenus du capital, par millésime ET par assiette.

LA RUPTURE DE 2026. Jusqu'aux faits générateurs 2024, un taux unique : 17,2 % (CSG 9,2 + CRDS 0,5
+ solidarité 7,5, décomposition en vigueur depuis 2019). La LFSS 2026 (loi 2025-1403, art. 12)
porte la CSG capital à 10,6 % - total 18,6 % - avec DEUX subtilités (vérifiées au texte le
2026-09-11) :

1. LES DÉROGATIONS : assurance-vie, PEL, CEL, PEP, revenus fonciers et plus-values immobilières
RESTENT à 17,2 % (art. L136-8 CSS) ;
2. LA RÉTROACTIVITÉ : la hausse frappe les REVENUS DU PATRIMOINE (art. L136-6, recouvrés par voie
de rôle : plus-values mobilières, BIC non professionnels) dès les revenus 2025, mais les PRODUITS
DE PLACEMENT (art. L136-7, prélevés à la source : dividendes, intérêts) seulement aux faits
générateurs 2026. Une plus-value de cession réalisée en 2025 est donc à 18,6 %, un dividende perçu
en 2025 à 17,2 %.

D'où DEUX assiettes là où le langage courant dit « capital » :
- `placement` : dividendes, intérêts, tout ce qui est prélevé à la source ;
- `patrimoine` : plus-values mobilières, BIC non professionnels, tout ce qui passe par le rôle.

L'assiette est une LISTE FERMÉE : demander un taux pour une assiette inconnue rend None, jamais un
cas voisin.
"""

from __future__ import annotations

ASSIETTES = (
    "placement",         # dividendes, intérêts (produits de placement, L136-7)
    "patrimoine",        # PV mobilières, BIC non pro (revenus du patrimoine, L136-6)
    "assurance_vie",
    "revenus_fonciers",
    "pv_immobiliere",
)

# millésime (année du fait générateur ou des revenus) -> assiette -> taux en %.
_TAUX: dict[int, dict[str, float]] = {
    **{
        annee: {a: 17.2 for a in ASSIETTES}
        for annee in range(2019, 2025)
    },
    2025: {
        "placement": 17.2,
        "patrimoine": 18.6,  # rétroactivité de l'art. 12 LFSS 2026
        "assurance_vie": 17.2,
        "revenus_fonciers": 17.2,
        "pv_immobiliere": 17.2,
    },
    # 2027 : aucune des deux lois du 30 décembre 2026 (finances n° 2026-1330, financement de la
    # sécurité sociale n° 2026-1331) ne change ces taux ; service-public F2329, vérifiée le
    # 01/01/2027 ; lu le 2027-01-02.
    **{
        annee: {
            "placement": 18.6,
            "patrimoine": 18.6,
            "assurance_vie": 17.2,
            "revenus_fonciers": 17.2,
            "pv_immobiliere": 17.2,
        }
        for annee in (2026, 2027)
    },
}


def taux_prelevements_sociaux(annee: int | None, assiette: str | None) -> float | None:
    """Le taux global en %, ou None : millésime ou assiette inconnus ne se devinent pas."""
    if annee is None or assiette not in ASSIETTES:
        return None
    par_assiette = _TAUX.get(annee)
    if par_assiette is None:
        return None
    return par_assiette[assiette]


def millesimes_prelevements() -> tuple[int, ...]:
    return tuple(sorted(_TAUX))
