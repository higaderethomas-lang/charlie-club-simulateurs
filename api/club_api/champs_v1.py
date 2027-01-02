"""Les champs de la fiche client simplifiée : ce que le formulaire affiche et ce que l'IA cherche.

`chemin_fiche_client` dit où la valeur se range dans la fiche complète du moteur, que le
préremplissage lit. Un champ sans `alimente` reste une information : aucun calculateur ne le reprend.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from calculateurs_charlie.texte.regimes_matrimoniaux import REGIMES

Genre = Literal["texte", "date", "nombre", "entier", "booleen", "choix"]

NOMBRE_D_ENFANTS_DATES = 6


class Choix(BaseModel):
    model_config = ConfigDict(frozen=True)

    valeur: str
    libelle: str


class ChampV1(BaseModel):
    """Un champ de la fiche : son nom, son genre, ses bornes et sa place dans la fiche du moteur."""

    model_config = ConfigDict(frozen=True)

    cle: str
    libelle: str
    genre: Genre
    groupe: str
    chemin_fiche_client: str | None = None
    alimente: bool = True
    aide: str = ""
    choix: tuple[Choix, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    # La valeur est un multiple de ce pas.
    pas: float | None = None
    # Une date ou une année déjà passée : une naissance, des revenus perçus.
    passe: bool = False
    # Expression régulière que le texte entier doit suivre.
    motif: str | None = None
    # Faux : un choix ou un projet du client, qu'aucun document ne porte. L'IA ne le cherche pas.
    lu: bool = True


def _choix(*valeurs: str) -> tuple[Choix, ...]:
    return tuple(Choix(valeur=v, libelle=v) for v in valeurs)


_CIVILITES = _choix("Mme", "M.")
_STATUTS = _choix(
    "Salarié(e)", "Fonctionnaire", "Travailleur non salarié (TNS)", "Profession libérale",
    "Chef d'entreprise", "Retraité(e)", "Étudiant(e)", "Sans activité professionnelle",
)

_IDENTITE = "Identité"
_FAMILLE = "Situation familiale"
_CONJOINT = "Conjoint"
_ENFANTS = "Enfants"
_FOYER = "Foyer fiscal"
_REVENUS = "Revenus de l'année"
_PRO = "Situation professionnelle"
_PATRIMOINE = "Patrimoine"
_PROJET = "Profil et horizon"
_PRECAUTIONS = "Volontés et projets"

_AIDE_SALAIRES = (
    "Montant annuel net imposable de l'avis d'imposition, avant la déduction de 10 % : ni le salaire "
    "brut, ni le net versé."
)
_AIDE_PENSIONS = (
    "Montant annuel imposable de l'avis d'imposition, avant la déduction de 10 % : ni la pension "
    "brute, ni le net versé."
)
_AIDE_CONJOINT = "Repris pour un couple marié ou pacsé, qui déclare ses revenus ensemble."


def _montant(cle: str, libelle: str, groupe: str, chemin: str | None, **reste) -> ChampV1:
    return ChampV1(
        cle=cle, libelle=libelle, genre="nombre", groupe=groupe, chemin_fiche_client=chemin,
        **{"minimum": 0, **reste},
    )


_CHAMPS = (
    ChampV1(cle="civilite", libelle="Civilité", genre="choix", groupe=_IDENTITE,
            chemin_fiche_client="personne_1.civilite", choix=_CIVILITES,
            aide="Une mère a des trimestres de retraite en plus pour ses enfants."),
    ChampV1(cle="date_naissance", libelle="Date de naissance", genre="date", groupe=_IDENTITE,
            chemin_fiche_client="personne_1.date_naissance", passe=True),
    ChampV1(cle="code_postal", libelle="Code postal du domicile", genre="texte", groupe=_IDENTITE,
            chemin_fiche_client="personne_1.code_postal", motif=r"[0-9]{5}",
            aide="Donne le département des frais de notaire et l'abattement d'outre-mer."),

    ChampV1(cle="situation_familiale", libelle="Situation familiale", genre="choix", groupe=_FAMILLE,
            chemin_fiche_client="situation_familiale.situation_matrimoniale",
            choix=_choix("Célibataire", "Marié(e)", "Pacsé(e)", "Union libre", "Divorcé(e)",
                         "Séparé(e)", "Veuf(ve)")),
    ChampV1(cle="regime_matrimonial", libelle="Régime matrimonial", genre="choix", groupe=_FAMILLE,
            chemin_fiche_client="situation_familiale.regime_matrimonial", choix=_choix(*REGIMES),
            aide="Repris au diagnostic de succession pour un couple marié."),

    ChampV1(cle="conjoint_date_naissance", libelle="Date de naissance du conjoint", genre="date",
            groupe=_CONJOINT, chemin_fiche_client="personne_2.date_naissance", passe=True),

    ChampV1(cle="nombre_enfants", libelle="Nombre total d'enfants", genre="entier", groupe=_ENFANTS,
            chemin_fiche_client="situation_familiale.nombre_enfants", minimum=0, maximum=20,
            aide="Tous les enfants, à charge ou non : ils comptent pour la succession et la retraite."),
    ChampV1(cle="enfants_a_charge", libelle="Enfants à charge", genre="entier", groupe=_ENFANTS,
            chemin_fiche_client="situation_familiale.personnes_a_charge", minimum=0, maximum=20,
            aide="Ceux que compte l'avis d'imposition."),
    *(
        ChampV1(cle=f"enfant_{i}_date_naissance", libelle=f"Enfant à charge {i} : date de naissance",
                genre="date", groupe=_ENFANTS, passe=True,
                chemin_fiche_client="situation_familiale.enfants[].date_naissance",
                aide="Les dates sont reprises quand il y en a une par enfant à charge.")
        for i in range(1, NOMBRE_D_ENFANTS_DATES + 1)
    ),

    ChampV1(cle="annee_revenus", libelle="Année des revenus", genre="entier", groupe=_FOYER,
            chemin_fiche_client="revenus.annee_reference", minimum=2000, passe=True,
            aide="L'année où les revenus ont été perçus, pas celle où l'avis a été reçu."),
    ChampV1(cle="nombre_parts", libelle="Nombre de parts", genre="nombre", groupe=_FOYER,
            chemin_fiche_client="revenus.nombre_parts", minimum=1, maximum=15, pas=0.25,
            aide="Le quotient familial compte par demi-part ou par quart de part."),
    _montant("revenu_imposable", "Revenu net imposable du foyer", _FOYER, "revenus.revenu_imposable"),
    _montant("revenu_fiscal_reference", "Revenu fiscal de référence", _FOYER,
             "revenus.revenu_fiscal_reference"),
    _montant("impot_net", "Impôt sur le revenu net", _FOYER, "revenus.impot_net",
             aide="L'impôt de l'année après réductions et crédits, hors prélèvements sociaux."),
    ChampV1(cle="tmi", libelle="Tranche marginale d'imposition", genre="choix", groupe=_FOYER,
            chemin_fiche_client="revenus.tmi",
            choix=tuple(Choix(valeur=t, libelle=f"{t} %") for t in ("0", "11", "30", "41", "45")),
            aide="Le taux qui s'applique au dernier euro gagné."),

    _montant("plafond_per", "Plafond d'épargne retraite de l'avis", _FOYER, None, alimente=False,
             aide="« Plafond total » du déclarant 1, en dernière page de l'avis : il compte les années passées."),
    _montant("plafond_per_conjoint", "Plafond d'épargne retraite du conjoint", _FOYER, None, alimente=False,
             aide="« Plafond total » du déclarant 2, en dernière page de l'avis."),

    _montant("revenu_salaires", "Salaires nets imposables", _REVENUS, "revenus.salaires_personne_1",
             aide=_AIDE_SALAIRES),
    _montant("revenu_salaires_conjoint", "Salaires nets imposables du conjoint", _REVENUS,
             "revenus.salaires_personne_2", aide=f"{_AIDE_SALAIRES} {_AIDE_CONJOINT}"),
    _montant("revenu_pensions", "Pensions et retraites imposables", _REVENUS,
             "revenus.pensions_personne_1", aide=_AIDE_PENSIONS),
    _montant("revenu_pensions_conjoint", "Pensions et retraites imposables du conjoint", _REVENUS,
             "revenus.pensions_personne_2", aide=f"{_AIDE_PENSIONS} {_AIDE_CONJOINT}"),
    _montant("revenu_independant", "Bénéfices d'indépendant (BIC, BNC, BA)", _REVENUS,
             "revenus.bic_bnc_ba", aide="Le total du foyer, comme sur l'avis d'imposition."),
    _montant("revenu_foncier_net", "Revenus fonciers nets", _REVENUS, "revenus.revenus_fonciers",
             minimum=None,
             aide="Le montant net de l'avis d'imposition, pas les loyers encaissés. Négatif : un déficit."),
    _montant("revenu_capitaux_mobiliers", "Revenus de placements", _REVENUS,
             "revenus.revenus_capitaux_mobiliers", aide="Intérêts et dividendes de l'avis d'imposition."),

    _montant("frais_reels", "Frais professionnels réels", _REVENUS, None, alimente=False, lu=False,
             aide="Trajets, repas et matériel du client sur l'année, s'ils sont connus."),
    _montant("revenu_exceptionnel", "Revenu exceptionnel attendu", _REVENUS, None, alimente=False, lu=False,
             aide="Prime de départ, arriérés : un revenu imposable qui ne reviendra pas."),
    _montant("avantages_fiscaux", "Avantages fiscaux plafonnés de l'année", _REVENUS, None, alimente=False, lu=False,
             aide="Pinel, emploi à domicile, garde d'enfants, FCPI : le total des réductions et crédits plafonnés."),
    _montant("epargne_mensuelle", "Épargne possible par mois", _REVENUS, None, alimente=False, lu=False,
             aide="Ce que le foyer peut mettre de côté sans se priver."),

    ChampV1(cle="statut_professionnel", libelle="Statut professionnel", genre="choix", groupe=_PRO,
            chemin_fiche_client="situation_professionnelle_1.statut", choix=_STATUTS),
    ChampV1(cle="conjoint_statut_professionnel", libelle="Statut professionnel du conjoint",
            genre="choix", groupe=_PRO, chemin_fiche_client="situation_professionnelle_2.statut",
            choix=_STATUTS),
    _montant("pension_estimee", "Pension de retraite estimée, par mois", _PRO, None, alimente=False, lu=False,
             aide="Nette, à l'âge prévu : info-retraite.fr la donne."),
    _montant("pension_estimee_conjoint", "Pension de retraite estimée du conjoint, par mois", _PRO, None,
             alimente=False, lu=False, aide="Nette, à l'âge prévu : info-retraite.fr la donne."),

    # Les totaux de patrimoine n'ont pas de place dans la fiche du moteur, qui tient chaque bien :
    # `fiche_v1` les pose là où un calculateur demande ce total exact.
    _montant("patrimoine_financier", "Patrimoine financier total", _PATRIMOINE, None,
             aide="Livrets et comptes compris."),
    _montant("patrimoine_liquidites", "Dont livrets et comptes", _PATRIMOINE, None,
             aide="La part disponible tout de suite. Sans elle, le total financier ne se répartit pas."),
    _montant("patrimoine_immobilier", "Patrimoine immobilier total", _PATRIMOINE, None,
             aide="Valeur des biens pour la part du foyer, sans retirer les emprunts."),
    _montant("patrimoine_professionnel", "Patrimoine professionnel total", _PATRIMOINE, None,
             aide="Valeur des entreprises et des parts détenues."),
    _montant("dettes", "Dettes totales", _PATRIMOINE, None, alimente=False,
             aide="Pour information : les calculateurs demandent chaque prêt, avec son taux et sa durée."),

    ChampV1(cle="profil_risque", libelle="Profil de risque", genre="choix", groupe=_PROJET,
            alimente=False, choix=(
                Choix(valeur="prudent", libelle="Prudent"),
                Choix(valeur="equilibre", libelle="Équilibré"),
                Choix(valeur="dynamique", libelle="Dynamique"),
                Choix(valeur="offensif", libelle="Offensif"),
            ), aide="Pour information : le rendement d'une simulation reste votre hypothèse."),
    ChampV1(cle="horizon_placement_ans", libelle="Horizon de placement (années)", genre="entier",
            groupe=_PROJET, chemin_fiche_client="recueil_declaratif.horizon_placement",
            minimum=1, maximum=100),

    ChampV1(cle="enfants_autre_union", libelle="Enfants d'une autre union", genre="entier", groupe=_PRECAUTIONS,
            alimente=False, lu=False, minimum=0, maximum=20,
            aide="Ceux qui ne sont pas les enfants des deux membres du couple."),
    ChampV1(cle="petits_enfants", libelle="Petits-enfants", genre="entier", groupe=_PRECAUTIONS,
            alimente=False, lu=False, minimum=0, maximum=50),
    *(
        ChampV1(cle=cle, libelle=libelle, genre="booleen", groupe=_PRECAUTIONS, alimente=False, lu=False)
        for cle, libelle in (
            ("testament", "Testament rédigé"),
            ("donation_entre_epoux", "Donation entre époux signée"),
            ("mandat_protection", "Mandat de protection future signé"),
        )
    ),
)

CHAMPS_V1: dict[str, ChampV1] = {c.cle: c for c in _CHAMPS}
# Ceux qu'un document peut porter, et que l'IA cherche.
CHAMPS_LUS: dict[str, ChampV1] = {cle: c for cle, c in CHAMPS_V1.items() if c.lu}
