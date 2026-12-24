from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 17)


def _c(valeur, statut="valide"):
    return {"valeur": valeur, "statut": statut}


def _don(prenom, valeur, le):
    return {"donateur": "personne_1", "prenom": prenom, "lien": "enfant", "date": le,
            "nature": "donation_simple", "valeur": valeur}


def _fiche(enfants, donations=(), **en_plus) -> FicheClient:
    return FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Warren"), "date_naissance": _c("1950-01-01")},
        "situation_familiale": {
            "situation_matrimoniale": _c("Veuf(ve)"),
            "nombre_enfants": _c(len(enfants)),
            "enfants": list(enfants),
            "donations": list(donations),
        },
        **en_plus,
    })


def _objets(p):
    return {o.libelle: {k: v.valeur for k, v in o.valeurs.items()} for o in p.objets}


def test_deux_enfants_dont_un_gratifie_se_proposent_avec_l_abattement_exact():
    fiche = _fiche(
        [{"prenom": "Charlie"}, {"prenom": "Benjamin"}],
        [_don("Charlie", 50_000, "2018-06-01")],
    )
    for cle, meme in (("donation", "donataires_meme_part"), ("succession", "heritiers_meme_part")):
        p = preremplir(fiche, jour=JOUR)[cle]
        objets = _objets(p)
        assert len(objets) == 2, cle
        gratifie = next(v for lib, v in objets.items() if lib.startswith("Charlie"))
        assert gratifie["lien"] == "enfant"
        assert gratifie["abattement_consomme"] == 50_000
        assert "base_taxable_anterieure" not in gratifie
        autre = next(v for lib, v in objets.items() if lib.startswith("Benjamin"))
        assert autre == {"lien": "enfant"}
        assert meme not in autre
        assert "2 situations" in p.non_repris["lien"]


def test_les_enfants_sans_donation_se_regroupent_et_se_posent_d_office():
    p = preremplir(_fiche([{"prenom": "Charlie"}, {"prenom": "Benjamin"}]), jour=JOUR)["donation"]
    assert not p.objets
    assert p.valeurs["lien"].valeur == "enfant"
    assert p.valeurs["donataires_meme_part"].valeur == 2
    assert "age_donateur" in p.valeurs


def test_l_enfant_handicape_est_un_objet_a_lui_seul():
    p = preremplir(_fiche([{"prenom": "Charlie", "handicap": True}]), jour=JOUR)["succession"]
    assert p.valeurs["handicap"].valeur is True
    assert p.valeurs["lien"].valeur == "enfant"


def test_une_donation_de_plus_de_quinze_ans_ne_consomme_rien():
    fiche = _fiche([{"prenom": "Charlie"}], [_don("Charlie", 80_000, "2005-03-01")])
    p = preremplir(fiche, jour=JOUR)["donation"]
    assert "abattement_consomme" not in p.valeurs
    assert p.valeurs["lien"].valeur == "enfant"


def test_sans_enfant_rien_ne_se_pose():
    sortie = preremplir(_fiche([]), jour=JOUR)
    assert "succession" not in sortie
    assert "lien" not in sortie["donation"].valeurs


def test_l_enfant_d_une_autre_union_du_conjoint_n_est_pas_donataire():
    fiche = _fiche([{"prenom": "Charlie"}, {"prenom": "Benjamin", "enfant_de": "personne_2"}])
    p = preremplir(fiche, jour=JOUR)["donation"]
    assert "donataires_meme_part" not in p.valeurs
    assert p.valeurs["lien"].valeur == "enfant"


def test_le_pret_relais_pose_le_bien_son_capital_et_les_autres_mensualites():
    fiche = _fiche([], patrimoine_immobilier=[
        {"nature": "residence_principale", "adresse": "12 rue de Rivoli, Paris", "valeur_estimee": 600_000.0},
    ], passif=[
        {"type": "immobilier", "bien_finance": "12 rue de Rivoli, Paris", "capital_restant_du": 120_000.0,
         "date_capital_restant_du": "2026-09-30", "mensualite": 1_500.0},
        {"type": "consommation", "mensualite": 300.0},
    ])
    p = preremplir(fiche, jour=JOUR)["pret_relais"]
    assert p.valeurs["valeur_bien_vendu"].valeur == 600_000
    assert p.valeurs["capital_restant_du"].valeur == 120_000
    assert p.valeurs["charges_credit_existantes"].valeur == 300


def test_le_bien_sans_pret_rattache_tait_son_capital():
    fiche = _fiche([], patrimoine_immobilier=[{"nature": "locatif", "adresse": "Lyon", "valeur_estimee": 200_000.0}])
    p = preremplir(fiche, jour=JOUR)["pret_relais"]
    assert p.valeurs["valeur_bien_vendu"].valeur == 200_000
    assert "capital_restant_du" not in p.valeurs
    assert "aucun prêt rattaché" in p.non_repris["capital_restant_du"]


def test_le_pret_in_fine_garde_sa_forme_et_le_mois_du_jour_se_propose():
    fiche = _fiche([], passif=[{
        "type": "in_fine", "capital_initial": 200_000.0, "taux_nominal": 3.0,
        "date_debut": "2024-01-05", "date_fin": "2033-12-05",
    }])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert p.valeurs["type_pret"].valeur == "in_fine"
    assert p.valeurs["mois_anticipe"].valeur == 34
    assert p.valeurs["mois_anticipe"].note


def test_le_placement_projete_reprend_les_frais_du_contrat():
    fiche = _fiche([], patrimoine_financier=[{
        "type": "assurance_vie", "valeur": 50_000.0, "frais_versement_pct": 2.0, "frais_gestion_annuels_pct": 0.85,
    }])
    p = preremplir(fiche, jour=JOUR)["epargne"]
    assert p.valeurs["frais_entree_pct"].valeur == 2.0
    assert p.valeurs["frais_gestion_pct"].valeur == 0.85


def test_le_rachat_de_la_demande_pose_le_contrat_vise_et_le_montant_declare():
    fiche = _fiche([], patrimoine_financier=[
        {"type": "assurance_vie", "valeur": 80_000.0, "reference_contrat": "AV-1"},
        {"type": "assurance_vie", "valeur": 20_000.0, "reference_contrat": "AV-2"},
    ])
    p = preremplir(fiche, jour=JOUR, operation={"contrat": "av-2", "montant_rachat": 5000, "ecrit_le": "16 octobre 2026"})
    rachat = p["rachat_assurance_vie"]
    assert not rachat.objets
    assert rachat.valeurs["valeur_contrat"].valeur == 20_000
    assert rachat.valeurs["montant_rachat"].valeur == 5000
    assert len(preremplir(fiche, jour=JOUR, operation={"contrat": "XX"})["rachat_assurance_vie"].objets) == 2
