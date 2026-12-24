"""Le budget du foyer, poste par poste : ce qui reste pour vivre, ce qui peut s'épargner.

AUCUN BARÈME, AUCUNE HYPOTHÈSE. Des montants MENSUELS déclarés, additionnés. Une dépense annuelle
se ramène au mois en la divisant par douze, à la saisie. Les seuls repères sont des constantes
nommées, avec leur source.

DÉFINITIONS :

- DÉPENSES CONTRAINTES : celles que le foyer ne peut pas arbitrer d'un mois sur l'autre. Impôts,
  logement, énergie, assurances, abonnements, crédits, pensions versées, scolarité. C'est la
  notion de dépenses « pré-engagées » de la statistique publique, étendue aux impôts et aux
  remboursements de crédit.
- RESTE À VIVRE : revenus moins dépenses contraintes. Ce qui finance l'alimentation, les
  transports, les loisirs, et l'épargne.
- CAPACITÉ D'ÉPARGNE : revenus moins TOUTES les dépenses. Ce que le foyer peut mettre de côté
  chaque mois, qu'il le fasse ou non.
- ÉPARGNE PROGRAMMÉE : ce qu'il met réellement de côté (versements en place).
- DISPONIBLE RÉSIDUEL : capacité d'épargne moins épargne programmée. Positif, c'est une capacité
  inutilisée ; négatif, le foyer épargne plus qu'il ne dégage, donc il puise ailleurs ou le budget
  déclaré est incomplet.
- TAUX D'ENDETTEMENT : charges de crédit, assurance comprise, rapportées au revenu annuel du foyer
  quand il est donné en repère, sinon aux revenus du budget. Le repère de 35 % est celui du Haut
  Conseil de stabilité financière pour l'octroi d'un crédit immobilier ; il s'y calcule sur les
  revenus avant impôt, comme ici.

LES REVENUS DU BUDGET NE SONT PAS LE REVENU BRUT GLOBAL DE L'AVIS, net de l'abattement de 10 % sur
les salaires et des charges foncières : ce sont des revenus encaissés. Le TAUX D'ENDETTEMENT se
calcule sur le revenu du foyer (`fiscalite.revenu_du_foyer`) dès que l'appelant le donne
(`revenu_annuel_foyer`).

UN POSTE VIDE N'EST PAS UN POSTE À ZÉRO. Le moteur additionne ce qu'on lui déclare et COMPTE les
postes renseignés par bloc : un budget de vie courante à un seul poste rempli donne une capacité
d'épargne flatteuse, et la lecture le dit.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.fiscalite.revenu_du_foyer import taux_d_endettement_pct
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

# Repère du Haut Conseil de stabilité financière (décision D-HCSF-2021-7) : taux
# d'effort maximal à l'octroi d'un crédit immobilier, assurance comprise.
REPERE_ENDETTEMENT_PCT = 35.0
# Épargne de précaution : « 2 à 6 mois de revenus ». Le repère se compte en mois de REVENUS, pas
# de dépenses.
PRECAUTION_MOIS_BAS = 2.0
PRECAUTION_MOIS_HAUT = 6.0

# Les blocs, dans l'ordre d'affichage.
BLOCS: tuple[tuple[str, str], ...] = (
    ("revenus", "Revenus encaissés"),
    ("fiscalite_logement", "Fiscalité et logement"),
    ("vie_courante", "Vie courante et famille"),
    ("vehicules_engagements", "Véhicules, crédits et engagements"),
    ("epargne", "Épargne et projets"),
)
LIBELLE_BLOC = dict(BLOCS)
BLOCS_DE_DEPENSES = ("fiscalite_logement", "vie_courante", "vehicules_engagements")


@dataclass(frozen=True)
class Poste:
    cle: str
    libelle: str
    bloc: str
    # Dépense que le foyer ne peut pas arbitrer d'un mois sur l'autre.
    contraint: bool = False
    # Remboursement d'emprunt : il entre au taux d'endettement.
    credit: bool = False


# La grille standard. Montants mensuels nets, encaissés ou payés.
GRILLE_STANDARD: tuple[Poste, ...] = (
    # --- Revenus
    Poste("salaires", "Salaires et traitements nets", "revenus"),
    Poste("revenus_professionnels", "Rémunération du dirigeant, revenus professionnels", "revenus"),
    Poste("pensions_retraite", "Pensions de retraite et rentes", "revenus"),
    # LES LOYERS ENCAISSÉS, pas le revenu foncier net : la taxe foncière, les charges de
    # copropriété et l'échéance du crédit locatif ont leurs propres postes de dépense.
    Poste("revenus_fonciers", "Loyers encaissés (revenus fonciers)", "revenus"),
    Poste("pensions_recues", "Pensions alimentaires reçues", "revenus"),
    Poste("prestations_sociales", "Allocations et prestations sociales", "revenus"),
    Poste("revenus_financiers", "Revenus financiers réguliers", "revenus"),
    Poste("autres_revenus", "Autres revenus récurrents", "revenus"),
    # --- Fiscalité et logement
    Poste("impot_revenu", "Impôt sur le revenu", "fiscalite_logement", contraint=True),
    Poste("ifi", "Impôt sur la fortune immobilière", "fiscalite_logement", contraint=True),
    Poste("taxe_fonciere", "Taxes foncières", "fiscalite_logement", contraint=True),
    Poste(
        "taxe_habitation",
        "Taxe d'habitation des résidences secondaires",
        "fiscalite_logement",
        contraint=True,
    ),
    Poste("loyer", "Loyer de la résidence principale", "fiscalite_logement", contraint=True),
    Poste(
        "credit_residence_principale",
        "Crédit de la résidence principale",
        "fiscalite_logement",
        contraint=True,
        credit=True,
    ),
    Poste(
        "charges_copropriete",
        "Charges de copropriété, entretien courant",
        "fiscalite_logement",
        contraint=True,
    ),
    Poste("energie", "Électricité, gaz", "fiscalite_logement", contraint=True),
    Poste("eau", "Eau", "fiscalite_logement", contraint=True),
    Poste("assurance_habitation", "Assurance habitation", "fiscalite_logement", contraint=True),
    Poste("travaux_logement", "Travaux et entretien du logement", "fiscalite_logement"),
    # --- Vie courante et famille
    Poste("alimentation", "Alimentation et produits courants", "vie_courante"),
    Poste("telecoms", "Téléphonie et Internet", "vie_courante", contraint=True),
    Poste("abonnements", "Abonnements médias et services numériques", "vie_courante", contraint=True),
    Poste("sante", "Complémentaire santé et dépenses médicales", "vie_courante", contraint=True),
    Poste("scolarite_garde", "Scolarité, garde d'enfants, études", "vie_courante", contraint=True),
    Poste("pension_versee", "Pension alimentaire versée", "vie_courante", contraint=True),
    Poste("aide_domicile", "Aide à domicile, soutien familial", "vie_courante"),
    Poste("habillement", "Habillement et soins personnels", "vie_courante"),
    Poste("loisirs", "Sports, loisirs et sorties", "vie_courante"),
    Poste("vacances", "Vacances et voyages", "vie_courante"),
    Poste("dons_cadeaux", "Dons, cadeaux, dépenses familiales", "vie_courante"),
    Poste("autres_depenses", "Autres dépenses courantes", "vie_courante"),
    # --- Véhicules, crédits et engagements
    Poste(
        "credit_vehicule",
        "Crédits ou locations de véhicules",
        "vehicules_engagements",
        contraint=True,
        credit=True,
    ),
    Poste("assurance_auto", "Assurances automobiles", "vehicules_engagements", contraint=True),
    Poste("carburant", "Carburant, recharge", "vehicules_engagements"),
    Poste("entretien_vehicule", "Entretien, réparations, stationnement", "vehicules_engagements"),
    Poste(
        "credit_immobilier_locatif",
        "Crédits immobiliers locatifs ou de résidence secondaire",
        "vehicules_engagements",
        contraint=True,
        credit=True,
    ),
    Poste(
        "credit_consommation",
        "Crédits à la consommation",
        "vehicules_engagements",
        contraint=True,
        credit=True,
    ),
    Poste(
        "autres_emprunts",
        "Autres emprunts ou dettes",
        "vehicules_engagements",
        contraint=True,
        credit=True,
    ),
    Poste(
        "autres_engagements",
        "Cautions, rentes, engagements récurrents",
        "vehicules_engagements",
        contraint=True,
    ),
    # --- Épargne et projets
    Poste("epargne_livrets", "Versements sur livrets et placements", "epargne"),
    Poste("epargne_assurance_vie", "Assurance-vie, contrat de capitalisation", "epargne"),
    Poste("epargne_retraite", "PER, épargne retraite", "epargne"),
    Poste("epargne_salariale", "Épargne salariale", "epargne"),
    Poste("epargne_enfants", "Épargne dédiée aux enfants", "epargne"),
    Poste("provision_travaux", "Provision pour travaux ou dépenses exceptionnelles", "epargne"),
    Poste("autres_projets", "Autres projets et épargne régulière", "epargne"),
)


def _exiger_grille_coherente(grille: tuple[Poste, ...]) -> tuple[Poste, ...]:
    """Une clé en double ou un bloc inconnu fausserait un total en silence : la grille est vérifiée
    au chargement.
    """
    vues: set[str] = set()
    for poste in grille:
        if poste.cle in vues:
            raise ValueError(f"Grille de budget : la clé « {poste.cle} » est en double.")
        vues.add(poste.cle)
        if poste.bloc not in LIBELLE_BLOC:
            raise ValueError(f"Grille de budget : bloc inconnu « {poste.bloc} ».")
        if poste.credit and not poste.contraint:
            raise ValueError(
                f"Grille de budget : « {poste.cle} » est un crédit, donc une dépense contrainte."
            )
        if (poste.contraint or poste.credit) and poste.bloc not in BLOCS_DE_DEPENSES:
            raise ValueError(
                f"Grille de budget : « {poste.cle} » est contraint hors d'un bloc de dépenses."
            )
    return grille


_exiger_grille_coherente(GRILLE_STANDARD)


@dataclass(frozen=True)
class LigneBudget:
    cle: str
    libelle: str
    montant: float


@dataclass(frozen=True)
class BlocBudget:
    cle: str
    libelle: str
    total: float
    # Part des revenus, en pourcentage. Pour le bloc des revenus : 100.
    part_des_revenus_pct: float
    lignes: tuple[LigneBudget, ...]
    postes_renseignes: int
    postes_de_la_grille: int


@dataclass(frozen=True)
class ResultatBudget:
    revenus: float
    depenses: float
    depenses_contraintes: float
    depenses_courantes: float
    reste_a_vivre: float
    capacite_epargne: float
    epargne_programmee: float
    disponible_residuel: float
    # L'épargne PROGRAMMÉE rapportée aux revenus, ou None quand aucun poste d'épargne n'est
    # déclaré : un poste vide n'est pas un poste à zéro.
    taux_epargne_pct: float | None
    taux_capacite_epargne_pct: float
    charges_credit: float
    # None quand aucun poste de crédit n'est déclaré : un poste vide n'est pas un crédit nul.
    taux_endettement_pct: float | None
    depasse_repere_endettement: bool
    blocs: tuple[BlocBudget, ...]
    # None tant que l'entrée correspondante n'est pas déclarée.
    personnes_foyer: int | None
    reste_a_vivre_par_personne: float | None
    epargne_disponible: float | None
    precaution_mois: float | None
    # L'ASSIETTE DU TAUX D'ENDETTEMENT, sur l'année : le revenu annuel du foyer donné en repère,
    # sinon les revenus du budget ramenés à l'année.
    assiette_endettement: float = 0.0
    assiette_du_foyer: bool = False


def cles_de_la_grille(grille: tuple[Poste, ...] = GRILLE_STANDARD) -> tuple[str, ...]:
    return tuple(p.cle for p in grille)

def calculer_budget(
    montants: dict[str, float | None] | None,
    *,
    personnes_foyer: int | None = None,
    epargne_disponible: float | None = None,
    revenu_annuel_foyer: float | None = None,
    grille: tuple[Poste, ...] = GRILLE_STANDARD,
) -> ResultatBudget | None:
    """Le budget mensuel du foyer, ou None quand il n'y a rien à conclure.

    `montants` porte un montant MENSUEL par clé de poste. Une clé hors grille est un refus (un
    poste mal nommé serait ignoré en silence et fausserait tout le reste), comme un montant
    négatif. Sans aucun revenu déclaré, aucun taux ne se calcule : None. `revenu_annuel_foyer` :
    le revenu annuel du foyer, assiette du taux d'endettement quand il est donné (positif, sinon
    refus).
    """
    if not montants:
        return None
    connus = {p.cle: p for p in grille}
    declares: dict[str, float] = {}
    for cle, montant in montants.items():
        if cle not in connus:
            return None
        if montant is None:
            continue
        if isinstance(montant, bool) or not isinstance(montant, (int, float)):
            return None
        if montant < 0:
            return None
        declares[cle] = float(montant)
    if personnes_foyer is not None and personnes_foyer <= 0:
        return None
    if epargne_disponible is not None and epargne_disponible < 0:
        return None
    if revenu_annuel_foyer is not None and revenu_annuel_foyer <= 0:
        return None

    def total(filtre) -> float:
        return sum(declares.get(p.cle, 0.0) for p in grille if filtre(p))

    revenus = total(lambda p: p.bloc == "revenus")
    if revenus <= 0:
        return None
    depenses = total(lambda p: p.bloc in BLOCS_DE_DEPENSES)
    contraintes = total(lambda p: p.contraint)
    charges_credit = total(lambda p: p.credit)
    epargne = total(lambda p: p.bloc == "epargne")

    reste_a_vivre = revenus - contraintes
    capacite = revenus - depenses
    residuel = capacite - epargne
    # Le taux d'endettement se calcule sur le revenu annuel du foyer dès qu'il est donné, sinon
    # sur les revenus du budget.
    assiette = revenu_annuel_foyer if revenu_annuel_foyer is not None else revenus * 12.0
    # UN POSTE DE CRÉDIT VIDE N'EST PAS UN CRÉDIT NUL : sans aucun poste de crédit déclaré, le
    # taux est inconnu, pas 0 %. Un poste saisi à zéro, lui, est une réponse.
    credit_declare = any(declares.get(p.cle) is not None for p in grille if p.credit)
    taux_endettement = (
        taux_d_endettement_pct(charges_credit * 12.0, assiette) or 0.0 if credit_declare else None
    )

    blocs: list[BlocBudget] = []
    for cle_bloc, libelle in BLOCS:
        postes = [p for p in grille if p.bloc == cle_bloc]
        lignes = tuple(
            LigneBudget(p.cle, p.libelle, round(declares[p.cle], 2))
            for p in postes
            if p.cle in declares
        )
        somme = sum(ligne.montant for ligne in lignes)
        blocs.append(
            BlocBudget(
                cle=cle_bloc,
                libelle=libelle,
                total=round(somme, 2),
                part_des_revenus_pct=float(arrondi_half_up(somme / revenus * 100.0, 1)),
                lignes=lignes,
                postes_renseignes=len(lignes),
                postes_de_la_grille=len(postes),
            )
        )

    # Sans aucun versement déclaré, le taux de l'épargne programmée est inconnu, pas nul. Un poste
    # d'épargne saisi à zéro, lui, est une réponse.
    epargne_declaree = any(declares.get(p.cle) is not None for p in grille if p.bloc == "epargne")

    precaution = None
    if epargne_disponible is not None:
        precaution = float(arrondi_half_up(epargne_disponible / revenus, 1))

    return ResultatBudget(
        revenus=round(revenus, 2),
        depenses=round(depenses, 2),
        depenses_contraintes=round(contraintes, 2),
        depenses_courantes=round(depenses - contraintes, 2),
        reste_a_vivre=round(reste_a_vivre, 2),
        capacite_epargne=round(capacite, 2),
        epargne_programmee=round(epargne, 2),
        disponible_residuel=round(residuel, 2),
        taux_epargne_pct=(
            float(arrondi_half_up(epargne / revenus * 100.0, 1)) if epargne_declaree else None
        ),
        taux_capacite_epargne_pct=float(arrondi_half_up(capacite / revenus * 100.0, 1)),
        charges_credit=round(charges_credit, 2),
        taux_endettement_pct=(
            float(arrondi_half_up(taux_endettement, 1)) if taux_endettement is not None else None
        ),
        depasse_repere_endettement=taux_endettement is not None and taux_endettement > REPERE_ENDETTEMENT_PCT,
        blocs=tuple(blocs),
        personnes_foyer=personnes_foyer,
        reste_a_vivre_par_personne=(
            round(reste_a_vivre / personnes_foyer, 2) if personnes_foyer else None
        ),
        epargne_disponible=(
            round(epargne_disponible, 2) if epargne_disponible is not None else None
        ),
        precaution_mois=precaution,
        assiette_endettement=round(assiette, 2),
        assiette_du_foyer=revenu_annuel_foyer is not None,
    )


def lecture_budget(r: ResultatBudget) -> tuple[str, ...]:
    """Le budget dit en phrases : chaque nombre est une valeur du résultat."""
    lecture = [
        (
            f"Sur {eur(r.revenus)} de revenus mensuels, {eur(r.depenses_contraintes)} "
            f"partent en dépenses contraintes (impôts, logement, assurances, crédits) : "
            f"il reste {eur(r.reste_a_vivre)} pour vivre et épargner."
        ),
    ]
    if r.capacite_epargne >= 0:
        lecture.append(
            f"Une fois la vie courante payée ({eur(r.depenses_courantes)}), le foyer "
            f"dégage {eur(r.capacite_epargne)} par mois, soit "
            f"{pct_fr(r.taux_capacite_epargne_pct)} de ses revenus et "
            f"{eur(r.capacite_epargne * 12.0)} par an."
        )
    else:
        lecture.append(
            f"Les dépenses déclarées ({eur(r.depenses)}) dépassent les revenus de "
            f"{eur(-r.capacite_epargne)} par mois : le foyer puise dans son épargne, "
            "ou un revenu manque au budget."
        )
    if r.epargne_programmee > 0:
        if r.disponible_residuel > 0:
            lecture.append(
                f"Il épargne déjà {eur(r.epargne_programmee)} par mois "
                f"({pct_fr(r.taux_epargne_pct)} des revenus) : {eur(r.disponible_residuel)} "
                "restent disponibles chaque mois sans affectation."
            )
        elif r.disponible_residuel < 0:
            lecture.append(
                f"Il épargne {eur(r.epargne_programmee)} par mois, soit "
                f"{eur(-r.disponible_residuel)} de plus que ce que le budget dégage : "
                "un poste de revenu manque, ou une dépense est surestimée."
            )
        else:
            lecture.append(
                f"Il épargne {eur(r.epargne_programmee)} par mois : toute sa capacité "
                "est affectée."
            )
    elif r.capacite_epargne > 0:
        lecture.append("Aucun versement programmé n'est déclaré : cette capacité est inutilisée.")
    if r.charges_credit > 0:
        assiette = (
            f"du revenu annuel du foyer ({eur(r.assiette_endettement)})"
            if r.assiette_du_foyer
            else "des revenus"
        )
        if r.depasse_repere_endettement:
            lecture.append(
                f"Les remboursements de crédit pèsent {pct_fr(r.taux_endettement_pct)} "
                f"{assiette}, au-dessus du repère de {pct_fr(REPERE_ENDETTEMENT_PCT)} "
                "retenu pour l'octroi d'un crédit immobilier."
            )
        else:
            lecture.append(
                f"Les remboursements de crédit pèsent {pct_fr(r.taux_endettement_pct)} "
                f"{assiette}, sous le repère de {pct_fr(REPERE_ENDETTEMENT_PCT)}."
            )
    if r.precaution_mois is not None:
        if r.precaution_mois < PRECAUTION_MOIS_BAS:
            avis = "sous le repère de deux à six mois"
        elif r.precaution_mois > PRECAUTION_MOIS_HAUT:
            avis = "au-delà du repère de deux à six mois : une part peut être placée"
        else:
            avis = "dans le repère de deux à six mois"
        lecture.append(
            f"L'épargne disponible ({eur(r.epargne_disponible)}) représente "
            f"{str(r.precaution_mois).replace('.', ',')} mois de revenus, {avis}."
        )
    return tuple(lecture)


def postes_peu_renseignes(r: ResultatBudget) -> tuple[str, ...]:
    """Les blocs de dépenses dont moins de la moitié des postes sont remplis : la
    capacité d'épargne qui en sort est un plafond, pas une mesure."""
    return tuple(
        b.libelle
        for b in r.blocs
        if b.cle in BLOCS_DE_DEPENSES and b.postes_renseignes * 2 < b.postes_de_la_grille
    )
