import pytest

from calculateurs_charlie.boite_a_outils.budget import (
    BLOCS,
    GRILLE_STANDARD,
    Poste,
    _exiger_grille_coherente,
    calculer_budget,
    cles_de_la_grille,
    lecture_budget,
    postes_peu_renseignes,
)

FOYER = {
    "salaires": 5_200.0,
    "revenus_fonciers": 600.0,
    "impot_revenu": 450.0,
    "taxe_fonciere": 120.0,
    "credit_residence_principale": 1_350.0,
    "energie": 160.0,
    "assurance_habitation": 40.0,
    "alimentation": 800.0,
    "telecoms": 80.0,
    "loisirs": 250.0,
    "vacances": 300.0,
    "credit_vehicule": 280.0,
    "assurance_auto": 90.0,
    "carburant": 150.0,
    "epargne_assurance_vie": 300.0,
    "epargne_retraite": 200.0,
}


def test_les_totaux_et_les_indicateurs_d_un_foyer():
    r = calculer_budget(FOYER)
    assert r is not None
    assert r.revenus == 5_800.0
    assert r.depenses_contraintes == 2_570.0
    assert r.reste_a_vivre == 3_230.0
    assert r.depenses_courantes == 1_500.0
    assert r.depenses == 4_070.0
    assert r.capacite_epargne == 1_730.0
    assert r.epargne_programmee == 500.0
    assert r.disponible_residuel == 1_230.0
    assert r.taux_epargne_pct == 8.6
    assert r.taux_capacite_epargne_pct == 29.8
    assert r.charges_credit == 1_630.0
    assert r.taux_endettement_pct == 28.1
    assert r.depasse_repere_endettement is False


def test_les_blocs_sortent_dans_l_ordre_avec_leur_part():
    r = calculer_budget(FOYER)
    assert [b.cle for b in r.blocs] == [cle for cle, _ in BLOCS]
    revenus, logement = r.blocs[0], r.blocs[1]
    assert revenus.total == 5_800.0
    assert revenus.part_des_revenus_pct == 100.0
    assert logement.total == 2_120.0
    assert logement.part_des_revenus_pct == 36.6
    assert [ligne.cle for ligne in logement.lignes] == [
        "impot_revenu",
        "taxe_fonciere",
        "credit_residence_principale",
        "energie",
        "assurance_habitation",
    ]
    assert logement.postes_renseignes == 5
    assert logement.postes_de_la_grille == 11


def test_la_somme_des_blocs_de_depenses_et_d_epargne_retombe_sur_les_revenus():
    r = calculer_budget(FOYER)
    assert r.depenses + r.epargne_programmee + r.disponible_residuel == pytest.approx(
        r.revenus
    )


def test_le_repere_d_endettement_se_franchit_strictement():
    a_35 = calculer_budget({"salaires": 4_000.0, "credit_residence_principale": 1_400.0})
    au_dessus = calculer_budget({"salaires": 4_000.0, "credit_residence_principale": 1_401.0})
    assert a_35.taux_endettement_pct == 35.0
    assert a_35.depasse_repere_endettement is False
    assert au_dessus.depasse_repere_endettement is True


def test_un_loyer_est_une_depense_contrainte_mais_pas_une_dette():
    r = calculer_budget({"salaires": 3_000.0, "loyer": 900.0})
    assert r.depenses_contraintes == 900.0
    assert r.charges_credit == 0.0
    assert r.taux_endettement_pct is None
    assert r.depasse_repere_endettement is False
    r = calculer_budget({"salaires": 3_000.0, "loyer": 900.0, "credit_residence_principale": 0.0})
    assert r.taux_endettement_pct == 0.0


def test_des_depenses_superieures_aux_revenus_donnent_une_capacite_negative():
    r = calculer_budget({"salaires": 2_000.0, "loyer": 1_200.0, "alimentation": 1_000.0})
    assert r.capacite_epargne == -200.0
    assert any("dépassent les revenus" in phrase for phrase in lecture_budget(r))


def test_epargner_plus_que_la_capacite_se_dit():
    r = calculer_budget(
        {"salaires": 3_000.0, "loyer": 1_000.0, "alimentation": 1_500.0, "epargne_livrets": 800.0}
    )
    assert r.capacite_epargne == 500.0
    assert r.disponible_residuel == -300.0
    assert any("de plus que ce que le budget dégage" in p for p in lecture_budget(r))


def test_le_reste_a_vivre_par_personne_et_l_epargne_de_precaution():
    r = calculer_budget(FOYER, personnes_foyer=4, epargne_disponible=20_000.0)
    assert r.reste_a_vivre_par_personne == 807.5
    assert r.precaution_mois == 3.4
    assert any("3,4 mois de revenus" in p for p in lecture_budget(r))


def test_ce_qui_n_est_pas_declare_n_est_pas_invente():
    r = calculer_budget(FOYER)
    assert r.personnes_foyer is None
    assert r.reste_a_vivre_par_personne is None
    assert r.precaution_mois is None


def test_un_poste_vide_n_est_pas_un_poste_a_zero():
    r = calculer_budget({"salaires": 3_000.0, "loyer": None, "alimentation": 0.0})
    logement, courante = r.blocs[1], r.blocs[2]
    assert logement.postes_renseignes == 0
    assert courante.postes_renseignes == 1


def test_un_budget_peu_renseigne_se_signale():
    r = calculer_budget({"salaires": 3_000.0, "alimentation": 500.0})
    assert postes_peu_renseignes(r) == (
        "Fiscalité et logement",
        "Vie courante et famille",
        "Véhicules, crédits et engagements",
    )


def test_les_refus():
    assert calculer_budget(None) is None
    assert calculer_budget({}) is None
    assert calculer_budget({"loyer": 900.0}) is None
    assert calculer_budget({"salaires": 0.0, "loyer": 900.0}) is None
    assert calculer_budget({"salaires": 3_000.0, "loyers": 900.0}) is None
    assert calculer_budget({"salaires": 3_000.0, "loyer": -900.0}) is None
    assert calculer_budget({"salaires": 3_000.0, "loyer": "900"}) is None
    assert calculer_budget({"salaires": 3_000.0}, personnes_foyer=0) is None
    assert calculer_budget({"salaires": 3_000.0}, epargne_disponible=-1.0) is None

def test_la_grille_standard_est_coherente():
    cles = cles_de_la_grille()
    assert len(cles) == len(set(cles)) == len(GRILLE_STANDARD)
    assert {p.bloc for p in GRILLE_STANDARD} == {cle for cle, _ in BLOCS}
    assert all(p.contraint for p in GRILLE_STANDARD if p.credit)


def test_une_grille_incoherente_echoue_au_chargement():
    with pytest.raises(ValueError, match="en double"):
        _exiger_grille_coherente(
            (Poste("salaires", "Salaires", "revenus"), Poste("salaires", "Salaires", "revenus"))
        )
    with pytest.raises(ValueError, match="bloc inconnu"):
        _exiger_grille_coherente((Poste("x", "X", "divers"),))
    with pytest.raises(ValueError, match="dépense contrainte"):
        _exiger_grille_coherente((Poste("x", "X", "vie_courante", credit=True),))
    with pytest.raises(ValueError, match="hors d'un bloc de dépenses"):
        _exiger_grille_coherente((Poste("x", "X", "revenus", contraint=True),))


def test_une_grille_fournie_remplace_la_standard():
    grille = (
        Poste("revenus_du_foyer", "Revenus du foyer", "revenus"),
        Poste("charges_fixes", "Charges fixes", "fiscalite_logement", contraint=True),
    )
    r = calculer_budget({"revenus_du_foyer": 4_000.0, "charges_fixes": 1_500.0}, grille=grille)
    assert r.reste_a_vivre == 2_500.0
    assert calculer_budget({"salaires": 4_000.0}, grille=grille) is None


def test_la_lecture_dit_la_capacite_inutilisee():
    r = calculer_budget({"salaires": 3_000.0, "loyer": 900.0, "alimentation": 600.0})
    lecture = lecture_budget(r)
    assert any("cette capacité est inutilisée" in p for p in lecture)
    assert not any("crédit" in p and "pèsent" in p for p in lecture)


def test_sans_epargne_declaree_le_taux_d_epargne_n_existe_pas():
    r = calculer_budget({"salaires": 5_000.0, "loyer": 1_000.0, "alimentation": 445.0})
    assert r.taux_epargne_pct is None
    assert r.taux_capacite_epargne_pct == 71.1


def test_une_epargne_declaree_a_zero_est_un_taux_de_zero():
    r = calculer_budget({"salaires": 5_000.0, "epargne_assurance_vie": 0.0})
    assert r.taux_epargne_pct == 0.0
