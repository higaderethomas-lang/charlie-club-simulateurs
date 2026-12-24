from dataclasses import replace
from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.fiscalite.diagnostic_succession import (
    Foyer,
    Membre,
    diagnostiquer,
    diagnostiquer_depuis_formulaire,
)
from calculateurs_charlie.fiscalite.ifi import calculer_ifi
from calculateurs_charlie.schemas.fiche_client import FicheClient


def _profil_3(**kw) -> Foyer:
    client = Membre(
        age=74,
        propres=7_450_000,
        av_avant_70=779_933,
        av_apres_70=300_000,
        donations_par_enfant=180_000,
        donation_en_plus=100_000,
        enfants_gratifies=1,
    )
    return Foyer(
        statut="seul", client=client, enfants_communs=3, clause_av="enfants",
        frais_funeraires=False, **kw,
    )


def _enfants(deces):
    gratifie = next(l for l in deces.lignes if l.qualite == "enfant_commun" and "rapportés" in l.droit)
    autres = next(l for l in deces.lignes if l.qualite == "enfant_commun" and "rapportés" not in l.droit)
    return gratifie, autres


def test_profil_3_droits_de_succession_au_chiffre_de_reference():
    d = diagnostiquer(_profil_3()).principal.premier
    gratifie, autres = _enfants(d)
    assert (gratifie.nombre, autres.nombre) == (1, 2)
    assert gratifie.recu == 2_416_667 and autres.recu == 2_516_667
    assert gratifie.droits_succession == 937_125
    assert autres.droits_succession == 957_125
    assert gratifie.droits_succession + 2 * autres.droits_succession == 2_851_375


def test_profil_3_l_ecart_entre_enfants_est_le_droit_paye_en_2020():
    gratifie, autres = _enfants(diagnostiquer(_profil_3()).principal.premier)
    assert autres.droits_succession - gratifie.droits_succession == 20_000


def test_profil_3_ecart_restant_le_990_i_et_les_frais_funeraires():
    avec_frais = diagnostiquer(replace(_profil_3(), frais_funeraires=True))
    gratifie, autres = _enfants(avec_frais.principal.premier)
    assert autres.droits_succession == 957_125 - 225
    assert gratifie.droits_succession == 937_125 - 225
    assert autres.prelevement_990i == 21_496


def test_profil_3_depuis_le_formulaire():
    r = diagnostiquer_depuis_formulaire({
        "statut": "seul",
        "age_client": 74,
        "biens_propres_client": 7_450_000,
        "enfants_communs": 3,
        "av_client_avant_70": 779_933,
        "av_client_apres_70": 300_000,
        "clause_beneficiaire": "enfants",
        "donations_client_par_enfant": 180_000,
        "donation_en_plus_client": 100_000,
        "enfants_gratifies_client": 1,
        "frais_funeraires": False,
    })
    gratifie, autres = _enfants(r.principal.premier)
    assert (gratifie.droits_succession, autres.droits_succession) == (937_125, 957_125)
    assert any("860-1" in h for h in r.hypotheses)


def test_sans_donation_en_plus_les_enfants_restent_egaux():
    f = replace(_profil_3(), client=Membre(
        age=74, propres=7_450_000, av_apres_70=300_000, donations_par_enfant=180_000,
    ))
    lignes = [l for l in diagnostiquer(f).principal.premier.lignes if l.qualite == "enfant_commun"]
    assert len(lignes) == 1 and lignes[0].nombre == 3
    assert lignes[0].droits_succession == 942_125


def test_le_rapport_ne_change_pas_ce_que_recoivent_les_enfants_ensemble():
    commun = dict(
        statut="marie", regime="communaute_legale", biens_communs=1_200_000, enfants_communs=3,
        donation_entre_epoux=True, option_conjoint="usufruit_total", frais_funeraires=False,
    )
    egal = Foyer(client=Membre(age=70), conjoint=Membre(age=68), **commun)
    inegal = Foyer(
        client=Membre(age=70, donation_en_plus=60_000, enfants_gratifies=1),
        conjoint=Membre(age=68), **commun,
    )
    d_egal = diagnostiquer(egal).principal.premier
    d_inegal = diagnostiquer(inegal).principal.premier

    def somme(d, champ):
        return sum(getattr(l, champ) * l.nombre for l in d.lignes if l.qualite == "enfant_commun")

    assert abs(somme(d_inegal, "valeur_a_terme") + somme(d_inegal, "total_droits")
               - somme(d_egal, "valeur_a_terme") - somme(d_egal, "total_droits")) <= 2
    gratifie, autres = _enfants(d_inegal)
    # L'égalité se fait sur la valeur au jour du partage (art. 829, 860-1 et 757 du Code civil).
    assert round(autres.recu - gratifie.recu) == 60_000
    assert round(autres.valeur_a_terme - gratifie.valeur_a_terme) == 100_000


# BOI-PAT-IFI-20-40-10 § 80 et 210 : l'IFI dû au 1er janvier est une dette déductible (art. 974 I
# 4° du CGI).


def test_profil_1_ifi_au_chiffre_de_reference():
    r = calculer_ifi(
        annee=2026, residence_principale=1_400_000, autres_biens=670_000,
        parts_societes=600_000, parts_societes_coefficient_pct=100, dettes=550_609,
    )
    assert r.actif_imposable == 2_250_000
    assert r.ifi_theorique_deduit == 5_296
    assert r.patrimoine_net_taxable == 1_694_095
    assert r.impot_du == 5_259


def test_profil_3_ifi_au_chiffre_de_reference():
    r = calculer_ifi(annee=2026, residence_principale=1_500_000, autres_biens=2_400_000, dettes=6_000)
    assert r.actif_imposable == 3_450_000
    assert r.ifi_theorique_deduit == 20_130
    assert r.patrimoine_net_taxable == 3_423_870
    assert r.impot_du == 19_929


def test_profil_1_le_prerempli_ifi_retrouve_l_actif_de_reference_et_ecarte_un_achat_de_l_annee():
    fiche = FicheClient.model_validate({"patrimoine_immobilier": [
        {"nature": "residence_principale", "valeur_estimee": 1_400_000.0, "date_acquisition": "2012-06-01"},
        {"nature": "locatif", "valeur_estimee": 450_000.0, "date_acquisition": "2015-03-01"},
        {"nature": "locatif", "valeur_estimee": 220_000.0, "date_acquisition": "2019-09-01"},
        {"nature": "parts_sci", "valeur_estimee": 600_000.0},
        {"nature": "locatif", "valeur_estimee": 300_000.0, "date_acquisition": "2026-03-15"},
    ]})
    p = preremplir(fiche, jour=date(2026, 10, 16))["ifi"]
    assert p.valeurs["residence_principale"].valeur == 1_400_000
    assert p.valeurs["autres_biens"].valeur == 670_000
    assert p.valeurs["parts_societes"].valeur == 600_000
    assert "hors de l'IFI 2026" in p.valeurs["residence_principale"].alerte
