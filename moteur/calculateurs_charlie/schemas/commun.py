import re
import unicodedata
from typing import Annotated, Any, Generic, Literal, TypeVar, get_origin

from pydantic import BaseModel, BeforeValidator, field_serializer, model_validator
from calculateurs_charlie.texte.normalisation import date_lue
from calculateurs_charlie.texte.normalisation_kyc import (
    adresse_de_domicile,
    email_du_client,
    nom_sans_ligne_d_adresse,
)

T = TypeVar("T")

StatutChamp = Literal["extrait", "corrige", "valide", "manquant", "conflit", "defaut"]

CONSIGNE_ADRESSE = (
    "Recopier l'adresse TELLE QU'ELLE FIGURE, sans rien omettre ni reformuler : NUMERO "
    "DE VOIE COMPRIS (« 17 rue des Lilas », jamais « rue des Lilas »), avec le bis/ter "
    "s'il y en a un, le complement (batiment, escalier, appartement, boite aux lettres), "
    "le code postal et la ville. Si le document ne porte pas de numero (lieu-dit, hameau, "
    "village), rendre l'adresse sans en inventer un."
)


_CHAMPS_DE_PERSONNE = frozenset({"prenom", "prenoms", "nom_naissance", "nom_usage"})
_CHAMPS_DU_NOM_LU = frozenset({"salarie_nom", "salarie_prenom", "assure_nom"})


def _FORME_IBAN(compact: str) -> bool:
    """Deux lettres de pays, deux chiffres de clé, puis 11 à 30 caractères."""
    import re

    return bool(re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact))


def iban_a_cle_fausse(valeur) -> bool:
    """La valeur ressemble-t-elle à un IBAN dont la clé est fausse ?"""
    import re

    from calculateurs_charlie.texte.normalisation import valider_iban

    if not isinstance(valeur, str):
        return False
    compact = re.sub(r"[\s.\-_/]", "", valeur).upper()
    if not re.match(r"[A-Z]{2}[0-9A-Z]{2}", compact) or len(re.findall(r"\d", compact)) < 10:
        return False
    return not (_FORME_IBAN(compact) and valider_iban(compact))
DatePassee = Annotated[str | None, BeforeValidator(lambda v: date_lue(v, "passee"))]
EmailDuClient = Annotated[str | None, BeforeValidator(email_du_client)]
AdresseDeDomicile = Annotated[str | None, BeforeValidator(adresse_de_domicile)]
NomDeTitulaire = Annotated[str | None, BeforeValidator(nom_sans_ligne_d_adresse)]

_SEPARATEURS_DE_MILLIERS = re.compile(r"[\s  ]")


def montant_saisi(valeur: object) -> object:
    """Lit un montant saisi, séparateurs de milliers et devise compris."""
    if not isinstance(valeur, str):
        return valeur
    nettoye = valeur.strip().replace("€", "").replace("EUR", "").replace("eur", "").strip()
    nettoye = _SEPARATEURS_DE_MILLIERS.sub("", nettoye).replace(",", ".")
    if not nettoye:
        return valeur
    try:
        return float(nettoye)
    except ValueError:
        return valeur


MontantSaisi = Annotated[float | None, BeforeValidator(montant_saisi)]


class ChampsStrTolerants(BaseModel):
    """Remplace None par une valeur vide pour les champs `str` et `list[...]` non nullables."""

    @model_validator(mode="before")
    @classmethod
    def _none_vers_vide(cls, data):
        if isinstance(data, dict):
            for nom, champ in cls.model_fields.items():
                if data.get(nom) is None:
                    if champ.annotation is str:
                        data[nom] = ""
                    elif get_origin(champ.annotation) is list:
                        data[nom] = []
        return data

    @model_validator(mode="after")
    def _ni_libelle_ni_cle_fausse(self):
        from calculateurs_charlie.texte.normalisation_kyc import (
            entete_de_colonne_ou_monnaie,
            est_intitule_de_case,
            nominatif_ou_rien,
            titulaire_ou_rien,
        )

        from calculateurs_charlie.texte.etat_civil_piece import nom_sans_libelle

        for nom, champ in type(self).model_fields.items():
            valeur = self.__dict__.get(nom)
            if not isinstance(valeur, str) or not valeur.strip():
                continue
            if nom in _CHAMPS_DE_PERSONNE:
                sans_libelle, retire = nom_sans_libelle(valeur)
                propre = nominatif_ou_rien(sans_libelle) if sans_libelle else None
                if retire and hasattr(type(self), "_etat_civil_sans_libelle") and (
                    sans_libelle is None or propre is not None
                ):
                    continue
            elif nom == "titulaire":
                propre = titulaire_ou_rien(valeur)
            elif nom in _CHAMPS_DU_NOM_LU:
                propre = nominatif_ou_rien(valeur)
            elif nom == "employeur":
                propre = None if entete_de_colonne_ou_monnaie(valeur) else valeur
            elif nom == "nom":
                v = valeur.strip()
                libelle = est_intitule_de_case(v) or v.startswith("![") or v.endswith(":")
                propre = None if libelle else valeur
            elif nom == "iban":
                propre = None if iban_a_cle_fausse(valeur) else valeur
            else:
                continue
            if propre != valeur:
                self.__dict__[nom] = propre if (propre is not None or champ.default is None) else ""
        return self


class Source(BaseModel):
    """Provenance d'une valeur extraite."""

    document_id: str
    page: int | None = None
    type_piece: str | None = None
    date_piece: str | None = None
    rendez_vous_id: str | None = None
    date_rendez_vous: str | None = None
    rang: Literal["piece", "ecrit", "oral"] | None = None
    date_ecrit: str | None = None
    derive_de: str | None = None


SOURCES_SANS_PIECE: frozenset[str] = frozenset({
    "conversation", "derivation", "o2s", "saisie_dossier", "dossier_lie",
    "agent_allocation",
    "agent_portefeuille",
    "wealthcome",
    "case",
    "questionnaire",
    "wizio",
    "portail",
})


def est_une_piece(document_id: str | None) -> bool:
    """Cet identifiant désigne-t-il une pièce, et non une provenance sans pièce ?"""
    valeur = (document_id or "").strip()
    return bool(valeur) and valeur not in SOURCES_SANS_PIECE


SOURCES_DU_CRM: frozenset[str] = frozenset({"o2s", "wealthcome", "wizio"})


def vient_du_crm(source: Source | None) -> bool:
    return source is not None and getattr(source, "document_id", None) in SOURCES_DU_CRM


STATUT_LIGNE_A_CONFIRMER = "a_confirmer"


Certitude = Literal["affirme", "approximatif", "suppose"]

_CERTITUDES_LUES = {
    "affirme": "affirme", "affirmee": "affirme", "certain": "affirme", "certaine": "affirme",
    "approximatif": "approximatif", "approximative": "approximatif", "approx": "approximatif",
    "estime": "approximatif", "estimee": "approximatif", "environ": "approximatif",
    "suppose": "suppose", "supposee": "suppose", "incertain": "suppose", "incertaine": "suppose",
}


def _certitude_lue(valeur: Any) -> Any:
    """Ramène une certitude écrite autrement à son code, l'inconnue au vide."""
    if not isinstance(valeur, str):
        return None
    cle = unicodedata.normalize("NFKD", valeur).encode("ascii", "ignore").decode().strip().lower()
    return _CERTITUDES_LUES.get(cle)


CertitudeLue = Annotated[Certitude | None, BeforeValidator(_certitude_lue)]


def _ecart_lu(valeur: Any) -> Any:
    """Ramène à None une valeur qui n'est ni un booléen ni son absence."""
    return valeur if isinstance(valeur, bool) or valeur is None else None


EcartLu = Annotated[bool | None, BeforeValidator(_ecart_lu)]


class ValeurEcartee(BaseModel):
    """Valeur vue sur une autre pièce, écartée par une règle de précédence."""

    valeur: Any = None
    origine: str | None = None
    citation: str | None = None
    source: Source | None = None
    ecart: EcartLu = None


class Preuve(BaseModel):
    """Ce qui atteste une valeur : son origine et, si elle est connue, la ligne citée."""

    origine: str
    citation: str | None = None


def _forme_de_refus(valeur: Any) -> Any:
    """Forme comparable d'une valeur, pour reconnaître une valeur déjà refusée."""
    if isinstance(valeur, bool) or valeur is None:
        return valeur
    if isinstance(valeur, (int, float)):
        return float(valeur)
    texte = str(valeur)
    brut = texte.replace("\u202f", "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(brut)
    except ValueError:
        pass
    sans = "".join(
        c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn"
    )
    return " ".join("".join(c if c.isalnum() else " " for c in sans).split()).casefold()


def meme_valeur(a: Any, b: Any) -> bool:
    """Deux écritures de la même réponse ?"""
    if a is None or b is None:
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if a == b:
        return True
    if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        return False
    return _forme_de_refus(a) == _forme_de_refus(b)


def est_refusee(refusees: list | None, valeur: Any) -> bool:
    """Cette valeur a-t-elle déjà été refusée ? (cf. `ChampExtrait.valeurs_refusees`)"""
    return valeur is not None and any(meme_valeur(r, valeur) for r in refusees or [])


class ChampExtrait(BaseModel, Generic[T]):
    """Un champ de la fiche client avec ses métadonnées d'extraction."""

    valeur: T | None = None
    confiance: float | None = None
    statut: StatutChamp = "manquant"
    source: Source | None = None
    valeurs_en_conflit: list[T] = []
    sources_en_conflit: list[ValeurEcartee] = []
    valeurs_ecartees: list[ValeurEcartee] = []
    citation: str | None = None
    certitude: CertitudeLue = None
    valeur_orale: str | None = None
    citation_orale: str | None = None
    source_orale: Source | None = None
    preuve: Preuve | None = None
    valeurs_refusees: list[Any] = []

    @field_serializer("valeur_orale", "citation_orale", "source_orale", mode="wrap")
    def _taire_la_parole_refusee(self, valeur, handler):
        parole = self.valeur_orale
        if parole is not None and (
            est_refusee(self.valeurs_refusees, parole)
            or any(meme_valeur(e.valeur, parole) for e in self.valeurs_ecartees)
        ):
            return None
        return handler(valeur)


STATUTS_SANS_DECLARATION: frozenset[str] = frozenset({"manquant", "defaut"})


def valeur_declaree(champ: "ChampExtrait[T] | None") -> T | None:
    """La valeur, ou None quand personne ne l'a donnée (`STATUTS_SANS_DECLARATION`)."""
    if champ is None:
        return None
    return None if champ.statut in STATUTS_SANS_DECLARATION else champ.valeur
