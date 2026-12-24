"""Les produits financiers et les contrats déclarés de la fiche client."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator
from calculateurs_charlie.texte.valeurs_lues import (
    avec_accents_surs,
    est_ligne_de_total,
    sans_image_markdown,
)
from calculateurs_charlie.schemas.commun import CertitudeLue, Source, ValeurEcartee


class SupportFinancier(BaseModel):
    """Ligne de répartition d'un avoir (fonds en euros, UC, titre PEA...), issue du relevé."""

    libelle: str | None = None
    montant: float | None = None
    isin: str | None = None
    part_pct: float | None = None
    quantite: float | None = None
    prix_revient_unitaire: float | None = None
    valeur_part: float | None = None
    plus_value_latente: float | None = None
    frais_support_eur: float | None = None
    frais_support_pct: float | None = None
    retrocessions_eur: float | None = None
    retrocessions_pct: float | None = None
    retrocessions_au_distributeur: bool | None = None


class RepartitionEcartee(BaseModel):
    """Répartition en supports lue sur une autre pièce que celle retenue."""

    supports: list[SupportFinancier] = Field(default_factory=list)
    origine: str | None = None


class JustificatifReleve(BaseModel):
    """Le relevé qui atteste une ligne."""

    origine: Literal["portefeuille", "connecteur"]
    date: str | None = None
    dossier_rapport_id: str | None = None
    piece_id: str | None = None
    connecteur: str | None = None


class FluxDeLAnnee(BaseModel):
    """Les flux d'une année du contrat : valeur d'ouverture, versements, rachats, arbitrages et frais
    de la période qui finit à `date_fin`.
    """

    origine: Literal["piece", "crm", "connecteur"]
    document_id: str | None = None
    date_debut: str | None = None
    date_fin: str | None = None
    valeur_debut_eur: float | None = None
    versements_eur: float | None = None
    rachats_eur: float | None = None
    arbitrages_eur: float | None = None
    frais_preleves_eur: float | None = None
    revenus_eur: float | None = None
    revenus_verses_eur: float | None = None
    revenus_reinvestis_eur: float | None = None
    taxes_eur: float | None = None
    frais_versement_eur: float | None = None
    frais_rachat_eur: float | None = None
    frais_arbitrage_eur: float | None = None
    frais_gestion_eur: float | None = None
    frais_supports_eur: float | None = None
    retrocessions_distributeur_eur: float | None = None


def _cle_de_date(texte: str | None) -> str | None:
    """« 2010-02-01 » ou « 01/02/2010 » -> « 2010-02-01 », comparable ; None sinon."""
    brut = (texte or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", brut)
    if m:
        return m.group(0)
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", brut)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


class VersementDate(BaseModel):
    """Un versement d'un contrat d'assurance-vie, à sa date."""

    date: str | None = None
    montant: float | None = None


class ValeurDatee(BaseModel):
    """Une valeur d'un actif à une date."""

    date: str | None = None
    valeur: float | None = None
    source: str | None = None
    document_id: str | None = None


_DISPO, _AV, _VM = "Disponibilités", "Assurance-vie et capitalisation", "Valeurs mobilières"


_RETRAITE, _PRO, _IMMO, _AUTRES = (
    "Épargne retraite et salariale", "Biens professionnels", "Immobilier de rapport", "Autres placements",
)


NATURES_AVOIR: dict[str, tuple[str, str, str]] = {
    "compte_courant": ("Compte courant", "compte_courant", _DISPO),
    "compte_a_terme": ("Compte à terme", "compte_a_terme", _DISPO),
    "livret_a": ("Livret A", "livret", _DISPO),
    "ldds": ("Livret de développement durable et solidaire (LDDS)", "livret", _DISPO),
    "lep": ("Livret d'épargne populaire (LEP)", "livret", _DISPO),
    "livret_jeune": ("Livret jeune", "livret", _DISPO),
    "livret_bancaire": ("Livret bancaire fiscalisé", "livret", _DISPO),
    "cel": ("Compte épargne logement (CEL)", "livret", _DISPO),
    "pel": ("Plan d'épargne logement (PEL)", "pel", _DISPO),
    "assurance_vie": ("Assurance-vie", "assurance_vie", _AV),
    "assurance_vie_luxembourgeoise": ("Assurance-vie luxembourgeoise", "assurance_vie", _AV),
    "pep_assurance": ("Plan d'épargne populaire (PEP) en assurance", "assurance_vie", _AV),
    "capitalisation": ("Contrat de capitalisation", "capitalisation", _AV),
    "compte_titres": ("Compte-titres ordinaire", "compte_titres", _VM),
    "pea": ("PEA", "pea", _VM),
    "pea_pme": ("PEA-PME", "pea", _VM),
    "pea_jeune": ("PEA jeune", "pea", _VM),
    "produit_structure": ("Produit structuré", "compte_titres", _VM),
    "actions_gratuites": ("Actions gratuites et stock-options", "compte_titres", _VM),
    "fcpi": ("FCPI", "fcpi_fip", _VM),
    "fip": ("FIP", "fcpi_fip", _VM),
    "fcpr": ("FCPR, FPCI (capital-investissement)", "titres_non_cotes", _VM),
    "sofica": ("SOFICA", "sofica", _VM),
    "crowdfunding": ("Financement participatif", "crowdfunding", _VM),
    "opci": ("OPCI", "compte_titres", _IMMO),
    "scpi": ("Parts de SCPI", "compte_titres", _IMMO),
    "pee": ("Plan d'épargne entreprise (PEE)", "epargne_salariale", _RETRAITE),
    "pei": ("Plan d'épargne interentreprises (PEI)", "epargne_salariale", _RETRAITE),
    "perco": ("PERCO", "epargne_salariale", _RETRAITE),
    "participation": ("Participation et intéressement bloqués", "epargne_salariale", _RETRAITE),
    "cet": ("Compte épargne temps (CET)", "epargne_salariale", _RETRAITE),
    "compte_courant_associe": ("Compte courant d'associé", "compte_courant_associe", _PRO),
    "titres_non_cotes": ("Titres de société non cotée", "titres_non_cotes", _PRO),
    "parts_sociales": ("Parts sociales de banque mutualiste", "autre", _AUTRES),
    "crypto_actifs": ("Crypto-actifs", "autre", _AUTRES),
    "metaux_precieux": ("Or et métaux précieux", "autre", _AUTRES),
    "objets_collection": ("Œuvres d'art et objets de collection", "autre", _AUTRES),
    "creance": ("Prêt consenti à un tiers", "autre", _AUTRES),
}


class AvoirFinancier(BaseModel):
    # `pel` : intérêts imposables pour les plans ouverts depuis le 01/01/2018 (CGI art. 157, 9°
    # bis) ; `fcpi_fip` et `sofica` : souscriptions ouvrant une réduction d'impôt (CGI art. 199
    # terdecies-0 A, 199 unvicies).
    type: Literal[
        "compte_courant", "livret", "assurance_vie", "capitalisation",
        "pea", "compte_titres", "per", "epargne_salariale",
        "compte_a_terme", "compte_courant_associe", "autre",
        "pel", "fcpi_fip", "sofica", "titres_non_cotes", "crowdfunding",
    ] = "autre"
    type_deduit: bool = False
    etablissement: str | None = None
    email_etablissement: str | None = None
    intitule: str | None = None
    bic: str | None = None
    iban: str | None = None
    reference_contrat: str | None = None
    identifiants_crm: list[str] = Field(default_factory=list)
    date_ouverture: str | None = None
    date_anteriorite_fiscale: str | None = None

    def date_fiscale(self) -> str | None:
        """La date qui fait courir la fiscalité du contrat."""
        ouverture, anteriorite = _cle_de_date(self.date_ouverture), _cle_de_date(self.date_anteriorite_fiscale)
        if anteriorite is not None and (ouverture is None or anteriorite < ouverture):
            return self.date_anteriorite_fiscale
        return self.date_ouverture

    valeur: float | None = None
    date_valorisation: str | None = None
    heure_valorisation: str | None = None
    total_versements: float | None = None
    plus_value_latente: float | None = None
    taux_remuneration: float | None = None
    interets_annuels: float | None = None
    mode_gestion: str | None = None
    versement_annuel: float | None = None
    abondement_employeur: float | None = None
    montant_fonds_euros: float | None = None
    montant_unites_compte: float | None = None
    frais_gestion_annuels_pct: float | None = None
    frais_versement_pct: float | None = None
    frais_preleves_annee_eur: float | None = None
    flux_annuels: list[FluxDeLAnnee] = Field(default_factory=list)
    rendement_annuel_pct: float | None = None
    taux_minimum_garanti_pct: float | None = None
    taux_participation_benefices_pct: float | None = None
    annee_rendement: int | None = None
    montant_disponible: float | None = None
    versement_programme_montant: float | None = None
    versement_programme_periodicite: str | None = None
    date_dernier_versement: str | None = None
    beneficiaires: str | None = None
    avance_ou_nantissement: str | None = None
    supports: list[SupportFinancier] = Field(default_factory=list)
    titulaire: Literal["personne_1", "personne_2", "commun", "inconnu", "societe"] = "inconnu"
    titulaire_nom: str | None = None
    clause_beneficiaire: str | None = None
    confiance: float | None = None
    source: Source | None = None
    statut: str = "extrait"
    clos_le: str | None = None
    opportunite_id: str | None = None
    citation: str | None = None
    certitude: CertitudeLue = None
    montants_ecartes: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_en_conflit: dict[str, list[Any]] = Field(default_factory=dict)
    supports_ecartes: list[RepartitionEcartee] = Field(default_factory=list)
    supports_en_conflit: list[RepartitionEcartee] = Field(default_factory=list)

    justificatif_document_id: str | None = None
    justifie_a_la_main: bool = False
    justificatif_choix: dict[str, str] | None = None
    justifie_par_releve: JustificatifReleve | None = None
    sources_en_conflit: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_refuses: dict[str, list[Any]] = Field(default_factory=dict)
    champs_de_piece: list[str] = Field(default_factory=list)
    suivi_cabinet: Literal["cabinet", "ailleurs", "non_significatif"] | None = None
    horizon: Literal["court", "moyen", "long"] | None = None
    disponibilite: Literal["immediate", "disponible", "differee"] | None = None
    risque: Literal["sans_risque", "defensif", "equilibre", "dynamique", "offensif"] | None = None
    montant_actions: float | None = None
    montant_obligations: float | None = None
    montant_monetaire: float | None = None
    montant_immobilier: float | None = None
    # Encours issu des primes versées avant et après le 27/09/2017 : le prélèvement forfaitaire
    # unique ne vaut que pour les produits des secondes (CGI art. 125-0 A).
    encours_avant_27_09_2017: float | None = None
    encours_apres_27_09_2017: float | None = None
    # Part du contrat soumise à l'IFI, en % (CGI art. 972).
    part_ifi_pct: float | None = None
    assure_nom: str | None = None
    # Primes par période fiscale au décès : avant le 13/10/1998 (hors taxation), depuis cette date
    # avant les 70 ans de l'assuré (art. 990 I), après ses 70 ans (art. 757 B).
    primes_avant_13_10_1998: float | None = None
    primes_avant_70_ans: float | None = None
    primes_apres_70_ans: float | None = None
    versements_dates: list[VersementDate] = Field(default_factory=list)
    assure_2_nom: str | None = None
    valeurs_datees: list[ValeurDatee] = Field(default_factory=list)
    revalorisation_annuelle_pct: float | None = None
    sous_type_retraite: Literal[
        "madelin", "perp", "article_83", "per_individuel", "per_entreprise", "per_collectif", "per_obligatoire",
    ] | None = None
    # Versements non déduits d'un PER : le titulaire peut renoncer à la déduction (CMF, art.
    # L224-20).
    versements_non_deduits: float | None = None
    nature_avoir: Literal[
        "compte_courant", "compte_a_terme", "livret_a", "ldds", "lep", "livret_jeune", "livret_bancaire", "cel",
        "pel", "assurance_vie", "assurance_vie_luxembourgeoise", "pep_assurance", "capitalisation",
        "compte_titres", "pea", "pea_pme", "pea_jeune", "produit_structure", "actions_gratuites", "fcpi", "fip",
        "fcpr", "sofica", "crowdfunding", "opci", "scpi", "pee", "pei", "perco", "participation", "cet",
        "compte_courant_associe", "titres_non_cotes", "parts_sociales", "crypto_actifs", "metaux_precieux",
        "objets_collection", "creance",
    ] | None = None

    @model_validator(mode="after")
    def _la_nature_de_l_avoir_donne_son_type(self) -> "AvoirFinancier":
        if self.nature_avoir and self.type == "autre":
            parent = NATURES_AVOIR.get(self.nature_avoir, (None, "autre"))[1]
            if parent != "autre":
                self.type = parent
        return self

    @model_validator(mode="after")
    def _un_rib_n_est_pas_un_autre_placement(self) -> "AvoirFinancier":
        """Un RIB désigne un compte courant."""
        for nom in ("intitule", "titulaire_nom", "etablissement"):
            valeur = getattr(self, nom)
            if isinstance(valeur, str):
                propre = sans_image_markdown(valeur)
                if propre != valeur:
                    setattr(self, nom, propre or None)
        if self.intitule and intitule_d_en_tete_rib(self.intitule):
            self.intitule = None
        if self.etablissement and self.statut not in ("corrige", "valide"):
            from calculateurs_charlie.texte.noms_d_acteurs import nom_d_acteur

            if not nom_d_acteur(self.etablissement):
                self.etablissement = None
        if any(est_ligne_de_total(x.libelle, x.isin) for x in self.supports):
            self.supports = [x for x in self.supports if not est_ligne_de_total(x.libelle, x.isin)]
        if (
            self.etablissement
            and self.source is not None
            and self.source.type_piece
            and self.statut not in ("corrige", "valide")
        ):
            self.etablissement = avec_accents_surs(self.etablissement)
        for nom in ("clause_beneficiaire", "beneficiaires"):
            texte = getattr(self, nom)
            if isinstance(texte, str) and texte.strip() and not any(c.isalpha() for c in texte):
                setattr(self, nom, None)
        if (
            self.type == "autre"
            and self.source is not None
            and self.source.type_piece == "rib"
            and self.statut not in ("corrige", "valide")
        ):
            self.type = "compte_courant"
        return self


_ENTETES_RIB = (
    "code etablissement", "code banque", "code guichet", "numero de compte", "n de compte",
    "no de compte", "cle rib", "domiciliation", "iban", "bic",
)


def intitule_d_en_tete_rib(intitule: str | None) -> bool:
    if not intitule:
        return False
    sans_accent = "".join(
        c for c in unicodedata.normalize("NFD", intitule.lower()) if unicodedata.category(c) != "Mn"
    )
    forme = " ".join("".join(c if c.isalnum() else " " for c in sans_accent).split())
    return sum(1 for mot in _ENTETES_RIB if f" {mot} " in f" {forme} ") >= 2
