// Ce que le journal du lanceur peut recopier de l'API et de l'application.
//
// Le message d'une erreur peut citer un montant ou un nom. Le journal est un fichier que l'on envoie
// volontiers à quelqu'un pour demander de l'aide : il ne garde donc que des lignes connues, le nom
// des erreurs et l'endroit du code. Toute autre ligne est laissée de côté.

// Le message de ces erreurs parle du code, jamais d'une saisie.
const ERREURS_DU_CODE = /^(?:ModuleNotFoundError|ImportError|SyntaxError|IndentationError|NameError)\b/;
const LIGNES_SURES = [
  /^(?:INFO|WARNING|ERROR|CRITICAL):\s/, // le serveur de l'API, dont les adresses appelées sont coupées
  /^(?:Traceback \(most recent call last\):|During handling of the above|The above exception was)/,
  /^\s+File ".*", line \d+, in \S+$/,
  /^\s+at \S/, // l'endroit d'une erreur dans l'application
  /^calculateur \w+ : (?:saisie que le calcul ne supporte pas|erreur inattendue)$/,
  /^erreur imprévue : [\w.]+, [\w.]+ ligne \d+$/,
];
// Seul le début de ces lignes se garde : la suite nomme un fichier ou cite une erreur.
const DEBUTS_SURS = /^(?:fiche client illisible|reglages\.json illisible|moteur social : évaluation en échec)/;
const NOM_D_ERREUR = /^(?:⨯ )?((?:[A-Za-z_]\w*\.)*\w*(?:Error|Exception|Interrupt|Exit)|(?:[A-Za-z_]\w*\.)+[A-Z]\w*)(?::|$)/;

/** La ligne telle qu'elle peut être gardée, ou null. */
export function ligneSansDonnees(brute) {
  // eslint-disable-next-line no-control-regex
  const ligne = brute.replace(/\u001b\[[0-9;]*m/g, "").trimEnd();
  if (ERREURS_DU_CODE.test(ligne) || LIGNES_SURES.some((motif) => motif.test(ligne))) return ligne;
  const debut = DEBUTS_SURS.exec(ligne);
  if (debut) return debut[0];
  const erreur = NOM_D_ERREUR.exec(ligne);
  return erreur ? `${erreur[1]} (message non recopié)` : null;
}
