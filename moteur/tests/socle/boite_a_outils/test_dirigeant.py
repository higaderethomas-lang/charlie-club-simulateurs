import json

import pytest
from cas_dirigeant import CAS, FICHIER, evaluateur_rejoue

from calculateurs_charlie.boite_a_outils.dirigeant import (
    ANNEES_DU_MOTEUR,
    AS_NET,
    GERANT_MAJORITAIRE,
    PRESIDENT_SAS,
    MoteurSocialIndisponible,
    calculer_remuneration_dirigeant,
    millesimes_dirigeant,
)


def _calculer(nom: str, **plus):
    return calculer_remuneration_dirigeant(**{**CAS[nom], **plus}, evaluateur=evaluateur_rejoue())


def _resultat(nom: str, **plus):
    resultat, motif = _calculer(nom, **plus)
    assert motif is None, motif
    return resultat


def test_un_president_de_sas_refait_a_la_main():
    s = _resultat("president_metropole").scenario
    assert s.remuneration_nette == 56_333.51
    assert s.cotisations == round(100_000 - 56_333.51, 2)
    assert s.revenu_imposable_activite == 53_406.78
    assert s.impot_revenu_remuneration == 3_323.0
    assert s.resultat_avant_is == 50_000.0
    assert s.impot_societes == 8_250.0
    assert s.resultat_net == 41_750.0
    assert s.dividendes == 41_750.0
    assert s.prelevements_sociaux_dividendes == 7_765.5
    assert s.impot_dividendes == 5_344.0
    assert s.mis_en_reserve == 0.0
    assert s.revenu_disponible == 81_651.01
    assert s.prelevements_totaux == round(43_666.49 + 8_250 + 7_765.5 + 5_344 + 3_323, 2)


def test_ce_que_le_resultat_devient_se_retrouve_a_l_euro():
    for nom in (
        "president_metropole", "president_moitie_en_reserve", "gerant_metropole", "gerant_petit_capital",
        "gerant_martinique_80k", "gerant_martinique_dividende", "gerant_martinique_sans_remuneration",
    ):
        r = _resultat(nom)
        for s in (r.scenario, r.optimum, *r.grille):
            total = s.revenu_disponible + s.mis_en_reserve + s.prelevements_totaux
            assert total == pytest.approx(r.resultat_avant_remuneration, abs=0.05), (nom, s.cout_remuneration)


def test_outre_mer_le_president_cotise_pareil_et_paie_moins_d_impot():
    metropole = _resultat("president_metropole").scenario
    martinique = _resultat("president_martinique").scenario
    assert martinique.cotisations == metropole.cotisations
    assert martinique.remuneration_nette == metropole.remuneration_nette
    assert martinique.impot_revenu_remuneration == 1_896.0
    assert martinique.revenu_disponible == 83_078.01


def test_sans_remuneration_le_president_ne_cotise_pas_et_vit_du_dividende():
    s = _resultat("president_sans_remuneration").scenario
    assert s.cotisations == 0.0 and s.remuneration_nette == 0.0
    assert s.impot_revenu_remuneration == 0.0
    assert s.impot_societes == 33_250.0
    assert s.dividendes == 116_750.0
    assert s.revenu_disponible == round(116_750 * (1 - 0.314), 2)


def test_la_part_non_distribuee_reste_en_reserve():
    s = _resultat("president_moitie_en_reserve").scenario
    assert s.dividendes == round(s.resultat_net / 2, 2)
    assert s.mis_en_reserve == round(s.resultat_net - s.dividendes, 2)


def test_les_autres_revenus_du_foyer_font_monter_l_impot_de_la_remuneration():
    seul = _resultat("president_metropole").scenario
    avec = _resultat("president_avec_autres_revenus").scenario
    assert avec.remuneration_nette == seul.remuneration_nette
    assert avec.impot_revenu_remuneration > seul.impot_revenu_remuneration
    assert avec.revenu_disponible == 71_945.01


def test_une_remuneration_infime_est_refusee_et_le_motif_le_dit():
    resultat, motif = _calculer("president_remuneration_infime")
    assert resultat is None
    assert "trop faible" in motif and "zéro" in motif


def test_le_dividende_du_gerant_au_dela_de_dix_pour_cent_supporte_des_cotisations():
    r = _resultat("gerant_metropole")
    s = r.scenario
    assert r.seuil_dividendes_tns == 5_000.0
    assert s.dividendes == 56_750.0
    assert s.dividendes_soumis_cotisations == 51_750.0
    assert s.prelevements_sociaux_dividendes == 930.0
    assert s.impot_dividendes == 7_264.0
    assert s.cotisations > 25_120.0


def test_un_petit_capital_soumet_presque_tout_le_dividende_aux_cotisations():
    grand = _resultat("gerant_metropole").scenario
    petit = _resultat("gerant_petit_capital").scenario
    assert petit.dividendes_soumis_cotisations == petit.dividendes - 100.0
    assert petit.cotisations > grand.cotisations
    assert petit.revenu_disponible < grand.revenu_disponible


def test_l_artisan_cotise_un_peu_plus_que_le_commercant():
    assert _resultat("gerant_artisan").scenario.cotisations > _resultat("gerant_metropole").scenario.cotisations


def test_sans_remuneration_le_gerant_doit_encore_des_cotisations():
    s = _resultat("gerant_sans_remuneration").scenario
    assert s.cotisations > 0
    assert s.remuneration_nette == -s.cotisations


_EXO_AU_PASS = 47_100 * 0.3967 / 2


@pytest.mark.parametrize(
    "nom, assiette, base_urssaf, exoneration",
    [
        ("gerant_martinique_30k", 22_200, 11_012, 4_403.37),
        ("gerant_martinique_80k", 59_200, 27_056, 9_342.28),
        ("gerant_martinique_120k", 88_800, 36_415, 5_742.23),
    ],
)
def test_le_gerant_etabli_en_martinique_refait_a_la_main(nom, assiette, base_urssaf, exoneration):
    r = _resultat(nom)
    s, e = r.scenario, r.exoneration_outre_mer
    assert e.revenu_activite == assiette
    assert e.total == pytest.approx(exoneration, abs=0.01)
    assert s.exoneration_outre_mer == e.total
    assert s.cotisations == pytest.approx(base_urssaf - exoneration, abs=0.01)
    assert s.remuneration_nette == pytest.approx(s.cout_remuneration - s.cotisations, abs=0.01)
    imposable = s.remuneration_nette + assiette * 0.029 - e.csg_crds_non_deductible
    assert s.revenu_imposable_activite == pytest.approx(imposable * 0.9, abs=1.0)
    assert s.dividendes == 0.0 and s.mis_en_reserve == s.resultat_net


def test_le_gerant_de_trente_mille_euros_refait_jusqu_au_revenu_disponible():
    s = _resultat("gerant_martinique_30k").scenario
    assert s.remuneration_nette == 23_391.37
    assert s.revenu_imposable_activite == 21_342.12
    assert s.impot_revenu_remuneration == 0.0
    assert s.revenu_disponible == 23_391.37


def test_la_troisieme_annee_l_exoneration_monte_a_soixante_quinze_pour_cent():
    quatrieme = _resultat("gerant_martinique_80k")
    troisieme = _resultat("gerant_martinique_troisieme_annee")
    assert troisieme.anciennete_activite == "troisieme_annee"
    assert troisieme.exoneration_outre_mer.total == pytest.approx(47_100 * 0.3967 * 0.75, abs=0.01)
    assert troisieme.scenario.cotisations == pytest.approx(27_056 - 14_013.43, abs=0.01)
    assert troisieme.scenario.revenu_disponible > quatrieme.scenario.revenu_disponible


def test_le_dividende_au_dela_de_dix_pour_cent_entre_dans_le_revenu_d_activite():
    r = _resultat("gerant_martinique_dividende")
    s, e = r.scenario, r.exoneration_outre_mer
    assert s.dividendes_soumis_cotisations == 51_750.0
    assert e.revenu_activite == 97_495.0
    assert e.total == pytest.approx(_EXO_AU_PASS * (117_750 - 97_495) / 47_100, abs=0.01)
    assert s.cotisations == pytest.approx(39_164 - 4_017.58, abs=0.01)
    assert s.revenu_disponible == 92_718.58
    assert s.revenu_disponible > _resultat("gerant_metropole").scenario.revenu_disponible


def test_sans_remuneration_le_gerant_etabli_en_martinique_cotise_sur_son_dividende():
    s = _resultat("gerant_martinique_sans_remuneration").scenario
    assert s.exoneration_outre_mer == pytest.approx(6_953.16, abs=0.01)
    assert s.cotisations == pytest.approx(34_484 - 6_953.16, abs=0.01)


def test_le_gerant_metropolitain_ne_change_pas():
    r = _resultat("gerant_metropole")
    assert r.exoneration_outre_mer is None and r.anciennete_activite is None
    assert r.scenario.exoneration_outre_mer == 0.0
    assert r.scenario.revenu_disponible == 88_920.0


@pytest.mark.parametrize(
    "plus, mot",
    [
        ({"domicile": "guyane_mayotte"}, "Mayotte"),
        ({"anciennete_activite": "deux_premieres_annees"}, "L756-3"),
        ({"anciennete_activite": "cinquieme"}, "troisième année"),
    ],
)
def test_ce_que_l_outre_mer_ne_calcule_pas_est_dit(plus, mot):
    resultat, motif = _calculer("gerant_martinique_80k", **plus)
    assert resultat is None and mot in motif


def test_la_presentation_dit_l_exoneration_et_ses_textes():
    p = _presentation("gerant_martinique_120k")
    assert p.lecture[1].startswith("Établi outre-mer, le gérant est exonéré de 5")
    assert "dégressive" in p.lecture[1]
    assert any("L756-4" in h and "ne calcule" in h for h in p.hypotheses)
    assert not any("de zone" in h for h in p.hypotheses)
    lignes = dict(p.tableau.lignes)
    assert "Exonération d'outre-mer, déjà déduite" in lignes
    metropole = _presentation("gerant_metropole")
    assert not any(l.startswith("Établi outre-mer") for l in metropole.lecture)


def test_sans_la_base_du_seuil_le_gerant_n_est_pas_calcule():
    resultat, motif = _calculer("gerant_metropole", base_dividendes=None)
    assert resultat is None and "comptes courants" in motif


def test_l_optimum_est_le_meilleur_partage_de_la_grille():
    for nom in ("president_metropole", "gerant_metropole"):
        r = _resultat(nom)
        assert r.optimum.revenu_disponible >= r.scenario.revenu_disponible
        assert r.optimum.revenu_disponible == max(s.revenu_disponible for s in (*r.grille, r.optimum))
        assert 0.0 <= r.optimum.cout_remuneration <= r.resultat_avant_remuneration


def test_la_grille_va_de_zero_au_resultat_par_pas_de_cinq_pour_cent():
    r = _resultat("gerant_metropole")
    couts = [s.cout_remuneration for s in r.grille]
    assert couts[0] == 0.0 and couts[-1] == 150_000.0
    assert len(couts) == 21
    assert couts == sorted(couts)


def test_un_partage_que_le_moteur_ne_sait_pas_evaluer_sort_de_la_grille():
    rejoue = evaluateur_rejoue()

    def muet_sur_un_point(demandes):
        reponses = rejoue(demandes)
        return [
            {"valeurs": {**r["valeurs"], AS_NET: None}, "manquantes": r["manquantes"]}
            if d["situation"].get("assimilé salarié . rémunération . totale") == "7500.00 €/an"
            else r
            for d, r in zip(demandes, reponses)
        ]

    r, motif = calculer_remuneration_dirigeant(**CAS["president_metropole"], evaluateur=muet_sur_un_point)
    assert motif is None
    assert 7_500.0 not in [s.cout_remuneration for s in r.grille]
    assert len(r.grille) == 20


def test_les_hypotheses_du_moteur_sont_rendues():
    hypotheses = _resultat("president_metropole").hypotheses_moteur
    assert "établissement . taux ATMP . taux collectif" in hypotheses
    assert "assimilé salarié . cotisations . prévoyances . santé . montant" in hypotheses


def test_un_millesime_que_tous_les_baremes_ne_connaissent_pas_est_refuse():
    assert millesimes_dirigeant() == (2025, 2026)
    assert set(millesimes_dirigeant()) <= set(ANNEES_DU_MOTEUR)
    resultat, motif = _calculer("president_metropole", annee=2027)
    assert resultat is None
    assert "2027" in motif and "2026" in motif


@pytest.mark.parametrize(
    "plus, mot",
    [
        ({"statut": "auto_entrepreneur"}, "statut"),
        ({"resultat_avant_remuneration": 0}, "résultat"),
        ({"cout_remuneration": None}, "coût"),
        ({"cout_remuneration": 200_000.0}, "déficit"),
        ({"nombre_parts": None}, "foyer"),
        ({"part_distribuee_pct": 120.0}, "pourcentage"),
        ({"activite": "agricole"}, "activité"),
    ],
)
def test_ce_qui_manque_est_nomme(plus, mot):
    resultat, motif = _calculer("president_metropole", **plus)
    assert resultat is None and mot in motif


def test_un_moteur_qui_rend_trop_peu_de_reponses_est_dit_indisponible():
    with pytest.raises(MoteurSocialIndisponible):
        calculer_remuneration_dirigeant(**CAS["president_metropole"], evaluateur=lambda demandes: [])


def test_les_reponses_enregistrees_disent_leurs_versions():
    contenu = json.loads(FICHIER.read_text(encoding="utf-8"))
    assert set(contenu["versions"]) == {"publicodes", "modele-as", "modele-ti"}
    assert len(contenu["reponses"]) > 300


def test_les_deux_statuts_sont_couverts():
    assert {c["statut"] for c in CAS.values()} == {PRESIDENT_SAS, GERANT_MAJORITAIRE}


def _presentation(nom: str):
    from calculateurs_charlie.boite_a_outils.presentation import presenter_remuneration_dirigeant

    return presenter_remuneration_dirigeant(_resultat(nom))


def test_toute_hypothese_du_moteur_a_sa_phrase():
    from calculateurs_charlie.boite_a_outils.presentation import HYPOTHESES_DU_MOTEUR

    for nom in CAS:
        resultat, _ = _calculer(nom)
        if resultat is None:
            continue
        inconnues = set(resultat.hypotheses_moteur) - set(HYPOTHESES_DU_MOTEUR[resultat.statut])
        assert inconnues == set(), (nom, inconnues)


def test_la_presentation_dit_le_revenu_disponible_et_le_meilleur_partage():
    p = _presentation("president_metropole")
    libelles = [k.libelle for k in p.kpis]
    assert libelles[0] == "Revenu disponible du dirigeant"
    assert "meilleur partage" in libelles[2]
    assert any("81" in k.valeur for k in p.kpis[:1])
    assert p.tableau.lignes[-1][0] == "Revenu disponible du dirigeant"
    assert len(p.tableaux[0].lignes) == 21
    assert p.tableaux[0].colonnes[-1] == "Revenu disponible"
    assert len(p.tableaux[0].colonnes) == 5
    assert all(len(ligne) == 5 for ligne in p.tableaux[0].lignes)


def test_la_presentation_dit_ses_hypotheses_sans_nom_de_regle():
    for nom in ("president_metropole", "gerant_metropole"):
        p = _presentation(nom)
        texte = " ".join(p.hypotheses)
        assert "moteur public de l'URSSAF" in texte
        assert "ne chiffre pas les droits" in texte
        assert " . " not in texte


def test_le_gerant_lit_la_part_du_dividende_soumise_a_cotisations():
    p = _presentation("gerant_metropole")
    assert any("supportent des cotisations sociales" in phrase for phrase in p.lecture)


def test_sans_remuneration_le_gerant_est_prevenu():
    p = _presentation("gerant_sans_remuneration")
    assert any("cotisations minimales" in a for a in p.avertissements)


def test_la_presentation_respecte_la_typographie():
    bannis = {chr(0x2014), chr(0x2013), chr(0xB7)}
    for nom in ("president_metropole", "gerant_metropole", "gerant_sans_remuneration"):
        p = _presentation(nom)
        texte = " ".join((*p.lecture, *p.hypotheses, *p.avertissements, *(k.libelle for k in p.kpis)))
        assert not (bannis & set(texte)), nom


def test_une_phrase_libre_trouve_le_calculateur_et_ses_champs():
    from calculateurs_charlie.boite_a_outils.comprehension import comprendre_phrase

    compris = comprendre_phrase(
        "Président de SAS, 150 000 EUR de résultat, 100 000 EUR de rémunération, "
        "couple, deux enfants : rémunération ou dividendes ?"
    )
    assert compris.calculateur == "remuneration_dirigeant"
    assert compris.parametres["statut"] == "president_sas"
    assert compris.parametres["resultat_avant_remuneration"] == 150_000
    assert compris.parametres["cout_remuneration"] == 100_000
    assert compris.parametres["situation"] == "couple"
    assert compris.parametres["annee"] == 2026


def test_les_demandes_envoyees_au_moteur_ont_la_forme_attendue():
    vues: list[dict] = []
    rejoue = evaluateur_rejoue()

    def espion(demandes):
        vues.extend(demandes)
        return rejoue(demandes)

    calculer_remuneration_dirigeant(**CAS["president_metropole"], evaluateur=espion)
    president = next(d for d in vues if d["situation"].get("assimilé salarié . rémunération . totale") == "100000.00 €/an")
    assert president == {
        "modele": "assimile_salarie",
        "situation": {"assimilé salarié . rémunération . totale": "100000.00 €/an", "date": "01/01/2025"},
        "sorties": [
            "assimilé salarié . rémunération . nette . à payer avant impôt",
            "assimilé salarié . rémunération . nette . imposable",
            "assimilé salarié . cotisations . employeur",
            "assimilé salarié . cotisations . salarié",
        ],
    }
    vues.clear()
    calculer_remuneration_dirigeant(**CAS["gerant_metropole"], evaluateur=espion)
    gerant = next(d for d in vues if d["situation"].get("indépendant . rémunération . brute") == "80000.00 €/an")
    assert gerant == {
        "modele": "independant",
        "situation": {
            "entreprise . imposition": "'IS'",
            "entreprise . activité": "'commerciale'",
            "indépendant . rémunération . brute": "80000.00 €/an",
            "date": "01/01/2025",
            "indépendant . dividendes . soumis à prélèvements sociaux": "5000.00 €/an",
            "indépendant . dividendes . soumis à cotisations sociales": "51750.00 €/an",
        },
        "sorties": [
            "indépendant . rémunération . nette",
            "indépendant . revenu professionnel",
            "indépendant . cotisations et contributions",
        ],
    }


def test_la_demande_du_gerant_etabli_en_martinique_a_la_forme_attendue():
    vues: list[dict] = []
    rejoue = evaluateur_rejoue()

    def espion(demandes):
        vues.extend(demandes)
        return rejoue(demandes)

    calculer_remuneration_dirigeant(**CAS["gerant_martinique_80k"], evaluateur=espion)
    gerant = next(d for d in vues if d["situation"].get("indépendant . rémunération . brute") == "80000.00 €/an")
    assert gerant == {
        "modele": "independant",
        "situation": {
            "entreprise . imposition": "'IS'",
            "entreprise . activité": "'commerciale'",
            "indépendant . rémunération . brute": "80000.00 €/an",
            "date": "01/01/2025",
            "établissement . commune . département": "'Martinique'",
        },
        "sorties": [
            "indépendant . rémunération . nette",
            "indépendant . revenu professionnel",
            "indépendant . cotisations et contributions",
            "indépendant . cotisations et contributions . assiette sociale",
        ],
    }


def test_les_cotisations_du_dividende_se_disent_comprises_et_la_colonne_s_explique():
    p = _presentation("gerant_metropole")
    assert any("sont comprises dans les" in phrase for phrase in p.lecture)
    assert any("celles dues sur la part du dividende" in a for a in p.avertissements)
    president = _presentation("president_metropole")
    assert not any("celles dues sur la part du dividende" in a for a in president.avertissements)


def test_les_trimestres_minimum_retiennent_un_partage_qui_les_valide():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_remuneration_dirigeant

    r = _resultat("gerant_quatre_trimestres")
    assert r.trimestres_minimum == 4 and r.trimestres_optimum >= 4
    assert r.optimum.cout_remuneration > 0
    lecture = " ".join(presenter_remuneration_dirigeant(r).lecture)
    assert "respectent les contraintes saisies" in lecture
    assert "4 trimestres de retraite" in lecture
    libre, _ = _calculer("gerant_quatre_trimestres", trimestres_minimum=None)
    assert libre.optimum_libre is None and not libre.contraint


def test_la_reserve_et_la_remuneration_minimum_bornent_le_meilleur_partage():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_remuneration_dirigeant

    r = _resultat("president_reserve_et_remuneration")
    assert r.optimum.mis_en_reserve >= 30_000 - 0.01
    assert r.optimum.cout_remuneration >= 40_000
    assert r.optimum_libre is not None
    assert r.optimum_libre.revenu_disponible > r.optimum.revenu_disponible
    p = presenter_remuneration_dirigeant(r)
    assert any("Sans les contraintes saisies" in l for l in p.lecture)
    assert any("Réserve minimum" in h for h in p.hypotheses)


def test_une_contrainte_impossible_ou_incoherente_se_refuse_en_le_disant():
    r, motif = _calculer("president_reserve_et_remuneration", reserve_minimum=200_000.0)
    assert r is None and "contraintes" in motif
    r, motif = _calculer("president_metropole", trimestres_minimum=6)
    assert r is None and "trimestres" in motif
    r, motif = _calculer("president_metropole", remuneration_minimum=200_000.0)
    assert r is None and "dépasse le résultat" in motif
    r, motif = _calculer("gerant_martinique_sans_remuneration", trimestres_minimum=4)
    assert r is None and "outre-mer" in motif
