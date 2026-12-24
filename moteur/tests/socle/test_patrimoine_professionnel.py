from calculateurs_charlie.patrimoine_professionnel import (
    droits_demembres_du_foyer,
    identites_du_foyer,
    participations,
    quote_part_du_foyer,
    societe_de_la_situation,
    societes_non_valuees,
    valeur_des_titres,
    valeur_du_compte_courant,
)
from calculateurs_charlie.schemas.fiche_client import (
    Associe,
    BienImmobilier,
    FicheClient,
    Identite,
    SituationProfessionnelle,
    Societe,
)

FOYER = ["Camille ROUX"]


def _fiche(associes=None, siren="123456780", denomination="SELARL Cabinet Dentaire Fictif"):
    fiche = FicheClient()
    fiche.personne_1.prenoms.valeur = "Camille"
    fiche.personne_1.nom_usage.valeur = "ROUX"
    fiche.societes.append(
        Societe(denomination=denomination, siren=siren, associes=associes or [])
    )
    return fiche


def _situation(siren="123456780", denomination="SELARL Cabinet Dentaire Fictif", capitaux=200000.0):
    return SituationProfessionnelle(
        siren_entreprise=siren,
        denomination_entreprise=denomination,
        capitaux_propres=capitaux,
    )


def test_la_societe_se_retrouve_par_son_siren():
    fiche = _fiche()
    assert societe_de_la_situation(fiche, _situation()) is fiche.societes[0]


def test_la_societe_se_retrouve_par_sa_denomination_sans_siren():
    fiche = _fiche(siren=None)
    situation = _situation(siren=None)
    assert societe_de_la_situation(fiche, situation) is fiche.societes[0]


def test_l_employeur_nomme_la_societe_quand_la_denomination_manque():
    fiche = _fiche(siren=None, denomination="SARL DALIO")
    situation = SituationProfessionnelle()
    situation.employeur.valeur = "SARL DALIO"
    assert societe_de_la_situation(fiche, situation) is fiche.societes[0]
    situation.employeur.valeur = "Menuiserie voisine"
    assert societe_de_la_situation(fiche, situation) is None
    salariee = SituationProfessionnelle()
    salariee.employeur.valeur = "SARL DALIO"
    salariee.statut.valeur = "Salarié(e)"
    assert societe_de_la_situation(fiche, salariee) is None


def test_deux_siren_differents_ne_se_rapprochent_pas_par_le_nom():
    fiche = _fiche(siren="111222333")
    assert societe_de_la_situation(fiche, _situation(siren="123456780")) is None


def test_la_quote_part_se_lit_sur_l_associe_reconnu():
    fiche = _fiche(associes=[
        Associe(nom="Camille ROUX", pourcentage=33.0),
        Associe(nom="Charlie MUNGER", pourcentage=67.0),
    ])
    assert quote_part_du_foyer(fiche.societes[0], FOYER) == 33.0


def test_le_nom_se_reconnait_quel_que_soit_l_ordre():
    fiche = _fiche(associes=[Associe(nom="ROUX Camille", pourcentage=40.0)])
    assert quote_part_du_foyer(fiche.societes[0], FOYER) == 40.0


def test_les_parts_des_deux_membres_s_additionnent():
    fiche = _fiche(associes=[
        Associe(nom="Camille ROUX", pourcentage=30.0),
        Associe(nom="Julien ROUX", pourcentage=25.0),
        Associe(nom="Charlie MUNGER", pourcentage=45.0),
    ])
    assert quote_part_du_foyer(fiche.societes[0], ["Camille ROUX", "Julien ROUX"]) == 55.0


def test_la_quote_part_se_calcule_depuis_les_parts():
    fiche = _fiche(associes=[
        Associe(nom="Camille ROUX", parts=60),
        Associe(nom="Charlie MUNGER", parts=40),
    ])
    assert quote_part_du_foyer(fiche.societes[0], FOYER) == 60.0


def test_sans_statuts_la_quote_part_est_inconnue():
    assert quote_part_du_foyer(_fiche().societes[0], FOYER) is None


def test_un_foyer_absent_des_associes_rend_inconnu():
    fiche = _fiche(associes=[Associe(nom="Charlie MUNGER", pourcentage=100.0)])
    assert quote_part_du_foyer(fiche.societes[0], FOYER) is None


def test_une_part_illisible_rend_tout_le_calcul_inconnu():
    fiche = _fiche(associes=[
        Associe(nom="Camille ROUX", pourcentage=30.0),
        Associe(nom="ROUX Camille", parts=None, pourcentage=None),
    ])
    assert quote_part_du_foyer(fiche.societes[0], FOYER) is None


def test_la_valeur_est_ramenee_a_la_quote_part():
    assert valeur_des_titres(_situation(), 33.0) == 66000.0


def test_une_quote_part_inconnue_laisse_la_valeur_entiere():
    assert valeur_des_titres(_situation(), None) == 200000.0


def test_une_part_hors_bornes_laisse_la_valeur_entiere():
    assert valeur_des_titres(_situation(), 0.0) == 200000.0
    assert valeur_des_titres(_situation(), -10.0) == 200000.0
    assert valeur_des_titres(_situation(), 140.0) == 200000.0


def test_sans_capitaux_propres_il_n_y_a_rien_a_valuer():
    assert valeur_des_titres(_situation(capitaux=None), 50.0) is None


def _fiche_pro(associes=None, capitaux=200000.0, compte_courant=None, **kwargs):
    fiche = _fiche(associes=associes, **kwargs)
    fiche.situation_professionnelle_1 = SituationProfessionnelle(
        siren_entreprise=kwargs.get("siren", "123456780"),
        denomination_entreprise=kwargs.get("denomination", "SELARL Cabinet Dentaire Fictif"),
        capitaux_propres=capitaux,
        compte_courant_associe=compte_courant,
    )
    return fiche


def test_les_identites_du_foyer_se_lisent_sur_la_fiche():
    assert identites_du_foyer(_fiche()) == ["Camille ROUX"]


def _fiche_avec_concubin(situation_matrimoniale=None):
    fiche = _fiche()
    fiche.personne_2 = Identite()
    fiche.personne_2.prenoms.valeur = "Benjamin"
    fiche.personne_2.nom_usage.valeur = "GRAHAM"
    if situation_matrimoniale is not None:
        fiche.situation_familiale.situation_matrimoniale.valeur = situation_matrimoniale
    fiche.societes.append(
        Societe(
            denomination="SAS Graham Conseil",
            siren="987654321",
            capitaux_propres=80000.0,
            associes=[Associe(nom="Benjamin GRAHAM", pourcentage=100.0)],
        )
    )
    return fiche


def test_en_union_libre_le_patrimoine_du_concubin_ne_s_agrege_jamais():
    fiche = _fiche_avec_concubin("Union libre")
    assert identites_du_foyer(fiche) == ["Camille ROUX"]
    assert "SAS Graham Conseil" not in [l["denomination"] for l in participations(fiche)]


def test_separe_le_patrimoine_du_second_membre_ne_s_agrege_pas_non_plus():
    fiche = _fiche_avec_concubin("Séparé(e)")
    assert identites_du_foyer(fiche) == ["Camille ROUX"]
    assert "SAS Graham Conseil" not in [l["denomination"] for l in participations(fiche)]


def test_marie_la_societe_du_conjoint_reste_celle_du_foyer():
    fiche = _fiche_avec_concubin("Marié(e)")
    assert identites_du_foyer(fiche) == ["Camille ROUX", "Benjamin GRAHAM"]
    ligne = next(l for l in participations(fiche) if l["denomination"] == "SAS Graham Conseil")
    assert ligne["quote_part"] == 100.0


def test_situation_matrimoniale_inconnue_ne_prive_de_rien():
    fiche = _fiche_avec_concubin(None)
    assert identites_du_foyer(fiche) == ["Camille ROUX", "Benjamin GRAHAM"]


def test_le_compte_courant_est_ramene_a_la_quote_part():
    assert valeur_du_compte_courant(
        SituationProfessionnelle(compte_courant_associe=40000.0), 25.0
    ) == 10000.0


def test_le_compte_courant_suit_la_meme_quote_part_que_les_titres():
    fiche = _fiche_pro(
        associes=[
            Associe(nom="Camille ROUX", pourcentage=25.0),
            Associe(nom="Charlie MUNGER", pourcentage=75.0),
        ],
        capitaux=200000.0,
        compte_courant=40000.0,
    )
    ligne = participations(fiche)[0]
    assert ligne["valeur"] == 50000.0
    assert ligne["valeur_compte_courant"] == 10000.0


def test_sans_quote_part_le_compte_courant_reste_entier():
    assert valeur_du_compte_courant(
        SituationProfessionnelle(compte_courant_associe=40000.0), None
    ) == 40000.0


def test_un_compte_courant_seul_produit_quand_meme_sa_ligne():
    fiche = _fiche_pro(capitaux=None, compte_courant=40000.0)
    lignes = participations(fiche)
    assert len(lignes) == 1
    assert lignes[0]["valeur"] is None
    assert lignes[0]["valeur_compte_courant"] == 40000.0


def test_une_societe_sans_bilan_est_un_actif_non_value():
    fiche = _fiche()
    assert societes_non_valuees(fiche) == [fiche.societes[0]]


def test_une_societe_dont_le_bilan_est_connu_ne_compte_pas_comme_manquante():
    assert societes_non_valuees(_fiche_pro()) == []


def test_une_societe_dont_seul_le_compte_courant_est_connu_reste_non_valuee():
    fiche = _fiche_pro(capitaux=None, compte_courant=40000.0)
    assert societes_non_valuees(fiche) == [fiche.societes[0]]


def test_des_capitaux_propres_a_zero_valuent_la_societe():
    assert societes_non_valuees(_fiche_pro(capitaux=0.0)) == []


def test_un_droit_demembre_du_foyer_est_nomme():
    fiche = _fiche(associes=[Associe(nom="Camille ROUX", pourcentage=100.0, droit="usufruit")])
    trouves = droits_demembres_du_foyer(fiche.societes[0], FOYER)
    assert [t["droit"] for t in trouves] == ["usufruit"]
    assert trouves[0]["libelle"] == "usufruit"


def test_le_demembrement_d_un_tiers_ne_compte_pas():
    fiche = _fiche(associes=[
        Associe(nom="Charlie MUNGER", pourcentage=100.0, droit="nue_propriete"),
    ])
    assert droits_demembres_du_foyer(fiche.societes[0], FOYER) == []


def test_la_pleine_propriete_ne_produit_rien():
    fiche = _fiche(associes=[
        Associe(nom="Camille ROUX", pourcentage=100.0, droit="pleine_propriete"),
    ])
    assert droits_demembres_du_foyer(fiche.societes[0], FOYER) == []


def _fiche_sci(associes=None):
    fiche = _fiche(
        associes=associes, siren="812345678", denomination="SCI DES QUATRE VENTS",
    )
    fiche.patrimoine_immobilier.append(
        BienImmobilier(
            nature="parts_sci", adresse="12 rue des Lilas 69003 Lyon",
            valeur_estimee=400000.0, societe_detentrice="812345678",
        )
    )
    return fiche


def test_le_bien_de_la_sci_se_compte_a_la_quote_part_du_foyer():
    from calculateurs_charlie.patrimoine_professionnel import valeur_retenue_du_bien

    fiche = _fiche_sci([
        Associe(nom="Camille ROUX", pourcentage=50),
        Associe(nom="Benjamin GRAHAM", pourcentage=50),
    ])
    assert valeur_retenue_du_bien(fiche, fiche.patrimoine_immobilier[0]) == 200000.0


def test_la_sci_comptee_par_son_bien_ne_se_compte_pas_par_ses_titres():
    from calculateurs_charlie.patrimoine_professionnel import participations, valeur_retenue_du_bien

    fiche = _fiche_sci([
        Associe(nom="Camille ROUX", pourcentage=60),
        Associe(nom="Benjamin GRAHAM", pourcentage=40),
    ])
    fiche.situation_professionnelle_1 = _situation(
        siren="812345678", denomination="SCI DES QUATRE VENTS", capitaux=250000.0,
    )
    (ligne,) = participations(fiche)
    assert ligne["valeur"] is None and ligne["titres_comptes_par_les_biens"] is True
    assert valeur_retenue_du_bien(fiche, fiche.patrimoine_immobilier[0]) == 240000.0
    fiche.patrimoine_immobilier[0].valeur_estimee = None
    assert participations(fiche)[0]["valeur"] == 150000.0


def test_le_bien_de_la_sci_sans_statuts_reste_entier():
    from calculateurs_charlie.patrimoine_professionnel import valeur_retenue_du_bien

    fiche = _fiche_sci()
    assert valeur_retenue_du_bien(fiche, fiche.patrimoine_immobilier[0]) == 400000.0


def test_un_bien_en_direct_garde_sa_valeur():
    from calculateurs_charlie.patrimoine_professionnel import valeur_retenue_du_bien

    fiche = _fiche_sci([Associe(nom="Camille ROUX", pourcentage=50)])
    direct = BienImmobilier(nature="locatif", adresse="3 rue Haute 69001 Lyon", valeur_estimee=150000.0)
    assert valeur_retenue_du_bien(fiche, direct) == 150000.0


def test_la_sci_qui_detient_un_bien_value_n_est_pas_dite_sans_valeur():
    fiche = _fiche_sci([Associe(nom="Camille ROUX", pourcentage=50)])
    assert societes_non_valuees(fiche) == []


def test_un_bien_detenu_a_moitie_en_direct_se_compte_pour_moitie():
    from calculateurs_charlie.patrimoine_professionnel import valeur_retenue_du_bien

    fiche = _fiche_sci()
    direct = BienImmobilier(
        nature="locatif", adresse="3 rue Haute 69001 Lyon", valeur_estimee=150000.0,
        mode_detention="Détenu à 50 %",
    )
    assert valeur_retenue_du_bien(fiche, direct) == 75000.0


def test_la_part_ecrite_et_la_quote_part_de_la_sci_se_cumulent():
    from calculateurs_charlie.patrimoine_professionnel import valeur_retenue_du_bien

    fiche = _fiche_sci([
        Associe(nom="Camille ROUX", pourcentage=50),
        Associe(nom="Benjamin GRAHAM", pourcentage=50),
    ])
    fiche.patrimoine_immobilier[0].mode_detention = "Par SCI DES QUATRE VENTS, détenu à 50 %"
    assert valeur_retenue_du_bien(fiche, fiche.patrimoine_immobilier[0]) == 100000.0


def test_la_part_retenue_est_le_ratio_de_la_valeur_retenue():
    from calculateurs_charlie.patrimoine_professionnel import (
        montant_retenu_du_bien,
        part_retenue_du_bien,
        valeur_retenue_du_bien,
    )

    fiche = _fiche_sci([
        Associe(nom="Camille ROUX", pourcentage=50),
        Associe(nom="Benjamin GRAHAM", pourcentage=50),
    ])
    bien = fiche.patrimoine_immobilier[0]
    bien.mode_detention = "Par SCI DES QUATRE VENTS, détenu à 50 %"
    assert part_retenue_du_bien(fiche, bien) == 0.25
    assert valeur_retenue_du_bien(fiche, bien) == 400000.0 * 0.25
    assert montant_retenu_du_bien(fiche, bien, 24000.0) == 6000.0
    assert montant_retenu_du_bien(fiche, bien, None) is None
    direct = BienImmobilier(nature="locatif", valeur_estimee=150000.0)
    assert part_retenue_du_bien(fiche, direct) == 1.0


def test_la_part_ecrite_se_lit_sous_ses_formes():
    from calculateurs_charlie.patrimoine_professionnel import quote_part_ecrite

    assert quote_part_ecrite("Détenu à 50 %") == 50.0
    assert quote_part_ecrite("Indivision, détenu à 33,33 %") == 33.33
    assert quote_part_ecrite("Pleine propriété") is None
    assert quote_part_ecrite("Détenu à 0 %") is None
    assert quote_part_ecrite("Détenu à 150 %") is None
    assert quote_part_ecrite(None) is None


def test_une_societe_qui_porte_ses_capitaux_propres_se_valorise_a_la_quote_part():
    fiche = _fiche(associes=[Associe(nom="Camille ROUX", pourcentage=60)])
    fiche.societes[0].capitaux_propres = 300000.0
    (ligne,) = participations(fiche)
    assert ligne["quote_part"] == 60
    assert ligne["valeur"] == 180000
    assert societes_non_valuees(fiche) == []


def test_une_societe_deja_chiffree_par_une_situation_ne_compte_pas_deux_fois():
    fiche = _fiche(associes=[Associe(nom="Camille ROUX", pourcentage=60)])
    fiche.societes[0].capitaux_propres = 300000.0
    fiche.situation_professionnelle_1 = _situation(capitaux=200000.0)
    (ligne,) = participations(fiche)
    assert ligne["capitaux_propres"] == 200000.0


def test_une_situation_qui_ne_porte_que_le_compte_courant_recoit_les_capitaux_de_la_societe():
    fiche = _fiche(associes=[Associe(nom="Camille ROUX", pourcentage=50)])
    fiche.societes[0].capitaux_propres = 100000.0
    situation = _situation(capitaux=None)
    situation.compte_courant_associe = 20000.0
    fiche.situation_professionnelle_1 = situation
    (ligne,) = participations(fiche)
    assert ligne["valeur"] == 50000 and ligne["valeur_compte_courant"] == 10000


def test_la_fiche_d_une_societe_ne_tire_rien_des_comptes_de_ses_participations():
    fiche = _fiche()
    fiche.societes[0].capitaux_propres = 300000.0
    fiche.personne_morale = Societe(denomination="HOLDING EXEMPLE")
    assert participations(fiche) == []


def test_une_societe_dont_le_foyer_ne_detient_aucune_part_ne_compte_pas():
    fiche = _fiche(
        associes=[Associe(nom="Bernard DUPONT", parts=600), Associe(nom="HOLDING DURAND", parts=400)],
        denomination="SAS INDUSTRIE TIERCE",
    )
    fiche.societes[0].capitaux_propres = 2_000_000.0
    assert participations(fiche) == []
    assert societes_non_valuees(fiche) == []


def test_une_societe_sans_associes_connus_reste_en_detention_totale_supposee():
    fiche = _fiche(associes=[])
    fiche.societes[0].capitaux_propres = 300000.0
    (ligne,) = participations(fiche)
    assert ligne["valeur"] == 300000.0 and ligne["detention_totale_supposee"]


def _deux_sources(den_situation, siren_situation, den_societe, siren_societe):
    fiche = FicheClient()
    fiche.personne_1.prenoms.valeur = "Charlie"
    fiche.personne_1.nom_usage.valeur = "MUNGER"
    fiche.societes.append(
        Societe(
            denomination=den_societe, siren=siren_societe, capitaux_propres=1_000_000.0,
            associes=[Associe(nom="Charlie MUNGER", pourcentage=60)],
        )
    )
    fiche.situation_professionnelle_1 = SituationProfessionnelle(
        denomination_entreprise=den_situation, siren_entreprise=siren_situation,
        capitaux_propres=1_000_000.0,
    )
    return participations(fiche)


def test_la_meme_societe_ecrite_autrement_ne_compte_qu_une_fois():
    for den_situation, den_societe, siren_societe in (
        ("Munger Invest.", "MUNGER INVESTISSEMENTS", "123456789"),
        ("SAS MUNGER INVESTISSEMENTS", "MUNGER INVESTISSEMENTS", None),
    ):
        (ligne,) = _deux_sources(den_situation, None, den_societe, siren_societe)
        assert ligne["quote_part"] == 60 and ligne["valeur"] == 600000.0


def test_deux_societes_distinctes_comptent_chacune():
    assert len(_deux_sources("SAS MUNGER", None, "SCI MUNGER", None)) == 2
    assert len(_deux_sources("MUNGER CONSEIL", None, "SCI MUNGER", None)) == 2
    assert len(_deux_sources("MUNGER INVESTISSEMENTS", "123456789", "MUNGER INVESTISSEMENTS", "987654321")) == 2


def test_une_situation_dans_une_societe_de_tiers_ne_compte_pas_non_plus():
    fiche = _fiche(associes=[Associe(nom="Bernard DUPONT", pourcentage=100)])
    fiche.situation_professionnelle_1 = _situation(capitaux=500000.0)
    assert participations(fiche) == []


def test_on_ne_conclut_pas_quand_le_foyer_peut_detenir_par_une_holding():
    fiche = _fiche(associes=[Associe(nom="HOLDING ROUX", pourcentage=100)])
    fiche.societes[0].capitaux_propres = 300000.0
    (ligne,) = participations(fiche)
    assert ligne["valeur"] == 300000.0 and ligne["detention_totale_supposee"]
    fiche = _fiche(associes=[Associe(nom="SAS ALPHA", pourcentage=100)])
    fiche.societes[0].capitaux_propres = 300000.0
    fiche.societes.append(Societe(denomination="SAS ALPHA"))
    assert len(participations(fiche)) == 1


def test_le_nom_de_naissance_reconnait_l_associe():
    fiche = _fiche(associes=[Associe(nom="Camille BERTRAND", pourcentage=40)])
    fiche.personne_1.nom_naissance.valeur = "BERTRAND"
    fiche.societes[0].capitaux_propres = 100000.0
    (ligne,) = participations(fiche)
    assert ligne["valeur"] == 100000.0 and ligne["detention_totale_supposee"]
