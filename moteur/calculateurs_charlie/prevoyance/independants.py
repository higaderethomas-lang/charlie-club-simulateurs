"""Les indépendants : artisans, commerçants et gérants majoritaires (Sécurité sociale des
indépendants, servie par l'Assurance maladie depuis 2020), professions libérales réglementées
(régime commun d'indemnités de la CNAVPL, puis la section de la profession).

Barèmes 2026 relus :
- artisans et commerçants : ameli.fr, « Arrêt maladie des artisans et commerçants », « Pension
  d'invalidité » (montants au 1er janvier 2026), « Capital décès des indépendants » (23 avril
  2026) ; service-public F23890 ;
- professions libérales : ameli.fr, « Arrêt maladie : profession libérale » (1er septembre
  2026) ; CNAVPL, guide 2026, partie 3 « Régimes invalidité-décès » (mars 2026) ; sites des
  caisses (carmf.fr, carpimko.com, cavec.fr, lacipav.fr).

La CNAVPL ne sert AUCUNE pension d'invalidité de base : l'invalidité et le décès d'un libéral
sont ceux de sa section. Une section non reconnue garde les seules indemnités communes.
Le gérant majoritaire de SARL relève des artisans et commerçants, celui d'une SELARL de la
section de sa profession (service-public F38152, F31233).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.prevoyance.obligatoire import (
    Capital,
    Droits,
    DroitsArret,
    DroitsDeces,
    DroitsInvalidite,
    RenteSurvivant,
    _eur,
    _eur2,
    _net,
)
from calculateurs_charlie.prevoyance.periodes import Tranche

SOURCE_SSI = (
    "Indépendants (artisans, commerçants) : art. L622-1, D622-7 et D622-8 du code de la "
    "sécurité sociale (indemnités) ; art. L632-1 et L632-3 et règlement du régime "
    "invalidité-décès des indépendants approuvé par l'arrêté du 1er avril 2026, art. 9, 13 et "
    "33 (invalidité, capital décès) ; ameli.fr ; service-public F23890"
)
SOURCE_CNAVPL_IJ = (
    "Indemnités journalières des professions libérales du 4e au 90e jour : art. L622-1, "
    "D622-1, D622-7, D622-8 et D622-12 du code de la sécurité sociale, décret n° 2021-755 "
    "(Légifrance, relu le 2026-10-08) ; ameli.fr (1er septembre 2026)"
)
SOURCE_SECTIONS = "CNAVPL, guide 2026, partie 3, « Régimes invalidité-décès » (mars 2026)"
SOURCE_CNBF = "CNBF, barème au 1er janvier 2026 (cnbf.fr) ; art. L622-1 et L651-1 du code de la sécurité sociale"
SOURCES_CAISSES = {
    "carmf": "carmf.fr (barème 2026)",
    "carpimko": "carpimko.com (barème 2026)",
    "cavec": "cavec.fr, « Quels sont mes droits en prévoyance » (11 mai 2026)",
    "cipav": "lacipav.fr (pension d'invalidité, capital décès, rentes ; valeur 2026)",
    "carpv": "CARPV, livret 2026 (11 février 2026)",
    "cavom": "CAVOM, paramètres du régime invalidité-décès au 1er janvier 2026",
    "cavp": "cavp.fr (prévoyance 2026)",
    "cprn": "cprn.fr (prévoyance 2026)",
    "carcdsf_dentiste": "carcdsf.fr (prévoyance des chirurgiens-dentistes 2026)",
    "carcdsf_sage_femme": "carcdsf.fr (prévoyance des sages-femmes 2026)",
    "cnbf": "CNBF, barème au 1er janvier 2026",
}
SOURCE_MADELIN = (
    "Art. 154 bis du code général des impôts ; BOI-BIC-CHG-40-50-40-20 : 3,75 % du bénéfice "
    "imposable plus 7 % du plafond de la sécurité sociale, dans la limite de 3 % de huit plafonds"
)

# --- Artisans, commerçants : barèmes 2026 --------------------------------------------------

IJ_SSI_CARENCE = 3
# 360 indemnités sur trois ans, servies après la carence : du 4e au 363e jour.
IJ_SSI_DUREE = 360
IJ_SSI_DERNIER_JOUR = IJ_SSI_CARENCE + IJ_SSI_DUREE
IJ_SSI_DIVISEUR = 730
# Aucune indemnité sous 10 % de la moyenne des plafonds des trois années précédentes (art.
# D622-8 CSS, commun aux artisans, commerçants et libéraux) : 4 582 EUR pour un arrêt qui
# commence en 2026 ; 4 717,60 EUR en 2027, 10 % de la moyenne de 46 368, 47 100 et 48 060.
IJ_SSI_SEUIL = {2026: 4_582.0, 2027: 4_717.60}

# UN SEUL RÉGIME D'INVALIDITÉ-DÉCÈS (lu sur Légifrance le 2026-10-08) : les régimes
# complémentaires des artisans et des commerçants ont été fondus dans le régime unique de
# l'art. L632-1 (loi n° 2017-1836, art. 15 ; règlement en vigueur au 1er janvier 2020,
# remplacé par celui de l'arrêté du 1er avril 2026, JO du 4 avril 2026) : aucun régime
# complémentaire obligatoire distinct ne reste à chiffrer.
# Invalidité (règlement de 2026, art. 9 et 13) : 30 % (incapacité partielle au métier) ou
# 50 % (invalidité totale et définitive) du revenu annuel moyen des dix meilleures années,
# planchers de 530,21 et 747,00 EUR par mois au 1er avril 2026, plafonds de 30 % et 50 % du
# plafond de la sécurité sociale ; revalorisées au 1er avril (art. 27, renvoi à L341-6).
INVALIDITE_SSI = {
    2026: dict(partielle_pct=30.0, totale_pct=50.0, min_partielle=530.21, min_totale=747.00,
               max_partielle=1_201.50, max_totale=2_002.50),
}
# 2027 : les montants d'avril 2026 courent jusqu'au 1er avril, et l'échéance le dira ensuite.
INVALIDITE_SSI[2027] = INVALIDITE_SSI[2026]
# Capital décès d'un cotisant (20 % du plafond), capital orphelin par enfant à charge de
# moins de 16 ans (20 ans s'il étudie) : 5 % du plafond (ameli.fr, 23 avril 2026).
CAPITAL_DECES_SSI_PCT_PASS = 20.0
CAPITAL_ORPHELIN_SSI_PCT_PASS = 5.0

# --- Professions libérales : régime commun d'indemnités (jours 4 à 90) ---
# Art. D622-7, D622-8 et D622-12 du code de la sécurité sociale (décret n° 2021-755) : 1/730 du
# revenu moyen des trois années civiles précédentes, dans la limite de trois plafonds ; du 4e jour
# (carence au seul premier arrêt d'une même affection de longue durée sur trois ans), 87 jours au
# plus ; nulle sous 10 % de la moyenne des plafonds de ces trois années (D622-8 : 4 582 EUR pour
# un arrêt de 2026, comme les artisans) ; un an d'affiliation au moins (D622-1). Les avocats
# (L651-1) en sont exclus.

IJ_CNAVPL_CARENCE = 3
IJ_CNAVPL_FIN = 90
IJ_CNAVPL_PLAFOND_PASS = 3


@dataclass(frozen=True)
class Bareme:
    """Les prestations d'une classe de cotisation (une section sans classe en a une)."""

    invalidite: float | None
    capital: float | None
    invalidite_partielle: float | None = None
    invalidite_par_enfant: float = 0.0
    invalidite_conjoint: float = 0.0
    capital_conjoint: float | None = None  # capital majoré quand il revient au conjoint
    capital_conjoint_enfants: float | None = None
    rente_conjoint: float | None = None
    rente_enfant: float | None = None


@dataclass(frozen=True)
class Section:
    cle: str
    nom: str
    classes: tuple[Bareme, ...]  # de la plus basse à la plus haute
    ij_jour: float | None = None  # par jour, à partir du 91e jour
    ij_variable: bool = False  # 1/730 du revenu (CARMF), bornée
    ij_par_enfant: float = 0.0
    ij_fin: int = 90
    ij_communes: bool = True  # les indemnités du régime commun, jours 4 à 90
    noms_classes: tuple[str, ...] = ()
    # Bornes hautes du revenu de l'année précédente qui fixent la classe (CAVEC) : la classe
    # lue est un minimum, l'adhérent peut opter pour la suivante.
    classe_selon_revenu: tuple[float, ...] | None = None
    rente_conjoint_age_fin: int | None = None
    rente_conjoint_pacs: bool = False
    invalidite_au_moins: bool = False
    capital_au_moins: bool = False
    rente_enfant_au_moins: bool = False
    # L'âge où la rente d'orphelin (ou d'éducation) cesse, et celui de l'enfant qui poursuit ses
    # études, au texte de chaque section.
    rente_enfant_age_fin: int | None = None
    rente_enfant_age_fin_etudes: int | None = None
    notes: tuple[str, ...] = ()


SECTIONS: dict[str, Section] = {
    # CARMF (guide CNAVPL 2026, p. 9 à 11 ; carmf.fr) : indemnités du 91e jour, 1/730 du
    # revenu de cotisation entre 1/730 et 3/730 du plafond, 36 mois au plus ; invalidité
    # totale de 23 662 EUR (revenu jusqu'au plafond) à 31 549 EUR (trois plafonds et plus),
    # 8 788,52 EUR par enfant à charge (montants de carmf.fr, le guide renvoie au conseil
    # d'administration) ; capital 71 500 EUR ; rente au conjoint de moins de 62 ans de
    # 8 557,20 à 17 114,40 EUR ; 10 078,48 EUR par orphelin jusqu'à 21 ans (25 s'il étudie).
    "carmf": Section(
        "carmf", "CARMF",
        (Bareme(23_662.0, 71_500.0, invalidite_par_enfant=8_788.52, rente_conjoint=8_557.20, rente_enfant=10_078.48),),
        ij_variable=True, ij_fin=1095, rente_conjoint_age_fin=62, invalidite_au_moins=True,
        rente_enfant_age_fin=21, rente_enfant_age_fin_etudes=25,
        notes=("Invalidité totale CARMF : de 23 662 € à 31 549 € par an selon le revenu, le "
               "minimum retenu sous trois plafonds de la sécurité sociale.",
               "Rente au conjoint CARMF : de 8 557,20 € à 17 114,40 € par an jusqu'à 62 ans, le "
               "minimum retenu."),
    ),
    # CARPIMKO (guide CNAVPL 2026, p. 18 à 20 ; carpimko.com) : 55,44 EUR par jour du 91e jour à
    # la fin de la troisième année, plus 8,06 EUR par enfant à charge ; invalidité totale 20 160
    # EUR par an ; capital 18 144 EUR, 36 288 EUR au conjoint, 54 432 EUR au conjoint avec
    # enfants à charge ; rente de survie 10 080 EUR (Pacs compris), rente d'éducation 7 560 EUR
    # par enfant (1 890 EUR par trimestre), jusqu'à 18 ans, 25 s'il poursuit ses études.
    "carpimko": Section(
        "carpimko", "CARPIMKO",
        (Bareme(20_160.0, 18_144.0, capital_conjoint=36_288.0, capital_conjoint_enfants=54_432.0,
                rente_conjoint=10_080.0, rente_enfant=7_560.0),),
        ij_jour=55.44, ij_par_enfant=8.06, ij_fin=1095, rente_conjoint_pacs=True,
        rente_enfant_age_fin=18, rente_enfant_age_fin_etudes=25,
    ),
    # CAVEC (cavec.fr, « Quels sont mes droits en prévoyance », 11 mai 2026 ; guide CNAVPL
    # 2026, p. 29 à 31) : 130 EUR par jour du 91e jour, 1 095 jours au plus ; classe fixée
    # par le revenu de l'année précédente (option pour la classe supérieure), point à
    # 1,3850 EUR : invalidité totale, capital, rente par enfant jusqu'à 25 ans (servie aussi
    # aux enfants mineurs d'un invalide) ; aucune rente au conjoint.
    "cavec": Section(
        "cavec", "CAVEC",
        (
            Bareme(12_465.0, 72_713.0, invalidite_par_enfant=4_155.0, rente_enfant=4_155.0),
            Bareme(16_620.0, 96_950.0, invalidite_par_enfant=5_540.0, rente_enfant=5_540.0),
            Bareme(33_240.0, 193_900.0, invalidite_par_enfant=11_080.0, rente_enfant=11_080.0),
            Bareme(49_860.0, 290_850.0, invalidite_par_enfant=16_620.0, rente_enfant=16_620.0),
        ),
        ij_jour=130.0, ij_fin=1095, noms_classes=("1", "2", "3", "4"),
        classe_selon_revenu=(14_919.0, 44_822.0, 81_454.0), rente_enfant_age_fin=25,
    ),
    # CARPV (livret 2026 de la caisse, 11 février 2026 ; guide CNAVPL 2026, p. 22 à 24) :
    # aucune indemnité après le 90e jour ; classe au choix (minimum, médium, maximum ; à défaut
    # d'option, maximum), point de rente à 53,50 EUR ; invalidité à partir du 366e jour (66 %
    # ou 100 %), 4 280 EUR par enfant par niveau de classe ; rente de survie au conjoint marié
    # ou pacsé jusqu'à 65 ans ; rente d'éducation jusqu'à 21 ans (25 s'il étudie).
    "carpv": Section(
        "carpv", "CARPV",
        (
            Bareme(13_375.0, 37_985.0, invalidite_partielle=8_560.0, invalidite_par_enfant=4_280.0,
                   rente_conjoint=4_815.0, rente_enfant=4_280.0),
            Bareme(26_750.0, 75_970.0, invalidite_partielle=17_120.0, invalidite_par_enfant=8_560.0,
                   rente_conjoint=9_630.0, rente_enfant=8_560.0),
            Bareme(40_125.0, 113_955.0, invalidite_partielle=25_680.0, invalidite_par_enfant=12_840.0,
                   rente_conjoint=14_445.0, rente_enfant=12_840.0),
        ),
        noms_classes=("minimum", "médium", "maximum"), rente_conjoint_age_fin=65,
        rente_conjoint_pacs=True, rente_enfant_age_fin=21, rente_enfant_age_fin_etudes=25,
        notes=("CARPV : aucune indemnité journalière de la caisse ; la rente d'invalidité "
               "court à partir du 366e jour.",),
    ),
    # CAVOM (paramètres RID au 1er janvier 2026, 9 janvier 2026 ; statuts ; guide CNAVPL
    # 2026, p. 6 à 8) : aucune indemnité ; classe au choix A à D (B à défaut d'option), point
    # à 3,3745 EUR : invalidité totale 2 450 points, capital 5 250, rente de survie et par
    # orphelin 1 575, multipliés par 1, 2, 4 ou 6. Capital C publié à 70 965 EUR (le calcul
    # donne 70 864,50 EUR : la caisse fait foi). Rente au conjoint marié (pas au partenaire de
    # Pacs) jusqu'à sa retraite complémentaire (62 ans retenus, un minimum) ; orphelins
    # jusqu'à 21 ans (25 s'ils étudient).
    "cavom": Section(
        "cavom", "CAVOM",
        (
            Bareme(8_268.0, 17_716.0, rente_conjoint=5_315.0, rente_enfant=5_315.0),
            Bareme(16_535.0, 35_432.0, rente_conjoint=10_630.0, rente_enfant=10_630.0),
            Bareme(33_070.0, 70_965.0, rente_conjoint=21_259.0, rente_enfant=21_259.0),
            Bareme(49_605.0, 106_297.0, rente_conjoint=31_889.0, rente_enfant=31_889.0),
        ),
        noms_classes=("A", "B", "C", "D"), rente_conjoint_age_fin=62,
        rente_enfant_age_fin=21, rente_enfant_age_fin_etudes=25,
        notes=("CAVOM : aucune indemnité journalière de la caisse ; rente au conjoint marié "
               "jusqu'à sa retraite complémentaire, 62 ans retenus.",),
    ),
    # CAVP (guide CNAVPL 2026, p. 16 et 17) : aucune indemnité ; invalidité totale 16 872 EUR
    # jusqu'à l'âge légal, plus 8 436 EUR au conjoint non divorcé et 16 872 EUR par enfant ;
    # capital 25 308 EUR ; allocation de survie 16 872 EUR au conjoint marié jusqu'à 60 ans ;
    # 16 872 EUR par orphelin jusqu'à 21 ans (25 s'il étudie).
    "cavp": Section(
        "cavp", "CAVP",
        (Bareme(16_872.0, 25_308.0, invalidite_par_enfant=16_872.0, invalidite_conjoint=8_436.0,
                rente_conjoint=16_872.0, rente_enfant=16_872.0),),
        rente_conjoint_age_fin=60, rente_enfant_age_fin=21, rente_enfant_age_fin_etudes=25,
        notes=("CAVP : aucune indemnité journalière de la caisse.",),
    ),
    # CPRN (guide CNAVPL 2026, p. 4 et 5 ; cprn.fr) : aucune indemnité ; invalidité permanente
    # et totale 26 400 EUR jusqu'à 62 ans ; capital 110 000 EUR ; rente d'éducation
    # 19 800 EUR jusqu'à 21 ans (26 s'il étudie) ; rentes de conjoint (temporaire jusqu'à 62
    # ans et viagère, Pacs compris) « calculées annuellement par le conseil d'administration »,
    # montant non publié : non comptées.
    "cprn": Section(
        "cprn", "CPRN",
        (Bareme(26_400.0, 110_000.0, rente_enfant=19_800.0),),
        rente_enfant_age_fin=21, rente_enfant_age_fin_etudes=26,
        notes=("CPRN : aucune indemnité journalière de la caisse ; les rentes au conjoint, "
               "fixées chaque année par le conseil d'administration, ne sont pas publiées : "
               "elles ne sont pas comptées.",),
    ),
    # CARCDSF, chirurgiens-dentistes (guide CNAVPL 2026, p. 12 et 13 ; carcdsf.fr) :
    # 113,22 EUR par jour du 91e jour, 36 mois ; incapacité totale 32 463,80 EUR plus
    # 9 501,60 EUR par enfant jusqu'à l'âge légal ; capital 19 605 EUR ; rente de survie
    # 20 859,72 EUR au conjoint marié depuis deux ans (sauf enfant ou décès imprévisible), de
    # moins de 65 ans, jusqu'à la liquidation de ses droits (62 ans retenus, un minimum) ;
    # 14 115,60 EUR par orphelin jusqu'à 18 ans (25 s'il étudie).
    "carcdsf_dentiste": Section(
        "carcdsf_dentiste", "CARCDSF",
        (Bareme(32_463.80, 19_605.0, invalidite_par_enfant=9_501.60, rente_conjoint=20_859.72,
                rente_enfant=14_115.60),),
        ij_jour=113.22, ij_fin=1095, rente_conjoint_age_fin=62,
        rente_enfant_age_fin=18, rente_enfant_age_fin_etudes=25,
    ),
    # CARCDSF, sages-femmes (guide CNAVPL 2026, p. 14 et 15) : 49,70 EUR par jour du 91e
    # jour, 36 mois ; incapacité totale 13 729 EUR ; capital 15 128 EUR (décès avant 67 ans) ;
    # ni rente de conjoint ni rente d'orphelin.
    "carcdsf_sage_femme": Section(
        "carcdsf_sage_femme", "CARCDSF",
        (Bareme(13_729.0, 15_128.0),),
        ij_jour=49.70, ij_fin=1095,
    ),
    # CNBF, avocats (barème CNBF au 1er janvier 2026, 19 janvier 2026 ; cnbf.fr) : hors du
    # régime commun des libéraux (art. L622-1 et L651-1 CSS) ; du 1er au 90e jour, la
    # prévoyance du barreau (LPA ou AON, contrat de l'ordre, pas un régime légal) ; du 91e
    # jour, 90 EUR par jour trois ans ; invalidité permanente 50 % de la retraite de base
    # forfaitaire entière (9 577 EUR) sous vingt ans d'activité ; capital 50 000 EUR ; pas de
    # rente au conjoint ; orphelin 4 789 EUR par an plus 25 % des points de retraite
    # complémentaire, jusqu'à 21 ans (25 s'il étudie).
    "cnbf": Section(
        "cnbf", "CNBF",
        (Bareme(9_577.0, 50_000.0, rente_enfant=4_789.0),),
        ij_jour=90.0, ij_fin=1095, ij_communes=False, rente_enfant_au_moins=True,
        rente_enfant_age_fin=21, rente_enfant_age_fin_etudes=25,
        notes=("Avocats : du 1er au 90e jour, les indemnités de la prévoyance du barreau "
               "(LPA ou AON) dépendent du contrat de l'ordre ; à saisir comme contrat en place.",
               "Invalidité CNBF : 50 % de la retraite de base forfaitaire entière sous vingt "
               "ans d'activité ; au-delà, 50 % de la retraite proportionnelle, non calculée.",
               "Rente d'orphelin CNBF : 4 789 € par an, plus 25 % des points de retraite "
               "complémentaire, non comptés."),
    ),
}

# --- CIPAV : des points de l'année, pas des classes ---
# lacipav.fr (« Pension d'invalidité », « Capital décès », « Rente au conjoint et aux enfants »)
# et guide CNAVPL 2026, p. 32 à 35 : aucune indemnité après le 90e jour ; les points prévoyance
# sont ceux de la cotisation de l'année précédant l'événement (0,5 % du revenu, plafonné à 88 911
# EUR) divisée par la valeur d'achat du point (0,013 EUR), 34 196 au plus ; valeur de service 3,01
# EUR ; invalidité totale points/3 plus 5 % du plafond ; capital points plus 15 % du plafond ;
# rente de survie (conjoint marié ou pacsé) et rente par orphelin (jusqu'à 21 ans, 25 s'il étudie)
# points/10 plus 1,5 % du plafond.
CIPAV_COTISATION_PCT = 0.5
CIPAV_PLAFOND_REVENU = 88_911.0
CIPAV_VALEUR_ACHAT = 0.013
CIPAV_VALEUR_SERVICE = 3.01
CIPAV_POINTS_MAX = 34_196


def points_cipav(revenu: float) -> float:
    return min(round(min(max(revenu, 0.0), CIPAV_PLAFOND_REVENU) * CIPAV_COTISATION_PCT / 100 / CIPAV_VALEUR_ACHAT, 1), CIPAV_POINTS_MAX)


def bareme_cipav(points: float, plafond: float) -> Bareme:
    v = CIPAV_VALEUR_SERVICE
    rente = round(points / 10 * v + 0.015 * plafond, 2)
    return Bareme(
        invalidite=round(points / 3 * v + 0.05 * plafond, 2),
        capital=round(points * v + 0.15 * plafond, 2),
        rente_conjoint=rente,
        rente_enfant=rente,
    )


def _pass(annee: int) -> float:
    v = P.pass_annuel(annee)
    if v is None:
        raise ValueError("plafond de la sécurité sociale non chargé")
    return v


def droits_ssi(*, annee, jour, revenu_brut_annuel, revenu_moyen_invalidite, enfants_a_charge,
               cause="maladie", **_) -> Droits:
    manques, hyp, notes = [], [], []
    if cause == "accident_travail":
        notes.append(
            "Un artisan ou un commerçant n'a pas de couverture propre des accidents du travail "
            "(sauf assurance volontaire) : les règles de la maladie s'appliquent."
        )
    elif cause == "affection_longue_duree":
        notes.append(
            "Affection de longue durée : carence retenue au seul premier arrêt sur trois ans ; "
            "360 indemnités au plus sur trois ans retenues."
        )
    plafond = _pass(annee)
    obligatoire: list[Tranche] = []
    if revenu_brut_annuel is not None and revenu_brut_annuel >= 0:
        seuil = IJ_SSI_SEUIL.get(annee)
        if seuil is not None and revenu_brut_annuel < seuil:
            notes.append(
                f"Revenu cotisé sous {_eur(seuil)} (10 % du plafond moyen des trois dernières "
                "années) : aucune indemnité journalière."
            )
        else:
            brute = round(min(revenu_brut_annuel, plafond) / IJ_SSI_DIVISEUR, 2)
            nette = round(_net(brute, jour), 2)
            obligatoire.append(Tranche(IJ_SSI_CARENCE + 1, IJ_SSI_DERNIER_JOUR, nette))
            notes.append(
                f"Indemnités journalières des indépendants : 1/730 du revenu annuel moyen des "
                f"trois dernières années (plafonné à {_eur(plafond)}), soit {_eur2(brute)} brut "
                f"par jour ({_eur2(nette)} net), du {IJ_SSI_CARENCE + 1}e au {IJ_SSI_DERNIER_JOUR}e jour."
            )
            hyp.append("Revenu cotisé des trois dernières années pris égal au revenu saisi.")
    else:
        manques.append("le revenu professionnel cotisé, qui fixe les indemnités journalières")

    inv = INVALIDITE_SSI.get(annee)
    invalidite = None
    base = revenu_moyen_invalidite if revenu_moyen_invalidite else revenu_brut_annuel
    if inv is not None and base:
        if not revenu_moyen_invalidite:
            hyp.append(
                "Pension d'invalidité estimée sur le revenu actuel, plafonné, pris pour le revenu "
                "moyen des dix meilleures années."
            )
        b = min(base, plafond)
        invalidite = DroitsInvalidite(
            totale_annuelle=round(min(max(b * inv["totale_pct"] / 100, inv["min_totale"] * 12), inv["max_totale"] * 12), 2),
            partielle_annuelle=round(min(max(b * inv["partielle_pct"] / 100, inv["min_partielle"] * 12), inv["max_partielle"] * 12), 2),
            notes=(
                "Invalidité des indépendants : 50 % du revenu moyen des dix meilleures années "
                "(invalidité totale), 30 % en invalidité partielle, dans les limites de 2026.",
            ),
        )
    elif inv is not None:
        manques.append("le revenu professionnel, qui fixe la pension d'invalidité")
        invalidite = DroitsInvalidite(None, None, ())

    enfants = max(int(enfants_a_charge or 0), 0)
    capitaux = [Capital("Capital décès des indépendants", round(plafond * CAPITAL_DECES_SSI_PCT_PASS / 100, 2))]
    if enfants:
        capitaux.append(
            Capital(
                f"Capital orphelin ({enfants} enfant{'s' if enfants > 1 else ''})",
                round(enfants * plafond * CAPITAL_ORPHELIN_SSI_PCT_PASS / 100, 2),
            )
        )
    from calculateurs_charlie.prevoyance.obligatoire import _rentes_regime_general

    return Droits(
        arret=DroitsArret(tuple(obligatoire), (), tuple(notes)),
        invalidite=invalidite,
        deces=DroitsDeces(
            tuple(capitaux),
            _rentes_regime_general(jour),
            ("Capital orphelin : enfants à charge de moins de 16 ans, de moins de 20 ans s'ils "
             "étudient ; les enfants à charge sont comptés.",) if enfants else (),
        ),
        manques=tuple(manques),
        hypotheses=tuple(hyp),
    )


def _classe(section: Section, classe_saisie, revenu) -> tuple[int, str]:
    """(index de la classe, comment elle est connue)."""
    n = len(section.classes)
    if n == 1:
        return 0, ""
    if isinstance(classe_saisie, int) and 1 <= classe_saisie <= n:
        return classe_saisie - 1, "saisie"
    if section.classe_selon_revenu is not None and revenu is not None and revenu >= 0:
        i = sum(1 for borne in section.classe_selon_revenu if revenu > borne)
        return i, "revenu"
    return 0, "basse"


def droits_liberal(*, caisse, annee, jour, revenu_brut_annuel, enfants_a_charge, cause="maladie",
                   classe_prevoyance=None, points_prevoyance=None, situation_couple=None, **_) -> Droits:
    manques, hyp, notes = [], [], []
    plafond = _pass(annee)
    cle = caisse or ""
    section = SECTIONS.get(cle)
    enfants = max(int(enfants_a_charge or 0), 0)
    lie = situation_couple in ("marie", "pacse")
    obligatoire: list[Tranche] = []
    revenu = revenu_brut_annuel
    communes = section.ij_communes if section is not None else True
    if revenu is not None and revenu > 0:
        seuil = IJ_SSI_SEUIL.get(annee)
        if communes and seuil is not None and revenu < seuil:
            notes.append(
                f"Revenu cotisé sous {_eur(seuil)} (10 % du plafond moyen des trois dernières "
                "années) : aucune indemnité journalière du régime commun (art. D622-8 du code "
                "de la sécurité sociale)."
            )
        elif communes:
            brute = round(min(revenu, IJ_CNAVPL_PLAFOND_PASS * plafond) / 730, 2)
            nette = round(_net(brute, jour), 2)
            obligatoire.append(Tranche(IJ_CNAVPL_CARENCE + 1, IJ_CNAVPL_FIN, nette))
            notes.append(
                f"Indemnités journalières des professions libérales : 1/730 du revenu annuel moyen "
                f"des trois dernières années (plafonné à trois plafonds de la sécurité sociale), soit "
                f"{_eur2(brute)} brut par jour ({_eur2(nette)} net), du 4e au 90e jour, après un an "
                "d'affiliation"
                + (" ; carence au seul premier arrêt d'une même affection de longue durée sur trois ans." if cause == "affection_longue_duree" else ".")
            )
            hyp.append("Revenu cotisé des trois dernières années pris égal au revenu saisi.")
        if section is not None and section.ij_variable:
            ij91 = min(max(revenu, plafond), 3 * plafond) / 730
            obligatoire.append(Tranche(91, section.ij_fin, round(_net(ij91, jour), 2)))
            notes.append(
                f"{section.nom} : du 91e jour, 1/730 du revenu de cotisation, soit {_eur2(round(ij91, 2))} "
                f"brut par jour, jusqu'au {section.ij_fin}e jour."
            )
    elif communes:
        manques.append("le revenu professionnel cotisé, qui fixe les indemnités journalières")
    if section is not None and section.ij_jour:
        ij91 = section.ij_jour + section.ij_par_enfant * enfants
        obligatoire.append(Tranche(91, section.ij_fin, round(_net(ij91, jour), 2)))
        notes.append(
            f"{section.nom} : {_eur2(section.ij_jour)} par jour du 91e jour"
            + (f", plus {_eur2(section.ij_par_enfant)} par enfant à charge" if section.ij_par_enfant else "")
            + f", jusqu'au {section.ij_fin}e jour."
        )

    invalidite = None
    capitaux: list[Capital] = []
    rentes: list[RenteSurvivant] = []
    notes_deces: list[str] = []
    if cle == "cipav":
        if points_prevoyance:
            points, d = float(points_prevoyance), "saisis"
        elif revenu is not None and revenu > 0:
            points, d = points_cipav(revenu), "revenu"
            hyp.append(
                f"CIPAV : {points:,.0f} points prévoyance, ceux de la cotisation de 0,5 % sur le "
                "revenu saisi, pris pour celui de l'année précédente.".replace(",", " ")
            )
        else:
            points, d = 0.0, "aucun"
        b = bareme_cipav(points, plafond)
        nom = "CIPAV"
        notes_deces.append(
            "CIPAV : chaque prestation ajoute la valeur des points prévoyance de l'année "
            "précédente (3,01 € le point) à un forfait"
            + (" ; les points ne sont pas connus, seuls les forfaits sont comptés." if d == "aucun" else ".")
        )
        notes.append("CIPAV : aucune indemnité journalière après le 90e jour.")
        au_moins = d == "aucun"
        section_like = Section("cipav", nom, (b,), rente_conjoint_pacs=True,
                               invalidite_au_moins=au_moins, capital_au_moins=au_moins,
                               rente_enfant_au_moins=au_moins,
                               rente_enfant_age_fin=21, rente_enfant_age_fin_etudes=25)
        if au_moins:
            manques.append("le revenu de l'année précédente ou les points prévoyance CIPAV")
    else:
        section_like = section
    if section_like is not None:
        sec = section_like
        i, comment = _classe(sec, classe_prevoyance, revenu)
        b = sec.classes[i]
        if sec.noms_classes:
            nom_classe = sec.noms_classes[i]
            if comment == "saisie":
                hyp.append(f"{sec.nom} : classe {nom_classe} (saisie).")
            elif comment == "revenu":
                hyp.append(
                    f"{sec.nom} : classe {nom_classe} au moins, celle du revenu saisi pris pour "
                    "celui de l'année précédente (l'adhérent peut opter pour la suivante)."
                )
            else:
                hyp.append(
                    f"{sec.nom} : la classe de cotisation n'est pas connue, la plus basse "
                    f"({nom_classe}) est retenue : les montants sont des minima."
                )
                manques.append(f"la classe de cotisation invalidité-décès {sec.nom}")
        au_moins = sec.invalidite_au_moins or comment == "basse"
        if b.invalidite is not None:
            inv = b.invalidite + b.invalidite_par_enfant * enfants + (b.invalidite_conjoint if lie else 0.0)
            if sec.cle == "carmf" and revenu is not None and revenu >= 3 * plafond:
                inv = 31_549.0 + b.invalidite_par_enfant * enfants
            invalidite = DroitsInvalidite(
                totale_annuelle=round(inv, 2),
                partielle_annuelle=b.invalidite_partielle,
                notes=((sec.notes[0],) if sec.cle == "carmf" else ())
                + ((f"Invalidité {sec.nom} : un minimum, la classe ou les points n'étant pas connus.",) if au_moins and sec.cle != "carmf" else ()),
            )
        capital, libelle = b.capital, f"Capital décès {sec.nom}"
        if b.capital_conjoint_enfants is not None and enfants and lie:
            capital, libelle = b.capital_conjoint_enfants, f"Capital décès {sec.nom} (conjoint et enfants à charge)"
        elif b.capital_conjoint is not None and lie:
            capital, libelle = b.capital_conjoint, f"Capital décès {sec.nom} (au conjoint)"
        if capital:
            capitaux.append(Capital(libelle + (", au moins" if (sec.capital_au_moins or comment == "basse") else ""), capital))
        if b.rente_conjoint:
            rentes.append(
                RenteSurvivant(
                    f"Rente au conjoint {sec.nom}" + (", au moins" if (sec.cle == "carmf" or au_moins) else ""),
                    b.rente_conjoint,
                    "conjoint",
                    marie_seulement=not sec.rente_conjoint_pacs,
                    age_fin=sec.rente_conjoint_age_fin,
                )
            )
        if b.rente_enfant:
            rentes.append(
                RenteSurvivant(
                    f"Rentes d'orphelin {sec.nom}" + (", au moins" if (sec.rente_enfant_au_moins or comment == "basse") else ""),
                    b.rente_enfant,
                    "enfants",
                    marie_seulement=False,
                    age_fin=sec.rente_enfant_age_fin,
                    age_fin_etudes=sec.rente_enfant_age_fin_etudes,
                )
            )
        notes_deces.extend(n for n in sec.notes if not n.startswith("Invalidité totale CARMF"))
    else:
        notes_deces.append(
            "Section de la profession non reconnue : invalidité et décès de la caisse non "
            "calculés (la CNAVPL ne sert aucune pension d'invalidité de base)."
        )
    if cause == "accident_travail":
        notes.append("Un libéral n'a pas de couverture propre des accidents du travail : les règles de la maladie s'appliquent.")
    return Droits(
        arret=DroitsArret(tuple(obligatoire), (), tuple(notes)),
        invalidite=invalidite,
        deces=DroitsDeces(tuple(capitaux), tuple(rentes), tuple(dict.fromkeys(notes_deces))),
        manques=tuple(manques),
        hypotheses=tuple(hyp),
    )


@dataclass(frozen=True)
class PlafondMadelin:
    plafond: float
    plafond_au_moins: bool
    plafond_maximum: float
    source: str


def madelin(benefice: float | None, annee: int) -> PlafondMadelin | None:
    """Le plafond de déduction des cotisations de prévoyance « Madelin » de l'année : 3,75 %
    du bénéfice imposable plus 7 % du plafond, dans la limite de 3 % de huit plafonds. Sans
    bénéfice, le plancher (7 % du plafond) est une borne basse vraie."""
    plafond = P.pass_annuel(annee)
    if plafond is None:
        return None
    maximum = round(0.03 * 8 * plafond, 2)
    plancher = round(0.07 * plafond, 2)
    if benefice is None or benefice < 0:
        return PlafondMadelin(plancher, True, maximum, SOURCE_MADELIN)
    return PlafondMadelin(round(min(0.0375 * benefice + plancher, maximum), 2), False, maximum, SOURCE_MADELIN)


def sources_independants(statut: str, caisse: str | None) -> tuple[str, ...]:
    if statut == "independant":
        return (SOURCE_SSI, P.SOURCE_PRELEVEMENTS_IJ, SOURCE_MADELIN)
    s = [SOURCE_CNAVPL_IJ if caisse != "cnbf" else SOURCE_CNBF, P.SOURCE_PRELEVEMENTS_IJ]
    if caisse in SECTIONS or caisse == "cipav":
        s.append(SOURCE_SECTIONS)
        if caisse in SOURCES_CAISSES:
            s.append(SOURCES_CAISSES[caisse])
    s.append(SOURCE_MADELIN)
    return tuple(s)
