from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.amortissement import calculer_amortissement, mensualite_annuite
from calculateurs_charlie.boite_a_outils.epargne import projeter_epargne
from calculateurs_charlie.boite_a_outils.projection import (
    ActifProjete,
    Evenement,
    FluxProjete,
    PretProjete,
    lecture_projection,
    projeter_patrimoine,
)

JOUR = date(2026, 9, 29)


def _actif(**surcharge) -> ActifProjete:
    base = dict(cle="av", libelle="Assurance-vie", classe="financier", valeur=100_000.0)
    base.update(surcharge)
    return ActifProjete(**base)


def test_un_actif_seul_rend_le_capital_du_calculateur_d_epargne():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=10,
        actifs=[_actif(valeur=10_000.0, taux_pct=3.0, versement_annuel=3_600.0)],
        tresorerie_initiale=0.0,
    )
    epargne = projeter_epargne(
        capital_initial=10_000, versement_mensuel=300, taux_annuel_pct=3.0, duree_ans=10
    )
    assert r is not None
    assert r.fin.annee == 2036
    assert r.fin.actifs_par_classe["financier"] == pytest.approx(epargne.capital_final, abs=0.01)
    assert r.fin.tresorerie == pytest.approx(-36_000.0)
    assert r.fin.versements == pytest.approx(3_600.0)


def test_un_pret_seul_suit_son_echeancier():
    echeance = mensualite_annuite(200_000, 3.0, 240)
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=20,
        prets=[
            PretProjete(
                libelle="Prêt immobilier", capital_restant=200_000.0, taux_annuel_pct=3.0,
                echeance=echeance, date_fin=date(2046, 12, 31),
            )
        ],
    )
    tableau = calculer_amortissement(capital=200_000, taux_annuel_pct=3.0, duree_mois=240)
    assert r is not None
    assert r.depart.capital_restant_du == pytest.approx(200_000.0)
    for k in (0, 4, 9, 14):
        assert r.annees[k].capital_restant_du == pytest.approx(
            tableau.echeancier[k].capital_restant, abs=2.0
        ), k
    assert r.fin.capital_restant_du == 0.0
    assert r.annees[0].echeances_prets == pytest.approx(echeance * 12, abs=0.01)
    assert r.annees[0].passif == pytest.approx(
        r.annees[0].capital_restant_du + echeance * 12, abs=0.01
    )
    assert any("s'éteignent en 2046" in phrase for phrase in lecture_projection(r))


def test_une_echeance_absente_se_deduit_du_terme():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=10,
        prets=[
            PretProjete(
                libelle="Prêt", capital_restant=100_000.0, taux_annuel_pct=2.0,
                date_fin=date(2036, 12, 31),
            )
        ],
    )
    assert r is not None
    assert r.fin.capital_restant_du == 0.0
    assert r.annees[4].capital_restant_du == pytest.approx(52_000, rel=0.05)


def test_un_pret_in_fine_reste_du_puis_tombe_d_un_coup():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=5,
        prets=[
            PretProjete(
                libelle="Prêt in fine", capital_restant=150_000.0, taux_annuel_pct=4.0,
                date_fin=date(2029, 6, 30), in_fine=True,
            )
        ],
        tresorerie_initiale=200_000.0,
    )
    assert r is not None
    assert [a.capital_restant_du for a in r.annees] == [150_000.0, 150_000.0, 0.0, 0.0, 0.0]
    assert r.annees[0].echeances_prets == pytest.approx(6_000.0)
    assert r.annees[2].echeances_prets == pytest.approx(3_000.0 + 150_000.0)
    assert any("in fine" in a and "2029" in a for a in r.alertes)


def test_le_budget_alimente_la_tresorerie_et_les_flux_sont_indexes():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=2,
        flux=[
            FluxProjete("Salaires", "revenu", 60_000.0, indexation_pct=2.0),
            FluxProjete("Dépenses", "depense", 40_000.0, indexation_pct=1.0),
        ],
    )
    assert r is not None
    un, deux = r.annees
    assert un.revenus == pytest.approx(61_200.0)
    assert un.depenses == pytest.approx(40_400.0)
    assert un.solde_budget == pytest.approx(20_800.0)
    assert un.tresorerie == pytest.approx(20_800.0)
    assert deux.revenus == pytest.approx(62_424.0)
    assert deux.tresorerie == pytest.approx(20_800.0 + 62_424.0 - 40_804.0)
    assert un.patrimoine_net == un.tresorerie


def test_le_depart_a_la_retraite_remplace_le_salaire_par_la_pension():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=4,
        flux=[
            FluxProjete("Salaires", "revenu", 60_000.0, annee_fin=2028),
            FluxProjete("Pension", "revenu", 30_000.0, annee_debut=2029),
            FluxProjete("Dépenses", "depense", 40_000.0),
        ],
    )
    assert [a.revenus for a in r.annees] == [60_000.0, 60_000.0, 30_000.0, 30_000.0]
    assert [a.solde_budget for a in r.annees] == [20_000.0, 20_000.0, -10_000.0, -10_000.0]
    assert any("déficitaire en 2029" in p for p in lecture_projection(r))


def test_une_pension_future_est_en_euros_d_aujourd_hui():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=3,
        flux=[FluxProjete("Pension", "revenu", 24_000.0, indexation_pct=2.0, annee_debut=2029)],
    )
    assert r.annees[0].revenus == 0.0
    assert r.annees[2].revenus == pytest.approx(24_000.0 * 1.02**3)


def test_la_tresorerie_negative_se_signale_une_fois():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=3,
        flux=[FluxProjete("Dépenses", "depense", 12_000.0)],
        tresorerie_initiale=15_000.0,
    )
    assert [a.tresorerie for a in r.annees] == [3_000.0, -9_000.0, -21_000.0]
    negatives = [a for a in r.alertes if "trésorerie devient négative" in a]
    assert len(negatives) == 1 and "2028" in negatives[0]
    assert r.annees[1].patrimoine_brut == 0.0
    assert r.annees[1].passif == 9_000.0
    assert r.annees[1].patrimoine_net == -9_000.0


def test_la_tresorerie_est_remuneree_quand_elle_est_positive():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=1, tresorerie_initiale=10_000.0, taux_tresorerie_pct=2.0
    )
    assert r.fin.tresorerie == pytest.approx(10_200.0, abs=0.01)


def test_une_cession_verse_la_valeur_de_l_actif_a_la_tresorerie():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=3,
        actifs=[_actif(cle="societe", libelle="Société", classe="professionnel", valeur=500_000.0)],
        evenements=[Evenement(2028, "cession", "Cession de la société", actif="societe")],
    )
    assert r.annees[0].actifs_par_classe["professionnel"] == 500_000.0
    assert r.annees[1].actifs_par_classe["professionnel"] == 0.0
    assert r.annees[1].tresorerie == 500_000.0
    assert r.annees[1].evenements == ("Cession de la société",)
    assert r.annees[1].patrimoine_net == r.annees[0].patrimoine_net


def test_une_cession_a_prix_declare_retient_ce_prix():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=2,
        actifs=[_actif(cle="societe", classe="professionnel", valeur=500_000.0)],
        evenements=[Evenement(2027, "cession", "Cession", montant=800_000.0, actif="societe")],
    )
    assert r.annees[0].tresorerie == 800_000.0


def test_une_acquisition_a_credit_cree_l_actif_et_sa_dette():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=3,
        tresorerie_initiale=100_000.0,
        evenements=[
            Evenement(
                2027, "acquisition", "Appartement locatif", montant=300_000.0,
                classe="immobilier", taux_pct=1.0, emprunt=240_000.0,
                emprunt_taux_pct=3.5, emprunt_duree_ans=20,
            )
        ],
    )
    un = r.annees[0]
    assert un.actifs_par_classe["immobilier"] == pytest.approx(303_000.0, abs=0.01)
    mensualite = mensualite_annuite(240_000, 3.5, 240)
    assert un.echeances_prets == pytest.approx(mensualite * 12, abs=0.01)
    assert un.tresorerie == pytest.approx(100_000.0 - 60_000.0 - mensualite * 12, abs=0.01)
    assert 0 < un.capital_restant_du < 240_000.0


def test_un_versement_exceptionnel_passe_de_la_tresorerie_a_l_actif():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=1,
        actifs=[_actif(cle="per", libelle="PER", valeur=20_000.0)],
        tresorerie_initiale=30_000.0,
        evenements=[Evenement(2027, "versement", "Versement PER", montant=10_000.0, actif="per")],
    )
    assert r.fin.actifs_par_classe["financier"] == 30_000.0
    assert r.fin.tresorerie == 20_000.0


def test_les_versements_s_arretent_a_leur_terme():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=3,
        actifs=[_actif(valeur=0.0, versement_annuel=1_200.0, fin_versements=2028)],
    )
    assert [a.versements for a in r.annees] == [1_200.0, 1_200.0, 0.0]
    assert r.fin.actifs_par_classe["financier"] == 2_400.0


def test_les_hypotheses_sortent_avec_le_resultat():
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=5,
        actifs=[_actif(taux_pct=2.5, versement_annuel=2_400.0)],
        flux=[FluxProjete("Salaires", "revenu", 50_000.0, indexation_pct=1.5, annee_fin=2029)],
    )
    texte = " ".join(r.hypotheses)
    assert "de 2026 à 2031" in texte
    assert "Assurance-vie : revalorisation de 2,5 % par an" in texte
    assert "indexation de 1,5 % par an, jusqu'en 2029" in texte
    assert "Aucune fiscalité calculée" in texte
    nul = projeter_patrimoine(jour=JOUR, horizon_ans=1, actifs=[_actif()])
    assert "revalorisation de 0 % par an" in " ".join(nul.hypotheses)


def test_la_lecture_dit_d_ou_l_on_part_et_ou_l_on_arrive():
    r = projeter_patrimoine(jour=JOUR, horizon_ans=10, actifs=[_actif(taux_pct=3.0)])
    lecture = lecture_projection(r)
    assert "en 2026" in lecture[0] and "en 2036" in lecture[0]
    assert "progresse" in lecture[0]
    assert "pas une promesse" in lecture[-1]


def test_les_refus():
    assert projeter_patrimoine(jour=None, horizon_ans=5, actifs=[_actif()]) is None
    assert projeter_patrimoine(jour=JOUR, horizon_ans=0, actifs=[_actif()]) is None
    assert projeter_patrimoine(jour=JOUR, horizon_ans=41, actifs=[_actif()]) is None
    assert projeter_patrimoine(jour=JOUR, horizon_ans=5) is None
    assert projeter_patrimoine(jour=JOUR, horizon_ans=5, actifs=[_actif(classe="divers")]) is None
    assert projeter_patrimoine(jour=JOUR, horizon_ans=5, actifs=[_actif(valeur=-1.0)]) is None
    assert projeter_patrimoine(jour=JOUR, horizon_ans=5, actifs=[_actif(), _actif()]) is None
    assert (
        projeter_patrimoine(
            jour=JOUR, horizon_ans=5, flux=[FluxProjete("Divers", "transfert", 1_000.0)]
        )
        is None
    )
    for evenement in (
        Evenement(2026, "apport", "Trop tôt", montant=1.0),
        Evenement(2032, "apport", "Trop tard", montant=1.0),
        Evenement(2028, "cession", "Actif inconnu", actif="inconnu"),
        Evenement(2028, "cession", "Sans actif"),
        Evenement(2028, "don", "Nature inconnue", montant=1.0),
        Evenement(2028, "acquisition", "Emprunt sans durée", montant=100.0, emprunt=50.0),
        Evenement(2028, "acquisition", "Emprunt trop grand", montant=100.0, emprunt=150.0,
                  emprunt_duree_ans=10),
    ):
        assert (
            projeter_patrimoine(
                jour=JOUR, horizon_ans=5, actifs=[_actif()], evenements=[evenement]
            )
            is None
        ), evenement.libelle
    assert (
        projeter_patrimoine(
            jour=JOUR, horizon_ans=5,
            prets=[PretProjete("Prêt", capital_restant=1_000.0, taux_annuel_pct=2.0)],
        )
        is None
    )


from calculateurs_charlie.boite_a_outils.presentation import presenter_projection
from calculateurs_charlie.boite_a_outils.projection import projeter_depuis_formulaire

FORMULAIRE = {
    "horizon_ans": 10,
    "valeur_immobilier": 400_000,
    "valeur_financier": 150_000,
    "tresorerie": 20_000,
    "taux_immobilier_pct": 1.0,
    "taux_financier_pct": 3.0,
    "revenus_annuels": 70_000,
    "depenses_annuelles": 45_000,
    "versements_annuels": 6_000,
    "pret_1_capital": 180_000,
    "pret_1_taux_pct": 2.0,
    "pret_1_annee_fin": 2040,
}


def test_le_formulaire_se_traduit_en_projection():
    r, motif = projeter_depuis_formulaire(FORMULAIRE, jour=JOUR)
    assert motif is None
    assert r.depart.patrimoine_net == 400_000 + 150_000 + 20_000 - 180_000
    assert r.fin.annee == 2036
    assert r.annees[0].actifs_par_classe["immobilier"] == pytest.approx(404_000.0, abs=0.01)
    assert r.annees[0].revenus == 70_000.0
    assert r.annees[0].versements == pytest.approx(6_000.0)
    assert 0 < r.fin.capital_restant_du < 180_000


def test_la_retraite_coupe_les_revenus_et_ouvre_la_pension():
    r, motif = projeter_depuis_formulaire(
        {**FORMULAIRE, "annee_retraite": 2030, "revenus_retraite_annuels": 35_000}, jour=JOUR
    )
    assert motif is None
    par_annee = {a.annee: a.revenus for a in r.annees}
    assert par_annee[2029] == 70_000.0
    assert par_annee[2030] == 35_000.0


def test_la_cession_et_l_acquisition_du_formulaire():
    r, motif = projeter_depuis_formulaire(
        {
            **FORMULAIRE,
            "valeur_professionnel": 600_000,
            "cession_pro_annee": 2029,
            "acquisition_annee": 2030,
            "acquisition_prix": 300_000,
            "acquisition_emprunt": 200_000,
            "acquisition_taux_pct": 3.5,
            "acquisition_duree_ans": 15,
        },
        jour=JOUR,
    )
    assert motif is None
    par_annee = {a.annee: a for a in r.annees}
    assert par_annee[2028].actifs_par_classe["professionnel"] == 600_000.0
    assert par_annee[2029].actifs_par_classe["professionnel"] == 0.0
    assert par_annee[2029].evenements == ("Cession du patrimoine professionnel",)
    assert par_annee[2030].evenements == ("Acquisition immobilière",)
    assert par_annee[2030].capital_restant_du > par_annee[2029].capital_restant_du


@pytest.mark.parametrize(
    ("surcharge", "attendu"),
    [
        ({"horizon_ans": 60}, "horizon"),
        ({"annee_retraite": 2030}, "revenus de retraite"),
        ({"annee_retraite": 2050, "revenus_retraite_annuels": 1}, "de 2027 à 2036"),
        ({"pret_1_taux_pct": None}, "Prêt 1 : le taux manque"),
        ({"pret_1_annee_fin": None}, "Prêt 1 : il faut son année de fin"),
        ({"apport_montant": 50_000}, "Apport exceptionnel : l'année manque"),
        ({"apport_annee": 2030}, "Apport exceptionnel : le montant manque"),
        ({"cession_pro_annee": 2030}, "aucune valeur professionnelle"),
        ({"acquisition_annee": 2030}, "le prix manque"),
        (
            {"acquisition_annee": 2030, "acquisition_prix": 100, "acquisition_emprunt": 200},
            "dépasse le prix",
        ),
        (
            {"acquisition_annee": 2030, "acquisition_prix": 200, "acquisition_emprunt": 100},
            "la durée de l'emprunt manque",
        ),
    ],
)
def test_chaque_refus_du_formulaire_dit_son_motif(surcharge, attendu):
    r, motif = projeter_depuis_formulaire({**FORMULAIRE, **surcharge}, jour=JOUR)
    assert r is None
    assert attendu in motif


def test_un_formulaire_vide_n_a_rien_a_projeter():
    r, motif = projeter_depuis_formulaire({"horizon_ans": 10}, jour=JOUR)
    assert r is None
    assert "rien à projeter" in motif


def test_la_presentation_ne_montre_que_les_classes_qui_portent_une_valeur():
    r, _ = projeter_depuis_formulaire(FORMULAIRE, jour=JOUR)
    p = presenter_projection(r)
    assert p.tableau.colonnes == (
        "Année", "Immobilier", "Financier", "Trésorerie", "Capital restant dû", "Patrimoine net",
    )
    assert len(p.tableau.lignes) == 11
    assert p.tableau.lignes[0][0] == "2026"
    assert [k.libelle for k in p.kpis] == [
        "Patrimoine net en 2036",
        "Patrimoine net en 2026",
        "Capital restant dû en 2036",
        "Trésorerie en 2036",
    ]
    assert p.tableaux[0].titre == "Budget de l'année"
    assert any("Aucune fiscalité calculée" in h for h in p.hypotheses)


@pytest.mark.parametrize(
    "surcharge, mot",
    [
        ({"pret_1_capital": 100_000, "pret_1_taux_pct": 3.0, "pret_1_annee_fin": 20355}, "trop lointaine"),
        (
            {
                "acquisition_annee": 2028, "acquisition_prix": 200_000,
                "acquisition_emprunt": 100_000, "acquisition_taux_pct": 3.0,
                "acquisition_duree_ans": 9000,
            },
            "ans au plus",
        ),
        ({"taux_immobilier_pct": 1e308}, "hors des bornes"),
        ({"valeur_immobilier": float("inf")}, "hors des bornes"),
    ],
)
def test_une_saisie_hors_bornes_est_refusee_avec_son_motif(surcharge, mot):
    from datetime import date as _date

    from calculateurs_charlie.boite_a_outils.projection import projeter_depuis_formulaire

    p = {"horizon_ans": 10, "valeur_immobilier": 300_000, **surcharge}
    resultat, motif = projeter_depuis_formulaire(p, jour=_date(2026, 9, 29))
    assert resultat is None
    assert mot in motif


def test_une_duree_de_moins_de_deux_ans_s_ecrit_au_singulier():
    from calculateurs_charlie.boite_a_outils.montants import ans_fr

    assert ans_fr(1).endswith("an") and not ans_fr(1).endswith("ans")
    assert ans_fr(1.5).endswith("an") and not ans_fr(1.5).endswith("ans")
    assert ans_fr(2).endswith("ans")


def test_une_echeance_trop_faible_se_dit():
    from datetime import date as _date

    from calculateurs_charlie.boite_a_outils.projection import projeter_depuis_formulaire

    r, motif = projeter_depuis_formulaire(
        {
            "horizon_ans": 5, "valeur_immobilier": 300_000, "pret_1_capital": 100_000,
            "pret_1_taux_pct": 3.0, "pret_1_mensualite": 300, "pret_1_annee_fin": 2029,
        },
        jour=_date(2026, 9, 29),
    )
    assert motif is None
    assert any("ne suffit pas à l'éteindre" in a for a in r.alertes)

    r, motif = projeter_depuis_formulaire(
        {
            "horizon_ans": 5, "valeur_immobilier": 300_000, "pret_1_capital": 100_000,
            "pret_1_taux_pct": 3.0, "pret_1_mensualite": 100,
        },
        jour=_date(2026, 9, 29),
    )
    assert motif is None
    assert sum("ne couvre pas les intérêts" in a for a in r.alertes) == 1

    r, motif = projeter_depuis_formulaire(
        {
            "horizon_ans": 5, "valeur_immobilier": 300_000, "pret_1_capital": 100_000,
            "pret_1_taux_pct": 3.0, "pret_1_annee_fin": 2040,
        },
        jour=_date(2026, 9, 29),
    )
    assert motif is None
    assert not any("ne suffit pas" in a or "ne couvre pas" in a for a in r.alertes)


def test_sans_horizon_la_projection_court_dix_ans_et_le_dit():
    sans = {k: v for k, v in FORMULAIRE.items() if k != "horizon_ans"}
    r, motif = projeter_depuis_formulaire(sans, jour=JOUR)
    assert motif is None
    assert r.horizon_ans == 10
    assert r.fin.annee == 2036
    assert [h for h in r.hypotheses if "dix ans par défaut" in h] == [
        h for h in r.hypotheses if h.startswith("Projection sur 10\xa0ans")
    ]
    assert any("(dix ans par défaut)" in h for h in r.hypotheses)


def test_sans_horizon_la_projection_va_jusqu_a_la_derniere_annee_saisie():
    sans = {k: v for k, v in FORMULAIRE.items() if k != "horizon_ans"}
    r, motif = projeter_depuis_formulaire(
        {**sans, "annee_retraite": 2041, "revenus_retraite_annuels": 30_000}, jour=JOUR
    )
    assert motif is None
    assert r.fin.annee == 2041
    assert any("2041" in h and "prolongés" in h for h in r.hypotheses if "dix ans par défaut" in h)


def test_un_horizon_saisi_ne_dit_rien_de_plus():
    r, _ = projeter_depuis_formulaire(FORMULAIRE, jour=JOUR)
    assert not any("horizon non saisi" in h for h in r.hypotheses)


from calculateurs_charlie.boite_a_outils.projection import ImpotProjete, bareme_de_l_annee
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu, millesimes_impot


def test_le_bareme_est_celui_de_l_annee_sinon_le_dernier_connu():
    dernier = max(millesimes_impot())
    assert bareme_de_l_annee(dernier) == dernier
    assert bareme_de_l_annee(dernier + 7) == dernier
    assert bareme_de_l_annee(min(millesimes_impot()) - 1) is None


def test_l_impot_de_chaque_annee_vient_du_moteur_d_impot():
    i = ImpotProjete(revenu_imposable=60_000, situation="couple", nombre_parts=2.0, indexation_pct=2.0)
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=3, flux=[FluxProjete("Salaires", "revenu", 80_000, 2.0)], impot=i,
    )
    assert r.impot_recalcule
    dernier = max(millesimes_impot())
    for a in r.annees:
        revenu = 60_000 * 1.02 ** (a.annee - JOUR.year)
        attendu = calculer_impot_revenu(
            revenu_imposable=round(revenu, 2), nombre_parts=2.0, annee_revenus=dernier,
            situation="couple",
        )
        assert a.impot_revenu == attendu.impot_du
        assert a.bareme_impot == dernier and a.bareme_reporte
    sans = projeter_patrimoine(jour=JOUR, horizon_ans=3, flux=[FluxProjete("Salaires", "revenu", 80_000, 2.0)])
    ecart = sans.fin.tresorerie - r.fin.tresorerie
    assert ecart == pytest.approx(sum(a.impot_revenu for a in r.annees), abs=1)
    assert any("dernier barème connu" in h and "surestimé" in h for h in r.hypotheses)
    assert any("dernier connu" in phrase for phrase in lecture_projection(r))


def test_un_impot_qui_ne_bouge_pas_se_dit_stable():
    i = ImpotProjete(revenu_imposable=60_000, situation="couple", nombre_parts=2.0)
    r = projeter_patrimoine(jour=JOUR, horizon_ans=3, flux=[FluxProjete("Salaires", "revenu", 80_000)], impot=i)
    phrase = next(p for p in lecture_projection(r) if p.startswith("L'impôt sur le revenu"))
    assert "reste stable à" in phrase and "passe de" not in phrase


def test_le_revenu_imposable_de_retraite_prend_le_relais():
    i = ImpotProjete(
        revenu_imposable=60_000, situation="couple", nombre_parts=2.0,
        annee_retraite=JOUR.year + 2, revenu_imposable_retraite=30_000,
    )
    r = projeter_patrimoine(
        jour=JOUR, horizon_ans=3, flux=[FluxProjete("Salaires", "revenu", 80_000)], impot=i,
    )
    assert [a.revenu_imposable for a in r.annees] == [60_000, 30_000, 30_000]
    assert r.annees[1].impot_revenu < r.annees[0].impot_revenu
    assert projeter_patrimoine(
        jour=JOUR, horizon_ans=3, flux=[FluxProjete("Salaires", "revenu", 80_000)],
        impot=ImpotProjete(60_000, "couple", 2.0, annee_retraite=JOUR.year + 2),
    ) is None


def test_le_formulaire_ouvre_l_impot_avec_le_revenu_imposable_et_le_foyer():
    base = {"horizon_ans": 5, "revenus_annuels": 90_000, "valeur_financier": 100_000}
    r, _ = projeter_depuis_formulaire(base, jour=JOUR)
    assert not r.impot_recalcule
    assert any(h.startswith("Aucune fiscalité calculée") for h in r.hypotheses)
    r, motif = projeter_depuis_formulaire({**base, "revenu_imposable": 70_000}, jour=JOUR)
    assert r is None and "situation du foyer" in motif
    r, motif = projeter_depuis_formulaire(
        {**base, "revenu_imposable": 70_000, "situation": "couple", "enfants": 2}, jour=JOUR,
    )
    assert motif is None and r.impot_recalcule
    assert "3 parts" in " ".join(r.hypotheses)


def test_un_revenu_imposable_de_retraite_absent_s_estime_et_se_dit():
    p = {
        "horizon_ans": 6, "revenus_annuels": 90_000, "revenu_imposable": 72_000,
        "situation": "couple", "annee_retraite": JOUR.year + 3,
        "revenus_retraite_annuels": 50_000,
    }
    r, motif = projeter_depuis_formulaire(p, jour=JOUR)
    assert motif is None
    assert r.annees[-1].revenu_imposable == 40_000
    assert any(h.startswith("Revenu imposable de retraite estimé") for h in r.hypotheses)
    saisi, _ = projeter_depuis_formulaire({**p, "revenu_imposable_retraite": 35_000}, jour=JOUR)
    assert saisi.annees[-1].revenu_imposable == 35_000
    assert not any(h.startswith("Revenu imposable de retraite non saisi") for h in saisi.hypotheses)
