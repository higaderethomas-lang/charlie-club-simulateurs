from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.boite_a_outils.preremplissage_succession import (
    dette_entre_epoux_du_formulaire,
    dettes_entre_epoux,
)
from calculateurs_charlie.fiscalite.diagnostic_succession import DetteEntreEpoux
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 21)


def _c(valeur):
    return {"valeur": valeur, "statut": "valide"}


def _fiche(preteur: str | None = None, situation: str = "Marié(e)") -> FicheClient:
    credit = {
        "type": "dette_familiale", "capital_restant_du": 100_000.0,
        "date_capital_restant_du": "2026-10-01", "statut": "valide",
    }
    if preteur:
        credit["preteur_du_couple"] = preteur
    return FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Peter"), "nom_naissance": _c("LYNCH"), "date_naissance": _c("1960-03-02")},
        "personne_2": {"prenoms": _c("Carolyn"), "nom_naissance": _c("LYNCH"), "date_naissance": _c("1962-07-14")},
        "situation_familiale": {
            "situation_matrimoniale": _c(situation),
            "regime_matrimonial": _c("Séparation de biens"),
            "nombre_enfants": _c(2),
        },
        "patrimoine_financier": [
            {"type": "livret", "valeur": 600_000.0, "titulaire": "personne_1"},
            {"type": "livret", "valeur": 200_000.0, "titulaire": "personne_2"},
        ],
        "passif": [credit],
    })


def test_le_preteur_du_couple_fait_une_dette_du_conjoint_qui_n_a_pas_prete():
    assert dettes_entre_epoux(_fiche("personne_2"), JOUR, True) == (DetteEntreEpoux("client", 100_000.0),)
    assert dettes_entre_epoux(_fiche("personne_1"), JOUR, True) == (DetteEntreEpoux("conjoint", 100_000.0),)
    assert dettes_entre_epoux(_fiche(), JOUR, True) == ()
    assert dettes_entre_epoux(_fiche("personne_2"), JOUR, False) == ()


def test_la_dette_entre_epoux_ne_diminue_pas_les_biens_du_couple():
    v = {k: x.valeur for k, x in preremplir(_fiche("personne_2"), jour=JOUR)["diagnostic_succession"].valeurs.items()}
    assert v["biens_propres_client"] == 600_000 and v["biens_propres_conjoint"] == 200_000
    assert "biens_communs" not in v
    assert v["dette_entre_epoux"] == 100_000 and v["preteur_dette_entre_epoux"] == "co_titulaire"


def test_deux_dettes_en_sens_contraires_se_compensent():
    fiche = _fiche("personne_2")
    fiche.passif.append(fiche.passif[0].model_copy(update={"preteur_du_couple": "personne_1", "capital_restant_du": 30_000.0}))
    assert dette_entre_epoux_du_formulaire(fiche, JOUR, True) == (70_000.0, "co_titulaire")


def test_la_projection_porte_la_creance_au_capital_restant_du_de_chaque_annee():
    from calculateurs_charlie.boite_a_outils.projection import ActifProjete, PretProjete, projeter_patrimoine

    def projeter(entre_epoux: bool):
        return projeter_patrimoine(
            jour=JOUR, horizon_ans=5,
            actifs=[ActifProjete("financier", "Financier", "financier", 800_000.0)],
            prets=[PretProjete("Prêt familial", 100_000.0, 0.0, echeance=1_000.0, entre_epoux=entre_epoux)],
        )

    r = projeter(True)
    capitaux = [a.capital_restant_du for a in (r.depart, *r.annees)]
    assert capitaux == sorted(capitaux, reverse=True) and capitaux[0] > capitaux[-1]
    for a in (r.depart, *r.annees):
        assert a.actifs_par_classe["financier"] == 800_000 + a.capital_restant_du
        assert a.patrimoine_net == 800_000 and a.tresorerie == 0 and a.echeances_prets == 0
    tiers = projeter(False).annees[0]
    assert tiers.actifs_par_classe["financier"] == 800_000 and tiers.echeances_prets == 12_000


def test_une_seule_condition_fait_la_dette_entre_epoux():
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import dette_dans_le_couple

    fiche = _fiche("personne_2")
    assert dette_dans_le_couple(fiche, fiche.passif[0])
    assert not dette_dans_le_couple(fiche, fiche.passif[0].model_copy(update={"type": "immobilier"}))
    assert not dette_dans_le_couple(fiche, fiche.passif[0].model_copy(update={"emprunteurs": "Carolyn LYNCH"}))
    assert dette_dans_le_couple(fiche, fiche.passif[0].model_copy(update={"emprunteurs": "Peter LYNCH"}))
    sans_conjoint = fiche.model_copy(update={"personne_2": None})
    assert not dette_dans_le_couple(sans_conjoint, sans_conjoint.passif[0])


def test_le_budget_ne_preremplit_pas_l_echeance_entre_epoux():
    def budget(preteur):
        fiche = _fiche(preteur)
        fiche.passif[0].mensualite, fiche.passif[0].date_fin = 1_000.0, "2035-10-01"
        return {k: v.valeur for k, v in preremplir(fiche, jour=JOUR)["budget"].valeurs.items()}

    assert "autres_emprunts" not in budget("personne_2")
    assert budget(None)["autres_emprunts"] == 1_000.0


def test_l_hypothese_dit_la_condition_de_deduction_sans_l_affirmer():
    from dataclasses import replace

    from calculateurs_charlie.fiscalite.diagnostic_succession import Foyer, Membre, diagnostiquer

    base = Foyer(
        statut="marie", regime="separation_biens", enfants_communs=2,
        client=Membre(age=60, propres=600_000), conjoint=Membre(age=58, propres=200_000),
        dettes_entre_epoux=(DetteEntreEpoux("client", 100_000),),
    )

    def phrase(foyer):
        return next(h for h in diagnostiquer(foyer).hypotheses if h.startswith("Dette entre"))

    marie = phrase(base)
    assert "constatée" not in marie and "héritier" in marie and "art. 773, 2°" in marie
    assert "récompense" not in marie
    assert "récompense" in phrase(replace(base, regime="communaute_legale"))
    pacs = phrase(replace(base, statut="pacs", regime=None))
    assert "art. 773" not in pacs and pacs.startswith("Dette entre partenaires de Pacs")
    assert "légataire" in phrase(replace(base, statut="concubin", regime=None, legs_quotite_disponible=True))
