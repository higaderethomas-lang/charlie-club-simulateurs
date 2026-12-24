"""Les fiches clients sur le poste : un fichier JSON par client, dans `donnees/clients`.

Rien ne quitte l'ordinateur, et git ignore le dossier `donnees`.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .fiche_v1 import RELECTURE, FicheV1

RACINE_PAR_DEFAUT = Path(__file__).resolve().parents[2] / "donnees"
# Une fiche pèse quelques kilo-octets : au-delà, le fichier n'en est pas une.
TAILLE_MAXIMALE = 1_000_000

_PREFIXE_PROVISOIRE, _SUFFIXE_PROVISOIRE = ".fiche-", ".tmp"
_AGE_DES_PROVISOIRES_S = 24 * 3600

_IDENTIFIANT = re.compile(r"[0-9a-f]{32}")
_journal = logging.getLogger(__name__)


class IdentifiantInvalide(ValueError):
    """L'identifiant n'a pas la forme de ceux que le serveur donne."""


class FicheIntrouvable(LookupError):
    """Aucun fichier pour ce client."""


class FicheIllisible(ValueError):
    """Le fichier existe mais son contenu n'est pas une fiche."""


@dataclass
class Inventaire:
    """Les fiches lues, et le nom des fichiers abîmés."""

    fiches: list[FicheV1] = field(default_factory=list)
    illisibles: list[str] = field(default_factory=list)


class Stockage:
    def __init__(self, racine: Path = RACINE_PAR_DEFAUT) -> None:
        self.dossier = Path(racine) / "clients"

    def lister(self) -> list[FicheV1]:
        """Les fiches lisibles, par nom. `inventaire` donne aussi les fichiers abîmés."""
        return self.inventaire().fiches

    def inventaire(self) -> Inventaire:
        self._retirer_les_vieux_provisoires()
        resultat = Inventaire()
        for chemin in sorted(self.dossier.glob("*.json")):
            try:
                resultat.fiches.append(self.lire(chemin.stem))
            except FicheIntrouvable:
                continue  # supprimée entre-temps
            except (IdentifiantInvalide, FicheIllisible):
                resultat.illisibles.append(chemin.name)
                _journal.warning("fiche client illisible, laissée de côté : %s", chemin.name)
        resultat.fiches.sort(key=lambda f: (f.nom.casefold(), f.prenom.casefold(), f.id))
        return resultat

    def lire(self, identifiant: str) -> FicheV1:
        chemin = self._chemin(identifiant)
        try:
            with chemin.open("rb") as fichier:
                contenu = fichier.read(TAILLE_MAXIMALE + 1)
        except FileNotFoundError:
            raise FicheIntrouvable(identifiant) from None
        except OSError:
            raise FicheIllisible(identifiant) from None
        if len(contenu) > TAILLE_MAXIMALE:
            raise FicheIllisible(identifiant)
        # Un fichier abîmé peut faire échouer la lecture de bien des façons. L'erreur d'origine
        # citerait des données du client : elle n'est pas transmise.
        try:
            fiche = FicheV1.model_validate_json(contenu, context=RELECTURE)
        except Exception:  # noqa: BLE001
            raise FicheIllisible(identifiant) from None
        if fiche.id != identifiant:
            raise FicheIllisible(identifiant)
        return fiche

    def ecrire(self, fiche: FicheV1) -> None:
        """Écrit à côté puis remplace : une coupure laisse l'ancienne fiche entière."""
        chemin = self._chemin(fiche.id)
        # Une fiche modifiée en mémoire est revérifiée : ce qui s'écrit doit pouvoir se relire.
        contenu = FicheV1.model_validate(fiche.model_dump()).model_dump_json(indent=2)
        self.dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.dossier, 0o700)
        # mkstemp crée un fichier que seul son propriétaire peut lire.
        descripteur, provisoire = tempfile.mkstemp(
            dir=self.dossier, prefix=_PREFIXE_PROVISOIRE, suffix=_SUFFIXE_PROVISOIRE
        )
        try:
            with os.fdopen(descripteur, "w", encoding="utf-8") as sortie:
                sortie.write(contenu)
                sortie.flush()
                os.fsync(sortie.fileno())
            os.replace(provisoire, chemin)
        except BaseException:
            Path(provisoire).unlink(missing_ok=True)
            raise

    def supprimer(self, identifiant: str) -> None:
        try:
            self._chemin(identifiant).unlink()
        except FileNotFoundError:
            raise FicheIntrouvable(identifiant) from None

    def _retirer_les_vieux_provisoires(self) -> None:
        """Ce qu'une écriture coupée a laissé. Un fichier récent peut être en cours d'écriture."""
        limite = time.time() - _AGE_DES_PROVISOIRES_S
        for chemin in self.dossier.glob(f"{_PREFIXE_PROVISOIRE}*{_SUFFIXE_PROVISOIRE}"):
            try:
                if chemin.lstat().st_mtime < limite:
                    chemin.unlink()
            except OSError:
                continue  # déjà retiré, ou verrouillé : la prochaine liste réessaiera

    def _chemin(self, identifiant: str) -> Path:
        if not isinstance(identifiant, str) or not _IDENTIFIANT.fullmatch(identifiant):
            raise IdentifiantInvalide("identifiant de client mal formé")
        return self.dossier / f"{identifiant}.json"
