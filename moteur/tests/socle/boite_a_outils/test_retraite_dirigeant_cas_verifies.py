from datetime import date

from cas_dirigeant import CAS, evaluateur_rejoue

from calculateurs_charlie.boite_a_outils.dirigeant import calculer_remuneration_dirigeant
from calculateurs_charlie.boite_a_outils.presentation import presenter_remuneration_dirigeant
from calculateurs_charlie.boite_a_outils.presentation_prevoyance import (
    diagnostiquer_depuis_le_formulaire,
    presenter_diagnostic_prevoyance,
)
from calculateurs_charlie.boite_a_outils.rente import calculer_rente
from calculateurs_charlie.fiscalite.per_sortie import simuler_sortie_per

FOYER = dict(revenu_imposable=40_000, nombre_parts=1, situation="celibataire", annee_revenus=2025)


def test_la_rente_d_un_per_tout_deduit_est_une_pension_gains_compris():
    rv = simuler_sortie_per(
        capital=100_000, versements_deduits=80_000, taux_conversion_pct=4, age_liquidation=64,
        **FOYER,
    ).rente
    assert (rv.part_titre_gratuit, rv.part_titre_onereux) == (4_000.0, 0.0)
    assert rv.base_impot == 3_546.0
    assert rv.impot_revenu == 1_064.0
    assert rv.taux_ps_pct == 18.6
    assert rv.prelevements_sociaux == 298.0
    assert rv.rente_annuelle_nette == 2_638.0


def test_la_rente_d_un_per_sans_deduction_est_toute_a_titre_onereux():
    rv = simuler_sortie_per(
        capital=100_000, versements_deduits=0, versements_non_deduits=80_000,
        taux_conversion_pct=4, age_liquidation=64, **FOYER,
    ).rente
    assert (rv.part_titre_gratuit, rv.part_titre_onereux) == (0.0, 4_000.0)
    assert rv.abattement_pension == 0.0
    assert rv.base_impot == 1_600.0  # 40 % de la rente (art. 158, 6 : 60 à 69 ans)


def test_les_gains_d_une_sortie_en_capital_supportent_les_prelevements_de_2026():
    r = simuler_sortie_per(capital=100_000, versements_deduits=80_000, **FOYER)
    assert r.taux_ps_pct == 18.6
    assert r.capital_total.prelevements_sociaux == 3_720.0


def test_le_dividende_du_dirigeant_supporte_les_prelevements_de_l_annee_de_son_versement():
    r, motif = calculer_remuneration_dirigeant(
        **CAS["president_metropole"], evaluateur=evaluateur_rejoue()
    )
    assert motif is None
    assert r.taux_ps_pct == 18.6
    assert r.scenario.prelevements_sociaux_dividendes == 7_765.5
    sans = calculer_remuneration_dirigeant(
        **CAS["president_sans_remuneration"], evaluateur=evaluateur_rejoue()
    )[0].scenario
    assert sans.revenu_disponible == round(116_750 * (1 - 0.314), 2)
    hypotheses = " ".join(presenter_remuneration_dirigeant(r).hypotheses)
    assert "même année" not in hypotheses
    assert "approbation des comptes" in hypotheses
    assert "18,6" in hypotheses


_RENTE = dict(capital=300_000, age_depart=64, age_cible=90, taux_rendement_pct=3.0)


def test_la_rente_a_venir_supporte_les_prelevements_de_2026():
    r = calculer_rente(
        **_RENTE, origine_capital="per_versements_deduits", tmi_pct=30.0, annee_versement=2025
    )
    f = r.fiscalite
    assert f is not None and r.motif_sans_fiscalite is None
    assert f.taux_ps_pct == 18.6
    assert f.prelevements_sociaux == round(f.base_prelevements_sociaux * 0.186)


def test_sans_fiscalite_la_rente_en_dit_la_vraie_cause():
    a_venir = calculer_rente(
        **_RENTE, origine_capital="per_versements_deduits", tmi_pct=30.0, annee_versement=2027
    )
    assert a_venir.fiscalite is None
    assert "pas encore publié pour les revenus 2027" in a_venir.motif_sans_fiscalite
    assert "Saisir l'année 2025 ou 2026" in a_venir.motif_sans_fiscalite
    sans_annee = calculer_rente(**_RENTE, origine_capital="capital_prive", tmi_pct=30.0)
    assert sans_annee.motif_sans_fiscalite == (
        "Fiscalité non calculée : renseigner l'année de versement."
    )
    rien = calculer_rente(**_RENTE)
    assert rien.motif_sans_fiscalite == (
        "Fiscalité non calculée : renseigner l'origine du capital, la tranche marginale "
        "du foyer et l'année de versement."
    )


def test_le_besoin_en_capital_au_deces_se_lit_avec_sa_preposition():
    r = diagnostiquer_depuis_le_formulaire(
        {
            "statut": "salarie", "annee_naissance": 1980, "revenu_brut_annuel": 60_000,
            "revenu_net_annuel": 46_800, "capital_restant_du": 150_000,
            "capital_assure_deces": 120_000,
        },
        date(2026, 10, 14),
    )
    lecture = " ".join(presenter_diagnostic_prevoyance(r).lecture)
    assert "un besoin en capital de 30" in lecture
    assert "un besoin en capital de de" not in lecture


def test_les_trois_partages_du_dirigeant_se_comparent_cote_a_cote():
    r, _ = calculer_remuneration_dirigeant(**CAS["gerant_metropole"], evaluateur=evaluateur_rejoue())
    t = presenter_remuneration_dirigeant(r).tableaux[-1]
    assert t.titre == "Les partages comparés"
    assert [l[0] for l in t.lignes] == [
        "Tout en rémunération", "Partage demandé", "Tout en dividendes", "Meilleur partage",
    ]
    assert len(t.colonnes) == 5 and t.colonnes[-1] == "Revenu disponible"
