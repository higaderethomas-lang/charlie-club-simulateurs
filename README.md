# Calculateurs du Club

Trente-six calculateurs de gestion de patrimoine, qui tournent sur votre ordinateur. Vous pouvez les
utiliser tels quels, ou en reprendre des morceaux pour construire votre propre outil.

![L'écran d'accueil : les calculateurs rangés par famille](docs/captures/accueil-1440.png)

## Ce que fait l'outil

- **Calculer.** Choisissez un calculateur, remplissez quelques champs : le résultat vient avec son
  explication, ses hypothèses et ses références. Changez ensuite une réponse : il se met à jour aussitôt.
- **Décrire un calcul en une phrase.** Écrivez « Crédit de 300 000 € sur 20 ans à 3,4 % » dans la barre de
  recherche : l'outil reconnaît le calculateur et le remplit. Il n'utilise pas d'IA et rien ne quitte votre ordinateur.
- **Comparer des scénarios.** « Garder pour comparer » met jusqu'à trois résultats à côté du calcul en cours.
- **Tenir une fiche par client.** Les calculateurs se remplissent avec ce que la fiche contient. Vous
  voyez d'où vient chaque valeur et vous pouvez la changer.
- **Repérer les pistes.** L'onglet « Pistes » passe 77 sujets en revue à partir de la fiche : impôts, immobilier,
  épargne, transmission, protection, retraite, dirigeant, pièges. Chaque piste montre sa règle, son texte
  officiel, ses solutions comparées et la note qui la classe. L'outil dit aussi quelle question poser pour en
  ouvrir d'autres, et pourquoi un sujet ne s'applique pas. Ce sont des sujets à étudier : le conseil reste le vôtre.
- **Comparer trois plans.** Prudent, équilibré, ambitieux : l'outil combine les pistes et recalcule l'ensemble,
  car deux économies ne s'ajoutent pas toujours. La frise montre le même client sans rien faire et avec le plan.
- **Suivre ce qui est décidé.** Retenez, écartez ou terminez une piste. Les pistes retenues forment une feuille
  de route, et passent en tête du rendez-vous et du dossier.
- **Savoir quoi faire chez vos clients.** L'écran « À faire » réunit les dates proches de tous vos clients, et ceux
  qu'un changement de règle concerne.
- **Dérouler sa frise de vie.** Fin des crédits, études des enfants, retraite, transmission : déplacez un départ
  de deux ans, le patrimoine se recalcule. Tout est en euros d'aujourd'hui, et les hypothèses se changent.
- **Montrer en rendez-vous.** Le « Mode rendez-vous » affiche un sujet par écran, en grand, avec des curseurs
  à bouger avec le client. Le bouton « Montrer au client » fait de même pour un seul calcul.
- **Préparer le rendez-vous.** Une page à imprimer : les questions à poser et les documents à demander.
- **Remettre un dossier.** Cochez les parties voulues : l'outil compose un seul PDF au nom de votre cabinet,
  avec une page de garde et un sommaire.
- **Voir d'un coup ce qu'une fiche permet.** L'onglet « Calculs » lance tous les calculs que la fiche
  suffit à remplir, et dit ce qui manque pour les autres.
- **Remettre une synthèse.** Le bouton « Synthèse PDF », sous un résultat, prépare une page A4 avec le nom de
  votre cabinet, les chiffres clés, les graphiques, les données retenues et les hypothèses.
  « Chiffres pour Excel » donne les mêmes chiffres dans un fichier à ouvrir avec un tableur.
- **Vérifier.** La page « Vérifications » refait des exemples chiffrés publiés par l'administration, les notaires
  et les banques, et met le chiffre publié en face du chiffre calculé.
- **Lire un document.** Déposez un avis d'impôt, un bilan ou un questionnaire en PDF : une IA y relève
  les valeurs, le code vérifie qu'elles sont bien écrites dans le document, et vous validez. Elle lit aussi
  un relevé, un tableau de prêt ou vos notes de rendez-vous, et explique une piste avec des mots simples. Elle ne
  calcule rien et n'invente pas de piste. Cette partie est facultative et demande une clé Mistral ou Anthropic.
- **Servir d'autres outils.** Une API locale donne les mêmes calculs à un script ou à un autre logiciel de votre ordinateur.

![Les pistes d'un client fictif, avec leurs solutions comparées](docs/captures/pistes-1440.png)

![Les trois plans d'un client fictif](docs/captures/plans-1440.png)

![La frise de vie d'un client fictif, sans rien faire et avec un plan](docs/captures/frise-1440.png)

## Démarrer

1. Installez [Node.js](https://nodejs.org/fr/download) (version LTS) et
   [Python](https://www.python.org/downloads/) (3.12 ou plus récent).
2. Récupérez ce dossier et rangez-le hors de tout espace synchronisé : voir [Vos données](#vos-données).
3. Double-cliquez sur **Lancer Calculateurs.command** (Mac) ou **Lancer Calculateurs.bat** (Windows).

Le premier lancement installe les composants, en une à cinq minutes. Ensuite, l'outil s'ouvre en quelques
secondes à l'adresse <http://127.0.0.1:3765>. Gardez la fenêtre noire ouverte : la fermer arrête l'outil.

Claude Code peut tout installer pour vous. Le texte à lui donner et les solutions aux problèmes courants
sont dans [INSTALLATION.md](INSTALLATION.md).

### Essayer avec un client fictif

Le dossier `exemples/` contient trois clients inventés : Warren BUFFETT, Benjamin GRAHAM et Charlie
MUNGER. Seuls les noms sont connus. Tout le reste est faux.

1. Dans **Réglages**, choisissez Mistral ou Anthropic et collez votre clé.
2. Dans **Clients**, créez Warren BUFFETT et ouvrez sa fiche.
3. Déposez `exemples/documents/avis-impot-buffett.pdf`, puis validez les valeurs proposées.
4. Ouvrez un calculateur d'impôt avec ce client : les réponses de la fiche sont reprises en haut, et
   seules les autres questions restent à remplir. « Modifier » rouvre une réponse.

Sans clé d'IA, cliquez sur « Ajouter un exemple » dans **Clients** : la fiche est créée déjà remplie.
Un script peut faire de même : voir [docs/piocher.md](docs/piocher.md#créer-un-client-dexemple).

## Les 36 calculateurs

**Impôts**

- Impôt sur le revenu : calcul rapide
- Impôt sur le revenu : diagnostic complet
- Prélèvement forfaitaire unique ou barème
- Diagnostic IFI

**Budget et patrimoine**

- Budget du foyer et reste à vivre
- Projection du patrimoine

**Immobilier et crédit**

- Capacité d'acquisition
- Investissement locatif : régimes comparés sur la durée
- Société civile : impôt sur le revenu ou sur les sociétés
- Plus-value immobilière
- Frais d'acquisition immobilière
- Crédit : mensualité et capacité
- Prêt : tableau de remboursement
- Prêt relais : acheter avant de vendre
- Lissage de plusieurs prêts
- Revenus fonciers : micro ou réel
- LMNP : micro-BIC ou réel

**Dirigeant et entreprise**

- Dirigeant : rémunération ou dividendes
- Dirigeant : comparer les statuts
- Cession de parts sociales ou de titres

**Épargne et retraite**

- Diagnostic retraite
- Rachat de trimestres
- PER : plafond et économie d'impôt
- PER : sortie en capital, en rente ou mixte
- Fiscalité d'un rachat d'assurance-vie
- Rente retraite : ce qu'un capital peut servir
- Rente viagère : fiscalité de la rente
- Projection d'épargne
- Livret, PEA, compte-titres, assurance-vie ou PER
- Assurance-vie : valorisation, rachats et rente

**Prévoyance**

- Diagnostic prévoyance

**Transmission**

- Droits de succession
- Diagnostic succession
- Démembrement : usufruit et nue-propriété
- Droit de partage
- Droits de donation

## Vos données

| Quoi | Où |
|---|---|
| Les fiches clients | `donnees/clients/`, un fichier par client |
| Le nom du cabinet, la clé d'IA et le choix du fournisseur | `donnees/reglages.json` |
| Le journal du dernier démarrage, sans donnée de client | `journaux/dernier-demarrage.txt` |

Ces fichiers sont dans le dossier de l'outil, et git les ignore.

**Rangez l'outil hors des espaces synchronisés** : iCloud, OneDrive, Dropbox. Vos fiches clients et votre
clé partiraient sinon dans ce cloud. Le Bureau et le dossier Documents sont souvent synchronisés, par
iCloud sur Mac et par OneDrive sous Windows. Prenez plutôt un dossier créé dans votre dossier personnel.

Les fiches et la clé ne sont pas chiffrées : protégez votre session par un mot de passe et chiffrez le
disque (FileVault sur Mac, BitLocker sur Windows). Pour une sauvegarde, copiez le dossier `donnees` sur un
support chiffré. Ne l'envoyez à personne.

### Ce qui quitte l'ordinateur

Quand vous déposez un document, l'outil envoie trois choses au fournisseur d'IA choisi, Mistral ou
Anthropic :

- le texte du document, avec tout ce qui y est écrit, noms compris ;
- une consigne, toujours la même, qui dit quelles valeurs chercher ;
- votre clé, qui vous identifie auprès du fournisseur.

Sans dépôt de document, aucune donnée de client ne sort. L'installation télécharge des composants sur
internet, sans rien envoyer de vos données.

**Avant le premier vrai document**, lisez les conditions de votre fournisseur. Ce sont elles qui fixent la
durée de conservation, l'usage éventuel pour entraîner des modèles et le lieu de traitement. Vérifiez
qu'elles conviennent à votre secret professionnel et à vos obligations du RGPD, et que vos clients sont
informés.

- Mistral : [conditions commerciales](https://legal.mistral.ai/terms/commercial-terms-of-service),
  [traitement des données](https://legal.mistral.ai/terms/data-processing-addendum)
- Anthropic : [conditions commerciales](https://www.anthropic.com/legal/commercial-terms),
  [traitement des données](https://www.anthropic.com/legal/data-processing-addendum)

### Ce que la fiche garde d'un document

L'outil ne conserve pas le document. La fiche du client garde le nom du fichier et la page d'où vient chaque
valeur. Tant que vous n'avez pas validé ou écarté une valeur, elle garde aussi le court extrait qui la porte.

## Ce que l'outil ne fait pas

- Il ne donne pas de conseil et ne remplace ni votre analyse, ni un notaire, ni un avocat fiscaliste.
- Il ne lit ni les photos ni les documents scannés : il faut un PDF dont le texte se sélectionne.
- Il ne se met pas à jour seul. Les barèmes sont ceux des années indiquées dans chaque résultat.
- Il n'a ni compte, ni mot de passe, ni partage entre plusieurs postes.
- La synthèse et le dossier PDF présentent des calculs. Ce n'est ni un rapport de conseil ni une étude patrimoniale.
- La frise de vie est une projection simplifiée. Elle ne prévoit ni les marchés, ni les futures lois, ni un décès.

**Les résultats sont indicatifs.** Vérifiez-les avant de vous en servir avec un client.

## Reprendre le code

[docs/piocher.md](docs/piocher.md) montre comment appeler l'API, se servir du moteur dans un script,
ajouter un calculateur ou ne prendre qu'un morceau.

| Dossier | Ce qu'il contient |
|---|---|
| `moteur/` | les calculs et les barèmes, en Python |
| `api/` | l'API locale : calculs, fiches clients, lecture de documents |
| `app/` | les écrans, et les cotisations du dirigeant selon l'URSSAF |
| `exemples/` | trois clients fictifs et leurs documents |
| `outils/` | la fabrique des exemples, tous les tests en une commande, et un contrôle avant publication |

## Licence

L'usage est non commercial : voir [LICENCE](LICENCE). Les composants et les données publiques repris
d'ailleurs gardent leur propre licence : voir [LICENCES-TIERS.md](LICENCES-TIERS.md).
