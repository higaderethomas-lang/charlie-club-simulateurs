"""Les réglages du poste : le nom du cabinet, l'IA choisie et les clés du conseiller, dans `donnees/reglages.json`.

Les clés sont écrites en clair, dans un fichier que seul le propriétaire du compte peut lire. Elles
ne partent que vers leur fournisseur : aucune route ne les renvoie.
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

NomFournisseur = Literal["mistral", "anthropic"]
NOMS: tuple[NomFournisseur, ...] = get_args(NomFournisseur)

_journal = logging.getLogger(__name__)


class ReglagesEnregistres(BaseModel):
    """Le contenu du fichier. Une clé par fournisseur : en changer ne perd pas l'autre."""

    model_config = ConfigDict(hide_input_in_errors=True)

    fournisseur: NomFournisseur = "mistral"
    cles: dict[NomFournisseur, str] = Field(default_factory=dict, repr=False)
    cabinet: str = ""


class Reglages:
    def __init__(self, racine: Path) -> None:
        self.fichier = Path(racine) / "reglages.json"
        self._verrou = threading.Lock()

    def lire(self) -> ReglagesEnregistres:
        """Les réglages enregistrés. Un fichier absent ou abîmé vaut des réglages neufs."""
        try:
            return ReglagesEnregistres.model_validate_json(self.fichier.read_bytes())
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # L'erreur d'origine pourrait citer une clé : elle n'est pas écrite au journal.
            _journal.warning("reglages.json illisible : les clés sont à saisir de nouveau")
        return ReglagesEnregistres()

    def choisir(self, fournisseur: NomFournisseur, cle: str | None = None) -> ReglagesEnregistres:
        """Change de fournisseur, et enregistre sa clé si elle est donnée."""
        with self._verrou:
            reglages = self.lire()
            reglages.fournisseur = fournisseur
            if cle is not None:
                reglages.cles[fournisseur] = cle.strip()
            self._ecrire(reglages)
        return reglages

    def nommer_le_cabinet(self, nom: str) -> ReglagesEnregistres:
        with self._verrou:
            reglages = self.lire()
            reglages.cabinet = nom
            self._ecrire(reglages)
        return reglages

    def retirer(self, fournisseur: NomFournisseur) -> ReglagesEnregistres:
        with self._verrou:
            reglages = self.lire()
            if reglages.cles.pop(fournisseur, None) is not None:
                self._ecrire(reglages)
        return reglages

    def _ecrire(self, reglages: ReglagesEnregistres) -> None:
        """Écrit à côté puis remplace : une coupure laisse les anciens réglages entiers."""
        self.fichier.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.fichier.parent, 0o700)
        provisoire = self.fichier.with_suffix(".tmp")
        provisoire.unlink(missing_ok=True)
        # Le fichier naît avec ses droits : personne d'autre ne peut le lire, même un instant.
        descripteur = os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descripteur, "w", encoding="utf-8") as sortie:
                sortie.write(reglages.model_dump_json(indent=2))
                sortie.flush()
                os.fsync(sortie.fileno())
            os.replace(provisoire, self.fichier)
        except BaseException:
            provisoire.unlink(missing_ok=True)
            raise
