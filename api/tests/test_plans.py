"""Les trois plans, la frise avec un plan, la liste des clients et la veille."""

import pytest

from club_api.a_faire import a_faire
from club_api.frise import Hypotheses, frise
from club_api.pistes import examiner
from club_api.plans import plans
from club_api.regles import REGLES
from club_api.veille import NOUVEAUTES
from familles import FAMILLES, JOUR, famille, suivre

SEUL = {"situation_familiale": "Célibataire", "annee_revenus": 2025, "nombre_parts": 1, "nombre_enfants": 0, "enfants_a_charge": 0,
        "date_naissance": "1976-01-01", "statut_professionnel": "Salarié(e)", "revenu_imposable": 32_000, "revenu_salaires": 36_000,
        "patrimoine_financier": 60_000, "patrimoine_immobilier": 0}


@pytest.mark.parametrize("cle", FAMILLES)
def test_un_plan_reste_dans_les_moyens_du_client(cle):
    for plan in plans(FAMILLES[cle], jour=JOUR).plans:
        assert plan.mobilise <= plan.disponible + 0.01
        assert plan.mobilise + plan.en_immobilier == pytest.approx(sum(x.solution.mobilise for x in plan.retenues), abs=1)
        assert all(x.solution.niveau <= plan.niveau for x in plan.retenues)
        assert plan.impot_apres is None or 0 <= plan.impot_apres <= plan.impot_avant
        assert plan.droits_apres is None or plan.droits_apres <= plan.droits_avant


def test_deux_deductions_se_partagent_la_meme_tranche():
    """32 000 € de 2026 : 1 770 € au-dessus de 30 230 € sont à 30 %, le reste à 11 %. Impôt : 2 021 + 531 = 2 552 €.
    Avec 3 200 € de PER : 28 800 €, soit 1 864 € moins 72 € de décote = 1 792 €. Gain : 760 €.
    Avec 1 400 € de frais en plus : 27 400 €, soit 1 710 € moins 141 € = 1 569 €. Gain : 983 €.
    Les frais seuls gagnent 420 € : la somme simple, 1 180 €, serait fausse."""
    f = famille({**SEUL, "annee_revenus": 2026, "plafond_per": 3_200, "frais_reels": 5_000})
    vues = {p.cle: p for p in examiner(f, jour=JOUR).pistes}
    fort = plans(f, jour=JOUR).plans[2]
    assert {"per", "frais_reels"} <= {x.cle for x in fort.retenues}
    assert max(s.gain for s in vues["per"].solutions) == pytest.approx(760, abs=2)
    assert vues["frais_reels"].enjeu == pytest.approx(420, abs=1)
    assert fort.impot_avant - fort.impot_apres == pytest.approx(983, abs=2)


def test_deux_montages_sur_la_meme_operation_ne_s_ajoutent_pas():
    fort = plans(FAMILLES["dirigeant"], jour=JOUR).plans[2]
    cles = {x.cle for x in fort.retenues}
    assert "donner_avant_vente" in cles and not {"vente_societe", "donation"} & cles
    assert {"Préparer la vente de la société", "Donner de son vivant, sans droits"} <= {d.titre for d in fort.de_cote}


def test_un_plan_des_seules_pistes_retenues():
    f = FAMILLES["investisseur"]
    assert not plans(f, jour=JOUR, retenues_seules=True).plans[2].retenues
    f = suivre(f, "per", etat="retenue")
    assert [x.cle for x in plans(f, jour=JOUR, retenues_seules=True).plans[2].retenues] == ["per"]


def test_une_piste_ecartee_ou_faite_quitte_les_plans():
    for etat in ("ecartee", "faite"):
        f = suivre(FAMILLES["investisseur"], "per", etat=etat)
        assert "per" not in {x.cle for x in plans(f, jour=JOUR).plans[2].retenues}


def test_la_frise_avec_le_plan_part_du_meme_point():
    for cle in ("dirigeant", "retraites", "investisseur", "veuf"):
        r = frise(FAMILLES[cle], Hypotheses(plan=2), jour=JOUR)
        assert r.plan.famille[0] == r.net[0] and len(r.plan.famille) == len(r.annees)
        assert r.plan.famille[-1] > r.net[-1]
        assert frise(FAMILLES[cle], Hypotheses(), jour=JOUR).plan is None


def test_un_plan_vide_ne_change_pas_la_frise():
    r = frise(FAMILLES["investisseur"], Hypotheses(plan=3, retenues_seules=True), jour=JOUR)
    assert r.plan.famille == r.net and r.plan.epargne == r.epargne


def test_le_per_est_impose_a_la_sortie():
    """6 000 € par an à 30 % pendant 16 ans : 28 800 € d'avance. À la retraite, 29 700 € de pension portent
    déjà le revenu à la tranche de 30 % : la sortie reprend tout. Sans rendement, le gain final est nul."""
    f = suivre(famille({**SEUL, "revenu_imposable": 60_000, "revenu_salaires": 66_000, "plafond_per": 6_000}), "per", etat="retenue")
    r = frise(f, Hypotheses(plan=3, retenues_seules=True, rendement_pct=0), jour=JOUR)
    ecarts = [a - b for a, b in zip(r.plan.net, r.net)]
    assert max(ecarts) == pytest.approx(28_800, abs=10) and ecarts[-1] == pytest.approx(0, abs=10)


def test_les_credits_decrits_suivent_leurs_dates():
    r = frise(FAMILLES["investisseur"], Hypotheses(), jour=JOUR)
    dettes = dict(zip(r.annees, r.dettes))
    assert dettes[2030] > 0 and dettes[2031] == 0
    assert not any(x.cle == "fin_dettes" for x in r.leviers)


def test_a_faire_met_les_dates_proches_en_tete():
    fiches = [f.model_copy(update={"id": f"{i:032x}", "nom": cle.upper()}) for i, (cle, f) in enumerate(FAMILLES.items())]
    r = a_faire(fiches, jour=JOUR)
    assert not r.ignores and all(0 <= (a.echeance - JOUR).days <= 366 for a in r.actions if a.etat == "a_etudier")
    rangs = [{"maintenant": 0, "annee": 1, "plus_tard": 2}[a.etape] for a in r.actions]
    assert rangs == sorted(rangs)
    dutreil = next(n for n in r.nouveautes if n.cle == "dutreil_2026")
    assert [c.nom for c in dutreil.clients] == ["Benjamin DIRIGEANT"]


def test_la_veille_nomme_des_regles_qui_existent():
    assert all(set(n.regles) <= set(REGLES) and n.source for n in NOUVEAUTES)
