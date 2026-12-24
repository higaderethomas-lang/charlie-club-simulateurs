from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import prevoyance_du_foyer
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 8)


def _c(valeur, statut="valide"):
    return {"valeur": valeur, "statut": statut}


def _couple(**extra) -> FicheClient:
    brut = dict(
        personne_1={"prenoms": _c("Peter"), "nom_usage": _c("Lynch"), "date_naissance": _c("1980-01-19")},
        personne_2={"prenoms": _c("Claire"), "nom_usage": _c("Garnier"), "date_naissance": _c("1982-06-08"),
                    "lien_avec_titulaire": _c("Conjoint(e)")},
        situation_familiale={
            "situation_matrimoniale": _c("Marié(e)"),
            "enfants": [{"prenom": "Olivia", "date_naissance": "2014-04-03", "a_charge": True},
                        {"prenom": "Sam", "date_naissance": "2009-02-10", "a_charge": True}],
        },
        situation_professionnelle_1={
            "statut": _c("Salarié(e)"), "salaire_net_mensuel": 4_000.0, "net_imposable_mensuel": 4_100.0,
            "taux_prelevement_source": 0.0, "salaire_brut_mensuel": 5_200.0, "date_anciennete": "2015-03-01",
            "trimestres_acquis": 92, "points_agirc_arrco": 7_400.0,
        },
        situation_professionnelle_2={"statut": _c("Profession libérale"), "profession": _c("Infirmière"),
                                     "revenu_tns_annuel": 38_000.0, "regime_fiscal": "bnc"},
        passif=[{"type": "immobilier", "capital_restant_du": 200_000.0, "date_capital_restant_du": "2026-09-30",
                 "quotite_assuree_pct_1": 50.0, "quotite_assuree_pct_2": 50.0}],
        couvertures=[{"type": "prevoyance", "assureur": "Assureur Exemple", "assure_nom": "Peter LYNCH",
                      "souscription": "individuelle",
                      "garanties": [{"libelle": "Décès toutes causes", "capital": 120_000.0},
                                    {"libelle": "Incapacité temporaire de travail", "rente_annuelle": 18_250.0,
                                     "franchise_jours": 90}]}],
    )
    brut.update(extra)
    return FicheClient.model_validate(brut)


def test_un_couple_se_propose_personne_par_personne():
    p = preremplir(_couple(), jour=JOUR)["diagnostic_prevoyance"]
    assert p.objet_libelle == "Personne assurée"
    assert [o.libelle for o in p.objets] == ["Peter LYNCH (titulaire)", "Claire GARNIER (conjoint)"]
    lui, elle = ({k: v.valeur for k, v in o.valeurs.items()} for o in p.objets)
    assert lui["statut"] == "salarie" and lui["anciennete_ans"] == 11
    assert lui["revenu_brut_annuel"] == 62_400 and lui["situation_couple"] == "marie"
    assert lui["capital_restant_du"] == 200_000 and lui["capital_assure_deces"] == 100_000
    assert lui["capital_deces_contrats"] == 120_000 and lui["ij_contrats_jour"] == 50
    assert lui["franchise_contrats_jours"] == 90
    assert lui["enfants_a_charge"] == 2 and lui["age_plus_jeune_enfant"] == 12
    assert lui["enfants_moins_de_14_ans"] == 1
    assert lui["trimestres_acquis"] == 92 and lui["points_retraite_complementaire"] == 7_400
    assert elle["statut"] == "profession_liberale" and elle["caisse_liberale"] == "carpimko"
    assert "capital_deces_contrats" not in elle
    assert elle["revenu_net_conjoint"] == lui["revenu_net_annuel"]


def test_l_age_dit_d_un_enfant_fixe_le_maintien_de_revenu():
    enfants = [{"prenom": "Benjamin", "age_declare": 12, "age_declare_le": "2026-10-06", "a_charge": True},
               {"prenom": "Claire", "age_declare": 9, "age_declare_le": "2024-09-01", "a_charge": True}]
    fiche = _couple(situation_familiale={"situation_matrimoniale": _c("Marié(e)"), "enfants": enfants})
    lui = {k: v.valeur for k, v in preremplir(fiche, jour=JOUR)["diagnostic_prevoyance"].objets[0].valeurs.items()}
    assert lui["enfants_a_charge"] == 2
    assert lui["age_plus_jeune_enfant"] == 11 and lui["age_aine_enfant"] == 12
    assert lui["enfants_moins_de_14_ans"] == 2


def test_une_quotite_inconnue_se_tait_avec_son_motif():
    fiche = _couple(passif=[{"type": "immobilier", "capital_restant_du": 150_000.0,
                             "date_capital_restant_du": "2026-09-30"}])
    p = preremplir(fiche, jour=JOUR)["diagnostic_prevoyance"]
    lui = p.objets[0]
    assert "capital_assure_deces" not in lui.valeurs
    assert "quotité" in lui.non_repris["capital_assure_deces"]


def test_un_chef_d_entreprise_sans_forme_connue_ne_se_devine_pas():
    fiche = FicheClient.model_validate({"situation_professionnelle_1": {"statut": _c("Chef d'entreprise")}})
    p = preremplir(fiche, jour=JOUR)["diagnostic_prevoyance"]
    assert "statut" not in p.valeurs and "forme sociale" in p.non_repris["statut"]
    (seul,) = prevoyance_du_foyer(fiche, JOUR)
    assert seul["regime_a_etablir"] is True and "deces" not in seul and "arret" not in seul
    assert seul["manques"] == ["le régime social du dirigeant (assimilé salarié ou non salarié)"]


def test_le_gerant_majoritaire_relie_a_sa_sarl_par_l_employeur_se_chiffre():
    fiche = FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Ray"), "nom_usage": _c("DALIO"), "date_naissance": _c("1971-01-19")},
        "situation_professionnelle_1": {
            "statut": _c("Chef d'entreprise"), "employeur": _c("SARL DALIO"),
            "forme_entreprise": "SARL", "revenu_tns_annuel": 140_000.0,
        },
        "societes": [{
            "denomination": "SARL DALIO", "forme": "SARL", "gerant": "Ray DALIO",
            "associes": [{"nom": "DALIO", "prenom": "Ray", "pourcentage": 80.0},
                         {"nom": "DALIO", "prenom": "Martine", "pourcentage": 20.0}],
            "dirigeants": [{"nom": "DALIO", "prenom": "Ray", "qualite": "Gérant"}],
        }],
    })
    sortie = preremplir(fiche, jour=JOUR)
    assert sortie["diagnostic_prevoyance"].valeurs["statut"].valeur == "independant"
    assert sortie["diagnostic_retraite"].valeurs["statut"].valeur == "independant"
    (lui,) = prevoyance_du_foyer(fiche, JOUR)
    assert not lui.get("regime_a_etablir") and lui["deces"]


def test_la_conjointe_salariee_de_la_meme_sarl_n_en_est_pas_dirigeante():
    fiche = FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Ray"), "nom_usage": _c("DALIO"), "date_naissance": _c("1971-01-19")},
        "personne_2": {"prenoms": _c("Martine"), "nom_usage": _c("DALIO"), "date_naissance": _c("1973-05-02"),
                       "lien_avec_titulaire": _c("Conjoint(e)")},
        "situation_familiale": {"situation_matrimoniale": _c("Marié(e)")},
        "situation_professionnelle_1": {"statut": _c("Chef d'entreprise"), "employeur": _c("SARL DALIO")},
        "situation_professionnelle_2": {"statut": _c("Salarié(e)"), "employeur": _c("SARL DALIO")},
        "revenus": {"annee_reference": _c(2025), "revenu_imposable": _c(157_200.0), "nombre_parts": _c(2.0),
                    "salaires_personne_1": _c(140_000.0), "salaires_personne_2": _c(48_000.0)},
        "societes": [{
            "denomination": "SARL DALIO", "forme": "SARL", "gerant": "Ray DALIO",
            "associes": [{"nom": "DALIO", "prenom": "Ray", "pourcentage": 80.0},
                         {"nom": "DALIO", "prenom": "Martine", "pourcentage": 20.0}],
            "dirigeants": [{"nom": "DALIO", "prenom": "Ray", "qualite": "Gérant"}],
        }],
    })
    sortie = preremplir(fiche, jour=JOUR)
    p = sortie["remuneration_dirigeant"]
    assert "autres_revenus_imposables" not in p.non_repris
    assert p.valeurs["autres_revenus_imposables"].valeur == 31_200
    retraite = sortie["diagnostic_retraite"].valeurs["revenu_net_annuel"]
    assert retraite.valeur == 140_000 and "divisé par douze" not in retraite.detail
    assert "salaires" not in sortie["budget"].valeurs["revenus_professionnels"].detail


def test_le_mot_du_statut_dit_le_regime_quand_la_societe_ne_le_dit_pas():
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import _regime_du_mot

    assert _regime_du_mot("Gérant majoritaire de SARL")[0] == "independant"
    assert _regime_du_mot("Gérant minoritaire")[0] == "dirigeant_assimile"
    assert _regime_du_mot("Président de SASU")[0] == "dirigeant_assimile"
    assert _regime_du_mot("Artisan")[0] == "independant"
    assert _regime_du_mot("Chef d'entreprise") is None and _regime_du_mot("Dirigeant") is None


def test_un_gerant_non_majoritaire_est_assimile_salarie():
    """Minoritaire ou égalitaire : CSS art. L311-3, 11°."""
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import _regime_du_mot

    for mot in ("Gérant non majoritaire", "Gérant non-majoritaire de SARL", "Co-gérant minoritaire",
                "Gérant égalitaire"):
        assert _regime_du_mot(mot)[0] == "dirigeant_assimile", mot
    assert _regime_du_mot("Gérant majoritaire")[0] == "independant"


def test_le_diagnostic_du_foyer_couvre_chaque_personne():
    foyer = prevoyance_du_foyer(_couple(), JOUR)
    assert [p["nom"] for p in foyer] == ["Peter LYNCH", "Claire GARNIER"]
    lui, elle = foyer
    assert lui["deces"]["credits_a_rembourser"] == [100_000.0, 100_000.0]
    assert {"libelle": "Capitaux décès des contrats en place", "montant": 120_000.0} in lui["deces"]["capitaux"]
    assert elle["deces"]["capitaux"][0]["montant"] == 54_432.0
    assert lui["arret"]["periodes"][-1]["contrats_mensuel"] > 0


def test_la_fonction_publique_se_lit_a_l_employeur_et_la_caisse_a_la_profession():
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import valeurs_de_la_personne

    def seul(sp):
        return FicheClient.model_validate({
            "personne_1": {"prenoms": _c("Seth"), "nom_usage": _c("Klarman")},
            "situation_professionnelle_1": sp,
        })

    hopital = valeurs_de_la_personne(seul({"statut": _c("Fonctionnaire"), "employeur": _c("Centre hospitalier de Fort-de-France")}), 1, JOUR)
    assert hopital.valeurs["fonction_publique"].valeur == "hospitaliere"
    muet = valeurs_de_la_personne(seul({"statut": _c("Fonctionnaire"), "employeur": _c("Exemple")}), 1, JOUR)
    assert "fonction_publique" not in muet.valeurs and "fonction_publique" in muet.non_repris
    dentiste = valeurs_de_la_personne(seul({"statut": _c("Profession libérale"), "profession": _c("Chirurgien-dentiste")}), 1, JOUR)
    assert dentiste.valeurs["caisse_liberale"].valeur == "carcdsf_dentiste"
    fiche = seul({"statut": _c("Profession libérale"), "caisse_liberale": _c("CARMF (médecins)")})
    medecin = valeurs_de_la_personne(fiche, 1, JOUR)
    assert medecin.valeurs["caisse_liberale"].valeur == "carmf"
    avocat = valeurs_de_la_personne(seul({"statut": _c("Profession libérale"), "profession": _c("Avocate")}), 1, JOUR)
    assert avocat.valeurs["caisse_liberale"].valeur == "cnbf"
