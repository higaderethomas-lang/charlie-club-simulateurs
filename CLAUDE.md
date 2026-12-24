# Pour Claude Code

Trente-six calculateurs patrimoniaux français, sur le poste de l'utilisateur. La personne qui vous parle
est sans doute conseiller en gestion de patrimoine, pas développeur : répondez en français, simplement.

## Où est quoi

- `moteur/calculateurs_charlie/` : les calculs, en Python, sans réseau. L'entrée est `calcul.calculer(cle, parametres)`.
- `moteur/calculateurs_charlie/boite_a_outils/catalogue.py` : les calculateurs et leurs champs. L'écran et l'API en découlent.
- `api/club_api/` : l'API locale (port 8765), les fiches clients, la lecture de documents.
- `app/` : les écrans, en Next.js (port 3765), et les règles de l'URSSAF.
- `docs/piocher.md` : appeler l'API, importer le moteur, ajouter un calculateur.
- `INSTALLATION.md` : l'installation, avec une partie écrite pour vous.

## Règles

- N'ouvrez pas `donnees/` et n'en recopiez rien : ce sont les clients et la clé d'IA de l'utilisateur.
- Pour essayer, prenez les clients fictifs de `exemples/`.
- Ne changez pas un barème sans sa source officielle (texte de loi, BOFiP, URSSAF) et son année.
- Un calcul nouveau ou modifié a un test, avec des cas vérifiés à la main. Un exemple publié s'ajoute à
  `moteur/calculateurs_charlie/temoins.json` : il est testé, et montré à la page Vérifications.
- Un calcul impossible rend un refus en français, jamais un chiffre faux.
- L'API n'a pas de mot de passe : elle reste sur `127.0.0.1`.

## Lancer et tester

```bash
node lancer.mjs                       # tout installer et démarrer
node outils/verifier.mjs              # tous les tests à la fois, en moins d'une minute
environnement-python/bin/python -m pytest moteur -k credit     # un seul sujet
cd app && npx vitest run src/lib/format.test.ts                # un seul fichier
```

Sous Windows, le Python est `environnement-python\Scripts\python`.
Après un changement dans `app/`, relancez l'outil : il prépare l'écran de nouveau. Après un changement
dans `moteur/` ou `api/`, un simple redémarrage suffit.
