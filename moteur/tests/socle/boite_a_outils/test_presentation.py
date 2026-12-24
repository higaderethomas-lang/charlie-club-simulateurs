from calculateurs_charlie.boite_a_outils.credit import calculer_credit
from calculateurs_charlie.boite_a_outils.epargne import projeter_epargne
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    presenter_credit,
    presenter_demembrement,
    presenter_donation,
    presenter_droit_partage,
    presenter_epargne,
    presenter_flat_tax,
    presenter_foncier,
    presenter_frais_notaire,
    presenter_ifi,
    presenter_impot_revenu,
    presenter_lmnp,
    presenter_per,
    presenter_pv_immo,
    presenter_succession,
)
from calculateurs_charlie.fiscalite.demembrement import calculer_demembrement
from calculateurs_charlie.fiscalite.droit_partage import calculer_droit_partage
from calculateurs_charlie.fiscalite.droits_donation import calculer_donation
from calculateurs_charlie.fiscalite.droits_succession import calculer_succession
from calculateurs_charlie.fiscalite.flat_tax import comparer_flat_tax_bareme
from calculateurs_charlie.fiscalite.frais_notaire import calculer_frais_notaire
from calculateurs_charlie.fiscalite.ifi import calculer_ifi
from calculateurs_charlie.boite_a_outils.budget import calculer_budget
from calculateurs_charlie.boite_a_outils.presentation import presenter_budget
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.fiscalite.lmnp import comparer_regimes_lmnp
from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction
from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere
from calculateurs_charlie.fiscalite.revenus_fonciers import comparer_regimes_fonciers


def _toutes_les_presentations() -> list[Presentation]:
    return [
        presenter_budget(
            calculer_budget(
                {
                    "salaires": 5_200.0,
                    "credit_residence_principale": 1_900.0,
                    "alimentation": 800.0,
                    "epargne_assurance_vie": 300.0,
                },
                personnes_foyer=4,
                epargne_disponible=20_000.0,
            )
        ),
        presenter_impot_revenu(
            calculer_impot_revenu(
                revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
                situation="celibataire", domicile="guadeloupe_martinique_reunion",
                reductions=2_000, credits=300, prelevement_verse=400,
            )
        ),
        presenter_impot_revenu(
            calculer_impot_revenu(
                revenu_imposable=60_000, nombre_parts=2, annee_revenus=2024,
                situation="couple",
            )
        ),
        presenter_per(
            calculer_per_deduction(
                versement=6_000, statut="salarie", revenus_professionnels=60_000,
                revenu_imposable=60_000, nombre_parts=1, situation="celibataire",
                annee_revenus=2025,
            )
        ),
        presenter_flat_tax(
            comparer_flat_tax_bareme(
                montant=20_000, nature="dividendes", revenu_imposable=60_000,
                nombre_parts=2, situation="couple", annee_revenus=2024,
            )
        ),
        presenter_pv_immo(
            calculer_plus_value_immobiliere(
                prix_achat=200_000, prix_vente=320_000, duree_detention_ans=13,
                annee_cession=2025,
            )
        ),
        presenter_frais_notaire(
            calculer_frais_notaire(prix=350_000, type_bien="ancien")
        ),
        presenter_credit(
            calculer_credit(
                capital=300_000, taux_annuel_pct=3.4, duree_mois=300,
                taux_assurance_pct=0.3, revenus_mensuels=5_000,
            )
        ),
        presenter_epargne(
            projeter_epargne(
                capital_initial=0, versement_mensuel=500, taux_annuel_pct=4.0,
                duree_ans=15,
            )
        ),
        presenter_donation(
            calculer_donation(
                montant=200_000, lien="enfant", nue_propriete=True, age_donateur=65
            )
        ),
        presenter_succession(
            calculer_succession(
                part_taxable=400_000, lien="enfant", capitaux_avant_70=200_000,
                primes_apres_70=50_000,
            )
        ),
        presenter_succession(
            calculer_succession(part_taxable=500_000, lien="epoux_pacs")
        ),
        presenter_ifi(calculer_ifi(patrimoine_net_taxable=1_350_000)),
        presenter_foncier(
            comparer_regimes_fonciers(
                loyers_annuels=12_000, charges_reelles=15_000, tmi_pct=30.0,
                annee_revenus=2025,
            )
        ),
        presenter_lmnp(
            comparer_regimes_lmnp(
                recettes_annuelles=18_000, charges_reelles=6_000,
                amortissement_declare=7_000, tmi_pct=30.0, annee_revenus=2025,
            )
        ),
        presenter_demembrement(
            calculer_demembrement(
                valeur_pleine_propriete=100_000, duree_fixe_ans=15, age_usufruitier=80
            )
        ),
        presenter_droit_partage(
            calculer_droit_partage(actif_net_partage=600_000, nature="divorce_pacs")
        ),
    ]


def test_chaque_presentation_est_complete():
    for p in _toutes_les_presentations():
        assert len(p.kpis) >= 3
        assert len(p.lecture) >= 2
        assert p.hypotheses, "les hypothèses sont la moitié du produit"
        for kpi in p.kpis:
            assert kpi.libelle and kpi.valeur


def test_typographie_des_textes():
    for p in _toutes_les_presentations():
        textes = [k.libelle for k in p.kpis] + [k.valeur for k in p.kpis]
        textes += list(p.lecture) + list(p.hypotheses) + list(p.avertissements)
        if p.tableau is not None:
            textes += [p.tableau.titre, *p.tableau.colonnes]
            for ligne in p.tableau.lignes:
                textes += list(ligne)
        for texte in textes:
            for interdit in ("\u2014", "\u2013", "\u00b7"):
                assert interdit not in texte, texte
            assert "simulateur" not in texte.lower(), texte


def test_les_tableaux_portent_la_serie_annuelle():
    credit = presenter_credit(
        calculer_credit(capital=120_000, taux_annuel_pct=3.0, duree_mois=240)
    )
    assert credit.tableau is not None
    assert len(credit.tableau.lignes) == 20
    epargne = presenter_epargne(
        projeter_epargne(
            capital_initial=1_000, versement_mensuel=100, taux_annuel_pct=3.0,
            duree_ans=10,
        )
    )
    assert epargne.tableau is not None
    assert len(epargne.tableau.lignes) == 10


def test_l_impot_outre_mer_montre_la_refaction_et_le_chemin_jusqu_au_solde():
    p = presenter_impot_revenu(
        calculer_impot_revenu(
            revenu_imposable=30_000, nombre_parts=1, annee_revenus=2024,
            situation="celibataire", domicile="guadeloupe_martinique_reunion",
            reductions=500, prelevement_verse=1_000,
        )
    )
    assert p.tableau is not None
    lignes = dict(p.tableau.lignes)
    assert "Réfaction outre-mer" in lignes
    assert "Solde à recevoir" in lignes
    assert [k.libelle for k in p.kpis][-2:] == ["Impôt net", "Solde à recevoir"]
    assert any("Martinique" in phrase for phrase in p.lecture)
    assert any("domicile fiscal au 31 décembre" in h for h in p.hypotheses)


def test_l_impot_simple_se_presente_sans_tableau():
    p = presenter_impot_revenu(
        calculer_impot_revenu(
            revenu_imposable=60_000, nombre_parts=2, annee_revenus=2024, situation="couple"
        )
    )
    assert p.tableau is None
    assert len(p.kpis) == 3
    assert p.hypotheses[0] == "Impôt au barème avant réductions et crédits d'impôt."


def test_le_budget_signale_ce_qui_le_fragilise():
    p = presenter_budget(
        calculer_budget({"salaires": 4_000.0, "credit_residence_principale": 1_600.0})
    )
    assert [k.libelle for k in p.kpis] == [
        "Reste à vivre",
        "Capacité d'épargne",
        "Capacité d'épargne, part des revenus",
        "Taux d'endettement",
    ]
    assert any("plafond, pas une mesure" in a for a in p.avertissements)
    assert any("au-dessus du repère" in a for a in p.avertissements)
    assert p.tableau.lignes[-1][0] == "Capacité d'épargne"
    assert p.tableaux[0].titre == "Détail des postes"


def test_acquisition_locatif_et_societe_civile_se_presentent():
    from calculateurs_charlie.boite_a_outils.acquisition import calculer_capacite_acquisition
    from calculateurs_charlie.boite_a_outils.investissement_locatif import simuler_investissement_locatif
    from calculateurs_charlie.boite_a_outils.presentation import (
        presenter_capacite_acquisition,
        presenter_societe_civile,
    )
    from calculateurs_charlie.boite_a_outils.presentation_immobilier import presenter_investissement_locatif
    from calculateurs_charlie.fiscalite.societe_civile import comparer_societe_civile

    capacite = presenter_capacite_acquisition(
        calculer_capacite_acquisition(
            revenus_mensuels=6_000, taux_annuel_pct=3.5, duree_ans=27, apport=50_000
        )
    )
    assert capacite.kpis[0].libelle == "Prix maximal du bien"
    assert any("au-delà du repère de 25 ans" in a for a in capacite.avertissements)

    locatif = presenter_investissement_locatif(
        simuler_investissement_locatif(
            prix=200_000, loyer_mensuel=900, apport=216_000, frais_acquisition=16_000,
            tmi_pct=30.0, annee_debut=2026,
        )
    )
    assert locatif.kpis[0].libelle == "Régime le plus favorable"
    assert locatif.kpis[3].libelle == "Excédent mensuel moyen"

    societe = presenter_societe_civile(
        comparer_societe_civile(
            loyers_annuels=36_000, charges=6_000, interets=5_000, amortissement=10_000,
            tmi_pct=41.0, annee=2026,
        )
    )
    assert any("se paie à la revente" in p for p in societe.lecture)
    assert societe.tableau.colonnes == (
        "Ligne", "Impôt sur le revenu", "Impôt sur les sociétés",
    )
    for p in (capacite, locatif, societe):
        for texte in (*p.lecture, *p.hypotheses, *p.avertissements):
            assert not any(chr(c) in texte for c in (0x2014, 0x2013, 0xB7))


def test_l_ifi_compose_montre_le_chemin_du_patrimoine_au_net_taxable():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_ifi
    from calculateurs_charlie.fiscalite.ifi import calculer_ifi

    p = presenter_ifi(
        calculer_ifi(
            residence_principale=1_000_000, autres_biens=1_500_000, dettes=200_000,
            revenus_annee_precedente=60_000, impots_annee_precedente=45_000,
        )
    )
    assert p.tableau.titre == "Vos actifs immobiliers"
    assert [t.titre for t in p.tableaux] == ["Votre passif", "Du patrimoine à l'IFI à payer"]
    assert [k.libelle for k in p.kpis] == [
        "IFI à payer", "Patrimoine net taxable", "Taux marginal", "Taux moyen", "Plafonnement",
    ]
    assert any("Le plafonnement joue" in phrase for phrase in p.lecture)
    passif = {ligne[0]: ligne[2] for ligne in p.tableaux[0].lignes}
    assert "IFI théorique dû au 1er janvier" in passif
    simple = presenter_ifi(calculer_ifi(patrimoine_net_taxable=2_400_000))
    assert simple.tableau.titre == "Du patrimoine à l'IFI à payer"
    assert simple.tableaux == ()
    assert len(simple.kpis) == 4


def test_la_societe_civile_ne_dit_ramene_que_s_il_y_a_un_amortissement():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_societe_civile
    from calculateurs_charlie.fiscalite.societe_civile import comparer_societe_civile

    commun = dict(loyers_annuels=60_000, charges=10_000, interets=15_000, tmi_pct=41, annee=2025)
    sans = " ".join(presenter_societe_civile(comparer_societe_civile(**commun)).lecture)
    assert "ramène" not in sans
    assert "sans amortissement, le résultat" in sans
    avec = " ".join(presenter_societe_civile(comparer_societe_civile(**commun, amortissement=20_000)).lecture)
    assert "l'amortissement de 20" in avec and "ramène le résultat" in avec


def test_le_budget_dit_le_taux_d_epargne_programmee_quand_elle_est_declaree():
    p = presenter_budget(calculer_budget({"salaires": 4_000.0, "epargne_assurance_vie": 400.0}))
    kpis = {k.libelle: k.valeur for k in p.kpis}
    assert kpis["Taux d'épargne programmée"] == "10 %"
    assert "Capacité d'épargne, part des revenus" in kpis


def test_la_rente_viagere_dit_sa_part_imposable_son_impot_et_son_net():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_rente_viagere
    from calculateurs_charlie.fiscalite.rente_viagere import simuler_rente_viagere

    r = simuler_rente_viagere(
        rente_annuelle=None, capital=300_000, taux_conversion_pct=4.0,
        age_entree_en_jouissance=67, revenu_imposable=40_000, nombre_parts=2.0,
        situation="couple", annee_revenus=2024, domicile="guadeloupe_martinique_reunion",
    )
    p = presenter_rente_viagere(r)
    assert p.kpis[0].libelle == "Rente nette par mois"
    lecture = " ".join(p.lecture)
    assert "convertis au taux de conversion de l'assureur" in lecture
    assert "réfaction outre-mer" in lecture
    assert any("art. 158, 6 du CGI" in h for h in p.hypotheses)
    paliers = p.tableaux[0]
    assert [l[0] for l in paliers.lignes][2] == "De 60 à 69 ans (cette rente)"
    assert [g.titre for g in p.graphiques][0] == "L'impôt du foyer, sans et avec la rente"
    for texte in (*p.lecture, *p.hypotheses, *(k.libelle for k in p.kpis)):
        for interdit in ("\u2014", "\u2013", "\u00b7"):
            assert interdit not in texte


def test_la_projection_montre_l_impot_recalcule_et_son_bareme_ligne_par_ligne():
    from datetime import date

    from calculateurs_charlie.boite_a_outils.presentation import presenter_projection
    from calculateurs_charlie.boite_a_outils.projection import projeter_depuis_formulaire

    r, _ = projeter_depuis_formulaire(
        {"horizon_ans": 3, "revenus_annuels": 90_000, "revenu_imposable": 70_000, "situation": "couple"},
        jour=date(2026, 10, 6),
    )
    p = presenter_projection(r)
    budget = p.tableaux[0]
    assert {"Revenu imposable", "Impôt sur le revenu", "Barème"} <= set(budget.colonnes)
    bareme = budget.colonnes.index("Barème")
    assert all(ligne[bareme].endswith("(dernier connu)") for ligne in budget.lignes)
    assert p.kpis[-1].libelle == "Impôt sur le revenu en 2029"
    assert p.graphiques[-1].titre == "Impôt sur le revenu recalculé, par année"
    r, _ = projeter_depuis_formulaire({"horizon_ans": 3, "revenus_annuels": 90_000}, jour=date(2026, 10, 6))
    assert "Barème" not in presenter_projection(r).tableaux[0].colonnes


def test_la_rente_reversible_a_son_tableau_et_ses_hypotheses():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_rente_viagere
    from calculateurs_charlie.fiscalite.rente_viagere import simuler_rente_viagere

    r = simuler_rente_viagere(
        rente_annuelle=10_000, age_entree_en_jouissance=66, revenu_imposable=40_000,
        nombre_parts=2.0, situation="couple", annee_revenus=2025, taux_reversion_pct=60,
        lien_reversataire="autre", age_reversataire_a_la_reversion=55,
    )
    p = presenter_rente_viagere(r)
    assert p.tableaux[0].titre == "La réversion"
    assert any("non chiffrée" in v for _, v in p.tableaux[0].lignes)
    assert any("que le notaire ou l'assureur établit" in phrase for phrase in p.lecture)
    for texte in (*p.lecture, *p.hypotheses):
        for interdit in ("\u2014", "\u2013", "\u00b7"):
            assert interdit not in texte


def test_le_parent_isole_ne_se_dit_pas_non_retenu_quand_il_est_applique():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_impot_revenu
    from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
    from calculateurs_charlie.fiscalite.quotient_familial import Composition, quotient_familial

    composition = Composition(situation="celibataire", enfants=1, parent_isole=True)
    r = calculer_impot_revenu(
        revenu_imposable=60_000, nombre_parts=quotient_familial(composition, 2025).parts,
        annee_revenus=2025, situation="celibataire", composition=composition,
    )
    assert round(r.impot_net) == 6_842
    p = presenter_impot_revenu(r, parent_isole=True)
    texte = " ".join(p.lecture + p.hypotheses)
    assert "que refait le diagnostic" not in texte and "non retenues : les demi-parts" not in texte
    assert "case T" in texte


def test_la_donation_en_nue_propriete_dit_ce_qui_est_recu_aujourd_hui_et_au_deces():
    """300 000 EUR en nue-propriété, donateur de 55 ans (usufruit 50 %, art. 669) : nue-propriété de
    150 000, 50 000 taxables après 100 000 d'abattement, 403,60 + 403,70 + 573,45 + 20 % de 34 068
    (6 813,60) = 8 194 de droits.
    """
    from datetime import date

    from calculateurs_charlie.boite_a_outils.presentation import presenter_donation
    from calculateurs_charlie.fiscalite.droits_donation import calculer_donation

    r = calculer_donation(montant=300_000, lien="enfant", age_donateur=55, nue_propriete=True,
                          date_donation=date(2026, 10, 17))
    assert (r.assiette, r.droits, r.net_transmis) == (150_000, 8_194, 291_806)
    p = presenter_donation(r)
    lecture = p.lecture[1].replace(" ", " ").replace("\xa0", " ")
    assert lecture.startswith("Le donataire reçoit aujourd'hui la nue-propriété, 150 000 €")
    assert p.kpis[1].libelle == "Net transmis au décès de l'usufruitier"


def test_le_graphique_des_tranches_dit_le_plafonnement_qu_il_ne_montre_pas():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_impot_revenu
    from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

    r = calculer_impot_revenu(revenu_imposable=95_000, nombre_parts=3, annee_revenus=2025, situation="couple")
    assert r.plafonnement_quotient > 0
    lecture = presenter_impot_revenu(r).graphiques[0].lecture
    assert "avant le plafonnement du quotient familial" in lecture
    assert "qui ajoute" in lecture and "droits simples de" in lecture


def test_la_rente_viagere_visee_dit_le_capital_necessaire_en_tete():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_rente_viagere
    from calculateurs_charlie.fiscalite.rente_viagere import simuler_rente_viagere

    r = simuler_rente_viagere(
        rente_annuelle=None, rente_visee=12_000, taux_conversion_pct=4.0,
        age_entree_en_jouissance=67, revenu_imposable=40_000, nombre_parts=2.0,
        situation="couple", annee_revenus=2024,
    )
    p = presenter_rente_viagere(r)
    assert p.kpis[0].libelle == "Capital nécessaire"
    assert p.lecture[0].startswith("Pour une rente de ")
    assert "Capital nécessaire" in [l[0] for l in p.tableau.lignes]
    assert any(h.startswith("Capital nécessaire : la rente visée divisée") for h in p.hypotheses)
    for texte in (*p.lecture, *p.hypotheses, *(k.libelle for k in p.kpis)):
        for interdit in ("\u2014", "\u2013", "\u00b7"):
            assert interdit not in texte
