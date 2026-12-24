"""Droits de succession sur une part DÉCLARÉE, et le volet assurance-vie.

L'utilisateur DÉCLARE la part taxable d'UN héritier et son lien avec le défunt. Ce module ne
reconstitue jamais une masse, ne calcule ni dévolution ni réserve, n'arbitre aucune représentation
: cela relève du notaire. Ce qu'il applique : des tables publiques et stables.

Les trois régimes qui se croisent dans un décès, chacun sur son texte :
- droits de succession : abattements de l'art. 779 (enfant 100 000, frère/soeur 15 932,
  neveu/nièce 7 967, handicap +159 325) et 788 IV (1 594 à défaut d'autre abattement, le cas du
  petit-enfant hors représentation), barème de l'art. 777 ; l'ÉPOUX ET LE PARTENAIRE DE PACS SONT
  EXONÉRÉS (art. 796-0 bis, loi TEPA 2007) ;
- assurance-vie, primes versées AVANT 70 ans : prélèvement sui generis de l'art. 990 I, par
  bénéficiaire : abattement 152 500, puis 20 % jusqu'à 700 000 et 31,25 % au-delà ; exonéré pour
  l'époux/PACS ;
- assurance-vie, primes versées APRÈS 70 ans : art. 757 B, les PRIMES (pas les produits) au-delà
  d'un abattement GLOBAL de 30 500 réintègrent l'assiette des droits de succession. L'abattement
  étant global à tous les bénéficiaires, la part qui revient à CE bénéficiaire est déclarée.

Millésime : ces valeurs datent de 2007 à 2014 selon les textes ; elles se revérifient à chaque loi
de finances (779 et 777 vérifiés le 2026-09-11).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.droits_donation import ABATTEMENT_HANDICAP
from calculateurs_charlie.fiscalite.droits_donation import LIENS as _LIENS_DONATION
from calculateurs_charlie.fiscalite.droits_donation import _droits_bareme
from calculateurs_charlie.fiscalite.droits_donation import droits_sur_tranches_libres
from calculateurs_charlie.texte.formats_fr import arrondi_half_up, euro_precis

LIENS = _LIENS_DONATION  # même liste fermée que la donation

# Abattements SUCCESSION (ils diffèrent de la donation : le petit-enfant n'a
# pas les 31 865 du 790 B, qui est un texte de DONATION).
_ABATTEMENT_PAR_DEFAUT = 1_594.0  # art. 788, IV : à défaut d'autre abattement
_ABATTEMENTS_SUCCESSION: dict[str, float] = {
    "enfant": 100_000.0,
    "epoux_pacs": 0.0,  # exonéré : l'abattement ne sert jamais
    "petit_enfant": _ABATTEMENT_PAR_DEFAUT,
    "arriere_petit_enfant": _ABATTEMENT_PAR_DEFAUT,
    "frere_soeur": 15_932.0,
    "neveu_niece": 7_967.0,
    "parent_4e_degre": _ABATTEMENT_PAR_DEFAUT,
    "autre": _ABATTEMENT_PAR_DEFAUT,
}

ABATTEMENT_990I = 152_500.0
_TRANCHE_990I = 700_000.0
_TAUX_990I_1 = 20.0
_TAUX_990I_2 = 31.25

ABATTEMENT_757B_GLOBAL = 30_500.0


@dataclass(frozen=True)
class ResultatSuccession:
    part_taxable: float
    lien: str
    exonere: bool
    abattement_applique: float
    base_succession: float
    droits_succession: float
    capitaux_avant_70: float
    prelevement_990i: float
    primes_apres_70_reintegrees: float
    total: float
    net_transmis: float
    taux_global_pct: float
    avertissements: tuple[str, ...]
    # Les primes d'assurance-vie versées après 70 ans, EN ENTIER : elles sont transmises (le net
    # les compte), seule leur part au-delà de l'abattement du 757 B entre à l'assiette
    # (`primes_apres_70_reintegrees`).
    primes_apres_70: float = 0.0


def _prelevement_990i(capitaux: float) -> float:
    base = max(0.0, capitaux - ABATTEMENT_990I)
    if base <= 0:
        return 0.0
    premiere = min(base, _TRANCHE_990I) * _TAUX_990I_1 / 100.0
    seconde = max(0.0, base - _TRANCHE_990I) * _TAUX_990I_2 / 100.0
    return premiere + seconde


def calculer_succession(
    *,
    part_taxable: float | None,
    lien: str | None,
    handicap: bool = False,
    abattement_consomme: float = 0.0,
    base_taxable_anterieure: float = 0.0,
    capitaux_avant_70: float = 0.0,
    primes_apres_70: float = 0.0,
    abattement_757b_disponible: float | None = None,
    tranches_occupees_anterieures: tuple[float, ...] | None = None,
    beneficiaires_757b: int = 1,
) -> ResultatSuccession | None:
    """Les droits d'UN héritier ou bénéficiaire, sur des parts déclarées, ou None.

    `abattement_consomme` : ce que les donations de moins de quinze ans ont déjà pris sur
    l'abattement personnel (art. 784, déclaré, jamais reconstitué). `base_taxable_anterieure` : la
    base déjà taxée par ces mêmes donations - le rappel de l'art. 784 vaut aussi au décès, pour la
    PROGRESSIVITÉ : la part successorale entre au barème là où la dernière donation s'est arrêtée,
    même mécanique que `calculer_donation`. `abattement_757b_disponible` : la part des 30 500
    GLOBAUX affectée à ce bénéficiaire ; à défaut, la totalité, et l'hypothèse le dit - le partage
    entre bénéficiaires est un fait, pas un calcul. `tranches_occupees_anterieures` : l'occupation
    des tranches par les donations rappelées, quand l'une relève d'un barème d'avant le 31/07/2011
    (`droits_donation.tranches_occupees`) ; elle remplace la base antérieure. `beneficiaires_757b`
    : le nombre de bénéficiaires recevant chacun ces mêmes primes après 70 ans. Sans part
    déclarée, l'abattement GLOBAL se répartit à parts égales entre eux, jamais compté une fois par
    bénéficiaire (deux héritiers à 100 000 EUR de primes : 15 250 EUR chacun, pas 30 500).
    """
    if part_taxable is None or part_taxable < 0 or lien not in LIENS:
        return None
    if abattement_consomme < 0 or capitaux_avant_70 < 0 or primes_apres_70 < 0:
        return None
    if base_taxable_anterieure < 0:
        return None
    if part_taxable == 0 and capitaux_avant_70 == 0 and primes_apres_70 == 0:
        return None

    avertissements: list[str] = []
    transmis_total = part_taxable + capitaux_avant_70 + primes_apres_70

    if lien == "epoux_pacs":
        # Art. 796-0 bis : exonération totale de droits, et le 990 I l'écarte aussi. Le résultat
        # est un vrai zéro, pas une absence de calcul.
        return ResultatSuccession(
            part_taxable=part_taxable,
            lien=lien,
            exonere=True,
            abattement_applique=0.0,
            base_succession=0.0,
            droits_succession=0.0,
            capitaux_avant_70=capitaux_avant_70,
            prelevement_990i=0.0,
            primes_apres_70_reintegrees=0.0,
            total=0.0,
            net_transmis=float(arrondi_half_up(transmis_total, 0)),
            taux_global_pct=0.0,
            primes_apres_70=primes_apres_70,
            avertissements=(
                "Le conjoint survivant et le partenaire de PACS sont exonérés "
                "de droits de succession et du prélèvement de l'article 990 I "
                "(art. 796-0 bis du CGI).",
            ),
        )

    # 757 B : les primes au-delà de l'abattement réintègrent l'assiette.
    partage_757b = max(1, beneficiaires_757b)
    disponible_757b = (
        ABATTEMENT_757B_GLOBAL / partage_757b
        if abattement_757b_disponible is None
        else max(0.0, min(abattement_757b_disponible, ABATTEMENT_757B_GLOBAL))
    )
    if primes_apres_70 > 0 and abattement_757b_disponible is None and partage_757b > 1:
        avertissements.append(
            f"L'abattement de {euro_precis(ABATTEMENT_757B_GLOBAL)} de l'article 757 B est global à tous "
            f"les bénéficiaires : il est ici réparti à parts égales entre les "
            f"{partage_757b} héritiers recevant ces mêmes primes, soit "
            f"{euro_precis(disponible_757b)} chacun."
        )
    elif primes_apres_70 > 0 and abattement_757b_disponible is None:
        avertissements.append(
            f"L'abattement de {euro_precis(ABATTEMENT_757B_GLOBAL)} de l'article 757 B est global à tous "
            "les bénéficiaires : il est ici supposé entièrement disponible "
            "pour celui-ci."
        )
    reintegre = max(0.0, primes_apres_70 - disponible_757b)

    abattement_plein = _ABATTEMENTS_SUCCESSION[lien]
    if handicap:
        # Il s'ajoute à l'abattement personnel (art. 779), jamais aux 1 594 EUR de l'art. 788, IV,
        # qui ne valent qu'à défaut d'un autre (BOI-ENR-DMTG-10-50-20, § 190 et 200).
        par_defaut = abattement_plein == _ABATTEMENT_PAR_DEFAUT
        abattement_plein = ABATTEMENT_HANDICAP + (0.0 if par_defaut else abattement_plein)
    abattement_restant = max(0.0, abattement_plein - abattement_consomme)
    assiette = part_taxable + reintegre
    abattement_applique = min(abattement_restant, assiette)
    base = max(0.0, assiette - abattement_applique)
    # Rappel de l'art. 784, comme en donation : la base déjà taxée occupe les
    # tranches basses, la part successorale entre au barème là où elle s'arrête.
    droits = _droits_bareme(base_taxable_anterieure + base, lien) - _droits_bareme(
        base_taxable_anterieure, lien
    )
    if tranches_occupees_anterieures is not None and lien in ("enfant", "petit_enfant", "arriere_petit_enfant"):
        droits = droits_sur_tranches_libres(base, tranches_occupees_anterieures)

    p990 = _prelevement_990i(capitaux_avant_70)

    total = droits + p990
    return ResultatSuccession(
        part_taxable=part_taxable,
        lien=lien,
        exonere=False,
        abattement_applique=float(arrondi_half_up(abattement_applique, 0)),
        base_succession=float(arrondi_half_up(base, 0)),
        droits_succession=float(arrondi_half_up(droits, 0)),
        capitaux_avant_70=capitaux_avant_70,
        prelevement_990i=float(arrondi_half_up(p990, 0)),
        primes_apres_70_reintegrees=float(arrondi_half_up(reintegre, 0)),
        total=float(arrondi_half_up(total, 0)),
        net_transmis=float(arrondi_half_up(transmis_total - total, 0)),
        taux_global_pct=float(
            arrondi_half_up(total / transmis_total * 100.0, 1)
        ),
        avertissements=tuple(avertissements),
        primes_apres_70=primes_apres_70,
    )
