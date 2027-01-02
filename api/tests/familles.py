"""Dix familles inventées, pour éprouver les règles. Aucune n'existe."""

from __future__ import annotations

from datetime import date

from club_api.elements import Element
from club_api.fiche_v1 import FicheV1, Suivi

JOUR = date(2026, 9, 15)


def famille(champs: dict, elements=(), objectifs=(), prenom="Benjamin") -> FicheV1:
    return FicheV1(
        id="0" * 32, nom="GRAHAM", prenom=prenom, objectifs=list(objectifs),
        champs={c: {"valeur": v, "statut": "saisie"} for c, v in champs.items()},
        elements=[Element(id=f"{i:08x}" + "0" * 24, genre=g, valeurs=v) for i, (g, v) in enumerate(elements, 1)])


def suivre(fiche: FicheV1, piste: str, **suivi) -> FicheV1:
    return fiche.model_copy(update={"suivi": {**fiche.suivi, piste: Suivi(**suivi)}})


_SEUL = {"situation_familiale": "Célibataire", "annee_revenus": 2025, "nombre_parts": 1, "nombre_enfants": 0, "enfants_a_charge": 0}
_MARIES = {"situation_familiale": "Marié(e)", "annee_revenus": 2025, "nombre_parts": 2, "nombre_enfants": 0, "enfants_a_charge": 0}

FAMILLES = {
    "jeune_couple": famille({
        **_MARIES, "situation_familiale": "Pacsé(e)", "date_naissance": "1994-03-01", "conjoint_date_naissance": "1995-05-01",
        "revenu_imposable": 40_000, "revenu_fiscal_reference": 40_000, "tmi": "11", "revenu_salaires": 24_000, "revenu_salaires_conjoint": 20_000,
        "statut_professionnel": "Salarié(e)", "conjoint_statut_professionnel": "Salarié(e)", "testament": False, "frais_reels": 6_000,
    }, [
        ("contrat", {"type": "Livret A", "valeur": 20_000}),
        ("contrat", {"type": "PER", "valeur": 6_000, "ouverture": "2022-01-01", "versements": 6_000}),
        ("bien", {"usage": "Résidence principale", "valeur": 250_000, "achat": "2024-01-10", "prix_achat": 240_000}),
        ("credit", {"objet": "Résidence principale", "capital": 210_000, "taux": 4.5, "mensualite": 1_300, "fin": "2049-01-05", "assurance": 40,
                    "quotite_client": 50, "quotite_conjoint": 50}),
    ], ["proteger", "epargner"]),
    "dirigeant": famille({
        **_MARIES, "date_naissance": "1965-02-01", "conjoint_date_naissance": "1967-02-01", "nombre_enfants": 2,
        "regime_matrimonial": "Communauté réduite aux acquêts", "revenu_imposable": 120_000, "revenu_fiscal_reference": 125_000, "tmi": "30",
        "revenu_salaires": 100_000, "revenu_salaires_conjoint": 30_000, "statut_professionnel": "Chef d'entreprise",
        "conjoint_statut_professionnel": "Salarié(e)", "mandat_protection": False, "plafond_per": 35_000,
    }, [
        ("societe", {"nom": "Atelier", "activite": "Commerciale, artisanale ou industrielle", "valeur": 2_000_000, "prix_revient": 10_000,
                     "tresorerie": 600_000, "besoin": 200_000, "resultat": 300_000, "remuneration": 140_000, "salaries": 12, "cession": "2027-06-30"}),
        ("contrat", {"type": "Assurance-vie", "valeur": 300_000, "ouverture": "2010-04-01", "versements": 200_000, "clause": "Conjoint, puis enfants"}),
        ("contrat", {"type": "Livret A", "valeur": 80_000}),
        ("bien", {"usage": "Résidence principale", "valeur": 700_000}),
    ], ["impots", "transmettre"]),
    "retraites": famille({
        **_MARIES, "date_naissance": "1948-01-20", "conjoint_date_naissance": "1950-07-01", "nombre_enfants": 3, "petits_enfants": 5,
        "revenu_imposable": 60_000, "revenu_fiscal_reference": 60_000, "tmi": "30", "revenu_pensions": 40_000, "revenu_pensions_conjoint": 26_000,
        "statut_professionnel": "Retraité(e)", "conjoint_statut_professionnel": "Retraité(e)", "donation_entre_epoux": False, "mandat_protection": False,
        "regime_matrimonial": "Communauté réduite aux acquêts",
    }, [
        ("contrat", {"type": "Assurance-vie", "nom": "ancien", "valeur": 400_000, "ouverture": "1990-03-01", "versements": 150_000}),
        ("contrat", {"type": "Compte ou autre livret", "valeur": 180_000}),
        ("bien", {"usage": "Résidence principale", "valeur": 600_000}),
        ("bien", {"usage": "Résidence secondaire", "valeur": 300_000, "achat": "2005-01-01", "prix_achat": 120_000}),
        ("donation", {"date": "2013-03-01", "montant": 60_000, "qui": "Les deux"}),
    ], ["transmettre", "revenus"]),
    "recomposee": famille({
        **_MARIES, "date_naissance": "1975-01-01", "conjoint_date_naissance": "1978-01-01", "nombre_enfants": 3, "enfants_a_charge": 1,
        "nombre_parts": 2.5, "enfants_autre_union": 2, "enfant_1_date_naissance": "2015-01-01", "testament": False, "donation_entre_epoux": False,
        "revenu_imposable": 70_000, "tmi": "30", "revenu_salaires": 50_000, "revenu_salaires_conjoint": 28_000,
        "statut_professionnel": "Salarié(e)", "conjoint_statut_professionnel": "Salarié(e)", "patrimoine_liquidites": 5_000,
    }, objectifs=["proteger"]),
    "investisseur": famille({
        **_SEUL, "date_naissance": "1972-01-01", "revenu_imposable": 110_000, "revenu_fiscal_reference": 112_000, "tmi": "41",
        "revenu_salaires": 100_000, "statut_professionnel": "Salarié(e)", "revenu_foncier_net": 14_000, "testament": False,
    }, [
        ("bien", {"usage": "Location nue", "nom": "Lyon", "valeur": 260_000, "achat": "2006-02-01", "prix_achat": 150_000, "loyers": 12_000,
                  "charges": 6_000, "travaux": 20_000}),
        ("bien", {"usage": "Location meublée", "nom": "Lille", "valeur": 120_000, "achat": "2019-01-01", "prix_achat": 100_000, "loyers": 8_000, "charges": 2_000}),
        ("bien", {"usage": "Résidence principale", "valeur": 400_000}),
        ("credit", {"objet": "Investissement locatif", "capital": 60_000, "taux": 1.5, "mensualite": 1_000, "fin": "2031-12-05", "assurance": 25}),
        ("contrat", {"type": "Compte-titres", "valeur": 60_000}),
        ("contrat", {"type": "Compte ou autre livret", "valeur": 40_000}),
    ], ["impots"]),
    "etudiant_a_charge": famille({
        **_MARIES, "date_naissance": "1974-01-01", "conjoint_date_naissance": "1974-06-01", "nombre_enfants": 1, "enfants_a_charge": 1,
        "nombre_parts": 2.5, "enfant_1_date_naissance": "2005-09-01", "revenu_imposable": 150_000, "tmi": "30", "revenu_salaires": 90_000,
        "revenu_salaires_conjoint": 75_000, "statut_professionnel": "Salarié(e)", "conjoint_statut_professionnel": "Salarié(e)",
        "plafond_per": 8_000, "plafond_per_conjoint": 6_000, "patrimoine_financier": 120_000, "patrimoine_liquidites": 60_000,
    }, objectifs=["impots"]),
    "parent_seul": famille({
        "situation_familiale": "Divorcé(e)", "annee_revenus": 2025, "nombre_parts": 1.5, "nombre_enfants": 1, "enfants_a_charge": 1,
        "enfant_1_date_naissance": "2016-01-01", "date_naissance": "1984-01-01", "revenu_imposable": 45_000, "tmi": "30",
        "revenu_salaires": 50_000, "statut_professionnel": "Salarié(e)", "avantages_fiscaux": 12_000, "revenu_exceptionnel": 60_000,
    }, [("contrat", {"type": "Assurance-vie", "valeur": 30_000, "ouverture": "2019-03-01", "clause": "Conjoint, puis enfants", "versements": 25_000}),
        ("contrat", {"type": "PEA", "valeur": 10_000, "ouverture": "2023-01-01", "versements": 8_000}),
        ("contrat", {"type": "PEL ou CEL", "valeur": 20_000, "ouverture": "2012-09-01"})]),
    "union_libre": famille({
        "situation_familiale": "Union libre", "date_naissance": "1970-01-01", "conjoint_date_naissance": "1972-01-01", "nombre_enfants": 0,
        "enfants_a_charge": 0, "annee_revenus": 2025, "nombre_parts": 1, "revenu_imposable": 30_000, "revenu_salaires": 33_000, "testament": False,
        "statut_professionnel": "Salarié(e)", "conjoint_statut_professionnel": "Salarié(e)", "pension_estimee": 1_300,
    }),
    "fortune_immobiliere": famille({
        **_MARIES, "date_naissance": "1960-01-01", "conjoint_date_naissance": "1961-01-01", "nombre_enfants": 2, "revenu_imposable": 700_000,
        "revenu_fiscal_reference": 720_000, "tmi": "45", "revenu_salaires": 600_000, "statut_professionnel": "Salarié(e)",
        "conjoint_statut_professionnel": "Sans activité professionnelle", "regime_matrimonial": "Séparation de biens",
    }, [
        ("bien", {"usage": "Résidence principale", "valeur": 2_000_000}),
        ("bien", {"usage": "Parts de SCPI", "valeur": 300_000}),
        ("bien", {"usage": "Location nue", "nom": "Nice", "valeur": 900_000, "loyers": 20_000, "charges": 8_000, "achat": "1998-01-01", "prix_achat": 300_000}),
        ("credit", {"objet": "Résidence principale", "capital": 200_000, "taux": 1.2, "mensualite": 3_000, "fin": "2032-06-01"}),
        ("contrat", {"type": "PER", "valeur": 200_000, "ouverture": "2020-10-01", "versements": 150_000}),
    ]),
    "veuf": famille({
        "situation_familiale": "Veuf(ve)", "date_naissance": "1956-11-01", "nombre_enfants": 1, "enfants_a_charge": 0, "annee_revenus": 2025,
        "nombre_parts": 1, "revenu_imposable": 28_000, "revenu_fiscal_reference": 22_000, "revenu_pensions": 31_000, "revenu_capitaux_mobiliers": 1_500,
        "statut_professionnel": "Retraité(e)", "petits_enfants": 2,
    }, [
        ("contrat", {"type": "Assurance-vie", "valeur": 120_000, "ouverture": "2012-01-01", "versements": 90_000, "clause": "À vérifier"}),
        ("contrat", {"type": "Livret A", "valeur": 22_950}),
        ("contrat", {"type": "PER", "valeur": 60_000, "ouverture": "2020-11-01", "versements": 60_000}),
        ("bien", {"usage": "Résidence principale", "valeur": 280_000}),
    ]),
    "a_verifier": famille({
        **_MARIES, "date_naissance": "1980-01-01", "conjoint_date_naissance": "1982-01-01", "nombre_enfants": 2, "enfants_a_charge": 2,
        "enfant_1_date_naissance": "2014-01-01", "enfant_2_date_naissance": "2016-01-01", "revenu_imposable": 30_000,
        "revenu_fiscal_reference": 28_000, "revenu_salaires": 24_000, "revenu_salaires_conjoint": 9_000, "revenu_capitaux_mobiliers": 4_000,
        "statut_professionnel": "Salarié(e)", "conjoint_statut_professionnel": "Salarié(e)",
        "patrimoine_financier": 50_000, "patrimoine_liquidites": 90_000,
    }, [
        ("contrat", {"type": "Livret A", "valeur": 90_000}),
        ("bien", {"usage": "Location nue", "nom": "Brest", "valeur": 200_000, "loyers": 3_000, "charges": 2_000, "achat": "2005-10-01", "prix_achat": 80_000}),
        ("credit", {"objet": "Investissement locatif", "nom": "prêt Brest", "capital": 30_000, "taux": 3.5, "mensualite": 1_100, "fin": "2029-03-05"}),
    ]),
}
