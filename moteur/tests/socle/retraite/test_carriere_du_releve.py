from calculateurs_charlie.retraite.releve import carriere_du_releve, ligne_de_base_alignee
from calculateurs_charlie.schemas.fiche_client import LigneCarriere


def _l(annee, regime, revenu=None, trimestres=None, points=None, **k):
    return LigneCarriere(
        annee=annee, regime=regime, revenu=revenu, trimestres=trimestres, points=points, **k
    )


def test_le_moteur_additionne_les_seules_bases_alignees():
    c = carriere_du_releve([
        _l(2012, "Régime général", 31_250.0, 4),
        _l(2012, "Régime général", 2_100.0, 0),
        _l(2012, "Indépendants (SSI)", 5_000.0, 1),
        _l(2012, "Agirc-Arrco", 33_350.0, None, 120.0),
        _l(2012, "Retraite complémentaire des indépendants", 5_000.0, None, 40.0),
        _l(2013, "Fonction publique d'État", 20_000.0, 4),
    ])
    assert c.salaires == {2012: 38_350.0}
    assert c.trimestres == {2012: 4}
    assert c.derniere_annee == 2012


def test_une_ligne_sans_regime_n_entre_que_sans_points():
    assert ligne_de_base_alignee(LigneCarriere(annee=2010, nature="Chômage")) is True
    c = carriere_du_releve([
        LigneCarriere(annee=2010, revenu=20_000.0, trimestres=4),
        LigneCarriere(annee=2010, revenu=20_000.0, points=90.0),
    ])
    assert c.salaires == {2010: 20_000.0}


def test_une_annee_a_confirmer_est_signalee():
    c = carriere_du_releve([
        _l(2010, "Régime général", 20_000.0, 4),
        _l(2011, "Régime général", 21_000.0, 4, a_confirmer=True),
    ])
    assert c.a_confirmer == (2011,)


def test_un_tableau_tronque_ne_couvre_pas_la_carriere():
    lignes = [_l(a, "Régime général", 30_000.0, 4) for a in range(2016, 2026)]
    c = carriere_du_releve(lignes)
    assert c.trimestres_du_tableau == 40
    assert c.couvre(44) is True
    assert c.couvre(150) is False
    assert c.couvre(None) is True
