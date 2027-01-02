from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction, plafond_deduction


def test_le_plafond_salarie_sur_les_revenus_n_moins_1():
    assert (
        plafond_deduction(statut="salarie", revenus_professionnels=60_000, annee_revenus=2025)
        == 6_000.0
    )


def test_le_plancher_est_10_pour_cent_du_pass():
    assert (
        plafond_deduction(statut="salarie", revenus_professionnels=10_000, annee_revenus=2025)
        == 4_636.8
    )


def test_le_plafond_tns_porte_la_majoration_de_15_pour_cent():
    assert (
        plafond_deduction(statut="tns", revenus_professionnels=100_000, annee_revenus=2025)
        == 17_935.0
    )


def test_l_economie_exacte_d_un_versement_de_6_000():
    r = calculer_per_deduction(
        versement=6_000,
        statut="salarie",
        revenus_professionnels=60_000,
        revenu_imposable=60_000,
        nombre_parts=1,
        situation="celibataire",
        annee_revenus=2025,
    )
    assert r is not None
    assert r.versement_deductible == 6_000.0
    assert r.economie_impot == 1_800.0
    assert r.effort_net == 4_200.0
    assert r.taux_de_financement_pct == 30.0


def test_un_versement_au_dela_du_plafond_ne_deduit_que_le_plafond():
    r = calculer_per_deduction(
        versement=10_000,
        statut="salarie",
        revenus_professionnels=60_000,
        revenu_imposable=60_000,
        nombre_parts=1,
        situation="celibataire",
        annee_revenus=2025,
    )
    assert r is not None
    assert r.versement_deductible == 6_000.0
    assert r.versement_non_deductible == 4_000.0


def test_les_plafonds_reportes_elargissent_la_deduction():
    r = calculer_per_deduction(
        versement=10_000,
        statut="salarie",
        revenus_professionnels=60_000,
        revenu_imposable=60_000,
        nombre_parts=1,
        situation="celibataire",
        annee_revenus=2025,
        plafonds_reportes=5_000,
    )
    assert r is not None
    assert r.plafond_disponible == 11_000.0
    assert r.versement_deductible == 10_000.0


def test_un_millesime_sans_pass_refuse():
    assert (
        plafond_deduction(statut="salarie", revenus_professionnels=60_000, annee_revenus=2022)
        is None
    )


def test_les_refus():
    assert (
        calculer_per_deduction(
            versement=0,
            statut="salarie",
            revenus_professionnels=60_000,
            revenu_imposable=60_000,
            nombre_parts=1,
            situation="celibataire",
            annee_revenus=2025,
        )
        is None
    )
    assert (
        plafond_deduction(statut="liberal", revenus_professionnels=60_000, annee_revenus=2025)
        is None
    )


def test_outre_mer_l_economie_d_un_versement_est_reduite_par_la_refaction():
    from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction

    commun = dict(
        versement=5_000, statut="salarie", revenus_professionnels=70_000,
        revenu_imposable=45_000, nombre_parts=1, situation="celibataire",
        annee_revenus=2024,
    )
    metropole = calculer_per_deduction(**commun)
    outre_mer = calculer_per_deduction(domicile="guadeloupe_martinique_reunion", **commun)
    assert metropole.economie_impot == 1_500.0
    assert outre_mer.economie_impot == 1_050.0


def test_outre_mer_une_fois_le_plafond_de_refaction_atteint_l_economie_est_entiere():
    from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction

    r = calculer_per_deduction(
        versement=5_000, statut="salarie", revenus_professionnels=70_000,
        revenu_imposable=60_000, nombre_parts=1, situation="celibataire",
        annee_revenus=2024, domicile="guadeloupe_martinique_reunion",
    )
    assert r.economie_impot == 1_500.0


def test_le_plafond_de_l_avis_fait_foi_sans_revenus_professionnels():
    r = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=None,
        revenu_imposable=60_000, nombre_parts=1, situation="celibataire",
        annee_revenus=2025, plafond_avis=9_000, plafonds_reportes=50_000,
    )
    assert r.origine_plafond == "avis"
    assert r.plafond_disponible == 9_000.0
    assert r.versement_deductible == 9_000.0
    assert r.economie_impot == 2_700.0


def test_les_cotisations_deja_prises_viennent_en_moins():
    r = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=60_000,
        revenu_imposable=60_000, nombre_parts=1, situation="celibataire",
        annee_revenus=2025, cotisations_deja_deduites=2_000,
    )
    assert r.plafond_disponible == 4_000.0
    assert r.versement_deductible == 4_000.0


def test_la_mutualisation_ajoute_le_plafond_du_conjoint_au_couple_seulement():
    r = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=60_000,
        revenu_imposable=90_000, nombre_parts=2, situation="couple",
        annee_revenus=2025, plafond_conjoint=5_000,
    )
    assert r.plafond_disponible == 11_000.0
    assert r.versement_deductible == 10_000.0
    assert r.deduit_sur_le_conjoint == 4_000.0
    seul = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=60_000,
        revenu_imposable=60_000, nombre_parts=1, situation="celibataire",
        annee_revenus=2025, plafond_conjoint=5_000,
    )
    assert seul.plafond_disponible == 6_000.0


def test_a_70_ans_le_versement_ne_se_deduit_plus_depuis_2026():
    """Loi de finances pour 2026, art. 9 : un versement fait à 70 ans ou plus ne se déduit plus."""
    base = dict(versement=5_000, statut="salarie", revenus_professionnels=60_000,
                revenu_imposable=60_000, nombre_parts=1, situation="celibataire",
                annee_revenus=2025, age_souscripteur=71)
    r = calculer_per_deduction(**base, annee_versement=2026)
    assert r.non_deductible_apres_70_ans
    assert r.versement_deductible == 0.0 and r.economie_impot == 0.0
    r = calculer_per_deduction(**base, annee_versement=2025)
    assert not r.non_deductible_apres_70_ans and r.versement_deductible == 5_000.0


def test_a_70_ans_d_un_conjoint_la_mutualisation_est_sans_objet():
    r = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=60_000,
        revenu_imposable=90_000, nombre_parts=2, situation="couple", annee_revenus=2025,
        plafond_conjoint=5_000, age_souscripteur=60, age_conjoint=72, annee_versement=2026,
    )
    assert r.mutualisation_ecartee_70_ans
    assert r.plafond_disponible == 6_000.0


def test_les_salaires_declares_perdent_la_deduction_de_10_pour_cent():
    assert plafond_deduction(
        statut="salarie", revenus_professionnels=87_000, annee_revenus=2025,
        avant_frais_professionnels=True,
    ) == 7_830.0
    assert plafond_deduction(
        statut="salarie", revenus_professionnels=200_000, annee_revenus=2025,
        avant_frais_professionnels=True,
    ) == round(0.10 * (200_000 - 14_426), 2)
    assert plafond_deduction(
        statut="tns", revenus_professionnels=100_000, annee_revenus=2025,
        avant_frais_professionnels=True,
    ) == 17_935.0


def test_le_resultat_dit_son_assiette_et_ne_reporte_jamais_un_excedent():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_per

    r = calculer_per_deduction(
        versement=10_000, statut="salarie", revenus_professionnels=87_000,
        revenu_imposable=78_300, nombre_parts=1, situation="celibataire", annee_revenus=2025,
        avant_frais_professionnels=True,
    )
    assert r.plafond_annuel == 7_830.0 and r.versement_non_deductible == 2_170.0
    assert r.revenus_nets_de_frais == 78_300.0 and r.annee_assiette == 2024
    lecture = " ".join(p.replace(" ", " ") for p in presenter_per(r).lecture)
    assert "reporter" not in lecture
    assert "ne se reportent pas" in lecture
    assert "78 300" in lecture and "87 000" in lecture


def test_sans_age_un_versement_de_2026_dit_qu_il_suppose_moins_de_70_ans():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_per

    base = dict(versement=6_000, statut="salarie", revenus_professionnels=60_000,
                revenu_imposable=60_000, nombre_parts=1, situation="celibataire",
                annee_revenus=2025)
    r = calculer_per_deduction(**base, annee_versement=2026)
    assert r.age_non_saisi_regle_70_ans and r.economie_impot == 1_800.0
    pres = presenter_per(r)
    assert any("non saisi" in a for a in pres.internes)
    assert any(h.startswith("Souscripteur de moins de 70 ans") for h in pres.hypotheses)
    assert not calculer_per_deduction(**base, annee_versement=2026, age_souscripteur=55).age_non_saisi_regle_70_ans
    assert not calculer_per_deduction(**base, annee_versement=2025).age_non_saisi_regle_70_ans


def test_le_plafond_de_2026_n_attend_pas_le_bareme_de_l_impot():
    """Plancher de 10 % du plafond de 2025 (47 100 EUR), soit 4 710 EUR (service-public F34982) ;
    8 fois ce plafond pour les hauts salaires, soit 37 680 EUR ; pour 2027, 10 % du plafond de 2026 (48 060 EUR)."""
    from datetime import date

    from calculateurs_charlie.calcul import calculer

    def plafond(salaires, annee, statut="salarie"):
        r = calculer("per_deduction", {
            "versement": 50_000, "statut": statut, "revenus_professionnels": salaires,
            "revenu_imposable": 200_000, "situation": "celibataire", "annee_revenus": annee,
        }, jour=date(2026, 12, 24))
        k = next(k["valeur"] for k in r["kpis"] if k["libelle"] == "Plafond disponible")
        return int("".join(c for c in k if c.isdigit())), str(r).replace("\\xa0", " ").replace("\\u202f", " ")

    assert plafond(0, 2026)[0] == 4_710
    assert plafond(0, 2025)[0] == 4_637
    assert plafond(600_000, 2026)[0] == 37_680
    # Non salarié : 10 % de 100 000 et 15 % de la part au-dessus de 48 060, le plafond de 2026.
    assert plafond(100_000, 2026, "tns")[0] == 17_791
    # Versement de 2027 : le plafond de 2027, l'impôt au dernier barème voté, et le résultat le dit.
    assert plafond(0, 2027)[0] == 4_806 and "plafond de déduction de 2027" in plafond(0, 2027)[1]
    assert plafond(600_000, 2027)[0] == 38_448
