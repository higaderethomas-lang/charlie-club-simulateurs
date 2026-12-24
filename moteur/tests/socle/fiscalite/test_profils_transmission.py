from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage_succession import (
    donations_de_la_fiche,
    valeur_successorale_du_bien,
)
from calculateurs_charlie.fiscalite.assurance_vie_deces import ventiler_capitaux
from calculateurs_charlie.fiscalite.diagnostic_succession import (
    BORNE_INFERIEURE,
    NON_CHIFFRABLE,
    ContratAv,
    Foyer,
    Membre,
    PretAssure,
    diagnostiquer,
)
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 16)
CLAUSE_ENFANTS = "Mes enfants vivants ou représentés, à parts égales"


def _c(v):
    return {"valeur": v, "statut": "valide"}


def _profil_3(**en_plus) -> FicheClient:
    donations = [
        dict(donateur="personne_1", prenom=p, lien="enfant", date="2015-06-15",
             nature="donation_partage", reserve_usufruit=True, valeur=300_000, bien="Appartement, Paris 7e")
        for p in ("Anne", "Paul", "Marie")
    ] + [dict(donateur="personne_1", prenom="Anne", lien="enfant", date="2020-03-10",
              nature="don_manuel", valeur=100_000, bien="Somme d'argent")]
    fiche = {
        "personne_1": {"prenoms": _c("Hetty"), "nom_naissance": _c("GREEN"), "date_naissance": _c("1951-11-21")},
        "situation_familiale": {
            "situation_matrimoniale": _c("Veuve"),
            "nombre_enfants": _c(3),
            "enfants": [{"prenom": p, "date_naissance": d} for p, d in (
                ("Anne", "1976-03-14"), ("Paul", "1979-09-02"), ("Marie", "1983-01-25"))],
            "donations": donations,
        },
        "patrimoine_immobilier": [
            {"nature": "residence_principale", "adresse": "Nice", "valeur_estimee": 1_500_000, "statut": "valide"},
            {"nature": "locatif", "adresse": "Paris 7e", "valeur_estimee": 1_200_000,
             "mode_detention": "Usufruit", "statut": "valide"},
            {"nature": "locatif", "adresse": "Lyon", "valeur_estimee": 700_000, "statut": "valide"},
            {"nature": "locatif", "adresse": "Bordeaux", "valeur_estimee": 500_000, "statut": "valide"},
        ],
        "patrimoine_financier": [
            {"type": "compte_titres", "valeur": 3_500_000, "titulaire": "personne_1", "statut": "valide"},
            {"type": "pea", "valeur": 150_000, "titulaire": "personne_1", "statut": "valide"},
            {"type": "capitalisation", "valeur": 1_000_000, "titulaire": "personne_1", "statut": "valide"},
            {"type": "livret", "valeur": 100_000, "titulaire": "personne_1", "statut": "valide"},
            {"type": "assurance_vie", "intitule": "AV1", "date_ouverture": "1995-06-12", "valeur": 800_000,
             "total_versements": 450_000, "primes_avant_13_10_1998": 300_000, "primes_avant_70_ans": 150_000,
             "clause_beneficiaire": CLAUSE_ENFANTS, "titulaire": "personne_1", "statut": "valide"},
            {"type": "assurance_vie", "intitule": "AV2", "date_ouverture": "2023-02-15", "valeur": 330_000,
             "total_versements": 300_000, "primes_apres_70_ans": 300_000,
             "clause_beneficiaire": CLAUSE_ENFANTS, "titulaire": "personne_1", "statut": "valide"},
        ],
    }
    fiche.update(en_plus)
    return FicheClient.model_validate(fiche)


def _enfants(deces):
    gratifie = next(l for l in deces.lignes if l.qualite == "enfant_commun" and "rapportés" in l.droit)
    autres = next(l for l in deces.lignes if l.qualite == "enfant_commun" and "rapportés" not in l.droit)
    return gratifie, autres


def test_av_de_1995_les_primes_d_avant_1998_sont_hors_taxation():
    v = ventiler_capitaux(valeur=800_000, date_ouverture="1995-06-12", primes_avant_1998=300_000,
                          primes_avant_70=150_000, naissance_assure="1951-11-21")
    assert (round(v.capitaux_exoneres), round(v.capitaux_990i), v.primes_757b) == (533_333, 266_667, 0.0)
    assert "hors taxation" in v.periodes[0] and "990 I" in v.periodes[1]


def test_av_ouverte_apres_70_ans_les_primes_seules_au_757_b():
    v = ventiler_capitaux(valeur=330_000, date_ouverture="2023-02-15", primes_apres_70=300_000)
    assert (v.primes_757b, v.capitaux_757b, v.capitaux_990i) == (300_000, 330_000, 0.0)


def test_contrat_d_avant_1991_les_primes_d_apres_70_ans_restent_au_990_i():
    v = ventiler_capitaux(valeur=200_000, date_ouverture="1990-01-10", primes_avant_1998=50_000,
                          primes_apres_70=50_000)
    assert (v.capitaux_exoneres, v.capitaux_990i, v.primes_757b) == (100_000, 100_000, 0.0)


def test_sans_primes_par_periode_pas_de_ventilation():
    assert ventiler_capitaux(valeur=100_000, date_ouverture="2010-01-01") is None


def test_profil_3_au_moteur_plus_aucun_prelevement_990_i():
    client = Membre(
        age=74, propres=7_450_000, donations_par_enfant=180_000, donation_en_plus=100_000, enfants_gratifies=1,
        contrats_av=(
            ContratAv("enfants", 266_666.67, 0.0, "AV1", capitaux_exoneres=533_333.33),
            ContratAv("enfants", 0.0, 300_000, "AV2", capitaux_exoneres=30_000),
        ),
    )
    d = diagnostiquer(Foyer(statut="seul", client=client, enfants_communs=3, frais_funeraires=False)).principal.premier
    gratifie, autres = _enfants(d)
    assert (gratifie.droits_succession, autres.droits_succession) == (937_125, 957_125)
    assert gratifie.prelevement_990i == autres.prelevement_990i == 0
    assert autres.assurance_vie == 376_667


def test_une_nue_propriete_se_valorise_selon_l_age_de_l_usufruitier():
    fiche = _profil_3()
    bien = fiche.patrimoine_immobilier[1].model_copy(
        update={"mode_detention": "Nue-propriété", "date_naissance_usufruitier": "1950-01-01"}
    )
    # Usufruitier de 76 ans : usufruit 30 %, nue-propriété 70 % (art. 669).
    assert valeur_successorale_du_bien(fiche, bien, JOUR) == 840_000
    sans_age = bien.model_copy(update={"date_naissance_usufruitier": None})
    assert valeur_successorale_du_bien(fiche, sans_age, JOUR) is None
    assert valeur_successorale_du_bien(fiche, fiche.patrimoine_immobilier[1], JOUR) == 0.0


def _profil_1() -> Foyer:
    return Foyer(
        statut="marie",
        regime="communaute_legale",
        client=Membre(
            age=52, propres=34_950, enfants_autre_union=1,
            contrats_av=(
                ContratAv("conjoint_puis_enfants", 296_388, 0.0, "AV1"),
                ContratAv("enfants", 148_968, 0.0, "AV3"),
            ),
        ),
        conjoint=Membre(age=50, propres=22_950, contrats_av=(ContratAv("conjoint_puis_enfants", 250_000, 0.0, "AV2"),)),
        biens_communs=4_045_000 - 514_769,
        prets_assures=(PretAssure(514_769, 100, 100),),
        enfants_communs=2,
        donation_entre_epoux=True,
        option_conjoint="usufruit_total",
        residence_principale=1_400_000,
        dutreil_communs=1_000_000,
        frais_funeraires=False,
    )


def test_profil_1_premier_deces_de_monsieur_au_chiffre_de_reference():
    d = diagnostiquer(_profil_1()).principal.premier
    assert d.actif_successoral == 2_057_450
    enfants = [l for l in d.lignes if l.qualite in ("enfant_commun", "enfant_defunt")]
    assert {(l.qualite, l.nombre, l.recu, l.total_droits) for l in enfants} == {
        ("enfant_commun", 2, 274_327, 19_326), ("enfant_defunt", 1, 274_327, 19_326),
    }
    assert any("Dutreil" in r for r in d.regles)


def test_profil_1_premier_deces_de_madame_au_chiffre_de_reference():
    d = diagnostiquer(_profil_1()).ordre_inverse.premier
    ligne = next(l for l in d.lignes if l.qualite == "enfant_commun")
    assert (ligne.nombre, ligne.total_droits, d.droits) == (2, 54_717, 109_434)


def test_profil_1_options_du_conjoint_au_chiffre_de_reference():
    options = {o.premier.option_conjoint: o.premier.droits for o in diagnostiquer(_profil_1()).options}
    attendu = {"quart_pleine_propriete": 165_951, "usufruit_total": 57_979, "quotite_disponible_pp": 165_951,
               "quart_pp_trois_quarts_usufruit": 27_130}
    for option, droits in attendu.items():
        assert abs(options[option] - droits) <= 1, option


def test_profil_1_sans_les_prets_assures_la_masse_serait_amputee_des_dettes():
    sans = diagnostiquer(_profil_1().__class__(**{**_profil_1().__dict__, "prets_assures": ()}))
    assert sans.principal.premier.actif_successoral == 2_057_450 - round(514_769 / 2)


def test_un_bien_sans_valeur_fait_des_droits_un_minimum():
    f = Foyer(statut="seul", client=Membre(age=70, propres=900_000), enfants_communs=2,
              biens_sans_valeur=("locatif (Lyon)",))
    r = diagnostiquer(f)
    assert r.statut == BORNE_INFERIEURE
    assert r.droits_au_moins == r.principal.droits_total > 0
    assert r.droits_au_moins_par_heritier[0][1:3] == (2, 1)


def test_rien_de_valorise_reste_non_chiffrable():
    r = diagnostiquer(Foyer(statut="seul", enfants_communs=1, biens_sans_valeur=("résidence principale",)))
    assert r.statut == NON_CHIFFRABLE and r.droits_au_moins is None


def test_le_calculateur_est_prerempli_des_donations_et_de_l_union_des_enfants():
    from calculateurs_charlie.boite_a_outils.preremplissage import Preremplissage
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import preremplir_diagnostic

    p = Preremplissage()
    preremplir_diagnostic(_profil_3(), p, JOUR)
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert (v["donations_client_par_enfant"], v["donation_en_plus_client"], v["enfants_gratifies_client"]) == (
        180_000, 100_000, 1,
    )
    couple = FicheClient.model_validate({
        "personne_1": {"date_naissance": _c("1974-03-15")},
        "personne_2": {"date_naissance": _c("1976-06-20")},
        "situation_familiale": {
            "situation_matrimoniale": _c("Marié(e)"), "nombre_enfants": _c(3),
            "enfants": [{"prenom": "Max"}, {"prenom": "Zoé"}, {"prenom": "Sophie", "enfant_de": "personne_1"}],
        },
        "patrimoine_financier": [{"type": "livret", "valeur": 10_000, "titulaire": "commun", "statut": "valide"}],
    })
    p = Preremplissage()
    preremplir_diagnostic(couple, p, JOUR)
    assert (p.valeurs["enfants_communs"].valeur, p.valeurs["enfants_client_autre_union"].valeur) == (2, 1)


def _profil_1_avec_capitaux_deces() -> Foyer:
    from dataclasses import replace

    f = _profil_1()
    de_monsieur = (
        ContratAv("conjoint_puis_enfants", 0.0, 0.0, "Capital décès : régimes", capitaux_exoneres=4_009),
        ContratAv("conjoint_puis_enfants", 0.0, 0.0, "Capital décès : collectif", capitaux_exoneres=576_720),
        ContratAv("conjoint_puis_enfants", 4_200, 0.0, "Capital décès : individuel", capitaux_exoneres=495_800),
        ContratAv("conjoint_puis_enfants", 120_000, 0.0, "Capital décès : PER"),
    )
    de_madame = (
        ContratAv("conjoint_puis_enfants", 246_388, 0.0, "AV2"),
        ContratAv("conjoint_puis_enfants", 0.0, 0.0, "Capital décès : collectif", capitaux_exoneres=220_000),
        ContratAv("conjoint_puis_enfants", 0.0, 0.0, "Capital décès : régimes", capitaux_exoneres=4_009),
    )
    return replace(
        f,
        client=replace(f.client, contrats_av=f.client.contrats_av + de_monsieur),
        conjoint=replace(f.conjoint, contrats_av=de_madame),
    )


def test_profil_1_second_deces_de_madame_les_capitaux_recus_entrent_dans_sa_succession():
    r = diagnostiquer(_profil_1_avec_capitaux_deces())
    premier, second = r.principal.premier, r.principal.second
    assert premier.droits == 57_978
    assert premier.frais.total == 16_126
    assert second.actif_successoral == 3_532_891
    (enfants,) = [l for l in second.lignes if l.qualite == "enfant_commun"]
    assert enfants.nombre == 2 and enfants.prelevement_990i == 0
    assert enfants.droits_succession - 440_259 == 3_997
    assert any("aucune consommation" in h for h in r.hypotheses)


def test_profil_1_second_deces_de_monsieur_ordre_inverse():
    r = diagnostiquer(_profil_1_avec_capitaux_deces())
    second = r.ordre_inverse.second
    assert second.actif_successoral == 2_519_815
    lignes = [l for l in second.lignes if l.qualite in ("enfant_commun", "enfant_defunt")]
    assert sum(l.nombre for l in lignes) == 3
    for ligne in lignes:
        assert ligne.droits_succession - 125_789 == 1_654
        assert ligne.prelevement_990i == 7_470
        assert ligne.assurance_vie == round(1_646_085 / 3)
    assert sum(l.droits_succession * l.nombre for l in lignes) == 3 * (125_789 + 1_654)


def test_les_capitaux_deces_partagent_l_abattement_990_i_avec_l_assurance_vie():
    f = Foyer(statut="seul", enfants_communs=1, client=Membre(age=60, propres=10_000, contrats_av=(
        ContratAv("enfants", 100_000, 0.0, "AV"),
        ContratAv("enfants", 150_000, 0.0, "Capital décès : prévoyance"),
    )), frais_funeraires=False)
    (ligne,) = diagnostiquer(f).principal.premier.lignes
    assert ligne.prelevement_990i == 19_500


def _profil_3_valeurs_datees(historique):
    fiche = _profil_3()
    paris = fiche.patrimoine_immobilier[1].model_copy(update={"valeurs_datees": historique})
    dons = [d.model_copy(update={"valeur": None}) if d.nature == "donation_partage" else d
            for d in fiche.situation_familiale.donations]
    fiche.patrimoine_immobilier[1] = paris
    fiche.situation_familiale.donations = dons
    return fiche


def test_la_donation_se_valorise_a_l_historique_du_bien_au_jour_de_l_acte():
    fiche = _profil_3_valeurs_datees([{"date": "2015-06-15", "valeur": 900_000, "source": "saisie"}])
    partage = [d for d in donations_de_la_fiche(fiche, JOUR) if d.nature == "donation_partage"]
    assert [(d.valeur, d.valeur_fiscale, d.droits, d.origine_valeur) for d in partage] == [
        (300_000, 180_000, 14_194, "historique")] * 3


def test_sans_valeur_du_bien_au_jour_de_l_acte_la_valeur_saisie_reste_et_se_dit():
    fiche = _profil_3_valeurs_datees([{"date": "2018-01-01", "valeur": 1_000_000, "source": "saisie"}])
    partage = [d for d in donations_de_la_fiche(fiche, JOUR) if d.nature == "donation_partage"]
    assert all(d.valeur is None and d.origine_valeur == "saisie" for d in partage)
    assert "valeur déclarée de la donation est retenue" in partage[0].note
