"""Les pistes à étudier pour un client : ce que sa fiche laisse voir, chiffres à l'appui.

Une piste n'est pas un conseil. Chacune part d'une règle publique, dit ce qu'elle suppose et ce
qu'il faut demander au client. Son chiffre sort du calculateur qu'elle ouvre : l'écran et la piste ne
peuvent pas se contredire. Une donnée qui manque ne se devine pas : la règle rend une question.
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache

from pydantic import BaseModel, Field

from .champs_v1 import CHAMPS_V1
from .elements import GENRES
from .fiche_v1 import RELECTURE, FicheV1
from .regles import REGLES
from .regles.socle import Manque, Non, Piste, Recherche, Source

__all__ = ["Examen", "Piste", "examiner", "pistes"]


class QuestionUtile(BaseModel):
    """Une réponse qui débloquerait des pistes."""

    champ: str = Field(description="Le champ de la fiche, ou la sorte d'élément à décrire.")
    libelle: str
    question: str
    debloque: list[str] = Field(description="Les sujets que la réponse permettrait d'étudier.")


class SansObjet(BaseModel):
    """Une règle examinée qui n'a pas donné de piste."""

    cle: str
    theme: str
    titre: str
    raison: str
    regle: str
    source: Source


class Examen(BaseModel):
    """Le tour complet des règles pour un client."""

    regles: int = Field(description="Le nombre de règles examinées.")
    pistes: list[Piste] = Field(description="De la mieux notée à la moins bien notée.")
    questions: list[QuestionUtile] = Field(description="Celle qui débloque le plus de sujets d'abord.")
    sans_objet: list[SansObjet]


def _ordre(p: Piste) -> tuple:
    return (not p.epinglee, -p.note.total, p.echeance or date.max, -p.enjeu)


def examiner(fiche: FicheV1, *, jour: date) -> Examen:
    """Le tour des règles, gardé pour les dernières fiches : la liste des clients le redemande pour tous."""
    return _garde(fiche.model_dump_json(), jour).model_copy(deep=True)


@lru_cache(maxsize=300)
def _garde(fiche: str, jour: date) -> Examen:
    return _examiner(FicheV1.model_validate_json(fiche, context=RELECTURE), jour)


def _examiner(fiche: FicheV1, jour: date) -> Examen:
    r = Recherche(fiche, jour)
    trouvees: list[Piste] = []
    attentes: dict[str, QuestionUtile] = {}
    poids: dict[str, int] = {}
    ecartees: list[SansObjet] = []
    for d in REGLES.values():
        r.en_cours = d
        avant = len(trouvees)
        raison = "Rien à signaler avec les valeurs de la fiche."
        try:
            for piste in d.chercher(r):
                trouvees.append(piste)
        except Manque as m:
            q = attentes.setdefault(m.champ, QuestionUtile(
                champ=m.champ, libelle=CHAMPS_V1[m.champ].libelle if m.champ in CHAMPS_V1 else GENRES[m.champ].pluriel,
                question=m.question, debloque=[]))
            q.debloque.append(d.titre)
            poids[m.champ] = poids.get(m.champ, 0) + d.importance
            continue
        except Non as n:
            raison = n.args[0]
        if len(trouvees) == avant:
            ecartees.append(SansObjet(cle=d.cle, theme=d.theme, titre=d.titre, raison=raison, regle=d.principe, source=d.source))
    return Examen(
        regles=len(REGLES), pistes=sorted(trouvees, key=_ordre),
        questions=sorted(attentes.values(), key=lambda q: -poids[q.champ]), sans_objet=ecartees)


def pistes(fiche: FicheV1, *, jour: date) -> list[Piste]:
    """Les pistes de ce client, de la mieux notée à la moins bien notée."""
    return examiner(fiche, jour=jour).pistes
