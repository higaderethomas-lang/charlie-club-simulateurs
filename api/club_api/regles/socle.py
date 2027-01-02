"""Ce que toutes les règles partagent : la piste, ses solutions, sa note, et la lecture de la fiche."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, Field

from calculateurs_charlie.boite_a_outils.montants import eur
from calculateurs_charlie.calcul import calculer
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

from ..catalogue import Scalaire
from ..elements import CLIENT, CONJOINT, LES_DEUX, Element
from ..fiche_v1 import OBJECTIFS, FicheV1, preremplissage
from ..foyer import Foyer, Personne, anniversaire, lire_foyer

__all__ = ["CLIENT", "CONJOINT", "LES_DEUX", "Manque", "Non", "Piste", "Recherche", "Solution", "anniversaire",
           "euros", "eur", "kpi", "majuscule", "pct", "regle"]

# Les repères du métier, qui ne sont pas des règles de droit.
MOIS_DE_PRECAUTION = 6
AGE_DONATION = 50
AGE_BILAN_RETRAITE = 50
# Un palier ou un anniversaire se signale jusqu'à trois ans avant.
ANS_AVANT_UNE_ECHEANCE = 3
# En dessous, le sujet ne mérite pas une ligne.
ENJEU_MINIMAL = 300

Mesure = Literal["par_an", "une_fois", "a_terme", "capital", "aucune"]
Etape = Literal["maintenant", "annee", "plus_tard"]


class Source(BaseModel):
    """Le texte qui fonde la règle."""

    texte: str
    annee: int = Field(description="L'année pour laquelle la règle a été relue.")
    url: str = Field(description="La recherche de ce texte sur un site officiel.")


class Effets(BaseModel):
    """Ce qu'une solution change au budget et au patrimoine, pour recalculer un plan entier."""

    deduction: float = Field(default=0, description="Versé sur un PER et retiré du revenu imposable, chaque année d'activité. Imposé à la sortie.")
    charge: float = Field(default=0, description="Dépense existante retirée du revenu imposable, chaque année.")
    impot_an: float = Field(default=0, description="Impôt en moins chaque année, hors déduction.")
    revenu_an: float = Field(default=0, description="Revenu en plus, ou charge en moins, chaque année.")
    gain_unique: float = Field(default=0, description="Gain encaissé une seule fois.")
    donne: float = Field(default=0, description="Capital donné aux enfants.")
    titres_donnes: float = Field(default=0, description="Titres de société donnés aux enfants.")
    hors_succession: float = Field(default=0, description="Capital placé en assurance-vie avant 70 ans.")
    pendant: int | None = Field(default=None, description="Le nombre d'années des gains annuels. Vide : toujours.")


class Solution(BaseModel):
    """Une façon de traiter le sujet."""

    nom: str
    gain: float = Field(default=0, description="En euros, dans la mesure de la piste.")
    mobilise: float = Field(default=0, description="L'épargne à sortir ou à placer cette année.")
    bloque: str = Field(default="Non", description="L'argent reste-t-il disponible ?")
    risque: Literal["Faible", "Moyen", "Élevé"] = "Faible"
    reversible: bool = True
    delai: str = "Quelques semaines"
    attention: str = Field(default="", description="Le point qui peut tout changer.")
    niveau: Literal[1, 2, 3] = Field(default=1, description="1 : plan prudent. 2 : équilibré. 3 : ambitieux.")
    effets: Effets = Field(default_factory=Effets)


class Note(BaseModel):
    """La note sur 100, et ce qui la compose."""

    total: int
    gain: int = Field(description="Sur 40.")
    urgence: int = Field(description="Sur 25.")
    facilite: int = Field(description="Sur 15.")
    objectifs: int = Field(description="Sur 20.")


class Piste(BaseModel):
    """Un sujet à étudier avec le client, et le calcul qui le chiffre."""

    cle: str
    famille: str = Field(description="La clé de la règle. Une règle peut rendre une piste par bien ou par personne.")
    theme: str = Field(description="Impôts, Immobilier, Épargne et revenus, Transmission, Protection, "
                                   "Retraite, Dirigeant ou Pièges.")
    titre: str
    chiffre: str = Field(description="Le chiffre qui résume l'enjeu.")
    legende: str = Field(description="Ce que le chiffre mesure.")
    constat: str = Field(description="Ce que la fiche montre, en une ou deux phrases.")
    suppose: list[str] = Field(description="Ce que le chiffre suppose.")
    questions: list[str] = Field(description="Ce qu'il faut demander au client.")
    echeance: date | None = Field(default=None, description="La date à ne pas manquer.")
    calculateur: str | None = Field(default=None, description="Vide : aucun calcul ne chiffre ce sujet.")
    kpi: str = Field(default="", description="Le chiffre clé du calculateur qui porte la piste. Vide : le premier.")
    objet: int | None = Field(default=None, description="Le rang de la personne dans le préremplissage.")
    ajouts: dict[str, Scalaire] = Field(
        default_factory=dict, description="Les réponses que la piste ajoute à celles de la fiche.")
    parametres: dict[str, Scalaire] = Field(
        default_factory=dict, description="Toutes les réponses, celles de la fiche comprises.")
    lancable: bool = Field(default=False, description="Vrai si le calcul aboutit sans rien ajouter.")
    enjeu: float = Field(description="Le montant en jeu, en euros. Zéro : sans montant.")
    mesure: Mesure = Field(description="Gain par an, une fois, à terme, ou capital concerné.")
    objectifs: list[str] = Field(description="Les objectifs du client que la piste sert.")
    regle: str = Field(description="La règle qui fait naître la piste, en une phrase.")
    source: Source
    solutions: list[Solution] = Field(default_factory=list)
    note: Note
    etape: Etape = Field(description="Où la placer dans la feuille de route.")
    etat: Literal["a_etudier", "retenue", "ecartee", "faite"] = "a_etudier"
    raison: str = ""
    decidee_le: date | None = None
    epinglee: bool = Field(default=False, description="Le conseiller l'a mise en tête.")


class Manque(Exception):
    """Il manque une réponse. `champ` : un champ de la fiche, ou une sorte d'élément."""

    def __init__(self, champ: str, question: str):
        super().__init__(question)
        self.champ, self.question = champ, question


class Non(Exception):
    """Le client n'est pas concerné. `args[0]` dit pourquoi."""


@dataclass(frozen=True)
class Regle:
    cle: str
    theme: str
    titre: str
    objectifs: tuple[str, ...]
    principe: str
    source: Source
    facilite: int
    mesure: Mesure
    importance: int
    chercher: Callable[[Recherche], Iterator[Piste]]


REGLES: dict[str, Regle] = {}


def regle(cle: str, theme: str, titre: str, *, pour: str, principe: str, source: str, annee: int = 2026,
          facilite: int = 2, mesure: Mesure = "par_an", importance: int = 2):
    """Déclare une règle. `pour` : les objectifs servis. `facilite` : 1 long, 2 moyen, 3 rapide.
    `importance` : le poids d'une piste sans montant, de 1 à 3."""
    objectifs = tuple(pour.split())
    assert set(objectifs) <= set(OBJECTIFS) and cle not in REGLES

    def poser(chercher):
        REGLES[cle] = Regle(
            cle, theme, titre, objectifs, principe,
            Source(texte=source, annee=annee,
                   url=f"https://www.legifrance.gouv.fr/search/all?tab_selection=all&query={quote(source.split(' ; ')[0])}"),
            facilite, mesure, importance, chercher)
        return chercher
    return poser


# --- La note

_PALIERS_DE_GAIN = ((150_000, 40), (50_000, 34), (20_000, 28), (5_000, 20), (1_000, 12), (1, 5))
# Un gain annuel compte sur dix ans ; un gain lointain ou un capital protégé pèse moins qu'un gain sûr.
_POIDS = {"par_an": 10.0, "une_fois": 1.0, "a_terme": 0.5, "capital": 0.1, "aucune": 0.0}


def points_de_gain(enjeu: float, mesure: Mesure, importance: int) -> int:
    pese = enjeu * _POIDS[mesure]
    points = next((p for seuil, p in _PALIERS_DE_GAIN if pese >= seuil), 0)
    return max(points, importance * 10 if mesure in ("aucune", "capital") else 0)


def _noter(d: Regle, enjeu: float, mesure: Mesure, echeance: date | None, voulus: list[str], jour: date) -> Note:
    jours = None if echeance is None else (echeance - jour).days
    urgence = 0 if jours is None else 25 if jours <= 92 else 18 if jours <= 366 else 10
    rangs = [voulus.index(o) for o in d.objectifs if o in voulus]
    lien = 0 if not rangs else max(20 - 5 * min(rangs), 5)
    gain, facilite = points_de_gain(enjeu, mesure, d.importance), d.facilite * 5
    return Note(total=gain + urgence + facilite + lien, gain=gain, urgence=urgence, facilite=facilite, objectifs=lien)


# --- La fiche, prête pour les règles


class Recherche:
    """La fiche, son préremplissage, et de quoi lancer un calcul avec."""

    def __init__(self, fiche: FicheV1, jour: date):
        self.fiche, self.jour = fiche, jour
        self.foyer: Foyer = lire_foyer(fiche)
        self._reprises = preremplissage(fiche, jour=jour)
        self.en_cours: Regle | None = None

    # Les éléments

    def elements(self, genre: str) -> list[Element]:
        return [e for e in self.fiche.elements if e.genre == genre]

    def decrits(self, genre: str, question: str) -> list[Element]:
        """Les éléments de cette sorte, ou `Manque` si aucun n'est décrit."""
        trouves = self.elements(genre)
        if not trouves:
            raise Manque(genre, question)
        return trouves

    def biens(self, *usages: str) -> list[Element]:
        return [e for e in self.elements("bien") if not usages or e.lire("usage") in usages]

    def contrats(self, *types: str) -> list[Element]:
        return [e for e in self.elements("contrat") if not types or e.lire("type") in types]

    def titulaire(self, e: Element) -> Personne:
        return self.foyer.personnes[1] if e.lire("qui") == CONJOINT and self.foyer.couple else self.foyer.client

    def ans(self, e: Element, cle: str) -> int | None:
        """Les années entières écoulées depuis cette date."""
        depuis = e.jour(cle)
        if depuis is None:
            return None
        return self.jour.year - depuis.year - (anniversaire(depuis, self.jour.year - depuis.year) > self.jour)

    # Les champs

    def exiger(self, cle: str, question: str) -> float:
        if not self.foyer.connait(cle):
            raise Manque(cle, question)
        valeur = self.foyer.lues[cle]
        return valeur if not isinstance(valeur, int) or isinstance(valeur, bool) else float(valeur)

    def oui(self, cle: str) -> bool:
        return self.foyer.lues.get(cle) is True

    @cached_property
    def naissances(self) -> list[tuple[int, date]]:
        """(âge, date) de chaque enfant dont la date est connue."""
        return [(self.jour.year - n.year - (anniversaire(n, self.jour.year - n.year) > self.jour), n)
                for n in self.foyer.naissances_enfants]

    # L'impôt du foyer

    @cached_property
    def _declaration(self) -> dict | None:
        v = self.reprises("impot_revenu")
        if not all(v.get(c) for c in ("revenu_imposable", "situation", "nombre_parts", "annee_revenus")):
            return None
        return {c: v.get(c) for c in ("revenu_imposable", "situation", "nombre_parts", "annee_revenus", "domicile")}

    def declaration(self) -> dict:
        if self._declaration is None:
            raise Manque("revenu_imposable", "Quels sont le revenu imposable et le nombre de parts du dernier avis d'impôt ?")
        return self._declaration

    def impot(self, base: float | None = None, parts: float | None = None) -> float:
        """L'impôt du foyer, pour un autre revenu imposable ou d'autres parts."""
        d = self.declaration()
        r = calculer_impot_revenu(**{**d, "revenu_imposable": max(0.0, d["revenu_imposable"] if base is None else base),
                                     "nombre_parts": parts or d["nombre_parts"]})
        if r is None:
            raise Non("L'impôt du foyer ne se calcule pas avec ces valeurs.")
        return r.impot_du

    def economie(self, deduction: float) -> float:
        """L'impôt que fait gagner une somme retirée du revenu imposable."""
        return round(self.impot() - self.impot(self.declaration()["revenu_imposable"] - deduction), 2)

    @property
    def tranche(self) -> int:
        """La tranche marginale du foyer, en %. Zéro si elle n'est pas connue."""
        lue = self.foyer.lues.get("tmi") or self.reprises("revenus_fonciers").get("tmi_pct")
        return int(lue) if lue else 0

    @property
    def ans_d_activite(self) -> int:
        """Les années avant 67 ans, ou dix si l'âge manque."""
        age = self.foyer.client.age(self.jour)
        return 10 if age is None else max(1, 67 - age)

    # Les calculateurs

    def personnes(self, cle: str) -> list[tuple[int | None, str, dict]]:
        """(rang, libellé, valeurs) de chaque personne, ou une seule entrée sans rang."""
        entree = self._reprises.get(cle) or {"valeurs": {}, "objets": []}
        communes = _valeurs(entree["valeurs"])
        return [
            (rang, o["libelle"], {**communes, **_valeurs(o["valeurs"])})
            for rang, o in enumerate(entree["objets"])
        ] or [(None, "", communes)]

    def reprises(self, cle: str) -> dict:
        return self.personnes(cle)[0][2]

    def calculer(self, cle: str, parametres: dict) -> dict | None:
        """Le résultat, ou None si le calculateur refuse."""
        sortie = calculer(cle, parametres, jour=self.jour)
        return None if "refus" in sortie else sortie

    # La piste

    def piste(self, calculateur: str | None = None, *, cle: str = "", titre: str = "", objet: int | None = None,
              ajouts: dict | None = None, enjeu: float = 0.0, mesure: Mesure | None = None,
              echeance: date | None = None, chiffre: str | None = None, suppose=(), questions=(),
              solutions=(), **textes) -> Piste:
        d = self.en_cours
        mesure = mesure or d.mesure
        parametres = {**self.personnes(calculateur)[objet or 0][2], **(ajouts or {})} if calculateur else {}
        note = _noter(d, enjeu, mesure, echeance, self.fiche.objectifs, self.jour)
        cle = cle or d.cle
        suivi = self.fiche.suivi.get(cle)
        proche = echeance is not None and (echeance - self.jour).days <= 92
        etape = "maintenant" if proche or (d.facilite == 3 and note.total >= 45) else (
            "plus_tard" if d.facilite == 1 and (echeance is None or (echeance - self.jour).days > 366) else "annee")
        return Piste(
            cle=cle, famille=d.cle, theme=d.theme, titre=titre or d.titre, calculateur=calculateur, objet=objet,
            ajouts=ajouts or {}, parametres=parametres, enjeu=round(enjeu, 2), mesure=mesure,
            chiffre=eur(enjeu) if chiffre is None else chiffre, suppose=[x for x in suppose if x],
            questions=[x for x in questions if x], echeance=echeance, objectifs=list(d.objectifs),
            regle=d.principe, source=d.source, solutions=list(solutions), note=note,
            lancable=calculateur is not None and self.calculer(calculateur, parametres) is not None,
            etape=(suivi.quand if suivi and suivi.quand else etape),
            etat=suivi.etat if suivi else "a_etudier", raison=suivi.raison if suivi else "",
            decidee_le=suivi.le if suivi else None, epinglee=bool(suivi and suivi.epinglee), **textes)


def _valeurs(groupe: dict) -> dict:
    return {champ: v["valeur"] for champ, v in groupe.items() if v["valeur"] is not None}


def kpi(sortie: dict | None, libelle: str) -> str | None:
    """Un chiffre clé du calculateur, écrit comme à l'écran."""
    return next((k["valeur"] for k in (sortie or {}).get("kpis", ()) if k["libelle"] == libelle), None)


def euros(texte: str | None) -> float:
    """« au plus 5 281 € » vaut 5281. Zéro sans montant."""
    lu = re.search(r"\d[\d\s\u202f\u00a0]*", texte or "")
    return float(re.sub(r"\D", "", lu.group())) if lu else 0.0


def pct(nombre: float) -> str:
    return f"{round(nombre, 2):g}".replace(".", ",") + " %"


def majuscule(texte: str) -> str:
    return texte[:1].upper() + texte[1:]
