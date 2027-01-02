"""Le calculateur « Diagnostic impôt sur le revenu » : du formulaire au moteur, du moteur à la
présentation.

Le moteur est `fiscalite.diagnostic_ir` ; ce module lit les champs du catalogue
(`catalogue.CHAMPS_DIAGNOSTIC_IR`), refuse en nommant ce qui manque, et présente le résultat :
tuiles, lecture en prose, du revenu à l'impôt ligne à ligne, barème tranche par tranche,
réductions et crédits, ce qui reste sous les plafonds des niches.

Seuls la situation du foyer et un millésime écrit sont nécessaires. Un champ illisible (texte dans
un montant) vaut vide ; un nombre négatif dans un montant vaut zéro et se dit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.boite_a_outils.presentation import (
    _pfu_nomme_une_fois,
    Graphique,
    BAS,
    HAUT,
    Kpi,
    Presentation,
    Tableau,
    _colonnes_comparees,
)
from calculateurs_charlie.fiscalite.bareme_ir import BAREMES
from calculateurs_charlie.fiscalite.diagnostic_ir import (
    Declaration,
    EffetVersementPer,
    ResultatDiagnostic,
    calculer_diagnostic,
    effet_versement_per,
    millesimes_diagnostic,
)
from calculateurs_charlie.fiscalite.quotient_familial import SITUATIONS, Composition
from calculateurs_charlie.fiscalite.reductions_credits import (
    BAREMES_NICHES,
    HORS_PLAFOND,
    PLAFOND_OUTRE_MER,
    Depenses,
)
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

_LIBELLES_DOMICILE = {
    "guadeloupe_martinique_reunion": "Guadeloupe, Martinique ou La Réunion",
    "guyane_mayotte": "Guyane ou Mayotte",
}


def _nombre(p: dict, cle: str) -> float:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return 0.0
    return float(v)


def _entier(p: dict, cle: str) -> int:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return 0
    return max(0, int(v))


def _facultatif(p: dict, cle: str) -> float | None:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(v)


def _annee(p: dict, cle: str) -> int | None:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return int(v)


def _oui(p: dict, cle: str) -> bool:
    return p.get(cle) is True


def _choix(p: dict, cle: str, permis: tuple[str, ...], defaut: str) -> str:
    v = p.get(cle)
    return v if isinstance(v, str) and v in permis else defaut


@dataclass(frozen=True)
class Lecture:
    """Le formulaire lu : la déclaration, le versement PER envisagé, ou le motif du refus."""

    declaration: Declaration | None
    versement_per: float = 0.0
    refus: str | None = None
    negatifs: tuple[str, ...] = ()


_MONTANTS = (
    "salaires_1", "frais_reels_1", "salaires_2", "frais_reels_2", "pensions_1", "pensions_2",
    "revenus_fonciers", "loyers_micro_foncier", "deficit_foncier", "depenses_renovation_energetique", "dividendes", "autres_revenus_mobiliers",
    "plus_values_mobilieres",
    "revenus_exceptionnels", "pensions_enfants_majeurs", "autres_pensions_alimentaires",
    "versements_per", "csg_deductible", "dons", "dons_aide", "dons_aide_releve",
    "emploi_domicile", "frais_garde_1", "frais_garde_2", "frais_garde_3",
    "frais_garde_alterne", "ehpad", "fcpi", "fcpi_majore", "fip_outre_mer_corse", "pme",
    "esus", "sofica", "pinel", "pinel_outre_mer", "girardin_industriel",
    "logement_social_outre_mer", "outre_mer_logement", "autres_reductions_plafonnees",
    "autres_reductions_hors_plafond", "autres_credits", "prelevement_verse",
    "versement_per_envisage",
)


def lire_parametres(p: dict) -> Lecture:
    """Les champs du catalogue vers la déclaration du moteur."""
    millesimes = millesimes_diagnostic()
    annee = _annee(p, "annee_revenus")
    if annee is None:
        return Lecture(None, refus=(
            "L'année des revenus manque. Millésimes chargés : "
            + ", ".join(str(a) for a in millesimes) + "."
        ))
    if annee not in millesimes:
        return Lecture(None, refus=(
            f"Le diagnostic des revenus {annee} n'est pas chargé, un millésime ne "
            "s'extrapole pas. Millésimes chargés : "
            + ", ".join(str(a) for a in millesimes) + "."
        ))
    situation = p.get("situation")
    if situation not in SITUATIONS:
        return Lecture(None, refus="Il manque la situation du foyer (célibataire, couple ou veuf).")
    negatifs = tuple(
        cle for cle in _MONTANTS
        if (v := _facultatif(p, cle)) is not None and v < 0
    )
    b = BAREMES_NICHES[annee]
    composition = Composition(
        situation=situation,
        enfants=_entier(p, "enfants"),
        enfants_alternes=_entier(p, "enfants_alternes"),
        enfants_invalides=_entier(p, "enfants_invalides"),
        enfants_alternes_invalides=_entier(p, "enfants_alternes_invalides"),
        parent_isole=_oui(p, "parent_isole"),
        vivant_seul_enfant_eleve=_oui(p, "vivant_seul"),
    )
    depenses = Depenses(
        dons=_nombre(p, "dons"),
        dons_aide=_nombre(p, "dons_aide"),
        dons_aide_releve=_nombre(p, "dons_aide_releve"),
        enfants_college=_entier(p, "enfants_college"),
        enfants_lycee=_entier(p, "enfants_lycee"),
        enfants_superieur=_entier(p, "enfants_superieur"),
        ehpad=_nombre(p, "ehpad"),
        fcpi=_nombre(p, "fcpi"),
        fcpi_majore=_nombre(p, "fcpi_majore"),
        fip_outre_mer_corse=_nombre(p, "fip_outre_mer_corse"),
        pme=_nombre(p, "pme"),
        esus=_nombre(p, "esus"),
        sofica=_nombre(p, "sofica"),
        sofica_taux=_choix(p, "sofica_taux", b.sofica_taux, b.sofica_taux[0]),
        pinel=_nombre(p, "pinel"),
        pinel_outre_mer=_nombre(p, "pinel_outre_mer"),
        girardin_industriel=_nombre(p, "girardin_industriel"),
        girardin_retrocession=_choix(
            p, "girardin_retrocession", tuple(b.fraction_girardin), "56"
        ),
        logement_social_outre_mer=_nombre(p, "logement_social_outre_mer"),
        outre_mer_logement=_nombre(p, "outre_mer_logement"),
        option_plafond_revenu_outre_mer=_oui(p, "option_plafond_revenu_outre_mer"),
        autres_reductions_plafonnees=_nombre(p, "autres_reductions_plafonnees"),
        autres_reductions_hors_plafond=_nombre(p, "autres_reductions_hors_plafond"),
        emploi_domicile=_nombre(p, "emploi_domicile"),
        emploi_domicile_premiere_annee=_oui(p, "emploi_domicile_premiere_annee"),
        emploi_domicile_invalidite=_oui(p, "emploi_domicile_invalidite"),
        frais_garde=tuple(
            _nombre(p, c) for c in ("frais_garde_1", "frais_garde_2", "frais_garde_3")
            if _nombre(p, c) > 0
        ),
        frais_garde_alternes=(
            (_nombre(p, "frais_garde_alterne"),) if _nombre(p, "frais_garde_alterne") > 0 else ()
        ),
        autres_credits=_nombre(p, "autres_credits"),
    )
    declaration = Declaration(
        annee_revenus=annee,
        composition=composition,
        domicile=p.get("domicile") if isinstance(p.get("domicile"), str) and p.get("domicile") else "metropole",
        salaires_1=_nombre(p, "salaires_1"),
        frais_reels_1=_nombre(p, "frais_reels_1"),
        salaires_2=_nombre(p, "salaires_2"),
        frais_reels_2=_nombre(p, "frais_reels_2"),
        pensions_1=_nombre(p, "pensions_1"),
        pensions_2=_nombre(p, "pensions_2"),
        pensions_hors_retraite=_nombre(p, "pensions_hors_retraite"),
        pensions_ancien_plafond=_oui(p, "pensions_ancien_plafond"),
        benefices=_nombre(p, "benefices"),
        revenus_fonciers=_nombre(p, "revenus_fonciers"),
        loyers_micro_foncier=_nombre(p, "loyers_micro_foncier"),
        deficit_foncier=_nombre(p, "deficit_foncier"),
        depenses_renovation_energetique=_facultatif(p, "depenses_renovation_energetique"),
        dividendes=_nombre(p, "dividendes"),
        autres_revenus_mobiliers=_nombre(p, "autres_revenus_mobiliers"),
        plus_values_mobilieres=_nombre(p, "plus_values_mobilieres"),
        option_bareme=_oui(p, "option_bareme"),
        revenus_mobiliers_sans_ps_a_la_source=_oui(p, "revenus_mobiliers_sans_ps_a_la_source"),
        autres_revenus=_nombre(p, "autres_revenus"),
        revenus_exceptionnels=_nombre(p, "revenus_exceptionnels"),
        pensions_enfants_majeurs=_nombre(p, "pensions_enfants_majeurs"),
        enfants_majeurs_aides=_entier(p, "enfants_majeurs_aides"),
        autres_pensions_alimentaires=_nombre(p, "autres_pensions_alimentaires"),
        versements_per=_nombre(p, "versements_per"),
        plafond_per=_facultatif(p, "plafond_per"),
        csg_deductible=_nombre(p, "csg_deductible"),
        naissance_1=_annee(p, "naissance_1"),
        naissance_2=_annee(p, "naissance_2"),
        invalide_1=_oui(p, "invalide_1"),
        invalide_2=_oui(p, "invalide_2"),
        depenses=depenses,
        prelevement_verse=_nombre(p, "prelevement_verse"),
        revenu_fiscal_reference=_facultatif(p, "revenu_fiscal_reference"),
    )
    return Lecture(
        declaration,
        versement_per=max(0.0, _nombre(p, "versement_per_envisage")),
        negatifs=negatifs,
    )


def calculer_depuis_parametres(p: dict) -> tuple[Presentation | None, str | None]:
    """(présentation, None) ou (None, motif du refus en français)."""
    lu = lire_parametres(p)
    if lu.declaration is None:
        return None, lu.refus
    r = calculer_diagnostic(lu.declaration)
    if r is None:
        return None, (
            "Le diagnostic n'a pas abouti : vérifiez la situation, le domicile et la "
            "composition du foyer."
        )
    per = effet_versement_per(lu.declaration, lu.versement_per) if lu.versement_per else None
    return presenter_diagnostic_ir(r, per=per, negatifs=lu.negatifs), None


# --- Présentation ----------------------------------------------------------------------


def _parts_fr(parts: float) -> str:
    nombre = f"{parts:g}".replace(".", ",")
    return f"{nombre} part{'s' if parts >= 2 else ''}"


def _tranches(r: ResultatDiagnostic) -> list[tuple[float, float, float]]:
    """(taux, revenu imposé, impôt) des tranches atteintes par le revenu ordinaire, sur
    les parts qui portent le barème (celles de base sous plafonnement)."""
    parts = r.quotient.parts_base if r.droits.plafonne else r.quotient.parts
    quotient = r.revenu_net_imposable / parts
    lignes = []
    plancher = 0.0
    for plafond, taux in BAREMES[r.annee_revenus]:
        haut = quotient if plafond is None else min(quotient, plafond)
        if haut > plancher:
            base = (haut - plancher) * parts
            lignes.append((taux, base, base * taux / 100.0))
        if plafond is None or quotient <= plafond:
            break
        plancher = plafond
    return lignes


def _reste_plafond_girardin(n, b) -> float:
    """Ce qui reste, en montant retenu, sous le plafond propre outre-mer (199 undecies D,
    b) en valeur absolue) une fois comptées les réductions outre-mer imputées."""
    retenu = 0.0
    for l in n.lignes:
        if l.credit:
            continue
        if l.cle == "logement_social_outre_mer":
            retenu += l.impute * b.fraction_logement_social
        elif l.cle == "girardin_industriel":
            retenu += l.impute * l.fraction
        elif l.cle == "outre_mer_logement":
            retenu += l.impute
    return max(0.0, b.om_plafond_logement_entreprise - retenu)


def _ligne(libelle: str, montant: float, signe: int = 1) -> tuple[str, str]:
    return (libelle, eur(signe * montant))


@_pfu_nomme_une_fois
def presenter_diagnostic_ir(
    r: ResultatDiagnostic,
    *,
    per: EffetVersementPer | None = None,
    negatifs: tuple[str, ...] = (),
) -> Presentation:
    n = r.niches
    qf = r.quotient
    lecture: list[str] = []
    lecture.append(
        f"Revenus {r.annee_revenus} : {eur(r.revenu_net_imposable)} de revenu net imposable "
        f"pour {_parts_fr(qf.parts)}. L'impôt sur le revenu net ressort à {eur(r.impot_net)}"
        + (", soit un taux moyen de " + pct_fr(r.taux_moyen_pct) + "." if r.taux_moyen_pct else ".")
    )
    lecture.append(
        f"Tranche marginale : {pct_fr(r.tmi_pct)}."
        + (
            f" Encore {eur(r.marge_tranche_suivante)} de revenu imposable avant la tranche "
            f"à {pct_fr(r.taux_suivant)}."
            if r.marge_tranche_suivante is not None and r.taux_suivant is not None
            else ""
        )
    )
    if r.droits.plafonne:
        lecture.append(
            "Le plafonnement du quotient familial joue : les demi-parts au-delà de "
            f"{_parts_fr(qf.parts_base)} réduisent l'impôt de {eur(qf.avantage_maximal)} au "
            "plus, et l'euro suivant se taxe à la tranche du foyer sans elles."
        )
    if r.reduction_complementaire:
        lecture.append(
            f"Réduction complémentaire du quotient familial : {eur(r.reduction_complementaire)}."
        )
    if r.refaction_outre_mer:
        lecture.append(
            f"Domicile fiscal en {_LIBELLES_DOMICILE.get(r.domicile, r.domicile)} : la "
            f"réfaction d'impôt retire {eur(r.refaction_outre_mer)}, avant la décote."
        )
    if r.decote:
        lecture.append(f"La décote réduit l'impôt de {eur(r.decote)}.")
    if r.droits_quotient:
        lecture.append(
            f"Revenus exceptionnels de {eur(r.revenus_exceptionnels)} imposés au système du "
            f"quotient : {eur(r.droits_quotient)} de droits."
        )
    if r.csg_deductible_revenus_mobiliers:
        lecture.append(
            f"Option pour le barème : {eur(r.csg_deductible_revenus_mobiliers)} de CSG sur les "
            "revenus mobiliers (6,8 points) se déduisent du revenu de l'année."
        )
    if r.csg_deductible_annee_suivante:
        lecture.append(
            f"{eur(r.csg_deductible_annee_suivante)} de CSG sur les revenus imposés par voie "
            "d'avis (6,8 points) se déduiront du revenu de l'année suivante"
            + (
                f" : environ {eur(r.economie_csg_annee_suivante)} d'impôt en moins à la "
                f"tranche de {pct_fr(r.tmi_pct)}."
                if r.economie_csg_annee_suivante else "."
            )
        )
    if n.reductions:
        phrase = f"Réductions d'impôt : {eur(n.reductions_imputees)} imputées"
        au_dela_impot = n.reductions_perdues - n.perte_plafond_outre_mer
        if n.reductions_perdues:
            phrase += f" sur {eur(n.reductions)}"
        if au_dela_impot > 0:
            phrase += (
                f" ; {eur(au_dela_impot)} dépassent l'impôt et ne s'imputent pas cette année "
                "(report selon le dispositif)"
            )
        if n.perte_plafond_outre_mer:
            phrase += (
                f" ; {eur(n.perte_plafond_outre_mer)} dépassent le plafond propre des "
                "réductions outre-mer"
                + (" en fraction du revenu" if n.plafond_outre_mer_sur_revenu
                   else " (40 000 € pour le logement social, 30 600 € pour le Girardin)")
                + " et sont perdus"
            )
        lecture.append(phrase + ".")
    if n.gain_option_outre_mer:
        lecture.append(
            "L'option pour le plafond outre-mer en fraction du revenu (case HQA de la "
            f"déclaration 2042 IOM) imputerait {eur(n.gain_option_outre_mer)} de réduction "
            "de plus."
        )
    if r.plafonnement_niches:
        lecture.append(
            f"Le plafonnement global des niches fiscales reprend {eur(r.plafonnement_niches)} : "
            "les avantages dépassent 10\u202f000\u00a0€ (18\u202f000\u00a0€ avec l'outre-mer et les Sofica)."
        )
    if r.cehr:
        lecture.append(
            f"Contribution exceptionnelle sur les hauts revenus : {eur(r.cehr)}, sur un revenu "
            f"fiscal de référence de {eur(r.revenu_fiscal_reference)}"
            + (" (estimé)." if r.rfr_estime else ".")
        )
    if r.pfu:
        lecture.append(
            f"Prélèvement forfaitaire de 12,8 % sur {eur(r.revenus_au_pfu)} de revenus "
            f"mobiliers : {eur(r.pfu)}."
        )
    c = r.cdhr_detail
    if r.cdhr and c is not None:
        lecture.append(
            f"Contribution différentielle sur les hauts revenus : {eur(r.cdhr)}. L'impôt "
            f"minimal de 20 % du revenu de référence ({eur(r.revenu_reference_cdhr)}"
            + (", estimé" if r.rfr_estime else "")
            + f") ressort à {eur(c.plancher_retenu)}"
            + (f" après sa décote de {eur(c.decote)}" if c.decote else "")
            + f" ; l'impôt sur le revenu, la contribution exceptionnelle et les majorations "
            f"pour charges de famille en couvrent {eur(c.plancher_retenu - c.montant)}. "
            f"Un acompte de {eur(r.acompte_cdhr)} (95 %) se verse du 1er au 15 décembre "
            f"{r.annee_revenus}."
        )
    elif c is not None and c.plancher_retenu > 0:
        lecture.append(
            f"Revenu de référence de {eur(r.revenu_reference_cdhr)} : l'impôt payé dépasse "
            "déjà le minimal de 20 %, pas de contribution différentielle sur les hauts revenus."
        )
    if n.credits:
        lecture.append(f"Crédits d'impôt : {eur(n.credits)}, restitués s'ils dépassent l'impôt.")
    if r.non_recouvre:
        lecture.append("L'impôt avant crédits est sous le seuil de mise en recouvrement de 61 €.")
    if r.prelevement_verse:
        lecture.append(
            f"Après {eur(r.prelevement_verse)} de prélèvement à la source et d'acomptes, "
            + (f"il reste {eur(r.solde)} à payer." if r.solde >= 0 else f"{eur(-r.solde)} reviennent au foyer.")
        )
    if per is not None and per.economie > 0:
        lecture.append(
            f"Un versement PER de {eur(per.versement)} ({eur(per.deductible)} déductibles) "
            f"réduit l'impôt de {eur(per.economie)} : effort net d'épargne de {eur(per.effort_net)}."
        )
    elif per is not None:
        lecture.append(
            f"Un versement PER de {eur(per.versement)} ne réduirait pas l'impôt cette année"
            + (
                " : il n'est plus déductible sous le plafond retenu."
                if per.deductible == 0
                else " : les réductions et la décote absorbent déjà l'impôt du barème."
            )
        )
    b = BAREMES_NICHES[r.annee_revenus]
    impot_restant = max(0.0, r.impot_apres_decote - n.reductions_imputees)
    girardin_absorbable = min(
        impot_restant, n.marge_plafond_outre_mer / b.fraction_girardin["56"],
        _reste_plafond_girardin(n, b) / b.fraction_girardin["56"],
    )
    if r.impot_apres_decote > 0 and impot_restant <= 0:
        lecture.append(
            "Les réductions absorbent déjà tout l'impôt du barème : une réduction de plus "
            "ne s'imputerait pas cette année."
        )
    elif r.impot_apres_decote > 0:
        lecture.append(
            f"Sous les plafonds des niches, il reste {eur(n.marge_plafond_ordinaire)} "
            f"(plafond de {eur(b.plafond_global)}) et {eur(n.marge_plafond_outre_mer)} (plafond de {eur(b.plafond_global_outre_mer)}, outre-mer et "
            "Sofica). "
            + (
                f"Une réduction Girardin industriel à 56 % de rétrocession de "
                f"{eur(math.floor(girardin_absorbable))} au plus s'imputerait cette année "
                "sans perte ni plafonnement."
                if girardin_absorbable >= 1
                else "Une réduction Girardin de plus ne s'imputerait pas cette année sans "
                "perte ou plafonnement."
            )
        )

    kpis = [
        Kpi("Impôt sur le revenu net", eur(r.impot_net), sens=BAS),
        Kpi("Tranche marginale", pct_fr(r.tmi_pct)),
        Kpi("Taux moyen", pct_fr(r.taux_moyen_pct)),
    ]
    if r.marge_tranche_suivante is not None and r.taux_suivant is not None:
        kpis.append(Kpi(f"Marge avant {pct_fr(r.taux_suivant)}", eur(r.marge_tranche_suivante)))
    if r.prelevement_verse:
        kpis.append(Kpi(
            "Solde à payer" if r.solde >= 0 else "Solde à recevoir", eur(abs(r.solde)),
            sens=BAS if r.solde >= 0 else HAUT,
        ))
    if per is not None:
        kpis.append(Kpi("Économie du versement PER", eur(per.economie), sens=HAUT))
    if r.cdhr:
        kpis.append(Kpi("Contribution différentielle", eur(r.cdhr), sens=BAS))

    # Du revenu à l'impôt, comme l'avis.
    lignes: list[tuple[str, str]] = [_ligne("Revenu brut global", r.revenu_brut_global)]
    if r.charges_deductibles:
        lignes.append(_ligne(
            "Charges déductibles"
            + (", dont CSG des revenus mobiliers" if r.csg_deductible_revenus_mobiliers else ""),
            r.charges_deductibles, -1,
        ))
    if r.abattement_ages:
        lignes.append(_ligne("Abattement personnes âgées ou invalides", r.abattement_ages, -1))
    lignes.append(_ligne("Revenu net imposable", r.revenu_net_imposable))
    lignes.append(("Nombre de parts", f"{qf.parts:g}".replace(".", ",")))
    lignes.append(_ligne("Droits simples (quotient familial plafonné)", r.droits_simples))
    if r.reduction_complementaire:
        lignes.append(_ligne("Réduction complémentaire du quotient", r.reduction_complementaire, -1))
    if r.refaction_outre_mer:
        lignes.append(_ligne("Réfaction outre-mer", r.refaction_outre_mer, -1))
    if r.decote:
        lignes.append(_ligne("Décote", r.decote, -1))
    if n.reductions_imputees:
        lignes.append(_ligne("Réductions d'impôt imputées", n.reductions_imputees, -1))
    if r.plafonnement_niches:
        lignes.append(_ligne("Plafonnement global des niches", r.plafonnement_niches))
    if r.cehr:
        lignes.append(_ligne("Contribution sur les hauts revenus", r.cehr))
    if r.pfu:
        lignes.append(_ligne("Prélèvement forfaitaire (12,8 %)", r.pfu))
    if r.cdhr:
        lignes.append(_ligne("Contribution différentielle sur les hauts revenus", r.cdhr))
    lignes.append(_ligne("Impôt avant crédits", 0.0 if r.non_recouvre else r.impot_avant_credits))
    if n.credits:
        lignes.append(_ligne("Crédits d'impôt", n.credits, -1))
    lignes.append(_ligne("Impôt sur le revenu net", r.impot_net))
    if r.prelevement_verse:
        lignes.append(_ligne("Prélèvement déjà versé", r.prelevement_verse, -1))
        lignes.append(_ligne("Solde à payer" if r.solde >= 0 else "Solde à recevoir", abs(r.solde)))
    tableau = Tableau(titre="Du revenu à l'impôt", colonnes=("Ligne", "Montant"), lignes=tuple(lignes))

    tableaux: list[Tableau] = []
    if r.revenus:
        tableaux.append(Tableau(
            titre="Les revenus du foyer",
            colonnes=("Revenu", "Déclaré", "Déduction ou abattement", "Net imposable"),
            lignes=tuple(
                (l.libelle + (f", {l.detail}" if l.detail else ""), eur(l.brut),
                 eur(-l.deduction) if l.deduction else "", eur(l.net))
                for l in r.revenus
            ),
        ))
    if n.lignes:
        classes = {HORS_PLAFOND: "Hors plafond", PLAFOND_OUTRE_MER: eur(BAREMES_NICHES[r.annee_revenus].plafond_global_outre_mer)}
        tableaux.append(Tableau(
            titre="Réductions et crédits d'impôt",
            colonnes=("Dispositif", "Base retenue", "Avantage", "Imputé ou restitué", "Plafond global"),
            lignes=tuple(
                (
                    l.libelle + (f", {l.detail}" if l.detail else "")
                    + (f", {eur(l.perdu_plafond_outre_mer)} perdus au plafond propre outre-mer"
                       if l.perdu_plafond_outre_mer else ""),
                    eur(l.base),
                    eur(l.montant),
                    eur(l.montant if l.credit else l.impute),
                    classes.get(l.classe, eur(BAREMES_NICHES[r.annee_revenus].plafond_global)),
                )
                for l in n.lignes
            ),
        ))
    tranches = _tranches(r)
    graphiques: list[Graphique] = []
    if len(tranches) >= 2:
        revenus_t = [float(arrondi_half_up(b_, 0)) for _, b_, _ in tranches]
        impots_t = [float(arrondi_half_up(i, 0)) for _, _, i in tranches]
        # La dernière tranche absorbe l'écart d'arrondi : le tableau s'additionne.
        revenus_t[-1] = r.revenu_net_imposable - sum(revenus_t[:-1])
        total_tranches = float(arrondi_half_up(sum(i for _, _, i in tranches), 0))
        impots_t[-1] = total_tranches - sum(impots_t[:-1])
        lignes_t = [
            (f"Tranche à {pct_fr(t)}", eur(rv), eur(im))
            for (t, _, _), rv, im in zip(tranches, revenus_t, impots_t)
        ]
        if r.droits.plafonne:
            lignes_t.append(("Avantage du quotient familial, plafonné", "",
                             eur(r.droits.droits - total_tranches)))
        lignes_t.append(("Droits simples (revenu ordinaire)", eur(r.revenu_net_imposable),
                         eur(r.droits.droits)))
        tableaux.append(Tableau(
            titre="Le barème, tranche par tranche",
            colonnes=("Tranche", "Revenu imposé à ce taux", "Impôt"),
            lignes=tuple(lignes_t),
        ))
        graphiques.append(_colonnes_comparees(
            "Impôt au barème, tranche par tranche",
            tuple(f"Tranche à {pct_fr(t)}" for t, _, _ in tranches),
            tuple(impots_t),
            lecture=(
                f"Revenu net imposable de {eur(r.revenu_net_imposable)} réparti entre les "
                f"tranches du barème des revenus {r.annee_revenus}"
                + (", sur les parts de base (quotient plafonné)." if r.droits.plafonne else ".")
            ),
        ))

    hypotheses = [
        f"Barème, décote, quotient familial et niches des revenus {r.annee_revenus} (loi de "
        "finances pour 2026), recoupés au calcul officiel de l'administration.",
        "Revenus déclarés nets dans leur catégorie (bénéfices, fonciers) ; les déductions "
        "forfaitaires et abattements sont appliqués par le calcul.",
        "Réductions Pinel, Girardin et logement social : montant de l'année déclaré, "
        "investissements réalisés depuis 2015 (plafond propre outre-mer de 40 000 € et "
        "30 600 €, ou 15 % et 11 % du revenu sur option).",
        "Revenus de source étrangère et plus-values à abattement pour durée de détention "
        "non calculés.",
    ]
    if r.cdhr_detail is not None and r.cdhr_detail.plancher_retenu > 0:
        hypotheses.append(
            "Contribution différentielle : revenus exceptionnels comptés en entier (le "
            "traitement au quart sur demande n'est pas appliqué), prélèvements libératoires "
            "de l'assurance-vie non comptés."
        )
    if r.csg_deductible_annee_suivante:
        hypotheses.append(
            "CSG déductible de l'année suivante : effet estimé au taux marginal de cette "
            "année, le barème de l'année suivante n'étant pas connu."
        )
    if r.rfr_estime and r.cehr:
        hypotheses.append(
            "Revenu fiscal de référence estimé (revenu imposable, revenus au prélèvement "
            "forfaitaire, épargne retraite déduite) ; celui de l'avis fait foi."
        )
    if r.revenus_exceptionnels and r.cehr:
        hypotheses.append(
            "Contribution sur les hauts revenus calculée sans le système du quotient des "
            "revenus exceptionnels."
        )
    if r.domicile != "metropole":
        hypotheses.append(
            "Réfaction outre-mer appliquée selon le domicile fiscal au 31 décembre de "
            "l'année des revenus."
        )
    avertissements = list(r.remarques)
    if negatifs:
        avertissements.append("Montants négatifs saisis comptés pour zéro.")
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=tableau,
        avertissements=tuple(avertissements),
        tableaux=tuple(tableaux),
        graphiques=tuple(graphiques),
    )
