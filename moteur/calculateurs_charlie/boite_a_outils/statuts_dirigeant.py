"""Comparer les statuts du dirigeant : le même résultat, le même foyer, quatre statuts.

Un dirigeant (artisan, commerçant, profession libérale, réglementée ou non) hésite entre exercer
en entreprise individuelle et exercer en société. Pour un même résultat avant sa rémunération et
un même foyer fiscal, le calculateur chiffre côte à côte, chacun à SA meilleure répartition entre
rémunération et dividendes :
- l'entreprise individuelle à l'impôt sur le revenu (bénéfices industriels et commerciaux, ou non
  commerciaux pour une profession libérale) : tout le résultat est le revenu de l'entrepreneur, il
  n'y a rien à répartir ;
- l'entreprise individuelle à l'impôt sur les sociétés (CGI, art. 1655 sexies) ;
- le gérant majoritaire de SARL, d'EURL ou de SELARL ;
- le président de SAS, de SASU ou de SELAS. Chaque statut sort ses cotisations, son impôt sur les
  sociétés, l'impôt sur le revenu que l'activité ajoute au foyer, les prélèvements sur le
  dividende, le revenu disponible et l'écart au meilleur ; puis les droits sociaux que le moteur
  public expose.

QUI CALCULE QUOI. Le balayage des partages est celui du calculateur « Rémunération ou dividendes »
(`dirigeant.balayer_les_partages`) : cotisations par le moteur public de l'URSSAF, impôts par les
moteurs millésimés. AUCUN TAUX DE COTISATION ICI : ce module pose des situations et lit des
montants.

LES RÈGLES DE CHAQUE STATUT, ET LEURS SOURCES :
- ENTREPRISE INDIVIDUELLE À L'IR : le moteur public pose `entreprise . imposition = IR`, le
  résultat fiscal est le chiffre d'affaires moins les cotisations, et le revenu imposable son «
  revenu professionnel » (le résultat, plus la CSG non déductible). Pas de déduction forfaitaire
  de 10 % : elle ne vaut que pour les traitements, salaires et rémunérations de l'article 62 du
  CGI.
- ENTREPRISE INDIVIDUELLE À L'IS : sa rémunération suit l'article 62 du CGI (art. 1655 sexies) ;
  la part de ses dividendes qui dépasse 10 % du BÉNÉFICE NET de l'exercice précédent supporte des
  cotisations (règle « indépendant . dividendes . soumis à cotisations sociales » du moteur
  public). Sans ce bénéfice, celui de l'exercice simulé, et l'hypothèse se dit.
- GÉRANT MAJORITAIRE DE SARL, D'EURL OU DE SELARL : travailleur indépendant (le moteur public ne
  distingue aucune règle propre à la SELARL : sa catégorie juridique n'entre dans aucun calcul de
  `modele-ti`). Le dividende au-delà de 10 % du capital, des primes et des comptes courants
  supporte des cotisations.
- PRÉSIDENT DE SAS, DE SASU OU DE SELAS : assimilé salarié, régime général (Code de la sécurité
  sociale, art. L311-3, 23° : « les présidents et dirigeants des sociétés par actions simplifiées
  et des sociétés d'exercice libéral par actions simplifiées » ; Cass. 2e civ., 24 mai 2017, n°
  16-18.834 : le dirigeant de SELAS affilié au régime général ne doit plus de cotisation à la
  caisse de son ancienne profession libérale). Retraite complémentaire Agirc-Arrco. Le moteur
  public ne porte, pour l'assimilé salarié, aucune caisse de profession libérale : il n'y en a pas
  à porter.

LES SEL ET L'IMPÔT SUR LE REVENU. Depuis l'imposition des revenus de 2024, la rémunération qu'un
associé de SEL perçoit pour l'exercice de sa profession dans la société relève des bénéfices non
commerciaux (BOI-RSA-GER-10-30, § 520) ; seule celle de ses fonctions de dirigeant reste à
l'article 62 (gérant majoritaire) ou aux traitements et salaires (président), et la rémunération
qui ne s'en distingue pas reste entière à l'article 62 (§ 540). Le calcul retient une rémunération
de DIRIGEANT, non ventilée : la déduction de 10 % s'applique, et la note le dit. Le Conseil d'État
a annulé la part forfaitaire de 5 % qui la ventilait d'office (CE, 8 avril 2025, n° 492154).

LES PROFESSIONS LIBÉRALES RÉGLEMENTÉES QUE LE MOTEUR PUBLIC CALCULE (`modele-ti` 0.1.0, règle «
indépendant . profession libérale . réglementée . métier ») : médecin (CARMF, secteur 1, 2 ou non
conventionné), auxiliaire médical (CARPIMKO), chirurgien-dentiste et sage-femme (CARCDSF),
pharmacien (CAVP), avocat (CNBF), expert-comptable (CAVEC), et les métiers rattachés à la Cipav.
Ce qu'il ne calcule pas se REFUSE, statut par statut, jamais avec un taux écrit ici :
- vétérinaire (CARPV) et agent général d'assurance (CAVAMAC) : absents du moteur public ;
- notaire (CPRN) et officier ministériel (CAVOM) : nommés par le moteur public, mais « les règles
  de cotisation et de protection sociale ne sont pas implémentées ». Le président de SAS ou de
  SELAS, assimilé salarié, se calcule quelle que soit la profession.

OUTRE-MER. Guyane, Mayotte et les deux premières années d'activité : refusés, mêmes motifs.

LES DROITS SOCIAUX que le moteur public rend. Au meilleur partage de chaque statut : trimestres de
retraite validés dans l'année, points de retraite acquis dans l'année (régime nommé), indemnité
journalière maladie, pension d'invalidité totale. N'en sont pas repris :
- la pension de retraite estimée : le moteur la projette sur une carrière entière au même revenu,
  ce qui n'est pas une donnée du calcul ;
- le capital décès : celui du régime général est une valeur fixe du moteur public, qui n'est plus
  celle de l'année ;
- l'invalidité d'une profession libérale : elle relève de sa caisse, et le moteur public y
  applique la formule des artisans et commerçants ;
- la retraite complémentaire des caisses de professions libérales réglementées (CARMF, CARPIMKO,
  ...) et de la CNBF : le moteur public n'en expose pas les points ;
- les droits d'un indépendant établi outre-mer : l'effet de l'exonération sur ses droits n'est pas
  chiffré par le moteur public.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from datetime import date

from calculateurs_charlie.boite_a_outils.dirigeant import (
    _DEPARTEMENT_DU_DOMICILE,
    _SEUIL_DIVIDENDES_TNS_PCT,
    ACTIVITE,
    DEPARTEMENT,
    GERANT_MAJORITAIRE,
    IMPOSITION_SOCIETE,
    MODELE_INDEPENDANT,
    PRESIDENT_SAS,
    TI_ASSIETTE,
    TI_COTISATIONS,
    TI_IMPOSABLE,
    TI_NETTE,
    Evaluateur,
    MoteurSocialIndisponible,
    Scenario,
    _nombre,
    balayer_les_partages,
    millesimes_dirigeant,
)
from calculateurs_charlie.fiscalite.exonerations_ssi_outre_mer import (
    ANCIENNETES,
    DEUX_PREMIERES_ANNEES,
    QUATRIEME_ANNEE_ET_PLUS,
    calculer_exoneration_outre_mer,
)
from calculateurs_charlie.boite_a_outils.droits_du_dirigeant import (
    EpargneRetraite,
    Pension,
    maintenir_la_pension,
    prevoyance,
    projeter_pension,
    regime_retraite,
)
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

EI_IR = "ei_ir"
EI_IS = "ei_is"
STATUTS_COMPARES = (EI_IR, EI_IS, GERANT_MAJORITAIRE, PRESIDENT_SAS)
_INDEPENDANTS = (EI_IR, EI_IS, GERANT_MAJORITAIRE)

# L'activité ou la caisse de la profession, telle que le catalogue la nomme. Les caisses
# reprennent les codes du diagnostic de prévoyance (`prevoyance.obligatoire.CAISSES`).
ACTIVITES_NON_REGLEMENTEES = ("commerciale", "artisanale", "liberale")
CAISSES_DU_MOTEUR = {
    "carmf": "santé . médecin",
    "carpimko": "santé . auxiliaire médical",
    "carcdsf_dentiste": "santé . chirurgien-dentiste",
    "carcdsf_sage_femme": "santé . sage-femme",
    "cavp": "santé . pharmacien",
    "cnbf": "juridique . avocat",
    "cavec": "expert-comptable",
    "cipav": "rattaché Cipav",
}
# Ce que le moteur public ne calcule pas, et le motif.
CAISSES_HORS_MOTEUR = {
    "carpv": "Les vétérinaires (CARPV) ne sont pas dans le moteur public de l'URSSAF.",
    "cavamac": "Les agents généraux d'assurance (CAVAMAC) ne sont pas dans le moteur public de l'URSSAF.",
    "cprn": (
        "Le moteur public de l'URSSAF nomme les notaires mais n'implémente pas les règles "
        "de cotisation de la CPRN."
    ),
    "cavom": (
        "Le moteur public de l'URSSAF nomme les officiers ministériels mais n'implémente pas "
        "les règles de cotisation de la CAVOM."
    ),
}
PROFESSIONS = (*ACTIVITES_NON_REGLEMENTEES, *CAISSES_DU_MOTEUR, *CAISSES_HORS_MOTEUR)
SECTEURS_MEDECIN = {"secteur_1": "'S1'", "secteur_2": "'S2'", "non_conventionne": "'non conventionné'"}

_METIER = "indépendant . profession libérale . réglementée . métier"
_REGLEMENTEE = "entreprise . activité . libérale . réglementée"
_SECTEUR = f"{_METIER} . santé . médecin . secteur"
_TYPE_BENEFICES = "entreprise . imposition . IR . type de bénéfices"
_MICRO = "entreprise . imposition . IR . régime micro-fiscal"
_CHIFFRE_AFFAIRES = "entreprise . chiffre d'affaires"
_CHARGES = "entreprise . charges"

# Les droits sociaux que le moteur public rend, et leur unité.
TRIMESTRES_TI = "protection sociale . retraite . base . trimestres"
TRIMESTRES_AS = "protection sociale . retraite . trimestres"
POINTS_RCI = "protection sociale . retraite . complémentaire . RCI . points acquis"
POINTS_CIPAV = "protection sociale . retraite . complémentaire . Cipav . points acquis"
POINTS_CNAVPL = "protection sociale . retraite . base . CNAVPL . points acquis"
POINTS_AGIRC_ARRCO = "protection sociale . retraite . complémentaire . AGIRC ARRCO . points acquis"
INDEMNITE_JOURNALIERE = "protection sociale . maladie . arrêt maladie"
# Le revenu que chaque statut COTISE, qui nourrit la retraite et la prévoyance : le salaire
# brut d'un assimilé salarié, l'assiette sociale d'un indépendant.
BASE_AS = "assimilé salarié . rémunération . brute"
BASE_TI = TI_ASSIETTE
UNITES_DES_DROITS = {
    TRIMESTRES_TI: "trimestre validé/an",
    TRIMESTRES_AS: "trimestre validé/an",
    POINTS_RCI: "point/an",
    POINTS_CIPAV: "point/an",
    POINTS_CNAVPL: "point",
    POINTS_AGIRC_ARRCO: "point/an",
    INDEMNITE_JOURNALIERE: "€/jour",
    BASE_AS: "€/an",
    BASE_TI: "€/an",
}


@dataclass(frozen=True)
class Contraintes:
    """Ce que le meilleur partage doit respecter (saisi)."""

    reserve_minimum: float = 0.0
    remuneration_minimum: float = 0.0
    trimestres_minimum: int | None = None
    pension_minimum_mois: float | None = None

    @property
    def actives(self) -> bool:
        return bool(
            self.reserve_minimum or self.remuneration_minimum
            or self.trimestres_minimum or self.pension_minimum_mois
        )

    @property
    def sur_les_droits(self) -> bool:
        return bool(self.trimestres_minimum or self.pension_minimum_mois)


@dataclass(frozen=True)
class DroitsSociaux:
    """Les droits d'un partage. Du moteur public : trimestres, points, indemnité journalière, revenu
    cotisé. Des moteurs retraite et prévoyance : pension projetée, capital décès, invalidité. None
    : non calculé pour ce statut (la note dit pourquoi).
    """

    trimestres: float | None = None
    points_cnavpl: float | None = None
    points_rci: float | None = None
    points_cipav: float | None = None
    points_agirc_arrco: float | None = None
    indemnite_journaliere: float | None = None
    revenu_cotise: float | None = None
    invalidite_totale_mois: float | None = None
    capital_deces: float | None = None
    pension: Pension | None = None

    @property
    def pension_nette_mois(self) -> float | None:
        return None if self.pension is None else self.pension.nette_mois


@dataclass(frozen=True)
class ResultatStatut:
    statut: str
    # Le partage retenu du statut (le meilleur sous les contraintes saisies, ou le partage
    # actuel pour la situation actuelle) ; None si le statut n'est pas calculé, et `motif`
    # dit pourquoi, en une phrase.
    optimum: Scenario | None
    motif: str | None = None
    droits: DroitsSociaux | None = None
    hypotheses_moteur: tuple[str, ...] = field(default_factory=tuple)
    # Le seuil au-delà duquel le dividende supporte des cotisations, s'il est fixe.
    seuil_dividendes_tns: float | None = None
    exoneration_outre_mer: float = 0.0
    # L'épargne retraite qui maintient la pension de la situation actuelle, quand ce statut
    # la fait baisser.
    epargne: EpargneRetraite | None = None
    # Le partage sans contrainte, quand les contraintes en ont retenu un autre.
    optimum_libre: Scenario | None = None


@dataclass(frozen=True)
class ResultatComparaisonStatuts:
    annee: int
    resultat_avant_remuneration: float
    profession: str
    secteur_medecin: str | None
    domicile: str | None
    taux_ps_pct: float
    statuts: tuple[ResultatStatut, ...]
    # Le bénéfice net de l'exercice précédent de l'entreprise individuelle à l'IS : saisi,
    # ou None (celui de l'exercice simulé, dit en hypothèse).
    benefice_net_precedent: float | None = None
    anciennete_activite: str | None = None
    # La situation actuelle du dirigeant (son statut et son partage), la colonne de
    # référence des écarts ; None si elle n'est pas saisie.
    actuel: ResultatStatut | None = None
    contraintes: Contraintes | None = None
    # Pourquoi la pension n'est pas projetée (carrière non saisie), ou None.
    motif_pension: str | None = None
    rendement_epargne_pct: float | None = None
    # Pourquoi la situation actuelle n'est pas chiffrée alors que son statut est connu (le
    # coût de sa rémunération manque), ou None.
    motif_actuel: str | None = None
    # (millésime retenu, année du jour) des droits de prévoyance obligatoire, quand le barème
    # de l'année n'est pas encore publié et que le dernier publié s'applique ; sinon None.
    millesime_prevoyance: tuple[int, int] | None = None

    @property
    def calcules(self) -> tuple[ResultatStatut, ...]:
        return tuple(s for s in self.statuts if s.optimum is not None)

    @property
    def meilleur(self) -> ResultatStatut | None:
        calcules = self.calcules
        if not calcules:
            return None
        # À revenu disponible égal, l'ordre du catalogue départage.
        return max(calcules, key=lambda s: s.optimum.revenu_disponible)


def situation_de_la_profession(profession: str, secteur_medecin: str | None) -> dict[str, str] | None:
    """Ce que le moteur public lit d'une profession libérale réglementée : sa caisse, et le
    secteur d'un médecin. None pour une activité non réglementée (l'activité suffit)."""
    metier = CAISSES_DU_MOTEUR.get(profession)
    if metier is None:
        return None
    situation = {_REGLEMENTEE: "oui", _METIER: f"'{metier}'"}
    if profession == "carmf" and secteur_medecin in SECTEURS_MEDECIN:
        situation[_SECTEUR] = SECTEURS_MEDECIN[secteur_medecin]
    return situation


def _activite_du_moteur(profession: str) -> str:
    return profession if profession in ACTIVITES_NON_REGLEMENTEES else "liberale"


def _sorties_des_droits(statut: str, profession: str) -> list[str]:
    if statut == PRESIDENT_SAS:
        return [TRIMESTRES_AS, POINTS_AGIRC_ARRCO, INDEMNITE_JOURNALIERE, BASE_AS]
    sorties = [TRIMESTRES_TI, INDEMNITE_JOURNALIERE, BASE_TI]
    if profession in ("commerciale", "artisanale"):
        sorties.append(POINTS_RCI)
    elif profession == "liberale":
        sorties += [POINTS_RCI, POINTS_CIPAV]
    else:
        sorties.append(POINTS_CNAVPL)
        if profession == "cipav":
            sorties.append(POINTS_CIPAV)
    return sorties


def _demande_des_droits(demande: dict, sorties: list[str]) -> dict:
    d = copy.deepcopy(demande)
    d["sorties"] = list(sorties)
    d["unites"] = {s: UNITES_DES_DROITS[s] for s in sorties}
    return d


def _droits_lus(reponse: dict) -> DroitsSociaux:
    valeurs = reponse.get("valeurs") if isinstance(reponse, dict) else None
    v = valeurs if isinstance(valeurs, dict) else {}

    def lu(regle: str) -> float | None:
        x = _nombre(v.get(regle))
        return None if x is None or x < 0 else x

    return DroitsSociaux(
        trimestres=lu(TRIMESTRES_TI) if TRIMESTRES_TI in v else lu(TRIMESTRES_AS),
        points_cnavpl=lu(POINTS_CNAVPL),
        points_rci=lu(POINTS_RCI),
        points_cipav=lu(POINTS_CIPAV),
        points_agirc_arrco=lu(POINTS_AGIRC_ARRCO),
        indemnite_journaliere=lu(INDEMNITE_JOURNALIERE),
        revenu_cotise=lu(BASE_TI) if BASE_TI in v else lu(BASE_AS),
    )


# Sans rémunération, un président de SAS ne cotise pas : aucun trimestre, aucun point.
_SANS_DROITS_SAS = DroitsSociaux(trimestres=0.0, points_agirc_arrco=0.0, revenu_cotise=0.0)


def _demande_ei_ir(
    *, resultat: float, annee: int, profession: str, secteur_medecin: str | None,
    departement: str | None,
) -> dict:
    activite = _activite_du_moteur(profession)
    situation = {
        IMPOSITION_SOCIETE: "'IR'",
        _TYPE_BENEFICES: "'BNC'" if activite == "liberale" else "'BIC'",
        _MICRO: "non",
        ACTIVITE: "'libérale'" if activite == "liberale" else f"'{activite}'",
        _CHIFFRE_AFFAIRES: f"{max(0.0, resultat):.2f} €/an",
        _CHARGES: "0.00 €/an",
        "date": f"01/01/{annee}",
    }
    situation.update(situation_de_la_profession(profession, secteur_medecin) or {})
    sorties = [TI_NETTE, TI_IMPOSABLE, TI_COTISATIONS]
    if departement is not None:
        situation[DEPARTEMENT] = departement
        sorties.append(TI_ASSIETTE)
    return {"modele": MODELE_INDEPENDANT, "situation": situation, "sorties": sorties}


def _scenario_ei_ir(
    reponse: dict, *, resultat: float, annee: int, nombre_parts: float, situation: str,
    domicile: str | None, autres: float, impot_sans: float, departement: str | None,
    anciennete: str | None,
) -> tuple[Scenario | None, float]:
    """L'entreprise individuelle à l'IR : tout le résultat est le revenu de l'entrepreneur.
    (scénario, exonération d'outre-mer) ; scénario None si le moteur n'a pas conclu."""
    valeurs = reponse.get("valeurs") if isinstance(reponse, dict) else None
    if not isinstance(valeurs, dict):
        return None, 0.0
    net, imposable = _nombre(valeurs.get(TI_NETTE)), _nombre(valeurs.get(TI_IMPOSABLE))
    cotisations = _nombre(valeurs.get(TI_COTISATIONS))
    if None in (net, imposable, cotisations):
        return None, 0.0
    exoneration = 0.0
    if departement is not None:
        assiette = _nombre(valeurs.get(TI_ASSIETTE))
        exo = None if assiette is None else calculer_exoneration_outre_mer(assiette, annee, anciennete)
        if exo is None:
            return None, 0.0
        exoneration = exo.total
        net += exo.total
        cotisations -= exo.total
        imposable += exo.total - exo.csg_crds_non_deductible
    # Bénéfice industriel ou non commercial : sans déduction forfaitaire de 10 %.
    avec = calculer_impot_revenu(
        revenu_imposable=autres + max(0.0, imposable), nombre_parts=nombre_parts,
        annee_revenus=annee, situation=situation, domicile=domicile,
    )
    ir = max(0.0, avec.impot_du - impot_sans)
    return (
        Scenario(
            cout_remuneration=round(resultat, 2),
            cotisations=round(cotisations, 2),
            remuneration_nette=round(net, 2),
            revenu_imposable_activite=round(max(0.0, imposable), 2),
            impot_revenu_remuneration=round(ir, 2),
            resultat_avant_is=0.0,
            impot_societes=0.0,
            resultat_net=0.0,
            dividendes=0.0,
            dividendes_soumis_cotisations=0.0,
            prelevements_sociaux_dividendes=0.0,
            impot_dividendes=0.0,
            mis_en_reserve=0.0,
            revenu_disponible=round(net - ir, 2),
            prelevements_totaux=round(cotisations + ir, 2),
            exoneration_outre_mer=round(exoneration, 2),
        ),
        exoneration,
    )


def _motif_independant(profession: str, domicile: str | None, anciennete: str | None) -> str | None:
    """Pourquoi un statut d'indépendant (entreprise individuelle, gérant majoritaire) ne
    se calcule pas, ou None."""
    if profession in CAISSES_HORS_MOTEUR:
        return CAISSES_HORS_MOTEUR[profession]
    if domicile in (None, "metropole"):
        return None
    if _DEPARTEMENT_DU_DOMICILE.get(domicile) is None:
        return (
            "En Guyane ou à Mayotte, les cotisations d'un indépendant ne sont pas calculées : "
            "le domicile ne distingue pas les deux, et Mayotte a son propre régime."
        )
    if profession in CAISSES_DU_MOTEUR:
        return (
            "Outre-mer, l'exonération d'une profession libérale réglementée (Code de la "
            "sécurité sociale, art. L756-4) n'est chiffrée ni par le moteur public ni par ce "
            "calculateur : sa retraite relève de sa caisse."
        )
    if (anciennete or QUATRIEME_ANNEE_ET_PLUS) == DEUX_PREMIERES_ANNEES:
        return (
            "Les deux premières années d'activité outre-mer, les cotisations sont assises sur "
            "un revenu forfaitaire (Code de la sécurité sociale, art. L756-3) dont le décret "
            "ne figure pas au code."
        )
    return None


@dataclass
class _Candidat:
    """Un partage évalué, la demande posée au moteur pour lui (None : rien demandé), et ses
    droits une fois lus."""

    scenario: Scenario
    demande: dict | None
    droits: DroitsSociaux | None = None


@dataclass
class _Carriere:
    naissance: date
    debut: date
    revenu_debut: float | None
    age_depart: int | None
    enfants: int | None
    territoire: str | None
    evolution_pct: float = 0.0


def _evaluer_statut(
    statut: str, *, commun: dict, resultat: float, annee: int, profession: str,
    secteur_medecin: str | None, departement: str | None, anciennete: str | None,
    metier: dict | None, base_dividendes: float | None, benefice_net_precedent: float | None,
    nombre_parts: float, situation: str, domicile: str | None, autres: float, impot_sans: float,
    evaluateur: Evaluateur, reserve_minimum: float = 0.0, couts: list[float] | None = None,
) -> tuple[list[_Candidat], dict] | str:
    """Les partages évalués d'un statut, et ce qui en décrit le calcul (hypothèses, seuil,
    taux) ; ou le MOTIF qui l'empêche."""
    if statut == EI_IR:
        demande = _demande_ei_ir(
            resultat=resultat, annee=annee, profession=profession,
            secteur_medecin=secteur_medecin, departement=departement,
        )
        reponses = evaluateur([demande])
        if not isinstance(reponses, list) or len(reponses) != 1:
            raise MoteurSocialIndisponible("Le moteur n'a pas rendu une réponse par demande.")
        scenario, _ = _scenario_ei_ir(
            reponses[0], resultat=resultat, annee=annee, nombre_parts=nombre_parts,
            situation=situation, domicile=domicile, autres=autres, impot_sans=impot_sans,
            departement=departement, anciennete=anciennete,
        )
        if scenario is None:
            return "Le moteur public n'a pas conclu sur ce résultat."
        manquantes = tuple(sorted(str(m) for m in (reponses[0].get("manquantes") or [])))
        demande_droits = demande if departement is None else None
        return [_Candidat(scenario, demande_droits)], {"hypotheses": manquantes}
    seuil_tns, seuil_du_net = None, None
    if statut == GERANT_MAJORITAIRE:
        if base_dividendes is None:
            return (
                "Le capital, les primes d'émission et les comptes courants détenus par le "
                "gérant manquent : ils bornent la part du dividende aux prélèvements sociaux."
            )
        seuil_tns = round(float(base_dividendes) * _SEUIL_DIVIDENDES_TNS_PCT / 100.0, 2)
    elif statut == EI_IS:
        if benefice_net_precedent is not None:
            seuil_tns = round(float(benefice_net_precedent) * _SEUIL_DIVIDENDES_TNS_PCT / 100.0, 2)
        else:
            seuil_du_net = _SEUIL_DIVIDENDES_TNS_PCT
    independant = statut != PRESIDENT_SAS
    b = balayer_les_partages(
        statut=GERANT_MAJORITAIRE if independant else PRESIDENT_SAS,
        seuil_tns=seuil_tns, seuil_tns_du_net_pct=seuil_du_net,
        departement=departement if independant else None,
        anciennete=anciennete if independant else None,
        profession=metier if independant else None,
        reserve_minimum=reserve_minimum, couts=couts,
        **commun,
    )
    if not b.scenarios:
        return "Le moteur public n'a conclu sur aucun partage."
    # Les droits d'un indépendant établi outre-mer ne se lisent pas : l'effet de
    # l'exonération sur eux n'est pas chiffré par le moteur public.
    sans_droits = independant and departement is not None
    candidats = [
        _Candidat(sc, None if sans_droits else b.demandes.get(c))
        for c, sc in b.scenarios.items()
    ]
    return candidats, {"hypotheses": b.hypotheses_moteur, "seuil": seuil_tns, "taux_ps": b.taux_ps_pct,
                       "sans_droits": sans_droits}


def _lire_les_droits(candidats: list[_Candidat], statut: str, profession: str, evaluateur: Evaluateur) -> None:
    """Les droits du moteur public pour chaque candidat qui n'en a pas encore, en UN appel."""
    a_lire = [c for c in candidats if c.droits is None and c.demande is not None]
    for c in candidats:
        if c.droits is None and c.demande is None and statut == PRESIDENT_SAS and c.scenario.cout_remuneration <= 0:
            c.droits = _SANS_DROITS_SAS
    if not a_lire:
        return
    sorties = _sorties_des_droits(statut, profession)
    reponses = evaluateur([_demande_des_droits(c.demande, sorties) for c in a_lire])
    if not isinstance(reponses, list) or len(reponses) != len(a_lire):
        raise MoteurSocialIndisponible("Le moteur n'a pas rendu une réponse par demande.")
    for c, reponse in zip(a_lire, reponses):
        c.droits = _droits_lus(reponse)


def _completer_les_droits(
    c: _Candidat, *, statut: str, profession: str, jour: date, carriere: _Carriere | None,
    passe: tuple[tuple[str, str | None], float] | None, nombre_parts: float,
    enfants: int | None, annee_naissance: int | None,
) -> None:
    """La pension projetée (carrière saisie, situation actuelle connue) et la prévoyance
    obligatoire, au revenu que ce partage cotise."""
    d = c.droits
    if d is None or d.revenu_cotise is None or jour is None:
        return
    pension = None
    regime = regime_retraite(statut, profession)
    if carriere is not None and passe is not None and not isinstance(regime, str):
        pension = projeter_pension(
            naissance=carriere.naissance, jour=jour, debut_activite=carriere.debut,
            revenu_debut=carriere.revenu_debut, regime_passe=passe[0], revenu_passe=passe[1],
            regime_futur=regime, revenu_futur=d.revenu_cotise, enfants=carriere.enfants,
            age_depart=carriere.age_depart, nombre_parts=nombre_parts, territoire=carriere.territoire,
            evolution_pct=carriere.evolution_pct,
        )
    if statut == PRESIDENT_SAS and d.revenu_cotise <= 0:
        # Sans rémunération, le président n'est pas affilié au régime général : ni capital
        # décès, ni pension d'invalidité.
        c.droits = replace(d, pension=pension, capital_deces=0.0, invalidite_totale_mois=0.0)
        return
    p = prevoyance(
        statut=statut, profession=profession, jour=jour, revenu_brut=d.revenu_cotise,
        revenu_net=c.scenario.remuneration_nette,
        enfants=enfants, annee_naissance=annee_naissance,
    )
    c.droits = replace(
        d, pension=pension, capital_deces=p.capital_deces,
        invalidite_totale_mois=(
            None if p.invalidite_totale_annuelle is None else round(p.invalidite_totale_annuelle / 12, 2)
        ),
    )


def _millesime_prevoyance(jour: date | None) -> tuple[int, int] | None:
    """(millésime retenu, année du jour) quand le barème de prévoyance de l'année n'est pas
    encore publié ; None quand il l'est (ou sans jour)."""
    if jour is None:
        return None
    from calculateurs_charlie.prevoyance.diagnostic import annee_de_bareme

    retenu = annee_de_bareme(jour)
    return None if retenu == jour.year else (retenu, jour.year)


def _admissible(c: _Candidat, contraintes: Contraintes) -> bool:
    s = c.scenario
    if s.cout_remuneration + 0.005 < contraintes.remuneration_minimum:
        return False
    if contraintes.reserve_minimum and s.mis_en_reserve + 0.005 < contraintes.reserve_minimum:
        return False
    if contraintes.trimestres_minimum:
        t = c.droits.trimestres if c.droits else None
        if t is None or t < contraintes.trimestres_minimum:
            return False
    if contraintes.pension_minimum_mois:
        p = c.droits.pension_nette_mois if c.droits else None
        if p is None or p + 0.005 < contraintes.pension_minimum_mois:
            return False
    return True


def _meilleur(candidats: list[_Candidat]) -> _Candidat:
    return max(candidats, key=lambda c: (c.scenario.revenu_disponible, -c.scenario.cout_remuneration))


def comparer_statuts_dirigeant(
    *,
    resultat_avant_remuneration: float | None,
    annee: int | None,
    nombre_parts: float | None,
    situation: str | None,
    evaluateur: Evaluateur,
    profession: str | None = None,
    secteur_medecin: str | None = None,
    part_distribuee_pct: float | None = None,
    autres_revenus_imposables: float | None = None,
    domicile: str | None = None,
    taux_reduit: bool = True,
    base_dividendes: float | None = None,
    benefice_net_precedent: float | None = None,
    anciennete_activite: str | None = None,
    statut_actuel: str | None = None,
    cout_remuneration_actuel: float | None = None,
    reserve_minimum: float | None = None,
    remuneration_minimum: float | None = None,
    trimestres_minimum: int | None = None,
    pension_minimum_mois: float | None = None,
    annee_naissance: int | None = None,
    annee_debut_activite: int | None = None,
    revenu_debut_activite: float | None = None,
    age_depart: int | None = None,
    enfants: int | None = None,
    evolution_revenu_pct: float | None = None,
    rendement_epargne_pct: float | None = None,
    jour: date | None = None,
) -> tuple[ResultatComparaisonStatuts | None, str | None]:
    """Un statut que les règles ne permettent pas de chiffrer sort avec son motif, sans empêcher
    les autres. `evaluateur` peut lever `MoteurSocialIndisponible`."""
    if resultat_avant_remuneration is None or resultat_avant_remuneration <= 0:
        return None, "Le résultat avant la rémunération du dirigeant manque."
    if nombre_parts is None or nombre_parts <= 0 or not situation:
        return None, "Le foyer fiscal manque : nombre de parts et situation."
    annees = millesimes_dirigeant()
    if annee not in annees:
        connues = ", ".join(str(a) for a in annees) or "aucune"
        return None, (
            f"L'année {annee} n'est pas calculable : tous les barèmes ne sont pas publiés "
            f"pour elle. Années possibles : {connues}."
        )
    profession = profession or "commerciale"
    if profession not in PROFESSIONS:
        return None, "L'activité est commerciale, artisanale, libérale, ou celle d'une caisse de profession libérale."
    if secteur_medecin is not None and secteur_medecin not in SECTEURS_MEDECIN:
        return None, "Le secteur du médecin est le secteur 1, le secteur 2, ou non conventionné."
    part = 100.0 if part_distribuee_pct is None else float(part_distribuee_pct)
    if not 0.0 <= part <= 100.0:
        return None, "La part distribuée du résultat est un pourcentage, de 0 à 100."
    if anciennete_activite is not None and anciennete_activite not in ANCIENNETES:
        return None, "L'ancienneté de l'activité est la troisième année civile, ou la quatrième et les suivantes."
    for valeur, nom in (
        (base_dividendes, "Le capital, les primes et les comptes courants détenus"),
        (benefice_net_precedent, "Le bénéfice net de l'exercice précédent"),
        (reserve_minimum, "La réserve minimum"),
        (remuneration_minimum, "La rémunération minimum"),
        (pension_minimum_mois, "La pension minimum"),
        (cout_remuneration_actuel, "Le coût de la rémunération actuelle"),
        (revenu_debut_activite, "Le revenu de début d'activité"),
    ):
        if valeur is not None and valeur < 0:
            return None, f"{nom} n'est pas négatif."
    if statut_actuel is not None and statut_actuel not in STATUTS_COMPARES:
        return None, "Le statut actuel est l'un des quatre statuts comparés."
    # Un coût actuel manquant n'empêche pas de comparer les statuts entre eux : seule la colonne
    # de la situation actuelle se tait. Le coût ne se déduit pas de la rémunération nette de
    # l'avis.
    motif_actuel = None
    if statut_actuel not in (None, EI_IR) and cout_remuneration_actuel is None:
        motif_actuel = (
            "le coût de la rémunération actuelle pour l'entreprise, cotisations comprises, "
            "n'est pas saisi"
        )
        statut_actuel = None
    if cout_remuneration_actuel is not None and cout_remuneration_actuel > resultat_avant_remuneration:
        return None, "La rémunération actuelle coûte plus que le résultat : elle créerait un déficit."
    carriere = None
    motif_pension = None
    if jour is None:
        motif_pension = "la date du jour n'est pas connue"
    elif annee_naissance is not None and annee_debut_activite is not None:
        if not 1900 < annee_naissance < jour.year or annee_debut_activite < annee_naissance + 14:
            return None, "L'année de naissance et l'année de début d'activité ne se suivent pas."
        from calculateurs_charlie.retraite.diagnostic import _territoire

        carriere = _Carriere(
            naissance=date(int(annee_naissance), 7, 1), debut=date(int(annee_debut_activite), 1, 1),
            revenu_debut=revenu_debut_activite, age_depart=age_depart, enfants=enfants,
            territoire=_territoire(domicile), evolution_pct=float(evolution_revenu_pct or 0.0),
        )
    else:
        # Seul ce qui manque se nomme.
        manquent = [
            nom for valeur, nom in (
                (annee_naissance, "l'année de naissance"), (annee_debut_activite, "l'année de début d'activité"),
            ) if valeur is None
        ]
        motif_pension = (
            f"{' et '.join(manquent)} ne sont pas saisies" if len(manquent) > 1
            else f"{manquent[0]} n'est pas saisie"
        )
    if jour is not None and carriere is not None and statut_actuel is None:
        motif_pension = (
            f"la situation actuelle n'est pas {'chiffrée' if motif_actuel else 'saisie'} : la "
            "carrière passée ne se reconstitue pas"
        )
    if pension_minimum_mois and motif_pension:
        return None, f"La pension minimum se vérifie sur la pension projetée, or {motif_pension}."
    contraintes = Contraintes(
        reserve_minimum=float(reserve_minimum or 0.0),
        remuneration_minimum=float(remuneration_minimum or 0.0),
        trimestres_minimum=int(trimestres_minimum) if trimestres_minimum else None,
        pension_minimum_mois=float(pension_minimum_mois) if pension_minimum_mois else None,
    )

    autres = max(0.0, float(autres_revenus_imposables or 0.0))
    sans = calculer_impot_revenu(
        revenu_imposable=autres, nombre_parts=nombre_parts, annee_revenus=annee,
        situation=situation, domicile=domicile,
    )
    if sans is None:
        return None, "L'impôt du foyer n'est pas calculable : situation ou domicile inconnus."
    resultat = float(resultat_avant_remuneration)
    activite = _activite_du_moteur(profession)
    metier = situation_de_la_profession(profession, secteur_medecin)
    departement = None if domicile in (None, "metropole") else _DEPARTEMENT_DU_DOMICILE.get(domicile)
    anciennete = (anciennete_activite or QUATRIEME_ANNEE_ET_PLUS) if departement else None
    motif_independant = _motif_independant(profession, domicile, anciennete_activite)
    commun = dict(
        resultat=resultat, annee=annee, nombre_parts=nombre_parts, situation=situation,
        evaluateur=evaluateur, part_distribuee_pct=part, autres_revenus_imposables=autres,
        domicile=domicile, taux_reduit=taux_reduit, activite=activite, impot_sans=sans.impot_du,
    )
    evaluation = dict(
        commun=commun, resultat=resultat, annee=annee, profession=profession,
        secteur_medecin=secteur_medecin, departement=departement, anciennete=anciennete,
        metier=metier, base_dividendes=base_dividendes,
        benefice_net_precedent=benefice_net_precedent, nombre_parts=nombre_parts,
        situation=situation, domicile=domicile, autres=autres, impot_sans=sans.impot_du,
        evaluateur=evaluateur,
    )

    # 1. LA SITUATION ACTUELLE : son statut, son partage, sans contrainte.
    actuel_candidat = None
    actuel_info: dict = {}
    if statut_actuel is not None:
        if statut_actuel in _INDEPENDANTS and motif_independant:
            return None, f"La situation actuelle n'est pas calculable. {motif_independant}"
        lu = _evaluer_statut(
            statut_actuel, **evaluation,
            couts=None if statut_actuel == EI_IR else [round(float(cout_remuneration_actuel), 2)],
        )
        if isinstance(lu, str):
            return None, f"La situation actuelle n'est pas calculable. {lu}"
        candidats_actuels, actuel_info = lu
        actuel_candidat = candidats_actuels[0]
        _lire_les_droits([actuel_candidat], statut_actuel, profession, evaluateur)
    passe = None
    if actuel_candidat is not None and actuel_candidat.droits is not None:
        regime_passe = regime_retraite(statut_actuel, profession)
        if isinstance(regime_passe, str):
            motif_pension = motif_pension or regime_passe
        elif actuel_candidat.droits.revenu_cotise is not None:
            passe = (regime_passe, actuel_candidat.droits.revenu_cotise)
    if pension_minimum_mois and passe is None:
        return None, f"La pension minimum se vérifie sur la pension projetée, or {motif_pension}."
    completer = dict(
        profession=profession, jour=jour, carriere=carriere, passe=passe, nombre_parts=nombre_parts,
        enfants=enfants, annee_naissance=annee_naissance,
    )

    # 2. CHAQUE STATUT : son meilleur partage sous les contraintes.
    statuts: list[ResultatStatut] = []
    retenus: dict[str, _Candidat] = {}
    taux_ps = actuel_info.get("taux_ps")
    for statut in STATUTS_COMPARES:
        if statut in _INDEPENDANTS and motif_independant:
            statuts.append(ResultatStatut(statut=statut, optimum=None, motif=motif_independant))
            continue
        if statut == EI_IR and contraintes.reserve_minimum:
            statuts.append(ResultatStatut(
                statut=statut, optimum=None,
                motif="Une entreprise individuelle à l'IR ne met rien en réserve : la réserve minimum ne s'y tient pas.",
            ))
            continue
        lu = _evaluer_statut(statut, **evaluation, reserve_minimum=contraintes.reserve_minimum)
        if isinstance(lu, str):
            statuts.append(ResultatStatut(statut=statut, optimum=None, motif=lu))
            continue
        candidats, info = lu
        taux_ps = info.get("taux_ps", taux_ps)
        libre = _meilleur(candidats)
        if contraintes.sur_les_droits:
            if info.get("sans_droits"):
                statuts.append(ResultatStatut(
                    statut=statut, optimum=None,
                    motif=(
                        "Établi outre-mer, ses droits à la retraite ne sont pas chiffrés : la "
                        "contrainte de retraite ne se vérifie pas."
                    ),
                ))
                continue
            _lire_les_droits(candidats, statut, profession, evaluateur)
        # Du meilleur au moins bon : le premier partage qui respecte les contraintes est le
        # retenu. La pension ne se projette qu'au besoin, partage par partage.
        retenu = None
        for c in sorted(candidats, key=lambda c: (-c.scenario.revenu_disponible, c.scenario.cout_remuneration)):
            if contraintes.pension_minimum_mois and _admissible(c, replace(contraintes, pension_minimum_mois=None)):
                _completer_les_droits(c, statut=statut, **completer)
            if _admissible(c, contraintes):
                retenu = c
                break
        if retenu is None:
            statuts.append(ResultatStatut(
                statut=statut, optimum=None,
                motif="Aucun partage ne respecte les contraintes saisies.",
            ))
            continue
        retenus[statut] = retenu
        statuts.append(ResultatStatut(
            statut=statut, optimum=retenu.scenario, hypotheses_moteur=info.get("hypotheses", ()),
            seuil_dividendes_tns=info.get("seuil"), exoneration_outre_mer=retenu.scenario.exoneration_outre_mer,
            optimum_libre=libre.scenario if libre.scenario != retenu.scenario else None,
        ))

    # 3. LES DROITS DU PARTAGE RETENU : moteur public, retraite, prévoyance.
    for statut, c in retenus.items():
        _lire_les_droits([c], statut, profession, evaluateur)
        if c.droits is not None and c.droits.pension is None and c.droits.capital_deces is None:
            _completer_les_droits(c, statut=statut, **completer)
    if actuel_candidat is not None:
        _completer_les_droits(actuel_candidat, statut=statut_actuel, **completer)
    pension_actuelle = (
        actuel_candidat.droits.pension
        if actuel_candidat is not None and actuel_candidat.droits is not None else None
    )
    for i, s in enumerate(statuts):
        c = retenus.get(s.statut)
        if c is None:
            continue
        epargne = None
        p = c.droits.pension if c.droits else None
        if (
            rendement_epargne_pct is not None and pension_actuelle is not None and p is not None
            and p.brute_annuelle < pension_actuelle.brute_annuelle
        ):
            epargne = maintenir_la_pension(
                ecart_brut_annuel=round(pension_actuelle.brute_annuelle - p.brute_annuelle, 2),
                age_aujourd_hui=jour.year - carriere.naissance.year, age_depart=p.age[0],
                rendement_pct=float(rendement_epargne_pct), statut=s.statut,
                revenus_professionnels=c.scenario.revenu_imposable_activite,
                revenu_imposable_foyer=autres + c.scenario.revenu_imposable_activite,
                nombre_parts=nombre_parts, situation=situation, annee=annee, domicile=domicile,
            )
        statuts[i] = replace(s, droits=c.droits, epargne=epargne)

    if not any(s.optimum is not None for s in statuts):
        return None, " ".join(dict.fromkeys(s.motif for s in statuts if s.motif))
    if taux_ps is None:
        from calculateurs_charlie.fiscalite.prelevements_sociaux import (
            millesimes_prelevements,
            taux_prelevements_sociaux,
        )

        annee_ps = max((a for a in millesimes_prelevements() if a > annee), default=annee)
        taux_ps = taux_prelevements_sociaux(annee_ps, "placement")
    actuel = None
    if actuel_candidat is not None:
        actuel = ResultatStatut(
            statut=statut_actuel, optimum=actuel_candidat.scenario, droits=actuel_candidat.droits,
            hypotheses_moteur=actuel_info.get("hypotheses", ()), seuil_dividendes_tns=actuel_info.get("seuil"),
            exoneration_outre_mer=actuel_candidat.scenario.exoneration_outre_mer,
        )
    return (
        ResultatComparaisonStatuts(
            annee=annee,
            resultat_avant_remuneration=round(resultat, 2),
            profession=profession,
            secteur_medecin=secteur_medecin if profession == "carmf" else None,
            domicile=domicile,
            taux_ps_pct=taux_ps,
            statuts=tuple(statuts),
            benefice_net_precedent=benefice_net_precedent,
            anciennete_activite=anciennete,
            actuel=actuel,
            contraintes=contraintes if contraintes.actives else None,
            # Pourquoi la pension n'est pas projetée, dit seulement quand elle est demandée
            # (carrière ou situation actuelle saisie).
            motif_pension=(
                motif_pension
                if (carriere is None or passe is None)
                and (annee_naissance is not None or annee_debut_activite is not None or statut_actuel is not None)
                else None
            ),
            rendement_epargne_pct=rendement_epargne_pct,
            motif_actuel=motif_actuel,
            millesime_prevoyance=_millesime_prevoyance(jour),
        ),
        None,
    )
