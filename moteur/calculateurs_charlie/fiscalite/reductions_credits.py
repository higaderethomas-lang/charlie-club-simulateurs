"""Réductions et crédits d'impôt courants, et le plafonnement global des niches.

`impot_revenu` impute des réductions et des crédits DÉCLARÉS en un total : ici, le montant de
chacune se calcule, et le plafonnement global (art. 200-0 A) se contrôle.

LA QUALIFICATION EST DÉCLARÉE. L'utilisateur range la dépense sur la bonne ligne (un don à un
organisme d'aide aux personnes en difficulté, une souscription de FCPI au taux majoré) ; le module
applique le taux et les plafonds de cette ligne. Les réductions dont le calcul dépend de
l'historique d'un investissement (Pinel, Denormandie, Girardin, logement social outre-mer) se
déclarent par leur MONTANT DE L'ANNÉE, celui de l'attestation ou de la déclaration 2042 IOM : le
module les classe au bon plafond et les impute.

L'ORDRE, vérifié au simulateur officiel :
1. les réductions s'imputent sur l'impôt après décote, jamais sur le prélèvement forfaitaire de
12,8 % ; ce qui dépasse l'impôt est perdu pour l'année (sauf report propre au dispositif) ; les
réductions reportables (outre-mer) s'imputent en dernier ;
2. le plafonnement global porte sur l'avantage OBTENU : les réductions IMPUTÉES et les crédits
d'impôt du plafond. L'excédent est ajouté à l'impôt ;
3. les crédits d'impôt s'imputent ensuite, et l'excédent est restitué.

LES DEUX PLAFONDS (art. 200-0 A, 1, version en vigueur depuis le 2026-02-21, LEGIARTI000053543258,
relue le 2026-10-08 ; BOFiP BOI-IR-LIQ-20-20-10-10-20260827) :
- les avantages ordinaires ne réduisent pas l'impôt de plus de 10 000 EUR ;
- avec les réductions outre-mer (art. 199 undecies A, B, C), le Pinel outre-mer (XII de l'art. 199
  novovicies) et les Sofica (art. 199 unvicies), le total ne dépasse pas 18 000 EUR. La réduction
  Girardin industriel (199 undecies B) y est retenue pour 44 % de son montant (34 % quand la
  rétrocession à l'exploitant est de 66 %), celle du logement social (199 undecies C) pour 30 %,
  celle de l'art. 199 undecies A en totalité. Vérifié au simulateur : 50 000 EUR de Girardin à 56
  % de rétrocession donnent 4 000 EUR d'excédent (22 000 - 18 000) ; 70 000 EUR de logement
  social, 3 000 EUR.

Hors plafonnement (200-0 A, 2, b) : dons (art. 200), scolarité (199 quater F), hébergement en
établissement pour personnes dépendantes (199 quindecies), entre autres.

LE PLAFOND PROPRE DES RÉDUCTIONS OUTRE-MER (art. 199 undecies D, version en vigueur depuis le
2014-07-01, LEGIARTI000028418161, relue le 2026-10-08 ; BOFiP BOI-IR-RICI-80-20-20-20150708 ;
brochure pratique de l'impôt sur le revenu 2026, impots.gouv.fr, pp. 316-317). Il s'applique AVANT
le plafonnement global, sur la part de chaque réduction outre-mer qui s'impute sur l'impôt de
l'année (le report des art. 199 undecies B et C se constate d'abord, BOFiP § 50) : a) logement
social (199 undecies C) : 40 000 EUR, la réduction retenue pour 30 % ; b) logement (199 undecies
A) et Girardin industriel (199 undecies B, retenu pour 44 % ou
   34 %) : 30 600 EUR diminués de ce que le a) a retenu ; ou, sur option (case HQA de la
   déclaration 2042 IOM), 15 % et 11 % du revenu net global (revenus au quotient compris), les
   réductions retenues pour leur montant TOTAL ; le plafond en valeur absolue s'applique quand il
   est plus favorable. La part au-delà du plafond est DÉFINITIVEMENT PERDUE (BOFiP § 50 : « le
   plafonnement ne faisant pas naître de nouveau droit à report »). Vérifié au simulateur officiel
   le 2026-10-08 : 80 000 EUR de Girardin à 56 % s'imputent pour 69 545 EUR (30 600 / 44 %), 150
   000 EUR de logement social pour 133 333 EUR (40 000 / 30 %) ; avec l'option, à 985 445 EUR de
   revenu, 80 000 et 147 817 EUR (15 %) ; logement social et Girardin ensemble à 1 485 445 EUR,
   133 333 EUR sans l'option (le a) épuise les 30 600 EUR du b), 150 000 + 13 399 avec. Les
   investissements réalisés avant 2012 (plafonds de 40 000 et 36 000 EUR pour le A et le B,
   fractions de 2011 à 2014) ne se calculent pas ici : la réduction de l'année se déclare au
   montant de ses investissements récents.

UN MILLÉSIME ABSENT REND None, jamais une extrapolation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from calculateurs_charlie.texte.formats_fr import arrondi_half_up, euro

# Les classes de plafonnement d'une ligne.
HORS_PLAFOND = "hors_plafond"
PLAFOND_ORDINAIRE = "ordinaire"  # 10 000 EUR
PLAFOND_OUTRE_MER = "outre_mer"  # 18 000 EUR, avec sa fraction retenue


@dataclass(frozen=True)
class BaremeNiches:
    """Les taux et plafonds d'un millésime de revenus. Sources en commentaire de
    `BAREMES_NICHES`."""

    plafond_global: float
    plafond_global_outre_mer: float
    fraction_girardin: dict[str, float]  # rétrocession ("56", "66") -> fraction retenue
    fraction_logement_social: float
    dons_taux: float
    dons_limite_revenu: float
    dons_aide_taux: float
    dons_aide_plafond_avant: float
    dons_aide_plafond_releve: float
    scolarite: tuple[float, float, float]  # collège, lycée, supérieur
    ehpad_taux: float
    ehpad_plafond_par_personne: float
    fcpi_taux: float
    fcpi_taux_majore: float
    fip_om_corse_taux: float
    fonds_plafond_seul: float  # FCPI ; FIP outre-mer et Corse, chacun
    pme_taux: float
    esus_taux: float
    pme_plafond_seul: float
    sofica_plafond: float
    sofica_limite_revenu: float
    sofica_taux: tuple[str, ...]
    emploi_domicile_taux: float
    emploi_domicile_plafond: float
    emploi_domicile_majoration: float
    emploi_domicile_plafond_majore: float
    emploi_domicile_premiere_annee: float
    emploi_domicile_premiere_annee_majore: float
    emploi_domicile_invalidite: float
    garde_taux: float
    garde_plafond_par_enfant: float
    # Plafond propre outre-mer (199 undecies D) : a) logement social, b) logement et
    # Girardin ; sur option, fractions du revenu net global.
    om_plafond_logement_social: float
    om_plafond_logement_entreprise: float
    om_taux_logement_social: float
    om_taux_logement_entreprise: float


# Revenus 2025 (impôt 2026). Relus :
# - plafonnement global : art. 200-0 A CGI (LEGIARTI000053543258, en vigueur depuis le
#   2026-02-21) ; BOFiP BOI-IR-LIQ-20-20-10-10-20260827 ;
# - dons : art. 200 CGI (LEGIARTI000053543932) : 66 % dans la limite de 20 % du revenu
#   imposable ; 75 % pour les organismes d'aide aux personnes en difficulté, dans la
#   limite de 1 000 EUR jusqu'au 13/10/2025 et de 2 000 EUR (dons antérieurs compris) à
#   compter du 14/10/2025 (loi 2026-103 du 19/02/2026, art. 28, II) ;
# - scolarité (199 quater F), garde d'enfants (200 quater B), emploi à domicile (199
#   sexdecies), EHPAD (199 quindecies), Sofica (199 unvicies) : brochure pratique de
#   l'impôt sur le revenu 2026, impots.gouv.fr, pp. 246-247 et 2042 C ;
# - FCPI : 18 %, 25 % pour les versements du 28/09/2025 au 20/02/2026 dans des fonds
#   agréés entre le 1/01/2024 et le 31/12/2025 (décret 2025-973 du 1/10/2025 ; BOFiP
#   BOI-IR-RICI-100-20-20260827 § 40) ; FIP Corse et outre-mer : 30 % ; la réduction FIP
#   « métropole » est abrogée pour les souscriptions à compter du 16/02/2025 (loi
#   2025-127, art. 12 ; BOFiP BOI-IR-RICI-100-10-20260827) ;
# - IR-PME 18 %, ESUS et sociétés foncières solidaires 25 %, 50 000 / 100 000 EUR
#   (brochure pratique 2026, pp. 288-290) ;
# - tous les montants recoupés au simulateur officiel des revenus 2025 le 2026-10-08.
_NICHES_2025 = BaremeNiches(
    plafond_global=10_000.0,
    plafond_global_outre_mer=18_000.0,
    fraction_girardin={"56": 0.44, "66": 0.34},
    fraction_logement_social=0.30,
    dons_taux=0.66,
    dons_limite_revenu=0.20,
    dons_aide_taux=0.75,
    dons_aide_plafond_avant=1_000.0,
    dons_aide_plafond_releve=2_000.0,
    scolarite=(61.0, 153.0, 183.0),
    ehpad_taux=0.25,
    ehpad_plafond_par_personne=10_000.0,
    fcpi_taux=0.18,
    fcpi_taux_majore=0.25,
    fip_om_corse_taux=0.30,
    fonds_plafond_seul=12_000.0,
    pme_taux=0.18,
    esus_taux=0.25,
    pme_plafond_seul=50_000.0,
    sofica_plafond=18_000.0,
    sofica_limite_revenu=0.25,
    sofica_taux=("30", "36", "48"),
    emploi_domicile_taux=0.50,
    emploi_domicile_plafond=12_000.0,
    emploi_domicile_majoration=1_500.0,
    emploi_domicile_plafond_majore=15_000.0,
    emploi_domicile_premiere_annee=15_000.0,
    emploi_domicile_premiere_annee_majore=18_000.0,
    emploi_domicile_invalidite=20_000.0,
    garde_taux=0.50,
    garde_plafond_par_enfant=3_500.0,
    # Art. 199 undecies D, I, 1, a et b, et III (LEGIARTI000028418161, relu le
    # 2026-10-08) ; brochure pratique 2026 p. 316 : « Pour l'imposition des revenus
    # de 2025 [...] 30 600 € » et 40 000 € pour le logement social.
    om_plafond_logement_social=40_000.0,
    om_plafond_logement_entreprise=30_600.0,
    om_taux_logement_social=0.15,
    om_taux_logement_entreprise=0.11,
)
# Revenus 2026 (impôt 2027), relus le 2027-01-02 :
# - LA RÉDUCTION POUR FRAIS DE SCOLARITÉ EST SUPPRIMÉE (loi de finances pour 2027, n° 2026-1330 du
#   30/12/2026, art. 3 ; service-public F9, vérifiée le 01/01/2027) ;
# - dons à 75 % : 2 000 EUR sur toute l'année (F426) ;
# - plafonnement global (F31179), emploi à domicile (F12), garde d'enfants (F8), hébergement en
#   établissement (F17) : mêmes montants, fiches vérifiées le 01/01/2027 ;
# - FCPI, FIP, PME, ESUS et Sofica : taux du code et du BOFiP relus en octobre 2026 ; la loi de
#   finances pour 2027 ne les change pas pour les versements de 2026 (ses art. 12 et 38 touchent
#   le plafond des levées de fonds et la durée de la Sofica). ESUS : 25 % confirmés jusqu'au
#   31/12/2027, sauf du 1er au 21 octobre 2026 (loi n° 2026-103, art. 26 ; décret n° 2026-968 du
#   20/10/2026). Le même décret fait entrer en vigueur, pour les versements à compter du 22/10/2026,
#   des changements de l'article 22 de cette loi sur les FIP et certains FCPI, pas encore relus :
#   une remarque le dit.
BAREMES_NICHES: dict[int, BaremeNiches] = {
    2025: _NICHES_2025,
    2026: replace(_NICHES_2025, scolarite=(0.0, 0.0, 0.0), dons_aide_plafond_avant=2_000.0),
}


def millesimes_niches() -> tuple[int, ...]:
    return tuple(sorted(BAREMES_NICHES))


@dataclass(frozen=True)
class Depenses:
    """Ce que le foyer a dépensé ou souscrit dans l'année, ligne par ligne, et les
    réductions déclarées par leur montant. Tout est facultatif : vide vaut zéro."""

    dons: float = 0.0
    dons_aide: float = 0.0  # 75 %, versés avant le relèvement du plafond
    dons_aide_releve: float = 0.0  # 75 %, versés depuis le relèvement
    enfants_college: int = 0
    enfants_lycee: int = 0
    enfants_superieur: int = 0
    ehpad: float = 0.0
    ehpad_personnes: int = 1
    fcpi: float = 0.0
    fcpi_majore: float = 0.0
    fip_outre_mer_corse: float = 0.0
    pme: float = 0.0
    esus: float = 0.0
    sofica: float = 0.0
    sofica_taux: str = "30"
    # Déclarées par leur montant de l'année :
    pinel: float = 0.0
    pinel_outre_mer: float = 0.0
    girardin_industriel: float = 0.0
    girardin_retrocession: str = "56"
    logement_social_outre_mer: float = 0.0
    outre_mer_logement: float = 0.0  # 199 undecies A
    # Option pour le plafond outre-mer en fraction du revenu (case HQA, 2042 IOM).
    option_plafond_revenu_outre_mer: bool = False
    autres_reductions_plafonnees: float = 0.0
    autres_reductions_hors_plafond: float = 0.0
    # Crédits d'impôt :
    emploi_domicile: float = 0.0  # dépenses, nettes des aides perçues
    emploi_domicile_premiere_annee: bool = False
    emploi_domicile_invalidite: bool = False
    # Frais de garde hors du domicile, PAR ENFANT : le plafond s'applique à chacun
    # (3 500 EUR pour 4 000 EUR de frais et 2 000 pour 2 000 font 5 500 EUR retenus,
    # pas 6 000 : vérifié au simulateur officiel).
    frais_garde: tuple[float, ...] = ()
    frais_garde_alternes: tuple[float, ...] = ()
    autres_credits: float = 0.0


@dataclass(frozen=True)
class LigneAvantage:
    cle: str
    libelle: str
    base: float  # la dépense retenue après plafonds propres
    montant: float  # la réduction ou le crédit, avant imputation
    credit: bool
    classe: str
    fraction: float = 1.0  # la part retenue au plafonnement global
    impute: float = 0.0  # pour une réduction : ce qui s'impute sur l'impôt
    detail: str = ""
    # Ce que le plafond propre outre-mer (199 undecies D) retire de l'imputé : perdu.
    perdu_plafond_outre_mer: float = 0.0


@dataclass(frozen=True)
class ResultatNiches:
    lignes: tuple[LigneAvantage, ...]
    impot_avant: float
    reductions: float  # total avant imputation
    reductions_imputees: float
    reductions_perdues: float
    credits: float
    avantages_ordinaires: float
    avantages_outre_mer_retenus: float
    excedent_plafonnement: float
    # Ce qui reste disponible sous chaque plafond, une fois le foyer compté.
    marge_plafond_ordinaire: float
    marge_plafond_outre_mer: float
    # Le report des dons au-delà de 20 % du revenu imposable (cinq ans).
    dons_reportables: float
    remarques: tuple[str, ...] = field(default=())
    # Le plafond propre outre-mer (199 undecies D) : ce qu'il retire (perdu), s'il est
    # appliqué en fraction du revenu (option), et ce que l'option rapporterait de plus
    # quand elle n'est pas cochée.
    perte_plafond_outre_mer: float = 0.0
    plafond_outre_mer_sur_revenu: bool = False
    gain_option_outre_mer: float = 0.0


def _e(x: float) -> float:
    return float(arrondi_half_up(x, 0))


def calculer_niches(
    d: Depenses,
    *,
    annee_revenus: int | None,
    impot_apres_decote: float,
    revenu_imposable: float,
    revenu_net_global: float,
    couple: bool,
    enfants_a_charge: float = 0.0,
    personnes_plus_de_65_ans: int = 0,
    revenu_plafond_outre_mer: float | None = None,
) -> ResultatNiches | None:
    """Les réductions et crédits du foyer, leur imputation, le plafond propre outre-mer
    et le plafonnement global.

    `enfants_a_charge` majore le plafond de l'emploi à domicile (1 500 EUR par enfant, la
    moitié en résidence alternée) ; `personnes_plus_de_65_ans` aussi.
    `revenu_plafond_outre_mer` : le revenu de l'option de l'art. 199 undecies D, III
    (revenu net global et revenus au quotient) ; vide, le revenu net global."""
    b = BAREMES_NICHES.get(annee_revenus)
    if b is None:
        return None
    remarques: list[str] = []
    lignes: list[LigneAvantage] = []

    def ligne(cle, libelle, base, montant, *, credit=False, classe=PLAFOND_ORDINAIRE,
              fraction=1.0, detail=""):
        if montant > 0:
            lignes.append(LigneAvantage(
                cle=cle, libelle=libelle, base=_e(base), montant=_e(montant), credit=credit,
                classe=classe, fraction=fraction, detail=detail,
            ))

    fois = 2.0 if couple else 1.0

    # --- Hors plafonnement global -------------------------------------------------
    avant = min(max(0.0, d.dons_aide), b.dons_aide_plafond_avant)
    aide = min(avant + max(0.0, d.dons_aide_releve), b.dons_aide_plafond_releve)
    surplus_aide = max(0.0, d.dons_aide) + max(0.0, d.dons_aide_releve) - aide
    ligne("dons_aide", "Dons aux organismes d'aide aux personnes en difficulté (75 %)",
          aide, aide * b.dons_aide_taux, classe=HORS_PLAFOND)
    dons_base = max(0.0, d.dons) + surplus_aide
    limite = b.dons_limite_revenu * max(0.0, revenu_imposable)
    dons_retenus = min(dons_base, limite)
    dons_reportables = max(0.0, dons_base - limite)
    ligne("dons", "Dons aux œuvres d'intérêt général (66 %)", dons_retenus,
          dons_retenus * b.dons_taux, classe=HORS_PLAFOND,
          detail="dans la limite de 20 % du revenu imposable" if dons_reportables else "")
    college, lycee, superieur = b.scolarite
    scol = (
        max(0, d.enfants_college) * college + max(0, d.enfants_lycee) * lycee
        + max(0, d.enfants_superieur) * superieur
    )
    ligne("scolarite", "Frais de scolarité des enfants", scol, scol, classe=HORS_PLAFOND)
    if not any(b.scolarite) and (d.enfants_college or d.enfants_lycee or d.enfants_superieur):
        remarques.append(
            f"Frais de scolarité : la réduction d'impôt n'existe plus pour les revenus {annee_revenus} "
            "(loi de finances pour 2027, article 3)."
        )
    ehpad = min(max(0.0, d.ehpad), b.ehpad_plafond_par_personne * max(1, d.ehpad_personnes))
    ligne("ehpad", "Hébergement en établissement pour personnes dépendantes (25 %)",
          ehpad, ehpad * b.ehpad_taux, classe=HORS_PLAFOND)
    ligne("autres_hors_plafond", "Autres réductions hors plafonnement",
          d.autres_reductions_hors_plafond, max(0.0, d.autres_reductions_hors_plafond),
          classe=HORS_PLAFOND)

    # --- Plafond ordinaire (10 000 EUR) ------------------------------------------
    plafond_fonds = b.fonds_plafond_seul * fois
    majore = min(max(0.0, d.fcpi_majore), plafond_fonds)
    ordinaire = min(max(0.0, d.fcpi), plafond_fonds - majore)
    ligne("fcpi_majore", "FCPI au taux majoré (25 %)", majore, majore * b.fcpi_taux_majore)
    ligne("fcpi", "FCPI (18 %)", ordinaire, ordinaire * b.fcpi_taux)
    fip = min(max(0.0, d.fip_outre_mer_corse), plafond_fonds)
    if annee_revenus == 2026 and (majore + ordinaire + fip) > 0:
        remarques.append(
            "FCPI et FIP : taux relus au BOFiP du 27 août 2026. Un décret du 20 octobre 2026 a changé des règles "
            "pour les versements faits à partir du 22 octobre : à vérifier pour ceux-là."
        )
    ligne("fip_outre_mer_corse", "FIP outre-mer ou Corse (30 %)", fip,
          fip * b.fip_om_corse_taux)
    plafond_pme = b.pme_plafond_seul * fois
    esus = min(max(0.0, d.esus), plafond_pme)
    pme = min(max(0.0, d.pme), plafond_pme - esus)
    ligne("esus", "Souscription ESUS ou foncière solidaire (25 %)", esus, esus * b.esus_taux)
    ligne("pme", "Souscription au capital de PME (18 %)", pme, pme * b.pme_taux)
    ligne("pinel", "Pinel ou Denormandie (réduction de l'année)", d.pinel, max(0.0, d.pinel))
    ligne("autres_plafonnees", "Autres réductions plafonnées",
          d.autres_reductions_plafonnees, max(0.0, d.autres_reductions_plafonnees))

    # --- Plafond outre-mer et Sofica (18 000 EUR) --------------------------------
    taux_sofica = d.sofica_taux if d.sofica_taux in b.sofica_taux else b.sofica_taux[0]
    if d.sofica_taux not in b.sofica_taux and d.sofica > 0:
        remarques.append(f"Taux Sofica inconnu : {taux_sofica} % retenu.")
    sofica = min(max(0.0, d.sofica), b.sofica_plafond,
                 b.sofica_limite_revenu * max(0.0, revenu_net_global))
    ligne("sofica", f"Sofica ({taux_sofica} %)", sofica,
          sofica * float(taux_sofica) / 100.0, classe=PLAFOND_OUTRE_MER)
    ligne("pinel_outre_mer", "Pinel outre-mer (réduction de l'année)", d.pinel_outre_mer,
          max(0.0, d.pinel_outre_mer), classe=PLAFOND_OUTRE_MER)
    ligne("outre_mer_logement", "Investissement outre-mer dans le logement (199 undecies A)",
          d.outre_mer_logement, max(0.0, d.outre_mer_logement), classe=PLAFOND_OUTRE_MER)
    ligne("logement_social_outre_mer", "Logement social outre-mer (199 undecies C)",
          d.logement_social_outre_mer, max(0.0, d.logement_social_outre_mer),
          classe=PLAFOND_OUTRE_MER, fraction=b.fraction_logement_social,
          detail=f"retenue pour {round(b.fraction_logement_social * 100)} % au plafond")
    retro = d.girardin_retrocession if d.girardin_retrocession in b.fraction_girardin else "56"
    if d.girardin_retrocession not in b.fraction_girardin and d.girardin_industriel > 0:
        remarques.append("Rétrocession Girardin inconnue : 56 % retenus.")
    fraction_g = b.fraction_girardin[retro]
    ligne("girardin_industriel", "Girardin industriel (199 undecies B)",
          d.girardin_industriel, max(0.0, d.girardin_industriel),
          classe=PLAFOND_OUTRE_MER, fraction=fraction_g,
          detail=f"rétrocession de {retro} %, retenue pour {round(fraction_g * 100)} % au plafond")
    # --- Crédits d'impôt -----------------------------------------------------------
    if d.emploi_domicile > 0:
        if d.emploi_domicile_invalidite:
            plafond = b.emploi_domicile_invalidite
        else:
            majorations = b.emploi_domicile_majoration * (
                max(0.0, enfants_a_charge) + max(0, personnes_plus_de_65_ans)
            )
            if d.emploi_domicile_premiere_annee:
                plafond = min(b.emploi_domicile_premiere_annee + majorations,
                              b.emploi_domicile_premiere_annee_majore)
            else:
                plafond = min(b.emploi_domicile_plafond + majorations,
                              b.emploi_domicile_plafond_majore)
        base = min(d.emploi_domicile, plafond)
        ligne("emploi_domicile", "Emploi d'un salarié à domicile (crédit, 50 %)", base,
              base * b.emploi_domicile_taux, credit=True,
              detail=f"plafond de dépenses {euro(plafond)}")
    base_garde = sum(min(max(0.0, f), b.garde_plafond_par_enfant) for f in d.frais_garde) + sum(
        min(max(0.0, f), b.garde_plafond_par_enfant / 2.0) for f in d.frais_garde_alternes
    )
    ligne("garde_enfants", "Garde d'enfants de moins de 6 ans (crédit, 50 %)", base_garde,
          base_garde * b.garde_taux, credit=True)
    ligne("autres_credits", "Autres crédits d'impôt", d.autres_credits,
          max(0.0, d.autres_credits), credit=True)

    # --- Imputation : hors plafond, puis plafond ordinaire, puis outre-mer ---------
    ordre = {HORS_PLAFOND: 0, PLAFOND_ORDINAIRE: 1, PLAFOND_OUTRE_MER: 2}
    reste = max(0.0, impot_apres_decote)
    finales: list[LigneAvantage] = []
    for l in sorted(lignes, key=lambda x: (x.credit, ordre[x.classe])):
        if l.credit:
            finales.append(l)
            continue
        impute = min(l.montant, reste)
        reste -= impute
        finales.append(LigneAvantage(**{**l.__dict__, "impute": impute}))
    # --- Plafond propre outre-mer (199 undecies D) -----------------------------------
    revenu_om = max(0.0, revenu_net_global if revenu_plafond_outre_mer is None
                    else revenu_plafond_outre_mer)
    finales, om = _plafond_outre_mer(finales, b, revenu_om, d.option_plafond_revenu_outre_mer)
    if om.perte:
        remarques.append(
            f"Plafond propre des réductions outre-mer (art. 199 undecies D) : "
            f"{euro(om.perte)} ne s'imputent pas et sont perdus (ni report ni restitution)"
            + (", plafond calculé en fraction du revenu sur option." if om.sur_revenu else ".")
        )
    if om.gain_option:
        remarques.append(
            f"L'option pour le plafond outre-mer en fraction du revenu (case HQA) "
            f"imputerait {euro(om.gain_option)} de réduction de plus."
        )
    reductions = sum(l.montant for l in finales if not l.credit)
    imputees = sum(l.impute for l in finales if not l.credit)
    credits = sum(l.montant for l in finales if l.credit)

    # --- Plafonnement global (200-0 A) ---------------------------------------------
    ordinaires = sum(
        (l.montant if l.credit else l.impute)
        for l in finales if l.classe == PLAFOND_ORDINAIRE
    )
    outre_mer = sum(
        l.impute * l.fraction for l in finales if l.classe == PLAFOND_OUTRE_MER
    )
    excedent = max(0.0, ordinaires - b.plafond_global) + max(
        0.0, min(ordinaires, b.plafond_global) + outre_mer - b.plafond_global_outre_mer
    )
    return ResultatNiches(
        lignes=tuple(finales),
        impot_avant=impot_apres_decote,
        reductions=_e(reductions),
        reductions_imputees=_e(imputees),
        reductions_perdues=_e(reductions - imputees),
        credits=_e(credits),
        avantages_ordinaires=_e(ordinaires),
        avantages_outre_mer_retenus=_e(outre_mer),
        excedent_plafonnement=_e(excedent),
        marge_plafond_ordinaire=_e(max(0.0, b.plafond_global - ordinaires)),
        marge_plafond_outre_mer=_e(max(
            0.0, b.plafond_global_outre_mer - min(ordinaires, b.plafond_global) - outre_mer
        )),
        dons_reportables=_e(dons_reportables),
        remarques=tuple(remarques),
        perte_plafond_outre_mer=_e(om.perte),
        plafond_outre_mer_sur_revenu=om.sur_revenu,
        gain_option_outre_mer=_e(om.gain_option),
    )


@dataclass(frozen=True)
class _PlafondOutreMer:
    perte: float
    sur_revenu: bool
    gain_option: float


def _caps_outre_mer(
    c: float, b_: float, a: float, fraction_b: float, bareme: BaremeNiches,
    revenu: float | None,
) -> tuple[float, float, float]:
    """Ce qui reste imputable de chaque réduction (logement social, Girardin, logement)
    sous le plafond en valeur absolue (revenu None) ou en fraction du revenu.

    Entre le logement (A) et le Girardin (B), tous deux au plafond b), le Girardin passe
    d'abord : chaque euro retenu y porte plus de réduction (1 / 44 %), le texte ne fixe pas
    d'ordre."""
    if revenu is None:
        # a) le logement social, retenu pour 30 % sous 40 000 EUR.
        fraction_c = bareme.fraction_logement_social
        c_ok = min(c, math.floor(bareme.om_plafond_logement_social / fraction_c))
        reste = max(0.0, bareme.om_plafond_logement_entreprise - c_ok * fraction_c)
        b_ok = min(b_, math.floor(reste / fraction_b)) if fraction_b > 0 else b_
        reste = max(0.0, reste - b_ok * fraction_b)
        return c_ok, b_ok, min(a, reste)
    # III : sur option, les montants TOTAUX sous 15 % et 11 % du revenu.
    c_ok = min(c, _e(bareme.om_taux_logement_social * revenu))
    reste = max(0.0, _e(bareme.om_taux_logement_entreprise * revenu) - c_ok)
    b_ok = min(b_, reste)
    return c_ok, b_ok, min(a, reste - b_ok)


def _plafond_outre_mer(
    lignes: list[LigneAvantage], bareme: BaremeNiches, revenu: float, option: bool,
) -> tuple[list[LigneAvantage], _PlafondOutreMer]:
    imputes = {l.cle: l.impute for l in lignes if not l.credit}
    c = imputes.get("logement_social_outre_mer", 0.0)
    b_ = imputes.get("girardin_industriel", 0.0)
    a = imputes.get("outre_mer_logement", 0.0)
    if not (c or b_ or a):
        return lignes, _PlafondOutreMer(0.0, False, 0.0)
    fraction_b = next(
        (l.fraction for l in lignes if l.cle == "girardin_industriel"), 1.0
    )
    absolu = _caps_outre_mer(c, b_, a, fraction_b, bareme, None)
    sur_revenu = _caps_outre_mer(c, b_, a, fraction_b, bareme, revenu)
    # Sur option, le plafond en valeur absolue s'applique s'il est plus favorable
    # (brochure pratique 2026, p. 317).
    retenu, applique_revenu = absolu, False
    if option and sum(sur_revenu) > sum(absolu):
        retenu, applique_revenu = sur_revenu, True
    gain = 0.0 if option else max(0.0, sum(sur_revenu) - sum(absolu))
    plafonds = dict(zip(
        ("logement_social_outre_mer", "girardin_industriel", "outre_mer_logement"), retenu
    ))
    sorties = []
    perte = 0.0
    for l in lignes:
        if l.cle in plafonds and not l.credit and l.impute > plafonds[l.cle]:
            perdu = l.impute - plafonds[l.cle]
            perte += perdu
            sorties.append(replace(l, impute=plafonds[l.cle], perdu_plafond_outre_mer=perdu))
        else:
            sorties.append(l)
    return sorties, _PlafondOutreMer(perte, applique_revenu, gain)
