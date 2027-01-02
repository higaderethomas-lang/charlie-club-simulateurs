"""Lit un document avec une IA et ne propose que ce que le code retrouve dans le texte.

1. le texte du document, page par page ;
2. l'IA propose une valeur par champ, avec la page où elle l'a lue ;
3. le code vérifie le genre, les bornes et la présence dans le texte ;
4. le conseiller valide à l'écran : rien ne sert à un calcul avant cela.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from ..champs_v1 import CHAMPS_LUS, ChampV1
from ..fiche_v1 import ValeurFiche, verifier_valeur
from .fournisseurs import Fournisseur, LectureRefusee
from .texte import SANS_TEXTE, DocumentRefuse, texte_du_document
from .verification import (
    EN_MILLIERS,
    EXTRAIT_ABSENT,
    EXTRAIT_AUTRE,
    PAS_UN_MONTANT,
    SANS_EXTRAIT,
    SIGNE_AMBIGU,
    Page,
    cite_un_extrait,
    examiner,
    extrait_utilisable,
    nombre_seul,
    normaliser,
)

__all__ = [
    "EN_MILLIERS", "EXTRAIT_ABSENT", "EXTRAIT_AUTRE", "PAS_UN_MONTANT", "PLUSIEURS_PAGES",
    "PLUSIEURS_VALEURS", "REPONSE_ILLISIBLE", "SANS_EXTRAIT", "SIGNE_AMBIGU", "Lecture", "LectureRefusee",
    "ValeurEcartee", "lire",
]

# Environ 100 000 jetons : loin des limites des modèles, et assez court pour répondre à temps.
CARACTERES_MAX = 300_000

REPONSE_ILLISIBLE = "Réponse de l'IA illisible : relancez la lecture"
PLUSIEURS_PAGES = "page citée fausse, et la valeur figure sur plusieurs autres pages"
PLUSIEURS_VALEURS = "l'IA a lu plusieurs valeurs différentes pour ce champ"
MAL_FORMEE = "valeur mal formée dans la réponse de l'IA"


class ValeurEcartee(BaseModel):
    """Une valeur lue par l'IA mais pas retenue, avec la raison à montrer."""

    cle: str
    libelle: str
    valeur: str
    motif: str


class Lecture(BaseModel):
    """Le résultat d'une lecture. `refus` est rempli quand rien n'a pu être lu."""

    valeurs: dict[str, ValeurFiche] = Field(default_factory=dict)
    ecartees: list[ValeurEcartee] = Field(default_factory=list)
    refus: str | None = None
    # Ce que l'IA n'a pas vu : pages en trop, pages scannées.
    avertissements: list[str] = Field(default_factory=list)
    # Le passage du document cité à l'appui d'une valeur, quand il a été vérifié.
    extraits: dict[str, str] = Field(default_factory=dict)


def lire(octets: bytes, nom: str, fournisseur: Fournisseur) -> Lecture:
    """Propose les valeurs d'un document. Lève `LectureRefusee` si le fournisseur ne répond pas."""
    try:
        toutes = texte_du_document(octets, nom, limite=CARACTERES_MAX)
    except DocumentRefuse as e:
        return Lecture(refus=e.motif)
    if not toutes:
        return Lecture(refus=SANS_TEXTE)
    textes, avertissements = _couper(toutes)
    reponses = _analyser(fournisseur.extraire(
        [t.replace("\u00a0", " ") for t in textes], _consigne()))
    if reponses is None:
        return Lecture(refus=REPONSE_ILLISIBLE, avertissements=avertissements)

    lecture = Lecture(avertissements=avertissements)
    # L'IA n'a vu que ces pages : la vérification ne cherche pas ailleurs.
    pages = [Page(t) for t in textes]
    document = _nom_court(nom)
    for cle, champ in CHAMPS_LUS.items():
        if cle in reponses:
            _retenir_ou_ecarter(lecture, champ, reponses[cle], pages, document)
    return lecture


def _nom_court(nom: str) -> str:
    dernier = re.split(r"[\\/]", nom)[-1]
    return "".join(c if c.isprintable() else " " for c in dernier).strip()[-200:] or "document"


def _couper(pages: list[str]) -> tuple[list[str], list[str]]:
    """Les pages envoyées à l'IA, et ce qu'il faut dire des autres."""
    gardees: list[str] = []
    avertissements = []
    reste = CARACTERES_MAX
    for page in pages:
        if len(page) > reste:
            break
        gardees.append(page)
        reste -= len(page)
    if not gardees:
        # Une première page trop longue, comme un .txt entier : on garde son début, jusqu'au dernier
        # mot entier. Un nombre en fin de coupe part aussi : la suite de ses chiffres manque.
        debut = pages[0][:CARACTERES_MAX]
        gardees = [debut.rsplit(None, 1)[0].rstrip("0123456789., \t\n\u00a0") or debut
                   if debut.strip() else debut]
        avertissements.append("Page 1 lue en partie : le document est trop long pour l'IA")
    vides = [i for i, page in enumerate(gardees, start=1) if not page.strip()]
    if vides:
        avertissements.append(
            f"Pages sans texte lisible, non lues : {', '.join(map(str, vides))}")
    if len(gardees) < len(pages):
        avertissements.append(
            f"Document trop long pour l'IA : pages {len(gardees) + 1} à {len(pages)} non lues")
    return gardees, avertissements


# --- La consigne


def _consigne() -> str:
    champs = "\n".join(_ligne_du_champ(c) for c in CHAMPS_LUS.values())
    return f"""Tu lis un document remis par un client à son conseiller en gestion de patrimoine : \
fiche de renseignements, bilan patrimonial, questionnaire investisseur ou avis d'imposition.
Relève les valeurs des champs ci-dessous et réponds par un objet JSON, sans autre texte :
{{"cle_du_champ": {{"valeur": ..., "page": 1, "extrait": "..."}}}}

Règles :
- Ne donne que des valeurs écrites dans le document. N'invente, ne calcule et ne déduis rien.
- Un champ absent du document, ou dont tu doutes, ne figure pas dans la réponse.
- « page » est le numéro de la page où la valeur est écrite.
- « extrait » recopie mot pour mot, sans dépasser 150 caractères, le passage qui porte la valeur et \
ce qu'elle désigne : « Salaires : 48 000 € », « Situation : marié ». Dans un tableau, recopie le \
libellé de la ligne puis la valeur seule. Il est obligatoire, sauf pour une date ou un code postal.
- Un montant est un nombre sans espace ni symbole : 120000 ou 1234.56. Ne convertis pas les \
montants écrits en milliers ou en millions : laisse-les de côté.
- Une date s'écrit AAAA-MM-JJ.
- Un choix reprend exactement une des valeurs de sa liste.
- La personne principale est le client ou le déclarant 1, le conjoint est le déclarant 2.

Champs :
{champs}"""


def _ligne_du_champ(champ: ChampV1) -> str:
    ligne = f"- {champ.cle} ({champ.genre}) : {champ.libelle}."
    if champ.aide:
        ligne += f" {champ.aide}"
    if champ.choix:
        ligne += " Valeurs : " + " | ".join(
            c.valeur if c.valeur == c.libelle else f"{c.valeur} ({c.libelle})" for c in champ.choix)
    return ligne


# --- La réponse de l'IA


class _Plusieurs(list):
    """Les réponses différentes données pour une même clé."""


def _reunir(paires: list[tuple[str, Any]]) -> dict[str, Any]:
    """Un objet JSON, sans perdre une clé écrite deux fois avec deux valeurs."""
    objet: dict[str, Any] = {}
    for cle, recu in paires:
        if cle not in objet:
            objet[cle] = recu
        elif isinstance(objet[cle], _Plusieurs):
            objet[cle].append(recu)
        elif _valeur_de(objet[cle]) != _valeur_de(recu):
            objet[cle] = _Plusieurs([objet[cle], recu])
    return objet


def _entier(chiffres: str) -> int | str:
    """Python refuse de lire un entier de milliers de chiffres : gardé en texte, lui seul est écarté."""
    return int(chiffres) if len(chiffres) <= 30 else chiffres


def _valeur_de(recu: Any) -> Any:
    return recu.get("valeur") if isinstance(recu, dict) else recu


def _analyser(brut: Any) -> dict[str, Any] | None:
    """Les réponses par clé, ou None si la réponse n'est pas exploitable.

    Deux formes sont lues : un objet par clé, ou une liste d'éléments qui portent leur clé.
    """
    if not isinstance(brut, str):
        return None
    # Le JSON seul, sinon ce qui va de la première à la dernière accolade : cela retire un bloc de
    # code ou une phrase d'introduction.
    for candidat in (brut, brut[max(brut.find("{"), 0):brut.rfind("}") + 1]):
        try:
            lu = json.loads(candidat, object_pairs_hook=_reunir, parse_int=_entier)
        except (ValueError, RecursionError):
            continue
        if isinstance(lu, dict) and isinstance(lu.get("valeurs"), list):
            lu = lu["valeurs"]
        if isinstance(lu, list):
            elements = [e for e in lu if isinstance(e, dict) and isinstance(e.get("cle"), str)]
            if lu and not elements:
                continue
            lu = _reunir([(e["cle"], e) for e in elements])
        if isinstance(lu, dict):
            return lu
    return None


def _retenir_ou_ecarter(
    lecture: Lecture, champ: ChampV1, recu: Any, pages: list[Page], document: str
) -> None:
    def ecarter(valeur: Any, motif: str) -> None:
        lecture.ecartees.append(ValeurEcartee(
            cle=champ.cle, libelle=champ.libelle, valeur=_lisible(valeur), motif=motif))

    if isinstance(recu, _Plusieurs):
        return ecarter([_valeur_de(r) for r in recu], PLUSIEURS_VALEURS)
    entree = recu if isinstance(recu, dict) else {"valeur": recu}
    brute, extrait = entree.get("valeur"), entree.get("extrait")
    if brute is None or brute == "":
        return None  # le champ n'est pas dans le document
    if isinstance(brute, (list, dict)):
        return ecarter(brute, MAL_FORMEE)
    valeur = _convertir(champ, brute)
    try:
        verifier_valeur(champ, valeur)
    except ValueError as e:
        return ecarter(brute, str(e))

    motifs = [examiner(page, champ, valeur, extrait) for page in pages]
    citee = _numero(entree.get("page"), len(pages))
    trouvees = [i for i, motif in enumerate(motifs, start=1) if motif is None]
    if citee not in trouvees:
        if len(trouvees) > 1:
            return ecarter(brute, PLUSIEURS_PAGES)
        if not trouvees:
            return ecarter(brute, _motif_le_plus_precis(motifs, citee))
        citee = trouvees[0]
    lecture.valeurs[champ.cle] = ValeurFiche(
        valeur=valeur, statut="proposee", source=f"{document}, page {citee}")
    if cite_un_extrait(champ) and extrait_utilisable(extrait):
        lecture.extraits[champ.cle] = " ".join(extrait.split())
    return None


def _numero(page: Any, nombre: int) -> int | None:
    if isinstance(page, str) and re.fullmatch(r"[0-9]{1,4}", page):
        page = int(page)
    valable = isinstance(page, int) and not isinstance(page, bool) and 1 <= page <= nombre
    return page if valable else None


def _motif_le_plus_precis(motifs: list[str | None], citee: int | None) -> str:
    """La raison de la page citée d'abord ; une simple absence cède devant une raison précise."""
    if citee is not None:
        motifs = [motifs[citee - 1], *motifs]
    precis = [m for m in motifs if m in (EN_MILLIERS, SIGNE_AMBIGU, PAS_UN_MONTANT, EXTRAIT_AUTRE)]
    return (precis or motifs)[0]


def _convertir(champ: ChampV1, v: Any) -> Any:
    """Met une réponse à la forme du champ quand elle n'a qu'un sens. Sinon elle reste telle quelle."""
    if isinstance(v, bool):
        return v
    if champ.genre == "choix":
        cherche = normaliser(str(v)).strip()
        for c in champ.choix:
            if cherche in (normaliser(c.valeur), normaliser(c.libelle)):
                return c.valeur
    elif champ.genre == "texte" and isinstance(v, int):
        return str(v)
    elif champ.genre == "date" and isinstance(v, str):
        m = re.fullmatch(r"([0-9]{2})[/.-]([0-9]{2})[/.-]([0-9]{4})", v.strip())
        return f"{m[3]}-{m[2]}-{m[1]}" if m else v
    elif champ.genre in ("nombre", "entier"):
        if isinstance(v, str):
            lu = nombre_seul(v)
            v = v if lu is None else lu
        if champ.genre == "entier" and isinstance(v, float) and v.is_integer():
            return int(v)
    return v


def _lisible(valeur: Any) -> str:
    texte = valeur if isinstance(valeur, str) else json.dumps(valeur, ensure_ascii=False)
    return texte.encode("utf-8", "replace").decode()[:200]
