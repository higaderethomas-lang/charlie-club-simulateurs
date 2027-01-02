"""Lit un relevé, un tableau de prêt ou un acte : des biens, des crédits, des contrats, des donations.

Rien n'est enregistré : le conseiller relit chaque élément à l'écran, puis l'ajoute. Un montant ou une
date absents du texte sont retirés avant de lui être montrés.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from ..elements import GENRES, Element, verifier_element
from ..fiche_v1 import verifier_valeur
from .fournisseurs import Fournisseur
from .lecteur import CARACTERES_MAX, REPONSE_ILLISIBLE, _convertir, _couper, _ligne_du_champ
from .texte import SANS_TEXTE, DocumentRefuse, texte_du_document
from .verification import Page, _date_ecrite, _egal, _texte_ecrit

ELEMENTS_MAX = 40


class ElementLu(BaseModel):
    element: Element
    page: int | None = Field(description="La première page où la valeur principale est écrite.")
    retires: list[str] = Field(description="Les champs proposés par l'IA et introuvables dans le document.")


class LectureDuDetail(BaseModel):
    elements: list[ElementLu] = Field(default_factory=list)
    refus: str | None = None
    avertissements: list[str] = Field(default_factory=list)


SCHEMA = {
    "type": "object",
    "properties": {"elements": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "genre": {"type": "string", "enum": list(GENRES)},
            "valeurs": {"type": "array", "items": {
                "type": "object",
                "properties": {"cle": {"type": "string"}, "valeur": {"type": ["string", "number"]}},
                "required": ["cle", "valeur"], "additionalProperties": False}},
        },
        "required": ["genre", "valeurs"], "additionalProperties": False}}},
    "required": ["elements"],
    "additionalProperties": False,
}


def _consigne() -> str:
    genres = "\n\n".join(
        f"genre « {g.cle} » : {g.nom}\n" + "\n".join(_ligne_du_champ(c) for c in g.champs) for g in GENRES.values())
    return f"""Tu lis un document remis par un client à son conseiller en gestion de patrimoine : relevé \
d'assurance-vie, relevé de compte, tableau de remboursement, déclaration de revenus fonciers, acte de donation ou bilan.
Relève chaque élément décrit et réponds par un objet JSON, sans autre texte :
{{"elements": [{{"genre": "contrat", "valeurs": [{{"cle": "valeur", "valeur": 12000}}]}}]}}

Règles :
- Ne donne que des valeurs écrites dans le document. N'invente, ne calcule et ne déduis rien.
- Un champ absent du document, ou dont tu doutes, ne figure pas dans la réponse.
- Un élément par bien, par crédit ou par contrat. Ne compte pas deux fois le même.
- Pour un crédit, « capital » est le capital restant dû à la date la plus proche d'aujourd'hui.
- Un montant est un nombre sans espace ni symbole. Une date s'écrit AAAA-MM-JJ.
- Un choix reprend exactement une des valeurs de sa liste.

{genres}"""


def _pages_du(champ, valeur: Any, pages: list[Page]) -> list[int]:
    if champ.genre == "date":
        return [i for i, p in enumerate(pages, 1) if _date_ecrite(p, valeur)]
    if champ.genre in ("nombre", "entier"):
        return [i for i, p in enumerate(pages, 1) if any(_egal(n.valeur, float(valeur)) for n in p.nombres)]
    if champ.genre == "texte":
        return [i for i, p in enumerate(pages, 1) if _texte_ecrit(p, valeur)]
    return [0]  # un choix classe l'élément : le conseiller le relit


def _lire_un(recu: Any, pages: list[Page]) -> ElementLu | None:
    genre = GENRES.get(recu.get("genre")) if isinstance(recu, dict) else None
    if genre is None:
        return None
    lues = recu.get("valeurs")
    if isinstance(lues, list):
        lues = {v.get("cle"): v.get("valeur") for v in lues if isinstance(v, dict)}
    if not isinstance(lues, dict):
        return None
    valeurs, retires, page = {}, [], None
    for champ in genre.champs:
        valeur = lues.get(champ.cle)
        if valeur in (None, "") or isinstance(valeur, (list, dict)):
            continue
        valeur = _convertir(champ, valeur)
        try:
            verifier_valeur(champ, valeur)
        except ValueError:
            retires.append(champ.libelle)
            continue
        ou = _pages_du(champ, valeur, pages)
        if not ou:
            retires.append(champ.libelle)
            continue
        valeurs[champ.cle] = valeur
        if champ.cle == genre.essentiel and ou[0]:
            page = ou[0]
    if genre.essentiel not in valeurs:
        return None
    try:
        element = Element(genre=genre.cle, valeurs=valeurs)
        verifier_element(element)
    except (ValueError, ValidationError):
        return None
    return ElementLu(element=element, page=page, retires=retires)


def lire_le_detail(octets: bytes, nom: str, fournisseur: Fournisseur) -> LectureDuDetail:
    """Les éléments d'un document. Lève `LectureRefusee` si le fournisseur ne répond pas."""
    try:
        toutes = texte_du_document(octets, nom, limite=CARACTERES_MAX)
    except DocumentRefuse as e:
        return LectureDuDetail(refus=e.motif)
    if not toutes:
        return LectureDuDetail(refus=SANS_TEXTE)
    textes, avertissements = _couper(toutes)
    brut = fournisseur.extraire([t.replace("\u00a0", " ") for t in textes], _consigne(), SCHEMA)
    try:
        recus = json.loads(brut[brut.index("{"):brut.rindex("}") + 1])["elements"]
        assert isinstance(recus, list)
    except (ValueError, KeyError, TypeError, AssertionError, RecursionError):
        return LectureDuDetail(refus=REPONSE_ILLISIBLE, avertissements=avertissements)
    pages = [Page(t) for t in textes]
    lus = [_lire_un(x, pages) for x in recus[:ELEMENTS_MAX]]
    perdus = sum(x is None for x in lus)
    if perdus:
        avertissements.append(f"Éléments écartés, car leur montant est absent du document : {perdus}")
    return LectureDuDetail(elements=[x for x in lus if x], avertissements=avertissements)
