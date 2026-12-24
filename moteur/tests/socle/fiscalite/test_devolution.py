"""Dévolution civile : liquidation du régime, héritiers, réserve (Code civil)."""
from fractions import Fraction

import pytest

from calculateurs_charlie.fiscalite.devolution import (
    devolution,
    liquider,
    part_pp_du_conjoint,
    quotite_disponible,
)


def _par_qualite(dev):
    return {a.qualite: a for a in dev.attributions}


def test_communaute_legale_moitie_de_la_communaute_au_defunt():
    liq = liquider(statut="marie", regime="communaute_legale", biens_communs=600_000, propres_defunt=50_000, propres_survivant=20_000)
    assert liq.actif_successoral == 350_000
    assert liq.part_du_survivant == 320_000


def test_participation_aux_acquets_la_creance_est_la_moitie_de_la_difference():
    liq = liquider(
        statut="marie", regime="participation_acquets", biens_communs=0,
        propres_defunt=500_000, propres_survivant=150_000, acquets_defunt=400_000, acquets_survivant=100_000,
    )
    assert liq.creance_participation == 150_000
    assert liq.actif_successoral == 350_000
    assert liq.part_du_survivant == 300_000


def test_communaute_universelle_avec_attribution_integrale_rien_n_entre_au_premier_deces():
    liq = liquider(
        statut="marie", regime="communaute_universelle_attribution_integrale",
        biens_communs=500_000, propres_defunt=100_000, propres_survivant=0,
    )
    assert liq.actif_successoral == 0
    assert liq.part_du_survivant == 600_000
    assert liq.attribution_integrale


def test_clause_de_partage_inegal_de_la_communaute():
    liq = liquider(statut="marie", regime="communaute_legale", biens_communs=400_000, propres_defunt=0, propres_survivant=0, part_communaute_survivant=0.75)
    assert liq.actif_successoral == 100_000


def test_pacs_et_concubins_l_indivision_par_moitie():
    liq = liquider(statut="pacs", regime=None, biens_communs=300_000, propres_defunt=10_000, propres_survivant=0)
    assert liq.actif_successoral == 160_000


def test_reserve_de_l_article_913():
    assert quotite_disponible(1) == Fraction(1, 2)
    assert quotite_disponible(2) == Fraction(1, 3)
    assert quotite_disponible(3) == Fraction(1, 4)
    assert quotite_disponible(5) == Fraction(1, 4)


def test_enfants_communs_le_conjoint_est_repute_choisir_l_usufruit():
    dev = devolution(statut="marie", enfants_communs=2)
    q = _par_qualite(dev)
    assert dev.option_conjoint == "usufruit_total"
    assert q["conjoint"].us == 1
    assert q["enfant_commun"].np == Fraction(1, 2) and q["enfant_commun"].nombre == 2
    assert set(dev.options_ouvertes) == {"usufruit_total", "quart_pleine_propriete"}


def test_enfant_d_une_autre_union_le_conjoint_n_a_que_le_quart_en_pleine_propriete():
    dev = devolution(statut="marie", enfants_communs=1, enfants_defunt=1, option_conjoint="usufruit_total")
    q = _par_qualite(dev)
    assert dev.option_conjoint == "quart_pleine_propriete"
    assert q["conjoint"].pp == Fraction(1, 4)
    assert q["enfant_commun"].pp == Fraction(3, 8) and q["enfant_defunt"].pp == Fraction(3, 8)
    assert any("art. 757" in a for a in dev.avertissements)


def test_donation_entre_epoux_trois_options_de_l_article_1094_1():
    for option, attendu in (
        ("quotite_disponible_pp", (Fraction(1, 4), 0)),
        ("quart_pp_trois_quarts_usufruit", (Fraction(1, 4), Fraction(3, 4))),
        ("usufruit_total", (0, 1)),
    ):
        dev = devolution(statut="marie", enfants_communs=3, donation_entre_epoux=True, option_conjoint=option)
        c = _par_qualite(dev)["conjoint"]
        assert (c.pp, c.us) == attendu, option


def test_donation_entre_epoux_ouvre_l_usufruit_meme_avec_un_enfant_d_une_autre_union():
    dev = devolution(statut="marie", enfants_defunt=1, donation_entre_epoux=True, option_conjoint="usufruit_total")
    assert dev.option_conjoint == "usufruit_total"


def test_sans_age_du_conjoint_l_usufruit_cede_la_place_a_la_pleine_propriete():
    dev = devolution(statut="marie", enfants_communs=2, usufruit_valorisable=False)
    assert dev.option_conjoint == "quart_pleine_propriete"
    assert dev.avertissements


def test_sans_descendants_un_quart_a_chaque_parent_le_reste_au_conjoint():
    q = _par_qualite(devolution(statut="marie", parents_vivants=2))
    assert q["conjoint"].pp == Fraction(1, 2) and q["parent"].pp == Fraction(1, 4) and q["parent"].nombre == 2
    q = _par_qualite(devolution(statut="marie", parents_vivants=1, freres_soeurs=3))
    assert q["conjoint"].pp == Fraction(3, 4) and "frere_soeur" not in q


def test_sans_descendants_ni_parents_tout_au_conjoint_et_le_droit_de_retour_se_dit():
    dev = devolution(statut="marie", freres_soeurs=2)
    assert _par_qualite(dev)["conjoint"].pp == 1
    assert any("757-3" in a for a in dev.avertissements)


def test_celibataire_parents_et_freres_et_soeurs():
    q = _par_qualite(devolution(statut="seul", parents_vivants=2, freres_soeurs=2))
    assert q["parent"].pp == Fraction(1, 4) and q["frere_soeur"].pp == Fraction(1, 4)
    q = _par_qualite(devolution(statut="seul", parents_vivants=1, freres_soeurs=3))
    assert q["parent"].pp == Fraction(1, 4) and q["frere_soeur"].pp == Fraction(1, 4)


def test_le_partenaire_de_pacs_n_herite_pas_sans_testament():
    dev = devolution(statut="pacs", enfants_communs=2)
    assert "partenaire" not in _par_qualite(dev)
    dev = devolution(statut="pacs", enfants_communs=2, legs_quotite_disponible=True)
    q = _par_qualite(dev)
    assert q["partenaire"].pp == Fraction(1, 3) and q["enfant_commun"].pp == Fraction(1, 3)


def test_le_concubin_legataire_universel_sans_descendants():
    q = _par_qualite(devolution(statut="concubin", parents_vivants=2, legs_quotite_disponible=True))
    assert q["concubin"].pp == 1 and "parent" not in q


def test_sans_aucun_heritier_proche_la_part_se_dit():
    dev = devolution(statut="seul")
    assert _par_qualite(dev)["eloignes"].pp == 1 and dev.avertissements


def test_part_du_conjoint_sur_la_masse_augmentee_des_donations():
    assert part_pp_du_conjoint(
        fraction=Fraction(1, 3), actif=400_000, donations_aux_enfants=200_000, reserve=Fraction(2, 3)
    ) == Fraction(1, 2)


def test_representation_partage_par_souche():
    """Trois enfants dont un prédécédé représenté par deux petits-enfants : un tiers par
    souche, un sixième à chaque petit-enfant (art. 753)."""
    d = devolution(statut="seul", enfants_communs=3, representes_predeces=1, representants_par_souche=2)
    enfant = next(a for a in d.attributions if a.qualite == "enfant_commun")
    rep = next(a for a in d.attributions if a.qualite == "representant_predecede")
    assert (enfant.nombre, enfant.pp) == (2, Fraction(1, 3))
    assert (rep.nombre, rep.pp) == (2, Fraction(1, 6))
    # La souche compte pour un enfant dans la réserve (art. 913 et 913-1).
    assert d.quotite_disponible == Fraction(1, 4)
    assert any("art. 751, 753 et 754" in r for r in d.regles)


def test_part_du_conjoint_apres_un_legs_sans_entamer_la_reserve():
    """Actif 400 000, legs 100 000 : le quart légal (100 000 sur la masse) ne s'exerce
    que sur les 300 000 restants, sans entamer la réserve de deux tiers (266 667) :
    33 333, soit 1/9 du reste (art. 758-5)."""
    part = part_pp_du_conjoint(
        fraction=Fraction(1, 4), actif=400_000, donations_aux_enfants=0, reserve=Fraction(2, 3), legs=100_000
    )
    assert abs(float(part) * 300_000 - 33_333.33) < 1


def test_l_epoux_qui_doit_a_la_communaute_rapporte_et_prend_d_autant_moins():
    # La communauté a payé 80 000 € de travaux sur la maison propre du défunt (art. 1437).
    liq = liquider(
        statut="marie", regime="communaute_legale", biens_communs=400_000,
        propres_defunt=300_000, propres_survivant=0, recompenses_dues_par_defunt=80_000,
    )
    assert liq.boni_communaute == 480_000
    assert liq.solde_recompenses_defunt == -80_000
    assert liq.actif_successoral == 300_000 + 240_000 - 80_000
    assert liq.part_du_survivant == 240_000
    assert liq.actif_successoral + liq.part_du_survivant == 700_000
    assert "art. 1437" in liq.explication and "1470" in liq.explication


def test_la_communaute_qui_doit_a_l_epoux_lui_laisse_prelever():
    # La communauté a encaissé 100 000 € du prix d'un propre du survivant (art. 1433).
    liq = liquider(
        statut="marie", regime="communaute_legale", biens_communs=400_000,
        propres_defunt=0, propres_survivant=0, recompenses_dues_au_survivant=100_000,
    )
    assert liq.boni_communaute == 300_000
    assert liq.solde_recompenses_survivant == 100_000
    assert liq.actif_successoral == 150_000
    assert liq.part_du_survivant == 250_000
    assert "art. 1433" in liq.explication


def test_communaute_insuffisante_les_prelevements_au_prorata():
    liq = liquider(
        statut="marie", regime="communaute_legale", biens_communs=50_000,
        propres_defunt=0, propres_survivant=0,
        recompenses_dues_au_defunt=60_000, recompenses_dues_au_survivant=40_000,
    )
    assert liq.boni_communaute == 0
    assert liq.actif_successoral == 30_000
    assert liq.part_du_survivant == 20_000
    assert liq.recompenses_non_prelevees == 50_000
    assert "1472" in liq.explication


def test_le_boni_se_partage_selon_la_clause_de_partage_inegal():
    liq = liquider(
        statut="marie", regime="communaute_legale", biens_communs=400_000,
        propres_defunt=0, propres_survivant=0, recompenses_dues_au_defunt=100_000,
        part_communaute_survivant=0.75,
    )
    assert liq.boni_communaute == 300_000
    assert liq.actif_successoral == 100_000 + 75_000
    assert liq.part_du_survivant == 225_000


def test_sans_recompense_la_liquidation_ne_change_pas():
    liq = liquider(statut="marie", regime="communaute_legale", biens_communs=600_000, propres_defunt=50_000, propres_survivant=20_000)
    assert liq.boni_communaute == 600_000
    assert liq.solde_recompenses_defunt == 0 and liq.recompenses_non_prelevees == 0
    assert "récompense" not in liq.explication


def test_les_recompenses_du_formulaire_passent_au_diagnostic():
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    commun = {
        "statut": "marie", "regime_matrimonial": "communaute_legale", "enfants_communs": 2,
        "age_client": 70, "age_conjoint": 68, "biens_communs": 400_000.0, "biens_propres_client": 300_000.0,
    }
    sans = diagnostiquer_depuis_formulaire(commun).principal.premier.liquidation
    avec = diagnostiquer_depuis_formulaire({**commun, "recompense_due_a_communaute_client": 80_000.0}).principal.premier.liquidation
    assert sans.actif_successoral == 500_000
    assert avec.actif_successoral == 460_000


def test_communaute_universelle_les_recompenses_avant_le_partage_par_moitie():
    liq = liquider(
        statut="marie", regime="communaute_universelle", biens_communs=500_000,
        propres_defunt=100_000, propres_survivant=0, recompenses_dues_au_defunt=60_000,
    )
    assert liq.boni_communaute == 540_000
    assert liq.actif_successoral == 60_000 + 270_000
    assert liq.part_du_survivant == 270_000
    assert "1497" in liq.explication


def test_attribution_integrale_la_recompense_due_au_defunt_entre_dans_sa_succession():
    liq = liquider(
        statut="marie", regime="communaute_universelle_attribution_integrale", biens_communs=800_000,
        propres_defunt=0, propres_survivant=0, recompenses_dues_au_defunt=50_000,
    )
    assert liq.actif_successoral == 50_000
    assert liq.part_du_survivant == 750_000
    assert liq.attribution_integrale and "1524" in liq.explication


def test_attribution_integrale_ce_que_doit_le_defunt_ne_rend_pas_la_succession_negative():
    liq = liquider(
        statut="marie", regime="communaute_universelle_attribution_integrale", biens_communs=800_000,
        propres_defunt=0, propres_survivant=0, recompenses_dues_par_defunt=30_000,
    )
    assert liq.actif_successoral == 0
    assert liq.part_du_survivant == 800_000


def test_communaute_universelle_sans_recompense_inchangee():
    liq = liquider(statut="marie", regime="communaute_universelle", biens_communs=500_000, propres_defunt=0, propres_survivant=0)
    assert liq.actif_successoral == 250_000 and "récompense" not in liq.explication


def test_le_preciput_se_preleve_avant_partage_et_n_entre_pas_dans_la_succession():
    liq = liquider(
        statut="marie", regime="communaute_legale", biens_communs=600_000,
        propres_defunt=0, propres_survivant=0, preciput=200_000,
    )
    assert liq.preciput == 200_000
    assert liq.boni_communaute == 400_000
    assert liq.actif_successoral == 200_000
    assert liq.part_du_survivant == 400_000
    assert "1515" in liq.explication and "1516" in liq.explication


def test_le_preciput_en_communaute_universelle():
    liq = liquider(
        statut="marie", regime="communaute_universelle", biens_communs=500_000,
        propres_defunt=100_000, propres_survivant=0, preciput=200_000,
    )
    assert liq.actif_successoral == 200_000
    assert liq.part_du_survivant == 400_000


def test_le_preciput_ne_depasse_pas_la_masse_commune():
    liq = liquider(
        statut="marie", regime="communaute_legale", biens_communs=150_000,
        propres_defunt=50_000, propres_survivant=0, preciput=200_000,
    )
    assert liq.preciput == 150_000
    assert liq.actif_successoral == 50_000
    assert "réduit" in liq.explication


def test_le_preciput_ne_joue_pas_en_separation_de_biens():
    liq = liquider(
        statut="marie", regime="separation_biens", biens_communs=200_000,
        propres_defunt=0, propres_survivant=0, preciput=100_000,
    )
    assert liq.preciput == 0 and liq.actif_successoral == 100_000


def test_le_preciput_par_bien_du_formulaire():
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    commun = {
        "statut": "marie", "regime_matrimonial": "communaute_legale", "enfants_communs": 2,
        "age_client": 70, "age_conjoint": 68, "biens_communs": 800_000.0,
        "residence_principale": 400_000.0,
    }
    sans = diagnostiquer_depuis_formulaire(commun).principal.premier
    rp = diagnostiquer_depuis_formulaire({**commun, "preciput_residence": True}).principal.premier
    assert sans.liquidation.actif_successoral == 400_000
    assert rp.liquidation.actif_successoral == 200_000
    assert rp.abattement_residence == 0
    autres = diagnostiquer_depuis_formulaire({**commun, "preciput_autres_biens": 100_000.0}).principal.premier
    assert autres.liquidation.actif_successoral == 350_000
    inverse = diagnostiquer_depuis_formulaire(
        {**commun, "preciput_autres_biens": 100_000.0, "preciput_beneficiaire": "co_titulaire", "ordre_deces": "conjoint_d_abord"}
    ).principal.premier
    assert inverse.liquidation.actif_successoral == 400_000


# Société d'acquêts : art. 1387, 1497, 1536 et 1475 du Code civil. Franco-allemand : accord du 4
# février 2010, art. 2, 8, 9, 12 et 14 (décret n° 2013-488).


def test_societe_d_acquets_partagee_comme_une_communaute_le_reste_separe():
    liq = liquider(
        statut="marie", regime="separation_biens_societe_acquets", biens_communs=400_000,
        propres_defunt=300_000, propres_survivant=100_000,
    )
    assert liq.actif_successoral == 500_000
    assert liq.part_du_survivant == 300_000
    assert liq.creance_participation == 0
    assert "société d'acquêts" in liq.explication


def test_franco_allemand_creance_moitie_de_la_difference():
    liq = liquider(
        statut="marie", regime="participation_acquets_franco_allemande", biens_communs=0,
        propres_defunt=500_000, propres_survivant=150_000, acquets_defunt=400_000, acquets_survivant=100_000,
    )
    assert liq.creance_participation == 150_000
    assert liq.actif_successoral == 350_000
    assert liq.part_du_survivant == 300_000
    assert "accord franco-allemand" in liq.explication


def test_franco_allemand_creance_plafonnee_a_la_moitie_du_patrimoine_du_debiteur():
    liq = liquider(
        statut="marie", regime="participation_acquets_franco_allemande", biens_communs=0,
        propres_defunt=400_000, propres_survivant=50_000, acquets_defunt=600_000, acquets_survivant=0,
    )
    assert liq.creance_participation == 200_000
    assert liq.actif_successoral == 200_000
    assert "art. 14" in liq.explication


def test_franco_allemand_plafond_cote_survivant_debiteur():
    liq = liquider(
        statut="marie", regime="participation_acquets_franco_allemande", biens_communs=100_000,
        propres_defunt=0, propres_survivant=150_000, acquets_defunt=0, acquets_survivant=500_000,
    )
    assert liq.creance_participation == -100_000
    assert liq.actif_successoral == 150_000


def test_la_participation_francaise_n_a_pas_de_plafond():
    liq = liquider(
        statut="marie", regime="participation_acquets", biens_communs=0,
        propres_defunt=400_000, propres_survivant=50_000, acquets_defunt=600_000, acquets_survivant=0,
    )
    assert liq.creance_participation == 300_000


def test_franco_allemand_le_patrimoine_originaire_s_indexe_sur_la_moyenne_des_deux_indices():
    from calculateurs_charlie.fiscalite.devolution import acquets_franco_allemands

    assert acquets_franco_allemands(
        300_000, originaire_a_indexer=200_000, variation_prix_france_pct=20.0, variation_prix_allemagne_pct=30.0,
    ) == 250_000
    assert acquets_franco_allemands(
        300_000, originaire_a_indexer=200_000, variation_prix_france_pct=20.0, variation_prix_allemagne_pct=None,
    ) == 300_000


def test_communaute_universelle_avec_la_clause_reste_compatible():
    clause = liquider(
        statut="marie", regime="communaute_universelle", biens_communs=500_000,
        propres_defunt=100_000, propres_survivant=0, part_communaute_survivant=1.0,
    )
    regime = liquider(
        statut="marie", regime="communaute_universelle_attribution_integrale", biens_communs=500_000,
        propres_defunt=100_000, propres_survivant=0,
    )
    assert (clause.actif_successoral, clause.part_du_survivant, clause.attribution_integrale) == (
        regime.actif_successoral, regime.part_du_survivant, regime.attribution_integrale,
    )


def test_regime_etranger_se_calcule_comme_le_regime_legal_francais():
    etranger = liquider(
        statut="marie", regime="regime_etranger", biens_communs=600_000, propres_defunt=50_000, propres_survivant=20_000,
    )
    assert etranger.actif_successoral == 350_000
    assert etranger.part_du_survivant == 320_000


def test_regime_etranger_alerte_sans_rien_bloquer():
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    r = diagnostiquer_depuis_formulaire({
        "statut": "marie", "regime_matrimonial": "regime_etranger", "enfants_communs": 2,
        "age_client": 70, "age_conjoint": 68, "biens_communs": 400_000.0,
    })
    assert r is not None and r.principal.premier.liquidation.actif_successoral == 200_000
    assert any("loi étrangère" in a and "régime légal français" in a for a in r.avertissements)


def test_franco_allemand_du_formulaire_indexe_les_acquets():
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    base = {
        "statut": "marie", "regime_matrimonial": "participation_acquets_franco_allemande",
        "enfants_communs": 1, "age_client": 70, "age_conjoint": 68,
        "biens_propres_client": 600_000.0, "biens_propres_conjoint": 100_000.0,
        "acquets_client": 400_000.0, "acquets_conjoint": 0.0,
    }
    sans = diagnostiquer_depuis_formulaire(base).principal.premier.liquidation
    avec = diagnostiquer_depuis_formulaire({
        **base, "originaire_a_indexer_client": 200_000.0,
        "variation_prix_france_pct": 10.0, "variation_prix_allemagne_pct": 10.0,
    }).principal.premier.liquidation
    assert sans.creance_participation == 200_000
    assert avec.creance_participation == 190_000


def test_societe_d_acquets_partage_inegal_et_preciput():
    liq = liquider(
        statut="marie", regime="separation_biens_societe_acquets", biens_communs=400_000,
        propres_defunt=300_000, propres_survivant=100_000, part_communaute_survivant=0.7, preciput=50_000,
    )
    assert liq.preciput == 50_000
    assert liq.actif_successoral == pytest.approx(300_000 + 350_000 * 0.3)
    assert liq.part_du_survivant == pytest.approx(100_000 + 350_000 * 0.7 + 50_000)
    assert "préciput" in liq.explication and "La société d'acquêts se partage" in liq.explication


def test_franco_allemand_dettes_d_origine_au_dela_de_l_actif():
    from calculateurs_charlie.fiscalite.devolution import acquets_franco_allemands

    assert acquets_franco_allemands(
        300_000, originaire_a_indexer=-100_000, variation_prix_france_pct=10.0, variation_prix_allemagne_pct=10.0,
    ) == pytest.approx(310_000)


def test_franco_allemand_indexation_bien_par_bien():
    from calculateurs_charlie.fiscalite.devolution import ValeurIndexee, acquets_franco_allemands

    assert acquets_franco_allemands(
        300_000, originaire_a_indexer=200_000, variation_prix_france_pct=20.0, variation_prix_allemagne_pct=30.0,
        biens_recus=(ValeurIndexee(100_000, 4.0, 6.0),),
    ) == pytest.approx(245_000)
    assert acquets_franco_allemands(300_000, biens_recus=(ValeurIndexee(100_000, 4.0, None),)) == 300_000


def test_franco_allemand_donations_reintegrees_et_plafond_releve():
    from calculateurs_charlie.fiscalite.devolution import ValeurIndexee, acquets_franco_allemands, reintegre_franco_allemand

    don = (ValeurIndexee(50_000, 10.0, 10.0),)
    assert acquets_franco_allemands(600_000, reintegrations=don) == pytest.approx(655_000)
    assert reintegre_franco_allemand(don) == pytest.approx(55_000)
    liq = liquider(
        statut="marie", regime="participation_acquets_franco_allemande", biens_communs=0,
        propres_defunt=400_000, propres_survivant=50_000, acquets_defunt=655_000, acquets_survivant=0,
        reintegrations_defunt=55_000,
    )
    assert liq.creance_participation == pytest.approx(227_500)
    assert "biens réintégrés" in liq.explication


def test_franco_allemand_du_formulaire_dettes_recus_et_donations():
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    base = {
        "statut": "marie", "regime_matrimonial": "participation_acquets_franco_allemande",
        "enfants_communs": 1, "age_client": 70, "age_conjoint": 68,
        "biens_propres_client": 600_000.0, "biens_propres_conjoint": 100_000.0,
        "acquets_client": 400_000.0, "acquets_conjoint": 0.0,
    }
    liq = diagnostiquer_depuis_formulaire({
        **base, "originaire_a_indexer_client": -100_000.0,
        "variation_prix_france_pct": 10.0, "variation_prix_allemagne_pct": 10.0,
        "recu_originaire_client": 100_000.0, "recu_variation_france_pct_client": 5.0,
        "recu_variation_allemagne_pct_client": 5.0,
        "reintegre_client": 20_000.0, "reintegre_variation_france_pct_client": 0.0,
        "reintegre_variation_allemagne_pct_client": 0.0,
    }).principal.premier.liquidation
    assert liq.creance_participation == pytest.approx(212_500)


def test_societe_d_acquets_du_formulaire_prend_la_clause():
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    r = diagnostiquer_depuis_formulaire({
        "statut": "marie", "regime_matrimonial": "separation_biens_societe_acquets",
        "enfants_communs": 2, "age_client": 70, "age_conjoint": 68,
        "biens_communs": 400_000.0, "part_communaute_survivant_pct": 75.0,
    })
    assert r.principal.premier.liquidation.actif_successoral == pytest.approx(100_000)


# La reprise des apports d'une attribution intégrale : art. 1525 al. 2 du Code civil.

_AI = dict(statut="marie", regime="communaute_universelle_attribution_integrale", biens_communs=800_000,
           propres_defunt=0, propres_survivant=0)


def test_attribution_integrale_les_heritiers_reprennent_les_apports_du_defunt():
    liq = liquider(**_AI, apports_defunt=150_000, reprise_des_apports=True)
    assert (liq.actif_successoral, liq.part_du_survivant, liq.reprise_apports) == (150_000, 650_000, 150_000)
    assert "1525 al. 2" in liq.explication and "Hypothèse" not in liq.explication
    assert "rien n'entre dans la succession" not in liq.explication


def test_attribution_integrale_clause_inconnue_la_loi_dite_en_hypothese():
    liq = liquider(**_AI, apports_defunt=150_000)
    assert liq.actif_successoral == 150_000
    assert "Hypothèse : le contrat de mariage n'exclut pas cette reprise" in liq.explication


def test_attribution_integrale_clause_d_exclusion_rien_n_est_repris():
    liq = liquider(**_AI, apports_defunt=150_000, reprise_des_apports=False)
    assert (liq.actif_successoral, liq.part_du_survivant, liq.reprise_apports) == (0, 800_000, 0)
    assert "exclut la reprise des apports" in liq.explication


def test_attribution_integrale_sans_apport_declare_rien_n_est_repris_et_c_est_dit():
    liq = liquider(**_AI)
    assert liq.actif_successoral == 0 and "Sans apport déclaré du défunt" in liq.explication


def test_attribution_integrale_la_reprise_est_bornee_a_la_communaute():
    liq = liquider(**{**_AI, "biens_communs": 100_000}, apports_defunt=150_000, reprise_des_apports=True)
    assert (liq.actif_successoral, liq.part_du_survivant) == (100_000, 0)
    assert "la communauté n'en couvre pas davantage que 100 000 €" in liq.explication


def test_attribution_integrale_reprise_et_recompense_due_au_defunt():
    liq = liquider(**_AI, recompenses_dues_au_defunt=50_000, apports_defunt=100_000, reprise_des_apports=True)
    assert (liq.actif_successoral, liq.part_du_survivant) == (150_000, 650_000)


def test_la_reprise_ne_touche_que_l_attribution_integrale():
    liq = liquider(statut="marie", regime="communaute_universelle", biens_communs=800_000,
                   propres_defunt=0, propres_survivant=0, apports_defunt=150_000)
    assert liq.actif_successoral == 400_000 and liq.reprise_apports == 0


def test_formulaire_la_reprise_entre_dans_la_succession_du_premier_decede():
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    commun = {"statut": "marie", "regime_matrimonial": "communaute_universelle_attribution_integrale",
              "biens_communs": 800_000.0, "enfants_communs": 2, "age_client": 70, "age_conjoint": 68}
    sans = diagnostiquer_depuis_formulaire(commun).principal.premier
    avec = diagnostiquer_depuis_formulaire({**commun, "apports_communaute_client": 200_000.0}).principal.premier
    exclue = diagnostiquer_depuis_formulaire(
        {**commun, "apports_communaute_client": 200_000.0, "clause_reprise_apports": "reprise_exclue"}
    ).principal.premier
    assert sans.liquidation.actif_successoral == 0 == exclue.liquidation.actif_successoral
    assert avec.liquidation.actif_successoral == 200_000 and avec.liquidation.reprise_apports == 200_000
    def aux_enfants(deces):
        return sum(l.recu for l in deces.lignes if l.qualite.startswith("enfant"))
    assert aux_enfants(sans) == 0 < aux_enfants(avec)
