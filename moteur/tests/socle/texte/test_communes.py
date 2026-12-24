import pytest

from calculateurs_charlie.texte import communes as c


@pytest.mark.parametrize("commune, attendu", [
    ("Sallanches", "74700"),
    ("SALLANCHES (74)", "74700"),
    ("Saint-Étienne", "42000"),
    ("ST ETIENNE", "42000"),
    ("Bordeaux", "33000"),
    ("Aix-en-Provence", "13090"),
    ("Havre", "76600"),
])
def test_le_code_postal_d_une_commune(commune, attendu):
    assert c.code_postal(commune) == attendu


def test_tous_les_codes_postaux_d_une_commune():
    assert c.codes_postaux("Bordeaux") == ("33000", "33100", "33200", "33300", "33800")


def test_le_code_postal_connu_l_emporte_sur_le_bureau_principal():
    assert c.code_postal("Bordeaux", departement_ou_code_postal="33800") == "33800"
    assert c.code_postal("Bordeaux", departement_ou_code_postal="33700") == "33000"


def test_des_homonymes_ne_rendent_rien_sans_indice():
    trouve = c.trouver_commune("Saint-Denis")
    assert trouve.commune is None and trouve.raison == c.AMBIGUE
    assert trouve.departements == ("11", "30", "93", "974")
    assert c.code_postal("Saint-Denis") is None


@pytest.mark.parametrize("indice, code_insee, cp", [
    ("93", "93066", "93200"), ("93210", "93066", "93210"), ("974", "97411", "97400"), ("11", "11339", "11310"),
])
def test_le_departement_ou_le_code_postal_departage(indice, code_insee, cp):
    trouve = c.trouver_commune("Saint-Denis", departement_ou_code_postal=indice).commune
    assert trouve.code_insee == code_insee and trouve.code_postal == cp


def test_deux_hameaux_homonymes_d_un_meme_departement_ne_rendent_rien():
    assert c.code_postal("La Roche") is None


def test_deux_hameaux_homonymes_d_un_meme_bureau_rendent_le_code_postal():
    trouve = c.trouver_commune("Sagone")
    assert trouve.commune is None and trouve.code_postal == "20118"


@pytest.mark.parametrize("commune", ["Villeneuve-sur-Atlantide", "", None])
def test_une_commune_inconnue_ne_rend_rien(commune):
    assert c.code_postal(commune) is None and c.codes_postaux(commune) == ()


@pytest.mark.parametrize("commune, code_insee, cp", [
    ("Paris 12e", "75112", "75012"), ("PARIS 01", "75101", "75001"), ("Lyon 3", "69383", "69003"),
    ("Marseille 8eme", "13208", "13008"), ("Paris 16e", "75116", "75016"),
])
def test_l_arrondissement(commune, code_insee, cp):
    trouve = c.trouver_commune(commune).commune
    assert (trouve.code_insee, trouve.code_postal, trouve.code_insee_commune[:2]) == (code_insee, cp, code_insee[:2])
    assert trouve.nom in ("Paris", "Lyon", "Marseille")


def test_paris_sans_arrondissement_n_a_pas_de_code_postal_principal():
    trouve = c.trouver_commune("Paris").commune
    assert trouve.code_insee == "75056" and trouve.code_postal is None and len(trouve.codes_postaux) >= 20
    assert c.code_postal("Paris") is None and c.code_postal("Lyon") is None


def test_paris_et_un_code_postal_donnent_l_arrondissement():
    trouve = c.trouver_commune("Paris", departement_ou_code_postal="75012").commune
    assert trouve.code_insee == "75112" and trouve.code_postal == "75012"


def test_une_ancienne_commune_rend_la_commune_d_aujourd_hui_et_son_code_postal():
    trouve = c.trouver_commune("Lomme").commune
    assert (trouve.code_insee, trouve.nom, trouve.code_postal) == ("59350", "Lille", "59160")
    assert c.code_postal("Annecy-le-Vieux") == "74940"


def test_une_commune_en_vigueur_passe_avant_une_localite_homonyme():
    assert c.code_postal("Luynes") == "37230"
    assert c.code_postal("Luynes", departement_ou_code_postal="13") == "13080"


def test_les_communes_d_un_code_postal():
    assert [x.nom for x in c.communes_du_code_postal("74700")] == ["Cordon", "Domancy", "Sallanches"]
    assert c.ville_du_code_postal("74700") is None
    assert c.ville_du_code_postal("33800") == "Bordeaux"
    assert c.ville_du_code_postal("75012") == "Paris"
    assert c.ville_du_code_postal("13080") == "Aix-en-Provence"
    assert c.ville_du_code_postal("99999") is None


def test_la_commune_d_un_code_insee():
    trouve = c.commune_du_code_insee("74256")
    assert (trouve.nom, trouve.departement, trouve.codes_postaux) == ("Sallanches", "74", ("74700",))
    assert c.commune_du_code_insee("75116").codes_postaux == ("75016", "75116")
    assert c.commune_du_code_insee("2A004").nom == "Ajaccio"
    lomme = c.commune_du_code_insee("59355")
    assert (lomme.code_insee, lomme.codes_postaux) == ("59350", ("59160",))
    assert c.commune_du_code_insee("99404") is None
    assert c.commune_du_code_insee("00000") is None


def test_le_code_insee_d_une_commune_et_de_son_code_postal():
    assert c.code_insee("Sallanches", "74700") == "74256"
    assert c.code_insee("Paris", "75012") == "75112"
    assert c.code_insee("Juan-les-Pins", "06160") == "06004"
    assert c.code_insee("Salanches", "74700") is None
    assert c.code_insee("Paris 12e", "75013") is None


def test_la_naissance_garde_le_code_d_alors():
    assert c.lieu_de_naissance("Ajaccio", date_naissance="1960-08-30").codes == ("20004", "2A004")
    assert c.lieu_de_naissance("Berne", pays="Suisse").codes == ("99140",)


def test_est_une_commune():
    assert c.est_une_commune("Saint-Denis") and c.est_une_commune("Lomme")
    assert not c.est_une_commune("Villeneuve-sur-Atlantide") and not c.est_une_commune("")


def test_un_lieu_de_naissance_ambigu_dans_l_histoire_n_a_pas_de_code_postal():
    from calculateurs_charlie.texte.normalisation_kyc import code_postal_de_commune, code_postal_naissance_resolu

    assert code_postal_de_commune("Evry") is None
    assert code_postal_naissance_resolu("Evry", None) is None
    assert code_postal_de_commune("Sallanches") == "74700"
