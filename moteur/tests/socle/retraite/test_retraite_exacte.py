"""Cas officiels recalculés :
- salaire annuel moyen : plafonds de la sécurité sociale et coefficients de la circulaire Cnav n°
  2025-29 (pensions de 2026) ;
- CARMF : l'exemple du guide « Préparez votre retraite en temps choisi » (juin 2026),
  complémentaire 13 000 € + 2 x 475,18 € majorée de 5 % à 63 ans = 14 647,88 €, ASV 10 000 € + 2 x
  431,43 € = 11 406,00 € ; 15 % à 65 ans ;
- CIPAV : la fiche pratique 2026, 3 600 € de cotisation / 47,40 € = 75,9 points ;
- RCI : 8,10 % et 9,10 % du revenu, divisés par le revenu de référence de 21,726 € ;
- carrière longue : la table de la circulaire Cnav n° 2026-29 (annexe 3).
"""

from datetime import date

import pytest
from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.carriere_longue import carriere_longue, duree_cotisee_du_releve
from calculateurs_charlie.retraite.complementaires import (
    coefficient_section,
    pension_en_points,
    points_rci_par_an,
    points_section_par_an,
)
from calculateurs_charlie.retraite.dates import date_d_age, mois_entre
from calculateurs_charlie.retraite.diagnostic import diagnostiquer
from calculateurs_charlie.retraite.regime_general import salaire_annuel_moyen
from calculateurs_charlie.retraite.releve import DureesCarriereLongue, carriere_du_releve
from calculateurs_charlie.schemas.fiche_client import LigneCarriere

JOUR = date(2026, 10, 8)


def test_le_sam_plafonne_puis_revalorise_chaque_annee():
    """2023 : 50 000 € plafonnés à 43 992 € (PASS 2023), x 1,085 ; 2024 : 30 000 € x 1,031 ; 2025 :
    20 000 € x 1,009 (circulaire Cnav n° 2025-29).
    """
    r = salaire_annuel_moyen({2023: 50_000, 2024: 30_000, 2025: 20_000}, annee_effet=2026)
    attendu = (43_992 * 1.085 + 30_000 * 1.031 + 20_000 * 1.009) / 3
    assert r.sam == round(attendu, 2) == 32_947.11


def _carriere_salariee(debut: int, fin: int, salaire: float) -> list[LigneCarriere]:
    return [
        LigneCarriere(annee=a, regime="Régime général", nature="Salarié", revenu=salaire, trimestres=4)
        for a in range(debut, fin + 1)
    ]


def test_sans_bulletin_les_annees_a_venir_prennent_le_dernier_salaire_du_releve():
    c = carriere_du_releve(_carriere_salariee(1992, 2025, 30_000.0))
    r = diagnostiquer(
        naissance=date(1970, 5, 12), jour=JOUR, statut="salarie",
        trimestres_acquis=136, annee_trimestres=2025,
        salaires=c.salaires, trimestres_par_annee=c.trimestres,
        points_agirc_arrco=9_000.0,
    )
    assert r.sam_origine == "salaires"
    assert (r.origine_projection, r.annee_projection) == ("releve", 2025)
    assert r.revenu_projection == round(30_000 * 1.009, 2)
    s = r.scenario_principal
    assert s.base_brute is not None and s.base_borne is None
    assert s.complementaire.points_projetes > 0


def test_un_salaire_au_plafond_projette_une_borne_basse():
    c = carriere_du_releve(
        _carriere_salariee(1992, 2024, 30_000.0)
        + [LigneCarriere(annee=2025, regime="Régime général", revenu=47_100.0, trimestres=4)]
    )
    r = diagnostiquer(
        naissance=date(1970, 5, 12), jour=JOUR, statut="salarie", trimestres_acquis=136,
        annee_trimestres=2025, salaires=c.salaires, points_agirc_arrco=9_000.0,
    )
    assert r.origine_projection == "releve_plafonne"


def test_les_points_rci_d_une_annee():
    assert points_rci_par_an(64_800, 2026) == 249
    assert points_rci_par_an(30_000, 2026) == 112
    assert points_rci_par_an(400_000, 2026) == points_rci_par_an(4 * 48_060, 2026)
    assert points_rci_par_an(30_000, 2027) is None


def _mois_depuis(naissance, depart):
    return lambda ans, mois: mois_entre(date_d_age(naissance, ans, mois), depart)


def test_carmf_l_exemple_du_guide_2026():
    naissance = date(1963, 6, 15)
    a_63 = date(2026, 7, 1)
    coef = coefficient_section(
        "carmf", age=(63, 0), mois_depuis=_mois_depuis(naissance, a_63),
        taux_plein_base=False, trimestres_manquants=4, mois_avant_67=48,
    )
    assert coef == pytest.approx(1.05)
    rcv = pension_en_points(
        regime="carmf", points_acquis=13_000 / 77.14, points_projetes=2 * 6.16,
        jour=JOUR, coefficient=coef,
    )
    assert rcv.pension_annuelle_brute == pytest.approx(14_647.88, abs=0.01)
    asv = pension_en_points(
        regime="carmf_asv", points_acquis=10_000 / 11.82, points_projetes=2 * 36.5,
        jour=JOUR, coefficient=coef,
    )
    assert asv.pension_annuelle_brute == pytest.approx(11_406.00, abs=0.01)
    a_65 = date(2028, 7, 1)
    assert coefficient_section(
        "carmf", age=(65, 0), mois_depuis=_mois_depuis(naissance, a_65),
        taux_plein_base=True, trimestres_manquants=0, mois_avant_67=24,
    ) == pytest.approx(1.15)


def test_points_des_sections():
    assert points_section_par_an("cipav", 40_000, 2026).points == 75.95
    assert points_section_par_an("carmf", 80_000, 2026).points == round(80_000 / 14_601, 2)
    assert points_section_par_an("carmf", 500_000, 2026).points == 11.52
    assert points_section_par_an("cavec", 50_000, 2026).points == 498
    assert points_section_par_an("cavec", 200_000, 2026).points == 1_841
    lu = points_section_par_an("carpimko", 50_000, 2026)
    assert (lu.points, lu.complets) == (8.0, False)


def test_coefficients_cavec_et_cipav():
    n = date(1966, 3, 1)
    depart = date(2029, 7, 1)
    assert coefficient_section(
        "cavec", age=(63, 4), mois_depuis=_mois_depuis(n, depart),
        taux_plein_base=True, trimestres_manquants=0, mois_avant_67=44,
    ) == pytest.approx(0.90)
    tard = date(2032, 4, 1)
    assert coefficient_section(
        "cavec", age=(66, 1), mois_depuis=_mois_depuis(n, tard),
        taux_plein_base=True, trimestres_manquants=0, mois_avant_67=11,
    ) == pytest.approx(1.05)
    assert coefficient_section(
        "cipav", age=(63, 4), mois_depuis=_mois_depuis(n, depart),
        taux_plein_base=False, trimestres_manquants=6, mois_avant_67=44,
    ) == pytest.approx(1 - 0.0125 * 6)


def test_le_diagnostic_d_un_medecin_chiffre_sa_complementaire():
    r = diagnostiquer(
        naissance=date(1968, 4, 2), jour=JOUR, statut="profession_liberale",
        trimestres_acquis=140, annee_trimestres=2025, revenu_brut_annuel=90_000,
        points_cnavpl=12_000, section="carmf", points_section=160.0, points_section_asv=900.0,
    )
    s = r.scenario_principal
    assert s.complementaire.regime == "carmf" and s.complementaire_2.regime == "carmf_asv"
    assert s.complementaire_brute == round(
        s.complementaire.pension_annuelle_brute + s.complementaire_2.pension_annuelle_brute, 2
    )
    assert s.complementaire_borne_basse
    assert not any("section professionnelle" in m for m in r.manques)


def _durees(debut: int, fin: int, **reputes) -> DureesCarriereLongue:
    return DureesCarriereLongue(
        cotises={a: 4 for a in range(debut, fin + 1)},
        reputes=reputes.get("reputes", {}),
        indetermines=(),
    )


def test_debut_a_17_ans_ne_en_1968_part_a_60_ans():
    """Né le 10/03/1968, actif dès 1985 (17 ans) : 8 trimestres à la fin de 1986 (ses
    18 ans), 164 cotisés à fin 2025, 172 atteints en 2028 : départ à 60 ans (table de la
    circulaire n° 2026-29), au lieu de 63 ans et 9 mois."""
    n = date(1968, 3, 10)
    cl = carriere_longue(
        naissance=n, jour=JOUR, durees=_durees(1985, 2025), trimestres_requis=172,
        date_age_legal=date(2031, 12, 1), debut_projection=date(2026, 1, 1), activite=True,
    )
    assert cl.ouverte and cl.age_debut == 18
    assert cl.date_depart == date(2028, 4, 1) and cl.age_depart == (60, 0)


def test_un_debut_tardif_n_ouvre_rien():
    cl = carriere_longue(
        naissance=date(1968, 3, 10), jour=JOUR, durees=_durees(1991, 2025),
        trimestres_requis=172, date_age_legal=date(2031, 12, 1),
        debut_projection=date(2026, 1, 1), activite=True,
    )
    assert not cl.ouverte and "pas ouvert" in cl.phrase


def test_ne_au_dernier_trimestre_quatre_trimestres_suffisent():
    durees = DureesCarriereLongue(cotises={1987: 4} | {a: 4 for a in range(1988, 2026)}, reputes={}, indetermines=())
    cl = carriere_longue(
        naissance=date(1969, 11, 20), jour=JOUR, durees=durees, trimestres_requis=172,
        date_age_legal=date(2033, 12, 1), debut_projection=date(2026, 1, 1), activite=True,
    )
    assert cl.ouverte and cl.age_debut == 18


def test_les_reputes_cotises_dans_leur_plafond():
    d = DureesCarriereLongue(
        cotises={2000: 2, 2001: 0},
        reputes={2000: {"chomage": 2}, 2001: {"chomage": 4}, 2002: {"maternite": 4}},
        indetermines=(),
    )
    assert duree_cotisee_du_releve(d) == 10


def test_le_diagnostic_ajoute_le_depart_carriere_longue():
    r = diagnostiquer(
        naissance=date(1968, 3, 10), jour=JOUR, statut="salarie",
        trimestres_acquis=164, annee_trimestres=2025, revenu_brut_annuel=40_000,
        points_agirc_arrco=8_000, sam=30_000, durees_carriere_longue=_durees(1985, 2025),
    )
    premier = r.scenarios[0]
    assert premier.libelle == "Carrière longue" and premier.age == (60, 0)
    assert premier.taux_plein and premier.decote_trimestres == 0
    assert premier.complementaire.coefficient == 1.0
    assert not any("carrière longue" in x.lower() and "non calculée" in x for x in r.non_couvert)


def test_sans_trimestres_par_annee_la_carriere_longue_n_est_pas_calculee():
    r = diagnostiquer(
        naissance=date(1968, 3, 10), jour=JOUR, statut="salarie", trimestres_acquis=164,
    )
    assert r.carriere_longue is None
    assert P.NON_COUVERT_CARRIERE_LONGUE in r.non_couvert
