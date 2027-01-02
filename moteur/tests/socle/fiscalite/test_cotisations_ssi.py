import pytest

from calculateurs_charlie.fiscalite.cotisations_ssi import (
    assiette_sociale,
    calculer_cotisations_ssi,
    millesimes_ssi,
)

URSSAF_2026_METROPOLE = {
    0: (0, 96, 967, 0, 72, 0, 0, 120, 1255),
    -5_000: (0, 96, 967, 0, 72, 0, 0, 120, 1255),
    20_000: (120, 96, 2645, 1199, 192, 0, 1435, 120, 5807),
    50_000: (1795, 185, 6612, 2997, 481, 0, 3589, 120, 15779),
    80_000: (3955, 296, 8669, 4907, 625, 805, 5743, 120, 25120),
    250_000: (15073, 938, 9592, 16584, 625, 5813, 18189, 120, 66934),
}
URSSAF_2026_OUTRE_MER = {
    20_000: (1258, 96, 2645, 1199, 192, 459, 1435, 120, 7404),
    50_000: (3145, 185, 6612, 2997, 481, 1147, 3589, 120, 18276),
}
URSSAF_2025_METROPOLE = {
    0: (0, 94, 955, 0, 70, 0, 0, 118, 1237),
    50_000: (1824, 185, 6612, 2997, 481, 0, 3589, 118, 15806),
}


def _postes(c):
    return (
        c.maladie_maternite, c.indemnites_journalieres, c.retraite_base,
        c.retraite_complementaire, c.invalidite_deces, c.allocations_familiales,
        c.csg_crds, c.formation_professionnelle, c.total,
    )


@pytest.mark.parametrize(
    "annee,zone,attendus",
    [(2026, "metropole", URSSAF_2026_METROPOLE), (2026, "outre_mer", URSSAF_2026_OUTRE_MER),
     (2025, "metropole", URSSAF_2025_METROPOLE)],
)
def test_le_bareme_rend_les_montants_du_moteur_public_de_l_urssaf(annee, zone, attendus):
    for revenu, valeurs in attendus.items():
        c = calculer_cotisations_ssi(revenu, annee, zone)
        for calcule, attendu in zip(_postes(c), valeurs, strict=True):
            assert calcule == pytest.approx(attendu, abs=3.0), (revenu, valeurs)


def test_l_assiette_abat_26_pour_cent_borne_par_le_pass():
    assert assiette_sociale(50_000, 2026) == pytest.approx(37_000)
    assert assiette_sociale(250_000, 2026) == pytest.approx(250_000 - 62_478)
    assert assiette_sociale(2_000, 2026) == pytest.approx(2_000 - 845.856)
    assert assiette_sociale(500, 2026) == 0.0


def test_le_deficit_laisse_les_cotisations_minimales_d_urssaf_fr():
    c = calculer_cotisations_ssi(-20_000, 2026)
    assert (round(c.indemnites_journalieres), round(c.retraite_base), round(c.invalidite_deces)) == (96, 967, 72)
    assert round(c.formation_professionnelle) == 120
    assert c.maladie_maternite == c.allocations_familiales == c.csg_crds == c.retraite_complementaire == 0.0
    assert c.minimales


def test_la_csg_non_deductible_et_la_crds_restent_hors_deduction():
    c = calculer_cotisations_ssi(50_000, 2026)
    assert c.csg_crds_non_deductible == pytest.approx(37_000 * 0.029)
    assert c.deductible == pytest.approx(c.total - c.csg_crds_non_deductible, abs=0.02)


def test_ni_mayotte_ni_un_millesime_absent():
    assert calculer_cotisations_ssi(50_000, 2026, "mayotte") is None
    assert calculer_cotisations_ssi(50_000, 2024) is None
    assert calculer_cotisations_ssi(50_000, 2028) is None
    assert millesimes_ssi() == (2025, 2026, 2027)
