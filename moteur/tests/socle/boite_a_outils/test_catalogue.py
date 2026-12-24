import re

from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS, cles_calculateurs, info_calculateur


def test_les_cles_sont_uniques_et_en_snake_case():
    cles = cles_calculateurs()
    assert len(cles) == len(set(cles))
    for cle in cles:
        assert re.fullmatch(r"[a-z][a-z0-9_]*", cle), cle


def test_une_cle_inconnue_se_refuse_sans_se_corriger():
    assert info_calculateur("retraite") is None
    assert info_calculateur("IMPOT_REVENU") is None
    assert info_calculateur(None) is None


def test_chaque_carte_a_ses_trois_textes():
    for c in CALCULATEURS:
        assert c.nom and c.description and c.exemple, c.cle


def test_les_textes_disent_calculateur():
    for c in CALCULATEURS:
        for texte in (c.nom, c.description, c.exemple):
            assert "simulateur" not in texte.lower(), c.cle


def test_typographie_des_textes_d_ecran():
    for c in CALCULATEURS:
        for texte in (c.nom, c.description, c.exemple):
            for interdit in ("\u2014", "\u2013", "\u00b7"):
                assert interdit not in texte, (c.cle, interdit)


def test_chaque_calculateur_declare_ses_champs_et_leurs_genres():
    genres = {"nombre", "entier", "booleen", "choix"}
    for c in CALCULATEURS:
        assert c.champs, c.cle
        cles = [ch.cle for ch in c.champs]
        assert len(cles) == len(set(cles)), c.cle
        for ch in c.champs:
            assert ch.genre in genres, (c.cle, ch.cle)
            if ch.genre == "choix":
                assert ch.choix, (c.cle, ch.cle)
            else:
                assert ch.choix == (), (c.cle, ch.cle)
            assert re.fullmatch(r"[a-z][a-z0-9_]*", ch.cle), (c.cle, ch.cle)
            assert "simulateur" not in ch.libelle.lower()
            for interdit in ("\u2014", "\u2013", "\u00b7"):
                assert interdit not in ch.libelle


def test_la_liste_des_calculateurs_est_complete():
    assert set(cles_calculateurs()) == {
        "impot_revenu",
        "budget",
        "projection_patrimoine",
        "capacite_acquisition",
        "investissement_locatif",
        "societe_civile",
        "per_deduction",
        "rachat_assurance_vie",
        "flat_tax_vs_bareme",
        "plus_value_immobiliere",
        "frais_notaire",
        "credit",
        "epargne",
        "donation",
        "succession",
        "ifi",
        "revenus_fonciers",
        "lmnp",
        "demembrement",
        "droit_partage",
        "cession_titres",
        "tableau_amortissement",
        "rente_retraite",
        "rente_viagere",
        "remuneration_dirigeant",
        "comparaison_statuts_dirigeant",
        "comparaison_enveloppes",
        "assurance_vie",
        "per_sortie",
        "diagnostic_ir",
        "diagnostic_succession",
        "diagnostic_retraite",
        "rachat_trimestres",
        "diagnostic_prevoyance",
        "pret_relais",
        "lissage_prets",
    }


def test_deux_calculateurs_ne_portent_pas_un_nom_ambigu():
    noms = [info_calculateur(c).nom for c in cles_calculateurs()]
    assert len(set(noms)) == len(noms)
    assert not any("flat tax" in n.lower() for n in noms)
    ir = [n for n in noms if n.startswith("Impôt sur le revenu")]
    assert ir == ["Impôt sur le revenu : calcul rapide", "Impôt sur le revenu : diagnostic complet"]


def test_un_regime_locatif_n_a_qu_un_nom():
    from calculateurs_charlie.boite_a_outils.investissement_locatif import LIBELLE_COURT, LIBELLE_REGIME

    assert LIBELLE_COURT is LIBELLE_REGIME


def test_la_rente_viagere_ne_montre_que_les_champs_du_sens_et_du_foyer():
    from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS

    (rente,) = [c for c in CALCULATEURS if c.cle == "rente_viagere"]
    champs = {c.cle: c for c in rente.champs}
    assert champs["rente_annuelle"].sauf == ("sens", "capital_necessaire")
    assert champs["capital"].sauf == ("sens", "capital_necessaire")
    assert champs["rente_visee"].si == ("sens", "capital_necessaire")
    assert champs["age_conjoint_entree_jouissance"].sauf == ("situation", "celibataire")


def test_la_rente_viagere_tait_tout_le_bloc_reversion_pour_un_celibataire():
    from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS

    (rente,) = [c for c in CALCULATEURS if c.cle == "rente_viagere"]
    reversion = [c for c in rente.champs if c.groupe == "Réversion"]
    assert len(reversion) == 6
    assert all(c.sauf == ("situation", "celibataire") for c in reversion)


def test_les_essentiels_portent_les_conditions_de_lancement():
    from calculateurs_charlie.boite_a_outils.catalogue import ESSENTIELS_DU_CALCULATEUR, essentiels
    from calculateurs_charlie.boite_a_outils.comprehension import conditions_de_lancement

    for c in CALCULATEURS:
        cles = {ch.cle for ch in c.champs}
        montres = essentiels(c.cle)
        if len(c.champs) > 15:
            assert montres, c.cle
        assert set(montres) <= cles, (c.cle, set(montres) - cles)
        assert len(montres) == len(set(montres)), c.cle
        if montres:
            assert len(montres) < len(c.champs), c.cle
            for groupe in conditions_de_lancement(c.cle):
                assert groupe[0] in montres, (c.cle, groupe[0])
    assert set(ESSENTIELS_DU_CALCULATEUR) <= set(cles_calculateurs())
