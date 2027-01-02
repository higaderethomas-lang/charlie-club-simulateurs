"""Les paramètres de la retraite, PAR GÉNÉRATION ET PAR MILLÉSIME, chacun avec son texte.

Relus le 2026-10-08 sur les textes officiels (circulaires de l'Assurance retraite,
Journal officiel, Agirc-Arrco, instructions de la Direction de la sécurité sociale). Une
valeur absente rend None chez l'appelant, jamais une extrapolation ; changer une valeur,
c'est changer sa source et sa date de relecture avec elle.

L'ÉTAT DU DROIT RETENU. La réforme de 2023 (loi n° 2023-270, âge légal porté à 64 ans et durée à
172 trimestres) a été SUSPENDUE par la LFSS pour 2026 (loi n° 2025-1403 du 30 décembre 2025,
art. 105) : sa montée en charge est décalée d'une génération. 62 ans et 9 mois et 170 trimestres
pour les assurés nés en 1964 et du 1er janvier au 31 mars 1965 ; 64 ans seulement à partir de la
génération 1969. Le texte publié ne porte AUCUNE date de fin : « jusqu'en 2028 » est une
présentation, pas une clause. Circulaire Cnav n° 2026-07 du 5 mars 2026.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


# Le calcul prend le dernier millésime publié qui précède l'année, et le résultat dit l'année
# retenue. Jamais une valeur inventée ni extrapolée ; une année antérieure au premier millésime
# chargé reste sans barème.
def millesime_publie(connus, annee: int) -> int | None:
    """L'année du barème retenu pour `annee` : elle-même si elle est chargée, sinon la plus
    récente chargée qui la précède ; None quand aucune ne la précède."""
    avant = [a for a in connus if a <= annee]
    return max(avant) if avant else None

def dernier_publie(table: dict, annee: int):
    """La valeur de `annee`, sinon la dernière publiée avant elle ; None quand il n'y en a pas."""
    retenue = millesime_publie(table, annee)
    return None if retenue is None else table[retenue]


# --- Âge légal et durée requise, par génération -----------------------------------------

SOURCE_GENERATIONS = (
    "Art. L161-17-2 et L161-17-3 du code de la sécurité sociale, modifiés par l'art. 105 "
    "de la loi n° 2025-1403 du 30 décembre 2025 (LFSS pour 2026) ; circulaire Cnav "
    "n° 2026-07 du 5 mars 2026 (pensions prenant effet à compter du 1er septembre 2026)"
)


@dataclass(frozen=True)
class Generation:
    nes_du: date
    nes_au: date
    age_legal: tuple[int, int]  # (ans, mois)
    trimestres_requis: int
    libelle: str


GENERATIONS: tuple[Generation, ...] = (
    Generation(date(1955, 1, 1), date(1957, 12, 31), (62, 0), 166, "1955 à 1957"),
    Generation(date(1958, 1, 1), date(1960, 12, 31), (62, 0), 167, "1958 à 1960"),
    Generation(date(1961, 1, 1), date(1961, 8, 31), (62, 0), 168, "janvier à août 1961"),
    Generation(date(1961, 9, 1), date(1961, 12, 31), (62, 3), 169, "septembre à décembre 1961"),
    Generation(date(1962, 1, 1), date(1962, 12, 31), (62, 6), 169, "1962"),
    Generation(date(1963, 1, 1), date(1963, 12, 31), (62, 9), 170, "1963"),
    Generation(date(1964, 1, 1), date(1964, 12, 31), (62, 9), 170, "1964"),
    Generation(date(1965, 1, 1), date(1965, 3, 31), (62, 9), 170, "janvier à mars 1965"),
    Generation(date(1965, 4, 1), date(1965, 12, 31), (63, 0), 171, "avril à décembre 1965"),
    Generation(date(1966, 1, 1), date(1966, 12, 31), (63, 3), 172, "1966"),
    Generation(date(1967, 1, 1), date(1967, 12, 31), (63, 6), 172, "1967"),
    Generation(date(1968, 1, 1), date(1968, 12, 31), (63, 9), 172, "1968"),
    Generation(date(1969, 1, 1), date(2099, 12, 31), (64, 0), 172, "1969 et après"),
)

# L'âge du taux plein automatique (art. L351-8 1° CSS) : 67 ans pour les assurés nés à partir de
# 1955, inchangé par les réformes de 2023 et de 2026. La loi n° 2023-270 ne l'a pas touché, la
# LFSS pour 2026 (loi n° 2025-1403, art. 105) non plus (« Loi de financement de la Sécurité
# sociale adoptée : découvrez les principales mesures retraite »,
# https://www.lassuranceretraite.fr/portail-info/hors-menu/actualites-nationales/actif/2025/
# projet-de-loi-les-mesures-envisa.html).
AGE_TAUX_PLEIN_AUTOMATIQUE = (67, 0)
SOURCE_TAUX_PLEIN_AUTOMATIQUE = (
    "Art. L351-8 1° du code de la sécurité sociale : taux plein à 67 ans quelle que soit la "
    "durée, inchangé par la loi n° 2023-270 et par la LFSS pour 2026 (vérifié le 2026-10-29)"
)

# LE COMPARATIF DES ÂGES DE DÉPART VA JUSQU'À 69 ANS. Au-delà du taux plein, chaque trimestre
# cotisé ajoute la surcote (1,25 % de la base, art. L351-1-2 CSS) : 68 et 69 ans la montrent. Un
# fonctionnaire sédentaire s'arrête à 67 ans, sa limite d'âge (art. L556-1 du code général de la
# fonction publique ; au-delà, sur autorisation ou pour charge de famille seulement).
AGE_MAX_COMPARE = 69
FP_LIMITE_AGE_SEDENTAIRE = (67, 0)

# --- Taux, décote, surcote (art. R351-27, L351-1-2 et D351-1-4 CSS) ---------------------

TAUX_PLEIN_PCT = 50.0
# 1,25 % de minoration par trimestre manquant, soit 0,625 point de taux (circulaire
# n° 2026-07, point 4.1.1 ; décret n° 2025-1409 du 30 décembre 2025). Le plus petit des
# deux manques (durée, âge de 67 ans arrondi au trimestre supérieur).
DECOTE_POINTS_PAR_TRIMESTRE = 0.625
DECOTE_TRIMESTRES_MAX = 20
# 1,25 % par trimestre cotisé après l'âge légal ET au-delà de la durée requise.
SURCOTE_PCT_PAR_TRIMESTRE = 1.25
SOURCE_TAUX = (
    "Art. R351-27 (décote), L351-1-2 et D351-1-4 (surcote) du code de la sécurité "
    "sociale ; circulaire Cnav n° 2026-07, points 4.1 et 4.2"
)

ANNEES_SAM = 25  # assurés nés à partir de 1948 (art. R351-29)
# Parents : 24 années avec une majoration de durée d'assurance pour un enfant, 23 pour deux
# enfants ou plus, pour les pensions prenant effet à partir du 1er septembre 2026
# (service-public F21552, vérifiée le 1er septembre 2026 ; décret n° 2026-699 du 29 juillet 2026).
ANNEES_SAM_PARENT = {1: 24, 2: 23}
EFFET_ANNEES_SAM_PARENT = date(2026, 9, 1)


def annees_sam(depart: date, enfants_avec_majoration: int) -> int:
    """Le nombre de meilleures années du salaire annuel moyen, selon les enfants qui ont ouvert
    une majoration de durée d'assurance."""
    if enfants_avec_majoration <= 0 or depart < EFFET_ANNEES_SAM_PARENT:
        return ANNEES_SAM
    return ANNEES_SAM_PARENT[min(enfants_avec_majoration, 2)]


# La majoration pour trois enfants (art. L351-12 CSS). Le forfait que l'art. 34 de la LFSS pour 2027
# devait lui substituer a été censuré par le Conseil constitutionnel : il n'est pas dans la loi
# n° 2026-1331 du 30 décembre 2026. Les 10 % restent.
MAJORATION_ENFANTS_PCT = 10.0
ENFANTS_POUR_MAJORATION = 3

# --- Minimum contributif (art. L351-10) et plafond tous régimes (art. L173-2) ------------


@dataclass(frozen=True)
class BaremeMinimumContributif:
    base_annuel: float
    majore_annuel: float
    trimestres_cotises_pour_majoration: int
    plafond_annuel: float  # plafond des pensions personnelles tous régimes
    source: str


MINIMUM_CONTRIBUTIF: dict[int, BaremeMinimumContributif] = {
    2026: BaremeMinimumContributif(
        base_annuel=9_075.50,
        majore_annuel=10_847.22,
        trimestres_cotises_pour_majoration=120,
        plafond_annuel=17_616.00,
        source=(
            "Circulaire Cnav n° 2025-33 du 23 décembre 2025, point 2.4 (minimum) ; "
            "circulaire Cnav n° 2026-38 du 4 décembre 2026 (plafond tous régimes de "
            "1 468 € par mois au 1er décembre 2026)"
        ),
    ),
    # Service-public F15522 et F21552, à jour au 01/01/2027, lues le 2027-01-02.
    2027: BaremeMinimumContributif(
        base_annuel=9_445.78,
        majore_annuel=11_289.78,
        trimestres_cotises_pour_majoration=120,
        plafond_annuel=17_616.00,
        source=(
            "service-public.gouv.fr, F15522 et F21552, montants au 1er janvier 2027 (plafond "
            "tous régimes de 1 468 € par mois)"
        ),
    ),
}

# --- Agirc-Arrco -------------------------------------------------------------------------

SOURCE_AGIRC_ARRCO = (
    "valeur de service du point 1,4587 € au 1er novembre 2026 (service-public F15396) ; "
    "circulaire Agirc-Arrco 2025-15-DT du 23 octobre 2025 (prix d'achat 20,1877 € en 2026) ; circulaire "
    "2025-16 SG-DRJ (taux 2026) ; coefficients de minoration, document de septembre 2026"
)

# Taux CONTRACTUELS, générateurs de points (le taux d'appel de 127 % n'en crée pas).
TAUX_CONTRACTUEL_T1_PCT = 6.20
TAUX_CONTRACTUEL_T2_PCT = 17.00

PRIX_ACHAT_POINT_AGIRC_ARRCO: dict[int, float] = {
    2024: 19.6321,
    2025: 20.1877,
    2026: 20.1877,
}

# Minoration d'un départ AVANT le taux plein du régime de base (« carrière courte ») :
# trimestres manquants -> coefficient. Aucune au taux plein du régime de base, ni à 67 ans.
# Le coefficient de solidarité (malus de 10 %) est SUPPRIMÉ pour les pensions prenant
# effet depuis le 1er décembre 2023 (ANI du 5 octobre 2023, art. 2 ; avenant n° 17) ; le
# coefficient majorant aussi pour les assurés nés à partir du 1er septembre 1961.
COEFFICIENTS_ANTICIPATION_AGIRC_ARRCO: dict[int, float] = {
    1: 0.99, 2: 0.98, 3: 0.97, 4: 0.96, 5: 0.95, 6: 0.94, 7: 0.93, 8: 0.92, 9: 0.91,
    10: 0.90, 11: 0.89, 12: 0.88, 13: 0.8675, 14: 0.855, 15: 0.8425, 16: 0.83,
    17: 0.8175, 18: 0.805, 19: 0.7925, 20: 0.78,
}

# --- Régimes à points : valeurs de service -----------------------------------------------

VALEURS_POINT: dict[str, tuple[tuple[date, float], ...]] = {
    "agirc_arrco": (
        (date(2023, 11, 1), 1.4159),
        (date(2024, 11, 1), 1.4386),
        (date(2025, 11, 1), 1.4386),
        (date(2026, 11, 1), 1.4587),
    ),
    # Points RCI cotisés depuis 2013 et points NRCO, RCO depuis 1997, RC, CMP (la valeur commune).
    # Les points RCO des artisans de 1979 à 1996 valent moins (1,205 EUR en 2026) : ils ne sont
    # pas distingués ici.
    "rci": (
        (date(2025, 1, 1), 1.335),
        (date(2026, 1, 1), 1.347),
    ),
    # Régime de base des professions libérales, commun aux dix sections.
    "cnavpl": (
        (date(2024, 1, 1), 0.6399),
        (date(2025, 1, 1), 0.6540),
        (date(2026, 1, 1), 0.6599),
    ),
}

SOURCE_RCI = (
    "Circulaires Cnav n° 2024-36 du 19 décembre 2024 et n° 2025-31 du 22 décembre 2025 "
    "(valeur de service du point RCI) ; circulaire n° 2026-07, point 4.1.2 (abattement)"
)
SOURCE_CNAVPL = (
    "CNAVPL, « Comprendre sa retraite » et historique de la valeur du point (mise à jour "
    "du 30 décembre 2025) : 0,6599 € au 1er janvier 2026 ; cotisations 2026"
)

SOURCE_VALEURS_POINT = {
    "agirc_arrco": SOURCE_AGIRC_ARRCO,
    "rci": SOURCE_RCI,
    "cnavpl": SOURCE_CNAVPL,
}

# CNAVPL, acquisition des points (activités à partir de 2025) : la tranche 1 (8,73 %
# jusqu'à 1 PASS) donne au plus 557 points, la tranche 2 (1,87 % jusqu'à 5 PASS, dès le
# premier euro) au plus 25 : points = cotisation / cotisation maximale x maximum.
CNAVPL_POINTS_MAX_T1 = 557
CNAVPL_POINTS_MAX_T2 = 25
CNAVPL_PLAFOND_T2_EN_PASS = 5
# Décote : 1,25 % par trimestre manquant, 20 au plus (25 %) ; surcote : 1,25 % par
# trimestre depuis 2023 (0,75 % pour les périodes de 2004 à 2023, non distinguées ici).
CNAVPL_DECOTE_PCT_PAR_TRIMESTRE = 1.25
CNAVPL_DECOTE_TRIMESTRES_MAX = 20
CNAVPL_SURCOTE_PCT_PAR_TRIMESTRE = 1.25


@dataclass(frozen=True)
class MajorationEnfantsPoints:
    pct: float
    enfants_min: int
    plafond_annuel: float | None
    sur_points_projetes_seulement: bool
    source: str


MAJORATION_ENFANTS_POINTS: dict[str, MajorationEnfantsPoints] = {
    # 10 % des points acquis DEPUIS 2012 (5 % à l'Arrco de 1999 à 2011, barème de chaque
    # caisse avant) ; plafond 2 367,48 EUR par an depuis le 1er novembre 2024, maintenu
    # en 2025 ; celui du 1er novembre 2026 n'a pas pu être lu à la source, l'écran le dit.
    # La répartition des points par année n'est pas au relevé : la majoration n'est
    # comptée que sur les points PROJETÉS, borne basse dite à l'écran.
    "agirc_arrco": MajorationEnfantsPoints(
        pct=10.0,
        enfants_min=3,
        plafond_annuel=2_367.48,
        sur_points_projetes_seulement=True,
        source="Agirc-Arrco, « Décrypter : la majoration pour enfants », février 2025",
    ),
    "cnavpl": MajorationEnfantsPoints(
        pct=10.0,
        enfants_min=3,
        plafond_annuel=None,
        sur_points_projetes_seulement=False,
        source="CNAVPL, guide 2025 : majoration de 10 % pour trois enfants",
    ),
}

COTISATION_MALADIE_COMPLEMENTAIRE_PCT = 1.0  # art. D242-8 CSS, taux médian et normal

# --- CSG, CRDS, CASA sur les pensions ----------------------------------------------------

SOURCE_CSG_PENSIONS = (
    "Art. L136-8 III du code de la sécurité sociale ; service-public.gouv.fr, F2971, vérifiée le "
    "1er janvier 2027 (seuils 2027 de la métropole, revenu fiscal de référence 2025) ; instruction "
    "DSS du 11 décembre 2025 (seuils 2026, encore appliqués outre-mer : ceux de 2027 restent à lire)"
)

# niveau -> (taux de CSG, part déductible).
TAUX_CSG_PENSIONS: dict[str, tuple[float, float]] = {
    "exoneration": (0.0, 0.0),
    "reduit": (3.8, 3.8),
    "median": (6.6, 4.2),
    "normal": (8.3, 5.9),
}
CRDS_PCT = 0.5
CASA_PCT = 0.3


@dataclass(frozen=True)
class Palier:
    """Un seuil de revenu fiscal de référence : celui de la première part, puis un
    montant par demi-part et par quart de part au-delà. L'outre-mer a une PREMIÈRE
    demi-part (et un premier quart) plus élevée que les suivantes."""

    part: float
    demi_part: float
    quart_part: float
    premiere_demi_part: float | None = None
    premier_quart: float | None = None

    def pour(self, parts: float) -> float:
        quarts = max(0, round((parts - 1.0) * 4))
        if quarts == 0:
            return self.part
        if self.premiere_demi_part is not None:
            if quarts == 1:
                return self.part + (self.premier_quart or self.quart_part)
            reste = quarts - 2
            return (
                self.part + self.premiere_demi_part
                + (reste // 2) * self.demi_part + (reste % 2) * self.quart_part
            )
        return self.part + (quarts // 2) * self.demi_part + (quarts % 2) * self.quart_part


@dataclass(frozen=True)
class SeuilsCsg:
    exoneration: Palier  # au-dessus : taux réduit
    reduit: Palier  # au-dessus : taux médian
    median: Palier  # à partir de ce seuil : taux normal


_MEDIAN_2026 = Palier(26_472, 7_066, 3_533)

# Année de versement de la pension -> territoire -> seuils (revenu fiscal de N-2).
# Contrôle : le tableau de l'instruction (1 à 3 parts) se retrouve à l'euro près.
SEUILS_CSG_PENSIONS: dict[int, dict[str, SeuilsCsg]] = {
    2026: {
        "metropole": SeuilsCsg(
            Palier(13_048, 3_484, 1_742), Palier(17_057, 4_555, 2_278), _MEDIAN_2026
        ),
        "guadeloupe_martinique_reunion": SeuilsCsg(
            Palier(15_437, 3_484, 1_742, premiere_demi_part=3_832, premier_quart=1_916),
            Palier(18_661, 4_555, 2_278, premiere_demi_part=5_007, premier_quart=2_504),
            _MEDIAN_2026,
        ),
        "guyane": SeuilsCsg(
            Palier(16_141, 3_484, 1_742, premiere_demi_part=4_006, premier_quart=2_003),
            Palier(19_546, 4_555, 2_278, premiere_demi_part=5_237, premier_quart=2_619),
            _MEDIAN_2026,
        ),
    },
    # 2027 : la métropole seule (service-public F2971, vérifiée le 01/01/2027 ; recoupée au Bulletin
    # officiel de la sécurité sociale du 21/12/2026). Contrôle : les seuils publiés à 1,5, 2, 2,5 et
    # 3 parts se retrouvent à l'euro près. L'outre-mer garde 2026, et l'écran le dit.
    2027: {
        "metropole": SeuilsCsg(
            Palier(13_165, 3_515, 1_758), Palier(17_211, 4_596, 2_298), Palier(26_710, 7_130, 3_565)
        ),
    },
}

# Le domicile du catalogue -> le territoire des seuils. Mayotte n'est pas soumise à la
# CSG (contribution sociale propre à la caisse de Mayotte) : « guyane_mayotte » prend les
# seuils de la Guyane et le dit.
TERRITOIRE_CSG = {
    "metropole": "metropole",
    "guadeloupe_martinique_reunion": "guadeloupe_martinique_reunion",
    "guyane_mayotte": "guyane",
}

# --- Réversion -----------------------------------------------------------------------------


@dataclass(frozen=True)
class RegleReversion:
    base_pct: float
    base_sous_ressources: bool
    complementaire_pct: float
    conditions: tuple[str, ...]


_CONDITIONS_RG = (
    "Régime de base : 54 % de la pension du défunt, à partir de 55 ans, sous plafond de "
    "ressources (26 020,80 € par an pour une personne seule en 2027, 41 633,28 € "
    "pour un ménage) ; minimum 4 091,47 € et maximum 13 203,00 € par an en 2027 "
    "(art. L353-1 et D353-1-1 CSS ; service-public F13104, à jour au 1er janvier 2027).",
)

REVERSION: dict[str, RegleReversion] = {
    "salarie": RegleReversion(
        base_pct=54.0,
        base_sous_ressources=True,
        complementaire_pct=60.0,
        conditions=_CONDITIONS_RG + (
            "Agirc-Arrco : 60 % des points du défunt, à partir de 55 ans (sans condition "
            "d'âge avec deux enfants à charge), sans condition de ressources, perdue en "
            "cas de remariage (accord national interprofessionnel, art. 109 à 113).",
        ),
    ),
}

REVERSION["independant"] = RegleReversion(
    base_pct=54.0,
    base_sous_ressources=True,
    complementaire_pct=60.0,
    conditions=_CONDITIONS_RG + (
        "RCI : 60 % de la retraite complémentaire du défunt, à partir de 55 ans, mariage "
        "d'au moins un an, ressources sous 2 PASS (97 800 € par an en 2027), réduite "
        "au-delà (règlement du RCI, art. 35 ; circulaire Cnav n° 2026-01, point 9).",
    ),
)
REVERSION["profession_liberale"] = RegleReversion(
    base_pct=54.0,
    base_sous_ressources=True,
    complementaire_pct=0.0,
    conditions=(
        "Base CNAVPL : 54 % de la pension du défunt, à partir de 55 ans, sous le même "
        "plafond de ressources que le régime général (26 020,80 € par an pour une "
        "personne seule en 2027), écrêtée au-delà (CNAVPL, « Comprendre sa retraite »).",
        "Complémentaire de la section : 60 % des points du défunt à la CIPAV, à la CARMF, à "
        "la CARPIMKO et à la CAVEC (50 % pour l'ASV de la CARMF et de la CARPIMKO, et pour "
        "les points de la CAVEC acquis avant 2009), sans condition de ressources, perdue "
        "en cas de remariage ; âges et durée de mariage propres à chaque caisse. Montant "
        "non calculé.",
    ),
)

PLAFOND_RESSOURCES_REVERSION_RG = {2026: 25_001.60, 2027: 26_020.80}
REVERSION_RG_MINIMUM_ANNUEL = {2026: 4_019.13, 2027: 4_091.47}
REVERSION_RG_MAXIMUM_ANNUEL = {2026: 12_976.20, 2027: 13_203.00}

# --- Besoin d'épargne -----------------------------------------------------------------------

# L'âge jusqu'auquel l'écart est comblé : une HYPOTHÈSE affichée et modifiable, pas une
# espérance de vie. 90 ans couvre un départ à 64 ans sur 26 ans.
AGE_HORIZON_DEFAUT = 90

# --- Ce que le diagnostic ne couvre pas, dit à l'écran ---------------------------------------

# La carrière longue se calcule quand le relevé porte les trimestres de chaque année
# (`carriere_longue`) ; sans eux, cette phrase le dit.
NON_COUVERT_CARRIERE_LONGUE = (
    "Retraite anticipée pour carrière longue : ses conditions (trimestres cotisés à la fin "
    "de l'année des 16, 18, 20 ou 21 ans, durée cotisée) se lisent sur les trimestres de "
    "chaque année du relevé de carrière, absents ici : non calculée."
)

# Règle vérifiée le 2026-10-21 sur service-public.gouv.fr, fiche F15675 « Rachat de trimestres
# de retraite (versement pour la retraite) » : de 20 ans à moins de 67 ans, sans pension du
# régime général déjà demandée ; années d'études supérieures et années civiles validées par
# moins de 4 trimestres ; 12 trimestres au plus, toutes catégories confondues ; option taux seul
# ou taux et durée ; coût selon l'option, l'âge et les revenus ; versement déductible du revenu
# imposable (art. L351-14-1 et D351-8 du code de la sécurité sociale).
NON_COUVERT_RACHAT_TRIMESTRES = (
    "Rachat de trimestres (versement pour la retraite : années d'études supérieures et années "
    "validées par moins de quatre trimestres, 12 trimestres au plus) : la projection retient "
    "les trimestres déjà validés ; le coût et le gain d'un rachat se chiffrent à part, au "
    "calcul « Rachat de trimestres »."
)

NON_COUVERT_COMMUN: tuple[str, ...] = (
    "Majorations de durée d'assurance pour enfants (jusqu'à 8 trimestres par enfant), "
    "cumul emploi retraite et retraite progressive : non calculés.",
    NON_COUVERT_RACHAT_TRIMESTRES,
    "Régimes de la fonction publique (État, territoriale, hospitalière), régimes spéciaux "
    "et régime agricole : non couverts.",
)

NON_COUVERT_PAR_STATUT: dict[str, tuple[str, ...]] = {
    "independant": (
        "Points de retraite de base des indépendants acquis avant 1973 (régime en points) : "
        "non calculés.",
    ),
    "profession_liberale": (
        "Retraite complémentaire de la section : calculée pour la CIPAV, la CARMF "
        "(complémentaire et ASV), la CARPIMKO (complémentaire et ASV) et la CAVEC ; les "
        "autres sections (CARCDSF, CAVP, CAVAMAC, CPRN, CAVOM, CARPV) ne le sont pas, "
        "reprendre le montant du relevé de la caisse. Le régime des prestations "
        "complémentaires de vieillesse des chirurgiens-dentistes et des sages-femmes non "
        "plus.",
        "Professions libérales non réglementées : elles relèvent depuis 2019 de la "
        "Sécurité sociale des indépendants, choisir le statut « artisan ou commerçant ».",
    ),
}


# --- RCI : l'acquisition des points ---

# Points = cotisations RCI de l'année / revenu de référence (valeur d'achat du point) de
# l'année, arrondi à l'entier le plus proche (exposé Cnav « Points cotisés RCI depuis
# 2013 », modifié le 24/10/2025). Taux des périodes à partir de 2025 : 8,10 % jusqu'au
# PASS, 9,10 % de 1 à 4 PASS (décret n° 2024-688 ; circulaire Cnav n° 2025-14 du
# 4 avril 2025, point 2.2 ; urssaf.fr, taux des artisans et commerçants, 27/02/2026).
TAUX_RCI_T1_PCT = 8.10
TAUX_RCI_T2_PCT = 9.10
RCI_PLAFOND_T2_EN_PASS = 4
PRIX_ACHAT_POINT_RCI: dict[int, float] = {
    # Circulaire Cnav n° 2025-31 du 22 décembre 2025 : revenu de référence 2026.
    2026: 21.726,
}
SOURCE_RCI_ACQUISITION = (
    "cotisations de 8,10 % jusqu'au plafond de la sécurité sociale et 9,10 % de 1 à 4 "
    "plafonds (circulaire Cnav n° 2025-14, point 2.2), divisées par le revenu de "
    "référence de 21,726 € (circulaire Cnav n° 2025-31), arrondies à l'entier"
)

# --- Retraite anticipée pour carrière longue ---

SOURCE_CARRIERE_LONGUE = (
    "Art. L351-1-1 et D351-1-1 du code de la sécurité sociale (décret n° 2026-345 du "
    "7 mai 2026) ; circulaire Cnav n° 2026-29 du 4 septembre 2026, point 1 et annexes 1 "
    "à 3 (pensions prenant effet à compter du 1er septembre 2026)"
)


@dataclass(frozen=True)
class CarriereLongue:
    """Les âges de départ anticipé d'une génération, par âge de début de carrière : 16, 18,
    20 ou 21 ans -> (ans, mois). Un âge absent n'est plus ouvert à ce titre pour les
    pensions prenant effet à compter du 1er septembre 2026 (il est passé, ou n'avance
    plus le départ). La durée COTISÉE requise est la durée du taux plein de la génération
    (circulaire n° 2026-29, point 1.2.1)."""

    nes_du: date
    nes_au: date
    ages: dict[int, tuple[int, int]]


CARRIERES_LONGUES: tuple[CarriereLongue, ...] = (
    CarriereLongue(date(1963, 1, 1), date(1963, 8, 31), {20: (60, 0)}),
    CarriereLongue(date(1963, 9, 1), date(1963, 12, 31), {20: (60, 3)}),
    CarriereLongue(date(1964, 1, 1), date(1964, 12, 31), {20: (60, 6)}),
    CarriereLongue(date(1965, 1, 1), date(1965, 11, 30), {20: (60, 9)}),
    CarriereLongue(date(1965, 12, 1), date(1965, 12, 31), {20: (60, 8)}),
    CarriereLongue(date(1966, 1, 1), date(1966, 12, 31), {18: (60, 0), 20: (60, 9), 21: (63, 0)}),
    CarriereLongue(date(1967, 1, 1), date(1967, 12, 31), {16: (58, 0), 18: (60, 0), 20: (61, 0), 21: (63, 0)}),
    CarriereLongue(date(1968, 1, 1), date(1968, 12, 31), {16: (58, 0), 18: (60, 0), 20: (61, 3), 21: (63, 0)}),
    CarriereLongue(date(1969, 1, 1), date(1969, 12, 31), {16: (58, 0), 18: (60, 0), 20: (61, 6), 21: (63, 0)}),
    CarriereLongue(date(1970, 1, 1), date(1970, 12, 31), {16: (58, 0), 18: (60, 0), 20: (61, 9), 21: (63, 0)}),
    CarriereLongue(date(1971, 1, 1), date(2099, 12, 31), {16: (58, 0), 18: (60, 0), 20: (62, 0), 21: (63, 0)}),
)

# Début de carrière : 5 trimestres à la fin de l'année civile de l'âge (4 pour un assuré
# né au dernier trimestre civil). Circulaire n° 2026-29, points 1.1.2 et 1.1.3.
CARRIERE_LONGUE_TRIMESTRES_DEBUT = 5
CARRIERE_LONGUE_TRIMESTRES_DEBUT_NE_AU_T4 = 4

# Les trimestres RÉPUTÉS cotisés, par nature de période, et leur plafond sur toute la carrière
# (None : sans plafond). Circulaire n° 2026-29, point 1.2.3 et annexe 1. Les majorations pour
# enfants ne sont rattachées à aucune année du relevé : non comptées (borne prudente, dite).
REPUTES_COTISES: dict[str, int | None] = {
    "service_national": 4,
    "maladie": 4,
    "chomage": 4,
    "invalidite": 2,
    "maternite": None,
    "avpf": 4,
}

# --- Incapacité permanente, C2P, inaptitude : les hypothèses de liquidation ---
#
# Chaque règle relue le 2026-10-29 au texte et sur la caisse ; les âges sont ceux en vigueur ce
# jour (loi n° 2023-270 du 14 avril 2023, suspendue d'une génération par la LFSS pour 2026, loi n°
# 2025-1403 du 30 décembre 2025, art. 105 : voir l'en-tête). Aucune des trois n'a été touchée par
# la suspension.

# LA RETRAITE POUR INCAPACITÉ PERMANENTE (art. L351-1-4 CSS, version en vigueur depuis le
# 31 décembre 2025, modifiée par l'art. 96 de la loi n° 2025-1403 ;
# https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000053281659, lu le 2026-10-29) :
# I. « La condition d'âge prévue au premier alinéa de l'article L. 351-1 est abaissée à
# soixante ans » pour une incapacité permanente reconnue au titre d'une maladie
# professionnelle ou d'un accident du travail, au taux que fixe le décret (20 %) ;
# II. « La pension de retraite liquidée en application du présent article est calculée au
# taux plein » ; III. sous ce taux (10 % à 19 %), « la condition d'âge [...] est abaissée de
# deux ans », après une exposition aux facteurs de risques professionnels « pendant un
# nombre d'années déterminé par décret » et l'avis d'une commission pluridisciplinaire.
# Les seuils et la durée d'exposition, sur la page de la caisse : « dès 60 ans » à 20 % et
# plus ; « deux ans avant l'âge légal » de 10 % à 19 % après « au moins 17 ans » d'exposition,
# sur avis d'une commission ; « au taux maximum quel que soit votre nombre de trimestres »
# (https://www.lassuranceretraite.fr/portail-info/home/actif/je-souhaite-partir-plus-tot/
# retraite-incapacite-permanente.html, lue le 2026-10-29). Le taux plein ôte la décote, pas
# le prorata de la durée du régime (art. R351-29 CSS, comme la carrière longue).
INCAPACITE_TAUX_PLEIN_PCT = 20.0
INCAPACITE_AGE = (60, 0)
INCAPACITE_TAUX_REDUIT_PCT = 10.0
INCAPACITE_ANTICIPATION_REDUITE_MOIS = 24
INCAPACITE_EXPOSITION_ANNEES = 17
SOURCE_INCAPACITE = (
    "Art. L351-1-4 du code de la sécurité sociale (version du 31 décembre 2025) ; "
    "L'Assurance retraite, « La retraite pour incapacité permanente », lus le 2026-10-29"
)

# LA RETRAITE POUR INAPTITUDE AU TRAVAIL (art. L351-7, L351-8 et L351-1-5 CSS) : l'assuré
# reconnu inapte par le médecin-conseil de la caisse part au taux plein à 62 ans, quelle
# que soit sa durée : l'âge de 62 ans est maintenu pour lui par la loi n° 2023-270 (art. 11,
# art. L351-1-5 CSS ; circulaire Cnav n° 2023-22 du 20 novembre 2023, « La retraite
# anticipée au titre de l'inaptitude au travail »). « La retraite au titre de l'inaptitude
# au travail vous permet d'obtenir une retraite au taux maximum de 50 % dès 62 ans, quel que
# soit votre nombre de trimestres » (L'Assurance retraite, « Handicap, invalidité et
# retraite », https://www.lassuranceretraite.fr/portail-info/portail-info/home/actif/
# vie-personnelle-retraite/handicap-invalidite.html, lue le 2026-10-29). À 62 ans, une
# pension d'invalidité est remplacée par cette retraite (même page).
INAPTITUDE_AGE = (62, 0)
SOURCE_INAPTITUDE = (
    "Art. L351-7, L351-8 et L351-1-5 du code de la sécurité sociale (loi n° 2023-270, "
    "art. 11) ; circulaire Cnav n° 2023-22 du 20 novembre 2023 ; L'Assurance retraite, "
    "« Handicap, invalidité et retraite », lus le 2026-10-29"
)

# LA RETRAITE ANTICIPÉE DES TRAVAILLEURS HANDICAPÉS (RATH ; art. L351-1-3 et D351-1-5 CSS,
# assouplie par la loi n° 2023-270 et le décret n° 2023-436 : la durée validée n'est plus
# exigée, seule la durée cotisée en situation de handicap). Relue le 2026-10-29 sur la page
# de la caisse (« Je suis un travailleur handicapé », https://www.lassuranceretraite.fr/
# portail-info/home/actif/je-souhaite-partir-plus-tot/travailleur-handicape-retraite.html) :
# départ « au taux maximum dès 55 ans » avec un nombre de trimestres cotisés, tous régimes,
# quatre par an au plus, pendant une incapacité permanente d'au moins 50 % (reconnaissance
# de travailleur handicapé pour les périodes d'avant le 31 décembre 2015) ; le tableau
# ci-dessous, mot pour mot ; « une majoration du montant de votre retraite anticipée est
# accordée si vous ne réunissez pas la durée [...] maximum », non chiffrée ici. Même page :
# sans ces trimestres, l'incapacité d'au moins 50 % donne la retraite « à 62 ans même si
# vous n'atteignez pas le nombre de trimestres nécessaires » (art. L351-1-5 CSS).
# (âge de départ, trimestres cotisés exigés), par génération ; la première ligne dont la
# borne haute (exclue) dépasse la date de naissance s'applique.
RATH_TABLE: tuple[tuple[date, tuple[tuple[int, int], ...]], ...] = (
    (date(1964, 1, 1), ((59, 68),)),
    (date(1965, 1, 1), ((58, 79), (59, 69))),
    (date(1966, 1, 1), ((57, 89), (58, 79), (59, 69))),
    (date(1967, 1, 1), ((56, 99), (57, 89), (58, 79), (59, 69))),
    (date(1970, 1, 1), ((55, 110), (56, 100), (57, 90), (58, 80), (59, 70))),
    (date(1973, 1, 1), ((55, 111), (56, 101), (57, 91), (58, 81), (59, 71))),
    (date(9999, 1, 1), ((55, 112), (56, 102), (57, 92), (58, 82), (59, 72))),
)
HANDICAP_TAUX_PCT = 50.0
HANDICAP_AGE_TAUX_PLEIN = (62, 0)
SOURCE_RATH = (
    "Art. L351-1-3, L351-1-5 et D351-1-5 du code de la sécurité sociale (loi n° 2023-270, "
    "décret n° 2023-436) ; L'Assurance retraite, « Je suis un travailleur handicapé », lus "
    "le 2026-10-29"
)

# LE COMPTE PROFESSIONNEL DE PRÉVENTION (C2P ; art. L4163-7 et L4163-13 du code du travail,
# art. L351-6-1 CSS) : ses points financent une majoration de durée d'assurance qui abaisse
# d'autant l'âge légal (art. L351-6-1 : « de deux ans au plus »). « 10 points C2P = 1
# trimestre pour votre retraite », « jusqu'à 8 trimestres de majoration », « anticiper jusqu'à
# 2 ans le départ à la retraite », demande « à partir de 55 ans ». Les premiers points vont à
# la formation : « Les vingt premiers points inscrits sur le compte sont réservés à la mise
# en place d'une action de formation professionnelle » ; nés avant 1960 : aucun point
# réservé ; nés de 1960 à 1962 : « les dix premiers points » (Carsat Bretagne, « Le compte
# professionnel de prévention (C2P) », https://www.carsat-bretagne.fr/home/Actif/
# votre-sante-au-travail/le-compte-professionnel-de-prevention-c2p.html, lue le 2026-10-29 ;
# « un départ à la retraite jusqu'à 2 ans avant l'âge légal », https://www.
# compteprofessionnelprevention.fr/presentation.html, lue le même jour). Le plafond de 100
# points est levé depuis le 1er septembre 2023 (loi n° 2023-270) : sans effet ici, huit
# trimestres au plus. La majoration compte dans la durée tous régimes et dans celle du
# régime général ; elle n'est pas cotisée. Le départ anticipé n'est PAS au taux plein de
# droit : la décote se calcule comme pour tout départ, sur la durée majorée.
C2P_POINTS_PAR_TRIMESTRE = 10
C2P_TRIMESTRES_MAX = 8
C2P_POINTS_RESERVES_FORMATION = 20
C2P_POINTS_RESERVES_NES_1960_1962 = 10
SOURCE_C2P = (
    "Art. L4163-7 et L4163-13 du code du travail, art. L351-6-1 du code de la sécurité "
    "sociale ; Carsat, « Le compte professionnel de prévention (C2P) », lus le 2026-10-29"
)


# --- Complémentaires des professions libérales ---

SOURCE_SECTIONS = {
    "cipav": (
        "CIPAV, « Calcul de la retraite » et fiches pratiques 2026 : point à 2,89 €, prix "
        "d'achat de 47,40 €, cotisations de 9 % jusqu'au plafond de la sécurité sociale et "
        "22 % de 1 à 3 plafonds ; minoration de 1,25 % par trimestre manquant hors taux "
        "plein de la base"
    ),
    "carmf": (
        "CARMF, guide « Préparez votre retraite en temps choisi », juin 2026 : points au "
        "1er janvier 2026 de 77,14 € (complémentaire) et 11,82 € (ASV) ; un point de "
        "complémentaire pour 14 601 € de revenus, 11,52 au plus ; ASV 27 points forfaitaires "
        "et 9,5 proportionnels au plus ; majoration de 1,25 % par trimestre de report de "
        "62 à 65 ans, 0,75 % de 65 à 70 ans"
    ),
    "carpimko": (
        "CARPIMKO, « Calcul de ma retraite » et « Âge de ma retraite » (2026) : point de "
        "complémentaire à 21,48 € (8 points forfaitaires et 22 proportionnels au plus par "
        "an), décote et surcote de 1,25 % par trimestre ; ASV à 1,50 € (24,5 points "
        "forfaitaires et 34,10 proportionnels au plus), taux plein à 65 ans, 5 % par année "
        "d'anticipation"
    ),
    "cavec": (
        "CAVEC, guide annuel retraite et prévoyance, janvier 2026 : point à 1,3850 €, "
        "points par classe de revenus 2025 ; taux plein à 65 ans, minoration de 25 % à "
        "60 ans à 5 % à 64 ans, majoration de 1,25 % par trimestre après 65 ans (25 % au plus)"
    ),
}

NOMS_REGIMES_POINTS = {
    "agirc_arrco": "Agirc-Arrco",
    "rci": "RCI",
    "cnavpl": "CNAVPL",
    "cipav": "CIPAV",
    "carmf": "CARMF (complémentaire)",
    "carmf_asv": "CARMF (ASV)",
    "carpimko": "CARPIMKO (complémentaire)",
    "carpimko_asv": "CARPIMKO (ASV)",
    "cavec": "CAVEC",
    "ircantec": "Ircantec",
    "rafp": "RAFP",
}

# --- Ircantec et RAFP : comptés quand le relevé de carrière porte leurs points ---
#
# IRCANTEC, la complémentaire des agents contractuels de la fonction publique (décret
# n° 70-1277 du 23 décembre 1970). Relu le 2026-10-21 sur service-public.gouv.fr, fiche F12390
# (vérifiée le 6 janvier 2026) : allocation = points x valeur du point, 0,56053 EUR au
# 1er janvier 2026 (0,55553 EUR en 2025) ; moins de 300 points : un capital unique ; trois
# enfants : 10 % des points, 15 % pour quatre, 20 % pour cinq, 25 % pour six, 30 % au-delà ;
# sans le taux plein du régime de base avant 67 ans, le coefficient le plus avantageux de
# l'âge et des trimestres manquants (annexe « Retraite à taux réduit », Ircantec : la même
# échelle que l'Agirc-Arrco, 0,99 pour un trimestre à 0,78 pour vingt) ; au-delà de la durée
# requise entre l'âge légal et 67 ans, 0,625 % des points par trimestre accompli, puis
# 0,75 % par trimestre entier écoulé après 67 ans.
IRCANTEC_POINTS_MIN_RENTE = 300
IRCANTEC_MAJORATION_ENFANTS_PCT = {3: 10.0, 4: 15.0, 5: 20.0, 6: 25.0, 7: 30.0}
IRCANTEC_MAJORATION_PCT_PAR_TRIMESTRE_AVANT_67 = 0.625
IRCANTEC_MAJORATION_PCT_PAR_TRIMESTRE_APRES_67 = 0.75
SOURCE_IRCANTEC = (
    "décret n° 70-1277 du 23 décembre 1970 ; service-public.gouv.fr, fiche F12390 (vérifiée le "
    "6 janvier 2026) : valeur du point 0,56053 € en 2026, capital unique sous 300 points, "
    "majoration de 10 % à 30 % pour trois enfants et plus, minoration avant le taux plein, "
    "0,625 % par trimestre au-delà de la durée requise avant 67 ans, 0,75 % après"
)
# RAFP, la retraite additionnelle de la fonction publique, sur les primes des fonctionnaires
# (loi n° 2003-775, art. 76 ; décret n° 2004-569 du 18 juin 2004). Valeur de service du point
# 0,05671 EUR au 1er janvier 2026 (0,05593 EUR en 2025) : délibération n° 5 du conseil
# d'administration de l'ERAFP du 16 décembre 2025 (NOR ECOY2533950X). Rente annuelle = points
# x valeur de service x coefficient de majoration de l'âge à la liquidation ; moins de 5 125
# points : un capital (service-public.gouv.fr, fiche F12387, vérifiée le 9 janvier 2026, qui
# imprime la table des coefficients ci-dessous). Ni décote ni majoration pour enfants.
RAFP_POINTS_MIN_RENTE = 5_125
RAFP_COEFFICIENT_MAJORATION = {
    62: 1.00, 63: 1.04, 64: 1.08, 65: 1.12, 66: 1.17, 67: 1.22, 68: 1.28, 69: 1.33,
    70: 1.40, 71: 1.47, 72: 1.54, 73: 1.62, 74: 1.71, 75: 1.80,
}
SOURCE_RAFP = (
    "loi n° 2003-775, art. 76, et décret n° 2004-569 ; délibération n° 5 du conseil "
    "d'administration de l'ERAFP du 16 décembre 2025 (valeur de service 0,05671 € en 2026) ; "
    "service-public.gouv.fr, fiche F12387 (coefficients de majoration selon l'âge, capital "
    "sous 5 125 points)"
)

# LA RAFP D'UNE CARRIÈRE DÉCLARÉE : les points s'acquièrent sur les primes déclarées. Relu le
# 2026-10-29 : décret n° 2004-569, art. 2 (assiette : primes et indemnités dans la limite de
# 20 % du traitement indiciaire brut de l'année,
# https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000039240968), art. 3 (taux global de
# 10 %, moitié agent, moitié employeur,
# https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000006453301), art. 5 (points =
# cotisations / valeur d'acquisition de l'année,
# https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000000803653) ; régime institué au 1er janvier
# 2005 (loi n° 2003-775, art. 76) ; valeur d'acquisition 1,4394 EUR en 2025, 1,45960 EUR en 2026
# (délibération n° 5 de l'ERAFP du 16 décembre 2025, NOR ECOY2533950X, https://www.rafp.fr, lue
# dans le PDF publié) ; service-public.gouv.fr, fiche F12387 (vérifiée le 9 janvier 2026).
# Réversion : 50 % de la rente (retraitesdeletat.gouv.fr, « La réversion, veuve, veuf et
# ex-conjoints »).
RAFP_ANNEE_DEBUT = 2005
RAFP_TAUX_COTISATION_PCT = 10.0
RAFP_PLAFOND_PRIMES_PCT_TRAITEMENT = 20.0
RAFP_REVERSION_PCT = 50.0
RAFP_VALEURS_ACQUISITION = ((date(2025, 1, 1), 1.4394), (date(2026, 1, 1), 1.45960))
SOURCE_RAFP_ACQUISITION = (
    "décret n° 2004-569, art. 2, 3 et 5 (cotisation de 10 % sur les primes, dans la limite de "
    "20 % du traitement indiciaire brut ; points = cotisations / valeur d'acquisition) ; "
    "délibération n° 5 du conseil d'administration de l'ERAFP du 16 décembre 2025 (valeur "
    "d'acquisition 1,4596 € en 2026)"
)

VALEURS_POINT.update({
    "ircantec": ((date(2025, 1, 1), 0.55553), (date(2026, 1, 1), 0.56053)),
    "rafp": ((date(2025, 1, 1), 0.05593), (date(2026, 1, 1), 0.05671)),
})
SOURCE_VALEURS_POINT.update({"ircantec": SOURCE_IRCANTEC, "rafp": SOURCE_RAFP})

VALEURS_POINT.update({
    "cipav": ((date(2026, 1, 1), 2.89),),
    "carmf": ((date(2026, 1, 1), 77.14),),
    "carmf_asv": ((date(2026, 1, 1), 11.82),),
    "carpimko": ((date(2026, 1, 1), 21.48),),
    "carpimko_asv": ((date(2026, 1, 1), 1.50),),
    "cavec": ((date(2026, 1, 1), 1.3850),),
})
SOURCE_VALEURS_POINT.update({
    "cipav": SOURCE_SECTIONS["cipav"],
    "carmf": SOURCE_SECTIONS["carmf"],
    "carmf_asv": SOURCE_SECTIONS["carmf"],
    "carpimko": SOURCE_SECTIONS["carpimko"],
    "carpimko_asv": SOURCE_SECTIONS["carpimko"],
    "cavec": SOURCE_SECTIONS["cavec"],
})

# Les quatre complémentaires majorent de 10 % la pension d'un assuré qui a eu ou élevé
# trois enfants (sources ci-dessus), sur tous les points.
for _regime in ("cipav", "carmf", "carmf_asv", "carpimko", "carpimko_asv", "cavec"):
    MAJORATION_ENFANTS_POINTS[_regime] = MajorationEnfantsPoints(
        pct=10.0, enfants_min=3, plafond_annuel=None, sur_points_projetes_seulement=False,
        source=SOURCE_SECTIONS[_regime.removesuffix("_asv")],
    )

CIPAV_TAUX_T1_PCT = 9.0
CIPAV_TAUX_T2_PCT = 22.0
CIPAV_PLAFOND_T2_EN_PASS = 3
CIPAV_PRIX_ACHAT = {2026: 47.40}

CARMF_REVENU_PAR_POINT = {2026: 14_601.0}
CARMF_POINTS_MAX = 11.52
CARMF_ASV_POINTS_FORFAITAIRES = 27.0
CARMF_AGE_REFERENCE = (62, 0)
CARMF_MAJORATION_PCT_JUSQU_A_65 = 1.25
CARMF_MAJORATION_PCT_DE_65_A_70 = 0.75

CARPIMKO_POINTS_FORFAITAIRES = 8.0
CARPIMKO_ASV_POINTS_FORFAITAIRES = 24.5
CARPIMKO_DECOTE_SURCOTE_PCT = 1.25
CARPIMKO_TRIMESTRES_MAX = 20
CARPIMKO_ASV_AGE_TAUX_PLEIN = 65
CARPIMKO_ASV_DECOTE_PCT_PAR_AN = 5.0

# Classes de la CAVEC 2026 : (plafond des revenus 2025, points). La dernière est ouverte.
CAVEC_CLASSES_2026: tuple[tuple[float | None, int], ...] = (
    (14_919, 54), (31_842, 209), (44_822, 334), (65_572, 498), (81_454, 757),
    (99_946, 1_098), (134_854, 1_216), (181_208, 1_541), (None, 1_841),
)
CAVEC_AGE_TAUX_PLEIN = 65
# Minoration par âge atteint (en années) avant 65 ans.
CAVEC_MINORATION_PCT = {60: 25.0, 61: 20.0, 62: 15.0, 63: 10.0, 64: 5.0}
CAVEC_MAJORATION_PCT_PAR_TRIMESTRE = 1.25
CAVEC_MAJORATION_MAX_PCT = 25.0

SECTIONS_LIBERALES = ("cipav", "carmf", "carpimko", "cavec")


# --- Projection sans relevé : la carrière déclarée ---
#
# Sans relevé de carrière, la carrière se RECONSTITUE de ce que la fiche déclare (début
# d'activité, statuts successifs, revenus de début et d'aujourd'hui, évolution, enfants), aux
# règles publiques ci-dessous.

# Un trimestre se valide par 150 heures de SMIC de salaire (200 heures avant 2014), quatre
# au plus par année civile (art. R351-9 CSS, décret n° 2014-349 du 19 mars 2014). Le SMIC
# horaire au 1er janvier est chargé depuis 2025 (`fiscalite.cotisations_ssi`) :
# avant, le seuil est celui de l'année du barème ramené à l'année par le plafond de la sécurité sociale
# (une approximation dite dans les hypothèses ; elle ne joue que sur une année entamée).
HEURES_SMIC_PAR_TRIMESTRE = {2014: 150}
HEURES_SMIC_PAR_TRIMESTRE_AVANT_2014 = 200
SMIC_HORAIRE_1ER_JANVIER = {2025: 11.88, 2026: 12.02, 2027: 12.51}
SOURCE_VALIDATION_TRIMESTRES = (
    "art. R351-9 du code de la sécurité sociale : un trimestre par 150 heures de SMIC de "
    "revenu (200 heures avant 2014), quatre au plus par année civile"
)

# LA MAJORATION DE DURÉE D'ASSURANCE POUR ENFANT (art. L351-4 CSS) : quatre trimestres
# au titre de la grossesse et de l'accouchement, quatre au titre de l'éducation, ceux-ci
# attribués à la mère faute d'option du couple. Comptée pour la mère seule (la civilité le
# dit), au régime général et aux régimes alignés.
MDA_RG_TRIMESTRES_PAR_ENFANT_MERE = 8
# Fonction publique : deux trimestres par enfant né à compter du 1er janvier 2004 pour la
# fonctionnaire qui a accouché après son recrutement (art. L12 bis du code des pensions
# civiles et militaires). La bonification d'un enfant né avant 2004 (art. L12 b) exige une
# interruption d'activité que la fiche ne dit pas : non comptée.
MDA_FP_TRIMESTRES_PAR_ENFANT_DEPUIS_2004 = 2
SOURCE_MDA = (
    "art. L351-4 du code de la sécurité sociale (huit trimestres par enfant à la mère, "
    "éducation comprise faute d'option) ; art. L12 bis du code des pensions civiles et "
    "militaires (deux trimestres par enfant né depuis 2004)"
)

# LA SURCOTE PARENTALE (loi n° 2023-270 du 14 avril 2023, art. L351-1-2 CSS) : l'assuré
# qui a au moins un trimestre de majoration pour enfant et la durée requise un an avant
# l'âge légal gagne 1,25 % par trimestre cotisé dans cette année, quatre au plus.
SURCOTE_PARENTALE_TRIMESTRES_MAX = 4

# --- Fonction publique (État, territoriale, hospitalière) --------------------------------
#
# Code des pensions civiles et militaires de retraite (CPCMR), applicable à la CNRACL par
# le décret n° 2003-1306 : pension = traitement indiciaire brut des six derniers mois x 75 %
# x trimestres de services (au plus la durée requise) / durée requise (art. L13 et L15),
# décote et surcote de 1,25 % par trimestre, vingt au plus (art. L14), majoration de 10 %
# pour trois enfants et 5 % par enfant au-delà (art. L18). Âge légal et durée requise : ceux
# du régime général (art. L161-17-2 CSS). Catégorie active : l'âge légal diminué de cinq
# ans (59 ans pour les générations nées à partir de 1973), décote annulée à 62 ans
# (retraitesdeletat.gouv.fr, « La limite d'âge » ; art. L24 CPCMR). Réversion : 50 % sans
# condition de ressources (art. L38). Primes : retraite additionnelle (RAFP), non comptée.
FP_TAUX_PLEIN_PCT = 75.0
FP_DECOTE_PCT_PAR_TRIMESTRE = 1.25
FP_SURCOTE_PCT_PAR_TRIMESTRE = 1.25
FP_DECOTE_TRIMESTRES_MAX = 20
FP_SURCOTE_TRIMESTRES_MAX = 20
FP_MAJORATION_TROIS_ENFANTS_PCT = 10.0
FP_MAJORATION_PAR_ENFANT_AU_DELA_PCT = 5.0
FP_AGE_ANNULATION_DECOTE = {"sedentaire": (67, 0), "active": (62, 0)}
FP_ANNEES_AVANCE_ACTIVE = 5
FP_REVERSION_PCT = 50.0
SOURCE_FONCTION_PUBLIQUE = (
    "Code des pensions civiles et militaires de retraite, art. L13 à L15 (traitement des six "
    "derniers mois x 75 % x services / durée requise), L14 (décote et surcote de 1,25 % par "
    "trimestre, vingt au plus), L18 (majoration pour enfants), L24 (catégorie active), L38 "
    "(réversion de 50 %) ; décret n° 2003-1306 (CNRACL)"
)

NOMS_REGIMES_DECLARES = {
    "regime_general": "Régime général (Assurance retraite)",
    "fonction_publique": "Fonction publique",
    "agirc_arrco": "Agirc-Arrco",
    "rci": "Retraite complémentaire des indépendants",
    "cnavpl": "Base des professions libérales (CNAVPL)",
    "cipav": "CIPAV",
    "carmf": "CARMF",
    "carpimko": "CARPIMKO",
    "cavec": "CAVEC",
}
