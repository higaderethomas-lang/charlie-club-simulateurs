# Se servir du code dans son propre outil

Trois façons de réutiliser ce dépôt, de la plus simple à la plus complète :

1. [appeler l'API](#1-appeler-lapi-depuis-un-autre-outil) depuis un script ou un autre outil ;
2. [importer le moteur](#2-utiliser-le-moteur-dans-un-script) dans un script Python, sans rien lancer ;
3. [ajouter un calculateur](#3-ajouter-un-calculateur) au catalogue.

Vous pouvez aussi [prendre un seul morceau](#prendre-un-seul-morceau). Les exemples de cette page sont
exécutés par les tests du dépôt.

## 1. Appeler l'API depuis un autre outil

Lancez l'outil. L'API répond alors sur `http://127.0.0.1:8765`, depuis cet ordinateur seulement. Sa
documentation est à l'adresse <http://127.0.0.1:8765/docs> : chaque route s'y essaie.

Dans un terminal, sur Mac :

```bash
curl -s http://127.0.0.1:8765/calculateurs/droit_partage \
  -H 'Content-Type: application/json' \
  -d '{"parametres": {"actif_net_partage": 420000, "nature": "divorce_pacs"}}'
```

En Python, sans rien installer :

```python
import json
from urllib.request import Request, urlopen

API = "http://127.0.0.1:8765"


def appeler(chemin, corps=None):
    donnees = None if corps is None else json.dumps(corps).encode()
    demande = Request(API + chemin, data=donnees, headers={"Content-Type": "application/json"})
    with urlopen(demande) as reponse:
        return json.load(reponse)


# Les calculateurs, et les champs de l'un d'eux.
for c in appeler("/calculateurs"):
    print(c["cle"], ":", c["nom"])
    if c["cle"] == "droit_partage":
        print([champ["cle"] for champ in c["champs"]])

resultat = appeler("/calculateurs/droit_partage", {
    "parametres": {"actif_net_partage": 420000, "nature": "divorce_pacs"},
})
if "refus" in resultat:
    print("Calcul refusé :", resultat["refus"])
else:
    for chiffre in resultat["kpis"]:
        print(chiffre["libelle"], ":", chiffre["valeur"])
```

Trois choses à savoir :

- un calcul refusé répond normalement, avec une phrase dans `refus` ;
- les montants reviennent déjà écrits en français, prêts à afficher ;
- une page web d'un autre site ne peut pas appeler l'API. C'est voulu : elle donne accès à vos clients.

D'autres routes rendent service à un outil :

| Route | Ce qu'elle donne |
|---|---|
| `POST /comprendre` | le calculateur et les réponses reconnus dans une phrase, sans IA |
| `GET /clients/{identifiant}/preremplissage` | ce que la fiche remplit dans chaque calculateur, en une fois |
| `GET /clients/{identifiant}/pistes` | les sujets à étudier avec ce client, chiffrés et classés |
| `GET /clients/{identifiant}/examen` | les mêmes pistes, les questions qui en ouvriraient d'autres, et les sujets sans objet |
| `GET /clients/{identifiant}/plans` | les trois plans recalculés, et le coût d'un an d'attente |
| `PUT /clients/{identifiant}/suivi/{piste}` | retenir, écarter ou terminer une piste |
| `GET /a-faire` | les échéances et les pistes retenues de tous les clients, et la veille |
| `GET /elements-client` | ce qui se décrit dans une fiche : biens, crédits, contrats, sociétés, donations |
| `GET /clients/{identifiant}/preparation` | les questions à poser et les documents à demander |
| `POST /clients/{identifiant}/frise` | ses grandes dates et son patrimoine année par année. `{}` prend les hypothèses proposées |
| `GET /verifications` | les exemples officiels refaits, avec le chiffre publié et le chiffre calculé |

### Créer un client d'exemple

À la suite du script précédent, ces lignes ajoutent un client fictif à votre liste. Lancez-les depuis le
dossier de l'outil.

```python
from pathlib import Path

fiche = json.loads(Path("exemples/clients/warren-buffett.json").read_text(encoding="utf-8"))
del fiche["id"]  # l'API donne son propre identifiant
client = appeler("/clients", fiche)
print("Client créé :", client["prenom"], client["nom"])
```

Il se supprime depuis l'écran Clients.

## 2. Utiliser le moteur dans un script

Le moteur est du Python sans réseau ni base de données. Il ne demande qu'un paquet, `pydantic`. Rien
n'est à lancer. Enregistrez ce script à la racine du dépôt :

```python
import sys

sys.path.insert(0, "moteur")
from calculateurs_charlie.calcul import calculer

resultat = calculer("droit_partage", {"actif_net_partage": 420_000, "nature": "divorce_pacs"})
print(resultat.get("refus") or resultat["kpis"][0]["valeur"])
```

Lancez-le avec le Python de l'outil : `environnement-python/bin/python mon-script.py` sur Mac,
`environnement-python\Scripts\python mon-script.py` sous Windows.

Les noms des paramètres sont dans `moteur/calculateurs_charlie/boite_a_outils/catalogue.py`, ou dans la
réponse de `GET /calculateurs`.

**Deux calculateurs font exception** : `remuneration_dirigeant` et `comparaison_statuts_dirigeant`. Leurs
cotisations viennent des règles de l'URSSAF, que l'application exécute. Lancez l'outil avant de les
appeler. Sans lui, ils répondent par un refus.

## 3. Ajouter un calculateur

L'exemple calcule le rendement d'un placement une fois l'inflation retirée. L'écran, le formulaire et l'API
suivent sans autre changement. Voici tous les fichiers à toucher :

| Fichier | Ce qu'on y met |
|---|---|
| `moteur/calculateurs_charlie/calcul/mes_calculs.py` | le calcul, dans un nouveau fichier |
| `moteur/calculateurs_charlie/calcul/__init__.py` | le branchement |
| `moteur/calculateurs_charlie/boite_a_outils/catalogue.py` | la carte, le formulaire et la famille |
| `moteur/calculateurs_charlie/boite_a_outils/comprehension.py` | les champs obligatoires et la phrase d'exemple |
| `moteur/tests/references/rendement_reel.json` | le cas de référence, dans un nouveau fichier |
| `moteur/tests/socle/boite_a_outils/test_catalogue.py` | la liste des calculateurs |
| `README.md` | la liste des calculateurs et leur nombre |

### Le calculateur

**Le calcul.** Créez `moteur/calculateurs_charlie/calcul/mes_calculs.py` :

```python
"""Mes calculateurs."""

from calculateurs_charlie.boite_a_outils.presentation import Kpi, Presentation
from calculateurs_charlie.calcul.saisie import CalculRefuse, lire_nombre
from calculateurs_charlie.texte.formats_fr import pct


def calcul_rendement_reel(p: dict) -> Presentation:
    """Le rendement d'un placement une fois l'inflation retirée."""
    rendement, inflation = lire_nombre(p, "rendement_pct"), lire_nombre(p, "inflation_pct")
    if rendement is None or inflation is None:
        raise CalculRefuse("Il manque le rendement ou l'inflation.")
    if inflation <= -100:
        raise CalculRefuse("L'inflation doit être supérieure à -100 %.")
    reel = ((1 + rendement / 100) / (1 + inflation / 100) - 1) * 100
    return Presentation(
        kpis=(Kpi("Rendement réel", pct(reel, 2)),),
        lecture=(f"Avec {pct(inflation, 2)} d'inflation, un placement à {pct(rendement, 2)} rapporte "
                 f"{pct(reel, 2)} par an en pouvoir d'achat.",),
        hypotheses=("Rendement et inflation constants, avant impôts.",),
    )
```

**Le branchement.** Dans `moteur/calculateurs_charlie/calcul/__init__.py`, ajoutez l'import sous les
autres :

```python
from calculateurs_charlie.calcul import mes_calculs
```

puis une ligne dans `CALCULS` :

```python
    "rendement_reel": mes_calculs.calcul_rendement_reel,
```

**La carte et le formulaire.** Dans `moteur/calculateurs_charlie/boite_a_outils/catalogue.py`, ajoutez à
la fin de `CALCULATEURS` :

```python
    CalculateurInfo(
        cle="rendement_reel",
        nom="Rendement réel",
        description="Ce que rapporte un placement une fois l'inflation retirée.",
        exemple="Rendement réel d'un placement à 4 % avec 2 % d'inflation ?",
        champs=(
            ChampInfo("rendement_pct", "Rendement annuel (%)", "nombre"),
            ChampInfo("inflation_pct", "Inflation annuelle (%)", "nombre"),
        ),
    ),
```

et sa famille dans `FAMILLE_DU_CALCULATEUR` :

```python
    "rendement_reel": "Épargne et retraite",
```

**Les champs obligatoires.** Dans `moteur/calculateurs_charlie/boite_a_outils/comprehension.py`, ajoutez à
`_CHAMPS_REQUIS_POUR_LANCER` :

```python
    "rendement_reel": ("rendement_pct", "inflation_pct"),
```

**La phrase d'exemple.** Le moteur sait aussi reconnaître un calculateur dans une phrase, et les tests
vérifient que l'exemple de chaque carte trouve le sien. Dans le même fichier, ajoutez à `_LEXIQUE` les mots
qui le désignent, avec leur poids :

```python
    "rendement_reel": (("rendement reel", 5),),
```

puis, juste au-dessus de `_POSEURS`, la lecture des chiffres de la phrase :

```python
def _poser_rendement_reel(phrase: str, normale: str) -> dict[str, object]:
    taux = [float(t.replace(",", ".")) for t in _RE_POURCENT.findall(phrase)]
    return dict(zip(("rendement_pct", "inflation_pct"), taux))


```

et une ligne dans `_POSEURS` :

```python
    "rendement_reel": _poser_rendement_reel,
```

Fermez puis relancez l'outil : la carte est dans sa famille.

### Ses tests

Vérifiez d'abord le calcul à la main. Ici : 1,04 divisé par 1,02 donne 1,0196, soit 1,96 % par an.

**Le cas de référence.** Ce script, lancé depuis la racine du dépôt, enregistre ce résultat vérifié. Les
tests le comparent ensuite au calcul, à chaque changement :

```python
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, "moteur")
from calculateurs_charlie.calcul import calculer

parametres = {"rendement_pct": 4, "inflation_pct": 2}
attendu = calculer("rendement_reel", parametres, jour=date(2026, 12, 23))
assert attendu["kpis"][0]["valeur"] == "1,96 %"  # le résultat trouvé à la main
Path("moteur/tests/references/rendement_reel.json").write_text(
    json.dumps({"parametres": parametres, "attendu": attendu}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8")
```

**Les listes.** Elles se complètent à la main : un calculateur ajouté ou perdu par erreur fait échouer les
tests. Dans `moteur/tests/socle/boite_a_outils/test_catalogue.py`, ajoutez à la liste de
`test_la_liste_des_calculateurs_est_complete` :

```python
        "rendement_reel",
```

Dans `README.md`, remplacez le titre « Les 36 calculateurs » par « Les 37 calculateurs », et ajoutez à la fin
de la famille « Épargne et retraite » :

```markdown
- Rendement réel
```

Lancez enfin les tests, avec les commandes de `CLAUDE.md`. Aucun autre ne compte les calculateurs. Le nombre
36 reste écrit dans quelques phrases de présentation, à corriger si vous publiez votre version.

## Prendre un seul morceau

| Dossier | Ce qu'il contient | Ce qu'il lui faut |
|---|---|---|
| `moteur/calculateurs_charlie/` | les barèmes et les 36 calculs | Python 3.12 et `pydantic` |
| `moteur/calculateurs_charlie/fiscalite/` | un fichier par impôt : succession, plus-value, IFI | le reste de `calculateurs_charlie` |
| `api/club_api/` | les routes, les fiches clients, la clé d'IA | `moteur/` et `requirements.txt` |
| `api/club_api/lecture/` | la lecture d'un document par une IA, vérifiée par le code | `api/`, `moteur/` et une clé d'IA |
| `app/src/` | les écrans | l'API lancée |
| `app/src/lib/moteur-social/` | l'appel aux règles de l'URSSAF, en TypeScript | trois paquets npm : `publicodes`, `modele-as`, `modele-ti` |
| `exemples/` | trois clients fictifs et leurs documents | rien |
| `outils/` | la fabrique des exemples et un contrôle avant publication | Python |

Pour reprendre un calcul, copiez le dossier `calculateurs_charlie` entier et n'importez que ce qui vous
sert. Ses fichiers s'appellent entre eux : un fichier seul ne marche pas toujours. Par exemple, le droit
de partage sans la mise en forme du résultat :

```python
import sys

sys.path.insert(0, "moteur")
from calculateurs_charlie.fiscalite.droit_partage import calculer_droit_partage

print(calculer_droit_partage(actif_net_partage=420_000, nature="divorce_pacs"))
```

Avec Claude Code, une demande suffit souvent : « Reprends le calcul des droits de donation de ce dépôt
dans mon outil, avec ses tests. » Ces tests sont dans `moteur/tests/`.

Gardez avec le code les fichiers `LICENCE` et `LICENCES-TIERS.md`. Les barèmes changent chaque année :
notez l'année de ceux que vous reprenez.
