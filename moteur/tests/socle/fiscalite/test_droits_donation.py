"""Les droits de donation, posés à la main sur les art. 777 et 779 du CGI."""

from datetime import date

import pytest

from calculateurs_charlie.fiscalite.droits_donation import calculer_donation


def test_250_000_a_un_enfant_abattement_plein():
    r = calculer_donation(montant=250_000, lien="enfant")
    assert r is not None
    assert r.abattement_applique == 100_000.0
    assert r.base_taxable == 150_000.0
    assert r.droits == 28_194.0
    assert r.net_transmis == 221_806.0


def test_300_000_a_un_enfant_contre_epreuve_externe():
    r = calculer_donation(montant=300_000, lien="enfant")
    assert r is not None
    assert r.droits == 38_194.0


def test_l_abattement_consomme_reduit_l_abattement_restant():
    r = calculer_donation(montant=100_000, lien="enfant", abattement_consomme=60_000)
    assert r is not None
    assert r.abattement_applique == 40_000.0
    assert r.base_taxable == 60_000.0


def test_le_rappel_fiscal_reprend_les_tranches_pas_seulement_l_abattement():
    r = calculer_donation(
        montant=100_000,
        lien="enfant",
        abattement_consomme=100_000,
        base_taxable_anterieure=50_000,
    )
    assert r is not None
    assert r.base_taxable == 100_000.0
    assert r.droits == 20_000.0


def test_l_abattement_handicap_se_cumule_en_donation():
    r = calculer_donation(montant=250_000, lien="enfant", handicap=True)
    assert r is not None
    assert r.abattement_applique == 250_000.0
    assert r.droits == 0.0


def test_le_don_familial_d_argent_s_ajoute_a_l_abattement():
    r = calculer_donation(
        montant=131_865, lien="enfant", don_familial_argent=True, age_donateur=70
    )
    assert r is not None
    assert r.don_familial_exonere == 31_865.0
    assert r.base_taxable == 0.0
    assert r.droits == 0.0


def test_le_don_familial_refuse_a_80_ans_avec_avertissement():
    r = calculer_donation(
        montant=131_865, lien="enfant", don_familial_argent=True, age_donateur=80
    )
    assert r is not None
    assert r.don_familial_exonere == 0.0
    assert any("80 ans" in a for a in r.avertissements)


def test_la_nue_propriete_reduit_l_assiette_par_l_age():
    """Donateur de 65 ans : nue-propriété 60 % (art. 669), assiette 120 000."""
    r = calculer_donation(
        montant=200_000, lien="enfant", nue_propriete=True, age_donateur=65
    )
    assert r is not None
    assert r.nue_propriete_pct == 60.0
    assert r.assiette == 120_000.0
    assert r.base_taxable == 20_000.0


def test_la_nue_propriete_sans_age_s_ignore_avec_avertissement():
    r = calculer_donation(montant=200_000, lien="enfant", nue_propriete=True)
    assert r is not None
    assert r.assiette == 200_000.0
    assert any("669" in a for a in r.avertissements)


def test_les_autres_liens_et_leurs_taux():
    epoux = calculer_donation(montant=100_000, lien="epoux_pacs")
    assert epoux is not None
    assert epoux.abattement_applique == 80_724.0
    frere = calculer_donation(montant=50_000, lien="frere_soeur")
    assert frere is not None
    assert frere.droits == 12_888.0
    neveu = calculer_donation(montant=17_967, lien="neveu_niece")
    assert neveu is not None
    assert neveu.droits == 5_500.0
    autre = calculer_donation(montant=10_000, lien="autre")
    assert autre is not None
    assert autre.droits == 6_000.0


def test_le_cout_marginal_des_cent_mille_suivants():
    r = calculer_donation(montant=250_000, lien="enfant")
    assert r is not None
    assert r.droits_pour_cent_mille_de_plus == 20_000.0


def test_les_refus():
    assert calculer_donation(montant=None, lien="enfant") is None
    assert calculer_donation(montant=0, lien="enfant") is None
    assert calculer_donation(montant=100_000, lien="cousin") is None
    assert calculer_donation(montant=100_000, lien="enfant", abattement_consomme=-1) is None


def test_le_parent_au_4e_degre_paie_55_pct_sans_abattement():
    """Cousin germain, grand-oncle : 55 % (art. 777, parents jusqu'au 4e degré), sans abattement
    personnel.
    """
    r = calculer_donation(montant=10_000, lien="parent_4e_degre")
    assert r is not None
    assert r.abattement_applique == 0.0
    assert r.droits == 5_500.0


def test_le_don_pour_le_logement_exonere_100_000_de_plus():
    from datetime import date

    r = calculer_donation(montant=250_000, lien="enfant", don_logement=True, date_donation=date(2026, 10, 8))
    assert r.don_logement_exonere == 100_000 and r.droits == 8_194
    hors_delai = calculer_donation(montant=250_000, lien="enfant", don_logement=True, date_donation=date(2027, 1, 2))
    assert hors_delai.don_logement_exonere == 0 and hors_delai.avertissements
    frere = calculer_donation(montant=50_000, lien="frere_soeur", don_logement=True)
    assert frere.don_logement_exonere == 0


def test_le_present_d_usage_est_hors_champ():
    r = calculer_donation(montant=5_000, lien="enfant", present_d_usage=True)
    assert r.droits == 0 and r.base_taxable == 0 and r.present_d_usage
    assert any("proportionné" in a for a in r.avertissements)


def test_la_donation_partage_a_le_meme_droit_que_la_donation_simple():
    simple = calculer_donation(montant=250_000, lien="enfant")
    partage = calculer_donation(montant=250_000, lien="enfant", nature="donation_partage")
    assert partage.droits == simple.droits and partage.nature == "donation_partage"


# --- Les dons d'argent de 2027 (loi n° 2026-1330 du 30 décembre 2026, article 9)


def _don_2027(montant, **autres):
    return calculer_donation(montant=montant, lien="enfant", don_familial_argent=True, date_donation=date(2027, 3, 1), **autres)


def test_le_don_de_90_000_euros_de_service_public():
    """F10203 : à 85 ans, 70 000 € exonérés, puis 20 000 € à 6 %. Le don n'entame pas l'abattement."""
    r = _don_2027(90_000, age_donateur=85, don_taux_unique=True)
    assert (r.don_familial_exonere, r.part_taux_unique, r.droits) == (70_000, 20_000, 1_200)


def test_un_don_exonere_de_2025_laisse_40_000_euros_en_2027():
    """F10203 : 30 000 € exonérés en 2025, il reste 40 000 € en 2027."""
    assert _don_2027(90_000, age_donateur=60, don_familial_consomme=30_000).don_familial_exonere == 40_000


def test_au_dela_de_150_000_euros_le_bareme_reprend():
    """300 000 €, dont 40 000 exonérés et 150 000 à 5 % = 7 500. Les 110 000 restants, moins 100 000
    d'abattement : 8 072 € à 5 % puis 1 928 € à 10 % = 596. Versement minimal : 1,1 % de 150 000."""
    r = _don_2027(300_000, age_donateur=60, don_familial_consomme=30_000, don_taux_unique=True, versement_association=True)
    assert r.droits == pytest.approx(7_500 + 596, abs=1)
    assert r.versement_minimal == pytest.approx(1_650)


def test_le_taux_unique_ne_vaut_ni_avant_ni_apres_2027():
    for jour in (date(2026, 12, 31), date(2028, 1, 1)):
        r = calculer_donation(montant=250_000, lien="enfant", don_taux_unique=True, date_donation=jour)
        assert not r.part_taux_unique
