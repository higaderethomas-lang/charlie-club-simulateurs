"""Les pistes, la frise et la préparation : des clients simples, des chiffres refaits à la main."""

from datetime import date

import pytest

from club_api import exemples
from club_api.fiche_v1 import FicheV1
from club_api.foyer import age, anniversaire
from club_api.frise import FriseImpossible, Hypotheses, frise
from club_api.pistes import pistes
from club_api.preparation import preparer
from test_routes import INCONNU, api  # noqa: F401

JOUR = date(2026, 12, 24)


def fiche(**champs) -> FicheV1:
    return FicheV1(id="0" * 32, nom="GRAHAM", prenom="Benjamin",
                   champs={c: {"valeur": v, "statut": "saisie"} for c, v in champs.items()})


def par_cle(f: FicheV1) -> dict:
    return {p.cle: p for p in pistes(f, jour=JOUR)}


def exemple(cle: str) -> FicheV1:
    # Sans le détail du patrimoine : ces cas ont été vérifiés à la main sur les totaux seuls.
    return exemples.lister()[cle].model_copy(update={"elements": [], "objectifs": []})


# --- Pistes


def test_une_fiche_vide_n_a_aucune_piste():
    assert pistes(fiche(), jour=JOUR) == []


def test_une_valeur_non_validee_n_ouvre_aucune_piste():
    f = fiche(patrimoine_immobilier=2_000_000)
    f.champs["patrimoine_immobilier"].statut = "proposee"
    assert pistes(f, jour=JOUR) == []


def test_les_droits_de_succession_d_un_couple():
    """(780 000 + 640 000 - 45 000) / 2 parents / 3 enfants = 229 166,67 € par enfant et par parent.
    Taxable : 129 166,67. Droits : 403,60 + 403,70 + 573,45 + 20 % de 113 234,67 = 24 028 €. Six fois."""
    p = par_cle(exemple("charlie-munger"))["succession"]
    assert p.ajouts == {"part_taxable": 229166.67, "lien": "enfant", "heritiers_meme_part": 3}
    assert p.enjeu == pytest.approx(6 * 24_028, abs=6)


def test_donner_l_abattement_efface_sa_tranche():
    """Benjamin : 100 000 € de moins à 20 % et au-delà. 690 000 € moins 100 000 € restent taxés :
    la tranche à 30 % commence à 552 324 €, donc 37 676 € à 30 % et 62 324 € à 20 % = 23 768 €."""
    assert par_cle(exemple("benjamin-graham"))["donation"].enjeu == pytest.approx(23_768, abs=1)


def test_le_per_verse_tout_le_plafond():
    """10 % de 78 000 € moins 10 % de frais = 7 020 €, arrondis à 7 000 €, à 30 %."""
    p = par_cle(exemple("warren-buffett"))["per"]
    assert (p.ajouts, p.enjeu, p.lancable) == ({"versement": 7000}, 2100, True)


def test_les_loyers_paient_l_impot_et_les_prelevements():
    """7 200 € à 30 % et 17,2 %."""
    assert par_cle(exemple("warren-buffett"))["foncier"].enjeu == pytest.approx(3398.4, abs=1)


def test_les_mieux_notees_viennent_d_abord_et_les_dates_sont_bonnes():
    vues = pistes(exemple("charlie-munger"), jour=JOUR)
    assert [p.note.total for p in vues] == sorted((p.note.total for p in vues), reverse=True)
    dates = {p.cle: p.echeance for p in vues}
    assert vues[0].cle == "avant_70_conjoint" and dates["avant_70_conjoint"] == date(2027, 2, 9)
    assert dates["usufruit_71_conjoint"] == date(2028, 2, 9)


def test_l_option_pour_le_bareme_ne_se_montre_que_si_elle_gagne():
    """Sans impôt sur le revenu à 8 000 €, 5 000 € d'intérêts ne paient que 17,2 % au lieu de 30 % : 640 €."""
    commun = {"situation_familiale": "Célibataire", "annee_revenus": 2025, "nombre_parts": 1,
              "revenu_capitaux_mobiliers": 5000}
    assert par_cle(fiche(revenu_imposable=8_000, **commun))["option_bareme"].enjeu == 640
    assert "option_bareme" not in par_cle(fiche(revenu_imposable=60_000, **commun))


def test_la_reserve_et_le_surplus():
    commun = {"situation_familiale": "Célibataire", "revenu_salaires": 36_000, "patrimoine_financier": 50_000}
    assert par_cle(fiche(patrimoine_liquidites=30_000, **commun))["surplus"].chiffre.startswith("12")
    assert "reserve" in par_cle(fiche(patrimoine_liquidites=5_000, **commun))
    moyen = par_cle(fiche(patrimoine_liquidites=15_000, **commun))
    assert not {"surplus", "reserve"} & set(moyen)


def test_l_ifi_commence_au_dessus_du_seuil():
    assert "ifi" not in par_cle(fiche(patrimoine_immobilier=1_300_000))
    assert "ifi" in par_cle(fiche(patrimoine_immobilier=1_300_001))


def test_le_partenaire_en_union_libre():
    """100 000 € moins 1 594 € d'abattement, à 60 %."""
    p = par_cle(fiche(situation_familiale="Union libre"))["partenaire"]
    assert p.chiffre.replace("\u202f", "").startswith("59044")


@pytest.mark.parametrize("cle", ["benjamin-graham", "charlie-munger", "warren-buffett"])
def test_chaque_piste_s_ouvre_et_s_explique(cle):
    for p in pistes(exemple(cle), jour=JOUR):
        assert p.chiffre and p.constat.endswith(".") and p.questions
        assert set(p.ajouts.items()) <= set(p.parametres.items())
        assert "None" not in p.model_dump_json().replace("null", "")


# --- Frise


def test_sans_rendement_l_epargne_est_la_somme_du_budget():
    r = frise(exemple("warren-buffett"), Hypotheses(rendement_pct=0, immobilier_pct=0), jour=JOUR)
    attendue = r.epargne[0] + sum(r.revenus[1:]) - sum(r.depenses[1:])
    assert r.epargne[-1] == pytest.approx(attendue, abs=5)
    assert r.net[0] == 610_000 + 145_000 - 198_000


def test_un_retraite_seul_a_la_main():
    """12 000 € de pension, sans impôt, et 500 € de dépenses par mois : 6 000 € d'épargne par an."""
    f = fiche(date_naissance="1956-01-01", situation_familiale="Célibataire", statut_professionnel="Retraité(e)",
              revenu_pensions=12_000, patrimoine_financier=50_000)
    r = frise(f, Hypotheses(depenses=500, rendement_pct=0), jour=JOUR)
    assert r.epargne[:3] == [50_000, 56_000, 62_000]
    assert r.annees[-1] == 2046 and r.ages[-1] == 90
    assert not any(x.cle.startswith("depart") for x in r.leviers)


def test_partir_plus_tard_laisse_plus():
    f = exemple("warren-buffett")
    tot, tard = (frise(f, Hypotheses(depart_client=a, depenses=6850), jour=JOUR) for a in (62, 69))
    assert tard.net[-1] > tot.net[-1]
    assert next(e.date for e in tot.evenements if e.titre == "Retraite : Warren") == date(2041, 5, 14)


def test_une_epargne_epuisee_se_dit():
    r = frise(exemple("benjamin-graham"), Hypotheses(depenses=9000), jour=JOUR)
    assert r.alertes and "épuisée" in r.alertes[0] and min(r.epargne) < 0


def test_les_dettes_s_eteignent_a_la_date_choisie():
    r = frise(exemple("warren-buffett"), Hypotheses(fin_dettes=2032), jour=JOUR)
    dettes = dict(zip(r.annees, r.dettes))
    assert dettes[2031] > 0 and dettes[2032] == 0


def test_une_frise_impossible_dit_ce_qui_manque():
    with pytest.raises(FriseImpossible, match="naissance"):
        frise(fiche(), Hypotheses(), jour=JOUR)
    with pytest.raises(FriseImpossible, match="revenus"):
        frise(fiche(date_naissance="1970-01-01"), Hypotheses(), jour=JOUR)


def test_l_age_un_29_fevrier():
    ne = date(2000, 2, 29)
    assert anniversaire(ne, 25) == date(2025, 3, 1)
    assert (age(ne, date(2025, 2, 28)), age(ne, date(2025, 3, 1)), age(ne, date(2028, 2, 29))) == (24, 25, 28)


# --- Préparation


def test_une_question_par_information_manquante():
    p = preparer(fiche(situation_familiale="Célibataire"), jour=JOUR)
    a_completer = next(q.questions for q in p.questions if q.theme == "Compléter la fiche")
    assert "Quels sont vos revenus ?" in a_completer
    assert not any("conjoint" in q for q in a_completer)
    assert p.connus == 1


def test_les_documents_suivent_la_situation():
    noms = {d.nom for d in preparer(exemple("charlie-munger"), jour=JOUR).documents}
    assert "Contrat de mariage, s'il existe" in noms and "Relevé de carrière" not in noms


# --- Routes


def test_les_trois_routes(api):  # noqa: F811
    client = api.post("/exemples/warren-buffett").json()["id"]
    assert len(api.get(f"/clients/{client}/pistes").json()) >= 5
    assert api.get(f"/clients/{client}/preparation").json()["documents"]
    assert api.post(f"/clients/{client}/frise", json={}).json()["annees"]
    assert api.post(f"/clients/{client}/frise", json={"depart_client": 12}).status_code == 422
    vide = api.post("/clients", json={"nom": "MUNGER", "prenom": "Charlie"}).json()["id"]
    assert "naissance" in api.post(f"/clients/{vide}/frise", json={}).json()["refus"]
    for methode, route in (("GET", "pistes"), ("GET", "preparation"), ("POST", "frise")):
        assert api.request(methode, f"/clients/{INCONNU}/{route}", json={}).status_code == 404
