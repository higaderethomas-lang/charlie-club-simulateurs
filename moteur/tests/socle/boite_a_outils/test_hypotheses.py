from datetime import date

from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur
from calculateurs_charlie.boite_a_outils.hypotheses import _DUREE_HCSF, _TAUX_DU_CHAMP, hypothese_du_champ

_JOUR = date(2026, 10, 24)


def test_le_taux_d_un_credit_est_le_taux_moyen_du_trimestre_au_journal_officiel():
    valeur, note = hypothese_du_champ("capacite_acquisition", "taux_annuel_pct", _JOUR)
    assert valeur == 4.05
    assert note == "taux moyen du marché publié au Journal officiel, 4e trimestre 2026"
    assert hypothese_du_champ("pret_relais", "taux_relais_pct", _JOUR)[0] == 4.87
    assert hypothese_du_champ("investissement_locatif", "taux_annuel_pct", date(2026, 8, 1))[0] == 3.97
    assert hypothese_du_champ("capacite_acquisition", "taux_annuel_pct", date(2027, 1, 2))[0] == 4.15


def test_un_trimestre_absent_ne_s_extrapole_pas():
    assert hypothese_du_champ("capacite_acquisition", "taux_annuel_pct", date(2027, 4, 1)) is None


def test_la_capacite_d_emprunt_se_mesure_a_la_duree_maximale_du_hcsf():
    assert hypothese_du_champ("capacite_acquisition", "duree_ans", _JOUR) == (
        25, "durée maximale d'un prêt immobilier fixée par le HCSF",
    )


def test_un_rendement_un_horizon_et_un_credit_sans_objet_ne_se_posent_jamais():
    for calcul, cle in (
        ("projection_patrimoine", "taux_financier_pct"),
        ("projection_patrimoine", "horizon_ans"),
        ("epargne", "taux_annuel_pct"),
        ("rente_retraite", "taux_rendement_pct"),
        ("investissement_locatif", "duree_ans"),
        ("credit", "taux_annuel_pct"),
    ):
        assert hypothese_du_champ(calcul, cle, _JOUR) is None, (calcul, cle)


def test_chaque_hypothese_vise_un_champ_du_catalogue_au_bon_genre():
    for calcul, cle in (*_TAUX_DU_CHAMP, *_DUREE_HCSF):
        info = info_calculateur(calcul)
        champ = next(ch for ch in info.champs if ch.cle == cle)
        assert champ.defaut is None, (calcul, cle)
        assert champ.genre in ("nombre", "entier"), (calcul, cle)
