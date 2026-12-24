# Installer les calculateurs

L'outil fonctionne sur Mac (macOS 13 ou plus récent) et sur Windows (10 ou 11, 64 bits). Il demande
deux logiciels gratuits, Node.js et Python, et une connexion internet pour l'installation.

## Avec Claude Code

Ouvrez Claude Code, puis collez ce texte :

```text
Installe les calculateurs patrimoniaux sur mon ordinateur.
Adresse du dépôt : ADRESSE_DU_DEPOT
Range-le dans un nouveau dossier de mon dossier personnel, jamais sur le Bureau, dans Documents ou
dans un espace synchronisé (iCloud, OneDrive, Dropbox) : il contiendra des données de clients.
Récupère-le avec git. Si git manque, propose-moi de l'installer, ou télécharge le ZIP du dépôt.
Lis ensuite son fichier INSTALLATION.md, partie « Pour l'assistant », et suis-la étape par étape.
Je suis conseiller en gestion de patrimoine, pas développeur : explique-moi simplement ce que tu
fais, en français, et demande-moi avant d'installer un logiciel.
```

## À la main

1. **Installez Node.js.** Prenez la version LTS sur <https://nodejs.org/fr/download>. L'outil demande
   la version 20.9 ou plus récente.
2. **Installez Python.** Prenez la version 3.14 sur <https://www.python.org/downloads/>. L'outil
   demande la version 3.12 ou plus récente. Sous Windows, cochez « Add python.exe to PATH » dans la
   première fenêtre de l'installeur.
3. **Récupérez le dossier de l'outil.** Sur la page du dépôt, cliquez sur « Code » puis « Download
   ZIP ». Décompressez le fichier.
4. **Rangez ce dossier hors des espaces synchronisés** : iCloud, OneDrive, Dropbox. Il contiendra vos
   fiches clients et votre clé d'IA, qui partiraient sinon dans ce cloud. Le Bureau et Documents sont
   souvent synchronisés. Créez plutôt un dossier « Outils » dans votre dossier personnel : sur Mac, celui
   qui porte votre nom dans le Finder ; sous Windows, `C:\Utilisateurs\` suivi de votre nom.
5. **Lancez l'outil.** Dans ce dossier, double-cliquez sur « Lancer Calculateurs.command » (Mac) ou
   « Lancer Calculateurs.bat » (Windows).

Le premier lancement installe les composants : comptez de une à cinq minutes selon votre connexion.
Les suivants prennent quelques secondes. Le navigateur s'ouvre quand l'outil est prêt.

**Gardez la fenêtre noire ouverte** : la fermer arrête l'outil.

### L'ordinateur refuse d'ouvrir le fichier

- **Mac** : ouvrez Réglages Système, puis « Confidentialité et sécurité ». En bas de la page, le
  fichier bloqué est nommé : cliquez sur « Ouvrir quand même ».
- **Mac, « vous n'avez pas les autorisations »** : ouvrez le Terminal, tapez `chmod +x ` avec l'espace à la
  fin, glissez le fichier « Lancer Calculateurs.command » dans la fenêtre, puis validez avec Entrée.
- **Windows** : dans la fenêtre bleue, cliquez sur « Informations complémentaires », puis sur
  « Exécuter quand même ».

### L'outil ne démarre pas

La fenêtre dit ce qui manque. Le détail est dans `journaux/dernier-demarrage.txt`. Ce fichier ne
contient aucune donnée de client : vous pouvez le montrer à la personne qui vous aide, ou à Claude Code.

| Message | Que faire |
|---|---|
| Il manque Node.js, ou Python | Installez-le à l'adresse indiquée, puis relancez. |
| Un autre logiciel utilise le port | Fermez ce logiciel ou redémarrez l'ordinateur. |
| Une partie de l'outil tourne encore | L'outil a été coupé brutalement. Redémarrez l'ordinateur. |
| L'installation a échoué | Vérifiez la connexion, puis relancez : l'installation reprend. |

Si l'outil s'ouvre dans le navigateur alors que sa fenêtre noire n'existe plus, il a été coupé
brutalement et tourne encore. Redémarrez l'ordinateur pour l'arrêter.

## Mettre à jour, déplacer, retirer

**Fermez d'abord l'outil**, en fermant sa fenêtre noire.

- **Mettre à jour** : avec git, `git pull` dans le dossier. Avec un ZIP, téléchargez le nouveau et
  copiez-y le dossier `donnees` de l'ancien. Relancez ensuite : l'outil se prépare de nouveau.
- **Déplacer** : déplacez le dossier entier, toujours hors des espaces synchronisés.
- **Retirer** : supprimez le dossier. Vos fiches clients et votre clé, dans `donnees`, partent avec.

## Pour l'assistant

Cette partie s'adresse à Claude Code, ou à un autre assistant, chargé de l'installation.

Le conseiller n'est pas développeur. Parlez-lui en français, sans jargon.

- Ne lancez jamais `sudo` et ne tapez aucun mot de passe.
- Demandez son accord avant d'installer un logiciel.
- N'écrivez rien hors du dossier de l'outil.
- Ce dossier ne doit pas être dans un espace synchronisé (iCloud, OneDrive, Dropbox). S'il l'est, dites
  pourquoi et proposez de le déplacer avant de continuer.
- N'ouvrez pas le dossier `donnees` : il contient ses clients et sa clé.
- Si une étape échoue deux fois, arrêtez-vous et expliquez l'erreur en une phrase.

1. **Vérifiez les logiciels.** `node --version` doit donner 20.9 ou plus. `python3 --version` (Mac) ou
   `py --version` (Windows) doit donner 3.12 ou plus. S'il en manque un, proposez :
   - git, facultatif si le dépôt vient d'un ZIP : `xcode-select --install` sur Mac, `winget install Git.Git`
     sous Windows ;
   - Mac avec Homebrew : `brew install node python@3.14` ;
   - Windows : `winget install OpenJS.NodeJS.LTS` et `winget install Python.Python.3.14` ;
   - sinon, l'installation à la main décrite plus haut.
2. **Préparez l'outil** depuis son dossier. Prévenez que cela peut durer cinq minutes, et laissez dix
   minutes à la commande :

   ```bash
   node lancer.mjs --preparer
   ```

   Elle finit par « Les calculateurs sont installés et prêts à démarrer. ».
3. **Démarrez-le dans sa propre fenêtre**, pas dans votre session, qui l'arrêterait en se fermant :
   - Mac : `open "Lancer Calculateurs.command"`
   - Windows : `cmd /c start "" "Lancer Calculateurs.bat"`
4. **Vérifiez** que `http://127.0.0.1:8765/sante` et `http://127.0.0.1:3765` répondent.
5. **Dites au conseiller** comment relancer l'outil (double-clic sur « Lancer Calculateurs »), que
   fermer la fenêtre l'arrête, et que la clé d'IA est facultative et se saisit dans Réglages.
   Ne lui demandez pas cette clé.
