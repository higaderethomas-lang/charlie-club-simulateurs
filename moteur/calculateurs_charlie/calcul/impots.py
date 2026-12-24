"""Impôts : revenu, prélèvement forfaitaire, fortune immobilière."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.diagnostic_ir import calculer_depuis_parametres
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_flat_tax,
    presenter_ifi,
    presenter_impot_revenu,
)
from calculateurs_charlie.calcul.controles import ANNEE_PRELEVEMENTS
from calculateurs_charlie.calcul.saisie import (
    CalculRefuse,
    lire_booleen,
    lire_entier,
    lire_nombre,
    lire_texte,
    liste_ou,
    millesime_impot,
    parts_du_foyer,
    refus_du_foyer_fiscal,
)
from calculateurs_charlie.fiscalite.flat_tax import comparer_flat_tax_bareme
from calculateurs_charlie.fiscalite.ifi import calculer_ifi, millesimes_ifi
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.fiscalite.quotient_familial import Composition, quotient_familial


def calcul_impot_revenu(p: dict) -> Presentation:
    """L'impôt au barème, du revenu net imposable au solde (articles 193 à 197 du CGI)."""
    annee = millesime_impot(lire_entier(p, "annee_revenus"))
    parts, situation = parts_du_foyer(p)
    composition = None
    # Case T : la part du parent isolé a son propre plafond de quotient familial.
    if lire_booleen(p, "parent_isole"):
        if situation != "celibataire":
            raise CalculRefuse(
                "La case parent isolé vaut pour une personne seule : choisissez "
                "« Célibataire » ou décochez la case."
            )
        composition = Composition(
            situation="celibataire", enfants=lire_entier(p, "enfants") or 0, parent_isole=True
        )
        qf = quotient_familial(composition, annee)
        if qf is None:
            raise CalculRefuse(f"La case parent isolé n'est pas chargée pour les revenus {annee}.")
        saisies = lire_nombre(p, "nombre_parts")
        parts = qf.parts if saisies is None else saisies
    r = calculer_impot_revenu(
        revenu_imposable=lire_nombre(p, "revenu_imposable"),
        nombre_parts=parts,
        annee_revenus=annee,
        situation=situation,
        domicile=lire_texte(p, "domicile"),
        reductions=lire_nombre(p, "reductions"),
        credits=lire_nombre(p, "credits"),
        prelevement_verse=lire_nombre(p, "prelevement_verse"),
        composition=composition,
    )
    if r is None and composition is not None:
        raise CalculRefuse(
            "Le nombre de parts saisi ne correspond pas à un parent isolé avec ces enfants "
            f"({qf.parts:g} parts) : videz-le ou corrigez-le."
        )
    if r is None:
        raise refus_du_foyer_fiscal(p, parts, situation)
    return presenter_impot_revenu(r, parent_isole=composition is not None)


def calcul_diagnostic_ir(p: dict) -> Presentation:
    """L'impôt sur le revenu à partir des revenus de chaque catégorie."""
    presentation, motif = calculer_depuis_parametres(p)
    if presentation is None:
        raise CalculRefuse(motif or "Le diagnostic n'a pas abouti.")
    return presentation


def calcul_flat_tax(p: dict) -> Presentation:
    """Le prélèvement forfaitaire unique comparé à l'option pour le barème."""
    annee = millesime_impot(lire_entier(p, "annee_revenus"))
    parts, situation = parts_du_foyer(p)
    r = comparer_flat_tax_bareme(
        montant=lire_nombre(p, "montant"),
        nature=lire_texte(p, "nature"),
        revenu_imposable=lire_nombre(p, "revenu_imposable"),
        nombre_parts=parts,
        situation=situation,
        annee_revenus=annee,
        domicile=lire_texte(p, "domicile"),
        annee_ps=lire_entier(p, ANNEE_PRELEVEMENTS),
    )
    if r is None:
        raise CalculRefuse(
            "Il manque le montant, sa nature (dividendes, plus-value, intérêts), "
            "le revenu imposable du foyer ou sa composition."
        )
    return presenter_flat_tax(r)


# Un seul de ces actifs compose le patrimoine taxable ; il remplace alors le net d'un bloc.
_ACTIFS_IFI = (
    "residence_principale",
    "autres_biens",
    "scpi_opci",
    "parts_societes",
    "uc_immobilieres",
    "bois_forets",
    "biens_ruraux_bail_long",
    "parts_gfa",
    "biens_professionnels",
    "demembrement_968_pleine_propriete",
)
_NOMBRES_IFI = _ACTIFS_IFI + (
    "dettes",
    "revenus_annee_precedente",
    "impots_annee_precedente",
    "scpi_opci_coefficient_pct",
    "parts_societes_coefficient_pct",
    "uc_immobilieres_coefficient_pct",
    "pret_in_fine_montant",
    "pret_familial",
    "dons",
    "impots_etrangers",
)


def calcul_ifi(p: dict) -> Presentation:
    """L'impôt sur la fortune immobilière et son plafonnement (articles 964 à 983 du CGI)."""
    net = lire_nombre(p, "patrimoine_net_taxable")
    nombres = {cle: lire_nombre(p, cle) for cle in _NOMBRES_IFI}
    if net is not None and any(nombres[c] is not None for c in _ACTIFS_IFI):
        raise CalculRefuse(
            "Le patrimoine net taxable et le détail de l'actif sont remplis tous les deux : "
            "gardez l'un ou l'autre."
        )
    annee = lire_entier(p, "annee")
    if annee is not None and annee not in millesimes_ifi():
        connus = millesimes_ifi()
        raise CalculRefuse(f"Barème IFI {annee} non chargé : choisissez {liste_ou(connus)}.")
    if nombres["pret_in_fine_montant"] is not None and (
        lire_entier(p, "pret_in_fine_duree_ans") is None
        or lire_entier(p, "pret_in_fine_ecoule_ans") is None
    ):
        raise CalculRefuse("Saisissez la durée totale et les années écoulées du prêt in fine.")
    if nombres["demembrement_968_pleine_propriete"] is not None and (
        lire_texte(p, "demembrement_968_droit") is None
        or lire_entier(p, "age_usufruitier_968") is None
    ):
        raise CalculRefuse("Saisissez le droit détenu et l'âge de l'usufruitier.")
    r = calculer_ifi(
        patrimoine_net_taxable=net,
        annee=annee,
        pret_in_fine_duree_ans=lire_entier(p, "pret_in_fine_duree_ans"),
        pret_in_fine_ecoule_ans=lire_entier(p, "pret_in_fine_ecoule_ans"),
        pret_familial_normal=lire_booleen(p, "pret_familial_normal") or False,
        dettes_hors_objectif_fiscal=lire_booleen(p, "dettes_hors_objectif_fiscal") or False,
        demembrement_968_droit=lire_texte(p, "demembrement_968_droit"),
        age_usufruitier_968=lire_entier(p, "age_usufruitier_968"),
        non_resident=lire_booleen(p, "non_resident") or False,
        **nombres,
    )
    if r is None:
        rien = net is None and not any(nombres[c] is not None for c in _ACTIFS_IFI)
        raise CalculRefuse(
            "Il manque le patrimoine net taxable ou au moins un actif."
            if rien
            else "Montant négatif ou coefficient hors de 0 à 100 % : corrigez-le."
        )
    return presenter_ifi(r)
