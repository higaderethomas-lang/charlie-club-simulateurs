from calculateurs_charlie.fiscalite.demembrement import calculer_demembrement


def test_le_viager_suit_la_table_de_l_age():
    r = calculer_demembrement(valeur_pleine_propriete=400_000, age_usufruitier=68)
    assert r is not None
    assert r.mode == "viager"
    assert r.usufruit_pct == 40.0
    assert r.usufruit == 160_000.0
    assert r.nue_propriete == 240_000.0


def test_le_temporaire_compte_toute_decennie_entamee():
    r = calculer_demembrement(valeur_pleine_propriete=100_000, duree_fixe_ans=15)
    assert r is not None
    assert r.mode == "temporaire"
    assert r.usufruit_pct == 46.0


def test_le_temporaire_d_une_personne_physique_est_plafonne_au_viager():
    r = calculer_demembrement(
        valeur_pleine_propriete=100_000, duree_fixe_ans=15, age_usufruitier=80
    )
    assert r is not None
    assert r.usufruit_pct == 30.0
    assert r.plafonne_au_viager is True


def test_une_tres_longue_duree_ne_depasse_jamais_90():
    r = calculer_demembrement(valeur_pleine_propriete=100_000, duree_fixe_ans=45)
    assert r is not None
    assert r.usufruit_pct == 90.0


def test_les_refus():
    assert calculer_demembrement(valeur_pleine_propriete=None, age_usufruitier=68) is None
    assert calculer_demembrement(valeur_pleine_propriete=100_000) is None
    assert (
        calculer_demembrement(valeur_pleine_propriete=100_000, duree_fixe_ans=0) is None
    )
