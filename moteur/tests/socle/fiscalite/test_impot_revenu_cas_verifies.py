"""Chaque attendu est refait à la main depuis le texte du millésime (revenus 2025, loi de finances
pour 2026, art. 197 du CGI en vigueur depuis le 2026-02-21) : barème 11 600 / 29 579 / 84 577 /
181 917, demi-part 1 807, parent isolé 4 262, case L 1 079, décote 897 / 1 483 et 45,25 %,
réfaction 30 % plafonnée à 2 450 (Guadeloupe, Martinique, La Réunion) et 40 % plafonnée à 4 050
(Guyane, Mayotte), déduction de 10 % des salaires 509 / 14 555, des pensions 454 / 4 439, PASS 46
368 (2024) et 47 100 (2025), prélèvements sociaux 18,6 % sur les revenus du patrimoine dès les
revenus 2025 et 17,2 % sur les produits de placement perçus en 2025 (LFSS 2026, art. 12).
"""

from __future__ import annotations

import pytest

from calculateurs_charlie.boite_a_outils.diagnostic_ir import calculer_depuis_parametres
from calculateurs_charlie.boite_a_outils.presentation import (
    presenter_cession_titres,
    presenter_impot_revenu,
    presenter_lmnp,
)
from calculateurs_charlie.fiscalite.cession_titres import calculer_cession_titres
from calculateurs_charlie.fiscalite.flat_tax import comparer_flat_tax_bareme
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.fiscalite.lmnp import comparer_regimes_lmnp
from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction

MQ = "guadeloupe_martinique_reunion"


def _kpi(presentation, libelle: str) -> str:
    for k in presentation.kpis:
        if k.libelle == libelle:
            return k.valeur
    raise AssertionError(f"KPI absent : {libelle}")


def _euros(texte: str) -> int:
    return int("".join(c for c in texte if c.isdigit()))


def test_couple_martinique_deux_enfants_62000_38000_a_l_euro():
    pres, refus = calculer_depuis_parametres({
        "situation": "couple", "enfants": 2, "domicile": MQ, "annee_revenus": 2025,
        "salaires_1": 62_000, "salaires_2": 38_000,
    })
    assert refus is None
    assert _euros(_kpi(pres, "Impôt sur le revenu net")) == 7_144
    assert _kpi(pres, "Tranche marginale") == "30 %"
    texte = " ".join(pres.lecture)
    assert "2 450" in texte.replace(" ", " ")
    assert "3 614" in texte.replace(" ", " ")
    r = calculer_impot_revenu(
        revenu_imposable=90_000, nombre_parts=3, annee_revenus=2025,
        situation="couple", domicile=MQ,
    )
    assert (r.impot_brut, r.refaction_outre_mer, r.decote, r.impot_du) == (9_594, 2_450, 0, 7_144)


@pytest.mark.parametrize(
    ("params", "attendu"),
    [
        ({"revenu_imposable": 120_000, "nombre_parts": 1, "situation": "celibataire"}, 33_001),
        ({"revenu_imposable": 20_000, "nombre_parts": 1, "situation": "celibataire"}, 445),
        ({"revenu_imposable": 40_000, "nombre_parts": 2, "situation": "couple"}, 1_201),
        ({"revenu_imposable": 40_000, "nombre_parts": 2, "situation": "couple", "domicile": MQ}, 397),
        ({"revenu_imposable": 150_000, "nombre_parts": 2.5, "situation": "couple",
          "domicile": "guyane_mayotte"}, 25_351),
    ],
)
def test_calcul_rapide_cas_complet(params, attendu):
    r = calculer_impot_revenu(annee_revenus=2025, **params)
    assert r.impot_du == attendu


def test_parent_isole_case_t_plafond_propre_4262():
    pres, refus = calculer_depuis_parametres({
        "situation": "celibataire", "enfants": 1, "parent_isole": True,
        "salaires_1": 66_667, "annee_revenus": 2025,
    })
    assert refus is None
    assert _euros(_kpi(pres, "Impôt sur le revenu net")) == 6_842


def test_case_l_martinique_pension_decote_apres_refaction():
    """Veuve née en 1950, case L, 40 000 de pension (-4 000) : 36 000, 1,5 part. Droits 3 903,99 à 1
    part moins 1 079 = 2 825 ; réfaction 848 ; décote 2 : 1 975.
    """
    pres, refus = calculer_depuis_parametres({
        "situation": "veuf", "vivant_seul": True, "naissance_1": 1950,
        "pensions_1": 40_000, "annee_revenus": 2025, "domicile": MQ,
    })
    assert refus is None
    assert _euros(_kpi(pres, "Impôt sur le revenu net")) == 1_975


def test_cehr_celibataire_400000_de_salaires():
    pres, refus = calculer_depuis_parametres({
        "situation": "celibataire", "annee_revenus": 2025, "salaires_1": 400_000,
    })
    assert refus is None
    assert _euros(_kpi(pres, "Impôt sur le revenu net")) == 154_037


def test_dans_la_decote_l_euro_deduit_economise_plus_que_la_tranche():
    r = calculer_impot_revenu(
        revenu_imposable=40_000, nombre_parts=2, annee_revenus=2025, situation="couple",
    )
    assert r.tmi_pct == 11.0
    assert r.taux_euro_deduit_pct == 16.0
    ligne = presenter_impot_revenu(r).lecture[1]
    assert "décote" in ligne and "16 %" in ligne and "économise ce taux" not in ligne


def test_hors_decote_et_refaction_plafonnee_la_tranche_dit_vrai():
    r = calculer_impot_revenu(
        revenu_imposable=90_000, nombre_parts=3, annee_revenus=2025,
        situation="couple", domicile=MQ,
    )
    assert r.taux_euro_deduit_pct is None
    assert "économise ce taux" in presenter_impot_revenu(r).lecture[1]


def test_impot_efface_par_la_decote_l_euro_deduit_n_economise_rien():
    r = calculer_impot_revenu(
        revenu_imposable=14_000, nombre_parts=1, annee_revenus=2025, situation="celibataire",
    )
    assert r.impot_du == 0
    assert "n'économise rien" in presenter_impot_revenu(r).lecture[1]


def test_per_salarie_tns_et_mutualisation():
    sal = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=80_000,
        revenu_imposable=72_000, nombre_parts=1, situation="celibataire",
        annee_revenus=2025, avant_frais_professionnels=True,
    )
    assert (sal.plafond_disponible, sal.economie_impot) == (7_200, 2_160)
    petit = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=20_000,
        revenu_imposable=18_000, nombre_parts=1, situation="celibataire",
        annee_revenus=2025, avant_frais_professionnels=True,
    )
    assert petit.plafond_disponible == 4_637
    tns = calculer_per_deduction(
        versement=20_000, statut="tns", revenus_professionnels=100_000,
        revenu_imposable=100_000, nombre_parts=1, situation="celibataire", annee_revenus=2025,
    )
    assert tns.plafond_disponible == 17_935
    couple = calculer_per_deduction(
        versement=15_000, statut="salarie", revenus_professionnels=80_000,
        revenu_imposable=120_000, nombre_parts=3, situation="couple", annee_revenus=2025,
        domicile=MQ, plafond_conjoint=5_000, age_souscripteur=50, age_conjoint=48,
        avant_frais_professionnels=True,
    )
    assert (couple.plafond_disponible, couple.deduit_sur_le_conjoint) == (12_200, 5_000)
    assert (couple.impot_sans_versement, couple.impot_avec_versement) == (16_144, 12_484)


def test_pfu_30_pour_un_dividende_2025_et_31_4_pour_une_plus_value_2025():
    """LFSS 2026, art. 12 : la CSG des revenus du patrimoine (plus-values, rôle) passe à
    10,6 % dès les revenus 2025 ; celle des produits de placement (dividendes, à la
    source) aux faits générateurs 2026 seulement."""
    div = comparer_flat_tax_bareme(
        montant=10_000, nature="dividendes", revenu_imposable=50_000,
        nombre_parts=1, situation="celibataire", annee_revenus=2025,
    )
    assert (div.taux_ps_pct, div.total_pfu, div.total_bareme) == (17.2, 3_000, 3_316)
    pv = comparer_flat_tax_bareme(
        montant=10_000, nature="plus_value", revenu_imposable=20_000,
        nombre_parts=1, situation="celibataire", annee_revenus=2025,
    )
    assert (pv.taux_ps_pct, pv.total_pfu, pv.total_bareme) == (18.6, 3_140, 3_519)


def test_cession_titres_avant_2018_option_bareme_et_droits_sans_nombre_de_parts():
    r = calculer_cession_titres(
        prix_cession=200_000, prix_acquisition=100_000, titres_acquis_avant_2018=True,
        duree_detention_ans=10, revenu_imposable=60_000, nombre_parts=2,
        situation="couple", annee_cession=2025,
    )
    assert (r.pfu.total_preleve, r.bareme.total_preleve) == (31_400, 29_100)
    assert r.option_conseillee == "bareme"
    texte = " ".join(presenter_cession_titres(r).lecture)
    assert "c'est un maximum" in texte


def test_lmnp_au_dela_de_23000_previent_du_statut_professionnel():
    r = comparer_regimes_lmnp(
        recettes_annuelles=30_000, charges_reelles=3_000, amortissement_declare=10_000,
        tmi_pct=30.0, annee_revenus=2025,
    )
    assert any("art. 155, IV" in h for h in presenter_lmnp(r).hypotheses)
    petit = comparer_regimes_lmnp(
        recettes_annuelles=15_000, charges_reelles=3_000, amortissement_declare=8_000,
        tmi_pct=30.0, annee_revenus=2025,
    )
    assert (petit.imposition_micro, petit.imposition_reel) == (3_645, 1_944)
    assert not any("art. 155, IV" in h for h in presenter_lmnp(petit).hypotheses)
    gros = comparer_regimes_lmnp(
        recettes_annuelles=90_000, charges_reelles=3_000, amortissement_declare=10_000,
        tmi_pct=30.0, annee_revenus=2025,
    )
    assert _kpi(presenter_lmnp(gros), "Écart annuel") == "-"
