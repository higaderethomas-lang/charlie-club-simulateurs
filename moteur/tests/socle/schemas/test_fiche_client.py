from calculateurs_charlie.schemas.fiche_client import FicheClient, RecueilDeclaratif


def test_une_fiche_vide_se_construit():
    fiche = FicheClient()
    assert fiche.personne_1 is not None
    assert fiche.recueil_declaratif is not None


def test_le_questionnaire_est_un_dictionnaire_libre():
    recueil = RecueilDeclaratif()
    assert recueil.questionnaire_profil_risque == {}
    recueil2 = RecueilDeclaratif(questionnaire_profil_risque={"q1": "code_a"})
    assert recueil2.questionnaire_profil_risque == {"q1": "code_a"}


def test_les_libelles_seuls_se_replient_en_lignes():
    from calculateurs_charlie.schemas.fiche_client import RecueilDeclaratif

    recueil = RecueilDeclaratif(objectifs=["Préparer ma retraite", "Transmettre"])
    assert [(l.libelle, l.horizon, l.montant) for l in recueil.objectifs_detail] == [
        ("Préparer ma retraite", None, None),
        ("Transmettre", None, None),
    ]


def test_les_lignes_font_foi_et_les_libelles_en_sont_le_miroir():
    from calculateurs_charlie.schemas.fiche_client import ObjectifClient, RecueilDeclaratif

    recueil = RecueilDeclaratif(objectifs_detail=[
        ObjectifClient(libelle="Acheter", horizon="Moins de 3 ans", montant=80000.0),
    ])
    assert recueil.objectifs == ["Acheter"]


def test_les_lignes_l_emportent_sur_des_libelles_perimes():
    from calculateurs_charlie.schemas.fiche_client import ObjectifClient, RecueilDeclaratif

    recueil = RecueilDeclaratif(
        objectifs=["Ancien libellé"],
        objectifs_detail=[ObjectifClient(libelle="Nouveau")],
    )
    assert recueil.objectifs == ["Nouveau"]


def test_un_objectif_sans_libelle_n_entre_pas():
    from calculateurs_charlie.schemas.fiche_client import ObjectifClient, RecueilDeclaratif

    recueil = RecueilDeclaratif(objectifs_detail=[
        ObjectifClient(libelle="   "), ObjectifClient(libelle="Transmettre"),
    ])
    assert recueil.objectifs == ["Transmettre"]
    assert [l.libelle for l in recueil.objectifs_detail] == ["Transmettre"]


def test_les_deux_formes_ont_toujours_la_meme_longueur():
    from calculateurs_charlie.schemas.fiche_client import ObjectifClient, RecueilDeclaratif

    recueil = RecueilDeclaratif(objectifs_detail=[
        ObjectifClient(libelle="Préparer la retraite", horizon="15 ans", montant=250000.0),
        ObjectifClient(libelle="", horizon="", montant=None),
        ObjectifClient(libelle="Acheter", horizon="n'importe quoi", montant=5000.0),
        ObjectifClient(libelle="Préparer la retraite", horizon="15 ans", montant=250000.0),
    ])
    assert len(recueil.objectifs) == len(recueil.objectifs_detail)
    assert recueil.objectifs.count("Préparer la retraite") == 2


def test_un_montant_d_objectif_negatif_est_refuse():
    import pytest
    from pydantic import ValidationError

    from calculateurs_charlie.schemas.fiche_client import ObjectifClient

    with pytest.raises(ValidationError):
        ObjectifClient(libelle="Acheter", montant=-5000.0)
    assert ObjectifClient(libelle="Acheter", montant=0).montant == 0


def test_une_ligne_de_patrimoine_entierement_vide_ne_reste_pas():
    from calculateurs_charlie.schemas.fiche_client import AvoirFinancier, FicheClient

    fiche = FicheClient(patrimoine_financier=[
        AvoirFinancier(),
        AvoirFinancier(type="pea", etablissement="Banque Exemple", valeur=50000.0),
    ])

    assert [a.type for a in fiche.patrimoine_financier] == ["pea"]


def test_une_ligne_ne_portant_que_ses_defauts_est_vide():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    fiche = FicheClient.model_validate({"patrimoine_financier": [{}, {"type": "autre"}]})

    assert fiche.patrimoine_financier == []


def test_un_seul_champ_suffit_a_faire_une_ligne():
    from calculateurs_charlie.schemas.fiche_client import AvoirFinancier, BienImmobilier, Credit, FicheClient

    fiche = FicheClient(
        patrimoine_financier=[AvoirFinancier(etablissement="Banque Exemple")],
        patrimoine_immobilier=[BienImmobilier(nature="residence_principale")],
        passif=[Credit(preteur="CIC")],
    )

    assert len(fiche.patrimoine_financier) == 1
    assert len(fiche.patrimoine_immobilier) == 1
    assert len(fiche.passif) == 1


def test_les_six_listes_sont_couvertes():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    fiche = FicheClient.model_validate({
        "patrimoine_financier": [{}], "patrimoine_immobilier": [{}], "passif": [{}],
        "couvertures": [{}], "societes": [{}], "flux_recurrents": [{}],
    })

    assert fiche.patrimoine_financier == []
    assert fiche.patrimoine_immobilier == []
    assert fiche.passif == []
    assert fiche.couvertures == []
    assert fiche.societes == []
    assert fiche.flux_recurrents == []


import pytest

from calculateurs_charlie.schemas.commun import Source, ValeurEcartee
from calculateurs_charlie.schemas.fiche_client import Identite


def _tel(brut: str | None) -> str | None:
    return Identite(telephone={"valeur": brut}).telephone.valeur


@pytest.mark.parametrize(
    "brut",
    ["06.12.34.56.78", "06 12 34 56 78", "06-12-34-56-78", "  06.12.34.56.78  ", "0612345678"],
)
def test_le_numero_sort_colle_quelle_que_soit_sa_ponctuation(brut):
    assert _tel(brut) == "0612345678"


def test_l_indicatif_international_survit_au_nettoyage():
    assert _tel("+33 6 12 34 56 78") == "+33612345678"


def test_l_espace_insecable_d_un_copier_coller_tombe_aussi():
    assert _tel("06 12 34 56 78") == "0612345678"


@pytest.mark.parametrize(
    "brut",
    ["06 12 34 56 78 (bureau)", "demander a l'accueil", "06 12 34 56 78 ou 01 23 45 67 89"],
)
def test_ce_qui_n_est_pas_un_numero_revient_intact(brut):
    assert _tel(brut) == brut


def test_un_numero_absent_reste_absent():
    assert _tel(None) is None
    assert Identite().telephone.valeur is None


def _naiss(lieu: str | None, cp: str | None = None) -> Identite:
    donnees: dict = {"lieu_naissance": {"valeur": lieu}}
    if cp is not None:
        donnees["code_postal_naissance"] = {"valeur": cp}
    return Identite(**donnees)


def test_le_code_postal_sort_du_champ_libre():
    ident = _naiss("BORDEAUX (33000)")
    assert ident.lieu_naissance.valeur == "BORDEAUX"
    assert ident.code_postal_naissance.valeur == "33000"
    assert ident.lieu_naissance_complet() == "Bordeaux"


def test_un_departement_devient_le_code_postal_complete():
    ident = _naiss("FORT-DE-FRANCE (972)")
    assert ident.lieu_naissance.valeur == "FORT-DE-FRANCE"
    assert ident.code_postal_naissance.valeur == "97200"


def test_la_base_officielle_precise_le_departement_derive():
    ident = _naiss("SALLANCHES (74)")
    assert ident.lieu_naissance.valeur == "SALLANCHES"
    assert ident.code_postal_naissance.valeur == "74700"
    assert ident.lieu_naissance_complet() == "Sallanches"


def test_un_departement_d_outre_mer_est_precise_lui_aussi():
    ident = _naiss("POINTE-A-PITRE (971)")
    assert ident.lieu_naissance.valeur == "POINTE-A-PITRE"
    assert ident.code_postal_naissance.valeur == "97110"


def test_le_lieu_de_naissance_s_ecrit_commune_pays():
    ident = _naiss("Thones, FRANCE")
    assert ident.lieu_naissance.valeur == "Thones (FRANCE)"
    assert ident.code_postal_naissance.valeur == "74230"
    assert ident.lieu_naissance_complet() == "Thones (France)"
    etranger = _naiss("Berne, Suisse")
    assert etranger.lieu_naissance.valeur == "Berne (Suisse)"
    assert etranger.code_postal_naissance.valeur is None
    assert etranger.lieu_naissance_complet() == "Berne (Suisse)"


def test_le_pays_survit_au_decoupage_du_departement():
    ident = _naiss("SALLANCHES (74), FRANCE")
    assert ident.lieu_naissance.valeur == "SALLANCHES (FRANCE)"
    assert ident.code_postal_naissance.valeur == "74700"


def test_le_departement_reste_le_repli_quand_la_commune_est_inconnue():
    ident = _naiss("VILLENEUVE-SUR-TRUC (74)")
    assert ident.code_postal_naissance.valeur == "74000"


def test_la_commune_seule_suffit():
    assert _naiss("Sallanches").code_postal_naissance.valeur == "74700"
    assert _naiss("Lomme").code_postal_naissance.valeur == "59160"


def test_une_commune_homonyme_ou_inconnue_laisse_la_case_vide():
    assert _naiss("Paris").code_postal_naissance.valeur is None
    assert _naiss("Nullepart-sur-Mer").code_postal_naissance.valeur is None
    assert _naiss("Paris 12e").code_postal_naissance.valeur == "75012"


def test_un_code_postal_sans_parentheses_en_fin_de_lieu_se_range_aussi():
    ident = _naiss("SALLANCHES 74700")
    assert ident.lieu_naissance.valeur == "SALLANCHES"
    assert ident.code_postal_naissance.valeur == "74700"


@pytest.mark.parametrize("lieu", ["AJACCIO (2A)"])
def test_ce_qui_n_est_pas_un_departement_plausible_reste_dans_la_chaine(lieu):
    ident = _naiss(lieu)
    assert ident.lieu_naissance.valeur == lieu
    assert ident.code_postal_naissance.valeur == "20000"


def test_le_code_des_naissances_a_l_etranger_sort_de_la_chaine():
    ident = _naiss("NULLEPART (99)")
    assert ident.lieu_naissance.valeur == "NULLEPART"
    assert ident.code_postal_naissance.valeur is None


def test_un_departement_n_ecrase_pas_une_valeur_posee():
    ident = _naiss("SALLANCHES (74)", cp="74700")
    assert ident.lieu_naissance.valeur == "SALLANCHES"
    assert ident.code_postal_naissance.valeur == "74700"


def test_une_valeur_deja_posee_garde_la_main():
    ident = _naiss("BORDEAUX (33000)", cp="33800")
    assert ident.code_postal_naissance.valeur == "33800"


def test_le_decoupage_est_idempotent():
    une_fois = _naiss("BORDEAUX (33000)")
    deux_fois = Identite(**une_fois.model_dump())
    assert deux_fois.lieu_naissance.valeur == "BORDEAUX"
    assert deux_fois.code_postal_naissance.valeur == "33000"


def test_le_decoupage_d_un_departement_est_idempotent_aussi():
    une_fois = _naiss("SALLANCHES (74)")
    deux_fois = Identite(**une_fois.model_dump())
    assert deux_fois.lieu_naissance.valeur == "SALLANCHES"
    assert deux_fois.code_postal_naissance.valeur == "74700"


@pytest.mark.parametrize("lieu", ["Lyon", "Lyon (France)", "Genève (Suisse)", "(75015)"])
def test_ce_qui_n_a_pas_de_code_postal_reste_intact(lieu):
    ident = _naiss(lieu)
    assert ident.lieu_naissance.valeur == lieu
    assert ident.code_postal_naissance.valeur is None


def test_le_lieu_complet_n_ecrit_jamais_de_parentheses_vides():
    assert _naiss("Lyon").lieu_naissance_complet() == "Lyon"
    assert _naiss(None).lieu_naissance_complet() == ""
    assert _naiss(None).lieu_naissance_complet("Non renseigné") == "Non renseigné"


def _adresse_avec_concurrentes(retenue, concurrentes=(), ecartees=()):
    from calculateurs_charlie.schemas.commun import ChampExtrait, ValeurEcartee

    return Identite(
        adresse=ChampExtrait(
            valeur=retenue,
            valeurs_en_conflit=list(concurrentes),
            sources_en_conflit=[
                ValeurEcartee(valeur=v, origine="justificatif de domicile")
                for v in concurrentes
            ],
            valeurs_ecartees=[
                ValeurEcartee(valeur=v, origine="avis d'imposition") for v in ecartees
            ],
        )
    )


def test_la_meme_adresse_ecrite_en_entier_n_est_pas_un_conflit():
    ident = _adresse_avec_concurrentes(
        "17 ALLEE DES CERISIERS 21200 BEAUNE",
        concurrentes=["17 ALLEE DES CERISIERS 21200 BEAUNE"],
        ecartees=["17 allee des Cerisiers, 21200 Beaune"],
    )
    assert ident.adresse.valeur == "17 ALLEE DES CERISIERS"
    assert ident.code_postal.valeur == "21200"
    assert ident.ville.valeur == "BEAUNE"
    assert ident.adresse.valeurs_en_conflit == []
    assert ident.adresse.sources_en_conflit == []
    assert ident.adresse.valeurs_ecartees == []


def test_l_arrondissement_cite_decoupe_la_voie_le_code_postal_et_la_ville():
    ident = Identite(adresse={"valeur": "25 rue Garibaldi, 3e arrondissement, Lyon"})
    assert ident.adresse.valeur == "25 rue Garibaldi"
    assert ident.code_postal.valeur == "69003"
    assert ident.ville.valeur == "Lyon"


def test_l_arrondissement_cite_dans_l_autre_sens_fonctionne_aussi():
    ident = Identite(adresse={"valeur": "25 rue Garibaldi, Lyon 3e arrondissement"})
    assert ident.adresse.valeur == "25 rue Garibaldi"
    assert ident.code_postal.valeur == "69003"
    assert ident.ville.valeur == "Lyon"


def test_une_adresse_qui_redit_la_meme_voie_avec_son_arrondissement_ne_reste_pas_concurrente():
    ident = _adresse_avec_concurrentes(
        "25 rue Garibaldi", concurrentes=["25 rue Garibaldi, 3e arrondissement, Lyon"],
    )
    assert ident.adresse.valeur == "25 rue Garibaldi"
    assert ident.adresse.valeurs_en_conflit == []


def test_une_vraie_divergence_reste_entiere_avec_sa_piece():
    ident = _adresse_avec_concurrentes(
        "17 ALLEE DES CERISIERS 21200 BEAUNE",
        concurrentes=["12 rue Victor Hugo, 69002 Lyon"],
    )
    assert ident.adresse.valeurs_en_conflit == ["12 rue Victor Hugo, 69002 Lyon"]
    assert [s.origine for s in ident.adresse.sources_en_conflit] == [
        "justificatif de domicile"
    ]


def test_la_voie_seule_deja_rangee_ne_se_repropose_pas():
    ident = _adresse_avec_concurrentes(
        "17 ALLEE DES CERISIERS 21200 BEAUNE",
        concurrentes=["17 allee des Cerisiers"],
    )
    assert ident.adresse.valeurs_en_conflit == []


def test_une_purge_qui_vide_tout_referme_le_statut_en_valide_sans_source():
    p = Identite()
    p.adresse.valeur, p.code_postal.valeur, p.ville.valeur = "27 cours de l'Intendance", "33000", "Bordeaux"
    p.adresse.statut = "conflit"
    p.adresse.valeurs_en_conflit = ["27 cours de l'Intendance, 33000 Bordeaux"]
    p.adresse.sources_en_conflit = [
        ValeurEcartee(valeur="27 cours de l'Intendance, 33000 Bordeaux", origine="Justificatif de domicile")
    ]
    p = Identite.model_validate(p.model_dump())
    assert p.adresse.valeurs_en_conflit == [] and p.adresse.sources_en_conflit == []
    assert p.adresse.statut == "valide"


def test_une_purge_qui_vide_tout_referme_le_statut_en_extrait_avec_source():
    p = Identite()
    p.adresse.valeur, p.code_postal.valeur, p.ville.valeur = "27 cours de l'Intendance", "33000", "Bordeaux"
    p.adresse.statut = "conflit"
    p.adresse.source = Source(document_id="j1", type_piece="justificatif_domicile", date_piece=None)
    p.adresse.valeurs_en_conflit = ["27 cours de l'Intendance, 33000 Bordeaux"]
    p.adresse.sources_en_conflit = [
        ValeurEcartee(valeur="27 cours de l'Intendance, 33000 Bordeaux", origine="Justificatif de domicile")
    ]
    p = Identite.model_validate(p.model_dump())
    assert p.adresse.valeurs_en_conflit == [] and p.adresse.sources_en_conflit == []
    assert p.adresse.statut == "extrait"


def test_une_purge_partielle_laisse_le_conflit_ouvert():
    p = Identite()
    p.adresse.valeur, p.code_postal.valeur, p.ville.valeur = "27 cours de l'Intendance", "33000", "Bordeaux"
    p.adresse.statut = "conflit"
    p.adresse.valeurs_en_conflit = [
        "27 cours de l'Intendance, 33000 Bordeaux",
        "12 rue Victor Hugo, 69002 Lyon",
    ]
    p.adresse.sources_en_conflit = [
        ValeurEcartee(valeur="27 cours de l'Intendance, 33000 Bordeaux", origine="Justificatif de domicile"),
        ValeurEcartee(valeur="12 rue Victor Hugo, 69002 Lyon", origine="Avis d'imposition"),
    ]
    p = Identite.model_validate(p.model_dump())
    assert p.adresse.valeurs_en_conflit == ["12 rue Victor Hugo, 69002 Lyon"]
    assert [s.valeur for s in p.adresse.sources_en_conflit] == ["12 rue Victor Hugo, 69002 Lyon"]
    assert p.adresse.statut == "conflit"


def test_une_purge_qui_vide_le_conflit_referme_le_statut_malgre_une_ecartee():
    p = Identite()
    p.adresse.valeur, p.code_postal.valeur, p.ville.valeur = "27 cours de l'Intendance", "33000", "Bordeaux"
    p.adresse.statut = "conflit"
    p.adresse.valeurs_en_conflit = ["27 cours de l'Intendance, 33000 Bordeaux"]
    p.adresse.sources_en_conflit = [
        ValeurEcartee(valeur="27 cours de l'Intendance, 33000 Bordeaux", origine="Justificatif de domicile")
    ]
    p.adresse.valeurs_ecartees = [
        ValeurEcartee(valeur="5 rue Voltaire, 44000 Nantes", origine="Pièce d'identité")
    ]
    p = Identite.model_validate(p.model_dump())
    assert p.adresse.valeurs_en_conflit == [] and p.adresse.sources_en_conflit == []
    assert len(p.adresse.valeurs_ecartees) == 1
    assert p.adresse.statut == "valide"


def test_un_numero_de_voie_different_reste_un_ecart():
    ident = _adresse_avec_concurrentes(
        "17 ALLEE DES CERISIERS 21200 BEAUNE",
        concurrentes=["19 ALLEE DES CERISIERS 21200 BEAUNE"],
    )
    assert ident.adresse.valeurs_en_conflit == [
        "19 ALLEE DES CERISIERS 21200 BEAUNE"
    ]


def _naiss_cp(lieu, cp=None):
    from calculateurs_charlie.schemas.commun import ChampExtrait

    return Identite(
        lieu_naissance=ChampExtrait(valeur=lieu),
        code_postal_naissance=ChampExtrait(valeur=cp),
    )


def test_la_base_des_communes_ne_fait_pas_sortir_du_departement_lu():
    ident = _naiss_cp("FRANCOIS (972)")
    assert ident.lieu_naissance.valeur == "FRANCOIS"
    assert ident.code_postal_naissance.valeur == "97200"


def test_la_commune_du_bon_departement_garde_la_main():
    assert _naiss_cp("LE FRANCOIS (972)").code_postal_naissance.valeur == "97240"
    assert _naiss_cp("SALLANCHES (74)").code_postal_naissance.valeur == "74700"


def test_un_code_postal_de_naissance_a_trois_chiffres_est_un_departement():
    assert _naiss_cp("FRANCOIS", "972").code_postal_naissance.valeur == "97200"
    assert _naiss_cp("LE FRANCOIS", "972").code_postal_naissance.valeur == "97240"
    assert _naiss_cp("SALLANCHES", "74").code_postal_naissance.valeur == "74700"


def test_ce_qui_n_est_pas_un_departement_plausible_reste_intact():
    assert _naiss_cp("VILLE INCONNUE", "99").code_postal_naissance.valeur == "99"
    assert _naiss_cp("LYON", "69123").code_postal_naissance.valeur == "69123"


def test_un_code_postal_de_naissance_d_un_autre_departement_que_la_commune_se_corrige():
    from calculateurs_charlie.schemas.fiche_client import Identite

    crm = {"document_id": "o2s"}
    piece = {"document_id": "piece-identite-1", "type_piece": "piece_identite"}
    ident = Identite(**{
        "lieu_naissance": {"valeur": "Sallanches (France)", "statut": "extrait", "source": piece},
        "code_postal_naissance": {"valeur": "13130", "statut": "extrait", "source": crm},
    })
    cp = ident.code_postal_naissance
    assert cp.valeur == "74700"
    assert cp.source.document_id == piece["document_id"]
    assert [e.valeur for e in cp.valeurs_ecartees] == ["13130"]
    assert cp.valeurs_ecartees[0].origine == "logiciel client"

    saisi = Identite(**{
        "lieu_naissance": {"valeur": "Sallanches", "statut": "extrait", "source": piece},
        "code_postal_naissance": {"valeur": "13130", "statut": "corrige"},
    })
    assert saisi.code_postal_naissance.valeur == "13130"
    refuse = Identite(**{
        "lieu_naissance": {"valeur": "Sallanches", "statut": "extrait", "source": piece},
        "code_postal_naissance": {"valeur": "13130", "statut": "extrait", "source": crm, "valeurs_refusees": ["74700"]},
    })
    assert refuse.code_postal_naissance.valeur == "13130"
    assert _naiss_cp("Evry", "91000").code_postal_naissance.valeur == "91000"
    assert _naiss_cp("Sallanches", "74000").code_postal_naissance.valeur == "74000"


def test_un_nombre_d_enfants_negatif_est_refuse():
    import pytest

    from calculateurs_charlie.schemas.fiche_client import SituationFamiliale

    with pytest.raises(ValueError, match="ne peut pas etre negatif"):
        SituationFamiliale(**{"nombre_enfants": {"valeur": -1}})

    assert SituationFamiliale(**{"nombre_enfants": {"valeur": 0}}).nombre_enfants.valeur == 0
    assert SituationFamiliale(**{"nombre_enfants": {"valeur": 4}}).nombre_enfants.valeur == 4
    assert SituationFamiliale().nombre_enfants.valeur is None


def test_le_pays_de_sa_case_complete_la_commune_sans_se_doubler():
    from calculateurs_charlie.schemas.commun import ChampExtrait

    ident = _naiss("Thones", "74230")
    ident.pays_naissance = ChampExtrait(valeur="France")
    assert ident.lieu_naissance_complet() == "Thones (France)"
    deja = _naiss("Thones, FRANCE")
    deja.pays_naissance = ChampExtrait(valeur="FRANCE")
    assert deja.lieu_naissance_complet() == "Thones (France)"


def test_une_fiche_relue_referme_la_fausse_contradiction_de_lieu():
    ident = Identite.model_validate({
        "lieu_naissance": {
            "valeur": "Rouen (France)", "statut": "conflit",
            "source": {"document_id": "cni-1"},
            "valeurs_en_conflit": ["ROUEN"],
            "sources_en_conflit": [{"valeur": "ROUEN", "origine": "logiciel client"}],
            "valeurs_ecartees": [
                {"valeur": "rouen, france", "origine": "rendez-vous"},
                {"valeur": "Rouen-sur-Bresle", "origine": "avis d'imposition"},
            ],
        },
    })
    champ = ident.lieu_naissance
    assert champ.valeur == "Rouen (France)"
    assert champ.valeurs_en_conflit == [] and champ.sources_en_conflit == []
    assert [e.valeur for e in champ.valeurs_ecartees] == ["Rouen-sur-Bresle"]
    assert champ.statut == "extrait"


def test_une_vraie_contradiction_de_lieu_reste_a_arbitrer():
    ident = Identite.model_validate({
        "lieu_naissance": {
            "valeur": "Rouen (France)", "statut": "conflit",
            "source": {"document_id": "cni-1"},
            "valeurs_en_conflit": ["Rouen-sur-Bresle"],
        },
    })
    assert ident.lieu_naissance.valeurs_en_conflit == ["Rouen-sur-Bresle"]
    assert ident.lieu_naissance.statut == "conflit"


def test_un_montant_de_societe_tape_avec_des_espaces_de_milliers_est_lu():
    from calculateurs_charlie.schemas.fiche_client import Societe

    assert Societe(tresorerie="3 063 163").tresorerie == 3063163.0
    assert Societe(tresorerie="3 063 163").tresorerie == 3063163.0
    assert Societe(capitaux_propres="78 070 936 €").capitaux_propres == 78070936.0
    assert Societe(dettes_financieres="5 125,00").dettes_financieres == 5125.0


def test_un_montant_de_societe_sans_separateur_est_lu():
    from calculateurs_charlie.schemas.fiche_client import Societe

    assert Societe(tresorerie=3063163.0).tresorerie == 3063163.0
    assert Societe(tresorerie="3063163").tresorerie == 3063163.0
    assert Societe(tresorerie=None).tresorerie is None


def test_un_montant_de_societe_qui_n_est_pas_un_nombre_reste_refuse():
    import pytest
    from pydantic import ValidationError

    from calculateurs_charlie.schemas.fiche_client import Societe

    with pytest.raises(ValidationError):
        Societe(tresorerie="abc")
    with pytest.raises(ValidationError):
        Societe(tresorerie="")


def test_un_associe_porte_ppe_et_us_person():
    from calculateurs_charlie.schemas.fiche_client import Associe

    vide = Associe(nom="GRAHAM Benjamin")
    assert vide.personne_politiquement_exposee.valeur is None
    assert vide.personne_politiquement_exposee.statut == "manquant"
    assert vide.us_person.valeur is None and vide.ppe_precision.valeur is None
    declare = Associe.model_validate({
        "nom": "GRAHAM Benjamin",
        "personne_politiquement_exposee": {"valeur": True, "statut": "corrige"},
        "ppe_precision": {"valeur": "Maire", "statut": "corrige"},
    })
    assert declare.personne_politiquement_exposee.valeur is True
    assert declare.ppe_precision.valeur == "Maire"


def test_la_us_person_d_un_associe_se_deduit_de_sa_nationalite_et_de_sa_residence():
    from calculateurs_charlie.schemas.fiche_client import Associe

    americain = Associe(nom="GRAHAM Benjamin", nationalite="Américaine")
    assert americain.us_person.valeur is True
    assert americain.us_person.statut == "extrait"
    assert americain.us_person.source.document_id == "derivation"
    assert americain.us_person.preuve.origine == "déduit de la nationalité"
    residant = Associe(nom="GRAHAM Benjamin", nationalite="Française", pays_residence="États-Unis")
    assert residant.us_person.valeur is True
    assert residant.us_person.preuve.origine == "déduit de la résidence"
    francais = Associe(nom="GRAHAM Benjamin", nationalite="Française", pays_residence="France")
    assert francais.us_person.valeur is False and francais.us_person.source.document_id == "derivation"
    assert Associe(nom="GRAHAM Benjamin", pays_residence="France").us_person.valeur is None
    relu = Associe.model_validate({**francais.model_dump(), "nationalite": "Américaine"})
    assert relu.us_person.valeur is True
    assert Associe.model_validate({**francais.model_dump(), "nationalite": None}).us_person.valeur is None
    repondu = Associe.model_validate({
        **americain.model_dump(), "us_person": {**americain.us_person.model_dump(), "valeur": False, "statut": "corrige"},
    })
    assert repondu.us_person.valeur is False and repondu.us_person.statut == "corrige"


def test_us_person_deduite_lit_les_ecritures_d_un_registre():
    from calculateurs_charlie.personne_morale import us_person_deduite

    assert us_person_deduite("AMERICAINE", None) is True
    assert us_person_deduite("Française, américaine", None) is True
    assert us_person_deduite("United States", None) is True
    assert us_person_deduite(None, "1 Main Street, Boston, USA") is True
    assert us_person_deduite("Russe", "Royaume-Uni") is False
    assert us_person_deduite("Française", None) is False
    assert us_person_deduite(None, "France") is None
    assert us_person_deduite(None, None) is None


def test_l_origine_des_fonds_par_defaut_suit_les_revenus_de_la_fiche():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    def origine(revenus=None, lcbft=None, statut=None):
        donnees = {"revenus": {k: {"valeur": v} for k, v in (revenus or {}).items()}}
        if lcbft:
            donnees["lcbft"] = lcbft
        if statut:
            donnees["situation_professionnelle_1"] = {"statut": {"valeur": statut}}
        champ = FicheClient.model_validate(donnees).lcbft.origine_des_fonds
        return champ.valeur, champ.statut

    avis = {"revenu_fiscal_reference": 48000}
    assert origine({**avis, "pensions_retraites": 9513, "revenus_capitaux_mobiliers": 4265, "plus_values": 1095}) == (
        "Pensions de retraite, Dividendes et revenus du capital, Épargne constituée", "defaut")
    assert origine(statut="Retraité")[0] == "Pensions de retraite, Épargne constituée"
    assert origine({"salaires_personne_1": 52000})[0] == "Revenus d'activité, Épargne constituée"
    assert origine({**avis, "revenus_capitaux_mobiliers": 80000, "salaires_personne_1": 20000})[0] == (
        "Dividendes et revenus du capital, Revenus d'activité, Épargne constituée")
    assert origine({**avis, "bic_bnc_ba": 185000, "revenus_fonciers": 24500})[0] == (
        "Revenus d'activité, Revenus fonciers (loyers), Épargne constituée")
    assert origine({**avis, "bic_bnc_ba": 185000, "revenus_capitaux_mobiliers": 900})[0] == (
        "Revenus d'activité, Épargne constituée")
    assert origine({**avis, "revenus_fonciers": 60000, "salaires_personne_1": 20000})[0] == (
        "Revenus fonciers (loyers), Revenus d'activité, Épargne constituée")
    assert origine()[0] == "Revenus d'activité, Épargne constituée"
    assert origine({"pensions_retraites": 9513}, {"origine_des_fonds": {"valeur": "Succession", "statut": "valide"}}) == (
        "Succession", "valide")


def test_l_origine_des_fonds_par_defaut_d_une_societe_est_celle_d_une_societe():
    from calculateurs_charlie.schemas.fiche_client import ORIGINE_DES_FONDS_SOCIETE, FicheClient

    champ = FicheClient.model_validate({"personne_morale": {}}).lcbft.origine_des_fonds
    assert (champ.valeur, champ.statut) == (ORIGINE_DES_FONDS_SOCIETE, "defaut")
    donne = {"personne_morale": {}, "lcbft": {"origine_des_fonds": {"valeur": "Emprunt", "statut": "valide"}}}
    assert FicheClient.model_validate(donne).lcbft.origine_des_fonds.valeur == "Emprunt"


def test_origine_des_fonds_un_revenu_inconnu_n_est_pas_zero():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    def origine(revenus=None, statut=None):
        donnees = {"revenus": {k: {"valeur": v} for k, v in (revenus or {}).items()}}
        if statut:
            donnees["situation_professionnelle_1"] = {"statut": {"valeur": statut}}
        return FicheClient.model_validate(donnees).lcbft.origine_des_fonds.valeur

    assert origine({"pensions_retraites": 8562}) == "Revenus d'activité, Pensions de retraite, Épargne constituée"
    assert origine({"revenus_capitaux_mobiliers": 80000, "salaires_personne_1": 20000}) == (
        "Revenus d'activité, Dividendes et revenus du capital, Épargne constituée")
    assert origine({"pensions_retraites": 8562}, statut="Retraité(e)") == "Pensions de retraite, Épargne constituée"
    assert origine({"pensions_retraites": 8562, "salaires_personne_1": 12000}, statut="Retraité(e)") == (
        "Revenus d'activité, Pensions de retraite, Épargne constituée")
    assert origine({"pensions_retraites": 8562, "revenu_fiscal_reference": 7706}) == (
        "Pensions de retraite, Épargne constituée")


def test_l_origine_des_fonds_proposee_lit_la_profession_et_reste_une_proposition():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    def fiche(pro, lcbft=None):
        donnees = {"situation_professionnelle_1": pro}
        if lcbft:
            donnees["lcbft"] = lcbft
        return FicheClient.model_validate(donnees).lcbft.origine_des_fonds

    retraite = fiche({"profession": {"valeur": "Retraité de l'enseignement"}})
    assert (retraite.valeur, retraite.statut) == ("Pensions de retraite, Épargne constituée", "defaut")
    assert fiche({"ancienne_profession": {"valeur": "Notaire"}}).valeur == "Pensions de retraite, Épargne constituée"
    saisie = fiche(
        {"profession": {"valeur": "Retraité"}},
        {"origine_des_fonds": {"valeur": "Cession d'entreprise", "statut": "corrige"}},
    )
    assert (saisie.valeur, saisie.statut) == ("Cession d'entreprise", "corrige")


def test_sans_activite_professionnelle_sans_revenu_n_a_pas_les_defauts_d_un_actif():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    donnees = {"situation_professionnelle_1": {"statut": {"valeur": "Sans activité professionnelle"}}}
    fiche = FicheClient.model_validate(donnees)
    fonds, patrimoine = fiche.lcbft.origine_des_fonds, fiche.lcbft.origine_du_patrimoine
    assert (fonds.valeur, fonds.statut) == ("Épargne constituée", "defaut")
    assert (patrimoine.valeur, patrimoine.statut) == ("Épargne constituée", "defaut")
    donnees_avec_salaire = {**donnees, "revenus": {"salaires_personne_1": {"valeur": 100}}}
    fiche_active = FicheClient.model_validate(donnees_avec_salaire)
    assert fiche_active.lcbft.origine_des_fonds.valeur == "Revenus d'activité, Épargne constituée"
    assert fiche_active.lcbft.origine_du_patrimoine.valeur == "Revenus professionnels accumulés"
    donnees_repondu = {
        **donnees,
        "lcbft": {
            "origine_des_fonds": {"valeur": "Succession", "statut": "corrige"},
            "origine_du_patrimoine": {"valeur": "Succession", "statut": "corrige"},
        },
    }
    fiche_repondue = FicheClient.model_validate(donnees_repondu)
    assert fiche_repondue.lcbft.origine_des_fonds.valeur == "Succession"
    assert fiche_repondue.lcbft.origine_du_patrimoine.valeur == "Succession"


def test_sans_activite_professionnelle_ne_se_repete_pas_a_l_identique_entre_deux_sauvegardes():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    donnees = {"situation_professionnelle_1": {"statut": {"valeur": "Sans activité professionnelle"}}}
    valeurs = set()
    for _ in range(5):
        fiche = FicheClient.model_validate(donnees)
        valeurs.add((fiche.lcbft.origine_des_fonds.valeur, fiche.lcbft.origine_du_patrimoine.valeur))
    assert valeurs == {("Épargne constituée", "Épargne constituée")}


def test_les_cases_d_origine_des_fonds_se_reconnaissent_dans_une_phrase():
    from calculateurs_charlie.texte.vocabulaires import normaliser

    assert normaliser("origine_des_fonds", "pension de réversion") == "Pensions de retraite"
    assert normaliser("origine_des_fonds", "loyers perçus") == "Revenus fonciers (loyers)"
    assert normaliser("origine_des_fonds", "pension alimentaire") != "Pensions de retraite"
    assert normaliser("origine_des_fonds", "Capital ou rente de retraite") == "Capital ou rente de retraite"


def _identite(**champs):
    return Identite.model_validate({k: {"valeur": v, "statut": "extrait"} for k, v in champs.items()})


def test_un_code_postal_qui_ne_dessert_qu_une_commune_donne_la_ville_deduite():
    identite = _identite(code_postal="33800")
    assert identite.ville.valeur == "Bordeaux"
    assert identite.ville.source.document_id == "derivation"
    assert identite.ville.preuve.origine == "déduit du code postal"


def test_un_code_postal_qui_dessert_plusieurs_communes_ne_donne_rien():
    assert _identite(code_postal="74700").ville.valeur is None


def test_une_ville_qui_n_a_qu_un_code_postal_le_donne():
    identite = _identite(ville="Sallanches")
    assert identite.code_postal.valeur == "74700"
    assert identite.code_postal.preuve.origine == "déduit de la ville"


@pytest.mark.parametrize("ville", ["Bordeaux", "Paris", "Saint-Denis", "Villeneuve-sur-Atlantide"])
def test_une_ville_a_plusieurs_codes_ou_ambigue_ne_donne_pas_de_code_postal(ville):
    assert _identite(ville=ville).code_postal.valeur is None


def test_la_deduction_ne_remplace_jamais_une_valeur_posee():
    identite = Identite.model_validate({
        "code_postal": {"valeur": "33800", "statut": "extrait"},
        "ville": {"valeur": "Bègles", "statut": "corrige"},
    })
    assert identite.ville.valeur == "Bègles" and identite.ville.statut == "corrige"


def test_la_ville_deduite_suit_le_code_postal():
    contenu = _identite(code_postal="33800").model_dump()
    contenu["code_postal"]["valeur"] = "75012"
    assert Identite.model_validate(contenu).ville.valeur == "Paris"
    contenu["code_postal"]["valeur"] = "74700"
    assert Identite.model_validate(contenu).ville.valeur is None


def test_une_ville_deduite_ecartee_ne_revient_pas():
    identite = Identite.model_validate({
        "code_postal": {"valeur": "33800", "statut": "extrait"},
        "ville": {"valeurs_refusees": ["Bordeaux"]},
    })
    assert identite.ville.valeur is None


def test_le_code_postal_de_naissance_vient_du_referentiel():
    assert _identite(lieu_naissance="Havre").code_postal_naissance.valeur == "76600"
    assert _identite(lieu_naissance="Lomme").code_postal_naissance.valeur == "59160"


def test_le_lieu_imprime_ecrit_la_commune_en_casse_de_titre_sans_changer_la_valeur_gardee():
    ident = Identite(lieu_naissance={"valeur": "GRENOBLE (Isère)", "source": {"document_id": "o2s"}})
    assert ident.lieu_naissance_complet() == "Grenoble (Isère)"
    assert ident.lieu_naissance.valeur == "GRENOBLE (Isère)"
    assert _naiss("La Roche-sur-Yon").lieu_naissance_complet() == "La Roche-sur-Yon"


def test_une_certitude_hors_liste_ne_bloque_pas_la_fiche():
    from calculateurs_charlie.schemas.fiche_client import AvoirFinancier

    assert AvoirFinancier.model_validate({"certitude": "Affirmé"}).certitude == "affirme"
    assert AvoirFinancier.model_validate({"certitude": "approximative"}).certitude == "approximatif"
    assert AvoirFinancier.model_validate({"certitude": "déclaré"}).certitude is None
    assert AvoirFinancier.model_validate({"certitude": ""}).certitude is None


def test_un_ecart_abime_ne_bloque_pas_la_fiche():
    from calculateurs_charlie.schemas.commun import ValeurEcartee

    assert ValeurEcartee.model_validate({"valeur": "Vénissieux", "ecart": True}).ecart is True
    assert ValeurEcartee.model_validate({"valeur": "Vénissieux", "ecart": None}).ecart is None
    assert ValeurEcartee.model_validate({"valeur": "Vénissieux", "ecart": ""}).ecart is None
    assert ValeurEcartee.model_validate({"valeur": "Vénissieux", "ecart": "Vénissieux"}).ecart is None

    fiche = FicheClient.model_validate({
        "personne_1": {
            "lieu_naissance": {
                "valeur": "Vénissieux",
                "sources_en_conflit": [
                    {"valeur": "Lyon", "origine": "Pièce d'identité", "citation": "Lyon", "ecart": ""},
                ],
            },
        },
    })
    assert fiche.personne_1.lieu_naissance.valeur == "Vénissieux"


def test_une_fiche_sans_niveau_se_relit_pareil():
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    ancienne = FicheClient.model_validate({"lcbft": {"residences_fiscales": {"valeur": "France"}}})
    assert ancienne.lcbft.niveau_crm is None
    recente = FicheClient.model_validate({
        "lcbft": {"niveau_crm": {"niveau": "renforcee", "date": "04/11/2026", "crm": "o2s"}},
    })
    assert recente.lcbft.niveau_crm.niveau == "renforcee"
    assert recente.lcbft.niveau_crm.date == "04/11/2026"
    assert recente.lcbft.niveau_crm.crm == "o2s"


@pytest.mark.parametrize(("ville", "cp", "imprimee"), [
    ("SAINT GENIS LES OLLIERES", "69290", "Saint-Genis-les-Ollières"),
    ("ST ETIENNE", "42100", "Saint-Étienne"),
    ("pont l eveque", "14130", "Pont-l'Évêque"),
    ("SAINT GENIS LES OLLIERES", "75001", "Saint Genis les Ollieres"),
    ("PARIS 16", "75016", "Paris 16"),
    ("Saint Genis", "69290", "Saint Genis"),
])
def test_la_ville_imprimee_prend_ses_accents_au_referentiel_quand_le_code_postal_concorde(ville, cp, imprimee):
    ident = _identite(adresse="12 RUE DES TILLEULS", code_postal=cp, ville=ville)
    assert ident.ville_imprimee() == imprimee
    assert ident.adresse_postale() == f"12 RUE DES TILLEULS, {cp} {imprimee}"
    assert ident.ville.valeur == ville
