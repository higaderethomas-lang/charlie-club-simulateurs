"""Le catalogue des calculateurs, tel que l'écran le lit : les cartes et leurs formulaires.

Le moteur décrit chaque champ. Ce module ajoute la valeur proposée au départ, qui peut dépendre du
jour : l'année du dernier barème, ou le taux moyen du marché.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from calculateurs_charlie.boite_a_outils.catalogue import (
    CALCULATEURS,
    FAMILLE_DU_CALCULATEUR,
    CalculateurInfo,
    ChampInfo,
    essentiels,
)
from calculateurs_charlie.boite_a_outils.comprehension import conditions_de_lancement
from calculateurs_charlie.boite_a_outils.dirigeant import millesimes_dirigeant
from calculateurs_charlie.boite_a_outils.hypotheses import hypothese_du_champ
from calculateurs_charlie.boite_a_outils.note_calcul import groupe_par_milliers
from calculateurs_charlie.fiscalite.cession_titres import millesimes_cession
from calculateurs_charlie.fiscalite.diagnostic_ir import millesimes_diagnostic
from calculateurs_charlie.fiscalite.impot_revenu import millesimes_impot
from calculateurs_charlie.fiscalite.impot_societes import millesimes_impot_societes
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements

Scalaire = bool | int | float | str


class Condition(BaseModel):
    """Un champ du même formulaire, et la réponse attendue."""

    champ: str
    valeur: str


class Seuil(BaseModel):
    """Un champ du même formulaire, et le seuil au-delà duquel la case se coche d'office."""

    champ: str
    seuil: int


class ChampCalculateur(BaseModel):
    """Un champ du formulaire d'un calculateur."""

    cle: str = Field(description="Le nom à utiliser dans `parametres`.")
    libelle: str
    genre: str = Field(description="`nombre`, `entier`, `booleen` ou `choix`.")
    choix: list[str] = Field(description="Les réponses possibles d'un champ `choix`.")
    groupe: str = Field(description="La section du formulaire, vide s'il n'y en a qu'une.")
    defaut: Scalaire | None = Field(description="La valeur proposée au départ, modifiable.")
    note_defaut: str | None = Field(description="La source d'une valeur de marché proposée.")
    defaut_au_dela: Seuil | None = Field(description="La case se coche au-delà de ce seuil.")
    aide: str
    si: Condition | None = Field(description="Le champ ne se montre que pour cette réponse.")
    sauf: Condition | None = Field(description="Le champ se cache pour cette réponse.")
    groupement: bool = Field(description="Vrai si le nombre s'écrit avec des espaces : 12 500.")


class Calculateur(BaseModel):
    """Un calculateur et son formulaire."""

    cle: str = Field(description="Le nom à utiliser dans l'adresse `/calculateurs/{cle}`.")
    nom: str
    description: str
    exemple: str = Field(description="Une demande type, en français.")
    famille: str
    requis: list[list[str]] = Field(
        description="Pour calculer, il faut au moins un champ de chaque groupe.")
    essentiels: list[str] = Field(
        description="Les champs à montrer d'abord. Vide : les montrer tous.")
    champs: list[ChampCalculateur]


def catalogue(jour: date) -> list[Calculateur]:
    """Les calculateurs dans l'ordre des cartes, avec les valeurs proposées ce jour-là."""
    return [_calculateur(c, jour) for c in CALCULATEURS]


def _calculateur(c: CalculateurInfo, jour: date) -> Calculateur:
    return Calculateur(
        cle=c.cle,
        nom=c.nom,
        description=c.description,
        exemple=c.exemple,
        famille=FAMILLE_DU_CALCULATEUR.get(c.cle, ""),
        requis=[list(groupe) for groupe in conditions_de_lancement(c.cle)],
        essentiels=list(essentiels(c.cle)),
        champs=[_champ(c.cle, ch, jour) for ch in c.champs],
    )


def _champ(calculateur: str, ch: ChampInfo, jour: date) -> ChampCalculateur:
    defaut, note = _defaut(calculateur, ch, jour)
    return ChampCalculateur(
        cle=ch.cle,
        libelle=ch.libelle,
        genre=ch.genre,
        choix=list(ch.choix),
        groupe=ch.groupe,
        defaut=defaut,
        note_defaut=note,
        defaut_au_dela=(
            Seuil(champ=ch.defaut_au_dela[0], seuil=ch.defaut_au_dela[1])
            if ch.defaut_au_dela else None
        ),
        aide=ch.aide,
        si=Condition(champ=ch.si[0], valeur=ch.si[1]) if ch.si else None,
        sauf=Condition(champ=ch.sauf[0], valeur=ch.sauf[1]) if ch.sauf else None,
        groupement=groupe_par_milliers(ch),
    )


def _defaut(calculateur: str, ch: ChampInfo, jour: date) -> tuple[Scalaire | None, str | None]:
    """La valeur proposée et sa source. Seule une hypothèse de marché a besoin d'une source."""
    if ch.defaut is not None:
        return ch.defaut, None
    annee = annee_proposee(calculateur, ch.cle, jour)
    if annee is not None:
        return annee, None
    return hypothese_du_champ(calculateur, ch.cle, jour) or (None, None)


def annee_proposee(calculateur: str, cle: str, jour: date) -> int | None:
    """La dernière année dont le barème est connu, sans dépasser l'année visée.

    Si tous les barèmes connus sont plus récents, c'est le dernier connu.
    """
    if calculateur == "per_deduction" and cle == "annee_revenus":
        # L'année du versement : son plafond est connu avant le barème de l'impôt de cette année.
        return jour.year
    annees, decalage = _baremes_du_champ(calculateur, cle)
    if not annees:
        return None
    visee = jour.year + decalage
    return max((a for a in annees if a <= visee), default=max(annees))


def _baremes_du_champ(calculateur: str, cle: str) -> tuple[tuple[int, ...], int]:
    """Les années connues pour ce champ, et le décalage de l'année visée.

    -1 : des revenus de l'an dernier, ceux du dernier avis d'imposition. 0 : une opération de
    cette année. Un champ qui n'est pas une année de barème ne rend aucune année.
    """
    if cle == "annee_revenus":
        if calculateur == "diagnostic_ir":
            return millesimes_diagnostic(), -1
        if calculateur == "investissement_locatif":
            return millesimes_prelevements(), 0  # les premiers loyers d'un achat à venir
        if calculateur in ("revenus_fonciers", "lmnp"):
            return millesimes_prelevements(), -1
        return millesimes_impot(), -1
    if cle == "annee_cession" and calculateur == "cession_titres":
        return millesimes_cession(), 0
    if cle in ("annee_cession", "annee_rachat", "annee_depart"):
        return millesimes_prelevements(), 0
    if cle == "annee":
        if calculateur == "societe_civile":
            # Il faut les deux barèmes de la même année.
            return tuple(set(millesimes_impot_societes()) & set(millesimes_prelevements())), -1
        if calculateur in ("remuneration_dirigeant", "comparaison_statuts_dirigeant"):
            return millesimes_dirigeant(), -1
        if calculateur == "comparaison_enveloppes":
            return millesimes_prelevements(), 0
    return (), 0
