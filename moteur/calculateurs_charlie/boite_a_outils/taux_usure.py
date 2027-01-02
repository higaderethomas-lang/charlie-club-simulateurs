"""Le seuil de l'usure : le TAEG d'un crédit simulé contre le plafond de sa catégorie.

LA RÈGLE. Un prêt dont le taux annuel effectif global dépasse, au moment où il est consenti, de
plus d'un tiers le taux effectif moyen pratiqué au trimestre précédent par les établissements de
crédit pour les opérations de même nature est usuraire (code de la consommation, art. L314-6). Les
catégories sont fixées par l'arrêté du 24 août 2006 ; les taux moyens et les seuils sont publiés
chaque trimestre au Journal officiel par un « Avis relatif à l'application des articles L. 314-6
du code de la consommation et L. 313-5-1 du code monétaire et financier ». Le seuil s'applique au
TAEG, assurance emprunteur, frais de dossier, de garantie et de courtage compris.

Le contrôle rend un constat et une phrase, sans bloquer le calcul. Au-dessus du seuil, la banque
ne peut pas consentir le prêt à ce coût.

UN TRIMESTRE ABSENT NE S'EXTRAPOLE PAS. Les seuils sont chargés trimestre par trimestre, chacun
avec son avis (date, NOR, numéro du JORF). Une date d'offre hors de la table ne reçoit pas le
seuil d'un autre trimestre : le contrôle dit que le seuil n'est pas chargé et cite le dernier
connu, à titre de repère, sans conclure.

À SURVEILLER : l'arrêté du 7 août 2026 (NOR ECOT2621047A, JORF n° 0216 du 16 septembre
2026) modifie l'arrêté du 24 août 2006 à compter du 20 novembre 2026 (crédit à la consommation
porté de 75 000 à 100 000 EUR, location avec option d'achat). Les catégories du crédit immobilier
ne changent pas ; celles du crédit à la consommation gardent leurs trois tranches dans l'avis
applicable au 1er janvier 2027, qui ajoute la location avec option d'achat (non contrôlée ici).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.boite_a_outils.montants import pct_fr
from calculateurs_charlie.horloge import aujourd_hui

# Les catégories de l'arrêté du 24 août 2006 que les simulateurs rencontrent. Crédit immobilier
# aux consommateurs (1° de l'art. L313-1 du code de la consommation).
IMMO_FIXE_MOINS_10 = "immo_fixe_moins_10_ans"
IMMO_FIXE_10_20 = "immo_fixe_10_20_ans"
IMMO_FIXE_20_PLUS = "immo_fixe_20_ans_et_plus"
IMMO_VARIABLE = "immo_variable"
IMMO_RELAIS = "immo_relais"
# Crédit à la consommation (hors crédit immobilier), par montant.
CONSO_JUSQU_3000 = "conso_jusqu_3000"
CONSO_3000_6000 = "conso_3000_6000"
CONSO_PLUS_6000 = "conso_plus_6000"

LIBELLE_CATEGORIE = {
    IMMO_FIXE_MOINS_10: "prêt immobilier à taux fixe de moins de 10 ans",
    IMMO_FIXE_10_20: "prêt immobilier à taux fixe de 10 ans à moins de 20 ans",
    IMMO_FIXE_20_PLUS: "prêt immobilier à taux fixe de 20 ans et plus",
    IMMO_VARIABLE: "prêt immobilier à taux variable",
    IMMO_RELAIS: "prêt relais",
    CONSO_JUSQU_3000: "crédit à la consommation de 3 000 € au plus",
    CONSO_3000_6000: "crédit à la consommation de plus de 3 000 € à 6 000 €",
    CONSO_PLUS_6000: "crédit à la consommation de plus de 6 000 €",
}


@dataclass(frozen=True)
class AvisUsure:
    """Un avis trimestriel du JORF : sa référence et ses couples (taux moyen, seuil)."""

    annee: int
    trimestre: int  # 1 à 4 : le trimestre où les seuils s'appliquent
    en_vigueur_du: date
    reference: str  # « Avis du ..., NOR ..., JORF n° ... du ..., texte n° ... »
    # catégorie -> (taux effectif moyen pratiqué au trimestre précédent, seuil de l'usure), en %
    taux: dict[str, tuple[float, float]]


# LES AVIS, relus sur Légifrance le 2026-10-08, et au JO pour celui de janvier 2027 (chaque chiffre au texte de l'avis ; chaque
# seuil vérifié égal au taux moyen majoré d'un tiers, arrondi à deux décimales).
AVIS: tuple[AvisUsure, ...] = (
    AvisUsure(
        annee=2026,
        trimestre=1,
        en_vigueur_du=date(2026, 1, 1),
        reference=(
            "Avis du 22 décembre 2025, NOR ECOT2536351V, JORF n° 0301 du 24 décembre 2025 "
            "(JORFTEXT000053160376)"
        ),
        taux={
            IMMO_FIXE_MOINS_10: (3.09, 4.12),
            IMMO_FIXE_10_20: (3.44, 4.59),
            IMMO_FIXE_20_PLUS: (3.85, 5.13),
            IMMO_VARIABLE: (3.74, 4.99),
            IMMO_RELAIS: (4.61, 6.15),
            CONSO_JUSQU_3000: (17.67, 23.56),
            CONSO_3000_6000: (11.90, 15.87),
            CONSO_PLUS_6000: (6.50, 8.67),
        },
    ),
    AvisUsure(
        annee=2026,
        trimestre=2,
        en_vigueur_du=date(2026, 4, 1),
        reference=(
            "Avis du 26 mars 2026, NOR ECOT2608249V, JORF n° 0074 du 27 mars 2026 "
            "(JORFTEXT000053724000)"
        ),
        taux={
            IMMO_FIXE_MOINS_10: (3.00, 4.00),
            IMMO_FIXE_10_20: (3.36, 4.48),
            IMMO_FIXE_20_PLUS: (3.89, 5.19),
            IMMO_VARIABLE: (3.75, 5.00),
            IMMO_RELAIS: (4.65, 6.20),
            CONSO_JUSQU_3000: (17.64, 23.52),
            CONSO_3000_6000: (11.80, 15.73),
            CONSO_PLUS_6000: (6.46, 8.61),
        },
    ),
    AvisUsure(
        annee=2026,
        trimestre=3,
        en_vigueur_du=date(2026, 7, 1),
        reference=(
            "Avis du 26 juin 2026, NOR ECOT2616998V, JORF n° 0150 du 28 juin 2026 "
            "(JORFTEXT000054323743)"
        ),
        taux={
            IMMO_FIXE_MOINS_10: (3.05, 4.07),
            IMMO_FIXE_10_20: (3.43, 4.57),
            IMMO_FIXE_20_PLUS: (3.97, 5.29),
            IMMO_VARIABLE: (3.96, 5.28),
            IMMO_RELAIS: (4.79, 6.39),
            CONSO_JUSQU_3000: (17.65, 23.53),
            CONSO_3000_6000: (11.75, 15.67),
            CONSO_PLUS_6000: (6.42, 8.56),
        },
    ),
    AvisUsure(
        annee=2026,
        trimestre=4,
        en_vigueur_du=date(2026, 10, 1),
        reference=(
            "Avis du 25 septembre 2026, NOR ECOT2625422V, JORF n° 0225 du 26 septembre 2026, "
            "texte n° 79 (JORFTEXT000054903528)"
        ),
        taux={
            IMMO_FIXE_MOINS_10: (3.07, 4.09),
            IMMO_FIXE_10_20: (3.51, 4.68),
            IMMO_FIXE_20_PLUS: (4.05, 5.40),
            IMMO_VARIABLE: (4.14, 5.52),
            IMMO_RELAIS: (4.87, 6.49),
            CONSO_JUSQU_3000: (17.70, 23.60),
            CONSO_3000_6000: (11.82, 15.76),
            CONSO_PLUS_6000: (6.42, 8.56),
        },
    ),
    AvisUsure(
        annee=2027,
        trimestre=1,
        en_vigueur_du=date(2027, 1, 1),
        reference=(
            "Avis publié le 27 décembre 2026, NOR ECOT2634214V, JORF n° 0302 du 27 décembre 2026, "
            "texte n° 85 (JORFTEXT000055348761)"
        ),
        taux={
            IMMO_FIXE_MOINS_10: (3.10, 4.13),
            IMMO_FIXE_10_20: (3.55, 4.73),
            IMMO_FIXE_20_PLUS: (4.15, 5.53),
            IMMO_VARIABLE: (4.32, 5.76),
            IMMO_RELAIS: (4.98, 6.64),
            CONSO_JUSQU_3000: (17.88, 23.84),
            CONSO_3000_6000: (11.80, 15.73),
            CONSO_PLUS_6000: (6.47, 8.63),
        },
    ),
)


@dataclass(frozen=True)
class SeuilUsure:
    categorie: str
    libelle: str
    annee: int
    trimestre: int
    taux_effectif_moyen_pct: float
    seuil_pct: float
    reference: str

    @property
    def periode(self) -> str:
        rang = "1er" if self.trimestre == 1 else f"{self.trimestre}e"
        return f"{rang} trimestre {self.annee}"


@dataclass(frozen=True)
class ControleUsure:
    taeg_pct: float
    categorie: str
    # Le seuil du trimestre de l'offre ; None quand ce trimestre n'est pas chargé.
    seuil: SeuilUsure | None
    # Le dernier seuil connu de la catégorie, cité quand celui du trimestre manque.
    dernier_connu: SeuilUsure | None
    depasse: bool | None  # None : pas de seuil chargé pour le trimestre
    message: str


def trimestre_de(jour: date) -> tuple[int, int]:
    return jour.year, (jour.month - 1) // 3 + 1


def categorie_immobilier(duree_mois: int, *, taux_variable: bool = False, relais: bool = False) -> str:
    """La catégorie d'un crédit immobilier aux particuliers (arrêté du 24 août 2006)."""
    if relais:
        return IMMO_RELAIS
    if taux_variable:
        return IMMO_VARIABLE
    if duree_mois < 120:
        return IMMO_FIXE_MOINS_10
    if duree_mois < 240:
        return IMMO_FIXE_10_20
    return IMMO_FIXE_20_PLUS


def _seuil(avis: AvisUsure, categorie: str) -> SeuilUsure | None:
    couple = avis.taux.get(categorie)
    if couple is None:
        return None
    return SeuilUsure(
        categorie=categorie,
        libelle=LIBELLE_CATEGORIE[categorie],
        annee=avis.annee,
        trimestre=avis.trimestre,
        taux_effectif_moyen_pct=couple[0],
        seuil_pct=couple[1],
        reference=avis.reference,
    )


def seuil_usure(categorie: str, jour: date) -> SeuilUsure | None:
    """Le seuil applicable à une offre émise ce jour-là, ou None si son trimestre manque."""
    annee, trimestre = trimestre_de(jour)
    for avis in AVIS:
        if (avis.annee, avis.trimestre) == (annee, trimestre):
            return _seuil(avis, categorie)
    return None


def dernier_seuil_connu(categorie: str) -> SeuilUsure | None:
    for avis in sorted(AVIS, key=lambda a: (a.annee, a.trimestre), reverse=True):
        s = _seuil(avis, categorie)
        if s is not None:
            return s
    return None


def controler_taeg(taeg_pct: float | None, categorie: str, jour: date | None = None) -> ControleUsure | None:
    """Le TAEG contre le seuil de l'usure de sa catégorie au trimestre de l'offre.

    None si le TAEG manque ou si la catégorie est inconnue : on ne contrôle pas ce qu'on ne
    connaît pas."""
    if taeg_pct is None or categorie not in LIBELLE_CATEGORIE:
        return None
    jour = jour or aujourd_hui()
    seuil = seuil_usure(categorie, jour)
    dernier = dernier_seuil_connu(categorie)
    libelle = LIBELLE_CATEGORIE[categorie]
    if seuil is None:
        repere = (
            f" ; dernier seuil publié : {pct_fr(dernier.seuil_pct)} au {dernier.periode}"
            if dernier is not None
            else ""
        )
        return ControleUsure(
            taeg_pct=taeg_pct,
            categorie=categorie,
            seuil=None,
            dernier_connu=dernier,
            depasse=None,
            message=(
                f"Seuil de l'usure du trimestre de l'offre non chargé pour un {libelle}"
                f"{repere}. À vérifier au Journal officiel."
            ),
        )
    depasse = taeg_pct > seuil.seuil_pct
    if depasse:
        message = (
            f"Le TAEG de {pct_fr(taeg_pct)} dépasse le seuil de l'usure d'un {libelle} "
            f"({pct_fr(seuil.seuil_pct)} au {seuil.periode}) : la banque ne peut pas consentir "
            "le prêt à ce coût. À revoir : taux, assurance ou frais."
        )
    else:
        message = (
            f"Le TAEG de {pct_fr(taeg_pct)} reste sous le seuil de l'usure d'un {libelle} "
            f"({pct_fr(seuil.seuil_pct)} au {seuil.periode})."
        )
    return ControleUsure(
        taeg_pct=taeg_pct,
        categorie=categorie,
        seuil=seuil,
        dernier_connu=dernier,
        depasse=depasse,
        message=message,
    )


def hypothese_usure(controle: ControleUsure) -> str:
    """La source du seuil, pour les hypothèses de la note."""
    s = controle.seuil or controle.dernier_connu
    base = (
        "Seuil de l'usure (code de la consommation, art. L314-6) : taux effectif moyen du "
        "trimestre précédent majoré d'un tiers, comparé au TAEG assurance et frais compris"
    )
    if s is None:
        return base + "."
    return base + f" ; {s.reference}."
