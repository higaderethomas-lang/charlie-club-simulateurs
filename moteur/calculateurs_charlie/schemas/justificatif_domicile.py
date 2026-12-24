from typing import Literal

from pydantic import Field, field_validator

from calculateurs_charlie.schemas.commun import (
    CONSIGNE_ADRESSE,
    AdresseDeDomicile,
    ChampsStrTolerants,
    DatePassee,
    EmailDuClient,
    NomDeTitulaire,
)
from calculateurs_charlie.texte.normalisation_kyc import telephone_de_particulier


class JustificatifDomicile(ChampsStrTolerants):
    """Schéma d'annotation pour un justificatif de domicile (facture EDF, quittance...)."""

    type_justificatif: Literal[
        "facture_energie",
        "attestation_contrat_energie",
        "facture_telecom", "facture_eau", "quittance_loyer",
        "avis_impot", "attestation_hebergement", "attestation_assurance_habitation",
        "echeancier", "autre",
    ] | None = Field(
        None,
        description="Nature du justificatif. Une facture d'assainissement ou d'eaux usées "
        "est une facture_eau",
    )
    emetteur: str | None = Field(
        None,
        description="Émetteur du document (EDF, Orange, bailleur, communauté de communes...) : "
        "l'organisme, jamais le nom de son bâtiment ni de son service",
    )
    titulaire: NomDeTitulaire = Field(
        None,
        description="Nom et prénom de la personne au nom de qui le document est établi. "
        "Sur une attestation d'hébergement, c'est l'HÉBERGEANT (celui qui atteste loger "
        "quelqu'un), pas la personne hébergée. Un contrat à deux titulaires les nomme tous "
        "les deux, joints par « et » (« Howard MARKS et Catherine MARKS »). Jamais une "
        "ligne d'adresse (lieu-dit, résidence, bâtiment), un libellé ou un service client",
    )
    personne_hebergee: NomDeTitulaire = Field(
        None,
        description="Sur une attestation d'hébergement uniquement : nom et prénom de la "
        "personne hébergée (celle qui est logée)",
    )
    adresse: AdresseDeDomicile = Field(
        None,
        description="Adresse complète du logement du titulaire figurant sur le justificatif "
        "(jamais celle de l'émetteur, du bailleur ou de l'agence ; sur un avis de taxe "
        "d'habitation d'une résidence secondaire, l'adresse d'envoi de l'avis, pas celle du "
        f"local imposable). {CONSIGNE_ADRESSE}",
    )
    adresse_du_courrier: AdresseDeDomicile = Field(
        None,
        description="Seulement si la pièce imprime DEUX adresses du titulaire : l'adresse "
        "d'envoi du courrier (bloc du destinataire) quand elle diffère de celle du logement "
        "(lieu de consommation, adresse du bien). Laisser vide si la pièce n'en imprime "
        "qu'une, ou si les deux sont la même",
    )
    date_document: DatePassee = Field(
        None,
        description="Date d'émission du document au format AAAA-MM-JJ (date de facture, "
        "« Fait à ..., le ... » d'une attestation). Jamais une date de naissance, "
        "d'échéance, de prélèvement, d'effet ou de début d'hébergement, ni la borne d'une "
        "période. Laisser vide si la pièce n'en porte pas",
    )
    email: EmailDuClient = Field(None, description="Adresse mail du client si elle figure sur le document")
    telephone: str | None = Field(
        None,
        description="Numéro de téléphone PERSONNEL du client, uniquement s'il figure sur "
        "le document au titre de SES coordonnées. Ne JAMAIS relever un numéro de "
        "l'émetteur (service client, assistance, dépannage, numéro vert), ni une "
        "référence de contrat, de client, de compteur ou de facture : ce sont des suites "
        "de chiffres, pas des numéros. Dans le doute, laisser vide",
    )
    qualite_occupant: Literal["proprietaire", "locataire", "heberge"] | None = Field(
        None,
        description="Ce que le document établit de l'occupant : locataire (quittance de "
        "loyer, bail), hébergé (attestation d'hébergement), propriétaire (le document le "
        "désigne explicitement comme propriétaire). Laisser vide si le document ne le dit "
        "pas : une facture d'électricité ne prouve rien de la qualité d'occupant",
    )
    montant_loyer: float | None = Field(
        None,
        description="Montant du loyer mensuel en euros sur une quittance de loyer, hors "
        "charges si les deux sont distingués",
    )
    montant_charges: float | None = Field(
        None, description="Montant mensuel des charges locatives en euros, s'il est distingué du loyer"
    )
    periode: str | None = Field(
        None,
        description="Période couverte ou facturée par le document telle qu'elle figure (ex : juin "
        "2025, du 17/11/2023 au 17/05/2024) ; jamais celle des mensualités réglées, des "
        "prélèvements ou d'un échéancier",
    )

    @field_validator("telephone")
    @classmethod
    def _un_numero_joignable_ou_rien(cls, v: str | None) -> str | None:
        """Ne garde qu'un numéro de téléphone plausible."""
        return telephone_de_particulier(v)
