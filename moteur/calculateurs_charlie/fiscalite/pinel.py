"""La réduction d'impôt Pinel (art. 199 novovicies du CGI), calculée depuis l'investissement.

La réduction de l'année entre au plafonnement des niches (`reductions_credits`) : au plafond
ordinaire de 10 000 EUR en métropole, au plafond majoré de 18 000 EUR outre-mer (XII de l'art. 199
novovicies, art. 200-0 A).

LES RÈGLES, relues le 2026-10-16 sur bofip.impots.gouv.fr :
- LA BASE (BOI-IR-RICI-360-30-10-20240822 § 100 et 180) : le prix de revient du logement (prix
  d'acquisition et frais afférents), retenu dans la double limite d'un plafond de 5 500 EUR par
  mètre carré de surface habitable et de 300 000 EUR par contribuable et par année
  d'investissement ;
- LES TAUX DE L'ENGAGEMENT INITIAL (même BOI) : investissements du 1er septembre 2014 au 31
  décembre 2022, 12 % (six ans) et 18 % (neuf ans) en métropole (§ 208), 23 % et 29 % outre-mer (§
  221) ; en 2023, 10,5 % et 15 % (§ 211), 21,5 % et 26 % outre-mer (§ 223) ; en 2024, 9 % et 12 %
  (§ 211), 20 % et 23 % outre-mer (§ 223). Le logement situé dans un quartier prioritaire de la
  politique de la ville, ou d'un niveau de qualité supérieur à la réglementation (« Pinel + »),
  garde en 2023 et 2024 les taux d'avant 2023 (§ 212, § 224) ;
- LA RÉPARTITION (§ 280) : un sixième ou un neuvième par an, la première année étant celle de
  l'achèvement du logement, ou de son acquisition si elle est postérieure ;
- LES PROROGATIONS (BOI-IR-RICI-360-60-20240822 § 40 à 60, les mêmes en métropole et outre-mer) :
  après six ans, deux périodes triennales à 6 % puis 3 % (avant 2023 et Pinel +), 4,5 % puis 2,5 %
  (2023), 3 % puis 2 % (2024) ; après neuf ans, une seule à 3 % (avant 2023 et Pinel +), 2,5 %
  (2023), 2 % (2024) ; chaque complément s'impute par tiers sur trois ans.
- Le dispositif est fermé aux investissements réalisés après le 31 décembre 2024 ; un
  investissement Duflot (avant le 1er septembre 2014) n'est pas calculé ici. Hors de ces bornes,
  None : le montant se saisit.

LE PLAFOND DE 300 000 EUR est annuel et par contribuable : deux logements acquis la même année le
partagent. `calculer_pinel` le reçoit déjà consommé par les autres (`plafond_deja_utilise`),
l'appelant les additionne.

UNE SURFACE INCONNUE ne permet pas d'appliquer le plafond au mètre carré : la base est alors une
BORNE HAUTE, et le résultat le dit (`surface_verifiee`), il ne l'invente pas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.texte.formats_fr import arrondi_half_up

PLAFOND_INVESTISSEMENT = 300_000.0
PLAFOND_M2 = 5_500.0
DEBUT_PINEL = date(2014, 9, 1)
FIN_PINEL = date(2024, 12, 31)

# LE DENORMANDIE (même article : 5° du B du I de l'art. 199 novovicies). Logement ancien acquis
# du 1er janvier 2019 au 31 décembre 2027 (version de l'art. 42 V de la loi n° 2024-322 du 9
# avril 2024 ; la loi de finances pour 2026 ne proroge pas), avec des travaux facturés par une
# entreprise d'au moins 25 % du coût total de l'opération, travaux compris dans le prix de
# revient (BOI-IR-RICI-365-20-20200827 § 1 et § 10). Mêmes plafonds ; ses taux ne suivent pas la
# baisse du Pinel de 2023 et 2024 : 12 % et 18 %, 23 % et 29 % outre-mer, prorogations 6 % puis
# 3 %, ou 3 % (BOI-IR-RICI-365-30-20240328 § 140, 144, 270).
DEBUT_DENORMANDIE = date(2019, 1, 1)
# Prorogé d'un an par la loi n° 2026-1330 du 30/12/2026, art. 32.
FIN_DENORMANDIE = date(2028, 12, 31)
SEUIL_TRAVAUX_DENORMANDIE = 0.25
# Le code du dispositif -> outre-mer.
DISPOSITIFS_DENORMANDIE = {"denormandie": False, "denormandie_outre_mer": True}

# (initial 6 ans, initial 9 ans, prorogation 1 après 6 ans, prorogation 2 après 6 ans,
# prorogation unique après 9 ans), en %.
_TAUX_AVANT_2023 = {"metropole": (12.0, 18.0), "outre_mer": (23.0, 29.0)}
_PROROGATIONS_AVANT_2023 = (6.0, 3.0, 3.0)
_TAUX_2023 = {"metropole": (10.5, 15.0), "outre_mer": (21.5, 26.0)}
_PROROGATIONS_2023 = (4.5, 2.5, 2.5)
_TAUX_2024 = {"metropole": (9.0, 12.0), "outre_mer": (20.0, 23.0)}
_PROROGATIONS_2024 = (3.0, 2.0, 2.0)


@dataclass(frozen=True)
class ResultatPinel:
    outre_mer: bool
    prix_de_revient: float
    base: float
    # La limite qui a joué : « m2 », « 300 000 », ou None.
    limite: str | None
    surface_verifiee: bool
    engagement_initial_ans: int
    prorogations: int
    taux_initial_pct: float
    taux_total_pct: float
    reduction_totale: float
    annee_debut: int
    annee_fin: int
    # (année, réduction de l'année), de la première à la dernière.
    echeancier: tuple[tuple[int, float], ...]
    # La réduction imputable au titre de l'année demandée (zéro hors de la période).
    reduction_annee: float
    annee: int


def _taux(
    invest: date, outre_mer: bool, pinel_plus: bool, denormandie: bool = False
) -> tuple[tuple[float, float], tuple[float, float, float]]:
    zone = "outre_mer" if outre_mer else "metropole"
    if invest.year <= 2022 or pinel_plus or denormandie:
        return _TAUX_AVANT_2023[zone], _PROROGATIONS_AVANT_2023
    if invest.year == 2023:
        return _TAUX_2023[zone], _PROROGATIONS_2023
    return _TAUX_2024[zone], _PROROGATIONS_2024


def _e(x: float) -> float:
    return float(arrondi_half_up(x, 0))


def calculer_pinel(
    *,
    date_investissement: date | None,
    prix_de_revient: float | None,
    annee: int,
    outre_mer: bool = False,
    engagement_initial_ans: int | None = 6,
    prorogations: int = 0,
    surface_habitable: float | None = None,
    date_achevement: date | None = None,
    pinel_plus: bool = False,
    plafond_deja_utilise: float = 0.0,
    denormandie: bool = False,
) -> ResultatPinel | None:
    """La réduction Pinel (ou Denormandie) d'un logement, son échéancier et la part de
    l'année `annee`. Denormandie : `prix_de_revient` comprend les travaux ; leur seuil de
    25 % se juge chez l'appelant, qui connaît leur montant.

    None : investissement hors des bornes du dispositif, prix inconnu, engagement autre que
    six ou neuf ans, prorogations impossibles (deux au plus après six ans, une après neuf)."""
    if date_investissement is None or prix_de_revient is None or prix_de_revient <= 0:
        return None
    ouvert, ferme = (DEBUT_DENORMANDIE, FIN_DENORMANDIE) if denormandie else (DEBUT_PINEL, FIN_PINEL)
    if not ouvert <= date_investissement <= ferme:
        return None
    if engagement_initial_ans not in (6, 9):
        return None
    if prorogations < 0 or prorogations > (2 if engagement_initial_ans == 6 else 1):
        return None
    (t6, t9), (p1, p2, p9) = _taux(date_investissement, outre_mer, pinel_plus, denormandie)
    taux_initial = t6 if engagement_initial_ans == 6 else t9

    base = float(prix_de_revient)
    limite = None
    surface_ok = surface_habitable is not None and surface_habitable > 0
    if surface_ok and base > PLAFOND_M2 * float(surface_habitable):
        base, limite = PLAFOND_M2 * float(surface_habitable), "m2"
    reste = max(0.0, PLAFOND_INVESTISSEMENT - max(0.0, plafond_deja_utilise))
    if base > reste:
        base, limite = reste, "300 000"

    debut = date_investissement.year
    if date_achevement is not None and date_achevement.year > debut:
        debut = date_achevement.year
    periodes: list[tuple[int, float]] = [(engagement_initial_ans, taux_initial)]
    if engagement_initial_ans == 6:
        periodes += [(3, p1), (3, p2)][:prorogations]
    elif prorogations:
        periodes.append((3, p9))
    echeancier: list[tuple[int, float]] = []
    annee_courante = debut
    for duree, taux in periodes:
        par_an = _e(base * taux / 100.0 / duree)
        for _ in range(duree):
            echeancier.append((annee_courante, par_an))
            annee_courante += 1
    total_pct = sum(t for _, t in periodes)
    return ResultatPinel(
        outre_mer=outre_mer,
        prix_de_revient=float(prix_de_revient),
        base=_e(base),
        limite=limite,
        surface_verifiee=surface_ok,
        engagement_initial_ans=engagement_initial_ans,
        prorogations=prorogations,
        taux_initial_pct=taux_initial,
        taux_total_pct=total_pct,
        reduction_totale=float(sum(m for _, m in echeancier)),
        annee_debut=debut,
        annee_fin=annee_courante - 1,
        echeancier=tuple(echeancier),
        reduction_annee=next((m for a, m in echeancier if a == annee), 0.0),
        annee=annee,
    )
