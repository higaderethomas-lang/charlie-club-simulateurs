"""L'API locale : les calculateurs, les fiches clients et la lecture de documents.

Pour la lancer, depuis la racine du dépôt :

    PYTHONPATH=moteur:api uvicorn club_api.main:app --host 127.0.0.1 --port 8765

puis ouvrir http://127.0.0.1:8765/docs : chaque route s'y lit et s'y essaie.

Gardez `--host 127.0.0.1` : l'API n'a pas de mot de passe et sert des données de clients. Elle ne
doit être joignable que depuis ce poste.

Gardez aussi le port 8765, le seul que l'application appelle et que l'API accepte, et un seul
processus, sans `--workers` : le verrou qui protège les fiches ne vaut qu'à l'intérieur d'un processus.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi import Path as Chemin
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi_offline import FastAPIOffline
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError
from starlette.exceptions import HTTPException as ErreurHTTP
from starlette.formparsers import MultiPartParser

from calculateurs_charlie import temoins
from calculateurs_charlie.boite_a_outils.comprehension import comprendre_phrase
from calculateurs_charlie.boite_a_outils.presentation import Comparaison, Graphique, Kpi, Tableau
from calculateurs_charlie.calcul import calculer
from calculateurs_charlie.erreurs import type_et_lieu
from calculateurs_charlie.horloge import aujourd_hui

from . import exemples
from .catalogue import Calculateur, Scalaire, catalogue
from .champs_v1 import CHAMPS_V1, ChampV1
from .a_faire import AFaire, a_faire
from .elements import GENRES, Element, GenreElement
from .explication import Explication, expliquer
from .fiche_v1 import CLE_DE_PISTE, OBJECTIFS, FicheV1, Nom, Objectif, Suivi, ValeurFiche, nouvel_id
from .lecture.detail import LectureDuDetail, lire_le_detail
from .plans import Plans
from .plans import plans as dresser_les_plans
from .fiche_v1 import preremplissage as calculer_preremplissage
from .frise import Frise, FriseImpossible, Hypotheses, RefusDeFrise, frise
from .lecture.fournisseurs import Anthropic, Fournisseur, LectureRefusee, Mistral
from .lecture.lecteur import REPONSE_ILLISIBLE, Lecture, lire
from .lecture.texte import TAILLE_MAX, TROP_LOURD
from .pistes import Examen, Piste, examiner, pistes
from .preparation import Preparation, preparer
from .reglages import NOMS, NomFournisseur, Reglages, ReglagesEnregistres
from .stockage import (
    RACINE_PAR_DEFAUT,
    FicheIllisible,
    FicheIntrouvable,
    IdentifiantInvalide,
    Stockage,
)

VERSION = "1.0.0"
SANS_CLE = "Aucune clé IA : ajoutez-la dans Réglages."
FICHE_PERIMEE = "La fiche a été modifiée entre-temps : relisez-la avant d'enregistrer"
NOMS_DES_IA = {"mistral": "Mistral", "anthropic": "Anthropic"}

# Les seules adresses par lesquelles l'API répond, et les seules pages web qui peuvent l'appeler :
# l'application, et la page /docs de l'API elle-même.
HOTES = ("127.0.0.1:8765", "localhost:8765")
ECRANS = ("http://127.0.0.1:3765", "http://localhost:3765")
ORIGINES = (*ECRANS, *(f"http://{hote}" for hote in HOTES))

# Un envoi porte le document et quelques lignes d'en-tête.
_CORPS_MAX = TAILLE_MAX + 64 * 1024
# Au-delà de cette taille, un document reçu passerait par un fichier temporaire. La limite est
# au-dessus du plus gros document accepté : il reste en mémoire.
MultiPartParser.spool_max_size = _CORPS_MAX + 1

_journal = logging.getLogger(__name__)

FournisseurFactory = Callable[[NomFournisseur, str], Fournisseur]


def fournisseur_par_defaut(nom: NomFournisseur, cle: str) -> Fournisseur:
    return {"mistral": Mistral, "anthropic": Anthropic}[nom](cle)


# --- Ce que les routes reçoivent et rendent


class Erreur(BaseModel):
    """Une demande refusée."""

    detail: str = Field(description="La raison, en français, à montrer telle quelle.")


class Sante(BaseModel):
    statut: str
    version: str


class DemandeDeCalcul(BaseModel):
    """Les réponses du formulaire. Un champ laissé vide ne s'envoie pas."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [
        {"parametres": {"actif_net_partage": 420000, "nature": "divorce_pacs"}}]})

    parametres: dict[str, Any] = Field(
        description="Une valeur par champ, sous la `cle` donnée par `GET /calculateurs`.")


class RefusDeCalcul(BaseModel):
    """Le calcul n'a pas eu lieu : il manque une donnée, ou l'une d'elles ne convient pas."""

    model_config = ConfigDict(extra="forbid")

    calculateur: str
    refus: str = Field(description="La raison, en français, à montrer telle quelle.")


class ResultatDeCalcul(BaseModel):
    """Un résultat prêt à afficher : les montants sont déjà écrits en français."""

    model_config = ConfigDict(extra="forbid")

    calculateur: str
    kpis: list[Kpi] = Field(description="Les chiffres clés.")
    lecture: list[str] = Field(description="Le résultat expliqué en phrases.")
    hypotheses: list[str] = Field(description="Ce que le calcul suppose, et ses références.")
    tableau: Tableau | None = Field(description="Le tableau principal.")
    avertissements: list[str]
    tableaux: list[Tableau] = Field(description="Les tableaux secondaires.")
    graphiques: list[Graphique] = Field(description="Des séries de nombres à dessiner.")
    internes: list[str] = Field(
        description="Parmi les avertissements, ceux qui s'adressent au conseiller seul.")
    comparaison: Comparaison | None


class Phrase(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [
        {"phrase": "Crédit de 300 000 € sur 20 ans à 3,4 %"}]})

    phrase: str = Field(max_length=500)


class Compris(BaseModel):
    """Le calculateur reconnu dans une phrase, et les réponses qu'elle donne."""

    model_config = ConfigDict(from_attributes=True)

    calculateur: str | None = Field(description="Vide si la phrase ne désigne aucun calculateur.")
    parametres: dict[str, Scalaire]
    lancable: bool = Field(description="Vrai si la phrase suffit pour calculer.")
    manquants: list[str] = Field(description="Les champs encore à remplir pour calculer.")
    remarque: str | None = Field(description="Ce que la lecture a déduit de la phrase.")
    candidats: list[Compris] = Field(description="Les calculateurs possibles quand on hésite.")


class ChiffreVerifie(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    libelle: str
    publie: str = Field(description="Le chiffre de la page citée.")
    obtenu: str = Field(description="Le chiffre calculé ici.")
    accord: bool


class ExempleVerifie(BaseModel):
    """Un exemple publié, refait par un calculateur."""

    calculateur: str
    titre: str
    enonce: str
    parametres: dict[str, Scalaire]
    source: str
    url: str
    annee: int
    note: str
    chiffres: list[ChiffreVerifie]


_CHAMPS_EXEMPLE = {
    "date_naissance": {"valeur": "1960-08-30", "statut": "saisie"},
    "revenu_salaires": {"valeur": 120000, "statut": "validee", "source": "avis.pdf, page 1"},
}


class NouveauClient(BaseModel):
    """Un client à créer. Le serveur choisit son identifiant."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, json_schema_extra={
        "examples": [{"nom": "BUFFETT", "prenom": "Warren", "champs": _CHAMPS_EXEMPLE}]})

    nom: Nom
    prenom: Nom
    champs: dict[str, ValeurFiche] = Field(
        default_factory=dict, description="Les valeurs, sous la `cle` donnée par `GET /champs-client`.")
    elements: list[Element] | None = Field(
        default=None, description="Les biens, crédits et contrats, décrits avec les champs de "
        "`GET /elements-client`. Absents d'une modification : ils ne changent pas.")
    objectifs: list[Objectif] | None = Field(
        default=None, description="Ce que veut le client, du plus au moins important. Absents d'une "
        "modification : ils ne changent pas.")


class ClientModifie(NouveauClient):
    """La fiche entière, telle qu'elle doit être après la modification."""

    model_config = ConfigDict(json_schema_extra={
        "examples": [{"nom": "MUNGER", "prenom": "Charlie", "champs": _CHAMPS_EXEMPLE}]})

    suivi: dict[str, Suivi] | None = Field(
        default=None, description="Ignoré : une décision passe par `PUT /clients/{id}/suivi/{piste}`.")
    id: str | None = Field(default=None, description="Ignoré : l'adresse désigne le client.")
    revision: int | None = Field(
        default=None, description="La `revision` de la fiche lue. Si la fiche a changé depuis, la "
        "demande est refusée (409). Sans elle, la fiche est remplacée sans vérification.")


class ChoixDuDetail(BaseModel):
    """De quoi construire le formulaire du détail et celui des objectifs."""

    genres: list[GenreElement]
    objectifs: dict[str, str]


class ListeDesClients(BaseModel):
    clients: list[FicheV1]
    illisibles: list[str] = Field(description="Les fichiers abîmés du dossier `donnees/clients`.")


class Exemple(BaseModel):
    """Un client fictif, prêt à être ajouté."""

    cle: str = Field(description="À donner à `POST /exemples/{cle}`.")
    nom: str
    prenom: str


class ValeurPreremplie(BaseModel):
    """Une valeur de la fiche, reprise dans un champ du calculateur."""

    valeur: Scalaire | None
    detail: str | None = Field(description="D'où vient le chiffre, ou comment il est obtenu.")
    note: str | None = None
    alerte: str | None = Field(default=None, description="Une incohérence de la fiche à corriger.")
    champs: list[str] = Field(description="Les champs de la fiche dont la valeur dépend.")
    origine: str = Field(description="Le document cité, ou la saisie à la main.")
    hypothese: str | None = Field(description="Ce que l'on suppose en reprenant la valeur.")


class ObjetAuChoix(BaseModel):
    """Une personne, un bien ou un prêt à choisir, avec ses valeurs."""

    libelle: str
    valeurs: dict[str, ValeurPreremplie]
    non_repris: dict[str, str] = Field(
        default_factory=dict, description="Ce que la fiche ne donne pas pour lui, avec la raison.")


class Preremplissage(BaseModel):
    """Ce que la fiche pose dans un calculateur. Vide si elle ne pose rien."""

    valeurs: dict[str, ValeurPreremplie] = Field(default_factory=dict)
    non_repris: dict[str, str] = Field(
        default_factory=dict, description="Les champs laissés vides, avec la raison.")
    objets: list[ObjetAuChoix] = Field(default_factory=list)
    objet_libelle: str | None = Field(default=None, description="La question du choix.")


class Conflit(BaseModel):
    """Le document contredit la fiche.

    Une valeur confirmée (`saisie` ou `validee`) reste dans la fiche. Une valeur seulement
    `proposee` par un autre document y est remplacée par la nouvelle.
    """

    cle: str
    libelle: str
    actuelle: ValeurFiche
    proposee: ValeurFiche


class DocumentLu(BaseModel):
    lecture: Lecture = Field(description="Ce que l'IA a lu et que le code a vérifié.")
    fiche: FicheV1 = Field(description="La fiche après l'ajout des valeurs proposées.")
    conflits: list[Conflit]


class EtatDesReglages(BaseModel):
    """Les réglages, sans les clés : l'API dit seulement si elles existent."""

    fournisseur: NomFournisseur
    cle_posee: bool = Field(description="Vrai si le fournisseur choisi a une clé.")
    cles_posees: dict[NomFournisseur, bool]
    cabinet: str = Field(description="Le nom écrit en tête des synthèses. Vide s'il n'est pas donné.")


class NomDuCabinet(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, json_schema_extra={
        "examples": [{"nom": "Cabinet Exemple"}]})

    nom: str = Field(max_length=80, description="Vide, il s'efface.")


class NouveauxReglages(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, json_schema_extra={
        "examples": [{"fournisseur": "mistral", "cle": "votre-cle-mistral"}]})

    fournisseur: NomFournisseur
    cle: SecretStr | None = Field(
        default=None, max_length=500, description="Sans elle, seul le fournisseur change.")


# --- La fusion d'une lecture dans la fiche


def fusionner(fiche: FicheV1, lecture: Lecture) -> tuple[FicheV1, list[Conflit]]:
    """La fiche complétée par les valeurs proposées, extrait compris, et ce qui se contredit.

    Une valeur saisie ou validée ne change jamais. Un champ vidé n'est pas une valeur : il se
    remplit.
    """
    champs, conflits = dict(fiche.champs), []
    for cle, proposee in lecture.valeurs.items():
        proposee = proposee.model_copy(update={"extrait": lecture.extraits.get(cle)})
        actuelle = champs.get(cle)
        remplie = actuelle is not None and actuelle.valeur not in (None, "")
        if not remplie or actuelle.statut == "proposee":
            champs[cle] = proposee
        if remplie and actuelle.valeur != proposee.valeur:
            conflits.append(Conflit(
                cle=cle, libelle=CHAMPS_V1[cle].libelle, actuelle=actuelle, proposee=proposee))
    return fiche.model_copy(update={"champs": champs}), conflits


# --- Les gardes, devant toutes les routes


class AccesLocal:
    """Refuse ce qui ne vient pas du poste.

    Un site malveillant ouvert dans le navigateur peut viser cette API. Il se trahit par l'en-tête
    `Origin`, ou par `Host` s'il a fait pointer son propre nom vers ce poste. CORS ne suffit pas :
    il empêche un site de lire la réponse, pas d'envoyer la demande.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "lifespan":
            hotes = _entetes(scope, b"host")
            origines = _entetes(scope, b"origin")
            if len(hotes) != 1 or hotes[0] not in HOTES:
                motif = f"Adresse refusée : utilisez http://{HOTES[0]}"
            elif len(origines) > 1 or any(o not in ORIGINES for o in origines):
                motif = "Demande refusée : elle vient d'un autre site que l'application"
            else:
                motif = None
            if motif:
                await JSONResponse({"detail": motif}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _entetes(scope, nom: bytes) -> list[str]:
    return [v.decode("latin-1").lower() for n, v in scope["headers"] if n.lower() == nom]


class CorpsLimite:
    """Arrête la réception d'une demande trop lourde, sans attendre la fin."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        recus = 0

        async def recevoir():
            nonlocal recus
            message = await receive()
            recus += len(message.get("body", b""))
            if recus > _CORPS_MAX:
                raise HTTPException(413, TROP_LOURD)
            return message

        await self.app(scope, recevoir if scope["type"] == "http" else receive, send)


class ErreurDiscrete:
    """Une erreur imprévue s'écrit au journal sans son message, qui peut citer un client."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        commencee = False

        async def envoyer(message) -> None:
            nonlocal commencee
            commencee = True
            await send(message)

        try:
            await self.app(scope, receive, envoyer)
        except Exception as e:  # noqa: BLE001
            _journal.error("erreur imprévue : %s", type_et_lieu(e))
            if commencee:
                return
            motif = (
                "Le disque a refusé l'opération : vérifiez l'espace libre et les droits du dossier donnees"
                if isinstance(e, OSError)
                else "Erreur imprévue : le journal de l'API en donne l'endroit"
            )
            await JSONResponse({"detail": motif}, status_code=500)(scope, receive, send)


# --- Les erreurs, en français


def _motif_de_saisie(erreurs) -> str:
    """Les erreurs de saisie en une phrase, sans recopier les valeurs reçues."""
    return " ; ".join(dict.fromkeys(_une_erreur(e) for e in erreurs))


def _une_erreur(e: dict) -> str:
    chemin = [str(x)[:60] for x in e["loc"] if x not in ("body", "path", "query")]
    if "valeur" in chemin:
        chemin = chemin[:chemin.index("valeur") + 1]
    nom = f"« {'.'.join(chemin)} »"
    genre, contexte = e["type"], e.get("ctx", {})
    if genre == "json_invalid":
        return "Le corps de la demande n'est pas du JSON valide"
    if chemin == ["fichier"]:
        return f"{nom} attend un document"
    if genre == "value_error":
        return str(contexte["error"])  # écrit par nos propres vérifications
    if genre == "missing":
        return f"{nom} est obligatoire" if chemin else "Le corps de la demande est vide"
    if genre == "extra_forbidden":
        return f"{nom} n'existe pas"
    if genre == "literal_error":
        return f"{nom} attend {contexte['expected'].replace(' or ', ' ou ')}"
    if genre == "string_too_short":
        return f"{nom} est vide"
    if genre in ("string_too_long", "too_long"):
        return f"{nom} est trop long"
    return f"{nom} n'a pas la forme attendue"


def _repondre_en_francais(app: FastAPI) -> None:
    def rendre(code: int, detail: str) -> JSONResponse:
        return JSONResponse({"detail": detail}, status_code=code)

    @app.exception_handler(RequestValidationError)
    async def saisie(_: Request, e: RequestValidationError):
        return rendre(422, _motif_de_saisie(e.errors()))

    @app.exception_handler(FicheIntrouvable)
    @app.exception_handler(IdentifiantInvalide)
    async def introuvable(_: Request, e: Exception):
        return rendre(404, "Client introuvable")

    @app.exception_handler(FicheIllisible)
    async def illisible(_: Request, e: FicheIllisible):
        return rendre(500, "Fiche illisible : son fichier est abîmé. Remettez une copie ou supprimez-la")

    @app.exception_handler(ErreurHTTP)
    async def http(_: Request, e: ErreurHTTP):
        # Les phrases anglaises du serveur, quand aucune route n'a répondu.
        francais = {
            "Not Found": "Adresse inconnue : voir /docs",
            "Method Not Allowed": "Méthode non prévue à cette adresse : voir /docs",
            "There was an error parsing the body": "Le corps de la demande est illisible",
        }
        return JSONResponse({"detail": francais.get(e.detail, e.detail)},
                            status_code=e.status_code, headers=e.headers)


def _refus(**raisons: str) -> dict:
    """Les refus possibles d'une route, pour la documentation : `_refus(e404="...")`."""
    return {int(code[1:]): {"model": Erreur, "description": raison} for code, raison in raisons.items()}


_CLIENT_INCONNU = "Client introuvable."
_VALEUR_REFUSEE = "Une valeur ne convient pas : `detail` dit laquelle et pourquoi."

_PRESENTATION = """
Trente-six calculateurs patrimoniaux, des fiches clients et la lecture de documents, **sur ce poste**.

Pour brancher votre propre outil :

1. `GET /calculateurs` donne les calculateurs et leurs champs ;
2. `POST /calculateurs/{cle}` lance un calcul ;
3. un refus de calcul est une réponse normale (code 200) avec `refus`. Les autres erreurs portent
   `detail`, une phrase en français.

Un script ou un tableur de ce poste peut appeler l'API. Une page web ne le peut que depuis
l'application (port 3765) ou cette page.
"""

_RUBRIQUES = [
    {"name": "Calculateurs", "description": "Le catalogue et les calculs."},
    {"name": "Clients", "description": "Les fiches, rangées dans `donnees/clients` sur ce poste."},
    {"name": "Exemples", "description": "Trois clients fictifs, pour essayer sans clé ni document."},
    {"name": "Documents", "description": "La lecture d'un document par l'IA choisie."},
    {"name": "Réglages", "description": "L'IA choisie et ses clés."},
    {"name": "État", "description": "L'API répond-elle ?"},
]

IdClient = Annotated[str, Chemin(description="L'identifiant donné à la création du client.")]
CleCalculateur = Annotated[
    str, Chemin(description="La `cle` donnée par `GET /calculateurs`.", examples=["droit_partage"])]


def create_app(
    racine: Path = RACINE_PAR_DEFAUT,
    fournisseur_factory: FournisseurFactory = fournisseur_par_defaut,
) -> FastAPI:
    """L'API. Les tests donnent un dossier provisoire et une IA factice."""
    # FastAPIOffline sert la page /docs avec ses propres fichiers, sans internet.
    app = FastAPIOffline(
        title="Calculateurs du club",
        version=VERSION,
        description=_PRESENTATION,
        openapi_tags=_RUBRIQUES,
        redoc_url=None,
        swagger_ui_parameters={"validatorUrl": None, "defaultModelsExpandDepth": 0},
        responses=_refus(e403="La demande ne vient pas de ce poste ou de l'application."),
    )
    # Le dernier ajouté passe en premier : l'accès se vérifie avant tout le reste.
    app.add_middleware(CorpsLimite)
    app.add_middleware(ErreurDiscrete)
    app.add_middleware(
        CORSMiddleware, allow_origins=ECRANS, allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(AccesLocal)
    _repondre_en_francais(app)

    stockage = Stockage(racine)
    reglages = Reglages(racine)
    # Une seule écriture de fiche à la fois : aucune ne se glisse entre la relecture d'une fiche et
    # l'ajout des valeurs d'un document.
    verrou = threading.Lock()

    def enregistrer(fiche: FicheV1) -> None:
        try:
            stockage.ecrire(fiche)
        except ValidationError as e:
            raise HTTPException(422, _motif_de_saisie(e.errors())) from None

    def composer(identifiant: str, saisie: NouveauClient, avant: FicheV1 | None = None) -> FicheV1:
        """La fiche à écrire. Ce que la demande ne dit pas du détail et des objectifs vient d'`avant`."""
        def garder(cle: str, vide):
            voulu = getattr(saisie, cle)
            return voulu if voulu is not None else getattr(avant, cle) if avant else vide
        try:
            return FicheV1(id=identifiant, nom=saisie.nom, prenom=saisie.prenom, champs=saisie.champs,
                           elements=garder("elements", []), objectifs=garder("objectifs", []),
                           suivi=avant.suivi if avant else {}, revision=1)
        except ValidationError as e:
            raise HTTPException(422, _motif_de_saisie(e.errors())) from None

    def ia(annoncee: NomFournisseur | None) -> Fournisseur:
        """L'IA des réglages, prête à l'emploi. Rien ne part si l'écran en annonçait une autre."""
        choix = reglages.lire()
        if annoncee not in (None, choix.fournisseur):
            raise HTTPException(409, f"L'IA choisie est maintenant {NOMS_DES_IA[choix.fournisseur]} : "
                                     "le document n'a pas été envoyé. Déposez-le de nouveau")
        cle = choix.cles.get(choix.fournisseur)
        if not cle:
            raise HTTPException(409, SANS_CLE)
        return fournisseur_factory(choix.fournisseur, cle)

    def etat(r: ReglagesEnregistres) -> EtatDesReglages:
        posees = {nom: bool(r.cles.get(nom)) for nom in NOMS}
        return EtatDesReglages(
            fournisseur=r.fournisseur, cle_posee=posees[r.fournisseur], cles_posees=posees,
            cabinet=r.cabinet)

    # Les routes sont de simples `def` : une lecture ou un calcul long n'arrête pas les autres.

    @app.get("/calculateurs", tags=["Calculateurs"], summary="Lister les calculateurs",
             response_model=list[Calculateur])
    def lister_les_calculateurs():
        """Les 36 calculateurs et les champs de leur formulaire.

        Les valeurs proposées (`defaut`) suivent la date du jour. Elles ne sont pas ajoutées à un
        calcul : envoyez celles que vous gardez.
        """
        return catalogue(aujourd_hui())

    @app.post("/calculateurs/{cle}", tags=["Calculateurs"], summary="Lancer un calcul",
              response_model=ResultatDeCalcul | RefusDeCalcul,
              responses=_refus(e422="Le corps de la demande est mal formé."))
    def lancer_un_calcul(cle: CleCalculateur, demande: DemandeDeCalcul):
        """Le résultat du calculateur, ou `refus` s'il manque une donnée.

        Un refus se rend en code 200 : c'est une réponse du calculateur, à montrer telle quelle.
        """
        return calculer(cle, demande.parametres)

    @app.post("/comprendre", tags=["Calculateurs"], summary="Lire un calcul écrit en une phrase",
              response_model=Compris, responses=_refus(e422="La phrase est trop longue."))
    def comprendre(demande: Phrase):
        """Le calculateur que la phrase désigne, et les réponses qu'elle contient déjà.

        Sans IA : la phrase est lue sur ce poste, avec des règles écrites à la main.
        """
        return comprendre_phrase(demande.phrase)

    @app.get("/verifications", tags=["Calculateurs"], summary="Refaire les exemples officiels",
             response_model=list[ExempleVerifie])
    def verifier_les_calculateurs():
        """Des exemples chiffrés publiés par l'administration ou la profession, refaits à l'instant."""
        rendus = []
        for v in map(temoins.verifier, temoins.temoins()):
            decrit = {c: getattr(v.temoin, c) for c in ExempleVerifie.model_fields if c != "chiffres"}
            rendus.append(ExempleVerifie(**decrit, chiffres=v.chiffres))
        return rendus

    @app.get("/champs-client", tags=["Clients"], summary="Lister les champs d'une fiche",
             response_model=list[ChampV1])
    def lister_les_champs():
        """Les champs qu'une fiche client accepte, dans l'ordre du formulaire, avec leurs bornes."""
        return list(CHAMPS_V1.values())

    @app.get("/elements-client", tags=["Clients"], summary="Lister les sortes d'éléments et les objectifs",
             response_model=ChoixDuDetail)
    def lister_les_elements():
        """Les biens, crédits, contrats, sociétés et donations qu'une fiche accepte, et leurs champs."""
        return {"genres": list(GENRES.values()), "objectifs": OBJECTIFS}

    @app.get("/a-faire", tags=["Clients"], summary="Lister ce qu'il y a à faire", response_model=AFaire)
    def lister_ce_qui_est_a_faire():
        """Chez tous les clients : les dates des douze prochains mois, les pistes retenues et pas encore
        faites, et les clients que touche un changement de règle."""
        return a_faire(stockage.inventaire().fiches, jour=aujourd_hui())

    @app.get("/clients", tags=["Clients"], summary="Lister les clients",
             response_model=ListeDesClients)
    def lister_les_clients():
        """Toutes les fiches, par nom, et les fichiers abîmés s'il y en a."""
        inventaire = stockage.inventaire()
        return {"clients": inventaire.fiches, "illisibles": inventaire.illisibles}

    @app.post("/clients", tags=["Clients"], summary="Créer un client", status_code=201,
              response_model=FicheV1, responses=_refus(e422=_VALEUR_REFUSEE))
    def creer_un_client(client: NouveauClient):
        """Enregistre une nouvelle fiche et lui donne un identifiant.

        `statut` dit qui a donné la valeur : `saisie` à la main, `proposee` par l'IA, ou `validee`
        par le conseiller. Une valeur seulement proposée ne sert à aucun calcul.
        """
        fiche = composer(nouvel_id(), client)
        with verrou:
            enregistrer(fiche)
        return fiche

    @app.get("/clients/{identifiant}", tags=["Clients"], summary="Lire un client",
             response_model=FicheV1, responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def lire_un_client(identifiant: IdClient):
        """La fiche d'un client."""
        return stockage.lire(identifiant)

    @app.put("/clients/{identifiant}", tags=["Clients"], summary="Modifier un client",
             response_model=FicheV1, responses=_refus(
                 e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE,
                 e409="La fiche a changé depuis la `revision` envoyée : relisez-la."))
    def modifier_un_client(identifiant: IdClient, client: ClientModifie):
        """Remplace toute la fiche : un champ absent de la demande disparaît.

        Le détail du patrimoine et les objectifs restent tels quels s'ils sont absents de la demande. Le
        suivi des pistes ne change jamais ici.

        Renvoyez la `revision` lue avec la fiche : une version plus récente n'est alors jamais écrasée.
        """
        composer(stockage.lire(identifiant).id, client)  # une saisie refusée n'attend pas le verrou
        with verrou:
            actuelle = stockage.lire(identifiant)  # il a pu être supprimé entre-temps
            fiche = composer(actuelle.id, client, actuelle)
            if client.revision not in (None, actuelle.revision):
                raise HTTPException(409, FICHE_PERIMEE)
            fiche.revision = actuelle.revision + 1
            enregistrer(fiche)
        return fiche

    @app.delete("/clients/{identifiant}", tags=["Clients"], summary="Supprimer un client",
                status_code=204, responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def supprimer_un_client(identifiant: IdClient) -> None:
        """Efface la fiche du poste, sans retour possible."""
        with verrou:
            stockage.supprimer(identifiant)

    @app.get("/exemples", tags=["Exemples"], summary="Lister les clients fictifs",
             response_model=list[Exemple])
    def lister_les_exemples():
        """Les personnes fictives du dossier `exemples/clients`. Aucune n'est ajoutée d'elle-même."""
        return [{"cle": cle, "nom": f.nom, "prenom": f.prenom} for cle, f in exemples.lister().items()]

    @app.post("/exemples/{cle}", tags=["Exemples"], summary="Ajouter un client fictif",
              status_code=201, response_model=FicheV1, responses=_refus(
                  e404="Exemple inconnu.", e422=_VALEUR_REFUSEE))
    def ajouter_un_exemple(
        cle: Annotated[str, Chemin(description="La `cle` donnée par `GET /exemples`.",
                                   examples=["warren-buffett"])],
    ):
        """Crée une fiche à partir d'un exemple. Ajouté deux fois, il donne deux fiches distinctes.

        La source de chaque valeur commence par « Exemple fictif ».
        """
        exemple = exemples.lister().get(cle)
        if exemple is None:
            raise HTTPException(404, "Exemple inconnu : la liste est à GET /exemples")
        fiche = exemples.nouvelle_fiche(exemple)
        with verrou:
            enregistrer(fiche)
        return fiche

    @app.get("/clients/{identifiant}/preremplissage", tags=["Clients"],
             summary="Préremplir tous les calculateurs", response_model=dict[str, Preremplissage],
             response_model_exclude_unset=True,
             responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def preremplir_les_calculateurs(identifiant: IdClient):
        """Les mêmes valeurs que calculateur par calculateur, en une fois.

        Un calculateur absent de la réponse n'a rien à reprendre de la fiche.
        """
        return calculer_preremplissage(stockage.lire(identifiant), jour=aujourd_hui())

    @app.get("/clients/{identifiant}/preremplissage/{cle}", tags=["Clients"],
             summary="Préremplir un calculateur", response_model=Preremplissage,
             response_model_exclude_unset=True,
             responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def preremplir_un_calculateur(identifiant: IdClient, cle: CleCalculateur):
        """Les valeurs de la fiche à reprendre dans ce calculateur, avec leur origine.

        Seules les valeurs saisies ou validées sont reprises. `{}` : la fiche ne pose rien ici.
        """
        return calculer_preremplissage(stockage.lire(identifiant), jour=aujourd_hui()).get(cle, {})

    @app.get("/clients/{identifiant}/pistes", tags=["Clients"], summary="Trouver les pistes à étudier",
             response_model=list[Piste], responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def trouver_les_pistes(identifiant: IdClient):
        """Ce que la fiche laisse voir : plafond de PER libre, droits à prévoir, revenu mal protégé.

        Ce sont des sujets à étudier, pas des conseils. Les pistes épinglées viennent d'abord, puis
        les mieux notées.
        """
        return pistes(stockage.lire(identifiant), jour=aujourd_hui())

    @app.get("/clients/{identifiant}/examen", tags=["Clients"], summary="Faire le tour de toutes les règles",
             response_model=Examen, responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def examiner_un_client(identifiant: IdClient):
        """Les pistes, les réponses qui en débloqueraient d'autres, et pourquoi chaque autre règle ne
        s'applique pas."""
        return examiner(stockage.lire(identifiant), jour=aujourd_hui())

    @app.put("/clients/{identifiant}/suivi/{piste}", tags=["Clients"], summary="Décider d'une piste",
             response_model=FicheV1, responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def suivre_une_piste(
        identifiant: IdClient,
        piste: Annotated[str, Chemin(pattern=CLE_DE_PISTE, description="La `cle` de la piste.", examples=["per"])],
        suivi: Suivi,
    ):
        """Retenir, écarter ou terminer une piste, et choisir quand la traiter.

        Le jour de la décision est celui du poste. Revenir à `a_etudier`, sans rien d'autre, efface le suivi.
        """
        with verrou:
            fiche = stockage.lire(identifiant)
            if suivi.model_copy(update={"le": None}) == Suivi(etat="a_etudier"):
                fiche.suivi.pop(piste, None)
            else:
                fiche.suivi[piste] = suivi.model_copy(update={"le": aujourd_hui()})
            fiche.revision += 1
            enregistrer(fiche)
        return fiche

    @app.get("/clients/{identifiant}/plans", tags=["Clients"], summary="Comparer trois plans",
             response_model=Plans, responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def comparer_les_plans(
        identifiant: IdClient,
        retenues: Annotated[bool, Query(description="Ne prendre que les pistes retenues.")] = False,
    ):
        """Un plan prudent, un équilibré, un ambitieux. L'impôt et les droits sont recalculés une fois
        pour tout le plan, et l'épargne disponible n'est jamais dépassée."""
        return dresser_les_plans(stockage.lire(identifiant), jour=aujourd_hui(), retenues_seules=retenues)

    @app.post("/clients/{identifiant}/pistes/{piste}/explication", tags=["Clients"],
              summary="Faire expliquer une piste par l'IA", response_model=Explication, responses=_refus(
                  e404="Client ou piste introuvable.", e409="La clé de l'IA manque ou elle est refusée.",
                  e422=_VALEUR_REFUSEE, e502="L'IA n'a pas répondu, ou elle a ajouté un chiffre."))
    def expliquer_une_piste(
        identifiant: IdClient,
        piste: Annotated[str, Chemin(pattern=CLE_DE_PISTE, description="La `cle` de la piste.", examples=["per"])],
    ):
        """Un texte simple et les objections probables, à relire avant de s'en servir.

        Seul le texte de la piste part chez l'IA, sans le nom du client. Elle ne calcule rien : une
        réponse qui contient un chiffre absent de la piste est refusée. Rien n'est enregistré.
        """
        fiche = stockage.lire(identifiant)
        trouvee = next((p for p in pistes(fiche, jour=aujourd_hui()) if p.cle == piste), None)
        if trouvee is None:
            raise HTTPException(404, "Cette piste n'existe plus pour ce client")
        try:
            return expliquer(trouvee, fiche, ia(None))
        except LectureRefusee as e:
            raise HTTPException(409 if e.cle_refusee else 502, e.motif) from None

    @app.get("/clients/{identifiant}/preparation", tags=["Clients"], summary="Préparer un rendez-vous",
             response_model=Preparation, responses=_refus(e404=_CLIENT_INCONNU, e422=_VALEUR_REFUSEE))
    def preparer_un_rendez_vous(identifiant: IdClient):
        """Les questions à poser, les documents à demander et les pistes à ouvrir."""
        return preparer(stockage.lire(identifiant), jour=aujourd_hui())

    @app.post("/clients/{identifiant}/frise", tags=["Clients"], summary="Tracer la frise de vie",
              response_model=Frise | RefusDeFrise,
              responses=_refus(e404=_CLIENT_INCONNU, e422="Une hypothèse est hors de ses bornes."))
    def tracer_la_frise(identifiant: IdClient, hypotheses: Hypotheses):
        """Les grandes dates du foyer et son patrimoine année par année, en euros d'aujourd'hui.

        Sans hypothèse, chaque curseur prend la valeur proposée. `refus` : la fiche ne suffit pas.
        """
        try:
            return frise(stockage.lire(identifiant), hypotheses, jour=aujourd_hui())
        except FriseImpossible as e:
            return RefusDeFrise(refus=e.args[0])

    @app.post("/clients/{identifiant}/documents", tags=["Documents"], summary="Lire un document",
              response_model=DocumentLu, responses=_refus(
                  e404=_CLIENT_INCONNU,
                  e409="La clé de l'IA manque ou elle est refusée, ou l'IA choisie n'est pas celle "
                       "annoncée : à voir dans les réglages.",
                  e413="Document de plus de 20 Mo.",
                  e422="Le document ne peut pas être lu : scan, format, mot de passe.",
                  e502="L'IA n'a pas répondu, ou sa réponse est inutilisable."))
    def lire_un_document(
        identifiant: IdClient,
        fichier: Annotated[UploadFile, File(description="Un PDF qui contient du texte, ou un .txt.")],
        fournisseur: Annotated[NomFournisseur | None, Form(
            description="L'IA annoncée à l'utilisateur. Si les réglages en désignent une autre, "
            "rien n'est envoyé.")] = None,
    ):
        """Propose des valeurs lues dans un document et les ajoute à la fiche.

        Le texte du document part chez l'IA choisie dans les réglages. La lecture peut durer deux
        minutes. Les valeurs ajoutées ont le statut `proposee` : le conseiller les valide ensuite.
        Une valeur déjà saisie ou validée ne change pas : si le document dit autre chose, elle est
        dans `conflits`. Le document n'est pas conservé. Un court extrait accompagne chaque valeur
        proposée, jusqu'à la décision du conseiller.
        """
        stockage.lire(identifiant)
        choisie = ia(fournisseur)
        octets = fichier.file.read()
        if len(octets) > TAILLE_MAX:
            raise HTTPException(413, TROP_LOURD)
        try:
            lecture = lire(octets, fichier.filename or "", choisie)
        except LectureRefusee as e:
            raise HTTPException(409 if e.cle_refusee else 502, e.motif) from None
        if lecture.refus:
            raise HTTPException(502 if lecture.refus == REPONSE_ILLISIBLE else 422, lecture.refus)
        with verrou:
            # La fiche a pu changer pendant la lecture : on complète sa version du moment.
            fiche, conflits = fusionner(stockage.lire(identifiant), lecture)
            fiche.revision += 1
            enregistrer(fiche)
        return {"lecture": lecture, "fiche": fiche, "conflits": conflits}

    @app.post("/clients/{identifiant}/documents/detail", tags=["Documents"],
              summary="Lire des contrats, des biens ou des crédits", response_model=LectureDuDetail,
              responses=_refus(
                  e404=_CLIENT_INCONNU, e409="La clé de l'IA manque ou elle est refusée, ou l'IA a changé.",
                  e413="Document de plus de 20 Mo.", e422="Le document ne peut pas être lu.",
                  e502="L'IA n'a pas répondu, ou sa réponse est inutilisable."))
    def lire_le_detail_d_un_document(
        identifiant: IdClient,
        fichier: Annotated[UploadFile, File(description="Un relevé, un tableau de prêt ou un acte, en PDF ou .txt.")],
        fournisseur: Annotated[NomFournisseur | None, Form(description="L'IA annoncée à l'utilisateur.")] = None,
    ):
        """Propose des éléments à ajouter au détail du patrimoine. Rien n'est enregistré : l'écran les
        montre, et le conseiller ajoute ceux qu'il garde avec `PUT /clients/{id}`.

        Un montant ou une date que le document ne contient pas est retiré.
        """
        stockage.lire(identifiant)
        choisie = ia(fournisseur)
        octets = fichier.file.read()
        if len(octets) > TAILLE_MAX:
            raise HTTPException(413, TROP_LOURD)
        try:
            lu = lire_le_detail(octets, fichier.filename or "", choisie)
        except LectureRefusee as e:
            raise HTTPException(409 if e.cle_refusee else 502, e.motif) from None
        if lu.refus:
            raise HTTPException(502 if lu.refus == REPONSE_ILLISIBLE else 422, lu.refus)
        return lu

    @app.get("/reglages", tags=["Réglages"], summary="Lire les réglages",
             response_model=EtatDesReglages)
    def lire_les_reglages():
        """L'IA choisie, et si une clé est enregistrée pour chacune. Jamais la clé elle-même."""
        return etat(reglages.lire())

    @app.put("/reglages", tags=["Réglages"], summary="Choisir l'IA et sa clé",
             response_model=EtatDesReglages,
             responses=_refus(e422="Le fournisseur est inconnu ou la clé est mal copiée."))
    def changer_les_reglages(nouveaux: NouveauxReglages):
        """Choisit le fournisseur et enregistre sa clé, sur ce poste seulement.

        Chaque fournisseur garde sa clé : sans `cle`, seul le choix change.
        """
        cle = nouveaux.cle.get_secret_value() if nouveaux.cle is not None else None
        if cle is not None:
            try:
                fournisseur_factory(nouveaux.fournisseur, cle)  # il refuse une clé mal copiée
            except LectureRefusee as e:
                raise HTTPException(422, e.motif) from None
        return etat(reglages.choisir(nouveaux.fournisseur, cle))

    @app.put("/reglages/cabinet", tags=["Réglages"], summary="Nommer le cabinet",
             response_model=EtatDesReglages,
             responses=_refus(e422="Le nom dépasse 80 caractères."))
    def nommer_le_cabinet(cabinet: NomDuCabinet):
        """Enregistre le nom écrit en tête des synthèses, sur ce poste seulement."""
        return etat(reglages.nommer_le_cabinet(cabinet.nom))

    @app.delete("/reglages/cle/{fournisseur}", tags=["Réglages"], summary="Retirer une clé",
                response_model=EtatDesReglages, responses=_refus(e422="Le fournisseur est inconnu."))
    def retirer_une_cle(fournisseur: NomFournisseur):
        """Efface la clé de ce fournisseur. Le fournisseur choisi ne change pas."""
        return etat(reglages.retirer(fournisseur))

    @app.get("/sante", tags=["État"], summary="Vérifier que l'API répond", response_model=Sante)
    def dire_la_sante():
        """Répond `ok` dès que l'API est prête."""
        return {"statut": "ok", "version": VERSION}

    return app


app = create_app()
