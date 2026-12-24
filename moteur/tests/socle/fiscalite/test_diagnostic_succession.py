"""Diagnostic succession : cas d'école recalculés à la main sur les articles.

Barème de l'art. 777 (ligne directe) : 5 % jusqu'à 8 072, 10 % jusqu'à 12 109, 15 % jusqu'à 15
932, 20 % jusqu'à 552 324 ; abattement de 100 000 par enfant (art. 779). Sur une base B entre 15
932 et 552 324 : droits = 1 380,75 + 20 % x (B - 15 932).
"""
from fractions import Fraction

from calculateurs_charlie.fiscalite.diagnostic_succession import (
    Foyer,
    Membre,
    _prelevement_990i,
    diagnostiquer,
    diagnostiquer_depuis_formulaire,
)
from calculateurs_charlie.fiscalite.frais_succession import frais_de_succession


def _ligne(deces, qualite):
    return next(l for l in deces.lignes if l.qualite == qualite)


def _sans_frais(**kw) -> Foyer:
    return Foyer(frais_funeraires=False, **kw)


def test_quart_en_pleine_propriete_cas_d_ecole():
    f = _sans_frais(
        statut="marie", regime="communaute_legale", biens_communs=600_000, enfants_communs=2,
        client=Membre(age=70), conjoint=Membre(age=68), option_conjoint="quart_pleine_propriete",
    )
    r = diagnostiquer(f)
    d1 = r.principal.premier
    assert d1.actif_successoral == 300_000
    assert _ligne(d1, "conjoint").recu == 75_000 and _ligne(d1, "conjoint").exonere
    enfant = _ligne(d1, "enfant_commun")
    assert enfant.recu == 112_500 and enfant.droits_succession == 866
    assert d1.droits == 1_732


def test_usufruit_du_conjoint_au_bareme_de_l_article_669():
    """Conjoint de 72 ans : usufruit 30 %, nue-propriété 70 %. Chaque enfant reçoit la nue-propriété
    de 150 000, soit 105 000 taxables : base 5 000, droits 250 EUR. Au second décès, l'usufruit
    s'éteint sans droits : le survivant transmet ses 300 000, moins sa part des frais de notaire
    du premier décès : 1 767 x 90 000 / 300 000 = 530,10, soit 299 469,90 ; 149 734,95 par enfant,
    base 49 734,95, droits 1 380,75 + 0,20 x (49 734,95 - 15 932) = 1 380,75 + 6 760,59 = 8 141
    EUR.
    """
    f = _sans_frais(
        statut="marie", regime="communaute_legale", biens_communs=600_000, enfants_communs=2,
        client=Membre(age=75), conjoint=Membre(age=72),
    )
    r = diagnostiquer(f)
    d1, d2 = r.principal.premier, r.principal.second
    assert d1.option_conjoint == "usufruit_total"
    assert _ligne(d1, "enfant_commun").part_taxable == 105_000
    assert _ligne(d1, "enfant_commun").droits_succession == 250
    assert d1.frais.total == 1_767
    assert d2.actif_successoral == 299_470
    assert _ligne(d2, "enfant_commun").droits_succession == 8_141
    assert r.principal.droits_total == 2 * 250 + 2 * 8_141
    assert r.principal.transmis_descendants == 582_688


def test_abattement_residence_principale_et_frais_funeraires():
    """Résidence commune de 400 000 : 200 000 dans la succession, abattement de 20 % =
    40 000 (art. 764 bis) ; frais funéraires 1 500 (art. 775)."""
    f = Foyer(
        statut="marie", regime="communaute_legale", biens_communs=800_000, enfants_communs=2,
        client=Membre(age=65, propres=100_000), conjoint=Membre(age=62), residence_principale=400_000,
    )
    d1 = diagnostiquer(f).principal.premier
    assert d1.actif_successoral == 498_500
    assert d1.abattement_residence == 40_000
    assert d1.actif_taxable == 458_500
    assert _ligne(d1, "enfant_commun").droits_succession == 5_704


def test_prelevement_990i_exemple_du_bofip():
    """BOI-TCAS-AUT-60 § 281 : 2 300 000 à un bénéficiaire, 2 147 500 taxables :
    700 000 x 20 % + 1 447 500 x 31,25 % = 592 343,75."""
    assert round(_prelevement_990i(2_300_000, 152_500), 2) == 592_343.75


def test_assurance_vie_clause_enfants_990i_par_beneficiaire():
    f = _sans_frais(
        statut="marie", enfants_communs=2, client=Membre(age=60, av_avant_70=500_000), conjoint=Membre(age=58),
        clause_av="enfants",
    )
    d1 = diagnostiquer(f).principal.premier
    e = _ligne(d1, "enfant_commun")
    assert e.assurance_vie == 250_000 and e.prelevement_990i == 19_500


def test_clause_demembree_abattement_reparti_et_creance_deduite_au_second_deces():
    """Conjoint de 62 ans usufruitier (40 %), deux enfants nus-propriétaires (60 %) de 500 000 :
    chacun 150 000 taxables, abattement 152 500 x 60 % = 91 500 (BOFiP § 310 et 320), 58 500 x 20
    % = 11 700. Au second décès, la dette de restitution de 500 000 se déduit : la succession du
    survivant ne reprend pas les capitaux.
    """
    f = _sans_frais(
        statut="marie", regime="separation_biens", enfants_communs=2,
        client=Membre(age=65, av_avant_70=500_000), conjoint=Membre(age=62, propres=300_000),
        clause_av="demembree",
    )
    r = diagnostiquer(f)
    d1, d2 = r.principal.premier, r.principal.second
    assert _ligne(d1, "enfant_commun").prelevement_990i == 11_700
    assert _ligne(d1, "conjoint").exonere
    assert d1.creance_restitution == 500_000
    assert d2.actif_successoral == 300_000


def test_757b_abattement_partage_entre_les_seuls_beneficiaires_taxables():
    f = _sans_frais(statut="seul", enfants_communs=2, client=Membre(age=80, av_apres_70=130_500))
    d = diagnostiquer(f).principal.premier
    assert _ligne(d, "enfant_commun").droits_succession == 0
    assert _ligne(d, "enfant_commun").assurance_vie == 65_250


def test_enfant_d_une_autre_union_n_herite_pas_du_beau_parent():
    f = _sans_frais(
        statut="marie", regime="communaute_legale", biens_communs=400_000, enfants_communs=1,
        client=Membre(age=60, enfants_autre_union=1), conjoint=Membre(age=58),
    )
    r = diagnostiquer(f)
    d1, d2 = r.principal.premier, r.principal.second
    assert d1.option_conjoint == "quart_pleine_propriete"
    assert {l.qualite for l in d1.lignes} == {"conjoint", "enfant_commun", "enfant_defunt"}
    assert {l.qualite for l in d2.lignes} == {"enfant_commun"}
    assert d1.frais.total == 1_255
    assert d2.actif_successoral == 249_686


def test_pacs_sans_testament_le_partenaire_ne_recoit_que_l_assurance_vie():
    f = _sans_frais(
        statut="pacs", client=Membre(age=50, propres=300_000, av_avant_70=200_000, parents_vivants=2, freres_soeurs=1),
        conjoint=Membre(age=50),
    )
    d1 = diagnostiquer(f).principal.premier
    assert _ligne(d1, "partenaire").assurance_vie == 200_000 and _ligne(d1, "partenaire").total_droits == 0
    assert _ligne(d1, "parent").recu == 75_000
    frere = _ligne(d1, "frere_soeur")
    assert frere.recu == 150_000 and frere.droits_succession == 57_888


def test_frere_ou_soeur_exonere_de_l_article_796_0_ter():
    f = _sans_frais(statut="seul", client=Membre(propres=200_000, freres_soeurs=1), frere_soeur_exonere=True)
    d = diagnostiquer(f).principal.premier
    assert _ligne(d, "frere_soeur").exonere and d.droits == 0


def test_concubin_legataire_paie_60_pour_cent():
    f = _sans_frais(statut="concubin", client=Membre(propres=200_000), conjoint=Membre(), legs_quotite_disponible=True)
    d = diagnostiquer(f).principal.premier
    assert _ligne(d, "concubin").droits_succession == 119_044


def test_attribution_integrale_tout_au_second_deces():
    f = _sans_frais(
        statut="marie", regime="communaute_universelle_attribution_integrale",
        biens_communs=600_000, enfants_communs=2, client=Membre(age=70), conjoint=Membre(age=68),
    )
    p = diagnostiquer(f).principal
    assert p.premier.droits == 0 and p.premier.actif_successoral == 0
    assert _ligne(p.second, "enfant_commun").droits_succession == 38_194


def test_les_options_du_conjoint_sont_comparees():
    f = _sans_frais(
        statut="marie", regime="communaute_legale", biens_communs=1_000_000, enfants_communs=2,
        client=Membre(age=70), conjoint=Membre(age=68),
    )
    r = diagnostiquer(f)
    options = {s.premier.option_conjoint for s in r.options}
    assert options == {"usufruit_total", "quart_pleine_propriete", "quart_pp_trois_quarts_usufruit", "quotite_disponible_pp"}
    assert len(r.options) == 5
    assert r.ordre_inverse is not None


def test_donation_aujourd_hui_rappelee_si_le_deces_survient_avant_quinze_ans():
    base = dict(
        statut="seul", enfants_communs=1, client=Membre(age=60, propres=500_000),
    )
    r = diagnostiquer(_sans_frais(**base), donation_par_enfant=100_000)
    assert r.avec_donation.droits_donation == 0
    assert _ligne(r.avec_donation.premier, "enfant_commun").droits_succession == 78_194
    assert r.principal.droits_total == r.avec_donation.droits_total
    r = diagnostiquer(_sans_frais(**base), donation_par_enfant=100_000, annees_avant_premier_deces=15)
    assert _ligne(r.avec_donation.premier, "enfant_commun").droits_succession == 58_194


def test_donations_deja_consenties_rappelees():
    f = _sans_frais(statut="seul", enfants_communs=1, client=Membre(propres=300_000, donations_par_enfant=60_000))
    d = diagnostiquer(f).principal.premier
    assert _ligne(d, "enfant_commun").droits_succession == 50_194


def test_frais_de_notaire_en_martinique():
    f = frais_de_succession(actif_brut=500_000, lieu="martinique")
    assert f.total == 3_127
    m = frais_de_succession(actif_brut=500_000, lieu="metropole")
    assert m.total == 2_789


def test_le_formulaire_vide_ne_calcule_rien_et_un_bien_suffit():
    assert diagnostiquer_depuis_formulaire({}) is None
    r = diagnostiquer_depuis_formulaire({"biens_propres_client": 200_000, "enfants_communs": 2})
    assert r is not None and r.principal.second is None
    assert r.principal.premier.droits == 0


def _cu_ai_enfant_autre_union(**kw) -> Foyer:
    return _sans_frais(
        statut="marie",
        regime="communaute_universelle_attribution_integrale",
        biens_communs=800_000,
        enfants_communs=1,
        client=Membre(age=70, propres=200_000, enfants_autre_union=1),
        conjoint=Membre(age=68),
        **kw,
    )


def test_action_en_retranchement_de_l_enfant_d_une_autre_union():
    """Régime légal de référence : 200 000 + 400 000 = 600 000 au défunt, tout l'avantage
    matrimonial. Deux enfants : réserve individuelle 2/3 x 600 000 / 2 = 200 000, que l'enfant
    d'une autre union reprend en valeur (art. 1527 al. 2) ; base 100 000, droits 1 380,75 + 20 % x
    84 068 = 18 194 EUR. Le survivant garde 800 000, que l'enfant commun reçoit au second décès :
    base 700 000, droits 152 962 EUR.
    """
    r = diagnostiquer(_cu_ai_enfant_autre_union())
    d1, d2 = r.principal.premier, r.principal.second
    assert d1.avantage_matrimonial == 600_000 and d1.retranchement == 200_000
    autre = _ligne(d1, "enfant_defunt")
    assert autre.recu == 200_000 and autre.droits_succession == 18_194
    assert "retranchement" in autre.droit
    assert d1.liquidation.part_du_survivant == 800_000
    assert d2.actif_successoral == 800_000
    assert _ligne(d2, "enfant_commun").droits_succession == 152_962
    assert any("Action en retranchement" in x for x in d1.regles)
    assert any("retranchement" in h for h in r.hypotheses)


def test_renonciation_a_l_action_en_retranchement():
    r = diagnostiquer(_cu_ai_enfant_autre_union(renonciation_retranchement=True))
    d1 = r.principal.premier
    assert d1.retranchement == 0
    assert d1.liquidation.part_du_survivant == 1_000_000
    assert all(l.qualite != "enfant_defunt" or l.recu == 0 for l in d1.lignes)
    assert any("renoncé à l'action en retranchement" in x for x in d1.regles)


def test_communaute_legale_sans_clause_pas_de_retranchement():
    f = _sans_frais(
        statut="marie", regime="communaute_legale", biens_communs=600_000,
        client=Membre(age=70, enfants_autre_union=1), conjoint=Membre(age=68),
    )
    d1 = diagnostiquer(f).principal.premier
    assert d1.avantage_matrimonial == 0 and d1.retranchement == 0


def test_representation_d_un_enfant_predecede_abattement_partage():
    """900 000, trois enfants dont un prédécédé représenté par deux petits-enfants : 300 000 par
    souche. Enfant : base 200 000, 38 194 EUR. Petit-enfant : 150 000, la moitié de l'abattement
    de 100 000 (art. 779 I al. 2), base 100 000, 18 194 EUR.
    """
    f = _sans_frais(
        statut="seul", enfants_communs=3, enfants_predecedes=1, petits_enfants_par_souche=2,
        client=Membre(age=80, propres=900_000),
    )
    r = diagnostiquer(f)
    d = r.principal.premier
    assert _ligne(d, "enfant_commun").droits_succession == 38_194
    rep = _ligne(d, "representant_predecede")
    assert rep.nombre == 2 and rep.recu == 150_000 and rep.droits_succession == 18_194
    assert r.principal.droits_descendants == 2 * 38_194 + 2 * 18_194


def test_renonciation_sans_representation_la_part_accroit():
    """600 000, deux enfants, l'un renonce : l'autre reçoit tout, base 500 000, 98 194 EUR ;
    l'abattement du renonçant est perdu (art. 785 du CGI abrogé, aucun correctif)."""
    f = _sans_frais(statut="seul", enfants_communs=2, enfants_renoncants=1, client=Membre(age=80, propres=600_000))
    d = diagnostiquer(f).principal.premier
    enfant = _ligne(d, "enfant_commun")
    assert enfant.nombre == 1 and enfant.recu == 600_000 and enfant.droits_succession == 98_194
    assert d.quotite_disponible == Fraction(1, 2)


def test_renonciation_representee_et_assurance_vie_du_renoncant():
    """Le renonçant représenté par un enfant : sa souche garde la part et l'abattement
    entier (art. 754 et 779 I) ; il reste bénéficiaire de l'assurance-vie."""
    f = _sans_frais(
        statut="seul", enfants_communs=2, enfants_renoncants=1, renoncants_representes=True,
        clause_av="enfants", client=Membre(age=80, propres=600_000, av_avant_70=200_000),
    )
    d = diagnostiquer(f).principal.premier
    rep = _ligne(d, "representant_renoncant")
    assert rep.recu == 300_000 and rep.droits_succession == _ligne(d, "enfant_commun").droits_succession
    renoncant = _ligne(d, "enfant_renoncant")
    assert renoncant.recu == 0 and renoncant.assurance_vie == 100_000 and renoncant.prelevement_990i == 0


def test_renonciation_ne_vaut_qu_au_premier_deces():
    f = _sans_frais(
        statut="marie", regime="communaute_legale", biens_communs=600_000, enfants_communs=2,
        enfants_renoncants=1, client=Membre(age=75), conjoint=Membre(age=72),
    )
    r = diagnostiquer(f)
    assert _ligne(r.principal.premier, "enfant_commun").nombre == 1
    assert _ligne(r.principal.second, "enfant_commun").nombre == 2


def test_legs_reduit_a_la_quotite_disponible_neveu_a_55_pour_cent():
    """500 000, un enfant, legs de 300 000 à un neveu : réduit à la quotité de moitié, 250 000 (art.
    913 et 920). Neveu : (250 000 - 7 967) x 55 % = 133 118 EUR. Enfant : 250 000, base 150 000,
    28 194 EUR.
    """
    f = _sans_frais(
        statut="seul", enfants_communs=1,
        client=Membre(age=80, propres=500_000, legs_tiers=300_000, lien_legataire="neveu_niece"),
    )
    d = diagnostiquer(f).principal.premier
    legataire = _ligne(d, "legataire")
    assert legataire.recu == 250_000 and legataire.droits_succession == 133_118
    assert _ligne(d, "enfant_commun").droits_succession == 28_194
    assert d.legs_tiers == 250_000
    assert any("art. 920" in a for a in d.avertissements)


def test_legs_a_un_frere_dans_la_quotite_disponible():
    f = _sans_frais(
        statut="seul", enfants_communs=1,
        client=Membre(age=80, propres=500_000, legs_tiers=100_000, lien_legataire="frere_soeur"),
    )
    d = diagnostiquer(f).principal.premier
    assert _ligne(d, "legataire").droits_succession == 35_388
    assert _ligne(d, "enfant_commun").recu == 400_000
    assert _ligne(d, "enfant_commun").droits_succession == 58_194


def test_legs_et_quart_du_conjoint_sans_entamer_la_reserve():
    """Communauté de 800 000, deux enfants, quart en pleine propriété, legs de 100 000 à un
    tiers sans lien : le quart ne s'exerce que sur les 300 000 restants sans entamer la
    réserve, 33 333 (art. 758-5) ; chaque enfant 133 333 ; légataire (100 000 - 1 594) x
    60 % = 59 044 EUR."""
    f = _sans_frais(
        statut="marie", regime="communaute_legale", biens_communs=800_000, enfants_communs=2,
        option_conjoint="quart_pleine_propriete",
        client=Membre(age=70, legs_tiers=100_000), conjoint=Membre(age=68),
    )
    d1 = diagnostiquer(f).principal.premier
    assert _ligne(d1, "conjoint").recu == 33_333
    assert _ligne(d1, "enfant_commun").recu == 133_333
    assert _ligne(d1, "legataire").droits_succession == 59_044


def test_le_formulaire_porte_les_restes():
    r = diagnostiquer_depuis_formulaire(
        {
            "statut": "seul",
            "enfants_communs": 3,
            "enfants_predecedes": 1,
            "petits_enfants_par_souche": 2,
            "biens_propres_client": 900_000,
            "frais_funeraires": False,
            "legs_tiers_client": 0,
            "lien_legataire_client": "neveu_niece",
        }
    )
    assert _ligne(r.principal.premier, "representant_predecede").nombre == 2


def test_la_clause_type_ne_vise_pas_le_concubin():
    p = dict(statut="concubin", biens_communs=0, enfants_communs=1, age_client=60,
             age_conjoint=58, av_client_avant_70=500_000, frais_funeraires=False)
    r = diagnostiquer_depuis_formulaire(p)
    d1 = r.principal.premier
    assert _ligne(d1, "enfant_commun").assurance_vie == 500_000
    assert _ligne(d1, "enfant_commun").prelevement_990i == 69_500
    assert all(l.qualite != "concubin" or l.assurance_vie == 0 for l in d1.lignes)
    assert r.principal.second.droits == 0
    assert any("ne vise pas le concubin" in h for h in r.hypotheses)


def test_la_clause_qui_designe_le_concubin_lui_donne_les_capitaux():
    p = dict(statut="concubin", biens_communs=0, enfants_communs=1, age_client=60,
             age_conjoint=58, av_client_avant_70=500_000, frais_funeraires=False,
             clause_beneficiaire="concubin_puis_enfants")
    r = diagnostiquer_depuis_formulaire(p)
    d1 = r.principal.premier
    assert _ligne(d1, "concubin").assurance_vie == 500_000
    assert _ligne(d1, "concubin").prelevement_990i == 69_500
    assert r.principal.second.actif_successoral == 430_500
    assert not any("ne vise pas le concubin" in h for h in r.hypotheses)
