"""Fiscalité d'un rachat d'assurance-vie : la part de produits, l'abattement, le taux.

Assiette DÉCLARÉE : la valeur de rachat, le total des primes versées (nettes de remboursements),
le montant du rachat. La part de produits dans le rachat en découle par la règle de proportion
(produits = rachat x (valeur - primes) / valeur) : c'est un calcul, pas une reconstitution
d'historique de contrat.

Barèmes vérifiés au texte le 2026-09-11 (art. 125-0 A et 200 A du CGI) :
- abattement annuel après huit ans : 4 600 EUR (une personne) / 9 200 EUR (imposition commune),
  sur les produits ;
- primes versées À COMPTER du 27/09/2017 : 12,8 % avant huit ans ; après huit ans, 7,5 % sur les
  produits des primes jusqu'à 150 000 EUR et 12,8 % au-delà (prorata de l'art. 200 A),
  l'abattement s'imputant EN PRIORITÉ sur la fraction à 7,5 % (doctrine BOFIP). Le seuil de 150
  000 EUR s'apprécie sur les primes de TOUS les contrats de l'assuré (art. 200 A, 1 B) :
  `primes_tous_contrats` le déclare ; à défaut, les primes du contrat servent de référence et
  l'hypothèse le dit ;
- primes versées AVANT le 27/09/2017 (contrats souscrits depuis 1990) : prélèvement libératoire
  optionnel à 35 % avant quatre ans, 15 % de quatre à huit ans, 7,5 % au-delà ; à défaut d'option,
  les produits s'ajoutent au revenu imposable au barème (art. 125-0 A II) : l'impôt chiffré est
  celui de l'option, le barème ne se chiffre pas sans le revenu du foyer ;
- prélèvements sociaux : l'assiette « assurance_vie » de `prelevements_sociaux` - elle RESTE à
  17,2 % en 2026 (dérogation de la LFSS 2026), alors que d'autres revenus du capital sont à 18,6
  %.

CE QUI EST SIMPLIFIÉ, ET DIT : un seul régime de primes par calcul (un contrat mixte avant/après
2017 se traite en deux passes) ; les prélèvements sociaux déjà acquittés au fil de l'eau sur le
fonds euro ne sont pas décomptés ; en prélèvement libératoire après huit ans, l'abattement est
appliqué directement sur les produits (le texte le restitue par voie de crédit d'impôt).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

ABATTEMENT_SEUL = 4_600.0
ABATTEMENT_COUPLE = 9_200.0
SEUIL_PRIMES = 150_000.0

DUREES = ("moins_de_4_ans", "entre_4_et_8_ans", "plus_de_8_ans")
# Le prélèvement forfaitaire libératoire, sur option, des produits des primes versées avant
# le 27/09/2017 (art. 125-0 A II du CGI), selon l'ancienneté du contrat.
TAUX_PFL = {"moins_de_4_ans": 35.0, "entre_4_et_8_ans": 15.0, "plus_de_8_ans": 7.5}


# --- Le rachat complet ---
#
# - UN CONTRAT MIXTE en une passe : des primes d'avant ET d'après le 27/09/2017. Les produits
#   attachés à chaque génération sont suivis par l'assureur (BOI-RPPM-RCM-20-15, § 230 et 240, les
#   donne comme une donnée) : saisis (`produits_avant_2017_contrat`, lus sur le relevé), ils font
#   foi ; à défaut, ils se répartissent au prorata des primes, la règle que le même § 240 applique
#   aux primes comprises dans un rachat, et l'hypothèse le dit ;
# - LE SEUIL DE 150 000 EUR avec des primes anciennes : la fraction des produits des primes
#   récentes taxée à 7,5 % est (150 000 - primes d'avant le 27/09/2017 non remboursées) / primes
#   d'après non remboursées, au 31 décembre de l'année qui précède le rachat, tous contrats de
#   l'assuré (art. 200 A, 1 B, 2° b du CGI ; exemple du BOI-RPPM-RCM-20-15, § 230), bornée à [0,
#   1] ;
# - L'ABATTEMENT s'impute d'abord sur les produits des primes anciennes, puis sur la fraction à
#   7,5 %, puis sur celle à 12,8 % (BOI-RPPM-RCM-20-10-20-50, § 287 et 288) ;
# - L'OPTION POUR LE BARÈME : les produits imposables ajoutés au revenu du foyer, l'impôt refait
#   avec et sans eux par le moteur `impot_revenu` (jamais « TMI x produits ») ;
# - LES PRÉLÈVEMENTS SOCIAUX DÉJÀ ACQUITTÉS au fil de l'eau sur le fonds en euros : la part de ces
#   produits comprise dans le rachat ne les paie pas deux fois.
#
# CE QUI EST SIMPLIFIÉ, ET DIT : l'option pour le barème est GLOBALE (tous les revenus de capitaux
# mobiliers du foyer de l'année) : le calcul suppose ce rachat seul ; la CSG déductible l'année
# suivante n'est pas chiffrée ; l'abattement est supposé entier pour ce rachat ; la régularisation
# de prélèvements sociaux d'un contrat en perte n'est pas chiffrée (le minimum est zéro ;
# l'excédent prélevé au fil de l'eau est reversé au contrat, art. L136-7, III bis du code de la
# sécurité sociale).
#
# Vérifié aux textes le 2026-10-08 : art. 125-0 A et 200 A du CGI (version du 21/02/2026, LF 2026
# : taux de 12,8 % maintenu, option pour le barème devenue révocable) ; art. L136-7 II 3° et
# L136-8 IV 4° du code de la sécurité sociale (assurance-vie maintenue à 17,2 % par l'art. 12 de
# la LFSS 2026).

# Ancienneté en années pleines -> la tranche du texte.
def duree_depuis_anciennete(anciennete_ans: int | None) -> str | None:
    if anciennete_ans is None or anciennete_ans < 0:
        return None
    if anciennete_ans >= 8:
        return "plus_de_8_ans"
    return "entre_4_et_8_ans" if anciennete_ans >= 4 else "moins_de_4_ans"


TAUX_PFU_AV_PCT = 12.8
TAUX_REDUIT_AV_PCT = 7.5


@dataclass(frozen=True)
class FiscaliteRachat:
    montant_rachat: float
    duree_contrat: str
    produits: float
    produits_avant_2017: float
    produits_apres_2017: float
    abattement: float
    imposable_avant_2017: float
    imposable_taux_reduit: float
    imposable_taux_plein: float
    taux_pfl_avant_2017_pct: float
    fraction_taux_reduit_pct: float
    impot_forfaitaire: float
    base_prelevements_sociaux: float
    produits_deja_soumis: float
    taux_ps_pct: float
    prelevements_sociaux: float
    imposition_forfaitaire: float
    # L'option pour le barème, quand le foyer est déclaré (None sinon).
    impot_bareme: float | None
    imposition_bareme: float | None
    tmi_avec_rachat_pct: float | None
    option_conseillee: str | None  # "forfaitaire" | "bareme" | "indifferent" | None
    imposition_retenue: float
    net_percu: float
    taux_effectif_pct: float
    # Le prélèvement que l'assureur retient au rachat sur les produits des primes
    # récentes (acompte de l'impôt, art. 125-0 A II) : 12,8 %, ou 7,5 % après huit ans.
    prelevement_a_la_source: float


def rachat_sous_abattement(
    valeur_contrat: float | None, primes_versees: float | None, abattement: float | None
) -> float | None:
    """Le rachat brut dont les produits égalent l'abattement disponible, ou None.

    Règle de proportion inversée : produits = rachat x (valeur - primes) / valeur, donc
    rachat = abattement x valeur / (valeur - primes), borné à la valeur. Un contrat sans
    plus-value se rachète en entier sans produit."""
    if valeur_contrat is None or primes_versees is None or abattement is None:
        return None
    if valeur_contrat <= 0 or primes_versees < 0 or abattement < 0:
        return None
    gain = valeur_contrat - primes_versees
    if gain <= 0:
        return valeur_contrat
    return min(valeur_contrat, abattement * valeur_contrat / gain)


def imposer_rachat_av(
    *,
    valeur_contrat: float | None,
    primes_versees: float | None,
    montant_rachat: float | None,
    annee_rachat: int | None,
    anciennete_ans: int | None = None,
    duree_contrat: str | None = None,
    couple: bool = False,
    primes_avant_2017: float | None = None,
    produits_avant_2017_contrat: float | None = None,
    primes_tous_contrats: float | None = None,
    primes_avant_2017_tous_contrats: float | None = None,
    produits_deja_soumis_ps: float | None = None,
    abattement_deja_utilise: float | None = None,
    revenu_imposable: float | None = None,
    nombre_parts: float | None = None,
    situation: str | None = None,
    domicile: str | None = None,
    annee_revenus: int | None = None,
) -> FiscaliteRachat | None:
    """La fiscalité complète d'un rachat, ou None si l'essentiel manque ou se contredit.

    `primes_versees` : toutes les primes nettes du contrat ; `primes_avant_2017` : celles
    d'entre elles versées avant le 27/09/2017 (défaut zéro). Les primes TOUS CONTRATS
    servent au seul seuil de 150 000 EUR (défaut : celles du contrat). Le foyer
    (`revenu_imposable` hors ce rachat, parts, situation, année des revenus) ouvre la
    comparaison avec le barème ; sans lui, la voie forfaitaire est la seule chiffrée.
    """
    if valeur_contrat is None or primes_versees is None or montant_rachat is None:
        return None
    if valeur_contrat <= 0 or primes_versees < 0 or montant_rachat <= 0:
        return None
    if montant_rachat > valeur_contrat + 0.005:
        return None
    montant_rachat = min(montant_rachat, valeur_contrat)
    duree = duree_contrat if duree_contrat is not None else duree_depuis_anciennete(anciennete_ans)
    if duree not in DUREES:
        return None
    avant = primes_avant_2017 or 0.0
    if avant < 0 or avant > primes_versees + 0.005:
        return None
    tous = primes_versees if primes_tous_contrats is None else primes_tous_contrats
    tous_avant = avant if primes_avant_2017_tous_contrats is None else primes_avant_2017_tous_contrats
    if tous < primes_versees - 0.005 or tous_avant < avant - 0.005 or tous_avant > tous + 0.005:
        return None
    deja = produits_deja_soumis_ps or 0.0
    if deja < 0:
        return None
    taux_ps = taux_prelevements_sociaux(annee_rachat, "assurance_vie")
    if taux_ps is None:
        return None
    # L'IMPOSITION COMMUNE SE LIT AUSSI SUR LE FOYER : un foyer déclaré « couple » (mariage, Pacs)
    # est soumis à imposition commune, donc à l'abattement de 9 200 EUR (art. 125-0 A, I, 1° du
    # CGI).
    couple = couple or situation == "couple"

    gain = max(0.0, valeur_contrat - primes_versees)
    produits = montant_rachat * gain / valeur_contrat
    # Répartition des produits entre générations de primes : celle du relevé de
    # l'assureur quand elle est saisie, sinon au prorata des primes.
    if produits_avant_2017_contrat is not None:
        if produits_avant_2017_contrat < 0 or produits_avant_2017_contrat > gain + 0.005:
            return None
        produits_avant = montant_rachat * produits_avant_2017_contrat / valeur_contrat
    else:
        part_avant = (avant / primes_versees) if primes_versees > 0 else 0.0
        produits_avant = produits * part_avant
    produits_apres = produits - produits_avant

    abattement = 0.0
    if duree == "plus_de_8_ans":
        plafond = (ABATTEMENT_COUPLE if couple else ABATTEMENT_SEUL) - (abattement_deja_utilise or 0.0)
        abattement = max(0.0, min(plafond, produits))

    # Les primes d'après le 27/09/2017 : la fraction à taux réduit (après huit ans).
    tous_apres = tous - tous_avant
    if duree == "plus_de_8_ans":
        if tous_apres <= 0:
            fraction = 1.0
        else:
            fraction = max(0.0, min(1.0, (SEUIL_PRIMES - tous_avant) / tous_apres))
    else:
        fraction = 0.0
    produits_reduit = produits_apres * fraction
    produits_plein = produits_apres - produits_reduit

    # L'abattement : produits anciens, puis fraction à 7,5 %, puis à 12,8 %.
    reste = abattement
    imposable_avant = max(0.0, produits_avant - reste)
    reste = max(0.0, reste - produits_avant)
    imposable_reduit = max(0.0, produits_reduit - reste)
    reste = max(0.0, reste - produits_reduit)
    imposable_plein = max(0.0, produits_plein - reste)

    taux_pfl = TAUX_PFL[duree]
    impot_forfait = (
        imposable_avant * taux_pfl / 100.0
        + imposable_reduit * TAUX_REDUIT_AV_PCT / 100.0
        + imposable_plein * TAUX_PFU_AV_PCT / 100.0
    )
    # Les prélèvements sociaux : sur les produits du rachat, moins la part de ceux que
    # l'assureur a déjà soumis au fil de l'eau (au prorata du rachat dans le contrat).
    deja_dans_rachat = min(produits, deja * montant_rachat / valeur_contrat)
    base_ps = max(0.0, produits - deja_dans_rachat)
    ps = base_ps * taux_ps / 100.0

    # Le prélèvement à la source de l'assureur, sur les produits des primes récentes.
    taux_source = TAUX_REDUIT_AV_PCT if duree == "plus_de_8_ans" else TAUX_PFU_AV_PCT
    a_la_source = produits_apres * taux_source / 100.0

    impot_bareme = None
    tmi_avec = None
    if revenu_imposable is not None and situation is not None and annee_revenus is not None:
        sans = calculer_impot_revenu(
            revenu_imposable=revenu_imposable, nombre_parts=nombre_parts,
            annee_revenus=annee_revenus, situation=situation, domicile=domicile,
        )
        if sans is not None:
            avec = calculer_impot_revenu(
                revenu_imposable=sans.revenu_imposable + imposable_avant + imposable_reduit + imposable_plein,
                nombre_parts=nombre_parts, annee_revenus=annee_revenus,
                situation=situation, domicile=domicile,
            )
            if avec is not None:
                impot_bareme = avec.impot_du - sans.impot_du
                tmi_avec = avec.tmi_pct

    total_forfait = impot_forfait + ps
    total_bareme = None if impot_bareme is None else impot_bareme + ps
    option = None
    retenue = total_forfait
    if total_bareme is not None:
        ecart = total_forfait - total_bareme
        option = "indifferent" if abs(ecart) < 1.0 else ("bareme" if ecart > 0 else "forfaitaire")
        retenue = min(total_forfait, total_bareme)

    def r0(x: float) -> float:
        return float(arrondi_half_up(x, 0))

    return FiscaliteRachat(
        montant_rachat=r0(montant_rachat),
        duree_contrat=duree,
        produits=r0(produits),
        produits_avant_2017=r0(produits_avant),
        produits_apres_2017=r0(produits_apres),
        abattement=r0(abattement),
        imposable_avant_2017=r0(imposable_avant),
        imposable_taux_reduit=r0(imposable_reduit),
        imposable_taux_plein=r0(imposable_plein),
        taux_pfl_avant_2017_pct=taux_pfl,
        fraction_taux_reduit_pct=float(arrondi_half_up(fraction * 100.0, 2)),
        impot_forfaitaire=r0(impot_forfait),
        base_prelevements_sociaux=r0(base_ps),
        produits_deja_soumis=r0(deja_dans_rachat),
        taux_ps_pct=taux_ps,
        prelevements_sociaux=r0(ps),
        imposition_forfaitaire=r0(total_forfait),
        impot_bareme=None if impot_bareme is None else r0(impot_bareme),
        imposition_bareme=None if total_bareme is None else r0(total_bareme),
        tmi_avec_rachat_pct=tmi_avec,
        option_conseillee=option,
        imposition_retenue=r0(retenue),
        net_percu=r0(montant_rachat - retenue),
        taux_effectif_pct=float(arrondi_half_up(retenue / montant_rachat * 100.0, 1)),
        prelevement_a_la_source=r0(a_la_source),
    )
