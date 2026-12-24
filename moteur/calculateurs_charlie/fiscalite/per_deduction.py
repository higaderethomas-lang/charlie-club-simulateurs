"""PER individuel : plafond de déduction et économie d'impôt d'un versement.

Deux formules du texte et une composition :
- SALARIÉ (art. 163 quatervicies) : 10 % des revenus d'activité de l'année PRÉCÉDENTE, retenus
  dans la limite de 8 PASS de l'année précédente ; plancher de 10 % du PASS de l'année précédente
  ;
- TNS (art. 154 bis) : 10 % du bénéfice dans la limite de 8 PASS, majorés de 15 % de la fraction
  du bénéfice comprise entre 1 et 8 PASS (PASS de l'année) ;
- l'ÉCONOMIE se mesure en recalculant l'impôt du foyer SANS puis AVEC la déduction, par le moteur
  `impot_revenu` : « TMI x versement » devient faux dès que le versement fait changer de tranche
  ou joue sur la décote.

Le PASS est un barème millésimé (arrêtés au JORF, valeurs vérifiées). Un millésime absent refuse,
comme partout.

LES OPTIONS DU CALCUL « PER », le « disponible fiscal » :
- LE PLAFOND DE L'AVIS fait foi quand il est saisi : l'avis d'imposition imprime le plafond de
  l'année, reports des années non utilisées compris (art. 163 quatervicies, I-2) ; il remplace
  alors la formule ET les reports saisis à la main ;
- LES COTISATIONS DÉJÀ PRISES SUR LE PLAFOND (article 83, PER d'entreprise obligatoire,
  abondements de l'employeur, Madelin) viennent en moins ;
- LA MUTUALISATION (art. 163 quatervicies, I-3) : les époux et partenaires de Pacs soumis à
  imposition commune peuvent ajouter le plafond non utilisé du conjoint, sur option de la
  déclaration. Elle ne joue que pour un couple, et le résultat dit la part du versement qui
  l'utilise.

LA LOI DE FINANCES POUR 2026 (loi n° 2026-103), relue le 2026-10-08 :
- art. 9 : les versements faits à partir de 70 ans ne sont plus déductibles, à compter du 1er
  janvier 2026 ; ils restent possibles, au régime des versements non déduits ;
- art. 10 : le report des plafonds non utilisés passe de trois à cinq ans « à compter de
  l'imposition des revenus de l'année 2026 » (BOI-IR-BASE-20-50-30-20260810 § 40, relu le
  2026-10-16) : la limite de 2026 (celle de l'avis 2026, calculée sur les revenus de 2025) se
  reporte cinq ans ; celles de 2023 à 2025 gardent leurs trois ans (service-public F34982,
  vérifiée le 2026-10-12). La montée est progressive, cinq années pleines en 2031. Aucune durée
  n'est codée ici : les reports se saisissent, ou se lisent sur l'avis, qui les imprime ;
- la mutualisation est SANS OBJET dès qu'un membre du couple a 70 ans, à compter du 1er janvier
  2026 (lecture du même BOFiP ; la loi ne le dit pas en ces termes).

L'ASSIETTE D'UN SALARIÉ EST NETTE DE FRAIS PROFESSIONNELS. Les « revenus d'activité
professionnelle » du 163 quatervicies s'entendent nets de cotisations et de frais professionnels
(service-public F34982 : « 10 % des revenus professionnels de 2025, nets de cotisations sociales
et de frais professionnels »). L'avis porte les salaires DÉCLARÉS : `avant_frais_professionnels`
leur retire la déduction forfaitaire de 10 % de leur année (`frais_professionnels`, minimum et
maximum du millésime). Un salarié aux frais réels saisit le plafond de l'avis, qui fait foi.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.frais_professionnels import deduire_frais_professionnels
from calculateurs_charlie.fiscalite.impot_revenu import ResultatImpotRevenu, calculer_impot_revenu
from calculateurs_charlie.retraite.bareme_sam import PASS_ANNUEL
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

# Les versements à partir de cet âge ne déduisent plus rien, à compter du 1er janvier 2026.
AGE_FIN_DEDUCTION = 70
ANNEE_FIN_DEDUCTION_70_ANS = 2026

# Plafond annuel de la sécurité sociale, par année CIVILE (arrêtés au JORF, vérifiés le
# 2026-09-11 ; 2022 et 2023 : 12 x le mensuel lu au JORF). Une seule table,
# `retraite.bareme_sam.PASS_ANNUEL` ; les millésimes de l'épargne retraite partent de 2022.
PASS: dict[int, float] = {annee: float(v) for annee, v in PASS_ANNUEL.items() if annee >= 2022}

STATUTS = ("salarie", "tns")


@dataclass(frozen=True)
class ResultatPerDeduction:
    plafond_annuel: float
    plafond_disponible: float
    versement: float
    versement_deductible: float
    versement_non_deductible: float
    impot_sans_versement: float
    impot_avec_versement: float
    economie_impot: float
    effort_net: float
    taux_de_financement_pct: float
    # D'où vient le plafond disponible : « avis » ou « formule ».
    origine_plafond: str = "formule"
    cotisations_deja_deduites: float = 0.0
    plafond_conjoint_mutualise: float = 0.0
    # La part du versement déduite sur le plafond du conjoint (mutualisation).
    deduit_sur_le_conjoint: float = 0.0
    # La loi de finances pour 2026 : versement à 70 ans ou plus, non déductible ;
    # mutualisation écartée quand un membre du couple a 70 ans.
    non_deductible_apres_70_ans: bool = False
    mutualisation_ecartee_70_ans: bool = False
    # L'âge du souscripteur n'est pas saisi pour un versement de 2026 ou après : la déduction
    # suppose moins de 70 ans, et le résultat le dit.
    age_non_saisi_regle_70_ans: bool = False
    # L'assiette du plafond calculé : les revenus saisis, et ce qu'ils deviennent nets de la
    # déduction forfaitaire quand ce sont des salaires déclarés.
    revenus_saisis: float | None = None
    revenus_nets_de_frais: float | None = None
    annee_assiette: int | None = None


def assiette_salarie(
    revenus_professionnels: float | None, annee_revenus: int | None, *, avant_frais: bool
) -> float | None:
    """Les revenus d'un salarié nets de frais professionnels, de l'année PRÉCÉDENTE (celle
    que le texte vise) : déduction forfaitaire retirée quand `avant_frais`, ou None (son
    millésime n'est pas chargé)."""
    if revenus_professionnels is None or annee_revenus is None:
        return None
    if not avant_frais:
        return revenus_professionnels
    d = deduire_frais_professionnels(revenu=revenus_professionnels, annee_revenus=annee_revenus - 1)
    return None if d is None else d.revenu_net


def plafond_deduction(
    *,
    statut: str | None,
    revenus_professionnels: float | None,
    annee_revenus: int | None,
    avant_frais_professionnels: bool = False,
) -> float | None:
    """Le plafond de l'année, ou None. `revenus_professionnels` : ceux de l'année de référence du
    texte (N-1 pour un salarié, le bénéfice de l'année pour un TNS). Ceux d'un salarié sont nets
    de frais professionnels, sauf `avant_frais_professionnels` (des salaires déclarés).
    """
    if (
        statut not in STATUTS
        or revenus_professionnels is None
        or revenus_professionnels < 0
        or annee_revenus is None
    ):
        return None
    annee_pass = annee_revenus - 1 if statut == "salarie" else annee_revenus
    pass_annuel = PASS.get(annee_pass)
    if pass_annuel is None:
        return None
    if statut == "salarie":
        revenus_professionnels = assiette_salarie(
            revenus_professionnels, annee_revenus, avant_frais=avant_frais_professionnels
        )
        if revenus_professionnels is None:
            return None

    if statut == "salarie":
        assiette = min(revenus_professionnels, 8.0 * pass_annuel)
        return max(0.10 * assiette, 0.10 * pass_annuel)

    assiette = min(revenus_professionnels, 8.0 * pass_annuel)
    majoration = 0.15 * max(0.0, assiette - pass_annuel)
    return max(0.10 * assiette + majoration, 0.10 * pass_annuel)


def calculer_per_deduction(
    *,
    versement: float | None,
    statut: str | None,
    revenus_professionnels: float | None,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    situation: str | None,
    annee_revenus: int | None,
    plafonds_reportes: float = 0.0,
    domicile: str | None = None,
    plafond_avis: float | None = None,
    cotisations_deja_deduites: float | None = None,
    plafond_conjoint: float | None = None,
    age_souscripteur: int | None = None,
    age_conjoint: int | None = None,
    annee_versement: int | None = None,
    annee_plafond: int | None = None,
    avant_frais_professionnels: bool = False,
) -> ResultatPerDeduction | None:
    """Le plafond, la part déductible du versement et l'économie exacte, ou None.

    `plafond_avis` : le plafond imprimé sur l'avis (reports compris) ; saisi, il fait foi
    et les revenus professionnels ne sont plus nécessaires. `plafond_conjoint` : le plafond
    non utilisé du conjoint, ajouté pour un couple seulement (mutualisation).
    `annee_plafond` : l'année du plafond quand le barème de l'impôt de cette année n'est pas
    encore voté (`annee_revenus` désigne alors le dernier barème publié)."""
    annee_plafond = annee_plafond or annee_revenus
    if versement is None or versement <= 0 or plafonds_reportes < 0:
        return None
    deja = cotisations_deja_deduites or 0.0
    conjoint = plafond_conjoint or 0.0
    if deja < 0 or conjoint < 0 or (plafond_avis is not None and plafond_avis < 0):
        return None
    if plafond_avis is not None:
        plafond = plafond_avis
        origine = "avis"
        reports = 0.0
    else:
        plafond = plafond_deduction(
            statut=statut,
            revenus_professionnels=revenus_professionnels,
            annee_revenus=annee_plafond,
            avant_frais_professionnels=avant_frais_professionnels,
        )
        if plafond is None:
            return None
        origine = "formule"
        reports = plafonds_reportes
    sans: ResultatImpotRevenu | None = calculer_impot_revenu(
        revenu_imposable=revenu_imposable,
        nombre_parts=nombre_parts,
        annee_revenus=annee_revenus,
        situation=situation,
        domicile=domicile,
    )
    if sans is None:
        return None

    # La règle des 70 ans suit l'année du VERSEMENT (le barème de l'année peut ne pas être encore
    # chargé : le plus récent s'applique alors).
    annee_regle = annee_versement if annee_versement is not None else annee_revenus
    regle_70 = annee_regle is not None and annee_regle >= ANNEE_FIN_DEDUCTION_70_ANS
    apres_70 = regle_70 and age_souscripteur is not None and age_souscripteur >= AGE_FIN_DEDUCTION
    conjoint_70 = regle_70 and age_conjoint is not None and age_conjoint >= AGE_FIN_DEDUCTION
    propre = max(0.0, plafond + reports - deja)
    mutualise = conjoint if situation == "couple" and not (apres_70 or conjoint_70) else 0.0
    ecartee = situation == "couple" and conjoint > 0 and (apres_70 or conjoint_70)
    disponible = 0.0 if apres_70 else propre + mutualise
    deductible = min(versement, disponible)
    sur_le_conjoint = max(0.0, deductible - propre)
    avec = calculer_impot_revenu(
        revenu_imposable=max(0.0, sans.revenu_imposable - deductible),
        nombre_parts=nombre_parts,
        annee_revenus=annee_revenus,
        situation=situation,
        domicile=domicile,
    )
    if avec is None:
        return None

    economie = sans.impot_du - avec.impot_du
    return ResultatPerDeduction(
        plafond_annuel=float(arrondi_half_up(plafond, 0)),
        plafond_disponible=float(arrondi_half_up(disponible, 0)),
        versement=versement,
        versement_deductible=float(arrondi_half_up(deductible, 0)),
        versement_non_deductible=float(arrondi_half_up(versement - deductible, 0)),
        impot_sans_versement=sans.impot_du,
        impot_avec_versement=avec.impot_du,
        economie_impot=float(arrondi_half_up(economie, 0)),
        effort_net=float(arrondi_half_up(versement - economie, 0)),
        taux_de_financement_pct=float(
            arrondi_half_up(economie / versement * 100.0, 1)
        ),
        origine_plafond=origine,
        cotisations_deja_deduites=float(arrondi_half_up(deja, 0)),
        plafond_conjoint_mutualise=float(arrondi_half_up(mutualise, 0)),
        deduit_sur_le_conjoint=float(arrondi_half_up(sur_le_conjoint, 0)),
        non_deductible_apres_70_ans=apres_70,
        mutualisation_ecartee_70_ans=ecartee,
        age_non_saisi_regle_70_ans=regle_70 and age_souscripteur is None and deductible > 0,
        revenus_saisis=revenus_professionnels if origine == "formule" else None,
        revenus_nets_de_frais=(
            assiette_salarie(revenus_professionnels, annee_plafond, avant_frais=True)
            if origine == "formule" and statut == "salarie" and avant_frais_professionnels
            else None
        ),
        annee_assiette=(
            None if origine != "formule" else
            (annee_plafond - 1 if statut == "salarie" else annee_plafond)
        ),
    )
