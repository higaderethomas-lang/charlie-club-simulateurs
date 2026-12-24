from calculateurs_charlie.texte.elision import de


def test_de_s_elide_devant_une_voyelle():
    assert de("Exemple Finances") == "d'Exemple Finances"
    assert de("Cabinet Graham") == "de Cabinet Graham"
    assert de("") == ""


def test_un_repli_qui_porte_son_article_se_contracte():
    assert de("le cabinet") == "du cabinet"
    assert de("les associés") == "des associés"
    assert de("Le Cabinet Graham") == "de Le Cabinet Graham"


def test_l_autorite_de_delivrance_s_elide():
    from calculateurs_charlie.texte.elision import avec_les_elisions

    assert avec_les_elisions("Préfecture de Orléans") == "Préfecture d'Orléans"
    assert avec_les_elisions("Sous-préfecture de Ille-et-Vilaine") == "Sous-préfecture d'Ille-et-Vilaine"
    assert avec_les_elisions("Préfecture de Seine-Maritime") == "Préfecture de Seine-Maritime"
    assert avec_les_elisions("Préfecture du Loiret") == "Préfecture du Loiret"
