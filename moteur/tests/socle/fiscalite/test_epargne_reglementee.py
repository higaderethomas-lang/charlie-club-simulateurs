from datetime import date

from calculateurs_charlie.fiscalite.epargne_reglementee import livret_en_vigueur


def test_le_livret_a_au_taux_de_l_arrete_du_28_juillet_2026():
    l = livret_en_vigueur("livret_a", date(2026, 10, 8))
    assert l.taux_pct == 1.7
    assert l.depuis == date(2026, 8, 1)
    assert l.plafond == 22_950.0
    assert livret_en_vigueur("ldds", date(2026, 10, 8)).plafond == 12_000.0
    assert livret_en_vigueur("lep", date(2026, 10, 8)).taux_pct == 2.5


def test_une_date_avant_la_table_ne_devine_rien():
    assert livret_en_vigueur("livret_a", date(2026, 7, 31)) is None
    assert livret_en_vigueur("livret_inconnu", date(2026, 10, 8)) is None
    assert livret_en_vigueur("livret_a", None) is None
