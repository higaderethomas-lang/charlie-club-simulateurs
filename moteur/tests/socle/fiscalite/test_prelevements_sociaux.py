from calculateurs_charlie.fiscalite.prelevements_sociaux import (
    ASSIETTES,
    millesimes_prelevements,
    taux_prelevements_sociaux,
)


def test_jusqu_en_2024_un_seul_taux():
    for assiette in ASSIETTES:
        assert taux_prelevements_sociaux(2024, assiette) == 17.2
        assert taux_prelevements_sociaux(2019, assiette) == 17.2


def test_2025_la_retroactivite_frappe_le_patrimoine_pas_le_placement():
    assert taux_prelevements_sociaux(2025, "patrimoine") == 18.6
    assert taux_prelevements_sociaux(2025, "placement") == 17.2
    assert taux_prelevements_sociaux(2025, "assurance_vie") == 17.2


def test_en_2026_le_taux_eclate_par_assiette():
    """LFSS 2026 : CSG sur le capital à 10,6 %, sauf dérogations (art. L136-8 CSS)."""
    assert taux_prelevements_sociaux(2026, "placement") == 18.6
    assert taux_prelevements_sociaux(2026, "patrimoine") == 18.6
    assert taux_prelevements_sociaux(2026, "assurance_vie") == 17.2
    assert taux_prelevements_sociaux(2026, "revenus_fonciers") == 17.2
    assert taux_prelevements_sociaux(2026, "pv_immobiliere") == 17.2


def test_en_2027_les_taux_ne_changent_pas():
    assert taux_prelevements_sociaux(2027, "placement") == 18.6
    assert taux_prelevements_sociaux(2027, "revenus_fonciers") == 17.2


def test_un_millesime_ou_une_assiette_inconnus_refusent():
    assert taux_prelevements_sociaux(2018, "placement") is None
    assert taux_prelevements_sociaux(2028, "placement") is None
    assert taux_prelevements_sociaux(2026, "capital") is None
    assert taux_prelevements_sociaux(2026, "pel") is None
    assert taux_prelevements_sociaux(None, "placement") is None
    assert taux_prelevements_sociaux(2026, None) is None


def test_les_millesimes_sont_continus():
    assert millesimes_prelevements() == tuple(range(2019, 2028))
