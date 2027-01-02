"""Le quotient familial COMPLET : les parts d'une composition déclarée, et leur plafond.

`impot_revenu.nombre_de_parts` ne connaît que le cas courant (célibataire ou couple, enfants à
charge exclusive) et applique à toute demi-part le plafond ORDINAIRE. Or l'article 197, I, 2 du
CGI a cinq plafonds : le parent isolé (case T) voit la part de son premier enfant plafonnée à 4
262 EUR et non 3 614 ; la personne seule qui a élevé un enfant (case L) est bornée à 1 079 EUR ;
l'invalide, l'ancien combattant et le parent d'un enfant invalide ont droit à une RÉDUCTION
COMPLÉMENTAIRE de 1 801 EUR par demi-part quand le plafonnement joue ; le veuf avec enfants, à 2
011 EUR. Saisir « 2 parts » pour un parent isolé surtaxerait le foyer de 648 EUR dès 90 000 EUR de
revenu.

CE QUI EST DÉCLARÉ, ET CE QUI EST CALCULÉ. La composition est une ENTRÉE : les cases de la
déclaration (T, L, P, F, W, S), les enfants à charge exclusive, en résidence alternée, invalides.
Le module applique les articles 194, 195 et 197, I, 2 : il ne qualifie rien (il ne dit pas si un
enfant est « à charge »).

LES RÈGLES, vérifiées au texte et au simulateur officiel (simulateur-ir-ifi.impots.gouv.fr, calcul
de l'impôt 2026 sur les revenus 2025) :
- art. 194 : une part (célibataire, divorcé, veuf sans enfant) ou deux (couple) ; une demi-part
  par enfant pour les deux premiers, une part à partir du troisième. Les enfants à charge
  exclusive se rangent avant ceux en résidence alternée, qui comptent pour moitié (un quart de
  part pour chacun des deux premiers rangs, une demi-part au-delà). Le veuf avec un enfant à
  charge garde le quotient d'un couple (194, I) ;
- art. 194, II (case T) : le parent isolé gagne une demi-part s'il a un enfant à charge exclusive,
  un quart de part par enfant en résidence alternée (deux au plus) sinon ;
- art. 195 : une demi-part pour la case L (personne seule ayant élevé un enfant), pour chaque
  déclarant invalide ou ancien combattant (P, F, W, S, une par personne), pour chaque enfant
  invalide (un quart en résidence alternée). Pour une personne seule, la case L et l'invalidité ne
  se cumulent pas (195, 1 : une seule demi-part) : la demi-part d'invalidité, mieux plafonnée, est
  retenue - c'est ce que fait le simulateur officiel ;
- art. 197, I, 2 : l'avantage des demi-parts au-delà des parts de base (une, deux) est plafonné à
  la somme des plafonds de chacune ; les réductions complémentaires s'imputent ensuite, dans la
  limite de ce que le plafonnement a coûté.

LES MOITIÉS S'ADDITIONNENT, LE TOTAL S'ARRONDIT À L'EURO SUPÉRIEUR. Un quart de part est plafonné
à la moitié du plafond d'une demi-part (903,50 EUR en 2025). Le simulateur officiel rend le même
impôt qu'un plafond total arrondi à l'euro supérieur : 904 EUR pour un quart de part, 2 711 EUR
pour trois (et non 3 x 904) ; la réduction complémentaire d'un enfant invalide en résidence
alternée vaut 901 EUR. Établi sur sept foyers à quart de part.

UN MILLÉSIME ABSENT REND None, jamais une extrapolation (règle de `bareme_ir`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from calculateurs_charlie.fiscalite.bareme_ir import BAREMES
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

SITUATIONS = ("celibataire", "couple", "veuf")

# Article 197, I, 2 du CGI, par millésime de REVENUS : (plafond ordinaire d'une
# demi-part, part du premier enfant d'un parent isolé, personne seule ayant élevé un
# enfant, réduction complémentaire par demi-part d'invalidité, réduction complémentaire
# du veuf avec enfants).
# - 2025 : version en vigueur depuis le 2026-02-21 (loi 2026-103 du 19/02/2026, loi de
#   finances pour 2026), relue le 2026-10-08 :
#   https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000051212954
@dataclass(frozen=True)
class PlafondsQuotient:
    demi_part: float
    parent_isole: float
    vivant_seul: float
    complement_invalidite: float
    complement_veuf: float


PLAFONDS: dict[int, PlafondsQuotient] = {
    2025: PlafondsQuotient(
        demi_part=1_807.0,
        parent_isole=4_262.0,
        vivant_seul=1_079.0,
        complement_invalidite=1_801.0,
        complement_veuf=2_011.0,
    ),
    # Loi de finances pour 2027 (loi n° 2026-1330 du 30/12/2026), art. 2, lu au JO le 2027-01-02.
    2026: PlafondsQuotient(
        demi_part=1_847.0,
        parent_isole=4_356.0,
        vivant_seul=1_103.0,
        complement_invalidite=1_841.0,
        complement_veuf=2_055.0,
    ),
}


def millesimes_quotient() -> tuple[int, ...]:
    return tuple(sorted(set(PLAFONDS) & set(BAREMES)))


@dataclass(frozen=True)
class Composition:
    """Le foyer tel que la déclaration le coche. Tout est facultatif : vide vaut zéro."""

    situation: str
    enfants: int = 0
    enfants_alternes: int = 0
    # Parmi les enfants ci-dessus, ceux titulaires de la carte d'invalidité (CMI).
    enfants_invalides: int = 0
    enfants_alternes_invalides: int = 0
    parent_isole: bool = False  # case T
    vivant_seul_enfant_eleve: bool = False  # case L
    # Déclarants invalides ou anciens combattants (P, F, W, S) : un par personne au plus.
    declarants_invalides: int = 0


@dataclass(frozen=True)
class QuotientFamilial:
    parts: float
    parts_base: float
    # La somme des plafonds des demi-parts au-delà des parts de base (197, I, 2).
    avantage_maximal: float
    # Les réductions complémentaires, en plafond : imputées seulement si le
    # plafonnement joue, et dans la limite de ce qu'il coûte.
    complement_maximal: float
    # Ce qui a été retenu de la composition (non-cumul, case T sans enfant).
    remarques: tuple[str, ...] = ()


def _moitie(montant: float) -> float:
    """La moitié d'un plafond, exacte : c'est le TOTAL qui s'arrondit (cf. docstring)."""
    return montant / 2.0


def quotient_familial(c: Composition, annee_revenus: int | None) -> QuotientFamilial | None:
    """Les parts et leurs plafonds, ou None (situation hors liste, nombre négatif,
    millésime non écrit)."""
    if c.situation not in SITUATIONS or annee_revenus not in millesimes_quotient():
        return None
    nombres = (
        c.enfants, c.enfants_alternes, c.enfants_invalides,
        c.enfants_alternes_invalides, c.declarants_invalides,
    )
    if any(n is None or n < 0 for n in nombres):
        return None
    p = PLAFONDS[annee_revenus]
    remarques: list[str] = []
    seul = c.situation != "couple"
    parts_base = 1.0 if seul else 2.0
    parts = parts_base
    avantage = 0.0
    complement = 0.0

    # Les enfants, rangés : la charge exclusive d'abord, puis la résidence alternée.
    rang = 0
    for _ in range(c.enfants):
        rang += 1
        parts += 0.5 if rang <= 2 else 1.0
        avantage += p.demi_part if rang <= 2 else 2.0 * p.demi_part
    for _ in range(c.enfants_alternes):
        rang += 1
        parts += 0.25 if rang <= 2 else 0.5
        avantage += _moitie(p.demi_part) if rang <= 2 else p.demi_part
    a_charge = c.enfants + c.enfants_alternes

    # Le veuf avec enfant à charge : le quotient d'un couple (194, I). Sa part de plus
    # est plafonnée comme deux demi-parts ordinaires, et ouvre la réduction de 2 011 EUR.
    if c.situation == "veuf" and a_charge > 0:
        parts += 1.0
        avantage += 2.0 * p.demi_part
        complement += p.complement_veuf

    # Le parent isolé (194, II ; 197, I, 2, deuxième alinéa).
    if c.parent_isole:
        if c.situation == "couple" or a_charge == 0:
            remarques.append(
                "Case T non retenue : elle vaut pour une personne seule avec un enfant à charge."
            )
        elif c.situation == "veuf":
            remarques.append(
                "Case T non retenue : le veuf avec un enfant à charge a déjà le quotient d'un couple."
            )
        elif c.enfants > 0:
            parts += 0.5
            # La part du premier enfant (sa demi-part et celle de la case T) plafonnée
            # ensemble à 4 262 EUR, au lieu d'une demi-part ordinaire.
            avantage += p.parent_isole - p.demi_part
        else:
            premiers = min(2, c.enfants_alternes)
            parts += 0.25 * premiers
            avantage += premiers * (_moitie(p.parent_isole) - _moitie(p.demi_part))

    # Les enfants invalides (195, 2) : une demi-part, un quart en résidence alternée.
    invalides = min(c.enfants_invalides, c.enfants)
    alternes_invalides = min(c.enfants_alternes_invalides, c.enfants_alternes)
    parts += 0.5 * invalides + 0.25 * alternes_invalides
    avantage += p.demi_part * invalides + _moitie(p.demi_part) * alternes_invalides
    complement += (
        p.complement_invalidite * invalides
        + _moitie(p.complement_invalidite) * alternes_invalides
    )

    # Les déclarants invalides ou anciens combattants, et la case L.
    declarants = min(c.declarants_invalides, 1 if seul else 2)
    if c.declarants_invalides > declarants:
        remarques.append(
            "Une demi-part d'invalidité ou d'ancien combattant par déclarant au plus."
        )
    vivant_seul = c.vivant_seul_enfant_eleve and seul and a_charge == 0
    if c.vivant_seul_enfant_eleve and not vivant_seul:
        remarques.append(
            "Case L non retenue : elle vaut pour une personne seule sans enfant à charge."
        )
    if vivant_seul and declarants:
        vivant_seul = False
        remarques.append(
            "Case L et invalidité ne se cumulent pas (art. 195, 1) : la demi-part "
            "d'invalidité est retenue."
        )
    parts += 0.5 * declarants
    avantage += p.demi_part * declarants
    complement += p.complement_invalidite * declarants
    if vivant_seul:
        parts += 0.5
        # Troisième alinéa : TOUT l'avantage du quotient est borné, pas la seule demi-part.
        avantage = p.vivant_seul

    return QuotientFamilial(
        parts=parts,
        parts_base=parts_base,
        avantage_maximal=float(math.ceil(avantage)),
        complement_maximal=float(math.ceil(complement)),
        remarques=tuple(remarques),
    )


def impot_du_bareme(revenu: float, parts: float, annee_revenus: int) -> float:
    """L'impôt par tranches sur le quotient, multiplié par les parts, non arrondi."""
    bareme = BAREMES[annee_revenus]
    quotient = revenu / parts
    impot = 0.0
    plancher = 0.0
    for plafond, taux in bareme:
        haut = quotient if plafond is None else min(quotient, plafond)
        if haut > plancher:
            impot += (haut - plancher) * taux / 100.0
        if plafond is None or quotient <= plafond:
            break
        plancher = plafond
    return impot * parts


def taux_du_quotient(revenu: float, parts: float, annee_revenus: int) -> float:
    quotient = revenu / parts
    for plafond, taux in BAREMES[annee_revenus]:
        if plafond is None or quotient <= plafond:
            return taux
    return BAREMES[annee_revenus][-1][1]


@dataclass(frozen=True)
class DroitsSimples:
    """L'impôt du barème après plafonnement du quotient familial (197, I, 1 et 2)."""

    revenu: float
    # Droits simples, arrondis à l'euro, AVANT les réductions complémentaires : la ligne
    # « Droits simples » de l'avis.
    droits: float
    plafonnement: float
    reduction_complementaire: float
    plafonne: bool
    # Le taux de l'euro suivant : celui des parts de base sous plafonnement.
    tranche_marginale: float

    @property
    def apres_complement(self) -> float:
        return self.droits - self.reduction_complementaire


def droits_simples(revenu: float, qf: QuotientFamilial, annee_revenus: int) -> DroitsSimples:
    """Barème, plafonnement du quotient et réductions complémentaires, arrondis comme
    l'avis (le simulateur officiel les rend à l'euro, ligne par ligne)."""
    revenu = max(0.0, float(revenu))
    avec = impot_du_bareme(revenu, qf.parts, annee_revenus)
    if qf.parts <= qf.parts_base:
        return DroitsSimples(
            revenu=revenu, droits=float(arrondi_half_up(avec, 0)), plafonnement=0.0,
            reduction_complementaire=0.0, plafonne=False,
            tranche_marginale=taux_du_quotient(revenu, qf.parts, annee_revenus),
        )
    sans = impot_du_bareme(revenu, qf.parts_base, annee_revenus)
    if sans - avec <= qf.avantage_maximal:
        return DroitsSimples(
            revenu=revenu, droits=float(arrondi_half_up(avec, 0)), plafonnement=0.0,
            reduction_complementaire=0.0, plafonne=False,
            tranche_marginale=taux_du_quotient(revenu, qf.parts, annee_revenus),
        )
    droits = float(arrondi_half_up(sans - qf.avantage_maximal, 0))
    surcout = droits - float(arrondi_half_up(avec, 0))
    complement = max(0.0, min(qf.complement_maximal, surcout))
    return DroitsSimples(
        revenu=revenu,
        droits=droits,
        plafonnement=surcout,
        reduction_complementaire=float(arrondi_half_up(complement, 0)),
        plafonne=True,
        tranche_marginale=taux_du_quotient(revenu, qf.parts_base, annee_revenus),
    )
