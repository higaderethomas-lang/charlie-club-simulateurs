from datetime import date

import pytest

from calculateurs_charlie.fiscalite.assurance_vie_deces import ART_757B, ART_990I, regime_au_deces

JOUR = date(2026, 10, 2)


def _regime(**faits):
    return regime_au_deces(jour=JOUR, **faits)


def test_assure_de_moins_de_70_ans_tout_releve_du_990_i():
    r = _regime(date_ouverture="2012-03-01", naissance_assure="1975-05-04")
    assert r.articles == (ART_990I,)
    assert "990 I" in r.constat and "757 B" not in r.constat
    assert r.a_completer == ""


def test_un_contrat_d_avant_le_13_octobre_1998_garde_ses_primes_hors_taxation():
    r = _regime(date_ouverture="1996-03-01", naissance_assure="1965-05-04")
    assert r.articles == (ART_990I,)
    assert "sauf celles versées avant le 13 octobre 1998, hors taxation" in r.constat


def test_un_contrat_d_avant_le_20_novembre_1991_ignore_l_age_de_l_assure():
    r = _regime(date_ouverture="1989-03-01", naissance_assure="1940-05-04", date_dernier_versement="2015-01-01")
    assert r.articles == (ART_990I,)
    assert "quel que soit l'âge de l'assuré" in r.constat


def test_ouvert_apres_70_ans_tout_releve_du_757_b():
    r = _regime(date_ouverture="2022-03-01", naissance_assure="1950-05-04")
    assert r.articles == (ART_757B,)
    assert r.a_completer == ""


def test_dernier_versement_avant_70_ans_le_757_b_ne_joue_pas():
    r = _regime(date_ouverture="2010-03-01", naissance_assure="1950-05-04", date_dernier_versement="2019-01-01")
    assert r.articles == (ART_990I,)
    assert "avant le 4 mai 2020 (70 ans de l'assuré)" in r.constat


def test_versements_de_part_et_d_autre_des_70_ans_les_deux_regimes_et_le_montant_a_completer():
    r = _regime(date_ouverture="2010-03-01", naissance_assure="1950-05-04", date_dernier_versement="2022-01-01")
    assert r.articles == (ART_990I, ART_757B)
    assert "depuis le 4 mai 2020 : article 757 B" in r.constat
    assert r.a_completer == "montant des primes versées depuis le 4 mai 2020"


def test_un_versement_programme_apres_70_ans_compte_comme_une_prime_apres_70_ans():
    r = _regime(
        date_ouverture="2010-03-01",
        naissance_assure="1950-05-04",
        date_dernier_versement="2019-01-01",
        versements_programmes=True,
    )
    assert r.articles == (ART_990I, ART_757B)


def test_sans_date_de_versement_apres_70_ans_le_757_b_reste_une_possibilite_nommee():
    r = _regime(date_ouverture="2010-03-01", naissance_assure="1950-05-04")
    assert r.articles == (ART_990I,)
    assert "relèverait de l'article 757 B" in r.constat
    assert "s'il y en a" in r.a_completer


@pytest.mark.parametrize(
    ("faits", "manque"),
    [
        ({"date_ouverture": "2012-03-01", "naissance_assure": None}, "date de naissance de l'assuré"),
        ({"date_ouverture": None, "naissance_assure": "1950-05-04"}, "date d'ouverture du contrat, dates des versements"),
        ({"date_ouverture": "1991", "naissance_assure": "1940-05-04"}, "date d'ouverture exacte du contrat"),
    ],
)
def test_ce_qui_manque_pour_trancher_se_nomme_et_rien_n_est_suppose(faits, manque):
    r = _regime(**faits)
    assert r.articles == ()
    assert r.constat == ""
    assert r.a_completer == manque


def test_moins_de_70_ans_sans_date_d_ouverture_le_990_i_et_la_date_a_completer():
    r = _regime(date_ouverture=None, naissance_assure="1980-05-04")
    assert r.articles == (ART_990I,)
    assert r.a_completer == "date d'ouverture du contrat"


def test_les_dates_ecrites_a_la_francaise_et_partielles_se_lisent():
    assert _regime(date_ouverture="01/03/2012", naissance_assure="04/05/1975").articles == (ART_990I,)
    assert _regime(date_ouverture="2023", naissance_assure="1950-05-04").articles == (ART_757B,)


def test_aucun_constat_ne_porte_de_tiret_long():
    cas = [
        {"date_ouverture": "1996-03-01", "naissance_assure": "1965-05-04"},
        {"date_ouverture": "1989-03-01", "naissance_assure": "1940-05-04"},
        {"date_ouverture": "2010-03-01", "naissance_assure": "1950-05-04", "date_dernier_versement": "2022-01-01"},
    ]
    for faits in cas:
        r = _regime(**faits)
        for texte in (r.constat, r.a_completer):
            assert "\u2014" not in texte and "\u2013" not in texte and "\u00b7" not in texte
