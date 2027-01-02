"""Les paramètres de la prévoyance obligatoire, PAR MILLÉSIME, chacun avec son texte.

Relus le 2026-10-08 sur les sources officielles (ameli.fr, service-public.gouv.fr,
entreprendre.service-public.gouv.fr, agirc-arrco.fr, secu-independants / urssaf.fr,
cnavpl.fr et les sites des sections libérales, legifrance.gouv.fr). Une valeur absente
rend None chez l'appelant, jamais une extrapolation ; changer une valeur, c'est changer sa
source et sa date de relecture avec elle.

LES MONTANTS ÉVOLUENT EN COURS D'ANNÉE : le Smic au 1er janvier et, en 2026, au 1er juin
(hausse automatique) ; les pensions d'invalidité et le capital décès au 1er avril. Les
tables portent la date d'effet ; le moteur prend la valeur en vigueur au jour du calcul.

L'OUTRE-MER (Martinique, Guadeloupe, Guyane, La Réunion) : aucune règle propre pour les
indemnités journalières, l'invalidité, le capital décès ni l'allocation veuvage ; le Smic y
est celui de la métropole (ameli.fr, version Martinique ; service-public, actualité A18916).
Seul Mayotte diffère (Smic propre, pas de limitation des prescriptions d'arrêt) : non
distingué ici, dit à l'écran.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.retraite.bareme_sam import PASS_ANNUEL

RELU_LE = "2027-01-02"
# LES MILLÉSIMES CHARGÉS : une année entre ici quand TOUTES ses tables annuelles la portent. Une
# année non chargée garde le barème de la dernière chargée, et le diagnostic le dit
# (`a_charger`).
ANNEES_CHARGEES = (2026, 2027)


# CE QUI CHANGE EN COURS D'ANNÉE ET N'EST PAS ENCORE PUBLIÉ. Chaque échéance porte sa date d'effet
# et le test qui dit si elle est chargée : une table datée (Smic, invalidité, capital décès,
# veuvage) prend une ligne de plus quand le texte paraît, et l'échéance se tait d'elle-même. D'ici
# là, le moteur garde la dernière valeur publiée et le dit : jamais une revalorisation supposée.
#
# Le 1er avril : pensions d'invalidité (art. L341-6 du code de la sécurité sociale, version du 23
# décembre 2015), capital décès (D361-1, « revalorisé chaque année à la date et selon les
# conditions prévues à l'article L. 341-6 »), pensions des indépendants (règlement du régime
# invalidité-décès, arrêté du 1er avril 2026, art. 27), au coefficient de l'article L161-25, qui «
# s'il est inférieur à un, est porté à cette valeur » : la dernière valeur publiée est donc un
# MINIMUM vrai. Le plafond (arrêté annuel) et le Smic (décret annuel), sans garantie de hausse :
# retenus, sans plus. Lus sur Légifrance le 2026-10-08.
def _charge_apres(table, effet: date) -> bool:
    return any(d >= effet for d, _ in table)


def echeances_a_charger() -> tuple[tuple[date, str, object, bool], ...]:
    """(date d'effet, ce qui change, test « chargé ? », la dernière valeur est un minimum)."""
    return (
        (
            date(2027, 1, 1),
            "le plafond de la sécurité sociale et le Smic de 2027",
            lambda: 2027 in ANNEES_CHARGEES and _charge_apres(SMIC_MENSUEL, date(2027, 1, 1)),
            False,
        ),
        (
            date(2027, 1, 1),
            "le montant 2027 de l'allocation veuvage",
            lambda: _charge_apres(VEUVAGE, date(2027, 1, 1)),
            True,
        ),
        (
            date(2027, 4, 1),
            "la revalorisation du 1er avril 2027 (pensions d'invalidité, capital décès)",
            lambda: all(
                _charge_apres(t, date(2027, 4, 1))
                for t in (INVALIDITE_REGIME_GENERAL, CAPITAL_DECES_REGIME_GENERAL)
            ),
            True,
        ),
    )


def a_charger(jour: date) -> tuple[tuple[str, bool], ...]:
    """Ce qui aurait dû changer au jour du calcul et n'est pas encore chargé : (quoi, la
    dernière valeur publiée est un minimum)."""
    return tuple(
        (quoi, minimum) for effet, quoi, charge, minimum in echeances_a_charger()
        if effet <= jour and not charge()
    )


def en_vigueur(table: tuple[tuple[date, float], ...], jour: date) -> float | None:
    """La valeur dont la date d'effet est la plus récente sans dépasser `jour`."""
    retenue = None
    for effet, valeur in table:
        if effet <= jour:
            retenue = valeur
    return retenue


def en_vigueur_objet(table, jour: date):
    """Comme `en_vigueur`, pour une table dont les valeurs sont des barèmes entiers."""
    retenue = None
    for effet, valeur in table:
        if effet <= jour:
            retenue = valeur
    return retenue


# --- Repères communs ---------------------------------------------------------------------

# Le plafond annuel de la sécurité sociale, celui du moteur retraite (48 060 EUR en 2026,
# arrêté du 22 décembre 2025 ; 48 900 EUR en 2027, arrêté du 18 novembre 2026) ; recoupé par les maxima d'invalidité de 2026 (1 201,50 EUR
# par mois = 30 % du plafond mensuel de 4 005 EUR).
def pass_annuel(annee: int) -> float | None:
    v = PASS_ANNUEL.get(annee)
    return None if v is None else float(v)


# Le Smic mensuel brut (151,67 heures). Décret n° 2025-1228 du 17 décembre 2025 (12,02 EUR
# de l'heure au 1er janvier 2026) ; arrêté du 22 mai 2026 (12,31 EUR au 1er juin 2026,
# hausse automatique) ; décret n° 2026-1082 du 25 novembre 2026 (12,51 EUR au 1er décembre
# 2026). Service-public, actualités A17008 et A18916. Identique en Martinique.
SMIC_MENSUEL: tuple[tuple[date, float], ...] = (
    (date(2026, 1, 1), 1_823.03),
    (date(2026, 6, 1), 1_867.02),
    (date(2026, 12, 1), 1_897.35),
    # Aucun décret ne le change au 1er janvier 2027 : le montant de décembre reste (lu le 2027-01-02).
    (date(2027, 1, 1), 1_897.35),
)
SOURCE_SMIC = (
    "Décret n° 2025-1228 du 17 décembre 2025 ; arrêté du 22 mai 2026 (Smic au 1er juin 2026) ; "
    "décret n° 2026-1082 du 25 novembre 2026 (Smic au 1er décembre 2026, inchangé au 1er janvier 2027)"
)

# Un mois d'arrêt compte 365/12 jours d'indemnités : un mois moyen, qui rend douze mois
# d'indemnités égaux à une année (convention d'affichage, dite).
JOURS_PAR_MOIS = 365 / 12
# L'horizon montré d'un arrêt de travail : trois ans, la durée d'indemnisation d'une
# affection de longue durée et le terme usuel des contrats de prévoyance.
HORIZON_ARRET_JOURS = 1095

# CSG et CRDS sur les indemnités journalières (6,2 % et 0,5 %) : ameli.fr, « Arrêt
# maladie : indemnités journalières » ; art. L136-8 et L136-1-2 du code de la sécurité
# sociale. DEPUIS LE 1ER JANVIER 2027, la CSG des indemnités de maladie et d'accident du travail
# est de 9,2 % (loi de finances pour 2027, n° 2026-1330 du 30/12/2026, art. 2, II et IV, B : revenus
# versés à compter du 01/01/2027 ; service-public F2971, vérifiée le 01/01/2027). Les indemnités de
# maternité, que cet outil ne calcule pas, restent à 6,2 %.
PRELEVEMENTS_IJ: tuple[tuple[date, float], ...] = (
    (date(2018, 1, 1), 6.7),
    (date(2027, 1, 1), 9.7),
)
SOURCE_PRELEVEMENTS_IJ = (
    "CSG de 9,2 % depuis le 1er janvier 2027 (6,2 % avant) et CRDS de 0,5 % sur les indemnités "
    "journalières de maladie et d'accident du travail (art. L136-8 CSS ; loi n° 2026-1330 du "
    "30 décembre 2026, art. 2)"
)


def prelevements_ij_pct(jour: date) -> float:
    """CSG et CRDS d'une indemnité journalière versée à `jour`, en %."""
    return en_vigueur(PRELEVEMENTS_IJ, jour) or 0.0


# --- Salarié du régime général : arrêt maladie --------------------------------------------


@dataclass(frozen=True)
class IjRegimeGeneral:
    carence_jours: int
    taux_pct: float
    plafond_en_smic: float
    duree_jours: int
    source: str


# Art. L321-1, L323-1, R323-1 et R323-4 CSS. Carence de 3 jours ; 50 % du salaire journalier de
# base (salaires bruts des trois derniers mois divisés par 91,25), le salaire retenu étant
# plafonné à 1,4 Smic mensuel depuis le 1er avril 2025 (décret du 20 février 2025) ; 360
# indemnités sur trois ans (trois ans pour une affection de longue durée). Service-public F3053
# et actualité A18779.
IJ_REGIME_GENERAL = IjRegimeGeneral(
    carence_jours=3,
    taux_pct=50.0,
    plafond_en_smic=1.4,
    duree_jours=360,
    source=(
        "Art. L321-1, L323-1, R323-1 et R323-4 du code de la sécurité sociale ; décret du "
        "20 février 2025 (plafond de 1,4 Smic depuis le 1er avril 2025) ; service-public F3053"
    ),
)


# Le maintien de salaire légal de l'employeur (art. L1226-1 et D1226-1 à D1226-8 du code du
# travail) : un an d'ancienneté, 7 jours de carence, 90 % de la rémunération brute puis
# 66,66 %, sous déduction des indemnités journalières, pendant des durées qui croissent de
# 10 jours par tranche de 5 ans d'ancienneté au-delà de la première année (90 jours au plus
# chacune). Service-public F3053. Inchangé en 2025 et 2026.
@dataclass(frozen=True)
class MaintienEmployeur:
    anciennete_min_ans: int
    carence_jours: int
    taux_1_pct: float
    taux_2_pct: float
    # (ancienneté minimale en années, jours au premier taux, jours au second)
    durees: tuple[tuple[int, int, int], ...]
    source: str

    def durees_pour(self, anciennete: int) -> tuple[int, int] | None:
        retenue = None
        for seuil, j1, j2 in self.durees:
            if anciennete >= seuil:
                retenue = (j1, j2)
        return retenue


MAINTIEN_EMPLOYEUR = MaintienEmployeur(
    anciennete_min_ans=1,
    carence_jours=7,
    taux_1_pct=90.0,
    taux_2_pct=200 / 3,
    durees=(
        (1, 30, 30),
        (6, 40, 40),
        (11, 50, 50),
        (16, 60, 60),
        (21, 70, 70),
        (26, 80, 80),
        (31, 90, 90),
    ),
    source="Art. L1226-1 et D1226-1 à D1226-8 du code du travail (service-public F3053)",
)

# --- Salarié du régime général : invalidité -----------------------------------------------


@dataclass(frozen=True)
class InvaliditeRegimeGeneral:
    categorie_1_pct: float
    categorie_2_pct: float
    minimum_mensuel: float
    maximum_1_mensuel: float
    maximum_2_mensuel: float
    tierce_personne_mensuelle: float
    source: str


# Art. L341-1 à L341-6 et R341-4 à R341-7 CSS : 30 % (1re catégorie) ou 50 % (2e et 3e) du
# salaire annuel moyen des dix meilleures années, chaque année plafonnée au plafond de la
# sécurité sociale ; montants au 1er avril 2026 (revalorisation de 0,8 %). Ameli.fr,
# « Pension d'invalidité » ; service-public F672 (vérifiée le 1er avril 2026).
INVALIDITE_REGIME_GENERAL: tuple[tuple[date, InvaliditeRegimeGeneral], ...] = (
    (
        date(2026, 4, 1),
        InvaliditeRegimeGeneral(
            categorie_1_pct=30.0,
            categorie_2_pct=50.0,
            minimum_mensuel=338.31,
            maximum_1_mensuel=1_201.50,
            maximum_2_mensuel=2_002.50,
            tierce_personne_mensuelle=1_298.44,
            source=(
                "Art. L341-1 à L341-6 et R341-4 à R341-7 du code de la sécurité sociale ; "
                "montants au 1er avril 2026 (ameli.fr, service-public F672)"
            ),
        ),
    ),
)

# --- Salarié du régime général : décès ---------------------------------------------------

# Capital décès forfaitaire, art. L361-1 et D361-1 CSS : 4 009 EUR depuis le 1er avril 2026,
# que le défunt ait été salarié, indemnisé par France Travail ou pensionné d'invalidité
# (ameli.fr, « Décès d'un proche » ; service-public F3005). Exonéré d'impôt.
CAPITAL_DECES_REGIME_GENERAL: tuple[tuple[date, float], ...] = ((date(2026, 4, 1), 4_009.0),)
SOURCE_CAPITAL_DECES_RG = (
    "Capital décès forfaitaire, art. L361-1 et D361-1 du code de la sécurité sociale "
    "(4 009 € depuis le 1er avril 2026 ; service-public F3005)"
)

# Allocation veuvage, art. L356-1 à L356-5 et D356-1 à D356-13 CSS : 719,58 EUR par mois,
# survivant de moins de 55 ans, ressources des trois derniers mois de 2 698,43 EUR au plus,
# deux ans au plus ; exonérée de CSG, CRDS et Casa. Service-public F744 (vérifiée le
# 5 janvier 2026).
@dataclass(frozen=True)
class Veuvage:
    mensuel: float
    plafond_trimestriel: float
    age_max: int
    duree_ans: int
    source: str


VEUVAGE: tuple[tuple[date, Veuvage], ...] = (
    (
        date(2026, 1, 1),
        Veuvage(
            mensuel=719.58,
            plafond_trimestriel=2_698.43,
            age_max=55,
            duree_ans=2,
            source=(
                "Allocation veuvage, art. L356-1 à L356-5 et D356-1 à D356-13 du code de la "
                "sécurité sociale (service-public F744)"
            ),
        ),
    ),
)

# La réversion (régime général, Agirc-Arrco, RCI, CNAVPL) : les règles et les montants sont ceux
# du moteur retraite, un seul endroit. Ce que la prévoyance y ajoute (agirc-arrco.fr, « La
# pension de réversion » ; service-public F13104) : elle est due au conjoint d'un assuré décédé
# en activité ; l'Agirc-Arrco la sert dès 55 ans, sans condition d'âge avec deux enfants à
# charge au décès, aux seuls conjoints MARIÉS (ni Pacs ni concubinage) ; le régime général dès
# 55 ans, sous plafond de ressources.
AGE_REVERSION = 55
ENFANTS_REVERSION_SANS_AGE_AGIRC_ARRCO = 2

# --- Fonctionnaire : maladie ordinaire (les trois fonctions publiques), capital décès de l'État ---


@dataclass(frozen=True)
class Fonctionnaire:
    carence_jours: int
    plein_jours: int
    plein_pct: float
    demi_jours: int
    demi_pct: float
    capital_deces_minimum: float
    capital_deces_par_enfant: float
    source_maladie: str
    source_deces: str


# Congé de maladie ordinaire (art. L822-1 à L822-5 du code général de la fonction publique ;
# décret n° 86-442, art. 24 à 27) : un jour de carence (loi n° 2017-1837, art. 115), 90 % du
# traitement indiciaire brut pendant trois mois (loi de finances pour 2025, n° 2025-127),
# puis 50 % pendant neuf mois ; indemnité de résidence et supplément familial maintenus.
# Service-public F490 (vérifiée le 1er septembre 2026) et F13861.
# Capital décès de l'État (art. L828-1 et L828-1-1 du même code ; décrets n° 2021-176 et
# n° 2024-555) : la rémunération brute des douze derniers mois, au moins 16 036 EUR,
# majorée de 884,33 EUR par enfant de moins de 21 ans. Service-public F1544 (vérifiée le
# 1er avril 2026).
FONCTIONNAIRE = Fonctionnaire(
    carence_jours=1,
    plein_jours=90,
    plein_pct=90.0,
    demi_jours=270,
    demi_pct=50.0,
    capital_deces_minimum=16_036.0,
    capital_deces_par_enfant=884.33,
    source_maladie=(
        "Congé de maladie ordinaire : art. L822-1 à L822-5 du code général de la fonction "
        "publique, décret n° 86-442 ; 90 % pendant trois mois depuis la loi de finances "
        "pour 2025 (service-public F490)"
    ),
    source_deces=(
        "Capital décès de la fonction publique de l'État : art. L828-1 et L828-1-1 du code "
        "général de la fonction publique (service-public F1544)"
    ),
)

# --- Hypothèses des besoins ----------------------------------------------------------------

# L'échelle d'équivalence de l'Insee (dite de l'OCDE modifiée) : 1 unité de consommation
# pour le premier adulte, 0,5 pour toute autre personne de 14 ans ou plus, 0,3 pour un
# enfant de moins de 14 ans. Insee, définition « Unité de consommation ».
UC_PREMIER_ADULTE = 1.0
UC_AUTRE_PERSONNE = 0.5
UC_ENFANT_MOINS_14 = 0.3
SOURCE_UC = "Échelle d'équivalence de l'Insee (unités de consommation, OCDE modifiée)"


# Indemnités (art. L433-1 à L433-4 et R433-1 à R433-4 CSS) : aucune carence, dès le
# lendemain de l'accident (le jour de l'accident est payé par l'employeur) ; 60 % du salaire
# journalier de référence du 1er au 28e jour, 80 % ensuite, jusqu'à la guérison ou la
# consolidation ; salaire journalier = salaire brut du mois précédent divisé par 30,42,
# plafonné (0,834 % du plafond annuel, 400,82 EUR en 2026 ; 0,226 % pour les arrêts qui
# surviennent à partir du 1er novembre 2026) ; l'indemnité « ne peut être supérieure à
# votre salaire journalier net », compté forfaitairement à 79 % du brut (« un taux
# forfaitaire de 21 % est déduit ») ; CSG et CRDS de 6,7 % jusqu'en 2026, 9,7 % depuis (`PRELEVEMENTS_IJ`).
@dataclass(frozen=True)
class IjAccidentTravail:
    taux_1_pct: float
    jours_taux_1: int
    taux_2_pct: float
    diviseur_mensuel: float
    forfait_net_pct: float
    source: str


IJ_ACCIDENT_TRAVAIL = IjAccidentTravail(
    taux_1_pct=60.0,
    jours_taux_1=28,
    taux_2_pct=80.0,
    diviseur_mensuel=30.42,
    forfait_net_pct=21.0,
    source=(
        "Accident du travail et maladie professionnelle : art. L433-1 à L433-4 et R433-1 à "
        "R433-4 du code de la sécurité sociale ; ameli.fr (20 janvier 2026) ; service-public "
        "F175 ; décret n° 2026-909 du 30 septembre 2026 (plafond au 1er novembre 2026)"
    ),
)
# Le plafond du salaire journalier, en % du plafond ANNUEL de la sécurité sociale, selon la
# date de l'accident.
PLAFOND_SJR_AT_PCT_PASS: tuple[tuple[date, float], ...] = (
    (date(2026, 1, 1), 0.834),
    (date(2026, 11, 1), 0.226),
)

# Rente d'incapacité permanente (art. L434-1, L434-2, R434-1 à R434-35 CSS) : à partir de 10 %
# d'incapacité ; salaire annuel des douze mois précédant l'arrêt, porté au minimum
# (service-public F14840 écrit 21 498,18 EUR, ameli retenu, plus récent), compté en entier
# jusqu'à deux fois ce minimum, pour un tiers de deux à huit fois, au-delà pour rien ; taux
# utile : la moitié du taux d'incapacité jusqu'à 50 %, une fois et demie au-delà ; exonérée de
# CSG, de CRDS et d'impôt. Indemnité en capital sous 10 % (483,38 à 4 833,18 EUR).
@dataclass(frozen=True)
class RenteIncapacite:
    salaire_minimum: float
    taux_minimum_rente_pct: float
    source: str


RENTE_INCAPACITE: tuple[tuple[date, RenteIncapacite], ...] = (
    (
        date(2026, 4, 1),
        RenteIncapacite(
            salaire_minimum=21_498.47,
            taux_minimum_rente_pct=10.0,
            source=(
                "Rente d'incapacité permanente : art. L434-1 et L434-2 du code de la sécurité "
                "sociale ; ameli.fr « Incapacité permanente » (7 octobre 2026) ; service-public "
                "F14840"
            ),
        ),
    ),
)

# Rentes aux ayants droit d'un salarié décédé d'un accident du travail ou d'une maladie
# professionnelle (art. L434-7 à L434-14 CSS ; service-public F14868, vérifiée le 1er
# janvier 2026) : 40 % du salaire annuel au conjoint, au partenaire de Pacs ou au concubin
# (une des conditions : un enfant commun, une union déclarée avant l'accident, deux ans de
# vie commune), 60 % à 55 ans ; 25 % par enfant pour les deux premiers, 20 % à partir du
# troisième, jusqu'à 20 ans ; le total ne dépasse pas 85 % ; exonérées de CSG, de CRDS et
# d'impôt. Le capital décès forfaitaire s'y ajoute (F14868).
RENTE_AT_CONJOINT_PCT = 40.0
RENTE_AT_CONJOINT_55_PCT = 60.0
RENTE_AT_ENFANT_1_2_PCT = 25.0
RENTE_AT_ENFANT_3_PLUS_PCT = 20.0
RENTE_AT_TOTAL_MAX_PCT = 85.0
RENTE_AT_AGE_FIN_ENFANT = 20
SOURCE_RENTES_AT = (
    "Rentes aux ayants droit après un accident du travail : art. L434-7 à L434-14 du code "
    "de la sécurité sociale (service-public F14868)"
)

DUREE_IJ_ALD_JOURS = 1095
SOURCE_ALD = (
    "Affection de longue durée : art. L323-1 et R323-1 du code de la sécurité sociale "
    "(ameli.fr, 1er septembre 2026) ; décrets n° 2026-866 et 2026-867 du 16 septembre 2026"
)

# --- Fonctions publiques : longue maladie, accident de service, invalidité ---
# Relus le 2026-10-08 sur service-public F18089 (congé de longue maladie, vérifiée le 1er
# septembre 2026), F18098 (longue durée), F33252 (accident de service), F1544 (capital décès),
# F21142 et F550 (retraite pour invalidité), F21819 et F21820 (réversion, orphelin) ; décret n°
# 2003-1306 (CNRACL), art. 34 et 37.
#
# Congé de longue maladie (art. L822-6 à L822-11 du code général de la fonction publique), trois
# ans au plus, sans jour de carence : traitement à 100 % un an puis 60 % deux ans à l'État (primes
# à 33 % puis 60 %), 100 % puis 50 % dans la territoriale et l'hospitalière (primes selon la
# collectivité, comptées pour rien). Longue durée (L822-12 à L822-17, cinq affections) : 100 %
# trois ans puis 50 % deux ans. Accident de service (CITIS) : tout le traitement jusqu'à la
# reprise ou la retraite pour invalidité, sans durée maximale.
@dataclass(frozen=True)
class CongeLongueMaladie:
    plein_jours: int
    plein_primes_pct: float
    reduit_jours: int
    reduit_pct: float
    reduit_primes_pct: float


CONGE_LONGUE_MALADIE = {
    "etat": CongeLongueMaladie(365, 33.0, 730, 60.0, 60.0),
    "territoriale": CongeLongueMaladie(365, 0.0, 730, 50.0, 0.0),
    "hospitaliere": CongeLongueMaladie(365, 0.0, 730, 50.0, 0.0),
}
SOURCE_FP_CONGES = (
    "Congés de longue maladie et de longue durée : art. L822-6 à L822-17 du code général de "
    "la fonction publique (service-public F18089, F18098) ; congé pour invalidité imputable "
    "au service (service-public F33252)"
)

# Capital décès territorial et hospitalier (service-public F1544, vérifiée le 1er avril 2026) : la
# dernière rémunération brute annuelle avant l'âge légal (le quart après), sans minimum, majorée
# de 884,33 EUR par enfant ; partenaire de Pacs de plus de deux ans. L'État : voir `FONCTIONNAIRE`
# (16 036 EUR au moins, triplé en cas de décès en service).
SOURCE_CAPITAL_DECES_CNRACL = (
    "Capital décès des fonctions publiques territoriale et hospitalière (service-public F1544)"
)

# Retraite pour invalidité (code des pensions civiles et militaires, art. L29 et suivants ;
# CNRACL, décret n° 2003-1306, art. 30 à 37) : dernier traitement indiciaire x 75 % x
# trimestres liquidables / trimestres du taux plein, sans décote ; au moins 50 % du
# traitement si l'invalidité atteint 60 % (art. 34 du décret CNRACL ; F550) ; imputable au
# service, une rente viagère d'invalidité s'ajoute : le traitement multiplié par le taux
# d'invalidité, pension et rente ensemble plafonnées au traitement. Réversion : 50 % de la
# pension acquise au conjoint MARIÉ, plus 50 % de la rente ; orphelin : 10 % de la pension
# par enfant jusqu'à 21 ans (F21819, F21820).
TAUX_PENSION_FP_PCT = 75.0
MINIMUM_INVALIDITE_FP_PCT = 50.0
SEUIL_INVALIDITE_FP_MINIMUM_PCT = 60.0
REVERSION_FP_PCT = 50.0
ORPHELIN_FP_PCT = 10.0
ORPHELIN_FP_AGE_FIN = 21
SOURCE_INVALIDITE_FP = (
    "Retraite pour invalidité : art. L29 et suivants du code des pensions civiles et "
    "militaires ; décret n° 2003-1306, art. 30 à 37 (CNRACL) ; service-public F21142, F550, "
    "F21819, F21820"
)

# --- Prévoyance collective : les tranches de salaire des garanties ------------------------

# LES TRANCHES DU SALAIRE BRUT : un contrat collectif exprime ses garanties en pourcentage du
# salaire brut annuel de référence, pris par tranches du plafond annuel de la sécurité sociale.
# Tranche A : jusqu'au plafond ; tranche B : du plafond à quatre plafonds ; tranche C : de
# quatre à huit plafonds (convention collective nationale de retraite et de prévoyance des
# cadres du 14 mars 1947, art. 4 et 7 ; accord national interprofessionnel du 17 novembre 2017
# relatif à la prévoyance des cadres, art. 1er, qui garde la tranche A pour la cotisation de
# 1,50 % ; lus sur Légifrance le 2026-10-16). (borne basse, borne haute) en nombre de plafonds.
TRANCHES_SALAIRE_PASS: dict[str, tuple[float, float]] = {
    "TA": (0.0, 1.0),
    "TB": (1.0, 4.0),
    "TC": (4.0, 8.0),
}
# L'assiette retenue quand le contrat ne la dit pas : les tranches A et B (le salaire brut jusqu'à
# quatre plafonds) ; l'hypothèse est dite.
ASSIETTE_COLLECTIVE_PAR_DEFAUT = "TA+TB"

# LES RENTES COLLECTIVES DES SURVIVANTS : un contrat collectif exprime sa rente éducation (par
# enfant) et sa rente de conjoint en pourcentage du salaire brut, sur les mêmes tranches que son
# capital. Quand le contrat ne dit pas jusqu'à quel âge la rente éducation est servie, l'âge de
# la garantie type des institutions de prévoyance retenu : jusqu'à 18 ans, 26 ans en cas de
# poursuite d'études. La rente de conjoint court sur toute la durée du maintien de revenu
# étudiée (une rente temporaire va jusqu'à la retraite du conjoint).
RENTE_EDUCATION_COLLECTIVE_AGE_FIN = 18
RENTE_EDUCATION_COLLECTIVE_AGE_FIN_ETUDES = 26
