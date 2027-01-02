"""Flat tax ou barème : la comparaison exacte, sur le foyer déclaré.

La question « PFU ou option barème ? » ne se tranche pas avec la TMI seule : l'option ajoute le
revenu AU barème du foyer (avec l'abattement de 40 % sur les dividendes, art. 158 3-2° du CGI),
peut faire changer de tranche, et joue sur la décote. La comparaison recalcule donc l'impôt du
foyer SANS puis AVEC le revenu, par le moteur `impot_revenu`.

Les prélèvements sociaux sont IDENTIQUES dans les deux options, mais leur taux dépend de la NATURE
du revenu : dividendes et intérêts sont des produits de placement (17,2 % jusqu'aux faits
générateurs 2025, 18,6 % en 2026), une plus-value de cession est un revenu du patrimoine (18,6 %
dès les revenus 2025, rétroactivité de la LFSS 2026). Ils s'affichent mais ne départagent pas.

LA CSG DÉDUCTIBLE DE L'OPTION (art. 154 quinquies, II : 6,8 points, inchangés par la hausse de la
CSG de la LFSS 2026, art. 12 ; brochure pratique de l'impôt sur le revenu 2026, impots.gouv.fr, p.
226 et « Principales nouveautés », relue le 2026-10-08) :
- dividendes et intérêts, prélevés à la source : 6,8 % du montant BRUT se déduisent du revenu de
  la MÊME année ; l'impôt au barème est recalculé avec la déduction (vérifié au simulateur
  officiel le 2026-10-08 : 10 000 EUR de dividendes, 680 EUR déduits) ;
- plus-value, recouvrée par voie d'avis : la CSG se déduit du revenu de l'ANNÉE SUIVANTE. Son
  effet est estimé au taux marginal du foyer et s'affiche à part, hors du total de l'année (même
  règle que la cession de titres). Sous le prélèvement forfaitaire, aucune CSG n'est déductible.

CE QUI EST SIMPLIFIÉ, ET DIT : l'option barème est GLOBALE (elle emporte tous les revenus
mobiliers du foyer de l'année - la comparaison sur un seul revenu suppose qu'il est le seul) ; les
abattements de durée sur titres acquis avant 2018 ne sont pas appliqués.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

_TAUX_PFU_IR_PCT = 12.8
_ABATTEMENT_DIVIDENDES_PCT = 40.0
# Points de CSG déductibles sous l'option barème (art. 154 quinquies, II), par millésime
# des revenus : 6,8 depuis la CSG à 9,2 % (2018), maintenus quand la LFSS 2026 la porte à
# 10,6 % (brochure pratique 2026, relue le 2026-10-08) ; l'article n'est pas modifié par la loi de
# finances pour 2027.
_CSG_DEDUCTIBLE_POINTS: dict[int, float] = {a: 6.8 for a in range(2018, 2028)}

NATURES = ("dividendes", "plus_value", "interets")


@dataclass(frozen=True)
class ResultatFlatTax:
    montant: float
    nature: str
    ir_pfu: float
    ir_bareme: float
    prelevements_sociaux: float
    taux_ps_pct: float
    total_pfu: float
    total_bareme: float
    option_conseillee: str  # "pfu" | "bareme" | "indifferent"
    ecart: float
    tmi_pct: float
    # La CSG déductible de l'option barème : déduite l'année même (dividendes,
    # intérêts, déjà dans `ir_bareme`) ou l'année suivante (plus-value, estimée à part).
    csg_deductible: float = 0.0
    csg_deductible_annee_suivante: bool = False
    economie_csg_annee_suivante: float = 0.0
    # CE QUE CHAQUE OPTION IMPOSE : au prélèvement forfaitaire unique, le montant brut ; à
    # l'option barème, le montant après l'abattement de 40 % des dividendes et, pour un revenu
    # prélevé à la source, après la CSG déductible de l'année même.
    base_pfu: float = 0.0
    base_bareme: float = 0.0
    abattement_dividendes: float = 0.0


def comparer_flat_tax_bareme(
    *,
    montant: float | None,
    nature: str | None,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    situation: str | None,
    annee_revenus: int | None,
    domicile: str | None = None,
    annee_ps: int | None = None,
) -> ResultatFlatTax | None:
    """PFU contre option barème sur un revenu déclaré, ou None si l'essentiel manque.

    `annee_ps` : le millésime des prélèvements sociaux et de la CSG déductible, quand il diffère
    du barème de l'impôt appliqué (revenus 2026 avant la loi de finances : le barème 2025
    s'applique faute de mieux, mais les taux sociaux 2026 sont votés et s'appliquent). Par
    défaut, `annee_revenus`."""
    if montant is None or montant <= 0 or nature not in NATURES:
        return None
    assiette_ps = "patrimoine" if nature == "plus_value" else "placement"
    annee_sociale = annee_revenus if annee_ps is None else annee_ps
    taux_ps = taux_prelevements_sociaux(annee_sociale, assiette_ps)
    points_csg = _CSG_DEDUCTIBLE_POINTS.get(annee_sociale)
    if taux_ps is None or points_csg is None:
        return None
    sans = calculer_impot_revenu(
        revenu_imposable=revenu_imposable,
        nombre_parts=nombre_parts,
        annee_revenus=annee_revenus,
        situation=situation,
        domicile=domicile,
    )
    if sans is None:
        return None

    revenu_percu = float(arrondi_half_up(montant, 0))
    abattement = (
        float(arrondi_half_up(montant * _ABATTEMENT_DIVIDENDES_PCT / 100.0, 0))
        if nature == "dividendes" else 0.0
    )
    csg_deductible = float(arrondi_half_up(montant * points_csg / 100.0, 0))
    annee_suivante = nature == "plus_value"
    base_bareme = max(0.0, revenu_percu - abattement - (0.0 if annee_suivante else csg_deductible))
    avec = calculer_impot_revenu(
        revenu_imposable=max(0.0, sans.revenu_imposable + base_bareme),
        nombre_parts=nombre_parts,
        annee_revenus=annee_revenus,
        situation=situation,
        domicile=domicile,
    )
    if avec is None:
        return None

    # LE TOTAL EST LA SOMME DES POSTES IMPRIMÉS : chaque poste s'arrondit à l'euro, le total les
    # additionne ; le tableau tombe juste.
    ir_pfu = float(arrondi_half_up(montant * _TAUX_PFU_IR_PCT / 100.0, 0))
    ir_bareme = avec.impot_du - sans.impot_du
    ps = float(arrondi_half_up(montant * taux_ps / 100.0, 0))

    total_pfu = ir_pfu + ps
    total_bareme = ir_bareme + ps
    ecart = total_pfu - total_bareme
    if abs(ecart) < 1.0:
        option = "indifferent"
    else:
        option = "bareme" if ecart > 0 else "pfu"

    return ResultatFlatTax(
        montant=montant,
        nature=nature,
        ir_pfu=float(arrondi_half_up(ir_pfu, 0)),
        ir_bareme=float(arrondi_half_up(ir_bareme, 0)),
        prelevements_sociaux=float(arrondi_half_up(ps, 0)),
        taux_ps_pct=taux_ps,
        total_pfu=float(arrondi_half_up(total_pfu, 0)),
        total_bareme=float(arrondi_half_up(total_bareme, 0)),
        option_conseillee=option,
        ecart=float(arrondi_half_up(abs(ecart), 0)),
        tmi_pct=avec.tmi_pct,
        csg_deductible=csg_deductible,
        csg_deductible_annee_suivante=annee_suivante,
        economie_csg_annee_suivante=(
            float(arrondi_half_up(csg_deductible * avec.tmi_pct / 100.0, 0))
            if annee_suivante else 0.0
        ),
        base_pfu=revenu_percu,
        base_bareme=base_bareme,
        abattement_dividendes=abattement,
    )
