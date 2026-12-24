from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import (
    prevoyance_du_foyer,
    valeurs_de_la_personne,
)
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 11, 1)


def _c(v):
    return {"valeur": v, "statut": "valide"}


def _profil_1(**besoins) -> FicheClient:
    bulletin = {"taux_prelevement_source": 0.0, "net_imposable_mensuel": 1_000.0}
    return FicheClient.model_validate(dict(
        personne_1={"civilite": _c("M."), "prenoms": _c("Joel"), "nom_usage": _c("GREENBLATT"),
                    "date_naissance": _c("1974-03-15")},
        personne_2={"civilite": _c("Mme"), "prenoms": _c("Hélène"), "nom_usage": _c("GREENBLATT"),
                    "date_naissance": _c("1976-06-20"), "lien_avec_titulaire": _c("Conjoint(e)")},
        situation_familiale={"situation_matrimoniale": _c("Marié(e)"), "enfants": [
            {"prenom": "Max", "date_naissance": "2004-05-10", "a_charge": True},
            {"prenom": "Zoé", "date_naissance": "2008-09-12", "a_charge": True}]},
        situation_professionnelle_1={"statut": _c("Salarié(e)"), "salaire_brut_mensuel": 230_000 / 12,
                                     "salaire_net_mensuel": 180_320 / 12, "date_anciennete": "1997-09-01",
                                     "maintien_salaire_jours": 90, **bulletin, **besoins},
        situation_professionnelle_2={"statut": _c("Salarié(e)"), "salaire_brut_mensuel": 110_000 / 12,
                                     "salaire_net_mensuel": 85_140 / 12, "date_anciennete": "1999-09-01", **bulletin},
        couvertures=[
            {"type": "prevoyance", "souscription": "collective", "assureur": "Contrat collectif ACME",
             "assure_nom": "Joel GREENBLATT", "garanties": [
                 {"libelle": "Décès toutes causes", "taux_salaire_pct": 300, "assiette": "TA+TB"},
                 {"libelle": "Incapacité de travail", "taux_salaire_pct": 80, "franchise_jours": 90},
                 {"libelle": "Invalidité 1re catégorie", "taux_salaire_pct": 40},
                 {"libelle": "Invalidité 2e catégorie", "taux_salaire_pct": 70},
                 {"libelle": "Invalidité 3e catégorie", "taux_salaire_pct": 80}]},
            {"type": "prevoyance", "souscription": "collective", "assureur": "Contrat collectif du CHU",
             "assure_nom": "Hélène GREENBLATT", "garanties": [
                 {"libelle": "Décès toutes causes", "taux_salaire_pct": 200, "assiette": "tranches A et B"},
                 {"libelle": "Incapacité de travail", "taux_salaire_pct": 75, "fin_jour": 1095}]},
            {"type": "prevoyance", "souscription": "individuelle", "assureur": "Prévoyance de Joel",
             "assure_nom": "Joel GREENBLATT", "garanties": [
                 {"libelle": "Décès toutes causes", "capital": 500_000},
                 {"libelle": "Indemnités journalières", "indemnite_journaliere": 250, "franchise_jours": 30,
                  "franchise_accident_jours": 3, "franchise_hospitalisation_jours": 3, "fin_jour": 1095},
                 {"libelle": "Invalidité supérieure à 33 %", "rente_annuelle": 30_000},
                 {"libelle": "Invalidité supérieure à 66 %", "rente_annuelle": 60_000},
                 {"libelle": "Invalidité totale", "rente_annuelle": 90_000},
                 {"libelle": "Invalidité totale, capital", "capital": 300_000, "seuil_invalidite": "100"}]},
        ],
    ))


def _profil_2(**besoins) -> FicheClient:
    return FicheClient.model_validate(dict(
        personne_1={"civilite": _c("M."), "prenoms": _c("James"), "nom_usage": _c("SIMONS"),
                    "date_naissance": _c("1981-07-08")},
        personne_2={"civilite": _c("Mme"), "prenoms": _c("Marilyn"), "nom_usage": _c("SIMONS"),
                    "date_naissance": _c("1983-11-11"), "lien_avec_titulaire": _c("Partenaire de Pacs")},
        situation_familiale={"situation_matrimoniale": _c("Pacsé(e)"), "enfants": [
            {"prenom": "Claire", "date_naissance": "2015-02-14", "a_charge": True}]},
        situation_professionnelle_1={"statut": _c("Profession libérale"), "profession": _c("Médecin"),
                                     "revenu_tns_annuel": 150_000.0, **besoins},
        situation_professionnelle_2={"statut": _c("Fonctionnaire"),
                                     "employeur": _c("Centre hospitalier de Fort-de-France"),
                                     "salaire_brut_mensuel": 3_500.0, "salaire_net_mensuel": 31_626 / 12,
                                     "taux_prelevement_source": 0.0, "net_imposable_mensuel": 1_000.0},
        couvertures=[
            {"type": "prevoyance", "souscription": "individuelle", "assureur": "Prévoyance Madelin",
             "assure_nom": "James SIMONS", "garanties": [
                 {"libelle": "Décès toutes causes", "capital": 400_000},
                 {"libelle": "Indemnités journalières", "indemnite_journaliere": 300, "franchise_jours": 90,
                  "franchise_accident_jours": 15, "franchise_hospitalisation_jours": 3, "fin_jour": 1095},
                 {"libelle": "Invalidité > 33 %", "rente_annuelle": 40_000},
                 {"libelle": "Invalidité > 66 %", "rente_annuelle": 80_000},
                 {"libelle": "Invalidité totale", "rente_annuelle": 100_000}]},
        ],
    ))


def _personnes(fiche):
    return {p["prenom"]: p for p in prevoyance_du_foyer(fiche, JOUR)}


def _capitaux(p):
    return {c["libelle"]: c["montant"] for c in p["deces"]["capitaux"]}


def test_profil_1_les_capitaux_deces_rejoignent_ceux_de_reference():
    joel, helene = _personnes(_profil_1()).values()
    assert _capitaux(joel) == {
        "Capital décès de la sécurité sociale": 4_009.0,
        "Capitaux décès des contrats collectifs": 576_720.0,
        "Capitaux décès des contrats en place": 500_000.0,
    }
    assert _capitaux(helene)["Capitaux décès des contrats collectifs"] == 220_000.0
    assert joel["contrats_noms"] == {"collectifs": ["Contrat collectif ACME"], "individuels": ["Prévoyance de Joel"]}


def test_profil_1_la_fiche_porte_les_garanties_par_taux_et_le_collectif():
    v = {k: x.valeur for k, x in valeurs_de_la_personne(_profil_1(), 1, JOUR).valeurs.items()}
    assert v["collectif_capital_deces_pct"] == 300 and v["collectif_assiette"] == "TA+TB"
    assert v["collectif_ij_pct"] == 80 and v["collectif_ij_franchise_jours"] == 90
    assert (v["collectif_invalidite_cat1_pct"], v["collectif_invalidite_cat2_pct"], v["collectif_invalidite_cat3_pct"]) == (40, 70, 80)
    assert (v["rente_invalidite_33_contrats"], v["rente_invalidite_66_contrats"], v["rente_invalidite_contrats"]) == (30_000, 60_000, 90_000)
    assert v["capital_invalidite_contrats"] == 300_000 and "rente_invalidite_ptia_contrats" not in v
    assert (v["ij_contrats_jour"], v["franchise_contrats_jours"], v["ij_contrats_fin_jour"]) == (250, 30, 1095)
    assert (v["franchise_accident_contrats_jours"], v["franchise_hospitalisation_contrats_jours"]) == (3, 3)
    assert v["maintien_salaire_jours"] == 90


def test_profil_1_l_arret_et_l_invalidite_par_taux():
    joel = _personnes(_profil_1())["Joel"]
    sources = [(x["groupe"], x["du"], x["au"]) for x in joel["arret"]["sources"]]
    assert ("employeur", 1, 3) in sources and ("individuels", 31, 1095) in sources
    assert any(g == "collectifs" and du == 91 for g, du, _ in sources)
    for x in joel["arret"]["periodes"]:
        if x["au"] <= 90:
            assert x["ecart_mensuel"] <= 0.5
    par_taux = {n["seuil"]: {l["groupe"]: l["annuelle"] for l in n["lignes"]} for n in joel["invalidite"]["par_taux"]}
    assert par_taux["33"] == {"individuels": 30_000.0}
    assert set(par_taux["100"]) == {"regimes", "collectifs", "individuels"}


def test_profil_1_avec_les_besoins_de_reference_le_reste_a_couvrir_en_capital_est_nul():
    joel = _personnes(_profil_1(besoin_prevoyance_deces_capital=540_960.0,
                                besoin_prevoyance_deces_revenu_annuel=180_320.0))["Joel"]
    assert joel["deces"]["besoin"] == [540_960.0, 540_960.0] and joel["deces"]["besoin_capital_saisi"]
    assert joel["deces"]["ecart"][1] < 0
    assert joel["deces"]["besoin_revenus_annuel"] == 180_320.0


def test_profil_2_la_carmf_les_rentes_et_le_reste_a_couvrir_en_revenus():
    james = _personnes(_profil_2(besoin_prevoyance_deces_revenu_annuel=121_540.0,
                                 besoin_prevoyance_deces_capital=364_620.0))["James"]
    assert james["statut"] == "profession_liberale"
    assert {k.lower(): v for k, v in _capitaux(james).items()}["capital décès carmf"] == 71_500.0
    assert [(x["libelle"].lower(), x["montant"]) for x in james["deces"]["rentes_premiere_annee"]] == [("rentes d'orphelin carmf", 10_078.48)]
    assert round(james["deces"]["ecart_revenus_annuel"]) == 111_462
    assert james["deces"]["capitaux_total"] == 471_500.0 and james["deces"]["ecart"][0] < 0


def test_profil_2_les_indemnites_et_l_invalidite_par_taux_du_medecin():
    james = _personnes(_profil_2())["James"]
    sources = {(x["libelle"].lower(), x["du"], x["au"]) for x in james["arret"]["sources"]}
    assert ("régime commun des professions libérales (cnavpl)", 4, 90) in sources
    assert ("régime des médecins (carmf)", 91, 1095) in sources
    assert ("contrats individuels", 91, 1095) in sources
    par_taux = {n["seuil"]: n for n in james["invalidite"]["par_taux"]}
    assert [l["annuelle"] for l in par_taux["33"]["lignes"]] == [40_000.0]
    assert [l["annuelle"] for l in par_taux["66"]["lignes"]] == [80_000.0]
    assert [l["groupe"] for l in par_taux["100"]["lignes"]] == ["regimes", "individuels"]


def test_profil_2_le_capital_deces_de_la_fonction_publique_hospitaliere():
    marilyn = _personnes(_profil_2())["Marilyn"]
    assert round(_capitaux(marilyn)["Capital décès de la fonction publique"]) == 42_884


def test_profil_1_la_reversion_agirc_arrco_se_chiffre_sur_la_carriere_declaree():
    fiche = _profil_1(date_debut_activite="1997-09-01", revenu_debut_activite=36_588.0, evolution_revenu_pct=3.0)
    v = valeurs_de_la_personne(fiche, 1, JOUR).valeurs
    assert v["points_retraite_complementaire"].valeur == 25_858
    assert "chapitre Retraite" in v["points_retraite_complementaire"].detail
    joel = _personnes(fiche)["Joel"]
    reversion = [x for x in joel["deces"]["rentes_premiere_annee"] if x["libelle"] == "Réversion Agirc-Arrco"]
    assert len(reversion) == 1 and round(reversion[0]["montant"]) == 22_631
    assert not any("points de retraite complémentaire" in m for m in joel["manques"])


def test_les_capitaux_deces_se_rangent_par_beneficiaire_au_premier_deces():
    joel = _personnes(_profil_1())["Joel"]
    par = joel["deces"]["capitaux_par_beneficiaire"]
    assert {(x["source"], x["beneficiaire"], x["fiscalite"]) for x in par} == {
        ("regime", "conjoint", "exonere"),
        ("collectif", "conjoint", "990I_prime_derniere_annee"),
        ("individuel", "conjoint", "990I_prime_derniere_annee"),
    }
    assert round(sum(x["montant"] for x in par), 2) == joel["deces"]["capitaux_total"]
    assert all(x["hors_succession"] for x in par)
    marilyn = _personnes(_profil_2())["Marilyn"]
    fp = {x["beneficiaire"]: x["montant"] for x in marilyn["deces"]["capitaux_par_beneficiaire"]}
    assert abs(fp["enfants"] - 2 * fp["conjoint"]) < 0.02


def test_une_clause_aux_enfants_et_un_per_se_rangent_a_leur_beneficiaire():
    f = _profil_1().model_dump()
    f["couvertures"][2]["beneficiaires"] = "Mes enfants nés ou à naître, par parts égales"
    f["patrimoine_financier"] = [{"type": "per", "titulaire": "personne_1", "valeur": 120_000.0,
                                  "intitule": "PER de Joel", "clause_beneficiaire": "Mon conjoint, à défaut mes enfants"}]
    joel = _personnes(FicheClient.model_validate(f))["Joel"]
    par = {x["libelle"]: x for x in joel["deces"]["capitaux_par_beneficiaire"]}
    assert par["Prévoyance de Joel"]["beneficiaire"] == "enfants"
    assert (par["PER de Joel"]["beneficiaire"], par["PER de Joel"]["fiscalite"]) == ("conjoint", "990I")
