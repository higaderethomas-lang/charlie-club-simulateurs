"""Chaque règle, sur onze familles inventées. Les chiffres sont refaits à la main dans les commentaires."""

from datetime import date

import pytest

from club_api.pistes import examiner
from club_api.regles import REGLES
from familles import FAMILLES, JOUR, famille, suivre


def vues(cle: str) -> dict:
    return {p.cle: p for p in examiner(FAMILLES[cle], jour=JOUR).pistes}


TOUTES = {n: vues(n) for n in FAMILLES}


def test_chaque_regle_sert_au_moins_une_fois():
    """Une règle muette sur toutes les familles est peut-être une règle cassée."""
    assert {p.famille for v in TOUTES.values() for p in v.values()} == set(REGLES)


@pytest.mark.parametrize("cle", FAMILLES)
def test_chaque_regle_donne_une_piste_une_question_ou_une_raison(cle):
    e = examiner(FAMILLES[cle], jour=JOUR)
    assert {p.famille for p in e.pistes} | {s.cle for s in e.sans_objet} <= set(REGLES)
    assert len({p.cle for p in e.pistes}) == len(e.pistes)
    for p in e.pistes:
        texte = p.model_dump_json().replace("null", "")
        assert p.source and p.regle.endswith(".") and p.constat.endswith((".", "?")) and p.questions, p.cle
        assert "None" not in texte and "nan" not in texte.lower().replace("finan", "").replace("nant", ""), p.cle
        assert 0 <= p.note.total <= 100
        assert all(s.gain >= 0 for s in p.solutions), p.cle
    for s in e.sans_objet:
        assert s.raison.endswith((".", "?")) and s.source


# (famille, piste, enjeu attendu à 2 € près)
CAS = [
    # Neuf mille euros à 41 %.
    ("investisseur", "per", 3_690),
    # Micro : 12 000 x 70 % = 8 400. Réel : 6 000. L'écart de 2 400 à 41 % et 17,2 %.
    ("investisseur", "regime_foncier", 1_397),
    # 6 000 de loyers nets effacés à 58,2 % = 3 492, puis 10 700 du revenu global à 41 % = 4 387.
    ("investisseur", "deficit_foncier", 7_879),
    # Plus-value : 260 000 - 150 000 x 1,075 = 98 750. À 20 ans, abattements de 90 % et 24,75 % :
    # 98 750 x (10 % x 19 % + 75,25 % x 17,2 %) = 14 657. À 22 ans : 0 et 28 %, donc 12 229.
    ("investisseur", "plus_value_22_00000001", 2_428),
    # Après 22 ans il reste les prélèvements : 577 500 x 18 % x 17,2 %, puis zéro à 30 ans.
    ("fortune_immobiliere", "plus_value_30_00000003", 17_879),
    # 600 000 x 10 % est au-dessus du plafond : 37 680, arrondis à 37 600, à 45 %.
    ("fortune_immobiliere", "per", 16_920),
    # 1 400 000 + 300 000 + 900 000 - 200 000 = 2 400 000. Barème : 2 500 + 0,7 % de 1 100 000 = 10 200,
    # l'impôt lui-même étant une dette : 10 200 / 1,007.
    ("fortune_immobiliere", "ifi", 10_129),
    # 6 000 - 10 % de 24 000 = 3 600, à 11 % et à la pente de la décote (45,25 % de l'impôt).
    ("jeune_couple", "frais_reels", 575),
    # 1,5 part : 6 604 moins le plafond de 1 807. Deux parts : (22 500 - 11 600) x 11 % x 2 = 2 398.
    ("parent_seul", "parent_isole", 2_399),
    # Une part : 1 804 moins 81 de décote. Une part et demie : 1 166 moins 369 de décote.
    ("veuf", "vivant_seul", 926),
    # 4 600 à 7,5 % pour une personne seule ; 9 200 à 7,5 % pour un couple sous 150 000 de versements.
    ("veuf", "av_abattement", 345),
    ("retraites", "av_abattement", 690),
    # Au-delà de 150 000 de versements, 12,8 %.
    ("dirigeant", "av_abattement", 1_178),
    # 0,8 point de plus que le Livret A, sur 10 000 par personne.
    ("veuf", "lep", 80),
    ("a_verifier", "lep", 160),
    # 30 000 à 3,5 % au lieu de 1,7 %.
    ("a_verifier", "rembourser_ou_placer", 540),
    # Par enfant et par parent : 695 000 - 100 000 = 595 000 taxables. 1 806 jusqu'à 15 932, 20 % jusqu'à
    # 552 324 = 107 278, 30 % au-delà = 12 803 : 121 462 au total après arrondis. Deux enfants, deux parents.
    ("dirigeant", "succession", 485_848),
    # 180 000 - 100 000 = 80 000 : 1 381 jusqu'à 15 932, puis 20 % de 64 068 = 14 194. Trois enfants, deux parents.
    ("retraites", "succession", 85_164),
]


@pytest.mark.parametrize(("cle", "piste", "attendu"), CAS)
def test_un_enjeu_refait_a_la_main(cle, piste, attendu):
    assert TOUTES[cle][piste].enjeu == pytest.approx(attendu, abs=2)


def test_renegocier_a_la_main():
    """210 000 € sur les mois qui restent : l'écart entre les deux mensualités, fois leur nombre."""
    p = TOUTES["jeune_couple"]["renegocier_00000004"]
    mois = (2049 - 2026) * 12 + 1 - 9
    def mensualite(taux):
        t = taux / 1200
        return 210_000 * t / (1 - (1 + t) ** -mois)
    banque = next(s for s in p.solutions if "banque" in s.nom)
    assert banque.gain == pytest.approx((mensualite(4.5) - mensualite(p.ajouts["taux_annuel_pct"])) * mois, abs=5)


def test_les_dates_a_ne_pas_manquer():
    dates = {(f, c): str(p.echeance) for f, v in TOUTES.items() for c, p in v.items() if p.echeance}
    assert dates["parent_seul", "av_huit_ans"] == "2027-03-01"
    assert dates["parent_seul", "pea_cinq_ans"] == "2028-01-01"
    assert dates["parent_seul", "pel_quinze_ans"] == "2027-09-01"
    assert dates["retraites", "donation_15_ans"] == "2028-03-01"
    assert dates["veuf", "avant_70_client"] == "2026-11-01"
    assert dates["a_verifier", "fin_de_credit"] == "2029-03-05"


def test_un_objectif_change_l_ordre():
    champs = {"situation_familiale": "Célibataire", "annee_revenus": 2025, "nombre_parts": 1, "nombre_enfants": 0,
              "enfants_a_charge": 0, "date_naissance": "1980-01-01", "revenu_imposable": 60_000, "revenu_salaires": 66_000,
              "tmi": "30", "statut_professionnel": "Salarié(e)", "patrimoine_financier": 60_000}
    def rang(objectif):
        ordre = [p.cle for p in examiner(famille(champs, objectifs=[objectif]), jour=JOUR).pistes]
        return ordre.index("per"), ordre.index("arret_client")
    assert rang("impots")[0] < rang("impots")[1]
    assert rang("proteger")[1] < rang("proteger")[0]


def test_une_question_dit_ce_qu_elle_debloque():
    questions = examiner(famille({"situation_familiale": "Marié(e)", "nombre_enfants": 2}), jour=JOUR).questions
    assert questions and all(q.debloque and q.question.endswith("?") for q in questions)
    assert [len(q.debloque) for q in questions] == sorted((len(q.debloque) for q in questions), reverse=True)


def test_une_piste_ecartee_garde_sa_raison():
    f = suivre(FAMILLES["investisseur"], "per", etat="ecartee", raison="Déjà fait ailleurs")
    p = next(p for p in examiner(f, jour=JOUR).pistes if p.cle == "per")
    assert (p.etat, p.raison) == ("ecartee", "Déjà fait ailleurs")


# --- Les règles de 2027 (loi n° 2026-1330 du 30 décembre 2026)

EN_2027 = date(2027, 1, 2)


def en_2027(cle: str) -> dict:
    return {p.cle: p for p in examiner(FAMILLES[cle], jour=EN_2027).pistes}


def test_le_don_d_argent_monte_a_70_000_euros_en_2027():
    """Par enfant et par parent : 42 676 € sortent de la tranche à 30 % et 27 324 € de celle à 20 %,
    soit 18 268 €. Deux enfants, deux parents."""
    p = en_2027("dirigeant")["don_familial"]
    assert p.enjeu == pytest.approx(4 * 18_268, abs=2)
    assert p.ajouts["montant"] == 70_000 and p.echeance == date(2027, 12, 31)
    # L'épargne de ce foyer ne couvre pas 70 000 € chacun : la piste revient à 31 865 €.
    prudent = en_2027("fortune_immobiliere")["don_familial"]
    assert prudent.ajouts["montant"] == 31_865 and prudent.echeance != date(2027, 12, 31)


def test_un_parent_de_85_ans_peut_donner_en_2027_seulement():
    f = famille({"situation_familiale": "Veuf(ve)", "date_naissance": "1941-06-01", "nombre_enfants": 1, "enfants_a_charge": 0,
                 "annee_revenus": 2026, "nombre_parts": 1, "revenu_imposable": 40_000, "patrimoine_immobilier": 400_000,
                 "patrimoine_financier": 200_000})
    def cles(jour):
        return {p.cle for p in examiner(f, jour=jour).pistes}
    assert "don_familial" in cles(EN_2027)
    assert "don_familial" not in cles(date(2026, 12, 31)) | cles(date(2028, 1, 1))


def test_l_amortissement_du_meuble_est_plafonne_en_2027():
    """Lyon : 6 000 € de loyers nets, 2,5 % de 127 500 € amortis, soit 3 188 €. Il reste 2 812 € à 59,6 %."""
    p = en_2027("investisseur")["meuble"]
    reel = next(s for s in p.solutions if "réel" in s.nom)
    assert reel.gain == pytest.approx(3_492 - 2_812 * 0.596, abs=2)
    assert any("depuis 2027" in s for s in p.suppose)
