from __future__ import annotations

from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 14)


def _c(valeur, statut="valide"):
    return {"valeur": valeur, "statut": statut}


def _couple(revenus: dict) -> FicheClient:
    return FicheClient.model_validate({
        "personne_1": {"nom_usage": _c("NEFF"), "prenoms": _c("John"), "date_naissance": _c("1949-03-12")},
        "personne_2": {"nom_usage": _c("NEFF"), "prenoms": _c("Lillian"), "date_naissance": _c("1953-11-02")},
        "situation_familiale": {"situation_matrimoniale": _c("Marié(e)"), "personnes_a_charge": _c(0)},
        "revenus": {"annee_reference": _c(2025), **revenus},
    })


def test_la_pension_de_chacun_a_sa_ligne():
    sortie = preremplir(_couple({
        "pensions_retraites": _c(49_500.0),
        "pensions_personne_1": _c(31_000.0),
        "pensions_personne_2": _c(18_500.0),
    }), jour=JOUR)
    diag = sortie["diagnostic_ir"].valeurs
    assert diag["pensions_1"].valeur == 31_000.0
    assert diag["pensions_2"].valeur == 18_500.0
    assert not diag["pensions_1"].note


def test_un_detail_qui_ne_fait_pas_le_total_garde_le_total_a_repartir():
    sortie = preremplir(_couple({
        "pensions_retraites": _c(49_500.0),
        "pensions_personne_1": _c(31_000.0),
    }), jour=JOUR)
    diag = sortie["diagnostic_ir"].valeurs
    assert diag["pensions_1"].valeur == 49_500.0
    assert "répartir" in (diag["pensions_1"].note or "")
    assert "pensions_2" not in diag


def test_sans_detail_le_total_seul():
    sortie = preremplir(_couple({"pensions_retraites": _c(24_000.0)}), jour=JOUR)
    assert sortie["diagnostic_ir"].valeurs["pensions_1"].valeur == 24_000.0


def test_une_personne_seule_n_a_pas_de_seconde_pension():
    fiche = FicheClient.model_validate({
        "personne_1": {"date_naissance": _c("1950-01-01")},
        "situation_familiale": {"situation_matrimoniale": _c("Célibataire"), "personnes_a_charge": _c(0)},
        "revenus": {
            "annee_reference": _c(2025), "pensions_retraites": _c(20_000.0),
            "pensions_personne_1": _c(12_000.0), "pensions_personne_2": _c(8_000.0),
        },
    })
    diag = preremplir(fiche, jour=JOUR)["diagnostic_ir"].valeurs
    assert diag["pensions_1"].valeur == 20_000.0
    assert "pensions_2" not in diag


def test_le_calcul_rapide_dit_les_reductions_et_credits_de_l_avis():
    sortie = preremplir(_couple({
        "revenu_imposable": _c(61_000.0), "nombre_parts": _c(2.0),
        "reductions_credits_impot": _c(5_370.0),
    }), jour=JOUR)
    rapide = sortie["impot_revenu"]
    motif = rapide.non_repris["credits"]
    assert "5370" in "".join(motif.split()).replace(chr(0x202F), "")
    assert "ventiler" in motif
    assert "credits" not in rapide.valeurs and "reductions" not in rapide.valeurs
    assert not any(chr(c) in motif for c in (0x2014, 0x2013, 0xB7))


def test_sans_reductions_rien_sous_le_champ():
    sortie = preremplir(_couple({"revenu_imposable": _c(61_000.0)}), jour=JOUR)
    assert "credits" not in sortie["impot_revenu"].non_repris
