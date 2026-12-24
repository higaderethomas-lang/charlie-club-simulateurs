import pytest

from calculateurs_charlie.boite_a_outils.acquisition import (
    calculer_capacite_acquisition,
    lecture_capacite_acquisition,
)
from calculateurs_charlie.boite_a_outils.credit import calculer_credit
from calculateurs_charlie.fiscalite.frais_notaire import calculer_frais_notaire


def test_le_prix_maximal_frais_compris_egale_le_budget():
    r = calculer_capacite_acquisition(
        revenus_mensuels=6_000, taux_annuel_pct=3.5, duree_ans=25, apport=50_000,
        charges_credit_existantes=300, taux_assurance_pct=0.3,
    )
    assert r is not None
    assert r.mensualite_maximale == 1_800.0
    credit = calculer_credit(
        capital=r.capital_empruntable, taux_annuel_pct=3.5, duree_mois=300,
        taux_assurance_pct=0.3,
    )
    assert credit.mensualite_totale == pytest.approx(1_800.0, abs=0.01)
    frais = calculer_frais_notaire(prix=r.prix_maximal, type_bien="ancien").total
    assert r.frais_acquisition == pytest.approx(frais, abs=0.01)
    assert r.prix_maximal + r.frais_acquisition == pytest.approx(r.budget_total, abs=1.5)
    assert r.budget_total == pytest.approx(50_000 + r.capital_empruntable, abs=0.01)


def test_le_neuf_porte_moins_de_frais_donc_un_prix_plus_haut():
    commun = dict(revenus_mensuels=6_000, taux_annuel_pct=3.5, duree_ans=25, apport=50_000)
    ancien = calculer_capacite_acquisition(type_bien="ancien", **commun)
    neuf = calculer_capacite_acquisition(type_bien="neuf", **commun)
    assert neuf.prix_maximal > ancien.prix_maximal
    assert neuf.budget_total == ancien.budget_total


def test_un_foyer_deja_au_plafond_n_emprunte_plus():
    r = calculer_capacite_acquisition(
        revenus_mensuels=4_000, taux_annuel_pct=3.5, duree_ans=20, apport=80_000,
        charges_credit_existantes=1_500,
    )
    assert r.mensualite_maximale == 0.0
    assert r.capital_empruntable == 0.0
    assert r.budget_total == 80_000.0
    assert any("l'apport finance seul" in p for p in lecture_capacite_acquisition(r))


def test_le_taux_d_effort_est_une_entree_affichee():
    commun = dict(revenus_mensuels=6_000, taux_annuel_pct=3.5, duree_ans=25)
    repere = calculer_capacite_acquisition(**commun)
    prudent = calculer_capacite_acquisition(taux_effort_pct=30, **commun)
    assert repere.taux_effort_pct == 35.0
    assert prudent.mensualite_maximale == 1_800.0
    assert prudent.prix_maximal < repere.prix_maximal


def test_une_duree_au_dela_du_repere_se_signale():
    r = calculer_capacite_acquisition(revenus_mensuels=6_000, taux_annuel_pct=3.5, duree_ans=27)
    assert r.depasse_duree_repere is True


def test_les_refus_de_la_capacite():
    commun = dict(revenus_mensuels=6_000, taux_annuel_pct=3.5, duree_ans=25)
    assert calculer_capacite_acquisition(**{**commun, "revenus_mensuels": None}) is None
    assert calculer_capacite_acquisition(**{**commun, "duree_ans": 0}) is None
    assert calculer_capacite_acquisition(type_bien="terrain", **commun) is None
    assert calculer_capacite_acquisition(taux_effort_pct=0, **commun) is None
    assert calculer_capacite_acquisition(apport=-1, **commun) is None
    assert (
        calculer_capacite_acquisition(
            revenus_mensuels=2_000, taux_annuel_pct=3.5, duree_ans=20,
            charges_credit_existantes=900,
        )
        is None
    )


def test_le_reste_a_vivre_borne_la_mensualite_quand_il_est_pose():
    commun = dict(revenus_mensuels=6_000, taux_annuel_pct=3.5, duree_ans=25, charges_credit_existantes=300)
    libre = calculer_capacite_acquisition(**commun)
    borne = calculer_capacite_acquisition(reste_a_vivre_minimal=4_200, **commun)
    assert libre.mensualite_maximale == 1_800.0 and libre.mensualite_bornee_par == "effort"
    assert borne.mensualite_maximale == 1_500.0 and borne.mensualite_bornee_par == "reste_a_vivre"
    assert borne.reste_a_vivre == pytest.approx(4_200.0, abs=1.0)
    assert any("reste à vivre minimal" in p for p in lecture_capacite_acquisition(borne))


def test_le_departement_et_la_premiere_propriete_changent_les_frais():
    commun = dict(revenus_mensuels=5_000, taux_annuel_pct=3.5, duree_ans=25, apport=30_000)
    general = calculer_capacite_acquisition(departement="972", **commun)
    premiere = calculer_capacite_acquisition(departement="972", premiere_propriete=True, **commun)
    assert general.taux_dmto_retenu_pct == 5.0 and premiere.taux_dmto_retenu_pct == 4.5
    assert premiere.prix_maximal > general.prix_maximal


def test_le_pret_a_taux_zero_entre_dans_le_budget_et_dans_l_effort():
    r = calculer_capacite_acquisition(
        revenus_mensuels=4_500, taux_annuel_pct=3.3, duree_ans=25, apport=20_000,
        taux_assurance_pct=0.3, type_bien="neuf", departement="972", premiere_propriete=True,
        zone_ptz="b1", operation_ptz="neuf_collectif", personnes=3,
        revenu_fiscal_reference=42_000, annee_offre=2026,
    )
    assert r.ptz is not None and r.ptz.eligible
    assert (r.ptz.tranche, r.ptz.quotite_pct, r.ptz.cout_retenu, r.ptz.montant) == (2, 40.0, 243_000, 97_200.0)
    assert (r.ptz.differe_ans, r.ptz.remboursement_ans, r.ptz.mensualite_apres) == (8, 12, 675.0)
    assert r.echeance_totale == pytest.approx(1_575.0, abs=1.0)
    assert r.mensualite_principal == pytest.approx(1_575.0, abs=1.0)
    assert r.prix_maximal + r.frais_acquisition == pytest.approx(20_000 + r.pret_principal + 97_200, abs=1.0)
    sans = calculer_capacite_acquisition(
        revenus_mensuels=4_500, taux_annuel_pct=3.3, duree_ans=25, apport=20_000,
        taux_assurance_pct=0.3, type_bien="neuf", departement="972", premiere_propriete=True,
    )
    assert r.prix_maximal > sans.prix_maximal


def test_le_ptz_se_calcule_sur_le_prix_sans_les_frais_d_acquisition():
    from datetime import date

    from calculateurs_charlie.boite_a_outils.acquisition import calculer_capacite_acquisition
    from calculateurs_charlie.boite_a_outils.ptz import calculer_ptz

    c = calculer_capacite_acquisition(
        revenus_mensuels=1_500, taux_annuel_pct=3.5, duree_ans=25, apport=10_000,
        type_bien="neuf", premiere_propriete=True, zone_ptz="a_abis",
        operation_ptz="neuf_collectif", personnes=1, revenu_fiscal_reference=12_000,
        annee_offre=2026, date_offre=date(2026, 10, 8),
    )
    sur_le_prix = calculer_ptz(zone="a_abis", operation="neuf_collectif", personnes=1,
                               revenu_fiscal_reference=12_000, cout_operation=c.prix_maximal,
                               annee_offre=2026)
    assert c.ptz.cout_retenu == c.prix_maximal
    assert c.ptz.montant == sur_le_prix.montant
    assert c.frais_acquisition > 0
    assert c.budget_total == pytest.approx(c.prix_maximal + c.frais_acquisition, abs=0.01)
