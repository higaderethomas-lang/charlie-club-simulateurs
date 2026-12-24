from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur
from calculateurs_charlie.boite_a_outils.preremplissage import (
    en_dict,
    preremplir,
)
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 9, 26)


def _plat(texte: str) -> str:
    return texte.replace("\u202f", " ").replace("\u00a0", " ")


def _c(valeur, statut="valide", **extra):
    return {"valeur": valeur, "statut": statut, **extra}


def _fiche(**sections) -> FicheClient:
    return FicheClient.model_validate(sections)


_SANS_PRELEVEMENT = {"taux_prelevement_source": 0.0}


def _foyer_marie() -> FicheClient:
    return _fiche(
        personne_1={"date_naissance": _c("1979-09-03")},
        personne_2={"prenoms": _c("Pierre")},
        situation_familiale={
            "situation_matrimoniale": _c("Marié(e)"),
            "personnes_a_charge": _c(2),
        },
        situation_professionnelle_1={
            "statut": _c("Salarié(e)"),
            "salaire_net_mensuel": 3800.0,
            "net_imposable_mensuel": 4000.0,
            **_SANS_PRELEVEMENT,
        },
        situation_professionnelle_2={
            "salaire_net_mensuel": 2100.5, "net_imposable_mensuel": 2200.0, **_SANS_PRELEVEMENT,
        },
        revenus={
            "revenu_imposable": _c(
                61200.0, statut="extrait", preuve={"origine": "avis d'imposition"}
            ),
            "nombre_parts": _c(3.0),
            "annee_reference": _c(2023),
        },
    )


def _valeurs(sortie, cle):
    return {k: v.valeur for k, v in sortie[cle].valeurs.items()}


def test_chaque_valeur_vise_un_champ_du_calculateur_au_bon_genre():
    fiche = _foyer_marie()
    fiche.patrimoine_financier = []
    fiche = FicheClient.model_validate(
        {
            **fiche.model_dump(),
            "patrimoine_financier": [
                {
                    "type": "assurance_vie",
                    "valeur": 198450.0,
                    "total_versements": 142000.0,
                    "date_ouverture": "2019-03-15",
                    "titulaire": "personne_1",
                }
            ],
            "ifi_declare": {"annee": 2025, "patrimoine_net_taxable": 1_450_000.0},
        }
    )
    fiche.situation_professionnelle_1.date_retraite_envisagee.valeur = "2044-01-01"
    fiche.situation_professionnelle_1.date_retraite_envisagee.statut = "valide"
    fiche.patrimoine_immobilier = FicheClient.model_validate({"patrimoine_immobilier": [
        {"nature": "locatif", "valeur_estimee": 320000.0, "montant_acquisition": 200000.0,
         "date_acquisition": "2012-04-02"},
        {"nature": "residence_secondaire", "valeur_estimee": 250000.0},
    ]}).patrimoine_immobilier
    fiche.passif = FicheClient.model_validate({"passif": [
        {"type": "immobilier", "capital_initial": 350000.0, "taux_nominal": 3.5,
         "date_debut": "2024-09-05", "date_fin": "2044-08-05"},
    ]}).passif
    sortie = preremplir(fiche, jour=JOUR)
    for cle, p in sortie.items():
        champs = {ch.cle: ch for ch in info_calculateur(cle).champs}
        valeurs_objets = {k: v for o in p.objets for k, v in o.valeurs.items()}
        for nom, v in {**p.valeurs, **valeurs_objets, **{k: None for k in p.non_repris}}.items():
            assert nom in champs, (cle, nom)
            if v is None:
                continue
            genre = champs[nom].genre
            if genre == "booleen":
                assert isinstance(v.valeur, bool), (cle, nom)
            elif genre == "choix":
                assert v.valeur in champs[nom].choix, (cle, nom, v.valeur)
            elif genre == "entier":
                assert isinstance(v.valeur, int) and not isinstance(v.valeur, bool), (cle, nom)
            else:
                assert isinstance(v.valeur, (int, float)) and not isinstance(v.valeur, bool)
    assert {"impot_revenu", "per_deduction", "rachat_assurance_vie", "ifi", "donation",
            "plus_value_immobiliere", "tableau_amortissement"} <= set(sortie)
    assert len(sortie["plus_value_immobiliere"].objets) == 2


def test_le_dirigeant_reprend_le_foyer_de_l_impot_sans_son_revenu():
    sortie = preremplir(_foyer_marie(), jour=JOUR)
    impot, dirigeant = _valeurs(sortie, "impot_revenu"), _valeurs(sortie, "remuneration_dirigeant")
    for champ in ("situation", "enfants"):
        assert dirigeant[champ] == impot[champ]
    assert "revenu_imposable" not in dirigeant and "annee_revenus" not in dirigeant


def test_une_fiche_vide_ne_prerempli_rien():
    assert preremplir(FicheClient(), jour=JOUR) == {}


def test_la_forme_servie():
    d = en_dict(preremplir(_foyer_marie(), jour=JOUR))
    assert d["impot_revenu"]["valeurs"]["revenu_imposable"] == {
        "valeur": 61200.0,
        "detail": "avis d'imposition",
    }
    assert d["impot_revenu"]["non_repris"] == {}


def test_le_foyer_marie_nourrit_l_impot_le_per_et_la_flat_tax():
    sortie = preremplir(_foyer_marie(), jour=JOUR)
    attendu = {
        "revenu_imposable": 61200.0,
        "situation": "couple",
        "enfants": 2,
        "nombre_parts": 3.0,
        "annee_revenus": 2023,
    }
    assert _valeurs(sortie, "impot_revenu") == attendu
    assert _valeurs(sortie, "flat_tax_vs_bareme") == attendu
    assert _valeurs(sortie, "per_deduction") == {**attendu, "statut": "salarie", "age_souscripteur": 47}
    cession = _valeurs(sortie, "cession_titres")
    assert "annee_revenus" not in cession and "annee_cession" not in cession
    assert cession["revenu_imposable"] == 61200.0


def test_le_pacs_impose_en_commun_l_union_libre_seul():
    for situation, attendu in (("Pacsé(e)", "couple"), ("Union libre", "celibataire"),
                               ("Divorcé(e)", "celibataire"), ("Célibataire", "celibataire")):
        fiche = _fiche(situation_familiale={"situation_matrimoniale": _c(situation)})
        assert _valeurs(preremplir(fiche, jour=JOUR), "impot_revenu")["situation"] == attendu


def test_le_veuvage_ne_se_traduit_pas_en_situation_fiscale_et_le_dit():
    """Un veuf avec un enfant à charge garde le quotient d'un couple (art. 194) : la famille seule ne
    tranche pas.
    """
    fiche = _fiche(situation_familiale={"situation_matrimoniale": _c("Veuf(ve)")})
    sortie = preremplir(fiche, jour=JOUR)
    assert "situation" not in sortie["impot_revenu"].valeurs
    assert "veuvage" in sortie["impot_revenu"].non_repris["situation"]
    assert sortie["rachat_assurance_vie"].valeurs["couple"].valeur is False
    assert sortie["rachat_assurance_vie"].valeurs["couple"].detail == "Veuf(ve)"


def test_le_veuf_sans_enfant_a_charge_et_a_une_part_est_impose_seul():
    def fiche(parts):
        return _fiche(
            situation_familiale={"situation_matrimoniale": _c("Veuf(ve)"), "personnes_a_charge": _c(0)},
            revenus={"nombre_parts": _c(parts), "revenu_imposable": _c(60_000.0), "annee_reference": _c(2025)},
        )
    impot = preremplir(fiche(1.0), jour=JOUR)["impot_revenu"]
    assert impot.valeurs["situation"].valeur == "celibataire"
    assert "situation" not in impot.non_repris
    assert "situation" not in preremplir(fiche(1.5), jour=JOUR)["impot_revenu"].valeurs


def test_un_conflit_ouvert_ne_se_prerempli_pas_et_se_dit():
    fiche = _foyer_marie()
    fiche.revenus.revenu_imposable.statut = "conflit"
    sortie = preremplir(fiche, jour=JOUR)
    assert "revenu_imposable" not in sortie["impot_revenu"].valeurs
    assert "conflit" in sortie["impot_revenu"].non_repris["revenu_imposable"]


def test_une_valeur_par_defaut_n_est_pas_une_valeur_declaree():
    fiche = _fiche(situation_familiale={"situation_matrimoniale": _c("Marié(e)", statut="defaut")})
    assert preremplir(fiche, jour=JOUR) == {}


def test_le_statut_per_se_lit_sur_le_libelle_canonique():
    for libelle, attendu in (("Fonctionnaire", "salarie"), ("Profession libérale", "tns"),
                             ("indépendant", "tns")):
        fiche = _fiche(situation_professionnelle_1={"statut": _c(libelle)})
        assert _valeurs(preremplir(fiche, jour=JOUR), "per_deduction")["statut"] == attendu


def test_le_chef_d_entreprise_se_choisit_a_la_main():
    fiche = _fiche(situation_professionnelle_1={"statut": _c("Chef d'entreprise")})
    p = preremplir(fiche, jour=JOUR)["per_deduction"]
    assert "statut" not in p.valeurs
    assert "forme sociale" in p.non_repris["statut"]


def test_la_tmi_de_l_avis_prime():
    fiche = _foyer_marie()
    fiche.revenus.tmi.valeur = 11.0
    fiche.revenus.tmi.statut = "valide"
    assert _valeurs(preremplir(fiche, jour=JOUR), "revenus_fonciers")["tmi_pct"] == "11"


def test_la_tmi_se_calcule_au_bareme_quand_l_avis_ne_la_porte_pas():
    sortie = preremplir(_foyer_marie(), jour=JOUR)
    tmi = sortie["lmnp"].valeurs["tmi_pct"]
    assert tmi.valeur == "11"
    assert "barème 2023" in tmi.detail


def test_un_millesime_non_charge_ne_donne_pas_de_tmi():
    fiche = _foyer_marie()
    fiche.revenus.annee_reference.valeur = 2019
    sortie = preremplir(fiche, jour=JOUR)
    assert "tmi_pct" not in sortie.get("revenus_fonciers", _Vide()).valeurs


class _Vide:
    valeurs: dict = {}


def _avec_contrats(*contrats) -> FicheClient:
    return _fiche(patrimoine_financier=list(contrats))


def test_un_contrat_unique_nourrit_le_rachat():
    fiche = _avec_contrats({
        "type": "assurance_vie", "intitule": "Contrat Horizon", "valeur": 198450.0,
        "total_versements": 142000.0, "date_ouverture": "2008-03-15",
    })
    p = preremplir(fiche, jour=JOUR)["rachat_assurance_vie"]
    assert {k: v.valeur for k, v in p.valeurs.items()} == {
        "valeur_contrat": 198450.0,
        "primes_versees": 142000.0,
        "duree_contrat": "plus_de_8_ans",
    }
    assert p.valeurs["valeur_contrat"].detail == "contrat Contrat Horizon"


def test_un_contrat_ouvert_apres_septembre_2017_n_a_que_des_primes_d_apres():
    fiche = _avec_contrats({"type": "assurance_vie", "date_ouverture": "2020-01-10"})
    p = preremplir(fiche, jour=JOUR)["rachat_assurance_vie"]
    assert p.valeurs["duree_contrat"].valeur == "entre_4_et_8_ans"
    assert p.valeurs["primes_apres_septembre_2017"].valeur == "oui"


def test_le_27_septembre_2017_est_deja_le_nouveau_regime():
    ouvert_ce_jour = _avec_contrats({"type": "assurance_vie", "date_ouverture": "2017-09-27"})
    p = preremplir(ouvert_ce_jour, jour=JOUR)["rachat_assurance_vie"]
    assert p.valeurs["primes_apres_septembre_2017"].valeur == "oui"
    verse_ce_jour = _avec_contrats({"type": "assurance_vie", "date_ouverture": "2012-06-18",
                                    "date_dernier_versement": "2017-09-27"})
    p = preremplir(verse_ce_jour, jour=JOUR)["rachat_assurance_vie"]
    assert "primes_apres_septembre_2017" not in p.valeurs


def test_un_dernier_versement_d_avant_septembre_2017_dit_toutes_les_primes_anciennes():
    fiche = _avec_contrats({"type": "assurance_vie", "date_ouverture": "2012-06-18",
                            "date_dernier_versement": "2016-03-01"})
    p = preremplir(fiche, jour=JOUR)["rachat_assurance_vie"]
    assert p.valeurs["primes_apres_septembre_2017"].valeur == "non"
    sans_date = preremplir(_avec_contrats({"type": "assurance_vie", "date_ouverture": "2012-06-18"}), jour=JOUR)
    assert "primes_apres_septembre_2017" not in sans_date["rachat_assurance_vie"].valeurs


def test_deux_contrats_se_proposent_sans_se_poser():
    fiche = _avec_contrats(
        {"type": "assurance_vie", "intitule": "Contrat Horizon", "valeur": 100000.0},
        {"type": "capitalisation", "valeur": 50000.0, "date_ouverture": "2010-01-04"},
    )
    p = preremplir(fiche, jour=JOUR)["rachat_assurance_vie"]
    assert "valeur_contrat" not in p.valeurs
    assert p.non_repris["valeur_contrat"] == "2 contrats au dossier : choisissez le contrat racheté"
    assert p.objet_libelle == "Contrat racheté"
    assert [o.libelle for o in p.objets] == [
        "Assurance-vie, Contrat Horizon, 100\u202f000\xa0€",
        "Contrat de capitalisation, 50\u202f000\xa0€",
    ]
    assert p.objets[1].valeurs["duree_contrat"].valeur == "plus_de_8_ans"


def test_le_contrat_du_conjoint_et_la_ligne_a_confirmer_ne_comptent_pas():
    fiche = _avec_contrats(
        {"type": "assurance_vie", "valeur": 80000.0, "total_versements": 60000.0},
        {"type": "assurance_vie", "valeur": 90000.0, "titulaire": "personne_2"},
        {"type": "assurance_vie", "statut": "a_confirmer", "reference_contrat": "X1"},
    )
    p = preremplir(fiche, jour=JOUR)["rachat_assurance_vie"]
    assert p.valeurs["valeur_contrat"].valeur == 80000.0


def test_les_revenus_mensuels_du_couple_sont_la_somme_des_deux_bulletins():
    p = preremplir(_foyer_marie(), jour=JOUR)["credit"]
    assert p.valeurs["revenus_mensuels"].valeur == 5900.5


def test_un_seul_salaire_sur_deux_ne_fait_pas_le_revenu_du_foyer():
    fiche = _foyer_marie()
    fiche.situation_professionnelle_2 = None
    p = preremplir(fiche, jour=JOUR)["credit"]
    assert "revenus_mensuels" not in p.valeurs
    assert "conjoint" in p.non_repris["revenus_mensuels"]
    tableau = preremplir(fiche, jour=JOUR)["tableau_amortissement"].valeurs["revenus_mensuels"]
    assert tableau.valeur == 3800.0 and "conjoint" in tableau.note


def test_l_age_se_compte_en_annees_calendaires():
    fiche = _fiche(personne_1={"date_naissance": _c("1960-09-27")})
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["donation"].valeurs["age_donateur"].valeur == 65
    assert sortie["demembrement"].valeurs["age_usufruitier"].valeur == 65
    fiche = _fiche(personne_1={"date_naissance": _c("1960-09-26")})
    assert preremplir(fiche, jour=JOUR)["donation"].valeurs["age_donateur"].valeur == 66


def test_une_date_de_naissance_partielle_ne_donne_pas_d_age():
    fiche = _fiche(personne_1={"date_naissance": _c("1960")})
    assert "donation" not in preremplir(fiche, jour=JOUR)


def test_l_age_au_depart_suit_la_retraite_envisagee_a_venir():
    fiche = _fiche(
        personne_1={"date_naissance": _c("1970-05-01")},
        situation_professionnelle_1={"date_retraite_envisagee": _c("2034-06-01")},
    )
    p = preremplir(fiche, jour=JOUR)["rente_retraite"]
    assert p.valeurs["age_depart"].valeur == 64
    fiche.situation_professionnelle_1.date_retraite_envisagee.valeur = "2020-01-01"
    assert "age_depart" not in preremplir(fiche, jour=JOUR).get("rente_retraite", _Vide()).valeurs


def test_l_ifi_reprend_le_patrimoine_net_taxable_declare():
    fiche = _fiche(ifi_declare={"annee": 2025, "patrimoine_net_taxable": 1_450_000.0})
    v = preremplir(fiche, jour=JOUR)["ifi"].valeurs["patrimoine_net_taxable"]
    assert v.valeur == 1_450_000.0
    assert v.detail == "déclaration d'IFI 2025"


def test_la_provenance_d_un_import_se_dit():
    fiche = _fiche(
        situation_familiale={
            "situation_matrimoniale": _c("Marié(e)", statut="extrait", source={"document_id": "o2s"})
        }
    )
    v = preremplir(fiche, jour=JOUR)["impot_revenu"].valeurs["situation"]
    assert v.detail == "Marié(e) (logiciel client)"


def test_un_bien_locatif_seul_nourrit_la_plus_value():
    fiche = _fiche(patrimoine_immobilier=[
        {"nature": "locatif", "adresse": "3 rue de l'Exemple, Exempleville",
         "valeur_estimee": 320000.0, "montant_acquisition": 200000.0,
         "date_acquisition": "2012-04-02"},
        {"nature": "residence_principale", "valeur_estimee": 500000.0},
        {"nature": "scpi", "valeur_estimee": 49050.0},
    ])
    p = preremplir(fiche, jour=JOUR)["plus_value_immobiliere"]
    assert p.objets == []
    assert {k: v.valeur for k, v in p.valeurs.items()} == {
        "prix_achat": 200000.0,
        "duree_detention_ans": 14,
        "prix_vente": 320000.0,
    }
    assert "hypothèse" in p.valeurs["prix_vente"].detail


def test_le_pret_en_cours_nourrit_son_tableau_de_remboursement():
    fiche = _fiche(passif=[
        {"type": "immobilier", "preteur": "Banque Exemple", "capital_initial": 350000.0,
         "taux_nominal": 3.5, "date_debut": "2024-09-05", "date_fin": "2044-08-05"},
        {"type": "consommation", "capital_initial": 12000.0, "date_fin": "2021-03-01"},
    ])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert {k: v.valeur for k, v in p.valeurs.items()} == {
        "capital": 350000.0,
        "taux_annuel_pct": 3.5,
        "duree_ans": 20,
        "mois_anticipe": 25,
    }


def test_une_duree_qui_ne_tombe_pas_sur_des_annees_entieres_ne_s_arrondit_pas():
    fiche = _fiche(passif=[
        {"type": "immobilier", "capital_initial": 200000.0,
         "date_debut": "2024-09-05", "date_fin": "2044-05-05"},
    ])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert "duree_ans" not in p.valeurs
    assert p.valeurs["capital"].valeur == 200000.0


def test_deux_prets_se_proposent():
    fiche = _fiche(passif=[
        {"type": "immobilier", "preteur": "Banque Exemple", "capital_initial": 350000.0},
        {"type": "consommation", "capital_initial": 15000.0, "date_debut": "2025-01-10"},
    ])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert p.objet_libelle == "Prêt concerné"
    assert [o.libelle for o in p.objets] == [
        "Prêt immobilier, Banque Exemple, 350\u202f000\xa0€",
        "Crédit à la consommation, 15\u202f000\xa0€, depuis 2025",
    ]
    assert "capital" in p.non_repris


def test_la_forme_servie_porte_les_objets():
    fiche = _avec_contrats(
        {"type": "assurance_vie", "valeur": 100000.0},
        {"type": "assurance_vie", "valeur": 50000.0},
    )
    d = en_dict(preremplir(fiche, jour=JOUR))["rachat_assurance_vie"]
    assert d["objet_libelle"] == "Contrat racheté"
    assert d["objets"][0]["valeurs"]["valeur_contrat"] == {
        "valeur": 100000.0, "detail": "le contrat du dossier",
    }


def test_le_seuil_de_150_000_se_mesure_sur_tous_les_contrats_de_l_assure():
    fiche = _avec_contrats(
        {"type": "assurance_vie", "valeur": 198450.0, "total_versements": 142000.0},
        {"type": "capitalisation", "valeur": 64000.0, "total_versements": 58000.0},
        {"type": "assurance_vie", "total_versements": 90000.0, "titulaire": "personne_2"},
    )
    p = preremplir(fiche, jour=JOUR)["rachat_assurance_vie"]
    assert p.valeurs["primes_tous_contrats"].valeur == 200000.0
    fiche.patrimoine_financier[1].total_versements = None
    p = preremplir(fiche, jour=JOUR)["rachat_assurance_vie"]
    assert "primes_tous_contrats" not in p.valeurs
    assert "somme serait fausse" in p.non_repris["primes_tous_contrats"]


def test_la_projection_d_epargne_propose_les_placements_du_foyer():
    fiche = _avec_contrats(
        {"type": "compte_courant", "valeur": 12269.07},
        {"type": "livret", "valeur": 12000.0, "taux_remuneration": 2.4},
        {"type": "assurance_vie", "intitule": "Contrat Horizon", "valeur": 64000.0,
         "versement_programme_montant": 600.0, "versement_programme_periodicite": "trimestrielle"},
    )
    p = preremplir(fiche, jour=JOUR)["epargne"]
    assert [o.libelle for o in p.objets] == [
        "Livret, 12\u202f000\xa0€",
        "Assurance-vie, Contrat Horizon, 64\u202f000\xa0€",
    ]
    livret, contrat = p.objets
    assert {k: v.valeur for k, v in livret.valeurs.items()} == {
        "capital_initial": 12000.0, "taux_annuel_pct": 2.4,
    }
    assert {k: v.valeur for k, v in contrat.valeurs.items()} == {
        "capital_initial": 64000.0, "versement_mensuel": 200.0,
    }


def test_un_seul_placement_se_pose_d_office():
    fiche = _avec_contrats({"type": "pea", "intitule": "PEA", "valeur": 45320.0})
    p = preremplir(fiche, jour=JOUR)["epargne"]
    assert p.objets == []
    assert p.valeurs["capital_initial"].valeur == 45320.0


def _domicilie(code_postal, **extra):
    fiche = _foyer_marie()
    return FicheClient.model_validate(
        {**fiche.model_dump(), "personne_1": {"code_postal": _c(code_postal, **extra)}}
    )


def test_un_code_postal_de_martinique_pose_le_domicile_d_outre_mer():
    sortie = preremplir(_domicilie("97200"), jour=JOUR)
    for cle in ("impot_revenu", "per_deduction", "flat_tax_vs_bareme", "cession_titres"):
        assert _valeurs(sortie, cle)["domicile"] == "guadeloupe_martinique_reunion", cle
    assert "97200" in sortie["impot_revenu"].valeurs["domicile"].detail


def test_la_guyane_et_mayotte_ont_leur_groupe():
    assert _valeurs(preremplir(_domicilie("97300"), jour=JOUR), "impot_revenu")["domicile"] == "guyane_mayotte"
    assert _valeurs(preremplir(_domicilie("97600"), jour=JOUR), "impot_revenu")["domicile"] == "guyane_mayotte"


def test_un_code_postal_de_metropole_pose_la_metropole():
    assert _valeurs(preremplir(_domicilie("75002"), jour=JOUR), "impot_revenu")["domicile"] == "metropole"
    assert _valeurs(preremplir(_domicilie("20000"), jour=JOUR), "impot_revenu")["domicile"] == "metropole"


def test_saint_martin_et_saint_barthelemy_ne_sont_pas_la_guadeloupe():
    for code in ("97133", "97150"):
        p = preremplir(_domicilie(code), jour=JOUR)["impot_revenu"]
        assert "domicile" not in p.valeurs, code
        assert "se choisit à la main" in p.non_repris["domicile"], code


def test_une_collectivite_ou_monaco_ne_se_range_nulle_part():
    for code in ("97500", "98713", "98800", "98000"):
        p = preremplir(_domicilie(code), jour=JOUR)["impot_revenu"]
        assert "domicile" not in p.valeurs, code
        assert "domicile" in p.non_repris, code


def test_un_code_postal_absent_ou_mal_forme_ne_pose_rien():
    assert "domicile" not in _valeurs(preremplir(_foyer_marie(), jour=JOUR), "impot_revenu")
    p = preremplir(_domicilie("972"), jour=JOUR)["impot_revenu"]
    assert "domicile" not in p.valeurs
    assert "domicile" not in p.non_repris


def test_un_code_postal_en_conflit_se_tait_et_le_dit():
    p = preremplir(_domicilie("97200", statut="conflit"), jour=JOUR)["impot_revenu"]
    assert "domicile" not in p.valeurs
    assert "conflit" in p.non_repris["domicile"]


_A_TRANCHE_DECLAREE = (
    "rente_retraite", "revenus_fonciers", "lmnp", "investissement_locatif", "societe_civile",
)


def _domicilie_a(code_postal, revenu):
    fiche = _domicilie(code_postal)
    fiche.revenus.revenu_imposable.valeur = revenu
    return fiche


def test_un_foyer_de_martinique_sous_le_plafond_recoit_la_refaction():
    sortie = preremplir(_domicilie_a("97200", 75_000.0), jour=JOUR)
    for cle in _A_TRANCHE_DECLAREE:
        p = sortie[cle]
        assert p.valeurs["tmi_pct"].valeur == "30", cle
        refaction = p.valeurs["refaction_outre_mer"]
        assert refaction.valeur == "guadeloupe_martinique_reunion", cle
        assert refaction.valeur in {
            ch.cle: ch for ch in info_calculateur(cle).champs
        }["refaction_outre_mer"].choix
        assert refaction.detail == "code postal du domicile (97200)", refaction.detail
        assert "l'euro suivant paie 21 % au lieu de 30 %" in refaction.note, refaction.note
        assert "refaction_outre_mer" not in p.non_repris


def test_la_guyane_pose_son_groupe_et_son_taux():
    refaction = preremplir(_domicilie_a("97300", 75_000.0), jour=JOUR)["lmnp"].valeurs[
        "refaction_outre_mer"
    ]
    assert refaction.valeur == "guyane_mayotte"
    assert "40 %" in refaction.note and "18 % au lieu de 30 %" in refaction.note


def _foyer_d_outre_mer(*, matrimoniale, enfants, parts, revenu, annee=2024, code_postal="97200"):
    return _fiche(
        personne_1={"code_postal": _c(code_postal)},
        situation_familiale={
            "situation_matrimoniale": _c(matrimoniale),
            "personnes_a_charge": _c(enfants),
        },
        revenus={
            "revenu_imposable": _c(revenu),
            "nombre_parts": _c(parts),
            "annee_reference": _c(annee),
        },
    )


def test_dans_la_decote_le_couple_de_martinique_lit_le_taux_mesure():
    fiche = _foyer_d_outre_mer(matrimoniale="Marié(e)", enfants=0, parts=2.0, revenu=40_000.0)
    for cle in _A_TRANCHE_DECLAREE:
        p = preremplir(fiche, jour=JOUR)[cle]
        assert p.valeurs["tmi_pct"].valeur == "11", cle
        assert "refaction_outre_mer" not in p.valeurs, cle
        motif = p.non_repris["refaction_outre_mer"]
        assert _plat(motif) == (
            "réfaction de 30 % sous son plafond de 2 450 € au revenu de l'avis (barème "
            "2024), mais la décote joue : 1 000 € de plus portent l'impôt du foyer de "
            "433 € à 545 €, soit 11,2 % ; sans réfaction le calcul prend 11 %, avec "
            "7,7 % : à choisir à la main"
        ), motif
        assert "l'euro suivant paie 7,7 %" not in motif


def test_dans_la_decote_le_celibataire_de_martinique_lit_le_taux_mesure():
    fiche = _foyer_d_outre_mer(matrimoniale="Célibataire", enfants=0, parts=1.0, revenu=30_000.0)
    p = preremplir(fiche, jour=JOUR)["revenus_fonciers"]
    assert p.valeurs["tmi_pct"].valeur == "30"
    assert "refaction_outre_mer" not in p.valeurs
    motif = p.non_repris["refaction_outre_mer"]
    assert "la décote joue" in motif
    assert "de 1 312 € à 1 617 €, soit 30,5 %" in _plat(motif)
    assert "sans réfaction le calcul prend 30 %, avec 21 %" in motif


def test_une_part_sans_situation_se_mesure_aussi():
    fiche = _fiche(
        personne_1={"code_postal": _c("97200")},
        revenus={
            "revenu_imposable": _c(30_000.0),
            "nombre_parts": _c(1.0),
            "annee_reference": _c(2024),
        },
    )
    motif = preremplir(fiche, jour=JOUR)["lmnp"].non_repris["refaction_outre_mer"]
    assert "soit 30,5 %" in motif


def test_un_impot_entierement_absorbe_par_la_decote_le_dit():
    fiche = _foyer_d_outre_mer(matrimoniale="Marié(e)", enfants=0, parts=2.0, revenu=30_000.0)
    motif = preremplir(fiche, jour=JOUR)["lmnp"].non_repris["refaction_outre_mer"]
    assert "1 000 € de plus laissent l'impôt du foyer à 0 €" in _plat(motif)


def test_un_plafond_atteint_en_chemin_se_mesure():
    fiche = _foyer_d_outre_mer(matrimoniale="Célibataire", enfants=0, parts=1.0, revenu=50_000.0)
    p = preremplir(fiche, jour=JOUR)["lmnp"]
    assert "refaction_outre_mer" not in p.valeurs
    motif = p.non_repris["refaction_outre_mer"]
    assert "plafond atteint dans les 1 000 € suivants" in _plat(motif)
    assert "soit 30 %" in motif


def test_des_parts_inexpliquees_dans_la_decote_possible_restent_inverifiables():
    fiche = _foyer_d_outre_mer(matrimoniale="Célibataire", enfants=1, parts=2.0, revenu=25_000.0)
    p = preremplir(fiche, jour=JOUR)["lmnp"]
    assert "refaction_outre_mer" not in p.valeurs
    assert "la décote peut jouer" in p.non_repris["refaction_outre_mer"]
    assert "invérifiable" in p.non_repris["refaction_outre_mer"]


def test_la_demi_part_de_personne_seule_ne_laisse_pas_poser_la_refaction():
    fiche = _foyer_d_outre_mer(matrimoniale="Célibataire", enfants=0, parts=1.5, revenu=54_000.0)
    p = preremplir(fiche, jour=JOUR)["revenus_fonciers"]
    assert "refaction_outre_mer" not in p.valeurs
    assert "invérifiable" in p.non_repris["refaction_outre_mer"]


def test_une_refaction_deja_plafonnee_laisse_la_tranche_pleine_et_le_dit():
    fiche = _domicilie("97200")
    fiche.revenus.revenu_imposable.valeur = 300_000.0
    p = preremplir(fiche, jour=JOUR)["revenus_fonciers"]
    assert p.valeurs["tmi_pct"].valeur == "41"
    refaction = p.valeurs["refaction_outre_mer"]
    assert refaction.valeur == "plafond_atteint"
    assert refaction.detail == "code postal du domicile (97200)"
    assert "plafond" in refaction.note and "tranche pleine" in refaction.note
    assert "€" in refaction.note and "EUR" not in refaction.note
    assert "refaction_outre_mer" not in p.non_repris
    assert en_dict({"revenus_fonciers": p})["revenus_fonciers"]["valeurs"]["refaction_outre_mer"][
        "note"
    ] == refaction.note


def test_la_metropole_se_pose_aucune_refaction_et_un_domicile_inconnu_ne_change_rien():
    sortie = preremplir(_domicilie("75002"), jour=JOUR)
    for cle in _A_TRANCHE_DECLAREE:
        refaction = sortie[cle].valeurs["refaction_outre_mer"]
        assert refaction.valeur == "aucune", cle
        assert refaction.detail == "code postal du domicile (75002)", cle
        assert refaction.note == "domicile en métropole : aucune réfaction", cle
    for fiche in (_foyer_marie(), _domicilie("97150")):
        sortie = preremplir(fiche, jour=JOUR)
        for cle in _A_TRANCHE_DECLAREE:
            assert "refaction_outre_mer" not in sortie[cle].valeurs, cle
            assert "refaction_outre_mer" not in sortie[cle].non_repris, cle


def test_sans_revenu_le_plafond_ne_se_devine_pas():
    fiche = _domicilie("97200")
    fiche.revenus.revenu_imposable.valeur = None
    fiche.revenus.revenu_imposable.statut = "manquant"
    p = preremplir(fiche, jour=JOUR)["lmnp"]
    assert "refaction_outre_mer" not in p.valeurs
    assert "à choisir à la main" in p.non_repris["refaction_outre_mer"]


def test_un_millesime_non_charge_ne_donne_pas_de_refaction():
    fiche = _domicilie("97200")
    fiche.revenus.annee_reference.valeur = 2019
    p = preremplir(fiche, jour=JOUR)["lmnp"]
    assert "refaction_outre_mer" not in p.valeurs
    assert "2019" in p.non_repris["refaction_outre_mer"]


def test_un_code_postal_en_conflit_tait_aussi_la_refaction():
    p = preremplir(_domicilie("97200", statut="conflit"), jour=JOUR)["lmnp"]
    assert "refaction_outre_mer" not in p.valeurs
    assert "conflit" in p.non_repris["refaction_outre_mer"]


def _foyer_avec_budget(**extra) -> FicheClient:
    base = _foyer_marie().model_dump()
    base["personne_1"] = {"loyer_mensuel": 1100.0, "charges_locatives_mensuelles": 90.0}
    base["revenus"] = {
        **base["revenus"],
        "impot_net": _c(5400.0),
        "pensions_alimentaires_versees": _c(3600.0),
    }
    base["passif"] = [
        {"type": "consommation", "mensualite": 210.0, "date_fin": "2028-05-05"},
        {"type": "consommation", "mensualite": 300.0, "date_fin": "2025-01-05"},
        {
            "type": "autre",
            "mensualite": 900.0,
            "periodicite_echeance": "trimestrielle",
            "date_fin": "2030-01-05",
        },
    ]
    base["patrimoine_financier"] = [
        {"type": "livret", "valeur": 18000.0},
        {"type": "compte_courant", "valeur": 4200.0},
        {
            "type": "assurance_vie",
            "valeur": 90000.0,
            "versement_programme_montant": 300.0,
            "versement_programme_periodicite": "mensuelle",
        },
        {
            "type": "per",
            "valeur": 20000.0,
            "versement_programme_montant": 600.0,
            "versement_programme_periodicite": "trimestrielle",
        },
    ]
    base.update(extra)
    return FicheClient.model_validate(base)


def test_le_budget_reprend_ce_qui_se_lit_sur_des_pieces():
    v = _valeurs(preremplir(_foyer_avec_budget(), jour=JOUR), "budget")
    assert v["salaires"] == 5900.5
    assert v["impot_revenu"] == 450.0
    assert v["pension_versee"] == 300.0
    assert v["loyer"] == 1190.0
    assert v["credit_consommation"] == 210.0
    assert v["autres_emprunts"] == 300.0
    assert v["epargne_assurance_vie"] == 300.0
    assert v["epargne_retraite"] == 200.0
    assert v["epargne_disponible"] == 22200.0
    assert v["personnes_foyer"] == 4


def test_le_budget_ne_devine_pas_le_train_de_vie():
    v = _valeurs(preremplir(_foyer_avec_budget(), jour=JOUR), "budget")
    for poste in ("alimentation", "loisirs", "vacances", "carburant", "habillement"):
        assert poste not in v


def test_un_pret_immobilier_se_range_quand_le_foyer_n_a_qu_un_usage():
    pret = {"type": "immobilier", "mensualite": 1350.0, "date_fin": "2040-01-05"}
    principale = _foyer_avec_budget(
        passif=[pret], patrimoine_immobilier=[{"nature": "residence_principale"}]
    )
    locatif = _foyer_avec_budget(passif=[pret], patrimoine_immobilier=[{"nature": "locatif"}])
    assert _valeurs(preremplir(principale, jour=JOUR), "budget")["credit_residence_principale"] == 1350.0
    assert _valeurs(preremplir(locatif, jour=JOUR), "budget")["credit_immobilier_locatif"] == 1350.0


def test_un_pret_immobilier_a_l_usage_ambigu_ne_se_range_pas():
    pret = {"type": "immobilier", "mensualite": 1350.0, "date_fin": "2040-01-05"}
    fiche = _foyer_avec_budget(
        passif=[pret],
        patrimoine_immobilier=[{"nature": "residence_principale"}, {"nature": "locatif"}],
    )
    p = preremplir(fiche, jour=JOUR)["budget"]
    assert "credit_residence_principale" not in p.valeurs
    assert "credit_immobilier_locatif" not in p.valeurs
    assert "à répartir" in p.non_repris["credit_residence_principale"]


def test_un_seul_salaire_sur_deux_ne_fait_pas_les_revenus_du_budget():
    fiche = _foyer_avec_budget(situation_professionnelle_2={})
    p = preremplir(fiche, jour=JOUR)["budget"]
    assert "salaires" not in p.valeurs
    assert "conjoint" in p.non_repris["salaires"]


def _foyer_avec_patrimoine() -> FicheClient:
    base = _foyer_marie().model_dump()
    base["situation_professionnelle_1"] = {
        **base["situation_professionnelle_1"],
        "date_retraite_envisagee": _c("2041-07-01"),
    }
    base["patrimoine_immobilier"] = [
        {"nature": "residence_principale", "valeur_estimee": 420000.0},
        {"nature": "locatif", "valeur_estimee": 180000.0},
        {"nature": "locatif"},
    ]
    base["patrimoine_financier"] = [
        {"type": "livret", "valeur": 18000.0},
        {
            "type": "assurance_vie",
            "valeur": 90000.0,
            "versement_programme_montant": 300.0,
            "versement_programme_periodicite": "mensuelle",
        },
        {"type": "pea", "valeur": 40000.0, "statut": "a_confirmer"},
    ]
    base["passif"] = [
        {
            "type": "immobilier",
            "capital_restant_du": 200000.0,
            "date_capital_restant_du": "2026-01-05",
            "mensualite_hors_assurance": 1100.0,
            "taux_nominal": 2.0,
            "date_fin": "2044-01-05",
        },
        {"type": "consommation", "capital_restant_du": 5000.0, "date_fin": "2025-01-05"},
    ]
    return FicheClient.model_validate(base)


def test_la_projection_part_du_patrimoine_chiffre_de_la_fiche():
    p = preremplir(_foyer_avec_patrimoine(), jour=JOUR)["projection_patrimoine"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["valeur_immobilier"] == 600000.0
    assert v["valeur_financier"] == 90000.0
    assert v["tresorerie"] == 18000.0
    assert v["versements_annuels"] == 3600.0
    assert v["revenus_annuels"] == 70806.0
    assert v["annee_retraite"] == 2041
    assert v["pret_1_taux_pct"] == 2.0
    assert v["pret_1_mensualite"] == 1100.0
    assert v["pret_1_annee_fin"] == 2044
    assert "pret_2_capital" not in v


def test_le_capital_restant_du_est_recalcule_au_jour_de_l_etude():
    p = preremplir(_foyer_avec_patrimoine(), jour=JOUR)["projection_patrimoine"]
    capital = p.valeurs["pret_1_capital"]
    assert 193_000 < capital.valeur < 195_000
    assert capital.detail == "capital restant dû recalculé au 26/09/2026"


def test_un_pret_sans_taux_garde_le_chiffre_lu_et_le_dit():
    fiche = _foyer_avec_patrimoine()
    fiche.passif[0].taux_nominal = None
    capital = preremplir(fiche, jour=JOUR)["projection_patrimoine"].valeurs["pret_1_capital"]
    assert capital.valeur == 200000.0
    assert capital.detail == "capital restant dû lu au 05/01/2026, non recalculé"


def test_la_projection_ne_pose_aucune_hypothese():
    v = _valeurs(preremplir(_foyer_avec_patrimoine(), jour=JOUR), "projection_patrimoine")
    for champ in (
        "horizon_ans", "taux_immobilier_pct", "taux_financier_pct", "taux_tresorerie_pct",
        "indexation_revenus_pct", "indexation_depenses_pct",
    ):
        assert champ not in v


def test_plus_de_trois_prets_ne_se_regroupent_pas_tout_seuls():
    fiche = _foyer_avec_patrimoine()
    pret = fiche.passif[0]
    fiche.passif = [pret, pret.model_copy(), pret.model_copy(), pret.model_copy()]
    p = preremplir(fiche, jour=JOUR)["projection_patrimoine"]
    assert "pret_1_capital" not in p.valeurs
    assert "regroupez-les" in p.non_repris["pret_1_capital"]


def test_la_declaration_d_ifi_fait_foi_et_tait_les_composantes():
    fiche = _foyer_avec_patrimoine()
    fiche = FicheClient.model_validate(
        {**fiche.model_dump(), "ifi_declare": {"patrimoine_net_taxable": 1_650_000.0, "annee": 2026}}
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "ifi")
    assert v == {"patrimoine_net_taxable": 1_650_000.0, "annee": 2026}


def test_sans_declaration_les_biens_de_la_fiche_font_les_composantes():
    p = preremplir(_foyer_avec_patrimoine(), jour=JOUR)["ifi"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["residence_principale"] == 420000.0
    assert v["autres_biens"] == 180000.0
    assert 190_000 < v["dettes"] <= 200_000
    assert "patrimoine_net_taxable" not in v
    assert v["annee"] == 2026
    assert p.valeurs["dettes"].detail == (
        "capital restant dû des prêts immobiliers amortissables, lu au 05/01/2026, pas au "
        "01/01/2026"
    )


def test_les_parts_de_societe_se_reprennent_a_leur_valeur_sans_coefficient():
    fiche = FicheClient.model_validate(
        {
            **_foyer_marie().model_dump(),
            "patrimoine_immobilier": [
                {"nature": "residence_principale", "valeur_estimee": 900000.0},
                {"nature": "scpi", "valeur_estimee": 200000.0},
                {"nature": "locatif", "valeur_estimee": 300000.0, "mode_detention": "sci"},
            ],
        }
    )
    p = preremplir(fiche, jour=JOUR)["ifi"]
    assert "autres_biens" not in p.valeurs
    assert p.valeurs["scpi_opci"].valeur == 200000.0
    assert p.valeurs["parts_societes"].valeur == 300000.0
    assert "borne haute" in p.non_repris["scpi_opci_coefficient_pct"]
    assert "borne haute" in p.non_repris["parts_societes_coefficient_pct"]


def test_la_detention_se_lit_quote_part_usufruit_et_nue_propriete():
    fiche = FicheClient.model_validate(
        {
            **_foyer_marie().model_dump(),
            "patrimoine_immobilier": [
                {"nature": "residence_principale", "valeur_estimee": 800000.0,
                 "mode_detention": "Indivision, détenu à 50 %"},
                {"nature": "residence_secondaire", "valeur_estimee": 400000.0,
                 "mode_detention": "usufruit"},
                {"nature": "locatif", "valeur_estimee": 250000.0,
                 "mode_detention": "nue_propriete"},
            ],
        }
    )
    p = preremplir(fiche, jour=JOUR)["ifi"]
    assert p.valeurs["residence_principale"].valeur == 400000.0
    assert "quote-part" in p.valeurs["residence_principale"].detail
    # L'usufruitier déclare la pleine propriété (art. 968) ; la nue-propriété se tait.
    assert p.valeurs["autres_biens"].valeur == 400000.0
    assert "usufruit" in p.valeurs["autres_biens"].detail
    assert "nue-propriété" in p.non_repris["demembrement_968_pleine_propriete"]


def test_un_pret_in_fine_se_reprend_avec_sa_duree_et_ses_annees_ecoulees():
    fiche = _foyer_avec_patrimoine()
    fiche.passif[0].type = "in_fine"
    fiche.passif[0].capital_initial = 200000.0
    fiche.passif[0].date_debut = "2019-03-01"
    fiche.passif[0].date_fin = "2034-03-01"
    p = preremplir(fiche, jour=JOUR)["ifi"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert "dettes" not in v
    assert v["pret_in_fine_montant"] == 200000.0
    assert v["pret_in_fine_duree_ans"] == 15
    assert v["pret_in_fine_ecoule_ans"] == 6


def test_un_pret_in_fine_sans_dates_se_tait():
    fiche = _foyer_avec_patrimoine()
    fiche.passif[0].type = "in_fine"
    p = preremplir(fiche, jour=JOUR)["ifi"]
    assert "pret_in_fine_montant" not in p.valeurs
    assert "in fine" in p.non_repris["pret_in_fine_montant"]


def _foyer_avec_prets(*prets) -> FicheClient:
    fiche = _foyer_marie()
    return _fiche(**{**fiche.model_dump(), "passif": list(prets)})


def test_la_capacite_d_acquisition_reprend_les_revenus_et_la_charge_des_prets():
    fiche = _foyer_avec_prets(
        {"type": "immobilier", "mensualite": 1350.0, "date_fin": "2040-01-05"},
        {"type": "consommation", "mensualite": 900.0, "periodicite_echeance": "trimestrielle"},
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "capacite_acquisition")
    assert v["revenus_mensuels"] == 5900.5
    assert v["charges_credit_existantes"] == 1650.0


def test_un_pret_solde_ne_pese_plus_sur_la_capacite():
    fiche = _foyer_avec_prets(
        {"type": "immobilier", "mensualite": 1350.0, "date_fin": "2040-01-05"},
        {"type": "consommation", "mensualite": 300.0, "date_fin": "2026-01-05"},
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "capacite_acquisition")
    assert v["charges_credit_existantes"] == 1350.0


def test_un_pret_sans_echeance_connue_tait_la_charge_et_le_dit():
    fiche = _foyer_avec_prets(
        {"type": "immobilier", "mensualite": 1350.0, "date_fin": "2040-01-05"},
        {"type": "consommation"},
    )
    p = preremplir(fiche, jour=JOUR)["capacite_acquisition"]
    assert "charges_credit_existantes" not in p.valeurs
    assert "sous-estimée" in p.non_repris["charges_credit_existantes"]


def test_un_pret_a_confirmer_tait_la_charge():
    fiche = _foyer_avec_prets(
        {"type": "immobilier", "mensualite": 1350.0, "statut": "a_confirmer"},
    )
    p = preremplir(fiche, jour=JOUR)["capacite_acquisition"]
    assert "charges_credit_existantes" not in p.valeurs
    assert "charges_credit_existantes" in p.non_repris


def test_une_fiche_sans_pret_ne_pose_pas_zero():
    p = preremplir(_foyer_marie(), jour=JOUR)["capacite_acquisition"]
    assert "charges_credit_existantes" not in p.valeurs
    assert "charges_credit_existantes" not in p.non_repris


def test_le_locatif_et_la_societe_civile_recoivent_la_tranche_marginale():
    sortie = preremplir(_foyer_marie(), jour=JOUR)
    tmi = sortie["lmnp"].valeurs["tmi_pct"].valeur
    assert sortie["investissement_locatif"].valeurs["tmi_pct"].valeur == tmi
    assert sortie["societe_civile"].valeurs["tmi_pct"].valeur == tmi
    assert sortie["investissement_locatif"].valeurs["annee_revenus"].valeur == 2023
    assert "annee" not in sortie["societe_civile"].valeurs


def test_le_projet_lui_meme_reste_a_saisir():
    sortie = preremplir(_foyer_marie(), jour=JOUR)
    for champ in ("prix", "loyer_mensuel", "travaux", "apport"):
        assert champ not in sortie["investissement_locatif"].valeurs
    for champ in ("apport", "taux_annuel_pct", "duree_ans"):
        assert champ not in sortie["capacite_acquisition"].valeurs


def _salarie_et_conjoint(**extra) -> FicheClient:
    base = {
        "personne_1": {"prenoms": _c("Géraldine")},
        "personne_2": {"prenoms": _c("Pierre")},
        "situation_familiale": {"situation_matrimoniale": _c("Marié(e)")},
        "situation_professionnelle_1": {
            "statut": _c("Salarié(e)"), "salaire_net_mensuel": 3800.0,
            "net_imposable_mensuel": 4000.0, **_SANS_PRELEVEMENT,
        },
        "situation_professionnelle_2": {},
        "revenus": {"annee_reference": _c(2025)},
    }
    for cle, valeur in extra.items():
        base[cle] = {**base.get(cle, {}), **valeur} if isinstance(valeur, dict) else valeur
    return _fiche(**base)


def test_sans_bulletin_le_salaire_de_l_avis_complete_le_foyer():
    fiche = _salarie_et_conjoint(
        revenus={"salaires_personne_2": _c(30000.0, preuve={"origine": "avis d'imposition"})}
    )
    sortie = preremplir(fiche, jour=JOUR)
    salaires = sortie["budget"].valeurs["salaires"]
    assert salaires.valeur == 6300.0
    assert "bulletin" in salaires.detail and "avis d'imposition" in salaires.detail
    assert sortie["credit"].valeurs["revenus_mensuels"].valeur == 6300.0
    assert sortie["projection_patrimoine"].valeurs["revenus_annuels"].valeur == 75600.0


def test_le_bulletin_et_l_avis_ne_comptent_pas_deux_fois_le_meme_salaire():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={
            "salaire_net_mensuel": 2100.0, "net_imposable_mensuel": 2200.0, **_SANS_PRELEVEMENT,
        },
        revenus={"salaires_personne_1": _c(48000.0), "salaires_personne_2": _c(26000.0)},
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "budget")
    assert v["salaires"] == 5900.0


def test_le_gerant_majoritaire_se_range_en_revenus_professionnels():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={"statut": _c("Chef d'entreprise")},
        revenus={"salaires_personne_2": _c(60000.0)},
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "budget")
    assert v["salaires"] == 3800.0
    assert v["revenus_professionnels"] == 5000.0


def test_le_benefice_de_l_avis_ne_double_pas_celui_du_bilan():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={
            "statut": _c("Profession libérale"),
            "regime_fiscal": "bnc",
            "revenu_tns_annuel": 54000.0,
            "exercice_reference": 2025,
        },
        revenus={"bic_bnc_ba": _c(52800.0)},
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "budget")
    assert v["revenus_professionnels"] == 4400.0


def test_le_resultat_d_une_societe_a_l_is_n_est_pas_le_revenu_du_dirigeant():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={
            "statut": _c("Chef d'entreprise"),
            "regime_fiscal": "is",
            "revenu_tns_annuel": 120000.0,
            "resultat_net_annuel": 120000.0,
        },
    )
    p = preremplir(fiche, jour=JOUR)["budget"]
    assert "revenus_professionnels" not in p.valeurs
    assert "conjoint" in p.non_repris["revenus_professionnels"]
    assert p.valeurs["salaires"].valeur == 3800.0
    assert "revenus_mensuels" not in preremplir(fiche, jour=JOUR)["credit"].valeurs


def test_la_remuneration_lue_au_bilan_est_le_revenu_du_dirigeant():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={
            "statut": _c("Chef d'entreprise"),
            "regime_fiscal": "is",
            "revenu_tns_annuel": 48000.0,
            "resultat_net_annuel": 30000.0,
            "exercice_reference": 2025,
        },
    )
    sortie = preremplir(fiche, jour=JOUR)
    pro = sortie["budget"].valeurs["revenus_professionnels"]
    assert pro.valeur == 4000.0
    assert "rémunération du dirigeant" in pro.detail
    assert sortie["capacite_acquisition"].valeurs["revenus_mensuels"].valeur == 7800.0


def test_un_conjoint_retraite_n_est_pas_un_trou():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={"statut": _c("Retraité(e)")},
        revenus={"pensions_retraites": _c(24000.0)},
    )
    sortie = preremplir(fiche, jour=JOUR)
    v = _valeurs(sortie, "budget")
    assert v["salaires"] == 3800.0
    assert v["pensions_retraite"] == 2000.0
    assert sortie["credit"].valeurs["revenus_mensuels"].valeur == 5800.0


def test_un_retraite_sans_pension_connue_tait_les_revenus_du_foyer():
    fiche = _salarie_et_conjoint(situation_professionnelle_2={"statut": _c("Retraité(e)")})
    p = preremplir(fiche, jour=JOUR)["credit"]
    assert "revenus_mensuels" not in p.valeurs
    assert "pension" in p.non_repris["revenus_mensuels"]


def test_les_loyers_ne_gonflent_pas_la_capacite_d_emprunt():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={"statut": _c("Sans activité professionnelle")},
        patrimoine_immobilier=[{"nature": "locatif", "revenus_locatifs_annuels": 9600.0}],
    )
    revenus = preremplir(fiche, jour=JOUR)["capacite_acquisition"].valeurs["revenus_mensuels"]
    assert revenus.valeur == 3800.0
    assert "hors loyers" in revenus.detail


def test_les_loyers_et_les_revenus_financiers_entrent_au_budget():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_2={"statut": _c("Sans activité professionnelle")},
        revenus={"revenus_capitaux_mobiliers": _c(2400.0), "revenus_fonciers": _c(5000.0)},
        patrimoine_immobilier=[
            {"nature": "locatif", "revenus_locatifs_annuels": 9600.0},
            {"nature": "scpi", "revenus_locatifs_annuels": 2400.0},
            {"nature": "locatif", "revenus_locatifs_annuels": 6000.0, "statut": "a_confirmer"},
        ],
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "budget")
    assert v["revenus_fonciers"] == 1000.0
    assert v["revenus_financiers"] == 200.0


def test_le_foncier_net_de_l_avis_ne_se_reprend_pas_tel_quel():
    fiche = _salarie_et_conjoint(revenus={"revenus_fonciers": _c(5000.0)})
    p = preremplir(fiche, jour=JOUR)["budget"]
    assert "revenus_fonciers" not in p.valeurs
    assert "loyers encaissés" in p.non_repris["revenus_fonciers"]


def test_la_complementaire_individuelle_entre_au_budget_la_collective_non():
    individuelle = {"type": "mutuelle_sante", "souscription": "individuelle", "cotisation_annuelle": 1440.0}
    collective = {"type": "mutuelle_sante", "souscription": "collective", "cotisation_annuelle": 900.0}
    prevoyance = {"type": "prevoyance", "souscription": "individuelle", "cotisation_annuelle": 600.0}
    emprunteur = {"type": "garantie_emprunteur", "cotisation_annuelle": 480.0}
    fiche = _salarie_et_conjoint(couvertures=[individuelle, collective, prevoyance, emprunteur])
    v = _valeurs(preremplir(fiche, jour=JOUR), "budget")
    assert v["sante"] == 120.0
    assert v["autres_engagements"] == 50.0


def test_un_contrat_sans_souscription_se_tait_chez_un_salarie():
    fiche = _salarie_et_conjoint(
        couvertures=[{"type": "mutuelle_sante", "cotisation_annuelle": 1440.0}]
    )
    p = preremplir(fiche, jour=JOUR)["budget"]
    assert "sante" not in p.valeurs
    assert "individuel ou collectif" in p.non_repris["sante"]


def test_l_epargne_salariale_du_bulletin_ne_sort_pas_deux_fois():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_1={"epargne_salariale_montant_mensuel": 150.0},
        situation_professionnelle_2={"statut": _c("Sans activité professionnelle")},
    )
    p = preremplir(fiche, jour=JOUR)["budget"]
    assert "epargne_salariale" not in p.valeurs
    assert "budget du mois" in p.non_repris["epargne_salariale"]


def test_une_fiche_vide_reste_muette_sur_les_revenus():
    fiche = _fiche(personne_2={"prenoms": _c("Pierre")})
    assert "budget" not in preremplir(fiche, jour=JOUR)


def _retraite_en_vue(**sp) -> FicheClient:
    return _fiche(
        personne_1={"date_naissance": _c("1970-05-01")},
        situation_professionnelle_1={
            "statut": _c("Salarié(e)"),
            "salaire_net_mensuel": 4000.0,
            "net_imposable_mensuel": 4200.0,
            **_SANS_PRELEVEMENT,
            "date_retraite_envisagee": _c("2035-06-01"),
            "pension_estimee_annuelle": 26000.0,
            **sp,
        },
        patrimoine_immobilier=[{"nature": "locatif", "revenus_locatifs_annuels": 8400.0}],
    )


def test_la_projection_reprend_la_pension_estimee_et_les_loyers():
    p = preremplir(_retraite_en_vue(), jour=JOUR)["projection_patrimoine"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["revenus_annuels"] == 56400.0
    assert v["annee_retraite"] == 2035
    assert v["revenus_retraite_annuels"] == 34400.0
    assert "relevé de carrière" in p.valeurs["revenus_retraite_annuels"].detail


def test_la_date_du_taux_plein_du_releve_commande_l_annee_de_retraite():
    fiche = _retraite_en_vue(date_depart_taux_plein="2037-01-01")
    p = preremplir(fiche, jour=JOUR)["projection_patrimoine"]
    annee = p.valeurs["annee_retraite"]
    assert (annee.valeur, annee.detail) == (
        2037, "départ au taux plein au relevé de carrière (2037-01-01)"
    )
    assert "taux plein en" not in p.valeurs["revenus_retraite_annuels"].detail
    fiche.situation_professionnelle_1.date_depart_taux_plein = "2038"
    assert preremplir(fiche, jour=JOUR)["projection_patrimoine"].valeurs["annee_retraite"].valeur == 2038


def test_un_taux_plein_deja_atteint_laisse_la_retraite_envisagee_et_la_pension_le_dit():
    fiche = _retraite_en_vue(date_depart_taux_plein="2024-01-01")
    p = preremplir(fiche, jour=JOUR)["projection_patrimoine"]
    assert p.valeurs["annee_retraite"].valeur == 2035
    assert "taux plein en 2024" in p.valeurs["revenus_retraite_annuels"].detail


def test_sans_pension_estimee_les_revenus_de_retraite_se_taisent():
    fiche = _retraite_en_vue(pension_estimee_annuelle=None)
    p = preremplir(fiche, jour=JOUR)["projection_patrimoine"]
    assert "revenus_retraite_annuels" not in p.valeurs
    assert "relevé de situation individuelle" in p.non_repris["revenus_retraite_annuels"]


def test_un_conjoint_qui_travaille_tait_les_revenus_de_retraite_du_foyer():
    fiche = _retraite_en_vue()
    fiche = FicheClient.model_validate(
        {**fiche.model_dump(), "personne_2": {"prenoms": _c("Pierre")},
         "situation_professionnelle_2": {
             "salaire_net_mensuel": 2500.0, "net_imposable_mensuel": 2600.0, **_SANS_PRELEVEMENT,
         }}
    )
    p = preremplir(fiche, jour=JOUR)["projection_patrimoine"]
    assert p.valeurs["revenus_annuels"].valeur == 86400.0
    assert "revenus_retraite_annuels" not in p.valeurs
    assert "conjoint" in p.non_repris["revenus_retraite_annuels"]


def test_le_per_d_un_non_salarie_reprend_son_benefice_de_l_annee():
    fiche = _fiche(
        situation_professionnelle_1={
            "statut": _c("Profession libérale"),
            "regime_fiscal": "bnc",
            "revenu_tns_annuel": 85000.0,
            "exercice_reference": 2023,
        },
        revenus={"annee_reference": _c(2023)},
    )
    p = preremplir(fiche, jour=JOUR)["per_deduction"]
    assert p.valeurs["statut"].valeur == "tns"
    assert p.valeurs["revenus_professionnels"].valeur == 85000.0


def test_un_bilan_d_une_autre_annee_cede_la_place_a_l_avis():
    fiche = _fiche(
        situation_professionnelle_1={
            "statut": _c("Profession libérale"),
            "regime_fiscal": "bnc",
            "revenu_tns_annuel": 85000.0,
            "exercice_reference": 2022,
        },
        revenus={"annee_reference": _c(2023), "bic_bnc_ba": _c(79000.0)},
    )
    p = preremplir(fiche, jour=JOUR)["per_deduction"]
    assert p.valeurs["revenus_professionnels"].valeur == 79000.0
    assert "2023" in p.valeurs["revenus_professionnels"].detail


def test_le_per_d_un_salarie_tait_des_revenus_d_une_autre_annee():
    p = preremplir(_foyer_marie(), jour=JOUR)["per_deduction"]
    assert "revenus_professionnels" not in p.valeurs
    assert "2022" in p.non_repris["revenus_professionnels"]


def test_les_deux_personnes_se_proposent_au_per():
    fiche = _foyer_marie()
    fiche.situation_professionnelle_2.statut.valeur = "Profession libérale"
    fiche.situation_professionnelle_2.statut.statut = "valide"
    p = preremplir(fiche, jour=JOUR)["per_deduction"]
    assert p.objet_libelle == "Souscripteur du PER"
    assert [o.valeurs["statut"].valeur for o in p.objets] == ["salarie", "tns"]
    assert "statut" not in p.valeurs
    assert "souscripteur" in p.non_repris["statut"]


def test_le_chef_d_entreprise_d_une_sas_cotise_comme_un_salarie():
    fiche = _fiche(
        situation_professionnelle_1={"statut": _c("Chef d'entreprise"), "forme_entreprise": "SAS"}
    )
    statut = preremplir(fiche, jour=JOUR)["per_deduction"].valeurs["statut"]
    assert statut.valeur == "salarie"
    assert "SAS" in statut.detail


def _foyer_dirigeant(*societes, **sp) -> FicheClient:
    return _fiche(
        personne_1={"prenoms": _c("Warren"), "nom_usage": _c("BUFFETT")},
        personne_2={"prenoms": _c("Géraldine"), "nom_usage": _c("WEISS")},
        situation_familiale={"situation_matrimoniale": _c("Marié(e)")},
        situation_professionnelle_1=sp,
        societes=list(societes),
    )


_SARL_ACME = {
    "denomination": "ACME",
    "forme": "SARL",
    "siren": "123456789",
    "capital_social": 10000.0,
    "dirigeants": [{"nom": "Warren BUFFETT", "qualite": "Gérant"}],
    "associes": [
        {"nom": "BUFFETT Warren", "parts": 400, "apport": 4000.0},
        {"nom": "WEISS Géraldine", "parts": 200, "apport": 2000.0},
        {"nom": "MUNGER Charlie", "parts": 400, "apport": 4000.0},
    ],
}


def test_le_gerant_majoritaire_aux_statuts_pose_son_statut_et_sa_base_de_dividendes():
    p = preremplir(_foyer_dirigeant(_SARL_ACME), jour=JOUR)["remuneration_dirigeant"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["statut"] == "gerant_majoritaire"
    assert v["base_dividendes"] == 6000.0
    assert "60 %" in p.valeurs["statut"].detail
    assert v["situation"] == "couple"


def test_un_gerant_minoritaire_se_dit_et_ne_se_pose_pas():
    sarl = {**_SARL_ACME, "associes": [
        {"nom": "BUFFETT Warren", "parts": 300},
        {"nom": "MUNGER Charlie", "parts": 700},
    ]}
    p = preremplir(_foyer_dirigeant(sarl), jour=JOUR)["remuneration_dirigeant"]
    assert "statut" not in p.valeurs
    assert "minoritaire" in p.non_repris["statut"]


def test_un_gerant_sans_statuts_connus_se_tait_et_le_dit():
    sarl = {**_SARL_ACME, "associes": []}
    p = preremplir(_foyer_dirigeant(sarl), jour=JOUR)["remuneration_dirigeant"]
    assert "statut" not in p.valeurs
    assert "statuts" in p.non_repris["statut"]


def test_le_president_de_sas_au_kbis_et_la_selarl_liberale():
    sas = {
        "denomination": "Manufacture Vercors", "forme": "Société par actions simplifiée",
        "dirigeants": [{"nom": "BUFFETT Warren", "qualite": "Président"}],
    }
    p = preremplir(_foyer_dirigeant(sas), jour=JOUR)["remuneration_dirigeant"]
    assert p.valeurs["statut"].valeur == "president_sas"
    selarl = {**_SARL_ACME, "forme": "SELARL"}
    v = _valeurs(preremplir(_foyer_dirigeant(selarl), jour=JOUR), "remuneration_dirigeant")
    assert v["activite"] == "liberale"


def test_la_comparaison_des_statuts_reprend_foyer_societe_et_caisse():
    selarl = {**_SARL_ACME, "forme": "SELARL"}
    p = preremplir(
        _foyer_dirigeant(selarl, profession=_c("Médecin généraliste")), jour=JOUR,
    )["comparaison_statuts_dirigeant"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["situation"] == "couple"
    assert v["base_dividendes"] == 6000.0
    assert v["profession"] == "carmf"
    assert "Médecin" in p.valeurs["profession"].detail
    assert "statut" not in v and "activite" not in v
    assert v["statut_actuel"] == "gerant_majoritaire"


def test_une_sel_sans_profession_reconnue_fait_choisir_sa_caisse():
    selarl = {**_SARL_ACME, "forme": "SELARL"}
    p = preremplir(_foyer_dirigeant(selarl), jour=JOUR)["comparaison_statuts_dirigeant"]
    assert "profession" not in p.valeurs
    assert "caisse" in p.non_repris["profession"]


def test_un_artisan_se_lit_a_son_statut():
    p = preremplir(
        _foyer_dirigeant(_SARL_ACME, statut=_c("Artisan")), jour=JOUR,
    )["comparaison_statuts_dirigeant"]
    assert p.valeurs["profession"].valeur == "artisanale"


def test_une_societe_que_le_foyer_ne_dirige_pas_ne_se_propose_pas():
    sas = {"denomination": "ACME", "forme": "SAS",
           "dirigeants": [{"nom": "MUNGER Charlie", "qualite": "Président"}]}
    p = preremplir(_foyer_dirigeant(sas), jour=JOUR)["remuneration_dirigeant"]
    assert "statut" not in p.valeurs and not p.objets


def test_une_societe_a_l_ir_ne_releve_pas_du_calcul_du_dirigeant():
    sarl = {**_SARL_ACME, "regime_fiscal": "IR"}
    p = preremplir(_foyer_dirigeant(sarl), jour=JOUR)["remuneration_dirigeant"]
    assert "statut" not in p.valeurs


def _avis_du_dirigeant(fiche: FicheClient, **revenus) -> FicheClient:
    base = {"revenu_imposable": _c(70000.0), "annee_reference": _c(2025)}
    return FicheClient.model_validate(
        {**fiche.model_dump(), "revenus": {**base, **{k: _c(v) for k, v in revenus.items()}}}
    )


def test_les_autres_revenus_du_foyer_sont_l_avis_sans_la_remuneration_du_dirigeant():
    fiche = _avis_du_dirigeant(_foyer_dirigeant(_SARL_ACME), salaires_personne_1=50000.0)
    p = preremplir(fiche, jour=JOUR)["remuneration_dirigeant"]
    assert p.valeurs["autres_revenus_imposables"].valeur == 25000.0
    assert "déduction de 10 %" in p.valeurs["autres_revenus_imposables"].detail


def test_un_dirigeant_sans_remuneration_a_l_avis_laisse_tout_le_revenu_aux_autres():
    fiche = _avis_du_dirigeant(_foyer_dirigeant(_SARL_ACME), salaires_personne_1=0.0)
    p = preremplir(fiche, jour=JOUR)["remuneration_dirigeant"]
    assert p.valeurs["autres_revenus_imposables"].valeur == 70000.0


def test_les_autres_revenus_se_taisent_quand_l_avis_ne_dit_pas_la_remuneration():
    fiche = _avis_du_dirigeant(_foyer_dirigeant(_SARL_ACME))
    p = preremplir(fiche, jour=JOUR)["remuneration_dirigeant"]
    assert "autres_revenus_imposables" not in p.valeurs
    assert "pas lue sur l'avis" in p.non_repris["autres_revenus_imposables"]


def test_les_dividendes_au_bareme_font_taire_les_autres_revenus():
    fiche = _avis_du_dirigeant(
        _foyer_dirigeant(_SARL_ACME), salaires_personne_1=50000.0, option_bareme_rcm=True
    )
    p = preremplir(fiche, jour=JOUR)["remuneration_dirigeant"]
    assert "autres_revenus_imposables" not in p.valeurs
    assert "barème" in p.non_repris["autres_revenus_imposables"]


def test_sans_dirigeant_au_foyer_les_autres_revenus_ne_se_posent_pas():
    sortie = preremplir(_avis_du_dirigeant(_foyer_marie(), salaires_personne_1=48000.0), jour=JOUR)
    p = sortie["remuneration_dirigeant"]
    assert "autres_revenus_imposables" not in p.valeurs
    assert "autres_revenus_imposables" not in p.non_repris


def test_deux_societes_se_proposent_au_dirigeant_et_le_resultat_ne_se_reprend_pas():
    sas = {
        "denomination": "Manufacture Vercors", "forme": "SAS", "siren": "987654321",
        "dirigeants": [{"nom": "Warren BUFFETT", "qualite": "Président"}],
    }
    fiche = _foyer_dirigeant(
        _SARL_ACME, sas, siren_entreprise="987654321", resultat_net_annuel=80000.0,
    )
    p = preremplir(fiche, jour=JOUR)["remuneration_dirigeant"]
    assert p.objet_libelle == "Société du dirigeant"
    assert [o.valeurs["statut"].valeur for o in p.objets] == ["gerant_majoritaire", "president_sas"]
    assert "après la rémunération" in p.non_repris["resultat_avant_remuneration"]


def test_la_societe_du_foyer_se_propose_a_la_cession():
    p = preremplir(_foyer_dirigeant(_SARL_ACME), jour=JOUR)["cession_titres"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["parts_cedees"] == 600
    assert v["parts_totales"] == 1000
    assert v["prix_acquisition"] == 6000.0
    assert v["nature_titres"] == "parts_sociales"
    assert "hypothèse" in p.valeurs["parts_cedees"].detail
    assert "prix_cession" not in v


def test_la_nature_des_titres_se_lit_sur_la_forme_sociale():
    for forme, attendu in (("SAS", "actions"), ("SCI", "preponderance_immobiliere"),
                           ("Société civile immobilière", "preponderance_immobiliere"),
                           ("EURL", "parts_sociales")):
        societe = {**_SARL_ACME, "forme": forme}
        v = _valeurs(preremplir(_foyer_dirigeant(societe), jour=JOUR), "cession_titres")
        assert v["nature_titres"] == attendu, forme


def test_une_part_achetee_n_a_pas_l_apport_pour_prix():
    sarl = {**_SARL_ACME, "associes": [
        {"nom": "BUFFETT Warren", "parts": 400},
        {"nom": "MUNGER Charlie", "parts": 600, "apport": 6000.0},
    ]}
    v = _valeurs(preremplir(_foyer_dirigeant(sarl), jour=JOUR), "cession_titres")
    assert v["parts_cedees"] == 400
    assert "prix_acquisition" not in v


def test_des_parts_demembrees_ne_se_cedent_pas_comme_des_parts_pleines():
    sarl = {**_SARL_ACME, "associes": [
        {"nom": "BUFFETT Warren", "parts": 400, "droit": "nue_propriete"},
        {"nom": "MUNGER Charlie", "parts": 600},
    ]}
    p = preremplir(_foyer_dirigeant(sarl), jour=JOUR)["cession_titres"]
    assert "parts_cedees" not in p.valeurs
    assert "démembrées" in p.non_repris["parts_cedees"]


def test_le_taux_d_assurance_se_deduit_du_cout_mensuel_et_du_capital():
    fiche = _fiche(passif=[{
        "type": "immobilier", "capital_initial": 200000.0, "taux_nominal": 3.5,
        "cout_assurance_mensuel": 45.0, "date_debut": "2024-09-05", "date_fin": "2044-08-05",
    }])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert p.valeurs["taux_assurance_pct"].valeur == 0.27
    assert "capital emprunté" in p.valeurs["taux_assurance_pct"].detail


def test_sans_capital_le_cout_d_assurance_ne_fait_pas_un_taux():
    fiche = _fiche(passif=[{"type": "immobilier", "taux_nominal": 3.5, "cout_assurance_mensuel": 45.0}])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert "taux_assurance_pct" not in p.valeurs
    assert "capital" in p.non_repris["taux_assurance_pct"]


def test_une_duree_qui_ne_tombe_pas_en_annees_entieres_se_dit():
    fiche = _fiche(passif=[{
        "type": "immobilier", "capital_initial": 200000.0,
        "date_debut": "2024-09-05", "date_fin": "2044-06-05",
    }])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert "duree_ans" not in p.valeurs
    assert "238 mensualités" in p.non_repris["duree_ans"]


def test_le_capital_de_la_rente_se_propose_parmi_les_contrats_du_foyer():
    fiche = _fiche(patrimoine_financier=[
        {"type": "per", "intitule": "PER Horizon", "valeur": 120000.0},
        {"type": "assurance_vie", "valeur": 250000.0, "date_valorisation": "2025-12-31"},
        {"type": "assurance_vie", "valeur": 90000.0, "titulaire": "personne_2"},
        {"type": "livret", "valeur": 20000.0},
    ])
    p = preremplir(fiche, jour=JOUR)["rente_retraite"]
    assert p.objet_libelle == "Capital de la rente"
    assert [o.valeurs["capital"].valeur for o in p.objets] == [120000.0, 250000.0]
    per, av = p.objets
    assert "origine_capital" not in per.valeurs
    assert av.valeurs["origine_capital"].valeur == "capital_prive"
    assert "31/12/2025" in av.valeurs["capital"].detail


def test_un_horizon_en_annees_pose_la_duree_d_epargne_une_tranche_non():
    fiche = _fiche(recueil_declaratif={"horizon_placement": "12 ans"})
    assert _valeurs(preremplir(fiche, jour=JOUR), "epargne")["duree_ans"] == 12
    fiche = _fiche(recueil_declaratif={"horizon_placement": "De 3 à 8 ans"})
    p = preremplir(fiche, jour=JOUR)["epargne"]
    assert "duree_ans" not in p.valeurs
    assert "tranche" in p.non_repris["duree_ans"]


def _ifi_et_avis(annee: int, **avis) -> FicheClient:
    return _fiche(
        patrimoine_immobilier=[{"nature": "residence_principale", "valeur_estimee": 2_000_000.0}],
        revenus={"annee_reference": _c(annee), **avis},
    )


def test_le_plafonnement_de_l_ifi_reprend_l_avis_de_l_annee_precedente():
    fiche = _ifi_et_avis(
        2025,
        revenu_fiscal_reference=_c(150000.0),
        impot_net=_c(32000.0),
        prelevements_sociaux=_c(4300.0),
    )
    p = preremplir(fiche, jour=JOUR)["ifi"]
    assert p.valeurs["revenus_annee_precedente"].valeur == 150000.0
    assert p.valeurs["impots_annee_precedente"].valeur == 36300.0
    assert "revenus exonérés" in p.valeurs["revenus_annee_precedente"].detail


def test_un_avis_d_une_autre_annee_ne_plafonne_pas_l_ifi():
    fiche = _ifi_et_avis(2024, revenu_fiscal_reference=_c(150000.0), impot_net=_c(32000.0))
    p = preremplir(fiche, jour=JOUR)["ifi"]
    assert "revenus_annee_precedente" not in p.valeurs
    assert "2025" in p.non_repris["revenus_annee_precedente"]


def test_la_declaration_d_ifi_fixe_l_annee_du_plafonnement():
    fiche = FicheClient.model_validate({
        **_ifi_et_avis(2024, revenu_fiscal_reference=_c(150000.0), impot_net=_c(32000.0)).model_dump(),
        "ifi_declare": {"annee": 2025, "patrimoine_net_taxable": 1_500_000.0},
    })
    v = _valeurs(preremplir(fiche, jour=JOUR), "ifi")
    assert v["revenus_annee_precedente"] == 150000.0


def test_sans_l_impot_les_revenus_ne_plafonnent_pas_seuls():
    fiche = _ifi_et_avis(2025, revenu_fiscal_reference=_c(150000.0))
    p = preremplir(fiche, jour=JOUR)["ifi"]
    assert "revenus_annee_precedente" not in p.valeurs
    assert "impot" not in p.valeurs


def test_les_loyers_des_biens_loues_nourrissent_le_foncier():
    fiche = _fiche(patrimoine_immobilier=[
        {"nature": "locatif", "revenus_locatifs_annuels": 9600.0},
        {"nature": "scpi", "revenus_locatifs_annuels": 2400.0},
        {"nature": "residence_secondaire", "revenus_locatifs_annuels": 7000.0},
    ])
    loyers = preremplir(fiche, jour=JOUR)["revenus_fonciers"].valeurs["loyers_annuels"]
    assert loyers.valeur == 12000.0
    assert "LMNP" in loyers.detail


def test_les_biens_se_proposent_au_demembrement():
    fiche = _fiche(
        personne_1={"date_naissance": _c("1958-03-01")},
        patrimoine_immobilier=[
            {"nature": "residence_principale", "valeur_estimee": 600000.0},
            {"nature": "locatif", "valeur_estimee": 250000.0},
        ],
    )
    p = preremplir(fiche, jour=JOUR)["demembrement"]
    assert p.valeurs["age_usufruitier"].valeur == 68
    assert [o.valeurs["valeur_pleine_propriete"].valeur for o in p.objets] == [600000.0, 250000.0]


@pytest.mark.parametrize(
    "creation, code",
    [("2016-03-01", "quatrieme_annee_et_plus"), ("2023-06-15", "troisieme_annee"), ("2025-01-02", "deux_premieres_annees")],
)
def test_l_anciennete_du_gerant_vient_de_la_creation_de_la_societe(creation, code):
    fiche = _foyer_dirigeant({**_SARL_ACME, "date_creation": creation})
    sortie = preremplir(fiche, jour=JOUR)["remuneration_dirigeant"]
    champ = sortie.valeurs["anciennete_activite"]
    assert champ.valeur == code
    assert creation[:4] in champ.detail


def _fiche_qui_nourrit_tout() -> FicheClient:
    fiche = _foyer_dirigeant(
        _SARL_ACME,
        {"denomination": "Manufacture Vercors", "forme": "SAS",
         "dirigeants": [{"nom": "Warren BUFFETT", "qualite": "Président"}]},
        statut=_c("Chef d'entreprise"), forme_entreprise="SAS",
        date_retraite_envisagee=_c("2036-01-01"), pension_estimee_annuelle=30000.0,
        salaire_net_mensuel=5200.0, net_imposable_mensuel=5600.0, taux_prelevement_source=7.5,
    )
    return FicheClient.model_validate({
        **fiche.model_dump(),
        "personne_1": {**fiche.model_dump()["personne_1"], "date_naissance": _c("1971-02-01")},
        "situation_professionnelle_2": {"statut": _c("Retraité(e)")},
        "revenus": {
            "annee_reference": _c(2025), "revenu_imposable": _c(98000.0), "nombre_parts": _c(2.0),
            "revenu_fiscal_reference": _c(104000.0), "impot_net": _c(16000.0),
            "pensions_retraites": _c(21000.0), "revenus_capitaux_mobiliers": _c(3000.0),
        },
        "recueil_declaratif": {"horizon_placement": "10 ans"},
        "patrimoine_immobilier": [
            {"nature": "residence_principale", "valeur_estimee": 1_200_000.0},
            {"nature": "locatif", "valeur_estimee": 450000.0, "revenus_locatifs_annuels": 15600.0},
        ],
        "patrimoine_financier": [
            {"type": "per", "valeur": 80000.0}, {"type": "assurance_vie", "valeur": 300000.0},
        ],
        "passif": [{"type": "immobilier", "capital_initial": 300000.0, "cout_assurance_mensuel": 60.0,
                    "taux_nominal": 3.2, "date_debut": "2023-02-05", "date_fin": "2043-01-05"}],
        "couvertures": [{"type": "mutuelle_sante", "souscription": "individuelle",
                         "cotisation_annuelle": 1800.0}],
    })


def test_une_fiche_qui_nourrit_tout_ne_pose_que_des_champs_du_catalogue():
    fiche = _fiche_qui_nourrit_tout()
    sorties = preremplir(fiche, jour=JOUR)
    for cle, p in sorties.items():
        champs = {ch.cle: ch for ch in info_calculateur(cle).champs}
        valeurs_objets = {k: v for o in p.objets for k, v in o.valeurs.items()}
        for nom, v in {**p.valeurs, **valeurs_objets, **{k: None for k in p.non_repris}}.items():
            assert nom in champs, (cle, nom)
            if v is None:
                continue
            genre = champs[nom].genre
            if genre == "booleen":
                assert isinstance(v.valeur, bool), (cle, nom)
            elif genre == "choix":
                assert v.valeur in champs[nom].choix, (cle, nom, v.valeur)
            elif genre == "entier":
                assert isinstance(v.valeur, int) and not isinstance(v.valeur, bool), (cle, nom)
            else:
                assert isinstance(v.valeur, (int, float)) and not isinstance(v.valeur, bool)
    for cle in ("budget", "projection_patrimoine", "per_deduction", "remuneration_dirigeant",
                "cession_titres", "tableau_amortissement", "rente_retraite", "epargne", "ifi",
                "revenus_fonciers", "demembrement", "capacite_acquisition"):
        assert sorties[cle].valeurs or sorties[cle].objets, cle


def test_aucun_texte_ne_porte_de_tiret_long_ni_de_point_median():
    fiche = _fiche_qui_nourrit_tout()
    d = en_dict(preremplir(fiche, jour=JOUR))
    textes = repr(d)
    for interdit in (chr(0x2014), chr(0x2013), chr(0x00B7)):
        assert interdit not in textes


def test_le_salaire_du_bulletin_se_compte_avant_impot():
    fiche = _fiche(
        situation_familiale={"situation_matrimoniale": _c("Célibataire")},
        situation_professionnelle_1={
            "statut": _c("Salarié(e)"), "salaire_net_mensuel": 3000.0,
            "net_imposable_mensuel": 3300.0, "taux_prelevement_source": 9.1,
        },
        revenus={"impot_net": _c(3600.0), "annee_reference": _c(2025)},
    )
    sortie = preremplir(fiche, jour=JOUR)
    salaires = sortie["budget"].valeurs["salaires"]
    assert salaires.valeur == 3300.3
    assert "prélevé à la source" in salaires.detail
    assert sortie["budget"].valeurs["impot_revenu"].valeur == 300.0
    assert sortie["credit"].valeurs["revenus_mensuels"].valeur == 3300.3
    assert sortie["projection_patrimoine"].valeurs["revenus_annuels"].valeur == 39603.6


def test_un_bulletin_sans_taux_ne_fait_pas_sortir_l_impot_deux_fois():
    fiche = _salarie_et_conjoint(
        situation_professionnelle_1={"net_imposable_mensuel": None, "taux_prelevement_source": None},
        situation_professionnelle_2={"statut": _c("Salarié(e)")},
        revenus={"salaires_personne_2": _c(36000.0), "impot_net": _c(6000.0)},
    )
    sortie = preremplir(fiche, jour=JOUR)
    budget = sortie["budget"]
    assert "impot_revenu" not in budget.valeurs
    assert "prélevé à la source" in budget.non_repris["impot_revenu"]
    assert "revenus_mensuels" not in sortie["credit"].valeurs
    assert "avant impôt" in sortie["credit"].non_repris["revenus_mensuels"]
    assert "revenus_annuels" not in sortie["projection_patrimoine"].valeurs


def test_le_bic_d_un_foyer_sans_independant_est_un_meuble_deja_dans_les_loyers():
    fiche = _fiche(
        situation_familiale={"situation_matrimoniale": _c("Célibataire")},
        situation_professionnelle_1={
            "statut": _c("Salarié(e)"), "salaire_net_mensuel": 3000.0,
            "net_imposable_mensuel": 3200.0, **_SANS_PRELEVEMENT,
        },
        revenus={"bic_bnc_ba": _c(12000.0), "annee_reference": _c(2025)},
        patrimoine_immobilier=[{"nature": "locatif", "revenus_locatifs_annuels": 12000.0}],
    )
    sortie = preremplir(fiche, jour=JOUR)
    budget = sortie["budget"]
    assert budget.valeurs["revenus_fonciers"].valeur == 1000.0
    assert "revenus_professionnels" not in budget.valeurs
    assert "meublé" in budget.non_repris["revenus_professionnels"]
    assert sortie["projection_patrimoine"].valeurs["revenus_annuels"].valeur == 48000.0
    assert sortie["credit"].valeurs["revenus_mensuels"].valeur == 3000.0


def test_le_bic_d_un_conjoint_dont_le_statut_n_est_pas_connu_n_est_pas_un_meuble_suppose():
    fiche = _fiche(
        personne_2={"prenoms": _c("Pierre")},
        situation_familiale={"situation_matrimoniale": _c("Marié(e)")},
        situation_professionnelle_1={
            "statut": _c("Salarié(e)"), "salaire_net_mensuel": 3000.0,
            "net_imposable_mensuel": 3200.0, **_SANS_PRELEVEMENT,
        },
        revenus={
            "salaires_personne_2": _c(36000.0),
            "bic_bnc_ba": _c(24000.0),
            "annee_reference": _c(2025),
        },
    )
    sortie = preremplir(fiche, jour=JOUR)
    budget = sortie["budget"]
    assert budget.valeurs["revenus_professionnels"].valeur == 2000.0
    assert "BIC" in budget.valeurs["revenus_professionnels"].detail
    assert sortie["projection_patrimoine"].valeurs["revenus_annuels"].valeur == 36000.0 + 36000.0 + 24000.0


def test_le_president_de_sas_que_la_liasse_dit_non_salarie_cotise_en_salarie():
    fiche = _fiche(
        personne_1={"prenoms": _c("Warren"), "nom_usage": _c("BUFFETT")},
        situation_familiale={"situation_matrimoniale": _c("Célibataire")},
        situation_professionnelle_1={
            "statut": _c("Travailleur non salarié (TNS)", statut="extrait"),
            "forme_entreprise": "SAS", "denomination_entreprise": "ACME",
        },
        societes=[{"denomination": "ACME", "forme": "SAS",
                   "dirigeants": [{"nom": "BUFFETT Warren", "qualite": "Président"}]}],
    )
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["per_deduction"].valeurs["statut"].valeur == "salarie"
    assert sortie["remuneration_dirigeant"].valeurs["statut"].valeur == "president_sas"
    sans_kbis = _fiche(situation_professionnelle_1={
        "statut": _c("Travailleur non salarié (TNS)"), "forme_entreprise": "SASU",
    })
    assert _valeurs(preremplir(sans_kbis, jour=JOUR), "per_deduction")["statut"] == "salarie"
    selas = _fiche(situation_professionnelle_1={
        "statut": _c("Profession libérale"), "forme_entreprise": "SELAS",
    })
    assert _valeurs(preremplir(selas, jour=JOUR), "per_deduction")["statut"] == "tns"


def test_un_gerant_minoritaire_aux_statuts_contredit_le_statut_lu():
    sarl = {**_SARL_ACME, "associes": [
        {"nom": "BUFFETT Warren", "parts": 300}, {"nom": "MUNGER Charlie", "parts": 700},
    ]}
    fiche = _foyer_dirigeant(
        sarl, statut=_c("Travailleur non salarié (TNS)"), siren_entreprise="123456789",
    )
    p = preremplir(fiche, jour=JOUR)["per_deduction"]
    assert "statut" not in p.valeurs
    assert "minoritaire" in p.non_repris["statut"]


def _concubins(**extra) -> FicheClient:
    base = {
        "personne_1": {"prenoms": _c("Warren"), "nom_usage": _c("BUFFETT")},
        "personne_2": {"prenoms": _c("Charlie"), "nom_usage": _c("MUNGER")},
        "situation_familiale": {"situation_matrimoniale": _c("Union libre")},
        "situation_professionnelle_1": {
            "statut": _c("Salarié(e)"), "salaire_net_mensuel": 3000.0,
            "net_imposable_mensuel": 3200.0, **_SANS_PRELEVEMENT,
        },
        "situation_professionnelle_2": {
            "statut": _c("Salarié(e)"), "salaire_net_mensuel": 2500.0,
            "net_imposable_mensuel": 2700.0, **_SANS_PRELEVEMENT,
        },
        "revenus": {
            "revenu_imposable": _c(40000.0), "nombre_parts": _c(1.0),
            "annee_reference": _c(2025), "impot_net": _c(3000.0),
        },
    }
    base.update(extra)
    return _fiche(**base)


def test_un_concubin_ne_se_propose_pas_au_per_du_foyer_de_l_autre():
    p = preremplir(_concubins(), jour=JOUR)["per_deduction"]
    assert not p.objets
    assert p.valeurs["statut"].valeur == "salarie"


def test_les_parts_d_un_concubin_ne_font_ni_la_majorite_ni_la_cession():
    sarl = {
        "denomination": "ACME", "forme": "SARL", "capital_social": 10000.0,
        "dirigeants": [{"nom": "Warren BUFFETT", "qualite": "Gérant"}],
        "associes": [
            {"nom": "BUFFETT Warren", "parts": 400, "apport": 4000.0},
            {"nom": "MUNGER Charlie", "parts": 200, "apport": 2000.0},
            {"nom": "GRAHAM Benjamin", "parts": 400},
        ],
    }
    sortie = preremplir(_concubins(societes=[sarl]), jour=JOUR)
    assert "minoritaire" in sortie["remuneration_dirigeant"].non_repris["statut"]
    cession = _valeurs(sortie, "cession_titres")
    assert cession["parts_cedees"] == 400
    assert cession["prix_acquisition"] == 4000.0


def test_les_concubins_ont_chacun_leur_impot_et_leurs_loyers():
    loues = [
        {"nature": "locatif", "revenus_locatifs_annuels": 10000.0, "proprietaire": "BUFFETT Warren"},
        {"nature": "locatif", "revenus_locatifs_annuels": 9000.0, "proprietaire": "MUNGER Charlie"},
    ]
    sortie = preremplir(_concubins(patrimoine_immobilier=loues), jour=JOUR)
    assert sortie["revenus_fonciers"].valeurs["loyers_annuels"].valeur == 10000.0
    budget = sortie["budget"]
    assert budget.valeurs["salaires"].valeur == 5500.0
    assert "impot_revenu" not in budget.valeurs
    assert "propre avis" in budget.non_repris["impot_revenu"]
    douteux = [*loues, {"nature": "locatif", "revenus_locatifs_annuels": 6000.0}]
    p = preremplir(_concubins(patrimoine_immobilier=douteux), jour=JOUR)["revenus_fonciers"]
    assert "loyers_annuels" not in p.valeurs
    assert "à qui" in p.non_repris["loyers_annuels"]


def test_le_benefice_d_un_concubin_n_est_pas_sur_l_avis_de_l_autre():
    fiche = _concubins(
        situation_professionnelle_1={"statut": _c("Profession libérale")},
        situation_professionnelle_2={
            "statut": _c("Travailleur non salarié (TNS)"), "revenu_tns_annuel": 60000.0,
            "regime_fiscal": "bic", "exercice_reference": 2025,
        },
        revenus={"bic_bnc_ba": _c(80000.0), "annee_reference": _c(2025)},
    )
    v = _valeurs(preremplir(fiche, jour=JOUR), "budget")
    assert v["revenus_professionnels"] == round(140000.0 / 12, 2)


def test_un_concubin_retraite_n_a_pas_sa_pension_sur_l_avis_de_l_autre():
    fiche = _concubins(
        situation_professionnelle_2={"statut": _c("Retraité(e)")},
        revenus={"pensions_retraites": _c(18000.0), "annee_reference": _c(2025)},
    )
    sortie = preremplir(fiche, jour=JOUR)
    assert "pensions_retraite" not in sortie["budget"].valeurs
    assert "Pacs" in sortie["credit"].non_repris["revenus_mensuels"]


def test_la_rente_d_un_pea_n_est_pas_une_rente_a_titre_onereux():
    fiche = _fiche(patrimoine_financier=[{"type": "pea", "valeur": 150000.0}])
    p = preremplir(fiche, jour=JOUR)["rente_retraite"]
    assert p.valeurs["capital"].valeur == 150000.0
    assert "origine_capital" not in p.valeurs
    assert "157, 5° ter" in p.non_repris["origine_capital"]


def test_le_chef_d_entreprise_au_benefice_de_l_avis_n_est_pas_un_trou():
    fiche = _fiche(
        situation_familiale={"situation_matrimoniale": _c("Célibataire")},
        situation_professionnelle_1={"statut": _c("Chef d'entreprise")},
        revenus={"bic_bnc_ba": _c(50000.0), "annee_reference": _c(2025)},
    )
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["budget"].valeurs["revenus_professionnels"].valeur == round(50000.0 / 12, 2)
    assert sortie["credit"].valeurs["revenus_mensuels"].valeur == round(50000.0 / 12, 2)


def test_les_libelles_disent_ce_que_la_valeur_porte():
    per = {c.cle: c.libelle for c in info_calculateur("per_deduction").champs}
    assert per["revenus_professionnels"] == "Salaires déclarés de l'année précédente, ou bénéfice"
    budget = {c.cle: c.libelle for c in info_calculateur("budget").champs}
    assert "Loyers encaissés" in budget["revenus_fonciers"]
    assert "nets" not in budget["revenus_fonciers"]


def test_des_parts_de_societe_civile_ne_portent_les_loyers_ni_du_budget_ni_du_foncier():
    fiche = _fiche(patrimoine_immobilier=[
        {"nature": "parts_sci", "revenus_locatifs_annuels": 24000.0},
        {"nature": "locatif", "revenus_locatifs_annuels": 6000.0},
    ])
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["budget"].valeurs["revenus_fonciers"].valeur == 500.0
    assert sortie["revenus_fonciers"].valeurs["loyers_annuels"].valeur == 6000.0


def test_une_annee_de_retraite_seule_alimente_l_annee_et_l_age_au_depart():
    fiche = _fiche(
        personne_1={"date_naissance": _c("1970-05-01")},
        situation_professionnelle_1={"date_retraite_envisagee": _c("2040")},
    )
    sortie = preremplir(fiche, jour=JOUR)
    annee = sortie["projection_patrimoine"].valeurs["annee_retraite"]
    assert (annee.valeur, annee.detail) == (2040, "retraite envisagée en 2040")
    age = sortie["rente_retraite"].valeurs["age_depart"]
    assert age.valeur == 70
    assert age.detail == "âge atteint dans l'année de la retraite envisagée (2040)"
    fiche.situation_professionnelle_1.date_retraite_envisagee.valeur = str(JOUR.year)
    sortie = preremplir(fiche, jour=JOUR)
    assert "annee_retraite" not in sortie.get("projection_patrimoine", _Vide()).valeurs
    assert "age_depart" not in sortie.get("rente_retraite", _Vide()).valeurs


def test_un_palier_dans_le_champ_date_ne_donne_ni_annee_ni_age():
    fiche = _fiche(
        personne_1={"date_naissance": _c("1970-05-01")},
        situation_professionnelle_1={"date_retraite_envisagee": _c("Dans moins de 5 ans")},
    )
    sortie = preremplir(fiche, jour=JOUR)
    assert "annee_retraite" not in sortie.get("projection_patrimoine", _Vide()).valeurs
    assert "age_depart" not in sortie.get("rente_retraite", _Vide()).valeurs


def test_une_date_de_retraite_complete_garde_l_age_en_annees_revolues():
    fiche = _fiche(
        personne_1={"date_naissance": _c("1970-05-01")},
        situation_professionnelle_1={"date_retraite_envisagee": _c("2034-06")},
    )
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["projection_patrimoine"].valeurs["annee_retraite"].valeur == 2034
    assert sortie["rente_retraite"].valeurs["age_depart"].valeur == 64


def test_l_age_du_taux_plein_du_releve_de_carriere_prime_la_retraite_envisagee():
    fiche = _fiche(
        personne_1={"date_naissance": _c("1970-05-01")},
        situation_professionnelle_1={
            "date_retraite_envisagee": _c("2040"),
            "age_depart_taux_plein": "64 ans et 3 mois",
        },
    )
    age = preremplir(fiche, jour=JOUR)["rente_retraite"].valeurs["age_depart"]
    assert age.valeur == 64
    assert age.detail == "âge du taux plein au relevé de carrière (64 ans et 3 mois)"
    seul = _fiche(situation_professionnelle_1={"age_depart_taux_plein": "67 ans"})
    assert preremplir(seul, jour=JOUR)["rente_retraite"].valeurs["age_depart"].valeur == 67
    flou = _fiche(situation_professionnelle_1={"age_depart_taux_plein": "taux plein atteint"})
    assert "rente_retraite" not in preremplir(flou, jour=JOUR)


def _declaree(minimum, maximum, **extra):
    return {
        "recueil_declaratif": {
            "valeurs_declarees": {
                "revenus_annuels": {
                    "minimum": minimum, "maximum": maximum,
                    "libelle": "Entre 50 000 € et 75 000 €", "code": "50000_75000",
                    **extra,
                }
            }
        }
    }


def test_la_fourchette_declaree_se_lit_sous_le_champ_sans_poser_de_montant():
    fiche = _fiche(**_declaree(50000.0, 75000.0))
    sortie = preremplir(fiche, jour=JOUR)
    motif = "revenus déclarés entre 50 000 € et 75 000 €, montant exact à saisir"
    for cle in ("impot_revenu", "per_deduction", "flat_tax_vs_bareme", "cession_titres"):
        assert "revenu_imposable" not in sortie[cle].valeurs
        assert _plat(sortie[cle].non_repris["revenu_imposable"]) == motif
    assert _plat(sortie["projection_patrimoine"].non_repris["revenus_annuels"]) == motif
    assert _plat(sortie["credit"].non_repris["revenus_mensuels"]) == (
        "revenus annuels déclarés entre 50 000 € et 75 000 € : le revenu mensuel exact se saisit"
    )
    d = en_dict(sortie)["impot_revenu"]
    assert d["valeurs"] == {} and _plat(d["non_repris"]["revenu_imposable"]) == motif


def test_une_fourchette_ouverte_se_dit_par_sa_borne():
    haut = preremplir(_fiche(**_declaree(300000.0, None)), jour=JOUR)
    assert _plat(haut["impot_revenu"].non_repris["revenu_imposable"]) == (
        "revenus déclarés au-delà de 300 000 €, montant exact à saisir"
    )
    bas = preremplir(_fiche(**_declaree(None, 25000.0)), jour=JOUR)
    assert _plat(bas["impot_revenu"].non_repris["revenu_imposable"]) == (
        "revenus déclarés moins de 25 000 €, montant exact à saisir"
    )


def test_le_revenu_de_l_avis_prime_la_fourchette_et_l_ecart_se_dit():
    fiche = _foyer_marie()
    fiche.recueil_declaratif = FicheClient.model_validate(_declaree(25000.0, 50000.0)).recueil_declaratif
    revenu = preremplir(fiche, jour=JOUR)["impot_revenu"].valeurs["revenu_imposable"]
    assert revenu.valeur == 61200.0
    assert revenu.detail == "avis d'imposition"
    assert _plat(revenu.alerte) == (
        "revenu de l'avis hors de la fourchette déclarée au questionnaire "
        "(entre 25 000 € et 50 000 €)"
    )
    d = en_dict(preremplir(fiche, jour=JOUR))["impot_revenu"]["valeurs"]["revenu_imposable"]
    assert d["alerte"] == revenu.alerte
    fiche.recueil_declaratif = FicheClient.model_validate(_declaree(50000.0, 75000.0)).recueil_declaratif
    d = en_dict(preremplir(fiche, jour=JOUR))["impot_revenu"]["valeurs"]["revenu_imposable"]
    assert d == {"valeur": 61200.0, "detail": "avis d'imposition"}


def test_la_borne_haute_se_compte_selon_le_palier():
    fiche = _foyer_marie()
    fiche.revenus.revenu_imposable.valeur = 50000.0
    fiche.recueil_declaratif = FicheClient.model_validate(
        _declaree(25000.0, 50000.0, maximum_inclus=False)
    ).recueil_declaratif
    assert preremplir(fiche, jour=JOUR)["impot_revenu"].valeurs["revenu_imposable"].alerte
    fiche.recueil_declaratif = FicheClient.model_validate(
        _declaree(25000.0, 50000.0, maximum_inclus=True)
    ).recueil_declaratif
    assert preremplir(fiche, jour=JOUR)["impot_revenu"].valeurs["revenu_imposable"].alerte is None


def test_une_tmi_que_le_bareme_contredit_ne_se_pose_pas():
    fiche = _foyer_marie()
    fiche.situation_familiale.personnes_a_charge.valeur = 0
    fiche.revenus.revenu_imposable.valeur = 117_412.0
    fiche.revenus.nombre_parts.valeur = 2.0
    fiche.revenus.annee_reference.valeur = 2024
    fiche.revenus.tmi.valeur = 41.0
    fiche.revenus.tmi.statut = "extrait"
    tmi = preremplir(fiche, jour=JOUR)["revenus_fonciers"].valeurs["tmi_pct"]
    assert tmi.valeur == "30"
    assert "41" in (tmi.alerte or "")


def test_une_tmi_validee_a_la_main_est_gardee():
    fiche = _foyer_marie()
    fiche.revenus.tmi.valeur = 30.0
    fiche.revenus.tmi.statut = "corrige"
    assert _valeurs(preremplir(fiche, jour=JOUR), "revenus_fonciers")["tmi_pct"] == "30"


def test_la_rente_viagere_reprend_le_foyer_et_propose_les_contrats_hors_per():
    fiche = _foyer_marie()
    fiche = fiche.model_copy(update={"patrimoine_financier": _fiche(patrimoine_financier=[
        {"type": "per", "intitule": "PER Horizon", "valeur": 120000.0},
        {"type": "assurance_vie", "valeur": 250000.0, "date_valorisation": "2025-12-31"},
    ]).patrimoine_financier})
    p = preremplir(fiche, jour=JOUR)["rente_viagere"]
    valeurs = {k: v.valeur for k, v in p.valeurs.items()}
    assert valeurs["revenu_imposable"] == 61200.0
    assert valeurs["situation"] == "couple"
    assert valeurs["annee_revenus"] == 2023
    assert "age_entree_jouissance" not in valeurs
    assert "47 ans aujourd'hui" in p.non_repris["age_entree_jouissance"]
    assert valeurs["capital"] == 250000.0
    assert "31/12/2025" in p.valeurs["capital"].detail
    assert "origine_capital" not in valeurs


def test_le_contrat_projete_le_per_qui_sort_et_le_plafond_de_l_avis():
    fiche = _fiche(
        personne_1={"date_naissance": _c("1962-03-01")},
        situation_familiale={"situation_matrimoniale": _c("Célibataire")},
        revenus={"plafond_epargne_retraite": _c(8_200.0)},
        patrimoine_financier=[
            {"type": "assurance_vie", "valeur": 120_000, "total_versements": 100_000,
             "date_ouverture": "2018-05-02", "montant_unites_compte": 30_000,
             "frais_gestion_annuels_pct": 0.8, "titulaire": "personne_1"},
            {"type": "per", "valeur": 45_000, "total_versements": 38_000,
             "titulaire": "personne_1"},
        ],
    )
    sortie = preremplir(fiche, jour=JOUR)
    av = sortie["assurance_vie"].valeurs
    assert av["valeur_initiale"].valeur == 120_000
    assert av["primes_initiales"].valeur == 100_000
    assert av["anciennete_initiale_ans"].valeur == 8
    assert av["primes_avant_2017"].valeur == 0.0
    assert av["part_unites_compte_pct"].valeur == 25.0
    assert av["frais_gestion_unites_compte_pct"].valeur == 0.8
    per = sortie["per_sortie"].valeurs
    assert per["valeur_per"].valeur == 45_000
    assert per["versements_deduits"].valeur == 38_000
    assert per["versements_deduits"].note
    ded = sortie["per_deduction"]
    plafond = ded.valeurs.get("plafond_avis") or next(
        o.valeurs["plafond_avis"] for o in ded.objets if "plafond_avis" in o.valeurs
    )
    assert plafond.valeur == 8_200.0
    for cle in ("assurance_vie", "per_sortie", "per_deduction"):
        champs = {ch.cle for ch in info_calculateur(cle).champs}
        assert set(sortie[cle].valeurs) <= champs, cle
def test_le_diagnostic_retraite_reprend_la_naissance_le_releve_et_les_revenus():
    fiche = _foyer_marie()
    sp = fiche.situation_professionnelle_1
    sp.trimestres_acquis = 96
    sp.points_agirc_arrco = 5_432.1
    sp.date_releve_retraite = "2026-04-15"
    sp.pension_estimee_annuelle = 21_000.0
    sp.salaire_brut_mensuel = 5_000.0
    sp.date_retraite_envisagee.valeur = "2043-10-01"
    sp.date_retraite_envisagee.statut = "valide"
    fiche.revenus.revenu_fiscal_reference.valeur = 58_000.0
    fiche.revenus.revenu_fiscal_reference.statut = "valide"
    p = preremplir(fiche, jour=JOUR)["diagnostic_retraite"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert (v["annee_naissance"], v["mois_naissance"]) == (1979, 9)
    assert v["statut"] == "salarie"
    assert v["trimestres_acquis"] == 96 and v["annee_trimestres"] == 2025
    assert v["points_agirc_arrco"] == 5_432.1
    assert v["pension_estimee_releve"] == 21_000.0
    assert v["revenu_brut_annuel"] == 60_000.0
    assert v["revenu_net_annuel"] == 45_600.0
    assert v["revenu_fiscal_reference"] == 58_000.0
    assert "à la retraite" in p.valeurs["revenu_fiscal_reference"].note
    assert v["nombre_parts"] == 3.0
    assert v["age_depart_envisage"] == 64 and "mois_depart_envisage" not in v


def test_le_diagnostic_retraite_tait_le_statut_qu_il_ne_sait_pas_traduire():
    fiche = _foyer_marie()
    fiche.situation_professionnelle_1.statut.valeur = "Fonctionnaire"
    fiche.situation_professionnelle_1.traitement_indiciaire_annuel = 36_000.0
    fiche.situation_professionnelle_1.date_debut_activite = "2004-09-01"
    p = preremplir(fiche, jour=JOUR)["diagnostic_retraite"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["statut"] == "fonctionnaire"
    assert (v["traitement_indiciaire_annuel"], v["annee_debut_activite"], v["mois_debut_activite"]) == (36_000.0, 2004, 9)
    fiche.situation_professionnelle_1.statut.valeur = "Profession libérale"
    p = preremplir(fiche, jour=JOUR)["diagnostic_retraite"]
    assert "CNAVPL" in p.non_repris["statut"]


def test_le_departement_du_domicile_se_propose_aux_calculs_d_achat():
    p = preremplir(_domicilie("97200"), jour=JOUR)
    for cle in ("frais_notaire", "capacite_acquisition", "investissement_locatif", "pret_relais"):
        v = p[cle].valeurs["departement"]
        assert v.valeur == 972 and "changer" in v.note


def test_un_proprietaire_de_sa_residence_principale_n_est_pas_primo_accedant():
    fiche = _fiche(
        **{**_foyer_marie().model_dump(), "patrimoine_immobilier": [
            {"nature": "residence_principale", "valeur_estimee": 300000.0}
        ]}
    )
    p = preremplir(fiche, jour=JOUR)
    assert p["frais_notaire"].valeurs["premiere_propriete"].valeur is False
    assert p["capacite_acquisition"].valeurs["premiere_propriete"].valeur is False


def test_le_foyer_et_son_avis_nourrissent_le_ptz_et_le_locatif():
    fiche = _fiche(**{**_foyer_marie().model_dump(), "revenus": {
        "revenu_fiscal_reference": _c(52_000.0), "annee_reference": _c(2024),
        "revenu_imposable": _c(70_000.0), "nombre_parts": _c(3.0),
    }})
    p = preremplir(fiche, jour=JOUR)
    capacite = p["capacite_acquisition"].valeurs
    assert capacite["personnes"].valeur == 4
    assert capacite["revenu_fiscal_reference"].valeur == 52_000.0
    locatif = p["investissement_locatif"].valeurs
    assert locatif["situation"].valeur == "couple"
    assert locatif["revenu_imposable"].valeur == 70_000.0


def test_le_comparateur_lit_le_livret_a_plein_et_les_versements_du_pea():
    fiche = _fiche(patrimoine_financier=[
        {"type": "livret", "intitule": "Livret A", "valeur": 23_100.0},
        {"type": "livret", "intitule": "LDDS", "valeur": 12_000.0},
        {"type": "livret", "intitule": "Livret A", "valeur": 5_000.0, "titulaire": "personne_2"},
        {"type": "pea", "intitule": "PEA", "valeur": 90_000.0, "total_versements": 60_000.0},
        {"type": "pea", "intitule": "PEA-PME", "valeur": 9_000.0, "total_versements": 8_000.0},
    ])
    v = _valeurs(preremplir(fiche, jour=JOUR), "comparaison_enveloppes")
    assert v["solde_livret_a"] == 23_100.0
    assert v["verse_pea"] == 60_000.0


def test_un_pea_sans_versements_lus_se_tait():
    fiche = _fiche(patrimoine_financier=[{"type": "pea", "intitule": "PEA", "valeur": 90_000.0}])
    p = preremplir(fiche, jour=JOUR)["comparaison_enveloppes"]
    assert "verse_pea" not in p.valeurs
    assert "versements" in p.non_repris["verse_pea"]


def test_le_diagnostic_retraite_dit_pourquoi_le_brut_reste_vide():
    p = preremplir(_foyer_marie(), jour=JOUR)["diagnostic_retraite"]
    assert "revenu_net_annuel" in p.valeurs
    assert "revenu_brut_annuel" not in p.valeurs
    assert "bulletin" in p.non_repris["revenu_brut_annuel"]


def _salarie_avis_2025(**revenus) -> FicheClient:
    return _fiche(
        personne_1={"date_naissance": _c("1990-03-12")},
        situation_familiale={"situation_matrimoniale": _c("Célibataire")},
        situation_professionnelle_1={"statut": _c("Salarié(e)")},
        revenus={
            "annee_reference": _c(2025), "salaires_personne_1": _c(87_000.0),
            "revenu_imposable": _c(78_300.0), "nombre_parts": _c(1.0), **revenus,
        },
    )


def test_le_comparateur_recoit_le_souscripteur_et_les_salaires_qui_fixent_son_plafond():
    sortie = preremplir(_salarie_avis_2025(), jour=date(2026, 10, 9))
    env = sortie["comparaison_enveloppes"]
    assert env.valeurs["statut"].valeur == "salarie"
    assert env.valeurs["revenus_professionnels"].valeur == 87_000.0
    assert "2026" in env.valeurs["revenus_professionnels"].note
    champs = {ch.cle for ch in info_calculateur("comparaison_enveloppes").champs}
    assert set(env.valeurs) <= champs
    vieux = preremplir(_salarie_avis_2025(), jour=date(2027, 10, 9))["comparaison_enveloppes"]
    assert vieux.valeurs["revenus_professionnels"].valeur == 87_000.0
    assert "2026" in vieux.valeurs["revenus_professionnels"].note
    assert "revenus_professionnels" not in vieux.non_repris


def test_le_calculateur_per_prend_les_salaires_de_la_fiche_jamais_dits_manquants():
    per = preremplir(_salarie_avis_2025(), jour=date(2026, 10, 22))["per_deduction"]
    # Un versement de 2026 : son plafond se calcule sur les salaires de 2025, ceux de l'avis.
    assert per.valeurs["annee_revenus"].valeur == 2026
    assert per.valeurs["revenus_professionnels"].valeur == 87_000.0
    assert "2025" in per.valeurs["revenus_professionnels"].detail
    assert per.valeurs["revenus_professionnels"].note == "Ils fixent le plafond des versements de 2026."
    assert "revenus_professionnels" not in per.non_repris


def test_le_dernier_benefice_connu_tient_lieu_de_celui_de_l_annee():
    fiche = _fiche(
        situation_professionnelle_1={
            "statut": _c("Profession libérale"), "regime_fiscal": "bnc",
            "revenu_tns_annuel": 85000.0, "exercice_reference": 2025,
        },
        revenus={"annee_reference": _c(2025)},
    )
    per = preremplir(fiche, jour=date(2026, 12, 24))["per_deduction"]
    assert per.valeurs["annee_revenus"].valeur == 2026
    assert per.valeurs["revenus_professionnels"].valeur == 85000.0
    assert "celui de 2025, le dernier connu" in per.valeurs["revenus_professionnels"].note


def test_le_plafond_imprime_sur_l_avis_passe_au_comparateur():
    fiche = _salarie_avis_2025(plafond_epargne_retraite=_c(9_100.0))
    sortie = preremplir(fiche, jour=date(2026, 10, 9))
    assert sortie["comparaison_enveloppes"].valeurs["plafond_per"].valeur == 9_100.0
    assert sortie["per_deduction"].valeurs["plafond_avis"].valeur == 9_100.0


def test_le_bien_de_la_sci_du_foyer_se_declare_a_la_quote_part_des_parts():
    fiche = FicheClient.model_validate(
        {
            **_foyer_marie().model_dump(),
            "societes": [{
                "denomination": "SCI DES QUATRE VENTS", "siren": "812345678",
                "associes": [{"nom": "Warren BUFFETT", "pourcentage": 40}],
            }],
            "patrimoine_immobilier": [
                {"nature": "parts_sci", "valeur_estimee": 500000.0, "societe_detentrice": "812345678",
                 "mode_detention": "Par SCI DES QUATRE VENTS"},
            ],
        }
    )
    fiche.personne_1.prenoms.valeur = "Warren"
    fiche.personne_1.nom_usage.valeur = "BUFFETT"
    fiche.societes[0].associes[0].nom = "Warren BUFFETT"
    p = preremplir(fiche, jour=JOUR)["ifi"]
    assert p.valeurs["parts_societes"].valeur == 200000.0


def test_un_bien_detenu_a_moitie_porte_la_moitie_de_ses_loyers_et_de_sa_taxe():
    fiche = _fiche(patrimoine_immobilier=[{
        "nature": "locatif", "valeur_estimee": 400000.0, "revenus_locatifs_annuels": 24000.0,
        "taxe_fonciere_annuelle": 1200.0, "mode_detention": "Indivision, détenu à 50 %",
    }])
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["revenus_fonciers"].valeurs["loyers_annuels"].valeur == 12000.0
    budget = _valeurs(sortie, "budget")
    assert budget["revenus_fonciers"] == 1000.0
    assert budget["taxe_fonciere"] == 50.0


def test_la_forme_du_pret_vient_de_la_fiche():
    fiche = _fiche(passif=[
        {"type": "immobilier", "capital_initial": 350000.0, "taux_nominal": 3.5,
         "date_debut": "2024-09-05", "date_fin": "2044-08-05",
         "assiette_assurance": "capital_restant", "type_pret": "echeances_constantes",
         "differe_type": "partiel", "differe_mois": 12, "frais_dossier": 800.0, "frais_garantie": 3200.0},
    ])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    valeurs = {k: v.valeur for k, v in p.valeurs.items()}
    assert valeurs["mode_assurance"] == "capital_restant"
    assert valeurs["type_pret"] == "amortissable"
    assert (valeurs["type_differe"], valeurs["differe_mois"]) == ("partiel", 12)
    assert (valeurs["frais_dossier"], valeurs["frais_garantie"]) == (800.0, 3200.0)


def test_un_pret_in_fine_se_dit_in_fine_et_un_pret_a_paliers_se_tait():
    fiche = _fiche(passif=[{"type": "in_fine", "capital_initial": 200000.0, "differe_type": "aucun"}])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert p.valeurs["type_pret"].valeur == "in_fine" and p.valeurs["differe_mois"].valeur == 0
    fiche = _fiche(passif=[{"type": "immobilier", "capital_initial": 200000.0, "type_pret": "paliers"}])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert "type_pret" not in p.valeurs and "paliers" in p.non_repris["type_pret"]


def test_sans_forme_dans_la_fiche_rien_ne_se_devine():
    fiche = _fiche(passif=[{"type": "immobilier", "capital_initial": 200000.0}])
    p = preremplir(fiche, jour=JOUR)["tableau_amortissement"]
    assert not {"mode_assurance", "type_pret", "type_differe", "differe_mois"} & set(p.valeurs)


def test_le_beneficiaire_d_une_reversion_suit_la_situation_de_la_fiche():
    for situation, lien in (("Marié(e)", "conjoint"), ("Pacsé(e)", "partenaire_pacs")):
        fiche = _fiche(situation_familiale={"situation_matrimoniale": _c(situation)})
        p = preremplir(fiche, jour=JOUR)["rente_viagere"]
        assert p.valeurs["lien_reversataire"].valeur == lien
    fiche = _fiche(situation_familiale={"situation_matrimoniale": _c("Union libre")})
    assert "lien_reversataire" not in preremplir(fiche, jour=JOUR)["rente_viagere"].valeurs


def test_sans_rien_de_dit_l_age_de_depart_est_l_age_legal_de_la_generation():
    fiche = _fiche(personne_1={"date_naissance": _c("1970-05-01")})
    age = preremplir(fiche, jour=JOUR)["rente_retraite"].valeurs["age_depart"]
    assert age.valeur == 64
    assert age.detail.startswith("âge légal de départ de sa génération")
    assert fiche.situation_professionnelle_1.date_retraite_envisagee.valeur is None


def _pacse_avec_un_in_fine(parts: float = 1.0) -> FicheClient:
    return _fiche(
        personne_1={"civilite": _c("M."), "date_naissance": _c("1975-03-12")},
        personne_2={"prenoms": _c("Abigail")},
        situation_familiale={"situation_matrimoniale": _c("Pacsé(e)")},
        revenus={
            "salaires_personne_1": _c(104000.0, statut="extrait", preuve={"origine": "Avis d'imposition"}),
            "revenu_fiscal_reference": _c(93600.0, statut="extrait"),
            "nombre_parts": _c(parts),
            "annee_reference": _c(2025),
        },
        passif=[{"type": "in_fine", "preteur": "Banque Exemple", "capital_initial": 200000.0,
                 "capital_restant_du": 200000.0, "date_capital_restant_du": "2026-10-01",
                 "mensualite": 500.0, "taux_nominal": 3.0, "date_fin": "2034-10-01"}],
    )


def test_le_pret_in_fine_dit_sa_duree_depuis_son_capital_restant():
    p = preremplir(_pacse_avec_un_in_fine(), jour=date(2026, 10, 17))["tableau_amortissement"]
    assert p.valeurs["duree_ans"].valeur == 8
    assert "01/10/2034" in p.valeurs["duree_ans"].detail
    assert p.valeurs["type_pret"].valeur == "in_fine"


def test_les_revenus_du_foyer_se_reprennent_de_l_avis():
    p = preremplir(_pacse_avec_un_in_fine(), jour=date(2026, 10, 17))["tableau_amortissement"]
    revenus = p.valeurs["revenus_mensuels"]
    assert revenus.valeur == round(104000 / 12, 2)
    assert "conjoint" in (revenus.note or "")
    assert "revenus_mensuels" not in preremplir(_pacse_avec_un_in_fine(), jour=date(2026, 10, 17))["credit"].valeurs
    commun = preremplir(_pacse_avec_un_in_fine(parts=2.0), jour=date(2026, 10, 17))
    assert commun["credit"].valeurs["revenus_mensuels"].valeur == round(104000 / 12, 2)
    assert not commun["tableau_amortissement"].valeurs["revenus_mensuels"].note
