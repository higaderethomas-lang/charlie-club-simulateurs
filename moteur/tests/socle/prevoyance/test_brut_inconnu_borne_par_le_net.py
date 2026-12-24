from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.presentation_prevoyance import (
    en_donnees,
    periode_du_jour,
    presenter_diagnostic_prevoyance,
)
from calculateurs_charlie.prevoyance.diagnostic import diagnostiquer

JOUR = date(2026, 10, 9)
CLIENT = dict(statut="salarie", jour=JOUR, annee_naissance=1990, revenu_net_annuel=87_000)


def _kpi(presentation, libelle):
    return next(k.valeur for k in presentation.kpis if k.libelle.startswith(libelle))


def test_le_manque_n_est_jamais_tout_le_revenu_quand_le_net_est_connu():
    r = diagnostiquer(**CLIENT, anciennete_ans=12)
    p = periode_du_jour(r, 105)
    assert p.obligatoire_jour > 0
    assert p.ecart_mensuel < r.arret.besoin_mensuel
    kpi = _kpi(presenter_diagnostic_prevoyance(r), "Arrêt de travail : manque")
    assert kpi != "7 250\xa0€"


def test_au_dessus_des_plafonds_le_chiffre_est_exact_et_le_brut_n_y_change_rien():
    r = diagnostiquer(**CLIENT, anciennete_ans=12)
    avec_brut = diagnostiquer(**CLIENT, anciennete_ans=12, revenu_brut_annuel=115_000)
    assert [p.ecart_mensuel for p in r.arret.periodes] == [p.ecart_mensuel for p in avec_brut.arret.periodes]
    assert r.invalidite.ecart_annuel == avec_brut.invalidite.ecart_annuel
    assert not any(p.au_plus for p in r.arret.periodes)
    assert not r.invalidite.au_plus
    assert not any("salaire brut" in m for m in r.manques)
    assert any(h.startswith("Salaire brut non saisi") and "plafond" in h for h in r.hypotheses)
    kpi = _kpi(presenter_diagnostic_prevoyance(r), "Arrêt de travail : manque")
    assert not kpi.startswith("au plus")


@pytest.mark.parametrize("net", [14_000, 22_000, 30_000, 45_000])
@pytest.mark.parametrize("hausse", [1.0, 1.15, 1.3, 1.8])
def test_sous_les_plafonds_l_ecart_annonce_est_un_maximum_vrai(net, hausse):
    borne = diagnostiquer(statut="salarie", jour=JOUR, annee_naissance=1990, revenu_net_annuel=net, anciennete_ans=3)
    reel = diagnostiquer(
        statut="salarie", jour=JOUR, annee_naissance=1990, revenu_net_annuel=net, anciennete_ans=3,
        revenu_brut_annuel=net * hausse,
    )
    for jour in (5, 20, 50, 105, 300):
        b, x = periode_du_jour(borne, jour), periode_du_jour(reel, jour)
        assert x.ecart_mensuel <= b.ecart_mensuel + 0.01
        if x.ecart_mensuel < b.ecart_mensuel - 0.01:
            assert b.au_plus, (jour, b)
    assert reel.invalidite.ecart_annuel <= borne.invalidite.ecart_annuel + 0.01
    if reel.invalidite.ecart_annuel < borne.invalidite.ecart_annuel - 0.01:
        assert borne.invalidite.au_plus


def test_sous_les_plafonds_la_presentation_dit_au_plus_et_le_brut_manque():
    r = diagnostiquer(statut="salarie", jour=JOUR, annee_naissance=1990, revenu_net_annuel=20_000, anciennete_ans=3)
    pres = presenter_diagnostic_prevoyance(r)
    assert _kpi(pres, "Arrêt de travail : manque").startswith("au plus ")
    assert _kpi(pres, "Invalidité totale").startswith("au moins ")
    assert any("au plus" in ligne for ligne in pres.lecture)
    assert any("salaire brut" in m for m in r.manques)
    donnees = en_donnees(r)
    assert donnees["invalidite"]["au_plus"] is True
    assert any(x["au_plus"] for x in donnees["arret"]["periodes"])


def test_une_anciennete_inconnue_ne_compte_pas_le_maintien_pour_zero_sans_le_dire():
    r = diagnostiquer(**CLIENT)
    assert periode_du_jour(r, 105).au_plus
    assert not periode_du_jour(r, 5).au_plus
    assert not periode_du_jour(r, 200).au_plus
    kpi = _kpi(presenter_diagnostic_prevoyance(r), "Arrêt de travail : manque")
    assert kpi.startswith("au plus ")


def test_un_contrat_sans_montant_fait_de_chaque_ecart_un_maximum():
    r = diagnostiquer(**CLIENT, anciennete_ans=12, contrats_sans_montant=1)
    assert all(p.au_plus for p in r.arret.periodes)
    assert r.invalidite.au_plus
    assert r.deces.au_plus


def test_le_brut_saisi_garde_le_calcul_exact():
    r = diagnostiquer(**CLIENT, anciennete_ans=12, revenu_brut_annuel=20_000)
    assert not any(p.au_plus for p in r.arret.periodes)
    assert not any(h.startswith("Salaire brut non saisi") for h in r.hypotheses)
