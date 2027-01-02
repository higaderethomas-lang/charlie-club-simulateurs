import pytest

from calculateurs_charlie.horloge import aujourd_hui
from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS
from calculateurs_charlie.boite_a_outils.comprehension import comprendre_phrase


def test_la_phrase_type_donation_se_lit_et_se_lance():
    c = comprendre_phrase("Donation de 250 000 EUR à ma fille, quels droits ?")
    assert c.calculateur == "donation"
    assert c.parametres["montant"] == 250_000
    assert c.parametres["lien"] == "enfant"
    assert c.lancable is True


def test_la_nue_propriete_et_l_age_du_donateur():
    c = comprendre_phrase(
        "J'ai 67 ans, donation en nue-propriété de 300 000 € à mon fils"
    )
    assert c.calculateur == "donation"
    assert c.parametres["nue_propriete"] is True
    assert c.parametres["age_donateur"] == 67
    assert c.parametres["montant"] == 300_000


def test_le_credit_pose_taux_duree_et_assurance_chacun_chez_soi():
    c = comprendre_phrase(
        "Emprunt de 300 000 € sur 25 ans à 3,4 % avec 0,3 % d'assurance"
    )
    assert c.calculateur == "credit"
    assert c.parametres["capital"] == 300_000
    assert c.parametres["duree_ans"] == 25
    assert c.parametres["taux_annuel_pct"] == 3.4
    assert c.parametres["taux_assurance_pct"] == 0.3
    assert c.lancable is True


def test_la_capacite_d_emprunt_depuis_une_mensualite():
    c = comprendre_phrase(
        "Quelle capacité d'emprunt avec une mensualité de 1 500 € sur 20 ans à 3 % ?"
    )
    assert c.calculateur == "credit"
    assert c.parametres["mode"] == "capacite"
    assert c.parametres["mensualite"] == 1_500


def test_l_epargne_distingue_le_versement_mensuel_du_capital():
    c = comprendre_phrase("500 € par mois pendant 15 ans à 4 %, quel capital ?")
    assert c.calculateur == "epargne"
    assert c.parametres["versement_mensuel"] == 500
    assert c.parametres["capital_initial"] == 0.0
    assert c.parametres["duree_ans"] == 15
    assert c.parametres["taux_annuel_pct"] == 4.0
    assert c.lancable is True


def test_le_rachat_av_lit_les_trois_montants_dans_l_ordre_naturel():
    c = comprendre_phrase(
        "Contrat de 180 000 € dont 140 000 € versés il y a plus de huit ans, "
        "rachat de 30 000 € : quelle fiscalité ?"
    )
    assert c.calculateur == "rachat_assurance_vie"
    assert c.parametres["valeur_contrat"] == 180_000
    assert c.parametres["primes_versees"] == 140_000
    assert c.parametres["montant_rachat"] == 30_000
    assert c.parametres["duree_contrat"] == "plus_de_8_ans"


def test_l_impot_lit_le_foyer_complet():
    c = comprendre_phrase(
        "Mon client est marié avec deux enfants... 95 000 € de revenu imposable "
        "en 2024, quel impôt ?"
    )
    assert c.calculateur == "impot_revenu"
    assert c.parametres["revenu_imposable"] == 95_000
    assert c.parametres["situation"] == "couple"
    assert c.parametres["annee_revenus"] == 2024
    assert c.lancable is True


def test_le_per_separe_versement_et_revenu():
    c = comprendre_phrase(
        "Mon client célibataire gagne 80 000 €, il veut verser 10 000 € sur son PER"
    )
    assert c.calculateur == "per_deduction"
    assert c.parametres["versement"] == 10_000
    assert c.parametres["revenu_imposable"] == 80_000
    assert c.parametres["situation"] == "celibataire"


def test_la_flat_tax_lit_les_dividendes_et_le_foyer():
    c = comprendre_phrase(
        "20 000 € de dividendes, revenu du foyer 60 000 €, marié : PFU ou barème ?"
    )
    assert c.calculateur == "flat_tax_vs_bareme"
    assert c.parametres["montant"] == 20_000
    assert c.parametres["nature"] == "dividendes"
    assert c.parametres["revenu_imposable"] == 60_000


def test_la_pv_immo_deduit_la_duree_des_deux_annees():
    c = comprendre_phrase(
        "Bien acheté 200 000 € en 2012, revendu 320 000 € en 2025, "
        "résidence secondaire"
    )
    assert c.calculateur == "plus_value_immobiliere"
    assert c.parametres["prix_achat"] == 200_000
    assert c.parametres["prix_vente"] == 320_000
    assert c.parametres["duree_detention_ans"] == 13
    assert c.parametres["annee_cession"] == 2025
    assert c.lancable is True


def test_les_frais_de_notaire_et_le_neuf():
    sans_type = comprendre_phrase("Frais de notaire pour un achat à 350 000 € ?")
    assert sans_type.calculateur == "frais_notaire"
    assert sans_type.parametres["prix"] == 350_000
    assert sans_type.lancable is False
    ancien = comprendre_phrase("Frais de notaire pour un appartement ancien à 350 000 €")
    assert ancien.parametres["type_bien"] == "ancien" and ancien.lancable is True
    neuf = comprendre_phrase("Frais de notaire, appartement neuf en VEFA à 300 000 €")
    assert neuf.parametres["type_bien"] == "neuf"


def test_l_age_d_une_fille_n_est_pas_une_duree():
    c = comprendre_phrase("Donation de 100 000 € à ma fille qui a 25 ans")
    assert c.calculateur == "donation"
    assert c.parametres["montant"] == 100_000
    assert "age_donateur" not in c.parametres


def test_un_nombre_nu_sans_marque_monetaire_n_est_pas_un_montant():
    c = comprendre_phrase("Donation de 250000 a mon fils")
    assert c.calculateur == "donation"
    assert "montant" not in c.parametres
    assert c.lancable is False


def test_les_suffixes_k_et_m():
    c = comprendre_phrase("Donation de 250 k€ à mon fils")
    assert c.parametres["montant"] == 250_000
    c2 = comprendre_phrase("Frais de notaire sur un bien à 1 M€")
    assert c2.parametres["prix"] == 1_000_000


def test_la_succession_ventile_l_assurance_vie_par_la_date_des_primes():
    c = comprendre_phrase(
        "Mon client laisse 400 000 € à son fils, plus 200 000 € d'assurance-vie "
        "alimentée avant 70 ans : quels droits ?"
    )
    assert c.calculateur == "succession"
    assert c.parametres["part_taxable"] == 400_000
    assert c.parametres["capitaux_avant_70"] == 200_000
    assert c.parametres["lien"] == "enfant"
    assert c.lancable is True


def test_une_assurance_vie_sans_repere_de_date_reste_dehors():
    c = comprendre_phrase(
        "Succession : 100 000 € à ma fille et 200 000 € d'assurance-vie"
    )
    assert c.calculateur == "succession"
    assert c.parametres["part_taxable"] == 100_000
    assert "capitaux_avant_70" not in c.parametres
    assert "primes_apres_70" not in c.parametres


def test_l_ifi_et_le_droit_de_partage_se_lisent():
    ifi = comprendre_phrase("Patrimoine immobilier net taxable de 2 400 000 EUR : quel IFI ?")
    assert ifi.calculateur == "ifi"
    assert ifi.parametres["patrimoine_net_taxable"] == 2_400_000
    assert ifi.lancable is True
    partage = comprendre_phrase("Divorce, actif net partagé de 600 000 € : quel droit de partage ?")
    assert partage.calculateur == "droit_partage"
    assert partage.parametres == {"actif_net_partage": 600_000, "nature": "divorce_pacs"}
    assert partage.lancable is True


def test_le_foncier_lit_loyers_charges_et_tmi():
    c = comprendre_phrase(
        "12 000 € de loyers, 5 000 € de charges, TMI 30 : micro-foncier ou réel ?"
    )
    assert c.calculateur == "revenus_fonciers"
    assert c.parametres["loyers_annuels"] == 12_000
    assert c.parametres["charges_reelles"] == 5_000
    assert c.parametres["tmi_pct"] == "30"
    assert c.lancable is True


def test_le_demembrement_lit_l_age_de_l_usufruitier():
    c = comprendre_phrase(
        "Usufruit d'un bien de 400 000 EUR, usufruitier de 68 ans : quelle valeur ?"
    )
    assert c.calculateur == "demembrement"
    assert c.parametres["valeur_pleine_propriete"] == 400_000
    assert c.parametres["age_usufruitier"] == 68
    assert c.lancable is True


def test_le_millesime_par_defaut_est_le_dernier_charge():
    c = comprendre_phrase("Quel impôt pour 60 000 € de revenu imposable, célibataire ?")
    assert c.calculateur == "impot_revenu"
    assert c.parametres["annee_revenus"] == 2026
    pv = comprendre_phrase("Bien acheté 200 000 €, revendu 320 000 € après 13 ans de détention")
    assert pv.parametres.get("annee_cession") == aujourd_hui().year


def test_sans_vainqueur_net_personne_ne_gagne():
    assert comprendre_phrase("Bonjour, pouvez-vous m'aider ?").calculateur is None
    assert comprendre_phrase("").calculateur is None
    ambigu = comprendre_phrase("rachat ou donation ?")
    assert ambigu.calculateur is None


def test_tout_champ_rendu_appartient_au_catalogue():
    exemples = [c.exemple for c in CALCULATEURS] + [
        "Emprunt de 300 000 € sur 25 ans à 3,4 % avec 0,3 % d'assurance",
        "Donation de 250 000 EUR à ma fille, quels droits ?",
    ]
    par_cle = {c.cle: {ch.cle for ch in c.champs} for c in CALCULATEURS}
    for phrase in exemples:
        comp = comprendre_phrase(phrase)
        if comp.calculateur is None:
            continue
        champs = par_cle[comp.calculateur]
        for nom in comp.parametres:
            assert nom in champs, (phrase, nom)


def test_les_exemples_du_catalogue_trouvent_leur_calculateur():
    for c in CALCULATEURS:
        comp = comprendre_phrase(c.exemple)
        assert comp.calculateur == c.cle, (c.cle, comp.calculateur)


def test_le_departement_d_outre_mer_nomme_pose_le_domicile():
    c = comprendre_phrase(
        "Mon client vit en Martinique, marié deux enfants, 95 000 EUR de revenu "
        "imposable en 2024 : quel impôt ?"
    )
    assert c.calculateur == "impot_revenu"
    assert c.parametres["domicile"] == "guadeloupe_martinique_reunion"
    c = comprendre_phrase(
        "Célibataire en Guyane, 40 000 EUR de revenu imposable en 2024, quelle TMI ?"
    )
    assert c.parametres["domicile"] == "guyane_mayotte"


def test_une_reunion_de_travail_n_est_pas_un_domicile():
    c = comprendre_phrase(
        "Vu en réunion : couple, 80 000 EUR de revenu imposable en 2024, quel impôt ?"
    )
    assert c.calculateur == "impot_revenu"
    assert "domicile" not in c.parametres
    c = comprendre_phrase(
        "Mon client habite à La Réunion, célibataire, 40 000 EUR de revenu imposable "
        "en 2024 : quel impôt ?"
    )
    assert c.parametres["domicile"] == "guadeloupe_martinique_reunion"


def test_le_budget_lit_les_postes_nommes_et_part_avec_un_revenu_et_une_depense():
    c = comprendre_phrase(
        "Budget de mon client : 5 200 EUR de salaires, 1 350 EUR de crédit immobilier, "
        "800 EUR d'alimentation, 4 personnes : quel reste à vivre ?"
    )
    assert c.calculateur == "budget"
    assert c.parametres == {
        "salaires": 5200.0,
        "credit_residence_principale": 1350.0,
        "alimentation": 800.0,
        "personnes_foyer": 4,
    }
    assert c.lancable is True
    seul = comprendre_phrase("Budget : 5 200 EUR de salaires, quel reste à vivre ?")
    assert seul.lancable is False
    assert seul.manquants == ("alimentation",)


def test_un_loyer_encaisse_n_est_pas_un_loyer_paye():
    c = comprendre_phrase("Budget : 3 000 EUR de salaires, 700 EUR de loyer encaissé")
    assert c.parametres["revenus_fonciers"] == 700.0
    assert "loyer" not in c.parametres
    c = comprendre_phrase("Budget : 3 000 EUR de salaires, 900 EUR de loyer")
    assert c.parametres["loyer"] == 900.0


def test_un_revenu_annuel_se_ramene_au_mois():
    c = comprendre_phrase(
        "Mon client gagne 60 000 euros par an, jusqu'à quel prix peut-il acheter à 3,5 % "
        "sur 20 ans avec 50 000 euros d'apport ?"
    )
    assert c.calculateur == "capacite_acquisition"
    assert c.parametres["revenus_mensuels"] == 5_000
    assert c.parametres["apport"] == 50_000
    assert c.lancable is True


def test_un_revenu_mensuel_reste_mensuel():
    c = comprendre_phrase(
        "Mon client gagne 5 000 euros par mois, jusqu'à quel prix peut-il acheter à 3,5 % sur 20 ans ?"
    )
    assert c.parametres["revenus_mensuels"] == 5_000
    assert c.lancable is True


def test_un_gros_revenu_sans_periodicite_ne_part_pas_seul():
    c = comprendre_phrase(
        "Mon client gagne 72 000 euros, jusqu'à quel prix peut-il acheter à 3,5 % sur 20 ans ?"
    )
    assert c.calculateur == "capacite_acquisition"
    assert c.lancable is False
    assert "_a_confirmer" not in c.parametres


def test_la_tranche_marginale_n_est_pas_le_taux_du_pret():
    c = comprendre_phrase(
        "Investissement locatif : un bien à 200 000 € financé sur 20 ans, 800 € de loyer, TMI 30 %"
    )
    assert c.calculateur == "investissement_locatif"
    assert "taux_annuel_pct" not in c.parametres
    assert c.parametres["tmi_pct"] == "30"
    assert c.lancable is False


def test_les_enfants_ecrits_en_lettres_comptent():
    c = comprendre_phrase(
        "Mon client est marié avec deux enfants, 95 000 EUR de revenu imposable en 2024 : "
        "quel impôt et quelle TMI ?"
    )
    assert c.calculateur == "impot_revenu"
    assert c.parametres["enfants"] == 2


def test_des_enfants_sans_nombre_lu_ne_lancent_pas_le_calcul():
    c = comprendre_phrase(
        "Mon client est marié avec plusieurs enfants, 95 000 EUR de revenu imposable en 2024 : "
        "quel impôt ?"
    )
    assert c.calculateur == "impot_revenu"
    assert "enfants" not in c.parametres
    assert c.lancable is False


def test_chaque_phrase_d_exemple_du_catalogue_lit_ses_enfants():
    import re

    for info in CALCULATEURS:
        if not re.search(r"\benfants?\b", info.exemple.lower()):
            continue
        if not any(ch.cle == "enfants" for ch in info.champs):
            continue
        c = comprendre_phrase(info.exemple)
        if c.calculateur == info.cle and "sans enfant" not in info.exemple.lower():
            assert "enfants" in c.parametres, info.exemple


def test_une_liste_met_l_etiquette_avant_le_montant():
    c = comprendre_phrase("SCI : loyers 60 000 €, charges 10 000 €, intérêts 15 000 €, TMI 41 %")
    assert c.calculateur == "societe_civile"
    assert c.parametres["loyers_annuels"] == 60_000
    assert c.parametres["charges"] == 10_000
    assert c.parametres["interets"] == 15_000


def test_le_complement_apres_le_montant_se_lit_toujours():
    c = comprendre_phrase("SCI : 60 000 € de loyers, 10 000 € de charges, 15 000 € d'intérêts, TMI 41 %")
    assert c.parametres["loyers_annuels"] == 60_000
    assert c.parametres["charges"] == 10_000
    assert c.parametres["interets"] == 15_000


def test_le_dirigeant_se_lit_dans_les_deux_ordres():
    c = comprendre_phrase(
        "Gérant majoritaire marié, bénéfice 120 000 €, salaire 50 000 €, capital de 10 000 €"
    )
    assert c.calculateur == "remuneration_dirigeant"
    assert c.parametres["resultat_avant_remuneration"] == 120_000
    assert c.parametres["cout_remuneration"] == 50_000
    assert c.parametres["base_dividendes"] == 10_000


def test_ce_qui_manque_pour_lancer_se_nomme():
    c = comprendre_phrase(
        "Investissement locatif : un bien à 200 000 € financé sur 20 ans, 800 € de loyer, TMI 30 %"
    )
    assert c.lancable is False
    assert c.manquants == ("taux_annuel_pct",)
    lance = comprendre_phrase(
        "Mon client gagne 5 000 euros par mois, jusqu'à quel prix peut-il acheter à 3,5 % sur 20 ans ?"
    )
    assert lance.lancable is True and lance.manquants == ()


_EVENTAIL = [
    ("Budget de mon client : 5 200 € de salaires, 1 350 € de crédit immobilier, "
     "800 € d'alimentation : quel reste à vivre ?", "budget"),
    ("Quel reste à vivre pour un couple avec 4 800 € de revenus et un loyer de 1 200 € ?", "budget"),
    ("Son épargne de précaution suffit-elle avec 3 000 € de dépenses mensuelles ?", "budget"),
    ("Combien d'impôt pour un couple marié avec deux enfants et 95 000 € de revenu imposable ?",
     "impot_revenu"),
    ("Quelle est la TMI d'un célibataire à 62 000 € de revenus ?", "impot_revenu"),
    ("Mon client gagne 80 000 € par an, marié, 2 enfants, combien il paie d'impôts ?",
     "impot_revenu"),
    ("Calcul IR pour 120 000 € de revenus nets imposables, pacsé", "impot_revenu"),
    ("Quels droits de succession pour 600 000 € transmis à deux enfants ?", "succession"),
    ("Mon client décède, il laisse 800 000 € à ses 3 enfants, combien de droits ?", "succession"),
    ("Combien de droits pour une transmission de 400 000 € à ses enfants au décès ?", "succession"),
    ("Donation de 100 000 € à mon petit-fils", "donation"),
    ("Il veut donner 200 000 € à chacun de ses enfants", "donation"),
    ("Rachat partiel de 30 000 € sur une assurance-vie de 12 ans, 150 000 € de valeur, "
     "100 000 € de primes", "rachat_assurance_vie"),
    ("Combien d'impôt sur un retrait de 50 000 € de son assurance vie ouverte il y a 10 ans ?",
     "rachat_assurance_vie"),
    ("Versement de 10 000 € sur un PER, TMI 41 %, quelle économie d'impôt ?", "per_deduction"),
    ("Combien je peux déduire en versant 8 000 € sur un plan d'épargne retraite avec "
     "70 000 € de revenus ?", "per_deduction"),
    ("Mon client est-il redevable de l'impôt sur la fortune immobilière avec 1,8 M€ "
     "d'immobilier ?", "ifi"),
    ("Il vend un appartement locatif acheté 180 000 € il y a 12 ans, prix de vente "
     "260 000 €, quelle plus-value ?", "plus_value_immobiliere"),
    ("Quelle capacité d'emprunt pour un couple avec 6 000 € de revenus mensuels sur 25 ans "
     "à 3,5 % ?", "capacite_acquisition"),
    ("Combien peut-il emprunter avec 4 500 € nets par mois ?", "capacite_acquisition"),
    ("Prêt de 250 000 € sur 20 ans à 3,2 %, quelle mensualité ?", "credit"),
    ("Frais de notaire pour un achat à 420 000 € dans l'ancien", "frais_notaire"),
    ("PFU ou option pour le barème sur 15 000 € d'intérêts ?", "flat_tax_vs_bareme"),
    ("Plus-value sur la vente de ses actions de sa société, 2 M€", "cession_titres"),
    ("Valeur de l'usufruit d'un bien de 500 000 € pour un usufruitier de 72 ans", "demembrement"),
    ("Droit de partage sur 600 000 € dans un divorce", "droit_partage"),
    ("Si mon client place 50 000 € à 4 % pendant 10 ans, combien aura-t-il ?", "epargne"),
    ("Avec 300 000 € de capital, jusqu'à quel âge peut-il retirer 2 000 € par mois ?",
     "rente_retraite"),
    ("Location meublée : 14 000 € de recettes, LMNP micro-BIC ou réel ?", "lmnp"),
    ("Investissement locatif : appartement à 220 000 €, loyer 900 € par mois, rendement ?",
     "investissement_locatif"),
    ("SCI à l'IR ou à l'IS pour 30 000 € de loyers ?", "societe_civile"),
    ("Salaire ou dividendes pour un gérant majoritaire de SARL ?", "remuneration_dirigeant"),
    ("Remboursement anticipé de 50 000 € sur son crédit immobilier", "tableau_amortissement"),
    ("Que devient son patrimoine dans 20 ans ?", "projection_patrimoine"),
]


@pytest.mark.parametrize("phrase,attendu", _EVENTAIL)
def test_l_eventail_des_demandes_trouve_son_calculateur(phrase, attendu):
    assert comprendre_phrase(phrase).calculateur == attendu


def test_le_mot_le_plus_proche_nomme_le_montant_des_deux_cotes():
    c = comprendre_phrase(
        "Quel reste à vivre pour un couple avec 4 800 € de revenus et un loyer de 1 200 € ?"
    )
    assert c.parametres["salaires"] == 4_800
    assert c.parametres["loyer"] == 1_200


def test_une_virgule_separe_le_prix_du_loyer():
    c = comprendre_phrase(
        "Investissement locatif : appartement à 220 000 €, loyer 900 € par mois, rendement ?"
    )
    assert c.parametres["prix"] == 220_000
    assert c.parametres["loyer_mensuel"] == 900


def test_le_rachat_lit_ses_montants_a_leurs_mots_et_l_anciennete_en_annees():
    c = comprendre_phrase(
        "Rachat partiel de 30 000 € sur une assurance-vie de 12 ans, 150 000 € de valeur, "
        "100 000 € de primes"
    )
    assert c.parametres["montant_rachat"] == 30_000
    assert c.parametres["valeur_contrat"] == 150_000
    assert c.parametres["primes_versees"] == 100_000
    assert c.parametres["duree_contrat"] == "plus_de_8_ans"
    assert c.lancable is True
    jeune = comprendre_phrase("Rachat de 10 000 € sur un contrat ouvert il y a 3 ans")
    assert jeune.parametres["duree_contrat"] == "moins_de_4_ans"


def test_la_capacite_d_emprunt_d_un_revenu_va_a_la_capacite_d_acquisition():
    c = comprendre_phrase(
        "Quelle capacité d'emprunt pour un couple avec 6 000 € de revenus mensuels "
        "sur 25 ans à 3,5 % ?"
    )
    assert c.calculateur == "capacite_acquisition"
    assert c.parametres["revenus_mensuels"] == 6_000
    assert c.lancable is True


def test_le_per_lit_le_revenu_nomme_apres_son_montant():
    c = comprendre_phrase(
        "Combien je peux déduire en versant 8 000 € sur un plan d'épargne retraite avec "
        "70 000 € de revenus ?"
    )
    assert c.parametres["versement"] == 8_000
    assert c.parametres["revenu_imposable"] == 70_000


def test_l_annee_d_achat_n_est_pas_l_annee_de_cession():
    c = comprendre_phrase(
        "Plus-value sur la vente d'une résidence secondaire achetée 200 000 € en 2010, "
        "revendue 350 000 €"
    )
    assert c.parametres["annee_cession"] != 2010
    assert "duree_detention_ans" not in c.parametres


def test_la_part_de_chacun_se_deduit_et_se_dit():
    c = comprendre_phrase("Quels droits de succession pour 600 000 € transmis à deux enfants ?")
    assert c.parametres["part_taxable"] == 300_000
    assert c.remarque == "600 000 € en parts égales : 300 000 € par héritier."
    assert c.parametres["heritiers_meme_part"] == 2
    assert c.lancable is True
    don = comprendre_phrase("Donation de 400 000 € à mes deux enfants")
    assert don.parametres["montant"] == 200_000
    assert don.parametres["donataires_meme_part"] == 2
    assert don.remarque == "400 000 € en parts égales : 200 000 € par donataire."
    chacun = comprendre_phrase("Il veut donner 200 000 € à chacun de ses enfants")
    assert chacun.parametres["montant"] == 200_000
    assert chacun.remarque is None


def test_des_heritiers_sans_leur_nombre_ne_taxent_pas_le_total():
    c = comprendre_phrase(
        "Combien de droits pour une transmission de 400 000 € à ses enfants au décès ?"
    )
    assert "part_taxable" not in c.parametres
    assert c.lancable is False
    assert "plusieurs héritiers" in c.remarque


def test_une_phrase_ambigue_propose_ses_candidats_deja_lus():
    c = comprendre_phrase("Transmettre 200 000 € à mon fils, combien de droits ?")
    assert c.calculateur is None
    proposes = {x.calculateur: x for x in c.candidats}
    assert set(proposes) == {"donation", "succession"}
    assert proposes["donation"].parametres["montant"] == 200_000
    assert proposes["succession"].parametres["part_taxable"] == 200_000


def test_un_seul_mot_faible_propose_un_candidat_sans_l_ouvrir():
    c = comprendre_phrase("son assurance vie")
    assert c.calculateur is None
    assert [x.calculateur for x in c.candidats] == ["rachat_assurance_vie"]


def test_une_phrase_sans_aucun_mot_connu_n_a_ni_calculateur_ni_candidat():
    c = comprendre_phrase("quels droits ?")
    assert c.calculateur is None
    assert c.candidats == ()


def test_la_rente_viagere_se_lit_sans_modele_et_garde_sa_place_face_au_retrait_programme():
    c = comprendre_phrase(
        "Sortie en rente viagère de 900 € par mois dès 72 ans, célibataire en Martinique, "
        "25 000 € de revenu imposable"
    )
    assert c.calculateur == "rente_viagere"
    assert c.parametres["rente_annuelle"] == 10_800
    assert c.parametres["age_entree_jouissance"] == 72
    assert c.parametres["revenu_imposable"] == 25_000
    assert c.parametres["domicile"] == "guadeloupe_martinique_reunion"
    assert c.lancable is True
    c = comprendre_phrase(
        "Rente viagère : capital de 300 000 € au taux de conversion de 4,2 % à partir de 65 ans"
    )
    assert c.parametres["capital"] == 300_000
    assert c.parametres["taux_conversion_pct"] == 4.2
    assert "rente_annuelle" not in c.manquants
    assert comprendre_phrase(
        "Mon client part à 65 ans avec 500 000 € placés à 3 % : quelle rente jusqu'à 88 ans ?"
    ).calculateur == "rente_retraite"


def test_la_rente_viagere_se_lance_sur_la_rente_ou_sur_le_capital_et_le_taux():
    from calculateurs_charlie.boite_a_outils.comprehension import conditions_de_lancement

    groupes = conditions_de_lancement("rente_viagere")

    def remplies(champs: set[str]) -> bool:
        return all(any(c in champs for c in g) for g in groupes)

    foyer = {"age_entree_jouissance", "revenu_imposable", "situation"}
    assert remplies(foyer | {"rente_annuelle"})
    assert remplies(foyer | {"capital", "taux_conversion_pct"})
    assert not remplies(foyer | {"capital"})
    assert not remplies(foyer | {"taux_conversion_pct"})
    assert not remplies(foyer)
    c = comprendre_phrase("Rente viagère : capital de 300 000 € à partir de 65 ans")
    assert c.manquants.count("rente_annuelle") == 1 and c.lancable is False


@pytest.mark.parametrize(
    ("phrase", "duree", "base"),
    [
        ("Maison achetée 200 000 € en mars 2011, vendue le mois prochain 380 000 €", 15,
         "de mars 2011 à novembre 2026"),
        ("Plus-value d'un studio acheté 90 000 € en juin 2020, il le vend dans 3 mois à 120 000 €", 6,
         "de juin 2020 à janvier 2027"),
        ("Appartement acheté 150 000 € en octobre 2011, revendu aujourd'hui 260 000 €", 14,
         "d'octobre 2011 à octobre 2026"),
        ("Plus-value d'un terrain acheté 50 000 € en 2015, vendu cette année 90 000 €", 10, "de 2015 à 2026"),
    ],
)
def test_la_pv_immo_compte_la_detention_jusqu_a_une_vente_datee_d_aujourd_hui(phrase, duree, base):
    from datetime import date

    from calculateurs_charlie.horloge import horloge_temporaire

    with horloge_temporaire(lambda: date(2026, 10, 7)):
        c = comprendre_phrase(phrase)
    assert c.calculateur == "plus_value_immobiliere"
    assert c.parametres["duree_detention_ans"] == duree
    assert base in (c.remarque or "")


def test_une_vente_dans_n_ans_n_est_pas_une_duree_de_detention():
    from datetime import date

    from calculateurs_charlie.horloge import horloge_temporaire

    with horloge_temporaire(lambda: date(2026, 10, 7)):
        c = comprendre_phrase("Maison achetée 300 000 € en mai 2019, revendue dans 2 ans 400 000 €")
    assert c.parametres["duree_detention_ans"] == 9


def test_le_diagnostic_retraite_lit_la_naissance_le_releve_et_le_depart():
    c = comprendre_phrase(
        "Ma cliente née le 12/03/1965, artisan, 3 enfants, 160 trimestres : quelle pension "
        "à 63 ans et 6 mois ?"
    )
    assert c.calculateur == "diagnostic_retraite"
    assert c.parametres == {
        "annee_naissance": 1965, "mois_naissance": 3, "statut": "independant",
        "trimestres_acquis": 160, "enfants_eleves": 3, "age_depart_envisage": 63,
        "mois_depart_envisage": 6,
    }
    assert c.lancable
    c = comprendre_phrase("Né en mai 1968, salarié, 9 000 points Agirc-Arrco : taux plein ?")
    assert c.calculateur == "diagnostic_retraite"
    assert (c.parametres["annee_naissance"], c.parametres["mois_naissance"]) == (1968, 5)
    assert c.parametres["points_agirc_arrco"] == 9_000
    assert comprendre_phrase(
        "Mon client part à 65 ans avec 500 000 € placés à 3 % : quelle rente jusqu'à 88 ans ?"
    ).calculateur == "rente_retraite"


def test_le_diagnostic_de_prevoyance_lit_le_statut_le_couple_et_le_credit():
    c = comprendre_phrase(
        "Diagnostic prévoyance de mon client artisan, 48 000 € de revenu, marié, deux enfants, "
        "180 000 € de crédit immobilier : que touche sa famille s'il décède ?"
    )
    assert c.calculateur == "diagnostic_prevoyance"
    assert c.parametres == {
        "statut": "independant", "situation_couple": "marie", "revenu_net_annuel": 48_000,
        "capital_restant_du": 180_000, "enfants_a_charge": 2,
    }
    assert c.lancable
    c = comprendre_phrase("Ma cliente médecin, pacsée : que touche-t-elle en arrêt de travail ?")
    assert (c.calculateur, c.parametres["caisse_liberale"]) == ("diagnostic_prevoyance", "carmf")
    assert comprendre_phrase("Droits de succession pour deux enfants sur 400 000 €").calculateur == "succession"


@pytest.mark.parametrize(("phrase", "calculateur", "parametres"), [
    ("Combien puis-je emprunter avec 1 500 € par mois sur 25 ans à 3,5 % ?", "credit",
     {"mode": "capacite", "mensualite": 1_500, "duree_ans": 25, "taux_annuel_pct": 3.5}),
    ("Usufruit d'un bien de 400 000 € à 72 ans", "demembrement",
     {"valeur_pleine_propriete": 400_000, "age_usufruitier": 72}),
    ("Impôt d'un couple marié avec 2 enfants et 80 000 € de revenus", "impot_revenu",
     {"revenu_imposable": 80_000, "situation": "couple", "enfants": 2, "annee_revenus": 2026}),
])
def test_des_phrases_courantes_se_lancent(phrase, calculateur, parametres):
    c = comprendre_phrase(phrase)
    assert (c.calculateur, c.parametres, c.lancable) == (calculateur, parametres, True)
