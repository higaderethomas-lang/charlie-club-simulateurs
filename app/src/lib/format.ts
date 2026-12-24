// Lire et écrire les nombres à la française, comparer des textes sans leurs accents.

// Des chiffres seuls, ou des groupes de trois séparés par une espace.
const NOMBRE = /^-?((\d+|\d{1,3}(\s\d{3})+)([.,]\d*)?|[.,]\d+)$/;

/**
 * Le nombre tapé par le conseiller. Rend `null` si le champ est vide et `NaN` si le texte n'est pas
 * un nombre. « 120 000 », « 1 250,50 », « 1250.50 » et « 3,4 % » se lisent tous.
 * « 3 5 » est refusé : l'espace ne sépare que des milliers, sinon une virgule oubliée donnerait 35.
 *
 * Avec `milliers`, « 120.000 » est refusé : on ne sait pas s'il vaut 120 ou 120 000. Les espaces
 * insécables, que l'écran a posées lui-même, se déplacent librement : ajouter un chiffre à
 * « 120 000 » doit rester possible.
 */
export function lireNombre(texte: string, { milliers = false } = {}): number | null {
  if (texte.trim() === "") return null;
  const net = texte.trim().replace(/\s*[€%]$/, "").replace("\u2212", "-");
  if (!NOMBRE.test(net) && !(milliers && NOMBRE.test(net.replace(/[\u00a0\u202f]/g, "")))) return NaN;
  if (milliers && /\.\d{3}$/.test(net)) return NaN;
  return Number(net.replace(/\s/g, "").replace(",", "."));
}

/** 120000 donne « 120 000 », avec une espace insécable. Sans `milliers`, 2026 reste « 2026 ». */
export function ecrireNombre(nombre: number, milliers = true): string {
  return espacesVisibles(nombre.toLocaleString("fr-FR", { useGrouping: milliers, maximumFractionDigits: 10 }));
}

/** Un montant en euros : « 96 000 », ou « 96 000,50 » s'il a des centimes. */
export function ecrireMontant(nombre: number): string {
  const decimales = Number.isInteger(nombre) ? 0 : 2;
  return espacesVisibles(nombre.toLocaleString("fr-FR", { minimumFractionDigits: decimales, maximumFractionDigits: 10 }));
}

/** L'espace fine des milliers se voit à peine à l'écran : on la remplace par une insécable normale. */
export function espacesVisibles<T>(valeur: T): T {
  return JSON.parse(JSON.stringify(valeur).replaceAll("\u202f", "\u00a0"));
}

/** Le texte en minuscules et sans accents, pour chercher « épargne » en tapant « epargne ». */
export function sansAccents(texte: string): string {
  return texte.normalize("NFD").replace(/\p{M}/gu, "").replace(/\u2019/g, "'").toLowerCase();
}
