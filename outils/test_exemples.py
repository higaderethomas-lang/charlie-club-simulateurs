"""Les exemples, la documentation et le lanceur disent vrai."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path
from urllib.parse import urlparse

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE), str(RACINE / "moteur"), str(RACINE / "api")]

from fastapi.testclient import TestClient  # noqa: E402
from packaging.requirements import Requirement  # noqa: E402

from calculateurs_charlie.boite_a_outils.catalogue import (  # noqa: E402
    CALCULATEURS,
    FAMILLE_DU_CALCULATEUR,
)
from calculateurs_charlie.calcul import calculer  # noqa: E402
from club_api.lecture.lecteur import lire  # noqa: E402
from club_api.lecture.texte import texte_du_document  # noqa: E402
from club_api.main import create_app  # noqa: E402
from club_api.stockage import Stockage  # noqa: E402
from outils.generer_exemples import DOSSIER, LECTURES, MENTION, PERSONNAGES, fichiers  # noqa: E402

PIOCHER = (RACINE / "docs/piocher.md").read_text(encoding="utf-8")
CREES_PAR_LA_RECETTE = ("mes_calculs.py", "rendement_reel.json")
DOCUMENTS = sorted(LECTURES)
FICHES = sorted((DOSSIER / "clients").glob("*.json"))


class LectureFidele:
    """Une IA factice qui rend exactement ce que le document contient."""

    def __init__(self, document: str):
        self.reponse = json.dumps({
            cle: {"valeur": valeur, "page": page, "extrait": extrait}
            for cle, (page, valeur, extrait) in LECTURES[document].items()
        })

    def extraire(self, pages, consigne):
        return self.reponse


def texte(document: str) -> str:
    return "\n".join(texte_du_document((DOSSIER / "documents" / document).read_bytes(), document))


def client_api(dossier: Path) -> TestClient:
    return TestClient(create_app(dossier), base_url="http://127.0.0.1:8765")


# --- Les exemples


def test_les_fichiers_livres_sont_ceux_que_le_code_fabrique():
    livres = {
        str(f.relative_to(DOSSIER).as_posix()): f.read_bytes()
        for f in DOSSIER.rglob("*") if f.is_file() and f.name != ".DS_Store"
    }
    assert livres == fichiers()


@pytest.mark.parametrize("document", DOCUMENTS)
def test_une_lecture_fidele_retrouve_toutes_les_valeurs(document):
    octets = (DOSSIER / "documents" / document).read_bytes()
    lecture = lire(octets, document, LectureFidele(document))
    assert lecture.refus is None and lecture.ecartees == [] and lecture.avertissements == []
    assert {c: v.valeur for c, v in lecture.valeurs.items()} == {
        c: valeur for c, (_, valeur, _) in LECTURES[document].items()}
    assert len(lecture.valeurs) >= 3


@pytest.mark.parametrize("document", DOCUMENTS)
def test_chaque_page_se_dit_fictive_et_ne_nomme_qu_un_personnage(document):
    pages = texte_du_document((DOSSIER / "documents" / document).read_bytes(), document)
    assert all(MENTION in page for page in pages)
    noms = set(re.findall(r"\b([A-Z][a-zé]+) ([A-Z]{3,})\b", "\n".join(pages)))
    assert len(noms) == 1 and noms <= set(PERSONNAGES)


@pytest.mark.parametrize("document", DOCUMENTS)
def test_aucune_coordonnee_dans_les_documents(document):
    contenu = texte(document)
    assert not re.search(r"@|\bFR\d{2}\b|\b(?:rue|avenue|boulevard|siret|siren|iban)\b", contenu, re.I)
    # Le plus long nombre est un code postal : ni numéro fiscal, ni téléphone, ni compte.
    assert max(len(n) for n in re.findall(r"\d+", contenu)) == 5


@pytest.mark.parametrize("chemin", FICHES, ids=lambda c: c.stem)
def test_une_fiche_s_enregistre_se_relit_et_preremplit(chemin, tmp_path):
    fiche = json.loads(chemin.read_text(encoding="utf-8"))
    assert (fiche["prenom"], fiche["nom"]) in PERSONNAGES
    # Le fichier copié tel quel dans le dossier des clients, sous son identifiant.
    (tmp_path / "clients").mkdir()
    shutil.copy(chemin, tmp_path / "clients" / f"{fiche['id']}.json")
    assert Stockage(tmp_path).lire(fiche["id"]).nom == fiche["nom"]
    api = client_api(tmp_path)
    assert api.get("/clients").json()["illisibles"] == []
    valeurs = api.get(f"/clients/{fiche['id']}/preremplissage/diagnostic_ir").json()["valeurs"]
    assert {"situation", "annee_revenus"} <= set(valeurs)


def test_l_impot_de_l_avis_est_celui_du_calculateur():
    lu = {cle: valeur for cle, (_, valeur, _) in LECTURES["avis-impot-buffett.pdf"].items()}
    resultat = calculer("diagnostic_ir", {
        "situation": "couple", "enfants": lu["enfants_a_charge"], "annee_revenus": lu["annee_revenus"],
        "salaires_1": lu["revenu_salaires"], "salaires_2": lu["revenu_salaires_conjoint"],
        "revenus_fonciers": lu["revenu_foncier_net"],
    })
    chiffres = {k["libelle"]: re.sub(r"\D", "", k["valeur"]) for k in resultat["kpis"]}
    assert chiffres["Impôt sur le revenu net"] == str(lu["impot_net"])
    assert chiffres["Tranche marginale"] == lu["tmi"]


# --- La documentation


def test_le_readme_liste_les_calculateurs_du_catalogue():
    lisez_moi = (RACINE / "README.md").read_text(encoding="utf-8")
    partie = lisez_moi.split(f"## Les {len(CALCULATEURS)} calculateurs\n")[1].split("\n## ")[0]
    lus: dict[str, list[str]] = {}
    for ligne in partie.splitlines():
        if ligne.startswith("**"):
            famille = lus.setdefault(ligne.strip("*"), [])
        elif ligne.startswith("- "):
            famille.append(ligne[2:])
    attendus: dict[str, list[str]] = {}
    for c in CALCULATEURS:
        attendus.setdefault(FAMILLE_DU_CALCULATEUR[c.cle], []).append(c.nom)
    assert lus == attendus


@pytest.mark.parametrize("nom", ["README.md", "INSTALLATION.md", "docs/piocher.md", "CLAUDE.md"])
def test_les_fichiers_cites_existent(nom):
    contenu = (RACINE / nom).read_text(encoding="utf-8")
    liens = re.findall(r"\]\((?!http|#)([^)#]+)", contenu)
    cites = re.findall(
        r"`((?:moteur|api|app|exemples|outils|docs)/[\w./-]*|(?:LICENCE|README|requirements)[\w.-]*)`", contenu)
    base = (RACINE / nom).parent
    assert [x for x in liens if not (base / x).exists()] == []
    # Les fichiers que le lecteur crée en suivant la recette.
    assert [x for x in cites if not (RACINE / x).exists() and not x.endswith(CREES_PAR_LA_RECETTE)] == []


def blocs(langage: str, titre: str) -> list[str]:
    partie = PIOCHER.split(f"\n## {titre}")[1].split("\n## ")[0]
    return re.findall(rf"```{langage}\n(.*?)```", partie, re.S)


def test_recette_curl(tmp_path):
    (commande,) = blocs("bash", "1.")
    adresse = re.search(r"http://\S+", commande)[0]
    corps = re.search(r"-d '(.*)'", commande)[1]
    nom, valeur = re.search(r"-H '(.*?): (.*?)'", commande).groups()
    reponse = client_api(tmp_path).post(urlparse(adresse).path, content=corps, headers={nom: valeur})
    assert reponse.json()["kpis"][0]["valeur"].startswith("4")


def test_recettes_python_de_l_api(tmp_path, monkeypatch, capsys):
    """Les deux scripts, l'un après l'autre, contre une API sans clients."""
    api = client_api(tmp_path)

    class Reponse:
        def __init__(self, r):
            assert r.status_code < 300, r.text
            self.read = lambda: r.content

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    def ouvrir(demande):
        return Reponse(api.request(
            demande.get_method(), demande.selector, content=demande.data, headers=dict(demande.headers)))

    monkeypatch.setattr("urllib.request.urlopen", ouvrir)
    monkeypatch.chdir(RACINE)
    appel, creation = blocs("python", "1.")
    exec(compile(appel + creation, "docs/piocher.md", "exec"), {})  # noqa: S102
    sortie = capsys.readouterr().out
    assert "droit_partage : Droit de partage" in sortie and "Droit de partage : 4" in sortie
    assert "Client créé : Warren BUFFETT" in sortie
    assert [c["nom"] for c in api.get("/clients").json()["clients"]] == ["BUFFETT"]


@pytest.mark.parametrize("titre", ["2.", "Prendre un seul morceau"])
def test_recettes_du_moteur(titre):
    (script,) = blocs("python", titre)
    r = subprocess.run([sys.executable, "-c", script], cwd=RACINE, capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"}, check=False)
    assert r.returncode == 0, r.stderr
    assert re.search(r"4\s?620", r.stdout)


def test_recette_du_nouveau_calculateur(tmp_path):
    """La recette, appliquée mot pour mot à une copie du dépôt, passe tous les tests qui la concernent."""
    sans_caches = shutil.ignore_patterns("__pycache__", "*.egg-info", ".pytest_cache", "local")
    for dossier in ("moteur", "api", "outils", "exemples"):
        shutil.copytree(RACINE / dossier, tmp_path / dossier, ignore=sans_caches)
    (tmp_path / "docs").mkdir()
    for fichier in ("README.md", "docs/piocher.md"):
        shutil.copy(RACINE / fichier, tmp_path / fichier)
    paquet = "moteur/calculateurs_charlie"
    (module, importation, branchement, carte, famille, requis,
     mots, lecture, poseur, reference, liste) = blocs("python", "3.")
    (ligne_readme,) = blocs("markdown", "3.")
    (tmp_path / paquet / "calcul/mes_calculs.py").write_text(module, encoding="utf-8")

    def inserer(fichier: str, repere: str, ajout: str, *, avant: bool = False) -> None:
        chemin = tmp_path / fichier
        contenu = chemin.read_text(encoding="utf-8")
        assert contenu.count(repere) == 1, f"repère introuvable dans {fichier}"
        chemin.write_text(contenu.replace(repere, ajout + repere if avant else repere + ajout), encoding="utf-8")

    calculs, cartes = f"{paquet}/calcul/__init__.py", f"{paquet}/boite_a_outils/catalogue.py"
    phrases = f"{paquet}/boite_a_outils/comprehension.py"
    inserer(calculs, "from calculateurs_charlie.horloge import aujourd_hui, horloge_temporaire\n", importation)
    inserer(calculs, "CALCULS: dict[str, Callable[[dict], Presentation]] = {\n", branchement)
    inserer(cartes, ")\nFAMILLE_DU_CALCULATEUR", carte, avant=True)
    inserer(cartes, "FAMILLE_DU_CALCULATEUR = {\n", famille)
    inserer(phrases, "_CHAMPS_REQUIS_POUR_LANCER: dict[str, tuple[str | tuple[str, ...], ...]] = {\n", requis)
    inserer(phrases, "_LEXIQUE: dict[str, tuple[tuple[str, int], ...]] = {\n", mots)
    inserer(phrases, "_POSEURS = {\n", lecture, avant=True)
    inserer(phrases, "_POSEURS = {\n", poseur)
    inserer("moteur/tests/socle/boite_a_outils/test_catalogue.py",
            "    assert set(cles_calculateurs()) == {\n", liste)
    lisez_moi = tmp_path / "README.md"
    texte_lu = lisez_moi.read_text(encoding="utf-8").replace("Les 36 calculateurs", "Les 37 calculateurs")
    lisez_moi.write_text(re.sub(r"(\*\*Épargne et retraite\*\*\n\n(?:- .*\n)+)", rf"\1{ligne_readme}", texte_lu),
                         encoding="utf-8")

    env = {**os.environ, "PYTHONUTF8": "1",
           "PYTHONPATH": os.pathsep.join(str(tmp_path / d) for d in ("moteur", "api"))}

    def executer(*arguments: str) -> str:
        r = subprocess.run([sys.executable, *arguments], cwd=tmp_path, env=env, capture_output=True,
                           text=True, encoding="utf-8", check=False)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
        return r.stdout

    executer("-c", reference)
    essai = """
import json
from fastapi.testclient import TestClient
from club_api.main import create_app
api = TestClient(create_app(), base_url="http://127.0.0.1:8765")
carte = next(c for c in api.get("/calculateurs").json() if c["cle"] == "rendement_reel")
calcul = lambda **p: api.post("/calculateurs/rendement_reel", json={"parametres": p}).json()
print(json.dumps([carte, calcul(rendement_pct=4, inflation_pct=2), calcul(rendement_pct=4)]))
"""
    carte_lue, resultat, refus = json.loads(executer("-c", essai))
    assert carte_lue["famille"] == "Épargne et retraite"
    assert carte_lue["requis"] == [["rendement_pct"], ["inflation_pct"]]
    assert resultat["kpis"][0]["valeur"] == "1,96 %"
    assert refus["refus"] == "Il manque le rendement ou l'inflation."
    # Tous les tests qui parcourent le catalogue. La recette elle-même ne se rejoue pas ici.
    executer("-m", "pytest", "-q", "-p", "no:cacheprovider", "moteur/tests/test_calcul.py",
             "moteur/tests/test_frontieres.py", "moteur/tests/socle/boite_a_outils")
    executer("-m", "pytest", "-q", "-p", "no:cacheprovider", "api/tests/test_routes.py")
    executer("-m", "pytest", "-q", "-p", "no:cacheprovider", "outils/test_exemples.py", "-k", "readme_liste")


# --- L'installation


def nom_simple(nom: str) -> str:
    return re.sub(r"[-_.]+", "-", nom).lower()


def composants_figes() -> dict[str, str]:
    lignes = (RACINE / "requirements.txt").read_text(encoding="utf-8").splitlines()
    demandes = [Requirement(l) for l in lignes if l and not l.startswith("#")]
    assert all(re.fullmatch(r"==[\w.]+", str(d.specifier)) for d in demandes), "une version n'est pas exacte"
    return {nom_simple(d.name): str(d.specifier)[2:] for d in demandes if d.marker is None or d.marker.evaluate()}


def test_les_composants_python_sont_tous_figes():
    """Tout ce que l'API et le moteur demandent, de proche en proche, et rien d'autre."""
    figes = composants_figes()
    vus: set[str] = set()

    def suivre(demande: Requirement) -> None:
        nom = nom_simple(demande.name)
        assert nom in figes and demande.specifier.contains(figes[nom]), f"{demande} : absent ou incompatible"
        if nom in vus:
            return
        vus.add(nom)
        for suite in map(Requirement, metadata.requires(nom) or []):
            if suite.marker is None or suite.marker.evaluate({"extra": ""}):
                suivre(suite)

    for dossier in ("api", "moteur"):
        projet = tomllib.loads((RACINE / dossier / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        for ligne in projet["dependencies"]:
            suivre(Requirement(ligne))
    assert vus == set(figes)


def test_l_adresse_du_depot_est_a_un_seul_endroit():
    nombre = sum(
        (RACINE / nom).read_text(encoding="utf-8").count("ADRESSE_DU_DEPOT")
        for nom in ("README.md", "INSTALLATION.md", "docs/piocher.md", "CLAUDE.md", "lancer.mjs"))
    assert nombre <= 1


def test_les_lanceurs_ont_les_fins_de_ligne_de_leur_systeme():
    assert b"\r" not in (RACINE / "Lancer Calculateurs.command").read_bytes()
    bat = (RACINE / "Lancer Calculateurs.bat").read_bytes()
    assert bat.count(b"\n") == bat.count(b"\r\n") and bat.isascii()


@pytest.mark.skipif(shutil.which("node") is None, reason="Node n'est pas installé")
def test_le_journal_ne_recopie_aucune_donnee():
    lignes = {
        "INFO:     Application startup complete.": "INFO:     Application startup complete.",
        "ModuleNotFoundError: No module named 'fastapi'": "ModuleNotFoundError: No module named 'fastapi'",
        '  File "/x/calcul.py", line 12, in calculer': '  File "/x/calcul.py", line 12, in calculer',
        "calculateur donation : erreur inattendue": "calculateur donation : erreur inattendue",
        "ValueError: montant 420000 de Warren BUFFETT": "ValueError (message non recopié)",
        "decimal.InvalidOperation: 420000": "decimal.InvalidOperation (message non recopié)",
        "Error: rémunération 60000": "Error (message non recopié)",
        "fiche client illisible, laissée de côté : BUFFETT.json": "fiche client illisible",
        "moteur social : évaluation en échec Error: 60000": "moteur social : évaluation en échec",
        "    montant = 420000": None,
        "Warren BUFFETT, 420 000 €": None,
        "  revenu: 420000,": None,
    }
    programme = (
        "import { ligneSansDonnees } from './outils/journal_sans_donnees.mjs';"
        "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(ligneSansDonnees)))")
    r = subprocess.run(["node", "--input-type=module", "-e", programme, json.dumps(list(lignes))],
                       cwd=RACINE, capture_output=True, text=True, encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    assert dict(zip(lignes, json.loads(r.stdout))) == lignes
