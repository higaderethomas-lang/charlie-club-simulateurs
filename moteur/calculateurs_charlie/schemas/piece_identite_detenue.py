"""Une pièce d'identité détenue par une personne de la fiche client."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, model_validator
from calculateurs_charlie.schemas.commun import STATUT_LIGNE_A_CONFIRMER, Source


class PieceIdentiteDetenue(BaseModel):
    """La pièce d'identité que la fiche retient pour une personne : une seule, la plus récente."""

    type: Literal["cni", "passeport", "titre_sejour", "autre"] = "autre"
    numero: str | None = None
    date_delivrance: str | None = None
    date_expiration: str | None = None
    autorite_delivrance: str | None = None
    confiance: float | None = None
    source: Source | None = None
    statut: str = "extrait"
    champs_corriges: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _numero_d_exemple_deja_en_base(self):
        """Vide un numéro d'exemple."""
        from calculateurs_charlie.texte.nir import est_un_nir

        if self.numero and est_un_nir(self.numero):
            self.numero = None
            return self
        if "numero" in self.champs_corriges or not self.numero:
            return self
        from calculateurs_charlie.schemas.piece_identite_gardes import numero_d_exemple

        if numero_d_exemple(self.numero):
            self.numero = None
            self.statut = STATUT_LIGNE_A_CONFIRMER
        return self

    @model_validator(mode="after")
    def _autorite_qui_n_en_est_pas_une(self):
        """Vide une autorité qui n'en est pas une."""
        if "autorite_delivrance" in self.champs_corriges or not self.autorite_delivrance:
            return self
        from calculateurs_charlie.schemas.piece_identite_gardes import autorite_qui_n_en_est_pas_une

        if autorite_qui_n_en_est_pas_une(self.autorite_delivrance):
            self.autorite_delivrance = None
            return self
        from calculateurs_charlie.texte.elision import avec_les_elisions

        self.autorite_delivrance = avec_les_elisions(self.autorite_delivrance)
        return self
