"""Le point d'entrée des calculateurs : une clé et des paramètres, un résultat ou un refus.

    from calculateurs_charlie.calcul import calculer

    calculer("droit_partage", {"actif_net_partage": 420_000, "nature": "divorce_pacs"})

Les paramètres de chaque clé sont décrits dans `boite_a_outils.catalogue`. Un module par famille
lit la saisie, appelle le moteur et présente le résultat ; `saisie` porte les lectures communes et
`controles` les bornes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict, replace
from datetime import date

from calculateurs_charlie.boite_a_outils import calculs_epargne
from calculateurs_charlie.boite_a_outils.outils import refus_des_parametres
from calculateurs_charlie.boite_a_outils.presentation import Presentation, avec_notes_internes
from calculateurs_charlie.boite_a_outils.references import avec_references
from calculateurs_charlie.calcul import (
    budget,
    credit,
    dirigeant,
    epargne,
    immobilier,
    impots,
    prevoyance,
    retraite,
    transmission,
)
from calculateurs_charlie.calcul.controles import (
    au_dernier_millesime_publie,
    refus_d_un_negatif,
    refus_d_une_annee,
    refus_hors_bornes,
)
from calculateurs_charlie.calcul.saisie import CalculRefuse, parts_contredites
from calculateurs_charlie.erreurs import type_et_lieu
from calculateurs_charlie.horloge import aujourd_hui, horloge_temporaire

__all__ = ["CALCULS", "CalculRefuse", "calculer"]

logger = logging.getLogger(__name__)

CALCULS: dict[str, Callable[[dict], Presentation]] = {
    "budget": budget.calcul_budget,
    "projection_patrimoine": budget.calcul_projection,
    "impot_revenu": impots.calcul_impot_revenu,
    "diagnostic_ir": impots.calcul_diagnostic_ir,
    "flat_tax_vs_bareme": impots.calcul_flat_tax,
    "ifi": impots.calcul_ifi,
    "epargne": epargne.avec_refus_du_formulaire(calculs_epargne.calcul_epargne),
    "comparaison_enveloppes": epargne.avec_refus_du_formulaire(epargne.calcul_enveloppes),
    "assurance_vie": epargne.avec_refus_du_formulaire(epargne.calcul_assurance_vie),
    "rachat_assurance_vie": epargne.avec_refus_du_formulaire(epargne.calcul_rachat_av),
    "per_deduction": epargne.calcul_per,
    "per_sortie": epargne.avec_refus_du_formulaire(calculs_epargne.calcul_per_sortie),
    "rente_retraite": epargne.calcul_rente,
    "rente_viagere": epargne.calcul_rente_viagere,
    "diagnostic_retraite": retraite.calcul_diagnostic_retraite,
    "rachat_trimestres": retraite.calcul_rachat_trimestres,
    "diagnostic_prevoyance": prevoyance.calcul_diagnostic_prevoyance,
    "credit": credit.calcul_credit,
    "tableau_amortissement": credit.calcul_amortissement,
    "pret_relais": credit.calcul_relais,
    "lissage_prets": credit.calcul_lissage,
    "capacite_acquisition": credit.calcul_capacite_acquisition,
    "frais_notaire": immobilier.calcul_frais_notaire,
    "investissement_locatif": immobilier.calcul_locatif,
    "revenus_fonciers": immobilier.calcul_foncier,
    "lmnp": immobilier.calcul_lmnp,
    "societe_civile": immobilier.calcul_societe_civile,
    "plus_value_immobiliere": immobilier.calcul_pv_immo,
    "remuneration_dirigeant": dirigeant.calcul_remuneration_dirigeant,
    "comparaison_statuts_dirigeant": dirigeant.calcul_comparaison_statuts,
    "cession_titres": dirigeant.calcul_cession_titres,
    "succession": transmission.calcul_succession,
    "diagnostic_succession": transmission.calcul_diagnostic_succession,
    "donation": transmission.calcul_donation,
    "demembrement": transmission.calcul_demembrement,
    "droit_partage": transmission.calcul_droit_partage,
}


def _presenter(cle: str, parametres: dict) -> Presentation:
    """Valide la saisie, calcule, puis ajoute les notes communes. Lève `CalculRefuse`."""
    motif = refus_des_parametres(cle, parametres)
    if motif:
        raise CalculRefuse(motif)
    refus = refus_hors_bornes(cle, parametres) or refus_d_un_negatif(cle, parametres)
    if refus is not None:
        raise refus
    p, notes = au_dernier_millesime_publie(cle, parametres)
    try:
        presentation = CALCULS[cle](p)
    except (ArithmeticError, ValueError) as exc:
        refus = refus_d_une_annee(cle, parametres)
        if refus is not None:
            raise refus from exc
        raise
    if notes:
        autres = (h for h in presentation.hypotheses if h not in notes)
        presentation = replace(presentation, hypotheses=(*notes, *autres))
    contredites = parts_contredites(p)
    if contredites:
        presentation = avec_notes_internes(presentation, (contredites,))
    return avec_references(presentation, cle, p, aujourd_hui())


def calculer(cle: str, parametres: dict, *, jour: date | None = None) -> dict:
    """Le résultat d'un calculateur du catalogue, ou son refus. Ne lève jamais sur une saisie.

    `jour` fixe la date du calcul (âges, barèmes en vigueur) ; sans lui, c'est la date du jour.

    Résultat : `{"calculateur": cle, "kpis": ..., "lecture": ..., "hypotheses": ..., ...}`, les
    champs de `Presentation`. Refus : `{"calculateur": cle, "refus": motif}`, le motif en français.
    """
    if not isinstance(cle, str) or cle not in CALCULS:
        return {"calculateur": cle, "refus": "Calculateur inconnu."}
    try:
        with horloge_temporaire(lambda: jour) if jour is not None else nullcontext():
            return {"calculateur": cle, **asdict(_presenter(cle, parametres))}
    except CalculRefuse as refus:
        motif = refus.motif
    except (ArithmeticError, ValueError) as exc:
        logger.warning("calculateur %s : saisie que le calcul ne supporte pas (%s)", cle, type_et_lieu(exc))
        motif = (
            "Ce calcul n'aboutit pas avec ces valeurs : vérifiez les montants, les "
            "taux, les durées et les années."
        )
    except Exception as exc:
        # Un défaut du code, pas de la saisie : l'appelant reçoit un refus, le journal en dit l'endroit.
        logger.error("calculateur %s : erreur inattendue (%s)", cle, type_et_lieu(exc))
        motif = "Ce calcul a rencontré une erreur inattendue : le journal en donne l'endroit."
    return {"calculateur": cle, "refus": motif}
