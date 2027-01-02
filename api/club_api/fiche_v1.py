"""La fiche client simplifiée, et ce qu'elle préremplit dans les calculateurs.

Une valeur proposée par l'IA ne sert à aucun calcul tant que personne ne l'a validée.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from copy import deepcopy
from datetime import date
from functools import lru_cache
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    model_validator,
)

from calculateurs_charlie.boite_a_outils.preremplissage import en_dict, preremplir
from calculateurs_charlie.horloge import aujourd_hui
from calculateurs_charlie.schemas.fiche_client import FicheClient
from calculateurs_charlie.texte.formats_fr import euro

from .champs_v1 import CHAMPS_V1, NOMBRE_D_ENFANTS_DATES, ChampV1, Choix
from .elements import Element, totaux, verifier_element
from .hypotheses import hypothese_de

__all__ = [
    "CHAMPS_V1", "RELECTURE", "SAISI_A_LA_MAIN", "VALIDE_SANS_DOCUMENT", "ChampV1", "Choix", "FicheV1",
    "ValeurFiche", "nouvel_id", "origine_de", "preremplissage", "verifier_valeur",
    "vers_fiche_client",
]

SAISI_A_LA_MAIN = "Saisi à la main"
SOMME_DES_ELEMENTS = "Somme des éléments décrits"
VALIDE_SANS_DOCUMENT = "Validé, sans document cité"

# Le contexte de lecture d'une fiche déjà enregistrée : ses dates ont été vérifiées à l'écriture, et
# l'horloge d'un autre poste ne doit pas la rendre illisible.
RELECTURE = {"relecture": True}

_LONGUEUR_TEXTE = 200
EXTRAIT_MAX = 200
# Mille milliards : aucun montant d'un client n'en approche.
_PLUS_GRAND_NOMBRE = 10**12
_DATE_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# Le statut du moteur qui correspond à chaque statut de la fiche.
_STATUTS_DU_MOTEUR = {"saisie": "corrige", "validee": "valide"}

_COUPLES = ("Marié(e)", "Pacsé(e)", "Union libre")
_DECLARATION_COMMUNE = ("Marié(e)", "Pacsé(e)")
_CHAMPS_DU_CONJOINT = (
    "conjoint_date_naissance", "conjoint_statut_professionnel",
    "revenu_salaires_conjoint", "revenu_pensions_conjoint",
)
_REVENUS_DU_CONJOINT = ("revenu_salaires_conjoint", "revenu_pensions_conjoint")
_DATES_DES_ENFANTS = tuple(
    f"enfant_{i}_date_naissance" for i in range(1, NOMBRE_D_ENFANTS_DATES + 1)
)


def nouvel_id() -> str:
    """Un identifiant de client tiré au hasard : il ne dit rien de la personne."""
    return uuid4().hex


class ValeurFiche(BaseModel):
    """Une valeur de la fiche, qui l'a donnée et d'où elle vient."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    valeur: str | float | int | bool | None = None
    statut: Literal["saisie", "proposee", "validee"]
    source: str | None = Field(default=None, max_length=300)
    extrait: str | None = Field(
        default=None, max_length=EXTRAIT_MAX,
        description="Le passage du document, gardé seulement tant que la valeur est proposée.")

    @model_validator(mode="after")
    def _sans_extrait_une_fois_decidee(self) -> ValeurFiche:
        if self.statut != "proposee":
            self.extrait = None
        return self


def _date_iso(valeur: Any) -> date | None:
    if not isinstance(valeur, str) or not _DATE_ISO.fullmatch(valeur):
        return None
    try:
        lue = date.fromisoformat(valeur)
    except ValueError:
        return None
    return lue if lue.year >= 1900 else None


def verifier_valeur(champ: ChampV1, valeur: Any, *, jour: date | None = None) -> None:
    """Lève `ValueError` si la valeur ne convient pas au champ. Le message ne recopie pas la valeur.

    `jour` : le jour au-delà duquel une naissance ou une année de revenus est dans le futur ; celui
    de l'horloge du moteur par défaut.
    """
    if valeur is None:
        return
    nom = f"« {champ.libelle} »"
    if champ.genre == "booleen":
        if not isinstance(valeur, bool):
            raise ValueError(f"{nom} attend vrai ou faux")
    elif champ.genre == "date":
        lue = _date_iso(valeur)
        if lue is None:
            raise ValueError(f"{nom} attend une date existante, au format AAAA-MM-JJ")
        if champ.passe and lue > (jour or aujourd_hui()):
            raise ValueError(f"{nom} est dans le futur")
    elif champ.genre == "choix":
        if valeur not in [c.valeur for c in champ.choix]:
            raise ValueError(f"{nom} attend une des valeurs de la liste")
    elif champ.genre == "texte":
        if not isinstance(valeur, str) or len(valeur) > _LONGUEUR_TEXTE:
            raise ValueError(f"{nom} attend un texte de {_LONGUEUR_TEXTE} caractères au plus")
        if champ.motif and not re.fullmatch(champ.motif, valeur):
            raise ValueError(f"{nom} n'a pas la forme attendue")
    else:
        _verifier_nombre(champ, valeur, nom, jour)


def _verifier_nombre(champ: ChampV1, valeur: Any, nom: str, jour: date | None) -> None:
    # En Python, True est aussi un entier : il se refuse d'abord.
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f"{nom} attend un nombre")
    # Avant tout calcul : un entier de plusieurs centaines de chiffres ne tient pas dans un nombre
    # à virgule. L'infini est refusé ici aussi.
    if abs(valeur) > _PLUS_GRAND_NOMBRE:
        raise ValueError(f"{nom} est démesuré")
    if math.isnan(valeur):
        raise ValueError(f"{nom} attend un nombre")
    if champ.genre == "entier" and valeur != int(valeur):
        raise ValueError(f"{nom} attend un nombre entier")
    if champ.minimum is not None and valeur < champ.minimum:
        raise ValueError(f"{nom} doit être d'au moins {champ.minimum:g}")
    if champ.maximum is not None and valeur > champ.maximum:
        raise ValueError(f"{nom} doit être d'au plus {champ.maximum:g}")
    if champ.pas is not None and not math.isclose(valeur, round(valeur / champ.pas) * champ.pas):
        raise ValueError(f"{nom} va de {f'{champ.pas:g}'.replace('.', ',')} en "
                         f"{f'{champ.pas:g}'.replace('.', ',')}")
    if champ.passe and valeur > (jour or aujourd_hui()).year:
        raise ValueError(f"{nom} est dans le futur")


Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


# Ce que le client veut obtenir. L'ordre de la fiche est le sien.
OBJECTIFS = {
    "impots": "Payer moins d'impôt",
    "revenus": "Avoir plus de revenus",
    "proteger": "Protéger ses proches",
    "transmettre": "Transmettre",
    "retraite": "Préparer sa retraite",
    "epargner": "Faire grandir son épargne",
}
Objectif = Literal["impots", "revenus", "proteger", "transmettre", "retraite", "epargner"]
CLE_DE_PISTE = r"^[a-z0-9_]{1,60}$"


class Suivi(BaseModel):
    """Ce que le conseiller a décidé d'une piste."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, json_schema_extra={
        "examples": [{"etat": "retenue"}]})

    etat: Literal["a_etudier", "retenue", "ecartee", "faite"]
    raison: str = Field(default="", max_length=300, description="Pourquoi la piste est écartée.")
    quand: Literal["maintenant", "annee", "plus_tard"] | None = Field(
        default=None, description="L'étape choisie par le conseiller. Vide : celle que l'outil propose.")
    epinglee: bool = Field(default=False, description="Mise en tête de la liste par le conseiller.")
    le: date | None = Field(default=None, description="Le jour de la décision, posé par le serveur.")


class FicheV1(BaseModel):
    """Un client : son identité et ses champs, tous pris dans `CHAMPS_V1`."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    nom: Nom
    prenom: Nom
    champs: dict[str, ValeurFiche] = Field(default_factory=dict)
    elements: list[Element] = Field(default_factory=list, max_length=200)
    objectifs: list[Objectif] = Field(default_factory=list, description="Du plus important au moins important.")
    suivi: dict[str, Suivi] = Field(default_factory=dict, max_length=500)
    # Augmente à chaque écriture. Une fiche enregistrée avant ce numéro vaut 0.
    revision: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _champs_connus_et_du_bon_genre(self, info: ValidationInfo) -> FicheV1:
        jour = date.max if (info.context or {}).get("relecture") else None
        for cle, v in self.champs.items():
            if cle not in CHAMPS_V1:
                raise ValueError(f"champ inconnu : {cle[:60]}")
            verifier_valeur(CHAMPS_V1[cle], v.valeur, jour=jour)
            if CHAMPS_V1[cle].genre == "entier" and isinstance(v.valeur, float):
                self.champs[cle] = v.model_copy(update={"valeur": int(v.valeur)})
        for e in self.elements:
            verifier_element(e, jour=jour)
        if len({e.id for e in self.elements}) < len(self.elements):
            raise ValueError("deux éléments portent le même identifiant")
        if len(set(self.objectifs)) < len(self.objectifs):
            raise ValueError("un objectif est cité deux fois")
        if any(not re.fullmatch(CLE_DE_PISTE, cle) for cle in self.suivi):
            raise ValueError("une piste du suivi est mal nommée")
        return self


def origine_de(v: ValeurFiche) -> str:
    """D'où vient une valeur. Une valeur tapée à la main ne cite plus le document de la proposition."""
    if v.statut == "saisie":
        return SAISI_A_LA_MAIN
    return (v.source or "").strip() or VALIDE_SANS_DOCUMENT


def confirmees(f: FicheV1) -> dict[str, ValeurFiche]:
    """Les valeurs saisies ou validées, dans l'ordre des champs. Un total de patrimoine laissé vide
    est la somme des éléments décrits ; un total proposé attend sa validation."""
    deduits = {
        cle: ValeurFiche(valeur=total, statut="validee", source=SOMME_DES_ELEMENTS)
        for cle, total in totaux(f.elements).items()
        if cle not in f.champs or f.champs[cle].valeur in (None, "")
    } if f.elements else {}
    if "patrimoine_financier" not in deduits and "patrimoine_liquidites" in deduits and not deduits["patrimoine_liquidites"].valeur:
        del deduits["patrimoine_liquidites"]  # des contrats sans livret ne disent pas qu'il n'y en a pas
    lues = {**deduits, **{
        cle: v for cle, v in f.champs.items()
        if v.statut in _STATUTS_DU_MOTEUR and v.valeur not in (None, "")
    }}
    return {cle: lues[cle] for cle in CHAMPS_V1 if cle in lues}


def _a_valider(f: FicheV1, cle: str) -> bool:
    v = f.champs.get(cle)
    return v is not None and v.statut == "proposee" and v.valeur is not None


def _champ_du_moteur(valeur: Any, *sources: ValeurFiche) -> dict:
    """Une valeur sous la forme du moteur : valeur, statut et preuve."""
    return {
        "valeur": valeur,
        "statut": _STATUTS_DU_MOTEUR[sources[0].statut],
        "preuve": {"origine": _ensemble(sources)},
    }


def _ensemble(sources) -> str:
    return " ; ".join(dict.fromkeys(origine_de(v) for v in sources))


def vers_fiche_client(f: FicheV1) -> FicheClient:
    """La fiche complète du moteur, avec les seules valeurs saisies ou validées."""
    lues = confirmees(f)
    situation = lues["situation_familiale"].valeur if "situation_familiale" in lues else None
    commune = situation in _DECLARATION_COMMUNE
    # Situation inconnue : un conjoint décrit existe, et ses revenus manqueront au foyer.
    conjoint = situation in _COUPLES or (
        situation is None and any(cle in lues for cle in _CHAMPS_DU_CONJOINT)
    )
    if not conjoint:
        lues = {k: v for k, v in lues.items() if k not in _CHAMPS_DU_CONJOINT}
    elif not commune:
        # Chacun a son avis d'imposition : les revenus de l'un ne vont pas sur celui de l'autre.
        lues = {k: v for k, v in lues.items() if k not in _REVENUS_DU_CONJOINT}

    # Le nom et le prénom sont toujours tapés par le conseiller.
    main = ValeurFiche(statut="saisie")
    donnees: dict[str, dict] = {
        "personne_1": {
            "nom_naissance": _champ_du_moteur(f.nom, main),
            "prenoms": _champ_du_moteur(f.prenom, main),
        },
    }
    if conjoint:
        donnees["personne_2"] = {}
        donnees["situation_professionnelle_2"] = {}

    for cle, v in lues.items():
        chemin = CHAMPS_V1[cle].chemin_fiche_client
        if chemin is None or cle in _DATES_DES_ENFANTS:
            continue
        bloc, champ = chemin.split(".")
        if cle == "horizon_placement_ans":
            valeur: Any = f"{v.valeur} ans"
        else:
            valeur = _champ_du_moteur(float(v.valeur) if cle == "tmi" else v.valeur, v)
        donnees.setdefault(bloc, {})[champ] = valeur

    revenus = donnees.setdefault("revenus", {})
    if "revenus_fonciers" in revenus:
        # Par définition, ce champ est la ligne nette de l'avis d'imposition. Le moteur le demande :
        # des loyers bruts ne se traitent pas comme un revenu net.
        revenus["revenus_fonciers"]["source"] = {
            "document_id": "saisie_dossier", "type_piece": "avis_imposition",
        }
    if commune and _a_valider(f, "revenu_salaires_conjoint"):
        # Un salaire en attente de validation n'est pas une absence de salaire.
        revenus["salaires_personne_2"] = {"statut": "conflit"}
    _total_des_pensions(f, lues, revenus, commune=commune, situation=situation)

    # Une liste incomplète ferait oublier un enfant : les dates vont avec le nombre d'enfants.
    dates = [lues[cle].valeur for cle in _DATES_DES_ENFANTS if cle in lues]
    if dates and "enfants_a_charge" in lues and len(dates) == lues["enfants_a_charge"].valeur:
        donnees["situation_familiale"]["enfants"] = [
            {"date_naissance": d, "a_charge": True} for d in dates
        ]
    return FicheClient.model_validate(donnees)


def _total_des_pensions(
    f: FicheV1, lues: dict[str, ValeurFiche], revenus: dict, *, commune: bool, situation: Any
) -> None:
    """Le total des pensions du foyer, que le budget lit : la somme des deux déclarants.

    Il manque quand la situation est inconnue ou quand la pension d'un conjoint retraité n'est pas
    donnée : la moitié d'un foyer n'est pas son total.
    """
    cles = ("revenu_pensions", "revenu_pensions_conjoint") if commune else ("revenu_pensions",)
    connues = [lues[cle] for cle in cles if cle in lues]
    if situation is None or not connues:
        return
    if any(_a_valider(f, cle) for cle in cles):
        revenus["pensions_retraites"] = {"statut": "conflit"}
        return
    for cle, statut in zip(cles, ("statut_professionnel", "conjoint_statut_professionnel")):
        if cle not in lues and statut in lues and lues[statut].valeur == "Retraité(e)":
            return
    revenus["pensions_retraites"] = _champ_du_moteur(
        float(sum(v.valeur for v in connues)), *connues
    )


# --- Le préremplissage


def preremplissage(f: FicheV1, *, jour: date) -> dict:
    """Ce que `_preremplissage` calcule, gardé pour les dernières fiches : l'écran le redemande à
    chaque calculateur ouvert, et une fiche entière prend un quart de seconde."""
    return deepcopy(_garde(f.model_dump_json(), jour))


@lru_cache(maxsize=8)
def _garde(fiche: str, jour: date) -> dict:
    return _preremplissage(FicheV1.model_validate_json(fiche), jour)


def _preremplissage(f: FicheV1, jour: date) -> dict:
    """Par calculateur, les valeurs que la fiche sait poser, dans la forme de `en_dict`.

    Chaque valeur reçoit en plus `origine` (d'où elle vient), `champs` (les champs de la fiche dont
    elle dépend) et `hypothese` (ce que l'on suppose en la reprenant, ou None).
    """
    sortie = _brut(f, jour)
    lues = confirmees(f)
    ecart = _ecart_sur_les_enfants(lues)
    # Une valeur dépend d'un champ si elle change ou disparaît quand on retire ce champ. Cela vaut
    # aussi pour un calcul qui en croise plusieurs, sans tenir à la main la liste des liens.
    sans = {}
    for cle in lues:
        if CHAMPS_V1[cle].alimente:
            # Les totaux déduits du détail sont déjà dans `lues` : sans le détail, ils ne reviennent pas.
            reste = {k: v for k, v in {**f.champs, **lues}.items() if k != cle}
            sans[cle] = _brut(f.model_copy(update={"champs": reste, "elements": []}), jour)
    for calculateur, entree in sortie.items():
        groupes = _groupes(entree)
        attendues = _marques(groupes)
        for rang, groupe in enumerate(groupes):
            for champ, v in groupe.items():
                marque = _marque(champ, v)
                restes = {cle: _groupes(reste.get(calculateur)) for cle, reste in sans.items()}
                champs = [
                    cle for cle, reste in restes.items()
                    if not _tient(reste, rang, len(groupes), marque)
                ]
                if not champs:
                    # Deux personnes portent la même valeur : l'une cache le départ de l'autre.
                    champs = [
                        cle for cle, reste in restes.items()
                        if _marques(reste)[marque] < attendues[marque]
                    ]
                v["champs"] = champs
                v["origine"] = _ensemble(lues[cle] for cle in champs) or v["detail"] or ""
                v["hypothese"] = hypothese_de(
                    calculateur, champ, detail=v["detail"], note=v.get("note"), champs=champs
                )
                if ecart and {"nombre_enfants", "enfants_a_charge"} & set(champs):
                    v["alerte"] = " ; ".join(x for x in (v.get("alerte"), ecart) if x)
    return sortie


def _groupes(entree: dict | None) -> list[dict]:
    """Les valeurs d'un calculateur, puis celles de chaque personne ou bien à choisir."""
    return [entree["valeurs"], *(o["valeurs"] for o in entree["objets"])] if entree else []


def _marque(champ: str, v: dict) -> tuple:
    return champ, v["valeur"], v["detail"]


def _marques(groupes: list[dict]) -> Counter:
    return Counter(_marque(champ, v) for g in groupes for champ, v in g.items())


def _tient(reste: list[dict], rang: int, nombre: int, marque: tuple) -> bool:
    """La valeur est-elle encore posée ? À la même place, ou n'importe où si les choix ont changé."""
    if len(reste) == nombre:
        champ = marque[0]
        return champ in reste[rang] and _marque(champ, reste[rang][champ]) == marque
    return marque in _marques(reste)


def _brut(f: FicheV1, jour: date) -> dict:
    sortie = en_dict(preremplir(vers_fiche_client(f), jour=jour))
    lues = confirmees(f)
    _poser_les_totaux(lues, sortie)
    _taire_la_mere_sans_enfant(lues, sortie)
    return sortie


def _ecart_sur_les_enfants(lues: dict[str, ValeurFiche]) -> str | None:
    if "nombre_enfants" not in lues or "enfants_a_charge" not in lues:
        return None
    total, a_charge = lues["nombre_enfants"].valeur, lues["enfants_a_charge"].valeur
    if total >= a_charge:
        return None
    return (
        f"la fiche compte moins d'enfants au total ({total}) que d'enfants à charge ({a_charge}) : "
        "à corriger"
    )


def _taire_la_mere_sans_enfant(lues: dict[str, ValeurFiche], sortie: dict) -> None:
    """Le moteur lit la civilité seule : « Mme » ne dit pas que la cliente a eu un enfant."""
    source = lues.get("nombre_enfants") or lues.get("enfants_a_charge")
    if source is not None and source.valeur > 0:
        return
    motif = (
        "le nombre d'enfants n'est pas confirmé sur la fiche : la majoration de la mère se choisit"
        if source is None else "aucun enfant sur la fiche : pas de majoration de la mère"
    )
    for entree in sortie.values():
        if entree["valeurs"].pop("mere", None) is not None:
            entree["non_repris"]["mere"] = motif


def _poser_les_totaux(lues: dict[str, ValeurFiche], sortie: dict) -> None:
    """Pose les totaux de patrimoine là où un calculateur demande exactement ce total.

    La projection demande un montant par famille d'actifs, le budget l'épargne disponible. La
    succession et l'IFI demandent des valeurs nettes ou triées par nature de bien : un total n'y
    répond pas.
    """

    def entree(calculateur: str) -> dict:
        return sortie.setdefault(
            calculateur, {"valeurs": {}, "non_repris": {}, "objets": [], "objet_libelle": None}
        )

    def poser(calculateur: str, champ: str, montant: float, detail: str) -> None:
        if montant > 0:
            entree(calculateur)["valeurs"].setdefault(
                champ, {"valeur": round(float(montant), 2), "detail": detail}
            )

    def total(cle: str) -> float | None:
        return lues[cle].valeur if cle in lues else None

    financier, liquidites = total("patrimoine_financier"), total("patrimoine_liquidites")
    if liquidites is not None:
        poser("projection_patrimoine", "tresorerie", liquidites, "livrets et comptes de la fiche")
        poser("budget", "epargne_disponible", liquidites, "livrets et comptes de la fiche")
    if financier is not None:
        if liquidites is not None and liquidites <= financier:
            poser("projection_patrimoine", "valeur_financier", financier - liquidites,
                  "patrimoine financier de la fiche, moins les livrets et comptes")
        else:
            entree("projection_patrimoine")["non_repris"]["valeur_financier"] = (
                f"la fiche porte {euro(financier)} de patrimoine financier : indiquez la part des "
                "livrets et comptes, que la projection compte en trésorerie"
                if liquidites is None else
                "les livrets et comptes de la fiche dépassent le patrimoine financier total : à corriger"
            )
    for cle, champ, detail in (
        ("patrimoine_immobilier", "valeur_immobilier", "patrimoine immobilier de la fiche"),
        ("patrimoine_professionnel", "valeur_professionnel", "patrimoine professionnel de la fiche"),
    ):
        if total(cle) is not None:
            poser("projection_patrimoine", champ, total(cle), detail)
    if (total("dettes") or 0) > 0:
        entree("projection_patrimoine")["non_repris"].setdefault(
            "pret_1_capital",
            f"la fiche porte {euro(total('dettes'))} de dettes : la projection demande chaque prêt, "
            "avec son taux et sa mensualité",
        )
