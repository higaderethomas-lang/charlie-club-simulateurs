"""Crédit : mensualité, échéancier, relais, lissage, capacité d'acquisition."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.acquisition import calculer_capacite_acquisition
from calculateurs_charlie.boite_a_outils.amortissement import calculer_amortissement
from calculateurs_charlie.boite_a_outils.credit import calculer_credit, capacite_emprunt
from calculateurs_charlie.boite_a_outils.montage_credit import (
    PretSecondaire,
    calculer_lissage,
    calculer_pret_relais,
)
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_amortissement,
    presenter_capacite_acquisition,
    presenter_credit,
)
from calculateurs_charlie.boite_a_outils.presentation_immobilier import (
    presenter_lissage,
    presenter_relais,
)
from calculateurs_charlie.calcul.saisie import (
    CalculRefuse,
    champs_absents,
    lire_booleen,
    lire_departement,
    lire_entier,
    lire_nombre,
    lire_texte,
    refus_nomme,
)
from calculateurs_charlie.horloge import aujourd_hui


def calcul_credit(p: dict) -> Presentation:
    """La mensualité d'un prêt, ou le capital qu'une mensualité permet d'emprunter."""
    mode = lire_texte(p, "mode") or "mensualite"
    duree_ans = lire_entier(p, "duree_ans")
    # Une valeur fausse se dit fausse, elle ne se dit pas manquante.
    if duree_ans is not None and duree_ans <= 0:
        raise CalculRefuse("La durée du prêt est d'au moins un an.")
    capital_saisi = lire_nombre(p, "capital")
    if mode != "capacite" and capital_saisi is not None and capital_saisi <= 0:
        raise CalculRefuse("Le montant emprunté est un nombre positif.")
    duree_mois = duree_ans * 12 if duree_ans is not None else None
    taux_assurance = lire_nombre(p, "taux_assurance_pct") or 0.0
    if mode == "capacite":
        capital = capacite_emprunt(
            mensualite_totale=lire_nombre(p, "mensualite"),
            taux_annuel_pct=lire_nombre(p, "taux_annuel_pct"),
            duree_mois=duree_mois,
            taux_assurance_pct=taux_assurance,
        )
        if capital is None:
            raise CalculRefuse(
                "Il manque la mensualité cible, le taux ou la durée pour "
                "calculer une capacité d'emprunt."
            )
    else:
        capital = lire_nombre(p, "capital")
    r = calculer_credit(
        capital=capital,
        taux_annuel_pct=lire_nombre(p, "taux_annuel_pct"),
        duree_mois=duree_mois,
        taux_assurance_pct=taux_assurance,
        revenus_mensuels=lire_nombre(p, "revenus_mensuels"),
    )
    if r is None:
        raise CalculRefuse("Il manque le montant emprunté, le taux ou la durée.")
    return presenter_credit(r)


def calcul_amortissement(p: dict) -> Presentation:
    """L'échéancier d'un prêt, son TAEG et son remboursement anticipé."""
    duree_ans = lire_entier(p, "duree_ans")
    r = calculer_amortissement(
        capital=lire_nombre(p, "capital"),
        taux_annuel_pct=lire_nombre(p, "taux_annuel_pct"),
        duree_mois=duree_ans * 12 if duree_ans is not None else None,
        taux_assurance_pct=lire_nombre(p, "taux_assurance_pct") or 0.0,
        mode_assurance=lire_texte(p, "mode_assurance") or "capital_initial",
        differe_mois=lire_entier(p, "differe_mois") or 0,
        frais_dossier=lire_nombre(p, "frais_dossier") or 0.0,
        frais_garantie=lire_nombre(p, "frais_garantie") or 0.0,
        revenus_mensuels=lire_nombre(p, "revenus_mensuels"),
        mois_anticipe=lire_entier(p, "mois_anticipe"),
        montant_anticipe=lire_nombre(p, "montant_anticipe"),
        mode_anticipe=lire_texte(p, "mode_anticipe") or "raccourcir_duree",
        type_pret=lire_texte(p, "type_pret") or "amortissable",
        type_differe=lire_texte(p, "type_differe") or "partiel",
        date_offre=aujourd_hui(),
    )
    if r is None:
        raise refus_nomme(
            champs_absents(
                p,
                (
                    ("capital", "le montant emprunté"),
                    ("taux_annuel_pct", "le taux"),
                    ("duree_ans", "la durée"),
                ),
            ),
            "Assiette d'assurance ou remboursement anticipé hors bornes : corrigez-les.",
        )
    return presenter_amortissement(r)


def calcul_relais(p: dict) -> Presentation:
    """Le prêt relais et le prêt complémentaire d'un achat avant vente."""
    r = calculer_pret_relais(
        valeur_bien_vendu=lire_nombre(p, "valeur_bien_vendu"),
        prix_achat=lire_nombre(p, "prix_achat"),
        capital_restant_du=lire_nombre(p, "capital_restant_du"),
        quotite_pct=lire_nombre(p, "quotite_pct"),
        taux_relais_pct=lire_nombre(p, "taux_relais_pct"),
        duree_relais_mois=lire_entier(p, "duree_relais_mois"),
        mode_relais=lire_texte(p, "mode_relais"),
        frais_acquisition=lire_nombre(p, "frais_acquisition"),
        type_bien=lire_texte(p, "type_bien"),
        departement=lire_departement(p),
        apport=lire_nombre(p, "apport"),
        taux_complementaire_pct=lire_nombre(p, "taux_complementaire_pct"),
        duree_complementaire_ans=lire_entier(p, "duree_complementaire_ans"),
        taux_assurance_pct=lire_nombre(p, "taux_assurance_pct"),
        revenus_mensuels=lire_nombre(p, "revenus_mensuels"),
        charges_credit_existantes=lire_nombre(p, "charges_credit_existantes"),
        date_offre=aujourd_hui(),
    )
    if r is None:
        manquants = champs_absents(
            p,
            (
                ("valeur_bien_vendu", "la valeur du bien à vendre"),
                ("prix_achat", "le prix du bien acheté"),
                ("taux_relais_pct", "le taux du relais"),
            ),
        )
        raise refus_nomme(
            manquants,
            "Relais insuffisant : saisissez le taux et la durée du prêt complémentaire, ou "
            "corrigez la quotité (0 à 100 %).",
        )
    return presenter_relais(r)


def calcul_lissage(p: dict) -> Presentation:
    """Une mensualité constante sur un prêt principal et un ou deux prêts plus courts."""
    autres = []
    for rang in (2, 3):
        capital = lire_nombre(p, f"pret_{rang}_capital")
        if capital is None or capital <= 0:
            continue
        duree = lire_entier(p, f"pret_{rang}_duree_ans")
        if duree is None or duree <= 0:
            raise CalculRefuse(f"Il manque la durée du prêt {rang}.")
        autres.append(
            PretSecondaire(
                capital=capital,
                taux_annuel_pct=lire_nombre(p, f"pret_{rang}_taux_pct") or 0.0,
                duree_mois=duree * 12,
                differe_mois=lire_entier(p, f"pret_{rang}_differe_mois") or 0,
                type_differe=lire_texte(p, f"pret_{rang}_type_differe") or "total",
            )
        )
    duree = lire_entier(p, "duree_ans")
    r = calculer_lissage(
        capital_principal=lire_nombre(p, "capital"),
        taux_principal_pct=lire_nombre(p, "taux_annuel_pct"),
        duree_principal_mois=duree * 12 if duree is not None else None,
        autres=tuple(autres),
        revenus_mensuels=lire_nombre(p, "revenus_mensuels"),
    )
    if r is None:
        raise refus_nomme(
            champs_absents(
                p,
                (
                    ("capital", "le montant du prêt principal"),
                    ("taux_annuel_pct", "son taux"),
                    ("duree_ans", "sa durée"),
                ),
            ),
            "Un montant, un taux, une durée ou un différé sort de ses bornes.",
        )
    return presenter_lissage(r)


def calcul_capacite_acquisition(p: dict) -> Presentation:
    """Le prix maximal d'un bien, frais compris, avec ou sans prêt à taux zéro."""
    r = calculer_capacite_acquisition(
        revenus_mensuels=lire_nombre(p, "revenus_mensuels"),
        taux_annuel_pct=lire_nombre(p, "taux_annuel_pct"),
        duree_ans=lire_entier(p, "duree_ans"),
        apport=lire_nombre(p, "apport"),
        charges_credit_existantes=lire_nombre(p, "charges_credit_existantes"),
        taux_assurance_pct=lire_nombre(p, "taux_assurance_pct"),
        taux_effort_pct=lire_nombre(p, "taux_effort_pct"),
        type_bien=lire_texte(p, "type_bien"),
        taux_dmto_pct=lire_nombre(p, "taux_dmto_pct"),
        departement=lire_departement(p),
        premiere_propriete=lire_booleen(p, "premiere_propriete") is True,
        enfant_moins_3_ans=lire_booleen(p, "enfant_moins_3_ans") is True,
        moins_de_35_ans=lire_booleen(p, "moins_de_35_ans") is True,
        avec_formalites=True,
        reste_a_vivre_minimal=lire_nombre(p, "reste_a_vivre_minimal"),
        zone_ptz=lire_texte(p, "zone_ptz"),
        operation_ptz=lire_texte(p, "operation_ptz"),
        personnes=lire_entier(p, "personnes"),
        revenu_fiscal_reference=lire_nombre(p, "revenu_fiscal_reference"),
        annee_offre=aujourd_hui().year,
        date_offre=aujourd_hui(),
    )
    if r is None:
        raise refus_nomme(
            champs_absents(
                p,
                (
                    ("revenus_mensuels", "les revenus mensuels"),
                    ("taux_annuel_pct", "le taux du prêt"),
                    ("duree_ans", "la durée du prêt"),
                ),
            ),
            "Le foyer n'a ni apport ni capacité d'emprunt : les échéances en cours "
            "consomment tout le taux d'effort retenu.",
        )
    return presenter_capacite_acquisition(r)
