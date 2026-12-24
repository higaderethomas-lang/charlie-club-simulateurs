"""Rémunération ou dividendes : ce qu'il reste au dirigeant, scénario par scénario.

Une société dégage un résultat avant la rémunération de son dirigeant. Ce résultat lui parvient
par deux chemins : une RÉMUNÉRATION (elle supporte des cotisations sociales, puis l'impôt sur le
revenu) ou un DIVIDENDE (le résultat supporte l'impôt sur les sociétés, puis le dividende supporte
les prélèvements sociaux et l'impôt). Le calculateur chiffre ce qu'il reste au dirigeant pour un
partage donné, et balaie tous les partages pour montrer où ce reste est le plus haut.

QUI CALCULE QUOI.
- LES COTISATIONS SOCIALES viennent du moteur public de l'URSSAF. Ce module ne porte AUCUN taux de
  cotisation : il pose une situation et lit des montants (`Evaluateur`).
- L'IMPÔT SUR LES SOCIÉTÉS, L'IMPÔT SUR LE REVENU, LA DÉDUCTION DE 10 % ET LES PRÉLÈVEMENTS
  SOCIAUX DU DIVIDENDE viennent des moteurs, par millésime, chacun vérifié à sa source. L'impôt
  sur le revenu est celui du foyer, réfaction d'outre-mer comprise.

DEUX STATUTS : le président de SAS ou de SASU (assimilé salarié) et le gérant majoritaire de SARL
ou d'EURL à l'impôt sur les sociétés (travailleur indépendant). Pour le second, la part du
dividende qui dépasse 10 % du capital, des primes d'émission et des comptes courants qu'il détient
supporte des cotisations sociales au lieu des prélèvements sociaux.

LE GÉRANT MAJORITAIRE ÉTABLI EN GUADELOUPE, EN MARTINIQUE OU À LA RÉUNION. Le moteur public
applique les taux d'outre-mer (maladie à 8,5 %, allocations familiales à 3,1 %) mais pas
l'exonération propre à ces départements (CSS, art. L756-4, D756-4, L756-5, D756-6) : sa règle
n'est qu'un avertissement. Elle est chiffrée ici (`fiscalite.exonerations_ssi_outre_mer`) sur
l'assiette sociale que rend le moteur (le revenu d'activité de l'article L131-6), puis retranchée
des cotisations : la rémunération nette et le revenu imposable remontent d'autant (moins, pour
l'imposable, la part de CSG non déductible et de CRDS exonérée). L'entreprise est réputée établie
dans le département du domicile fiscal du foyer.

LES CONTRAINTES DU MEILLEUR PARTAGE. Le balayage reste le même, borné de 0 à 100 % du résultat ;
les contraintes saisies retirent des candidats, elles n'optimisent rien :
- une RÉSERVE MINIMUM à garder dans la société : le dividende de chaque partage s'arrête à ce qui
  la laisse (le partage demandé compris) ;
- un COÛT MINIMUM de la rémunération ;
- un nombre de TRIMESTRES DE RETRAITE à valider dans l'année, lu au moteur public sur la
  rémunération de chaque partage (la même lecture que la comparaison des statuts,
  `statuts_dirigeant`). Le gérant établi outre-mer : ses droits ne sont pas chiffrés par le moteur
  public, la contrainte se refuse. Le meilleur partage est le premier, du plus haut revenu
  disponible au plus bas, qui les respecte toutes ; le partage sans contrainte se dit à côté, avec
  ce qu'elles coûtent.

CE QUI N'EST PAS CALCULÉ, ET DIT :
- le gérant majoritaire établi outre-mer dans ses DEUX PREMIÈRES ANNÉES d'activité (cotisations
  sur un revenu forfaitaire, L756-3, dont le décret n'est pas au code), en GUYANE ou à MAYOTTE (le
  domicile ne les distingue pas, et Mayotte a son propre régime) : refusé, avec son motif ;
- les DROITS que chaque statut ouvre (retraite, prévoyance) : le calculateur compare des revenus
  disponibles, il ne dit pas ce que les cotisations achètent ;
- l'option du dividende pour le barème (il est au prélèvement forfaitaire unique), la contribution
  exceptionnelle sur les hauts revenus, les professions libérales réglementées (elles cotisent à
  leur caisse).

UN MILLÉSIME ABSENT NE S'EXTRAPOLE PAS : l'année doit être connue de TOUS les barèmes qu'elle
traverse (impôt sur le revenu, déduction de 10 %, impôt sur les sociétés, prélèvements sociaux,
règles de cotisations).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from calculateurs_charlie.fiscalite.exonerations_ssi_outre_mer import (
    ANCIENNETES,
    DEUX_PREMIERES_ANNEES,
    QUATRIEME_ANNEE_ET_PLUS,
    ExonerationOutreMer,
    calculer_exoneration_outre_mer,
)
from calculateurs_charlie.fiscalite.frais_professionnels import (
    deduire_frais_professionnels,
    millesimes_frais_professionnels,
)
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu, millesimes_impot
from calculateurs_charlie.fiscalite.impot_societes import calculer_impot_societes, millesimes_impot_societes
from calculateurs_charlie.fiscalite.prelevements_sociaux import (
    millesimes_prelevements,
    taux_prelevements_sociaux,
)

PRESIDENT_SAS = "president_sas"
GERANT_MAJORITAIRE = "gerant_majoritaire"
STATUTS = (PRESIDENT_SAS, GERANT_MAJORITAIRE)

# L'activité, telle que le catalogue la nomme, et telle que le moteur public l'écrit.
ACTIVITES = {"commerciale": "commerciale", "artisanale": "artisanale", "liberale": "libérale"}

# Les années dont les règles de cotisations du moteur public portent les paramètres.
ANNEES_DU_MOTEUR = (2025, 2026)

_TAUX_PFU_IR_PCT = 12.8
_SEUIL_DIVIDENDES_TNS_PCT = 10.0
# Le nombre de partages balayés : de 0 à 100 % du résultat, par pas de 1 %.
PAS_DE_LA_GRILLE = 100
MODELE_ASSIMILE = "assimile_salarie"
MODELE_INDEPENDANT = "independant"

_AS = "assimilé salarié . rémunération"
AS_TOTALE = f"{_AS} . totale"
AS_NET = f"{_AS} . nette . à payer avant impôt"
AS_IMPOSABLE = f"{_AS} . nette . imposable"
AS_COTISATIONS_EMPLOYEUR = "assimilé salarié . cotisations . employeur"
AS_COTISATIONS_SALARIE = "assimilé salarié . cotisations . salarié"

TI_BRUTE = "indépendant . rémunération . brute"
TI_NETTE = "indépendant . rémunération . nette"
TI_COTISATIONS = "indépendant . cotisations et contributions"
TI_IMPOSABLE = "indépendant . revenu professionnel"
TI_DIVIDENDES_PS = "indépendant . dividendes . soumis à prélèvements sociaux"
TI_DIVIDENDES_COTISATIONS = "indépendant . dividendes . soumis à cotisations sociales"
TI_ASSIETTE = "indépendant . cotisations et contributions . assiette sociale"
IMPOSITION_SOCIETE = "entreprise . imposition"
ACTIVITE = "entreprise . activité"
DEPARTEMENT = "établissement . commune . département"
# Guadeloupe, Martinique et La Réunion ont, au moteur public comme au code, les mêmes
# règles (« Guadeloupe Réunion Martinique ») : le domicile fiscal ne les distingue pas,
# la demande en nomme un, toujours le même.
_DEPARTEMENT_DU_DOMICILE = {"guadeloupe_martinique_reunion": "'Martinique'"}

# Une demande : {"modele", "situation", "sorties"} ; une réponse : {"valeurs", "manquantes"}.
Evaluateur = Callable[[list[dict]], list[dict]]


class MoteurSocialIndisponible(Exception):
    """Le moteur des cotisations n'a pas répondu, ou a rendu une réponse inexploitable."""


@dataclass(frozen=True)
class Scenario:
    """Un partage du résultat entre rémunération et dividendes, et ce qu'il en reste."""

    cout_remuneration: float
    cotisations: float
    remuneration_nette: float
    revenu_imposable_activite: float
    impot_revenu_remuneration: float
    resultat_avant_is: float
    impot_societes: float
    resultat_net: float
    dividendes: float
    dividendes_soumis_cotisations: float
    prelevements_sociaux_dividendes: float
    impot_dividendes: float
    mis_en_reserve: float
    revenu_disponible: float
    prelevements_totaux: float
    # L'exonération propre à l'outre-mer, déjà retranchée des cotisations.
    exoneration_outre_mer: float = 0.0


@dataclass(frozen=True)
class ResultatDirigeant:
    statut: str
    annee: int
    resultat_avant_remuneration: float
    scenario: Scenario
    optimum: Scenario
    # Un point tous les 5 % du résultat, pour le tableau.
    grille: tuple[Scenario, ...]
    taux_ps_pct: float
    seuil_dividendes_tns: float | None
    # Les règles du moteur public que la situation ne renseigne pas, prises à leur valeur
    # par défaut : les hypothèses du calcul des cotisations.
    hypotheses_moteur: tuple[str, ...] = field(default_factory=tuple)
    # Le gérant établi outre-mer : son ancienneté, et l'exonération du partage demandé.
    anciennete_activite: str | None = None
    exoneration_outre_mer: ExonerationOutreMer | None = None
    # LES CONTRAINTES SAISIES : zéro ou None quand elles ne le sont pas.
    reserve_minimum: float = 0.0
    remuneration_minimum: float = 0.0
    trimestres_minimum: int | None = None
    # Les trimestres validés dans l'année au meilleur partage (lus sous la contrainte).
    trimestres_optimum: float | None = None
    # Le meilleur partage sans contrainte, quand les contraintes en ont retenu un autre.
    optimum_libre: Scenario | None = None

    @property
    def contraint(self) -> bool:
        return bool(self.reserve_minimum or self.remuneration_minimum or self.trimestres_minimum)


def millesimes_dirigeant() -> tuple[int, ...]:
    """Les années que TOUS les barèmes traversés connaissent."""
    communs = (
        set(ANNEES_DU_MOTEUR)
        & set(millesimes_impot())
        & set(millesimes_frais_professionnels())
        & set(millesimes_impot_societes())
    )
    return tuple(sorted(a for a in communs if taux_prelevements_sociaux(a, "placement") is not None))


def _montant(valeur: float) -> str:
    return f"{max(0.0, valeur):.2f} €/an"


def _nombre(valeur) -> float | None:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    return float(valeur) if math.isfinite(valeur) else None


@dataclass(frozen=True)
class _Societe:
    resultat_avant_is: float
    impot_societes: float
    resultat_net: float
    dividendes: float
    dividendes_ps: float
    dividendes_cotisations: float


def _cote_societe(
    *, resultat: float, cout: float, annee: int, taux_reduit: bool, part_distribuee_pct: float,
    seuil_tns: float | None, seuil_tns_du_net_pct: float | None = None,
    reserve_minimum: float = 0.0,
) -> _Societe:
    avant_is = resultat - cout
    impot = calculer_impot_societes(benefice=avant_is, annee=annee, taux_reduit=taux_reduit)
    is_du = impot.impot if impot is not None else 0.0
    net = avant_is - is_du
    dividendes = round(max(0.0, net) * part_distribuee_pct / 100.0, 2)
    if reserve_minimum > 0:
        # La réserve minimum à garder dans la société : le dividende ne l'entame pas.
        dividendes = round(max(0.0, min(dividendes, net - reserve_minimum)), 2)
    if seuil_tns is None and seuil_tns_du_net_pct is not None:
        # L'entrepreneur individuel à l'impôt sur les sociétés : 10 % du bénéfice net de
        # l'exercice (règle « indépendant . dividendes . soumis à cotisations sociales » du
        # moteur public), quand le précédent n'est pas connu.
        seuil_tns = round(max(0.0, net) * seuil_tns_du_net_pct / 100.0, 2)
    if seuil_tns is None:
        soumis_ps, soumis_cotisations = dividendes, 0.0
    else:
        soumis_ps = min(dividendes, seuil_tns)
        soumis_cotisations = round(dividendes - soumis_ps, 2)
    return _Societe(
        resultat_avant_is=round(avant_is, 2),
        impot_societes=round(is_du, 2),
        resultat_net=round(net, 2),
        dividendes=dividendes,
        dividendes_ps=round(soumis_ps, 2),
        dividendes_cotisations=soumis_cotisations,
    )


def _demande(
    statut: str, cout: float, annee: int, activite: str, societe: _Societe,
    departement: str | None = None, profession: dict[str, str] | None = None,
) -> dict:
    date = f"01/01/{annee}"
    if statut == PRESIDENT_SAS:
        return {
            "modele": MODELE_ASSIMILE,
            "situation": {AS_TOTALE: _montant(cout), "date": date},
            "sorties": [AS_NET, AS_IMPOSABLE, AS_COTISATIONS_EMPLOYEUR, AS_COTISATIONS_SALARIE],
        }
    situation = {
        IMPOSITION_SOCIETE: "'IS'",
        ACTIVITE: f"'{ACTIVITES[activite]}'",
        TI_BRUTE: _montant(cout),
        "date": date,
    }
    if profession:
        # Une profession libérale réglementée : sa caisse, telle que le moteur public la
        # nomme (`statuts_dirigeant.situation_de_la_profession`).
        situation.update(profession)
    if societe.dividendes > 0:
        situation[TI_DIVIDENDES_PS] = _montant(societe.dividendes_ps)
        situation[TI_DIVIDENDES_COTISATIONS] = _montant(societe.dividendes_cotisations)
    sorties = [TI_NETTE, TI_IMPOSABLE, TI_COTISATIONS]
    if departement is not None:
        # L'assiette sociale : le revenu d'activité sur lequel se chiffre l'exonération.
        situation[DEPARTEMENT] = departement
        sorties.append(TI_ASSIETTE)
    return {"modele": MODELE_INDEPENDANT, "situation": situation, "sorties": sorties}


def _sans_remuneration(statut: str, cout: float) -> bool:
    """Un président de SAS qui ne se rémunère pas ne cotise pas : rien à demander au
    moteur. Un gérant majoritaire, lui, doit des cotisations minimales même sans
    rémunération : le moteur est toujours interrogé.

    UNE RÉMUNÉRATION DE QUELQUES CENTAINES D'EUROS N'EST PAS ZÉRO. Le moteur y répond mal
    (il ne sait pas remonter du coût au net sous 300 EUR par an, et les frais fixes de la
    complémentaire santé y rendent le net négatif) : ces partages sortent de la grille
    par `_lire`, ils ne sont pas assimilés à une absence de rémunération."""
    return statut == PRESIDENT_SAS and cout <= 0


def _lire(reponse: dict, statut: str) -> tuple[float, float, float] | None:
    """(net, imposable, cotisations) d'une réponse, ou None si elle est inexploitable."""
    valeurs = reponse.get("valeurs") if isinstance(reponse, dict) else None
    if not isinstance(valeurs, dict):
        return None
    if statut == PRESIDENT_SAS:
        net, imposable = _nombre(valeurs.get(AS_NET)), _nombre(valeurs.get(AS_IMPOSABLE))
        employeur = _nombre(valeurs.get(AS_COTISATIONS_EMPLOYEUR))
        salarie = _nombre(valeurs.get(AS_COTISATIONS_SALARIE))
        if None in (net, imposable, employeur, salarie) or net < 0:
            return None
        return net, imposable, employeur + salarie
    net, imposable = _nombre(valeurs.get(TI_NETTE)), _nombre(valeurs.get(TI_IMPOSABLE))
    cotisations = _nombre(valeurs.get(TI_COTISATIONS))
    if None in (net, imposable, cotisations):
        return None
    return net, imposable, cotisations


@dataclass(frozen=True)
class Balayage:
    """Tous les partages évalués d'un statut : ce que le calcul d'un partage et la
    comparaison des statuts (`statuts_dirigeant`) lisent l'un et l'autre."""

    scenarios: dict[float, Scenario]
    # Les coûts balayés, dans l'ordre de la grille (le partage demandé en dernier s'il n'y
    # est pas).
    couts: list[float]
    taux_ps_pct: float
    hypotheses_moteur: tuple[str, ...]
    exonerations: dict[float, ExonerationOutreMer]
    # La demande posée au moteur pour chaque partage évalué : la comparaison des statuts y
    # ajoute les droits sociaux du meilleur.
    demandes: dict[float, dict]


def balayer_les_partages(
    *,
    statut: str,
    resultat: float,
    annee: int,
    nombre_parts: float,
    situation: str,
    evaluateur: Evaluateur,
    part_distribuee_pct: float,
    autres_revenus_imposables: float,
    domicile: str | None,
    taux_reduit: bool,
    activite: str,
    seuil_tns: float | None,
    departement: str | None,
    anciennete: str | None,
    impot_sans: float,
    cout_demande: float | None = None,
    seuil_tns_du_net_pct: float | None = None,
    profession: dict[str, str] | None = None,
    reserve_minimum: float = 0.0,
    couts: list[float] | None = None,
) -> Balayage:
    """Les partages de 0 à 100 % du résultat, par pas de 1 %, chacun évalué. Les entrées
    sont VALIDÉES par l'appelant (`calculer_remuneration_dirigeant`,
    `statuts_dirigeant.comparer_statuts_dirigeant`). Peut lever `MoteurSocialIndisponible`."""
    autres = autres_revenus_imposables
    # LE DIVIDENDE SE VERSE APRÈS L'EXERCICE : au plus tôt l'année suivante, une fois les
    # comptes approuvés (code de commerce, art. L232-12). Ses prélèvements sociaux sont donc
    # ceux des taux votés les plus récents : 18,6 % sur un dividende de 2026 (art. 12 de la LFSS
    # pour 2026), pas les 17,2 % d'un dividende de 2025, qu'aucun exercice 2025 ne peut plus
    # verser à ce taux.
    annee_ps = max((a for a in millesimes_prelevements() if a > annee), default=annee)
    taux_ps = taux_prelevements_sociaux(annee_ps, "placement")

    if couts is None:
        couts = [round(resultat * k / PAS_DE_LA_GRILLE, 2) for k in range(PAS_DE_LA_GRILLE + 1)]
    else:
        # Un seul partage, ou quelques-uns (la situation actuelle d'un dirigeant).
        couts = list(couts)
    if cout_demande is not None and cout_demande not in couts:
        couts.append(cout_demande)

    societes = {
        c: _cote_societe(
            resultat=resultat, cout=c, annee=annee, taux_reduit=taux_reduit,
            part_distribuee_pct=part_distribuee_pct, seuil_tns=seuil_tns,
            seuil_tns_du_net_pct=seuil_tns_du_net_pct, reserve_minimum=reserve_minimum,
        )
        for c in couts
    }
    a_demander = [c for c in couts if not _sans_remuneration(statut, c)]
    demandes = {
        c: _demande(statut, c, annee, activite, societes[c], departement, profession)
        for c in a_demander
    }
    # Rien à demander (un président sans rémunération, seul partage) : le moteur n'est pas
    # appelé, il refuserait une liste vide.
    reponses = evaluateur([demandes[c] for c in a_demander]) if a_demander else []
    if not isinstance(reponses, list) or len(reponses) != len(a_demander):
        raise MoteurSocialIndisponible("Le moteur n'a pas rendu une réponse par demande.")
    lues = dict(zip(a_demander, reponses))

    hypotheses: set[str] = set()
    scenarios: dict[float, Scenario] = {}
    exonerations: dict[float, ExonerationOutreMer] = {}
    for c in couts:
        societe = societes[c]
        exoneration = 0.0
        if c in lues:
            lu = _lire(lues[c], statut)
            if lu is None:
                # Le moteur n'a pas su conclure sur ce partage : il sort de la grille,
                # il ne se remplace pas par une valeur voisine.
                continue
            net, imposable, cotisations = lu
            hypotheses.update(str(m) for m in lues[c].get("manquantes") or [])
            if departement is not None:
                assiette = _nombre((lues[c].get("valeurs") or {}).get(TI_ASSIETTE))
                exo = (
                    None if assiette is None
                    else calculer_exoneration_outre_mer(assiette, annee, anciennete)
                )
                if exo is None:
                    continue
                exonerations[c] = exo
                exoneration = exo.total
                net += exo.total
                cotisations -= exo.total
                imposable += exo.total - exo.csg_crds_non_deductible
        else:
            net, imposable, cotisations = 0.0, 0.0, 0.0
        abattu = deduire_frais_professionnels(revenu=max(0.0, imposable), annee_revenus=annee)
        avec = calculer_impot_revenu(
            revenu_imposable=autres + abattu.revenu_net, nombre_parts=nombre_parts,
            annee_revenus=annee, situation=situation, domicile=domicile,
        )
        ir = max(0.0, avec.impot_du - impot_sans)
        ps = round(societe.dividendes_ps * taux_ps / 100.0, 2)
        pfu = round(societe.dividendes * _TAUX_PFU_IR_PCT / 100.0, 2)
        disponible = net - ir + societe.dividendes - ps - pfu
        scenarios[c] = Scenario(
            cout_remuneration=c,
            cotisations=round(cotisations, 2),
            remuneration_nette=round(net, 2),
            revenu_imposable_activite=abattu.revenu_net,
            impot_revenu_remuneration=round(ir, 2),
            resultat_avant_is=societe.resultat_avant_is,
            impot_societes=societe.impot_societes,
            resultat_net=societe.resultat_net,
            dividendes=societe.dividendes,
            dividendes_soumis_cotisations=societe.dividendes_cotisations,
            prelevements_sociaux_dividendes=ps,
            impot_dividendes=pfu,
            mis_en_reserve=round(max(0.0, societe.resultat_net) - societe.dividendes, 2),
            revenu_disponible=round(disponible, 2),
            prelevements_totaux=round(cotisations + societe.impot_societes + ps + pfu + ir, 2),
            exoneration_outre_mer=round(exoneration, 2),
        )
    return Balayage(
        scenarios=scenarios,
        couts=couts,
        taux_ps_pct=taux_ps,
        hypotheses_moteur=tuple(sorted(hypotheses)),
        exonerations=exonerations,
        demandes=demandes,
    )


def meilleur_partage(scenarios: dict[float, Scenario]) -> Scenario:
    """À revenu disponible égal, le partage qui coûte le moins à la société : il laisse le
    plus en réserve ou en dividende."""
    return max(scenarios.values(), key=lambda s: (s.revenu_disponible, -s.cout_remuneration))


def calculer_remuneration_dirigeant(
    *,
    statut: str | None,
    resultat_avant_remuneration: float | None,
    cout_remuneration: float | None,
    annee: int | None,
    nombre_parts: float | None,
    situation: str | None,
    evaluateur: Evaluateur,
    part_distribuee_pct: float | None = None,
    autres_revenus_imposables: float | None = None,
    domicile: str | None = None,
    taux_reduit: bool = True,
    activite: str | None = None,
    base_dividendes: float | None = None,
    anciennete_activite: str | None = None,
    reserve_minimum: float | None = None,
    remuneration_minimum: float | None = None,
    trimestres_minimum: int | None = None,
) -> tuple[ResultatDirigeant | None, str | None]:
    """`cout_remuneration` est ce que la rémunération coûte à la société, cotisations
    comprises. `base_dividendes` : capital social, primes d'émission et comptes courants
    détenus par le gérant majoritaire et les siens ; 10 % de cette base bornent la part du
    dividende qui reste aux prélèvements sociaux. `anciennete_activite` (gérant établi
    outre-mer) : troisième année civile d'activité, ou quatrième et suivantes (par
    défaut). `evaluateur` peut lever `MoteurSocialIndisponible`.

    `reserve_minimum`, `remuneration_minimum`, `trimestres_minimum` : les contraintes du
    meilleur partage (docstring du module).
    """
    if statut not in STATUTS:
        return None, "Le statut du dirigeant manque."
    if resultat_avant_remuneration is None or resultat_avant_remuneration <= 0:
        return None, "Le résultat de la société avant la rémunération du dirigeant manque."
    if cout_remuneration is None or cout_remuneration < 0:
        return None, "Le coût de la rémunération pour la société manque."
    if cout_remuneration > resultat_avant_remuneration:
        return None, "La rémunération coûte plus que le résultat de la société : elle créerait un déficit, que ce calcul ne traite pas."
    if nombre_parts is None or nombre_parts <= 0 or not situation:
        return None, "Le foyer fiscal manque : nombre de parts et situation."
    annees = millesimes_dirigeant()
    if annee not in annees:
        connues = ", ".join(str(a) for a in annees) or "aucune"
        return None, (
            f"L'année {annee} n'est pas calculable : tous les barèmes ne sont pas publiés "
            f"pour elle. Années possibles : {connues}."
        )
    part = 100.0 if part_distribuee_pct is None else float(part_distribuee_pct)
    if not 0.0 <= part <= 100.0:
        return None, "La part distribuée du résultat est un pourcentage, de 0 à 100."
    reserve = float(reserve_minimum or 0.0)
    rem_min = float(remuneration_minimum or 0.0)
    trim_min = int(trimestres_minimum) if trimestres_minimum else None
    if reserve < 0 or rem_min < 0 or (trim_min is not None and not 0 < trim_min <= 4):
        return None, (
            "Les contraintes sont positives : une réserve et un coût de rémunération en euros, "
            "de un à quatre trimestres de retraite par an."
        )
    if rem_min > resultat_avant_remuneration:
        return None, "Le coût minimum de la rémunération dépasse le résultat de la société."
    activite = activite or "commerciale"
    if activite not in ACTIVITES:
        return None, "L'activité est commerciale, artisanale ou libérale non réglementée."
    seuil_tns = None
    departement = None
    anciennete = None
    if statut == GERANT_MAJORITAIRE:
        if domicile not in (None, "metropole"):
            departement = _DEPARTEMENT_DU_DOMICILE.get(domicile)
            if departement is None:
                return None, (
                    "Les cotisations d'un gérant majoritaire établi en Guyane ou à Mayotte "
                    "ne sont pas calculées : le domicile ne distingue pas les deux, et "
                    "Mayotte a son propre régime de cotisations."
                )
            anciennete = anciennete_activite or QUATRIEME_ANNEE_ET_PLUS
            if anciennete not in ANCIENNETES:
                return None, (
                    "L'ancienneté de l'activité est la troisième année civile, ou la "
                    "quatrième et les suivantes."
                )
            if anciennete == DEUX_PREMIERES_ANNEES:
                return None, (
                    "Les deux premières années d'activité d'un gérant établi outre-mer ne "
                    "sont pas calculées : ses cotisations y sont assises sur un revenu "
                    "forfaitaire (Code de la sécurité sociale, art. L756-3) dont le décret "
                    "ne figure pas au code, avant l'exonération des vingt-quatre premiers "
                    "mois (art. L756-2)."
                )
        if base_dividendes is None or base_dividendes < 0:
            return None, (
                "Le capital, les primes d'émission et les comptes courants détenus par le "
                "gérant manquent : ils bornent la part du dividende aux prélèvements sociaux."
            )
        seuil_tns = round(float(base_dividendes) * _SEUIL_DIVIDENDES_TNS_PCT / 100.0, 2)
        if trim_min and departement is not None:
            return None, (
                "Établi outre-mer, les droits à la retraite du gérant ne sont pas chiffrés par "
                "le moteur public : la contrainte de trimestres ne se vérifie pas."
            )

    autres = max(0.0, float(autres_revenus_imposables or 0.0))
    sans = calculer_impot_revenu(
        revenu_imposable=autres, nombre_parts=nombre_parts, annee_revenus=annee,
        situation=situation, domicile=domicile,
    )
    if sans is None:
        return None, "L'impôt du foyer n'est pas calculable : situation ou domicile inconnus."
    resultat = float(resultat_avant_remuneration)
    demande_du_conseiller = round(float(cout_remuneration), 2)
    b = balayer_les_partages(
        statut=statut, resultat=resultat, annee=annee, nombre_parts=nombre_parts,
        situation=situation, evaluateur=evaluateur, part_distribuee_pct=part,
        autres_revenus_imposables=autres, domicile=domicile, taux_reduit=taux_reduit,
        activite=activite, seuil_tns=seuil_tns, departement=departement,
        anciennete=anciennete, impot_sans=sans.impot_du, cout_demande=demande_du_conseiller,
        reserve_minimum=reserve,
    )
    scenarios, couts, taux_ps = b.scenarios, b.couts, b.taux_ps_pct
    hypotheses, exonerations = set(b.hypotheses_moteur), b.exonerations

    if demande_du_conseiller not in scenarios:
        return None, (
            "Cette rémunération est trop faible pour être évaluée : les cotisations "
            "minimales et les frais fixes dépassent ce qu'elle laisse. Saisir zéro pour "
            "une absence de rémunération, ou un coût plus élevé."
        )
    libre = meilleur_partage(scenarios)
    if reserve:
        # Le partage SANS contrainte se cherche sans la réserve : elle borne le dividende de
        # chaque partage, et le meilleur des partages bornés n'est pas le meilleur libre.
        sans_reserve = balayer_les_partages(
            statut=statut, resultat=resultat, annee=annee, nombre_parts=nombre_parts,
            situation=situation, evaluateur=evaluateur, part_distribuee_pct=part,
            autres_revenus_imposables=autres, domicile=domicile, taux_reduit=taux_reduit,
            activite=activite, seuil_tns=seuil_tns, departement=departement,
            anciennete=anciennete, impot_sans=sans.impot_du,
        )
        if sans_reserve.scenarios:
            libre = meilleur_partage(sans_reserve.scenarios)
    optimum, trimestres = libre, None
    if reserve or rem_min or trim_min:
        retenu = _meilleur_sous_contraintes(
            b, statut=statut, activite=activite, evaluateur=evaluateur,
            reserve=reserve, rem_min=rem_min, trim_min=trim_min,
        )
        if retenu is None:
            return None, "Aucun partage ne respecte les contraintes saisies."
        optimum, trimestres = retenu
    pas_du_tableau = PAS_DE_LA_GRILLE // 20
    grille = tuple(
        scenarios[c]
        for k, c in enumerate(couts[: PAS_DE_LA_GRILLE + 1])
        if k % pas_du_tableau == 0 and c in scenarios
    )
    return (
        ResultatDirigeant(
            statut=statut,
            annee=annee,
            resultat_avant_remuneration=round(resultat, 2),
            scenario=scenarios[demande_du_conseiller],
            optimum=optimum,
            grille=grille,
            taux_ps_pct=taux_ps,
            seuil_dividendes_tns=seuil_tns,
            hypotheses_moteur=tuple(sorted(hypotheses)),
            anciennete_activite=anciennete,
            exoneration_outre_mer=exonerations.get(demande_du_conseiller),
            reserve_minimum=reserve,
            remuneration_minimum=rem_min,
            trimestres_minimum=trim_min,
            trimestres_optimum=trimestres,
            optimum_libre=libre if libre != optimum and libre.revenu_disponible > optimum.revenu_disponible else None,
        ),
        None,
    )


def _meilleur_sous_contraintes(
    b: Balayage, *, statut: str, activite: str, evaluateur: Evaluateur,
    reserve: float, rem_min: float, trim_min: int | None,
) -> tuple[Scenario, float | None] | None:
    """Le premier partage, du plus haut revenu disponible au plus bas, qui respecte les
    contraintes, et ses trimestres validés quand ils sont contraints ; None s'il n'y en a
    aucun. Les trimestres se lisent au moteur public en UN appel, comme à la comparaison
    des statuts."""
    from calculateurs_charlie.boite_a_outils.statuts_dirigeant import (
        _Candidat,
        _lire_les_droits,
    )

    candidats = [
        _Candidat(sc, b.demandes.get(c))
        for c, sc in b.scenarios.items()
        if sc.cout_remuneration + 0.005 >= rem_min and (not reserve or sc.mis_en_reserve + 0.005 >= reserve)
    ]
    if trim_min:
        _lire_les_droits(candidats, statut, activite, evaluateur)
    for c in sorted(candidats, key=lambda c: (-c.scenario.revenu_disponible, c.scenario.cout_remuneration)):
        if not trim_min:
            return c.scenario, None
        t = c.droits.trimestres if c.droits else None
        if t is not None and t >= trim_min:
            return c.scenario, t
    return None
