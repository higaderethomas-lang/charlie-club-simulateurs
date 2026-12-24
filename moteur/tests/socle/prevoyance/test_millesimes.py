from datetime import date

from calculateurs_charlie.prevoyance import independants as I
from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.prevoyance.diagnostic import diagnostiquer


def test_une_annee_chargee_l_est_dans_toutes_ses_tables_annuelles():
    for annee in P.ANNEES_CHARGEES:
        assert P.pass_annuel(annee) is not None
        assert annee in I.IJ_SSI_SEUIL and annee in I.INVALIDITE_SSI


def test_avant_avril_2027_rien_n_est_a_charger():
    assert P.a_charger(date(2026, 12, 31)) == ()


def test_au_printemps_2027_le_diagnostic_garde_les_montants_publies_et_le_dit():
    r = diagnostiquer(statut="salarie", jour=date(2027, 5, 3))
    assert r.annee_bareme == 2026
    assert r.deces.capitaux_total == 4_009.0
    assert any("1er avril 2027" in h for h in r.hypotheses)
    assert any("plafond de la sécurité sociale et le Smic de 2027" in h for h in r.hypotheses)


def test_une_ligne_datee_du_1er_avril_2027_prend_effet_a_sa_date(monkeypatch):
    monkeypatch.setattr(P, "CAPITAL_DECES_REGIME_GENERAL", P.CAPITAL_DECES_REGIME_GENERAL + ((date(2027, 4, 1), 9_999.0),))
    monkeypatch.setattr(P, "INVALIDITE_REGIME_GENERAL", P.INVALIDITE_REGIME_GENERAL + ((date(2027, 4, 1), P.INVALIDITE_REGIME_GENERAL[-1][1]),))
    monkeypatch.setattr(P, "VEUVAGE", P.VEUVAGE + ((date(2027, 4, 1), P.VEUVAGE[-1][1]),))
    assert diagnostiquer(statut="salarie", jour=date(2027, 3, 31)).deces.capitaux_total == 4_009.0
    r = diagnostiquer(statut="salarie", jour=date(2027, 4, 1))
    assert r.deces.capitaux_total == 9_999.0
    assert not any("1er avril 2027" in h for h in r.hypotheses)
