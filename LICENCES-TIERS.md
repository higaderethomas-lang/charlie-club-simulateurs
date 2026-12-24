# Licences de tiers

Les cotisations du dirigeant sont calculées par les règles publiques de l'URSSAF, publiées sur npm
sous licence MIT et installées sans modification :

| Paquet | Version | Source |
|---|---|---|
| `publicodes` | 1.10.3 | https://github.com/publicodes/publicodes |
| `modele-as` | 0.1.0 | https://github.com/betagouv/mon-entreprise |
| `modele-ti` | 0.1.0 | https://github.com/betagouv/mon-entreprise |

Les deux dépôts portent la même licence :

```
MIT License

Copyright (c) 2018-2021 beta.gouv.fr

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Police

L'application s'affiche en Inter, dont le fichier est dans `app/src/app/polices/`. Elle est
distribuée sous licence SIL Open Font License 1.1, copiée à côté d'elle dans `LICENCE-Inter.txt`.
Source : https://github.com/rsms/inter

## Icônes

Les icônes viennent du paquet npm `lucide-react`, sous licence ISC. Source :
https://github.com/lucide-icons/lucide

## Données publiques livrées avec le moteur

Ces fichiers sont dans le dépôt, sous une forme réduite aux colonnes utiles.

| Fichier, dans `moteur/calculateurs_charlie/` | Source | Licence |
|---|---|---|
| `texte/donnees/communes_2026.csv.gz` | Insee, Code officiel géographique 2026 (https://www.data.gouv.fr/datasets/code-officiel-geographique-1) ; La Poste, Base officielle des codes postaux (https://www.data.gouv.fr/datasets/base-officielle-des-codes-postaux) | Licence Ouverte |
| `texte/donnees/pcs2020_2026.csv.gz` | Insee, nomenclature PCS 2020, matrice de codification 2026 (https://www.nomenclature-pcs.fr) | Licence Ouverte 2.0, celle des contenus de l'Insee |
| `fiscalite/donnees/zonage_abc_2026-06-26.csv.gz` | Ministère de la Transition écologique, Liste des communes selon le zonage ABC (https://www.data.gouv.fr/datasets/liste-des-communes-selon-le-zonage-abc), en vigueur le 26 juin 2026 | Licence Ouverte 2.0 |
| `fiscalite/donnees/communes_action_coeur_de_ville_2025-09-24.csv.gz` | Agence nationale de la cohésion des territoires, Programme Action cœur de ville (https://www.data.gouv.fr/datasets/programme-action-coeur-de-ville), version du 24 septembre 2025 | Licence Ouverte 2.0 |
| `fiscalite/donnees/communes_ort_2026-10-26.csv.gz` | Ministère de la Cohésion des territoires, Liste des communes couvertes par des opérations de revitalisation de territoire (https://www.data.gouv.fr/datasets/liste-des-communes-couvertes-par-des-operations-de-revitalisation-de-territoire), relevée le 26 octobre 2026 | Licence Ouverte 2.0 |

Texte de la Licence Ouverte 2.0 : https://www.etalab.gouv.fr/licence-ouverte-open-licence

## Composants installés au premier lancement

Ils ne sont pas dans le dépôt : le lanceur les télécharge depuis npm et PyPI, et chacun arrive avec sa
licence. Les versions exactes sont dans `app/package-lock.json` et `requirements.txt`.

| Composant | Rôle | Licence |
|---|---|---|
| `next`, `react`, `react-dom` | l'application | MIT |
| `publicodes`, `modele-as`, `modele-ti` | les règles de l'URSSAF | MIT |
| `lucide-react` | les icônes | ISC |
| `fastapi`, `pydantic`, `pdfplumber` | l'API, les fiches, la lecture des PDF | MIT |
| `fastapi-offline` | la page `/docs` sans internet | MIT |
| Swagger UI et ReDoc, fournis par `fastapi-offline` | l'affichage de cette page | Apache 2.0 et MIT |
| `uvicorn`, `httpx` | le serveur de l'API, l'appel à l'IA | BSD 3 clauses |
| `python-multipart` | la réception des documents | Apache 2.0 |

Les paquets que ceux-ci demandent, et les outils de préparation et de test, sont sous licence MIT, MIT-0,
MIT-CMU, ISC, BSD, 0BSD, Apache 2.0, PSF 2.0, BlueOak 1.0.0 (`lru-cache`, `graceful-fs`), MPL 2.0 (`certifi`,
`lightningcss`), CC BY 4.0 (`caniuse-lite`) ou LGPL 3.0 ou ultérieure (libvips).

`next` installe aussi `sharp`, un outil d'images sous licence Apache 2.0, que cette application n'utilise pas.
`sharp` arrive avec la bibliothèque libvips déjà compilée, sous LGPL 3.0 ou ultérieure : dans un paquet à part
sur Mac et Linux (`@img/sharp-libvips-...`), dans le même paquet sous Windows (`@img/sharp-win32-...`).

Aucune de ces licences n'interdit un usage non commercial. Qui redistribue l'outil avec ces composants doit
joindre leurs textes de licence et, pour libvips, respecter les conditions de la LGPL.

`typescript` (Apache 2.0) et `tailwindcss` (MIT) préparent l'écran. `vitest` et `pytest` (MIT) ne servent
qu'aux tests.
