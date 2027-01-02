"""Les clients fictifs du dossier `exemples/clients`, pour essayer l'outil sans clé ni document.

Rien ne s'ajoute tout seul. La fiche ajoutée est une fiche comme les autres, à une différence
près : la source de chaque valeur dit qu'elle est fictive.
"""

from __future__ import annotations

from pathlib import Path

from .fiche_v1 import FicheV1, ValeurFiche, nouvel_id

DOSSIER = Path(__file__).resolve().parents[2] / "exemples" / "clients"
MENTION = "Exemple fictif"


def lister() -> dict[str, FicheV1]:
    """Les exemples, sous le nom de leur fichier. Un fichier abîmé est laissé de côté."""
    lus = {}
    for chemin in sorted(DOSSIER.glob("*.json")):
        try:
            lus[chemin.stem] = FicheV1.model_validate_json(chemin.read_bytes())
        except (OSError, ValueError):
            continue
    return lus


def nouvelle_fiche(exemple: FicheV1) -> FicheV1:
    """Une fiche neuve : son propre identifiant, et chaque source marquée fictive."""
    return FicheV1(id=nouvel_id(), nom=exemple.nom, prenom=exemple.prenom, revision=1, objectifs=exemple.objectifs,
                   elements=exemple.elements, champs={cle: _marquee(v) for cle, v in exemple.champs.items()})


def _marquee(valeur: ValeurFiche) -> ValeurFiche:
    source = f"{MENTION}, {valeur.source}" if valeur.source else MENTION
    # Une valeur « saisie » se montre sans source : elle passe à « validee », qui montre la sienne.
    statut = "validee" if valeur.statut == "saisie" else valeur.statut
    return valeur.model_copy(update={"source": source, "statut": statut})
