"""Épargne : enveloppes, assurance-vie, PER, rentes."""

from __future__ import annotations

import functools

from calculateurs_charlie.boite_a_outils import calculs_epargne
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_per,
    presenter_rente,
    presenter_rente_viagere,
)
from calculateurs_charlie.boite_a_outils.rente import AGE_CIBLE_DEFAUT, calculer_rente
from calculateurs_charlie.calcul.controles import ANNEE_PLAFOND_PER
from calculateurs_charlie.calcul.saisie import (
    CalculRefuse,
    champs_absents,
    enumerer,
    lire_entier,
    lire_nombre,
    lire_refaction,
    lire_texte,
    millesime_impot,
    parts_du_foyer,
    refus_du_foyer_fiscal,
    refus_nomme,
    tmi_facultative,
)
from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction
from calculateurs_charlie.fiscalite.rente_viagere import simuler_rente_viagere
from calculateurs_charlie.horloge import aujourd_hui


def avec_refus_du_formulaire(calcul):
    """Traduit le refus propre aux calculs d'épargne en `CalculRefuse`."""

    @functools.wraps(calcul)
    def appel(p: dict) -> Presentation:
        try:
            return calcul(p)
        except calculs_epargne.RefusCalcul as refus:
            raise CalculRefuse(refus.motif) from refus

    return appel


def calcul_rachat_av(p: dict) -> Presentation:
    """L'imposition d'un rachat d'assurance-vie (article 125-0 A du CGI)."""
    return calculs_epargne.calcul_rachat_av(p, annee_du_jour=aujourd_hui().year)


def calcul_assurance_vie(p: dict) -> Presentation:
    """La valorisation d'un contrat, ses rachats et sa sortie en rente."""
    return calculs_epargne.calcul_assurance_vie(p, annee_du_jour=aujourd_hui().year)


def calcul_enveloppes(p: dict) -> Presentation:
    """La même épargne placée sur un livret, un PEA, un compte-titres, une assurance-vie, un PER."""
    return calculs_epargne.calcul_enveloppes(p, jour=aujourd_hui())


def calcul_per(p: dict) -> Presentation:
    """Le plafond de déduction d'un PER et l'économie d'impôt (article 163 quatervicies du CGI)."""
    annee = millesime_impot(lire_entier(p, "annee_revenus"))
    parts, situation = parts_du_foyer(p)
    statut = lire_texte(p, "statut") or "salarie"
    r = calculer_per_deduction(
        versement=lire_nombre(p, "versement"),
        statut=statut,
        revenus_professionnels=lire_nombre(p, "revenus_professionnels"),
        revenu_imposable=lire_nombre(p, "revenu_imposable"),
        nombre_parts=parts,
        situation=situation,
        annee_revenus=annee,
        plafonds_reportes=lire_nombre(p, "plafonds_reportes") or 0.0,
        domicile=lire_texte(p, "domicile"),
        plafond_avis=lire_nombre(p, "plafond_avis"),
        cotisations_deja_deduites=lire_nombre(p, "cotisations_deja_deduites"),
        plafond_conjoint=lire_nombre(p, "plafond_conjoint"),
        age_souscripteur=lire_entier(p, "age_souscripteur"),
        age_conjoint=lire_entier(p, "age_conjoint"),
        annee_versement=aujourd_hui().year,
        annee_plafond=lire_entier(p, ANNEE_PLAFOND_PER),
        # Un salaire déclaré perd la déduction forfaitaire de 10 % avant le plafond.
        avant_frais_professionnels=statut == "salarie",
    )
    if r is None:
        manque = []
        if not (lire_nombre(p, "versement") or 0) > 0:
            manque.append("le versement")
        if (
            lire_nombre(p, "plafond_avis") is None
            and lire_nombre(p, "revenus_professionnels") is None
        ):
            manque.append("les salaires déclarés ou le bénéfice (ou le plafond de l'avis)")
        if lire_nombre(p, "revenu_imposable") is None:
            manque.append("le revenu imposable du foyer")
        if parts is None:
            manque.append("la composition du foyer (situation et enfants, ou nombre de parts)")
        if manque:
            raise CalculRefuse(f"Il manque {enumerer(manque)}.")
        raise CalculRefuse(
            "Une valeur est hors de ses bornes : montants positifs, et le barème des revenus "
            "de l'année du plafond chargé."
        )
    return presenter_per(r)


def calcul_rente(p: dict) -> Presentation:
    """La rente qu'un capital peut servir jusqu'à un âge cible."""
    # Un âge cible est une convention, pas une espérance de vie.
    age_cible = lire_entier(p, "age_cible")
    r = calculer_rente(
        capital=lire_nombre(p, "capital"),
        age_depart=lire_entier(p, "age_depart"),
        age_cible=AGE_CIBLE_DEFAUT if age_cible is None else age_cible,
        taux_rendement_pct=lire_nombre(p, "taux_rendement_pct"),
        indexation_pct=lire_nombre(p, "indexation_pct") or 0.0,
        mode=lire_texte(p, "mode") or "epuisement",
        # Sans origine du capital ni tranche marginale, la rente reste brute.
        origine_capital=lire_texte(p, "origine_capital"),
        tmi_pct=tmi_facultative(p),
        annee_versement=lire_entier(p, "annee_versement"),
        refaction_outre_mer=lire_refaction(p),
    )
    if r is None:
        raise refus_nomme(
            champs_absents(
                p,
                (
                    ("capital", "le capital"),
                    ("age_depart", "l'âge de départ"),
                    ("taux_rendement_pct", "l'hypothèse de rendement"),
                ),
            ),
            "Âge cible avant l'âge de départ : corrigez-le.",
        )
    return presenter_rente(r)


def calcul_rente_viagere(p: dict) -> Presentation:
    """La fiscalité d'une rente viagère à titre onéreux (article 158, 6 du CGI).

    Deux sens : la rente d'un capital, ou le capital nécessaire à une rente visée. Le taux de
    conversion est celui de l'assureur, jamais supposé.
    """
    annee = millesime_impot(lire_entier(p, "annee_revenus"))
    parts, situation = parts_du_foyer(p)
    rente = lire_nombre(p, "rente_annuelle")
    capital = lire_nombre(p, "capital")
    taux = lire_nombre(p, "taux_conversion_pct")
    age = lire_entier(p, "age_entree_jouissance")
    rente_visee = lire_nombre(p, "rente_visee")
    inverse = lire_texte(p, "sens") == "capital_necessaire" or (
        rente_visee is not None and rente is None and capital is None
    )
    if inverse:
        rente = capital = None
    manquants = []
    if inverse:
        if rente_visee is None:
            manquants.append("la rente annuelle brute visée")
        if taux is None:
            manquants.append("le taux de conversion de l'assureur")
    elif rente is None and (capital is None or taux is None):
        manquants.append(
            "la rente annuelle brute (ou le capital et le taux de conversion de l'assureur)"
        )
    if age is None:
        manquants.append("l'âge au premier versement de la rente")
    # Avec réversion, l'âge retenu dépend du lien (BOI-RSA-PENS-30-20, § 70).
    taux_reversion = lire_nombre(p, "taux_reversion_pct")
    lien = lire_texte(p, "lien_reversataire")
    age_conjoint = lire_entier(p, "age_conjoint_entree_jouissance")
    age_reversion = lire_entier(p, "age_reversataire_reversion")
    sans_reversion = lire_nombre(p, "rente_sans_reversion")
    reversible = taux_reversion is not None and taux_reversion != 0
    if reversible:
        if taux_reversion < 0 or taux_reversion > 100:
            raise CalculRefuse("Le taux de réversion va de 1 à 100 %.")
        if lien is None:
            manquants.append("le bénéficiaire de la réversion")
        elif lien == "conjoint" and age_conjoint is None:
            manquants.append("l'âge du conjoint au premier versement de la rente")
        elif lien not in (None, "conjoint") and age_reversion is None:
            manquants.append("l'âge du bénéficiaire au premier versement de la réversion")
    if manquants:
        raise refus_nomme(manquants, "")
    # À capital égal, une rente réversible est plus basse que la même rente sans réversion.
    if reversible and sans_reversion is not None:
        servie = (
            rente_visee
            if inverse
            else rente
            if rente is not None
            else (capital or 0.0) * (taux or 0.0) / 100.0
        )
        if sans_reversion < servie:
            raise CalculRefuse(
                "La rente sans réversion ne peut pas être inférieure à la rente réversible "
                "de la même proposition."
            )
    r = simuler_rente_viagere(
        rente_annuelle=rente,
        capital=capital,
        taux_conversion_pct=taux,
        age_entree_en_jouissance=age,
        revenu_imposable=lire_nombre(p, "revenu_imposable"),
        nombre_parts=parts,
        situation=situation,
        annee_revenus=annee,
        domicile=lire_texte(p, "domicile"),
        taux_reversion_pct=taux_reversion if reversible else None,
        lien_reversataire=lien if reversible else None,
        age_conjoint_entree_en_jouissance=age_conjoint if reversible else None,
        age_reversataire_a_la_reversion=age_reversion if reversible else None,
        rente_sans_reversion=sans_reversion if reversible else None,
        revenu_imposable_reversataire=(
            lire_nombre(p, "revenu_imposable_reversataire") if reversible else None
        ),
        rente_visee=rente_visee if inverse else None,
    )
    if r is None:
        if inverse and (rente_visee <= 0 or taux <= 0):
            raise CalculRefuse("La rente visée et le taux de conversion doivent être positifs.")
        if not inverse and (
            (rente is not None and rente <= 0) or (rente is None and (capital <= 0 or taux <= 0))
        ):
            raise CalculRefuse(
                "La rente, ou le capital et le taux de conversion, doivent être positifs."
            )
        if age < 0 or any(a is not None and a < 0 for a in (age_conjoint, age_reversion)):
            raise CalculRefuse("Un âge saisi ne peut pas être négatif.")
        revenu_reversataire = lire_nombre(p, "revenu_imposable_reversataire")
        if reversible and revenu_reversataire is not None and revenu_reversataire < 0:
            raise CalculRefuse("Le revenu imposable du bénéficiaire ne peut pas être négatif.")
        raise refus_du_foyer_fiscal(p, parts, situation)
    return presenter_rente_viagere(r)
