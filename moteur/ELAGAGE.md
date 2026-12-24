# Ce que le moteur contient, et ce qu'il ne contient pas

Ce moteur est extrait d'un code plus large. Il ne garde que les fonctions utiles aux 36
calculateurs et à leur préremplissage par une fiche, fonction par fonction. Les règles de calcul
et les barèmes sont ceux du code d'origine.

Deux conséquences pour qui réutilise le code :

- une fonction absente d'un module n'était appelée par aucun calculateur ;
- certains types de la fiche ont des champs qu'aucun calculateur ne lit.

## Écrit pour cette version

| Fichier | Ce qui change |
|---|---|
| `horloge.py` | donne la date du jour ; `horloge_temporaire` fixe la date d'un calcul |
| `calcul/` | `calculer` : une clé et des paramètres, un résultat ou un refus ; un module par famille du catalogue |
| `moteur_social.py` | le client du moteur URSSAF de l'application, avec la bibliothèque standard |
| `texte/fausses_contradictions.py` | compare deux listes de prénoms sur place, sans module à part |
| `__init__.py` de chaque paquet | pas de réexport, sauf le catalogue dans `boite_a_outils` : chaque module s'importe par son nom |

## Hors du moteur

- L'enregistrement des données : le moteur ne garde rien.
- Les appels à un modèle d'IA : les calculs sont déterministes.
- La lecture automatique des pièces et la production de documents.
- La comparaison de scénarios enregistrés et les études à plusieurs calculs.
- L'accès au réseau, sauf `moteur_social.py` : les deux calculateurs du dirigeant interrogent les
  règles publiques de l'URSSAF, que l'application exécute sur ce poste. Les tests rejouent des
  réponses enregistrées ; `pytest -m moteur_social` interroge l'application lancée.

## Modules gardés en partie

| Fichier | Ce qui reste |
|---|---|
| `boite_a_outils/note_calcul.py` | l'unité d'un champ et le groupement par milliers |
| `boite_a_outils/outils.py` | la validation des paramètres |
| `boite_a_outils/passif_detaille.py` | le capital restant dû |
| `boite_a_outils/retraite_au_bilan.py` | la lecture de la carrière |
| `fiscalite/lmnp_amortissement.py` | la grille d'amortissement par composants |
| `fiscalite/niches_du_foyer.py` | les constantes du dispositif Pinel |
| `patrimoine_analyse.py` | la classe énergie d'un bien |
| `connaissances/` | la nature d'une enveloppe |
| `schemas/` | la fiche et ce qu'elle contient |
| `texte/` | les normalisations que la fiche et les calculs lisent |

## Tests

Les tests des parties absentes ne sont pas repris. L'adresse d'exemple de
`tests/socle/schemas/test_fiche_client.py` est fictive.
