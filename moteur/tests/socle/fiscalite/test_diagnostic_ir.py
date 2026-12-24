from datetime import date

import pytest

from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur
from calculateurs_charlie.boite_a_outils.comprehension import comprendre_phrase
from calculateurs_charlie.boite_a_outils.diagnostic_ir import calculer_depuis_parametres, lire_parametres
from calculateurs_charlie.boite_a_outils.preremplissage import preremplir
from calculateurs_charlie.fiscalite.diagnostic_ir import (
    Declaration,
    calculer_diagnostic,
    effet_versement_per,
    millesimes_diagnostic,
)
from calculateurs_charlie.fiscalite.quotient_familial import Composition, quotient_familial
from calculateurs_charlie.fiscalite.reductions_credits import Depenses, calculer_niches
from calculateurs_charlie.schemas.fiche_client import FicheClient

MARTINIQUE = "guadeloupe_martinique_reunion"


def _diag(**kw) -> Declaration:
    composition = kw.pop("composition", Composition(situation="celibataire"))
    return Declaration(annee_revenus=2025, composition=composition, **kw)


def test_les_parts_suivent_les_articles_194_et_195():
    def parts(**kw):
        return quotient_familial(Composition(**kw), 2025).parts

    assert parts(situation="celibataire") == 1
    assert parts(situation="couple", enfants=3) == 4
    assert parts(situation="celibataire", enfants=1, parent_isole=True) == 2
    assert parts(situation="celibataire", enfants_alternes=1, parent_isole=True) == 1.5
    assert parts(situation="veuf", enfants=1) == 2.5
    assert parts(situation="veuf") == 1
    assert parts(situation="couple", enfants=1, enfants_alternes=2) == 3.25
    assert parts(situation="celibataire", vivant_seul_enfant_eleve=True) == 1.5


def test_une_case_qui_ne_s_applique_pas_se_dit_et_ne_compte_pas():
    qf = quotient_familial(Composition(situation="couple", enfants=1, parent_isole=True), 2025)
    assert qf.parts == 2.5
    assert any("Case T non retenue" in r for r in qf.remarques)
    qf = quotient_familial(
        Composition(situation="celibataire", vivant_seul_enfant_eleve=True, declarants_invalides=1),
        2025,
    )
    assert qf.parts == 1.5
    assert any("ne se cumulent pas" in r for r in qf.remarques)


def test_un_millesime_non_ecrit_ne_s_extrapole_pas():
    assert quotient_familial(Composition(situation="couple"), 2026) is None
    assert 2026 not in millesimes_diagnostic()
    presentation, motif = calculer_depuis_parametres({"situation": "couple", "annee_revenus": 2026})
    assert presentation is None and "ne s'extrapole pas" in motif


# Revenus exceptionnels : art. 163-0 A du CGI.


def test_les_revenus_exceptionnels_passent_au_systeme_du_quotient():
    r = calculer_diagnostic(_diag(salaires_1=30_000, revenus_exceptionnels=40_000))
    assert r.revenu_net_imposable == 27_000
    assert r.droits.droits == 1_694
    assert r.droits_quotient == 10_040
    assert r.droits_simples == 11_734
    assert r.decote == 0
    assert r.impot_net == 11_734
    assert r.revenu_fiscal_reference == 67_000


def test_la_marge_avant_la_tranche_suivante():
    r = calculer_diagnostic(_diag(salaires_1=30_000))
    assert r.tmi_pct == 11
    assert r.marge_tranche_suivante == 29_579 - 27_000
    assert r.taux_suivant == 30


def test_la_marge_tient_compte_du_plafonnement_du_quotient():
    r = calculer_diagnostic(_diag(
        composition=Composition(situation="couple", enfants=2), autres_revenus=70_000,
    ))
    assert r.tmi_pct == 11
    assert r.taux_suivant == 30
    assert 1_000 < r.marge_tranche_suivante < 18_737


def test_un_versement_per_s_economise_au_moteur_complet():
    d = _diag(salaires_1=80_000, plafond_per=10_000)
    effet = effet_versement_per(d, 5_000)
    assert effet.deductible == 5_000
    assert effet.economie == 1_500
    assert effet.effort_net == 3_500
    effet = effet_versement_per(_diag(salaires_1=80_000, plafond_per=2_000), 5_000)
    assert effet.deductible == 2_000
    assert effet.economie == 600


def test_le_per_sans_plafond_se_deduit_et_se_signale():
    r = calculer_diagnostic(_diag(salaires_1=80_000, versements_per=5_000))
    assert r.per_deduit == 5_000
    assert any("sans plafond" in x for x in r.remarques)


def test_les_dons_au_dela_de_20_pourcent_se_reportent():
    n = calculer_niches(
        Depenses(dons=8_000), annee_revenus=2025, impot_apres_decote=5_000,
        revenu_imposable=27_000, revenu_net_global=27_000, couple=False,
    )
    assert n.dons_reportables == 8_000 - 5_400
    assert n.reductions == 3_564


def test_le_girardin_sous_le_plafond_propre_outre_mer_s_impute_en_entier():
    n = calculer_niches(
        Depenses(girardin_industriel=45_000), annee_revenus=2025, impot_apres_decote=80_000,
        revenu_imposable=250_000, revenu_net_global=250_000, couple=False,
    )
    assert n.reductions_imputees == 45_000
    assert n.perte_plafond_outre_mer == 0
    assert n.excedent_plafonnement == 45_000 * 0.44 - 18_000


def test_le_plafond_propre_outre_mer_se_calcule_et_la_perte_se_dit():
    def niches(**kw):
        return calculer_niches(
            Depenses(**kw), annee_revenus=2025, impot_apres_decote=500_000,
            revenu_imposable=600_000, revenu_net_global=600_000, couple=False,
        )
    n = niches(girardin_industriel=100_000, girardin_retrocession="66")
    assert n.reductions_imputees == 90_000
    assert n.perte_plafond_outre_mer == 10_000
    assert any("perdus" in x for x in n.remarques)
    n = niches(logement_social_outre_mer=60_000, girardin_industriel=20_000, outre_mer_logement=8_000)
    girardin = next(l for l in n.lignes if l.cle == "girardin_industriel")
    logement = next(l for l in n.lignes if l.cle == "outre_mer_logement")
    assert girardin.impute == 20_000
    assert logement.impute == 12_600 - 8_800
    assert n.perte_plafond_outre_mer == 8_000 - 3_800
    n = niches(girardin_industriel=80_000)
    assert n.reductions_imputees == 69_545
    assert n.gain_option_outre_mer == 0
    n = calculer_niches(
        Depenses(girardin_industriel=80_000), annee_revenus=2025, impot_apres_decote=500_000,
        revenu_imposable=900_000, revenu_net_global=900_000, couple=False,
    )
    assert n.gain_option_outre_mer == 80_000 - 69_545


def test_le_plafond_propre_ne_compte_que_l_impute_sur_l_impot():
    """BOFiP BOI-IR-RICI-80-20-20 § 50 : le report sur l'impôt se constate d'abord, le
    plafond porte sur ce qui s'impute l'année même."""
    n = calculer_niches(
        Depenses(girardin_industriel=100_000), annee_revenus=2025, impot_apres_decote=50_000,
        revenu_imposable=200_000, revenu_net_global=200_000, couple=False,
    )
    assert n.reductions_imputees == 50_000
    assert n.perte_plafond_outre_mer == 0


def test_la_csg_des_plus_values_au_bareme_se_deduit_l_annee_suivante():
    r = calculer_diagnostic(_diag(salaires_1=60_000, plus_values_mobilieres=30_000,
                                  option_bareme=True))
    assert r.csg_deductible_revenus_mobiliers == 0
    assert r.revenu_net_imposable == 54_000 + 30_000
    assert r.csg_deductible_annee_suivante == 2_040
    assert r.economie_csg_annee_suivante == 612
    r = calculer_diagnostic(_diag(salaires_1=60_000, plus_values_mobilieres=30_000))
    assert r.csg_deductible_annee_suivante == 0 and r.pfu == 3_840


def test_un_payeur_etranger_reporte_la_csg_a_l_annee_suivante():
    r = calculer_diagnostic(_diag(salaires_1=50_000, dividendes=10_000, option_bareme=True,
                                  revenus_mobiliers_sans_ps_a_la_source=True))
    assert r.csg_deductible_revenus_mobiliers == 0
    assert r.csg_deductible_annee_suivante == 680


def test_la_contribution_differentielle_annonce_son_acompte():
    r = calculer_diagnostic(_diag(dividendes=300_000))
    assert r.cdhr == 1_350
    assert r.cdhr_detail.decote == 18_750
    assert r.acompte_cdhr == 1_283
    presentation, _ = calculer_depuis_parametres(
        {"situation": "celibataire", "annee_revenus": 2025, "dividendes": 300_000}
    )
    texte = " ".join(presentation.lecture)
    assert "Contribution différentielle" in texte and "1er au 15 décembre 2025" in texte
    assert any(k.libelle == "Contribution différentielle" for k in presentation.kpis)


def test_le_revenu_de_reference_retire_l_abattement_des_dividendes():
    r = calculer_diagnostic(_diag(dividendes=1_000_000, option_bareme=True))
    assert r.revenu_fiscal_reference - r.revenu_reference_cdhr == 400_000


def test_la_marge_sous_les_plafonds_et_le_girardin_absorbable():
    presentation, motif = calculer_depuis_parametres({
        "situation": "couple", "enfants": 2, "domicile": MARTINIQUE, "annee_revenus": 2025,
        "salaires_1": 62_000, "salaires_2": 38_000, "girardin_industriel": 3_000, "dons": 500,
    })
    assert motif is None
    texte = " ".join(presentation.lecture).replace(" ", " ").replace(" ", " ")
    assert "16 680 €" in texte
    assert "3 814 € au plus" in texte


def test_seuls_la_situation_et_l_annee_sont_necessaires():
    presentation, motif = calculer_depuis_parametres({"situation": "celibataire", "annee_revenus": 2025})
    assert motif is None
    assert presentation.kpis[0].valeur.startswith("0")
    _, motif = calculer_depuis_parametres({"annee_revenus": 2025})
    assert "situation du foyer" in motif


def test_un_montant_negatif_vaut_zero_et_se_dit():
    lu = lire_parametres({"situation": "celibataire", "annee_revenus": 2025, "salaires_1": -5})
    assert lu.negatifs == ("salaires_1",)
    presentation, _ = calculer_depuis_parametres(
        {"situation": "celibataire", "annee_revenus": 2025, "salaires_1": -5}
    )
    assert any("négatifs" in a for a in presentation.avertissements)


@pytest.mark.parametrize("parametres", [
    {"situation": "couple", "enfants": 2, "enfants_alternes": 1, "domicile": MARTINIQUE,
     "annee_revenus": 2025, "salaires_1": 62_000, "salaires_2": 38_000, "dividendes": 4_000,
     "revenus_fonciers": 6_000, "pensions_enfants_majeurs": 3_000, "dons_aide": 300,
     "dons": 1_200, "emploi_domicile": 6_000, "frais_garde_1": 2_800, "enfants_lycee": 1,
     "girardin_industriel": 8_000, "fip_outre_mer_corse": 3_000, "prelevement_verse": 2_000,
     "versement_per_envisage": 4_000},
    {"situation": "celibataire", "domicile": MARTINIQUE, "annee_revenus": 2025,
     "salaires_1": 300_000, "girardin_industriel": 50_000, "fcpi_majore": 12_000},
    {"situation": "veuf", "enfants": 1, "annee_revenus": 2025, "pensions_1": 40_000,
     "naissance_1": 1950, "revenus_exceptionnels": 20_000, "option_bareme": True,
     "dividendes": 10_000, "plus_values_mobilieres": 15_000},
    {"situation": "celibataire", "domicile": MARTINIQUE, "annee_revenus": 2025,
     "salaires_1": 300_000, "girardin_industriel": 80_000, "logement_social_outre_mer": 60_000,
     "dividendes": 2_000_000},
    {"situation": "couple", "enfants": 1, "annee_revenus": 2025, "dividendes": 600_000,
     "option_plafond_revenu_outre_mer": True, "girardin_industriel": 10_000},
])
def test_la_presentation_s_imprime_sans_typographie_interdite(parametres):
    presentation, motif = calculer_depuis_parametres(parametres)
    assert motif is None
    textes = [k.libelle + k.valeur for k in presentation.kpis]
    textes += list(presentation.lecture) + list(presentation.hypotheses)
    textes += list(presentation.avertissements)
    for t in (presentation.tableau, *presentation.tableaux):
        textes += [t.titre, *t.colonnes, *(c for ligne in t.lignes for c in ligne)]
    for texte in textes:
        for interdit in ("\u2014", "\u2013", "\u00b7", "EUR"):
            assert interdit not in texte, texte


def test_le_tableau_du_bareme_s_additionne():
    presentation, _ = calculer_depuis_parametres({
        "situation": "couple", "enfants": 2, "annee_revenus": 2025, "salaires_1": 150_000,
    })
    bareme = next(t for t in presentation.tableaux if t.titre.startswith("Le barème"))

    def n(texte):
        return int(texte.replace(" ", "").replace(" €", "") or 0)

    *tranches, total = bareme.lignes
    assert sum(n(l[2]) for l in tranches) == n(total[2])


def test_la_phrase_d_exemple_se_route_et_se_lance():
    c = comprendre_phrase(info_calculateur("diagnostic_ir").exemple)
    assert c.calculateur == "diagnostic_ir"
    assert c.parametres["girardin_industriel"] == 8_000
    assert c.parametres["salaires_2"] == 38_000
    assert c.lancable


def _c(valeur, **extra):
    return {"valeur": valeur, "statut": "valide", **extra}


def test_le_diagnostic_se_preremplit_des_lignes_de_l_avis():
    fiche = FicheClient.model_validate(dict(
        personne_1={"date_naissance": _c("1958-04-02"), "code_postal": _c("97200")},
        personne_2={"prenoms": _c("Pierre"), "date_naissance": _c("1962-01-15")},
        situation_familiale={"situation_matrimoniale": _c("Marié(e)"), "personnes_a_charge": _c(1)},
        revenus={
            "annee_reference": _c(2025), "salaires_personne_1": _c(42_000.0),
            "salaires_personne_2": _c(31_000.0), "pensions_retraites": _c(18_000.0),
            "revenus_fonciers": _c(-4_000.0), "plafond_epargne_retraite": _c(7_000.0),
            "nombre_parts": _c(3.0), "reductions_credits_impot": _c(1_800.0),
        },
    ))
    p = preremplir(fiche, jour=date(2026, 10, 8))["diagnostic_ir"]
    valeurs = {k: v.valeur for k, v in p.valeurs.items()}
    assert valeurs["situation"] == "couple"
    assert valeurs["domicile"] == MARTINIQUE
    assert valeurs["salaires_1"] == 42_000 and valeurs["salaires_2"] == 31_000
    assert valeurs["pensions_1"] == 18_000
    assert valeurs["deficit_foncier"] == 4_000
    assert valeurs["plafond_per"] == 7_000
    assert valeurs["naissance_1"] == 1958
    assert "nombre_parts" not in valeurs
    assert "à ventiler" in p.non_repris["autres_reductions_plafonnees"]
    assert "3 parts" in p.non_repris["invalide_1"]
    champs = {ch.cle for ch in info_calculateur("diagnostic_ir").champs}
    assert set(valeurs) <= champs and set(p.non_repris) <= champs


def _fiche_versements_per(**revenus):
    return FicheClient.model_validate(dict(
        personne_1={"date_naissance": _c("1971-01-19")},
        personne_2={"prenoms": _c("Pierre"), "date_naissance": _c("1972-03-01")},
        situation_familiale={"situation_matrimoniale": _c("Marié(e)"), "personnes_a_charge": _c(1)},
        revenus={
            "annee_reference": _c(2025), "salaires_personne_1": _c(100_000.0),
            "salaires_personne_2": _c(88_000.0), "revenu_imposable": _c(157_200.0),
            "nombre_parts": _c(2.5), **revenus,
        },
    ))


def test_le_diagnostic_prerempli_reprend_les_versements_per_et_retrouve_l_avis():
    fiche = _fiche_versements_per(
        versements_per_personne_1=_c(12_000.0), plafond_epargne_retraite=_c(20_000.0),
    )
    p = preremplir(fiche, jour=date(2026, 10, 17))["diagnostic_ir"]
    valeurs = {k: v.valeur for k, v in p.valeurs.items()}
    assert valeurs["versements_per"] == 12_000
    assert valeurs["plafond_per"] == 32_000
    champs = {ch.cle for ch in info_calculateur("diagnostic_ir").champs}
    assert set(valeurs) <= champs
    lu = lire_parametres(valeurs)
    r = calculer_diagnostic(lu.declaration)
    assert r.revenu_net_imposable == 157_200
    assert r.droits.droits == pytest.approx(31_561, abs=1)
    assert r.tmi_pct == 30
    p = preremplir(fiche, jour=date(2026, 10, 17))["diagnostic_ir"]
    assert "versements_per" not in p.non_repris
    assert effet_versement_per(lu.declaration, 25_000).deductible == 20_000


def test_le_diagnostic_qui_ne_retrouve_pas_l_avis_le_dit():
    fiche = _fiche_versements_per()
    p = preremplir(fiche, jour=date(2026, 10, 17))["diagnostic_ir"]
    note = p.non_repris["versements_per"].replace("\u202f", " ").replace("\xa0", " ")
    assert note == (
        "les revenus de la fiche donnent 169 200 € de revenu net imposable, 12 000 € au-dessus "
        "de l'avis (157 200 €) : une charge déductible ou un revenu de l'avis n'est pas repris"
    )


def test_le_versement_annuel_du_per_que_l_avis_retrouve_se_reprend():
    def fiche(annuel):
        f = _fiche_versements_per(plafond_epargne_retraite=_c(20_000.0))
        brut = f.model_dump()
        brut["patrimoine_financier"] = [{"type": "per", "valeur": 90_000.0, "titulaire": "personne_1",
                                         "versement_annuel": annuel, "statut": "valide"}]
        return FicheClient.model_validate(brut)

    v = {k: x.valeur for k, x in preremplir(fiche(12_000.0), jour=date(2026, 10, 17))["diagnostic_ir"].valeurs.items()}
    assert v["versements_per"] == 12_000 and v["plafond_per"] == 32_000
    assert calculer_diagnostic(lire_parametres(v).declaration).tmi_pct == 30
    v = {k: x.valeur for k, x in preremplir(fiche(5_000.0), jour=date(2026, 10, 17))["diagnostic_ir"].valeurs.items()}
    assert "versements_per" not in v and v["plafond_per"] == 20_000


def test_le_veuf_se_preremplit_au_diagnostic():
    fiche = FicheClient.model_validate(dict(
        situation_familiale={"situation_matrimoniale": _c("Veuf(ve)"), "personnes_a_charge": _c(1)},
        revenus={"salaires_personne_1": _c(50_000.0)},
    ))
    p = preremplir(fiche, jour=date(2026, 10, 8))["diagnostic_ir"]
    assert p.valeurs["situation"].valeur == "veuf"
    assert "situation" not in p.non_repris


# Déficit foncier : la limite de l'article 156, I, 3° du CGI.


def test_le_deficit_foncier_ne_s_impute_pas_sans_limite():
    r = calculer_diagnostic(_diag(salaires_1=100_000, deficit_foncier=50_000))
    assert r.revenu_net_imposable == 90_000 - 21_400
    assert any("28 600" in m and "dix années suivantes" in m for m in r.remarques)
    assert any("sans dépenses de rénovation" in m for m in r.remarques)


def test_le_deficit_foncier_suit_les_depenses_de_renovation_saisies():
    r = calculer_diagnostic(_diag(salaires_1=100_000, deficit_foncier=50_000,
                                  depenses_renovation_energetique=0.0))
    assert r.revenu_net_imposable == 90_000 - 10_700
    assert any("39 300" in m for m in r.remarques)
    r = calculer_diagnostic(_diag(salaires_1=100_000, deficit_foncier=50_000,
                                  depenses_renovation_energetique=4_000.0))
    assert r.revenu_net_imposable == 90_000 - 14_700
    r = calculer_diagnostic(_diag(salaires_1=100_000, deficit_foncier=8_000,
                                  depenses_renovation_energetique=0.0))
    assert r.revenu_net_imposable == 82_000 and r.remarques == ()


def test_le_champ_des_depenses_de_renovation_passe_par_le_formulaire():
    lu = lire_parametres({"annee_revenus": 2025, "situation": "celibataire",
                          "salaires_1": 100_000.0, "deficit_foncier": 50_000.0,
                          "depenses_renovation_energetique": 0.0})
    assert lu.declaration.depenses_renovation_energetique == 0.0
    assert calculer_diagnostic(lu.declaration).revenu_net_imposable == 79_300
    vide = lire_parametres({"annee_revenus": 2025, "situation": "celibataire",
                            "salaires_1": 100_000.0, "deficit_foncier": 15_000.0})
    assert vide.declaration.depenses_renovation_energetique is None


def test_les_loyers_bruts_au_micro_foncier_perdent_leur_abattement():
    r = calculer_diagnostic(_diag(salaires_1=50_000, loyers_micro_foncier=8_100))
    ligne = next(l for l in r.revenus if l.libelle == "Loyers au micro-foncier")
    assert (ligne.brut, ligne.deduction, ligne.net) == (8_100, 2_430, 5_670)
    assert r.revenu_net_imposable == 45_000 + 5_670
    r = calculer_diagnostic(_diag(salaires_1=50_000, loyers_micro_foncier=16_000))
    assert any("le régime réel s'impose" in m for m in r.remarques)


def test_le_diagnostic_pose_les_loyers_bruts_au_micro_foncier_hors_de_l_avis():
    base = dict(
        situation_familiale={"situation_matrimoniale": _c("Célibataire")},
        patrimoine_immobilier=[{"nature": "locatif", "revenus_locatifs_annuels": 8_100.0}],
    )
    fiche = FicheClient.model_validate({**base, "revenus": {"revenus_fonciers": _c(8_100.0)}})
    p = preremplir(fiche, jour=date(2026, 10, 8))["diagnostic_ir"]
    assert "revenus_fonciers" not in p.valeurs
    assert p.valeurs["loyers_micro_foncier"].valeur == 8_100.0
    avis = _c(5_670.0, preuve={"origine": "avis d'imposition"})
    fiche = FicheClient.model_validate({**base, "revenus": {"revenus_fonciers": avis}})
    p = preremplir(fiche, jour=date(2026, 10, 8))["diagnostic_ir"]
    assert p.valeurs["revenus_fonciers"].valeur == 5_670.0
    assert "loyers_micro_foncier" not in p.valeurs
    fiche = FicheClient.model_validate({"revenus": {"revenus_fonciers": _c(8_100.0)}})
    p = preremplir(fiche, jour=date(2026, 10, 8))["diagnostic_ir"]
    assert "revenus_fonciers" not in p.valeurs
    assert "nets de charges" in p.non_repris["revenus_fonciers"]
