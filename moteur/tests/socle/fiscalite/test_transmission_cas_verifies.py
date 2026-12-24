"""Cas recalculés à la main : CGI art. 777, 779, 788 IV, 790 G, 669, 990 I, 757 B, 746 et 748 ; art.
977 et 979 pour l'IFI, et BOI-PAT-IFI-20-40-10 § 80.
"""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.presentation import (
    presenter_demembrement,
    presenter_droit_partage,
    presenter_succession,
)
from calculateurs_charlie.boite_a_outils.presentation_succession import presenter_diagnostic_succession
from calculateurs_charlie.fiscalite.demembrement import calculer_demembrement
from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire
from calculateurs_charlie.fiscalite.droit_partage import calculer_droit_partage
from calculateurs_charlie.fiscalite.droits_donation import calculer_donation
from calculateurs_charlie.fiscalite.droits_succession import calculer_succession
from calculateurs_charlie.fiscalite.ifi import calculer_ifi


def _kpis(p) -> dict[str, str]:
    return {k.libelle: k.valeur for k in p.kpis}


def _eur(v: float) -> str:
    return f"{v:,.0f}".replace(",", " ") + "\xa0€"


def test_cent_mille_de_plus_en_nue_propriete_ne_coute_que_la_nue_propriete():
    r = calculer_donation(montant=300_000, lien="enfant", age_donateur=70, nue_propriete=True)
    assert r.assiette == 180_000 and r.droits == 14_194
    assert r.droits_pour_cent_mille_de_plus == 12_000


def test_cent_mille_de_plus_consomme_d_abord_l_abattement_restant():
    r = calculer_donation(
        montant=50_000, lien="petit_enfant", age_donateur=70, don_familial_argent=True
    )
    assert r.droits == 0
    assert r.droits_pour_cent_mille_de_plus == 15_448


def test_donation_partage_en_nue_propriete_avant_et_apres_71_ans():
    # 70 ans : usufruit 40 %, nue-propriété 60 % ; 71 ans : 30 % / 70 % (art. 669).
    assert calculer_donation(montant=300_000, lien="enfant", age_donateur=70,
                             nue_propriete=True, nature="donation_partage").droits == 14_194
    assert calculer_donation(montant=300_000, lien="enfant", age_donateur=71,
                             nue_propriete=True).droits == 20_194


def test_donation_epoux_suit_son_bareme_propre():
    assert calculer_donation(montant=200_000, lien="epoux_pacs").droits == 21_062


def test_le_handicap_remplace_les_1594_et_s_ajoute_a_l_abattement_personnel():
    # BOI-ENR-DMTG-10-50-20, § 190 : l'abattement handicap ne se cumule pas avec celui de 1 594 €
    # (art. 788, IV), qui ne vaut qu'à défaut d'un autre ; il s'ajoute à ceux de l'article 779.
    assert calculer_succession(part_taxable=100_000, lien="autre").droits_succession == 59_044
    tiers = calculer_succession(part_taxable=200_000, lien="autre", handicap=True)
    assert tiers.abattement_applique == 159_325 and tiers.droits_succession == 24_405  # 40 675 à 60 %
    petit_enfant = calculer_succession(part_taxable=300_000, lien="petit_enfant", handicap=True)
    # 140 675 taxables : 1 806,60 jusqu'à 15 932, puis 20 % de 124 743.
    assert petit_enfant.abattement_applique == 159_325 and petit_enfant.droits_succession == 26_329
    neveu = calculer_succession(part_taxable=200_000, lien="neveu_niece", handicap=True)
    assert neveu.abattement_applique == 159_325 + 7_967


def test_la_lecture_dit_la_part_de_l_abattement_757b_affectee():
    r = calculer_succession(
        part_taxable=300_000, lien="enfant", primes_apres_70=40_000,
        abattement_757b_disponible=15_250,
    )
    assert r.primes_apres_70_reintegrees == 24_750 and r.droits_succession == 43_144
    lecture = " ".join(presenter_succession(r).lecture)
    assert "(15 250\xa0€)" in lecture
    assert "324 750\xa0€ avec les primes réintégrées" in lecture


def test_assurance_vie_seule_ne_dit_pas_une_part_de_zero():
    r = calculer_succession(part_taxable=0, lien="enfant", capitaux_avant_70=1_000_000)
    assert r.prelevement_990i == 186_094
    assert not any("part de 0" in l for l in presenter_succession(r).lecture)


_COUPLE = {
    "statut": "marie", "regime_matrimonial": "communaute_legale",
    "age_client": 72, "age_conjoint": 68, "enfants_communs": 2,
    "biens_communs": 1_200_000, "av_client_avant_70": 400_000,
    "av_client_apres_70": 80_000, "clause_beneficiaire": "enfants",
    "frais_funeraires": False,
}


def test_couple_en_communaute_deux_enfants_deux_assurances_vie():
    p = presenter_diagnostic_succession(diagnostiquer_depuis_formulaire(dict(_COUPLE)))
    k = _kpis(p)
    assert k["Droits au premier décès"] == _eur(57_288)
    assert k["Droits au second décès"] == _eur(76_124)
    assert k["Transmis net aux enfants"] == _eur(1_545_268)
    assert any("s'éteint sans droits" in l for l in p.lecture)


def test_famille_recomposee_action_en_retranchement():
    """Communauté universelle avec attribution intégrale : l'avantage de 900 000 excède la
    quotité disponible ; l'enfant d'une autre union reprend sa réserve, 300 000, taxés
    38 194 en ligne directe (art. 1527 al. 2 du Code civil)."""
    r = diagnostiquer_depuis_formulaire({
        "statut": "marie", "regime_matrimonial": "communaute_universelle_attribution_integrale",
        "age_client": 65, "age_conjoint": 60, "enfants_communs": 1,
        "enfants_client_autre_union": 1, "biens_communs": 1_000_000,
        "biens_propres_client": 400_000, "frais_funeraires": False,
    })
    d1 = r.principal.premier
    assert d1.avantage_matrimonial == 900_000 and d1.retranchement == 300_000
    assert d1.droits == 38_194
    assert r.principal.second.droits == 252_678


def test_sans_enfant_le_transmis_se_dit_aux_heritiers():
    p = presenter_diagnostic_succession(diagnostiquer_depuis_formulaire({
        "statut": "seul", "age_client": 70, "biens_propres_client": 600_000,
        "parents_vivants_client": 1, "freres_soeurs_client": 2,
        "av_client_avant_70": 200_000, "frais_funeraires": True,
    }))
    k = _kpis(p)
    assert "Transmis net aux enfants" not in k
    assert k["Transmis net aux héritiers"] == _eur(191_506 + 2 * 208_054)
    assert any("les héritiers reçoivent" in l for l in p.lecture)


def test_pacs_en_pleine_propriete_aucun_usufruit_ne_s_eteint():
    p = presenter_diagnostic_succession(diagnostiquer_depuis_formulaire({
        "statut": "pacs", "age_client": 70, "age_conjoint": 66, "biens_communs": 400_000,
        "biens_propres_client": 300_000, "freres_soeurs_client": 1,
        "freres_soeurs_conjoint": 1, "legs_quotite_disponible": True,
        "frais_funeraires": False,
    }))
    assert not any("s'éteint sans droits" in l for l in p.lecture)
    assert _kpis(p)["Droits au second décès"] == _eur(304_133)
    assert _kpis(p)["Transmis net aux héritiers"] == _eur(393_078)


def test_donation_en_nue_propriete_aujourd_hui_puis_rappel_a_dix_ans():
    r = diagnostiquer_depuis_formulaire({
        "statut": "marie", "age_client": 62, "age_conjoint": 60, "enfants_communs": 2,
        "biens_communs": 1_200_000, "frais_funeraires": False,
        "donation_envisagee_par_enfant": 200_000, "donation_envisagee_nue_propriete": True,
        "delai_premier_deces_ans": 10, "delai_entre_deces_ans": 5,
    })
    s = r.avec_donation
    assert s.droits_donation == 4_388
    assert s.premier.droits == 24_000 and s.second.droits == 0
    assert s.premier.frais.total == 1_255
    assert s.transmis_descendants == 1_171_110


def test_usufruit_a_duree_fixe_s_eteint_a_son_terme():
    p = presenter_demembrement(calculer_demembrement(valeur_pleine_propriete=400_000,
                                                     duree_fixe_ans=15))
    assert _kpis(p)["Usufruit"] == _eur(184_000)
    assert any(l.startswith("Au terme fixé") for l in p.lecture)
    viager = presenter_demembrement(calculer_demembrement(valeur_pleine_propriete=400_000,
                                                          age_usufruitier=21))
    assert _kpis(viager)["Usufruit"] == _eur(320_000)


def test_droit_de_partage_sans_double_parenthese():
    p = presenter_droit_partage(calculer_droit_partage(actif_net_partage=600_000, nature="autre"))
    assert "((" not in p.lecture[0] and "))" not in p.lecture[0]
    assert _kpis(p)["Droit de partage"] == _eur(15_000)
    assert calculer_droit_partage(actif_net_partage=600_000, nature="divorce_pacs").droit == 6_600


def test_ifi_decote_a_1_35_million():
    r = calculer_ifi(patrimoine_net_taxable=1_350_000)
    assert r.impot_avant_decote == 2_850 and r.decote == 625 and r.impot_du == 2_225
    assert calculer_ifi(patrimoine_net_taxable=1_300_000).impot_du == 0


def test_ifi_avec_dette_et_ifi_theorique_deduit():
    """Résidence 1,5 MEUR abattue de 30 %, 2 MEUR d'autres biens, 500 000 de dettes ;
    l'IFI théorique (11 250) se déduit une fois (BOI-PAT-IFI-20-40-10 § 80)."""
    r = calculer_ifi(residence_principale=1_500_000, autres_biens=2_000_000, dettes=500_000)
    assert r.ifi_theorique_deduit == 11_250
    assert r.patrimoine_net_taxable == 2_538_750 and r.impot_du == 11_171


def test_ifi_plafonne_a_75_pour_cent_des_revenus():
    r = calculer_ifi(patrimoine_net_taxable=3_000_000, revenus_annee_precedente=20_000,
                     impots_annee_precedente=5_000)
    assert r.plafonnement == 5_690 and r.impot_du == 10_000


def test_ifi_dettes_au_dela_de_60_pour_cent_d_un_patrimoine_de_plus_de_5_millions():
    r = calculer_ifi(autres_biens=6_000_000, dettes=4_000_000)
    assert r.patrimoine_net_taxable == 2_191_200 and r.impot_du == 8_738
