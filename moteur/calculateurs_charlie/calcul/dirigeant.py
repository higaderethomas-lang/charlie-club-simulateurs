"""Dirigeant et entreprise : rémunération, statuts, cession de titres.

Les cotisations sociales viennent du moteur public de l'URSSAF, jamais de taux recopiés ici.
"""

from __future__ import annotations

import logging

from calculateurs_charlie import moteur_social
from calculateurs_charlie.boite_a_outils.dirigeant import (
    MoteurSocialIndisponible,
    calculer_remuneration_dirigeant,
)
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_cession_titres,
    presenter_remuneration_dirigeant,
)
from calculateurs_charlie.boite_a_outils.presentation_statuts import presenter_statuts_dirigeant
from calculateurs_charlie.boite_a_outils.statuts_dirigeant import comparer_statuts_dirigeant
from calculateurs_charlie.calcul.saisie import (
    CalculRefuse,
    enumerer,
    lire_booleen,
    lire_entier,
    lire_nombre,
    lire_texte,
    parts_du_foyer,
)
from calculateurs_charlie.erreurs import type_et_lieu
from calculateurs_charlie.fiscalite.cession_titres import (
    calculer_cession_titres,
    millesimes_cession,
)
from calculateurs_charlie.horloge import aujourd_hui

logger = logging.getLogger(__name__)


MOTEUR_URSSAF_INDISPONIBLE = (
    "Moteur URSSAF indisponible : lancez l'application pour ce calculateur."
)


def calcul_remuneration_dirigeant(p: dict) -> Presentation:
    """La rémunération ou les dividendes d'un dirigeant."""
    parts, situation = parts_du_foyer(p)
    try:
        r, motif = calculer_remuneration_dirigeant(
            statut=lire_texte(p, "statut"),
            resultat_avant_remuneration=lire_nombre(p, "resultat_avant_remuneration"),
            cout_remuneration=lire_nombre(p, "cout_remuneration"),
            annee=lire_entier(p, "annee"),
            nombre_parts=parts,
            situation=situation,
            evaluateur=moteur_social.evaluer,
            part_distribuee_pct=lire_nombre(p, "part_distribuee_pct"),
            autres_revenus_imposables=lire_nombre(p, "autres_revenus_imposables"),
            domicile=lire_texte(p, "domicile"),
            taux_reduit=lire_booleen(p, "sans_taux_reduit") is not True,
            activite=lire_texte(p, "activite"),
            base_dividendes=lire_nombre(p, "base_dividendes"),
            anciennete_activite=lire_texte(p, "anciennete_activite"),
            reserve_minimum=lire_nombre(p, "reserve_minimum"),
            remuneration_minimum=lire_nombre(p, "remuneration_minimum"),
            trimestres_minimum=lire_entier(p, "trimestres_minimum"),
        )
    except MoteurSocialIndisponible as exc:
        logger.warning("moteur URSSAF indisponible (%s)", type_et_lieu(exc))
        raise CalculRefuse(MOTEUR_URSSAF_INDISPONIBLE) from exc
    if r is None:
        raise CalculRefuse(motif)
    return presenter_remuneration_dirigeant(r)


def calcul_comparaison_statuts(p: dict) -> Presentation:
    """Les statuts du dirigeant comparés sur le même résultat."""
    parts, situation = parts_du_foyer(p)
    try:
        r, motif = comparer_statuts_dirigeant(
            resultat_avant_remuneration=lire_nombre(p, "resultat_avant_remuneration"),
            annee=lire_entier(p, "annee"),
            nombre_parts=parts,
            situation=situation,
            evaluateur=moteur_social.evaluer,
            profession=lire_texte(p, "profession"),
            secteur_medecin=lire_texte(p, "secteur_medecin"),
            part_distribuee_pct=lire_nombre(p, "part_distribuee_pct"),
            autres_revenus_imposables=lire_nombre(p, "autres_revenus_imposables"),
            domicile=lire_texte(p, "domicile"),
            taux_reduit=lire_booleen(p, "sans_taux_reduit") is not True,
            base_dividendes=lire_nombre(p, "base_dividendes"),
            benefice_net_precedent=lire_nombre(p, "benefice_net_precedent"),
            anciennete_activite=lire_texte(p, "anciennete_activite"),
            statut_actuel=lire_texte(p, "statut_actuel"),
            cout_remuneration_actuel=lire_nombre(p, "cout_remuneration_actuel"),
            reserve_minimum=lire_nombre(p, "reserve_minimum"),
            remuneration_minimum=lire_nombre(p, "remuneration_minimum"),
            trimestres_minimum=lire_entier(p, "trimestres_minimum"),
            pension_minimum_mois=lire_nombre(p, "pension_minimum_mois"),
            annee_naissance=lire_entier(p, "annee_naissance"),
            annee_debut_activite=lire_entier(p, "annee_debut_activite"),
            revenu_debut_activite=lire_nombre(p, "revenu_debut_activite"),
            evolution_revenu_pct=lire_nombre(p, "evolution_revenu_pct"),
            age_depart=lire_entier(p, "age_depart"),
            enfants=lire_entier(p, "enfants"),
            rendement_epargne_pct=lire_nombre(p, "rendement_epargne_pct"),
            jour=aujourd_hui(),
        )
    except MoteurSocialIndisponible as exc:
        logger.warning("moteur URSSAF indisponible (%s)", type_et_lieu(exc))
        raise CalculRefuse(MOTEUR_URSSAF_INDISPONIBLE) from exc
    if r is None:
        raise CalculRefuse(motif)
    return presenter_statuts_dirigeant(r)


def _millesime_cession(annee: int | None) -> int:
    """L'année si le barème, les prélèvements sociaux et la CEHR sont chargés, sinon un refus."""
    connus = millesimes_cession()
    if annee is None or annee not in connus:
        raise CalculRefuse(
            f"L'année de la cession doit porter un millésime complet "
            f"(barème, prélèvements sociaux et CEHR) : "
            f"{', '.join(str(a) for a in connus)}."
        )
    return annee


def calcul_cession_titres(p: dict) -> Presentation:
    """La cession de titres au forfait et au barème (articles 150-0 A à 150-0 D ter du CGI)."""
    annee = _millesime_cession(lire_entier(p, "annee_cession"))
    parts, situation = parts_du_foyer(p)
    r = calculer_cession_titres(
        prix_cession=lire_nombre(p, "prix_cession"),
        prix_acquisition=lire_nombre(p, "prix_acquisition"),
        frais_cession=lire_nombre(p, "frais_cession") or 0.0,
        moins_values_imputables=lire_nombre(p, "moins_values_imputables") or 0.0,
        titres_acquis_avant_2018=lire_booleen(p, "titres_acquis_avant_2018") or False,
        duree_detention_ans=lire_entier(p, "duree_detention_ans"),
        abattement_renforce=lire_booleen(p, "abattement_renforce") or False,
        dirigeant_retraite=lire_booleen(p, "dirigeant_retraite") or False,
        abattement_fixe_majore=lire_booleen(p, "abattement_fixe_majore") or False,
        abattement_fixe_deja_consomme=lire_nombre(p, "abattement_fixe_deja_consomme") or 0.0,
        revenu_imposable=lire_nombre(p, "revenu_imposable"),
        nombre_parts=parts,
        situation=situation,
        enfants=lire_entier(p, "enfants") or 0,
        annee_cession=annee,
        plus_value_exceptionnelle=lire_booleen(p, "plus_value_exceptionnelle") or False,
        nature_titres=lire_texte(p, "nature_titres") or "parts_sociales",
        parts_cedees=lire_entier(p, "parts_cedees"),
        parts_totales=lire_entier(p, "parts_totales"),
        domicile=lire_texte(p, "domicile"),
    )
    if r is None:
        manquants = [
            libelle
            for libelle, valeur in (
                ("le prix de cession", lire_nombre(p, "prix_cession")),
                ("le prix ou la valeur d'acquisition", lire_nombre(p, "prix_acquisition")),
                ("le revenu net imposable du foyer", lire_nombre(p, "revenu_imposable")),
                ("la situation du foyer", situation or parts),
            )
            if valeur is None
        ]
        if manquants:
            raise CalculRefuse(f"Il manque {enumerer(manquants)} pour chiffrer cette cession.")
        raise CalculRefuse(
            "Cette cession dégage une moins-value : rien à imposer, elle se reporte "
            "dix ans sur les plus-values de même nature."
        )
    return presenter_cession_titres(r)
