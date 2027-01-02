"""L'investissement locatif sur sa durée : chaque régime, année par année, jusqu'à la revente.

Une première année ne suffit pas pour comparer les régimes : les intérêts baissent,
l'amortissement s'épuise, le déficit se reporte, et la sortie compte autant (la plus-value des
particuliers s'efface avec la durée, celle d'une société à l'impôt sur les sociétés se calcule sur
une valeur amortie).

LE MÊME BIEN, SIX RÉGIMES, UNE SEULE MÉCANIQUE DE FLUX :
- location nue au MICRO-FONCIER (art. 32) et au RÉEL (art. 28 à 31), avec le déficit foncier
  imputable sur le revenu global dans sa limite et reporté sur les revenus fonciers (art. 156, I,
  3°) ;
- location meublée au MICRO-BIC (art. 50-0) et au RÉEL du loueur non professionnel, avec
  l'amortissement par composants borné par l'art. 39 C (reporté jusqu'en 2026, limité à 2,5 % et
  10 000 EUR par an puis perdu s'il n'est pas déduit depuis 2027), et le
  déficit reporté sur les seuls revenus de location meublée (art. 156, I, 1° ter) ;
- le LOUEUR PROFESSIONNEL quand ses deux conditions sont remplies (art. 155, IV) : il exclut alors
  le régime non professionnel, c'est la loi et pas un choix ;
- la SOCIÉTÉ CIVILE À L'IMPÔT SUR LES SOCIÉTÉS : amortissement complet, impôt de la société,
  distribution au prélèvement forfaitaire unique, plus-value sur valeur nette comptable à la
  sortie. La société civile à l'impôt sur le revenu est transparente : sa fiscalité est celle de
  la location nue.

CE QUI VIENT D'AILLEURS, JAMAIS RECOPIÉ : l'impôt sur le revenu (`fiscalite.impot_revenu`,
différentiel sur le revenu du foyer quand il est connu, sinon à la tranche marginale déclarée),
les prélèvements sociaux par assiette (`prelevements_sociaux`), l'impôt sur les sociétés
(`impot_societes`), les frais d'acquisition (`frais_notaire`), la plus-value des particuliers
(`plus_value_immobiliere`, réintégration des amortissements comprise), le déroulé du prêt
(`amortissement`). Les seuils des régimes vivent dans leur module (`revenus_fonciers`, `lmnp`).

LE DISPOSITIF PINEL. La réduction d'impôt de l'art. 199 novovicies vient de son module
(`fiscalite.pinel`, en lecture : base, taux du millésime, échéancier, prorogations) et s'impute
sur l'impôt des seuls régimes de location NUE, micro-foncier compris (BOI-RFPI-DECLA-10-20250306 §
60 : la réduction « Pinel » ne fait pas obstacle au micro-foncier). Les règles qui s'y ajoutent,
relues le 2026-10-21 sur bofip.impots.gouv.fr :
- la part de la réduction qui dépasse l'impôt dû de l'année est perdue, ni reportée ni remboursée
  (BOI-IR-RICI-360-20240822 § 80) : au barème complet du foyer, elle se borne à l'impôt du foyer ;
  à la tranche déclarée, l'impôt du foyer n'est pas connu et la réduction s'impute en entier, ce
  que la note dit ;
- une revente avant la fin de l'engagement initial remet en cause la réduction (BOI-IR-
  RICI-360-40) : tout ce qui a été imputé est repris l'année de la revente ; une prorogation que
  la revente interrompt n'est pas comptée ;
- l'acquisition et l'achèvement sont ceux de l'année de départ ; le prix de revient est le prix et
  les frais d'acquisition. Les plafonds de loyer et de ressources du locataire se contrôlent quand
  la commune et les ressources sont saisies (plus bas), le plafonnement global des niches n'est
  pas atteint par la seule réduction (6 000 EUR par an au plus en métropole, sous 10 000 EUR), les
  autres niches du foyer ne sont pas comptées : la note le dit. Fermé aux investissements après le
  31 décembre 2024 : au-delà, le dispositif n'est pas appliqué et la note le dit.

LA COMMUNE ET LE PLAFOND DE LOYER DU DISPOSITIF. Le code INSEE de la commune saisi, deux
contrôles(une alerte, la réduction reste calculée) :
- Denormandie : commune ni Action cœur de ville ni sous convention ORT (art. 199 novovicies, IV
  bis ; listes embarquées de `fiscalite.zonage_locatif`, ACV de data.gouv.fr et ORT de la base de
  la DGALN, toutes deux officielles et téléchargeables) ;
- Pinel et Denormandie en métropole : loyer mensuel saisi au-dessus du plafond de la zone ABC de
  la commune, l'année des premiers loyers (`fiscalite.plafonds_loyers_pinel`, BOI-BAREME-000017
  publié le 10 mars 2026, relu le 2026-10-29 sur
  https://bofip.impots.gouv.fr/doctrine/BOI-BAREME-000017 : 19,71, 14,64, 11,80 et 10,26 EUR par
  m² en 2026), coefficient de surface 0,7 + 19 / S plafonné à 1,2, la surface habitable portée de
  4 m² d'annexes, la part la plus favorable (doctrine du module). Sans commune, rien ne se
  contrôle et l'hypothèse le dit.

LES RESSOURCES DU LOCATAIRE, un contrôle de plus : le revenu fiscal de référence du locataire
(avant-dernière année avant le bail), sa situation (seul ou en couple) et ses personnes à charge,
comparés au plafond de la zone de la commune l'année des premiers loyers
(`plafonds_loyers_pinel.PLAFONDS_RESSOURCES_LOCATAIRE`, BOI-BAREME-000017 § 270 et § 280, 2024 à
2026). Sans ressources saisies, rien ne se contrôle.

LA ZONE DU PINEL ET L'OUTRE-MER, deux contrôles de plus :
- Pinel en métropole : commune en zone B2 ou C, hors des zones A bis, A et B1 que le Pinel exige
  depuis le 1er janvier 2018 (art. 199 novovicies, IV du CGI) ; le Denormandie vaut dans toute
  zone, sa commune suffit ;
- Pinel et Denormandie outre-mer : le plafond de loyer du territoire
  (`plafonds_loyers_pinel.PLAFONDS_LOYER_M2_OUTRE_MER`, 2025 et 2026), et la commune saisie hors
  outre-mer le dit.

LÉGISLATION CONSTANTE, DITE : un barème n'existe que pour les millésimes publiés. La projection
applique à TOUTES ses années ceux de l'année de départ (ou du dernier millésime publié avant
elle), et la note l'écrit.

AUCUN TAUX DE MARCHÉ PROPOSÉ. Revalorisation des loyers, des charges et du bien, vacance : zéro
par défaut. La ventilation de l'amortissement (part du terrain, composants, durées) n'est pas une
règle fiscale : c'est l'usage comptable, affiché et modifiable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import MODES_ASSURANCE, TYPES_PRET, derouler_pret
from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.fiscalite.cotisations_ssi import calculer_cotisations_ssi, millesimes_ssi
from calculateurs_charlie.fiscalite.frais_notaire import calculer_frais_notaire
from calculateurs_charlie.fiscalite.impot_revenu import (
    DOMICILES,
    calculer_impot_revenu,
    impot_marginal,
    millesimes_impot,
)
from calculateurs_charlie.fiscalite.impot_societes import calculer_impot_societes, millesimes_impot_societes
from calculateurs_charlie.fiscalite.lmnp import (
    ABATTEMENT_MICRO_BIC_PCT,
    DUREE_REPORT_DEFICIT_LMNP_ANS,
    ANNEE_PLAFOND_AMORTISSEMENT,
    DERNIERE_ANNEE_STOCK_ANTERIEUR,
    SEUIL_RECETTES_LMP,
    amortissement_admis,
    plafond_micro_bic,
)
from calculateurs_charlie.fiscalite import lmnp_amortissement as _grille_lmnp
from calculateurs_charlie.fiscalite.niches_du_foyer import DISPOSITIFS_PINEL, ENGAGEMENT_PAR_DEFAUT_ANS
from calculateurs_charlie.fiscalite.pinel import (
    DISPOSITIFS_DENORMANDIE,
    SEUIL_TRAVAUX_DENORMANDIE,
    ResultatPinel,
    calculer_pinel,
)
from calculateurs_charlie.fiscalite.plafonds_loyers_pinel import (
    plafond_loyer_mensuel,
    plafond_ressources_locataire,
    zone_outre_mer_de_la_commune,
)
from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere
from calculateurs_charlie.fiscalite.prelevements_sociaux import (
    millesimes_prelevements,
    taux_prelevements_sociaux,
)
from calculateurs_charlie.fiscalite.revenus_fonciers import (
    ABATTEMENT_MICRO_PCT,
    DUREE_REPORT_DEFICIT_FONCIER_ANS,
    PLAFOND_MICRO_FONCIER,
    plafond_deficit_global,
)
from calculateurs_charlie.fiscalite.zonage_locatif import commune_hors_acv_et_ort, zone_abc_de_la_commune
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

# La part d'annexes la plus favorable ajoutée à la surface habitable pour le plafond de loyer
# (`plafonds_loyers_pinel` : la moitié des 8 m² d'annexes retenus au plus).
MARGE_ANNEXES_M2 = 4.0

TMI_VALIDES = (0.0, 11.0, 30.0, 41.0, 45.0)

NU_MICRO = "nu_micro"
NU_REEL = "nu_reel"
MEUBLE_MICRO = "meuble_micro"
LMNP_REEL = "lmnp_reel"
LMP = "lmp"
SCI_IS = "sci_is"
REGIMES = (NU_MICRO, NU_REEL, MEUBLE_MICRO, LMNP_REEL, LMP, SCI_IS)
# Le libellé court de chaque régime ; `LIBELLE_COURT` reste son alias pour ses lecteurs.
LIBELLE_REGIME = {
    NU_MICRO: "Nu, micro-foncier",
    NU_REEL: "Nu, réel",
    MEUBLE_MICRO: "Meublé, micro-BIC",
    LMNP_REEL: "LMNP, réel",
    LMP: "LMP",
    SCI_IS: "SCI à l'IS",
}
LIBELLE_COURT = LIBELLE_REGIME

# LA VENTILATION DE L'AMORTISSEMENT. Le code général des impôts impose d'amortir par composants
# (art. 15 bis de l'annexe II, approche par composants du plan comptable) mais ne fixe ni la part
# de chaque composant ni sa durée. La grille est celle de `fiscalite.lmnp_amortissement`, reprise
# ici en fraction du bâti ; elle est AFFICHÉE dans la note, et la part du terrain (non
# amortissable) se modifie au formulaire. (part du bâti, durée en années)
COMPOSANTS_USAGE: tuple[tuple[str, float, int], ...] = tuple(
    (nom, part / 100.0, duree) for nom, part, duree in _grille_lmnp.COMPOSANTS
)
PART_TERRAIN_USAGE_PCT = _grille_lmnp.PART_TERRAIN_PCT
DUREE_MOBILIER_USAGE_ANS = _grille_lmnp.DUREE_MOBILIER_ANS
DUREE_TRAVAUX_USAGE_ANS = 15


@dataclass(frozen=True)
class AnneeRegime:
    """Une année d'un régime : ce qui entre, ce qui se déduit, ce qui est payé."""

    rang: int
    millesime: int
    loyers: float
    charges: float
    frais_financiers: float  # intérêts, assurance du prêt, frais de dossier et garantie
    amortissement_deduit: float
    resultat_fiscal: float  # positif imposable, négatif = déficit de l'année
    base_imposable: float
    deficit_impute_revenu_global: float
    reports: float  # déficits et amortissements en report en fin d'année
    impot_revenu: float  # IR différentiel (négatif = économie)
    prelevements_sociaux: float
    cotisations_sociales: float
    impot_societes: float
    impot_distribution: float
    tresorerie_avant_impot: float
    tresorerie_apres_impot: float  # le flux de l'investisseur (négatif = effort)
    capital_restant_du: float
    # La réduction d'impôt d'un dispositif imputée l'année (déjà retranchée de
    # `impot_revenu`) ; négative l'année d'une reprise.
    reduction_impot: float = 0.0


@dataclass(frozen=True)
class SortieRegime:
    """La revente au terme : prix, plus-value, impôt, ce qui revient à l'investisseur."""

    prix_vente: float
    capital_restant_du: float
    plus_value: float
    impot_plus_value: float
    detail_impot: tuple[tuple[str, float], ...]
    net_revente: float  # après remboursement du prêt et impôt


@dataclass(frozen=True)
class ScenarioRegime:
    regime: str
    applicable: bool
    motif: str  # pourquoi un régime ne s'applique pas, ou ce qui le conditionne
    annees: tuple[AnneeRegime, ...] = ()
    sortie: SortieRegime | None = None
    impots_cumules: float = 0.0
    tresorerie_cumulee: float = 0.0
    effort_mensuel_annee_1: float = 0.0
    effort_mensuel_moyen: float = 0.0
    enrichissement_net: float = 0.0
    tri_pct: float | None = None
    rentabilite_nette_nette_pct: float | None = None
    avertissements: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResultatInvestissementLocatif:
    prix: float
    frais_acquisition: float
    frais_acquisition_calcules: bool
    travaux: float
    mobilier: float
    frais_bancaires: float
    cout_total: float
    apport: float
    emprunt: float
    mensualite: float  # assurance comprise, première échéance courante
    duree_ans: int | None
    taux_annuel_pct: float | None
    type_pret: str
    horizon_ans: int
    annee_debut: int
    millesime_ir: int
    millesime_ps: int
    mode_impot: str  # "bareme" (revenu du foyer connu) | "tranche"
    tmi_pct: float | None
    loyer_annuel_nu: float
    loyer_annuel_meuble: float
    rendement_brut_pct: float
    rendement_brut_meuble_pct: float
    rendement_net_pct: float
    scenarios: tuple[ScenarioRegime, ...]
    meilleur_regime: str | None
    part_terrain_pct: float
    nombre_cedants: int
    refaction_outre_mer_pct: float = 0.0
    refaction_ecartee: int | None = None
    # Les cotisations du loueur professionnel : "bareme" (SSI des artisans et commerçants,
    # millésime et zone ci-dessous), "taux_saisi" (valeur saisie) ou "non_chiffrees" (ni l'un ni
    # l'autre possible).
    cotisations_lmp: str = "non_chiffrees"
    millesime_ssi: int | None = None
    zone_ssi: str | None = None
    # Le dispositif saisi (« pinel », « pinel_plus », « pinel_outre_mer », « denormandie »,
    # « denormandie_outre_mer ») et sa réduction
    # calculée ; `motif_dispositif` dit pourquoi il n'est pas appliqué.
    dispositif: str | None = None
    pinel: ResultatPinel | None = None
    motif_dispositif: str | None = None
    # LA COMMUNE ET LE PLAFOND DE LOYER : la zone ABC et le plafond mensuel quand ils se
    # calculent, et les alertes des contrôles.
    zone_abc: str | None = None
    plafond_loyer_mensuel: float | None = None
    controles_dispositif: tuple[str, ...] = ()


# --- Le calcul de l'impôt du foyer ---------------------------------------------------


class _ImpotFoyer:
    """L'impôt sur le revenu d'un supplément (ou d'une baisse) de revenu du foyer.

    Revenu du foyer connu (revenu imposable, parts, situation) : la DIFFÉRENCE de deux
    impôts complets au barème (décote, plafonnement, réfaction outre-mer comprises). Sinon :
    le supplément à la tranche marginale déclarée, réfaction comprise quand elle joue."""

    def __init__(
        self,
        *,
        millesime: int,
        tmi_pct: float | None,
        refaction_outre_mer: str | None,
        revenu_imposable: float | None,
        nombre_parts: float | None,
        situation: str | None,
        domicile: str | None,
    ) -> None:
        self.millesime = millesime
        self.mode = "tranche"
        self.taux = None
        self.refaction_pct = 0.0
        self.refaction_ecartee = None
        self._base = None
        if revenu_imposable is not None and nombre_parts is not None and situation in ("celibataire", "couple"):
            base = calculer_impot_revenu(
                revenu_imposable=revenu_imposable,
                nombre_parts=nombre_parts,
                annee_revenus=millesime,
                situation=situation,
                domicile=domicile,
            )
            if base is not None:
                self.mode = "bareme"
                self._base = base
                self._args = dict(
                    nombre_parts=nombre_parts,
                    annee_revenus=millesime,
                    situation=situation,
                    domicile=domicile,
                )
                self.tmi_pct = base.tmi_pct
                return
        self.tmi_pct = tmi_pct
        if tmi_pct is not None:
            im = impot_marginal(tmi_pct, refaction_outre_mer=refaction_outre_mer, annee_revenus=millesime)
            if im is not None:
                self.taux = im.taux_pct
                self.refaction_pct = im.refaction_pct
                self.refaction_ecartee = im.refaction_ecartee

    @property
    def possible(self) -> bool:
        return self.mode == "bareme" or self.taux is not None

    def impot_avec(self, delta: float) -> float | None:
        """L'impôt du foyer avec le supplément de revenu, ou None à la tranche déclarée
        (l'impôt du foyer n'y est pas connu)."""
        if self.mode != "bareme":
            return None
        return self._base.impot_du + self.supplement(delta)

    def supplement(self, delta: float) -> float:
        if delta == 0:
            return 0.0
        if self.mode == "bareme":
            revenu = max(0.0, self._base.revenu_imposable + delta)
            autre = calculer_impot_revenu(revenu_imposable=revenu, **self._args)
            return autre.impot_du - self._base.impot_du
        return delta * self.taux / 100.0


# --- Les briques communes ------------------------------------------------------------


def _tri(flux: list[float]) -> float | None:
    """Le taux de rendement interne annuel des flux (le premier à l'instant zéro), ou None
    quand les flux ne changent pas de signe (pas de taux qui les égalise)."""
    if not flux or all(f >= 0 for f in flux) or all(f <= 0 for f in flux):
        return None

    def van(taux: float) -> float:
        return sum(f / (1.0 + taux) ** k for k, f in enumerate(flux))

    bas, haut = -0.99, 1.0
    while van(haut) > 0 and haut < 1e6:
        haut *= 2.0
    if van(bas) * van(haut) > 0:
        return None
    for _ in range(300):
        milieu = (bas + haut) / 2.0
        if van(bas) * van(milieu) <= 0:
            haut = milieu
        else:
            bas = milieu
    return float(arrondi_half_up((bas + haut) / 2.0 * 100.0, 2))


def _amortissements_annuels(
    *,
    base_bati: float,
    mobilier: float,
    duree_mobilier: int,
    travaux: float,
    duree_travaux: int,
    horizon: int,
) -> list[tuple[float, float]]:
    """(amortissement de l'immeuble, amortissement du mobilier) de chaque année, linéaire,
    en années pleines."""
    annuel = []
    for k in range(1, horizon + 1):
        immeuble = sum(base_bati * part / duree for _, part, duree in COMPOSANTS_USAGE if k <= duree)
        if travaux > 0 and k <= duree_travaux:
            immeuble += travaux / duree_travaux
        meubles = mobilier / duree_mobilier if mobilier > 0 and k <= duree_mobilier else 0.0
        annuel.append((immeuble, meubles))
    return annuel


def _imputer_reports(reports: list[list[float]], montant: float, rang: int, duree: int | None) -> float:
    """Impute des reports [rang d'origine, reste] sur un montant positif, les plus anciens
    d'abord ; ceux qui ont dépassé leur durée de report s'éteignent. Rend l'imputé."""
    impute = 0.0
    for r in reports:
        if duree is not None and rang - r[0] > duree:
            r[1] = 0.0
            continue
        if montant - impute <= 0:
            break
        pris = min(r[1], montant - impute)
        r[1] -= pris
        impute += pris
    reports[:] = [r for r in reports if r[1] > 0.005 and (duree is None or rang - r[0] < duree)]
    return impute


def _e(n: float) -> float:
    return float(arrondi_half_up(n, 0))


# --- La simulation --------------------------------------------------------------------


def simuler_investissement_locatif(
    *,
    prix: float | None,
    loyer_mensuel: float | None,
    loyer_mensuel_meuble: float | None = None,
    type_bien: str | None = None,
    frais_acquisition: float | None = None,
    taux_dmto_pct: float | None = None,
    departement: str | None = None,
    travaux: float | None = None,
    travaux_deductibles: bool = True,
    mobilier: float | None = None,
    apport: float | None = None,
    taux_annuel_pct: float | None = None,
    duree_ans: int | None = None,
    taux_assurance_pct: float | None = None,
    mode_assurance: str | None = None,
    type_pret: str | None = None,
    differe_mois: int | None = None,
    frais_dossier: float | None = None,
    frais_garantie: float | None = None,
    taxe_fonciere: float | None = None,
    charges_copropriete: float | None = None,
    assurance_pno: float | None = None,
    gestion_pct: float | None = None,
    entretien: float | None = None,
    charges_annuelles: float | None = None,
    charges_meuble: float | None = None,
    vacance_pct: float | None = None,
    revalorisation_loyers_pct: float | None = None,
    revalorisation_charges_pct: float | None = None,
    revalorisation_bien_pct: float | None = None,
    prix_revente: float | None = None,
    horizon_ans: int | None = None,
    tmi_pct: float | None = None,
    refaction_outre_mer: str | None = None,
    revenu_imposable: float | None = None,
    nombre_parts: float | None = None,
    situation: str | None = None,
    domicile: str | None = None,
    annee_debut: int | None = None,
    autres_revenus_activite: float | None = None,
    taux_cotisations_lmp_pct: float | None = None,
    part_terrain_pct: float | None = None,
    duree_mobilier_ans: int | None = None,
    duree_travaux_ans: int | None = None,
    frais_acquisition_en_charge: bool = True,
    residence_services: bool = False,
    renovation_energetique: bool = False,
    part_distribuee_pct: float | None = None,
    taux_reduit_is: bool = True,
    nombre_cedants: int | None = None,
    dispositif: str | None = None,
    pinel_engagement_ans: int | None = None,
    pinel_prorogations: int | None = None,
    surface_habitable: float | None = None,
    code_insee: str | None = None,
    ressources_locataire: float | None = None,
    locataire_en_couple: bool = False,
    locataire_personnes_a_charge: int | None = None,
) -> ResultatInvestissementLocatif | None:
    """Les six régimes du même bien sur l'horizon de détention, ou None si l'essentiel
    manque (prix, loyer, année de départ, et de quoi calculer l'impôt : la tranche ou le
    revenu du foyer).

    Rien d'autre n'est obligatoire : un champ vide vaut zéro (charges, travaux,
    revalorisations), l'usage affiché (ventilation de l'amortissement), ou la durée du
    prêt (horizon). Un régime qui ne s'applique pas (micro au-delà de son plafond, loueur
    professionnel sans ses conditions) reste dans le résultat, avec son motif.
    """
    if prix is None or prix <= 0 or loyer_mensuel is None or loyer_mensuel <= 0:
        return None
    if annee_debut is None:
        return None
    if tmi_pct is not None and tmi_pct not in TMI_VALIDES:
        return None
    if domicile is not None and domicile not in DOMICILES:
        return None
    type_bien = type_bien or "ancien"
    type_pret = type_pret or "amortissable"
    mode_assurance = mode_assurance or "capital_initial"
    if type_pret not in TYPES_PRET or mode_assurance not in MODES_ASSURANCE:
        return None

    def z(x: float | None) -> float:
        return 0.0 if x is None else float(x)

    travaux_v, mobilier_v, apport_v = z(travaux), z(mobilier), z(apport)
    frais_bancaires = z(frais_dossier) + z(frais_garantie)
    tf, copro, pno, entretien_v, autres_ch, ch_meuble = (
        z(taxe_fonciere), z(charges_copropriete), z(assurance_pno), z(entretien),
        z(charges_annuelles), z(charges_meuble),
    )
    gestion, vacance = z(gestion_pct), z(vacance_pct)
    g_loyer, g_charges, g_bien = z(revalorisation_loyers_pct), z(revalorisation_charges_pct), z(revalorisation_bien_pct)
    part_terrain = PART_TERRAIN_USAGE_PCT if part_terrain_pct is None else float(part_terrain_pct)
    duree_mob = DUREE_MOBILIER_USAGE_ANS if duree_mobilier_ans is None else int(duree_mobilier_ans)
    duree_trav = DUREE_TRAVAUX_USAGE_ANS if duree_travaux_ans is None else int(duree_travaux_ans)
    distribuee = z(part_distribuee_pct)
    cedants = 1 if nombre_cedants is None else int(nombre_cedants)
    differe = int(z(differe_mois))
    loyer_meuble = float(loyer_mensuel_meuble) if loyer_mensuel_meuble else float(loyer_mensuel)
    if min(travaux_v, mobilier_v, apport_v, frais_bancaires, tf, copro, pno, entretien_v, autres_ch, ch_meuble) < 0:
        return None
    if not (0 <= vacance < 100) or not (0 <= gestion < 100) or not (0 <= part_terrain < 100):
        return None
    if min(g_loyer, g_charges, g_bien) <= -100 or not (0 <= distribuee <= 100):
        return None
    if duree_mob <= 0 or duree_trav <= 0 or cedants < 1 or differe < 0:
        return None

    def millesime(connus: tuple[int, ...]) -> int | None:
        avant = [a for a in connus if a <= annee_debut]
        return max(avant) if avant else None

    m_ir, m_ps, m_is = (
        millesime(millesimes_impot()),
        millesime(millesimes_prelevements()),
        millesime(millesimes_impot_societes()),
    )
    if m_ir is None or m_ps is None:
        return None
    foyer = _ImpotFoyer(
        millesime=m_ir,
        tmi_pct=tmi_pct,
        refaction_outre_mer=refaction_outre_mer,
        revenu_imposable=revenu_imposable,
        nombre_parts=nombre_parts,
        situation=situation,
        domicile=domicile,
    )
    if not foyer.possible:
        return None
    # Les cotisations du loueur professionnel : le taux saisi prime ; sinon le barème SSI du
    # millésime de départ, en métropole ou en outre-mer hors Mayotte. « Guyane ou Mayotte » ne
    # distingue pas Mayotte, qui a son propre régime : pas de barème, plutôt qu'un montant faux.
    m_ssi = millesime(millesimes_ssi())
    zone_ssi = {None: "metropole", "metropole": "metropole", "guadeloupe_martinique_reunion": "outre_mer"}.get(domicile)
    if taux_cotisations_lmp_pct:
        mode_cotisations = "taux_saisi"
    elif m_ssi is not None and zone_ssi is not None:
        mode_cotisations = "bareme"
    else:
        mode_cotisations = "non_chiffrees"
    bareme_ssi = mode_cotisations == "bareme"

    def cotisations_ssi(brut: float):
        r_ssi = calculer_cotisations_ssi(brut, m_ssi, zone_ssi)
        assert r_ssi is not None
        return r_ssi

    ps_foncier = taux_prelevements_sociaux(m_ps, "revenus_fonciers")
    ps_bic = taux_prelevements_sociaux(m_ps, "patrimoine")
    ps_dividendes = taux_prelevements_sociaux(m_ps, "placement")
    plafond_bic = plafond_micro_bic(m_ps)

    # Le coût et son financement.
    frais_calcules = frais_acquisition is None
    if frais_acquisition is None:
        frais = calculer_frais_notaire(
            prix=prix,
            type_bien=type_bien,
            taux_departemental_pct=taux_dmto_pct,
            departement=departement,
            avec_formalites=True,
        )
        if frais is None:
            return None
        frais_acquisition = frais.total
    if frais_acquisition < 0:
        return None
    cout = prix + frais_acquisition + travaux_v + mobilier_v + frais_bancaires
    if apport_v > cout:
        return None
    emprunt = cout - apport_v
    duree_pret = None
    lignes_pret: list[tuple[float, float, float, float]] = []
    if emprunt > 0.005:
        if taux_annuel_pct is None or duree_ans is None or duree_ans <= 0 or taux_annuel_pct < 0:
            return None
        duree_pret = int(duree_ans)
        lignes_pret = derouler_pret(
            capital=emprunt,
            taux_annuel_pct=float(taux_annuel_pct),
            duree_mois=duree_pret * 12,
            taux_assurance_pct=z(taux_assurance_pct),
            mode_assurance=mode_assurance,
            differe_mois=0 if type_pret == "in_fine" else differe,
            type_pret=type_pret,
        )
    horizon = int(horizon_ans) if horizon_ans else (duree_pret or 20)
    if horizon <= 0:
        return None

    # Les échéances du prêt, année par année (intérêts + assurance, capital, restant).
    def annee_pret(k: int) -> tuple[float, float, float, float]:
        tranche = lignes_pret[(k - 1) * 12:k * 12]
        if not tranche:
            return 0.0, 0.0, 0.0, 0.0
        interets = sum(l[0] for l in tranche)
        assurance = sum(l[2] for l in tranche)
        capital = sum(l[1] for l in tranche)
        return interets, assurance, capital, tranche[-1][3]

    def crd_fin(k: int) -> float:
        if not lignes_pret:
            return 0.0
        idx = min(k * 12, len(lignes_pret)) - 1
        return lignes_pret[idx][3] if k * 12 <= len(lignes_pret) else 0.0

    mensualite = 0.0
    if lignes_pret:
        premier = lignes_pret[differe] if differe < len(lignes_pret) and type_pret != "in_fine" else lignes_pret[0]
        mensualite = premier[0] + premier[1] + premier[2]

    base_bati_direct = prix * (1.0 - part_terrain / 100.0)
    frais_immobilises = 0.0 if frais_acquisition_en_charge else frais_acquisition * (1.0 - part_terrain / 100.0)
    base_amortissable = base_bati_direct + frais_immobilises + travaux_v
    amorts = _amortissements_annuels(
        base_bati=base_bati_direct + frais_immobilises,
        mobilier=mobilier_v,
        duree_mobilier=duree_mob,
        travaux=travaux_v,
        duree_travaux=duree_trav,
        horizon=horizon,
    )
    prix_vente = (
        float(prix_revente)
        if prix_revente is not None and prix_revente > 0
        else prix * (1.0 + g_bien / 100.0) ** horizon
    )

    # LE DISPOSITIF PINEL (docstring du module) : la réduction de chaque année, sur les seuls
    # régimes de location nue. LE DENORMANDIE : même calcul, le prix de revient porte les
    # travaux, qui doivent faire au moins 25 % du coût total de l'opération.
    dispositifs = {**DISPOSITIFS_PINEL, **DISPOSITIFS_DENORMANDIE}
    dispositif = dispositif if dispositif in dispositifs else None
    denormandie = dispositif in DISPOSITIFS_DENORMANDIE
    pinel = None
    motif_dispositif = None
    reduction_par_annee: dict[int, float] = {}
    engagement_initial = 0
    if dispositif is not None:
        engagement_initial = pinel_engagement_ans or ENGAGEMENT_PAR_DEFAUT_ANS
        prorogations = max(0, int(pinel_prorogations or 0))
        if engagement_initial in (6, 9) and horizon >= engagement_initial:
            # Une prorogation que la revente interrompt n'est pas comptée.
            prorogations = min(prorogations, (horizon - engagement_initial) // 3)
        prix_de_revient = prix + frais_acquisition + (travaux_v if denormandie else 0.0)
        travaux_suffisants = travaux_v >= SEUIL_TRAVAUX_DENORMANDIE * prix_de_revient
        pinel = None if denormandie and not travaux_suffisants else calculer_pinel(
            date_investissement=date(annee_debut, 12, 31),
            prix_de_revient=prix_de_revient,
            annee=annee_debut,
            outre_mer=dispositifs[dispositif],
            engagement_initial_ans=engagement_initial,
            prorogations=prorogations,
            surface_habitable=surface_habitable,
            pinel_plus=dispositif == "pinel_plus",
            denormandie=denormandie,
        )
        if pinel is None:
            if denormandie and not 2019 <= annee_debut <= 2028:
                motif_dispositif = (
                    "le dispositif Denormandie est ouvert aux acquisitions du 1er janvier 2019 "
                    "au 31 décembre 2028"
                )
            elif denormandie and not travaux_suffisants:
                motif_dispositif = (
                    "les travaux doivent représenter au moins 25 % du coût total de "
                    "l'opération (prix, frais d'acquisition et travaux)"
                )
            elif not denormandie and not 2014 <= annee_debut <= 2024:
                motif_dispositif = (
                    "le dispositif Pinel est fermé aux investissements réalisés après le "
                    "31 décembre 2024 (et ouvert à partir du 1er septembre 2014)"
                )
            else:
                motif_dispositif = (
                    "l'engagement de location est de six ou neuf ans, avec au plus deux "
                    "prorogations après six ans et une après neuf"
                )
        else:
            reduction_par_annee = dict(pinel.echeancier)
    zone_abc, plafond_loyer, controles = _controles_dispositif(
        pinel, dispositif, code_insee, surface_habitable, float(loyer_mensuel), annee_debut,
        ressources_locataire, locataire_en_couple, locataire_personnes_a_charge or 0,
    )

    def loyers_annee(k: int, meuble: bool) -> tuple[float, float]:
        """(loyers bruts théoriques, loyers encaissés)."""
        base = (loyer_meuble if meuble else float(loyer_mensuel)) * 12.0 * (1.0 + g_loyer / 100.0) ** (k - 1)
        return base, base * (1.0 - vacance / 100.0)

    def charges_annee(k: int, encaisses: float, meuble: bool) -> float:
        fixes = (tf + copro + pno + entretien_v + autres_ch + (ch_meuble if meuble else 0.0)) * (
            1.0 + g_charges / 100.0
        ) ** (k - 1)
        return fixes + encaisses * gestion / 100.0

    scenarios: list[ScenarioRegime] = []

    # Le loueur professionnel : recettes > 23 000 EUR ET > autres revenus d'activité. Il
    # se juge sur la première année, et quand il est rempli il EXCLUT le non-professionnel.
    recettes_1 = loyers_annee(1, True)[1]
    lmp_rempli: bool | None
    if recettes_1 <= SEUIL_RECETTES_LMP:
        lmp_rempli = False
    elif autres_revenus_activite is None:
        lmp_rempli = None
    else:
        lmp_rempli = recettes_1 > float(autres_revenus_activite)

    def flux_particulier(regime: str) -> ScenarioRegime:
        meuble = regime in (MEUBLE_MICRO, LMNP_REEL, LMP)
        annees: list[AnneeRegime] = []
        reports_foncier: list[list[float]] = []  # [rang, reste] : 10 ans sur les fonciers
        reports_bic: list[list[float]] = []  # [rang, reste] : 10 ans sur la location meublée
        ard_immeuble = ard_mobilier = 0.0  # amortissements différés
        amort_ecarte = amort_perdu = 0.0  # non professionnel, depuis 2027
        amort_immeuble_deduit = 0.0
        dernier_brut = 0.0  # le revenu brut social de la dernière année (loueur professionnel)
        reductions_imputees = 0.0
        avertissements: list[str] = []
        for k in range(1, horizon + 1):
            brut, encaisses = loyers_annee(k, meuble)
            charges = charges_annee(k, encaisses, meuble)
            interets, assurance, capital, _ = annee_pret(k)
            frais_fin = interets + assurance + (frais_bancaires if k == 1 else 0.0)
            avant_impot = encaisses - charges - interets - assurance - capital
            amort_deduit = 0.0
            impute_global = 0.0
            ir = ps = cotis = 0.0
            if regime == NU_MICRO:
                resultat = base = encaisses * (1.0 - ABATTEMENT_MICRO_PCT / 100.0)
                ir = foyer.supplement(base)
                ps = base * ps_foncier / 100.0
                reste = 0.0
            elif regime == MEUBLE_MICRO:
                resultat = base = encaisses * (1.0 - ABATTEMENT_MICRO_BIC_PCT / 100.0)
                ir = foyer.supplement(base)
                ps = base * ps_bic / 100.0
                reste = 0.0
            elif regime == NU_REEL:
                deductibles = charges + frais_fin + (travaux_v if k == 1 and travaux_deductibles else 0.0)
                resultat = encaisses - deductibles
                if resultat >= 0:
                    base = resultat - _imputer_reports(reports_foncier, resultat, k, DUREE_REPORT_DEFICIT_FONCIER_ANS)
                    ir = foyer.supplement(base)
                    ps = base * ps_foncier / 100.0
                else:
                    base = 0.0
                    deficit = -resultat
                    # La part qui vient des intérêts (et frais d'emprunt) ne s'impute que
                    # sur les revenus fonciers ; le reste, sur le revenu global dans la
                    # limite annuelle, l'excédent rejoint les reports.
                    part_interets = max(0.0, interets - encaisses)
                    hors_interets = max(0.0, deficit - part_interets)
                    plafond_global = plafond_deficit_global(
                        annee_debut + k - 1,
                        depenses_renovation_energetique=(
                            travaux_v if (renovation_energetique and k == 1 and travaux_deductibles) else 0.0
                        ),
                    )
                    impute_global = min(hors_interets, plafond_global)
                    reports_foncier.append([k, deficit - impute_global])
                    ir = foyer.supplement(-impute_global)
                    # Les reports anciens qui atteignent leur terme s'éteignent.
                    _imputer_reports(reports_foncier, 0.0, k, DUREE_REPORT_DEFICIT_FONCIER_ANS)
                reste = sum(r[1] for r in reports_foncier)
            else:  # LMNP_REEL ou LMP
                frais_acq = frais_acquisition if (k == 1 and frais_acquisition_en_charge) else 0.0
                avant_amort = encaisses - charges - frais_fin - frais_acq
                immeuble_k, mobilier_k = amorts[k - 1]
                annee_k = annee_debut + k - 1
                # Depuis 2027, le non-professionnel déduit au plus 2,5 % de la valeur du logement et
                # 10 000 EUR par an, et perd ce qu'il ne déduit pas (39 C, loi n° 2026-1330, art. 17).
                regle_2027 = (
                    regime == LMNP_REEL and annee_k >= ANNEE_PLAFOND_AMORTISSEMENT and not residence_services
                )
                if regle_2027:
                    admis = amortissement_admis(immeuble_k, annee_k, base=base_amortissable)
                    amort_ecarte += immeuble_k - admis
                    immeuble_k = admis
                    if annee_k > DERNIERE_ANNEE_STOCK_ANTERIEUR:
                        ard_immeuble = ard_mobilier = 0.0
                # L'amortissement ne crée ni n'augmente un déficit (39 C, II, 2 : biens
                # loués par une personne physique, professionnelle ou non) : il se déduit
                # dans la limite du loyer diminué des autres charges, l'excédent se reporte
                # sur les exercices suivants.
                dispo_i, dispo_m = ard_immeuble + immeuble_k, ard_mobilier + mobilier_k
                dispo = dispo_i + dispo_m

                def deduire(plafond: float, dispo: float = dispo) -> float:
                    return min(plafond, dispo) if plafond > 0 and dispo > 0 else 0.0

                cotis_ssi = None
                if regime == LMP and bareme_ssi:
                    # Les cotisations du professionnel sont une charge : elles réduisent le
                    # plafond de l'amortissement, qui fixe le revenu brut sur lequel elles se
                    # calculent (avant leur propre déduction, réforme de l'assiette). Le
                    # point fixe converge : une cotisation croît moins vite que son assiette.
                    deduites = 0.0
                    for _ in range(60):
                        amort_deduit = deduire(avant_amort - deduites)
                        cotis_ssi = cotisations_ssi(avant_amort - amort_deduit)
                        if abs(cotis_ssi.deductible - deduites) < 0.005:
                            break
                        deduites = cotis_ssi.deductible
                else:
                    amort_deduit = deduire(avant_amort)
                if regle_2027:
                    # L'annuité d'abord, puisqu'elle se perd, puis le stock d'avant 2027.
                    annuite, stock = immeuble_k + mobilier_k, ard_immeuble + ard_mobilier
                    pris = min(amort_deduit, annuite)
                    pris_stock = amort_deduit - pris
                    amort_perdu += annuite - pris
                    amort_immeuble_deduit += pris * immeuble_k / annuite if annuite > 0 else 0.0
                    if stock > 0:
                        amort_immeuble_deduit += pris_stock * ard_immeuble / stock
                        ard_immeuble -= pris_stock * ard_immeuble / stock
                        ard_mobilier = stock - pris_stock - ard_immeuble
                elif amort_deduit > 0:
                    part_i = amort_deduit * dispo_i / dispo
                    amort_immeuble_deduit += part_i
                    ard_immeuble, ard_mobilier = dispo_i - part_i, dispo_m - (amort_deduit - part_i)
                else:
                    ard_immeuble, ard_mobilier = dispo_i, dispo_m
                resultat = avant_amort - amort_deduit
                if regime == LMNP_REEL:
                    # Déficit du non-professionnel : sur ses seuls revenus de location
                    # meublée des dix années suivantes (156, I, 1° ter).
                    if resultat >= 0:
                        base = resultat - _imputer_reports(reports_bic, resultat, k, DUREE_REPORT_DEFICIT_LMNP_ANS)
                    else:
                        base = 0.0
                        reports_bic.append([k, -resultat])
                        _imputer_reports(reports_bic, 0.0, k, DUREE_REPORT_DEFICIT_LMNP_ANS)
                    ir = foyer.supplement(base)
                    ps = base * ps_bic / 100.0
                    reste = sum(r[1] for r in reports_bic) + ard_immeuble + ard_mobilier
                else:
                    # Déficit du professionnel : sur le revenu global, sans plafond. Ses
                    # revenus supportent les cotisations sociales au lieu des prélèvements ;
                    # au barème, elles se déduisent du résultat (sauf CSG non déductible et
                    # CRDS) et restent dues au minimum en déficit.
                    dernier_brut = resultat
                    if cotis_ssi is not None:
                        cotis = cotis_ssi.total
                        resultat = resultat - cotis_ssi.deductible
                    else:
                        cotis = max(0.0, resultat) * z(taux_cotisations_lmp_pct) / 100.0
                    base = resultat
                    if resultat < 0:
                        impute_global = -resultat
                    ir = foyer.supplement(resultat)
                    reste = ard_immeuble + ard_mobilier
            reduction = 0.0
            if pinel is not None and regime in (NU_MICRO, NU_REEL):
                reduction = reduction_par_annee.get(annee_debut + k - 1, 0.0)
                impot_foyer = foyer.impot_avec(base if base > 0 else -impute_global)
                if impot_foyer is not None:
                    # La part qui dépasse l'impôt dû est perdue (BOI-IR-RICI-360 § 80).
                    reduction = min(reduction, max(0.0, impot_foyer))
                reductions_imputees += reduction
                if k == horizon and horizon < engagement_initial and reductions_imputees > 0:
                    # Revente avant la fin de l'engagement : tout est repris (RICI-360-40).
                    reduction -= reductions_imputees
                    avertissements.append(
                        f"{LIBELLE_REGIME[regime]} : revendu avant la fin de l'engagement de "
                        f"{engagement_initial}{chr(0xA0)}ans, le bien perd la réduction Pinel, "
                        f"{eur(reductions_imputees)} sont repris l'année de la revente."
                    )
                ir -= reduction
            impots = ir + ps + cotis
            annees.append(
                AnneeRegime(
                    rang=k,
                    millesime=annee_debut + k - 1,
                    loyers=_e(encaisses),
                    charges=_e(charges),
                    frais_financiers=_e(frais_fin),
                    amortissement_deduit=_e(amort_deduit),
                    resultat_fiscal=_e(resultat),
                    base_imposable=_e(max(0.0, base)),
                    deficit_impute_revenu_global=_e(impute_global),
                    reports=_e(reste),
                    impot_revenu=_e(ir),
                    prelevements_sociaux=_e(ps),
                    cotisations_sociales=_e(cotis),
                    impot_societes=0.0,
                    impot_distribution=0.0,
                    tresorerie_avant_impot=_e(avant_impot),
                    tresorerie_apres_impot=_e(avant_impot - impots),
                    capital_restant_du=_e(crd_fin(k)),
                    reduction_impot=_e(reduction),
                )
            )

        # La revente au terme.
        crd = crd_fin(horizon)
        if regime == LMP:

            def cotisations_marginales(montant: float, brut: float = dernier_brut) -> tuple[float, float]:
                """(cotisations, part déductible) qu'ajoute une plus-value à court terme,
                comptée dans le revenu professionnel de la dernière année."""
                if bareme_ssi:
                    avant, apres = cotisations_ssi(brut), cotisations_ssi(brut + montant)
                    return apres.total - avant.total, apres.deductible - avant.deductible
                return montant * z(taux_cotisations_lmp_pct) / 100.0, 0.0

            # Les recettes de l'art. 151 septies : la moyenne des deux années civiles qui
            # précèdent la cession, soit les deux dernières années simulées.
            dernieres = [a.loyers for a in annees[-2:]]
            sortie = _sortie_professionnelle(
                prix_vente=prix_vente,
                prix=prix,
                frais_acquisition=0.0 if frais_acquisition_en_charge else frais_acquisition,
                travaux=travaux_v,
                amortissements=amort_immeuble_deduit,
                horizon=horizon,
                recettes=sum(dernieres) / len(dernieres),
                foyer=foyer,
                ps_pct=ps_bic,
                cotisations_marginales=cotisations_marginales,
                crd=crd,
            )
        else:
            # Amortis en meublé au réel, ils ont servi ; le forfait reste.
            travaux_non_deduits = (
                travaux_v
                if regime in (NU_MICRO, MEUBLE_MICRO) or (regime == NU_REEL and not travaux_deductibles)
                else 0.0
            )
            pv = calculer_plus_value_immobiliere(
                prix_achat=prix,
                prix_vente=prix_vente,
                duree_detention_ans=horizon,
                annee_cession=m_ps,
                forfait_travaux=True,
                frais_acquisition_reels=frais_acquisition,
                travaux_reels=travaux_non_deduits,
                amortissements_deduits=amort_immeuble_deduit if regime == LMNP_REEL else 0.0,
                nombre_cedants=cedants,
            )
            if pv is None:
                return ScenarioRegime(regime=regime, applicable=False, motif="la plus-value de sortie ne se calcule pas")
            detail = [("Impôt sur le revenu (19 %)", pv.impot_ir), ("Prélèvements sociaux", pv.prelevements_sociaux)]
            if pv.surtaxe > 0:
                detail.append(("Surtaxe des plus-values élevées", pv.surtaxe))
            sortie = SortieRegime(
                prix_vente=_e(prix_vente),
                capital_restant_du=_e(crd),
                plus_value=pv.plus_value_brute,
                impot_plus_value=pv.imposition_totale,
                detail_impot=tuple(detail),
                net_revente=_e(prix_vente - crd - pv.imposition_totale),
            )
            if amort_ecarte + amort_perdu >= 1:
                avertissements.append(
                    "Depuis 2027, l'amortissement d'un meublé non professionnel est limité à 2,5 % de la valeur "
                    "du logement et à 10 000 € par an et par foyer, et ne se reporte plus : sur la durée, "
                    f"{eur(amort_ecarte + amort_perdu)} ne sont pas déduits (loi n° 2026-1330, art. 17)."
                )
            if regime == LMNP_REEL and amort_immeuble_deduit > 0:
                avertissements.append(
                    f"À la revente, les {eur(amort_immeuble_deduit)} d'amortissements de "
                    "l'immeuble déduits réduisent le prix d'acquisition (cessions depuis le "
                    "15 février 2025) : la plus-value en est majorée."
                )
        if regime == LMP and mode_cotisations == "non_chiffrees":
            avertissements.append(
                "Cotisations sociales du loueur professionnel non chiffrées"
                + (
                    " (Guyane ou Mayotte : Mayotte a son propre barème)"
                    if domicile == "guyane_mayotte"
                    else " (barème des indépendants non publié pour cette année)"
                )
                + " : saisir leur taux global pour comparer ce régime."
            )
        return _conclure(regime, annees, sortie, apport_v, cout, tuple(avertissements))

    def flux_sci_is() -> ScenarioRegime:
        annees: list[AnneeRegime] = []
        tresorerie_sci = 0.0
        compte_courant = 0.0
        deficits = 0.0  # report en avant, sans limite de durée (montant)
        reserves = 0.0  # résultats nets non distribués
        amort_cumul = 0.0
        flux_associe: list[float] = []
        benefice_dernier = impot_is_dernier = 0.0
        for k in range(1, horizon + 1):
            _, encaisses = loyers_annee(k, False)
            # La société loue NU (loyers nus) : ni les charges propres au meublé, ni
            # l'amortissement du mobilier. Le mobilier saisi reste au coût et sort pour sa
            # valeur nette à la revente.
            charges = charges_annee(k, encaisses, False)
            interets, assurance, capital, _ = annee_pret(k)
            frais_fin = interets + assurance + (frais_bancaires if k == 1 else 0.0)
            frais_acq = frais_acquisition if (k == 1 and frais_acquisition_en_charge) else 0.0
            immeuble_k, _mobilier_k = amorts[k - 1]
            amort = immeuble_k
            amort_cumul += amort
            resultat = encaisses - charges - frais_fin - frais_acq - amort
            if resultat > 0:
                impute = min(deficits, resultat)
                deficits -= impute
                benefice = resultat - impute
            else:
                deficits += -resultat
                benefice = 0.0
            is_ = calculer_impot_societes(benefice=benefice, annee=m_is, taux_reduit=taux_reduit_is)
            impot_is = is_.impot if is_ is not None else 0.0
            benefice_dernier, impot_is_dernier = benefice, impot_is
            net_comptable = resultat - impot_is
            reserves += net_comptable
            avant = encaisses - charges - interets - assurance - capital
            tresorerie_sci += avant - impot_is
            dividende = 0.0
            if distribuee > 0 and net_comptable > 0:
                dividende = max(0.0, min(net_comptable * distribuee / 100.0, tresorerie_sci, reserves))
                tresorerie_sci -= dividende
                reserves -= dividende
            pfu = dividende * (12.8 + ps_dividendes) / 100.0
            injection = 0.0
            if tresorerie_sci < 0:
                injection = -tresorerie_sci
                compte_courant += injection
                tresorerie_sci = 0.0
            flux = dividende - pfu - injection
            flux_associe.append(flux)
            annees.append(
                AnneeRegime(
                    rang=k,
                    millesime=annee_debut + k - 1,
                    loyers=_e(encaisses),
                    charges=_e(charges),
                    frais_financiers=_e(frais_fin),
                    amortissement_deduit=_e(amort),
                    resultat_fiscal=_e(resultat),
                    base_imposable=_e(benefice),
                    deficit_impute_revenu_global=0.0,
                    reports=_e(deficits),
                    impot_revenu=0.0,
                    prelevements_sociaux=0.0,
                    cotisations_sociales=0.0,
                    impot_societes=_e(impot_is),
                    impot_distribution=_e(pfu),
                    tresorerie_avant_impot=_e(avant),
                    tresorerie_apres_impot=_e(flux),
                    capital_restant_du=_e(crd_fin(k)),
                )
            )
        # La sortie : plus-value sur valeur nette comptable, impôt de la société, puis le
        # remboursement du compte courant et de l'apport, et la distribution du reste.
        crd = crd_fin(horizon)
        # Valeur nette comptable : le coût des actifs (frais d'acquisition compris quand ils
        # ont été immobilisés) moins tous les amortissements pratiqués. Le mobilier, réputé
        # sans valeur à la revente, sort pour sa valeur nette.
        valeur_nette = (
            prix
            + travaux_v
            + mobilier_v
            + (0.0 if frais_acquisition_en_charge else frais_acquisition)
            - amort_cumul
        )
        plus_value = prix_vente - valeur_nette
        imposable = plus_value
        if imposable > 0:
            impute = min(deficits, imposable)
            imposable -= impute
        # LA VENTE TOMBE DANS LE DERNIER EXERCICE : le bénéfice de l'année et la plus-value
        # forment un seul résultat, et le taux réduit de 15 % ne joue qu'une fois.  L'impôt de la
        # plus-value est ce que la vente ajoute à l'impôt de l'exercice.
        is_total = calculer_impot_societes(
            benefice=max(0.0, benefice_dernier + imposable), annee=m_is, taux_reduit=taux_reduit_is
        )
        impot_pv = (is_total.impot if is_total is not None else 0.0) - impot_is_dernier
        reserves += plus_value - impot_pv
        tresorerie_sci += prix_vente - crd - impot_pv
        rembourse = min(max(0.0, tresorerie_sci), compte_courant + apport_v)
        tresorerie_sci -= rembourse
        dividende = max(0.0, min(tresorerie_sci, reserves))
        pfu = dividende * (12.8 + ps_dividendes) / 100.0
        reste = tresorerie_sci - dividende  # retour de capital au-delà des réserves
        net = rembourse + dividende - pfu + max(0.0, reste)
        sortie = SortieRegime(
            prix_vente=_e(prix_vente),
            capital_restant_du=_e(crd),
            plus_value=_e(plus_value),
            impot_plus_value=_e(impot_pv + pfu),
            detail_impot=(
                ("Impôt sur les sociétés sur la plus-value", _e(impot_pv)),
                ("Prélèvement forfaitaire sur la distribution finale", _e(pfu)),
            ),
            net_revente=_e(net),
        )
        avert = (
            "À l'impôt sur les sociétés, la plus-value se calcule sur la valeur nette "
            f"comptable ({eur(valeur_nette)}) : les {eur(amort_cumul)} d'amortissements "
            "reviennent à la sortie, sans abattement pour durée de détention.",
        )
        return _conclure(SCI_IS, annees, sortie, apport_v, cout, avert)

    for regime in REGIMES:
        if regime == NU_MICRO:
            # Les seuils se jugent sur les loyers ENCAISSÉS (le revenu brut de l'année, art.
            # 32 ; les recettes, art. 50-0), vacance déduite.
            depasse = [k for k in range(1, horizon + 1) if loyers_annee(k, False)[1] > PLAFOND_MICRO_FONCIER]
            if depasse:
                scenarios.append(
                    ScenarioRegime(
                        regime=regime,
                        applicable=False,
                        motif=(
                            f"les loyers dépassent {eur(PLAFOND_MICRO_FONCIER)} par an "
                            f"(année {depasse[0]}) : le micro-foncier n'est plus ouvert"
                        ),
                    )
                )
                continue
        if regime in (MEUBLE_MICRO, LMNP_REEL) and lmp_rempli:
            scenarios.append(
                ScenarioRegime(
                    regime=regime,
                    applicable=False,
                    motif=(
                        "les conditions du loueur professionnel sont remplies : le régime "
                        "non professionnel n'est pas ouvert"
                    ),
                )
            )
            continue
        if regime == MEUBLE_MICRO:
            if plafond_bic is None:
                scenarios.append(ScenarioRegime(regime=regime, applicable=False, motif="plafond du millésime non publié"))
                continue
            depasse = [k for k in range(1, horizon + 1) if loyers_annee(k, True)[1] > plafond_bic]
            if depasse:
                scenarios.append(
                    ScenarioRegime(
                        regime=regime,
                        applicable=False,
                        motif=f"les recettes dépassent {eur(plafond_bic)} (année {depasse[0]})",
                    )
                )
                continue
        if regime == LMP and not lmp_rempli:
            motif = (
                f"recettes de {eur(recettes_1)}, au plus {eur(SEUIL_RECETTES_LMP)} : statut non professionnel"
                if lmp_rempli is False and recettes_1 <= SEUIL_RECETTES_LMP
                else (
                    "recettes au plus égales aux autres revenus d'activité du foyer : statut non professionnel"
                    if lmp_rempli is False
                    else "les autres revenus d'activité du foyer ne sont pas connus : le statut ne se juge pas"
                )
            )
            scenarios.append(ScenarioRegime(regime=regime, applicable=False, motif=motif))
            continue
        if regime == SCI_IS:
            if m_is is None or ps_dividendes is None:
                scenarios.append(ScenarioRegime(regime=regime, applicable=False, motif="barème de l'impôt sur les sociétés non publié"))
                continue
            scenarios.append(flux_sci_is())
            continue
        scenarios.append(flux_particulier(regime))

    applicables = [s for s in scenarios if s.applicable]
    meilleur = max(applicables, key=lambda s: s.enrichissement_net).regime if applicables else None

    rendement_brut = float(loyer_mensuel) * 12.0 / prix * 100.0
    _, enc1 = loyers_annee(1, False)
    rendement_net = (enc1 - charges_annee(1, enc1, False)) / cout * 100.0

    return ResultatInvestissementLocatif(
        prix=prix,
        frais_acquisition=_e(frais_acquisition),
        frais_acquisition_calcules=frais_calcules,
        travaux=_e(travaux_v),
        mobilier=_e(mobilier_v),
        frais_bancaires=_e(frais_bancaires),
        cout_total=_e(cout),
        apport=_e(apport_v),
        emprunt=_e(emprunt),
        mensualite=round(mensualite, 2),
        duree_ans=duree_pret,
        taux_annuel_pct=taux_annuel_pct,
        type_pret=type_pret,
        horizon_ans=horizon,
        annee_debut=annee_debut,
        millesime_ir=m_ir,
        millesime_ps=m_ps,
        mode_impot=foyer.mode,
        tmi_pct=foyer.tmi_pct,
        loyer_annuel_nu=_e(float(loyer_mensuel) * 12.0),
        loyer_annuel_meuble=_e(loyer_meuble * 12.0),
        rendement_brut_pct=float(arrondi_half_up(rendement_brut, 2)),
        rendement_brut_meuble_pct=float(arrondi_half_up(loyer_meuble * 12.0 / prix * 100.0, 2)),
        rendement_net_pct=float(arrondi_half_up(rendement_net, 2)),
        scenarios=tuple(scenarios),
        meilleur_regime=meilleur,
        part_terrain_pct=part_terrain,
        nombre_cedants=cedants,
        refaction_outre_mer_pct=foyer.refaction_pct,
        refaction_ecartee=foyer.refaction_ecartee,
        cotisations_lmp=mode_cotisations,
        millesime_ssi=m_ssi if mode_cotisations == "bareme" else None,
        zone_ssi=zone_ssi if mode_cotisations == "bareme" else None,
        dispositif=dispositif,
        pinel=pinel,
        motif_dispositif=motif_dispositif,
        zone_abc=zone_abc,
        plafond_loyer_mensuel=plafond_loyer,
        controles_dispositif=controles,
    )


LIBELLE_ZONE_ABC = {
    "a_bis": "A bis", "a": "A", "b1": "B1", "b2": "B2", "c": "C",
    "dom": "outre-mer (DOM, Saint-Martin, Saint-Pierre-et-Miquelon)",
    "pacifique": "outre-mer (Polynésie, Nouvelle-Calédonie, Wallis-et-Futuna)",
}
# Le Pinel de métropole hors des zones tendues (art. 199 novovicies, IV du CGI).
_ZONES_HORS_PINEL = ("b2", "c")


def _controles_dispositif(
    pinel: ResultatPinel | None, dispositif: str | None, code_insee: str | None,
    surface: float | None, loyer_mensuel: float, annee: int,
    ressources: float | None = None, en_couple: bool = False, personnes_a_charge: int = 0,
) -> tuple[str | None, float | None, tuple[str, ...]]:
    """(zone ABC, plafond de loyer mensuel, alertes) du dispositif appliqué : la commune du
    Denormandie (ACV ou ORT) et le plafond de loyer de la zone (docstring du module). Rien sans
    dispositif appliqué ni commune.
    """
    if pinel is None or not code_insee:
        return None, None, ()
    alertes: list[str] = []
    if dispositif in DISPOSITIFS_DENORMANDIE and commune_hors_acv_et_ort(code_insee):
        alertes.append(
            "Denormandie : commune ni Action cœur de ville ni ORT, éligibilité à vérifier "
            "(art. 199 novovicies du CGI)."
        )
    if pinel.outre_mer:
        zone = zone_outre_mer_de_la_commune(code_insee)
        if zone is None:
            alertes.append(
                "Dispositif outre-mer : la commune saisie n'est pas d'outre-mer, éligibilité "
                "à vérifier (art. 199 novovicies du CGI)."
            )
    else:
        zone = zone_abc_de_la_commune(code_insee)
        if dispositif not in DISPOSITIFS_DENORMANDIE and zone in _ZONES_HORS_PINEL:
            alertes.append(
                f"Pinel : commune en zone {LIBELLE_ZONE_ABC[zone]}, hors des zones A bis, A et "
                "B1 exigées depuis 2018, éligibilité à vérifier (art. 199 novovicies du CGI)."
            )
    plafond = None
    if zone and surface and surface > 0:
        plafond = plafond_loyer_mensuel(zone, float(surface) + MARGE_ANNEXES_M2, annee)
        plafond = None if plafond is None else round(plafond, 2)
        if plafond is not None and loyer_mensuel > plafond:
            alertes.append(
                f"Le loyer de {eur(loyer_mensuel)} par mois dépasse le plafond de "
                f"{eur(plafond)} de la zone {LIBELLE_ZONE_ABC[zone]} (art. 199 novovicies du CGI)."
            )
    if zone and ressources is not None and ressources > 0:
        plafond_ressources = plafond_ressources_locataire(zone, en_couple, personnes_a_charge, annee)
        if plafond_ressources is not None and ressources > plafond_ressources:
            alertes.append(
                f"Les ressources du locataire, {eur(ressources)}, dépassent le plafond de "
                f"{eur(plafond_ressources)} de la zone {LIBELLE_ZONE_ABC[zone]} "
                "(art. 199 novovicies du CGI)."
            )
    return zone, plafond, tuple(alertes)


def _conclure(
    regime: str,
    annees: list[AnneeRegime],
    sortie: SortieRegime,
    apport: float,
    cout: float,
    avertissements: tuple[str, ...],
) -> ScenarioRegime:
    """Les agrégats d'un régime : flux de l'investisseur, TRI, enrichissement."""
    flux = [-apport] + [a.tresorerie_apres_impot for a in annees]
    flux[-1] += sortie.net_revente
    impots = sum(
        a.impot_revenu + a.prelevements_sociaux + a.cotisations_sociales + a.impot_societes + a.impot_distribution
        for a in annees
    )
    tresorerie = sum(a.tresorerie_apres_impot for a in annees)
    n = len(annees)
    nette_nette = sum(
        a.loyers
        - a.charges
        - (a.impot_revenu + a.prelevements_sociaux + a.cotisations_sociales + a.impot_societes + a.impot_distribution)
        for a in annees
    ) / n / cout * 100.0
    return ScenarioRegime(
        regime=regime,
        applicable=True,
        motif="",
        annees=tuple(annees),
        sortie=sortie,
        impots_cumules=_e(impots),
        tresorerie_cumulee=_e(tresorerie),
        effort_mensuel_annee_1=float(arrondi_half_up(-annees[0].tresorerie_apres_impot / 12.0, 0)),
        effort_mensuel_moyen=float(arrondi_half_up(-tresorerie / n / 12.0, 0)),
        enrichissement_net=_e(sum(flux)),
        tri_pct=_tri(flux),
        rentabilite_nette_nette_pct=float(arrondi_half_up(nette_nette, 2)),
        avertissements=avertissements,
    )


def _sortie_professionnelle(
    *,
    prix_vente: float,
    prix: float,
    frais_acquisition: float,
    travaux: float,
    amortissements: float,
    horizon: int,
    recettes: float,
    foyer: _ImpotFoyer,
    ps_pct: float,
    cotisations_marginales,
    crd: float,
) -> SortieRegime:
    """La plus-value professionnelle du loueur professionnel (art. 39 duodecies) : à court
    terme à hauteur des amortissements déduits, imposée au barème avec le résultat et soumise
    aux cotisations sociales (barème des indépendants, ou taux saisi) ; à long terme au-delà, au taux
    de 12,8 % (art. 39 quindecies) et aux prélèvements sociaux, après l'abattement de 10 %
    par année au-delà de la cinquième (art. 151 septies B) ; exonérée en tout ou partie
    après cinq ans d'activité sous les seuils de recettes de l'art. 151 septies."""
    from calculateurs_charlie.fiscalite.lmnp import (
        abattement_151_septies_b,
        exoneration_151_septies,
    )

    valeur_nette = prix + frais_acquisition + travaux - amortissements
    plus_value = prix_vente - valeur_nette
    court = min(max(0.0, plus_value), amortissements)
    long_ = max(0.0, plus_value - court)
    part_exoneree = exoneration_151_septies(recettes=recettes, annees_activite=horizon)
    court_impose = court * (1.0 - part_exoneree)
    long_impose = long_ * (1.0 - part_exoneree) * (1.0 - abattement_151_septies_b(horizon))
    cotis_court, deductible_court = cotisations_marginales(court_impose) if court_impose > 0 else (0.0, 0.0)
    impot_court = foyer.supplement(court_impose - deductible_court) + cotis_court
    impot_long = long_impose * (12.8 + ps_pct) / 100.0
    total = impot_court + impot_long
    detail = (
        ("Plus-value à court terme (barème et cotisations sociales)", _e(impot_court)),
        ("Plus-value à long terme (12,8 % et prélèvements sociaux)", _e(impot_long)),
    )
    return SortieRegime(
        prix_vente=_e(prix_vente),
        capital_restant_du=_e(crd),
        plus_value=_e(plus_value),
        impot_plus_value=_e(total),
        detail_impot=detail,
        net_revente=_e(prix_vente - crd - total),
    )


def libelle_regime(regime: str) -> str:
    return LIBELLE_REGIME.get(regime, regime)


def lecture_investissement_locatif(r: ResultatInvestissementLocatif) -> tuple[str, ...]:
    lecture = [
        (
            f"Le bien coûte {eur(r.cout_total)} tout compris ({eur(r.prix)} de prix, "
            f"{eur(r.frais_acquisition)} de frais d'acquisition"
            + (f", {eur(r.travaux)} de travaux" if r.travaux > 0 else "")
            + (f", {eur(r.mobilier)} de mobilier" if r.mobilier > 0 else "")
            + f") : rendement brut de {pct_fr(r.rendement_brut_pct)}, net de charges de "
            f"{pct_fr(r.rendement_net_pct)}."
        ),
    ]
    if r.emprunt > 0:
        lecture.append(
            f"Financé par {eur(r.apport)} d'apport et {eur(r.emprunt)} d'emprunt, il "
            f"demande {eur(r.mensualite)} par mois, assurance comprise."
        )
    applicables = [s for s in r.scenarios if s.applicable]
    if r.meilleur_regime is not None:
        meilleur = next(s for s in applicables if s.regime == r.meilleur_regime)
        lecture.append(
            f"Sur {r.horizon_ans} ans, revente comprise, le régime qui enrichit le plus est "
            f"« {libelle_regime(meilleur.regime)} » : {eur(meilleur.enrichissement_net)} "
            "d'enrichissement net"
            + (f", taux de rendement interne de {pct_fr(meilleur.tri_pct)}" if meilleur.tri_pct is not None else "")
            + "."
        )
        if meilleur.effort_mensuel_moyen > 0:
            lecture.append(
                f"Il demande en moyenne {eur(meilleur.effort_mensuel_moyen)} d'effort net "
                "d'épargne par mois sur la durée."
            )
        else:
            lecture.append(
                f"Il dégage en moyenne {eur(-meilleur.effort_mensuel_moyen)} par mois après "
                "impôt : l'opération s'autofinance."
            )
    nom_dispositif = "Denormandie" if r.dispositif in DISPOSITIFS_DENORMANDIE else "Pinel"
    if r.pinel is not None:
        p = r.pinel
        lecture.append(
            f"Le dispositif {nom_dispositif} ({p.engagement_initial_ans}{chr(0xA0)}ans"
            + (f" et {p.prorogations} prorogation" + ("s" if p.prorogations > 1 else "") if p.prorogations else "")
            + f") ouvre {eur(p.reduction_totale)} de réduction d'impôt, de {p.annee_debut} à "
            f"{p.annee_fin}, sur une base de {eur(p.base)} : en location nue seulement, il "
            "s'ajoute aux régimes nus."
        )
    elif r.dispositif is not None and r.motif_dispositif:
        lecture.append(f"{nom_dispositif} : non appliqué, {r.motif_dispositif}.")
    fermes = [s for s in r.scenarios if not s.applicable]
    for s in fermes:
        lecture.append(f"{libelle_regime(s.regime)} : non retenu, {s.motif}.")
    return tuple(lecture)
