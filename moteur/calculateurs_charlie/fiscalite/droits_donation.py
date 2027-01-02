"""Droits de donation sur une part DÉCLARÉE : abattements, barème, 790 G, art. 669.

Le barème de l'art. 777 (taux inchangés depuis 2011) et les abattements de l'art. 779 sont des
tables appliquées à une assiette déclarée : le montant donné, le lien de parenté, l'abattement
déjà consommé sur quinze ans. Ce module ne reconstitue pas une masse, ne calcule ni réserve ni
dévolution, et ne valorise pas un usufruit économique.

Valeurs vérifiées sur Légifrance le 2026-09-11 : art. 777 (tableaux I, II, III), 779 (I, II, IV,
V), 784 (rappel de quinze ans), 790 B/D/E/F (abattements petits-enfants, arrière-petits-enfants,
époux, PACS), 790 G (don familial de sommes d'argent, 31 865 EUR, donateur de moins de 80 ans,
donataire majeur), 669 (usufruit par âge, via `bareme_usufruit`). À revérifier à chaque loi de
finances.

LES DONS D'ARGENT DE 2027 (loi n° 2026-1330 du 30/12/2026, art. 9, relue le 2027-01-02) : du 1er
janvier au 31 décembre 2027, l'exonération du 790 G monte à 70 000 EUR sans limite d'âge du
donateur, et un don d'argent à un descendant (à défaut, un neveu ou une nièce) est taxé à 6 %, ou
5 % avec un versement à une association, sans compter dans le rappel de l'article 784. Les
abattements et les barèmes, eux, n'ont pas changé.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

LIENS = (
    "enfant",
    "epoux_pacs",
    "petit_enfant",
    "arriere_petit_enfant",
    "frere_soeur",
    "neveu_niece",
    "parent_4e_degre",
    "autre",
)

# Art. 779 II : abattement supplémentaire de l'héritier ou donataire en situation de handicap,
# cumulable avec l'abattement personnel.
ABATTEMENT_HANDICAP = 159_325.0

# Abattement personnel par lien (art. 779 et 790 B/D/E/F).
_ABATTEMENTS: dict[str, float] = {
    "enfant": 100_000.0,
    "epoux_pacs": 80_724.0,
    "petit_enfant": 31_865.0,
    "arriere_petit_enfant": 5_310.0,
    "frere_soeur": 15_932.0,
    "neveu_niece": 7_967.0,
    # Parent au 4e degré HORS neveu/nièce (cousin germain, grand-oncle) :
    # même taux de 55 % (art. 777), mais aucun abattement personnel du 779.
    "parent_4e_degre": 0.0,
    "autre": 0.0,
}

# Tableau I de l'art. 777 : ligne directe (ascendants et descendants).
_BAREME_LIGNE_DIRECTE: tuple[tuple[float | None, float], ...] = (
    (8_072.0, 5.0),
    (12_109.0, 10.0),
    (15_932.0, 15.0),
    (552_324.0, 20.0),
    (902_838.0, 30.0),
    (1_805_677.0, 40.0),
    (None, 45.0),
)

# Tableau II : entre époux et partenaires de PACS (donations seulement).
_BAREME_EPOUX: tuple[tuple[float | None, float], ...] = (
    (8_072.0, 5.0),
    (15_932.0, 10.0),
    (31_865.0, 15.0),
    (552_324.0, 20.0),
    (902_838.0, 30.0),
    (1_805_677.0, 40.0),
    (None, 45.0),
)

# Tableau III : frères et sœurs par tranches ; au-delà, des taux uniques.
_BAREME_FRERE_SOEUR: tuple[tuple[float | None, float], ...] = (
    (24_430.0, 35.0),
    (None, 45.0),
)
_TAUX_NEVEU_NIECE = 55.0   # parents jusqu'au 4e degré inclus
_TAUX_AUTRE = 60.0         # au-delà du 4e degré et non-parents

DON_FAMILIAL_ARGENT = 31_865.0  # art. 790 G, par donateur et par donataire
_AGE_MAX_DON_FAMILIAL = 80

# LES DONS D'ARGENT DE L'ANNÉE 2027 (loi n° 2026-1330 du 30/12/2026, art. 9, JO du 31/12/2026).
# IV : le plafond du 790 G est porté à 70 000 EUR, quel que soit l'âge du donateur, dans la limite
# de 300 000 EUR de dons d'argent par donataire. I : le taux unique de 6 %, dans la limite de
# 150 000 EUR d'un même donateur à un même donataire et de 300 000 EUR par donataire ; 5 % quand le
# donataire verse au moins 1,1 % des sommes reçues à un organisme du 1 ter de l'article 200, entre le
# don et sa déclaration. III : ces dons ne sont pas rappelés (art. 784). Service-Public applique le
# taux après l'exonération de 70 000 EUR (un don de 90 000 EUR paie 6 % de 20 000 EUR).
DEBUT_DONS_2027 = date(2027, 1, 1)
FIN_DONS_2027 = date(2027, 12, 31)
DON_FAMILIAL_ARGENT_2027 = 70_000.0
TAUX_UNIQUE_2027_PCT = 6.0
TAUX_UNIQUE_2027_REDUIT_PCT = 5.0
VERSEMENT_TAUX_REDUIT_PCT = 1.1
PLAFOND_TAUX_UNIQUE = 150_000.0
PLAFOND_TAUX_UNIQUE_DONATAIRE = 300_000.0


def dons_de_2027(le: date | None) -> bool:
    """Le don est-il consenti pendant la période de l'article 9 ?"""
    return le is not None and DEBUT_DONS_2027 <= le <= FIN_DONS_2027


def plafond_don_familial(le: date | None) -> float:
    """L'exonération du 790 G à la date du don (sans date : la règle permanente)."""
    return DON_FAMILIAL_ARGENT_2027 if dons_de_2027(le) else DON_FAMILIAL_ARGENT


def age_max_don_familial(le: date | None) -> int | None:
    """L'âge que le donateur ne doit pas avoir atteint, ou None s'il n'y a pas de limite."""
    return None if dons_de_2027(le) else _AGE_MAX_DON_FAMILIAL

# LE DON EXCEPTIONNEL POUR LE LOGEMENT (art. 790 A bis, loi 2025-127 du 14/02/2025, art.
# 71 ; version vérifiée sur Légifrance le 2026-10-08, aucune prorogation) : dons de
# sommes d'argent consentis de la publication de la loi (JO du 15/02/2025) au 31/12/2026 à un descendant ou, à défaut de
# descendance, à un neveu ou une nièce, employés dans les six mois à l'achat d'un logement neuf
# ou sur plan, ou à la rénovation énergétique de la résidence principale dont le donataire est
# propriétaire (la maison qu'il fait construire et le terrain en sont exclus), gardé cinq ans
# comme résidence principale, la sienne ou celle d'un locataire (BOI-ENR-DMTG-20-20-20, § 790
# et suivants ; Service-Public, F10203). 100 000 EUR par donateur et par donataire, 300 000 EUR par donataire tous
# donateurs confondus. Cumulable avec le 790 G et l'abattement personnel.
DON_LOGEMENT_790_A_BIS = 100_000.0
DEBUT_790_A_BIS = date(2025, 2, 15)
FIN_790_A_BIS = date(2026, 12, 31)
_LIENS_DON_LOGEMENT = ("enfant", "petit_enfant", "arriere_petit_enfant", "neveu_niece")

# Les natures d'une donation : le droit fiscal est le même, l'effet civil diffère.
NATURES_DONATION = ("donation_simple", "donation_partage")

_LIENS_LIGNE_DIRECTE = ("enfant", "petit_enfant", "arriere_petit_enfant")
_LIENS_DON_FAMILIAL = ("enfant", "petit_enfant", "arriere_petit_enfant", "neveu_niece")


@dataclass(frozen=True)
class ResultatDonation:
    montant: float
    lien: str
    assiette: float
    nue_propriete_pct: float | None
    don_familial_exonere: float
    abattement_applique: float
    base_taxable: float
    droits: float
    taux_moyen_pct: float
    net_transmis: float
    droits_pour_cent_mille_de_plus: float
    avertissements: tuple[str, ...]
    # Le don exceptionnel pour le logement (790 A bis) exonéré, le présent d'usage hors champ,
    # la nature de l'acte.
    don_logement_exonere: float = 0.0
    present_d_usage: bool = False
    nature: str = "donation_simple"
    # Le taux unique des dons d'argent de 2027 : la part qui le supporte, ses droits, et ce que le
    # même don aurait coûté au barème avec l'abattement qu'il aurait utilisé.
    part_taux_unique: float = 0.0
    taux_unique_pct: float | None = None
    droits_taux_unique: float = 0.0
    droits_regime_ordinaire: float | None = None
    abattement_regime_ordinaire: float | None = None
    versement_minimal: float | None = None
    plafond_don_familial: float = DON_FAMILIAL_ARGENT


# Les millésimes de ces tables. Le tableau I de l'art. 777 n'a pas bougé depuis sa version du
# 31/07/2011 (loi n° 2011-900, tranche à 45 %), l'abattement de 100 000 EUR de l'art. 779 depuis
# celle du 17/08/2012 (loi n° 2012-958, art. 5) ; les deux versions sont en vigueur au 2026-10-09.
# Années entières couvertes : 2013 à 2027 (la loi n° 2026-1330 du 30/12/2026, relue en entier, ne
# touche ni l'article 777 ni l'article 779). L'année suivante s'ajoute après la loi de finances.
MILLESIMES_DMTG: tuple[int, ...] = tuple(range(2013, 2028))


def abattement_du_lien(lien: str, annee: int | None = None) -> float | None:
    """L'abattement personnel de l'art. 779 et suivants pour ce lien, ou None s'il n'est
    pas dans la table ou que le millésime n'est pas écrit."""
    if annee is not None and annee not in MILLESIMES_DMTG:
        return None
    return _ABATTEMENTS.get(lien)


# LES TRANCHES D'AVANT LE 31 JUILLET 2011. Un acte ancien rappelé a occupé les tranches de SON
# barème ; la mutation suivante remplit d'abord ce qui reste libre des tranches de même rang du
# barème du jour, le surplus aux taux supérieurs (BOI-ENR-DMTG-10-50-50, § 290 ; exemple du §
# 310 : 2003, 84 000 EUR taxés aux tranches de 7 600, 11 400 et 15 000 EUR ; 2015, 96 000 EUR
# qui reprennent 472, 237 et 223 EUR aux 5, 10 et 15 %, 19 094 EUR). Tableau I de l'art. 777 en
# ligne directe, par date d'effet :
# - 2002 à 2007 : 7 600, 11 400, 15 000, 520 000, 850 000, 1 700 000 EUR (conversion en euros
#   de 2002 ; les trois premières et le 20 % au-delà se vérifient au § 310 : 15 100 EUR) ;
# - 2008 à 2010 : les tranches indexées chaque 1er janvier sur la première tranche de
#   l'impôt sur le revenu, à l'euro le plus proche (BOI 7 G-1-10 du 12/01/2010) ; seules les
#   trois premières sont écrites ici (leur borne de 15 % est l'abattement des frères et
#   sœurs que le même BOI publie : 15 636 EUR en 2009, 15 697 en 2010), le 20 % courant au
#   moins jusqu'à 520 000 EUR ;
# - depuis 2011 : celles d'aujourd'hui (gel de la loi n° 2011-900 ; ses taux de 35 et 40 %
#   portés à 40 et 45 % le 31/07/2011 ne changent pas les largeurs).
# Avant 2002 (en francs), rien d'écrit : un acte qui y a taxé une base ne se chiffre pas.
_TRANCHES_LIGNE_DIRECTE_ANCIENNES: tuple[tuple[date, tuple[float | None, ...], float | None], ...] = (
    (date(2002, 1, 1), (7_600.0, 11_400.0, 15_000.0, 520_000.0, 850_000.0, 1_700_000.0, None), None),
    (date(2008, 1, 1), (7_699.0, 11_548.0, 15_195.0, None), 520_000.0),
    (date(2009, 1, 1), (7_922.0, 11_883.0, 15_636.0, None), 520_000.0),
    (date(2010, 1, 1), (7_953.0, 11_930.0, 15_697.0, None), 520_000.0),
    (date(2011, 1, 1), tuple(p for p, _ in _BAREME_LIGNE_DIRECTE), None),
)


def _remplir(occupees: list[float], plafonds: tuple[float | None, ...], base: float) -> float:
    """Place `base` dans ce qui reste libre de chaque tranche, par rang, et rend les droits au
    barème du jour en ligne directe (`occupees` est mis à jour)."""
    taux = [t for _, t in _BAREME_LIGNE_DIRECTE]
    while len(occupees) < len(plafonds):
        occupees.append(0.0)
    droits, plancher, reste = 0.0, 0.0, base
    for i, plafond in enumerate(plafonds):
        largeur = float("inf") if plafond is None else plafond - plancher
        pris = min(reste, max(0.0, largeur - occupees[i]))
        droits += pris * taux[min(i, len(taux) - 1)] / 100.0
        occupees[i] += pris
        reste -= pris
        if reste <= 0 or plafond is None:
            break
        plancher = plafond
    return droits


def tranches_occupees(base: float, lien: str | None, le: date | None) -> tuple[float, ...] | None:
    """Ce qu'une base taxée par un acte de date `le` occupe de chaque tranche (par rang) du
    barème de sa date, en ligne directe ; None quand ce barème n'est pas écrit ici (ou qu'un
    autre lien demande l'occupation, qui ne se suit qu'en ligne directe)."""
    if base <= 0:
        return ()
    if lien not in _LIENS_LIGNE_DIRECTE or le is None:
        return None
    plafonds, connu = None, None
    for debut, p, c in _TRANCHES_LIGNE_DIRECTE_ANCIENNES:
        if le >= debut:
            plafonds, connu = p, c
    if plafonds is None or (connu is not None and base > connu):
        return None
    occupees: list[float] = []
    _remplir(occupees, plafonds, base)
    return tuple(occupees)


def ajouter_aux_tranches(occupees: tuple[float, ...], base: float) -> tuple[float, ...]:
    o = list(occupees)
    _remplir(o, tuple(p for p, _ in _BAREME_LIGNE_DIRECTE), base)
    return tuple(o)


def droits_sur_tranches_libres(base: float, occupees: tuple[float, ...]) -> float:
    """Les droits en ligne directe d'une base qui remplit d'abord ce que les actes rappelés
    ont laissé libre de chaque tranche (BOI-ENR-DMTG-10-50-50, § 290). Une occupation
    contiguë depuis zéro (un acte au barème du jour) rend la différence de barème habituelle."""
    return _remplir(list(occupees), tuple(p for p, _ in _BAREME_LIGNE_DIRECTE), base)


def _droits_bareme(base: float, lien: str) -> float:
    if base <= 0:
        return 0.0
    if lien in _LIENS_LIGNE_DIRECTE:
        bareme = _BAREME_LIGNE_DIRECTE
    elif lien == "epoux_pacs":
        bareme = _BAREME_EPOUX
    elif lien == "frere_soeur":
        bareme = _BAREME_FRERE_SOEUR
    elif lien in ("neveu_niece", "parent_4e_degre"):
        return base * _TAUX_NEVEU_NIECE / 100.0
    else:
        return base * _TAUX_AUTRE / 100.0

    droits = 0.0
    plancher = 0.0
    for plafond, taux in bareme:
        haut = base if plafond is None else min(base, plafond)
        if haut > plancher:
            droits += (haut - plancher) * taux / 100.0
        if plafond is None or base <= plafond:
            break
        plancher = plafond
    return droits


def calculer_donation(
    *,
    montant: float | None,
    lien: str | None,
    abattement_consomme: float = 0.0,
    base_taxable_anterieure: float = 0.0,
    handicap: bool = False,
    don_familial_argent: bool = False,
    age_donateur: int | None = None,
    nue_propriete: bool = False,
    don_logement: bool = False,
    date_donation: date | None = None,
    present_d_usage: bool = False,
    nature: str | None = None,
    tranches_occupees_anterieures: tuple[float, ...] | None = None,
    don_familial_consomme: float = 0.0,
    don_taux_unique: bool = False,
    versement_association: bool = False,
) -> ResultatDonation | None:
    """Les droits d'une donation déclarée, ou None si l'essentiel manque.

    LE RAPPEL FISCAL DE L'ART. 784 reconstitue deux choses : l'abattement (`abattement_consomme`)
    ET la progressivité du barème. Une donation de moins de quinze ans qui a déjà TAXÉ une base
    fait entrer la nouvelle dans les tranches suivantes : `base_taxable_anterieure` la déclare, et
    les droits se calculent en différence de barème.

    Les options ne s'appliquent que quand leurs conditions sont PROUVÉES par les entrées ; sinon
    elles sont ignorées AVEC un avertissement, jamais en silence :
    - le don familial (790 G) exige un donateur de moins de 80 ans (sauf en 2027), un lien éligible, et une somme
      d'ARGENT - donc jamais cumulé avec la nue-propriété ; pour un neveu ou une nièce il n'est
      ouvert qu'à défaut de descendance du donateur, ce qui ne se vérifie pas ici et se signale ;
    - la nue-propriété exige l'âge de l'usufruitier (le donateur) ;
    - `handicap` ajoute l'abattement de 159 325 EUR (art. 779 II), cumulable ;
    - `don_logement` : le don exceptionnel de l'art. 790 A bis, une somme d'argent en pleine
      propriété consentie jusqu'au 31/12/2026 (`date_donation`, passée par l'appelant ; absente,
      la période est supposée respectée et se dit) ;
    - `present_d_usage` : hors du champ des droits et du rappel (BOFiP
      BOI-ENR-DMTG-20-10-20-10-20140128 § 250 et 260), sous la condition, à apprécier au cas par
      cas, d'un cadeau d'usage proportionné à la fortune et aux revenus du donateur ;
    - `nature` : donation simple ou donation-partage, même droit fiscal ; la nature se dit
      (rapport civil, valeurs figées au jour de l'acte) ;
    - `tranches_occupees_anterieures` : ce que les actes rappelés occupent de chaque tranche
      (`tranches_occupees`), quand l'un d'eux relève d'un barème d'avant le 31/07/2011 ; elle
      remplace alors `base_taxable_anterieure` pour la progressivité ;
    - `don_familial_consomme` : ce que le même donateur a déjà donné au même donataire sous le 790 G
      depuis moins de quinze ans ; il réduit l'exonération ;
    - `don_taux_unique` : le taux de 6 % des dons d'argent de 2027, après l'exonération du 790 G,
      qu'il emporte. L'abattement personnel n'est pas entamé par cette part. Au-delà de 150 000 EUR
      taxés ainsi, le surplus suit l'abattement et le barème. `versement_association` : taux de 5 %.
    """
    if montant is None or montant <= 0 or lien not in LIENS:
        return None
    if abattement_consomme < 0 or base_taxable_anterieure < 0 or don_familial_consomme < 0:
        return None
    nature = nature if nature in NATURES_DONATION else "donation_simple"

    avertissements: list[str] = []
    if present_d_usage:
        return ResultatDonation(
            montant=montant,
            lien=lien,
            assiette=0.0,
            nue_propriete_pct=None,
            don_familial_exonere=0.0,
            abattement_applique=0.0,
            base_taxable=0.0,
            droits=0.0,
            taux_moyen_pct=0.0,
            net_transmis=float(arrondi_half_up(montant, 0)),
            droits_pour_cent_mille_de_plus=0.0,
            avertissements=(
                "Présent d'usage : hors du champ des droits et du rappel fiscal, à condition "
                "d'être fait à l'occasion d'un événement d'usage (anniversaire, mariage, "
                "réussite) et proportionné à la fortune et aux revenus du donateur (BOFiP "
                "BOI-ENR-DMTG-20-10-20-10, § 250 et 260). Au-delà, c'est une donation.",
            ),
            present_d_usage=True,
            nature=nature,
        )

    assiette = montant
    np_pct: float | None = None
    if nue_propriete:
        np_pct = part_nue_propriete_pct(age_donateur)
        if np_pct is None:
            avertissements.append(
                "Donation en nue-propriété ignorée : l'âge du donateur manque "
                "(barème de l'article 669)."
            )
        else:
            assiette = montant * np_pct / 100.0

    taux_unique: float | None = None
    if don_taux_unique:
        if not dons_de_2027(date_donation):
            avertissements.append(
                "Taux unique de 6 % ignoré : il ne vaut que pour les dons consentis du 1er janvier "
                "au 31 décembre 2027."
            )
        elif nue_propriete and np_pct is not None:
            avertissements.append(
                "Taux unique de 6 % ignoré : il ne porte que sur une somme d'argent en pleine propriété."
            )
        elif lien not in _LIENS_DON_FAMILIAL:
            avertissements.append(
                "Taux unique de 6 % ignoré : réservé aux descendants et, à défaut de descendance, "
                "aux neveux et nièces."
            )
        else:
            taux_unique = TAUX_UNIQUE_2027_REDUIT_PCT if versement_association else TAUX_UNIQUE_2027_PCT
            don_familial_argent = True

    plafond_familial = plafond_don_familial(date_donation)
    age_max = age_max_don_familial(date_donation)
    reste_familial = max(0.0, plafond_familial - don_familial_consomme)
    don_exonere = 0.0
    don_familial_ouvert = False
    if don_familial_argent:
        if nue_propriete and np_pct is not None:
            avertissements.append(
                "Don familial d'argent (790 G) ignoré : il ne porte que sur une "
                "somme d'argent en pleine propriété."
            )
        elif lien not in _LIENS_DON_FAMILIAL:
            avertissements.append(
                "Don familial d'argent (790 G) ignoré : le lien déclaré n'y ouvre "
                "pas droit."
            )
        elif age_max is not None and age_donateur is None:
            avertissements.append(
                "Don familial d'argent (790 G) ignoré : l'âge du donateur manque "
                "(moins de 80 ans exigé)."
            )
        elif age_max is not None and age_donateur >= age_max:
            avertissements.append(
                "Don familial d'argent (790 G) ignoré : le donateur a 80 ans ou plus."
            )
        else:
            don_familial_ouvert = True
            don_exonere = min(reste_familial, assiette)
            if don_familial_consomme > 0 and reste_familial <= 0:
                avertissements.append(
                    "Don familial d'argent (790 G) : l'exonération est déjà entièrement utilisée depuis "
                    "moins de quinze ans."
                )
            if lien == "neveu_niece":
                # Le don s'applique, mais sa condition propre au lien se signale.
                avertissements.append(
                    "Don familial (790 G) à un neveu ou une nièce : réservé au "
                    "donateur sans descendance, et le donataire doit être "
                    "majeur - à vérifier au dossier."
                )

    don_logement_exonere = 0.0
    don_logement_ouvert = False
    if don_logement:
        if nue_propriete and np_pct is not None:
            avertissements.append(
                "Don pour le logement (790 A bis) ignoré : il ne porte que sur une somme "
                "d'argent en pleine propriété."
            )
        elif lien not in _LIENS_DON_LOGEMENT:
            avertissements.append(
                "Don pour le logement (790 A bis) ignoré : réservé aux descendants et, à "
                "défaut de descendance, aux neveux et nièces."
            )
        elif date_donation is not None and not (DEBUT_790_A_BIS <= date_donation <= FIN_790_A_BIS):
            avertissements.append(
                "Don pour le logement (790 A bis) ignoré : il vaut pour les dons consentis "
                "du 15 février 2025 au 31 décembre 2026."
            )
        else:
            don_logement_ouvert = True
            don_logement_exonere = min(DON_LOGEMENT_790_A_BIS, max(0.0, assiette - don_exonere))
            avertissements.append(
                "Don pour le logement (790 A bis) : la somme doit financer dans les six mois "
                "l'achat d'un logement neuf ou sur plan, ou la rénovation énergétique de la "
                "résidence principale du donataire. Faire construire sa maison ou acheter un "
                "terrain n'y ouvre pas droit. Le logement reste cinq ans une résidence "
                "principale, celle du donataire ou d'un locataire hors de son foyer fiscal ; "
                "300 000 € au plus par donataire, tous donateurs confondus."
                + (" Réservé au neveu ou à la nièce d'un donateur sans descendance." if lien == "neveu_niece" else "")
            )

    abattement_plein = _ABATTEMENTS[lien] + (ABATTEMENT_HANDICAP if handicap else 0.0)
    abattement_restant = max(0.0, abattement_plein - abattement_consomme)

    def _base(assiette_: float) -> tuple[float, float, float, float]:
        # Exonérations puis abattement, dans l'ordre de la loi : la même chaîne sert au
        # montant déclaré et au montant augmenté de 100 000 EUR.
        dfa = min(reste_familial, assiette_) if don_familial_ouvert else 0.0
        dlo = min(DON_LOGEMENT_790_A_BIS, max(0.0, assiette_ - dfa)) if don_logement_ouvert else 0.0
        apres = assiette_ - dfa - dlo
        unique = min(PLAFOND_TAUX_UNIQUE, max(0.0, apres)) if taux_unique is not None else 0.0
        apres -= unique
        ab = min(abattement_restant, apres)
        return dlo, ab, max(0.0, apres - ab), unique

    don_logement_exonere, abattement_applique, base_taxable, part_unique = _base(assiette)

    # Rappel de l'art. 784 : la base déjà taxée occupe les tranches basses, la
    # nouvelle donation entre au barème LÀ OÙ la précédente s'est arrêtée.
    droits = _droits_bareme(base_taxable_anterieure + base_taxable, lien) - _droits_bareme(
        base_taxable_anterieure, lien
    )
    par_tranches = tranches_occupees_anterieures is not None and lien in _LIENS_LIGNE_DIRECTE
    if par_tranches:
        droits = droits_sur_tranches_libres(base_taxable, tranches_occupees_anterieures)
    # 100 000 EUR de plus en valeur DONNÉE : en nue-propriété, l'assiette ne croît que de la
    # part de la nue-propriété ; un abattement ou un don familial encore entamé en absorbe
    # d'abord une partie.
    pas = 100_000.0 * (np_pct / 100.0 if np_pct is not None else 1.0)
    _, _, base_plus, unique_plus = _base(assiette + pas)
    droits_plus = _droits_bareme(base_taxable_anterieure + base_plus, lien) - _droits_bareme(
        base_taxable_anterieure + base_taxable, lien
    )
    if par_tranches:
        droits_plus = droits_sur_tranches_libres(base_plus, tranches_occupees_anterieures) - droits

    droits_unique = 0.0
    ordinaire = None
    if taux_unique is not None:
        droits_unique = part_unique * taux_unique / 100.0
        droits += droits_unique
        droits_plus += (unique_plus - part_unique) * taux_unique / 100.0
        ordinaire = calculer_donation(
            montant=montant, lien=lien, abattement_consomme=abattement_consomme,
            base_taxable_anterieure=base_taxable_anterieure, handicap=handicap,
            don_familial_argent=True, age_donateur=age_donateur, date_donation=date_donation,
            tranches_occupees_anterieures=tranches_occupees_anterieures,
            don_familial_consomme=don_familial_consomme,
        )
        avertissements.append(
            "Don d'argent de 2027 (loi n° 2026-1330, art. 9) : le donataire est majeur ou émancipé, et "
            "déclare le don dans le mois. Tous donateurs confondus, il ne peut pas recevoir plus de "
            "300 000 € à ce taux."
        )
        if assiette > PLAFOND_TAUX_UNIQUE:
            avertissements.append(
                "La limite de 150 000 € est comptée ici sur la seule part taxée au taux unique, sans les "
                "sommes exonérées, et le surplus suit l'abattement et le barème habituels. La loi ne le "
                "précise pas : à confirmer auprès d'un notaire ou des impôts."
            )

    return ResultatDonation(
        montant=montant,
        lien=lien,
        assiette=float(arrondi_half_up(assiette, 0)),
        nue_propriete_pct=np_pct,
        don_familial_exonere=float(arrondi_half_up(don_exonere, 0)),
        abattement_applique=float(arrondi_half_up(abattement_applique, 0)),
        base_taxable=float(arrondi_half_up(base_taxable, 0)),
        droits=float(arrondi_half_up(droits, 0)),
        taux_moyen_pct=float(arrondi_half_up(droits / montant * 100.0, 1)),
        net_transmis=float(arrondi_half_up(montant - droits, 0)),
        droits_pour_cent_mille_de_plus=float(arrondi_half_up(droits_plus, 0)),
        avertissements=tuple(avertissements),
        don_logement_exonere=float(arrondi_half_up(don_logement_exonere, 0)),
        nature=nature,
        part_taux_unique=float(arrondi_half_up(part_unique, 0)),
        taux_unique_pct=taux_unique,
        droits_taux_unique=float(arrondi_half_up(droits_unique, 0)),
        droits_regime_ordinaire=None if ordinaire is None else ordinaire.droits,
        abattement_regime_ordinaire=None if ordinaire is None else ordinaire.abattement_applique,
        versement_minimal=(
            float(arrondi_half_up(part_unique * VERSEMENT_TAUX_REDUIT_PCT / 100.0, 0))
            if taux_unique == TAUX_UNIQUE_2027_REDUIT_PCT
            else None
        ),
        plafond_don_familial=plafond_familial,
    )
