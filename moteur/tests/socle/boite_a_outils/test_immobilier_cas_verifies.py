"""Chaque attendu est recalculé à la main sur le texte du millésime :
- droits de mutation de la Martinique : 5,00 %, émoluments majorés de 24 % (art. A444-53 du code
  de commerce), TVA de 8,5 % ;
- neuf : taxe de publicité foncière de 0,715 % sur le prix HORS TVA (BOI-ENR-DMTOI-10-10-20-20, §
  210 : « la notion de prix exprimé s'entend du prix hors TVA » quand l'acte la distingue) ;
- plus-value immobilière : abattements de l'art. 150 VC, surtaxe de l'art. 1609 nonies G,
  prélèvements sociaux restés à 17,2 % en 2026 ;
- usure du 4e trimestre 2026 : 5,40 % pour un prêt à taux fixe de 20 ans et plus, 6,49 % pour un
  relais (JORF du 26/09/2026).
"""

from __future__ import annotations

from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.acquisition import calculer_capacite_acquisition
from calculateurs_charlie.boite_a_outils.amortissement import calculer_amortissement
from calculateurs_charlie.boite_a_outils.credit import calculer_credit
from calculateurs_charlie.boite_a_outils.montage_credit import calculer_pret_relais
from calculateurs_charlie.boite_a_outils.presentation import (
    presenter_amortissement,
    presenter_credit,
    presenter_frais_notaire,
)
from calculateurs_charlie.fiscalite.frais_notaire import calculer_frais_notaire
from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere

_NNBSP, _NBSP = "\u202f", "\u00a0"
_OFFRE = date(2026, 10, 14)


def _texte(p) -> str:
    return " ".join((*p.lecture, *p.hypotheses)).replace(_NNBSP, " ").replace(_NBSP, " ")


def test_martinique_ancien_350000_au_centime_du_bareme():
    r = calculer_frais_notaire(prix=350_000, type_bien="ancien", departement="972", avec_formalites=True)
    assert r.taux_departemental_pct == 5.0
    assert r.emoluments_ht == 3_960
    assert r.emoluments_ttc == 4_297
    assert r.droits_mutation == 22_115
    assert r.contribution_securite == 350
    assert r.total == 28_305
    texte = _texte(presenter_frais_notaire(r))
    assert "L'essentiel de ces frais est de l'impôt (22 465 €)" in texte


def test_martinique_premiere_propriete_garde_le_taux_de_base():
    r = calculer_frais_notaire(
        prix=350_000, type_bien="ancien", departement="972", premiere_propriete=True, avec_formalites=True
    )
    assert r.taux_departemental_pct == 4.5
    assert r.droits_mutation == 20_323


@pytest.mark.parametrize(
    ("departement", "base_ht", "tpf", "tva_immo"),
    [("75", 208_333, 1_490, 20.0), ("972", 230_415, 1_647, 8.5)],
)
def test_vefa_250000_ttc_la_taxe_porte_sur_le_prix_hors_tva(departement, base_ht, tpf, tva_immo):
    r = calculer_frais_notaire(prix=250_000, type_bien="neuf", departement=departement, avec_formalites=True)
    assert r.base_droits == base_ht
    assert r.droits_mutation == tpf
    assert r.tva_immobiliere_pct == tva_immo


def test_vefa_la_lecture_ne_dit_pas_que_l_impot_est_l_essentiel():
    r = calculer_frais_notaire(prix=250_000, type_bien="neuf", departement="75", avec_formalites=True)
    texte = _texte(presenter_frais_notaire(r))
    assert "essentiel de ces frais est de l'impôt" not in texte
    assert "l'essentiel des frais rémunère le notaire" in texte
    assert "prix hors TVA" in texte and "TVA immobilière à 20 %" in texte
    assert "porter le droit départemental à 5 %" not in texte


def test_plus_value_apres_12_ans():
    r = calculer_plus_value_immobiliere(
        prix_achat=200_000, prix_vente=420_000, duree_detention_ans=12, annee_cession=2026
    )
    assert r.plus_value_brute == 205_000
    assert (r.abattement_ir_pct, r.abattement_ps_pct) == (42.0, 11.55)
    assert r.impot_ir == 22_591
    assert r.surtaxe == 3_567
    assert r.prelevements_sociaux == 31_187


def test_plus_value_apres_25_ans_seuls_les_prelevements_restent():
    r = calculer_plus_value_immobiliere(
        prix_achat=200_000, prix_vente=420_000, duree_detention_ans=25, annee_cession=2026
    )
    assert (r.abattement_ir_pct, r.abattement_ps_pct) == (100.0, 55.0)
    assert r.impot_ir == 0 and r.surtaxe == 0
    assert r.prelevements_sociaux == 15_867


def test_plus_value_forfait_travaux_et_surtaxe_par_cedant():
    r = calculer_plus_value_immobiliere(
        prix_achat=200_000,
        prix_vente=420_000,
        duree_detention_ans=12,
        annee_cession=2026,
        forfait_travaux=True,
        nombre_cedants=2,
    )
    assert r.plus_value_brute == 175_000
    assert r.surtaxe == 1_105


def test_credit_250000_20_ans_3_5_la_mensualite_au_centime():
    r = calculer_credit(capital=250_000, taux_annuel_pct=3.5, duree_mois=240, taux_assurance_pct=0.30)
    assert r.mensualite_totale == pytest.approx(1_512.40, abs=0.005)
    p = presenter_credit(r)
    assert p.kpis[0].valeur.replace(_NNBSP, " ").replace(_NBSP, " ") == "1 512,40 €"
    assert "la mensualité est de 1 512,40 €, dont 62,50 € d'assurance" in _texte(p)


def test_tableau_taeg_et_usure_du_quatrieme_trimestre():
    r = calculer_amortissement(
        capital=250_000,
        taux_annuel_pct=3.5,
        duree_mois=240,
        taux_assurance_pct=0.30,
        frais_dossier=1_000,
        frais_garantie=2_500,
        date_offre=_OFFRE,
    )
    assert r.premiere_echeance == pytest.approx(1_512.40, abs=0.005)
    assert r.taeg_pct == pytest.approx(4.22, abs=0.005)
    p = presenter_amortissement(r)
    assert p.kpis[0].valeur.replace(_NNBSP, " ").replace(_NBSP, " ") == "1 512,40 €"
    assert "(5,4 % au 4e trimestre 2026)" in _texte(p)


def test_capacite_couple_6500_martinique_ancien():
    r = calculer_capacite_acquisition(
        revenus_mensuels=6_500,
        apport=50_000,
        taux_annuel_pct=3.5,
        duree_ans=25,
        taux_assurance_pct=0.30,
        type_bien="ancien",
        departement="972",
        avec_formalites=True,
        date_offre=_OFFRE,
    )
    assert r.mensualite_maximale == 2_275
    assert r.capital_empruntable == pytest.approx(432_819, abs=1)
    frais = calculer_frais_notaire(
        prix=r.prix_maximal, type_bien="ancien", departement="972", avec_formalites=True
    ).total
    assert r.prix_maximal + frais == pytest.approx(50_000 + r.capital_empruntable, abs=2)


def test_relais_a_70_pourcent_de_la_valeur():
    r = calculer_pret_relais(
        valeur_bien_vendu=300_000,
        capital_restant_du=80_000,
        taux_relais_pct=4.2,
        prix_achat=450_000,
        type_bien="ancien",
        departement="972",
        apport=20_000,
        taux_complementaire_pct=3.4,
        duree_complementaire_ans=20,
        taux_assurance_pct=0.30,
        revenus_mensuels=9_000,
        date_offre=_OFFRE,
    )
    assert r.relais_brut == 210_000 and r.relais_disponible == 130_000
    assert r.mensualite_relais == pytest.approx(735, abs=0.01)
    assert r.cout_relais == pytest.approx(8_820, abs=0.01)
