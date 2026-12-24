"""L'impôt sur le revenu comparé au simulateur officiel de l'administration
(simulateur-ir-ifi.impots.gouv.fr), revenus 2022 à 2025 : droits simples, réfaction, décote et
impôt, à l'euro.
"""
import pytest

from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

ANTILLES_REUNION = "guadeloupe_martinique_reunion"
GUYANE_MAYOTTE = "guyane_mayotte"

FOYERS = {
    "celibataire_30000": (1, "celibataire", ANTILLES_REUNION),
    "couple_2_enfants_95000": (3, "couple", ANTILLES_REUNION),
    "celibataire_18000": (1, "celibataire", ANTILLES_REUNION),
    "celibataire_150000": (1, "celibataire", ANTILLES_REUNION),
    "couple_2_enfants_95000_guyane": (3, "couple", GUYANE_MAYOTTE),
    "celibataire_150000_guyane": (1, "celibataire", GUYANE_MAYOTTE),
    "couple_40000": (2, "couple", ANTILLES_REUNION),
    "celibataire_24000_guyane": (1, "celibataire", GUYANE_MAYOTTE),
    "celibataire_21900": (1, "celibataire", ANTILLES_REUNION),
}

OUTRE_MER = {
    2025: {
        "celibataire_30000": (27_000, 1_694, 508, 360, 826),
        "couple_2_enfants_95000": (85_500, 8_244, 2_450, 0, 5_794),
        "celibataire_18000": (16_200, 506, 152, 354, 0),
        "celibataire_150000": (135_445, 39_333, 2_450, 0, 36_883),
        "couple_2_enfants_95000_guyane": (85_500, 8_244, 3_298, 0, 4_946),
        "celibataire_150000_guyane": (135_445, 39_333, 4_050, 0, 35_283),
        "couple_40000": (36_000, 1_408, 422, 986, 0),
        "celibataire_24000_guyane": (21_600, 1_100, 440, 598, 62),
        "celibataire_21900": (19_710, 892, 268, 615, 9),
    },
    2024: {
        "celibataire_30000": (27_000, 1_705, 512, 349, 844),
        "couple_2_enfants_95000": (85_500, 8_399, 2_450, 0, 5_949),
        "celibataire_18000": (16_200, 517, 155, 362, 0),
        "celibataire_150000": (135_574, 39_530, 2_450, 0, 37_080),
        "couple_2_enfants_95000_guyane": (85_500, 8_399, 3_360, 0, 5_039),
        "celibataire_150000_guyane": (135_574, 39_530, 4_050, 0, 35_480),
        "couple_40000": (36_000, 1_431, 429, 1_002, 0),
        "celibataire_24000_guyane": (21_600, 1_111, 444, 587, 80),
        "celibataire_21900": (19_710, 903, 271, 603, 29),
    },
    2023: {
        "celibataire_30000": (27_000, 1_728, 518, 325, 885),
        "couple_2_enfants_95000": (85_500, 8_704, 2_450, 0, 6_254),
        "celibataire_18000": (16_200, 540, 162, 378, 0),
        "celibataire_150000": (135_829, 39_919, 2_450, 0, 37_469),
        "couple_2_enfants_95000_guyane": (85_500, 8_704, 3_482, 0, 5_222),
        "celibataire_150000_guyane": (135_829, 39_919, 4_050, 0, 35_869),
        "couple_40000": (36_000, 1_475, 443, 977, 55),
        "celibataire_24000_guyane": (21_600, 1_134, 454, 565, 115),
        "celibataire_21900": (19_710, 926, 278, 580, 68),
    },
    2022: {
        "celibataire_30000": (27_000, 1_785, 536, 268, 981),
        "couple_2_enfants_95000": (85_500, 9_481, 2_450, 0, 7_031),
        "celibataire_18000": (16_200, 597, 179, 418, 0),
        "celibataire_150000": (136_478, 40_907, 2_450, 0, 38_457),
        "couple_2_enfants_95000_guyane": (85_500, 9_481, 3_792, 0, 5_689),
        "celibataire_150000_guyane": (136_478, 40_907, 4_050, 0, 36_857),
        "couple_40000": (36_000, 1_589, 477, 875, 237),
        "celibataire_24000_guyane": (21_600, 1_191, 476, 509, 206),
        "celibataire_21900": (19_710, 983, 295, 522, 166),
    },
}

METROPOLE = [
    (2024, "celibataire", 1, 20_000, 935, 466, 469),
    (2024, "celibataire", 1, 18_000, 715, 565, 150),
    (2024, "celibataire", 1, 19_350, 864, 498, 366),
    (2024, "couple", 2, 32_400, 1_035, 1_002, 33),
    (2024, "celibataire", 1, 30_000, 2_165, 0, 2_165),
    (2025, "celibataire", 1, 19_350, 853, 511, 342),
    (2025, "couple", 2, 34_200, 1_210, 935, 275),
]


@pytest.mark.parametrize(
    ("annee", "cas"),
    [(annee, cas) for annee, lignes in OUTRE_MER.items() for cas in lignes],
    ids=lambda v: str(v),
)
def test_l_impot_outre_mer_est_celui_du_simulateur_officiel(annee, cas):
    revenu, droits, refaction, decote, impot = OUTRE_MER[annee][cas]
    parts, situation, domicile = FOYERS[cas]
    r = calculer_impot_revenu(
        revenu_imposable=revenu,
        nombre_parts=parts,
        annee_revenus=annee,
        situation=situation,
        domicile=domicile,
    )
    assert r is not None
    assert (r.impot_brut, r.refaction_outre_mer, r.decote, r.impot_du) == (
        droits,
        refaction,
        decote,
        impot,
    )


@pytest.mark.parametrize(
    ("annee", "situation", "parts", "revenu", "droits", "decote", "impot"), METROPOLE
)
def test_l_impot_de_metropole_est_celui_du_simulateur_officiel(
    annee, situation, parts, revenu, droits, decote, impot
):
    r = calculer_impot_revenu(
        revenu_imposable=revenu, nombre_parts=parts, annee_revenus=annee, situation=situation
    )
    assert r is not None
    assert (r.impot_brut, r.refaction_outre_mer, r.decote, r.impot_du) == (
        droits,
        0,
        decote,
        impot,
    )


def test_le_seuil_de_recouvrement_se_lit_sur_le_reste_a_payer():
    r = calculer_impot_revenu(
        revenu_imposable=19_710, nombre_parts=1, annee_revenus=2025,
        situation="celibataire", domicile=ANTILLES_REUNION,
    )
    assert r.impot_du == 9
    assert r.non_recouvre is True
    assert r.solde == 0
    r = calculer_impot_revenu(
        revenu_imposable=21_600, nombre_parts=1, annee_revenus=2025,
        situation="celibataire", domicile=GUYANE_MAYOTTE,
    )
    assert r.impot_du == 62
    assert r.non_recouvre is False
    assert r.solde == 62
