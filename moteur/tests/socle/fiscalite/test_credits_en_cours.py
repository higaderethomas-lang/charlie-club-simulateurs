from datetime import date

from calculateurs_charlie.fiscalite.revenu_du_foyer import credit_en_cours, credits_en_cours
from calculateurs_charlie.schemas.fiche_client import Credit

JOUR = date(2026, 10, 5)


def test_un_credit_termine_ou_a_confirmer_n_est_pas_en_cours():
    en_cours = Credit(type="immobilier", mensualite=900.0, date_fin="2041-12-05", statut="extrait")
    termine = Credit(type="consommation", mensualite=500.0, date_fin="2025-03-31", statut="extrait")
    a_confirmer = Credit(type="consommation", mensualite=300.0, statut="a_confirmer")
    sans_fin = Credit(type="consommation", mensualite=200.0, statut="extrait")
    partielle = Credit(type="consommation", mensualite=100.0, date_fin="2025-03", statut="extrait")
    assert credits_en_cours([en_cours, termine, a_confirmer, sans_fin, partielle], JOUR) == [
        en_cours, sans_fin, partielle,
    ]


def test_le_jour_de_fin_est_encore_un_jour_en_cours():
    credit = Credit(type="consommation", mensualite=500.0, date_fin="2026-10-05", statut="extrait")
    assert credit_en_cours(credit, JOUR)
    assert not credit_en_cours(credit, date(2026, 10, 6))
    assert credits_en_cours(None, JOUR) == []
