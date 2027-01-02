from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur
from calculateurs_charlie.horloge import horloge_temporaire
from calculateurs_charlie.schemas.fiche_client import FicheClient
from club_api.fiche_v1 import (
    CHAMPS_V1,
    SAISI_A_LA_MAIN,
    ChampV1,
    FicheV1,
    ValeurFiche,
    nouvel_id,
    preremplissage,
    verifier_valeur,
    vers_fiche_client,
)

JOUR = date(2026, 12, 23)


@pytest.fixture(autouse=True)
def au_jour_des_tests():
    with horloge_temporaire(lambda: JOUR):
        yield


AVIS = "avis-2025.pdf, page 1"

COUPLE = {
    "civilite": "M.",
    "date_naissance": "1980-08-30",
    "code_postal": "69002",
    "situation_familiale": "Marié(e)",
    "regime_matrimonial": "Séparation de biens",
    "conjoint_date_naissance": "1982-01-01",
    "nombre_enfants": 3,
    "enfants_a_charge": 2,
    "enfant_1_date_naissance": "2012-05-02",
    "enfant_2_date_naissance": "2016-07-14",
    "annee_revenus": 2025,
    "nombre_parts": 3,
    "revenu_imposable": 108000.0,
    "revenu_fiscal_reference": 110000.0,
    "impot_net": 15000.0,
    "tmi": "30",
    "revenu_salaires": 80000.0,
    "revenu_salaires_conjoint": 40000.0,
    "revenu_independant": 5000.0,
    "revenu_foncier_net": 4000.0,
    "revenu_capitaux_mobiliers": 1000.0,
    "statut_professionnel": "Salarié(e)",
    "conjoint_statut_professionnel": "Travailleur non salarié (TNS)",
    "patrimoine_financier": 200000.0,
    "patrimoine_liquidites": 50000.0,
    "patrimoine_immobilier": 450000.0,
    "patrimoine_professionnel": 90000.0,
    "dettes": 120000.0,
    "profil_risque": "equilibre",
    "horizon_placement_ans": 12,
}

RETRAITES = {
    "civilite": "Mme",
    "date_naissance": "1955-08-30",
    "situation_familiale": "Marié(e)",
    "conjoint_date_naissance": "1956-01-01",
    "nombre_enfants": 2,
    "enfants_a_charge": 0,
    "annee_revenus": 2025,
    "nombre_parts": 2,
    "revenu_pensions": 30000.0,
    "revenu_pensions_conjoint": 20000.0,
    "statut_professionnel": "Retraité(e)",
    "conjoint_statut_professionnel": "Retraité(e)",
}


def fiche(valeurs: dict | None = None, *, statut="validee", source=AVIS, champs=None) -> FicheV1:
    lus = {
        cle: ValeurFiche(valeur=v, statut=statut, source=source)
        for cle, v in (valeurs or {}).items()
    }
    return FicheV1(id=nouvel_id(), nom="BUFFETT", prenom="Warren", champs={**lus, **(champs or {})})


def toutes_les_valeurs(p: dict):
    """(calculateur, champ, valeur préremplie), y compris celles des biens à choisir."""
    for cle, entree in p.items():
        for groupe in (entree["valeurs"], *(o["valeurs"] for o in entree["objets"])):
            for champ, v in groupe.items():
                yield cle, champ, v


# --- Ce qui préremplit


def test_une_fiche_vide_ne_preremplit_rien():
    assert preremplissage(fiche(), jour=JOUR) == {}


SUJETS = {"plafond_per": 9000, "plafond_per_conjoint": 4000, "frais_reels": 5000, "revenu_exceptionnel": 20000,
          "avantages_fiscaux": 3000, "epargne_mensuelle": 400, "pension_estimee": 1800, "pension_estimee_conjoint": 1200,
          "enfants_autre_union": 1, "petits_enfants": 2, "testament": True, "donation_entre_epoux": False, "mandat_protection": False}


@pytest.mark.parametrize("cle", CHAMPS_V1)
def test_une_valeur_proposee_ne_preremplit_pas(cle):
    valeur = {**RETRAITES, **COUPLE, **SUJETS, "enfant_3_date_naissance": "2018-01-01",
              "enfant_4_date_naissance": "2019-01-01", "enfant_5_date_naissance": "2020-01-01",
              "enfant_6_date_naissance": "2021-01-01"}[cle]
    proposee = fiche({cle: valeur}, statut="proposee")
    assert vers_fiche_client(proposee) == vers_fiche_client(fiche())
    assert preremplissage(proposee, jour=JOUR) == preremplissage(fiche(), jour=JOUR)


def test_une_valeur_proposee_ne_change_pas_une_fiche_deja_remplie():
    remplie = {k: v for k, v in COUPLE.items() if k != "revenu_imposable"}
    avec = fiche(remplie, champs={
        "revenu_imposable": ValeurFiche(valeur=999999.0, statut="proposee", source=AVIS)})
    assert preremplissage(avec, jour=JOUR) == preremplissage(fiche(remplie), jour=JOUR)


def test_une_valeur_validee_preremplit_l_impot():
    impot = preremplissage(fiche(COUPLE), jour=JOUR)["impot_revenu"]["valeurs"]
    attendu = {"situation": "couple", "enfants": 2, "nombre_parts": 3.0,
               "revenu_imposable": 108000.0, "annee_revenus": 2025}
    assert {k: impot[k]["valeur"] for k in attendu} == attendu
    assert impot["revenu_imposable"]["origine"] == AVIS


def test_une_valeur_saisie_dit_qu_elle_l_est():
    f = fiche({"date_naissance": "1980-08-30"}, statut="saisie", source=None)
    age = preremplissage(f, jour=JOUR)["donation"]["valeurs"]["age_donateur"]
    assert (age["valeur"], age["origine"], age["champs"]) == (46, SAISI_A_LA_MAIN, ["date_naissance"])


def test_une_proposition_corrigee_a_la_main_ne_cite_plus_le_document():
    f = fiche({"date_naissance": "1980-08-30"}, statut="saisie", source=AVIS)
    age = preremplissage(f, jour=JOUR)["donation"]["valeurs"]["age_donateur"]
    assert age["origine"] == SAISI_A_LA_MAIN


def test_un_calcul_cite_toutes_ses_origines():
    f = fiche({k: v for k, v in RETRAITES.items() if k != "revenu_pensions_conjoint"}, champs={
        "revenu_pensions_conjoint": ValeurFiche(valeur=20000.0, statut="saisie")})
    pensions = preremplissage(f, jour=JOUR)["budget"]["valeurs"]["pensions_retraite"]
    assert pensions["valeur"] == round(50000 / 12, 2)
    assert AVIS in pensions["origine"] and SAISI_A_LA_MAIN in pensions["origine"]


def test_deux_conjoints_au_meme_statut_gardent_chacun_leur_source():
    f = fiche(RETRAITES, champs={
        "conjoint_statut_professionnel": ValeurFiche(valeur="Retraité(e)", statut="saisie")})
    lui, conjoint = preremplissage(f, jour=JOUR)["diagnostic_prevoyance"]["objets"]
    assert lui["valeurs"]["statut"]["champs"] == ["statut_professionnel"]
    assert "conjoint_statut_professionnel" in conjoint["valeurs"]["statut"]["champs"]
    assert "statut_professionnel" not in conjoint["valeurs"]["statut"]["champs"]
    assert SAISI_A_LA_MAIN in conjoint["valeurs"]["statut"]["origine"]


def test_deux_salaries_au_meme_document_gardent_une_origine():
    f = fiche({**COUPLE, "conjoint_statut_professionnel": "Salarié(e)", "revenu_salaires_conjoint": 80000.0})
    for _, champ, v in toutes_les_valeurs(preremplissage(f, jour=JOUR)):
        assert v["champs"], champ


@pytest.mark.parametrize("valeurs", [COUPLE, RETRAITES])
def test_chaque_valeur_porte_son_origine_et_vise_un_champ_du_calculateur(valeurs):
    lues = list(toutes_les_valeurs(preremplissage(fiche(valeurs), jour=JOUR)))
    assert lues
    for cle, champ, v in lues:
        assert champ in {c.cle for c in info_calculateur(cle).champs}, (cle, champ)
        assert v["origine"] == AVIS, (cle, champ)
        assert v["champs"] and set(v["champs"]) <= set(CHAMPS_V1), (cle, champ)


def test_alimente_dit_vrai():
    six_enfants = {**COUPLE, "nombre_enfants": 6, "enfants_a_charge": 6, "nombre_parts": 7, **{
        f"enfant_{i}_date_naissance": f"{2008 + i}-03-01" for i in range(1, 7)}}
    servis = set()
    for valeurs in (COUPLE, RETRAITES, six_enfants):
        for _, _, v in toutes_les_valeurs(preremplissage(fiche(valeurs), jour=JOUR)):
            servis |= set(v["champs"])
    assert servis == {cle for cle, c in CHAMPS_V1.items() if c.alimente}
    assert not CHAMPS_V1["profil_risque"].alimente and not CHAMPS_V1["dettes"].alimente


# --- Le foyer


def test_les_dates_des_enfants_ne_comptent_que_si_elles_y_sont_toutes():
    incomplete = {k: v for k, v in COUPLE.items() if k != "enfant_2_date_naissance"}
    p = preremplissage(fiche(incomplete), jour=JOUR)["diagnostic_prevoyance"]
    valeurs = p["objets"][0]["valeurs"]
    assert valeurs["enfants_a_charge"]["valeur"] == 2
    assert "age_plus_jeune_enfant" not in valeurs


def test_un_conjoint_sans_salaire_connu_ne_fait_pas_un_revenu_de_foyer():
    seul = {k: v for k, v in COUPLE.items()
            if not k.startswith("conjoint_") and k not in ("revenu_salaires_conjoint", "nombre_parts")}
    assert "revenus_mensuels" not in preremplissage(fiche(seul), jour=JOUR)["credit"]["valeurs"]


def test_un_salaire_du_conjoint_a_valider_ne_se_lit_pas_comme_une_absence():
    seul = {k: v for k, v in COUPLE.items()
            if not k.startswith("conjoint_") and k not in ("revenu_salaires_conjoint", "revenu_independant")}
    attente = {"revenu_salaires_conjoint": ValeurFiche(valeur=40000.0, statut="proposee")}
    credit = preremplissage(fiche(seul, champs=attente), jour=JOUR)["credit"]
    assert "revenus_mensuels" not in credit["valeurs"]
    assert credit["non_repris"]["revenus_mensuels"]


def test_les_revenus_d_un_concubin_ne_vont_pas_sur_l_avis_de_l_autre():
    f = vers_fiche_client(fiche({**COUPLE, "situation_familiale": "Union libre"}))
    assert f.personne_2 is not None
    assert f.revenus.salaires_personne_2.valeur is None


def test_les_champs_du_conjoint_sont_ignores_pour_une_personne_seule():
    f = vers_fiche_client(fiche({**COUPLE, "situation_familiale": "Divorcé(e)"}))
    assert f.personne_2 is None and f.situation_professionnelle_2 is None
    assert f.revenus.salaires_personne_2.valeur is None


# --- Les totaux de patrimoine


def test_les_totaux_vont_a_la_projection_sans_inventer_de_bien():
    f = fiche(COUPLE)
    socle = vers_fiche_client(f)
    assert isinstance(socle, FicheClient)
    assert not (socle.patrimoine_financier or socle.patrimoine_immobilier or socle.societes or socle.passif)
    p = preremplissage(f, jour=JOUR)
    v = {k: x["valeur"] for k, x in p["projection_patrimoine"]["valeurs"].items()}
    assert (v["valeur_financier"], v["tresorerie"]) == (150000.0, 50000.0)
    assert (v["valeur_immobilier"], v["valeur_professionnel"]) == (450000.0, 90000.0)
    assert p["budget"]["valeurs"]["epargne_disponible"]["valeur"] == 50000.0
    assert "pret_1_capital" not in v and "pret_1_capital" in p["projection_patrimoine"]["non_repris"]
    assert "biens_propres_client" not in p["diagnostic_succession"]["valeurs"]


@pytest.mark.parametrize("liquidites", [None, 300000.0])
def test_un_total_financier_qui_ne_se_repartit_pas_se_tait(liquidites):
    valeurs = {"patrimoine_financier": 200000.0}
    if liquidites is not None:
        valeurs["patrimoine_liquidites"] = liquidites
    projection = preremplissage(fiche(valeurs), jour=JOUR)["projection_patrimoine"]
    assert "valeur_financier" not in projection["valeurs"]
    assert "livrets" in projection["non_repris"]["valeur_financier"]


# --- La validation


def test_champ_hors_v1_refuse():
    with pytest.raises(ValidationError, match="inconnu"):
        FicheV1(id=nouvel_id(), nom="GRAHAM", prenom="Benjamin",
                champs={"inconnu": ValeurFiche(valeur=1, statut="saisie")})


@pytest.mark.parametrize(("cle", "valeur"), [
    ("date_naissance", "30/08/1930"), ("date_naissance", "2026-02-30"), ("date_naissance", 1930),
    ("date_naissance", "19300830"), ("nombre_enfants", 2.5), ("nombre_enfants", "2"),
    ("nombre_enfants", True), ("nombre_enfants", -1), ("revenu_salaires", "120 000"),
    ("revenu_salaires", False), ("revenu_salaires", -5.0), ("revenu_salaires", float("nan")),
    ("revenu_salaires", float("inf")), ("situation_familiale", "Marie"), ("tmi", 30),
    ("code_postal", 69002), ("code_postal", "6900"), ("nombre_parts", 0.5),
])
def test_une_valeur_du_mauvais_genre_est_refusee(cle, valeur):
    with pytest.raises(ValidationError):
        fiche({cle: valeur})


def test_le_refus_ne_recopie_pas_la_valeur():
    with pytest.raises(ValidationError) as e:
        fiche({"date_naissance": "secret-du-client"})
    assert "secret-du-client" not in str(e.value)


def test_un_booleen_se_verifie():
    champ = ChampV1(cle="x", libelle="X", genre="booleen", groupe="G")
    verifier_valeur(champ, True)
    with pytest.raises(ValueError):
        verifier_valeur(champ, 1)


def test_un_deficit_foncier_et_un_entier_en_nombre_passent():
    f = fiche({"revenu_foncier_net": -3000.0, "revenu_salaires": 50000, "dettes": None})
    assert f.champs["revenu_salaires"].valeur == 50000


@pytest.mark.parametrize("identifiant", ["x", "../../etc/passwd", "A" * 32, "a" * 31, "a" * 32 + "\n"])
def test_identifiant_mal_forme_refuse(identifiant):
    with pytest.raises(ValidationError):
        FicheV1(id=identifiant, nom="MUNGER", prenom="Charlie")


def test_chaque_champ_a_de_quoi_faire_un_formulaire():
    for cle, c in CHAMPS_V1.items():
        assert c.cle == cle and c.libelle and c.groupe
        assert bool(c.choix) == (c.genre == "choix")
        assert all(x.valeur and x.libelle for x in c.choix)


@pytest.mark.parametrize("cle", ["revenu_salaires", "nombre_enfants", "annee_revenus", "dettes", "revenu_foncier_net"])
@pytest.mark.parametrize("valeur", [10**400, -(10**400), 1e300], ids=["geant", "geant_negatif", "1e300"])
def test_un_nombre_demesure_est_refuse(cle, valeur):
    with pytest.raises(ValueError):
        verifier_valeur(CHAMPS_V1[cle], valeur)
    with pytest.raises(ValidationError):
        fiche({cle: valeur})


@pytest.mark.parametrize(("cle", "valeur"), [
    ("date_naissance", "2026-12-24"), ("conjoint_date_naissance", "2090-01-01"),
    ("enfant_1_date_naissance", "2027-01-01"), ("annee_revenus", 2027),
])
def test_une_date_a_venir_est_refusee(cle, valeur):
    with pytest.raises(ValidationError, match="futur"):
        fiche({cle: valeur})
    verifier_valeur(CHAMPS_V1[cle], valeur, jour=date(2100, 1, 1))


def test_le_jour_meme_est_accepte():
    fiche({"enfant_1_date_naissance": "2026-12-23", "annee_revenus": 2026})


def test_un_entier_ecrit_avec_une_virgule_est_ramene_a_un_entier():
    f = fiche({"nombre_enfants": 3.0, "annee_revenus": 2025.0})
    assert [type(f.champs[c].valeur) for c in ("nombre_enfants", "annee_revenus")] == [int, int]
    verifier_valeur(CHAMPS_V1["nombre_enfants"], 3.0)


@pytest.mark.parametrize(("parts", "valide"), [(1.25, True), (2.5, True), (3, True), (2.3, False)])
def test_les_parts_vont_par_quart(parts, valide):
    if valide:
        fiche({"nombre_parts": parts})
    else:
        with pytest.raises(ValidationError, match="0,25"):
            fiche({"nombre_parts": parts})


# --- La majoration de la mère


@pytest.mark.parametrize("enfants", [{}, {"nombre_enfants": 0}, {"enfants_a_charge": 0},
                                     {"nombre_enfants": 0, "enfants_a_charge": 0}])
def test_sans_enfant_confirme_la_cliente_n_est_pas_dite_mere(enfants):
    p = preremplissage(fiche({"civilite": "Mme", "date_naissance": "1980-08-30", **enfants}), jour=JOUR)
    for calculateur in ("diagnostic_retraite", "rachat_trimestres"):
        assert "mere" not in p[calculateur]["valeurs"]
        assert "enfant" in p[calculateur]["non_repris"]["mere"]


def test_un_nombre_d_enfants_propose_ne_suffit_pas():
    f = fiche({"civilite": "Mme"}, champs={"nombre_enfants": ValeurFiche(valeur=2, statut="proposee")})
    assert "mere" not in preremplissage(f, jour=JOUR)["diagnostic_retraite"]["valeurs"]


@pytest.mark.parametrize("cle", ["nombre_enfants", "enfants_a_charge"])
def test_avec_un_enfant_confirme_la_cliente_est_dite_mere(cle):
    p = preremplissage(fiche({"civilite": "Mme", cle: 1}), jour=JOUR)
    for calculateur in ("diagnostic_retraite", "rachat_trimestres"):
        mere = p[calculateur]["valeurs"]["mere"]
        assert mere["valeur"] is True and mere["champs"] == ["civilite", cle]
        assert "mère" in mere["hypothese"]


def test_un_homme_n_a_pas_de_motif_de_mere():
    p = preremplissage(fiche({"civilite": "M.", "date_naissance": "1980-08-30"}), jour=JOUR)
    assert "mere" not in p["diagnostic_retraite"]["non_repris"]


# --- Les hypothèses


@pytest.mark.parametrize("valeurs", [COUPLE, RETRAITES])
def test_chaque_valeur_dit_son_hypothese_ou_qu_elle_n_en_a_pas(valeurs):
    for cle, champ, v in toutes_les_valeurs(preremplissage(fiche(valeurs), jour=JOUR)):
        assert "hypothese" in v and v["hypothese"] != "", (cle, champ)
        if v.get("note") and not v["note"].startswith(("Ils fixent", "domicile en métropole")):
            assert v["hypothese"], (cle, champ)


@pytest.mark.parametrize(("calculateur", "champ", "extrait"), [
    ("frais_notaire", "departement", "département du domicile"),
    ("impot_revenu", "domicile", "adresse actuelle"),
    ("diagnostic_retraite", "enfants_eleves", "tous les enfants"),
    ("diagnostic_succession", "enfants_communs", "couple"),
    ("rente_retraite", "age_depart", "âge légal"),
    ("credit", "revenus_mensuels", "aujourd'hui"),
    ("epargne", "duree_ans", "horizon"),
    ("diagnostic_succession", "capitaux_deces_client", "régime obligatoire"),
])
def test_une_hypothese_se_lit_en_clair(calculateur, champ, extrait):
    v = preremplissage(fiche(COUPLE), jour=JOUR)[calculateur]["valeurs"][champ]
    assert extrait in v["hypothese"]


def test_une_valeur_simplement_recopiee_n_a_pas_d_hypothese():
    impot = preremplissage(fiche(COUPLE), jour=JOUR)["impot_revenu"]["valeurs"]
    assert impot["revenu_imposable"]["hypothese"] is None


def test_un_revenu_recalcule_et_un_revenu_partiel_le_disent():
    sans = {k: v for k, v in COUPLE.items() if k != "revenu_imposable"}
    recalcule = preremplissage(fiche(sans), jour=JOUR)["impot_revenu"]["valeurs"]["revenu_imposable"]
    assert "recalculé" in recalcule["hypothese"]
    seul = {k: v for k, v in COUPLE.items() if k not in (
        "revenu_salaires_conjoint", "conjoint_statut_professionnel", "nombre_parts")}
    partiel = preremplissage(fiche(seul), jour=JOUR)["tableau_amortissement"]["valeurs"]["revenus_mensuels"]
    assert "conjoint n'est pas connu" in partiel["hypothese"]


def test_sans_nombre_total_les_seuls_enfants_a_charge_sont_comptes_et_c_est_dit():
    sans = {k: v for k, v in COUPLE.items() if k != "nombre_enfants"}
    v = preremplissage(fiche(sans), jour=JOUR)["diagnostic_succession"]["valeurs"]["enfants_communs"]
    assert v["valeur"] == 2 and "à charge" in v["hypothese"]


def test_moins_d_enfants_que_d_enfants_a_charge_alerte():
    p = preremplissage(fiche({**COUPLE, "nombre_enfants": 1}), jour=JOUR)
    for calculateur, champ in (("impot_revenu", "enfants"), ("diagnostic_retraite", "enfants_eleves")):
        assert "moins d'enfants" in p[calculateur]["valeurs"][champ]["alerte"]
    assert "alerte" not in p["impot_revenu"]["valeurs"]["nombre_parts"]
    assert "alerte" not in preremplissage(fiche(COUPLE), jour=JOUR)["impot_revenu"]["valeurs"]["enfants"]


@pytest.mark.parametrize("cle", ["revenu_salaires", "revenu_salaires_conjoint", "revenu_pensions",
                                 "revenu_pensions_conjoint"])
def test_le_montant_demande_est_le_net_imposable(cle):
    champ = CHAMPS_V1[cle]
    assert "imposables" in champ.libelle
    assert "avant la déduction de 10 %" in champ.aide and "brut" in champ.aide
