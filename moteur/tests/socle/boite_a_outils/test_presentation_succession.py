from calculateurs_charlie.boite_a_outils.presentation_succession import presenter_diagnostic_succession
from calculateurs_charlie.fiscalite.diagnostic_succession import Foyer, Membre, diagnostiquer

_INTERDITS = ("\u2014", "\u2013", "\u00b7")


def _textes(p):
    yield from (k.libelle + k.valeur for k in p.kpis)
    yield from p.lecture
    yield from p.hypotheses
    yield from p.avertissements
    for t in (p.tableau, *p.tableaux):
        yield t.titre
        yield from t.colonnes
        for ligne in t.lignes:
            yield from ligne
    for g in p.graphiques:
        yield g.titre
        yield from g.abscisses


def _foyer():
    return Foyer(
        statut="marie", regime="communaute_legale", biens_communs=800_000, enfants_communs=2,
        client=Membre(age=65, propres=100_000, av_avant_70=200_000, enfants_autre_union=0),
        conjoint=Membre(age=62), residence_principale=400_000, lieu_notaire="martinique",
    )


def test_le_couple_montre_les_deux_deces_et_les_scenarios():
    r = diagnostiquer(_foyer(), donation_par_enfant=50_000)
    p = presenter_diagnostic_succession(r)
    libelles = [k.libelle for k in p.kpis]
    assert libelles[:2] == ["Droits au premier décès", "Droits au second décès"]
    titres = [p.tableau.titre, *(t.titre for t in p.tableaux)]
    assert "Les scénarios comparés" in titres
    assert "La donation envisagée aujourd'hui" in titres
    comparatif = next(t for t in p.tableaux if t.titre == "Les scénarios comparés")
    assert len(comparatif.lignes) == 8
    assert p.graphiques and p.graphiques[0].nature == "colonnes_empilees"
    for texte in _textes(p):
        for c in _INTERDITS:
            assert c not in texte, texte


def test_une_personne_seule_n_a_qu_un_deces():
    r = diagnostiquer(Foyer(statut="seul", enfants_communs=1, client=Membre(propres=300_000)))
    p = presenter_diagnostic_succession(r)
    assert p.kpis[0].libelle == "Droits de succession"
    assert not any(t.titre.startswith("Second") for t in p.tableaux)


def test_retranchement_legs_et_representation_se_lisent_sans_typographie_interdite():
    f = Foyer(
        statut="marie",
        regime="communaute_universelle_attribution_integrale",
        biens_communs=800_000,
        enfants_communs=2,
        enfants_predecedes=1,
        petits_enfants_par_souche=2,
        client=Membre(age=70, propres=200_000, enfants_autre_union=1, legs_tiers=50_000, lien_legataire="neveu_niece"),
        conjoint=Membre(age=68, legs_tiers=20_000),
    )
    p = presenter_diagnostic_succession(diagnostiquer(f))
    textes = list(_textes(p))
    assert any("action en retranchement" in t for t in textes)
    assert any("ne s'exécute pas" in t for t in textes)
    assert any("Légataire (sans lien de parenté proche)" in t for t in textes)
    assert any("Petit-enfant représentant un enfant prédécédé" in t for t in textes)
    for t in textes:
        assert not any(c in t for c in _INTERDITS), t
