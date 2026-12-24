from datetime import date

import pytest
from cas_statuts_dirigeant import CAS_STATUTS, evaluateur_statuts_rejoue

from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur
from calculateurs_charlie.boite_a_outils.dirigeant import (
    GERANT_MAJORITAIRE,
    PRESIDENT_SAS,
    MoteurSocialIndisponible,
    calculer_remuneration_dirigeant,
)
from calculateurs_charlie.boite_a_outils.presentation_statuts import (
    TITRE_DES_STATUTS,
    _hypotheses_du_moteur,
    presenter_statuts_dirigeant,
)
from calculateurs_charlie.boite_a_outils.statuts_dirigeant import (
    EI_IR,
    EI_IS,
    PROFESSIONS,
    STATUTS_COMPARES,
    comparer_statuts_dirigeant,
    situation_de_la_profession,
)
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

INTERDITS = (chr(0x2014), chr(0x2013), chr(0xB7))


def _calculer(nom: str, **plus):
    return comparer_statuts_dirigeant(**{**CAS_STATUTS[nom], **plus}, evaluateur=evaluateur_statuts_rejoue())


def _resultat(nom: str, **plus):
    r, motif = _calculer(nom, **plus)
    assert motif is None, motif
    return r


def _statut(r, statut):
    return next(s for s in r.statuts if s.statut == statut)


def test_les_quatre_statuts_sortent_dans_l_ordre_du_catalogue():
    r = _resultat("commercant_metropole")
    assert tuple(s.statut for s in r.statuts) == STATUTS_COMPARES
    assert all(s.optimum is not None for s in r.statuts)
    assert r.meilleur.optimum.revenu_disponible == max(s.optimum.revenu_disponible for s in r.statuts)


def test_l_entreprise_individuelle_a_l_ir_refaite_a_la_main():
    r = _resultat("commercant_metropole")
    o = _statut(r, EI_IR).optimum
    assert o.cout_remuneration == 150_000.0
    assert o.dividendes == 0.0 and o.impot_societes == 0.0
    assert o.cotisations == round(150_000.0 - o.remuneration_nette, 2)
    impot = calculer_impot_revenu(
        revenu_imposable=o.revenu_imposable_activite, nombre_parts=2.0, annee_revenus=2025,
        situation="couple", domicile=None,
    )
    assert o.impot_revenu_remuneration == round(impot.impot_du, 2)
    assert o.revenu_disponible == round(o.remuneration_nette - o.impot_revenu_remuneration, 2)


def test_le_gerant_majoritaire_retrouve_le_meilleur_partage_du_calculateur_voisin():
    r = _resultat("commercant_metropole")
    voisin, motif = calculer_remuneration_dirigeant(
        statut=GERANT_MAJORITAIRE, resultat_avant_remuneration=150_000.0, cout_remuneration=0.0,
        annee=2025, nombre_parts=2.0, situation="couple", base_dividendes=50_000.0,
        evaluateur=evaluateur_statuts_rejoue(),
    )
    assert motif is None
    assert _statut(r, GERANT_MAJORITAIRE).optimum == voisin.optimum


def test_l_entreprise_individuelle_a_l_is_borne_le_dividende_au_benefice_precedent():
    r = _resultat("commercant_benefice_precedent")
    ei = _statut(r, EI_IS)
    assert ei.seuil_dividendes_tns == 6_000.0
    o = ei.optimum
    assert o.dividendes_soumis_cotisations == round(max(0.0, o.dividendes - 6_000.0), 2)
    assert _statut(_resultat("commercant_metropole"), EI_IS).seuil_dividendes_tns is None


def test_sans_capital_le_gerant_seul_se_tait_et_dit_pourquoi():
    r = _resultat("commercant_sans_capital")
    gerant = _statut(r, GERANT_MAJORITAIRE)
    assert gerant.optimum is None and "comptes courants" in gerant.motif
    assert all(s.optimum is not None for s in r.statuts if s.statut != GERANT_MAJORITAIRE)


def test_le_medecin_pose_sa_caisse_au_moteur():
    assert situation_de_la_profession("carmf", "secteur_2") == {
        "entreprise . activité . libérale . réglementée": "oui",
        "indépendant . profession libérale . réglementée . métier": "'santé . médecin'",
        "indépendant . profession libérale . réglementée . métier . santé . médecin . secteur": "'S2'",
    }
    assert situation_de_la_profession("commerciale", None) is None
    s1 = _statut(_resultat("medecin_metropole"), EI_IR).optimum
    s2 = _statut(_resultat("medecin_secteur_2"), EI_IR).optimum
    assert s1.cotisations != s2.cotisations


def test_le_medecin_voit_ses_droits_de_profession_liberale():
    r = _resultat("medecin_metropole")
    for statut in (EI_IR, EI_IS, GERANT_MAJORITAIRE):
        d = _statut(r, statut).droits
        assert d.points_cnavpl and d.points_cnavpl > 0
        assert d.points_rci is None
        assert d.invalidite_totale_mois and d.capital_deces == 71_500.0
        assert d.trimestres == 4
    president = _statut(r, PRESIDENT_SAS).droits
    assert president.points_agirc_arrco and president.points_cnavpl is None


def test_l_avocat_n_a_pas_d_indemnite_journaliere_du_moteur():
    r = _resultat("avocat")
    assert _statut(r, EI_IR).droits.indemnite_journaliere is None


def test_la_cipav_rend_ses_points():
    r = _resultat("architecte_cipav")
    assert _statut(r, EI_IR).droits.points_cipav > 0


def test_le_notaire_n_est_calcule_qu_en_president_de_selas():
    r = _resultat("notaire")
    for statut in (EI_IR, EI_IS, GERANT_MAJORITAIRE):
        s = _statut(r, statut)
        assert s.optimum is None and "CPRN" in s.motif
    assert _statut(r, PRESIDENT_SAS).optimum is not None


@pytest.mark.parametrize("caisse, mot", [("carpv", "CARPV"), ("cavamac", "CAVAMAC"), ("cavom", "CAVOM")])
def test_les_caisses_absentes_du_moteur_se_refusent_avec_leur_nom(caisse, mot):
    r, motif = comparer_statuts_dirigeant(
        resultat_avant_remuneration=200_000.0, profession=caisse, base_dividendes=20_000.0,
        nombre_parts=2.0, situation="couple", annee=2025, evaluateur=evaluateur_statuts_rejoue(),
        jour=date(2026, 10, 16),
    )
    assert motif is None
    refuses = [s for s in r.statuts if s.optimum is None]
    assert len(refuses) == 3 and all(mot in s.motif for s in refuses)


def test_une_profession_reglementee_en_martinique_ne_garde_que_le_president():
    r = _resultat("infirmier_martinique")
    assert [s.statut for s in r.calcules] == [PRESIDENT_SAS]
    assert all("L756-4" in s.motif for s in r.statuts if s.optimum is None)


def test_l_artisan_en_martinique_recoit_l_exoneration_et_tait_ses_droits():
    r = _resultat("artisan_martinique")
    for statut in (EI_IR, EI_IS, GERANT_MAJORITAIRE):
        s = _statut(r, statut)
        assert s.optimum is not None
        assert s.droits is None
    assert _statut(r, EI_IR).optimum.exoneration_outre_mer > 0
    assert _statut(r, PRESIDENT_SAS).droits is not None


def test_guyane_et_deux_premieres_annees_se_refusent_pour_les_independants():
    r = _resultat("artisan_martinique", anciennete_activite="deux_premieres_annees")
    assert all("L756-3" in s.motif for s in r.statuts if s.statut != PRESIDENT_SAS)
    r = _resultat("artisan_guyane")
    assert all("Mayotte" in s.motif for s in r.statuts if s.statut != PRESIDENT_SAS)
    assert _statut(r, PRESIDENT_SAS).optimum is not None


@pytest.mark.parametrize(
    "plus, mot",
    [
        ({"resultat_avant_remuneration": None}, "résultat"),
        ({"situation": None}, "foyer"),
        ({"annee": 2019}, "2025"),
        ({"profession": "astronaute"}, "caisse"),
        ({"part_distribuee_pct": 120.0}, "pourcentage"),
        ({"secteur_medecin": "secteur_9"}, "secteur"),
    ],
)
def test_un_refus_d_ensemble_dit_ce_qui_manque(plus, mot):
    r, motif = _calculer("commercant_metropole", **plus)
    assert r is None and mot in motif


def test_une_panne_du_moteur_se_dit():
    def en_panne(demandes):
        raise MoteurSocialIndisponible("injoignable")

    with pytest.raises(MoteurSocialIndisponible):
        comparer_statuts_dirigeant(**CAS_STATUTS["commercant_metropole"], evaluateur=en_panne)
    with pytest.raises(MoteurSocialIndisponible):
        comparer_statuts_dirigeant(**CAS_STATUTS["commercant_metropole"], evaluateur=lambda d: [])


def _textes(p) -> list[str]:
    textes = [k.libelle for k in p.kpis] + [k.valeur for k in p.kpis]
    textes += list(p.lecture) + list(p.hypotheses) + list(p.avertissements)
    for ligne in p.comparaison.lignes:
        textes += [ligne.indicateur, *ligne.valeurs]
    textes += [sc.nom for sc in p.comparaison.scenarios]
    return textes


@pytest.mark.parametrize("nom", list(CAS_STATUTS))
def test_la_presentation_met_le_meilleur_en_avant_sans_typographie_interdite(nom):
    r = _resultat(nom)
    p = presenter_statuts_dirigeant(r)
    assert p.comparaison.titre == TITRE_DES_STATUTS
    ligne = p.comparaison.lignes[0]
    assert ligne.indicateur == "Revenu disponible du dirigeant"
    decalage = 1 if r.actuel is not None else 0
    indice = decalage + [s.statut for s in r.calcules].index(r.meilleur.statut)
    if len(r.calcules) > 1:
        assert ligne.meilleur == indice
    assert p.comparaison.lignes[1].valeurs[indice] == "Meilleur"
    for texte in _textes(p):
        assert not any(c in texte for c in INTERDITS), texte


def test_la_lecture_se_compose_de_valeurs_calculees_et_nomme_les_sel():
    r = _resultat("medecin_metropole")
    p = presenter_statuts_dirigeant(r)
    noms = [sc.nom for sc in p.comparaison.scenarios]
    assert noms == [
        "Entreprise individuelle à l'IR (BNC)", "Entreprise individuelle à l'IS",
        "Gérant majoritaire de SELARL", "Président de SELAS",
    ]
    meilleur = r.meilleur.optimum
    from calculateurs_charlie.boite_a_outils.montants import eur

    assert eur(meilleur.revenu_disponible) in p.lecture[0]
    assert eur(r.resultat_avant_remuneration) in p.lecture[0]
    assert p.lecture[1].startswith("Viennent ensuite")
    assert any("BOI-RSA-GER-10-30" in h for h in p.hypotheses)
    assert any("L311-3, 23°" in h for h in p.hypotheses)


def test_les_regles_du_moteur_ont_toutes_leur_phrase():
    for nom in CAS_STATUTS:
        phrases = _hypotheses_du_moteur(_resultat(nom))
        assert not any(p.startswith("Autres paramètres") for p in phrases), nom


def test_le_catalogue_offre_toutes_les_professions_et_le_secteur_du_seul_medecin():
    info = info_calculateur("comparaison_statuts_dirigeant")
    champs = {ch.cle: ch for ch in info.champs}
    assert champs["profession"].choix == PROFESSIONS
    assert champs["secteur_medecin"].si == ("profession", "carmf")


def test_la_question_du_gerant_se_route_vers_la_comparaison():
    from calculateurs_charlie.boite_a_outils.comprehension import comprendre_phrase

    c = comprendre_phrase(
        "Comparateur de statuts SARL / SAS pour un médecin, 150 000 € de résultat, célibataire"
    )
    assert c.calculateur == "comparaison_statuts_dirigeant"
    assert c.parametres["profession"] == "carmf"
    assert c.lancable is True


def test_les_contraintes_bornent_le_meilleur_partage_et_disent_ce_qu_elles_coutent():
    r = _resultat("commercant_contraintes")
    assert _statut(r, EI_IR).optimum is None and "réserve" in _statut(r, EI_IR).motif
    for s in r.calcules:
        assert s.optimum.cout_remuneration >= 30_000.0
        assert s.optimum.mis_en_reserve >= 20_000.0 - 0.01
        assert s.droits.trimestres >= 4
    gerant = _statut(r, GERANT_MAJORITAIRE)
    assert gerant.optimum_libre is not None
    assert gerant.optimum_libre.revenu_disponible > gerant.optimum.revenu_disponible
    p = presenter_statuts_dirigeant(r)
    assert any(l.startswith("Sans les contraintes saisies") for l in p.lecture)
    assert any("au moins 20" in h for h in p.hypotheses)


def test_une_pension_minimum_retient_le_meilleur_partage_qui_l_atteint():
    r = _resultat("medecin_pension_minimum")
    for s in r.calcules:
        assert s.droits.pension.nette_mois >= 3_550.0
    president = _statut(r, PRESIDENT_SAS)
    assert president.optimum_libre is not None
    assert president.optimum.cout_remuneration > president.optimum_libre.cout_remuneration
    inatteignable, motif = _calculer("medecin_pension_minimum", pension_minimum_mois=50_000.0)
    assert inatteignable is None and "Aucun partage ne respecte les contraintes" in motif


def test_sans_la_date_du_jour_ni_pension_ni_prevoyance():
    r = _resultat("medecin_actuel_carriere", jour=None)
    assert all(s.droits.pension is None and s.droits.capital_deces is None for s in r.calcules)
    assert "date" in r.motif_pension


def test_une_pension_minimum_sans_carriere_se_refuse():
    r, motif = _calculer("commercant_metropole", pension_minimum_mois=3_000.0)
    assert r is None and "pension projetée" in motif


def test_la_situation_actuelle_est_la_premiere_colonne_et_la_reference_des_ecarts():
    r = _resultat("medecin_actuel_carriere")
    assert r.actuel.statut == GERANT_MAJORITAIRE
    assert r.actuel.optimum.cout_remuneration == 150_000.0
    p = presenter_statuts_dirigeant(r)
    assert p.comparaison.scenarios[0].nom == "Situation actuelle : gérant majoritaire de SELARL"
    ecarts = next(l for l in p.comparaison.lignes if l.indicateur == "Écart avec la situation actuelle")
    assert ecarts.valeurs[0] == "Référence"
    assert any(k.libelle == "Écart avec la situation actuelle" for k in p.kpis)


def test_chaque_statut_a_sa_pension_son_capital_deces_et_son_invalidite():
    r = _resultat("medecin_actuel_carriere")
    for s in (r.actuel, *r.calcules):
        d = s.droits
        assert d.pension is not None and d.pension.age == (67, 0)
        assert d.capital_deces and d.invalidite_totale_mois
    assert _statut(r, PRESIDENT_SAS).droits.capital_deces < _statut(r, GERANT_MAJORITAIRE).droits.capital_deces


def test_l_epargne_retraite_maintient_la_pension_sous_le_plafond_de_deduction():
    r = _resultat("medecin_actuel_carriere")
    president = _statut(r, PRESIDENT_SAS)
    e = president.epargne
    assert e is not None and e.support == "PER individuel"
    assert e.rente_annuelle == round(
        r.actuel.droits.pension.brute_annuelle - president.droits.pension.brute_annuelle, 2
    )
    assert e.cout_net == round(e.versement_annuel - e.economie_impot)
    lignes = {l.indicateur: l for l in presenter_statuts_dirigeant(r).comparaison.lignes}
    assert "Capital constitué au départ en retraite" in lignes
    rente = next(l for i, l in lignes.items() if i.startswith("Rente servie par ce capital"))
    assert any(v and v.startswith(f"{int(e.rente_annuelle) // 1000}") for v in rente.valeurs)
    ei_ir = _statut(r, EI_IR)
    assert ei_ir.droits.pension.brute_annuelle >= r.actuel.droits.pension.brute_annuelle
    assert ei_ir.epargne is None
    (hypothese,) = [h for h in presenter_statuts_dirigeant(r).hypotheses if h.startswith("Épargne retraite")]
    assert "hypothèse de ce calcul" in hypothese and "cabinet" not in hypothese
    sans, _ = _calculer("medecin_actuel_carriere", rendement_epargne_pct=None)
    assert all(s.epargne is None for s in sans.calcules)
    assert any("rendement" in a for a in presenter_statuts_dirigeant(sans).avertissements)


def test_la_parite_avec_le_profil_1():
    r = _resultat("parite_profil_1")
    president = _statut(r, PRESIDENT_SAS)
    assert president.optimum.cout_remuneration == 0.0
    assert abs((president.optimum.revenu_disponible - r.actuel.optimum.revenu_disponible) - 48_546) < 100
    actuelle = r.actuel.droits.pension.nette_mois
    assert abs(actuelle - 8_387) < 100
    assert abs(president.droits.pension.nette_mois - 4_002) < 100
    assert abs((president.droits.pension.nette_mois - actuelle) - (-4_385)) < 100


def test_le_cout_actuel_qui_manque_ne_refuse_pas_la_comparaison():
    r = _resultat("commercant_metropole", statut_actuel=GERANT_MAJORITAIRE)
    assert r.actuel is None and r.calcules
    assert "coût de la rémunération actuelle" in r.motif_actuel
    p = presenter_statuts_dirigeant(r)
    assert any(a.startswith("Situation actuelle non chiffrée : ") for a in p.internes)


def test_seule_l_annee_qui_manque_se_nomme():
    r = _resultat("commercant_metropole", annee_naissance=1971)
    assert r.motif_pension == "l'année de début d'activité n'est pas saisie"
