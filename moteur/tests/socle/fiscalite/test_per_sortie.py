"""La sortie du PER, sur des cas refaits à la main au barème des revenus 2025 (art. 197 : 11 600 / 29
579 / 84 577 / 181 917 ; 0, 11, 30, 41, 45 %).

Le foyer de référence : célibataire, une part, 40 000 EUR de revenu imposable hors PER. Sans le
PER : 17 979 x 11 % + 10 421 x 30 % = 1 977,69 + 3 126,30 = 5 104 EUR.
"""
import pytest

from calculateurs_charlie.fiscalite.per_sortie import regime_au_deces, simuler_sortie_per

FOYER = dict(revenu_imposable=40_000, nombre_parts=1, situation="celibataire", annee_revenus=2025)


def test_le_capital_en_une_fois_et_le_systeme_du_quotient():
    """PER de 100 000 : 80 000 de versements déduits, 20 000 de gains. Ajout direct : revenu porté à
    120 000 : 1 977,69 + 54 998 x 30 % + 35 423 x 41 % = 33 000,52, soit 27 897 de plus. Système
    du quotient (art. 163-0 A ; BOI-RSA-PENS-30- 10-20, § 100) : 4 x [impôt de 60 000 (11 104) - 5
    104] = 24 000, retenu. Gains : 12,8 % = 2 560 ; prélèvements sociaux des placements au taux
    voté le plus récent = 3 720. Net : 100 000 - 30 280 = 69 720.
    """
    r = simuler_sortie_per(capital=100_000, versements_deduits=80_000, **FOYER)
    assert r.impot_sans_per == 5_104.0
    c = r.capital_total
    assert c.impot_bareme_sans_quotient == 27_897.0
    assert c.quotient_retenu
    assert c.impot_bareme == 24_000.0
    assert c.impot_gains == 2_560.0
    assert c.prelevements_sociaux == 3_720.0
    assert c.net == 69_720.0


def test_le_quotient_n_est_pas_retenu_quand_il_ne_gagne_rien():
    r = simuler_sortie_per(capital=5_000, versements_deduits=4_000, **FOYER)
    assert r.capital_total.impot_bareme == 1_200.0
    assert not r.capital_total.quotient_retenu


def test_le_capital_fractionne_etale_la_part_au_bareme():
    r = simuler_sortie_per(capital=100_000, versements_deduits=80_000, fractionnement_ans=4, **FOYER)
    c = r.capital_total
    assert c.impot_bareme == 24_000.0
    assert [a.impot_bareme for a in c.annees] == [6_000.0] * 4
    assert c.net == 69_720.0


def test_les_versements_non_deduits_ne_sont_pas_imposes():
    r = simuler_sortie_per(capital=100_000, versements_deduits=0, versements_non_deduits=80_000, **FOYER)
    assert r.capital_total.impot_bareme == 0.0
    assert r.capital_total.impot_gains == 2_560.0


def test_un_accident_de_la_vie_n_acquitte_que_les_prelevements_sociaux():
    r = simuler_sortie_per(capital=100_000, versements_deduits=80_000, cas="accident_de_la_vie", **FOYER)
    assert r.capital_total.impot_bareme == 0.0
    assert r.capital_total.impot_gains == 0.0
    assert r.capital_total.prelevements_sociaux == 3_720.0
    assert r.capital_total.net == 96_280.0


def test_la_residence_principale_suit_la_sortie_en_capital():
    a = simuler_sortie_per(capital=100_000, versements_deduits=80_000, cas="residence_principale", **FOYER)
    b = simuler_sortie_per(capital=100_000, versements_deduits=80_000, **FOYER)
    assert a.capital_total.imposition == b.capital_total.imposition
    assert a.rente is None


def test_la_rente_hybride_pension_et_titre_onereux():
    """Taux de conversion 4 %, liquidation à 64 ans : rente de 4 000. Versements de 60 000 déduits et
    20 000 non déduits : la rente se partage au prorata des VERSEMENTS, gains compris (art. 158, 5
    b quinquies du CGI) : 3 000 au régime des pensions, 1 000 à titre onéreux. Abattement de 10 %
    : 300, porté au plancher de 454 (revenus 2025). Base : 3 000 - 454 + 1 000 x 40 % = 2 946,
    imposée à 30 % : 884. Prélèvements sociaux sur la fraction de 40 %, aux taux votés les plus
    récents (2026) : 1 600 x 18,6 % = 297,60. Net : 4 000 - 884 - 298 = 2 818.
    """
    r = simuler_sortie_per(
        capital=100_000, versements_deduits=60_000, versements_non_deduits=20_000,
        taux_conversion_pct=4, age_liquidation=64, **FOYER,
    )
    rv = r.rente
    assert rv.rente_annuelle_brute == 4_000.0
    assert (rv.part_titre_gratuit, rv.part_titre_onereux) == (3_000.0, 1_000.0)
    assert rv.abattement_pension == 454.0
    assert rv.base_impot == 2_946.0
    assert rv.impot_revenu == 884.0
    assert rv.prelevements_sociaux == 298.0
    assert rv.rente_annuelle_nette == 2_818.0


def test_le_mixte_partage_capital_et_rente():
    r = simuler_sortie_per(
        capital=100_000, versements_deduits=80_000, taux_conversion_pct=4, age_liquidation=64,
        part_capital_mixte_pct=50, **FOYER,
    )
    assert r.mixte_capital.capital == pytest.approx(50_000)
    assert r.mixte_rente.rente_annuelle_brute == 2_000.0


def test_une_moins_value_n_invente_aucun_gain():
    r = simuler_sortie_per(capital=90_000, versements_deduits=100_000, **FOYER)
    assert r.gains == 0.0
    assert r.capital_total.part_versements_deduits == pytest.approx(90_000)


def test_le_regime_au_deces_suit_l_age_au_deces():
    assert "990 I" in regime_au_deces("assurance", 65)
    assert "757 B" in regime_au_deces("assurance", 75)
    assert "succession" in regime_au_deces("compte_titres", 65)


def test_les_refus():
    assert simuler_sortie_per(capital=None, versements_deduits=0, **FOYER) is None
    assert simuler_sortie_per(capital=1_000, versements_deduits=0, cas="autre", **FOYER) is None
    assert simuler_sortie_per(capital=1_000, versements_deduits=0, fractionnement_ans=40, **FOYER) is None
    assert simuler_sortie_per(
        capital=1_000, versements_deduits=0, revenu_imposable=None, nombre_parts=1,
        situation="celibataire", annee_revenus=2025,
    ) is None
