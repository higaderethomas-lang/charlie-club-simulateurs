"""Une société civile immobilière à l'impôt sur le revenu, ou à l'impôt sur les sociétés.

Que reste-t-il chaque année aux associés selon le régime ? Deux mécaniques :

- À L'IMPÔT SUR LE REVENU, la société est transparente. Le résultat foncier (loyers moins charges
  et intérêts) est imposé chez les associés, à leur tranche marginale et aux prélèvements sociaux
  des revenus fonciers, QU'IL SOIT DISTRIBUÉ OU NON.
- À L'IMPÔT SUR LES SOCIÉTÉS, la société amortit l'immeuble, paie son impôt, et les associés ne
  sont imposés que sur ce qu'elle leur DISTRIBUE, au prélèvement forfaitaire unique.

CE QUE CE MODULE NE CALCULE PAS, et c'est la moitié de la décision : LA SORTIE. À l'impôt sur les
sociétés, la plus-value de cession de l'immeuble se calcule sur sa valeur nette comptable (les
amortissements déduits chaque année reviennent d'un coup), sans abattement pour durée de
détention, puis la distribution est imposée une seconde fois. À l'impôt sur le revenu, c'est la
plus-value des particuliers, exonérée d'impôt après vingt-deux ans. L'économie annuelle de l'impôt
sur les sociétés se paie à la revente : la lecture le dit, et le calculateur de plus-value
immobilière chiffre la branche « impôt sur le revenu ».

TOUT EST DÉCLARÉ : loyers, charges, intérêts, amortissement de l'année (il relève d'un plan
comptable, art. 39, que le moteur ne bâtit pas), tranche marginale (et la réfaction outre-mer des
associés quand elle joue encore à la marge, `impot_revenu.impot_marginal` : elle réduit leur impôt
du barème, pas le prélèvement forfaitaire unique de la distribution), part du résultat distribuée.
L'option pour l'impôt sur les sociétés est IRRÉVOCABLE passé le cinquième exercice : le dire fait
partie du résultat.

QUATRE MODES, deux colonnes optionnelles :
- EN DIRECT, quand des frais propres à la société sont saisis (`frais_societe` : comptabilité,
  déclaration, banque) : les mêmes revenus fonciers, sans ces frais. Ils sont déductibles dans la
  société, pour leur montant réel à l'impôt sur le revenu (honoraires versés à un tiers pour la
  comptabilité et les déclarations fiscales, BOI-RFPI-BASE-20-10 § 60) comme à l'impôt sur les
  sociétés. Sans eux, la détention en direct s'impose comme la société à l'impôt sur le revenu :
  pas de colonne de plus.
- PARTS DÉMEMBRÉES, quand la tranche de l'usufruitier est saisie : la société à l'impôt sur le
  revenu, son résultat courant imposé chez l'usufruitier, le nu-propriétaire n'étant pas imposé
  sur ce résultat ; un déficit revient au nu-propriétaire (art. 8 du CGI,
  BOI-BIC-CHAMP-70-20-10-20 § 100 à 150, sauf convention de répartition enregistrée avant la
  clôture). La valeur des droits démembrés relève du calculateur du démembrement, pas d'ici.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.impot_revenu import impot_marginal
from calculateurs_charlie.fiscalite.impot_societes import calculer_impot_societes
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

TMI_VALIDES = (0.0, 11.0, 30.0, 41.0, 45.0)
# Prélèvement forfaitaire unique, part d'impôt (art. 200 A). Les prélèvements sociaux
# s'y ajoutent, au taux du millésime.
_TAUX_PFU_IR_PCT = 12.8


@dataclass(frozen=True)
class ResultatSocieteCivile:
    loyers_annuels: float
    charges: float
    interets: float
    amortissement: float
    annee: int
    tmi_pct: float
    # Impôt sur le revenu
    resultat_foncier: float
    deficit_foncier: float
    impot_associes_ir: float
    taux_ps_foncier_pct: float
    net_ir: float
    # Impôt sur les sociétés
    resultat_fiscal_is: float
    deficit_is: float
    impot_societes: float
    resultat_net_is: float
    distribution: float
    impot_distribution: float
    taux_pfu_pct: float
    net_is: float
    # Comparaison
    regime_le_moins_impose: str  # "ir" | "is" | "indifferent"
    ecart: float
    # Le taux de réfaction outre-mer appliqué à l'impôt des associés (0 : aucune), et le
    # millésime où la réfaction déclarée n'est pas écrite (calcul à la tranche pleine).
    refaction_outre_mer_pct: float = 0.0
    refaction_ecartee: int | None = None
    # Les deux modes de plus (cf. l'en-tête) ; None quand leur donnée n'est pas saisie.
    frais_societe: float = 0.0
    impot_direct: float | None = None
    net_direct: float | None = None
    tmi_usufruitier_pct: float | None = None
    impot_usufruitier: float | None = None
    net_demembre: float | None = None


def comparer_societe_civile(
    *,
    loyers_annuels: float | None,
    charges: float | None,
    interets: float | None = None,
    amortissement: float | None = None,
    tmi_pct: float | None,
    annee: int | None,
    part_distribuee_pct: float | None = None,
    taux_reduit: bool = True,
    refaction_outre_mer: str | None = None,
    frais_societe: float | None = None,
    tmi_usufruitier_pct: float | None = None,
) -> ResultatSocieteCivile | None:
    """Les deux régimes côte à côte sur une année d'exploitation, ou None.

    `part_distribuee_pct` absente vaut 100 : tout le résultat net est distribué, ce qui
    rend les deux colonnes comparables (à l'impôt sur le revenu, tout est imposé de
    toute façon).

    LE NET compare ce qui reste aux associés du RÉSULTAT, avant remboursement du capital
    emprunté : il n'est pas un flux de trésorerie.
    """
    if loyers_annuels is None or loyers_annuels <= 0 or charges is None or charges < 0:
        return None
    interets = 0.0 if interets is None else float(interets)
    amortissement = 0.0 if amortissement is None else float(amortissement)
    frais = 0.0 if frais_societe is None else float(frais_societe)
    part = 100.0 if part_distribuee_pct is None else float(part_distribuee_pct)
    if interets < 0 or amortissement < 0 or frais < 0 or not (0.0 <= part <= 100.0):
        return None
    if tmi_pct not in TMI_VALIDES or annee is None:
        return None
    if tmi_usufruitier_pct is not None and tmi_usufruitier_pct not in TMI_VALIDES:
        return None
    im = impot_marginal(tmi_pct, refaction_outre_mer=refaction_outre_mer, annee_revenus=annee)
    if im is None:
        return None
    im_usufruitier = None
    if tmi_usufruitier_pct is not None:
        im_usufruitier = impot_marginal(
            tmi_usufruitier_pct, refaction_outre_mer=refaction_outre_mer, annee_revenus=annee,
        )
        if im_usufruitier is None:
            return None
    ps_foncier = taux_prelevements_sociaux(annee, "revenus_fonciers")
    ps_dividendes = taux_prelevements_sociaux(annee, "placement")
    if ps_foncier is None or ps_dividendes is None:
        return None

    # En direct, sans les frais propres à la société ; dans la société, ils viennent en
    # charge, à l'impôt sur le revenu comme à l'impôt sur les sociétés.
    exploitation_directe = loyers_annuels - charges - interets
    exploitation = exploitation_directe - frais

    # Impôt sur le revenu : le résultat foncier, imposé chez les associés.
    resultat_foncier = max(0.0, exploitation)
    deficit_foncier = max(0.0, -exploitation)
    impot_ir = resultat_foncier * (im.taux_pct + ps_foncier) / 100.0
    net_ir = exploitation - impot_ir

    # Impôt sur les sociétés : l'amortissement vient en charge, l'associé n'est imposé
    # que sur la distribution.
    fiscal = exploitation - amortissement
    is_ = calculer_impot_societes(benefice=fiscal, annee=annee, taux_reduit=taux_reduit)
    if is_ is None:
        return None
    resultat_net = max(0.0, fiscal) - is_.impot
    distribution = resultat_net * part / 100.0
    taux_pfu = round(_TAUX_PFU_IR_PCT + ps_dividendes, 2)
    impot_distribution = distribution * taux_pfu / 100.0
    # Ce qui reste du résultat d'exploitation une fois les deux impôts payés.
    net_is = exploitation - is_.impot - impot_distribution

    total_ir = impot_ir
    total_is = is_.impot + impot_distribution
    ecart = total_ir - total_is
    if abs(ecart) < 1.0:
        regime = "indifferent"
    else:
        regime = "is" if ecart > 0 else "ir"

    def e(n: float) -> float:
        return float(arrondi_half_up(n, 0))

    impot_direct = net_direct = None
    if frais > 0:
        impot_direct = max(0.0, exploitation_directe) * (im.taux_pct + ps_foncier) / 100.0
        net_direct = exploitation_directe - impot_direct
    impot_usufruitier = net_demembre = None
    if im_usufruitier is not None:
        impot_usufruitier = resultat_foncier * (im_usufruitier.taux_pct + ps_foncier) / 100.0
        net_demembre = exploitation - impot_usufruitier

    return ResultatSocieteCivile(
        loyers_annuels=loyers_annuels,
        charges=charges,
        interets=interets,
        amortissement=amortissement,
        annee=annee,
        tmi_pct=tmi_pct,
        resultat_foncier=e(resultat_foncier),
        deficit_foncier=e(deficit_foncier),
        impot_associes_ir=e(impot_ir),
        taux_ps_foncier_pct=ps_foncier,
        net_ir=e(net_ir),
        resultat_fiscal_is=e(max(0.0, fiscal)),
        deficit_is=e(max(0.0, -fiscal)),
        impot_societes=e(is_.impot),
        resultat_net_is=e(resultat_net),
        distribution=e(distribution),
        impot_distribution=e(impot_distribution),
        taux_pfu_pct=taux_pfu,
        net_is=e(net_is),
        regime_le_moins_impose=regime,
        ecart=e(abs(ecart)),
        refaction_outre_mer_pct=im.refaction_pct,
        refaction_ecartee=im.refaction_ecartee,
        frais_societe=e(frais),
        impot_direct=None if impot_direct is None else e(impot_direct),
        net_direct=None if net_direct is None else e(net_direct),
        tmi_usufruitier_pct=tmi_usufruitier_pct,
        impot_usufruitier=None if impot_usufruitier is None else e(impot_usufruitier),
        net_demembre=None if net_demembre is None else e(net_demembre),
    )
