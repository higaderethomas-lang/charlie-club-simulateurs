"""Les exemples publiés par l'administration et la profession, refaits par les calculateurs."""

import pytest

from calculateurs_charlie import temoins
from calculateurs_charlie.boite_a_outils.catalogue import cles_calculateurs
from calculateurs_charlie.temoins import Temoin, verifier


@pytest.mark.parametrize("temoin", temoins.temoins(), ids=lambda t: f"{t.calculateur}: {t.titre}")
def test_le_calculateur_retrouve_le_chiffre_publie(temoin, request):
    if temoin.calculateur in ("remuneration_dirigeant", "comparaison_statuts_dirigeant"):
        pytest.skip("demande les règles de l'URSSAF : voir la page Vérifications")
    chiffres = verifier(temoin).chiffres
    assert chiffres
    # Un désaccord connu s'explique, et se retire d'ici le jour où il disparaît.
    assert all(c.accord for c in chiffres) == temoin.accord, chiffres
    assert temoin.accord or temoin.note


def test_chaque_temoin_cite_une_page_et_un_calculateur_connu():
    for t in temoins.temoins():
        assert t.calculateur in cles_calculateurs()
        assert t.url.startswith("https://") and t.source and t.enonce


def test_un_chiffre_faux_se_voit():
    juste = next(t for t in temoins.temoins() if t.calculateur == "credit")
    attendu = {**juste.attendus[0], "valeur": juste.attendus[0]["valeur"] + 5}
    faux = Temoin(**{**vars(juste), "attendus": [attendu, {"libelle": "Inconnu", "valeur": 1, "tolerance": 0}]})
    assert [c.accord for c in verifier(faux).chiffres] == [False, False]
