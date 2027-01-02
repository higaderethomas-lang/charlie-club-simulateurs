"""Le détail du patrimoine : chaque bien, crédit, contrat, société et donation, avec ses dates.

Les totaux de la fiche restent possibles. Un total laissé vide se déduit des éléments décrits.
"""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .champs_v1 import ChampV1, Choix, _choix

LES_DEUX, CLIENT, CONJOINT = "Les deux", "Client", "Conjoint"
_QUI = _choix(CLIENT, CONJOINT, LES_DEUX)
_UNE_PERSONNE = _choix(CLIENT, CONJOINT)
# Un texte à soi, deux clients n'ont pas les mêmes mots.
_NOM = ChampV1(cle="nom", libelle="Nom", genre="texte", groupe="", aide="Pour le reconnaître : une ville, une banque.")

PRINCIPALE, SECONDAIRE, NUE, MEUBLEE, SCPI = (
    "Résidence principale", "Résidence secondaire", "Location nue", "Location meublée", "Parts de SCPI")
VIE, PER, PEA, TITRES = "Assurance-vie", "PER", "PEA", "Compte-titres"
LIVRET_A, LDDS, LEP, COMPTE = "Livret A", "LDDS", "LEP", "Compte ou autre livret"
LIQUIDES = (LIVRET_A, LDDS, LEP, COMPTE)
EPARGNE_SALARIALE = "Épargne salariale"


def _montant(cle: str, libelle: str, aide: str = "", **reste) -> ChampV1:
    return ChampV1(cle=cle, libelle=libelle, genre="nombre", groupe="", aide=aide, **{"minimum": 0, **reste})


def _taux(cle: str, libelle: str, maximum: float, aide: str = "") -> ChampV1:
    # Le pas dit à l'écran que ce nombre n'est pas en euros.
    return _montant(cle, libelle, aide, maximum=maximum, pas=0.01)


def _date(cle: str, libelle: str, *, passe: bool = True, aide: str = "") -> ChampV1:
    return ChampV1(cle=cle, libelle=libelle, genre="date", groupe="", passe=passe, aide=aide)


def _liste(cle: str, libelle: str, choix: tuple[Choix, ...], aide: str = "") -> ChampV1:
    return ChampV1(cle=cle, libelle=libelle, genre="choix", groupe="", choix=choix, aide=aide)


class GenreElement(BaseModel):
    """Une sorte d'élément, et les champs qui le décrivent."""

    model_config = ConfigDict(frozen=True)

    cle: str
    nom: str
    pluriel: str
    ajouter: str = Field(description="Le texte du bouton.")
    titre: str = Field(description="Le champ qui nomme l'élément dans une liste.")
    essentiel: str = Field(description="Le champ sans lequel l'élément ne compte pas.")
    champs: tuple[ChampV1, ...]


_GENRES = (
    GenreElement(
        cle="bien", nom="Bien immobilier", pluriel="Biens immobiliers", ajouter="Ajouter un bien",
        titre="usage", essentiel="valeur", champs=(
            _liste("usage", "Usage", _choix(PRINCIPALE, SECONDAIRE, NUE, MEUBLEE, SCPI, "Local professionnel", "Terrain")),
            _NOM,
            _montant("valeur", "Valeur aujourd'hui", "Pour la part du foyer, sans retirer l'emprunt."),
            _date("achat", "Date d'achat"),
            _montant("prix_achat", "Prix d'achat", "Hors frais de notaire."),
            _montant("loyers", "Loyers par an", "Encaissés, hors charges du locataire."),
            _montant("charges", "Charges par an", "Taxe foncière, copropriété, gestion, assurance, entretien et intérêts."),
            _montant("travaux", "Travaux prévus", "Entretien et amélioration, déductibles des loyers."),
            _liste("qui", "Propriétaire", _QUI),
        )),
    GenreElement(
        cle="credit", nom="Crédit", pluriel="Crédits", ajouter="Ajouter un crédit",
        titre="objet", essentiel="capital", champs=(
            _liste("objet", "Objet", _choix(PRINCIPALE, "Investissement locatif", "Consommation", "Autre")),
            _NOM,
            _montant("capital", "Capital restant dû"),
            _taux("taux", "Taux hors assurance (%)", 25),
            _montant("mensualite", "Mensualité hors assurance"),
            _date("fin", "Dernière échéance", passe=False),
            _montant("assurance", "Assurance par mois"),
            _taux("quotite_client", "Part assurée du client (%)", 100),
            _taux("quotite_conjoint", "Part assurée du conjoint (%)", 100),
        )),
    GenreElement(
        cle="contrat", nom="Épargne ou contrat", pluriel="Épargne et contrats", ajouter="Ajouter un contrat",
        titre="type", essentiel="valeur", champs=(
            _liste("type", "Type", _choix(VIE, PER, PEA, TITRES, LIVRET_A, LDDS, LEP, COMPTE, EPARGNE_SALARIALE, "PEL ou CEL")),
            _NOM,
            _montant("valeur", "Valeur aujourd'hui"),
            _date("ouverture", "Date d'ouverture"),
            _montant("versements", "Total versé", "Les versements, moins ce qui a déjà été retiré."),
            _liste("qui", "Titulaire", _UNE_PERSONNE),
            _liste("clause", "Bénéficiaires au décès", _choix(
                "Conjoint, puis enfants", "Enfants", "Clause démembrée", "Autre personne", "À vérifier"),
                "Pour une assurance-vie ou un PER assurance."),
        )),
    GenreElement(
        cle="prevoyance", nom="Contrat de prévoyance", pluriel="Prévoyance", ajouter="Ajouter une prévoyance",
        titre="qui", essentiel="qui", champs=(
            _liste("qui", "Assuré", _UNE_PERSONNE),
            _NOM,
            _montant("capital_deces", "Capital en cas de décès"),
            _montant("ij", "Indemnité par jour d'arrêt"),
            ChampV1(cle="franchise", libelle="Franchise (jours)", genre="entier", groupe="", minimum=0, maximum=365),
            _montant("rente_invalidite", "Rente d'invalidité par an"),
        )),
    GenreElement(
        cle="societe", nom="Société", pluriel="Sociétés", ajouter="Ajouter une société",
        titre="nom", essentiel="valeur", champs=(
            _NOM,
            _liste("activite", "Activité", _choix("Commerciale, artisanale ou industrielle", "Libérale", "Holding", "Immobilière")),
            _montant("valeur", "Valeur de la part détenue"),
            _taux("detention", "Part du capital détenue (%)", 100),
            _montant("prix_revient", "Prix payé pour les titres", "Le capital apporté si vous l'avez créée."),
            _montant("tresorerie", "Trésorerie de la société"),
            _montant("besoin", "Trésorerie utile à l'activité"),
            _montant("resultat", "Résultat par an avant votre rémunération", minimum=-1_000_000_000),
            _montant("remuneration", "Coût de votre rémunération par an", "Cotisations comprises."),
            _liste("qui", "Associé", _UNE_PERSONNE),
            ChampV1(cle="salaries", libelle="Nombre de salariés", genre="entier", groupe="", minimum=0, maximum=100_000),
            _date("cession", "Vente envisagée le", passe=False),
        )),
    GenreElement(
        cle="donation", nom="Donation déjà faite", pluriel="Donations déjà faites", ajouter="Ajouter une donation",
        titre="date", essentiel="montant", champs=(
            _date("date", "Date"),
            _montant("montant", "Montant reçu par chaque enfant"),
            _liste("qui", "Donateur", _QUI, "Les deux : chaque parent a donné la moitié."),
            _montant("don_argent", "Dont don d'argent exonéré", "La part déclarée au titre des dons familiaux de sommes d'argent."),
        )),
)
GENRES: dict[str, GenreElement] = {g.cle: g for g in _GENRES}

# Les totaux de la fiche que les éléments savent donner.
_TOTAUX = {
    "patrimoine_immobilier": lambda e: e.genre == "bien",
    "patrimoine_financier": lambda e: e.genre == "contrat",
    "patrimoine_liquidites": lambda e: e.genre == "contrat" and e.lire("type") in LIQUIDES,
    "patrimoine_professionnel": lambda e: e.genre == "societe",
    "dettes": lambda e: e.genre == "credit",
}


class Element(BaseModel):
    """Un bien, un crédit, un contrat, une société ou une donation du client."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[0-9a-f]{32}$")
    genre: str
    valeurs: dict[str, str | float | int | bool | None] = Field(default_factory=dict)

    def lire(self, cle: str) -> Any:
        v = self.valeurs.get(cle)
        return None if v == "" else v

    def montant(self, cle: str) -> float:
        return float(self.lire(cle) or 0)

    def jour(self, cle: str) -> date | None:
        v = self.lire(cle)
        return date.fromisoformat(v) if v else None

    @property
    def nom(self) -> str:
        genre = GENRES[self.genre]
        titre = self.lire(genre.titre)
        propre = self.lire("nom")
        if self.genre in ("societe", "donation", "prevoyance"):
            return str(propre or genre.nom)
        return " ".join(str(x) for x in (titre or genre.nom, propre and f"({propre})") if x)

    @property
    def total(self) -> float:
        return self.montant("capital" if self.genre == "credit" else "valeur")


def verifier_element(e: Element, *, jour: date | None = None) -> None:
    """Lève `ValueError`, en français, si une valeur ne convient pas."""
    from .fiche_v1 import verifier_valeur  # la fiche importe ce module

    genre = GENRES.get(e.genre)
    if genre is None:
        raise ValueError(f"sorte d'élément inconnue : {e.genre[:60]}")
    champs = {c.cle: c for c in genre.champs}
    for cle, valeur in e.valeurs.items():
        if cle not in champs:
            raise ValueError(f"champ inconnu : {cle[:60]}")
        verifier_valeur(champs[cle], valeur, jour=jour)


def totaux(elements: list[Element]) -> dict[str, float]:
    """Les totaux que ces éléments donnent. Un total sans aucun élément chiffré n'y est pas."""
    sortie = {}
    for cle, compte in _TOTAUX.items():
        montants = [e.total for e in elements if compte(e) and e.lire("capital" if e.genre == "credit" else "valeur") is not None]
        if montants:
            sortie[cle] = round(sum(montants), 2)
    if "patrimoine_financier" in sortie:
        sortie.setdefault("patrimoine_liquidites", 0.0)
    return sortie
