from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS
from calculateurs_charlie.boite_a_outils.note_calcul import groupe_par_milliers, unite_du_champ


def test_l_unite_de_chaque_nombre_du_catalogue_se_decide():
    unites = {
        (c.cle, ch.cle): unite_du_champ(ch)
        for c in CALCULATEURS
        for ch in c.champs
        if ch.genre in ("nombre", "entier")
    }
    assert set(unites.values()) <= {"euros", "pourcent", "ans", "mois", "age", "annee", "nombre"}
    attendus = {
        ("impot_revenu", "revenu_imposable"): "euros",
        ("impot_revenu", "nombre_parts"): "nombre",
        ("impot_revenu", "enfants"): "nombre",
        ("impot_revenu", "annee_revenus"): "annee",
        ("credit", "taux_annuel_pct"): "pourcent",
        ("credit", "duree_ans"): "ans",
        ("tableau_amortissement", "differe_mois"): "mois",
        ("donation", "age_donateur"): "age",
        ("budget", "personnes_foyer"): "nombre",
        ("projection_patrimoine", "horizon_ans"): "ans",
        ("projection_patrimoine", "pret_1_annee_fin"): "annee",
        ("projection_patrimoine", "annee_retraite"): "annee",
        ("projection_patrimoine", "apport_annee"): "annee",
        ("projection_patrimoine", "pret_2_capital"): "euros",
        ("societe_civile", "annee"): "annee",
        ("cession_titres", "parts_cedees"): "nombre",
    }
    for cle, unite in attendus.items():
        assert unites[cle] == unite, cle


def test_aucun_pourcentage_ne_se_groupe_par_milliers():
    taux = [ch for c in CALCULATEURS for ch in c.champs if "_pct" in ch.cle and ch.genre == "nombre"]
    assert any(ch.cle == "recu_variation_france_pct_client" for ch in taux)
    assert not any(groupe_par_milliers(ch) for ch in taux)
