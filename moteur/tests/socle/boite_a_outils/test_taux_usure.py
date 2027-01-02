from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.acquisition import calculer_capacite_acquisition
from calculateurs_charlie.boite_a_outils.amortissement import calculer_amortissement
from calculateurs_charlie.boite_a_outils.montage_credit import calculer_pret_relais
from calculateurs_charlie.boite_a_outils.presentation import (
    presenter_amortissement,
    presenter_capacite_acquisition,
)
from calculateurs_charlie.boite_a_outils.presentation_immobilier import presenter_relais
from calculateurs_charlie.boite_a_outils.taux_usure import (
    AVIS,
    IMMO_FIXE_10_20,
    IMMO_FIXE_20_PLUS,
    IMMO_FIXE_MOINS_10,
    IMMO_RELAIS,
    categorie_immobilier,
    controler_taeg,
    seuil_usure,
)

OCTOBRE = date(2026, 10, 8)


def test_chaque_seuil_publie_vaut_le_taux_moyen_majore_d_un_tiers():
    for avis in AVIS:
        for categorie, (moyen, seuil) in avis.taux.items():
            assert seuil == pytest.approx(round(moyen * 4 / 3, 2), abs=0.006), (avis.reference, categorie)


def test_l_avis_du_premier_trimestre_2027():
    t1 = seuil_usure(IMMO_FIXE_20_PLUS, date(2027, 1, 2))
    assert (t1.seuil_pct, t1.trimestre, t1.annee) == (5.53, 1, 2027)


def test_les_avis_du_quatrieme_et_du_troisieme_trimestre_2026():
    t4 = seuil_usure(IMMO_FIXE_20_PLUS, OCTOBRE)
    assert (t4.seuil_pct, t4.trimestre, t4.annee) == (5.40, 4, 2026)
    assert "ECOT2625422V" in t4.reference
    t3 = seuil_usure(IMMO_FIXE_20_PLUS, date(2026, 8, 1))
    assert t3.seuil_pct == 5.29 and "ECOT2616998V" in t3.reference
    assert seuil_usure(IMMO_RELAIS, OCTOBRE).seuil_pct == 6.49


def test_la_categorie_se_lit_sur_la_duree():
    assert categorie_immobilier(119) == IMMO_FIXE_MOINS_10
    assert categorie_immobilier(120) == IMMO_FIXE_10_20
    assert categorie_immobilier(239) == IMMO_FIXE_10_20
    assert categorie_immobilier(240) == IMMO_FIXE_20_PLUS
    assert categorie_immobilier(12, relais=True) == IMMO_RELAIS


def test_un_trimestre_non_charge_ne_conclut_pas_et_cite_le_dernier_seuil():
    c = controler_taeg(6.0, IMMO_FIXE_20_PLUS, date(2027, 4, 1))
    assert c.depasse is None and c.seuil is None
    assert "non chargé" in c.message and "5,53 %" in c.message and "1er trimestre 2027" in c.message


def test_le_credit_signale_un_taeg_au_dessus_du_seuil_sans_bloquer():
    cher = calculer_amortissement(
        capital=300_000, taux_annuel_pct=5.0, duree_mois=300, taux_assurance_pct=0.40,
        frais_dossier=1_500, frais_garantie=3_000, date_offre=OCTOBRE,
    )
    assert cher.usure.depasse is True and cher.taeg_pct > 5.40
    p = presenter_amortissement(cher)
    assert any("dépasse le seuil de l'usure" in a and "5,4 %" in a for a in p.avertissements)
    assert any("ECOT2625422V" in h for h in p.hypotheses)
    sage = calculer_amortissement(capital=300_000, taux_annuel_pct=3.5, duree_mois=300, date_offre=OCTOBRE)
    assert sage.usure.depasse is False
    assert any("reste sous le seuil" in l for l in presenter_amortissement(sage).lecture)
    assert not any("usure" in a for a in presenter_amortissement(sage).avertissements)


def test_la_capacite_controle_le_taeg_indicatif_du_pret_principal():
    r = calculer_capacite_acquisition(
        revenus_mensuels=6_000, taux_annuel_pct=5.2, duree_ans=25, taux_assurance_pct=0.30,
        date_offre=OCTOBRE,
    )
    assert r.taeg_indicatif_pct > 5.40 and r.usure.depasse is True
    assert any("usure" in a for a in presenter_capacite_acquisition(r).avertissements)
    sous = calculer_capacite_acquisition(revenus_mensuels=6_000, taux_annuel_pct=3.4, duree_ans=20, date_offre=OCTOBRE)
    assert sous.usure.depasse is False and sous.usure.seuil.seuil_pct == 5.40


def test_le_relais_et_son_complementaire_ont_chacun_leur_seuil():
    r = calculer_pret_relais(
        valeur_bien_vendu=400_000, prix_achat=500_000, taux_relais_pct=6.8, duree_relais_mois=12,
        taux_complementaire_pct=3.6, duree_complementaire_ans=20, date_offre=OCTOBRE,
    )
    assert r.usure_relais.depasse is True and r.usure_relais.seuil.seuil_pct == 6.49
    assert r.usure_complementaire.depasse is False
    p = presenter_relais(r)
    assert sum("usure" in a for a in p.avertissements) == 1
    assert any("reste sous le seuil" in l for l in p.lecture)
