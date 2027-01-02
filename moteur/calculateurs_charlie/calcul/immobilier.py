"""Immobilier : frais, locatif, société civile, plus-value."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.investissement_locatif import (
    simuler_investissement_locatif,
)
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_foncier,
    presenter_frais_notaire,
    presenter_lmnp,
    presenter_pv_immo,
    presenter_societe_civile,
)
from calculateurs_charlie.boite_a_outils.presentation_immobilier import (
    presenter_investissement_locatif,
)
from calculateurs_charlie.calcul.saisie import (
    CalculRefuse,
    champs_absents,
    lire_booleen,
    lire_code_insee,
    lire_departement,
    lire_entier,
    lire_nombre,
    lire_refaction,
    lire_texte,
    lire_tmi,
    millesime_prelevements,
    refus_nomme,
    tmi_obligatoire,
)
from calculateurs_charlie.fiscalite.frais_notaire import calculer_frais_notaire
from calculateurs_charlie.fiscalite.impot_revenu import DOMICILES
from calculateurs_charlie.fiscalite.impot_societes import millesimes_impot_societes
from calculateurs_charlie.fiscalite.lmnp import comparer_regimes_lmnp
from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements
from calculateurs_charlie.fiscalite.revenus_fonciers import comparer_regimes_fonciers
from calculateurs_charlie.fiscalite.societe_civile import comparer_societe_civile


def calcul_frais_notaire(p: dict) -> Presentation:
    """Les frais d'acquisition d'un bien : droits, émoluments, débours."""
    r = calculer_frais_notaire(
        prix=lire_nombre(p, "prix"),
        type_bien=lire_texte(p, "type_bien"),
        taux_departemental_pct=lire_nombre(p, "taux_dmto_pct"),
        departement=lire_departement(p),
        premiere_propriete=lire_booleen(p, "premiere_propriete") is True,
        avec_formalites=lire_booleen(p, "avec_formalites") is not False,
        formalites_et_debours=lire_nombre(p, "formalites_et_debours"),
    )
    if r is None:
        raise refus_nomme(
            champs_absents(p, (("prix", "le prix"), ("type_bien", "le type de bien"))),
            "Taux départemental hors bornes légales (1,20 à 5,00) : corrigez-le.",
        )
    return presenter_frais_notaire(r)


def calcul_locatif(p: dict) -> Presentation:
    """Un investissement locatif sous chaque régime fiscal, jusqu'à la revente."""
    annee = millesime_prelevements(lire_entier(p, "annee_revenus"), "L'année des premiers loyers")
    situation = lire_texte(p, "situation")
    domicile = lire_texte(p, "domicile")
    r = simuler_investissement_locatif(
        prix=lire_nombre(p, "prix"),
        loyer_mensuel=lire_nombre(p, "loyer_mensuel"),
        loyer_mensuel_meuble=lire_nombre(p, "loyer_mensuel_meuble"),
        type_bien=lire_texte(p, "type_bien"),
        frais_acquisition=lire_nombre(p, "frais_acquisition"),
        taux_dmto_pct=lire_nombre(p, "taux_dmto_pct"),
        departement=lire_departement(p),
        travaux=lire_nombre(p, "travaux"),
        travaux_deductibles=lire_booleen(p, "travaux_non_deductibles") is not True,
        renovation_energetique=lire_booleen(p, "renovation_energetique") is True,
        mobilier=lire_nombre(p, "mobilier"),
        apport=lire_nombre(p, "apport"),
        taux_annuel_pct=lire_nombre(p, "taux_annuel_pct"),
        duree_ans=lire_entier(p, "duree_ans"),
        taux_assurance_pct=lire_nombre(p, "taux_assurance_pct"),
        mode_assurance=lire_texte(p, "mode_assurance"),
        type_pret=lire_texte(p, "type_pret"),
        differe_mois=lire_entier(p, "differe_mois"),
        frais_dossier=lire_nombre(p, "frais_dossier"),
        frais_garantie=lire_nombre(p, "frais_garantie"),
        taxe_fonciere=lire_nombre(p, "taxe_fonciere"),
        charges_copropriete=lire_nombre(p, "charges_copropriete"),
        assurance_pno=lire_nombre(p, "assurance_pno"),
        gestion_pct=lire_nombre(p, "gestion_pct"),
        entretien=lire_nombre(p, "entretien"),
        charges_annuelles=lire_nombre(p, "charges_annuelles"),
        charges_meuble=lire_nombre(p, "charges_meuble"),
        vacance_pct=lire_nombre(p, "vacance_pct"),
        revalorisation_loyers_pct=lire_nombre(p, "revalorisation_loyers_pct"),
        revalorisation_charges_pct=lire_nombre(p, "revalorisation_charges_pct"),
        revalorisation_bien_pct=lire_nombre(p, "revalorisation_bien_pct"),
        prix_revente=lire_nombre(p, "prix_revente"),
        horizon_ans=lire_entier(p, "horizon_ans"),
        tmi_pct=lire_tmi(p),
        refaction_outre_mer=lire_refaction(p),
        revenu_imposable=lire_nombre(p, "revenu_imposable"),
        nombre_parts=lire_nombre(p, "nombre_parts"),
        situation=situation,
        domicile=domicile if domicile in DOMICILES else None,
        annee_debut=annee,
        autres_revenus_activite=lire_nombre(p, "autres_revenus_activite"),
        taux_cotisations_lmp_pct=lire_nombre(p, "taux_cotisations_lmp_pct"),
        part_terrain_pct=lire_nombre(p, "part_terrain_pct"),
        duree_mobilier_ans=lire_entier(p, "duree_mobilier_ans"),
        duree_travaux_ans=lire_entier(p, "duree_travaux_ans"),
        frais_acquisition_en_charge=lire_booleen(p, "frais_acquisition_amortis") is not True,
        residence_services=lire_booleen(p, "residence_services") is True,
        part_distribuee_pct=lire_nombre(p, "part_distribuee_pct"),
        taux_reduit_is=lire_booleen(p, "sans_taux_reduit") is not True,
        nombre_cedants=lire_entier(p, "nombre_cedants"),
        dispositif=lire_texte(p, "dispositif"),
        pinel_engagement_ans=lire_entier(p, "pinel_engagement_ans"),
        pinel_prorogations=lire_entier(p, "pinel_prorogations"),
        surface_habitable=lire_nombre(p, "surface_habitable"),
        code_insee=lire_code_insee(p),
        ressources_locataire=lire_nombre(p, "ressources_locataire"),
        locataire_en_couple=lire_booleen(p, "locataire_en_couple") is True,
        locataire_personnes_a_charge=lire_entier(p, "locataire_personnes_a_charge"),
    )
    if r is None:
        attendus = [
            ("prix", "le prix du bien"),
            ("loyer_mensuel", "le loyer mensuel"),
        ]
        if lire_tmi(p) is None and lire_nombre(p, "revenu_imposable") is None:
            attendus.append(("tmi_pct", "la tranche marginale"))
        # Un achat comptant ne demande ni taux ni durée.
        apport, prix = lire_nombre(p, "apport") or 0.0, lire_nombre(p, "prix") or 0.0
        if apport < prix:
            attendus += [
                ("taux_annuel_pct", "le taux du prêt"),
                ("duree_ans", "la durée du prêt"),
            ]
        raise refus_nomme(
            champs_absents(p, tuple(attendus)),
            "L'apport dépasse le coût du bien, ou un montant, un taux ou une durée sort "
            "de ses bornes.",
        )
    return presenter_investissement_locatif(r)


def calcul_foncier(p: dict) -> Presentation:
    """Le micro-foncier comparé au régime réel (articles 28 à 32 du CGI)."""
    annee = millesime_prelevements(lire_entier(p, "annee_revenus"), "L'année des revenus")
    r = comparer_regimes_fonciers(
        loyers_annuels=lire_nombre(p, "loyers_annuels"),
        charges_reelles=lire_nombre(p, "charges_reelles"),
        tmi_pct=tmi_obligatoire(p),
        annee_revenus=annee,
        refaction_outre_mer=lire_refaction(p),
    )
    if r is None:
        raise CalculRefuse("Il manque les loyers annuels ou les charges réelles.")
    return presenter_foncier(r)


def calcul_lmnp(p: dict) -> Presentation:
    """La location meublée non professionnelle : micro-BIC ou réel."""
    annee = millesime_prelevements(lire_entier(p, "annee_revenus"), "L'année des revenus")
    mobilier = lire_nombre(p, "amortissement_mobilier") or 0.0
    if mobilier > (lire_nombre(p, "amortissement_declare") or 0.0):
        raise CalculRefuse("L'amortissement du mobilier est une part de l'amortissement déclaré : il ne peut pas le dépasser.")
    r = comparer_regimes_lmnp(
        recettes_annuelles=lire_nombre(p, "recettes_annuelles"),
        charges_reelles=lire_nombre(p, "charges_reelles"),
        amortissement_declare=lire_nombre(p, "amortissement_declare") or 0.0,
        tmi_pct=tmi_obligatoire(p),
        annee_revenus=annee,
        refaction_outre_mer=lire_refaction(p),
        amortissement_mobilier=mobilier,
        valeur_hors_terrain=lire_nombre(p, "valeur_hors_terrain"),
        stock_anterieur=lire_nombre(p, "amortissements_reportes") or 0.0,
        residence_services=lire_booleen(p, "residence_services") or False,
    )
    if r is None:
        raise CalculRefuse("Il manque les recettes annuelles ou les charges réelles.")
    return presenter_lmnp(r)


def calcul_societe_civile(p: dict) -> Presentation:
    """Une société civile à l'impôt sur le revenu ou à l'impôt sur les sociétés."""
    annee = lire_entier(p, "annee")
    connus = sorted(set(millesimes_impot_societes()) & set(millesimes_prelevements()))
    if annee is None or annee not in connus:
        raise CalculRefuse(f"L'année doit porter un millésime chargé ({connus[0]} à {connus[-1]}).")
    r = comparer_societe_civile(
        loyers_annuels=lire_nombre(p, "loyers_annuels"),
        charges=lire_nombre(p, "charges"),
        interets=lire_nombre(p, "interets"),
        amortissement=lire_nombre(p, "amortissement"),
        tmi_pct=lire_tmi(p),
        annee=annee,
        part_distribuee_pct=lire_nombre(p, "part_distribuee_pct"),
        taux_reduit=lire_booleen(p, "sans_taux_reduit") is not True,
        refaction_outre_mer=lire_refaction(p),
        frais_societe=lire_nombre(p, "frais_societe"),
        tmi_usufruitier_pct=lire_tmi(p, "tmi_usufruitier_pct"),
    )
    if r is None:
        raise refus_nomme(
            champs_absents(
                p,
                (
                    ("loyers_annuels", "les loyers annuels"),
                    ("charges", "les charges annuelles"),
                    ("tmi_pct", "la tranche marginale des associés"),
                ),
            ),
            "Un montant est négatif, ou la part distribuée sort de 0 à 100 %.",
        )
    return presenter_societe_civile(r)


def calcul_pv_immo(p: dict) -> Presentation:
    """La plus-value immobilière d'un particulier (articles 150 U à 150 VH du CGI)."""
    annee = millesime_prelevements(lire_entier(p, "annee_cession"), "L'année de la cession")
    forfait_frais = lire_booleen(p, "forfait_frais_acquisition")
    r = calculer_plus_value_immobiliere(
        prix_achat=lire_nombre(p, "prix_achat"),
        prix_vente=lire_nombre(p, "prix_vente"),
        duree_detention_ans=lire_entier(p, "duree_detention_ans"),
        annee_cession=annee,
        forfait_frais_acquisition=True if forfait_frais is None else forfait_frais,
        forfait_travaux=lire_booleen(p, "forfait_travaux") or False,
        nombre_cedants=lire_entier(p, "nombre_cedants") or 1,
        frais_acquisition_reels=lire_nombre(p, "frais_acquisition_reels"),
        travaux_reels=lire_nombre(p, "travaux_reels"),
        amortissements_deduits=lire_nombre(p, "amortissements_deduits"),
        exoneration=None
        if lire_texte(p, "exoneration") in (None, "", "aucune")
        else lire_texte(p, "exoneration"),
    )
    if r is None:
        raise CalculRefuse(
            "Il manque le prix d'acquisition, le prix de cession ou la durée de "
            "détention en années révolues."
        )
    return presenter_pv_immo(r)
