from calculateurs_charlie.fiscalite.droit_partage import calculer_droit_partage


def test_le_divorce_est_a_1_10():
    r = calculer_droit_partage(actif_net_partage=600_000, nature="divorce_pacs")
    assert r is not None
    assert r.taux_pct == 1.10
    assert r.droit == 6_600.0


def test_les_autres_partages_sont_a_2_50():
    r = calculer_droit_partage(actif_net_partage=600_000, nature="autre")
    assert r is not None
    assert r.taux_pct == 2.50
    assert r.droit == 15_000.0


def test_les_refus():
    assert calculer_droit_partage(actif_net_partage=None, nature="autre") is None
    assert calculer_droit_partage(actif_net_partage=0, nature="autre") is None
    assert calculer_droit_partage(actif_net_partage=100_000, nature="vente") is None
