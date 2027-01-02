"""Une piste racontée par l'IA : simplement, puis avec les objections du client.

L'IA ne calcule rien et n'ajoute aucune piste. Elle ne reçoit ni nom, ni date de naissance : seulement
le texte de la piste. Un chiffre qu'elle inventerait fait refuser toute sa réponse.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field, ValidationError

from .fiche_v1 import FicheV1
from .lecture.fournisseurs import Fournisseur, LectureRefusee
from .regles.socle import Piste

CHIFFRE_INVENTE = "L'IA a ajouté un chiffre absent du calcul : sa réponse est écartée. Relancez, ou gardez le texte de la piste"
REPONSE_INUTILISABLE = "Réponse de l'IA illisible : relancez"

_CONSIGNE = """Tu aides un conseiller en gestion de patrimoine à parler d'un sujet à son client, en français simple.
Le document décrit une piste à étudier. Réponds par un objet JSON, sans autre texte :
{"simple": "...", "image": "...", "objections": [{"objection": "...", "reponse": "..."}]}

Règles :
- « simple » : quatre phrases courtes au plus, pour une personne qui ne connaît pas la fiscalité.
- « image » : une comparaison de la vie courante, en une phrase, sans chiffre.
- « objections » : les trois objections les plus probables du client, et une réponse honnête à chacune.
- N'écris aucun chiffre, montant, taux, âge ou date qui ne figure pas dans le document.
- Ne recommande aucun produit, et ne dis jamais au client ce qu'il doit faire : c'est un sujet à étudier.
- Dis clairement les limites et les risques écrits dans le document."""

SCHEMA = {
    "type": "object",
    "properties": {
        "simple": {"type": "string"},
        "image": {"type": "string"},
        "objections": {"type": "array", "items": {
            "type": "object",
            "properties": {"objection": {"type": "string"}, "reponse": {"type": "string"}},
            "required": ["objection", "reponse"], "additionalProperties": False}},
    },
    "required": ["simple", "image", "objections"],
    "additionalProperties": False,
}


class Objection(BaseModel):
    objection: str = Field(max_length=500)
    reponse: str = Field(max_length=1500)


class Explication(BaseModel):
    """Un texte écrit par l'IA, à relire avant de s'en servir."""

    simple: str = Field(max_length=2000)
    image: str = Field(max_length=600)
    objections: list[Objection] = Field(max_length=5)


def texte_de_la_piste(p: Piste, fiche: FicheV1) -> str:
    """Ce qui part chez l'IA : la piste, sans le nom ni le prénom du client."""
    lignes = [
        f"Sujet : {p.titre}", f"Chiffre : {p.chiffre} {p.legende}", f"Constat : {p.constat}", f"Règle : {p.regle}",
        *(f"Suppose : {x}" for x in p.suppose),
        *(f"Solution : {s.nom}. Risque : {s.risque}. Argent bloqué : {s.bloque}. {s.attention}" for s in p.solutions),
    ]
    texte = "\n".join(lignes)
    for mot in sorted({fiche.prenom, fiche.nom, *fiche.prenom.split(), *fiche.nom.split()}, key=len, reverse=True):
        texte = re.sub(rf"(?<!\w){re.escape(mot)}(?!\w)", "le client", texte, flags=re.IGNORECASE)
    return texte


def _nombres(texte: str) -> set[str]:
    colle = re.sub(r"(?<=\d)[\s\u202f\u00a0.](?=\d{3}(?!\d))", "", texte)
    return {n.replace(",", ".").rstrip("0").rstrip(".") if "," in n else n for n in re.findall(r"\d+(?:,\d+)?", colle)}


def expliquer(p: Piste, fiche: FicheV1, fournisseur: Fournisseur) -> Explication:
    """Lève `LectureRefusee` si l'IA ne répond pas, répond mal, ou invente un chiffre."""
    document = texte_de_la_piste(p, fiche)
    brut = fournisseur.extraire([document], _CONSIGNE, SCHEMA)
    try:
        lue = Explication.model_validate(json.loads(brut[brut.index("{"):brut.rindex("}") + 1]))
    except (ValueError, ValidationError, RecursionError):
        raise LectureRefusee(REPONSE_INUTILISABLE) from None
    ecrit = " ".join([lue.simple, lue.image, *(f"{o.objection} {o.reponse}" for o in lue.objections)])
    if _nombres(ecrit) - _nombres(document):
        raise LectureRefusee(CHIFFRE_INVENTE)
    return lue
