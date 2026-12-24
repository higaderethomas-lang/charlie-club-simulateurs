"""Une note structurée par thèmes."""

from __future__ import annotations

from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator
ANCIENNES_CLES = {"preoccupe": "veut", "famille": "qui"}


class FormulationNote(BaseModel):
    """Une autre formulation du même fait, avec sa source."""

    texte: str
    date: str | None = None
    source: str = ""


class FaitNote(BaseModel):
    """Un fait : son texte, sa date, sa source."""

    texte: str
    date: str | None = None
    source: str = ""
    libelle: str = ""
    valeur: str = ""
    besoin_id: str = ""
    besoin_texte: str = ""
    dit: bool = False
    formulations: list[FormulationNote] = Field(default_factory=list)


class ThemeNote(BaseModel):
    cle: str
    paragraphe: str = ""
    faits: list[FaitNote] = Field(default_factory=list)
    ecrit_par_le_conseiller: bool = False


class NoteDuConseiller(BaseModel):
    """Un ajout manuel dans un thème."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    theme: str = "qui"
    texte: str = ""
    date: str | None = None


class NoteClient(BaseModel):
    en_bref: list[str] = Field(default_factory=list)
    en_bref_ecrit_par_le_conseiller: bool = False
    themes: list[ThemeNote] = Field(default_factory=list)
    notes_du_conseiller: list[NoteDuConseiller] = Field(default_factory=list)
    mise_a_jour_le: str | None = None
    redaction: Literal["modele", "sans_modele"] | None = None
    empreinte_des_faits: str = ""
    empreinte_de_la_matiere: str = ""
    doublons: list[str] = Field(default_factory=list)
    faits_dits: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _migrer_les_cles(cls, brut):
        """Convertit d'anciennes clés de thème."""
        if not isinstance(brut, dict):
            return brut
        themes = brut.get("themes")
        if isinstance(themes, list) and any(
            isinstance(t, dict) and t.get("cle") in ANCIENNES_CLES for t in themes
        ):
            fusion: dict[str, dict] = {}
            for theme in themes:
                if not isinstance(theme, dict):
                    continue
                cle = ANCIENNES_CLES.get(theme.get("cle"), theme.get("cle"))
                if cle not in fusion:
                    fusion[cle] = {**theme, "cle": cle, "faits": list(theme.get("faits") or [])}
                    continue
                cible = fusion[cle]
                cible["paragraphe"] = " ".join(
                    p for p in (cible.get("paragraphe") or "", theme.get("paragraphe") or "") if p
                )
                cible["faits"] = cible["faits"] + list(theme.get("faits") or [])
                cible["ecrit_par_le_conseiller"] = bool(
                    cible.get("ecrit_par_le_conseiller") or theme.get("ecrit_par_le_conseiller")
                )
            brut = {**brut, "themes": list(fusion.values())}
        notes = brut.get("notes_du_conseiller")
        if isinstance(notes, list) and any(isinstance(n, dict) and n.get("theme") in ANCIENNES_CLES for n in notes):
            brut = {
                **brut,
                "notes_du_conseiller": [
                    {**n, "theme": ANCIENNES_CLES.get(n.get("theme"), n.get("theme"))} if isinstance(n, dict) else n
                    for n in notes
                ],
            }
        return brut

    def theme(self, cle: str) -> ThemeNote | None:
        return next((t for t in self.themes if t.cle == cle), None)
