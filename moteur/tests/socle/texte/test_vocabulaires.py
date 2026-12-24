import pytest

from calculateurs_charlie.texte.vocabulaires import CHAMPS, normaliser, oui_non, valeurs_canoniques


def test_chaque_champ_declare_ses_valeurs_canoniques():
    assert CHAMPS
    for champ in CHAMPS:
        assert valeurs_canoniques(champ), champ


def test_un_champ_inconnu_n_a_pas_de_valeurs():
    assert valeurs_canoniques("champ_qui_n_existe_pas") == []


def test_ce_qui_est_reconnu_prend_le_libelle_canonique():
    canoniques = valeurs_canoniques("situation_matrimoniale")
    rendu = normaliser("situation_matrimoniale", "MARIE")
    assert rendu in canoniques, rendu


@pytest.mark.parametrize("brut", ["marié", "MARIE", "  Marié  ", "Marie"])
def test_la_casse_les_accents_et_les_espaces_ne_changent_rien(brut):
    attendu = normaliser("situation_matrimoniale", "marié")
    assert normaliser("situation_matrimoniale", brut) == attendu


@pytest.mark.parametrize("champ", sorted(CHAMPS))
def test_le_vide_reste_vide(champ):
    for vide in (None, "", "   "):
        assert normaliser(champ, vide) in (None, "", vide), (champ, vide)


@pytest.mark.parametrize("champ", sorted(CHAMPS))
def test_ce_qui_n_est_pas_reconnu_revient_tel_quel(champ):
    inconnu = "une valeur que personne ne connaît"
    assert normaliser(champ, inconnu) == inconnu


def test_l_ordre_des_indices_va_du_plus_specifique_au_general():
    chef = normaliser("csp", "chef d'entreprise")
    liberale = normaliser("csp", "profession libérale")
    assert chef != liberale
    assert chef and liberale


@pytest.mark.parametrize("brut,attendu", [
    ("oui", True), ("OUI", True), ("true", True), ("1", True),
    ("non", False), ("Non", False), ("false", False), ("0", False),
])
def test_oui_non_reconnait_les_deux_familles(brut, attendu):
    assert oui_non(brut) is attendu


@pytest.mark.parametrize("brut", [None, "", "   ", "peut-être", "42"])
def test_oui_non_ne_devine_pas(brut):
    assert oui_non(brut) is None


@pytest.mark.parametrize("brut", [
    "Marié sous le régime de la séparation de biens",
    "mariés, séparation de biens",
    "Marié(e) - régime de séparation de biens",
])
def test_la_separation_de_biens_est_un_regime_pas_une_situation(brut):
    assert normaliser("situation_matrimoniale", brut) == "Marié(e)"


@pytest.mark.parametrize("brut", ["séparé", "séparation de corps", "SEPARE"])
def test_une_vraie_separation_se_range_toujours(brut):
    assert normaliser("situation_matrimoniale", brut) == "Séparé(e)"


@pytest.mark.parametrize("brut", [
    "Majeur protégé",
    "majeur sous protection juridique",
    "majeur protégé - mesure en cours",
    "incapable majeur",
])
def test_un_majeur_protege_n_est_jamais_range_capable(brut):
    assert normaliser("capacite_juridique", brut) == brut


@pytest.mark.parametrize("brut", [
    "ex-femme", "ex femme", "beau-frère", "belle-mère", "belle-fille",
    "arrière-petit-fils", "grand-père", "demi-soeur",
])
def test_une_parente_indirecte_ne_devient_pas_le_lien_direct(brut):
    assert normaliser("lien_avec_titulaire", brut) == brut


def test_le_lien_direct_se_range_toujours():
    assert normaliser("lien_avec_titulaire", "ma femme") == "Conjoint(e)"
    assert normaliser("lien_avec_titulaire", "mon fils") == "Enfant"
    assert normaliser("lien_avec_titulaire", "soeur") == "Frère ou sœur"
    assert normaliser("lien_avec_titulaire", "petit-fils") == "Petit-enfant"


def test_ce_qu_on_a_ete_n_est_pas_ce_qu_on_est():
    assert normaliser("statut", "ancien gérant retraité") == "Retraité(e)"
    assert normaliser("statut", "ancien gérant") == "ancien gérant"
    assert normaliser("statut", "gérant") == "Chef d'entreprise"
    assert normaliser("csp", "cadre retraité") == "Retraités"


def test_deux_formes_courantes_se_rangent():
    assert normaliser("csp", "profession libérale") == (
        "Cadres et professions intellectuelles supérieures"
    )
    assert normaliser("situation_matrimoniale", "celib") == "Célibataire"


@pytest.mark.parametrize("ecrit, attendu", [
    ("Vente de l'officine", "Cession d'entreprise"),
    ("Cession du fonds de commerce", "Cession d'entreprise"),
    ("Cession de ses parts sociales", "Cession d'entreprise"),
    ("Vente de sa clientèle", "Cession d'entreprise"),
    ("Vente immobilière", "Vente immobilière"),
    ("Cession de titres cotés", "Cession d'actifs financiers"),
])
def test_la_vente_d_un_actif_professionnel_est_une_cession_d_entreprise(ecrit, attendu):
    assert normaliser("origine_des_fonds", ecrit) == attendu
