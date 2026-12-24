from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 8)


def _c(valeur, statut="valide"):
    return {"valeur": valeur, "statut": statut}


def _enfants(fiche_familiale: dict) -> dict | None:
    fiche = FicheClient.model_validate({"situation_familiale": fiche_familiale})
    impot = preremplir(fiche, jour=JOUR).get("impot_revenu")
    return impot.valeurs.get("enfants") if impot is not None else None


def test_deux_enfants_a_charge_nommes_l_emportent_sur_un_zero_declare():
    lu = _enfants({
        "situation_matrimoniale": _c("Marié(e)"),
        "personnes_a_charge": _c(0),
        "enfants": [
            {"prenom": "Lisa", "a_charge": True},
            {"prenom": "Jean", "a_charge": True},
            {"prenom": "Paul", "a_charge": False},
        ],
    })
    assert lu is not None and lu.valeur == 2


def test_sans_nombre_declare_les_enfants_nommes_suffisent():
    lu = _enfants({"enfants": [{"prenom": "Lisa", "a_charge": True}]})
    assert lu is not None and lu.valeur == 1


def test_un_nombre_declare_plus_grand_reste():
    lu = _enfants({
        "personnes_a_charge": _c(3),
        "enfants": [{"prenom": "Lisa", "a_charge": True}],
    })
    assert lu is not None and lu.valeur == 3


def test_rien_dit_rien_pose():
    assert _enfants({}) is None


def _avec_age_declare(**fiche):
    from calculateurs_charlie.schemas.fiche_client import ValeurDeclaree

    f = FicheClient.model_validate(fiche)
    f.recueil_declaratif.valeurs_declarees["age_depart_retraite"] = ValeurDeclaree(
        valeur=63, libelle="63 ans", origine="logiciel client",
    )
    return f


def test_l_age_de_depart_declare_preremplit_la_rente():
    fiche = _avec_age_declare(personne_1={"date_naissance": _c("1970-05-01")})
    age = preremplir(fiche, jour=JOUR)["rente_retraite"].valeurs["age_depart"]
    assert age.valeur == 63
    assert "déclaré par le client" in age.detail


def test_la_retraite_envisagee_passe_devant_l_age_declare():
    fiche = _avec_age_declare(
        personne_1={"date_naissance": _c("1970-05-01")},
        situation_professionnelle_1={"date_retraite_envisagee": _c("2034-06-01")},
    )
    assert preremplir(fiche, jour=JOUR)["rente_retraite"].valeurs["age_depart"].valeur == 64
