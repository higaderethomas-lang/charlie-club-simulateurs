from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct, part_usufruit_pct


def test_les_paliers_de_l_article_669():
    """« Moins de N ans révolus » : 20 ans est au premier palier, 21 au deuxième."""
    for age, usufruit in (
        (20, 90.0),
        (21, 80.0),
        (35, 70.0),
        (45, 60.0),
        (55, 50.0),
        (65, 40.0),
        (75, 30.0),
        (85, 20.0),
        (90, 20.0),
        (91, 10.0),
        (101, 10.0),
    ):
        assert part_usufruit_pct(age) == usufruit, age


def test_usufruit_et_nue_propriete_sont_complementaires():
    for age in range(0, 100, 7):
        assert part_usufruit_pct(age) + part_nue_propriete_pct(age) == 100.0


def test_sans_age_pas_de_part():
    assert part_usufruit_pct(None) is None
    assert part_usufruit_pct(-1) is None
    assert part_nue_propriete_pct(None) is None
