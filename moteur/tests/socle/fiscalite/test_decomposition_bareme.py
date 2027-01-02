import itertools

from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu, decomposer_bareme


def test_un_celibataire_a_30_000_euros_tranche_par_tranche():
    d = decomposer_bareme(
        revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024, situation="celibataire"
    )
    assert d is not None
    assert [(t.taux_pct, t.base, t.impot) for t in d.tranches] == [
        (0.0, 11_497.0, 0.0),
        (11.0, 17_818.0, 1_960.0),
        (30.0, 685.0, 205.0),
    ]
    assert d.impot_tranches == 2_165.0
    assert d.plafonnement is False and d.avantage_quotient == 0.0
    assert d.tmi_pct == 30.0
    assert d.marge_tranche_suivante == 53_823.0
    assert d.taux_suivant == 41.0


def test_sous_plafonnement_la_decomposition_est_celle_des_parts_de_base():
    d = decomposer_bareme(
        revenu_imposable=113_700, nombre_parts=3, annee_revenus=2023, situation="couple"
    )
    assert d is not None
    assert d.plafonnement is True
    assert d.parts_du_bareme == 2.0
    assert [t.taux_pct for t in d.tranches] == [0.0, 11.0, 30.0]
    assert d.tranches[-1].plancher == 57_594.0 and d.tranches[-1].plafond == 164_682.0
    assert d.impot_tranches == 20_682.0
    assert d.avantage_quotient == 3_518.0
    assert d.impot_tranches - d.avantage_quotient == 17_164.0
    assert d.tmi_pct == 30.0
    assert d.marge_tranche_suivante == 50_982.0
    assert d.seuils[2] == (164_682.0, 30.0)


def test_la_marge_tient_compte_du_plafonnement_qui_commence():
    d = decomposer_bareme(
        revenu_imposable=70_000, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    assert d is not None
    assert d.tmi_pct == 11.0 and d.plafonnement is False
    assert d.marge_tranche_suivante == 1_463.0
    assert d.taux_suivant == 30.0
    avant = calculer_impot_revenu(
        revenu_imposable=71_463, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    apres = calculer_impot_revenu(
        revenu_imposable=71_464, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    assert avant.tmi_pct == 11.0 and apres.tmi_pct == 30.0


def test_dans_la_derniere_tranche_il_n_y_a_pas_de_marge():
    d = decomposer_bareme(
        revenu_imposable=800_000, nombre_parts=2, annee_revenus=2024, situation="couple"
    )
    assert d.tmi_pct == 45.0
    assert d.tranches[-1].plafond is None
    assert d.marge_tranche_suivante is None and d.taux_suivant is None


def test_sans_situation_le_plafonnement_n_est_pas_verifie_et_la_marge_se_tait():
    d = decomposer_bareme(revenu_imposable=60_000, nombre_parts=2.5, annee_revenus=2024)
    assert d is not None
    assert d.plafonnement_verifie is False
    assert d.parts_du_bareme == 2.5
    assert d.marge_tranche_suivante is None
    seul = decomposer_bareme(revenu_imposable=5_000, nombre_parts=1, annee_revenus=2024)
    assert seul.plafonnement_verifie is True
    assert seul.tmi_pct == 0.0 and seul.marge_tranche_suivante == 6_497.0


def test_un_millesime_absent_ou_une_entree_manquante_ne_se_devine_pas():
    assert decomposer_bareme(revenu_imposable=50_000, nombre_parts=1, annee_revenus=2027) is None
    assert decomposer_bareme(revenu_imposable=None, nombre_parts=1, annee_revenus=2024) is None
    assert decomposer_bareme(revenu_imposable=50_000, nombre_parts=0, annee_revenus=2024) is None
    assert (
        decomposer_bareme(
            revenu_imposable=50_000, nombre_parts=1, annee_revenus=2024, situation="couple"
        )
        is None
    )


def test_la_decomposition_se_refait_avec_le_moteur_sur_une_grille():
    situations = (("celibataire", 1.0), ("celibataire", 1.5), ("couple", 2.0), ("couple", 3.0), ("couple", 4.0))
    revenus = (8_000, 23_500, 41_000, 70_000, 86_400, 113_700, 160_000, 250_000, 600_000)
    for annee, (situation, parts), revenu in itertools.product(
        (2022, 2023, 2024, 2025), situations, revenus
    ):
        d = decomposer_bareme(
            revenu_imposable=revenu, nombre_parts=parts, annee_revenus=annee, situation=situation
        )
        r = calculer_impot_revenu(
            revenu_imposable=revenu, nombre_parts=parts, annee_revenus=annee, situation=situation
        )
        cas = (annee, situation, parts, revenu)
        assert sum(t.base for t in d.tranches) == revenu, cas
        assert sum(t.impot for t in d.tranches) == d.impot_tranches, cas
        assert d.impot_tranches - d.avantage_quotient == r.impot_brut, cas
        assert d.tmi_pct == r.tmi_pct, cas
        if d.marge_tranche_suivante is not None:
            dernier = calculer_impot_revenu(
                revenu_imposable=revenu + d.marge_tranche_suivante, nombre_parts=parts,
                annee_revenus=annee, situation=situation,
            )
            suivant = calculer_impot_revenu(
                revenu_imposable=revenu + d.marge_tranche_suivante + 1, nombre_parts=parts,
                annee_revenus=annee, situation=situation,
            )
            assert dernier.tmi_pct == d.tmi_pct, cas
            assert suivant.tmi_pct == d.taux_suivant > d.tmi_pct, cas


from calculateurs_charlie.fiscalite.impot_revenu import tranches_marginales_possibles


def test_un_couple_a_deux_parts_n_a_qu_une_tranche_possible():
    assert tranches_marginales_possibles(
        revenu_imposable=117_412, nombre_parts=2, annee_revenus=2024, situation="couple"
    ) == {30.0}


def test_une_situation_inconnue_garde_le_plafonnement_d_un_parent_seul():
    assert tranches_marginales_possibles(
        revenu_imposable=117_412, nombre_parts=2, annee_revenus=2024, situation=None
    ) == {30.0, 41.0}


def test_sans_millesime_charge_aucune_tranche_ne_se_dit():
    assert tranches_marginales_possibles(
        revenu_imposable=117_412, nombre_parts=2, annee_revenus=2019, situation="couple"
    ) == frozenset()
