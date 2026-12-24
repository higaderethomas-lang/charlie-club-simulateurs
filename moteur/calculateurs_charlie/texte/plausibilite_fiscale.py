"""Plausibilité des rubriques d'un avis d'imposition."""

from __future__ import annotations


def impot_confondu(impot, autres: dict) -> str | None:
    """La rubrique dont l'impôt net a le montant exact, ou None (zéro ne confond rien)."""
    if impot is None or float(impot) == 0:
        return None
    return next(
        (nom for nom, valeur in autres.items() if valeur is not None and float(valeur) == float(impot)),
        None,
    )


# Le revenu fiscal de référence (art. 1417, IV, 1° du CGI) comprend les capitaux mobiliers bruts.
# Il peut être un peu inférieur à ceux-ci par la CSG déductible (6,8 %, au barème) et l'abattement
# des produits d'assurance-vie (art. 125-0 A) : d'où la marge.
MARGE_RCM_SUR_RFR = 1.1
ABATTEMENT_ASSURANCE_VIE_MAX = 9_200.0


def rcm_plausibles(rcm, revenu_fiscal_reference) -> bool:
    """Les revenus de capitaux mobiliers lus tiennent-ils dans le revenu fiscal de référence du même
    avis (marge de la CSG déductible et de l'abattement d'assurance-vie) ?
    """
    try:
        valeur, rfr = float(rcm), float(revenu_fiscal_reference)
    except (TypeError, ValueError):
        return True
    if rfr <= 0:
        return True
    return valeur <= rfr * MARGE_RCM_SUR_RFR + ABATTEMENT_ASSURANCE_VIE_MAX
