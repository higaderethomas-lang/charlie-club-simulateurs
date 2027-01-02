"""Cas chiffrés et refus des calculateurs, par le point d'entrée `calculer`."""

from datetime import date

import pytest

from calculateurs_charlie.calcul import calculer
from calculateurs_charlie.retraite.parametres import NOMS_REGIMES_DECLARES
from calculateurs_charlie.retraite.rachat_trimestres import cout_par_trimestre, millesime_du_rachat

JOUR = date(2026, 12, 23)


def _calcul(cle: str, parametres: dict, jour: date = JOUR) -> dict:
    return calculer(cle, parametres, jour=jour)


def _clair(texte: str) -> str:
    """Les espaces insécables d'un montant ramenées à des espaces simples."""
    return texte.replace("\u202f", " ").replace("\u00a0", " ")


def test_la_succession_se_calcule_avec_son_volet_assurance_vie():
    r = _calcul(
        "succession",
        {
            "part_taxable": 400_000,
            "lien": "enfant",
            "capitaux_avant_70": 200_000,
        },
    )
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Droits et prélèvements"
    assert "990 I" in " ".join(r["lecture"])


def test_le_diagnostic_succession_rend_les_deux_deces_et_les_scenarios():
    r = _calcul(
        "diagnostic_succession",
        {
            "statut": "marie",
            "biens_communs": 600_000,
            "enfants_communs": 2,
            "age_client": 75,
            "age_conjoint": 72,
            "frais_funeraires": False,
        },
    )
    assert "refus" not in r
    kpis = {k["libelle"]: _clair(k["valeur"]) for k in r["kpis"]}
    assert kpis["Droits au premier décès"] == "500 €"
    assert kpis["Droits au second décès"] == "16 282 €"
    assert any(t["titre"] == "Les scénarios comparés" for t in r["tableaux"])
    vide = _calcul("diagnostic_succession", {})
    assert "refus" in vide


def test_le_don_pour_le_logement_clos_fin_2026_n_est_plus_propose():
    r = _calcul("donation", {"montant": 250_000, "lien": "enfant", "don_logement": True})
    assert "don_logement" in r["refus"]


def test_la_succession_de_plusieurs_heritiers_donne_aussi_le_total():
    r = _calcul("succession", {"part_taxable": 300_000, "lien": "enfant", "heritiers_meme_part": 2})
    assert "refus" not in r
    kpis = [(k["libelle"], _clair(k["valeur"])) for k in r["kpis"]]
    assert kpis[0] == ("Droits des 2 héritiers", "76 388 €")
    assert kpis[1] == ("Droits par héritier", "38 194 €")
    assert "au total" in r["lecture"][-1]


def test_la_succession_de_plusieurs_heritiers_partage_l_abattement_757b():
    r = _calcul(
        "succession",
        {
            "part_taxable": 500_000,
            "lien": "enfant",
            "capitaux_avant_70": 300_000,
            "primes_apres_70": 100_000,
            "heritiers_meme_part": 2,
        },
    )
    assert "refus" not in r
    kpis = [(k["libelle"], _clair(k["valeur"])) for k in r["kpis"]]
    assert kpis[1] == ("Droits par héritier", "124 644 €")
    assert kpis[0] == ("Droits des 2 héritiers", "249 288 €")


def test_la_donation_a_plusieurs_donataires_donne_aussi_le_total():
    r = _calcul("donation", {"montant": 200_000, "lien": "enfant", "donataires_meme_part": 2})
    assert "refus" not in r
    kpis = [(k["libelle"], _clair(k["valeur"])) for k in r["kpis"]]
    seul = _clair(_calcul("donation", {"montant": 200_000, "lien": "enfant"})["kpis"][0]["valeur"])
    assert kpis[0][0] == "Droits des 2 donataires"
    assert kpis[1] == ("Droits par donataire", seul)
    par_part = int(seul.replace(" ", "").replace("€", ""))
    assert int(kpis[0][1].replace(" ", "").replace("€", "")) == 2 * par_part
    assert "au total" in r["lecture"][-1]
    zero = _calcul("donation", {"montant": 200_000, "lien": "enfant", "donataires_meme_part": 0})
    assert "refus" not in zero
    assert zero["hypotheses"][0] == "Nombre de donataires à 0 : calcul fait pour une part."


def test_zero_heritier_ne_refuse_pas_la_succession():
    r = _calcul("succession", {"part_taxable": 300_000, "lien": "enfant", "heritiers_meme_part": 0})
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Droits et prélèvements"
    assert r["hypotheses"][0] == "Nombre d'héritiers à 0 : calcul fait pour une part."


def test_l_abattement_757b_saisi_traverse_jusqu_au_calcul():
    def succession(parametres):
        r = _calcul("succession", parametres)
        assert "refus" not in r
        return r

    base = {"part_taxable": 200_000, "lien": "enfant", "primes_apres_70": 40_000}
    vide = succession(base)
    assert any("757 B" in a and "supposé" in a for a in vide.get("avertissements", [])), (
        "la case vide doit garder l'avertissement « supposé entièrement disponible »"
    )
    reparti = succession({**base, "abattement_757b_disponible": 10_000})
    assert not any("supposé" in a for a in reparti.get("avertissements", []))
    epuise = succession({**base, "abattement_757b_disponible": 0})
    assert not any("supposé" in a for a in epuise.get("avertissements", []))
    montants = [
        vide["kpis"][0]["valeur"],
        reparti["kpis"][0]["valeur"],
        epuise["kpis"][0]["valeur"],
    ]
    assert montants[0] != montants[1] != montants[2], (
        f"vide / réparti / épuisé doivent taxer différemment, obtenu {montants}"
    )


def test_le_foncier_exige_la_tmi_avec_un_motif_clair():
    r = _calcul(
        "revenus_fonciers",
        {
            "loyers_annuels": 12_000,
            "charges_reelles": 5_000,
            "annee_revenus": 2025,
        },
    )
    assert "refus" in r
    assert "tranche marginale" in r["refus"].lower()


def test_un_calcul_nominal_rend_la_presentation_complete():
    r = _calcul("donation", {"montant": 250_000, "lien": "enfant"})
    assert "refus" not in r
    assert r["calculateur"] == "donation"
    assert r["kpis"][0]["libelle"] == "Droits de donation"
    assert "28" in r["kpis"][0]["valeur"]
    assert len(r["lecture"]) >= 2
    assert r["hypotheses"]


def test_une_cle_hors_catalogue_est_refusee():
    r = _calcul("retraite", {})
    assert r["refus"] == "Calculateur inconnu."


def test_une_entree_manquante_rend_un_motif_en_francais():
    r = _calcul("credit", {})
    assert "refus" in r
    assert "manque" in r["refus"]


def test_un_millesime_non_charge_dit_les_millesimes_connus():
    r = _calcul(
        "impot_revenu",
        {
            "revenu_imposable": 50_000,
            "situation": "celibataire",
            "enfants": 0,
            "annee_revenus": 2019,
        },
    )
    assert "refus" in r
    detail = r["refus"]
    assert "2019" in detail and "2025" in detail
    assert detail.startswith("Barème 2019 non chargé : choisissez ")


def test_le_diagnostic_de_l_impot_part_des_revenus_et_refuse_en_nommant():
    r = _calcul(
        "diagnostic_ir",
        {
            "situation": "couple",
            "enfants": 2,
            "domicile": "guadeloupe_martinique_reunion",
            "annee_revenus": 2025,
            "salaires_1": 62_000,
            "salaires_2": 38_000,
            "girardin_industriel": 3_000,
        },
    )
    assert "refus" not in r
    lignes = dict(r["tableau"]["lignes"])
    assert lignes["Revenu net imposable"].replace("\u202f", " ") == "90 000\u00a0€"
    assert lignes["Réfaction outre-mer"].replace("\u202f", " ") == "-2 450\u00a0€"
    r = _calcul("diagnostic_ir", {"annee_revenus": 2025})
    assert "refus" in r
    assert "situation du foyer" in r["refus"]


def test_le_calcul_impot_derive_les_parts_de_la_situation():
    r = _calcul(
        "impot_revenu",
        {
            "revenu_imposable": 30_000,
            "situation": "celibataire",
            "enfants": 0,
            "annee_revenus": 2024,
        },
    )
    assert "refus" not in r
    assert _clair(r["kpis"][0]["valeur"]) == "2 165 €"


def test_la_cession_de_titres_rend_les_deux_options_cote_a_cote():
    r = _calcul(
        "cession_titres",
        {
            "prix_cession": 3_500_000,
            "prix_acquisition": 0,
            "titres_acquis_avant_2018": True,
            "duree_detention_ans": 10,
            "revenu_imposable": 120_000,
            "situation": "couple",
            "enfants": 0,
            "annee_cession": 2025,
            "nature_titres": "parts_sociales",
            "parts_cedees": 500,
            "parts_totales": 500,
        },
    )
    assert "refus" not in r
    libelles = [k["libelle"] for k in r["kpis"]]
    assert "Option la plus favorable" in libelles
    assert libelles[0] == "Produit net encaissé"
    postes = [ligne[0] for ligne in r["tableau"]["lignes"]]
    assert "CEHR (223 sexies)" in postes
    assert "CDHR (224)" in postes
    assert "Produit net encaissé" in postes
    assert len(r["tableau"]["colonnes"]) == 3


def test_la_cession_refuse_un_millesime_sans_cehr_et_nomme_les_siens():
    r = _calcul(
        "cession_titres",
        {
            "prix_cession": 500_000,
            "prix_acquisition": 100_000,
            "revenu_imposable": 80_000,
            "situation": "celibataire",
            "annee_cession": 2022,
        },
    )
    assert "refus" in r
    detail = r["refus"]
    assert "CEHR" in detail
    assert "2025" in detail


def test_le_tableau_d_amortissement_rend_l_echeancier_et_sa_grille():
    r = _calcul(
        "tableau_amortissement",
        {
            "capital": 150_000,
            "taux_annuel_pct": 1.5,
            "duree_ans": 5,
        },
    )
    assert "refus" not in r
    assert r["tableau"]["titre"].startswith("Échéancier")
    assert len(r["tableau"]["lignes"]) == 5
    assert len(r["tableaux"]) == 1
    assert "taux" in r["tableaux"][0]["titre"]
    assert any(k["libelle"] == "TAEG" for k in r["kpis"])


def test_le_remboursement_anticipe_chiffre_son_indemnite():
    r = _calcul(
        "tableau_amortissement",
        {
            "capital": 200_000,
            "taux_annuel_pct": 3.0,
            "duree_ans": 20,
            "mois_anticipe": 60,
            "montant_anticipe": 50_000,
            "mode_anticipe": "raccourcir_duree",
        },
    )
    assert "refus" not in r
    lecture = " ".join(r["lecture"])
    assert "indemnité" in lecture
    assert any("anticipé" in k["libelle"] for k in r["kpis"])


def test_la_rente_dit_l_epuisement_du_capital_en_avertissement():
    r = _calcul(
        "rente_retraite",
        {
            "capital": 500_000,
            "age_depart": 65,
            "age_cible": 88,
            "taux_rendement_pct": 3.0,
        },
    )
    assert "refus" not in r
    libelles = [k["libelle"] for k in r["kpis"]]
    assert libelles[0] == "Rente brute par mois"
    assert "Rente nette par mois" not in libelles
    assert any("origine du capital" in h for h in r["hypotheses"])
    assert any("88 ans" in a for a in r["avertissements"])
    assert "Chance d'atteindre 88 ans" in libelles
    assert len(r["tableau"]["lignes"]) == 23


def test_la_rente_rend_son_net_quand_l_origine_du_capital_est_declaree():
    r = _calcul(
        "rente_retraite",
        {
            "capital": 500_000,
            "age_depart": 65,
            "age_cible": 88,
            "taux_rendement_pct": 3.0,
            "origine_capital": "per_versements_deduits",
            "tmi_pct": "30",
            "annee_versement": 2025,
        },
    )
    assert "refus" not in r
    libelles = [k["libelle"] for k in r["kpis"]]
    assert libelles[0] == "Rente nette par mois"
    assert "Prélèvements sur la rente" in libelles
    lecture = " ".join(r["lecture"])
    assert "Deux assiettes" in lecture
    assert "abattement de 10 %" in lecture


def test_la_rente_refuse_un_age_cible_anterieur_au_depart():
    r = _calcul(
        "rente_retraite",
        {
            "capital": 500_000,
            "age_depart": 70,
            "age_cible": 65,
            "taux_rendement_pct": 3.0,
        },
    )
    assert "refus" in r
    assert "Âge cible avant l'âge de départ" in r["refus"]


def test_la_cession_nomme_le_champ_qui_manque():
    complet = {
        "prix_cession": 1_000_000,
        "prix_acquisition": 100_000,
        "revenu_imposable": 50_000,
        "annee_cession": 2025,
        "situation": "couple",
    }

    def refus(parametres) -> str:
        r = _calcul("cession_titres", parametres)
        assert "refus" in r
        return r["refus"]

    sans_situation = {k: v for k, v in complet.items() if k != "situation"}
    message = refus(sans_situation)
    assert "la situation du foyer" in message
    assert "prix de cession" not in message
    assert "moins-value" not in message

    deux_manquants = {"prix_cession": 1_000_000, "annee_cession": 2025, "situation": "couple"}
    message = refus(deux_manquants)
    assert "le prix ou la valeur d'acquisition" in message
    assert "le revenu net imposable du foyer" in message

    moins_value = {**complet, "prix_cession": 50_000}
    message = refus(moins_value)
    assert "moins-value" in message
    assert "il manque" not in message.lower()


def test_l_impot_d_un_foyer_d_outre_mer_porte_la_refaction():
    r = _calcul(
        "impot_revenu",
        {
            "revenu_imposable": 27_000,
            "situation": "celibataire",
            "annee_revenus": 2025,
            "domicile": "guadeloupe_martinique_reunion",
        },
    )
    assert "refus" not in r
    assert r["kpis"][0] == {"libelle": "Impôt au barème", "valeur": "826\u00a0€", "sens": -1}
    lignes = dict(r["tableau"]["lignes"])
    assert lignes["Réfaction outre-mer"] == "-508\u00a0€"
    assert lignes["Décote"] == "-360\u00a0€"


def test_l_impot_va_jusqu_au_solde_quand_le_prelevement_est_declare():
    r = _calcul(
        "impot_revenu",
        {
            "revenu_imposable": 30_000,
            "situation": "celibataire",
            "annee_revenus": 2024,
            "reductions": 500,
            "prelevement_verse": 2_000,
        },
    )
    assert "refus" not in r
    assert [k["libelle"] for k in r["kpis"]][-2:] == ["Impôt net", "Solde à recevoir"]
    assert dict(r["tableau"]["lignes"])["Solde à recevoir"] == "335\u00a0€"


def test_un_domicile_hors_liste_est_refuse_en_francais():
    r = _calcul(
        "impot_revenu",
        {
            "revenu_imposable": 30_000,
            "situation": "celibataire",
            "annee_revenus": 2024,
            "domicile": "polynesie",
        },
    )
    assert "refus" in r


def test_le_per_d_un_foyer_d_outre_mer_economise_moins():
    commun = {
        "versement": 5_000,
        "revenus_professionnels": 70_000,
        "revenu_imposable": 45_000,
        "situation": "celibataire",
        "annee_revenus": 2024,
    }
    metropole = _calcul("per_deduction", commun)
    outre_mer = _calcul("per_deduction", {**commun, "domicile": "guadeloupe_martinique_reunion"})
    assert metropole["kpis"][0]["valeur"] == "1\u202f500\u00a0€"
    assert outre_mer["kpis"][0]["valeur"] == "1\u202f050\u00a0€"


def test_le_budget_rend_le_reste_a_vivre_et_ses_blocs():
    r = _calcul(
        "budget",
        {
            "salaires": 5_200,
            "credit_residence_principale": 1_350,
            "impot_revenu": 450,
            "alimentation": 800,
            "epargne_assurance_vie": 300,
            "personnes_foyer": 4,
        },
    )
    assert "refus" not in r
    kpis = {k["libelle"]: k["valeur"] for k in r["kpis"]}
    assert kpis["Reste à vivre"] == "3\u202f400\u00a0€"
    assert kpis["Capacité d'épargne"] == "2\u202f600\u00a0€"
    assert kpis["Taux d'endettement"].startswith("26")
    assert r["tableau"]["titre"] == "Budget mensuel"
    assert r["tableaux"][0]["titre"] == "Détail des postes"


def test_un_budget_sans_revenu_est_refuse_avec_son_motif():
    r = _calcul("budget", {"loyer": 900})
    assert "refus" in r
    assert "Revenu du foyer manquant" in r["refus"]


def test_la_projection_rend_le_patrimoine_annee_par_annee():
    r = _calcul(
        "projection_patrimoine",
        {
            "horizon_ans": 5,
            "valeur_immobilier": 400_000,
            "taux_immobilier_pct": 1.0,
            "valeur_financier": 100_000,
            "taux_financier_pct": 3.0,
            "revenus_annuels": 60_000,
            "depenses_annuelles": 40_000,
        },
    )
    assert "refus" not in r
    assert r["tableau"]["titre"] == "Patrimoine au 31 décembre"
    assert len(r["tableau"]["lignes"]) == 6
    assert r["tableaux"][0]["titre"] == "Budget de l'année"
    assert any("Aucune fiscalité calculée" in h for h in r["hypotheses"])
    assert any("revalorisation de 3 % par an" in h for h in r["hypotheses"])


def test_la_projection_refuse_avec_un_motif_qui_nomme_le_champ():
    r = _calcul(
        "projection_patrimoine",
        {"horizon_ans": 5, "valeur_immobilier": 1, "cession_pro_annee": 2099},
    )
    assert "refus" in r
    assert "Cession du patrimoine professionnel" in r["refus"]


def test_la_capacite_d_acquisition_rend_le_prix_frais_compris():
    r = _calcul(
        "capacite_acquisition",
        {
            "revenus_mensuels": 6_000,
            "apport": 50_000,
            "taux_annuel_pct": 3.5,
            "duree_ans": 25,
        },
    )
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Prix maximal du bien"
    assert any(ligne[0] == "Prix maximal du bien" for ligne in r["tableau"]["lignes"])
    assert r["tableau"]["lignes"][-1][0] == "Reste à vivre mensuel"


def test_le_locatif_lit_la_tranche_de_la_liste_et_refuse_un_millesime_absent():
    commun = {
        "prix": 200_000,
        "loyer_mensuel": 900,
        "apport": 36_000,
        "taux_annuel_pct": 3.5,
        "duree_ans": 20,
        "tmi_pct": "30",
    }
    r = _calcul("investissement_locatif", {**commun, "annee_revenus": 2026})
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Régime le plus favorable"
    r = _calcul("investissement_locatif", {**commun, "annee_revenus": 2010})
    assert "refus" in r


def test_la_societe_civile_applique_le_taux_reduit_sauf_case_cochee():
    commun = {
        "loyers_annuels": 36_000,
        "charges": 6_000,
        "interets": 5_000,
        "amortissement": 10_000,
        "tmi_pct": "41",
        "annee": 2026,
    }

    def impot_societe(parametres):
        r = _calcul("societe_civile", parametres)
        assert "refus" not in r
        return {l[0]: l[2] for l in r["tableau"]["lignes"]}["Impôt de la société"]

    assert impot_societe({**commun, "sans_taux_reduit": False}) == "2\u202f250\u00a0€"
    assert impot_societe({**commun, "sans_taux_reduit": True}) == "3\u202f750\u00a0€"


def test_la_societe_civile_compare_le_direct_et_les_parts_demembrees():
    r = _calcul(
        "societe_civile",
        {
            "loyers_annuels": 36_000,
            "charges": 6_000,
            "interets": 5_000,
            "tmi_pct": "41",
            "annee": 2026,
            "frais_societe": 1_000,
            "tmi_usufruitier_pct": "30",
        },
    )
    assert "refus" not in r
    assert r["tableau"]["colonnes"][1] == "En direct"
    assert r["tableau"]["colonnes"][-1] == "SCI à l'IR, parts démembrées"


def test_la_societe_civile_refuse_une_annee_sans_bareme():
    r = _calcul(
        "societe_civile", {"loyers_annuels": 1, "charges": 0, "tmi_pct": "30", "annee": 2021}
    )
    assert "refus" in r
    assert "2023 à 2027" in r["refus"]


def test_la_refaction_outre_mer_reduit_l_impot_des_loyers():
    commun = {
        "loyers_annuels": 12_000,
        "charges_reelles": 5_000,
        "tmi_pct": "30",
        "annee_revenus": 2024,
    }
    avec = _calcul(
        "revenus_fonciers", {**commun, "refaction_outre_mer": "guadeloupe_martinique_reunion"}
    )
    sans = _calcul("revenus_fonciers", commun)
    assert "refus" not in avec and "refus" not in sans
    au_reel = {k["libelle"]: k["valeur"] for k in avec["kpis"]}["Au réel"]
    assert au_reel == "2 674 €"
    assert {k["libelle"]: k["valeur"] for k in sans["kpis"]}["Au réel"] == "3 304 €"
    assert any("Réfaction outre-mer" in h for h in avec["hypotheses"])
    assert not any("Réfaction outre-mer" in h for h in sans["hypotheses"])


def test_la_refaction_outre_mer_atteint_les_autres_calculateurs():
    refaction = {"refaction_outre_mer": "guyane_mayotte"}
    cas = {
        "lmnp": {
            "recettes_annuelles": 18_000,
            "charges_reelles": 6_000,
            "tmi_pct": "30",
            "annee_revenus": 2024,
        },
        "societe_civile": {
            "loyers_annuels": 36_000,
            "charges": 6_000,
            "tmi_pct": "41",
            "annee": 2025,
        },
        "investissement_locatif": {
            "prix": 200_000,
            "loyer_mensuel": 900,
            "apport": 36_000,
            "taux_annuel_pct": 3.5,
            "duree_ans": 20,
            "tmi_pct": "30",
            "annee_revenus": 2024,
        },
        "rente_retraite": {
            "capital": 200_000,
            "age_depart": 65,
            "taux_rendement_pct": 3.0,
            "origine_capital": "capital_prive",
            "tmi_pct": "30",
            "annee_versement": 2025,
        },
    }
    for cle, parametres in cas.items():
        r = _calcul(cle, {**parametres, **refaction})
        assert "refus" not in r, cle
        assert any("Réfaction outre-mer de 40" in h for h in r["hypotheses"]), cle


def test_la_refaction_d_un_millesime_non_ecrit_ne_bloque_pas_elle_se_dit():
    commun = {
        "recettes_annuelles": 18_000,
        "charges_reelles": 6_000,
        "tmi_pct": "30",
        "annee_revenus": 2027,
    }
    avec = _calcul("lmnp", {**commun, "refaction_outre_mer": "guadeloupe_martinique_reunion"})
    sans = _calcul("lmnp", commun)
    assert "refus" not in avec and "refus" not in sans
    assert avec["kpis"] == sans["kpis"]
    assert (
        "Réfaction outre-mer non appliquée : le barème des revenus 2027 n'est pas encore "
        "chargé." in avec["hypotheses"]
    )
    assert not any("Réfaction outre-mer" in h for h in sans["hypotheses"])


def test_aucune_refaction_retire_celle_qui_etait_preremplie():
    commun = {
        "loyers_annuels": 12_000,
        "charges_reelles": 5_000,
        "tmi_pct": "30",
        "annee_revenus": 2024,
    }
    aucune = _calcul("revenus_fonciers", {**commun, "refaction_outre_mer": "aucune"})
    sans = _calcul("revenus_fonciers", commun)
    assert "refus" not in aucune and "refus" not in sans
    assert aucune["kpis"] == sans["kpis"]
    assert not any("Réfaction outre-mer" in h for h in aucune["hypotheses"])


def test_une_refaction_hors_liste_se_refuse():
    r = _calcul(
        "lmnp",
        {
            "recettes_annuelles": 18_000,
            "charges_reelles": 6_000,
            "tmi_pct": "30",
            "annee_revenus": 2024,
            "refaction_outre_mer": "polynesie",
        },
    )
    assert "refus" in r
    assert r["refus"] == "« Réfaction outre-mer » : choisissez l'une des réponses proposées."


def test_la_refaction_d_une_rente_brute_ne_refuse_rien():
    r = _calcul(
        "rente_retraite",
        {
            "capital": 200_000,
            "age_depart": 65,
            "taux_rendement_pct": 3.0,
            "tmi_pct": "30",
            "annee_versement": 2026,
            "refaction_outre_mer": "guadeloupe_martinique_reunion",
        },
    )
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Rente brute par mois"
    assert not any("Réfaction outre-mer" in h for h in r["hypotheses"])


def test_les_trois_calculateurs_nomment_le_champ_qui_manque():
    r = _calcul("societe_civile", {"loyers_annuels": 36_000, "charges": 6_000, "annee": 2026})
    assert "refus" in r
    assert r["refus"] == "Il manque la tranche marginale des associés."
    r = _calcul("capacite_acquisition", {"revenus_mensuels": 6_000})
    assert r["refus"] == "Il manque le taux du prêt et la durée du prêt."
    r = _calcul("investissement_locatif", {"prix": 200_000, "annee_revenus": 2026})
    assert r["refus"] == (
        "Il manque le loyer mensuel, la tranche marginale, le taux du prêt et la durée du prêt."
    )
    r = _calcul(
        "investissement_locatif", {"prix": 200_000, "apport": 250_000, "annee_revenus": 2026}
    )
    assert r["refus"] == "Il manque le loyer mensuel et la tranche marginale."


def test_l_ifi_se_compose_de_biens_declares_et_se_plafonne():
    r = _calcul(
        "ifi",
        {
            "residence_principale": 1_000_000,
            "autres_biens": 1_900_000,
            "dettes": 200_000,
            "revenus_annee_precedente": 60_000,
            "impots_annee_precedente": 40_000,
        },
    )
    assert "refus" not in r
    actifs = {ligne[0]: ligne for ligne in r["tableau"]["lignes"]}
    assert actifs["Résidence principale"][2] == "-300\u202f000\u00a0€"
    etapes = dict(r["tableaux"][-1]["lignes"])
    assert etapes["Patrimoine net taxable"] == "2\u202f389\u202f800\u00a0€"
    kpis = {k["libelle"]: k["valeur"] for k in r["kpis"]}
    assert kpis["Plafonnement"] == "5\u202f129\u00a0€"
    assert kpis["IFI à payer"] == "5\u202f000\u00a0€"


def test_le_diagnostic_ifi_refuse_ce_qu_il_ne_sait_pas_calculer():
    for parametres, mot in (
        ({"autres_biens": 2_000_000, "pret_in_fine_montant": 300_000}, "durée totale"),
        (
            {"demembrement_968_pleine_propriete": 2_000_000, "demembrement_968_droit": "usufruit"},
            "âge de l'usufruitier",
        ),
        ({"autres_biens": 2_000_000, "annee": 2017}, "non chargé"),
    ):
        r = _calcul("ifi", parametres)
        assert "refus" in r, parametres
        assert mot in r["refus"]


def test_l_ifi_refuse_le_net_et_ses_composantes_ensemble():
    r = _calcul("ifi", {"patrimoine_net_taxable": 2_000_000, "autres_biens": 500_000})
    assert "refus" in r
    assert "l'un ou l'autre" in r["refus"]


def test_l_impot_nomme_le_champ_vide_et_pas_le_revenu_ou_les_parts_remplis():
    r = _calcul(
        "impot_revenu", {"revenu_imposable": 117_412, "nombre_parts": 2, "annee_revenus": 2024}
    )
    assert "refus" in r
    message = r["refus"]
    assert "la situation du foyer" in message
    assert "revenu net imposable" not in message
    assert "nombre de parts" not in message


def test_l_impot_dit_un_couple_a_une_part_au_lieu_d_un_manque():
    r = _calcul(
        "impot_revenu",
        {
            "revenu_imposable": 60_000,
            "nombre_parts": 1,
            "situation": "couple",
            "annee_revenus": 2024,
        },
    )
    assert "refus" in r
    message = r["refus"]
    assert "il manque" not in message.lower()
    assert "sous les 2 d'un couple" in message


def test_la_rente_viagere_rend_son_net_et_son_impot_refait_sur_le_foyer():
    r = _calcul(
        "rente_viagere",
        {
            "rente_annuelle": 12_000,
            "age_entree_jouissance": 67,
            "revenu_imposable": 40_000,
            "situation": "couple",
            "annee_revenus": 2024,
            "domicile": "guadeloupe_martinique_reunion",
        },
    )
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Rente nette par mois"
    lecture = " ".join(r["lecture"])
    assert "40 % de la rente est imposable" in _clair(lecture)
    assert "réfaction outre-mer" in lecture


def test_la_rente_viagere_applique_18_6_de_prelevements_sociaux():
    r = _calcul(
        "rente_viagere",
        {
            "rente_annuelle": 10_000,
            "age_entree_jouissance": 70,
            "revenu_imposable": 40_000,
            "situation": "couple",
            "annee_revenus": 2025,
        },
    )
    assert "refus" not in r
    texte = _clair(str(r))
    assert "18,6 %" in texte and "17,2 %" not in texte


def test_la_rente_viagere_se_deduit_du_capital_et_du_taux_de_l_assureur():
    commun = {
        "age_entree_jouissance": 67,
        "revenu_imposable": 40_000,
        "situation": "couple",
        "annee_revenus": 2024,
    }
    convertie = _calcul("rente_viagere", {**commun, "capital": 300_000, "taux_conversion_pct": 4})
    saisie = _calcul("rente_viagere", {**commun, "rente_annuelle": 12_000})
    assert "refus" not in convertie and "refus" not in saisie
    assert convertie["kpis"] == saisie["kpis"]
    assert "Capital converti en rente" in [l[0] for l in convertie["tableau"]["lignes"]]


def test_la_rente_viagere_nomme_ce_qui_manque():
    r = _calcul("rente_viagere", {"capital": 300_000, "annee_revenus": 2024})
    assert "refus" in r
    detail = r["refus"]
    assert "taux de conversion" in detail and "âge au premier versement" in detail
    r = _calcul(
        "rente_viagere",
        {
            "rente_annuelle": 12_000,
            "age_entree_jouissance": 67,
            "annee_revenus": 2024,
        },
    )
    assert "refus" in r
    assert "revenu net imposable" in r["refus"]


def test_la_rente_reversible_dit_l_age_retenu_la_reversion_et_les_droits():
    r = _calcul(
        "rente_viagere",
        {
            "rente_annuelle": 10_000,
            "age_entree_jouissance": 66,
            "revenu_imposable": 40_000,
            "situation": "couple",
            "annee_revenus": 2025,
            "taux_reversion_pct": 60,
            "lien_reversataire": "conjoint",
            "age_conjoint_entree_jouissance": 71,
            "rente_sans_reversion": 11_500,
            "revenu_imposable_reversataire": 20_000,
        },
    )
    assert "refus" not in r
    lecture = _clair(" ".join(r["lecture"]))
    assert "l'âge de l'aîné des époux au premier versement, 71 ans" in lecture
    assert "6 000 € par an" in lecture
    assert "1 500 € de plus" in lecture
    assert "art. 796-0 bis du CGI" in lecture
    assert r["kpis"][-1]["libelle"] == "Réversion nette par an"
    assert r["tableaux"][0]["titre"] == "La réversion"
    assert any("BOI-RSA-PENS-30-20" in h for h in r["hypotheses"])
    assert any("art. 1973 du code civil" in h for h in r["hypotheses"])


def test_la_rente_reversible_nomme_ce_qui_manque():
    commun = {
        "rente_annuelle": 10_000,
        "age_entree_jouissance": 66,
        "revenu_imposable": 40_000,
        "situation": "couple",
        "annee_revenus": 2025,
        "taux_reversion_pct": 60,
    }
    r = _calcul("rente_viagere", commun)
    assert "refus" in r and "bénéficiaire de la réversion" in r["refus"]
    r = _calcul("rente_viagere", {**commun, "lien_reversataire": "conjoint"})
    assert "refus" in r and "âge du conjoint" in r["refus"]
    r = _calcul("rente_viagere", {**commun, "lien_reversataire": "ligne_directe"})
    assert "refus" in r and "premier versement de la réversion" in r["refus"]
    r = _calcul("rente_viagere", {**commun, "taux_reversion_pct": 140})
    assert "refus" in r and "de 1 à 100 %" in r["refus"]
    r = _calcul(
        "rente_viagere",
        {
            **commun,
            "lien_reversataire": "conjoint",
            "age_conjoint_entree_jouissance": 64,
            "rente_sans_reversion": 9_000,
        },
    )
    assert "refus" in r and "rente sans réversion" in r["refus"]


def test_le_diagnostic_retraite_compare_les_ages_et_dit_ce_qui_manque():
    r = _calcul(
        "diagnostic_retraite",
        {
            "annee_naissance": 1966,
            "mois_naissance": 5,
            "statut": "salarie",
            "trimestres_acquis": 150,
            "annee_trimestres": 2025,
            "sam": 38_000,
            "points_agirc_arrco": 9_000,
            "revenu_brut_annuel": 60_000,
            "revenu_net_annuel": 46_000,
            "revenu_fiscal_reference": 30_000,
            "nombre_parts": 2,
            "domicile": "guadeloupe_martinique_reunion",
            "age_depart_envisage": 64,
            "activite_jusqu_au_depart": True,
        },
    )
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Départ retenu"
    assert r["tableau"]["titre"] == "Les âges de départ comparés"
    assert any("loi n° 2025-1403" in h for h in r["hypotheses"])
    vide = _calcul("diagnostic_retraite", {"annee_naissance": 1972, "mois_naissance": 1})
    assert "refus" not in vide
    assert any(a.startswith("Il manque") for a in vide["avertissements"])


def test_le_diagnostic_retraite_lit_incapacite_c2p_et_inaptitude():
    base = {
        "annee_naissance": 1968,
        "mois_naissance": 3,
        "statut": "salarie",
        "trimestres_acquis": 140,
        "annee_trimestres": 2025,
        "sam": 40_000,
        "points_agirc_arrco": 8_000,
        "revenu_brut_annuel": 52_000,
        "revenu_net_annuel": 40_000,
    }
    r = _calcul(
        "diagnostic_retraite",
        {
            **base,
            "taux_incapacite_pct": 25,
            "points_c2p": 60,
            "inaptitude_reconnue": True,
        },
    )
    assert "refus" not in r
    h = r["hypotheses"]
    assert any("L351-1-4" in x for x in h) and any("L351-1-5" in x for x in h)
    assert any("L4163-7" in x for x in h)
    vide = _calcul("diagnostic_retraite", base)
    assert any(x.startswith("Ni incapacité permanente") for x in vide["hypotheses"])
    faux = _calcul("diagnostic_retraite", {**base, "taux_incapacite_pct": 140})
    assert "refus" in faux
    declaree = _calcul(
        "diagnostic_retraite",
        {
            "annee_naissance": 1968,
            "mois_naissance": 3,
            "statut": "salarie",
            "annee_debut_activite": 1990,
            "revenu_debut_activite": 18_000,
            "revenu_brut_annuel": 52_000,
            "inaptitude_reconnue": True,
        },
    )
    assert "refus" not in declaree
    assert any("Inaptitude au travail reconnue" in x for x in declaree["hypotheses"])


def test_le_diagnostic_retraite_chiffre_la_carriere_declaree():
    r = _calcul(
        "diagnostic_retraite",
        {
            "annee_naissance": 1983,
            "mois_naissance": 11,
            "statut": "fonctionnaire",
            "annee_debut_activite": 2005,
            "mois_debut_activite": 9,
            "revenu_debut_activite": 22_000,
            "traitement_indiciaire_annuel": 42_000,
            "categorie_fonction_publique": "sedentaire",
            "evolution_revenu_pct": 1.5,
            "enfants_eleves": 1,
            "mere": True,
            "age_depart_envisage": 67,
        },
    )
    assert "refus" not in r
    assert r["tableau"]["titre"] == "Les âges de départ comparés"
    assert any("traitement des six derniers mois" in x for x in r["lecture"])
    assert any(k["libelle"] == "Pension brute par mois" for k in r["kpis"])
    r = _calcul(
        "diagnostic_retraite",
        {
            "annee_naissance": 1981,
            "mois_naissance": 7,
            "statut": "profession_liberale",
            "section_liberale": "carmf",
            "annee_debut_activite": 2012,
            "revenu_debut_activite": 90_000,
            "revenu_brut_annuel": 150_000,
            "evolution_revenu_pct": 1.5,
            "statut_anterieur": "salarie",
            "annee_debut_anterieure": 2006,
            "annee_fin_anterieure": 2011,
            "revenu_debut_anterieur": 24_000,
            "revenu_fin_anterieur": 38_000,
            "age_depart_envisage": 67,
        },
    )
    assert "refus" not in r
    regimes = {ligne[0] for ligne in r["tableaux"][0]["lignes"]}

    assert {NOMS_REGIMES_DECLARES[r] for r in ("regime_general", "agirc_arrco", "carmf")} <= regimes
    r = _calcul(
        "diagnostic_retraite",
        {
            "annee_naissance": 1983,
            "mois_naissance": 11,
            "statut": "fonctionnaire",
            "annee_debut_activite": 2005,
        },
    )
    assert "refus" in r and "traitement indiciaire" in r["refus"]


def test_le_rachat_de_trimestres_chiffre_cout_gain_et_recuperation():
    r = _calcul(
        "rachat_trimestres",
        {
            "annee_naissance": 1980,
            "mois_naissance": 5,
            "statut": "salarie",
            "trimestres_rachetes": 8,
            "option_rachat": "taux_seul",
            "revenu_moyen": 60_000,
            "annee_debut_activite": 2005,
            "mois_debut_activite": 9,
            "revenu_debut_activite": 30_000,
            "revenu_brut_annuel": 60_000,
            "age_depart_envisage": 64,
            "revenu_imposable": 80_000,
            "situation": "couple",
            "nombre_parts": 2,
        },
        jour=date(2026, 10, 16),
    )
    assert "refus" not in r
    kpis = {k["libelle"]: k["valeur"] for k in r["kpis"]}
    assert _clair(kpis["Coût du rachat"]) == "25 880 €"
    assert "Économie d'impôt" in kpis and "Récupération" in kpis
    r = _calcul(
        "rachat_trimestres",
        {
            "annee_naissance": 1980,
            "mois_naissance": 5,
            "trimestres_rachetes": 20,
            "annee_debut_activite": 2005,
            "revenu_brut_annuel": 60_000,
        },
    )
    assert "refus" in r and "1 à 12 trimestres" in r["refus"]


def test_le_rachat_l_annee_sans_bareme_publie_prend_le_dernier_et_le_dit():

    dernier = millesime_du_rachat(9999)
    r = _calcul(
        "rachat_trimestres",
        {
            "annee_naissance": dernier - 45,
            "mois_naissance": 5,
            "trimestres_rachetes": 8,
            "option_rachat": "taux_seul",
            "revenu_moyen": 60_000,
        },
        jour=date(dernier + 1, 1, 4),
    )
    assert "refus" not in r
    attendu = (
        8
        * cout_par_trimestre(
            age=45, revenu_moyen=60_000, option="taux_seul", annee=dernier
        ).cout_par_trimestre
    )
    kpis = {k["libelle"]: k["valeur"] for k in r["kpis"]}
    assert _clair(kpis["Coût du rachat"]) == (f"{attendu:,.0f} €".replace(",", " "))
    assert r["hypotheses"][0] == (
        f"Barème des demandes et plafond de la sécurité sociale de {dernier} appliqués, ceux "
        f"de {dernier + 1} ne sont pas encore publiés."
    )


def test_le_diagnostic_retraite_nomme_la_naissance_qui_manque():
    r = _calcul("diagnostic_retraite", {"trimestres_acquis": 150})
    assert "refus" in r
    assert r["refus"] == "Il manque l'année de naissance et le mois de naissance."
    r = _calcul("diagnostic_retraite", {"annee_naissance": 1950, "mois_naissance": 3})
    assert "refus" in r and "1955" in r["refus"]
    r = _calcul("diagnostic_retraite", {"annee_naissance": 1970, "mois_naissance": 13})
    assert "refus" in r


def test_le_diagnostic_de_prevoyance_rend_les_periodes_d_un_arret_et_le_deces():
    r = _calcul(
        "diagnostic_prevoyance",
        {
            "statut": "salarie",
            "annee_naissance": 1980,
            "anciennete_ans": 6,
            "revenu_net_annuel": 42_000,
            "revenu_brut_annuel": 54_000,
            "situation_couple": "marie",
            "revenu_net_conjoint": 30_000,
            "annee_naissance_conjoint": 1983,
            "enfants_a_charge": 2,
            "age_plus_jeune_enfant": 7,
            "capital_restant_du": 180_000,
        },
    )
    assert "refus" not in r
    assert r["tableau"]["titre"].startswith("L'arrêt de travail")
    assert r["tableau"]["lignes"][0][0] == "Du 1er au 3e jour"
    assert any(t["titre"] == "Le décès : besoins et capitaux" for t in r["tableaux"])
    assert any("quotité" in a for a in r["avertissements"])
    vide = _calcul("diagnostic_prevoyance", {})
    assert "refus" not in vide


def test_le_diagnostic_de_prevoyance_refuse_un_compte_negatif():
    r = _calcul("diagnostic_prevoyance", {"enfants_a_charge": -1})
    assert "refus" in r
    assert "enfants" in r["refus"].lower()
    assert "ne peut pas être négative" in r["refus"]


def test_le_locatif_compare_six_regimes_jusqu_a_la_revente():
    r = _calcul(
        "investissement_locatif",
        {
            "prix": 200000,
            "loyer_mensuel": 900,
            "loyer_mensuel_meuble": 1000,
            "mobilier": 8000,
            "apport": 30000,
            "taux_annuel_pct": 3.5,
            "duree_ans": 20,
            "departement": 972,
            "tmi_pct": "30",
            "refaction_outre_mer": "guadeloupe_martinique_reunion",
            "annee_revenus": 2026,
            "revalorisation_bien_pct": 1.5,
        },
    )
    assert "refus" not in r
    assert r["kpis"][0]["libelle"] == "Régime le plus favorable"
    assert len(r["tableau"]["lignes"]) == 6
    assert any(t["titre"].startswith("Année par année") for t in r["tableaux"])


def test_le_locatif_sans_tranche_ni_revenu_nomme_ce_qui_manque():
    r = _calcul(
        "investissement_locatif",
        {"prix": 200000, "loyer_mensuel": 900, "apport": 216000, "annee_revenus": 2026},
    )
    assert "refus" in r and "tranche marginale" in r["refus"]


def test_les_frais_de_notaire_de_la_martinique():
    r = _calcul("frais_notaire", {"prix": 250000, "type_bien": "ancien", "departement": 972})
    assert "refus" not in r
    assert r["kpis"][0]["valeur"].replace("\u202f", " ").startswith("20")
    refus = _calcul("frais_notaire", {"prix": 250000, "type_bien": "ancien", "departement": 99})
    assert "refus" in refus and "Département 99" in refus["refus"]


def test_un_relais_sans_taux_se_refuse_et_un_taux_nul_se_calcule():
    saisie = {
        "valeur_bien_vendu": 300_000,
        "prix_achat": 450_000,
        "taux_complementaire_pct": 3.5,
        "duree_complementaire_ans": 20,
    }
    assert _calcul("pret_relais", saisie)["refus"] == "Il manque le taux du relais."
    assert "refus" not in _calcul("pret_relais", {**saisie, "taux_relais_pct": 0})


def test_le_relais_et_le_lissage_se_calculent():
    relais = _calcul(
        "pret_relais",
        {
            "valeur_bien_vendu": 300000,
            "capital_restant_du": 80000,
            "prix_achat": 450000,
            "taux_relais_pct": 4,
            "apport": 20000,
            "taux_complementaire_pct": 3.5,
            "duree_complementaire_ans": 20,
            "revenus_mensuels": 7000,
        },
    )
    assert "refus" not in relais
    lissage = _calcul(
        "lissage_prets",
        {
            "capital": 200000,
            "taux_annuel_pct": 3.5,
            "duree_ans": 25,
            "pret_2_capital": 50000,
            "pret_2_taux_pct": 0,
            "pret_2_duree_ans": 15,
            "pret_2_differe_mois": 60,
        },
    )
    assert "refus" not in lissage
    assert lissage["kpis"][0]["libelle"] == "Mensualité lissée"


def test_la_capacite_avec_pret_a_taux_zero():
    r = _calcul(
        "capacite_acquisition",
        {
            "revenus_mensuels": 4500,
            "taux_annuel_pct": 3.3,
            "duree_ans": 25,
            "apport": 20000,
            "type_bien": "neuf",
            "departement": 972,
            "premiere_propriete": True,
            "zone_ptz": "b1",
            "operation_ptz": "neuf_collectif",
            "personnes": 3,
            "revenu_fiscal_reference": 42000,
        },
    )
    assert "refus" not in r
    assert any(k["libelle"] == "Prêt à taux zéro" for k in r["kpis"])


def test_l_echeancier_in_fine():
    r = _calcul(
        "tableau_amortissement",
        {"capital": 100000, "taux_annuel_pct": 3.6, "duree_ans": 10, "type_pret": "in_fine"},
    )
    assert "refus" not in r
    assert r["kpis"][0]["valeur"].startswith("300")


def test_le_diagnostic_de_prevoyance_prend_l_age_de_l_aine():
    r = _calcul(
        "diagnostic_prevoyance",
        {
            "statut": "salarie",
            "annee_naissance": 1980,
            "revenu_net_annuel": 42_000,
            "situation_couple": "marie",
            "enfants_a_charge": 2,
            "age_plus_jeune_enfant": 7,
            "age_aine_enfant": 12,
        },
    )
    assert "refus" not in r


def test_le_per_ne_dit_manquant_que_ce_qui_manque():
    r = _calcul("per_deduction", {"versement": 10_000, "annee_revenus": 2025})
    assert "refus" in r
    detail = r["refus"]
    assert "versement" not in detail
    assert "salaires déclarés ou le bénéfice" in detail and "revenu imposable" in detail


def test_le_per_d_un_salarie_se_plafonne_sur_ses_salaires_nets_de_frais():
    r = _calcul(
        "per_deduction",
        {
            "versement": 10_000,
            "revenus_professionnels": 87_000,
            "revenu_imposable": 78_300,
            "situation": "celibataire",
            "annee_revenus": 2025,
        },
    )
    assert "refus" not in r
    kpis = {k["libelle"]: k["valeur"] for k in r["kpis"]}
    assert kpis["Plafond disponible"] == "7 830 €"
    assert not any("reporter" in l for l in r["lecture"])


def test_les_enveloppes_ne_classent_pas_celle_que_le_montant_depasse():
    r = _calcul(
        "comparaison_enveloppes",
        {
            "capital_initial": 160_000,
            "duree_ans": 10,
            "rendement_pct": 5,
            "tmi_pct": "41",
            "solde_livret_a": 22_950,
        },
    )
    assert "refus" not in r
    assert "PEA" not in r["kpis"][1]["libelle"]
    assert not any(l[0] == "Livret A" for l in r["tableau"]["lignes"])


def test_la_rente_viagere_visee_rend_le_capital_necessaire():
    commun = {
        "age_entree_jouissance": 67,
        "revenu_imposable": 40_000,
        "situation": "couple",
        "annee_revenus": 2024,
        "taux_conversion_pct": 4,
    }
    visee = _calcul(
        "rente_viagere", {**commun, "sens": "capital_necessaire", "rente_visee": 12_000}
    )
    directe = _calcul("rente_viagere", {**commun, "capital": 300_000})
    assert "refus" not in visee and "refus" not in directe
    assert visee["kpis"][0]["libelle"] == "Capital nécessaire"
    assert "300" in visee["kpis"][0]["valeur"]
    assert visee["kpis"][1:] == directe["kpis"]
    assert "Capital nécessaire" in [l[0] for l in visee["tableau"]["lignes"]]


def test_la_rente_viagere_visee_nomme_ce_qui_manque():
    r = _calcul(
        "rente_viagere",
        {
            "sens": "capital_necessaire",
            "age_entree_jouissance": 67,
            "annee_revenus": 2024,
            "revenu_imposable": 40_000,
            "situation": "couple",
            "rente_annuelle": 12_000,
        },
    )
    assert "refus" in r
    detail = r["refus"]
    assert "rente annuelle brute visée" in detail and "taux de conversion" in detail


@pytest.mark.parametrize(
    "parametres",
    [
        {
            "horizon_ans": 10,
            "valeur_immobilier": 300000,
            "pret_1_capital": 100000,
            "pret_1_taux_pct": 3.0,
            "pret_1_annee_fin": 20355,
        },
        {
            "horizon_ans": 10,
            "valeur_immobilier": 300000,
            "acquisition_annee": 2028,
            "acquisition_prix": 200000,
            "acquisition_emprunt": 100000,
            "acquisition_taux_pct": 3.0,
            "acquisition_duree_ans": 9000,
        },
        {"horizon_ans": 10, "valeur_immobilier": 300000, "taux_immobilier_pct": 1e308},
    ],
)
def test_la_projection_refuse_avec_un_motif(parametres):
    r = _calcul("projection_patrimoine", parametres)
    assert "refus" in r
    assert r["refus"]


@pytest.mark.parametrize(
    "cle, parametres, attendu",
    [
        (
            "credit",
            {"mode": "mensualite", "capital": 250000, "taux_annuel_pct": 3.4, "duree_ans": 9000},
            "« Durée (années) » : la valeur saisie est hors des bornes du calcul (50 ans au plus).",
        ),
        (
            "credit",
            {
                "mode": "mensualite",
                "capital": 999999999999999999999,
                "taux_annuel_pct": 3.4,
                "duree_ans": 25,
            },
            "mille milliards d'euros au plus",
        ),
        (
            "tableau_amortissement",
            {"capital": 250000, "taux_annuel_pct": 3.4, "duree_ans": 80},
            "50 ans au plus",
        ),
        (
            "plus_value_immobiliere",
            {"prix_achat": 100000, "prix_vente": 300000, "duree_detention_ans": 500},
            "100 ans au plus",
        ),
    ],
)
def test_une_duree_ou_un_montant_absurde_est_refuse_par_son_libelle(cle, parametres, attendu):
    r = _calcul(cle, parametres)
    assert "refus" in r
    assert attendu in r["refus"]
    assert "« capital »" not in r["refus"]


@pytest.mark.parametrize(
    "duree, motif",
    [
        (0, "La durée du prêt est d'au moins un an."),
        (-5, "la valeur ne peut pas être négative"),
    ],
)
def test_une_duree_nulle_ou_negative_se_dit_comme_telle(duree, motif):
    r = _calcul(
        "credit",
        {
            "mode": "mensualite",
            "capital": 250000,
            "taux_annuel_pct": 3.4,
            "duree_ans": duree,
        },
    )
    assert "refus" in r
    assert motif in r["refus"]


def test_un_pret_de_cinquante_ans_se_calcule_encore():
    r = _calcul(
        "credit",
        {
            "mode": "mensualite",
            "capital": 250000,
            "taux_annuel_pct": 3.4,
            "duree_ans": 50,
        },
    )
    assert "refus" not in r


def test_revenus_pas_encore_publies_au_dernier_bareme_et_le_dit():
    base = {"revenu_imposable": 60000, "situation": "couple", "enfants": 2}
    r27 = _calcul("impot_revenu", {**base, "annee_revenus": 2027})
    r26 = _calcul("impot_revenu", {**base, "annee_revenus": 2026})
    assert "refus" not in r27
    assert r27["kpis"] == r26["kpis"]
    hyp = r27["hypotheses"]
    assert hyp[0] == "Barème des revenus 2026 appliqué, celui de 2027 n'est pas voté."
    assert hyp[-1].endswith("barèmes des revenus 2026.")


def test_revenus_2027_seul_le_bareme_se_rabat_les_prelevements_sociaux_2027_s_appliquent():
    base = {
        "montant": 10000,
        "nature": "dividendes",
        "revenu_imposable": 60000,
        "situation": "couple",
        "enfants": 2,
    }
    r27 = _calcul("flat_tax_vs_bareme", {**base, "annee_revenus": 2027})
    assert "refus" not in r27
    assert _clair(r27["kpis"][0]["valeur"]) == "3 140 €"
    assert r27["hypotheses"][0] == (
        "Barème des revenus 2026 appliqué, celui de 2027 n'est pas voté ; prélèvements sociaux des revenus 2027."
    )
    assert any("18,6" in ligne for ligne in r27["lecture"])
    r25 = _calcul("flat_tax_vs_bareme", {**base, "annee_revenus": 2025})
    assert _clair(r25["kpis"][0]["valeur"]) == "3 000 €"


def test_des_parts_saisies_qui_contredisent_les_enfants_se_disent():
    base = {"revenu_imposable": 157200, "situation": "couple", "annee_revenus": 2025}
    r = _calcul("impot_revenu", {**base, "enfants": 3, "nombre_parts": 2.5})
    assert "refus" not in r
    assert ("Parts saisies (2,5) au lieu de 4 : videz le champ pour appliquer la situation.") in r[
        "avertissements"
    ]
    r = _calcul("impot_revenu", {**base, "enfants": 1, "nombre_parts": 2.5})
    assert not any("Parts saisies" in a for a in r["avertissements"])


def test_les_parts_d_un_veuf_avec_enfant_ne_sont_pas_a_vider():
    base = {"revenu_imposable": 60000, "situation": "celibataire", "annee_revenus": 2025}
    for enfants, parts, lues, attendues in ((1, 2.5, "2,5", "1,5"), (2, 3, "3", "2")):
        r = _calcul("impot_revenu", {**base, "enfants": enfants, "nombre_parts": parts})
        assert (
            f"Parts saisies ({lues}) au lieu de {attendues} : gardez-les pour un veuf avec enfant à "
            "charge, sinon videz le champ pour appliquer la situation."
        ) in r["avertissements"]
    r = _calcul("impot_revenu", {**base, "enfants": 1, "nombre_parts": 2})
    assert not any("veuf" in a for a in r["avertissements"])


def test_annee_anterieure_ou_absurde_toujours_refusee():
    for annee in (2019, 2099):
        r = _calcul(
            "impot_revenu",
            {"revenu_imposable": 60000, "situation": "couple", "annee_revenus": annee},
        )
        assert "refus" in r, annee


def test_parent_isole_au_calcul_rapide():
    p = {"revenu_imposable": 60000, "situation": "celibataire", "enfants": 1, "annee_revenus": 2025}
    sans = _calcul("impot_revenu", p)
    avec = _calcul("impot_revenu", {**p, "parent_isole": True})
    chiffres = lambda v: "".join(c for c in v if c.isdigit())
    assert chiffres(sans["kpis"][0]["valeur"]) == "9297"
    assert chiffres(avec["kpis"][0]["valeur"]) == "6842"
    assert any("case T" in h for h in avec["hypotheses"])


def test_parent_isole_en_couple_se_dit():
    r = _calcul(
        "impot_revenu",
        {
            "revenu_imposable": 60000,
            "situation": "couple",
            "enfants": 1,
            "annee_revenus": 2025,
            "parent_isole": True,
        },
    )
    assert "refus" in r
    assert "personne seule" in r["refus"]


# --- Les règles de 2027 : loi n° 2026-1330 du 30 décembre 2026

_JANVIER = date(2027, 1, 2)


def _ligne(r: dict, debut: str) -> str:
    return next(_clair(l[-1]) for t in (r["tableau"], *r.get("tableaux", ())) for l in t["lignes"] if l[0].startswith(debut))


def test_l_abattement_des_retraites_est_de_1_000_euros_par_foyer():
    """Article 7. Un couple, deux retraites de 20 000 € : 39 000 € imposables en 2026 au lieu de 36 000 € en 2025."""
    commun = {"situation": "couple", "pensions_1": 20_000, "pensions_2": 20_000}
    nets = {a: _ligne(_calcul("diagnostic_ir", {**commun, "annee_revenus": a}, _JANVIER), "Revenu net imposable") for a in (2025, 2026)}
    assert nets == {2025: "36 000 €", 2026: "39 000 €"}
    # Retraite déjà perçue en 2025 et impôt de 2025 sous 61 € : l'ancien plafond reste, une année de plus.
    garde = _calcul("diagnostic_ir", {**commun, "annee_revenus": 2026, "pensions_ancien_plafond": True}, _JANVIER)
    assert _ligne(garde, "Revenu net imposable") == "36 000 €"


def test_un_releve_de_carriere_ne_perd_pas_l_annee_qui_vient_de_finir():
    """Un relevé arrêté fin 2025, étudié fin décembre puis début janvier : l'année 2026 compte dans les deux cas."""
    p = {"statut": "salarie", "annee_naissance": 1968, "mois_naissance": 3, "trimestres_acquis": 142, "annee_trimestres": 2025,
         "trimestres_cotises": 138, "activite_jusqu_au_depart": True, "sam": 40_000, "points_agirc_arrco": 8_200,
         "age_depart_envisage": 65, "mois_depart_envisage": 6, "revenu_brut_annuel": 62_000, "revenu_net_annuel": 48_000}
    avant, apres = (_calcul("diagnostic_retraite", p, j) for j in (JOUR, _JANVIER))
    assert avant["kpis"][0] == apres["kpis"][0]
    nets = [int("".join(c for c in r["kpis"][1]["valeur"] if c.isdigit())) for r in (avant, apres)]
    assert abs(nets[0] - nets[1]) <= 2
    assert any("l'année 2026 est supposée travaillée en entier" in h for h in apres["hypotheses"])
    assert not any("supposée travaillée" in h for h in avant["hypotheses"])


@pytest.mark.parametrize(("ajouts", "attendu"), [
    # Outre-mer, l'ancien avec travaux s'ouvre hors des zones B2 et C. Coût plafonné, 50 % en tranche 1.
    ({"departement": 972, "premiere_propriete": True}, "121 500 €"),
    # Un enfant de moins de trois ans : il n'est plus nécessaire d'être primo-accédant.
    ({"departement": 69, "zone_ptz": "b2", "operation_ptz": "neuf_collectif", "enfant_moins_3_ans": True}, "99 000 €"),
    # L'ancien avec travaux en zone B1, pour les moins de 35 ans : seulement à partir du 1er avril.
    ({"departement": 69, "premiere_propriete": True, "moins_de_35_ans": True}, "1er avril 2027"),
])
def test_les_nouveaux_cas_du_pret_a_taux_zero(ajouts, attendu):
    r = _calcul("capacite_acquisition", {
        "revenus_mensuels": 3_500, "taux_annuel_pct": 3.3, "duree_ans": 25, "apport": 20_000, "type_bien": "ancien",
        "zone_ptz": "b1", "operation_ptz": "ancien_travaux", "personnes": 3, "revenu_fiscal_reference": 30_000, **ajouts}, _JANVIER)
    assert attendu in _clair(" ".join((*r["lecture"], *r["avertissements"])))
