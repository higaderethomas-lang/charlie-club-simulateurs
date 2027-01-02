from datetime import date

from calculateurs_charlie.prevoyance import collectif as C
from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.prevoyance.diagnostic import diagnostiquer

JOUR = date(2026, 11, 1)


def _cadre(**autres):
    base = dict(
        statut="salarie", jour=JOUR, annee_naissance=1974, anciennete_ans=29,
        revenu_net_annuel=180_320, revenu_brut_annuel=230_000, situation_couple="marie",
        revenu_net_conjoint=85_140, annee_naissance_conjoint=1976, enfants_a_charge=2,
        age_plus_jeune_enfant=18, age_aine_enfant=22,
    )
    base.update(autres)
    return diagnostiquer(**base)


def test_les_tranches_du_salaire_se_prennent_sur_le_plafond():
    plafond = P.pass_annuel(2026)
    assert C.assiette(230_000, "TA+TB", 2026) == 4 * plafond
    assert C.assiette(230_000, "TA", 2026) == plafond
    assert C.assiette(230_000, "TA+TB+TC", 2026) == 230_000
    assert C.assiette(110_000, None, 2026) == 110_000
    assert C.assiette(None, "TA", 2026) is None
    for texte, code in (("TA+TB", "TA+TB"), ("tranches A et B", "TA+TB"), ("T1 + T2", "TA+TB+TC"),
                        ("salaire brut", "TA+TB+TC"), ("Tranche A", "TA"), ("rien", None)):
        assert C.normaliser_assiette(texte) == code, texte


def test_le_niveau_d_invalidite_se_lit_au_libelle():
    attendus = {
        "Invalidité 1re catégorie": "66", "Invalidité 2e catégorie": "100",
        "Invalidité 3e catégorie": "ptia", "PTIA": "ptia", "Invalidité > 33 %": "33",
        "Invalidité partielle": "33", "Rente d'invalidité": "100",
    }
    for libelle, seuil in attendus.items():
        assert C.seuil_du_libelle(libelle) == seuil, libelle
    assert C.seuil_du_libelle("Invalidité", 66) == "66"
    assert C.par_seuil({"33": 30_000, "100": 90_000}) == {"33": 30_000, "66": 30_000, "100": 90_000, "ptia": 90_000}


def test_le_capital_deces_collectif_vaut_le_pourcentage_des_tranches_a_et_b():
    r = _cadre(collectif_capital_deces_pct=300, collectif_assiette="TA+TB", capital_deces_contrats=500_000)
    capitaux = {c.libelle: c.montant for c in r.deces.capitaux}
    assert capitaux["Capitaux décès des contrats collectifs"] == 576_720.0
    assert capitaux["Capital décès de la sécurité sociale"] == 4_009.0
    assert r.deces.capitaux_total == 4_009 + 576_720 + 500_000


def test_un_pourcentage_sans_salaire_ne_chiffre_rien_et_se_dit():
    r = _cadre(revenu_brut_annuel=None, collectif_capital_deces_pct=300)
    assert all("collectifs" not in c.libelle for c in r.deces.capitaux)
    assert any("salaire brut" in m and "collectif" in m for m in r.manques)


def test_le_maintien_conventionnel_tient_lieu_du_maintien_legal_puis_le_collectif_garantit_son_niveau():
    r = _cadre(maintien_salaire_jours=90, collectif_ij_pct=80, collectif_ij_franchise_jours=90)
    net_jour = round(180_320 / 365, 2)
    j2 = next(p for p in r.arret.periodes if p.du_jour <= 2 <= p.au_jour)
    assert round(j2.total_jour, 2) == net_jour
    j100 = next(p for p in r.arret.periodes if p.du_jour <= 100 <= p.au_jour)
    assert j100.employeur_jour == 0
    niveau = round(4 * P.pass_annuel(2026) * 0.80 / 365 * (1 - P.prelevements_ij_pct(JOUR) / 100), 2)
    assert round(j100.obligatoire_jour + j100.collectif_jour, 2) == niveau
    j500 = next(p for p in r.arret.periodes if p.du_jour <= 500 <= p.au_jour)
    assert j500.obligatoire_jour == 0 and j500.collectif_jour == niveau
    collectifs = [x for x in r.arret.sources if x.groupe == "collectifs"]
    assert len(collectifs) == 1 and collectifs[0].niveau and collectifs[0].du_jour == 91


def test_les_contrats_individuels_ont_leur_franchise_leur_fin_et_leur_franchise_accident():
    r = _cadre(ij_contrats_jour=250, franchise_contrats_jours=30, ij_contrats_fin_jour=400)
    individuels = [x for x in r.arret.sources if x.groupe == "individuels"]
    assert [(x.du_jour, x.au_jour, x.par_jour) for x in individuels] == [(31, 400, 250.0)]
    accident = _cadre(ij_contrats_jour=250, franchise_contrats_jours=30, franchise_accident_contrats_jours=3,
                      cause_arret="accident_travail")
    assert [x.du_jour for x in accident.arret.sources if x.groupe == "individuels"] == [4]


def test_l_invalidite_se_lit_niveau_par_niveau():
    r = _cadre(
        rente_invalidite_33_contrats=30_000, rente_invalidite_66_contrats=60_000,
        rente_invalidite_contrats=90_000, capital_invalidite_contrats=300_000,
        collectif_invalidite_cat1_pct=40, collectif_invalidite_cat2_pct=70, collectif_invalidite_cat3_pct=80,
    )
    niveaux = {n.seuil: n for n in r.invalidite.par_taux}
    assert list(niveaux) == ["33", "66", "100", "ptia"]
    par = {s: {x.groupe: x.annuelle for x in n.lignes} for s, n in niveaux.items()}
    assert par["33"] == {"individuels": 30_000.0}
    plafond = P.pass_annuel(2026)
    bareme = P.en_vigueur_objet(P.INVALIDITE_REGIME_GENERAL, JOUR)
    cat1 = bareme.maximum_1_mensuel * 12
    cat2 = bareme.maximum_2_mensuel * 12
    assert par["66"]["collectifs"] == round(0.40 * 4 * plafond - cat1, 2)
    assert par["100"]["collectifs"] == round(0.70 * 4 * plafond - cat2, 2)
    assert par["66"]["individuels"] == 60_000 and par["100"]["individuels"] == 90_000
    ptia_brute = cat2 + bareme.tierce_personne_mensuelle * 12
    assert par["ptia"]["collectifs"] == round(0.80 * 4 * plafond - ptia_brute, 2)
    assert par["ptia"]["regimes"] > par["100"]["regimes"]
    assert niveaux["100"].capital == 300_000 and niveaux["33"].capital == 0
    assert r.invalidite.contrats_annuels == round(90_000 + par["100"]["collectifs"], 2)
    assert niveaux["33"].ecart_annuel == round(r.invalidite.besoin_annuel - 30_000, 2)


def test_une_caisse_liberale_sans_ptia_propre_la_compte_au_moins_a_l_invalidite_totale():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="carmf", jour=JOUR, annee_naissance=1981,
                      revenu_net_annuel=121_540, revenu_brut_annuel=150_000, enfants_a_charge=1)
    niveaux = {n.seuil: n for n in r.invalidite.par_taux}
    assert "33" not in niveaux and "66" not in niveaux
    regime = niveaux["ptia"].lignes[0]
    assert regime.libelle.lower() == "régime des médecins (carmf)" and regime.au_moins
    assert not niveaux["100"].lignes[0].au_moins


def test_le_deces_se_lit_en_revenus_premiere_annee():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="carmf", jour=JOUR, annee_naissance=1981,
                      revenu_net_annuel=121_540, revenu_brut_annuel=150_000, situation_couple="pacse",
                      revenu_net_conjoint=31_626, annee_naissance_conjoint=1983, enfants_a_charge=1,
                      age_plus_jeune_enfant=11)
    d = r.deces
    assert [(x.libelle.lower(), x.nature) for x in d.rentes_premiere_annee] == [("rentes d'orphelin carmf", "enfants")]
    assert d.rentes_premiere_annee_total == 10_078.48
    assert d.besoin_revenus_annuel == round(d.revenu_cible_annuel - 31_626, 2)
    assert d.ecart_revenus_annuel == round(d.besoin_revenus_annuel - 10_078.48, 2)


def test_les_besoins_saisis_prennent_la_place_du_calcul():
    r = diagnostiquer(statut="profession_liberale", caisse_liberale="carmf", jour=JOUR, annee_naissance=1981,
                      revenu_net_annuel=121_540, revenu_brut_annuel=150_000, situation_couple="pacse",
                      annee_naissance_conjoint=1983, enfants_a_charge=1, age_plus_jeune_enfant=11,
                      capital_deces_contrats=400_000,
                      besoin_deces_capital=364_620, besoin_deces_revenu_annuel=121_540,
                      besoin_arret_mensuel=10_000, besoin_invalidite_annuel=100_000)
    d = r.deces
    assert d.besoin == (364_620.0, 364_620.0) and d.besoin_capital_saisi == 364_620
    assert round(d.ecart_revenus_annuel) == 111_462
    assert r.arret.besoin_mensuel == 10_000 and r.arret.besoin_saisi
    assert r.invalidite.besoin_annuel == 100_000 and r.invalidite.besoin_saisi
    assert any("fixé par le conseiller" in h for h in r.hypotheses)
    assert not any("revenu du conjoint" in m for m in r.manques)


def test_le_regime_general_distingue_la_perte_totale_d_autonomie():
    r = diagnostiquer(statut="salarie", jour=JOUR, annee_naissance=1990, anciennete_ans=5,
                      revenu_net_annuel=31_000, revenu_brut_annuel=40_000)
    niveaux = {n.seuil: n for n in r.invalidite.par_taux}
    bareme = P.en_vigueur_objet(P.INVALIDITE_REGIME_GENERAL, JOUR)
    net = 1 - r.invalidite.obligatoire_nette_annuelle / r.invalidite.obligatoire_brute_annuelle
    attendu = round(r.invalidite.obligatoire_brute_annuelle * (1 - net) + bareme.tierce_personne_mensuelle * 12, 0)
    assert round(niveaux["ptia"].lignes[0].annuelle, 0) == attendu
    assert not niveaux["ptia"].lignes[0].au_moins


def test_les_rentes_collectives_d_education_et_de_conjoint_se_chiffrent_sur_les_tranches():
    r = _cadre(collectif_rente_education_pct=10, collectif_rente_conjoint_pct=20, collectif_assiette="TA+TB",
               enfants_a_charge=2, age_plus_jeune_enfant=12, age_aine_enfant=16)
    base = 4 * P.pass_annuel(2026)
    premiere = {x.libelle: (x.montant, x.nature) for x in r.deces.rentes_premiere_annee}
    assert premiere["Rentes éducation des contrats collectifs"] == (round(2 * base * 0.10, 2), "enfants")
    assert premiere["Rente de conjoint des contrats collectifs"] == (round(base * 0.20, 2), "conjoint")
    assert any("Rente éducation du contrat collectif" in h for h in r.hypotheses)
    sans = _cadre(revenu_brut_annuel=None, collectif_rente_education_pct=10, enfants_a_charge=1, age_plus_jeune_enfant=12)
    assert not any("collectifs" in x.libelle for x in sans.deces.rentes_premiere_annee)
    assert any("salaire brut" in m for m in sans.manques)
