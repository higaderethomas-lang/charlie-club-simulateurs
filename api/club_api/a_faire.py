"""Ce qu'il y a à faire chez tous les clients : les dates qui approchent et les pistes retenues."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .fiche_v1 import FicheV1
from .pistes import examiner
from .veille import NOUVEAUTES, Nouveaute

# Au-delà, une date peut attendre le prochain passage.
JOURS_A_VENIR = 366


class ActionAFaire(BaseModel):
    client: str = Field(description="L'identifiant du client.")
    nom: str
    cle: str
    titre: str
    chiffre: str
    legende: str
    echeance: date | None
    etape: Literal["maintenant", "annee", "plus_tard"]
    etat: Literal["a_etudier", "retenue"]
    note: int


class ClientConcerne(BaseModel):
    client: str
    nom: str
    pistes: list[str]


class NouveauteDuPortefeuille(Nouveaute):
    clients: list[ClientConcerne]


class AFaire(BaseModel):
    actions: list[ActionAFaire] = Field(description="Les plus proches d'abord, puis les mieux notées.")
    nouveautes: list[NouveauteDuPortefeuille]
    ignores: list[str] = Field(description="Les clients dont les pistes n'ont pas pu être calculées.")


def a_faire(fiches: list[FicheV1], *, jour: date) -> AFaire:
    actions, ignores = [], []
    par_client = {}
    for f in fiches:
        nom = f"{f.prenom} {f.nom}"
        try:
            vues = examiner(f, jour=jour).pistes
        except Exception:  # une fiche en panne ne cache pas les autres ; l'écran la nomme
            ignores.append(nom)
            continue
        ouvertes = [p for p in vues if p.etat in ("a_etudier", "retenue")]
        par_client[f.id] = (nom, ouvertes)
        for p in ouvertes:
            proche = p.echeance is not None and 0 <= (p.echeance - jour).days <= JOURS_A_VENIR
            if p.etat == "retenue" or proche:
                actions.append(ActionAFaire(
                    client=f.id, nom=nom, cle=p.cle, titre=p.titre, chiffre=p.chiffre, legende=p.legende,
                    echeance=p.echeance, etape=p.etape, etat=p.etat, note=p.note.total))
    rang = {"maintenant": 0, "annee": 1, "plus_tard": 2}
    actions.sort(key=lambda a: (rang[a.etape], a.echeance or date.max, -a.note, a.nom))
    nouveautes = []
    for n in NOUVEAUTES:
        touches = [
            ClientConcerne(client=cle, nom=nom, pistes=titres)
            for cle, (nom, ouvertes) in par_client.items()
            if (titres := [p.titre for p in ouvertes if p.famille in n.regles])]
        nouveautes.append(NouveauteDuPortefeuille(**n.model_dump(), clients=touches))
    return AFaire(actions=actions, nouveautes=nouveautes, ignores=ignores)
