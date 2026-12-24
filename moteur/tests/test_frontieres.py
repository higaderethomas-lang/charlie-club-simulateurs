import ast
import importlib
import pkgutil
import sys
from pathlib import Path

import calculateurs_charlie
from calculateurs_charlie.boite_a_outils.catalogue import cles_calculateurs
from calculateurs_charlie.calcul import CALCULS

PAQUET = Path(calculateurs_charlie.__file__).parent
# Le moteur se copie dans un autre projet sans rien installer d'autre que pydantic.
PERMIS = set(sys.stdlib_module_names) | {"calculateurs_charlie", "pydantic"}
RESEAU = {
    "asyncio", "ftplib", "http", "imaplib", "poplib", "smtplib", "socket", "socketserver", "ssl",
    "telnetlib", "urllib", "webbrowser", "xmlrpc",
}
CLIENT_URSSAF = PAQUET / "moteur_social.py"


def imports_de_premier_niveau(fichiers: list[Path]) -> set[str]:
    noms: set[str] = set()
    for fichier in fichiers:
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(noeud, ast.Import):
                noms |= {a.name.split(".")[0] for a in noeud.names}
            elif isinstance(noeud, ast.ImportFrom) and noeud.level == 0:
                noms.add(noeud.module.split(".")[0])
    return noms


def test_le_moteur_n_importe_que_python_et_pydantic():
    assert imports_de_premier_niveau(list(PAQUET.rglob("*.py"))) - PERMIS == set()


def test_seul_le_client_urssaf_accede_au_reseau():
    assert CLIENT_URSSAF.is_file()
    fautifs = {f.name: imports_de_premier_niveau([f]) & RESEAU for f in PAQUET.rglob("*.py")}
    assert {nom: lus for nom, lus in fautifs.items() if lus} == {"moteur_social.py": {"http", "urllib"}}


def test_chaque_carte_du_catalogue_a_son_calcul_et_l_inverse():
    assert set(CALCULS) == set(cles_calculateurs())


def test_tous_les_modules_s_importent():
    for module in pkgutil.walk_packages([str(PAQUET)], "calculateurs_charlie."):
        importlib.import_module(module.name)
