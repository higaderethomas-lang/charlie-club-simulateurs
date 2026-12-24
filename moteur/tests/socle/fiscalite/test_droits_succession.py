"""Succession sur part déclarée, posée à la main sur les art. 777, 779, 788, 796-0 bis, 990 I et 757
B du CGI.
"""
from calculateurs_charlie.fiscalite.droits_succession import calculer_succession


def test_le_cas_type_enfant_avec_assurance_vie_avant_70():
    r = calculer_succession(
        part_taxable=400_000, lien="enfant", capitaux_avant_70=200_000
    )
    assert r is not None
    assert r.droits_succession == 58_194.0
    assert r.prelevement_990i == 9_500.0
    assert r.total == 67_694.0
    assert r.net_transmis == 532_306.0
    assert r.taux_global_pct == 11.3


def test_le_conjoint_est_exonere_de_tout():
    r = calculer_succession(
        part_taxable=500_000, lien="epoux_pacs", capitaux_avant_70=300_000
    )
    assert r is not None
    assert r.exonere is True
    assert r.total == 0.0
    assert r.net_transmis == 800_000.0


def test_le_990i_passe_a_31_25_au_dela_de_700_000_apres_abattement():
    r = calculer_succession(
        part_taxable=0, lien="enfant", capitaux_avant_70=1_000_000
    )
    assert r is not None
    assert r.prelevement_990i == 186_094.0


def test_les_primes_apres_70_reintegrent_l_assiette_au_dela_de_30_500():
    r = calculer_succession(
        part_taxable=100_000, lien="enfant", primes_apres_70=50_000
    )
    assert r is not None
    assert r.primes_apres_70_reintegrees == 19_500.0
    assert r.droits_succession == 2_094.0
    assert any("30\u202f500\xa0€" in a for a in r.avertissements)


def test_le_petit_enfant_en_succession_n_a_que_1_594():
    """L'abattement de 31 865 (art. 790 B) ne vaut que pour une donation ; en succession, l'art. 788
    IV s'applique.
    """
    r = calculer_succession(part_taxable=50_000, lien="petit_enfant")
    assert r is not None
    assert r.abattement_applique == 1_594.0
    assert r.droits_succession == 7_876.0


def test_l_abattement_handicap_se_cumule():
    r = calculer_succession(part_taxable=200_000, lien="enfant", handicap=True)
    assert r is not None
    assert r.droits_succession == 0.0


def test_le_rappel_des_donations_pousse_la_part_dans_les_tranches_suivantes():
    sans = calculer_succession(
        part_taxable=100_000, lien="enfant", abattement_consomme=100_000,
    )
    avec = calculer_succession(
        part_taxable=100_000, lien="enfant", abattement_consomme=100_000,
        base_taxable_anterieure=200_000,
    )
    assert sans is not None and avec is not None
    assert sans.droits_succession == 18_194
    assert avec.droits_succession == 20_000


def test_les_refus():
    assert calculer_succession(part_taxable=None, lien="enfant") is None
    assert calculer_succession(part_taxable=100_000, lien="cousin") is None
    assert calculer_succession(part_taxable=0, lien="enfant") is None
    assert calculer_succession(part_taxable=-1, lien="enfant") is None
    assert (
        calculer_succession(
            part_taxable=100_000, lien="enfant", base_taxable_anterieure=-1
        )
        is None
    )


def test_le_parent_au_4e_degre_a_1_594_et_55_pct():
    """Cousin germain en succession : abattement 1 594 (788 IV) puis 55 % (art. 777). Part de 10 000
    : base 8 406, droits 4 623.
    """
    r = calculer_succession(part_taxable=10_000, lien="parent_4e_degre")
    assert r is not None
    assert r.abattement_applique == 1_594.0
    assert r.droits_succession == 4_623.0


def test_757b_global_reparti_entre_heritiers_de_meme_part():
    r = calculer_succession(
        part_taxable=500_000, lien="enfant", capitaux_avant_70=300_000,
        primes_apres_70=100_000, beneficiaires_757b=2,
    )
    assert r is not None
    assert r.primes_apres_70_reintegrees == 84_750.0
    assert r.droits_succession == 95_144.0
    assert r.prelevement_990i == 29_500.0
    assert r.total == 124_644.0
    assert any("parts égales entre les 2 héritiers" in a for a in r.avertissements)
    declare = calculer_succession(
        part_taxable=500_000, lien="enfant", primes_apres_70=100_000,
        abattement_757b_disponible=30_500, beneficiaires_757b=2,
    )
    assert declare.primes_apres_70_reintegrees == 69_500.0
