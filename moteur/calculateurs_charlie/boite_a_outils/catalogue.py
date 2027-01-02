"""Le catalogue fermé des calculateurs : une clé, un nom, des champs.

Une clé absente du catalogue n'existe pas. Chaque calculateur déclare aussi la liste fermée de ses
champs : un paramètre hors liste est rejeté.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field, replace

from calculateurs_charlie.boite_a_outils.budget import GRILLE_STANDARD, LIBELLE_BLOC
from calculateurs_charlie.fiscalite import plus_value_immobiliere as _pv_immo
from calculateurs_charlie.fiscalite.ifi import DROITS_968
from calculateurs_charlie.prevoyance import diagnostic as _diagnostic_prevoyance
from calculateurs_charlie.prevoyance.obligatoire import (
    CAISSES as O_CAISSES,
    CAUSES_ARRET as O_CAUSES,
    FONCTIONS_PUBLIQUES as O_FONCTIONS,
    SITUATIONS_COUPLE as O_SITUATIONS,
    STATUTS as O_STATUTS,
)
from calculateurs_charlie.boite_a_outils import statuts_dirigeant as _statuts_dirigeant
from calculateurs_charlie.retraite import diagnostic as _diagnostic_retraite


@dataclass(frozen=True)
class ChampInfo:
    """Un champ d'entrée d'un calculateur.

    `genre` dit comment valider la valeur ; `choix` ne sert qu'au genre du même nom.
    """

    cle: str
    libelle: str
    genre: str  # "nombre" | "entier" | "booleen" | "choix"
    choix: tuple[str, ...] = ()
    # Le titre de la section du formulaire où le champ se range, quand le calculateur
    # en a plusieurs (un budget a cinq blocs). Vide : le formulaire est d'un seul tenant.
    groupe: str = ""
    # Ce que le libellé ne dit pas et qu'il faut savoir pour remplir le champ, une phrase lue
    # sous lui. Vide : rien à ajouter au libellé.
    aide: str = ""
    # Lue dans la signature du moteur (`_defauts_du_moteur`), jamais recopiée. None : rien.
    defaut: bool | int | float | str | None = None
    # Une case cochée d'office au-delà d'un seuil d'un autre champ : le forfait travaux ne vaut
    # qu'au-delà de cinq ans de détention. (champ, seuil).
    defaut_au_dela: tuple[str, int] | None = None
    # Un champ qui ne vaut que pour une réponse d'un autre champ. (champ, valeur) : le formulaire
    # ne le montre que si ce champ porte cette valeur. None : toujours.
    si: tuple[str, str] | None = None
    # SON CONTRAIRE : un champ qui ne vaut PAS pour une réponse d'un autre. (champ, valeur) : le
    # formulaire le cache quand ce champ porte cette valeur. None : jamais.
    sauf: tuple[str, str] | None = None


def _defauts_du_moteur(moteur) -> dict[str, object]:
    """Les valeurs par défaut des paramètres d'un moteur, lues dans sa signature."""
    return {
        nom: p.default
        for nom, p in inspect.signature(moteur).parameters.items()
        if p.default is not inspect.Parameter.empty and p.default is not None
    }


_DEFAUTS_PV_IMMO = _defauts_du_moteur(_pv_immo.calculer_plus_value_immobiliere)
_DEFAUTS_RETRAITE = _defauts_du_moteur(_diagnostic_retraite.diagnostiquer)
_DEFAUTS_PREVOYANCE = _defauts_du_moteur(_diagnostic_prevoyance.diagnostiquer)
# Les champs propres au gérant majoritaire (TNS) : rien pour un président de SAS.
_SI_GERANT = ("statut", "gerant_majoritaire")
# Les champs propres au régime franco-allemand.
_SI_FRANCO_ALLEMAND = ("regime_matrimonial", "participation_acquets_franco_allemande")
_SI_ATTRIBUTION_INTEGRALE = ("regime_matrimonial", "communaute_universelle_attribution_integrale")
# L'activité, ou la caisse d'une profession libérale réglementée (comparaison des statuts).
_PROFESSIONS_STATUTS = _statuts_dirigeant.PROFESSIONS


@dataclass(frozen=True)
class CalculateurInfo:
    cle: str
    nom: str
    description: str
    exemple: str
    champs: tuple[ChampInfo, ...] = field(default=())


# Les situations de foyer que plusieurs calculateurs partagent. Le nombre de parts se DÉRIVE de
# ces deux champs par la règle du quotient familial ; un champ `nombre_parts` direct l'emporte.
#
# Le DOMICILE FISCAL en fait partie : un foyer domicilié dans un département d'outre-mer voit son
# impôt réduit de 30 ou 40 % (art. 197, I, 3), et tout calcul qui refait l'impôt du foyer en
# dépend. Vide, il vaut la métropole.
_CHAMPS_FOYER = (
    ChampInfo("situation", "Situation du foyer", "choix", ("celibataire", "couple")),
    ChampInfo("enfants", "Enfants à charge", "entier"),
    ChampInfo("nombre_parts", "Nombre de parts (si connu)", "nombre"),
    ChampInfo(
        "domicile",
        "Domicile fiscal",
        "choix",
        ("metropole", "guadeloupe_martinique_reunion", "guyane_mayotte"),
    ),
)

# LA RÉFACTION OUTRE-MER D'UN CALCULATEUR À TRANCHE DÉCLARÉE. Ces calculateurs ne refont pas
# l'impôt du foyer : ils taxent le revenu simulé à la tranche marginale. La tranche reste celle
# du barème ; la réfaction (art. 197, I, 3) se dit à part, et seulement quand elle joue encore
# sur l'euro suivant - une réfaction déjà à son plafond est un montant fixe, l'euro suivant paie
# la tranche pleine. Vide, aucune réfaction : métropole, ou plafond atteint. Le préremplissage
# la vérifie sur l'avis (`impot_revenu.refaction_a_la_marge`) ; le moteur l'applique
# (`impot_revenu.impot_marginal`) ; sur un millésime où elle n'est pas écrite, il calcule à la
# tranche pleine et le dit.
_CHAMP_REFACTION = ChampInfo(
    "refaction_outre_mer",
    "Réfaction outre-mer",
    "choix",
    ("aucune", "guadeloupe_martinique_reunion", "guyane_mayotte", "plafond_atteint"),
    aide=(
        "Elle ne joue sur l'euro simulé que sous son plafond : au plafond, l'euro suivant "
        "paie la tranche pleine (« Plafond atteint »)."
    ),
)


# LES CHAMPS DU DIAGNOSTIC DE L'IMPÔT SUR LE REVENU, rangés comme la déclaration. Aucun n'est
# obligatoire au-delà de la situation et de l'année : un champ vide vaut zéro. Les réductions
# dont le calcul dépend de l'histoire d'un investissement (Pinel, Girardin, logement social
# outre-mer) se saisissent par leur montant de l'année.
_DIAG_FOYER = "Le foyer"
_DIAG_REVENUS = "Les revenus"
_DIAG_CHARGES = "Les charges déductibles"
_DIAG_NICHES = "Les réductions et crédits d'impôt"
_DIAG_PROJET = "Le projet"
CHAMPS_DIAGNOSTIC_IR: tuple[ChampInfo, ...] = (
    ChampInfo(
        "situation", "Situation du foyer", "choix", ("celibataire", "couple", "veuf"),
        groupe=_DIAG_FOYER,
        aide=(
            "Divorcé, séparé ou en union libre : célibataire. Veuf avec un enfant à charge : "
            "le quotient d'un couple."
        ),
    ),
    ChampInfo("enfants", "Enfants à charge (résidence exclusive)", "entier", groupe=_DIAG_FOYER,
              aide="Mineurs, et majeurs rattachés au foyer."),
    ChampInfo("enfants_alternes", "Enfants en résidence alternée", "entier", groupe=_DIAG_FOYER),
    ChampInfo("enfants_invalides", "Dont enfants à charge invalides (carte d'invalidité)", "entier",
              groupe=_DIAG_FOYER),
    ChampInfo("enfants_alternes_invalides", "Dont enfants en résidence alternée invalides",
              "entier", groupe=_DIAG_FOYER),
    ChampInfo("parent_isole", "Parent isolé (case T)", "booleen", groupe=_DIAG_FOYER),
    ChampInfo("vivant_seul", "Vit seul et a élevé seul un enfant (case L)", "booleen",
              groupe=_DIAG_FOYER),
    ChampInfo("naissance_1", "Année de naissance du déclarant 1", "entier", groupe=_DIAG_FOYER,
              aide="À 65 ans dans l'année : abattement si le revenu est modeste, plafond de l'emploi à domicile majoré."),
    ChampInfo("naissance_2", "Année de naissance du déclarant 2", "entier", groupe=_DIAG_FOYER),
    ChampInfo("invalide_1", "Déclarant 1 invalide ou ancien combattant (P, W)", "booleen",
              groupe=_DIAG_FOYER),
    ChampInfo("invalide_2", "Déclarant 2 invalide ou ancien combattant (F, S)", "booleen",
              groupe=_DIAG_FOYER),
    ChampInfo(
        "domicile", "Domicile fiscal", "choix",
        ("metropole", "guadeloupe_martinique_reunion", "guyane_mayotte"), groupe=_DIAG_FOYER,
    ),
    ChampInfo("annee_revenus", "Année des revenus", "entier", groupe=_DIAG_FOYER),
    ChampInfo("salaires_1", "Salaires du déclarant 1", "nombre", groupe=_DIAG_REVENUS),
    ChampInfo("frais_reels_1", "Frais réels du déclarant 1", "nombre", groupe=_DIAG_REVENUS,
              aide="Vide : la déduction forfaitaire de 10 % s'applique."),
    ChampInfo("salaires_2", "Salaires du déclarant 2", "nombre", groupe=_DIAG_REVENUS),
    ChampInfo("frais_reels_2", "Frais réels du déclarant 2", "nombre", groupe=_DIAG_REVENUS),
    ChampInfo("pensions_1", "Pensions et retraites du déclarant 1", "nombre", groupe=_DIAG_REVENUS),
    ChampInfo("pensions_2", "Pensions et retraites du déclarant 2", "nombre", groupe=_DIAG_REVENUS),
    ChampInfo("pensions_hors_retraite", "Dont pensions qui ne sont pas des retraites", "nombre", groupe=_DIAG_REVENUS,
              aide="Invalidité, pension alimentaire reçue. Depuis les revenus 2026, l'abattement des seules retraites est limité à 1 000 € par foyer."),
    ChampInfo("pensions_ancien_plafond", "Retraite déjà perçue en 2025, et impôt de 2025 inférieur à 61 €", "booleen", groupe=_DIAG_REVENUS,
              aide="Pour les revenus 2026 seulement, l'ancien plafond de l'abattement s'applique encore."),
    ChampInfo("benefices", "Bénéfices nets imposables (BIC, BNC, BA)", "nombre",
              groupe=_DIAG_REVENUS, aide="Après abattement du régime micro, ou résultat du réel."),
    ChampInfo("revenus_fonciers", "Revenus fonciers nets (régime réel)", "nombre",
              groupe=_DIAG_REVENUS),
    # Les loyers bruts ont leur champ : jamais un brut dans un champ net.
    ChampInfo("loyers_micro_foncier", "Loyers bruts au micro-foncier", "nombre",
              groupe=_DIAG_REVENUS),
    ChampInfo("deficit_foncier", "Déficit foncier imputable sur le revenu global", "nombre",
              groupe=_DIAG_REVENUS),
    ChampInfo("depenses_renovation_energetique",
              "Dépenses de rénovation énergétique (déficit foncier)", "nombre",
              groupe=_DIAG_REVENUS,
              aide="Travaux de E, F ou G vers A à D : la limite du déficit monte jusqu'à "
                   "21 400 €. Vide : le déficit déclaré passe jusqu'à cette limite, signalé."),
    ChampInfo("dividendes", "Dividendes", "nombre", groupe=_DIAG_REVENUS),
    ChampInfo("autres_revenus_mobiliers", "Intérêts et autres produits de placement", "nombre",
              groupe=_DIAG_REVENUS),
    ChampInfo("plus_values_mobilieres", "Plus-values mobilières nettes", "nombre",
              groupe=_DIAG_REVENUS, aide="Cessions de titres, après imputation des moins-values."),
    ChampInfo("option_bareme", "Option pour le barème des revenus mobiliers (case 2OP)",
              "booleen", groupe=_DIAG_REVENUS,
              aide="Décochée : prélèvement forfaitaire de 12,8 %. Cochée : 6,8 points de CSG déductibles."),
    ChampInfo("revenus_mobiliers_sans_ps_a_la_source",
              "Revenus mobiliers versés sans prélèvements sociaux à la source", "booleen",
              groupe=_DIAG_REVENUS,
              aide="Payeur étranger : la CSG passe par l'avis et se déduit l'année suivante."),
    ChampInfo("revenus_exceptionnels", "Revenus exceptionnels (système du quotient)", "nombre",
              groupe=_DIAG_REVENUS),
    ChampInfo("autres_revenus", "Autres revenus nets imposables", "nombre", groupe=_DIAG_REVENUS),
    ChampInfo("pensions_enfants_majeurs", "Pensions versées à des enfants majeurs", "nombre",
              groupe=_DIAG_CHARGES),
    ChampInfo("enfants_majeurs_aides", "Nombre d'enfants majeurs aidés", "entier",
              groupe=_DIAG_CHARGES),
    ChampInfo("autres_pensions_alimentaires", "Autres pensions alimentaires versées", "nombre",
              groupe=_DIAG_CHARGES),
    ChampInfo("versements_per", "Versements PER déductibles de l'année", "nombre",
              groupe=_DIAG_CHARGES),
    ChampInfo("plafond_per", "Plafond épargne retraite disponible (avis d'imposition)", "nombre",
              groupe=_DIAG_CHARGES),
    ChampInfo("csg_deductible", "CSG déductible", "nombre", groupe=_DIAG_CHARGES,
              aide="Celle préremplie sur la déclaration (case 6DE). La CSG des revenus mobiliers de l'année au barème se calcule seule."),
    ChampInfo("dons_aide", "Dons aux organismes d'aide aux personnes en difficulté", "nombre",
              groupe=_DIAG_NICHES,
              aide="Réduction de 75 %, dans la limite de 2 000 € depuis les revenus 2026. Revenus 2025 : ici les dons versés avant le 14 octobre (plafond de 1 000 €)."),
    ChampInfo("dons_aide_releve", "Dons aux organismes d'aide, plafond relevé", "nombre",
              groupe=_DIAG_NICHES,
              aide="Revenus 2025 seulement, dons versés à partir du 14 octobre : plafond porté à 2 000 €, dons antérieurs compris."),
    ChampInfo("dons", "Autres dons aux œuvres", "nombre", groupe=_DIAG_NICHES,
              aide="Réduction de 66 %, dans la limite de 20 % du revenu imposable."),
    ChampInfo("emploi_domicile", "Emploi d'un salarié à domicile", "nombre", groupe=_DIAG_NICHES,
              aide="Dépenses de l'année, nettes des aides perçues : crédit de 50 %."),
    ChampInfo("emploi_domicile_premiere_annee", "Premier emploi direct d'un salarié à domicile",
              "booleen", groupe=_DIAG_NICHES),
    ChampInfo("emploi_domicile_invalidite", "Emploi à domicile d'une personne invalide",
              "booleen", groupe=_DIAG_NICHES),
    ChampInfo("frais_garde_1", "Frais de garde, premier enfant de moins de 6 ans", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("frais_garde_2", "Frais de garde, deuxième enfant", "nombre", groupe=_DIAG_NICHES),
    ChampInfo("frais_garde_3", "Frais de garde, troisième enfant", "nombre", groupe=_DIAG_NICHES),
    ChampInfo("frais_garde_alterne", "Frais de garde, enfant en résidence alternée", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("enfants_college", "Enfants au collège", "entier", groupe=_DIAG_NICHES,
              aide="Revenus 2025 et avant : la réduction pour frais de scolarité est supprimée depuis les revenus 2026."),
    ChampInfo("enfants_lycee", "Enfants au lycée", "entier", groupe=_DIAG_NICHES),
    ChampInfo("enfants_superieur", "Enfants dans l'enseignement supérieur", "entier",
              groupe=_DIAG_NICHES),
    ChampInfo("ehpad", "Hébergement en établissement pour personnes dépendantes", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("fcpi", "Souscription de FCPI", "nombre", groupe=_DIAG_NICHES),
    ChampInfo("fcpi_majore", "Souscription de FCPI au taux majoré (25 %)", "nombre",
              groupe=_DIAG_NICHES,
              aide="Versements du 28 septembre 2025 au 20 février 2026, fonds agréés en 2024 ou 2025."),
    ChampInfo("fip_outre_mer_corse", "Souscription de FIP outre-mer ou Corse", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("pme", "Souscription au capital de PME", "nombre", groupe=_DIAG_NICHES),
    ChampInfo("esus", "Souscription ESUS ou foncière solidaire", "nombre", groupe=_DIAG_NICHES,
              aide="Réduction de 25 %. Versements du 1er au 21 octobre 2026 : 18 %, à saisir avec les PME."),
    ChampInfo("sofica", "Souscription de Sofica", "nombre", groupe=_DIAG_NICHES),
    ChampInfo("sofica_taux", "Taux de la Sofica", "choix", ("30", "36", "48"), groupe=_DIAG_NICHES,
              aide="Vide : 30 %, le taux de base."),
    ChampInfo("pinel", "Réduction Pinel ou Denormandie de l'année", "nombre", groupe=_DIAG_NICHES),
    ChampInfo("pinel_outre_mer", "Réduction Pinel outre-mer de l'année", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("girardin_industriel", "Réduction Girardin industriel de l'année", "nombre",
              groupe=_DIAG_NICHES,
              aide="Montant de la réduction (déclaration 2042 IOM), pas l'apport."),
    ChampInfo("girardin_retrocession", "Rétrocession à l'exploitant", "choix", ("56", "66"),
              groupe=_DIAG_NICHES, aide="Vide : 56 %, retenus pour 44 % au plafond de 18 000 €."),
    ChampInfo("logement_social_outre_mer", "Réduction logement social outre-mer de l'année",
              "nombre", groupe=_DIAG_NICHES),
    ChampInfo("outre_mer_logement", "Réduction logement outre-mer (199 undecies A)", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("option_plafond_revenu_outre_mer",
              "Option pour le plafond outre-mer en fraction du revenu (case HQA)", "booleen",
              groupe=_DIAG_NICHES,
              aide="15 % du revenu pour le logement social, 11 % pour le Girardin, au lieu de 40 000 € et 30 600 €."),
    ChampInfo("autres_reductions_plafonnees", "Autres réductions soumises au plafond", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("autres_reductions_hors_plafond", "Autres réductions hors plafond", "nombre",
              groupe=_DIAG_NICHES),
    ChampInfo("autres_credits", "Autres crédits d'impôt", "nombre", groupe=_DIAG_NICHES),
    ChampInfo("prelevement_verse", "Prélèvement à la source et acomptes déjà versés", "nombre",
              groupe=_DIAG_PROJET),
    ChampInfo("versement_per_envisage", "Versement PER envisagé", "nombre", groupe=_DIAG_PROJET),
    ChampInfo("revenu_fiscal_reference", "Revenu fiscal de référence (si connu)", "nombre",
              groupe=_DIAG_PROJET,
              aide="Pour la contribution sur les hauts revenus ; vide, il s'estime."),
)


# L'ordre est celui de l'affichage.
CALCULATEURS: tuple[CalculateurInfo, ...] = (
    CalculateurInfo(
        cle="impot_revenu",
        nom="Impôt sur le revenu : calcul rapide",
        description=(
            "L'impôt du foyer au barème, la tranche marginale et le taux moyen, "
            "à partir du revenu net imposable et du nombre de parts, puis l'impôt "
            "net et le solde une fois réductions, crédits et prélèvement déclarés."
        ),
        exemple=(
            "Mon client est marié avec deux enfants, 95 000 € de revenu "
            "imposable en 2024 : quel impôt et quelle TMI ?"
        ),
        champs=(
            ChampInfo("revenu_imposable", "Revenu net imposable du foyer", "nombre"),
            *_CHAMPS_FOYER,
            ChampInfo(
                "parent_isole",
                "Parent isolé (case T)",
                "booleen",
                aide="Personne seule qui élève seule ses enfants à charge : une demi-part "
                "de plus, au plafond propre de la case T.",
            ),
            ChampInfo("annee_revenus", "Année des revenus", "entier"),
            ChampInfo("reductions", "Réductions d'impôt (total)", "nombre"),
            ChampInfo("credits", "Crédits d'impôt (total)", "nombre"),
            ChampInfo(
                "prelevement_verse",
                "Prélèvement à la source et acomptes déjà versés",
                "nombre",
            ),
        ),
    ),
    # Le diagnostic de l'impôt sur le revenu : des revenus de chaque déclarant à l'impôt net,
    # comme la déclaration. Le calculateur précédent part du revenu imposable de l'avis.
    CalculateurInfo(
        cle="diagnostic_ir",
        nom="Impôt sur le revenu : diagnostic complet",
        description=(
            "L'impôt du foyer à partir de ses revenus : quotient familial complet, "
            "réductions et crédits à partir de la dépense, plafonnement des niches, "
            "outre-mer et Girardin, tranche marginale, marge avant la tranche suivante "
            "et effet d'un versement PER."
        ),
        exemple=(
            "Couple en Martinique avec deux enfants, 62 000 € et 38 000 € de salaires, "
            "8 000 € de réduction Girardin : quel impôt et quelle marge sous les plafonds ?"
        ),
        champs=CHAMPS_DIAGNOSTIC_IR,
    ),
    CalculateurInfo(
        cle="budget",
        nom="Budget du foyer et reste à vivre",
        description=(
            "Le budget mensuel poste par poste : reste à vivre, capacité d'épargne, "
            "taux d'épargne et taux d'endettement."
        ),
        exemple=(
            "Budget de mon client : 5 200 € de salaires, 1 350 € de crédit "
            "immobilier, 800 € d'alimentation : quel reste à vivre ?"
        ),
        champs=(
            *(
                ChampInfo(
                    poste.cle,
                    poste.libelle,
                    "nombre",
                    groupe=f"{LIBELLE_BLOC[poste.bloc]} (par mois)",
                )
                for poste in GRILLE_STANDARD
            ),
            ChampInfo("personnes_foyer", "Personnes au foyer", "entier", groupe="Repères"),
            ChampInfo(
                "epargne_disponible",
                "Épargne disponible (livrets, comptes)",
                "nombre",
                groupe="Repères",
            ),
            # L'assiette du taux d'endettement : le revenu annuel du foyer. Vide, le taux se
            # calcule sur les revenus encaissés du budget.
            ChampInfo(
                "revenu_annuel_foyer",
                "Revenu annuel du foyer (assiette du taux d'endettement)",
                "nombre",
                groupe="Repères",
            ),
        ),
    ),
    CalculateurInfo(
        cle="projection_patrimoine",
        nom="Projection du patrimoine",
        description=(
            "Le patrimoine année par année : actifs revalorisés, prêts qui "
            "s'éteignent, budget, retraite et événements datés, sous hypothèses "
            "affichées."
        ),
        exemple=(
            "Projection du patrimoine de mon client sur 15 ans : 400 000 € "
            "d'immobilier, 150 000 € de financier."
        ),
        champs=(
            ChampInfo("horizon_ans", "Horizon de projection (années)", "entier", groupe="Horizon"),
            ChampInfo("valeur_immobilier", "Immobilier", "nombre", groupe="Patrimoine de départ"),
            ChampInfo("valeur_financier", "Financier", "nombre", groupe="Patrimoine de départ"),
            ChampInfo("valeur_professionnel", "Professionnel", "nombre", groupe="Patrimoine de départ"),
            ChampInfo("valeur_autres", "Autres actifs", "nombre", groupe="Patrimoine de départ"),
            ChampInfo("tresorerie", "Trésorerie (livrets, comptes)", "nombre", groupe="Patrimoine de départ"),
            ChampInfo("taux_immobilier_pct", "Immobilier (% par an)", "nombre", groupe="Hypothèses de revalorisation"),
            ChampInfo("taux_financier_pct", "Financier (% par an)", "nombre", groupe="Hypothèses de revalorisation"),
            ChampInfo("taux_professionnel_pct", "Professionnel (% par an)", "nombre", groupe="Hypothèses de revalorisation"),
            ChampInfo("taux_tresorerie_pct", "Trésorerie (% par an)", "nombre", groupe="Hypothèses de revalorisation"),
            ChampInfo("revenus_annuels", "Revenus annuels encaissés (salaires, pensions, loyers)", "nombre", groupe="Budget annuel"),
            ChampInfo("indexation_revenus_pct", "Indexation des revenus (% par an)", "nombre", groupe="Budget annuel"),
            # Les impôts à part du train de vie : sans dépenses saisies, aucun excédent n'est
            # placé.
            ChampInfo(
                "impots_annuels",
                "Impôts et taxes (par an)",
                "nombre",
                groupe="Budget annuel",
                aide="Avec le revenu imposable saisi plus bas, hors impôt sur le revenu : "
                "il est recalculé chaque année.",
            ),
            ChampInfo("depenses_annuelles", "Dépenses annuelles, hors impôts, prêts et épargne", "nombre", groupe="Budget annuel"),
            ChampInfo("indexation_depenses_pct", "Indexation des dépenses (% par an)", "nombre", groupe="Budget annuel"),
            ChampInfo("versements_annuels", "Versements programmés sur les placements (par an)", "nombre", groupe="Budget annuel"),
            ChampInfo("annee_retraite", "Année du départ à la retraite", "entier", groupe="Retraite"),
            ChampInfo("revenus_retraite_annuels", "Revenus de retraite (par an, en euros d'aujourd'hui)", "nombre", groupe="Retraite"),
            ChampInfo("pret_1_capital", "Capital restant dû", "nombre", groupe="Prêt 1"),
            ChampInfo("pret_1_taux_pct", "Taux du prêt (%)", "nombre", groupe="Prêt 1"),
            ChampInfo("pret_1_mensualite", "Mensualité hors assurance", "nombre", groupe="Prêt 1"),
            ChampInfo("pret_1_assurance", "Assurance du prêt (par mois)", "nombre", groupe="Prêt 1"),
            ChampInfo("pret_1_annee_fin", "Année de la dernière mensualité", "entier", groupe="Prêt 1"),
            ChampInfo("pret_1_in_fine", "Prêt in fine", "booleen", groupe="Prêt 1"),
            ChampInfo("pret_2_capital", "Capital restant dû", "nombre", groupe="Prêt 2"),
            ChampInfo("pret_2_taux_pct", "Taux du prêt (%)", "nombre", groupe="Prêt 2"),
            ChampInfo("pret_2_mensualite", "Mensualité hors assurance", "nombre", groupe="Prêt 2"),
            ChampInfo("pret_2_assurance", "Assurance du prêt (par mois)", "nombre", groupe="Prêt 2"),
            ChampInfo("pret_2_annee_fin", "Année de la dernière mensualité", "entier", groupe="Prêt 2"),
            ChampInfo("pret_2_in_fine", "Prêt in fine", "booleen", groupe="Prêt 2"),
            ChampInfo("pret_3_capital", "Capital restant dû", "nombre", groupe="Prêt 3"),
            ChampInfo("pret_3_taux_pct", "Taux du prêt (%)", "nombre", groupe="Prêt 3"),
            ChampInfo("pret_3_mensualite", "Mensualité hors assurance", "nombre", groupe="Prêt 3"),
            ChampInfo("pret_3_assurance", "Assurance du prêt (par mois)", "nombre", groupe="Prêt 3"),
            ChampInfo("pret_3_annee_fin", "Année de la dernière mensualité", "entier", groupe="Prêt 3"),
            ChampInfo("pret_3_in_fine", "Prêt in fine", "booleen", groupe="Prêt 3"),
            ChampInfo("apport_annee", "Apport exceptionnel : année", "entier", groupe="Événements"),
            ChampInfo("apport_montant", "Apport exceptionnel : montant", "nombre", groupe="Événements"),
            ChampInfo("depense_annee", "Dépense exceptionnelle : année", "entier", groupe="Événements"),
            ChampInfo("depense_montant", "Dépense exceptionnelle : montant", "nombre", groupe="Événements"),
            ChampInfo("cession_pro_annee", "Cession du patrimoine professionnel : année", "entier", groupe="Événements"),
            ChampInfo("cession_pro_prix", "Cession : prix (si différent de la valeur projetée)", "nombre", groupe="Événements"),
            ChampInfo("acquisition_annee", "Acquisition immobilière : année", "entier", groupe="Événements"),
            ChampInfo("acquisition_prix", "Acquisition : prix", "nombre", groupe="Événements"),
            ChampInfo("acquisition_emprunt", "Acquisition : montant emprunté", "nombre", groupe="Événements"),
            ChampInfo("acquisition_taux_pct", "Acquisition : taux de l'emprunt (%)", "nombre", groupe="Événements"),
            ChampInfo("acquisition_duree_ans", "Acquisition : durée de l'emprunt (années)", "entier", groupe="Événements"),
            # L'IMPÔT RECALCULÉ CHAQUE ANNÉE : le moteur d'impôt, au barème du millésime ou au
            # dernier connu.
            ChampInfo(
                "revenu_imposable",
                "Revenu net imposable du foyer (année en cours)",
                "nombre",
                groupe="Impôt sur le revenu",
                aide="Saisi, l'impôt sur le revenu se recalcule chaque année, au barème de "
                "l'année ou au dernier barème connu. Vide : l'impôt reste celui déclaré.",
            ),
            ChampInfo(
                "revenu_imposable_retraite",
                "Revenu net imposable à la retraite (en euros d'aujourd'hui)",
                "nombre",
                groupe="Impôt sur le revenu",
                aide="Vide : estimé depuis les revenus de retraite, et dit en hypothèse.",
            ),
            *(replace(c, groupe="Impôt sur le revenu") for c in _CHAMPS_FOYER),
        ),
    ),
    CalculateurInfo(
        cle="capacite_acquisition",
        nom="Capacité d'acquisition",
        description=(
            "Le prix maximal d'un bien, frais d'acquisition compris, d'après les "
            "revenus, l'apport et les mensualités déjà en cours : taux d'effort du HCSF, "
            "reste à vivre et prêt à taux zéro."
        ),
        exemple=(
            "Mon client gagne 6 000 € et dispose de 50 000 € d'apport : jusqu'à "
            "quel prix peut-il acheter sur 25 ans à 3,5 % ?"
        ),
        champs=(
            ChampInfo("revenus_mensuels", "Revenus mensuels du foyer", "nombre", groupe="Le foyer"),
            ChampInfo("charges_credit_existantes", "Mensualités de prêt déjà en cours (par mois)", "nombre", groupe="Le foyer"),
            ChampInfo("apport", "Apport", "nombre", groupe="Le foyer"),
            ChampInfo(
                "reste_a_vivre_minimal",
                "Reste à vivre minimal (par mois)",
                "nombre",
                groupe="Le foyer",
                aide="Facultatif : aucune règle ne le fixe ; posé, il borne la mensualité.",
            ),
            ChampInfo("taux_annuel_pct", "Taux du prêt (%)", "nombre", groupe="Le prêt"),
            ChampInfo("duree_ans", "Durée du prêt (années)", "entier", groupe="Le prêt"),
            ChampInfo("taux_assurance_pct", "Taux de l'assurance (%)", "nombre", groupe="Le prêt"),
            ChampInfo("taux_effort_pct", "Taux d'effort retenu (%, 35 par défaut)", "nombre", groupe="Le prêt"),
            ChampInfo("type_bien", "Type de bien", "choix", ("ancien", "neuf"), groupe="Le bien"),
            ChampInfo(
                "departement",
                "Département du bien",
                "entier",
                groupe="Le bien",
                aide="Son numéro (972 pour la Martinique) : il donne le taux des droits de mutation.",
            ),
            ChampInfo("taux_dmto_pct", "Taux départemental des droits de mutation (%)", "nombre", groupe="Le bien"),
            ChampInfo(
                "premiere_propriete",
                "Première propriété, résidence principale",
                "booleen",
                groupe="Le bien",
                aide="Pas propriétaire de sa résidence principale depuis deux ans : droits réduits, prêt à taux zéro.",
            ),
            ChampInfo(
                "enfant_moins_3_ans",
                "Enfant à naître ou de moins de trois ans",
                "booleen",
                groupe="Prêt à taux zéro",
                aide="Depuis 2027, il ouvre le prêt à taux zéro même à un foyer déjà propriétaire.",
            ),
            ChampInfo(
                "moins_de_35_ans",
                "Tous les emprunteurs ont moins de 35 ans",
                "booleen",
                groupe="Prêt à taux zéro",
                aide="Offres émises à partir du 1er avril 2027 : l'ancien avec travaux est ouvert dans toutes les zones.",
            ),
            ChampInfo(
                "zone_ptz",
                "Zone du logement",
                "choix",
                ("a_abis", "b1", "b2", "c"),
                groupe="Prêt à taux zéro",
                aide="Outre-mer : zone B1, sauf dix communes en zone A.",
            ),
            ChampInfo(
                "operation_ptz",
                "Opération",
                "choix",
                ("neuf_collectif", "neuf_individuel", "ancien_travaux"),
                groupe="Prêt à taux zéro",
            ),
            ChampInfo("personnes", "Personnes destinées à occuper le logement", "entier", groupe="Prêt à taux zéro"),
            ChampInfo(
                "revenu_fiscal_reference",
                "Revenu fiscal de référence (avis de l'année N-2)",
                "nombre",
                groupe="Prêt à taux zéro",
            ),
        ),
    ),
    CalculateurInfo(
        cle="investissement_locatif",
        nom="Investissement locatif : régimes comparés sur la durée",
        description=(
            "Le même bien loué nu ou meublé, en direct ou en société à l'IS, année par "
            "année jusqu'à la revente : rendements, cash-flow et effort d'épargne, "
            "impôts, plus-value, taux de rendement interne et enrichissement net."
        ),
        exemple=(
            "Appartement à 200 000 € loué 900 €, 36 000 € d'apport, prêt sur "
            "20 ans à 3,5 % : quel rendement locatif et quel effort d'épargne ?"
        ),
        champs=(
            ChampInfo("prix", "Prix du bien", "nombre", groupe="Le bien"),
            ChampInfo("type_bien", "Type de bien", "choix", ("ancien", "neuf"), groupe="Le bien"),
            ChampInfo("departement", "Département du bien", "entier", groupe="Le bien",
                      aide="Son numéro (972 pour la Martinique) : il donne le taux des droits de mutation."),
            ChampInfo("frais_acquisition", "Frais d'acquisition (calculés si vide)", "nombre", groupe="Le bien"),
            ChampInfo("travaux", "Travaux", "nombre", groupe="Le bien"),
            ChampInfo(
                "travaux_non_deductibles",
                "Travaux de construction ou d'agrandissement (non déductibles)",
                "booleen",
                groupe="Le bien",
            ),
            ChampInfo(
                "renovation_energetique",
                "Rénovation énergétique (de E, F ou G vers A à D)",
                "booleen",
                groupe="Le bien",
                aide="Location nue : le déficit imputable monte jusqu'à 21 400 € (dépenses payées jusqu'en 2027).",
            ),
            ChampInfo("mobilier", "Mobilier (location meublée)", "nombre", groupe="Le bien"),
            ChampInfo("apport", "Apport", "nombre", groupe="Le financement"),
            ChampInfo("taux_annuel_pct", "Taux du prêt (%)", "nombre", groupe="Le financement"),
            ChampInfo("duree_ans", "Durée du prêt (années)", "entier", groupe="Le financement"),
            ChampInfo("taux_assurance_pct", "Taux de l'assurance (%)", "nombre", groupe="Le financement"),
            ChampInfo("mode_assurance", "Assiette de l'assurance", "choix", ("capital_initial", "capital_restant"), groupe="Le financement"),
            ChampInfo("type_pret", "Forme du prêt", "choix", ("amortissable", "in_fine"), groupe="Le financement"),
            ChampInfo("differe_mois", "Différé partiel (mois d'intérêts seuls)", "entier", groupe="Le financement"),
            ChampInfo("frais_dossier", "Frais de dossier", "nombre", groupe="Le financement"),
            ChampInfo("frais_garantie", "Frais de garantie", "nombre", groupe="Le financement"),
            ChampInfo("loyer_mensuel", "Loyer mensuel hors charges, location nue", "nombre", groupe="L'exploitation"),
            ChampInfo("loyer_mensuel_meuble", "Loyer mensuel meublé (si différent)", "nombre", groupe="L'exploitation"),
            ChampInfo("vacance_pct", "Vacance locative (%)", "nombre", groupe="L'exploitation"),
            ChampInfo("taxe_fonciere", "Taxe foncière", "nombre", groupe="L'exploitation"),
            ChampInfo("charges_copropriete", "Charges de copropriété non récupérables", "nombre", groupe="L'exploitation"),
            ChampInfo("assurance_pno", "Assurance propriétaire non occupant", "nombre", groupe="L'exploitation"),
            ChampInfo("gestion_pct", "Gestion locative (% des loyers)", "nombre", groupe="L'exploitation"),
            ChampInfo("entretien", "Entretien courant (par an)", "nombre", groupe="L'exploitation"),
            ChampInfo("charges_annuelles", "Autres charges annuelles", "nombre", groupe="L'exploitation"),
            ChampInfo(
                "charges_meuble",
                "Frais propres au meublé ou à la société (comptable, CFE)",
                "nombre",
                groupe="L'exploitation",
            ),
            ChampInfo("revalorisation_loyers_pct", "Revalorisation des loyers (% par an)", "nombre", groupe="L'exploitation"),
            ChampInfo("revalorisation_charges_pct", "Revalorisation des charges (% par an)", "nombre", groupe="L'exploitation"),
            ChampInfo("horizon_ans", "Durée de détention (années, durée du prêt si vide)", "entier", groupe="La revente"),
            ChampInfo("revalorisation_bien_pct", "Revalorisation du bien (% par an)", "nombre", groupe="La revente"),
            ChampInfo("prix_revente", "Prix de revente (si connu)", "nombre", groupe="La revente"),
            ChampInfo("nombre_cedants", "Nombre de cédants", "entier", groupe="La revente"),
            ChampInfo("tmi_pct", "Tranche marginale d'imposition", "choix", ("0", "11", "30", "41", "45"), groupe="La fiscalité du foyer"),
            replace(_CHAMP_REFACTION, groupe="La fiscalité du foyer"),
            ChampInfo(
                "revenu_imposable",
                "Revenu imposable du foyer (hors projet)",
                "nombre",
                groupe="La fiscalité du foyer",
                aide="Donné avec la situation et les parts, l'impôt se calcule au barème complet du foyer.",
            ),
            ChampInfo("situation", "Situation du foyer", "choix", ("celibataire", "couple"), groupe="La fiscalité du foyer"),
            ChampInfo("nombre_parts", "Nombre de parts", "nombre", groupe="La fiscalité du foyer"),
            ChampInfo(
                "domicile",
                "Domicile fiscal",
                "choix",
                ("metropole", "guadeloupe_martinique_reunion", "guyane_mayotte"),
                groupe="La fiscalité du foyer",
            ),
            ChampInfo(
                "autres_revenus_activite",
                "Autres revenus d'activité du foyer (statut du loueur meublé)",
                "nombre",
                groupe="La fiscalité du foyer",
            ),
            ChampInfo("annee_revenus", "Année des premiers loyers", "entier", groupe="La fiscalité du foyer"),
            ChampInfo("part_terrain_pct", "Part du terrain (%, 15 par défaut)", "nombre", groupe="Amortissement et société"),
            ChampInfo("residence_services", "Résidence étudiante, senior ou médicalisée", "booleen", groupe="Amortissement et société",
                      aide="En meublé, ces logements échappent à la limite d'amortissement de 2027."),
            ChampInfo("duree_mobilier_ans", "Durée d'amortissement du mobilier (années)", "entier", groupe="Amortissement et société"),
            ChampInfo("duree_travaux_ans", "Durée d'amortissement des travaux (années)", "entier", groupe="Amortissement et société"),
            ChampInfo(
                "frais_acquisition_amortis",
                "Frais d'acquisition amortis plutôt que déduits la première année",
                "booleen",
                groupe="Amortissement et société",
            ),
            ChampInfo(
                "taux_cotisations_lmp_pct",
                "Cotisations sociales du loueur professionnel (%)",
                "nombre",
                groupe="Amortissement et société",
                aide=(
                    "Vide : barème des indépendants de l'année (sécurité sociale des "
                    "indépendants). Un taux saisi le remplace."
                ),
            ),
            ChampInfo("part_distribuee_pct", "Société à l'IS : part du résultat distribuée (%)", "nombre", groupe="Amortissement et société"),
            ChampInfo(
                "sans_taux_reduit",
                "Société à l'IS : conditions du taux réduit non remplies",
                "booleen",
                groupe="Amortissement et société",
            ),
            # LE DISPOSITIF : la réduction Pinel calculée par son module (`fiscalite.pinel`),
            # imputée sur les régimes de location nue.
            ChampInfo(
                "dispositif", "Dispositif de défiscalisation", "choix",
                ("aucun", "pinel", "pinel_plus", "pinel_outre_mer", "denormandie", "denormandie_outre_mer"),
                groupe="Le dispositif", defaut="aucun",
                aide="Pinel : investissements du 1er septembre 2014 au 31 décembre 2024. "
                "Denormandie : acquisitions de 2019 à 2028, travaux d'au moins 25 % du coût "
                "total. L'année des premiers loyers est celle de l'acquisition.",
            ),
            ChampInfo(
                "pinel_engagement_ans", "Engagement de location initial (6 ou 9 ans)", "entier",
                groupe="Le dispositif", sauf=("dispositif", "aucun"), defaut=6,
            ),
            ChampInfo(
                "pinel_prorogations", "Prorogations triennales prévues", "entier",
                groupe="Le dispositif", sauf=("dispositif", "aucun"),
                aide="Deux au plus après six ans, une après neuf.",
            ),
            ChampInfo(
                "surface_habitable", "Surface habitable (m²)", "entier",
                groupe="Le dispositif", sauf=("dispositif", "aucun"),
                aide="Elle borne la base à 5 500 € par mètre carré. Vide : la base n'est "
                "bornée qu'à 300 000 €.",
            ),
            # LA COMMUNE : zone du plafond de loyer, listes ACV et ORT.
            ChampInfo(
                "code_insee", "Code INSEE de la commune", "entier",
                groupe="Le dispositif", sauf=("dispositif", "aucun"),
                aide="Cinq chiffres (Corse non prise en charge). Contrôle le plafond de loyer "
                "de la zone et, pour le Denormandie, la commune Action cœur de ville ou ORT.",
            ),
            # LES RESSOURCES DU LOCATAIRE : plafond de la zone de la commune.
            ChampInfo(
                "ressources_locataire", "Revenu fiscal de référence du locataire", "nombre",
                groupe="Le dispositif", sauf=("dispositif", "aucun"),
                aide="Celui de l'avant-dernière année avant le bail. Avec la commune, contrôle "
                "le plafond de ressources de la zone.",
            ),
            ChampInfo(
                "locataire_en_couple", "Locataire en couple", "booleen",
                groupe="Le dispositif", sauf=("dispositif", "aucun"),
            ),
            ChampInfo(
                "locataire_personnes_a_charge", "Personnes à charge du locataire", "entier",
                groupe="Le dispositif", sauf=("dispositif", "aucun"),
            ),
        ),
    ),
    CalculateurInfo(
        cle="societe_civile",
        nom="Société civile : impôt sur le revenu ou sur les sociétés",
        description=(
            "Ce qu'une société civile immobilière laisse à ses associés chaque année, "
            "à l'impôt sur le revenu et à l'impôt sur les sociétés, comparée à la "
            "détention en direct et aux parts démembrées."
        ),
        exemple=(
            "Société civile immobilière : 36 000 € de loyers, 6 000 € de charges, "
            "5 000 € d'intérêts, TMI 41 % : impôt sur le revenu ou sur les sociétés ?"
        ),
        champs=(
            ChampInfo("loyers_annuels", "Loyers annuels", "nombre"),
            ChampInfo("charges", "Charges annuelles, hors intérêts", "nombre"),
            ChampInfo("interets", "Intérêts d'emprunt de l'année", "nombre"),
            ChampInfo("amortissement", "Amortissement de l'année (impôt sur les sociétés)", "nombre"),
            ChampInfo("tmi_pct", "Tranche marginale des associés", "choix", ("0", "11", "30", "41", "45")),
            _CHAMP_REFACTION,
            ChampInfo("part_distribuee_pct", "Part du résultat distribuée (%, 100 par défaut)", "nombre"),
            # La case dit l'exception, pas la règle : décochée, le taux réduit s'applique.
            ChampInfo(
                "sans_taux_reduit",
                "Conditions du taux réduit non remplies (taux normal seul)",
                "booleen",
            ),
            ChampInfo("annee", "Année de l'exercice (barèmes)", "entier"),
            # LES DEUX MODES DE PLUS : chacun sa colonne, seulement quand sa case est remplie.
            ChampInfo(
                "frais_societe",
                "Frais propres à la société (comptable, déclaration, banque)",
                "nombre",
                groupe="Comparer",
                aide="Rempli : la détention en direct se compare.",
            ),
            ChampInfo(
                "tmi_usufruitier_pct",
                "Parts démembrées : tranche marginale de l'usufruitier",
                "choix",
                ("0", "11", "30", "41", "45"),
                groupe="Comparer",
            ),
        ),
    ),
    CalculateurInfo(
        cle="remuneration_dirigeant",
        nom="Dirigeant : rémunération ou dividendes",
        description=(
            "Ce qu'il reste au dirigeant du résultat de sa société, selon le partage "
            "entre rémunération et dividendes, pour un président de SAS ou un gérant "
            "majoritaire."
        ),
        exemple=(
            "Président de SAS, 150 000 € de résultat avant sa rémunération, couple, "
            "deux parts : rémunération ou dividendes ?"
        ),
        champs=(
            ChampInfo(
                "statut", "Statut du dirigeant", "choix",
                ("president_sas", "gerant_majoritaire"), groupe="La société",
            ),
            ChampInfo(
                "resultat_avant_remuneration",
                "Résultat avant la rémunération du dirigeant",
                "nombre", groupe="La société",
            ),
            ChampInfo(
                "cout_remuneration",
                "Coût de la rémunération pour la société, cotisations comprises",
                "nombre", groupe="La société",
            ),
            ChampInfo(
                "part_distribuee_pct", "Part du résultat distribuée (%, 100 par défaut)",
                "nombre", groupe="La société",
            ),
            ChampInfo(
                "sans_taux_reduit",
                "Conditions du taux réduit non remplies (taux normal seul)",
                "booleen", groupe="La société",
            ),
            ChampInfo("annee", "Année de l'exercice (barèmes)", "entier", groupe="La société"),
            ChampInfo(
                "base_dividendes",
                "Capital, primes d'émission et comptes courants détenus par le gérant",
                "nombre", groupe="Le gérant majoritaire", si=_SI_GERANT,
            ),
            ChampInfo(
                "activite", "Activité", "choix",
                ("commerciale", "artisanale", "liberale"), groupe="Le gérant majoritaire", si=_SI_GERANT,
            ),
            # Outre-mer seulement : l'exonération propre à l'outre-mer vaut 75 % la
            # troisième année civile d'activité, 50 % ensuite (CSS, art. D756-4).
            ChampInfo(
                "anciennete_activite", "Ancienneté de l'activité (outre-mer)", "choix",
                ("quatrieme_annee_et_plus", "troisieme_annee", "deux_premieres_annees"),
                groupe="Le gérant majoritaire", si=_SI_GERANT,
            ),
            # LES CONTRAINTES DU MEILLEUR PARTAGE : les mêmes que la comparaison des statuts,
            # sans la pension (elle exige la carrière).
            ChampInfo("reserve_minimum", "Réserve minimum à garder dans la société", "nombre",
                      groupe="Les contraintes"),
            ChampInfo("remuneration_minimum", "Coût minimum de la rémunération", "nombre",
                      groupe="Les contraintes"),
            ChampInfo("trimestres_minimum", "Trimestres de retraite à valider chaque année",
                      "entier", groupe="Les contraintes"),
            ChampInfo(
                "autres_revenus_imposables",
                "Autres revenus nets imposables du foyer",
                "nombre", groupe="Le foyer",
            ),
            *(
                ChampInfo(c.cle, c.libelle, c.genre, c.choix, groupe="Le foyer")
                for c in _CHAMPS_FOYER
            ),
        ),
    ),
    # COMPARER LES STATUTS DU DIRIGEANT. Le même résultat et le même foyer, quatre statuts
    # chacun à sa meilleure répartition ; les SEL nommées ; les caisses que le moteur public
    # calcule, les autres refusées avec leur motif (`statuts_dirigeant`).
    CalculateurInfo(
        cle="comparaison_statuts_dirigeant",
        nom="Dirigeant : comparer les statuts",
        description=(
            "Le même résultat et le même foyer en entreprise individuelle à l'IR ou à l'IS, "
            "en gérant majoritaire de SARL ou de SELARL, en président de SAS ou de SELAS : "
            "chacun à sa meilleure répartition entre rémunération et dividendes, ses "
            "cotisations, ses impôts, son revenu disponible et ses droits sociaux."
        ),
        exemple=(
            "Médecin, 180 000 € de résultat, couple, deux enfants : exercice individuel, "
            "SELARL ou SELAS ?"
        ),
        champs=(
            ChampInfo(
                "resultat_avant_remuneration",
                "Résultat avant la rémunération du dirigeant",
                "nombre", groupe="L'activité",
            ),
            ChampInfo(
                "profession", "Activité ou caisse de la profession", "choix", _PROFESSIONS_STATUTS,
                groupe="L'activité",
            ),
            ChampInfo(
                "secteur_medecin", "Secteur de conventionnement", "choix",
                ("secteur_1", "secteur_2", "non_conventionne"), groupe="L'activité",
                si=("profession", "carmf"),
            ),
            ChampInfo(
                "part_distribuee_pct", "Part du résultat distribuée (%, 100 par défaut)",
                "nombre", groupe="L'activité",
            ),
            ChampInfo(
                "sans_taux_reduit",
                "Conditions du taux réduit non remplies (taux normal seul)",
                "booleen", groupe="L'activité",
            ),
            ChampInfo("annee", "Année de l'exercice (barèmes)", "entier", groupe="L'activité"),
            ChampInfo(
                "base_dividendes",
                "Capital, primes d'émission et comptes courants détenus par le gérant",
                "nombre", groupe="La société",
            ),
            ChampInfo(
                "benefice_net_precedent",
                "Bénéfice net de l'exercice précédent (entreprise individuelle à l'IS)",
                "nombre", groupe="La société",
            ),
            ChampInfo(
                "anciennete_activite", "Ancienneté de l'activité (outre-mer)", "choix",
                ("quatrieme_annee_et_plus", "troisieme_annee", "deux_premieres_annees"),
                groupe="La société",
            ),
            # LA SITUATION ACTUELLE : la référence des écarts et la carrière passée de la
            # pension.
            ChampInfo(
                "statut_actuel", "Statut actuel du dirigeant", "choix",
                _statuts_dirigeant.STATUTS_COMPARES, groupe="La situation actuelle",
            ),
            ChampInfo(
                "cout_remuneration_actuel",
                "Coût actuel de sa rémunération pour l'entreprise",
                "nombre", groupe="La situation actuelle",
            ),
            # LES CONTRAINTES DU MEILLEUR PARTAGE.
            ChampInfo("reserve_minimum", "Réserve minimum à garder dans la société", "nombre",
                      groupe="Les contraintes"),
            ChampInfo("remuneration_minimum", "Coût minimum de la rémunération", "nombre",
                      groupe="Les contraintes"),
            ChampInfo("trimestres_minimum", "Trimestres de retraite à valider chaque année",
                      "entier", groupe="Les contraintes"),
            ChampInfo("pension_minimum_mois", "Pension de retraite minimum, nette par mois",
                      "nombre", groupe="Les contraintes"),
            # LA RETRAITE PROJETÉE ET L'ÉPARGNE QUI LA MAINTIENT.
            ChampInfo("annee_naissance", "Année de naissance du dirigeant", "entier",
                      groupe="La retraite"),
            ChampInfo("annee_debut_activite", "Année de début d'activité", "entier",
                      groupe="La retraite"),
            ChampInfo("revenu_debut_activite", "Revenu brut annuel au début de l'activité",
                      "nombre", groupe="La retraite"),
            ChampInfo("evolution_revenu_pct", "Évolution annuelle du revenu jusqu'au départ (%)",
                      "nombre", groupe="La retraite"),
            ChampInfo("age_depart", "Âge de départ envisagé", "entier", groupe="La retraite"),
            ChampInfo("rendement_epargne_pct", "Rendement annuel de l'épargne retraite (%)",
                      "nombre", groupe="La retraite"),
            ChampInfo(
                "autres_revenus_imposables",
                "Autres revenus nets imposables du foyer",
                "nombre", groupe="Le foyer",
            ),
            *(
                ChampInfo(c.cle, c.libelle, c.genre, c.choix, groupe="Le foyer")
                for c in _CHAMPS_FOYER
            ),
        ),
    ),
    # LE DIAGNOSTIC RETRAITE. La pension de base et complémentaire à plusieurs âges de départ,
    # brute et nette, l'écart avec le revenu d'aujourd'hui et l'épargne qui le comble.
    CalculateurInfo(
        cle="diagnostic_retraite",
        nom="Diagnostic retraite",
        description=(
            "La pension de base et complémentaire, brute et nette, à l'âge légal, au taux "
            "plein et au départ envisagé, depuis le relevé de carrière : taux de "
            "remplacement, écart à combler, épargne à constituer et réversion."
        ),
        exemple=(
            "Diagnostic retraite de mon client salarié né en 1966, 150 trimestres et "
            "9 000 points Agirc-Arrco : quelle pension à 64 ans ?"
        ),
        champs=(
            ChampInfo("annee_naissance", "Année de naissance", "entier", groupe="Le client"),
            ChampInfo(
                "mois_naissance",
                "Mois de naissance (1 à 12)",
                "entier",
                groupe="Le client",
                aide="L'âge légal change en cours d'année pour les personnes nées en 1961 et en 1965.",
            ),
            ChampInfo(
                "statut",
                "Régime d'activité",
                "choix",
                ("salarie", "independant", "profession_liberale", "fonctionnaire"),
                groupe="Le client",
                defaut=_DEFAUTS_RETRAITE["statut"],
            ),
            ChampInfo(
                "enfants_eleves",
                "Enfants nés ou élevés",
                "entier",
                groupe="Le client",
                aide="À partir de trois, la pension de base est majorée de 10 %.",
            ),
            ChampInfo(
                "trimestres_acquis",
                "Trimestres acquis, tous régimes",
                "entier",
                groupe="Carrière (relevé de carrière)",
            ),
            ChampInfo(
                "annee_trimestres",
                "Année jusqu'à laquelle ces trimestres sont comptés",
                "entier",
                groupe="Carrière (relevé de carrière)",
                aide="Vide : l'année dernière. Les trimestres suivants se projettent jusqu'au départ.",
            ),
            ChampInfo(
                "trimestres_regime",
                "Dont trimestres au régime de base du statut",
                "entier",
                groupe="Carrière (relevé de carrière)",
                aide="Vide : tous les trimestres. Ils font le prorata de la pension de base.",
            ),
            ChampInfo(
                "trimestres_cotises",
                "Dont trimestres cotisés",
                "entier",
                groupe="Carrière (relevé de carrière)",
                aide="Au-delà de 120, le minimum contributif est majoré.",
            ),
            ChampInfo(
                "activite_jusqu_au_depart",
                "Activité jusqu'au départ",
                "booleen",
                groupe="Carrière (relevé de carrière)",
                defaut=_DEFAUTS_RETRAITE["activite_jusqu_au_depart"],
            ),
            ChampInfo(
                "sam",
                "Salaire annuel moyen des 25 meilleures années",
                "nombre",
                groupe="Carrière (relevé de carrière)",
                aide="Plafonné et revalorisé. Vide : la pension de base est donnée par sa borne haute.",
            ),
            ChampInfo(
                "estimer_sam",
                "Sans salaire moyen, l'estimer par le revenu brut actuel",
                "booleen",
                groupe="Carrière (relevé de carrière)",
                aide="Une estimation (carrière plane en euros constants), dite comme telle.",
            ),
            ChampInfo(
                "points_agirc_arrco",
                "Points Agirc-Arrco acquis",
                "nombre",
                groupe="Carrière (relevé de carrière)",
            ),
            ChampInfo(
                "points_rci",
                "Points de retraite complémentaire des indépendants acquis",
                "nombre",
                groupe="Carrière (relevé de carrière)",
            ),
            ChampInfo(
                "points_cnavpl",
                "Points de base des professions libérales acquis",
                "nombre",
                groupe="Carrière (relevé de carrière)",
            ),
            ChampInfo(
                "section_liberale",
                "Section professionnelle (libéral réglementé)",
                "choix",
                ("cipav", "carmf", "carpimko", "cavec"),
                groupe="Carrière (relevé de carrière)",
                aide="Elle chiffre la retraite complémentaire du libéral.",
            ),
            ChampInfo(
                "points_section",
                "Points de complémentaire de la section acquis",
                "nombre",
                groupe="Carrière (relevé de carrière)",
            ),
            ChampInfo(
                "points_section_asv",
                "Points ASV acquis (CARMF, CARPIMKO)",
                "nombre",
                groupe="Carrière (relevé de carrière)",
            ),
            ChampInfo(
                "pension_estimee_releve",
                "Pension annuelle estimée par la caisse (relevé)",
                "nombre",
                groupe="Carrière (relevé de carrière)",
            ),
            # LA CARRIÈRE DÉCLARÉE : sans relevé, la pension se projette régime par régime sur
            # elle(`retraite.projection_carriere`).
            ChampInfo("annee_debut_activite", "Année de début de l'activité actuelle", "entier", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo("mois_debut_activite", "Mois de début (1 à 12)", "entier", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo("revenu_debut_activite", "Revenu brut annuel au début", "nombre", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo("evolution_revenu_pct", "Évolution annuelle du revenu jusqu'au départ (%)", "nombre", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo(
                "traitement_indiciaire_annuel", "Traitement indiciaire brut annuel", "nombre",
                groupe="Carrière déclarée (sans relevé)", si=("statut", "fonctionnaire"),
            ),
            ChampInfo(
                "categorie_fonction_publique", "Catégorie", "choix", ("sedentaire", "active"),
                groupe="Carrière déclarée (sans relevé)", si=("statut", "fonctionnaire"),
            ),
            # LA RAFP : sans primes déclarées, elle n'est pas comptée.
            ChampInfo(
                "primes_annuelles", "Primes et indemnités brutes annuelles", "nombre",
                groupe="Carrière déclarée (sans relevé)", si=("statut", "fonctionnaire"),
                aide="Retraite additionnelle (RAFP) : 10 % des primes, dans la limite de 20 % du traitement.",
            ),
            ChampInfo("mere", "Mère des enfants nés ou élevés", "booleen", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo(
                "statut_anterieur", "Activité antérieure", "choix",
                ("salarie", "independant", "profession_liberale", "fonctionnaire"), groupe="Carrière déclarée (sans relevé)",
            ),
            ChampInfo("annee_debut_anterieure", "Année de début de l'activité antérieure", "entier", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo("annee_fin_anterieure", "Année de fin de l'activité antérieure", "entier", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo("revenu_debut_anterieur", "Revenu brut annuel au début de l'activité antérieure", "nombre", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo("revenu_fin_anterieur", "Revenu brut annuel à la fin de l'activité antérieure", "nombre", groupe="Carrière déclarée (sans relevé)"),
            ChampInfo(
                "section_anterieure", "Caisse de l'activité antérieure", "choix",
                ("cipav", "carmf", "carpimko", "cavec"), groupe="Carrière déclarée (sans relevé)", si=("statut_anterieur", "profession_liberale"),
            ),
            ChampInfo("age_depart_envisage", "Âge de départ envisagé", "entier", groupe="Le départ"),
            ChampInfo(
                "mois_depart_envisage",
                "Mois de départ envisagé (0 à 11)",
                "entier",
                groupe="Le départ",
            ),
            # LES HYPOTHÈSES DE LIQUIDATION. Vides, aucun départ anticipé à ce titre, et
            # l'hypothèse l'écrit.
            ChampInfo(
                "taux_incapacite_pct", "Taux d'incapacité permanente (accident du travail, maladie professionnelle)",
                "nombre", groupe="Le départ",
                aide="20 % et plus : départ à 60 ans au taux plein ; 10 à 19 % : deux ans avant l'âge légal.",
            ),
            ChampInfo(
                "points_c2p", "Points du compte professionnel de prévention (C2P)", "entier",
                groupe="Le départ", aide="10 points font un trimestre, 8 au plus ; les 20 premiers vont à la formation.",
            ),
            ChampInfo(
                "inaptitude_reconnue", "Inaptitude au travail reconnue", "booleen", groupe="Le départ",
                aide="Taux plein dès 62 ans, quelle que soit la durée.",
            ),
            # LA RATH.
            ChampInfo(
                "handicap_50_pct", "Handicap d'au moins 50 %", "booleen", groupe="Le départ",
                aide="Taux plein dès 62 ans ; avec assez de trimestres cotisés en situation de handicap, dès 55 ans.",
            ),
            ChampInfo(
                "trimestres_cotises_handicap", "Trimestres cotisés en situation de handicap", "entier",
                groupe="Le départ", aide="À ce jour, tous régimes ; avant 2016, en tant que travailleur handicapé reconnu.",
            ),
            # LA DÉRIVE DES RÉGIMES.
            ChampInfo(
                "derive_regimes_pct", "Dérive des régimes (% par an)", "nombre", groupe="Le départ",
                aide="Perte de rendement des régimes chaque année d'ici le départ ; vide, aucune.",
            ),
            ChampInfo(
                "revenu_brut_annuel",
                "Revenu d'activité brut annuel",
                "nombre",
                groupe="Revenus et fiscalité",
                aide="Il projette les points de complémentaire jusqu'au départ.",
            ),
            ChampInfo(
                "revenu_net_annuel",
                "Revenu d'activité net annuel, avant impôt",
                "nombre",
                groupe="Revenus et fiscalité",
                aide="La base du taux de remplacement et de l'écart à combler.",
            ),
            ChampInfo(
                "revenu_fiscal_reference",
                "Revenu fiscal de référence",
                "nombre",
                groupe="Revenus et fiscalité",
                aide="Il fixe le taux de CSG de la pension. Vide : le taux normal, le net est un minimum.",
            ),
            ChampInfo("nombre_parts", "Nombre de parts", "nombre", groupe="Revenus et fiscalité"),
            ChampInfo(
                "domicile",
                "Domicile fiscal",
                "choix",
                ("metropole", "guadeloupe_martinique_reunion", "guyane_mayotte"),
                groupe="Revenus et fiscalité",
            ),
            ChampInfo(
                "ressources_conjoint",
                "Ressources annuelles du conjoint (réversion)",
                "nombre",
                groupe="Conjoint et épargne",
            ),
            ChampInfo(
                "age_horizon",
                "Âge jusqu'auquel combler l'écart",
                "entier",
                groupe="Conjoint et épargne",
                defaut=_DEFAUTS_RETRAITE["age_horizon"],
            ),
            ChampInfo(
                "rendement_pct",
                "Rendement de l'épargne (hypothèse)",
                "nombre",
                groupe="Conjoint et épargne",
                defaut=_DEFAUTS_RETRAITE["rendement_pct"],
            ),
        ),
    ),
    # LE RACHAT DE TRIMESTRES : le coût au barème Cnav du millésime, le gain de pension, la
    # récupération et l'économie d'impôt.
    CalculateurInfo(
        cle="rachat_trimestres",
        nom="Rachat de trimestres",
        description=(
            "Le coût d'un rachat d'années d'études ou d'années incomplètes au barème officiel, "
            "le gain de pension par an, la durée de récupération et l'économie d'impôt."
        ),
        exemple="Racheter des trimestres : 8 pour mon client cadre né en 1980, combien et pour quel gain ?",
        champs=(
            ChampInfo("annee_naissance", "Année de naissance", "entier", groupe="Le client"),
            ChampInfo("mois_naissance", "Mois de naissance (1 à 12)", "entier", groupe="Le client"),
            ChampInfo("statut", "Régime d'activité", "choix", ("salarie", "independant"), groupe="Le client"),
            ChampInfo("enfants_eleves", "Enfants nés ou élevés", "entier", groupe="Le client"),
            ChampInfo("mere", "Mère des enfants nés ou élevés", "booleen", groupe="Le client"),
            ChampInfo("trimestres_rachetes", "Trimestres à racheter (12 au plus)", "entier", groupe="Le rachat"),
            ChampInfo("option_rachat", "Option", "choix", ("taux_seul", "taux_duree"), groupe="Le rachat"),
            ChampInfo(
                "revenu_moyen", "Moyenne des revenus bruts des trois dernières années", "nombre",
                groupe="Le rachat", aide="Elle fixe la tranche du barème.",
            ),
            ChampInfo("age_depart_envisage", "Âge de départ envisagé", "entier", groupe="Le rachat"),
            ChampInfo("annee_debut_activite", "Année de début de l'activité", "entier", groupe="Carrière déclarée"),
            ChampInfo("mois_debut_activite", "Mois de début (1 à 12)", "entier", groupe="Carrière déclarée"),
            ChampInfo("revenu_debut_activite", "Revenu brut annuel au début", "nombre", groupe="Carrière déclarée"),
            ChampInfo("revenu_brut_annuel", "Revenu d'activité brut annuel", "nombre", groupe="Carrière déclarée"),
            ChampInfo("revenu_net_annuel", "Revenu d'activité net annuel, avant impôt", "nombre", groupe="Carrière déclarée"),
            ChampInfo("evolution_revenu_pct", "Évolution annuelle du revenu jusqu'au départ (%)", "nombre", groupe="Carrière déclarée"),
            ChampInfo("revenu_imposable", "Revenu net imposable du foyer", "nombre", groupe="Le foyer"),
            *(
                ChampInfo(c.cle, c.libelle, c.genre, c.choix, groupe="Le foyer")
                for c in _CHAMPS_FOYER
            ),
            ChampInfo("revenu_fiscal_reference", "Revenu fiscal de référence", "nombre", groupe="Le foyer"),
        ),
    ),
    CalculateurInfo(
        cle="per_deduction",
        nom="PER : plafond et économie d'impôt",
        description=(
            "Le plafond de déduction d'un versement PER et l'économie d'impôt "
            "qu'il produit, au barème du foyer."
        ),
        exemple=(
            "Mon client gagne 80 000 €, TMI 41 %, il veut verser 10 000 € "
            "sur son PER : combien d'impôt en moins ?"
        ),
        champs=(
            ChampInfo("versement", "Versement PER envisagé", "nombre"),
            # L'ASSIETTE DU SALARIÉ : ses salaires DÉCLARÉS (ceux de l'avis), dont le calcul
            # retire la déduction forfaitaire de 10 %.
            ChampInfo(
                "revenus_professionnels",
                "Salaires déclarés de l'année précédente, ou bénéfice",
                "nombre",
                aide="Salarié : salaires déclarés de l'année précédente, avant la déduction de "
                "10 %. Non salarié : bénéfice de l'année du versement.",
            ),
            ChampInfo("revenu_imposable", "Revenu net imposable du foyer", "nombre"),
            *_CHAMPS_FOYER,
            ChampInfo(
                "annee_revenus",
                "Année du versement",
                "entier",
                aide="L'année où le versement est fait : elle fixe le plafond de déduction.",
            ),
            ChampInfo(
                "plafonds_reportes",
                "Plafonds non utilisés reportés",
                "nombre",
                aide="Ceux des trois années précédentes ; cinq ans à partir du plafond de "
                "2026 (loi de finances pour 2026).",
            ),
            ChampInfo("statut", "Statut", "choix", ("salarie", "tns")),
            # LE DISPONIBLE FISCAL : le plafond de l'avis fait foi, les cotisations déjà prises
            # viennent en moins, le plafond du conjoint s'ajoute pour un couple (mutualisation).
            ChampInfo(
                "plafond_avis",
                "Plafond épargne retraite disponible (avis d'imposition)",
                "nombre",
                groupe="Disponible fiscal",
                aide="Reports des années non utilisées compris : saisi, il remplace le calcul "
                "par les revenus et les plafonds reportés.",
            ),
            ChampInfo(
                "cotisations_deja_deduites",
                "Cotisations déjà prises sur le plafond cette année",
                "nombre",
                groupe="Disponible fiscal",
                aide="Article 83, PER d'entreprise obligatoire, abondement de l'employeur, "
                "Madelin, autres versements PER.",
            ),
            ChampInfo(
                "plafond_conjoint",
                "Plafond non utilisé du conjoint (mutualisation)",
                "nombre",
                groupe="Disponible fiscal",
                aide="Couple soumis à imposition commune seulement, sur option de la "
                "déclaration.",
            ),
            ChampInfo(
                "age_souscripteur",
                "Âge du souscripteur au versement",
                "entier",
                groupe="Disponible fiscal",
                aide="Depuis 2026, un versement à 70 ans ou plus ne se déduit plus.",
            ),
            ChampInfo(
                "age_conjoint",
                "Âge du conjoint",
                "entier",
                groupe="Disponible fiscal",
                aide="Depuis 2026, la mutualisation est sans objet quand l'un des deux a 70 ans.",
            ),
        ),
    ),
    CalculateurInfo(
        cle="per_sortie",
        # La sortie du PER : économie d'impôt, encours à la retraite, sortie en capital, en
        # capital fractionné ou en rente.
        nom="PER : sortie en capital, en rente ou mixte",
        description=(
            "Le PER à la sortie : capital en une ou plusieurs fois, rente viagère ou mixte, "
            "l'impôt du foyer refait ; les déblocages anticipés et le régime au décès."
        ),
        exemple=(
            "Mon client a un PER de 200 000 € dont 150 000 € de versements déduits, il "
            "liquide à 64 ans : sortie en capital ou en rente ?"
        ),
        champs=(
            ChampInfo("valeur_per", "Valeur du PER aujourd'hui", "nombre", groupe="Le PER"),
            ChampInfo("versements_deduits", "Versements déduits (cumul)", "nombre", groupe="Le PER"),
            ChampInfo("versements_non_deduits", "Versements non déduits (cumul)", "nombre", groupe="Le PER"),
            ChampInfo(
                "enveloppe",
                "Nature du PER",
                "choix",
                ("assurance", "compte_titres"),
                groupe="Le PER",
            ),
            ChampInfo(
                "versement_annuel",
                "Versement annuel jusqu'à la sortie",
                "nombre",
                groupe="Jusqu'à la sortie",
            ),
            ChampInfo(
                "versements_futurs_non_deduits",
                "Versements à venir non déduits",
                "booleen",
                groupe="Jusqu'à la sortie",
            ),
            ChampInfo("duree_ans", "Années jusqu'à la sortie", "entier", groupe="Jusqu'à la sortie"),
            ChampInfo("rendement_pct", "Rendement annuel (hypothèse)", "nombre", groupe="Jusqu'à la sortie"),
            ChampInfo("frais_gestion_pct", "Frais de gestion annuels", "nombre", groupe="Jusqu'à la sortie"),
            ChampInfo(
                "cas",
                "Motif de la sortie",
                "choix",
                ("retraite", "residence_principale", "accident_de_la_vie"),
                groupe="La sortie",
            ),
            ChampInfo(
                "fractionnement_ans",
                "Capital pris en plusieurs années",
                "entier",
                groupe="La sortie",
                aide="Vide : en une fois. Fractionné, la part versements s'étale sur le barème.",
            ),
            ChampInfo(
                "taux_conversion_pct",
                "Taux de conversion de l'assureur",
                "nombre",
                groupe="La sortie",
                aide="Rente annuelle pour 100 € de capital, lue sur la proposition de "
                "l'assureur.",
            ),
            ChampInfo("age_liquidation", "Âge à la liquidation", "entier", groupe="La sortie"),
            ChampInfo(
                "part_capital_mixte_pct",
                "Mixte : part prise en capital",
                "nombre",
                groupe="La sortie",
            ),
            ChampInfo("age_au_deces", "Âge au décès (régime de transmission)", "entier", groupe="La sortie"),
            ChampInfo(
                "revenu_imposable",
                "Revenu net imposable du foyer l'année de la sortie, hors PER",
                "nombre",
                groupe="Foyer à la sortie",
            ),
            *(replace(ch, groupe="Foyer à la sortie") for ch in _CHAMPS_FOYER),
            ChampInfo("annee_revenus", "Année des revenus (barème)", "entier", groupe="Foyer à la sortie"),
        ),
    ),
    CalculateurInfo(
        cle="rachat_assurance_vie",
        nom="Fiscalité d'un rachat d'assurance-vie",
        description=(
            "La part de produits dans un rachat, l'abattement après huit ans et "
            "l'imposition selon la date des primes."
        ),
        exemple=(
            "Contrat de 180 000 € dont 140 000 € versés il y a plus de huit "
            "ans, rachat de 30 000 € : quelle fiscalité ?"
        ),
        champs=(
            ChampInfo("valeur_contrat", "Valeur de rachat du contrat", "nombre"),
            ChampInfo("primes_versees", "Total des primes versées", "nombre"),
            ChampInfo("montant_rachat", "Montant du rachat", "nombre"),
            # Le seuil de 150 000 EUR de l'art. 200 A s'apprécie sur TOUS les
            # contrats de l'assuré, pas sur le seul contrat racheté.
            ChampInfo("primes_tous_contrats", "Primes de tous les contrats (si plusieurs)", "nombre"),
            ChampInfo(
                "duree_contrat",
                "Ancienneté du contrat",
                "choix",
                ("moins_de_4_ans", "entre_4_et_8_ans", "plus_de_8_ans"),
            ),
            # Vide : la date des primes est inconnue, et l'hypothèse le dit.
            ChampInfo(
                "primes_apres_septembre_2017",
                "Primes versées après le 27/09/2017",
                "choix",
                ("oui", "non"),
                aide="Vide : primes supposées versées depuis le 27/09/2017, hypothèse rappelée dans le résultat.",
            ),
            ChampInfo("couple", "Imposition commune (couple)", "booleen"),
            ChampInfo("annee_rachat", "Année du rachat", "entier"),
            # LE RACHAT COMPLET : le contrat mixte en une passe, le rachat total ou optimisé,
            # les prélèvements sociaux déjà payés, le barème.
            ChampInfo(
                "mode",
                "Rachat",
                "choix",
                ("montant", "total", "optimise_abattement"),
                groupe="Précisions",
                aide="« Sous l'abattement » : le plus gros rachat sans impôt sur le revenu cette "
                "année.",
            ),
            ChampInfo(
                "primes_avant_2017",
                "Dont primes versées avant le 27/09/2017",
                "nombre",
                groupe="Précisions",
                aide="Un contrat mixte se calcule en une passe ; la case des primes d'après "
                "2017 ne sert plus.",
            ),
            ChampInfo(
                "produits_avant_2017_contrat",
                "Produits attachés aux primes d'avant le 27/09/2017 (relevé de l'assureur)",
                "nombre",
                groupe="Précisions",
                aide="Vide : les produits se répartissent au prorata des primes.",
            ),
            ChampInfo(
                "primes_avant_2017_tous_contrats",
                "Primes d'avant le 27/09/2017, tous contrats",
                "nombre",
                groupe="Précisions",
            ),
            ChampInfo(
                "produits_deja_soumis_ps",
                "Intérêts du fonds en euros déjà soumis aux prélèvements sociaux",
                "nombre",
                groupe="Précisions",
            ),
            ChampInfo(
                "abattement_deja_utilise",
                "Abattement déjà utilisé cette année (autres rachats)",
                "nombre",
                groupe="Précisions",
            ),
            ChampInfo(
                "revenu_imposable",
                "Revenu net imposable du foyer, hors ce rachat",
                "nombre",
                groupe="Option pour le barème",
            ),
            *(replace(ch, groupe="Option pour le barème") for ch in _CHAMPS_FOYER),
            ChampInfo("annee_revenus", "Année des revenus", "entier", groupe="Option pour le barème"),
        ),
    ),
    CalculateurInfo(
        cle="flat_tax_vs_bareme",
        nom="Prélèvement forfaitaire unique ou barème",
        description=(
            "Le prélèvement forfaitaire unique comparé à l'option barème sur des "
            "dividendes ou une plus-value de cession."
        ),
        exemple=(
            "Mon client touche 20 000 € de dividendes, revenu du foyer "
            "60 000 € pour 2 parts : PFU ou barème ?"
        ),
        champs=(
            ChampInfo("montant", "Revenu mobilier concerné", "nombre"),
            ChampInfo(
                "nature",
                "Nature du revenu",
                "choix",
                ("dividendes", "plus_value", "interets"),
            ),
            ChampInfo("revenu_imposable", "Revenu net imposable du foyer (hors ce revenu)", "nombre"),
            *_CHAMPS_FOYER,
            ChampInfo("annee_revenus", "Année des revenus", "entier"),
        ),
    ),
    CalculateurInfo(
        cle="cession_titres",
        nom="Cession de parts sociales ou de titres",
        description=(
            "La plus-value de cession chiffrée en entier : abattements, "
            "prélèvements sociaux, CEHR et CDHR, prélèvement forfaitaire "
            "comparé à l'option barème."
        ),
        exemple=(
            "Mon client vend ses parts sociales 3 500 000 €, titres détenus "
            "depuis 10 ans, acquis avant 2018 : barème ou prélèvement forfaitaire unique ?"
        ),
        champs=(
            ChampInfo("prix_cession", "Prix de cession", "nombre"),
            ChampInfo("prix_acquisition", "Prix ou valeur d'acquisition", "nombre"),
            ChampInfo("frais_cession", "Frais de cession (conseil, audit)", "nombre"),
            ChampInfo("moins_values_imputables", "Moins-values imputables (10 ans)", "nombre"),
            # Le verrou de l'abattement de durée est une DATE, pas une durée :
            # des titres acquis en 2019 et détenus douze ans n'y ont pas droit.
            ChampInfo(
                "titres_acquis_avant_2018",
                "Titres acquis avant le 01/01/2018",
                "booleen",
            ),
            ChampInfo("duree_detention_ans", "Durée de détention (années révolues)", "entier"),
            ChampInfo(
                "abattement_renforce",
                "Abattement renforcé PME nouvelle (150-0 D, 1 quater)",
                "booleen",
            ),
            ChampInfo(
                "dirigeant_retraite",
                "Dirigeant de PME partant à la retraite (150-0 D ter)",
                "booleen",
            ),
            ChampInfo(
                "abattement_fixe_majore",
                "Cession à un jeune agriculteur aidé (600 000 €)",
                "booleen",
            ),
            # L'abattement fixe se compte par SOCIÉTÉ, cessions échelonnées comprises : le
            # reliquat se déclare.
            ChampInfo(
                "abattement_fixe_deja_consomme",
                "Abattement fixe déjà consommé sur cette société",
                "nombre",
            ),
            ChampInfo("revenu_imposable", "Revenu net imposable du foyer (hors plus-value)", "nombre"),
            *_CHAMPS_FOYER,
            ChampInfo("annee_cession", "Année de la cession", "entier"),
            # La qualification de revenu exceptionnel relève du droit : elle se déclare.
            ChampInfo(
                "plus_value_exceptionnelle",
                "Plus-value qualifiée de revenu exceptionnel (CDHR)",
                "booleen",
            ),
            ChampInfo(
                "nature_titres",
                "Nature des titres cédés",
                "choix",
                ("parts_sociales", "actions", "preponderance_immobiliere"),
            ),
            ChampInfo("parts_cedees", "Nombre de parts cédées", "entier"),
            ChampInfo("parts_totales", "Nombre total de parts de la société", "entier"),
        ),
    ),
    CalculateurInfo(
        cle="plus_value_immobiliere",
        nom="Plus-value immobilière",
        description=(
            "La plus-value imposable après abattements de durée, l'impôt, les "
            "prélèvements sociaux et la surtaxe éventuelle."
        ),
        exemple=(
            "Bien acheté 200 000 € en 2012, revendu 320 000 € cette année, "
            "résidence secondaire : quelle imposition ?"
        ),
        champs=(
            ChampInfo("prix_achat", "Prix d'acquisition", "nombre"),
            ChampInfo("prix_vente", "Prix de cession", "nombre"),
            ChampInfo("duree_detention_ans", "Durée de détention (années révolues)", "entier"),
            ChampInfo("annee_cession", "Année de la cession", "entier"),
            ChampInfo(
                "forfait_frais_acquisition",
                "Forfait frais d'acquisition (7,5 %)",
                "booleen",
                defaut=_DEFAUTS_PV_IMMO["forfait_frais_acquisition"],
            ),
            ChampInfo(
                "forfait_travaux",
                "Forfait travaux (15 %, après 5 ans)",
                "booleen",
                defaut_au_dela=("duree_detention_ans", _pv_immo._ANNEES_MIN_FORFAIT_TRAVAUX),
            ),
            # La surtaxe s'apprécie par cédant.
            ChampInfo("nombre_cedants", "Nombre de cédants", "entier", defaut=_DEFAUTS_PV_IMMO["nombre_cedants"]),
            ChampInfo(
                "frais_acquisition_reels",
                "Frais d'acquisition réels (le plus favorable est retenu)",
                "nombre",
            ),
            ChampInfo(
                "travaux_reels",
                "Travaux réels non déduits des revenus (le plus favorable est retenu)",
                "nombre",
            ),
            ChampInfo(
                "amortissements_deduits",
                "Location meublée : amortissements déduits à réintégrer",
                "nombre",
                aide="Cessions depuis le 15/02/2025, hors résidences étudiantes, seniors et médico-sociales.",
            ),
            ChampInfo(
                "exoneration",
                "Exonération qualifiée",
                "choix",
                ("aucune", *_pv_immo.EXONERATIONS),
            ),
        ),
    ),
    CalculateurInfo(
        cle="frais_notaire",
        nom="Frais d'acquisition immobilière",
        description=(
            "Les émoluments du notaire, les formalités, les droits de mutation du "
            "département et la contribution de sécurité immobilière, dans le neuf, "
            "l'ancien et pour un terrain."
        ),
        exemple="Achat d'un appartement ancien à 350 000 € : quels frais de notaire ?",
        champs=(
            ChampInfo("prix", "Prix d'acquisition", "nombre"),
            ChampInfo("type_bien", "Type de bien", "choix", ("ancien", "neuf", "terrain")),
            ChampInfo(
                "departement",
                "Département du bien",
                "entier",
                aide="Son numéro (972 pour la Martinique) : taux des droits, majoration et TVA d'outre-mer.",
            ),
            ChampInfo(
                "premiere_propriete",
                "Première propriété, résidence principale",
                "booleen",
                aide="Pas propriétaire de sa résidence principale depuis deux ans : le droit reste au taux de base.",
            ),
            ChampInfo("taux_dmto_pct", "Taux départemental des droits (si connu)", "nombre"),
            ChampInfo(
                "avec_formalites",
                "Inclure formalités et débours (estimation)",
                "booleen",
                defaut=True,
            ),
            ChampInfo("formalites_et_debours", "Formalités et débours réels (si connus)", "nombre"),
        ),
    ),
    CalculateurInfo(
        cle="credit",
        nom="Crédit : mensualité et capacité",
        description=(
            "La mensualité d'un montant emprunté ou la capacité d'emprunt d'une "
            "mensualité, assurance comprise, avec le coût total du crédit."
        ),
        exemple=(
            "Emprunt de 300 000 € sur 25 ans à 3,4 % avec 0,3 % d'assurance : "
            "quelle mensualité ?"
        ),
        champs=(
            ChampInfo("mode", "Sens du calcul", "choix", ("mensualite", "capacite")),
            ChampInfo("capital", "Montant emprunté", "nombre"),
            ChampInfo("mensualite", "Mensualité cible (mode capacité)", "nombre"),
            ChampInfo("taux_annuel_pct", "Taux du prêt (%)", "nombre"),
            ChampInfo("duree_ans", "Durée (années)", "entier"),
            ChampInfo("taux_assurance_pct", "Taux d'assurance (capital initial)", "nombre"),
            ChampInfo("revenus_mensuels", "Revenus mensuels du foyer", "nombre"),
        ),
    ),
    CalculateurInfo(
        cle="tableau_amortissement",
        nom="Prêt : tableau de remboursement",
        description=(
            "L'échéancier complet d'un prêt, son TAEG, l'effet d'un "
            "remboursement anticipé et la mensualité à d'autres taux."
        ),
        exemple=(
            "Tableau d'amortissement d'un prêt de 150 000 € sur 5 ans à "
            "1,5 % : quel échéancier ?"
        ),
        champs=(
            ChampInfo("capital", "Montant emprunté", "nombre"),
            ChampInfo("taux_annuel_pct", "Taux du prêt (%)", "nombre"),
            ChampInfo("duree_ans", "Durée d'amortissement (années)", "entier"),
            ChampInfo("taux_assurance_pct", "Taux d'assurance", "nombre"),
            ChampInfo(
                "mode_assurance",
                "Assiette de l'assurance",
                "choix",
                ("capital_initial", "capital_restant"),
            ),
            ChampInfo("type_pret", "Forme du prêt", "choix", ("amortissable", "in_fine")),
            ChampInfo("differe_mois", "Différé (mois)", "entier"),
            ChampInfo("type_differe", "Nature du différé", "choix", ("partiel", "total")),
            ChampInfo("frais_dossier", "Frais de dossier", "nombre"),
            ChampInfo("frais_garantie", "Frais de garantie (caution, hypothèque)", "nombre"),
            ChampInfo("revenus_mensuels", "Revenus mensuels du foyer", "nombre"),
            ChampInfo("mois_anticipe", "Remboursement anticipé : mois du prêt", "entier"),
            ChampInfo("montant_anticipe", "Remboursement anticipé : montant", "nombre"),
            ChampInfo(
                "mode_anticipe",
                "Après le remboursement anticipé",
                "choix",
                ("raccourcir_duree", "baisser_echeance"),
            ),
        ),
    ),
    CalculateurInfo(
        cle="pret_relais",
        nom="Prêt relais : acheter avant de vendre",
        description=(
            "Le relais avancé sur le bien à vendre, le prêt en cours qu'il solde, le "
            "prêt complémentaire qui boucle l'achat, leur coût et le taux d'effort."
        ),
        exemple=(
            "Prêt relais : bien à vendre estimé 300 000 €, il reste 80 000 € à rembourser, "
            "achat à 450 000 € : combien d'avance et quel prêt complémentaire ?"
        ),
        champs=(
            ChampInfo("valeur_bien_vendu", "Valeur estimée du bien à vendre", "nombre", groupe="Le bien vendu"),
            ChampInfo("capital_restant_du", "Capital restant dû sur ce bien", "nombre", groupe="Le bien vendu"),
            ChampInfo("quotite_pct", "Quotité du relais (%, 70 par défaut)", "nombre", groupe="Le relais"),
            ChampInfo("taux_relais_pct", "Taux du relais (%)", "nombre", groupe="Le relais"),
            ChampInfo("duree_relais_mois", "Durée du relais (mois, 12 par défaut)", "entier", groupe="Le relais"),
            ChampInfo("mode_relais", "Intérêts du relais", "choix", ("interets_payes", "franchise_totale"), groupe="Le relais"),
            ChampInfo("prix_achat", "Prix du bien acheté", "nombre", groupe="L'achat"),
            ChampInfo("type_bien", "Type de bien acheté", "choix", ("ancien", "neuf"), groupe="L'achat"),
            ChampInfo("departement", "Département du bien acheté", "entier", groupe="L'achat"),
            ChampInfo("frais_acquisition", "Frais d'acquisition (calculés si vide)", "nombre", groupe="L'achat"),
            ChampInfo("apport", "Apport", "nombre", groupe="L'achat"),
            ChampInfo("taux_complementaire_pct", "Taux du prêt complémentaire (%)", "nombre", groupe="L'achat"),
            ChampInfo("duree_complementaire_ans", "Durée du prêt complémentaire (années)", "entier", groupe="L'achat"),
            ChampInfo("taux_assurance_pct", "Taux de l'assurance (%)", "nombre", groupe="L'achat"),
            ChampInfo("revenus_mensuels", "Revenus mensuels du foyer", "nombre", groupe="Le foyer"),
            ChampInfo("charges_credit_existantes", "Autres mensualités en cours (par mois)", "nombre", groupe="Le foyer"),
        ),
    ),
    CalculateurInfo(
        cle="lissage_prets",
        nom="Lissage de plusieurs prêts",
        description=(
            "Un prêt principal modulé pour que la mensualité totale reste constante avec un "
            "prêt à taux zéro ou un prêt aidé, comparé au financement sans lissage."
        ),
        exemple=(
            "Lissage : prêt principal de 200 000 € sur 25 ans à 3,5 % avec un prêt à taux "
            "zéro de 50 000 € différé de 5 ans : quelle mensualité lissée ?"
        ),
        champs=(
            ChampInfo("capital", "Prêt principal : montant", "nombre", groupe="Prêt principal"),
            ChampInfo("taux_annuel_pct", "Prêt principal : taux (%)", "nombre", groupe="Prêt principal"),
            ChampInfo("duree_ans", "Prêt principal : durée (années)", "entier", groupe="Prêt principal"),
            ChampInfo("pret_2_capital", "Second prêt : montant", "nombre", groupe="Second prêt"),
            ChampInfo("pret_2_taux_pct", "Second prêt : taux (%)", "nombre", groupe="Second prêt"),
            ChampInfo("pret_2_duree_ans", "Second prêt : durée d'amortissement (années)", "entier", groupe="Second prêt"),
            ChampInfo("pret_2_differe_mois", "Second prêt : différé (mois)", "entier", groupe="Second prêt"),
            ChampInfo("pret_2_type_differe", "Second prêt : nature du différé", "choix", ("total", "partiel"), groupe="Second prêt"),
            ChampInfo("pret_3_capital", "Troisième prêt : montant", "nombre", groupe="Troisième prêt"),
            ChampInfo("pret_3_taux_pct", "Troisième prêt : taux (%)", "nombre", groupe="Troisième prêt"),
            ChampInfo("pret_3_duree_ans", "Troisième prêt : durée d'amortissement (années)", "entier", groupe="Troisième prêt"),
            ChampInfo("pret_3_differe_mois", "Troisième prêt : différé (mois)", "entier", groupe="Troisième prêt"),
            ChampInfo("pret_3_type_differe", "Troisième prêt : nature du différé", "choix", ("total", "partiel"), groupe="Troisième prêt"),
            ChampInfo("revenus_mensuels", "Revenus mensuels du foyer", "nombre", groupe="Le foyer"),
        ),
    ),
    CalculateurInfo(
        cle="rente_retraite",
        nom="Rente retraite : ce qu'un capital peut servir",
        description=(
            "La rente mensuelle qu'un capital sert jusqu'à un âge cible, ou le "
            "revenu qu'il sert sans être entamé."
        ),
        exemple=(
            "Mon client part à 65 ans avec 500 000 € placés à 3 % : quelle "
            "rente jusqu'à 88 ans ?"
        ),
        champs=(
            ChampInfo("capital", "Capital disponible au départ", "nombre"),
            ChampInfo("age_depart", "Âge au début du service", "entier"),
            ChampInfo("age_cible", "Âge cible (épuisement du capital)", "entier"),
            ChampInfo("taux_rendement_pct", "Rendement du capital (hypothèse)", "nombre"),
            ChampInfo("indexation_pct", "Indexation annuelle de la rente", "nombre"),
            ChampInfo(
                "mode",
                "Ce que la rente consomme",
                "choix",
                ("epuisement", "revenu_seul"),
            ),
            # Le volet FISCAL est tout ou rien : une rente ne se taxe pas
            # d'après son montant mais d'après l'ORIGINE du capital qui la
            # sert. Sans ces trois champs, le résultat reste brut et le dit.
            ChampInfo(
                "origine_capital",
                "Origine du capital (pour le net)",
                "choix",
                (
                    "capital_prive",
                    "per_versements_non_deduits",
                    "per_versements_deduits",
                ),
            ),
            ChampInfo(
                "tmi_pct",
                "Tranche marginale du foyer",
                "choix",
                ("0", "11", "30", "41", "45"),
            ),
            _CHAMP_REFACTION,
            ChampInfo("annee_versement", "Année des versements de rente", "entier"),
        ),
    ),
    CalculateurInfo(
        cle="rente_viagere",
        # Une rente DONNÉE (contrat, proposition de l'assureur) ou un capital et le taux de
        # conversion de l'assureur, saisis ; sa fiscalité par l'âge à l'entrée en jouissance
        # (art. 158, 6 du CGI) et l'impôt du foyer refait avec et sans elle.
        nom="Rente viagère : fiscalité de la rente",
        description=(
            "La part imposable d'une rente viagère à titre onéreux selon l'âge au premier "
            "versement, l'impôt du foyer refait avec et sans elle, les prélèvements "
            "sociaux et la rente nette."
        ),
        exemple=(
            "Mon client touchera une rente viagère de 12 000 € par an à partir de 67 ans, "
            "marié, 40 000 € de revenu imposable : quelle rente nette ?"
        ),
        champs=(
            # LE SENS INVERSE : la rente visée, et le capital qu'il faut pour la servir au taux
            # de conversion de l'assureur (`capital_par_conversion`).
            ChampInfo(
                "sens",
                "Sens du calcul",
                "choix",
                ("rente_du_capital", "capital_necessaire"),
            ),
            ChampInfo(
                "rente_visee",
                "Rente annuelle brute visée",
                "nombre",
                si=("sens", "capital_necessaire"),
                aide="Avec le taux de conversion de l'assureur, le calcul rend le capital "
                "nécessaire, puis la fiscalité de cette rente.",
            ),
            ChampInfo(
                "rente_annuelle",
                "Rente annuelle brute",
                "nombre",
                aide="Celle du contrat ou de la proposition de l'assureur, réversible si "
                "une réversion est prévue. Vide : elle se calcule du capital et du taux de "
                "conversion.",
                sauf=("sens", "capital_necessaire"),
            ),
            ChampInfo("capital", "Capital converti en rente", "nombre", sauf=("sens", "capital_necessaire")),
            ChampInfo(
                "taux_conversion_pct",
                "Taux de conversion de l'assureur",
                "nombre",
                aide="Rente annuelle pour 100 € de capital, lue sur la proposition de "
                "l'assureur (le taux avec réversion, si elle est prévue).",
            ),
            ChampInfo(
                "age_entree_jouissance",
                "Âge au premier versement de la rente",
                "entier",
                aide="Il fixe la part imposable pour toute la durée de la rente.",
            ),
            ChampInfo(
                "revenu_imposable",
                "Revenu net imposable du foyer, hors cette rente",
                "nombre",
            ),
            *_CHAMPS_FOYER,
            ChampInfo("annee_revenus", "Année des revenus", "entier"),
            # LA RENTE RÉVERSIBLE. Le montant reste une donnée de l'assureur (aucune table de
            # mortalité) ; l'âge qui fixe la part imposable suit le BOFiP (BOI-RSA-PENS-30-20, §
            # 70), les droits au décès le CGI.
            ChampInfo(
                "taux_reversion_pct",
                "Taux de réversion (%)",
                "nombre",
                groupe="Réversion",
                # Le bloc réversion est sans objet pour un célibataire.
                sauf=("situation", "celibataire"),
                aide="Part de la rente servie au bénéficiaire après le décès (souvent 60 "
                "ou 100 %). Vide : rente sur une seule tête.",
            ),
            ChampInfo(
                "lien_reversataire",
                "Bénéficiaire de la réversion",
                "choix",
                ("conjoint", "partenaire_pacs", "ligne_directe", "autre"),
                groupe="Réversion",
                sauf=("situation", "celibataire"),
            ),
            ChampInfo(
                "age_conjoint_entree_jouissance",
                "Âge du conjoint au premier versement de la rente",
                "entier",
                groupe="Réversion",
                # Un foyer d'une personne n'a pas de conjoint.
                sauf=("situation", "celibataire"),
                aide="Entre époux, l'âge de l'aîné fixe la part imposable, pendant toute "
                "la durée de la rente.",
            ),
            ChampInfo(
                "age_reversataire_reversion",
                "Âge du bénéficiaire au premier versement de la réversion",
                "entier",
                groupe="Réversion",
                sauf=("situation", "celibataire"),
                aide="Une hypothèse : son âge au décès du titulaire de la rente.",
            ),
            ChampInfo(
                "rente_sans_reversion",
                "Rente sans réversion, même proposition (par an)",
                "nombre",
                groupe="Réversion",
                sauf=("situation", "celibataire"),
                aide="Lue sur la proposition de l'assureur : l'écart avec la rente "
                "réversible est le coût de la réversion.",
            ),
            ChampInfo(
                "revenu_imposable_reversataire",
                "Revenu net imposable du bénéficiaire, hors rente",
                "nombre",
                groupe="Réversion",
                sauf=("situation", "celibataire"),
                aide="Il est imposé seul, sur une part.",
            ),
        ),
    ),
    CalculateurInfo(
        cle="epargne",
        nom="Projection d'épargne",
        description=(
            "Le capital atteint par un versement régulier à un taux d'hypothèse "
            "affiché, année par année."
        ),
        exemple=(
            "500 € par mois pendant 15 ans à 4 % : quel capital au terme ?"
        ),
        champs=(
            # L'INCONNUE : quatre grandeurs saisies, la cinquième calculée contre le capital à
            # atteindre ; le champ de la grandeur cherchée se cache.
            ChampInfo(
                "inconnue",
                "Ce que le calcul cherche",
                "choix",
                ("capital_final", "versement", "capital_initial", "taux", "duree"),
                defaut="capital_final",
            ),
            ChampInfo(
                "capital_initial", "Capital de départ", "nombre",
                sauf=("inconnue", "capital_initial"),
            ),
            ChampInfo(
                "versement_mensuel",
                "Versement mensuel",
                "nombre",
                aide="Vide avec un objectif : le versement nécessaire se calcule.",
                sauf=("inconnue", "versement"),
            ),
            ChampInfo("taux_annuel_pct", "Taux annuel (hypothèse)", "nombre", sauf=("inconnue", "taux")),
            ChampInfo("duree_ans", "Durée (années)", "entier", sauf=("inconnue", "duree")),
            # LES OPTIONS DU CALCUL « ÉPARGNE » : l'objectif, les frais du contrat et
            # l'inflation, tous facultatifs.
            ChampInfo(
                "objectif_capital",
                "Capital à atteindre au terme",
                "nombre",
                groupe="Objectif",
                aide="Indispensable quand le calcul cherche le versement, le capital de départ, "
                "le rendement ou la durée ; sinon, un repère.",
            ),
            ChampInfo("frais_entree_pct", "Frais sur versements", "nombre", groupe="Frais et inflation"),
            ChampInfo("frais_gestion_pct", "Frais de gestion annuels", "nombre", groupe="Frais et inflation"),
            ChampInfo(
                "inflation_pct",
                "Inflation annuelle (hypothèse)",
                "nombre",
                groupe="Frais et inflation",
                aide="Le capital se dit aussi en euros d'aujourd'hui.",
            ),
        ),
    ),
    CalculateurInfo(
        cle="comparaison_enveloppes",
        nom="Livret, PEA, compte-titres, assurance-vie ou PER",
        description=(
            "Le même effort d'épargne dans chaque enveloppe : capital au terme, fiscalité "
            "de sortie, net, et l'économie d'impôt du PER à l'entrée."
        ),
        exemple=(
            "Mon client épargne 300 € par mois pendant 15 ans : livret, PEA, "
            "compte-titres, assurance-vie ou PER, que lui reste-t-il net ?"
        ),
        champs=(
            ChampInfo("capital_initial", "Capital de départ", "nombre"),
            ChampInfo("versement_mensuel", "Versement mensuel", "nombre"),
            ChampInfo("duree_ans", "Durée (années)", "entier"),
            ChampInfo(
                "rendement_pct",
                "Rendement annuel des marchés (hypothèse)",
                "nombre",
                aide="Celui du PEA, du compte-titres, des unités de compte et du PER ; "
                "les livrets prennent leur taux réglementé en vigueur.",
            ),
            ChampInfo(
                "rendement_fonds_euros_pct",
                "Rendement du fonds en euros (hypothèse)",
                "nombre",
                aide="Vide : l'assurance-vie est placée au rendement des marchés.",
            ),
            ChampInfo("frais_gestion_pct", "Frais de gestion annuels (assurance-vie, PER)", "nombre"),
            # LES PLAFONDS DE VERSEMENTS : ce qui est déjà placé sur ces deux enveloppes réduit ce
            # qu'elles peuvent encore recevoir.
            ChampInfo("solde_livret_a", "Solde actuel du Livret A", "nombre",
                      groupe="Déjà placé"),
            ChampInfo("verse_pea", "Versements déjà faits sur le PEA", "nombre",
                      groupe="Déjà placé"),
            ChampInfo(
                "tmi_pct",
                "Tranche marginale aujourd'hui",
                "choix",
                ("0", "11", "30", "41", "45"),
                groupe="Fiscalité",
                aide="Elle chiffre l'économie d'impôt des versements sur le PER.",
            ),
            ChampInfo(
                "tmi_retraite_pct",
                "Tranche marginale à la sortie",
                "choix",
                ("0", "11", "30", "41", "45"),
                groupe="Fiscalité",
                aide="Elle impose la part versements du PER à la sortie. Vide : la même "
                "qu'aujourd'hui.",
            ),
            ChampInfo(
                "plafond_per",
                "Plafond épargne retraite disponible (avis d'imposition)",
                "nombre",
                groupe="Fiscalité",
                aide="Il borne la part déduite chaque année. Vide : le plafond des revenus "
                "ci-dessous, comme le calculateur PER ; sans eux, le plancher légal de 10 % "
                "du PASS, la seule borne sûre.",
            ),
            # Le même plafond que le calculateur PER.
            ChampInfo(
                "revenus_professionnels",
                "Salaires déclarés de l'année précédente, ou bénéfice",
                "nombre",
                groupe="Fiscalité",
                aide="Salarié : salaires déclarés de l'année précédente, avant la déduction de "
                "10 %. Non salarié : bénéfice de l'année du versement.",
            ),
            ChampInfo("statut", "Statut", "choix", ("salarie", "tns"), groupe="Fiscalité"),
            ChampInfo(
                "revenu_imposable_sortie",
                "Revenu imposable à la sortie du PER (hors PER)",
                "nombre",
                groupe="Fiscalité",
                aide="Saisi, la sortie en capital se refait sur le foyer ; vide, à la tranche "
                "de sortie.",
            ),
            ChampInfo("nombre_parts_sortie", "Nombre de parts à la sortie", "nombre", groupe="Fiscalité",
                      aide="Vide : une part, deux en imposition commune."),
            ChampInfo("couple", "Imposition commune (couple)", "booleen", groupe="Fiscalité"),
            ChampInfo("annee", "Année de départ (législation)", "entier", groupe="Fiscalité"),
            ChampInfo("inflation_pct", "Inflation annuelle (hypothèse)", "nombre", groupe="Fiscalité"),
        ),
    ),
    CalculateurInfo(
        cle="assurance_vie",
        # L'assurance-vie projetée : un contrat par poche, frais et prélèvements sociaux au fil de
        # l'eau, rachats programmés ou optimisés, net d'un rachat total et rente au terme.
        nom="Assurance-vie : valorisation, rachats et rente",
        description=(
            "Un contrat année par année, fonds en euros et unités de compte, frais et "
            "prélèvements sociaux compris ; rachats programmés ou optimisés sous "
            "l'abattement ; net d'un rachat total et rente viagère au terme."
        ),
        exemple=(
            "Mon client verse 100 000 € sur une assurance-vie, 40 % en unités de compte, "
            "puis 200 € par mois pendant 12 ans : quelle valeur au terme ?"
        ),
        champs=(
            ChampInfo(
                "valeur_initiale",
                "Versement initial, ou valeur actuelle du contrat",
                "nombre",
                groupe="Contrat",
            ),
            ChampInfo(
                "primes_initiales",
                "Primes déjà versées (contrat existant)",
                "nombre",
                groupe="Contrat",
                aide="Vide : un contrat neuf, dont le versement initial paie les frais "
                "d'entrée.",
            ),
            ChampInfo(
                "anciennete_initiale_ans", "Ancienneté du contrat existant", "entier", groupe="Contrat"
            ),
            ChampInfo(
                "primes_avant_2017",
                "Dont primes versées avant le 27/09/2017",
                "nombre",
                groupe="Contrat",
            ),
            ChampInfo(
                "produits_deja_soumis_ps",
                "Intérêts du fonds en euros déjà soumis aux prélèvements sociaux",
                "nombre",
                groupe="Contrat",
            ),
            ChampInfo("versement_mensuel", "Versement mensuel", "nombre", groupe="Versements"),
            ChampInfo("duree_ans", "Durée de la projection (années)", "entier", groupe="Versements"),
            ChampInfo(
                "part_unites_compte_pct",
                "Part des versements en unités de compte",
                "nombre",
                groupe="Allocation et rendements",
            ),
            ChampInfo(
                "rendement_fonds_euros_pct",
                "Rendement du fonds en euros (hypothèse, brut de frais)",
                "nombre",
                groupe="Allocation et rendements",
            ),
            ChampInfo(
                "rendement_unites_compte_pct",
                "Rendement des unités de compte (hypothèse, brut de frais du contrat)",
                "nombre",
                groupe="Allocation et rendements",
            ),
            ChampInfo("frais_entree_pct", "Frais sur versements", "nombre", groupe="Frais"),
            ChampInfo(
                "frais_gestion_fonds_euros_pct", "Frais de gestion du fonds en euros", "nombre", groupe="Frais"
            ),
            ChampInfo(
                "frais_gestion_unites_compte_pct",
                "Frais de gestion des unités de compte",
                "nombre",
                groupe="Frais",
            ),
            ChampInfo("frais_arbitrage_pct", "Frais d'arbitrage", "nombre", groupe="Frais"),
            ChampInfo(
                "reequilibrage_annuel",
                "Rééquilibrage annuel vers la répartition",
                "booleen",
                groupe="Frais",
                aide="Le montant arbitré chaque année paie les frais d'arbitrage.",
            ),
            ChampInfo(
                "mode_rachat",
                "Rachats partiels",
                "choix",
                ("aucun", "montant_fixe", "optimise_abattement"),
                groupe="Rachats",
            ),
            ChampInfo("rachat_annuel", "Rachat brut annuel", "nombre", groupe="Rachats"),
            ChampInfo(
                "rachats_a_partir_de_annee",
                "Rachats à partir de l'année du contrat",
                "entier",
                groupe="Rachats",
            ),
            ChampInfo("couple", "Imposition commune (couple)", "booleen", groupe="Rachats"),
            ChampInfo("annee_depart", "Année de départ (législation)", "entier", groupe="Rachats"),
            ChampInfo(
                "taux_conversion_pct",
                "Taux de conversion de l'assureur",
                "nombre",
                groupe="Sortie en rente au terme",
                aide="Rente annuelle pour 100 € de capital, lue sur la proposition de "
                "l'assureur.",
            ),
            ChampInfo("age_au_terme", "Âge au premier versement de la rente", "entier", groupe="Sortie en rente au terme"),
            ChampInfo(
                "revenu_imposable",
                "Revenu net imposable du foyer",
                "nombre",
                groupe="Foyer (rente nette et barème)",
            ),
            *(replace(ch, groupe="Foyer (rente nette et barème)") for ch in _CHAMPS_FOYER),
            ChampInfo("annee_revenus", "Année des revenus", "entier", groupe="Foyer (rente nette et barème)"),
        ),
    ),
    # LE DIAGNOSTIC DE PRÉVOYANCE. Ce que les régimes obligatoires du statut et les contrats en
    # place versent en cas d'arrêt de travail, d'invalidité et de décès, le besoin du foyer sous
    # des hypothèses affichées, et l'écart, risque par risque.
    CalculateurInfo(
        cle="diagnostic_prevoyance",
        nom="Diagnostic prévoyance",
        description=(
            "Ce que la sécurité sociale, l'employeur et les contrats en place versent en cas "
            "d'arrêt de travail, d'invalidité et de décès, ce dont le foyer aurait besoin, et "
            "l'écart à couvrir, par statut : salarié, dirigeant, fonctionnaire, indépendant, "
            "profession libérale."
        ),
        exemple=(
            "Diagnostic prévoyance de mon client artisan, 48 000 € de revenu, marié, deux "
            "enfants, 180 000 € de crédit immobilier : que touche sa famille s'il décède ?"
        ),
        champs=(
            ChampInfo(
                "statut",
                "Statut professionnel",
                "choix",
                O_STATUTS,
                groupe="L'assuré",
            ),
            ChampInfo(
                "cause_arret",
                "Cause de l'arrêt et de l'invalidité",
                "choix",
                O_CAUSES,
                groupe="L'assuré",
                aide="Accident du travail et affection de longue durée ont leurs propres indemnités et rentes.",
                defaut=_DEFAUTS_PREVOYANCE["cause_arret"],
            ),
            ChampInfo(
                "caisse_liberale",
                "Caisse de la profession libérale",
                "choix",
                O_CAISSES,
                groupe="L'assuré",
                aide="Elle verse les indemnités au-delà du 90e jour, l'invalidité et le décès.",
            ),
            ChampInfo(
                "classe_prevoyance",
                "Classe de cotisation invalidité-décès de la caisse",
                "entier",
                groupe="L'assuré",
                aide=(
                    "CAVEC 1 à 4, CAVOM 1 à 4 (A à D), CARPV 1 à 3 (minimum, médium, maximum). "
                    "Vide : celle du revenu (CAVEC), sinon la plus basse."
                ),
            ),
            ChampInfo(
                "points_prevoyance",
                "Points prévoyance de l'année précédente (CIPAV)",
                "nombre",
                groupe="L'assuré",
                aide="Vide : ceux de la cotisation de 0,5 % du revenu.",
            ),
            ChampInfo(
                "fonction_publique",
                "Fonction publique",
                "choix",
                O_FONCTIONS,
                groupe="L'assuré",
                aide="Elle fixe le congé de longue maladie et le capital décès.",
            ),
            ChampInfo("annee_naissance", "Année de naissance", "entier", groupe="L'assuré"),
            ChampInfo(
                "anciennete_ans",
                "Ancienneté chez l'employeur (années)",
                "entier",
                groupe="L'assuré",
                aide="Dès un an, l'employeur complète les indemnités journalières (Code du travail).",
            ),
            ChampInfo(
                "revenu_net_annuel",
                "Revenu d'activité net annuel, avant impôt",
                "nombre",
                groupe="Revenus",
                aide="La base du revenu à maintenir.",
            ),
            ChampInfo(
                "revenu_brut_annuel",
                "Revenu d'activité brut annuel (salaire brut, ou revenu cotisé d'un indépendant)",
                "nombre",
                groupe="Revenus",
                aide="Il fixe les indemnités journalières et la pension d'invalidité.",
            ),
            ChampInfo(
                "revenu_moyen_invalidite",
                "Revenu annuel moyen des dix meilleures années",
                "nombre",
                groupe="Revenus",
                aide="La base de la pension d'invalidité. Vide : le revenu brut actuel, plafonné, en estimation dite.",
            ),
            ChampInfo(
                "traitement_indiciaire_brut_annuel",
                "Traitement indiciaire brut annuel, hors primes (fonctionnaire)",
                "nombre",
                groupe="Revenus",
                aide="La base de la retraite pour invalidité et de la réversion. Vide : la rémunération brute.",
            ),
            ChampInfo(
                "frais_professionnels_annuels",
                "Frais professionnels fixes à couvrir pendant un arrêt (par an)",
                "nombre",
                groupe="Revenus",
                aide="Loyer du local, salaires, crédits professionnels : ce qui court sans activité.",
            ),
            ChampInfo(
                "situation_couple",
                "Situation du couple",
                "choix",
                O_SITUATIONS,
                groupe="Le foyer",
                aide="Seul le mariage ouvre la réversion et l'allocation veuvage.",
            ),
            ChampInfo("revenu_net_conjoint", "Revenu net annuel du conjoint", "nombre", groupe="Le foyer"),
            ChampInfo("annee_naissance_conjoint", "Année de naissance du conjoint", "entier", groupe="Le foyer"),
            ChampInfo("enfants_a_charge", "Enfants à charge", "entier", groupe="Le foyer"),
            ChampInfo("enfants_moins_de_14_ans", "Dont enfants de moins de 14 ans", "entier", groupe="Le foyer"),
            ChampInfo("age_plus_jeune_enfant", "Âge du plus jeune enfant", "entier", groupe="Le foyer"),
            ChampInfo("age_aine_enfant", "Âge de l'aîné des enfants", "entier", groupe="Le foyer",
                      aide="Les rentes d'orphelin cessent enfant par enfant."),
            ChampInfo(
                "capital_restant_du",
                "Capital restant dû des crédits du foyer",
                "nombre",
                groupe="Crédits",
            ),
            ChampInfo(
                "capital_assure_deces",
                "Dont remboursé par l'assurance emprunteur au décès de l'assuré",
                "nombre",
                groupe="Crédits",
                aide="Capital restant dû multiplié par la quotité assurée sur sa tête. Vide : non connu, le résultat donne une fourchette.",
            ),
            ChampInfo(
                "capital_deces_contrats",
                "Capitaux décès des contrats en place",
                "nombre",
                groupe="Contrats de prévoyance en place",
            ),
            ChampInfo(
                "rente_conjoint_contrats",
                "Rente de conjoint des contrats (par an)",
                "nombre",
                groupe="Contrats de prévoyance en place",
            ),
            ChampInfo(
                "rente_education_contrats",
                "Rentes d'éducation des contrats (par an, tous enfants)",
                "nombre",
                groupe="Contrats de prévoyance en place",
            ),
            ChampInfo(
                "ij_contrats_jour",
                "Indemnités journalières des contrats (par jour)",
                "nombre",
                groupe="Contrats de prévoyance en place",
            ),
            ChampInfo(
                "franchise_contrats_jours",
                "Franchise des indemnités des contrats (jours)",
                "entier",
                groupe="Contrats de prévoyance en place",
            ),
            ChampInfo(
                "rente_invalidite_contrats",
                "Rente d'invalidité des contrats à 100 % (par an)",
                "nombre",
                groupe="Contrats de prévoyance en place",
            ),
            # L'INVALIDITÉ PAR TAUX ET LE CONTRAT COLLECTIF : les rentes des contrats individuels
            # à chaque niveau, les garanties du contrat d'entreprise en pourcentage du salaire
            # brut, les besoins saisis.
            ChampInfo("rente_invalidite_33_contrats", "Rente d'invalidité des contrats au-delà de 33 % (par an)", "nombre", groupe="Contrats de prévoyance en place"),
            ChampInfo("rente_invalidite_66_contrats", "Rente d'invalidité des contrats au-delà de 66 % (par an)", "nombre", groupe="Contrats de prévoyance en place"),
            ChampInfo("rente_invalidite_ptia_contrats", "Rente des contrats en perte totale et irréversible d'autonomie (par an)", "nombre", groupe="Contrats de prévoyance en place"),
            ChampInfo("capital_invalidite_contrats", "Capital des contrats en invalidité totale", "nombre", groupe="Contrats de prévoyance en place"),
            ChampInfo("ij_contrats_fin_jour", "Dernier jour indemnisé par les contrats", "entier", groupe="Contrats de prévoyance en place",
                      aide="Vide : le 1 095e jour (trois ans)."),
            ChampInfo("franchise_accident_contrats_jours", "Franchise des contrats en cas d'accident (jours)", "entier", groupe="Contrats de prévoyance en place"),
            ChampInfo("franchise_hospitalisation_contrats_jours", "Franchise des contrats en cas d'hospitalisation (jours)", "entier", groupe="Contrats de prévoyance en place"),
            ChampInfo("collectif_assiette", "Assiette des garanties collectives", "choix", ("TA", "TA+TB", "TA+TB+TC"),
                      groupe="Contrat collectif", aide="Tranches du salaire brut. Vide : tranches A et B."),
            ChampInfo("collectif_capital_deces_pct", "Capital décès collectif (% du salaire)", "nombre", groupe="Contrat collectif"),
            ChampInfo("capital_deces_collectifs", "Capital décès collectif (en euros)", "nombre", groupe="Contrat collectif"),
            ChampInfo("collectif_ij_pct", "Indemnités collectives (% du salaire, sécurité sociale comprise)", "nombre", groupe="Contrat collectif"),
            ChampInfo("ij_collectifs_jour", "Indemnités collectives (par jour, en euros)", "nombre", groupe="Contrat collectif"),
            ChampInfo("collectif_ij_franchise_jours", "Franchise des indemnités collectives (jours)", "entier", groupe="Contrat collectif"),
            ChampInfo("collectif_ij_fin_jour", "Dernier jour indemnisé par le contrat collectif", "entier", groupe="Contrat collectif"),
            ChampInfo("collectif_invalidite_cat1_pct", "Invalidité 1re catégorie (% du salaire)", "nombre", groupe="Contrat collectif"),
            ChampInfo("collectif_invalidite_cat2_pct", "Invalidité 2e catégorie (% du salaire)", "nombre", groupe="Contrat collectif"),
            ChampInfo("collectif_invalidite_cat3_pct", "Invalidité 3e catégorie (% du salaire)", "nombre", groupe="Contrat collectif"),
            ChampInfo("rente_invalidite_collectifs", "Rente d'invalidité collective (par an, en euros)", "nombre", groupe="Contrat collectif"),
            ChampInfo("collectif_rente_education_pct", "Rente éducation collective par enfant (% du salaire)", "nombre", groupe="Contrat collectif"),
            ChampInfo("collectif_rente_conjoint_pct", "Rente de conjoint collective (% du salaire)", "nombre", groupe="Contrat collectif"),
            ChampInfo("maintien_salaire_jours", "Maintien du salaire par l'employeur (jours)", "entier", groupe="Contrat collectif",
                      aide="Convention ou accord d'entreprise : le salaire net entier, à la place du maintien légal."),
            ChampInfo("besoin_arret_mensuel", "Revenu à maintenir en arrêt de travail (par mois)", "nombre", groupe="Besoins",
                      aide="Vide : le revenu net d'activité."),
            ChampInfo("besoin_invalidite_annuel", "Revenu à maintenir en invalidité (par an)", "nombre", groupe="Besoins"),
            ChampInfo("besoin_deces_capital", "Besoin en capital au décès", "nombre", groupe="Besoins",
                      aide="Vide : crédits restant dus et revenus manquants aux survivants."),
            ChampInfo("besoin_deces_revenu_annuel", "Besoin en revenus des survivants (par an)", "nombre", groupe="Besoins",
                      aide="Vide : leur niveau de vie (échelle de l'Insee), moins le revenu du conjoint."),
            ChampInfo(
                "contrats_sans_montant",
                "Contrats en place dont les garanties ne sont pas chiffrées",
                "entier",
                groupe="Contrats de prévoyance en place",
                aide="Ils ne comptent pour rien dans l'écart, et le résultat le dit.",
            ),
            ChampInfo(
                "assurance_vie",
                "Capitaux d'assurance-vie (pour mémoire)",
                "nombre",
                groupe="Contrats de prévoyance en place",
            ),
            ChampInfo(
                "trimestres_acquis",
                "Trimestres acquis (relevé de carrière)",
                "entier",
                groupe="Retraite acquise (réversion)",
                aide="Ils chiffrent la réversion du régime de base au conjoint.",
            ),
            ChampInfo(
                "points_retraite_complementaire",
                "Points de retraite complémentaire acquis (Agirc-Arrco ou indépendants)",
                "nombre",
                groupe="Retraite acquise (réversion)",
            ),
            ChampInfo(
                "revenu_fiscal_reference",
                "Revenu fiscal de référence",
                "nombre",
                groupe="Fiscalité",
                aide="Il fixe la CSG d'une pension d'invalidité. Vide : le taux normal, le net est un minimum.",
            ),
            ChampInfo("nombre_parts", "Nombre de parts", "nombre", groupe="Fiscalité"),
            ChampInfo(
                "domicile",
                "Domicile fiscal",
                "choix",
                ("metropole", "guadeloupe_martinique_reunion", "guyane_mayotte"),
                groupe="Fiscalité",
            ),
            ChampInfo(
                "taux_maintien_pct",
                "Revenu à maintenir, en % du revenu net",
                "nombre",
                groupe="Hypothèses",
                defaut=_DEFAUTS_PREVOYANCE["taux_maintien_pct"],
            ),
            ChampInfo(
                "taux_incapacite_pct",
                "Taux d'incapacité après un accident du travail (%)",
                "nombre",
                groupe="Hypothèses",
                aide="Fixé par la caisse. Vide : 100 % (incapacité totale).",
            ),
            ChampInfo(
                "age_fin_etudes",
                "Âge de fin d'études des enfants",
                "entier",
                groupe="Hypothèses",
                defaut=_DEFAUTS_PREVOYANCE["age_fin_etudes"],
            ),
            ChampInfo(
                "duree_maintien_ans",
                "Durée du maintien de revenu au décès (années)",
                "entier",
                groupe="Hypothèses",
                aide="Vide : jusqu'à la fin des études du plus jeune enfant.",
            ),
        ),
    ),
    CalculateurInfo(
        cle="succession",
        nom="Droits de succession",
        description=(
            "Les droits d'un héritier sur sa part déclarée, et le sort de "
            "l'assurance-vie selon la date des primes (990 I, 757 B)."
        ),
        exemple=(
            "Mon client laisse 400 000 € à son fils, plus 200 000 € "
            "d'assurance-vie alimentée avant 70 ans : quels droits ?"
        ),
        champs=(
            ChampInfo("part_taxable", "Part taxable de l'héritier (hors assurance-vie)", "nombre"),
            ChampInfo(
                "lien",
                "Lien avec le défunt",
                "choix",
                (
                    "enfant",
                    "epoux_pacs",
                    "petit_enfant",
                    "arriere_petit_enfant",
                    "frere_soeur",
                    "neveu_niece",
                    "parent_4e_degre",
                    "autre",
                ),
            ),
            ChampInfo("handicap", "Héritier en situation de handicap (art. 779 II)", "booleen"),
            # LE TOTAL DE LA SUCCESSION : plusieurs héritiers recevant la même part, le résultat
            # dit aussi la somme de leurs droits.
            ChampInfo(
                "heritiers_meme_part",
                "Héritiers recevant cette même part",
                "entier",
                aide="À partir de deux, le résultat donne aussi le total des droits de tous.",
            ),
            ChampInfo("abattement_consomme", "Abattement déjà consommé (dons de moins de 15 ans)", "nombre"),
            ChampInfo(
                "base_taxable_anterieure",
                "Base taxée depuis moins de 15 ans (rappel)",
                "nombre",
            ),
            ChampInfo("capitaux_avant_70", "Capitaux décès, primes versées avant 70 ans", "nombre"),
            ChampInfo("primes_apres_70", "Primes après 70 ans (part du bénéficiaire)", "nombre"),
            # L'abattement de 30 500 EUR de l'art. 757 B est global à tous les bénéficiaires : sa
            # répartition se déclare. Vide : supposé entièrement disponible, et le résultat le dit
            # en avertissement.
            ChampInfo(
                "abattement_757b_disponible",
                "Part des 30 500 € (art. 757 B) affectée à ce bénéficiaire",
                "nombre",
            ),
        ),
    ),
    # LE DIAGNOSTIC SUCCESSION : la liquidation du régime, qui reçoit quoi au premier puis au
    # second décès, les droits, les frais, et les comparaisons (options du conjoint, ordre des
    # décès, donation aujourd'hui). Moteur `fiscalite.diagnostic_succession`, sur
    # `fiscalite.devolution`.
    CalculateurInfo(
        cle="diagnostic_succession",
        nom="Diagnostic succession",
        description=(
            "Qui reçoit quoi au premier et au second décès : liquidation du régime, "
            "options du conjoint, réserve, droits, assurance-vie, frais, et les "
            "scénarios comparés."
        ),
        exemple=(
            "Couple marié en communauté, deux enfants, 800 000 € de biens communs et "
            "200 000 € d'assurance-vie : que coûte la succession, avec ou sans "
            "donation au dernier vivant ?"
        ),
        champs=(
            ChampInfo("statut", "Situation du couple", "choix", ("marie", "pacs", "concubin", "seul"), groupe="Famille"),
            ChampInfo(
                "regime_matrimonial",
                "Régime matrimonial",
                "choix",
                (
                    "communaute_legale",
                    "separation_biens",
                    "separation_biens_societe_acquets",
                    "participation_acquets",
                    "participation_acquets_franco_allemande",
                    "communaute_universelle",
                    "communaute_universelle_attribution_integrale",
                    "regime_etranger",
                ),
                groupe="Famille",
                aide="Vide, la communauté réduite aux acquêts (régime légal).",
            ),
            ChampInfo("age_client", "Âge du client", "entier", groupe="Famille"),
            ChampInfo("age_conjoint", "Âge du conjoint ou partenaire", "entier", groupe="Famille"),
            ChampInfo("enfants_communs", "Enfants communs", "entier", groupe="Famille"),
            ChampInfo("enfants_client_autre_union", "Enfants du client d'une autre union", "entier", groupe="Famille"),
            ChampInfo(
                "enfants_conjoint_autre_union", "Enfants du conjoint d'une autre union", "entier", groupe="Famille"
            ),
            # Les restes du diagnostic : représentation (art. 751 à 755 du Code civil, 779 I du
            # CGI), renonciation (art. 805 et 754), retranchement (art. 1527), legs à un tiers
            # (art. 913 et 920). Aucun n'est obligatoire.
            ChampInfo(
                "enfants_predecedes",
                "Enfants communs prédécédés, représentés par leurs descendants",
                "entier",
                groupe="Famille",
                aide="Comptés dans les enfants communs ; leurs descendants viennent à leur place, par souche.",
            ),
            ChampInfo(
                "petits_enfants_par_souche",
                "Descendants par enfant représenté",
                "entier",
                groupe="Famille",
                aide="Ils se partagent la part et l'abattement de 100 000 € de l'enfant représenté.",
                defaut=1,
            ),
            ChampInfo(
                "enfants_renoncants",
                "Enfants communs qui renoncent au premier décès",
                "entier",
                groupe="Famille",
                aide="Leur part accroît aux autres enfants ; ils restent bénéficiaires de l'assurance-vie.",
            ),
            ChampInfo(
                "renoncants_representes",
                "Les descendants du renonçant viennent à sa place",
                "booleen",
                groupe="Famille",
                aide="Représentation du renonçant (art. 754 du Code civil), avec le nombre de descendants ci-dessus.",
            ),
            ChampInfo(
                "parents_vivants_client",
                "Parents vivants du client (0 à 2)",
                "entier",
                groupe="Sans enfant",
                aide="Ne compte qu'en l'absence de descendants.",
            ),
            ChampInfo("freres_soeurs_client", "Frères et sœurs du client", "entier", groupe="Sans enfant"),
            ChampInfo("parents_vivants_conjoint", "Parents vivants du conjoint (0 à 2)", "entier", groupe="Sans enfant"),
            ChampInfo("freres_soeurs_conjoint", "Frères et sœurs du conjoint", "entier", groupe="Sans enfant"),
            ChampInfo(
                "frere_soeur_exonere",
                "Frère ou sœur exonéré (art. 796-0 ter)",
                "booleen",
                groupe="Sans enfant",
                aide="Célibataire, veuf, divorcé ou séparé, plus de 50 ans ou infirme, vivant avec le défunt depuis cinq ans.",
            ),
            ChampInfo(
                "biens_communs",
                "Biens communs ou indivis (net)",
                "nombre",
                groupe="Patrimoine",
                aide="La communauté d'époux communs en biens ; sinon les biens achetés à deux, par moitié.",
            ),
            ChampInfo(
                "biens_propres_client",
                "Biens propres du client (net)",
                "nombre",
                groupe="Patrimoine",
                aide="En communauté universelle, ce qui serait propre sous le régime légal : l'avantage matrimonial s'en mesure.",
            ),
            ChampInfo("biens_propres_conjoint", "Biens propres du conjoint (net)", "nombre", groupe="Patrimoine"),
            ChampInfo(
                "acquets_client",
                "Enrichissement du client pendant le mariage",
                "nombre",
                groupe="Patrimoine",
                aide="Participation aux acquêts seule : patrimoine final moins patrimoine d'origine.",
            ),
            ChampInfo("acquets_conjoint", "Enrichissement du conjoint pendant le mariage", "nombre", groupe="Patrimoine"),
            # LE RÉGIME FRANCO-ALLEMAND : art. 9 § 3 de l'accord du 4 février 2010, le
            # patrimoine originaire s'indexe sur la moyenne des deux indices des prix.
            ChampInfo(
                "originaire_a_indexer_client",
                "Patrimoine d'origine du client hors immeubles",
                "nombre",
                groupe="Patrimoine",
                aide="Indexé sur les prix ; négatif si les dettes d'origine dépassent l'actif ; les immeubles d'origine se comptent à leur valeur au décès.",
                si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "originaire_a_indexer_conjoint", "Patrimoine d'origine du conjoint hors immeubles", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "variation_prix_france_pct",
                "Hausse des prix en France depuis le contrat (%)",
                "nombre",
                groupe="Patrimoine",
                aide="Indice des prix à la consommation, de la prise d'effet du régime à aujourd'hui.",
                si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "variation_prix_allemagne_pct", "Hausse des prix en Allemagne depuis le contrat (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            # Bien par bien et donations réintégrées (art. 9 § 1, 10 § 2 et 11 de l'accord).
            ChampInfo(
                "recu_originaire_client", "Donations et successions reçues du client pendant le mariage", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
                aide="Comptées dans son patrimoine d'origine, hors immeubles ; indexées depuis leur réception.",
            ),
            ChampInfo(
                "recu_variation_france_pct_client", "Hausse des prix en France depuis leur réception (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "recu_variation_allemagne_pct_client", "Hausse des prix en Allemagne depuis leur réception (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "reintegre_client", "Donations du client à réintégrer", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
                aide="Données, cédées pour léser l'autre ou dissipées depuis moins de dix ans, sans son accord ; hors cadeaux à la mesure du train de vie et biens d'origine donnés à un parent en ligne directe.",
            ),
            ChampInfo(
                "reintegre_variation_france_pct_client", "Hausse des prix en France depuis la donation (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "reintegre_variation_allemagne_pct_client", "Hausse des prix en Allemagne depuis la donation (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "recu_originaire_conjoint", "Donations et successions reçues du conjoint pendant le mariage", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "recu_variation_france_pct_conjoint", "Hausse des prix en France depuis leur réception (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "recu_variation_allemagne_pct_conjoint", "Hausse des prix en Allemagne depuis leur réception (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "reintegre_conjoint", "Donations du conjoint à réintégrer", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "reintegre_variation_france_pct_conjoint", "Hausse des prix en France depuis la donation (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            ChampInfo(
                "reintegre_variation_allemagne_pct_conjoint", "Hausse des prix en Allemagne depuis la donation (%)", "nombre",
                groupe="Patrimoine", si=_SI_FRANCO_ALLEMAND,
            ),
            # LES RÉCOMPENSES : communauté légale ou universelle, art. 1433, 1437 et 1497.
            ChampInfo(
                "recompense_due_par_communaute_client",
                "Récompense due par la communauté au client",
                "nombre",
                groupe="Patrimoine",
                aide="Communauté : deniers propres ou prix d'un propre encaissés par la communauté.",
            ),
            ChampInfo(
                "recompense_due_a_communaute_client",
                "Récompense due par le client à la communauté",
                "nombre",
                groupe="Patrimoine",
                aide="Communauté : fonds communs payés pour un bien propre ou une dette personnelle.",
            ),
            ChampInfo(
                "recompense_due_par_communaute_conjoint", "Récompense due par la communauté au conjoint",
                "nombre", groupe="Patrimoine",
            ),
            ChampInfo(
                "recompense_due_a_communaute_conjoint", "Récompense due par le conjoint à la communauté",
                "nombre", groupe="Patrimoine",
            ),
            # LA REPRISE DES APPORTS : attribution intégrale, art. 1525 al. 2.
            ChampInfo(
                "apports_communaute_client",
                "Apports du client à la communauté universelle",
                "nombre",
                groupe="Patrimoine",
                aide="Biens qu'il avait au mariage ou a reçus par succession ou donation.",
                si=_SI_ATTRIBUTION_INTEGRALE,
            ),
            ChampInfo(
                "apports_communaute_conjoint", "Apports du conjoint à la communauté universelle", "nombre",
                groupe="Patrimoine", si=_SI_ATTRIBUTION_INTEGRALE,
            ),
            ChampInfo(
                "clause_reprise_apports",
                "Reprise des apports par les héritiers du premier décédé",
                "choix",
                ("reprise_selon_la_loi", "reprise_exclue"),
                groupe="Patrimoine",
                aide="Vide : clause inconnue, la reprise de la loi est comptée et dite en hypothèse.",
                si=_SI_ATTRIBUTION_INTEGRALE,
            ),
            # LE PRÉCIPUT PAR BIEN : art. 1515 du Code civil.
            ChampInfo(
                "preciput_residence",
                "Préciput sur la résidence principale",
                "booleen",
                groupe="Patrimoine",
                aide="Clause du contrat de mariage : le survivant prélève la résidence commune avant partage.",
            ),
            ChampInfo(
                "preciput_autres_biens",
                "Préciput sur d'autres biens communs (valeur)",
                "nombre",
                groupe="Patrimoine",
            ),
            ChampInfo(
                "preciput_beneficiaire", "Préciput au profit du seul", "choix",
                ("titulaire", "co_titulaire"), groupe="Patrimoine",
                aide="Vide : au profit du survivant, quel qu'il soit.",
            ),
            ChampInfo(
                "part_communaute_survivant_pct",
                "Part de la communauté au survivant",
                "nombre",
                groupe="Patrimoine",
                aide="50 % sans clause ; une clause de partage inégal la change.",
                defaut=50,
            ),
            # LA DETTE ENTRE ÉPOUX : le montant restant dû et qui a prêté ; déduite de la
            # succession du débiteur, comptée au prêteur.
            ChampInfo("dette_entre_epoux", "Dette entre époux (restant dû)", "nombre", groupe="Patrimoine"),
            ChampInfo(
                "preteur_dette_entre_epoux", "Prêteur de la dette entre époux", "choix",
                ("titulaire", "co_titulaire"), groupe="Patrimoine",
            ),
            ChampInfo("residence_principale", "Résidence principale (valeur du bien)", "nombre", groupe="Patrimoine"),
            ChampInfo(
                "detention_residence",
                "Détention de la résidence principale",
                "choix",
                ("commune", "propre_client", "propre_conjoint"),
                groupe="Patrimoine",
            ),
            ChampInfo("forfait_mobilier", "Ajouter les meubles au forfait de 5 %", "booleen", groupe="Patrimoine"),
            ChampInfo(
                "frais_funeraires", "Déduire les frais funéraires (1 500 €)", "booleen", groupe="Patrimoine", defaut=True
            ),
            ChampInfo(
                "donation_entre_epoux", "Donation entre époux (au dernier vivant)", "booleen", groupe="Conjoint et testament"
            ),
            # QUI L'A CONSENTIE, QUAND ELLE N'EST PAS RÉCIPROQUE : chaque époux consent la
            # sienne, et seule celle du premier mourant joue. Une liste et non une case : une
            # case vide partirait « non » et retirerait la donation du conjoint. Vide : les deux
            # époux.
            ChampInfo(
                "donation_entre_epoux_par",
                "Donation consentie par",
                "choix",
                ("titulaire", "co_titulaire"),
                groupe="Conjoint et testament",
            ),
            ChampInfo(
                "option_conjoint",
                "Option du conjoint",
                "choix",
                ("usufruit_total", "quart_pleine_propriete", "quart_pp_trois_quarts_usufruit", "quotite_disponible_pp"),
                groupe="Conjoint et testament",
                aide="Vide, l'usufruit de la totalité quand il est ouvert ; toutes les options sont comparées.",
            ),
            ChampInfo(
                "legs_quotite_disponible",
                "Testament au profit du partenaire ou du concubin",
                "booleen",
                groupe="Conjoint et testament",
                aide="Legs de la quotité disponible en pleine propriété.",
            ),
            ChampInfo(
                "renonciation_retranchement",
                "Les enfants d'une autre union renoncent à l'action en retranchement",
                "booleen",
                groupe="Conjoint et testament",
                aide="Acte notarié (art. 1527 al. 3 du Code civil) ; sinon, l'avantage matrimonial excessif est réduit.",
            ),
            ChampInfo(
                "legs_tiers_client",
                "Legs d'une somme à un tiers, testament du client",
                "nombre",
                groupe="Conjoint et testament",
                aide="Réduit à la quotité disponible s'il l'excède ; droits à la charge du légataire.",
            ),
            ChampInfo(
                "lien_legataire_client",
                "Lien du légataire avec le client",
                "choix",
                ("petit_enfant", "frere_soeur", "neveu_niece", "parent_4e_degre", "autre"),
                groupe="Conjoint et testament",
            ),
            ChampInfo(
                "legs_tiers_conjoint", "Legs d'une somme à un tiers, testament du conjoint", "nombre", groupe="Conjoint et testament"
            ),
            ChampInfo(
                "lien_legataire_conjoint",
                "Lien du légataire avec le conjoint",
                "choix",
                ("petit_enfant", "frere_soeur", "neveu_niece", "parent_4e_degre", "autre"),
                groupe="Conjoint et testament",
            ),
            ChampInfo("av_client_avant_70", "Assurance-vie du client, primes avant 70 ans (capitaux)", "nombre", groupe="Assurance-vie"),
            ChampInfo("av_client_apres_70", "Assurance-vie du client, primes après 70 ans", "nombre", groupe="Assurance-vie"),
            ChampInfo("av_conjoint_avant_70", "Assurance-vie du conjoint, primes avant 70 ans (capitaux)", "nombre", groupe="Assurance-vie"),
            ChampInfo("av_conjoint_apres_70", "Assurance-vie du conjoint, primes après 70 ans", "nombre", groupe="Assurance-vie"),
            # Les capitaux décès hors assurance-vie, par régime fiscal.
            ChampInfo("capitaux_deces_990i_client", "Capitaux décès du client soumis à l'article 990 I (PER, prime de prévoyance)",
                      "nombre", groupe="Assurance-vie"),
            ChampInfo("capitaux_deces_client", "Capitaux décès du client exonérés (régimes obligatoires, prévoyance)",
                      "nombre", groupe="Assurance-vie"),
            ChampInfo("capitaux_deces_990i_conjoint", "Capitaux décès du conjoint soumis à l'article 990 I (PER, prime de prévoyance)",
                      "nombre", groupe="Assurance-vie"),
            ChampInfo("capitaux_deces_conjoint", "Capitaux décès du conjoint exonérés (régimes obligatoires, prévoyance)",
                      "nombre", groupe="Assurance-vie"),
            ChampInfo(
                "clause_beneficiaire",
                "Clause bénéficiaire",
                "choix",
                ("conjoint_puis_enfants", "enfants", "demembree", "concubin_puis_enfants", "heritiers"),
                groupe="Assurance-vie",
                aide="Vide, le conjoint puis les enfants (la clause type, qui ne vise pas un concubin).",
            ),
            ChampInfo(
                "donations_client_par_enfant",
                "Donations du client à chaque enfant, depuis moins de 15 ans",
                "nombre",
                groupe="Donations déjà consenties",
            ),
            ChampInfo(
                "donations_conjoint_par_enfant",
                "Donations du conjoint à chaque enfant, depuis moins de 15 ans",
                "nombre",
                groupe="Donations déjà consenties",
            ),
            # UNE DONATION REÇUE EN PLUS PAR CERTAINS ENFANTS : rapportée et rappelée, elle
            # change la part et les droits du gratifié (`diagnostic_succession._deces`).
            ChampInfo(
                "donation_en_plus_client",
                "Donation du client reçue en plus par certains enfants (par enfant)",
                "nombre",
                groupe="Donations déjà consenties",
                aide="En avancement de part, depuis moins de 15 ans, au-delà de celle reçue par chacun.",
            ),
            ChampInfo(
                "enfants_gratifies_client",
                "Nombre d'enfants qui l'ont reçue (client)",
                "entier",
                groupe="Donations déjà consenties",
            ),
            ChampInfo(
                "donation_en_plus_conjoint",
                "Donation du conjoint reçue en plus par certains enfants (par enfant)",
                "nombre",
                groupe="Donations déjà consenties",
            ),
            ChampInfo(
                "enfants_gratifies_conjoint",
                "Nombre d'enfants qui l'ont reçue (conjoint)",
                "entier",
                groupe="Donations déjà consenties",
            ),
            ChampInfo(
                "ordre_deces",
                "Premier décès simulé",
                "choix",
                ("client_d_abord", "conjoint_d_abord"),
                groupe="Scénarios",
                aide="Vide, le client ; l'ordre inverse est toujours comparé.",
            ),
            ChampInfo("delai_premier_deces_ans", "Années avant le premier décès", "entier", groupe="Scénarios"),
            ChampInfo("delai_entre_deces_ans", "Années entre les deux décès", "entier", groupe="Scénarios"),
            ChampInfo(
                "donation_envisagee_par_enfant",
                "Donation envisagée aujourd'hui, par parent et par enfant",
                "nombre",
                groupe="Scénarios",
            ),
            ChampInfo(
                "donation_envisagee_nue_propriete",
                "Donation envisagée avec réserve d'usufruit",
                "booleen",
                groupe="Scénarios",
            ),
            ChampInfo(
                "lieu_notaire",
                "Étude notariale (frais)",
                "choix",
                ("metropole", "guadeloupe", "martinique", "guyane", "reunion", "mayotte"),
                groupe="Scénarios",
                aide="Majoration des émoluments et TVA d'outre-mer.",
            ),
        ),
    ),
    CalculateurInfo(
        cle="ifi",
        nom="Diagnostic IFI",
        description=(
            "L'impôt sur la fortune immobilière bien par catégorie : abattement de la "
            "résidence principale, fraction immobilière des parts de société, exonérations "
            "(biens professionnels, bois et forêts, biens ruraux), démembrement, dettes "
            "déductibles et leurs limites, barème, décote, dons, plafonnement."
        ),
        exemple="Patrimoine immobilier net taxable de 2 400 000 € : quel IFI ?",
        champs=(
            ChampInfo(
                "annee",
                "Année d'imposition (patrimoine au 1er janvier)",
                "entier",
                aide="Vide : la dernière année dont le barème est chargé.",
            ),
            ChampInfo(
                "patrimoine_net_taxable",
                "Patrimoine immobilier net taxable",
                "nombre",
                groupe="Net taxable déjà connu",
                aide="Celui d'une déclaration déjà faite. Sinon, laissez vide et "
                "détaillez l'actif et le passif.",
            ),
            ChampInfo(
                "residence_principale",
                "Résidence principale détenue en direct (valeur, avant abattement)",
                "nombre",
                groupe="Actif immobilier",
                aide="Détenue par une société civile, elle va avec les parts de société : "
                "l'abattement de 30 % ne vaut que pour la détention directe.",
            ),
            ChampInfo(
                "autres_biens",
                "Autres immeubles détenus en direct (bâtis ou non)",
                "nombre",
                groupe="Actif immobilier",
                aide="Pour la part du foyer. Un bien dont le foyer a l'usufruit compte pour "
                "sa valeur en pleine propriété ; la nue-propriété ne se déclare pas.",
            ),
            ChampInfo("scpi_opci", "Parts de SCPI et d'OPCI (valeur)", "nombre",
                      groupe="Actif immobilier"),
            ChampInfo(
                "scpi_opci_coefficient_pct",
                "Coefficient immobilier des SCPI et OPCI",
                "nombre",
                groupe="Actif immobilier",
                aide="Publié chaque année par la société de gestion (valeur IFI de la "
                "part). Vide : la valeur entière, borne haute.",
            ),
            ChampInfo("parts_societes", "Parts de sociétés civiles ou autres (valeur)",
                      "nombre", groupe="Actif immobilier"),
            ChampInfo(
                "parts_societes_coefficient_pct",
                "Fraction immobilière de ces sociétés",
                "nombre",
                groupe="Actif immobilier",
                aide="Valeur des immeubles imposables rapportée à l'actif de la société. "
                "Vide : la valeur entière, borne haute.",
            ),
            ChampInfo("uc_immobilieres",
                      "Unités de compte immobilières des contrats rachetables", "nombre",
                      groupe="Actif immobilier",
                      aide="À leur valeur de rachat au 1er janvier."),
            ChampInfo(
                "uc_immobilieres_coefficient_pct",
                "Fraction immobilière de ces unités de compte",
                "nombre",
                groupe="Actif immobilier",
                aide="Communiquée par l'assureur. Vide : la valeur entière, borne haute.",
            ),
            ChampInfo("bois_forets", "Bois et forêts, parts de groupements forestiers",
                      "nombre", groupe="Biens exonérés en tout ou partie",
                      aide="Exonérés aux trois quarts sous engagement de gestion durable."),
            ChampInfo("biens_ruraux_bail_long",
                      "Biens ruraux loués par bail à long terme", "nombre",
                      groupe="Biens exonérés en tout ou partie",
                      aide="Exonérés aux trois quarts jusqu'à 101 897 €, à moitié au-delà. "
                      "Loués à un proche qui les exploite à titre principal : biens "
                      "professionnels."),
            ChampInfo("parts_gfa", "Parts de groupements fonciers agricoles", "nombre",
                      groupe="Biens exonérés en tout ou partie",
                      aide="Même règle que les biens ruraux, seuil apprécié à part."),
            ChampInfo("biens_professionnels", "Biens professionnels", "nombre",
                      groupe="Biens exonérés en tout ou partie",
                      aide="Exonérés : fonction de direction rémunérée (plus de la moitié des "
                      "revenus professionnels) et 25 % des droits de vote, ou location "
                      "meublée professionnelle. Affichés pour mémoire."),
            ChampInfo(
                "demembrement_968_pleine_propriete",
                "Biens démembrés imposés séparément (valeur en pleine propriété)",
                "nombre",
                groupe="Démembrement (exceptions de l'art. 968)",
                aide="Usufruit légal du conjoint survivant, réserve d'usufruit sur une vente "
                "de la nue-propriété : chacun est imposé sur sa part. Hors ces cas, "
                "l'usufruitier déclare la pleine propriété.",
            ),
            ChampInfo("demembrement_968_droit", "Droit détenu par le foyer", "choix",
                      DROITS_968, groupe="Démembrement (exceptions de l'art. 968)"),
            ChampInfo("age_usufruitier_968", "Âge de l'usufruitier", "entier",
                      groupe="Démembrement (exceptions de l'art. 968)"),
            ChampInfo(
                "dettes",
                "Dettes déductibles (capital restant dû au 1er janvier, taxe foncière...)",
                "nombre",
                groupe="Passif",
                aide="Celles qui financent des biens imposables, hors prêt in fine et prêt "
                "familial, détaillés ci-dessous.",
            ),
            ChampInfo("pret_in_fine_montant", "Prêt in fine : capital emprunté", "nombre",
                      groupe="Passif"),
            ChampInfo("pret_in_fine_duree_ans", "Prêt in fine : durée totale", "entier",
                      groupe="Passif"),
            ChampInfo("pret_in_fine_ecoule_ans",
                      "Prêt in fine : années écoulées depuis la souscription", "entier",
                      groupe="Passif"),
            ChampInfo("pret_familial",
                      "Prêt du cercle familial ou d'une société contrôlée", "nombre",
                      groupe="Passif",
                      aide="Un prêt entre membres du foyer ne se déduit jamais : ne pas le "
                      "porter."),
            ChampInfo("pret_familial_normal",
                      "Caractère normal de ce prêt justifié", "booleen",
                      groupe="Passif",
                      aide="Conditions et remboursements normaux, prouvés : sans cela, il "
                      "ne se déduit pas."),
            ChampInfo("dettes_hors_objectif_fiscal",
                      "Dettes contractées sans objectif principalement fiscal (prouvé)",
                      "booleen", groupe="Passif",
                      aide="Au-delà de 5 MEUR de patrimoine, écarte la limitation des dettes "
                      "qui dépassent 60 % de sa valeur."),
            ChampInfo("dons", "Dons à des organismes d'intérêt général", "nombre",
                      groupe="Réduction et plafonnement",
                      aide="Organismes de l'art. 978 (recherche, fondations reconnues "
                      "d'utilité publique, insertion...) : 75 % du don, 50 000 € au plus."),
            ChampInfo(
                "revenus_annee_precedente",
                "Revenus de l'année précédente",
                "nombre",
                groupe="Réduction et plafonnement",
            ),
            ChampInfo(
                "impots_annee_precedente",
                "Impôts dus sur ces revenus",
                "nombre",
                groupe="Réduction et plafonnement",
            ),
            ChampInfo("non_resident", "Redevable non domicilié en France", "booleen",
                      groupe="Réduction et plafonnement",
                      aide="Seuls les biens situés en France sont imposables, et le "
                      "plafonnement ne joue pas (sauf non-résident « Schumacker » : laisser "
                      "décoché)."),
            ChampInfo("impots_etrangers", "Impôts acquittés hors de France sur les biens qui y "
                      "sont situés", "nombre", groupe="Réduction et plafonnement"),
        ),
    ),
    CalculateurInfo(
        cle="revenus_fonciers",
        nom="Revenus fonciers : micro ou réel",
        description=(
            "Location nue : l'abattement de 30 % du micro-foncier comparé aux "
            "charges réelles, impôt et prélèvements sociaux compris."
        ),
        exemple=(
            "12 000 € de loyers, 5 000 € de charges, TMI 30 : micro-foncier "
            "ou réel ?"
        ),
        champs=(
            ChampInfo("loyers_annuels", "Loyers annuels (hors charges)", "nombre"),
            ChampInfo("charges_reelles", "Charges réelles déductibles", "nombre"),
            ChampInfo("tmi_pct", "Tranche marginale du foyer", "choix", ("0", "11", "30", "41", "45")),
            _CHAMP_REFACTION,
            ChampInfo("annee_revenus", "Année des revenus", "entier"),
        ),
    ),
    CalculateurInfo(
        cle="lmnp",
        nom="LMNP : micro-BIC ou réel",
        description=(
            "Meublé de longue durée : l'abattement de 50 % comparé aux charges "
            "et à l'amortissement déclarés."
        ),
        exemple=(
            "Meublé : 18 000 € de recettes, 6 000 € de charges, 7 000 € "
            "d'amortissement, TMI 30 : micro-BIC ou réel ?"
        ),
        champs=(
            ChampInfo("recettes_annuelles", "Recettes annuelles (loyers charges comprises)", "nombre"),
            ChampInfo("charges_reelles", "Charges réelles déductibles", "nombre"),
            ChampInfo("amortissement_declare", "Amortissement annuel déclaré", "nombre",
                      aide="Logement et mobilier. Depuis 2027, celui du logement est limité à 2,5 % et à 10 000 € par an."),
            ChampInfo("amortissement_mobilier", "Dont amortissement du mobilier", "nombre",
                      aide="La limite de 2027 ne vise pas le mobilier."),
            ChampInfo("valeur_hors_terrain", "Valeur amortissable du logement, hors terrain", "nombre",
                      aide="Elle sert à vérifier la limite de 2,5 %."),
            ChampInfo("amortissements_reportes", "Amortissements d'avant 2027 pas encore déduits", "nombre",
                      aide="Ils se déduisent jusqu'aux revenus 2036."),
            ChampInfo("residence_services", "Résidence étudiante, senior ou médicalisée", "booleen",
                      aide="Ces logements échappent à la limite de 2027."),
            ChampInfo("tmi_pct", "Tranche marginale du foyer", "choix", ("0", "11", "30", "41", "45")),
            _CHAMP_REFACTION,
            ChampInfo("annee_revenus", "Année des revenus", "entier"),
        ),
    ),
    CalculateurInfo(
        cle="demembrement",
        nom="Démembrement : usufruit et nue-propriété",
        description=(
            "La ventilation fiscale de l'article 669 : usufruit viager selon "
            "l'âge, usufruit à durée fixe à 23 % par décennie."
        ),
        exemple=(
            "Usufruit d'un bien de 400 000 €, usufruitier de 68 ans : quelle "
            "valeur pour la nue-propriété ?"
        ),
        champs=(
            ChampInfo("valeur_pleine_propriete", "Valeur en pleine propriété", "nombre"),
            ChampInfo("age_usufruitier", "Âge de l'usufruitier", "entier"),
            ChampInfo("duree_fixe_ans", "Durée fixe (usufruit temporaire)", "entier"),
        ),
    ),
    CalculateurInfo(
        cle="droit_partage",
        nom="Droit de partage",
        description=(
            "Le droit dû sur un actif net partagé : 1,10 % après divorce ou "
            "rupture de Pacs, 2,50 % pour les autres partages."
        ),
        exemple=(
            "Divorce, actif net partagé de 600 000 € : quel droit de partage ?"
        ),
        champs=(
            ChampInfo("actif_net_partage", "Actif net partagé", "nombre"),
            ChampInfo("nature", "Nature du partage", "choix", ("divorce_pacs", "autre")),
        ),
    ),
    CalculateurInfo(
        cle="donation",
        nom="Droits de donation",
        description=(
            "Les droits d'une donation déclarée : abattement selon le lien de "
            "parenté, barème, don familial d'argent, option nue-propriété."
        ),
        exemple=(
            "Donation de 250 000 € à ma fille, aucun don depuis quinze ans : "
            "quels droits ?"
        ),
        champs=(
            ChampInfo("montant", "Montant donné à chaque donataire (valeur en pleine propriété)", "nombre"),
            ChampInfo(
                "lien",
                "Lien entre donateur et donataire",
                "choix",
                (
                    "enfant",
                    "epoux_pacs",
                    "petit_enfant",
                    "arriere_petit_enfant",
                    "frere_soeur",
                    "neveu_niece",
                    "parent_4e_degre",
                    "autre",
                ),
            ),
            ChampInfo("abattement_consomme", "Abattement déjà consommé (dons de moins de 15 ans)", "nombre"),
            ChampInfo(
                "base_taxable_anterieure",
                "Base taxée depuis moins de 15 ans (rappel)",
                "nombre",
            ),
            ChampInfo("handicap", "Donataire en situation de handicap (art. 779 II)", "booleen"),
            # LE TOTAL DE LA DONATION, comme celui de la succession : plusieurs donataires
            # recevant le même montant, au même lien, le résultat dit aussi la somme de leurs
            # droits.
            ChampInfo(
                "donataires_meme_part",
                "Donataires recevant ce même montant",
                "entier",
                aide="À partir de deux, le résultat donne aussi le total des droits de tous.",
            ),
            ChampInfo("don_familial_argent", "Don familial de sommes d'argent (art. 790 G)", "booleen",
                      aide="En 2027 : 70 000 € exonérés, quel que soit l'âge du donateur."),
            ChampInfo("don_familial_consomme", "Dons familiaux d'argent déjà exonérés depuis moins de 15 ans", "nombre",
                      aide="Du même donateur au même donataire. Ils réduisent les 70 000 €."),
            ChampInfo("don_taux_unique", "Don d'argent au taux unique de 6 % (2027 seulement)", "booleen",
                      aide="Après les 70 000 € exonérés, 150 000 € au plus par donateur. Le don n'entame pas l'abattement."),
            ChampInfo("versement_association", "Versement à une association d'aide aux personnes (taux de 5 %)", "booleen",
                      aide="Au moins 1,1 % des sommes taxées, versé avant la déclaration du don."),
            ChampInfo("age_donateur", "Âge du donateur", "entier"),
            ChampInfo("nue_propriete", "Donation en nue-propriété", "booleen"),
            # La nature de l'acte et le présent d'usage. Le don pour le logement de l'art. 790 A bis
            # a pris fin le 31/12/2026 : il n'est plus demandé.
            ChampInfo(
                "nature_donation",
                "Nature de la donation",
                "choix",
                ("donation_simple", "donation_partage"),
                aide="Même droit fiscal ; la donation-partage fige les valeurs et échappe au rapport.",
            ),
            ChampInfo("present_d_usage", "Présent d'usage", "booleen"),
        ),
    ),
)
FAMILLE_DU_CALCULATEUR = {
    "budget": "Budget et patrimoine",
    "projection_patrimoine": "Budget et patrimoine",
    "impot_revenu": "Impôts",
    "diagnostic_ir": "Impôts",
    "flat_tax_vs_bareme": "Impôts",
    "ifi": "Impôts",
    "epargne": "Épargne et retraite",
    "comparaison_enveloppes": "Épargne et retraite",
    "assurance_vie": "Épargne et retraite",
    "per_sortie": "Épargne et retraite",
    "diagnostic_retraite": "Épargne et retraite",
    "rachat_trimestres": "Épargne et retraite",
    "per_deduction": "Épargne et retraite",
    "rachat_assurance_vie": "Épargne et retraite",
    "rente_retraite": "Épargne et retraite",
    "rente_viagere": "Épargne et retraite",
    "diagnostic_prevoyance": "Prévoyance",
    "capacite_acquisition": "Immobilier et crédit",
    "credit": "Immobilier et crédit",
    "tableau_amortissement": "Immobilier et crédit",
    "pret_relais": "Immobilier et crédit",
    "lissage_prets": "Immobilier et crédit",
    "frais_notaire": "Immobilier et crédit",
    "investissement_locatif": "Immobilier et crédit",
    "revenus_fonciers": "Immobilier et crédit",
    "lmnp": "Immobilier et crédit",
    "societe_civile": "Immobilier et crédit",
    "plus_value_immobiliere": "Immobilier et crédit",
    "remuneration_dirigeant": "Dirigeant et entreprise",
    "comparaison_statuts_dirigeant": "Dirigeant et entreprise",
    "cession_titres": "Dirigeant et entreprise",
    "succession": "Transmission",
    "diagnostic_succession": "Transmission",
    "donation": "Transmission",
    "demembrement": "Transmission",
    "droit_partage": "Transmission",
}


# LES CHAMPS QUI SE VOIENT D'OFFICE. Un calculateur de plus de quinze champs ne montre d'abord
# que ceux-ci ; les autres, rares, se replient sous « Plus de paramètres », avec le défaut du
# moteur. Chaque condition de lancement y a son premier champ : on ne déplie jamais pour pouvoir
# calculer. Absent de cette table : tout se voit.
ESSENTIELS_DU_CALCULATEUR: dict[str, tuple[str, ...]] = {
    "diagnostic_ir": (
        "situation", "enfants", "naissance_1", "naissance_2", "domicile", "annee_revenus",
        "salaires_1", "salaires_2", "pensions_1", "pensions_2", "benefices", "revenus_fonciers",
        "dividendes", "autres_revenus_mobiliers", "versements_per", "plafond_per",
        "prelevement_verse", "versement_per_envisage",
    ),
    "budget": (
        "salaires", "revenus_professionnels", "pensions_retraite", "revenus_fonciers",
        "impot_revenu", "taxe_fonciere", "loyer", "credit_residence_principale", "energie",
        "alimentation", "sante", "scolarite_garde", "loisirs", "vacances", "credit_vehicule",
        "credit_immobilier_locatif", "credit_consommation", "epargne_livrets",
        "epargne_assurance_vie", "epargne_retraite", "personnes_foyer", "epargne_disponible",
    ),
    "projection_patrimoine": (
        "horizon_ans", "valeur_immobilier", "valeur_financier", "valeur_professionnel",
        "valeur_autres", "tresorerie", "taux_immobilier_pct", "taux_financier_pct",
        "revenus_annuels", "impots_annuels", "depenses_annuelles", "versements_annuels",
        "annee_retraite", "revenus_retraite_annuels", "pret_1_capital", "pret_1_taux_pct",
        "pret_1_mensualite", "pret_1_annee_fin", "revenu_imposable", "situation", "enfants",
    ),
    "capacite_acquisition": (
        "revenus_mensuels", "charges_credit_existantes", "apport", "taux_annuel_pct",
        "duree_ans", "type_bien", "departement", "premiere_propriete",
    ),
    "investissement_locatif": (
        "prix", "type_bien", "departement", "travaux", "mobilier", "apport", "taux_annuel_pct",
        "duree_ans", "loyer_mensuel", "loyer_mensuel_meuble", "taxe_fonciere",
        "charges_copropriete", "horizon_ans", "tmi_pct", "revenu_imposable", "situation",
        "dispositif",
    ),
    "remuneration_dirigeant": (
        "statut", "resultat_avant_remuneration", "cout_remuneration", "base_dividendes",
        "activite", "autres_revenus_imposables", "situation", "enfants",
    ),
    "comparaison_statuts_dirigeant": (
        "resultat_avant_remuneration", "profession", "secteur_medecin", "base_dividendes",
        "statut_actuel", "cout_remuneration_actuel", "annee_naissance", "age_depart",
        "autres_revenus_imposables", "situation", "enfants",
    ),
    "diagnostic_retraite": (
        "annee_naissance", "mois_naissance", "statut", "enfants_eleves", "trimestres_acquis",
        "annee_trimestres", "sam", "points_agirc_arrco", "pension_estimee_releve",
        "annee_debut_activite", "revenu_debut_activite", "traitement_indiciaire_annuel",
        "categorie_fonction_publique", "age_depart_envisage", "revenu_brut_annuel",
        "revenu_net_annuel", "ressources_conjoint",
    ),
    "rachat_trimestres": (
        "annee_naissance", "mois_naissance", "statut", "enfants_eleves", "trimestres_rachetes",
        "option_rachat", "revenu_moyen", "age_depart_envisage", "revenu_brut_annuel",
        "revenu_imposable", "situation", "enfants",
    ),
    "per_sortie": (
        "valeur_per", "versements_deduits", "versements_non_deduits", "enveloppe",
        "versement_annuel", "duree_ans", "rendement_pct", "cas", "age_liquidation",
        "revenu_imposable", "situation", "enfants",
    ),
    "rachat_assurance_vie": (
        "valeur_contrat", "primes_versees", "montant_rachat", "duree_contrat",
        "primes_apres_septembre_2017", "couple", "mode", "revenu_imposable", "situation",
        "enfants",
    ),
    "cession_titres": (
        "prix_cession", "prix_acquisition", "frais_cession", "titres_acquis_avant_2018",
        "duree_detention_ans", "dirigeant_retraite", "nature_titres", "revenu_imposable",
        "situation", "enfants", "annee_cession",
    ),
    "pret_relais": (
        "valeur_bien_vendu", "capital_restant_du", "taux_relais_pct", "prix_achat",
        "type_bien", "departement", "apport", "taux_complementaire_pct",
        "duree_complementaire_ans", "revenus_mensuels", "charges_credit_existantes",
    ),
    "rente_viagere": (
        "sens", "rente_visee", "rente_annuelle", "capital", "taux_conversion_pct",
        "age_entree_jouissance", "revenu_imposable", "situation", "enfants",
        "taux_reversion_pct", "lien_reversataire", "age_conjoint_entree_jouissance",
    ),
    "comparaison_enveloppes": (
        "capital_initial", "versement_mensuel", "duree_ans", "rendement_pct",
        "rendement_fonds_euros_pct", "solde_livret_a", "verse_pea", "tmi_pct",
        "tmi_retraite_pct", "statut", "couple",
    ),
    "assurance_vie": (
        "valeur_initiale", "primes_initiales", "anciennete_initiale_ans", "versement_mensuel",
        "duree_ans", "part_unites_compte_pct", "rendement_fonds_euros_pct",
        "rendement_unites_compte_pct", "frais_entree_pct", "frais_gestion_fonds_euros_pct",
        "frais_gestion_unites_compte_pct", "mode_rachat", "rachat_annuel", "couple",
        "revenu_imposable", "situation",
    ),
    "diagnostic_prevoyance": (
        "statut", "caisse_liberale", "fonction_publique", "annee_naissance",
        "revenu_net_annuel", "revenu_brut_annuel", "situation_couple", "revenu_net_conjoint",
        "enfants_a_charge", "age_plus_jeune_enfant", "capital_restant_du",
        "capital_assure_deces", "capital_deces_contrats", "ij_contrats_jour",
        "rente_invalidite_contrats", "besoin_arret_mensuel", "besoin_deces_capital",
    ),
    "diagnostic_succession": (
        "statut", "regime_matrimonial", "age_client", "age_conjoint", "enfants_communs",
        "enfants_client_autre_union", "enfants_conjoint_autre_union", "biens_communs",
        "biens_propres_client", "biens_propres_conjoint", "residence_principale",
        "donation_entre_epoux", "option_conjoint", "av_client_avant_70", "av_client_apres_70",
        "av_conjoint_avant_70", "av_conjoint_apres_70", "clause_beneficiaire",
        "donations_client_par_enfant", "donations_conjoint_par_enfant", "ordre_deces",
    ),
    "ifi": (
        "annee", "patrimoine_net_taxable", "residence_principale", "autres_biens", "scpi_opci",
        "parts_societes", "uc_immobilieres", "biens_professionnels", "dettes", "dons",
    ),
}


def essentiels(cle: str) -> tuple[str, ...]:
    """Les champs qu'un calculateur montre d'office ; vide : il les montre tous."""
    return ESSENTIELS_DU_CALCULATEUR.get(cle, ())


def cles_calculateurs() -> tuple[str, ...]:
    """Les clés du catalogue, dans l'ordre des cartes."""
    return tuple(c.cle for c in CALCULATEURS)


def info_calculateur(cle: str | None) -> CalculateurInfo | None:
    """La fiche d'une clé, ou None : une clé inconnue ne se corrige pas, elle se refuse."""
    if cle is None:
        return None
    for c in CALCULATEURS:
        if c.cle == cle:
            return c
    return None
