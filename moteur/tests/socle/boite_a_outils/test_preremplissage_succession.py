from datetime import date

from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur
from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 8)


def _c(valeur, statut="valide"):
    return {"valeur": valeur, "statut": statut}


def _fiche() -> FicheClient:
    return FicheClient.model_validate(
        {
            "personne_1": {"date_naissance": _c("1956-03-02"), "code_postal": _c("97200")},
            "personne_2": {"prenoms": _c("Pierre"), "date_naissance": _c("1958-07-14")},
            "situation_familiale": {
                "situation_matrimoniale": _c("Marié(e)"),
                "regime_matrimonial": _c("Communauté réduite aux acquêts"),
                "donation_entre_epoux": _c(True),
                "nombre_enfants": _c(2),
            },
            "patrimoine_financier": [
                {"type": "livret", "valeur": 40_000.0, "titulaire": "personne_1"},
                {
                    "type": "assurance_vie", "valeur": 180_000.0, "titulaire": "personne_1",
                    "date_ouverture": "2001-05-10", "clause_beneficiaire": "Mon conjoint, à défaut mes enfants",
                },
            ],
            "patrimoine_immobilier": [{"nature": "residence_principale", "valeur_estimee": 350_000.0}],
        }
    )


def test_la_fiche_pose_le_foyer_et_ses_sources():
    p = preremplir(_fiche(), jour=JOUR)["diagnostic_succession"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["statut"] == "marie" and v["regime_matrimonial"] == "communaute_legale"
    assert v["age_client"] == 70 and v["age_conjoint"] == 68
    assert v["enfants_communs"] == 2 and "autre union" in p.valeurs["enfants_communs"].note
    assert v["donation_entre_epoux"] is True
    assert v["biens_communs"] == 390_000 and "biens_propres_client" not in v
    assert v["residence_principale"] == 350_000
    assert v["av_client_avant_70"] == 180_000
    assert v["clause_beneficiaire"] == "conjoint_puis_enfants"
    assert v["lieu_notaire"] == "martinique"
    assert "donations_client_par_enfant" in p.non_repris
    champs = {c.cle: c for c in info_calculateur("diagnostic_succession").champs}
    for cle, valeur in v.items():
        champ = champs[cle]
        if champ.genre == "choix":
            assert valeur in champ.choix, cle


def test_le_prerempli_se_calcule_tel_quel():
    p = preremplir(_fiche(), jour=JOUR)["diagnostic_succession"]
    r = diagnostiquer_depuis_formulaire({k: x.valeur for k, x in p.valeurs.items()})
    assert r is not None and r.principal.second is not None
    assert r.principal.premier.frais.lieu == "martinique"


def test_l_avoir_d_une_societe_n_entre_pas_dans_la_succession():
    fiche = _fiche()
    fiche.patrimoine_financier[0].titulaire = "societe"
    fiche.patrimoine_financier[1].titulaire = "societe"
    p = preremplir(fiche, jour=JOUR)["diagnostic_succession"]
    v = {k: x.valeur for k, x in p.valeurs.items()}
    assert v["biens_communs"] == 350_000
    assert "av_client_avant_70" not in v
    v_pp = {k: x.valeur for k, x in preremplir(_fiche(), jour=JOUR)["diagnostic_succession"].valeurs.items()}
    assert v_pp["biens_communs"] == 390_000 and v_pp["av_client_avant_70"] == 180_000


def test_un_bien_detenu_a_moitie_entre_pour_moitie():
    fiche = _fiche()
    fiche.patrimoine_immobilier[0].mode_detention = "Détenu à 50 %"
    v = {k: x.valeur for k, x in preremplir(fiche, jour=JOUR)["diagnostic_succession"].valeurs.items()}
    assert v["biens_communs"] == 40_000 + 175_000


def test_sous_separation_de_biens_les_biens_communs_se_disent_indivis():
    brut = _fiche().model_dump()
    brut["situation_familiale"]["regime_matrimonial"] = _c("Séparation de biens")
    p = preremplir(FicheClient.model_validate(brut), jour=JOUR)["diagnostic_succession"]
    assert "biens indivis" in (p.valeurs["biens_communs"].note or "")
    assert "indivise" in (p.valeurs["detention_residence"].note or "")


def test_la_donation_declaree_se_reprend_aux_calculateurs():
    brut = _fiche().model_dump()
    brut["recueil_declaratif"] = {"connaissance_client": (
        "Projets et échéances\n- Donation prévue de 100 000 euros à chacun de ses deux enfants en 2027"
    )}
    sortie = preremplir(FicheClient.model_validate(brut), jour=JOUR)
    assert sortie["donation"].valeurs["montant"].valeur == 100_000
    assert sortie["donation"].valeurs["montant"].detail == "lu dans la note du conseiller"
    assert sortie["diagnostic_succession"].valeurs["donation_envisagee_par_enfant"].valeur == 100_000


def test_la_base_du_757b_est_limitee_aux_capitaux_verses():
    """La base est limitée aux capitaux versés (BOI-ENR-DMTG-10-10-20-20, § 190) ; au-dessus, les
    primes seules, les produits exonérés."""

    def fiche(valeur: float) -> FicheClient:
        return FicheClient.model_validate({
            "personne_1": {"prenoms": _c("Irving"), "nom_usage": _c("KAHN"), "date_naissance": _c("1931-01-19")},
            "situation_familiale": {"situation_matrimoniale": _c("Veuf(ve)"), "nombre_enfants": _c(2)},
            "patrimoine_financier": [{
                "type": "assurance_vie", "valeur": valeur, "titulaire": "personne_1", "intitule": "Contrat Exemple",
                "date_ouverture": "2010-03-01", "total_versements": 80_000.0,
                "clause_beneficiaire": "Mes enfants, par parts égales", "statut": "valide",
            }],
        })

    jour = date(2026, 10, 17)
    baisse = {k: x.valeur for k, x in preremplir(fiche(50_000.0), jour=jour)["diagnostic_succession"].valeurs.items()}
    assert baisse["av_client_apres_70"] == 50_000
    hausse = {k: x.valeur for k, x in preremplir(fiche(120_000.0), jour=jour)["diagnostic_succession"].valeurs.items()}
    assert hausse["av_client_apres_70"] == 80_000


def _assure_non_lu(couple: bool) -> FicheClient:
    fiche = {
        "personne_1": {"prenoms": _c("Warren"), "nom_usage": _c("BUFFETT"), "date_naissance": _c("1960-08-30")},
        "situation_familiale": {"situation_matrimoniale": _c("Célibataire"), "nombre_enfants": _c(2)},
        "patrimoine_financier": [{
            "type": "assurance_vie", "valeur": 578_000.0, "titulaire": "inconnu", "intitule": "Contrat Exemple",
            "date_ouverture": "2005-03-01", "clause_beneficiaire": "Mes enfants, par parts égales", "statut": "valide",
        }],
    }
    if couple:
        fiche["personne_2"] = {"prenoms": _c("Susan"), "date_naissance": _c("1962-05-12")}
        fiche["situation_familiale"]["situation_matrimoniale"] = _c("Marié(e)")
        fiche["situation_familiale"]["regime_matrimonial"] = _c("Séparation de biens")
    return FicheClient.model_validate(fiche)


def test_le_contrat_souscrit_a_deux_s_ecarte_en_le_disant():
    fiche = _assure_non_lu(True)
    fiche.patrimoine_financier[0].titulaire = "commun"
    p = preremplir(fiche, jour=JOUR)["diagnostic_succession"]
    assert "av_client_avant_70" not in p.valeurs
    motif = p.non_repris["av_client_apres_70"]
    assert "souscrits à deux" in motif and "ajoutez leur montant chez l'assuré" in motif
