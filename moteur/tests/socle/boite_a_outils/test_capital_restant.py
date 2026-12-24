from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.amortissement import calculer_amortissement, mensualite_annuite
from calculateurs_charlie.boite_a_outils.capital_restant import capital_restant_a_date


def _pret(**surcharge):
    base = dict(
        capital_initial=200_000.0,
        date_premiere_echeance=date(2020, 1, 5),
        date_fin=date(2039, 12, 5),
        taux_annuel_pct=3.0,
    )
    base.update(surcharge)
    return base


def test_depuis_l_origine_le_capital_suit_l_echeancier_du_pret():
    echeancier = calculer_amortissement(
        capital=200_000, taux_annuel_pct=3.0, duree_mois=240
    )
    assert echeancier is not None
    r = capital_restant_a_date(jour=date(2024, 12, 5), **_pret())
    assert r is not None
    assert r.methode == "origine"
    assert r.echeances_ecoulees == 60
    assert r.capital_restant == pytest.approx(
        echeancier.echeancier[4].capital_restant, abs=1.0
    )


def test_avant_la_premiere_echeance_tout_le_capital_est_du():
    r = capital_restant_a_date(jour=date(2019, 12, 20), **_pret())
    assert r is not None
    assert r.capital_restant == pytest.approx(200_000.0)
    assert r.echeances_ecoulees == 0


def test_la_premiere_echeance_compte_le_jour_ou_elle_tombe():
    veille = capital_restant_a_date(jour=date(2020, 1, 4), **_pret())
    jour_j = capital_restant_a_date(jour=date(2020, 1, 5), **_pret())
    assert veille.echeances_ecoulees == 0
    assert jour_j.echeances_ecoulees == 1
    assert jour_j.capital_restant < veille.capital_restant


def test_le_restant_connu_prime_sur_l_origine():
    mensualite = mensualite_annuite(200_000, 3.0, 240)
    r = capital_restant_a_date(
        jour=date(2026, 9, 29),
        capital_restant_connu=120_000.0,
        date_restant_connu=date(2026, 1, 5),
        echeance_hors_assurance=mensualite,
        **_pret(),
    )
    assert r is not None
    assert r.methode == "restant_connu"
    assert r.echeances_ecoulees == 8
    attendu = 120_000.0
    for _ in range(8):
        attendu -= mensualite - attendu * 0.03 / 12
    assert r.capital_restant == pytest.approx(attendu, abs=0.01)


def test_le_jour_meme_du_releve_rend_le_chiffre_du_releve():
    r = capital_restant_a_date(
        jour=date(2026, 1, 5),
        capital_restant_connu=120_000.0,
        date_restant_connu=date(2026, 1, 5),
        echeance_hors_assurance=1_100.0,
        taux_annuel_pct=3.0,
    )
    assert r.capital_restant == pytest.approx(120_000.0)
    assert r.echeances_ecoulees == 0


def test_sans_taux_la_dette_ne_vieillit_pas():
    assert (
        capital_restant_a_date(
            jour=date(2026, 9, 29),
            capital_restant_connu=120_000.0,
            date_restant_connu=date(2026, 1, 5),
            echeance_hors_assurance=1_100.0,
        )
        is None
    )


def test_sans_echeance_un_restant_connu_ne_vieillit_pas():
    assert (
        capital_restant_a_date(
            jour=date(2026, 9, 29),
            capital_restant_connu=120_000.0,
            date_restant_connu=date(2026, 1, 5),
            taux_annuel_pct=3.0,
        )
        is None
    )


def test_on_ne_remonte_pas_le_temps_depuis_un_restant_connu():
    assert (
        capital_restant_a_date(
            jour=date(2025, 6, 1),
            capital_restant_connu=120_000.0,
            date_restant_connu=date(2026, 1, 5),
            echeance_hors_assurance=1_100.0,
            taux_annuel_pct=3.0,
        )
        is None
    )


def test_le_terme_depasse_solde_le_pret():
    r = capital_restant_a_date(jour=date(2040, 3, 1), **_pret())
    assert r is not None
    assert r.capital_restant == 0.0
    assert r.solde is True


def test_a_la_derniere_echeance_il_ne_reste_rien():
    r = capital_restant_a_date(jour=date(2039, 12, 5), **_pret())
    assert r is not None
    assert r.capital_restant == 0.0
    assert r.echeances_ecoulees == 240


def test_un_pret_in_fine_reste_du_en_entier_jusqu_au_terme():
    avant = capital_restant_a_date(
        jour=date(2030, 6, 1),
        type_credit="in_fine",
        capital_initial=150_000.0,
        date_premiere_echeance=date(2022, 1, 5),
        date_fin=date(2034, 1, 5),
    )
    apres = capital_restant_a_date(
        jour=date(2034, 1, 5),
        type_credit="in_fine",
        capital_initial=150_000.0,
        date_premiere_echeance=date(2022, 1, 5),
        date_fin=date(2034, 1, 5),
    )
    assert avant.methode == "in_fine"
    assert avant.capital_restant == pytest.approx(150_000.0)
    assert apres.capital_restant == 0.0
    assert apres.solde is True


def test_un_in_fine_sans_terme_ne_conclut_pas():
    assert (
        capital_restant_a_date(
            jour=date(2030, 6, 1), type_credit="in_fine", capital_initial=150_000.0
        )
        is None
    )


def test_une_echeance_trimestrielle_avance_par_trimestre():
    r = capital_restant_a_date(
        jour=date(2026, 9, 29),
        capital_restant_connu=90_000.0,
        date_restant_connu=date(2026, 1, 5),
        echeance_hors_assurance=3_000.0,
        taux_annuel_pct=4.0,
        periodicite="trimestrielle",
    )
    assert r is not None
    assert r.echeances_ecoulees == 2
    attendu = 90_000.0
    for _ in range(2):
        attendu -= 3_000.0 - attendu * 0.01
    assert r.capital_restant == pytest.approx(attendu, abs=0.01)


def test_une_periodicite_inconnue_est_refusee():
    assert capital_restant_a_date(jour=date(2026, 1, 1), periodicite="hebdomadaire", **_pret()) is None


def test_une_echeance_qui_ne_couvre_pas_l_interet_ne_fait_pas_monter_la_dette():
    r = capital_restant_a_date(
        jour=date(2027, 1, 5),
        capital_restant_connu=100_000.0,
        date_restant_connu=date(2026, 1, 5),
        echeance_hors_assurance=100.0,
        taux_annuel_pct=6.0,
    )
    assert r is not None
    assert r.capital_restant == pytest.approx(100_000.0)


@pytest.mark.parametrize(
    "lu_le, jour, attendues",
    [
        (date(2025, 12, 31), date(2026, 9, 30), 9),
        (date(2025, 12, 31), date(2026, 9, 29), 8),
        (date(2026, 1, 31), date(2026, 2, 28), 1),
        (date(2026, 8, 31), date(2026, 9, 30), 1),
        (date(2026, 1, 15), date(2026, 2, 14), 0),
        (date(2026, 1, 15), date(2026, 2, 15), 1),
    ],
)
def test_une_echeance_tombe_le_dernier_jour_d_un_mois_court(lu_le, jour, attendues):
    r = capital_restant_a_date(
        jour=jour,
        capital_restant_connu=200_000.0,
        date_restant_connu=lu_le,
        echeance_hors_assurance=1_500.0,
        taux_annuel_pct=3.0,
    )
    assert r is not None and r.echeances_ecoulees == attendues


def test_avant_la_date_du_releve_l_echeancier_d_origine_repond():
    r = capital_restant_a_date(
        jour=date(2026, 1, 1),
        capital_restant_connu=150_000.0,
        date_restant_connu=date(2026, 6, 15),
        echeance_hors_assurance=1_100.0,
        **_pret(),
    )
    assert r is not None and r.methode == "origine"
    assert r.capital_restant > 150_000.0


def test_l_assurance_d_une_echeance_trimestrielle_compte_trois_mois():
    from types import SimpleNamespace

    from calculateurs_charlie.boite_a_outils.capital_restant import capital_du_credit

    commun = dict(
        type="immobilier", capital_restant_du=200_000.0,
        date_capital_restant_du="2026-01-05", capital_initial=None, date_debut=None,
        date_fin="2044-01-05", taux_nominal=3.0, periodicite_echeance="trimestrielle",
    )
    avec_assurance = SimpleNamespace(
        **commun, mensualite_hors_assurance=None, mensualite=3_300.0, cout_assurance_mensuel=100.0,
    )
    hors_assurance = SimpleNamespace(
        **commun, mensualite_hors_assurance=3_000.0, mensualite=None, cout_assurance_mensuel=None,
    )
    jour = date(2026, 9, 29)
    a, b = capital_du_credit(avec_assurance, jour), capital_du_credit(hors_assurance, jour)
    assert a.recalcule and a.valeur == b.valeur
    assert not a.assurance_inconnue


def test_une_assurance_inconnue_se_dit():
    from types import SimpleNamespace

    from calculateurs_charlie.boite_a_outils.capital_restant import capital_du_credit
    from calculateurs_charlie.boite_a_outils.preremplissage import capital_du_jour

    credit = SimpleNamespace(
        type="immobilier", capital_restant_du=200_000.0,
        date_capital_restant_du="2026-01-05", capital_initial=None, date_debut=None,
        date_fin=None, taux_nominal=3.0, periodicite_echeance=None,
        mensualite_hors_assurance=None, mensualite=1_100.0, cout_assurance_mensuel=None,
    )
    jour = date(2026, 9, 29)
    assert capital_du_credit(credit, jour).assurance_inconnue
    avec_terme = SimpleNamespace(**{**vars(credit), "date_fin": "2044-01-05"})
    assert not capital_du_credit(avec_terme, jour).assurance_inconnue
    _valeur, detail = capital_du_jour(credit, jour)
    assert detail == (
        "capital restant dû recalculé au 29/09/2026, mensualité retenue assurance "
        "comprise (assurance non connue)"
    )
