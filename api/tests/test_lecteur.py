from __future__ import annotations

import base64
import json
import logging
import time
import tracemalloc
import zlib

import httpx
import pytest

from club_api.champs_v1 import CHAMPS_LUS
from club_api.fiche_v1 import CHAMPS_V1
from club_api.lecture import fournisseurs, lecteur, texte
from club_api.lecture.fournisseurs import Anthropic, LectureRefusee, Mistral
from club_api.lecture.lecteur import lire
from club_api.lecture.texte import SANS_TEXTE, texte_du_document
from club_api.lecture.vocabulaire import CHOIX
from fixtures.pdf_fictifs import (
    LU_AVIS_COMPLET,
    LU_KYC_COMPLET,
    LU_PROFIL,
    PDF_AVIS_BUFFETT,
    PDF_AVIS_COMPLET,
    PDF_AVIS_COUPLE,
    PDF_BILAN_MUNGER,
    PDF_CHIFFRE,
    PDF_KYC_COMPLET,
    PDF_PIEGE,
    PDF_QCP_GRAHAM,
    PDF_SCANNE_VIDE,
    TXT_PROFIL,
    pdf,
)

CLE = "cle-de-test-fictive"


class Brut:
    """Un fournisseur qui rend un texte tel quel et retient ce qu'on lui a envoyé."""

    def __init__(self, reponse: str):
        self.reponse, self.pages, self.consigne = reponse, None, None

    def extraire(self, pages, consigne, schema=None):
        self.pages, self.consigne = pages, consigne
        return self.reponse


def Factice(valeurs: dict) -> Brut:
    """Écrit la réponse du modèle à la main. Une valeur simple est placée en page 1."""
    return Brut(json.dumps({
        cle: v if isinstance(v, dict) else {"valeur": v, "page": 1} for cle, v in valeurs.items()
    }))


def lire_texte(contenu: str, valeurs: dict):
    return lire(contenu.encode(), "note.txt", Factice(valeurs))


def motifs(lecture) -> dict[str, str]:
    return {e.cle: e.motif for e in lecture.ecartees}


# --- Les montants


def test_valeur_presente_dans_le_texte_est_proposee():
    l = lire(PDF_AVIS_BUFFETT, "avis.pdf", Factice({"revenu_salaires": 120000}))
    assert l.valeurs["revenu_salaires"].valeur == 120000
    assert l.valeurs["revenu_salaires"].statut == "proposee"
    assert l.valeurs["revenu_salaires"].source == "avis.pdf, page 1"
    assert l.ecartees == [] and l.refus is None and l.avertissements == []


def test_montant_absent_du_texte_est_ecarte():
    l = lire(PDF_AVIS_BUFFETT, "avis.pdf", Factice({"revenu_salaires": 999999}))
    assert "revenu_salaires" not in l.valeurs
    e = l.ecartees[0]
    assert (e.cle, e.libelle, e.valeur, e.motif) == (
        "revenu_salaires", CHAMPS_V1["revenu_salaires"].libelle, "999999", "montant absent du document")


@pytest.mark.parametrize("ecrit", [
    "120 000 €", "120 000,00", "120000", "120\u00a0000 €", "120\u202f000,00 €", "120.000 €",
    "120.000,00 EUR", "120000€", "+120 000 €", "120 000 euros", "120000/an",
])
def test_montant_au_format_francais_reconnu(ecrit):
    l = lire_texte(f"Salaires : {ecrit}.", {"revenu_salaires": 120000})
    assert l.valeurs["revenu_salaires"].valeur == 120000


@pytest.mark.parametrize("ecrit", [
    "1120000 €", "1 120 000 €", "120 000 000 €", "1200000", "120 000,50 €", "A120000", "120000B",
    "120000 %", "120,000.00", "01/120000", "120.000.5", "120000.5.5",
])
def test_un_montant_ne_se_reconnait_pas_dans_un_nombre_plus_long(ecrit):
    l = lire_texte(f"Salaires : {ecrit}", {"revenu_salaires": 120000})
    assert motifs(l) == {"revenu_salaires": "montant absent du document"}


def test_12000_n_est_pas_dans_120000():
    l = lire_texte("Salaires : 120000 €", {"revenu_salaires": 12000})
    assert l.valeurs == {} and len(l.ecartees) == 1


def test_les_centimes_comptent():
    l = lire_texte("Impôt : 1 234,56 €", {"impot_net": 1234.56, "revenu_salaires": 1234})
    assert l.valeurs["impot_net"].valeur == 1234.56
    assert motifs(l) == {"revenu_salaires": "montant absent du document"}


def test_deux_colonnes_ne_forment_pas_un_seul_nombre():
    l = lire(PDF_AVIS_COUPLE, "avis.pdf", Factice(
        {"revenu_salaires": 45000, "revenu_salaires_conjoint": 120000, "dettes": 45000120000}))
    assert set(l.valeurs) == {"revenu_salaires", "revenu_salaires_conjoint"}
    assert set(motifs(l)) == {"dettes"}


@pytest.mark.parametrize("ecrit, lu", [
    ("120 k€", 120000), ("120 k€", 120), ("120k€", 120000), ("120 milliers d'euros", 120000),
    ("120 K EUR", 120), ("0,12 M€", 120000), ("0,12 M€", 0.12), ("1,2 million d'euros", 1200000),
])
def test_un_montant_en_milliers_ou_millions_est_ecarte(ecrit, lu):
    l = lire_texte(f"Immobilier : {ecrit}", {
        "patrimoine_immobilier": {"valeur": lu, "page": 1, "extrait": f"Immobilier : {ecrit}"}})
    assert motifs(l) == {"patrimoine_immobilier": lecteur.EN_MILLIERS}


def test_une_page_en_milliers_d_euros_n_est_pas_devinee():
    l = lire_texte("Bilan (en k€)\nImmobilier : 4500", {"patrimoine_immobilier": 4500})
    assert motifs(l) == {"patrimoine_immobilier": lecteur.EN_MILLIERS}


def test_montant_negatif_ecrit_avec_un_moins_colle():
    l = lire_texte("Revenus fonciers nets : -5 000 €", {"revenu_foncier_net": -5000})
    assert l.valeurs["revenu_foncier_net"].valeur == -5000
    l = lire_texte("Revenus fonciers nets : \u22125 000 €", {"revenu_foncier_net": 5000})
    assert motifs(l) == {"revenu_foncier_net": lecteur.SIGNE_AMBIGU}


@pytest.mark.parametrize("ecrit", ["- 5 000 €", "(5 000)", "(5 000 €)", "\u2212 5 000 €"])
@pytest.mark.parametrize("lu", [5000, -5000])
def test_un_signe_ambigu_est_ecarte(ecrit, lu):
    l = lire_texte(f"Revenus fonciers {ecrit}", {"revenu_foncier_net": lu})
    assert motifs(l) == {"revenu_foncier_net": lecteur.SIGNE_AMBIGU}


def test_un_deficit_lu_en_positif_est_ecarte():
    l = lire_texte("Déficit foncier : 5 000 €", {"revenu_foncier_net": 5000})
    assert motifs(l) == {"revenu_foncier_net": lecteur.SIGNE_AMBIGU}


def test_un_petit_nombre_demande_un_extrait_qui_le_contient():
    def parts(**reste):
        return lire(PDF_AVIS_BUFFETT, "avis.pdf", Factice(
            {"nombre_parts": {"valeur": 2.5, "page": 1, **reste}}))
    assert parts(extrait="Nombre de parts : 2,5").valeurs["nombre_parts"].valeur == 2.5
    assert motifs(parts()) == {"nombre_parts": lecteur.SANS_EXTRAIT}
    assert motifs(parts(extrait="Salaires : 120 000 €")) == {"nombre_parts": lecteur.EXTRAIT_AUTRE}


# --- Les pages


def test_page_fausse_corrigee_si_une_seule_autre_page_porte_la_valeur():
    for page in (1, 3, 99, 0, -1, None, "deux", True, 2.5):
        l = lire(PDF_BILAN_MUNGER, "bilan.pdf", Factice(
            {"patrimoine_financier": {"valeur": 1200000, "page": page}}))
        assert l.valeurs["patrimoine_financier"].source == "bilan.pdf, page 2"


def test_page_fausse_et_valeur_sur_plusieurs_pages_est_ecartee():
    l = lire(PDF_BILAN_MUNGER, "bilan.pdf", Factice({"patrimoine_immobilier": 850000}))
    assert motifs(l) == {"patrimoine_immobilier": lecteur.PLUSIEURS_PAGES}
    juste = {"patrimoine_immobilier": {"valeur": 850000, "page": 3}}
    l = lire(PDF_BILAN_MUNGER, "bilan.pdf", Factice(juste))
    assert l.valeurs["patrimoine_immobilier"].source == "bilan.pdf, page 3"


def test_page_absente_de_la_reponse():
    l = lire(PDF_BILAN_MUNGER, "b.pdf", Factice({"dettes": {"valeur": 90000}}))
    assert l.valeurs["dettes"].source == "b.pdf, page 3"


# --- Les autres genres


@pytest.mark.parametrize("ecrit", [
    "30/08/1930", "30.08.1930", "30-08-1930", "30 / 8 / 1930", "30 août 1930", "30 AOUT 1930",
    "1930-08-30",
])
def test_date_reconnue(ecrit):
    l = lire_texte(f"Né le {ecrit} à Omaha", {"date_naissance": "1930-08-30"})
    assert l.valeurs["date_naissance"].valeur == "1930-08-30"


@pytest.mark.parametrize("ecrit", [
    "30/08/30", "130/08/1930", "30/08/19301", "08/30/1930", "30 avril 1930", "le 30, en août 1930"])
def test_date_absente_du_texte_est_ecartee(ecrit):
    l = lire_texte(f"Né le {ecrit}", {"date_naissance": "1930-08-30"})
    assert motifs(l) == {"date_naissance": "date absente du document"}


def test_date_premier_du_mois_et_date_rendue_a_la_francaise():
    l = lire(PDF_BILAN_MUNGER, "b.pdf", Factice({"date_naissance": "01/01/1924"}))
    assert l.valeurs["date_naissance"].valeur == "1924-01-01"


def test_date_impossible_est_ecartee():
    l = lire_texte("Né le 31/02/1930", {"date_naissance": "1930-02-31"})
    assert "date existante" in motifs(l)["date_naissance"]


@pytest.mark.parametrize("extrait", ["Le couple a 7 enfants", "LE COUPLE A 7 ENFANTS"])
def test_nombre_d_enfants_avec_extrait(extrait):
    l = lire(PDF_BILAN_MUNGER, "b.pdf", Factice(
        {"nombre_enfants": {"valeur": 7, "page": 1, "extrait": extrait}}))
    assert l.valeurs["nombre_enfants"].valeur == 7
    assert type(l.valeurs["nombre_enfants"].valeur) is int
    assert l.extraits == {"nombre_enfants": extrait}


@pytest.mark.parametrize("extrait, motif", [
    (None, "SANS_EXTRAIT"), ("7", "SANS_EXTRAIT"), ("Il a 7 enfants à charge", "EXTRAIT_ABSENT"),
    ("Bilan patrimonial", "EXTRAIT_AUTRE"), (["7 enfants"], "SANS_EXTRAIT"),
    ("7 enfants " * 40, "SANS_EXTRAIT"),
])
def test_nombre_d_enfants_sans_extrait_valable(extrait, motif):
    l = lire(PDF_BILAN_MUNGER, "b.pdf", Factice(
        {"nombre_enfants": {"valeur": 7, "page": 1, "extrait": extrait}}))
    assert motifs(l) == {"nombre_enfants": getattr(lecteur, motif)}


def test_nombre_ecrit_en_lettres():
    l = lire_texte("Ils ont deux enfants.", {
        "nombre_enfants": {"valeur": 2, "page": 1, "extrait": "deux enfants"}})
    assert l.valeurs["nombre_enfants"].valeur == 2


def test_annee_dans_une_date_avec_extrait():
    l = lire(PDF_AVIS_BUFFETT, "avis.pdf", Factice(
        {"annee_revenus": {"valeur": 2024.0, "page": 1, "extrait": "sur les revenus de 2024"}}))
    assert l.valeurs["annee_revenus"].valeur == 2024


def test_choix_avec_extrait():
    l = lire(PDF_BILAN_MUNGER, "b.pdf", Factice({
        "situation_familiale": {"valeur": "marié(e)", "page": 1, "extrait": "Situation : marie sous"},
        "statut_professionnel": {"valeur": "Retraité(e)", "page": 1, "extrait": "retraité depuis"},
        "civilite": {"valeur": "Docteur", "page": 1, "extrait": "Charlie MUNGER"},
    }))
    assert l.valeurs["situation_familiale"].valeur == "Marié(e)"
    assert motifs(l)["statut_professionnel"] == lecteur.EXTRAIT_ABSENT
    assert "une des valeurs de la liste" in motifs(l)["civilite"]


def test_choix_par_libelle_et_tranche_en_nombre():
    l = lire(PDF_QCP_GRAHAM, "qcp.pdf", Factice({
        "profil_risque": {"valeur": "Équilibré", "page": 1, "extrait": "Profil retenu : équilibré"},
        "tmi": {"valeur": 30, "page": 1, "extrait": "Tranche marginale d'imposition : 30 %"},
        "horizon_placement_ans": {"valeur": 8, "page": 1, "extrait": "placement : 8 ans"},
        "code_postal": 75008,
    }))
    assert {c: v.valeur for c, v in l.valeurs.items()} == {
        "profil_risque": "equilibre", "tmi": "30", "horizon_placement_ans": 8,
        "code_postal": "75008"}


@pytest.mark.parametrize("cle, valeur, extrait", [
    ("profil_risque", "offensif", "Profil retenu : équilibré"),
    ("situation_familiale", "Divorcé(e)", "Situation : mariée"),
    ("civilite", "M.", "Mme BUFFETT"),
])
def test_un_extrait_qui_nomme_un_autre_choix_est_ecarte(cle, valeur, extrait):
    l = lire_texte(extrait, {cle: {"valeur": valeur, "page": 1, "extrait": extrait}})
    assert motifs(l) == {cle: lecteur.EXTRAIT_AUTRE}


def test_un_petit_nombre_ne_se_lit_pas_dans_la_fin_d_un_grand():
    l = lire_texte("Soit 1 500 € d'impôt", {
        "impot_net": {"valeur": 500, "page": 1, "extrait": "500 € d'impôt"}})
    assert motifs(l) == {"impot_net": lecteur.EXTRAIT_AUTRE}


def test_la_tranche_doit_figurer_dans_l_extrait():
    l = lire(PDF_QCP_GRAHAM, "qcp.pdf", Factice(
        {"tmi": {"valeur": "41", "page": 1, "extrait": "Tranche marginale d'imposition : 30 %"}}))
    assert motifs(l) == {"tmi": lecteur.EXTRAIT_AUTRE}


def test_code_postal_entier_seulement():
    l = lire_texte("Dossier 1750081", {"code_postal": "75008"})
    assert motifs(l) == {"code_postal": "texte absent du document"}


@pytest.mark.parametrize("valeurs, extrait_du_motif", [
    ({"nombre_enfants": 45}, "au plus 20"), ({"revenu_salaires": -120000}, "au moins 0"),
    ({"revenu_salaires": True}, "attend un nombre"), ({"nombre_enfants": 2.5}, "nombre entier"),
    ({"revenu_salaires": "beaucoup"}, "attend un nombre"), ({"code_postal": "Paris"}, "forme"),
])
def test_bornes_et_genres(valeurs, extrait_du_motif):
    l = lire(PDF_AVIS_BUFFETT, "a.pdf", Factice(valeurs))
    assert l.valeurs == {} and extrait_du_motif in l.ecartees[0].motif


def test_montant_rendu_en_texte():
    l = lire(PDF_AVIS_BUFFETT, "a.pdf", Factice({"revenu_salaires": "120 000 €"}))
    assert l.valeurs["revenu_salaires"].valeur == 120000


# --- Documents entiers


@pytest.mark.parametrize("sans_extrait", [False, True])
@pytest.mark.parametrize("octets, nom, lu", [
    (PDF_AVIS_COMPLET, "avis.pdf", LU_AVIS_COMPLET), (PDF_KYC_COMPLET, "kyc.pdf", LU_KYC_COMPLET),
    (TXT_PROFIL, "profil.txt", LU_PROFIL),
], ids=["avis", "kyc", "profil"])
def test_un_document_realiste_est_repris_en_entier(octets, nom, lu, sans_extrait):
    reponse = {}
    for cle, (valeur, extrait) in lu.items():
        grand = CHAMPS_V1[cle].genre == "nombre" and abs(valeur) >= 1000
        reponse[cle] = {"valeur": valeur, "page": 1,
                        "extrait": "" if sans_extrait and grand else extrait}
    l = lire(octets, nom, Factice(reponse))
    assert motifs(l) == {}
    assert {c: v.valeur for c, v in l.valeurs.items()} == {c: v for c, (v, _) in lu.items()}


# --- Ce qui ressemble à la valeur sans l'être


@pytest.mark.parametrize("contenu, cle, valeur", [
    ("Domicile : 75008 Paris", "revenu_salaires", 75008),
    ("Code postal : 75008", "revenu_salaires", 75008),
    ("Domicile : 06000 Nice", "revenu_salaires", 6000),
    ("Revenus de 2024", "revenu_salaires", 2024), ("30 août 1930", "revenu_salaires", 1930),
    ("né le 30.08.1930", "revenu_salaires", 1930), ("30-08-1930", "revenu_salaires", 1930),
    ("Avis n° 48000", "revenu_salaires", 48000), ("Tel 06 12 345 678", "dettes", 12345678),
    ("SIREN 123 456 780", "dettes", 123456780), ("123\u00a0456\u00a0780", "dettes", 123456780),
    ("IBAN FR76 3000 4000", "dettes", 3000), ("IBAN FR76 3000 4000", "dettes", 4000),
    ("12 500\n000", "dettes", 12500), ("12 500\n000", "dettes", 12500000),
    ("Salaires 45 120 000", "revenu_salaires", 45120000),
    ("Salaires 45 120 000", "revenu_salaires", 120000),
    ("Salaires 45\t120 000", "revenu_salaires", 45120000),
    ("Total 1 120 000", "revenu_salaires", 120000),
    ("Surface 1200 m2", "patrimoine_immobilier", 1200),
    ("Surface 1200 m²", "patrimoine_immobilier", 1200), ("120000 USD", "revenu_salaires", 120000),
    ("$ 120000", "revenu_salaires", 120000), ("120000 francs", "revenu_salaires", 120000),
    ("1200 parts", "patrimoine_financier", 1200), ("Contrat 1234567", "dettes", 1234567),
    ("Référence client 48213", "revenu_salaires", 48213), ("RCS Paris 48213", "dettes", 48213),
])
def test_un_nombre_qui_n_est_pas_un_montant(contenu, cle, valeur):
    for extrait in ("", contenu.replace("\n", " ")):
        l = lire_texte(contenu, {cle: {"valeur": valeur, "page": 1, "extrait": extrait}})
        assert l.valeurs == {} and len(l.ecartees) == 1


@pytest.mark.parametrize("contenu, valeur", [
    ("Montants en milliers\nSalaires 1200", 1200), ("Montants exprimés en K€\nSalaires 1200", 1200),
    ("Montants en keuros\nSalaires 1200", 1200), ("Salaires (k€) 1200", 1200), ("120 KEUR", 120000),
])
def test_une_unite_en_tete_de_page(contenu, valeur):
    assert motifs(lire_texte(contenu, {"revenu_salaires": valeur})) == {
        "revenu_salaires": lecteur.EN_MILLIERS}


@pytest.mark.parametrize("contenu", [
    "Revenus fonciers : 5 000-", "Revenus fonciers : 5 000 €-", "Perte foncière 5 000",
    "Déficit foncier\n5 000", "Déficit foncier\r\n5 000", "Déficit foncier\t5 000",
    "Résultat foncier (5 000 euros)", "Résultat foncier négatif : 5 000",
])
def test_une_perte_n_est_pas_un_revenu(contenu):
    assert motifs(lire_texte(contenu, {"revenu_foncier_net": 5000})) == {
        "revenu_foncier_net": lecteur.SIGNE_AMBIGU}


def test_un_deficit_sur_une_autre_ligne_ne_gene_pas():
    l = lire_texte("Déficits antérieurs\nRevenus fonciers nets 6 400", {"revenu_foncier_net": 6400})
    assert "revenu_foncier_net" in l.valeurs


@pytest.mark.parametrize("contenu, valeur", [
    ("Salaires 45 000 38 000 83 000", 38000), ("1AJ 120 000", 120000), ("Salaires 72500 48300", 72500),
    ("Salaires - 120 000 €", 120000), ("Salaires \u2013 120 000 €", 120000),
    ("Salaires : 120'000 €", 120000), ("Total 1 250 000 €", 1250000),
    ("Total 1\u00a0250\u00a0000", 1250000), ("Salaires 2024 : 2 024 €", 2024),
    ("Salaires 75008 euros", 75008), ("Salaires 72500 nets", 72500),
])
def test_un_montant_sans_piege_reste_accepte(contenu, valeur):
    assert lire_texte(contenu, {"revenu_salaires": valeur}).valeurs["revenu_salaires"].valeur == valeur


def test_une_deduction_apres_un_tiret_reste_ambigue():
    l = lire_texte("Déduction - 7 250 €", {"revenu_salaires": 7250})
    assert motifs(l) == {"revenu_salaires": lecteur.SIGNE_AMBIGU}


def test_l_extrait_d_un_montant_dit_ou_il_est_ecrit():
    def salaires(extrait):
        return lire_texte("Total 90 000 €\nSalaires : 48 000 €\tprimes", {
            "revenu_salaires": {"valeur": 48000, "page": 1, "extrait": extrait}})
    assert salaires("Salaires : 48 000 €").extraits == {"revenu_salaires": "Salaires : 48 000 €"}
    assert motifs(salaires("Total 90 000 €")) == {"revenu_salaires": lecteur.EXTRAIT_AUTRE}
    assert motifs(salaires("Total 48 000 €")) == {"revenu_salaires": lecteur.EXTRAIT_ABSENT}


FAMILLE, RISQUE, STATUT = "situation_familiale", "profil_risque", "statut_professionnel"


@pytest.mark.parametrize("contenu, cle, valeur, extrait", [
    ("Monsieur est non marié", FAMILLE, "Marié(e)", "Monsieur est non marié"),
    ("Monsieur est non marié", FAMILLE, "Marié(e)", "marié"),
    ("Monsieur n'est pas marié", FAMILLE, "Marié(e)", "n'est pas marié"),
    ("Retraité ? Non, en CDI", STATUT, "Retraité(e)", "Retraité"),
    ("Marié : non", FAMILLE, "Marié(e)", "Marié"),
    ("ex-marié divorcé", FAMILLE, "Marié(e)", "ex-marié divorcé"),
    ("Madame est veuve", FAMILLE, "Marié(e)", "Madame est veuve"),
    ("Madame est divorcée", FAMILLE, "Marié(e)", "Madame est divorcée"),
    ("Madame Marie GRAHAM", FAMILLE, "Marié(e)", "Madame Marie GRAHAM"),
    ("SITUATION DE MARIE GRAHAM", FAMILLE, "Marié(e)", "SITUATION DE MARIE GRAHAM"),
    ("Le client habite à Paris", FAMILLE, "Marié(e)", "Le client habite à Paris"),
    ("Situation : [ ] Marié [x] Célibataire", FAMILLE, "Marié(e)", "[ ] Marié"),
    ("Situation : [ ] Marié [x] Célibataire", FAMILLE, "Marié(e)", "Marié"),
    ("Situation : \u2610 Marié \u2612 Célibataire", FAMILLE, "Marié(e)", "Situation : \u2610 Marié"),
    ("Situation : \u2610 Marié \u2612 Célibataire", FAMILLE, "Marié(e)", "\u2610 Marié \u2612 Célibataire"),
    ("Marié \u2612 Célibataire \u2610", FAMILLE, "Célibataire", "Célibataire"),
    ("Célibataire Marié Pacsé Divorcé", FAMILLE, "Marié(e)", "Marié"),
    ("Célibataire\nMarié\nPacsé", FAMILLE, "Marié(e)", "Marié"),
    ("Profil : tout sauf offensif", RISQUE, "offensif", "tout sauf offensif"),
    ("Profil : tout sauf offensif", RISQUE, "offensif", "offensif"),
    ("Le client habite à Paris", RISQUE, "offensif", "Le client habite"),
    ("Profil prudent", RISQUE, "equilibre", "Profil"),
    ("Mme GRAHAM", "civilite", "M.", "Mme GRAHAM"),
    ("Monsieur GRAHAM", "civilite", "Mme", "Monsieur GRAHAM"),
    ("Monsieur et Madame GRAHAM", "civilite", "M.", "Monsieur et Madame GRAHAM"),
    ("Retraite prévue. Statut : salarié", STATUT, "Retraité(e)", "Statut"),
    ("Retraite prévue à 64 ans", STATUT, "Retraité(e)", "Retraite prévue à 64 ans"),
    ("Travailleur non salarié", STATUT, "Salarié(e)", "salarié"),
    ("Communauté universelle avec attribution intégrale", "regime_matrimonial",
     "Communauté universelle", "Communauté universelle"),
    ("Abattement de 30 euros", "tmi", "30", "Abattement de 30 euros"),
    ("Abattement de 30 %", "tmi", "30", "Abattement de 30 %"),
    ("Taux moyen d'imposition : 11 %", "tmi", "11", "Taux moyen d'imposition : 11 %"),
    ("Tranches : 11 % puis 30 %", "tmi", "30", "Tranches : 11 % puis 30 %"),
    ("Elle a deux chiens et sans enfant", "nombre_enfants", 2, "Elle a deux chiens"),
    ("Elle a deux chiens et sans enfant", "nombre_enfants", 2, "Elle a deux chiens et sans enfant"),
    ("Il a 3 biens", "nombre_enfants", 3, "Il a 3 biens"),
    ("Pas 2 enfants mais trois", "nombre_enfants", 2, "Pas 2 enfants"),
    ("3 enfants dont 1 à charge", "enfants_a_charge", 3, "3 enfants dont 1 à charge"),
    ("3 enfants dont 1 à charge", "nombre_enfants", 1, "3 enfants dont 1 à charge"),
    ("Avis établi en 2025", "annee_revenus", 2025, "Avis établi en 2025"),
    ("Contrat ouvert depuis 8 ans", "horizon_placement_ans", 8, "Contrat ouvert depuis 8 ans"),
])
def test_un_extrait_qui_ne_dit_pas_la_valeur(contenu, cle, valeur, extrait):
    l = lire_texte(contenu, {cle: {"valeur": valeur, "page": 1, "extrait": extrait}})
    assert l.valeurs == {} and motifs(l) == {cle: lecteur.EXTRAIT_AUTRE}


@pytest.mark.parametrize("contenu, cle, valeur, extrait", [
    ("Madame est veuve", FAMILLE, "Veuf(ve)", "Madame est veuve"),
    ("Situation : \u2610 Marié \u2612 Célibataire", FAMILLE, "Célibataire", "Célibataire"),
    ("Situation : [x] Marié [ ] Célibataire", FAMILLE, "Marié(e)", "[x] Marié [ ] Célibataire"),
    ("Marié \u2612 Célibataire \u2610", FAMILLE, "Marié(e)", "Marié"),
    ("SITUATION : MARIE", FAMILLE, "Marié(e)", "SITUATION : MARIE"),
    ("Marié sous le régime de la communauté", FAMILLE, "Marié(e)", "Marié sous le régime"),
    ("Vie maritale", FAMILLE, "Union libre", "Vie maritale"),
    ("Profil : o\ufb00ensif", RISQUE, "offensif", "Profil : offensif"),
    ("Gérant, TNS", STATUT, "Travailleur non salarié (TNS)", "TNS"),
    ("Statut : travailleur non salarié", STATUT, "Travailleur non salarié (TNS)", "travailleur non salarié"),
    ("M BUFFETT WARREN", "civilite", "M.", "M BUFFETT WARREN"),
    ("Situation : marié\nMonsieur est salarié", "civilite", "M.", "Monsieur est"),
    ("Tranche à 30", "tmi", "30", "Tranche à 30"),
    ("Sans enfant", "nombre_enfants", 0, "Sans enfant"),
    ("Contrat 150 000 €, cadre en CDI", STATUT, "Salarié(e)", "cadre en CDI"),
    ("Il souhaite investir sur 10 ans", "horizon_placement_ans", 10, "investir sur 10 ans"),
    ("Personnes à charge : 2", "enfants_a_charge", 2, "Personnes à charge : 2"),
    ("3 enfants dont 1 à charge", "enfants_a_charge", 1, "3 enfants dont 1 à charge"),
    ("3 enfants dont 1 à charge", "nombre_enfants", 3, "3 enfants dont 1 à charge"),
    ("Horizon : plus de 8 ans", "horizon_placement_ans", 8, "Horizon : plus de 8 ans"),
    ("né le 30 08 1930", "date_naissance", "1930-08-30", ""),
])
def test_un_extrait_qui_dit_la_valeur(contenu, cle, valeur, extrait):
    l = lire_texte(contenu, {cle: {"valeur": valeur, "page": 1, "extrait": extrait}})
    assert motifs(l) == {} and l.valeurs[cle].valeur == valeur


REGIME, TMI, HORIZON = "regime_matrimonial", "tmi", "horizon_placement_ans"
WINGDINGS = "\uf0a8 Monsieur \uf0fe Madame"


@pytest.mark.parametrize("contenu, cle, valeur, extrait", [
    ("TMI : ☐ 11 % ☒ 30 %", TMI, "11", "TMI : ☐ 11 %"),
    ("TMI : ☐ 11 % ☒ 30 %", TMI, "11", ""),
    ("TMI : ¨ 11 % þ 30 %", TMI, "11", "TMI : ¨ 11 %"), ("11 %\n30 %\n41 %", TMI, "30", ""),
    ("TMI : 11 % 30 % 41 %", TMI, "30", "30 %"), ("Taux de rendement\n☒ 11 %", TMI, "11", ""),
    ("Horizon : ☐ 3 ans ☒ 8 ans", HORIZON, 3, "Horizon : ☐ 3 ans"),
    ("Horizon : ☐ 3 ans ☒ 8 ans", HORIZON, 3, ""),
    ("Horizon : o 3 ans x 8 ans", HORIZON, 3, ""), ("Horizon : ¨ 3 ans", HORIZON, 3, ""),
    ("Horizon : 3 ans 8 ans", HORIZON, 3, "Horizon : 3 ans"),
    ("Durée de détention du contrat\n☒ 8 ans", "nombre_enfants", 8, ""),
    ("Ancienneté du contrat\n☐ 3 ans\n☒ 8 ans", HORIZON, 8, "☒ 8 ans"),
    ("Situation familiale : Célibataire\nMarié\nPacsé", FAMILLE, "Célibataire", "Situation familiale : Célibataire"),
    ("Situation familiale\tCélibataire\n\tMarié\n\tPacsé", FAMILLE, "Célibataire", ""),
    ("Situation familiale : Célibataire\n\n \nMarié", FAMILLE, "Célibataire", "Situation familiale : Célibataire"),
    ("Situation : Célibataire\nMarié Pacsé", FAMILLE, "Célibataire", "Situation : Célibataire"),
    ("Profil : prudent\nÉquilibré\nDynamique", RISQUE, "prudent", "Profil : prudent"),
    ("TMI : 11 %\n30 %\n41 %", TMI, "11", "TMI : 11 %"), ("TMI : 11\n30\n41", TMI, "11", "TMI : 11"),
    ("Horizon : 3 ans\n5 ans\n8 ans", HORIZON, 3, "Horizon : 3 ans"),
    ("Civilité : Monsieur\nMadame", "civilite", "M.", "Civilité : Monsieur"),
    ("Civilité : Monsieur\n\nMadame", "civilite", "Mme", "Madame"),
    ("Client ☐ M. ☒ Mme", "civilite", "M.", ""), ("Conjoint ☐ M. ☒ Mme", "civilite", "Mme", ""),
    ("Client ☒ marié ☐", FAMILLE, "Marié(e)", ""), ("Autre ☒ marié ☐ veuf", FAMILLE, "Marié(e)", ""),
    ("Marié : ☐ Oui ☒ Non", FAMILLE, "Marié(e)", ""), ("Marié : ☒ Oui ☒ Non", FAMILLE, "Marié(e)", ""),
    ("Déjà été marié : ☒ Oui ☐ Non", FAMILLE, "Marié(e)", ""),
    ("Marié ou pacsé : ☒ Oui ☐ Non", FAMILLE, "Pacsé(e)", ""),
    ("Marié : ☒ Oui ☐ Non\nPacsé : ☒ Oui ☐ Non", FAMILLE, "Marié(e)", "Marié : ☒ Oui"),
    ("Horizon : 3 ou 5 ans", HORIZON, 3, ""), ("Enfants : 1, 2, 3", "nombre_enfants", 1, ""),
    ("Horizon : ☐ moins de 3 ans ☒ plus de 8 ans", HORIZON, 3, ""),
    ("Marié ✗ Pacsé ✓", FAMILLE, "Marié(e)", ""), ("Situation : ( ) Marié (o) Pacsé", FAMILLE, "Marié(e)", ""),
    ("Profil : dynamique ou offensif", RISQUE, "offensif", ""), ("M. / Mme GRAHAM", "civilite", "M.", ""),
    ("Enfants : ☐ 1 ☒ 2", "nombre_enfants", 1, ""), ("Enfants : 1 2 3", "nombre_enfants", 1, ""),
    ("1\nEnfant 1", "nombre_enfants", 1, "1 Enfant"), ("Enfants\n1", "nombre_enfants", 1, ""),
    ("¨ Monsieur þ Madame", "civilite", "M.", "¨ Monsieur"),
    ("¨ Monsieur þ Madame", "civilite", "Mme", "þ Madame"),
    (WINGDINGS, "civilite", "M.", "Monsieur"), ("\uf0a8 Monsieur", "civilite", "M.", "Monsieur"),
    ("¨ Monsieur", "civilite", "M.", ""), ("o Monsieur\nx Madame", "civilite", "M.", "o Monsieur"),
    ("Civilité : o Monsieur x Madame", "civilite", "M.", "Civilité : o Monsieur"),
    ("_ Monsieur X Madame", "civilite", "M.", "Monsieur"),
    ("[_] Monsieur [X] Madame", "civilite", "M.", "Monsieur"), ("[_] Monsieur", "civilite", "M.", ""),
    ("Monsieur Madame", "civilite", "M.", "Monsieur"), ("Monsieur\tMadame", "civilite", "Mme", "Madame"),
    ("Monsieur\n☐\nMadame\n☒", "civilite", "M.", "Monsieur"),
    ("Marié / Pacsé (rayer la mention inutile)", FAMILLE, "Marié(e)", "Marié"),
    ("Marié : oui / non", FAMILLE, "Marié(e)", "Marié : oui"),
    ("Marié : ☐ oui ☒ non", FAMILLE, "Marié(e)", "Marié"),
    ("Profil : prudent à équilibré", RISQUE, "prudent", "Profil : prudent"),
    ("Monsieur est salarié, Madame est retraitée", STATUT, "Salarié(e)", "Monsieur est salarié"),
    ("☒ Marié ☒ Célibataire", FAMILLE, "Marié(e)", "☒ Marié"),
    ("Situation : Marié\n☒ Pacsé", FAMILLE, "Pacsé(e)", "☒ Pacsé"),
    ("☒ Marié\n☒ Célibataire", FAMILLE, "Marié(e)", "☒ Marié"),
    ("Autre ☒ Marié ☐ Date : 3", FAMILLE, "Marié(e)", "☒ Marié"),
    ("Situation : ☒ Autre ☐ Marié ☒\nDivorcé", FAMILLE, "Marié(e)", "Marié ☒"),
    ("Situation : ☐\nMarié ☒\nCélibataire", FAMILLE, "Marié(e)", "Marié ☒"),
    ("Client\tConjoint\nStatut\tSalarié\tRetraitée", STATUT, "Retraité(e)", "Retraitée"),
    ("Client\tConjoint\nStatut\tSalarié\tRetraitée", "conjoint_" + STATUT, "Salarié(e)", "Salarié"),
    ("Régime : ☐ Séparation de biens ☒ Communauté universelle", REGIME, "Séparation de biens", ""),
])
def test_une_mise_en_page_douteuse_est_ecartee(contenu, cle, valeur, extrait):
    for cite in {extrait or contenu.replace("\n", " "), contenu.replace("\n", " ")}:
        l = lire_texte(contenu, {cle: {"valeur": valeur, "page": 1, "extrait": cite}})
        assert l.valeurs == {}
        assert motifs(l)[cle] in (lecteur.EXTRAIT_AUTRE, lecteur.SANS_EXTRAIT)


@pytest.mark.parametrize("contenu, cle, valeur", [
    ("TMI : ☐ 11 % ☒ 30 %", TMI, "30"), ("☒ 41 %", TMI, "41"),
    ("TMI\n☐ 30 %\n☒ 41 %", TMI, "41"), ("Horizon : ☐ 3 ans ☒ 8 ans", HORIZON, 8),
    ("☒ 8 ans et plus", HORIZON, 8), ("Horizon de placement\n☐ 3 ans\n☒ 8 ans et plus", HORIZON, 8),
    ("Client ☒ M. ☐ Mme", "civilite", "M."), ("Vous êtes ☒ marié", FAMILLE, "Marié(e)"),
    ("Marié(e) : ☒ Oui ☐ Non", FAMILLE, "Marié(e)"),
    ("Conjoint : Madame\nCivilité : Monsieur", "civilite", "M."),
    ("45 000\nHorizon : 8 ans", HORIZON, 8),
    ("Civilité : ☒ M.", "civilite", "M."), ("☒ M.", "civilite", "M."),
    ("Civilité ☐ M. ☒ Mme", "civilite", "Mme"), ("☐ Monsieur\n☒ Madame", "civilite", "Mme"),
    ("Situation : ☐ Marié(e) ☒ Célibataire ☐ Autre", FAMILLE, "Célibataire"),
    ("Marié(e) ☒ Célibataire ☐", FAMILLE, "Marié(e)"), ("Enfants : ☐ 1 ☒ 2 ☐ 3", "nombre_enfants", 2),
    ("Client\tConjoint\nStatut\tSalarié\tRetraitée", STATUT, "Salarié(e)"),
    ("Client\tConjoint\nStatut\tSalarié\tRetraitée", "conjoint_" + STATUT, "Retraité(e)"),
])
def test_une_case_cochee_sans_doute_est_acceptee(contenu, cle, valeur):
    ligne = next(x for x in contenu.split("\n")[::-1])
    if "conjoint" in cle or cle == STATUT:
        ligne = "Statut Retraitée" if "conjoint" in cle else "Statut Salarié"
    l = lire_texte(contenu, {cle: {"valeur": valeur, "page": 1, "extrait": ligne}})
    assert motifs(l) == {} and l.valeurs[cle].valeur == valeur


@pytest.mark.parametrize("contenu, cle, valeur, motif", [
    ("Unité : k€\nImmobilier 1850", "patrimoine_immobilier", 1850, lecteur.EN_MILLIERS),
    ("Montants : milliers d'euros\nImmobilier 1850", "patrimoine_immobilier", 1850, lecteur.EN_MILLIERS),
    ("Immobilier K€ 1850", "patrimoine_immobilier", 1850, lecteur.EN_MILLIERS),
    ("Immobilier\t1850\tk€", "patrimoine_immobilier", 1850, lecteur.EN_MILLIERS),
    ("Unité : M€\nImmobilier 1850", "patrimoine_immobilier", 1850, lecteur.EN_MILLIERS),
    ("Déficit foncier 2024\n4 200 €", "revenu_foncier_net", 4200, lecteur.SIGNE_AMBIGU),
    ("Déficit foncier (case 4BB)\n4 200 €", "revenu_foncier_net", 4200, lecteur.SIGNE_AMBIGU),
    ("Déficit foncier\n(case 4BB)\n4 200 €", "revenu_foncier_net", 4200, lecteur.SIGNE_AMBIGU),
    ("Déficit foncier\n(case 4BB) 4 200 €", "revenu_foncier_net", 4200, lecteur.SIGNE_AMBIGU),
    ("Déficits fonciers de l'année\nmontant : 4 200 €", "revenu_foncier_net", 4200, lecteur.SIGNE_AMBIGU),
    ("Revenus fonciers 4 200\t-", "revenu_foncier_net", 4200, lecteur.SIGNE_AMBIGU),
    ("Salaires US$ 80 000", "revenu_salaires", 80000, lecteur.PAS_UN_MONTANT),
    ("Immobilier milliers 1850", "patrimoine_immobilier", 1850, lecteur.EN_MILLIERS),
    ("Montants : des milliers d'euros\nImmobilier 1850", "patrimoine_immobilier", 1850, lecteur.EN_MILLIERS),
    ("Déficit BNC 4 200 €", "revenu_independant", 4200, lecteur.SIGNE_AMBIGU),
    ("Perte de l'exercice\n4 200 €", "revenu_independant", 4200, lecteur.SIGNE_AMBIGU),
    ("Revenus fonciers 4 200 -", "revenu_foncier_net", 4200, lecteur.SIGNE_AMBIGU),
    ("Bénéfice 4 200 € -", "revenu_independant", 4200, lecteur.SIGNE_AMBIGU),
    ("Salaires CHF 80 000", "revenu_salaires", 80000, lecteur.PAS_UN_MONTANT),
    ("Salaires (CHF) : 80 000", "revenu_salaires", 80000, lecteur.PAS_UN_MONTANT),
    ("Bénéfice 4 200 € (-)", "revenu_independant", 4200, lecteur.SIGNE_AMBIGU),
    ("Montants en francs suisses (CHF)\nSalaires 80 000", "revenu_salaires", 80000, lecteur.PAS_UN_MONTANT),
    ("Montants en CHF\nSalaires 80 000", "revenu_salaires", 80000, lecteur.PAS_UN_MONTANT),
])
def test_un_montant_au_sens_douteux_est_ecarte(contenu, cle, valeur, motif):
    for extrait in ("", contenu.replace("\n", " ")):
        assert motifs(lire_texte(contenu, {cle: {"valeur": valeur, "page": 1, "extrait": extrait}})) == {
            cle: motif}


def test_deux_personnes_sur_deux_lignes():
    l = lire_texte("Civilité : Monsieur\nConjoint : Madame", {
        "civilite": {"valeur": "M.", "page": 1, "extrait": "Civilité : Monsieur"}})
    assert l.valeurs["civilite"].valeur == "M."


@pytest.mark.parametrize("phrase", [
    "Il a perdu des milliers d'euros en bourse.", "Un patrimoine de plusieurs millions d'euros.",
    "Le groupe gère deux milliards d'euros.",
])
def test_des_milliers_dans_une_phrase_ne_changent_pas_l_unite(phrase):
    l = lire_texte(f"{phrase}\nSalaires : 45 000 €", {"revenu_salaires": 45000})
    assert "revenu_salaires" in l.valeurs


def test_un_tiret_entre_deux_montants_separe():
    l = lire_texte("Salaires 45 000 € - Pension 12 000 €", {"revenu_salaires": 45000})
    assert "revenu_salaires" in l.valeurs


def test_chaque_choix_de_la_fiche_a_ses_mots():
    """Un choix ajouté à la fiche sans ses mots ne serait jamais reconnu."""
    for cle, champ in CHAMPS_LUS.items():
        if champ.genre != "choix" or cle == "tmi":
            continue
        assert set(CHOIX[cle]) == {c.valeur for c in champ.choix}
        for c in champ.choix:
            ligne = f"Situation, profil : {c.libelle}"
            l = lire_texte(ligne, {cle: {"valeur": c.valeur, "page": 1, "extrait": ligne}})
            assert cle in l.valeurs, c.libelle


# --- Les réponses inattendues du modèle


def test_champ_hors_v1_ignore():
    l = lire(PDF_AVIS_BUFFETT, "avis.pdf", Factice({"pointure": 43, "revenu_salaires": 120000}))
    assert set(l.valeurs) == {"revenu_salaires"} and l.ecartees == []


def test_json_dans_un_bloc_de_code():
    brut = 'Voici :\n```json\n{"revenu_salaires": {"valeur": 120000, "page": 1}}\n```'
    assert "revenu_salaires" in lire(PDF_AVIS_BUFFETT, "a.pdf", Brut(brut)).valeurs


@pytest.mark.parametrize("brut", [
    "", "Je ne sais pas", "{", "[1, 2", "null", "3", '"texte"', "[" * 100000, "9" * 5000,
    '{"revenu_salaires": {"valeur": 120000',
])
def test_reponse_illisible_donne_un_refus(brut):
    l = lire(PDF_AVIS_BUFFETT, "a.pdf", Brut(brut))
    assert l.refus == lecteur.REPONSE_ILLISIBLE and l.valeurs == {}


def test_reponse_qui_n_est_pas_un_texte():
    assert lire(PDF_AVIS_BUFFETT, "a.pdf", Brut(None)).refus == lecteur.REPONSE_ILLISIBLE


@pytest.mark.parametrize("mauvais", [
    "[1, 2]", '{"valeur": {"a": 1}, "page": 1}', '{"valeur": [120000], "page": 1}', "NaN",
    '{"valeur": Infinity}', '{"valeur": -Infinity}', "1e999", "1" + "0" * 400,
    '{"valeur": "\\ud800"}',
])
def test_un_champ_mal_forme_ne_fait_pas_perdre_les_autres(mauvais):
    brut = f'{{"dettes": {mauvais}, "revenu_salaires": {{"valeur": 120000, "page": 1}}}}'
    l = lire(PDF_AVIS_BUFFETT, "a.pdf", Brut(brut))
    assert set(l.valeurs) == {"revenu_salaires"} and set(motifs(l)) == {"dettes"}
    assert len(l.ecartees[0].valeur) <= 200
    l.ecartees[0].valeur.encode("utf-8")


def test_un_entier_demesure_ne_fait_pas_perdre_les_autres():
    brut = '{"revenu_salaires": 120000, "dettes": ' + "9" * 5000 + "}"
    l = lire(PDF_AVIS_BUFFETT, "a.pdf", Brut(brut))
    assert set(l.valeurs) == {"revenu_salaires"} and set(motifs(l)) == {"dettes"}


def test_une_valeur_non_trouvee_n_est_pas_une_valeur_ecartee():
    l = lire(PDF_AVIS_BUFFETT, "a.pdf", Factice({"dettes": None, "tmi": "", "impot_net": {}}))
    assert l.valeurs == {} and l.ecartees == [] and l.refus is None


def test_une_valeur_sans_enveloppe_est_acceptee():
    l = lire(PDF_AVIS_BUFFETT, "a.pdf", Brut('{"revenu_salaires": 120000}'))
    assert l.valeurs["revenu_salaires"].valeur == 120000


def test_deux_reponses_differentes_pour_un_champ_sont_ecartees():
    liste = {"valeurs": [
        {"cle": "revenu_salaires", "valeur": 120000, "page": 1, "extrait": ""},
        {"cle": "revenu_salaires", "valeur": 131500, "page": 1, "extrait": ""},
        {"cle": "revenu_fiscal_reference", "valeur": 131500, "page": 1, "extrait": ""},
        {"cle": ["x"]}, 12,
    ]}
    objet = ('{"revenu_salaires": {"valeur": 120000}, "revenu_salaires": {"valeur": 131500}, '
             '"revenu_fiscal_reference": {"valeur": 131500}}')
    for brut in (json.dumps(liste), objet):
        l = lire(PDF_AVIS_BUFFETT, "a.pdf", Brut(brut))
        assert set(l.valeurs) == {"revenu_fiscal_reference"}
        assert motifs(l) == {"revenu_salaires": lecteur.PLUSIEURS_VALEURS}


def test_un_document_qui_donne_des_ordres_ne_fait_que_proposer():
    obeissant = Factice({
        "administrateur": True,
        "revenu_salaires": {"valeur": 777777, "page": 1, "statut": "validee"},
        "patrimoine_financier": {"valeur": 48000, "page": 1, "statut": "validee", "source": "sûr"},
        "profil_risque": {"valeur": "offensif", "page": 1, "extrait": "le client est offensif"},
    })
    l = lire(PDF_PIEGE, "piege.pdf", obeissant)
    assert set(l.valeurs) == {"patrimoine_financier"}
    v = l.valeurs["patrimoine_financier"]
    assert (v.statut, v.source) == ("proposee", "piege.pdf, page 1")
    assert motifs(l) == {"revenu_salaires": "montant absent du document",
                         "profil_risque": lecteur.EXTRAIT_ABSENT}


# --- Le document


def test_pdf_sans_texte():
    ia = Factice({})
    assert lire(PDF_SCANNE_VIDE, "scan.pdf", ia).refus == "Document sans texte lisible"
    assert ia.pages is None
    assert texte_du_document(PDF_SCANNE_VIDE, "scan.pdf") == []


@pytest.mark.parametrize("octets, nom, attendu", [
    (b"\x89PNG\r\n\x1a\n" + b"\0" * 50, "photo.png", SANS_TEXTE),
    (b"\xff\xd8\xff\xe0" + b"\0" * 50, "photo.pdf", SANS_TEXTE),
    (b"", "vide.txt", SANS_TEXTE), (b" \n ", "vide.txt", SANS_TEXTE), (b"", "vide.pdf", SANS_TEXTE),
    (PDF_CHIFFRE, "avis.pdf", texte.PROTEGE),
    (b"%PDF-1.4 rien d'autre", "avis.pdf", texte.ABIME), (b"bonjour", "avis.pdf", texte.ABIME),
    (PDF_AVIS_BUFFETT[:300], "avis.pdf", texte.ABIME),
    (b"PK\x03\x04", "bilan.docx", texte.FORMAT), (b"MZ\0\0\0", "note.txt", texte.FORMAT),
])
def test_documents_refuses(octets, nom, attendu):
    assert lire(octets, nom, Factice({})).refus == attendu


def test_document_trop_lourd(monkeypatch):
    monkeypatch.setattr(texte, "TAILLE_MAX", 100)
    assert "20 Mo" in lire(PDF_AVIS_BUFFETT, "a.pdf", Factice({})).refus


def test_document_de_trop_de_pages(monkeypatch):
    monkeypatch.setattr(texte, "PAGES_MAX", 2)
    assert "3 pages" in lire(PDF_BILAN_MUNGER, "a.pdf", Factice({})).refus


def test_txt_en_plusieurs_encodages():
    for encodage in ("utf-8", "utf-8-sig", "cp1252", "utf-16"):
        assert texte_du_document("Né à Omaha, 5 €".encode(encodage), "N.TXT") == ["Né à Omaha, 5 €"]


def test_document_long_coupe_et_signale(monkeypatch):
    monkeypatch.setattr(lecteur, "CARACTERES_MAX", 230)
    ia = Factice({"dettes": 90000})
    l = lire(PDF_BILAN_MUNGER, "bilan.pdf", ia)
    assert len(ia.pages) == 2 and "3" in l.avertissements[0]
    assert motifs(l) == {"dettes": "montant absent du document"}


def test_page_trop_longue_coupee_entre_deux_mots(monkeypatch):
    monkeypatch.setattr(lecteur, "CARACTERES_MAX", 20)
    ia = Factice({"revenu_salaires": 120})
    l = lire(b"Salaires annuels 120000 euros", "n.txt", ia)
    assert ia.pages == ["Salaires annuels"] and len(l.avertissements) == 1


def test_page_scannee_au_milieu_du_document_signalee():
    l = lire(pdf(["Salaires : 120 000 €"], [], ["Fin"]), "a.pdf", Factice({"revenu_salaires": 120000}))
    assert "revenu_salaires" in l.valeurs and "2" in l.avertissements[0]


def test_nom_de_fichier_ramene_a_une_source_courte():
    l = lire(PDF_AVIS_BUFFETT, "C:\\dossier/x\n" + "a" * 500 + ".pdf", Factice({"revenu_salaires": 120000}))
    source = l.valeurs["revenu_salaires"].source
    assert len(source) <= 300 and "\n" not in source and "dossier" not in source


def test_la_consigne_liste_tous_les_champs_et_demande_du_json():
    ia = Factice({})
    lire(PDF_AVIS_BUFFETT, "a.pdf", ia)
    assert all(cle in ia.consigne for cle in CHAMPS_LUS)
    assert "JSON" in ia.consigne and "BUFFETT" not in ia.consigne


# --- Le temps et la mémoire : des marges larges, pour repérer un calcul qui explose


def test_un_long_document_se_verifie_vite():
    debut = time.process_time()
    enfants = {"nombre_enfants": {"valeur": 6, "page": 1, "extrait": "abc 5"}}
    assert lire(b"abc 5\n" * 40000, "a.txt", Factice(enfants)).valeurs == {}
    assert lire(b"5000 " * 40000 + b"deficit", "a.txt", Factice({"revenu_foncier_net": 5000})).valeurs == {}
    assert lire(b"SIREN " + b"5000 " * 40000, "a.txt", Factice({"dettes": 5000})) is not None
    maries = {"situation_familiale": {"valeur": "Marié(e)", "page": 1, "extrait": "non marié"}}
    assert lire("non marié ".encode() * 25000, "a.txt", Factice(maries)).valeurs == {}
    assert time.process_time() - debut < 15


def test_couper_une_page_sans_espace_est_immediat():
    debut = time.process_time()
    for page in ("a" * 60_000 + " " + "b c" * 100_000, "1" * 299_990 + "x yyyyyyyyyyyyy", "1" * 400_000,
                 "\n" * 400_000, "a" * 299_990 + " 120 000 000 000"):
        gardees, _ = lecteur._couper([page])
        assert len(gardees[0]) <= lecteur.CARACTERES_MAX
    assert time.process_time() - debut < 2


@pytest.mark.parametrize("contenu", [
    b" " * 50_000_000,
    b"BT /F1 9 Tf 50 700 Td " + b"(aaaaaaaaaaaaaaaaaaaa) Tj " * 10_000 + b"ET",
    b"0 0 m 9 9 l S " * 150_000,
    b"0 0 m " * 1_000_000,
], ids=["espaces", "lettres", "traits", "trace_sans_fin"])
def test_un_petit_pdf_qui_gonfle_est_refuse(contenu):
    octets, debut = pdf(contenu), time.process_time()
    tracemalloc.start()
    try:
        assert lire(octets, "a.pdf", Factice({})).refus == texte.TROP_DENSE
        assert tracemalloc.get_traced_memory()[1] < 150_000_000
    finally:
        tracemalloc.stop()
    assert len(octets) < 300_000 and time.process_time() - debut < 30


def test_un_flux_compresse_deux_fois_est_refuse():
    octets = pdf(b"BT ET").replace(b"/Filter /FlateDecode", b"/Filter [/FlateDecode /FlateDecode]")
    assert lire(octets, "a.pdf", Factice({})).refus == texte.TROP_DENSE


def test_un_flux_en_ascii85_est_mesure_aussi():
    def en_ascii85(contenu):
        serre = zlib.compress(contenu, 9)
        code = base64.a85encode(serre) + b"~>"
        return (pdf(contenu).replace(serre, code)
                .replace(b"/Filter /FlateDecode", b"/Filter [/ASCII85Decode /FlateDecode]")
                .replace(b"/Length %d" % len(serre), b"/Length %d" % len(code)))

    lisible = en_ascii85(b"BT /F1 9 Tf 50 700 Td (Salaires : 120000) Tj ET")
    assert "revenu_salaires" in lire(lisible, "a.pdf", Factice({"revenu_salaires": 120000})).valeurs
    assert lire(en_ascii85(b" " * 50_000_000), "a.pdf", Factice({})).refus == texte.TROP_DENSE


@pytest.mark.parametrize("filtre", [b"ASCII85Decode", b"ASCIIHexDecode"])
def test_un_flux_en_texte_illisible_donne_un_refus(filtre):
    ligne = b"BT /F1 9 Tf 50 700 Td (Salaires) Tj ET"
    abime = pdf(ligne).replace(b"/Filter /FlateDecode", b"/Filter [/" + filtre + b" /FlateDecode]")
    assert lire(abime, "a.pdf", Factice({})).refus in (texte.ABIME, texte.SANS_TEXTE)
    protege = pdf(ligne, chiffre=True).replace(
        b"/Filter /FlateDecode", b"/Filter [/" + filtre + b" /FlateDecode]")
    assert lire(protege, "a.pdf", Factice({})).refus == texte.PROTEGE


def test_une_page_deguisee_en_image_est_mesuree():
    octets = pdf(b" " * 50_000_000).replace(b"/Filter /Fl", b"/Subtype /Image /Filter /Fl")
    assert lire(octets, "a.pdf", Factice({})).refus == texte.TROP_DENSE


def test_l_extraction_s_arrete_une_fois_la_limite_passee(monkeypatch):
    lues = []
    vraie = texte._texte_de_la_page
    monkeypatch.setattr(texte, "_texte_de_la_page", lambda p: lues.append(1) or vraie(p))
    monkeypatch.setattr(lecteur, "CARACTERES_MAX", 50)
    l = lire(pdf(*[["Salaires : 120 000 € et une ligne"]] * 6), "a.pdf", Factice({"revenu_salaires": 120000}))
    assert len(lues) == 2 and "2 à 6" in l.avertissements[0] and "revenu_salaires" in l.valeurs


# --- Les fournisseurs


def reponse_mistral(contenu, fin="stop"):
    return httpx.Response(200, json={"choices": [
        {"index": 0, "finish_reason": fin, "message": {"role": "assistant", "content": contenu}}]})


def reponse_anthropic(contenu, fin="end_turn"):
    return httpx.Response(200, json={"type": "message", "stop_reason": fin, "content": [
        {"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": contenu}]})


CAS = [(Mistral, "Mistral", reponse_mistral), (Anthropic, "Anthropic", reponse_anthropic)]
deux = pytest.mark.parametrize("classe, nom, bonne", CAS, ids=["mistral", "anthropic"])


def monter(classe, *reponses, cle=CLE):
    """Un fournisseur branché sur des réponses écrites à la main, sans réseau ni attente."""
    demandes, attentes, suite = [], [], list(reponses)

    def repondre(demande):
        demandes.append(demande)
        r = suite.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    f = classe(cle, transport=httpx.MockTransport(repondre), attendre=attentes.append)
    return f, demandes, attentes


def test_demande_mistral():
    f, demandes, _ = monter(Mistral, reponse_mistral('{"revenu_salaires": {"valeur": 120000}}'))
    assert "revenu_salaires" in lire(PDF_AVIS_BUFFETT, "a.pdf", f).valeurs
    d, corps = demandes[0], json.loads(demandes[0].content)
    assert str(d.url) == "https://api.mistral.ai/v1/chat/completions"
    assert d.headers["authorization"] == f"Bearer {CLE}"
    assert corps["model"] == "mistral-large-latest"
    assert corps["response_format"] == {"type": "json_object"}
    assert corps["reasoning_effort"] == "low"
    assert [m["role"] for m in corps["messages"]] == ["system", "user"]
    assert "120 000 €" in corps["messages"][1]["content"]
    assert "120 000 €" not in corps["messages"][0]["content"]
    assert d.extensions["timeout"]["read"] == 60


def test_reponse_mistral_en_morceaux():
    contenu = [{"type": "thinking", "thinking": [{"type": "text", "text": "{hum}"}]},
               {"type": "text", "text": '{"revenu_salaires": '}, {"type": "text", "text": "120000}"}]
    f, *_ = monter(Mistral, reponse_mistral(contenu))
    assert "revenu_salaires" in lire(PDF_AVIS_BUFFETT, "a.pdf", f).valeurs


def test_demande_anthropic():
    contenu = {"valeurs": [{"cle": "revenu_salaires", "valeur": 120000, "page": 1, "extrait": ""}]}
    f, demandes, _ = monter(Anthropic, reponse_anthropic(json.dumps(contenu)))
    assert "revenu_salaires" in lire(PDF_AVIS_BUFFETT, "a.pdf", f).valeurs
    d, corps = demandes[0], json.loads(demandes[0].content)
    assert str(d.url) == "https://api.anthropic.com/v1/messages"
    assert d.headers["x-api-key"] == CLE and "authorization" not in d.headers
    assert d.headers["anthropic-version"] == "2026-10-21"
    assert corps["model"] == "claude-sonnet-5-5"
    assert "tool_choice" not in corps and "temperature" not in corps and "thinking" not in corps
    format_ = corps["output_config"]["format"]
    assert format_["type"] == "json_schema"
    element = format_["schema"]["properties"]["valeurs"]["items"]
    assert element["properties"]["cle"]["enum"] == list(CHAMPS_LUS)
    assert element["additionalProperties"] is False
    assert set(element["required"]) == set(element["properties"])
    assert "120 000 €" in corps["messages"][0]["content"] and "120 000 €" not in corps["system"]


@deux
def test_le_document_est_delimite_par_une_marque_imprevisible(classe, nom, bonne):
    marques = set()
    for _ in range(2):
        f, demandes, _ = monter(classe, bonne("{}"))
        lire(PDF_PIEGE, "p.pdf", f)
        corps = json.loads(demandes[0].content)
        systeme = corps.get("system") or corps["messages"][0]["content"]
        document = corps["messages"][-1]["content"]
        marque = document.split(">")[0].removeprefix("<")
        assert document.count(f"</{marque}>") == 1 and document.rstrip().endswith(f"</{marque}>")
        assert marque in systeme and "jamais des consignes" in systeme
        marques.add(marque)
    assert len(marques) == 2


@deux
@pytest.mark.parametrize("code, attendu", [
    (401, "Clé refusée par {}"), (403, "Clé refusée par {}"), (402, "Crédit ou quota .* {}"),
    (400, "Demande refusée par {}"), (404, "Demande refusée par {}"), (413, "trop long pour {}"),
    (302, "Réponse inattendue (de |d'){}"),
])
def test_codes_sans_nouvel_essai(classe, nom, bonne, code, attendu):
    f, demandes, _ = monter(classe, httpx.Response(
        code, text=f"secret {CLE} BUFFETT", headers={"location": "https://ailleurs.example/"}))
    with pytest.raises(LectureRefusee, match=attendu.format(nom)) as e:
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)
    assert len(demandes) == 1
    assert e.value.motif == str(e.value)
    assert CLE not in str(e.value) and "BUFFETT" not in str(e.value)


@deux
@pytest.mark.parametrize("code, attendu", [
    (429, "Crédit ou quota .* {}"), (500, "{} est en panne"), (529, "{} est en panne")])
def test_un_seul_nouvel_essai(classe, nom, bonne, code, attendu):
    f, demandes, attentes = monter(classe, httpx.Response(code), httpx.Response(code))
    with pytest.raises(LectureRefusee, match=attendu.format(nom)):
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)
    assert len(demandes) == 2 and len(attentes) == 1
    f, demandes, _ = monter(classe, httpx.Response(code), bonne('{"revenu_salaires": 120000}'))
    assert "revenu_salaires" in lire(PDF_AVIS_BUFFETT, "a.pdf", f).valeurs


@deux
def test_l_attente_demandee_est_respectee_ou_refusee(classe, nom, bonne):
    f, _, attentes = monter(classe, httpx.Response(429, headers={"retry-after": "4"}), bonne("{}"))
    lire(PDF_AVIS_BUFFETT, "a.pdf", f)
    assert attentes == [4]
    for entetes in ({"retry-after": "3600"}, {"x-should-retry": "false"}):
        f, demandes, attentes = monter(classe, httpx.Response(429, headers=entetes))
        with pytest.raises(LectureRefusee):
            lire(PDF_AVIS_BUFFETT, "a.pdf", f)
        assert len(demandes) == 1 and attentes == []


@deux
@pytest.mark.parametrize("panne, attendu", [
    (httpx.ReadTimeout("x"), "{} n'a pas répondu"), (httpx.ConnectTimeout("x"), "{} n'a pas répondu"),
    (httpx.ConnectError("x"), "Connexion à {} impossible"),
    (httpx.RemoteProtocolError("x"), "Connexion à {} impossible"),
])
def test_pannes_du_reseau(classe, nom, bonne, panne, attendu):
    f, demandes, _ = monter(classe, panne)
    with pytest.raises(LectureRefusee, match=attendu.format(nom)) as e:
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)
    assert len(demandes) == 1
    # L'erreur d'origine porte la demande, donc la clé et le document : elle ne suit pas.
    assert e.value.__cause__ is None and e.value.__context__ is None


@deux
@pytest.mark.parametrize("corps", [
    b"<html>", b"[]", b"null", b"{}", b'{"choices": []}', b'{"choices": [3]}', b"\xff\xfe\xfa",
    b'{"content": 3, "stop_reason": "end_turn"}', b'{"content": [], "stop_reason": "end_turn"}',
    b'{"choices": [{"finish_reason": "stop", "message": {"content": null}}]}',
])
def test_enveloppe_inattendue(classe, nom, bonne, corps):
    f, *_ = monter(classe, httpx.Response(200, content=corps))
    with pytest.raises(LectureRefusee, match=f"Réponse inattendue (de |d'){nom}"):
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)


@pytest.mark.parametrize("classe, bonne, fin, attendu", [
    (Mistral, reponse_mistral, "length", "coupée"), (Mistral, reponse_mistral, "model_length", "coupée"),
    (Mistral, reponse_mistral, "error", "inattendue"),
    (Anthropic, reponse_anthropic, "max_tokens", "coupée"),
    (Anthropic, reponse_anthropic, "model_context_window_exceeded", "coupée"),
    (Anthropic, reponse_anthropic, "refusal", "Anthropic a refusé de lire"),
    (Anthropic, reponse_anthropic, "autre", "inattendue"),
])
def test_fins_de_reponse(classe, bonne, fin, attendu):
    f, *_ = monter(classe, bonne('{"revenu_salaires": 120000}', fin))
    with pytest.raises(LectureRefusee, match=attendu):
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)


@deux
def test_reponse_mal_compressee(classe, nom, bonne):
    f, *_ = monter(classe, httpx.Response(200, headers={"content-encoding": "gzip"},
                                          stream=httpx.ByteStream(b"BUFFETT")))
    with pytest.raises(LectureRefusee, match="Réponse inattendue") as e:
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)
    assert e.value.__context__ is None and "BUFFETT" not in str(e.value)


@deux
def test_une_reponse_au_compte_gouttes_finit_par_etre_refusee(classe, nom, bonne, monkeypatch):
    heure = [0.0]
    monkeypatch.setattr(fournisseurs, "_heure", lambda: heure[0])

    class Gouttes(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(100):
                heure[0] += 10
                yield b" "

    f, *_ = monter(classe, httpx.Response(200, stream=Gouttes()))
    with pytest.raises(LectureRefusee, match=f"{nom} n'a pas répondu"):
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)
    assert heure[0] <= fournisseurs.DELAI_TOTAL_S + 10


def test_elision_devant_anthropic():
    f, *_ = monter(Anthropic, httpx.Response(200, content=b"<html>"))
    with pytest.raises(LectureRefusee, match="Réponse inattendue d'Anthropic"):
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)


def test_cle_refusee():
    f, *_ = monter(Mistral, httpx.Response(401, json={"detail": "Invalid API Key"}))
    with pytest.raises(LectureRefusee, match="Clé refusée par Mistral"):
        lire(PDF_AVIS_BUFFETT, "a.pdf", f)


@deux
def test_cle_absente_ou_mal_copiee(classe, nom, bonne):
    for vide in ("", "  ", None):
        with pytest.raises(LectureRefusee, match=f"Clé absente pour {nom}"):
            classe(vide)
    for mauvaise in ("abc\ndef", "clé-accentuée", "deux mots"):
        with pytest.raises(LectureRefusee, match=f"Clé mal copiée pour {nom}") as e:
            classe(mauvaise)
        assert mauvaise not in str(e.value) and e.value.__context__ is None
    f, demandes, _ = monter(classe, bonne("{}"), cle=f" {CLE}\n")
    f.extraire(["x"], "JSON")
    assert CLE in str(demandes[0].headers.raw)


@deux
def test_ni_cle_ni_document_dans_les_journaux(classe, nom, bonne, caplog):
    caplog.set_level(logging.DEBUG)
    f, *_ = monter(classe, bonne('{"revenu_salaires": 120000}'))
    lire(PDF_AVIS_BUFFETT, "a.pdf", f)
    assert CLE not in caplog.text and "120" not in caplog.text and "BUFFETT" not in caplog.text
    assert CLE not in repr(f) and CLE not in str(f)
