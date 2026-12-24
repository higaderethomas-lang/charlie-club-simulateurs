from calculateurs_charlie.fiscalite.revenu_du_foyer import (
    revenu_annuel_foyer,
    revenus_du_foyer,
    source_du_revenu_annuel,
)
from calculateurs_charlie.schemas.fiche_client import FicheClient


def _fiche(**revenus) -> FicheClient:
    return FicheClient.model_validate(
        {"revenus": {nom: {"valeur": valeur} for nom, valeur in revenus.items()}}
    )


def _avis_pension_rcm_plus_values() -> FicheClient:
    return _fiche(
        pensions_retraites=9513.0,
        revenus_capitaux_mobiliers=4265.0,
        plus_values=1095.0,
        revenu_brut_global=9513.0,
        revenu_imposable=8562.0,
        revenu_fiscal_reference=13923.0,
    )


def test_tous_les_revenus_du_foyer_et_jamais_le_net_imposable():
    detail = revenus_du_foyer(_avis_pension_rcm_plus_values())
    assert detail["total"] == 9513.0 + 4265.0 + 1095.0 == 14873.0
    assert [l["cle"] for l in detail["lignes"]] == [
        "pensions_retraites", "revenus_capitaux_mobiliers", "plus_values",
    ]
    assert detail["source"] == "postes"
    assert revenu_annuel_foyer(_avis_pension_rcm_plus_values())[0] == 14873.0
    assert 8562.0 not in [l["montant"] for l in detail["lignes"]]


def test_le_total_est_la_somme_de_ses_lignes():
    detail = revenus_du_foyer(_avis_pension_rcm_plus_values())
    assert detail["total"] == sum(l["montant"] for l in detail["lignes"])


def test_le_brut_global_tient_les_revenus_au_bareme_quand_la_fiche_n_en_a_qu_une_partie():
    fiche = _fiche(salaires_personne_1=72000.0, revenu_brut_global=98000.0, plus_values=2000.0)
    detail = revenus_du_foyer(fiche)
    assert detail["total"] == 100000.0
    assert [l["cle"] for l in detail["lignes"]] == ["revenu_brut_global", "plus_values"]
    assert source_du_revenu_annuel(fiche) == "avis_et_postes"


def test_des_categories_qui_couvrent_l_avis_font_foi_avant_abattement():
    fiche = _fiche(salaires_personne_1=100000.0, revenu_brut_global=90000.0)
    assert revenus_du_foyer(fiche)["total"] == 100000.0
    assert source_du_revenu_annuel(fiche) == "postes"


def test_l_avis_seul_et_l_inconnu():
    assert revenus_du_foyer(_fiche(revenu_brut_global=98000.0))["total"] == 98000.0
    assert source_du_revenu_annuel(_fiche(revenu_brut_global=98000.0)) == "avis"
    assert revenus_du_foyer(FicheClient())["total"] is None
    assert revenu_annuel_foyer(FicheClient())[0] is None


def test_sous_l_option_pour_le_bareme_les_capitaux_mobiliers_ne_se_comptent_pas_deux_fois():
    fiche = _fiche(
        pensions_retraites=9513.0, revenus_capitaux_mobiliers=4265.0, plus_values=1095.0,
        revenu_brut_global=16000.0,
    )
    fiche.revenus.option_bareme_rcm.valeur = True
    detail = revenus_du_foyer(fiche)
    assert [l["cle"] for l in detail["lignes"]] == ["revenu_brut_global"]
    assert detail["total"] == 16000.0
    fiche.revenus.option_bareme_rcm.valeur = None
    assert revenus_du_foyer(fiche)["total"] == 16000.0 + 4265.0 + 1095.0


def test_sous_l_option_les_plus_values_sont_dans_le_brut_global():
    """Salaire 50 000, intérêts 10 000, plus-value 20 000, option 2OP, brut global 75
    000 : 80 000 de revenus, pas 95 000 (CGI art. 200 A, 2)."""
    fiche = _fiche(salaires_personne_1=50000.0, revenus_capitaux_mobiliers=10000.0,
                   plus_values=20000.0, revenu_brut_global=75000.0)
    fiche.revenus.option_bareme_rcm.valeur = True
    assert revenus_du_foyer(fiche)["total"] == 80000.0


def test_une_pension_alimentaire_percue_est_dans_le_brut_global():
    """Imposée au barème (CGI art. 79, abattement de l'art. 158, 5, a). Retraite 10 000, pension
    reçue 6 000, brut global 14 400 : 16 000, pas 20 400.
    """
    fiche = _fiche(pensions_retraites=10000.0, pensions_alimentaires_percues=6000.0,
                   revenu_brut_global=14400.0)
    detail = revenus_du_foyer(fiche)
    assert detail["total"] == 16000.0
    assert detail["source"] == "postes"


def test_sous_l_option_des_categories_completes_se_somment_sans_double_compte():
    fiche = _fiche(pensions_retraites=9513.0, revenus_capitaux_mobiliers=4265.0,
                   revenu_brut_global=13000.0)
    fiche.revenus.option_bareme_rcm.valeur = True
    detail = revenus_du_foyer(fiche)
    assert detail["source"] == "postes"
    assert detail["total"] == 9513.0 + 4265.0


def _avis_de_l_annee(fiche, jour):
    from calculateurs_charlie.fiscalite.avis_de_reference import annees_de_reference

    fiche.revenus.annee_reference.valeur = annees_de_reference(jour)[0]
    fiche.revenus.revenu_fiscal_reference.valeur = 30000.0


def test_des_revenus_sans_l_avis_de_l_annee_ne_sont_qu_une_borne_basse():
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    jour = date(2026, 10, 9)
    fiche = FicheClient()
    fiche.revenus.pensions_retraites.valeur = 8562.0
    assert revenus_exhaustifs(fiche, jour) is False
    _avis_de_l_annee(fiche, jour)
    assert revenus_exhaustifs(fiche, jour) is True


def test_des_concubins_font_deux_foyers_fiscaux():
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs
    from calculateurs_charlie.schemas.fiche_client import FicheClient, Identite

    jour = date(2026, 10, 9)
    fiche = FicheClient()
    fiche.revenus.salaires_personne_1.valeur = 30000.0
    _avis_de_l_annee(fiche, jour)
    fiche.personne_2 = Identite()
    fiche.situation_familiale.situation_matrimoniale.valeur = "Union libre"
    assert revenus_exhaustifs(fiche, jour) is False
    autre = _avis_du_concubin(jour, salaire=25000.0)
    assert revenus_exhaustifs(fiche, jour, avis_du_concubin=autre.revenus) is False
    fiche.revenus.salaires_personne_2.valeur = 25000.0
    assert revenus_exhaustifs(fiche, jour, avis_du_concubin=autre.revenus) is True
    assert revenus_exhaustifs(fiche.model_copy().avec_l_avis_du_concubin(autre.revenus), jour) is True
    fiche.situation_familiale.situation_matrimoniale.valeur = "Marié(e)"
    assert revenus_exhaustifs(fiche, jour) is True


def _avis_du_concubin(jour, *, salaire=None, pensions=None, rfr=27000.0):
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    autre = FicheClient()
    _avis_de_l_annee(autre, jour)
    autre.revenus.revenu_fiscal_reference.valeur = rfr
    autre.revenus.salaires_personne_1.valeur = salaire
    autre.revenus.pensions_retraites.valeur = pensions
    return autre


def _concubins(jour):
    from calculateurs_charlie.schemas.fiche_client import FicheClient, Identite

    fiche = FicheClient()
    fiche.revenus.salaires_personne_1.valeur = 30000.0
    fiche.revenus.salaires_personne_2.valeur = 25000.0
    _avis_de_l_annee(fiche, jour)
    fiche.personne_2 = Identite()
    fiche.situation_familiale.situation_matrimoniale.valeur = "Union libre"
    return fiche


def test_le_meme_avis_lu_des_deux_cotes_n_est_pas_un_second_avis():
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs

    jour = date(2026, 10, 9)
    fiche = _concubins(jour)
    meme = _avis_du_concubin(jour, salaire=25000.0, rfr=30000.0)
    assert revenus_exhaustifs(fiche, jour, avis_du_concubin=meme.revenus) is False


def test_une_categorie_du_foyer_du_concubin_ne_se_compte_pas_pour_deux():
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs

    jour = date(2026, 10, 9)
    fiche = _concubins(jour)
    autre = _avis_du_concubin(jour, salaire=25000.0, pensions=6000.0)
    assert revenus_exhaustifs(fiche, jour, avis_du_concubin=autre.revenus) is False


def test_l_avis_d_un_concubin_d_une_autre_annee_ne_complete_rien():
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs

    jour = date(2026, 10, 9)
    fiche = _concubins(jour)
    autre = _avis_du_concubin(jour, salaire=25000.0)
    autre.revenus.annee_reference.valeur = 2022
    assert revenus_exhaustifs(fiche, jour, avis_du_concubin=autre.revenus) is False


def test_l_avis_d_un_resident_a_l_etranger_n_est_pas_complet():
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs
    from calculateurs_charlie.schemas.fiche_client import FicheClient

    jour = date(2026, 10, 9)
    fiche = FicheClient()
    fiche.revenus.salaires_personne_1.valeur = 30000.0
    _avis_de_l_annee(fiche, jour)
    assert revenus_exhaustifs(fiche, jour) is True
    fiche.lcbft.residences_fiscales.valeur = "Belgique"
    fiche.lcbft.residences_fiscales.statut = "valide"
    assert revenus_exhaustifs(fiche, jour) is False


def test_un_salaire_absent_de_la_fiche_ne_fait_pas_des_revenus_complets():
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs
    from calculateurs_charlie.schemas.fiche_client import FicheClient, Identite

    jour = date(2026, 10, 10)
    fiche = FicheClient()
    fiche.personne_2 = Identite()
    fiche.revenus.salaires_personne_1.valeur = 100000.0
    fiche.revenus.revenu_brut_global.valeur = 99000.0
    _avis_de_l_annee(fiche, jour)
    assert revenus_exhaustifs(fiche, jour) is False
    fiche.revenus.salaires_personne_2.valeur = 10000.0
    assert revenus_exhaustifs(fiche, jour) is True
    # Un haut salaire : la déduction est plafonnée (14 555 EUR, revenus 2025, CGI art. 83,
    # 3°) ; un brut global de 285 445 sur 300 000 est complet, pas un manque.
    fiche.revenus.salaires_personne_2.valeur = None
    fiche.personne_2 = None
    fiche.revenus.salaires_personne_1.valeur = 300000.0
    fiche.revenus.revenu_brut_global.valeur = 300000.0 - 14555.0
    assert revenus_exhaustifs(fiche, jour) is True
    fiche.revenus.revenu_brut_global.valeur = 300000.0 - 14555.0 + 130.0
    assert revenus_exhaustifs(fiche, jour) is True
    fiche.revenus.revenu_brut_global.valeur = 300000.0 - 14555.0 + 400.0
    assert revenus_exhaustifs(fiche, jour) is False
    fiche.revenus.salaires_personne_1.valeur = 90000.0
    fiche.revenus.revenu_brut_global.valeur = 90000.0
    assert revenus_exhaustifs(fiche, jour) is True
    fiche.revenus.salaires_personne_1.valeur = 72000.0
    fiche.revenus.revenu_brut_global.valeur = 98000.0
    assert revenus_du_foyer(fiche)["total"] == 98000.0
    assert revenus_exhaustifs(fiche, jour) is True


def test_des_revenus_de_source_etrangere_laissent_le_revenu_du_foyer_en_borne_basse():
    """Revenus exonérés retenus pour le taux effectif (case 8TI, CGI art. 197 C) : ni dans une
    catégorie, ni dans le brut global.
    """
    from datetime import date

    from calculateurs_charlie.fiscalite.revenu_du_foyer import revenus_exhaustifs

    jour = date(2026, 10, 10)
    fiche = _fiche(salaires_personne_1=30000.0, revenu_brut_global=27000.0)
    _avis_de_l_annee(fiche, jour)
    assert revenus_exhaustifs(fiche, jour) is True
    fiche.revenus.revenus_etrangers.valeur = 50000.0
    assert revenus_du_foyer(fiche)["total"] == 30000.0
    assert revenus_exhaustifs(fiche, jour) is False


def test_une_plus_value_de_cession_n_est_pas_un_revenu_annuel():
    fiche = _fiche(revenu_brut_global=331774.0, revenus_capitaux_mobiliers=18400.0, plus_values=2950000.0)
    detail = revenus_du_foyer(fiche)
    assert detail["total"] == 331774.0 + 18400.0
    assert [l["cle"] for l in detail["lignes"]] == ["revenu_brut_global", "revenus_capitaux_mobiliers"]
    assert [(l["cle"], l["montant"]) for l in detail["exceptionnels"]] == [("plus_values", 2950000.0)]
    assert revenu_annuel_foyer(fiche)[0] == 350174.0


def test_les_plus_values_ordinaires_d_un_portefeuille_restent_au_revenu():
    detail = revenus_du_foyer(_avis_pension_rcm_plus_values())
    assert detail["exceptionnels"] == []
    assert detail["total"] == 14873.0


def test_une_cession_seule_ne_fait_pas_un_revenu_du_foyer():
    detail = revenus_du_foyer(_fiche(plus_values=500000.0))
    assert detail["total"] is None
    assert detail["exceptionnels"][0]["montant"] == 500000.0


def test_une_categorie_mal_lue_ne_pose_pas_son_chiffre_impossible():
    fiche = _fiche(salaires_personne_1=147457.0, revenu_brut_global=75671.0)
    detail = revenus_du_foyer(fiche)
    assert detail["total"] == 75671.0
    assert detail["source"] == "avis"
    assert source_du_revenu_annuel(fiche) == "avis"


def test_un_deficit_foncier_lu_explique_l_ecart_et_la_somme_tient():
    fiche = _fiche(
        salaires_personne_1=147457.0, revenu_brut_global=75671.0, deficit_foncier=80000.0,
    )
    detail = revenus_du_foyer(fiche)
    assert detail["total"] == 147457.0
    assert detail["source"] == "postes"
